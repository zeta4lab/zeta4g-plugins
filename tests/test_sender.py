"""Run only on disposable records. No network client or host login is needed."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, ExitStack
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from tests.recording import digest, load
from tests.work import report_command

sender = load("codex", "sender")
work = sender.work
BINDING = "d"*64
SUBJECT = digest("fixture user")


def record(n=2, text="sample"):
    return dict(capture="full", prompt=text, steps=[
        dict(order=i, role="assistant" if i else "user", kind="message", content=text) for i in range(n)])


def unpack(packets):
    return [(op, json.loads(body)) for op, body in packets]


def item():
    return dict(agent="codex", project="alpha", device="lab", start_key="zs-" + "0"*32,
                turn="zt-" + "1"*32, repository_binding=BINDING, repository="a"*64)


class Wire(unittest.TestCase):
    def test_boundaries_and_last_batch(self):
        for length in (1, 256, 257, 512, 513):
            with self.subTest(steps=length):
                parts = unpack(sender.packets(item(), record(length), []))
                self.assertEqual([op for op, data in parts], ["turn"]+["steps"]*((length+255)//256)+["turn"])
                self.assertNotIn("capture", parts[0][1])
                self.assertEqual(parts[-1][1]["capture"], "full")
                batches = [d for op, d in parts if op == "steps"]
                self.assertEqual([r["order"] for d in batches for r in d["steps"]], list(range(length)))
                self.assertEqual([d.get("final", False) for d in batches], [False]*(len(batches)-1)+[True])
                for _, data in parts:
                    self.assertEqual(data["repository_binding"], BINDING)
                    self.assertEqual(data["turn"], item()["turn"])
                    self.assertNotIn("repository", data)

    def test_real_wire_budget_counts_utf8_escaping_and_envelope(self):
        data = record(37, '🙂한\n"\\\x01'*6100)
        batches = list(sender.packets(item(), data, []))
        self.assertGreater(len(batches), 4)
        for name, body in batches:
            envelope = dict(jsonrpc="2.0", id="x"*64, method="tools/call",
                            params=dict(name="memory_work_"+name, arguments=json.loads(body)))
            self.assertLessEqual(len(work.encode(envelope).encode()) + 1, 1024*1024)
        steps = [row for op, args in unpack(batches) if op == "steps" for row in args["steps"]]
        self.assertEqual(len(steps), 37)
        self.assertTrue(all(len(s["content"]) == 32768 and s["truncated"] == 36600 for s in steps))

    def test_only_registered_values_are_masked_before_cutting(self):
        secret = "REGISTERED_ONLY_fixture"
        raw = "가"*32764 + secret + " tail"
        data = record(2)
        data["steps"][0]["content"] = raw
        data["steps"][1].update(content='unknown-field=KEEP '+secret, name=secret, call=secret, model="native/A")
        batch = dict(item(), model=dict(title=secret, report=secret, request=secret, checks=secret),
                     refs=["file:"+secret, "file:ok"])
        data["prompt"] = secret
        packets = list(sender.packets(batch, data, [secret]))
        blob = b"".join(body for _, body in packets)
        self.assertNotIn(secret.encode(), blob)
        self.assertIn(b"unknown-field=KEEP", blob)
        args = unpack(packets)[1][1]
        self.assertNotIn("REGI", args["steps"][0]["content"])
        self.assertEqual(args["steps"][1]["model"], "native/A")
        self.assertNotIn("truncated", args["steps"][1])

    def test_escaped_registered_tool_input_is_masked_without_matching_other_names(self):
        value = '비공개"예제'
        data = record(2)
        data["steps"][1]["content"] = json.dumps(dict(example=value, keep="unrelated"))
        result = unpack(sender.packets(item(), data, [value]))[1][1]
        content = json.loads(result["steps"][1]["content"])
        self.assertEqual(content, dict(example="[redacted]", keep="unrelated"))

    def test_oversize_prompt_keeps_report_and_steps_no_guess_at_the_prompt(self):
        data = record(2, '가'*65537)
        batch = dict(item(), model=dict(report="done", result="done", verification="passed"))
        parts = unpack(sender.packets(batch, data, []))
        self.assertNotIn("prompt", parts[0][1])
        self.assertTrue(any(args.get("capture_reason") for _, args in parts))
        self.assertEqual(parts[0][1]["report"], "done")
        self.assertEqual(parts[1][1]["steps"][0]["truncated"], 65537)

    def test_summary_without_report_close_or_quality_and_explicit_correction(self):
        source = dict(capture="summary", capture_reason="no transcript path", prompt="ask")
        first, = unpack(sender.packets(item(), source, []))
        self.assertEqual(first[1]["prompt"], "ask")
        self.assertEqual(first[1]["capture"], "summary")
        self.assertNotIn("result", first[1])
        previous = "zt-" + "2"*32
        batch = dict(item(), model=dict(previous_quality="corrected", outcome="done", next_steps="none"),
                     session_end=True, previous=dict(turn=previous))
        self.assertEqual(len(unpack(sender.packets(batch, source, []))), 1)
        sent = unpack(sender.packets(batch, source, [], review=True, close=True))
        self.assertEqual([op for op, data in sent], ["turn","review","session"])
        self.assertEqual(sent[1][1]["turn"], previous)
        self.assertEqual(sent[1][1]["corrected_by"], batch["turn"])
        self.assertNotIn("turn", sent[2][1])
        self.assertEqual(sent[2][1]["outcome"], "done")
        batch["model"]["previous_quality"] = "accepted"
        self.assertNotIn("corrected_by", unpack(sender.packets(batch, source, [], review=True))[1][1])

    def test_reject_bad_input_before_upload(self):
        for field in (dict(order=2), dict(content="\0"), dict(model="m"*129),
                      dict(call="c"*257), dict(name="n"*129), dict(role="")):
            data = record()
            data["steps"][1].update(field)
            with self.assertRaises(sender.Reject):
                list(sender.packets(item(), data, []))
        with self.assertRaises(sender.Reject):
            list(sender.packets(item(), record(0), []))
        with self.assertRaises(sender.Retry):
            list(sender.packets(item(), record(), None))


def grant(agent="cli", project="alpha", binding=BINDING):
    result = dict(mode="personal", personal_references=True, projects=[project],
                  project_access=[dict(project=project, role="write", autosave=False, write_consent_required=False)],
                  personal_autosave=dict(version=1, agent=agent, state="unset", revision=None))
    if binding:
        result["repository_binding"] = binding
    return result


class Peer:
    subject_hash = None

    def __init__(self):
        self.calls = []
        self.grant = grant()
        self.action = None

    def __call__(self, op, data):
        self.calls.append((op, data))
        if self.action:
            reply = self.action(op, json.loads(data))
            if reply is not None:
                return reply
        if op == "brief":
            return self.grant
        if op == "session":
            return dict(ended=True, session_id="ses-" + "2"*32)
        args = json.loads(data)
        return dict(turn=args.get("turn"), complete=args.get("final", False), linked=True)


class Delivery(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        folder = root / "queue"
        stack.enter_context(patch.multiple(work, STORE=folder, DATABASE=folder / "work.sqlite3"))
        stack.enter_context(patch.object(work, "snapshot", return_value={}))
        stack.enter_context(patch.object(work.autosave, "enabled", return_value=True))
        self.ctx = SimpleNamespace(root=root, repo=root, scope="synthetic", device="lab",
            sid="session", mode="write", project="alpha", requires_mode=True, enabled=True,
            memory_scope="personal", repository_binding=BINDING, url="https://example.invalid/oauth/mcp")
        self.now = 1_900_000_000
        stack.enter_context(patch.object(work.time, "time", side_effect=lambda: self.now))
        stack.enter_context(patch.object(sender, "resolve", return_value=self.ctx))
        self.peer = Peer()
        self.values = []
        self.convert = sender.capture.convert
        self.mock = stack.enter_context(patch.object(sender.capture, "convert", return_value=record(3)))
        self.start()

    def start(self, native="T", end=True, path=None):
        ctx = self.ctx
        with work.queue(create=True) as db:
            db.execute("INSERT OR REPLACE INTO policy VALUES (?,?,?,?,?)",
                       (work.target(ctx), work.POLICY.name, digest(str(ctx.root)), None, ctx.sid))
        self.d = dict(work=work.marker(native, "demo", path), repository="a"*64)
        if getattr(self,"turn",None):
            self.d["work"]["prior"] = self.turn
        result = work.open_turn(ctx, self.d, "demo")
        if result and end:
            work.end(ctx, self.d, native, "stop")
        self.turn = self.d["work"].get("turn")
        return result

    def current(self):
        with work.queue() as db:
            return work.get(db, self.turn)

    def send(self):
        return sender.send_one(self.peer, lambda ctx: self.values, clock=lambda: self.now)

    def handoff(self, **changes):
        import report
        fields = dict(handoff=True, outcome='Ready "sample', next_steps="Recheck", open_questions="How?") | changes
        turn = self.turn
        cmd = report_command(Path(report.__file__), turn, fields)
        output = report.stamp(self.ctx.sid, self.ctx.root, turn, fields)
        return work.record(self.ctx, self.d, {"command": cmd}, output)

    def grant_report(self):
        self.d.update(turn=self.d["work"]["native"],
                      memory=dict(access=True, server_mode="personal", project_write=True, work_policy=True))

    def pivot(self, native="pivot", kind="stop"):
        self.start(native, end=False)
        self.grant_report()
        self.d["checks"] = dict(begun=True, pivot=True)
        self.mock.return_value = record(3, "demo")
        self.assertIn("pc-", self.handoff())
        work.end(self.ctx, self.d, native, kind)
        return self.current()["continuation"]["id"]

    def destination(self, sid, cue="이어서"):
        ctx = SimpleNamespace(**(vars(self.ctx) | dict(sid=sid)))
        state = dict(work=work.marker(sid, cue, None), turn=sid, repository=self.d["repository"],
                     memory=dict(self.d["memory"], health="read"))
        self.assertTrue(work.open_turn(ctx, state, cue))
        state["work"]["briefed"] = True
        return ctx, state

    def test_prepared_goal_survives_lost_close_and_busy_receipt_but_has_one_consumer(self):
        self.assertEqual(self.send(), "sent")
        token = self.pivot()
        self.values = {"GOAL": "demo", "NOTE": '"sample'}
        self.peer.action = lambda op, _: {} if op == "session" else None
        self.assertEqual(self.send(), "retry")
        self.assertNotIn("Recheck", work.pickup(*self.destination("early", token)))
        self.now += 2
        with closing(sqlite3.connect(work.DATABASE)) as busy:
            def hold(op, args):
                if op == "session":
                    busy.execute("BEGIN IMMEDIATE")
            self.peer.action = hold
            self.assertEqual(self.send(), "unavailable")
            busy.rollback()
        self.peer.action = None
        self.assertEqual(self.send(), "sent")
        closes = [body for name, body in self.peer.calls if name == "session"]
        self.assertEqual(closes, [closes[0]] * 3)
        self.assertEqual(sum(op == "turn" and args.get("prompt") == "[GOAL]"
                             for op, args in unpack(self.peer.calls)), 1)
        self.assertNotIn(token, str(self.peer.calls))
        with work.queue() as db:
            proof = work.receipt(db, self.turn)
            self.assertNotIn("demo", str(proof))
            self.assertNotIn('"sample', str(proof))
        readers = [self.destination("A"), self.destination("B", token)]
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda pair: work.pickup(*pair), readers))
        self.assertEqual(sum("Recheck" in response for response in responses), 1)
        self.assertEqual(sum("Ready [NOTE]" in response for response in responses), 1)
        self.assertEqual(sum("[GOAL]" in response for response in responses), 1)
        self.assertEqual(sum("ses-" + "2"*32 in response for response in responses), 1)
        with work.queue() as db:
            self.assertNotIn("continuation", work.receipt(db, self.turn))

    def test_pickup_provenance_survives_retry_without_rewriting_the_prompt(self):
        self.assertEqual(self.send(), "sent")
        self.pivot()
        self.assertEqual(self.send(), "sent")
        origin = "ses-" + "2"*32 + "/" + self.turn
        ctx, self.d = self.destination("new")
        self.ctx.sid = ctx.sid
        self.assertIn("Recheck", work.pickup(self.ctx, self.d))
        work.end(self.ctx, self.d, "new", "stop")
        self.peer.calls.clear()
        self.mock.return_value = record(text="이어서")
        self.peer.action = lambda op, args: {} if op == "turn" else None
        self.assertEqual(self.send(), "retry")
        self.now += 2
        self.peer.action = None
        self.assertEqual(self.send(), "sent")
        sent = unpack(self.peer.calls)
        headers = [data for op, data in sent if op == "turn" and "prompt" in data]
        self.assertEqual(headers, [headers[0]] * 2)
        self.assertEqual(headers[0]["capture_reason"], "pantry-pickup:" + origin)
        self.assertEqual(headers[0]["prompt"], "이어서")
        self.assertEqual([d["steps"] for op, d in sent if op == "steps"], [self.mock.return_value["steps"]])
        self.assertNotIn("Recheck", str(sent))
        summary = dict(prompt="Pantry continue", capture="summary", capture_reason="no transcript path")
        packet, = unpack(sender.packets(dict(item(), pickup_from=origin), summary, []))
        self.assertEqual(packet[1]["capture_reason"], "pantry-pickup:" + origin + " no transcript path")

    def test_expiry_stops_delivery_before_queue_cleanup(self):
        self.assertEqual(self.send(), "sent")
        self.pivot()
        self.assertEqual(self.send(), "sent")
        self.now += work.MAX_AGE - 1
        with work.queue(read=True) as db:
            self.assertIn("continuation", work.receipt(db, self.turn))
        self.now += 1
        with work.queue(read=True) as db:
            self.assertIsNone(work.receipt(db, self.turn))
            self.assertIsNotNone(db.execute("SELECT 1 FROM receipts WHERE turn=?", (self.turn,)).fetchone())
        self.assertEqual(self.send(), "idle")
        with work.queue(read=True) as db:
            self.assertFalse(db.execute("SELECT 1 FROM receipts").fetchall())

    def test_late_supplement_cannot_resurrect_a_consumed_goal(self):
        self.assertEqual(self.send(), "sent")
        token = self.pivot()
        self.assertEqual(self.send(), "sent")
        self.assertTrue(self.handoff(title="Late", report="Review"))
        self.assertNotIn("continuation", self.current())
        self.assertIn(token, work.pickup(*self.destination("new", token)))
        self.assertEqual(self.send(), "sent")
        self.assertNotIn(token, work.pickup(*self.destination("another", token)))

    def test_pickup_never_guesses_from_a_newer_close_or_unrelated_native_input(self):
        self.assertEqual(self.send(), "sent")
        first = self.pivot()
        self.assertEqual(self.send(), "sent")
        self.ctx.sid = "separate"
        second = self.pivot("separate goal")
        self.assertEqual(self.send(), "sent")
        self.assertNotEqual(first, second)
        for text in ("Pantry continue", "choose " + first, "pc-" + "0"*20):
            self.assertNotIn("Recheck", work.pickup(*self.destination("other " + text, text)))
        for text in ("이어서 로컬 전용", first + " 저장하지 마"):
            self.assertIsNone(work.marker("new", text, None))
        for change in (dict(repository_binding="c"*64), dict(project="other"), dict(subject_hash=SUBJECT),
                       dict(url="https://else.invalid/oauth/mcp"), dict(memory_scope="shared"),
                       dict(root=self.ctx.root / "other"), dict(sid="session")):
            ctx, state = self.destination(str(change), first)
            vars(ctx).update(change)
            self.assertNotIn("Recheck", work.pickup(ctx, state))
        ctx, state = self.destination("denied", first)
        state["memory"]["work_policy"] = False
        self.assertNotIn("Recheck", work.pickup(ctx, state))
        self.assertIn(first, work.pickup(*self.destination("new", first)))
        self.now += work.MAX_AGE
        self.assertNotIn(second, work.pickup(*self.destination("expired", second)))

    def test_no_automatic_goal_from_unavailable_input_cancellation_or_partial_context(self):
        self.assertEqual(self.send(), "sent")
        for kind, record_data in (("stop", dict(capture="summary")), ("Interrupt", record()),
                                  ("stop", record(text="가"*3000))):
            token = self.pivot(str(len(self.peer.calls)), kind)
            self.mock.return_value = record_data
            self.assertEqual(self.send(), "sent")
            self.assertNotIn("Recheck", work.pickup(*self.destination("trial" + token, token)))

    def test_only_complete_native_turn_matching_the_original_input_can_transfer(self):
        from tests.codex.test_transcript import answer, ask, message, meta
        self.assertEqual(self.send(), "sent")
        self.mock.side_effect = self.convert
        for native, text in (("forged", "from a file"), ("ambiguous", "demo"), ("verified", "demo")):
            path = self.ctx.root / (native + ".jsonl")
            path.write_text(json.dumps(meta(self.ctx.sid)) + "\n")
            self.start(native, end=False, path=str(path))
            self.grant_report()
            self.d["checks"] = dict(pivot=True)
            self.handoff(request="Model summary")
            events = list(ask(native, text))
            if native == "ambiguous":
                events.append(message("user", "from another request"))
            with path.open("a") as output:
                for row in (*events, *answer(native, "Completed")):
                    print(json.dumps(row), file=output)
            work.end(self.ctx, self.d, native, "stop", "Completed", str(path))
            self.assertEqual(self.send(), "sent")
            with work.queue() as db:
                payload = work.receipt(db, self.turn).get("continuation")
            if native == "verified":
                self.assertEqual(payload["goal"], "demo")
                work.withdraw(self.ctx, self.d, native)
                self.assertNotIn("Recheck", work.pickup(*self.destination("withdrawn", payload["id"])))
            else:
                self.assertIsNone(payload)

    def test_handoff_after_stop_reuses_receipt_and_lost_close(self):
        self.grant_report()
        self.values = {"DEMO": '"sample'}
        self.assertEqual(self.send(), "sent")
        self.assertIn("new conversation", self.handoff())
        self.d.pop("handoff_advised", None)  # Lost local notice state, intact queue.
        self.assertNotIn("new conversation", self.handoff())
        self.assertTrue(self.current()["close_only"])
        self.peer.action = lambda op, args: {} if op == "session" else None
        self.assertEqual(self.send(), "retry")
        self.now += 2
        self.peer.action = None
        self.assertEqual(self.send(), "sent")
        self.assertNotIn("new conversation", self.handoff())
        self.assertEqual(self.send(), "idle")
        self.assertEqual([op for op, _ in self.peer.calls],
                         ["brief", "turn", "steps", "turn", "brief", "session", "brief", "session"])
        self.assertEqual(self.peer.calls[-1], self.peer.calls[-3])
        close = unpack(self.peer.calls)[-1][1]
        self.assertEqual(close, dict(start_key=work.session(self.ctx), turn=self.turn, agent="codex",
                         device="lab", project="alpha", repository_binding=BINDING,
                         outcome="Ready [DEMO]", next_steps="Recheck", open_questions="How?"))
        with work.queue() as db:
            proof = work.receipt(db, self.turn)
            self.assertTrue(proof["closed"])
            self.assertNotIn("Recheck", str(proof))
        # A late report can fill the same Episode, without another session close.
        self.assertNotIn("new conversation", self.handoff(title="Late", report="Checked"))
        self.assertEqual(self.send(), "sent")
        self.assertEqual([name for name, _ in self.peer.calls[-2:]], ["brief", "turn"])
        self.assertEqual(unpack(self.peer.calls)[-1][1]["turn"], self.turn)
        self.assertFalse(self.handoff(outcome="Changed"))
        self.assertEqual(self.send(), "idle")

    def test_handoff_on_frozen_steps_survives_retry_and_native_end(self):
        self.grant_report()

        def lose(op, data):
            if op == "steps":
                self.assertIn("new conversation", self.handoff(title="After", report="Supplement"))
                work.end(self.ctx, self.d, "T", "SessionEnd")
                raise sender.Retry

        self.peer.action = lose
        self.assertEqual(self.send(), "retry")
        self.peer.action = None
        self.now += 2
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "sent")
        writes = [(op, v) for op, v in unpack(self.peer.calls) if op != "brief"]
        self.assertEqual([op for op, _ in writes], ["turn", "steps", "steps", "turn", "turn", "session"])
        self.assertEqual(writes[1], writes[2])
        self.assertEqual(writes[-2][1]["report"], "Supplement")
        self.assertEqual(writes[-1][1]["open_questions"], "How?")
        self.assertEqual({v["turn"] for _, v in writes}, {self.turn})
        self.assertIsNone(self.current())

    def test_handoff_is_scoped_to_current_grant_and_latest_turn(self):
        self.grant_report()
        for bad in (dict(access=False), dict(server_mode="shared"), dict(project_write=False),
                    dict(work_policy=False)):
            with patch.dict(self.d["memory"], bad):
                self.assertFalse(self.handoff())
        with patch.object(self.ctx, "url", "https://changed.invalid/oauth/mcp"):
            self.assertFalse(self.handoff())
        self.assertNotIn("session_end", self.current())
        self.assertIn("new conversation", self.handoff())
        self.peer.action = lambda op, data: {} if op == "session" else None
        self.assertEqual(self.send(), "retry")
        previous = self.d, self.turn
        self.start("resumed")
        self.grant_report()
        with patch.object(self, "d", previous[0]), patch.object(self, "turn", previous[1]):
            self.assertFalse(self.handoff())
        self.peer.action = None
        self.now += 2
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "sent")
        self.assertEqual(sum(op == "session" for op, _ in self.peer.calls), 1)
        self.assertEqual(self.send(), "idle")
        with work.queue(read=True) as db:
            self.assertFalse(work.receipt(db, previous[1])["closed"])

    def test_mask_change_cannot_rewrite_a_handoff_after_dispatch(self):
        self.grant_report()
        self.values = {'DEMO': '"sample'}
        self.handoff()
        self.peer.action = lambda op, args: {} if op == "session" else None
        self.assertEqual(self.send(), "retry")
        self.assertEqual(unpack(self.peer.calls)[-1][1]["outcome"], "Ready [DEMO]")
        self.values = []
        self.peer.action = None
        self.now += 2
        self.assertEqual(self.send(), "rejected")
        self.assertEqual(sum(op == "session" for op, _ in self.peer.calls), 1)

    def test_missing_close_confirmation_keeps_the_frozen_handoff(self):
        self.grant_report()
        self.handoff()
        self.peer.action = lambda op, args: {"ended": False} if op == "session" else None
        self.assertEqual(self.send(), "retry")
        with work.queue(read=True) as db:
            self.assertIsNone(work.receipt(db, self.turn))
        self.now += 2
        self.peer.action = None
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.peer.calls[-1], self.peer.calls[-3])

    def test_handoff_does_not_override_revocation(self):
        self.grant_report()
        self.assertTrue(self.handoff())
        self.peer.grant["project_access"][0]["role"] = "read"
        self.assertEqual(self.send(), "rejected")
        self.assertEqual([op for op, _ in self.peer.calls], ["brief"])
        self.assertIsNone(self.current())

    def test_bound_account_and_omitted_subject_from_live_queue(self):
        self.assertNotIn("subject_hash", self.current())
        self.assertEqual(self.send(), "sent")
        self.assertIsNone(self.current())
        self.assertEqual([op for op, body in self.peer.calls], ["brief","turn","steps","turn"])
        for op, data in unpack(self.peer.calls):
            self.assertEqual(data["repository_binding"], BINDING)
            if op != "brief":
                self.assertEqual(data["turn"], self.turn)
                self.assertEqual(data["start_key"], work.session(self.ctx))
        self.assertEqual(self.send(), "idle")

    def test_no_attested_identity_no_read_and_no_write(self):
        work.revoke(self.ctx)
        self.ctx.repository_binding = None
        self.peer.grant = grant(binding=None)
        self.start()
        self.assertEqual(self.send(), "retry")
        self.mock.assert_not_called()
        self.assertEqual(self.peer.calls, [])
        self.now += work.MAX_AGE
        self.assertEqual(self.send(), "idle")
        self.assertIsNone(self.current())

    def test_only_pinned_bridge_can_supply_an_unbound_subject(self):
        work.revoke(self.ctx)
        self.ctx.repository_binding = None
        self.ctx.url = None
        self.ctx.connection = dict(transport="stdio", subject_hash=SUBJECT)
        self.peer.grant = grant(binding=None)
        self.start()
        self.assertEqual(self.current()["subject_hash"], SUBJECT)
        self.assertEqual(self.send(), "retry")
        self.now += 10
        self.peer.subject_hash = digest("someone else")
        self.peer.connection = work.connection(self.ctx)
        self.assertEqual(self.send(), "rejected")
        self.assertEqual(self.peer.calls, [])
        self.start("next")
        self.peer.subject_hash = SUBJECT
        self.assertEqual(self.send(), "sent")

    def test_changed_target_never_uses_remote_or_recording(self):
        for name, value in (("root",Path("/other")), ("url","https://other.invalid"), ("scope","new"),
                            ("project","beta"), ("repository_binding","a"*64), ("device","other"),
                            ("mode","read"), ("sid","other"), ("memory_scope","shared")):
            with self.subTest(name=name):
                self.start(name)
                with patch.object(self.ctx, name, value):
                    self.assertEqual(self.send(), "rejected")
        self.mock.assert_not_called()
        self.assertEqual(self.peer.calls, [])

    def test_policy_and_project_refusals_revoke_all_before_capture(self):
        for change in (dict(mode="shared"), dict(repository_binding=None), dict(repository_binding="b"*64),
                       dict(projects=["alpha", "extra"]), dict(project_access=[]),
                       dict(personal_autosave=dict(agent="cli", version=1,state="disabled")),
                       dict(personal_autosave=dict(agent="cli",version=1,state="enabled",revision="b"*64))):
            with self.subTest(change=change):
                self.start("next")
                self.peer.grant = dict(grant(), **change)
                self.assertEqual(self.send(), "rejected")
                self.assertEqual(self.send(), "idle")
                self.assertIsNone(self.current())
        self.mock.assert_not_called()
        self.assertEqual(set(op for op,_ in self.peer.calls), {"brief"})

    def test_revoke_during_read_and_during_multi_part_send(self):
        def revoke(op, args):
            if op == "brief":
                work.revoke(self.ctx)
        self.peer.action = revoke
        self.assertEqual(self.send(), "rejected")
        self.mock.assert_not_called()
        self.start("next")
        self.mock.return_value = record(257)
        def cancel(op, args):
            if op == "steps":
                work.withdraw(self.ctx, self.d, "next")
        self.peer.action = cancel
        self.assertEqual(self.send(), "rejected")
        self.assertEqual([k for k,_ in self.peer.calls],["brief","brief","turn","steps"])

    def test_lost_reply_reuses_unchanged_part_after_a_fresh_policy_check(self):
        self.mock.return_value = record(257)
        def lose(op, args):
            if op == "steps" and args.get("final"):
                raise sender.Retry
        self.peer.action = lose
        self.assertEqual(self.send(), "retry")
        self.assertEqual([k for k,_ in self.peer.calls], ["brief","turn","steps","steps"])
        self.assertEqual(self.send(), "idle")
        self.now += 2
        self.peer.action = None
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.peer.calls[3], self.peer.calls[5])
        self.assertEqual([k for k,_ in self.peer.calls[4:]], ["brief","steps","turn"])

    def test_locked_cursor_before_and_after_confirmed_packets(self):
        for stage in ("brief", "first", "last"):
            with self.subTest(stage=stage), closing(sqlite3.connect(work.DATABASE)) as busy:
                if stage != "brief":
                    self.start(stage)
                self.peer.calls.clear()

                def hold(op, args):
                    if op == "turn":
                        op = "last" if args.get("capture") == "full" else "first"
                    if op == stage:
                        busy.execute("BEGIN IMMEDIATE")

                self.peer.action = hold
                self.assertEqual(self.send(), "unavailable")
                busy.rollback()
                self.peer.action = None
                self.assertEqual(self.send(), "sent")
                self.now += 60
                self.assertEqual(self.send(), "idle")
                packets = [p for p in self.peer.calls if p[0] != "brief"]
                self.assertEqual([op for op, _ in packets], ["turn", "steps", "turn"])
                self.assertEqual(len(set(packets)), len(packets))

    def test_stop_or_new_head_between_packets_keeps_confirmed_position(self):
        for event in ("late-stop", "new-head"):
            with self.subTest(event=event):
                if event == "new-head":
                    self.start("second")
                self.peer.calls.clear()

                def overlap(op, args):
                    if op == "turn":
                        self.peer.action = None
                        if event == "late-stop":
                            work.end(self.ctx, self.d, "T", "stop", "late answer")
                        else:
                            self.start("next", end=False)

                self.peer.action = overlap
                self.assertEqual(self.send(), "retry")
                self.assertEqual(self.send(), "sent")
                self.assertEqual(self.send(), "idle")
                self.assertEqual([op for op, _ in self.peer.calls], ["brief", "turn", "brief", "steps", "turn"])

    def test_changed_plan_after_uncertain_write_is_never_resent(self):
        def lost(op, args):
            if op == "turn":
                raise sender.Retry
        self.peer.action = lost
        self.assertEqual(self.send(), "retry")
        self.now += 2
        self.mock.return_value = record(1, "different")
        self.peer.action = None
        self.assertEqual(self.send(), "rejected")
        self.assertEqual([op for op,data in self.peer.calls],["brief","turn","brief"])

    def test_missing_or_incomplete_ack_never_marks_full(self):
        self.peer.action = lambda op,args: {"complete":False} if op == "steps" else None
        self.assertEqual(self.send(), "retry")
        self.assertEqual([op for op,data in self.peer.calls],["brief","turn","steps"])
        self.peer.action = None
        self.now += 2
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.peer.calls[2], self.peer.calls[4])
        self.assertEqual(unpack(self.peer.calls)[-1][1]["capture"], "full")

    def test_missing_recording_after_flush_budget_is_summary_only(self):
        self.mock.side_effect = sender.capture.Pending
        for attempt in range(sender.FLUSH_ATTEMPTS):
            self.assertEqual(self.send(), "retry")
            self.now += 2**(attempt+1)
        self.assertEqual(self.send(), "sent")
        args = unpack(self.peer.calls)[-1][1]
        self.assertEqual(args["capture"], "summary")
        self.assertTrue(args["capture_reason"])
        self.assertNotIn("report", args)
        self.assertFalse(any(name == "steps" for name,data in self.peer.calls))

    def test_unended_not_yet_read_count_capacity_and_age(self):
        work.revoke(self.ctx)
        with patch.object(work, "MAX_PENDING", 1):
            self.start(end=False)
            self.assertEqual(self.send(), "idle")
            self.assertFalse(self.start("overflow"))
            self.now += work.MAX_AGE
            self.assertTrue(self.start("fresh"))
            self.assertEqual(self.send(), "sent")
        self.assertEqual(self.mock.call_count, 1)
        self.assertEqual(work.diagnostics()["totals"], {"expired": 1, "full": 1, "sent": 1})

    def test_stuck_receiver_and_temporarily_unavailable_masker(self):
        self.values = None
        self.assertEqual(self.send(), "retry")
        self.now += 2
        self.values = []
        self.peer.action = lambda op, args: {} if op == "turn" else None
        with patch.object(sender, "MAX_ATTEMPTS", 2):
            self.assertEqual(self.send(), "expired")
        self.assertEqual(work.diagnostics()["totals"], {"expired": 1})
        self.assertEqual(self.send(), "idle")

    def test_refusal_is_terminal_and_queue_contention_does_not_raise(self):
        def denied(op,args):
            raise sender.Reject
        self.peer.action = denied
        with work.queue():
            self.assertEqual(self.send(), "unavailable")
        self.assertEqual(self.send(), "rejected")
        self.assertEqual(self.send(), "idle")

    def test_wake_after_idle_check_before_worker_unlock(self):
        # The old worker has already seen an empty queue. The new wake must
        # survive even if it gets to the profile lock before the old exit.
        idle, arrived, release = Event(), Event(), Event()
        drain, flock = sender.send_one, sender.fcntl.flock

        def send():
            result = drain(self.peer, lambda ctx: [], clock=lambda: self.now)
            if result == "idle" and not idle.is_set():
                idle.set()
                self.assertTrue(release.wait(5))
            return result

        def observe(fd, mode):
            try:
                return flock(fd, mode)
            finally:
                if idle.is_set() and not isinstance(fd, int) and mode & sender.fcntl.LOCK_NB:
                    arrived.set()

        with (patch.object(sender, "send_one", send), patch.object(sender.fcntl, "flock", observe),
              patch.object(sender.os, "umask"), ThreadPoolExecutor(2) as pool):
            first = pool.submit(sender.main)
            try:
                self.assertTrue(idle.wait(5))
                self.start("next")
                second = pool.submit(sender.main)
                self.assertTrue(arrived.wait(5))
            finally:
                release.set()
            first.result(timeout=5)
            second.result(timeout=5)
        self.assertIsNone(self.current())
        self.assertEqual(work.diagnostics()["totals"], {"sent": 2})

    def test_report_during_steps_does_not_need_a_session_end(self):
        def report(op, args):
            if op == "steps":
                with work.queue() as db:
                    queued = work.get(db, self.turn)
                    queued["later"] = dict(title="Late", report="One result")
                    work.update(db, queued)

        self.peer.action = report
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "sent")
        self.assertIsNone(self.current())
        writes = [(op, data) for op, data in unpack(self.peer.calls) if op != "brief"]
        self.assertEqual([op for op, _ in writes], ["turn", "steps", "turn", "turn"])
        self.assertEqual(writes[-1][1]["report"], "One result")
        self.assertEqual({data["turn"] for _, data in writes}, {self.turn})

    def test_late_end_and_report_during_steps_are_separate_from_the_frozen_batch(self):
        def complete(op, args):
            if op == "steps":
                work.end(self.ctx, self.d, "T", "SessionEnd")
                with work.queue() as db:
                    queued = work.get(db, self.turn)
                    queued["later"] = dict(title="Late", report="One result")
                    work.update(db, queued)

        self.peer.action = complete
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "sent")
        self.assertIsNone(self.current())
        writes = [(op, data) for op, data in unpack(self.peer.calls) if op != "brief"]
        self.assertEqual([op for op, _ in writes], ["turn", "steps", "turn", "turn", "session"])
        self.assertEqual(writes[-2][1]["title"], "Late")
        self.assertEqual({data.get("turn") for _, data in writes[:-1]}, {self.turn})
        self.assertEqual(writes[-1][1]["start_key"], work.session(self.ctx))

    def test_late_session_end_appends_only_the_current_close(self):
        with work.queue() as db:
            item = work.get(db, self.turn)
            item["model"] = dict(outcome="finished",next_steps="none")
            work.update(db, item)
        def lost(op, data):
            if op == "steps":
                raise sender.Retry
        self.peer.action = lost
        self.assertEqual(self.send(), "retry")
        work.end(self.ctx, self.d, "T", "SessionEnd")
        self.now += 2
        self.peer.action = None
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.peer.calls[2],self.peer.calls[4])
        self.assertEqual([op for op,_ in self.peer.calls[-3:]],["steps","turn","session"])

    def test_changed_session_subject_after_check_or_during_steps(self):
        work.revoke(self.ctx)
        self.ctx.repository_binding = None
        self.ctx.connection = dict(transport="stdio", subject_hash=SUBJECT)
        self.ctx.url = None
        self.peer.grant = grant(binding=None)
        self.peer.connection = work.connection(self.ctx)
        for stage in ("brief", "turn"):
            with self.subTest(stage=stage):
                self.peer.calls.clear()
                self.peer.subject_hash = SUBJECT
                self.start(stage)
                def rotate(op, data):
                    if op == stage:
                        self.peer.subject_hash = digest("another")
                self.peer.action = rotate
                self.assertEqual(self.send(), "rejected")
                self.assertEqual(self.peer.calls[-1][0], stage)
                if stage == "brief":
                    self.mock.assert_not_called()

    def test_bad_receipt_and_explicit_negative_ack_cannot_complete(self):
        for idx, bad in enumerate((dict(ok=False), dict(error="refused"), dict(turn="wrong"),
                                   dict(project="beta"), dict(repository_binding="a"*64))):
            with self.subTest(index=idx):
                self.peer.calls.clear()
                if idx:
                    self.start("t"+str(idx))
                self.peer.action = lambda op,d: bad if op == "turn" else None
                self.assertEqual(self.send(), "rejected")
                self.assertEqual([op for op,_ in self.peer.calls], ["brief","turn"])
                self.assertEqual(work.diagnostics()["totals"], {"refused":idx + 1})

    def test_invalid_packet_is_not_a_registration_error(self):
        self.mock.return_value["steps"][0]["content"] = "invalid\0"
        self.assertEqual(self.send(), "rejected")
        self.assertEqual([op for op, _ in self.peer.calls], ["brief"])
        self.assertEqual(work.diagnostics()["totals"], {"invalid":1})

    def test_review_only_after_current_branch_verification_and_retry_if_unlinked(self):
        work.revoke(self.ctx)
        p = str(self.ctx.root / "synthetic.jsonl")
        self.start("a",path=p)
        self.assertEqual(self.send(), "sent")
        first = self.turn
        self.start("b",path=p)
        with work.queue() as db:
            item = work.get(db, self.turn)
            item["model"] = dict(previous_quality="corrected")
            work.update(db, item)
        self.peer.action = lambda op,d: {"linked":False} if op == "review" else None
        self.assertEqual(self.send(), "retry")
        op, args = unpack(self.peer.calls)[-1]
        self.assertEqual((op,args["turn"],args["corrected_by"]),("review",first,self.turn))
        self.now += 2
        self.peer.action = None
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.peer.calls[-1], self.peer.calls[-3])
        self.start("c",path=p)
        with work.queue() as db:
            item = work.get(db, self.turn)
            item["model"] = dict(previous_quality="accepted")
            work.update(db, item)
        self.mock.side_effect = [record(),sender.capture.Discard()]
        self.peer.calls.clear()
        self.assertEqual(self.send(), "sent")
        self.assertNotIn("review",[op for op,_ in self.peer.calls])

    def test_known_value_mapping_is_never_replaced_by_its_names(self):
        self.values = dict(EXAMPLE="PRIVATE_FIXTURE")
        self.mock.return_value = record(2,"EXAMPLE=PRIVATE_FIXTURE")
        self.assertEqual(self.send(), "sent")
        encoded = b"".join(data for op,data in self.peer.calls)
        self.assertIn(b"EXAMPLE=",encoded)
        self.assertNotIn(b"PRIVATE_FIXTURE",encoded)

    def test_mismatched_cli_endpoint_never_reads_or_dials(self):
        self.peer = sender.Cli("/tmp/z4g", {"Z4_MEMORY_URL":"https://other.invalid/oauth/mcp"})
        with patch.object(sender.subprocess, "run") as call:
            self.assertEqual(self.send(), "rejected")
            call.assert_not_called()
            self.mock.assert_not_called()

    def test_session_end_after_success_uses_only_deferred_handoff(self):
        with work.queue() as db:
            item = work.get(db, self.turn)
            item["model"] = dict(report="PRIVATE_TURN",outcome="done",open_questions="none")
            work.update(db, item)
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "idle")
        current = self.current()
        self.assertTrue(current["close_only"])
        self.assertNotIn("prompt", current)
        self.assertNotIn("PRIVATE_TURN", str(current))
        work.end(self.ctx,self.d,"T","SessionEnd")
        self.mock.reset_mock()
        self.peer.calls.clear()
        self.assertEqual(self.send(), "sent")
        self.assertEqual([name for name,_ in self.peer.calls], ["brief","session"])
        self.mock.assert_not_called()
        self.assertEqual(unpack(self.peer.calls)[-1][1]["outcome"], "done")
        self.assertIsNone(self.current())

    def test_partial_handoff_survives_until_the_end_without_an_explicit_outcome(self):
        with work.queue() as db:
            item = work.get(db, self.turn)
            item["model"] = dict(next_steps="Follow up")
            work.update(db, item)
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "idle")
        work.end(self.ctx, self.d, "T", "SessionEnd")
        self.assertEqual(self.send(), "sent")
        op, args = unpack(self.peer.calls)[-1]
        self.assertEqual(op, "session")
        self.assertEqual(args["next_steps"], "Follow up")
        self.assertEqual(args["outcome"], "Session ended.")

    def test_handoff_received_during_send_waits_for_end(self):
        def late(op, args):
            if op == "steps":
                with work.queue() as db:
                    item = work.get(db, self.turn)
                    item["later"] = {"open_questions": "Follow up"}
                    work.update(db, item)
        self.peer.action = late
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "idle")
        work.end(self.ctx, self.d, "T", "SessionEnd")
        self.assertEqual(self.send(), "sent")
        self.assertEqual(unpack(self.peer.calls)[-1][1]["open_questions"], "Follow up")

    def test_new_request_retires_a_waiting_close_without_closing_the_resumed_session(self):
        with work.queue() as db:
            item = work.get(db, self.turn)
            item["model"] = dict(outcome="done")
            work.update(db, item)
        self.assertEqual(self.send(), "sent")
        key, prior = self.turn, self.d
        self.start("after")
        work.end(self.ctx,prior,"T","SessionEnd")
        with work.queue() as db:
            self.assertIsNone(work.get(db, key))
        self.assertEqual(self.send(), "sent")
        self.assertNotIn("session",[name for name,_ in self.peer.calls])
