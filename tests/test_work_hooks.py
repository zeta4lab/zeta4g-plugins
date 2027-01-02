"""Launch the packaged hooks in disposable homes. The test CLI never opens a socket."""
from tests import briefing
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import fcntl
import json
import os
import re
import sqlite3
import sys
from threading import Barrier
from types import SimpleNamespace
import uuid
import subprocess
import time
import unittest

from tests.repositories import BINDING, CONTEXT, approval, prepare
from tests.work import CLIENTS, Events, rows, report_command

# This program receives the same stdin as z4g but records only operation names.
DUMMY = r'''#!/usr/bin/python3 -I
import fcntl, json, os, sys, time
from pathlib import Path

root = Path(__file__).parent
mode = (root/"mode").read_text()
args = sys.argv[2:]
assert sys.argv[1] == "memory" and "Z4_MEMORY_TOKEN" not in os.environ
url = os.environ["Z4_MEMORY_URL"]
if "--help" in args:
    sys.exit(int(mode=="unsupported" and args==["brief","--help"]))

def log(name):
    with (root/"calls").open("a") as f:
        print(name,file=f)

if args==["status"]:
    log("status")
    print(json.dumps(dict(connected=mode not in ("signed_out","refresh","other","read_only"),
                          refresh_available=mode in ("refresh","other","read_only"),
                          write=mode!="read_only", client_id="zeta4g-cli",
                          resource=url if mode!="other" else "https://else.invalid/oauth/mcp")))
    sys.exit()
if args==["brief","--stdin"]:
    assert json.load(sys.stdin)=={"repository_binding":"d"*64}
    log("brief")
    if mode=="checking":
        for _ in range(120):
            if (root/"release").exists():
                break
            time.sleep(.05)
        else:
            sys.exit(1)
    if mode=="old_server":
        print("memory v2 required", file=sys.stderr)
        sys.exit(1)
    if mode=="denied":
        print("HTTP 403", file=sys.stderr)
        sys.exit(1)
    if mode=="offline":
        print("HTTP request failed", file=sys.stderr)
        sys.exit(1)
    grant=dict(mode="personal",projects=["alpha"],repository_binding="d"*64,
        project_access=[dict(project="alpha",role="write",write_consent_required=False,autosave=False)],
        personal_autosave=dict(version=1,state="unset",revision=None,agent="cli"))
    if mode in ("off","excluded"):
        grant["personal_autosave"].update(state="disabled" if mode=="off" else "enabled",revision="a"*64)
    print(json.dumps(grant))
elif args==["--project","alpha","secret","list"]:
    log("mask")
    if mode=="no_mask":
        sys.exit(1)
    print('{"secrets":[]}')
else:
    assert args[0]=="work"
    data=json.load(sys.stdin)
    assert data["project"]=="alpha" and data["repository_binding"]=="d"*64
    with (root/"active").open("a") as f:
        try:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            log("overlap")
            sys.exit(1)
        op=args[1]
        log(op)
        if mode=="stall":
            for _ in range(120):
                if (root/"release").exists():
                    break
                time.sleep(.05)
            else:
                log("timed_out")
        if mode=="retry":
            print('{"status":"retry"}')
            sys.exit(75)
        if op=="session":
            print(json.dumps(dict(ended=True,session_id="ses-"+data["start_key"][3:])))
        else:
            print(json.dumps(dict(ok=True,complete=data.get("final",False))))
'''


def database(lab):
    return lab.home / ".local/state/zeta4g-pantry/work.sqlite3"


def execute(lab, sql, args=()):
    with closing(sqlite3.connect(database(lab))) as db, db:
        return db.execute(sql, args).fetchall()


def wait_for(predicate):
    for _ in range(160):
        if predicate():
            return
        time.sleep(.05)
    raise AssertionError("Timed out waiting for the detached test worker")


def stop(lab):
    reply = lab.event("Stop", stop_hook_active=False)
    if reply.get("decision") == "block":
        raise AssertionError("The host was blocked")


class Hooks(unittest.TestCase):
    def fixture(self, mode):
        x, c = prepare(self)
        root = x.lab.home / "fixture"
        root.mkdir()
        self.set_mode = lambda v: (root / "mode").write_text(v)
        self.set_mode(mode)
        cli = root / "z4g"
        cli.write_text(DUMMY)
        cli.chmod(0o700)
        self.calls = lambda: (root / "calls").read_text().splitlines() if (root / "calls").exists() else []
        self.release = root / "release"
        for client in (x, c):
            client.lab.env["PATH"] = f"{root}:/usr/bin:/bin"
        return x, c

    def test_late_allow_cannot_restore_a_revoked_brief(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.prompt("Synthetic grant refresh")
                lab = e.lab
                grant = dict(mode="personal", projects=["alpha"], personal_references=True,
                             personal_autosave=dict(version=1, state="unset", revision=None, agent=agent),
                             project_access=[dict(project="alpha", role="write",
                                                  write_consent_required=False, autosave=False)])
                if agent == "agy":
                    request = lab.memory("memory_brief", {})
                    reply = dict(result=json.dumps(grant), error="")
                else:
                    request = dict(tool_name="mcp__my-zeta4g__memory_brief", tool_input={},
                                   tool_use_id=str(uuid.uuid4()), mcp_server=dict(name="my-zeta4g", source="user"))
                    reply = dict(tool_response=dict(structuredContent=grant))
                self.assertEqual(lab.event("PreToolUse", **request), {"decision": "allow"} if agent == "agy" else {})
                e.projects(role="read")
                lab.event("PostToolUse", **request, **reply)
                self.assertFalse(lab.state()["memory"].get("project_write"))
                self.assertFalse(rows(lab))

    def test_one_sender_across_two_profiles_does_not_hold_stop(self):
        x, c = self.fixture("stall")
        x.work()
        c.work()
        with ThreadPoolExecutor(2) as pool:
            requests = [pool.submit(stop, client.lab) for client in (x,c)]
            try:
                wait_for(lambda: "turn" in self.calls())
                for future in requests:
                    future.result(timeout=2)
                self.assertEqual(self.calls().count("turn"), 1)
                self.assertNotIn("timed_out", self.calls())
            finally:
                self.release.touch()
        wait_for(lambda: not rows(x.lab))
        self.assertEqual(self.calls().count("turn"), 2)
        self.assertNotIn("overlap", self.calls())
        for client in (x,c):
            self.assertEqual(self.metrics(client.lab)["totals"], {"sent":1})

    def metrics(self, lab):
        return json.loads(lab.manage("doctor","--json"))["work_delivery"]

    def test_two_profiles_create_the_queue_and_close_together(self):
        clients = self.fixture("normal")
        lab = clients[0].lab
        barrier = Barrier(2, timeout=5)

        def complete(client):
            ev = client.envelope("brief", {})
            client.pre(ev, automatic=False)
            barrier.wait()
            client.post(ev, dict(approval(client), repository_binding=BINDING))
            barrier.wait()
            stop(client.lab)
            client.lab.event("SessionEnd")

        for client in clients:
            client.resolve()
        self.assertFalse(database(lab).exists())
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(complete, clients))
        wait_for(lambda: execute(lab, "SELECT sum(json_extract(body,'$.closed')) FROM receipts") == [(2,)])
        receipts = [json.loads(body) for body, in execute(lab, "SELECT body FROM receipts")]
        self.assertEqual({(r["agent"], r["session"]) for r in receipts},
                         {(c.identity["agent"], c.lab.sid) for c in clients})
        self.assertEqual(len({r["start_key"] for r in receipts}), 2)
        self.assertFalse(rows(lab))
        self.assertEqual(self.calls().count("turn"), 2)
        self.assertEqual(self.calls().count("session"), 2)
        self.assertNotIn("overlap", self.calls())

    def test_simultaneous_first_grants_retry_at_stop_after_database_lock(self):
        clients = self.fixture("normal")
        for client in clients:
            client.resolve()
        path = database(clients[0].lab)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(path)) as busy, ThreadPoolExecutor(2) as pool:
            # Both paired replies arrive before a single table can be created.
            busy.execute("BEGIN EXCLUSIVE")
            requests = [pool.submit(c.call, "brief", {}, dict(approval(c), repository_binding=BINDING))
                        for c in clients]
            for request in requests:
                self.assertNotIn("Local work report", request.result(timeout=3))
            for client in clients:
                client.call("brief", dict(project="alpha", shared=False), briefing())
                client.denied("brief", {"repository_binding": "4"*64})
            self.assertFalse(busy.execute("SELECT 1 FROM sqlite_master").fetchall())
            busy.rollback()
            requests = [pool.submit(stop, c.lab) for c in clients]
            for request in requests:
                request.result(timeout=2)
        self.assertTrue(execute(clients[0].lab, "SELECT 1 FROM sqlite_master WHERE name='pending'"))
        wait_for(lambda: not rows(clients[0].lab))
        self.assertEqual(self.calls().count("turn"), 2)
        self.assertNotIn("overlap", self.calls())
        for client in clients:
            self.assertEqual(self.metrics(client.lab)["totals"], {"sent": 1})

    def test_locked_stop_and_session_end_recover_on_next_eligible_session(self):
        clients = self.fixture("normal")
        lab = clients[0].lab
        for client in clients:
            client.work()
        original = {item["turn"]: item["start_key"] for item in rows(lab)}
        self.assertEqual(len(set(original.values())), 2)
        with closing(sqlite3.connect(database(lab))) as busy, ThreadPoolExecutor(2) as pool:
            busy.execute("BEGIN IMMEDIATE")
            requests = [pool.submit(stop, c.lab) for c in clients]
            for request in requests:
                request.result(timeout=2)
            for c in clients:
                c.lab.event("SessionEnd")
            self.assertTrue(all("end" not in item for item in rows(lab)))
            self.assertEqual(self.calls(), [])
        for client in clients:
            client.lab.sid = str(uuid.uuid4())
            client.work()
        wait_for(lambda: all(item["turn"] not in original for item in rows(lab)))
        receipts = [json.loads(body) for body, in execute(lab, "SELECT body FROM receipts")]
        self.assertEqual({r["turn"]: r["start_key"] for r in receipts}, original)
        self.assertTrue(all(r["closed"] for r in receipts))
        self.assertEqual(self.calls().count("turn"), 2)
        self.assertEqual(self.calls().count("session"), 2)
        self.assertNotIn("overlap", self.calls())
        self.assertEqual(len(rows(lab)), 2)
        self.assertTrue(all("end" not in item for item in rows(lab)))

    def test_lock_from_first_grant_through_close_requires_new_grant(self):
        x, _ = self.fixture("normal")
        lab = x.lab
        x.resolve()
        path = database(lab)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(path)) as busy:
            busy.execute("BEGIN EXCLUSIVE")
            x.call("brief", {}, dict(approval(x), repository_binding=BINDING))
            stop(lab)
            lab.event("SessionEnd")
        original = lab.sid
        lab.sid = str(uuid.uuid4())
        x.resolve()
        self.assertFalse(self.calls())
        self.assertFalse(execute(lab, "SELECT 1 FROM sqlite_master WHERE name='policy'"))
        x.call("brief", {}, dict(approval(x), repository_binding=BINDING))
        wait_for(lambda: execute(lab, "SELECT count(*) FROM receipts") == [(1,)])
        (sid, closed), = execute(lab, "SELECT json_extract(body,'$.session'),json_extract(body,'$.closed') FROM receipts")
        self.assertEqual((sid, closed), (original, 1))
        self.assertEqual(self.calls(), ["status", "brief", "mask", "turn", "session"])
        current, = rows(lab)
        self.assertEqual(current["session"], lab.sid)
        self.assertNotIn("end", current)

    def test_retry_waits_for_eligible_activity_after_due(self):
        x, _ = self.fixture("offline")
        lab = x.lab
        now = int(time.time())
        clock = lab.home / "clock"
        clock.write_text(str(now))
        # The packaged hook and its detached process share this synthetic clock.
        module = lab.plugin / "hooks/work.py"
        self.assertTrue(module.resolve().is_relative_to(lab.home))
        module.write_text(module.read_text() + """
time.time = lambda: int((HOME / "clock").read_text())
def started(event, args):
    if event == "subprocess.Popen" and any(str(a).endswith("/sender.py") for a in args[1]):
        with (HOME / "starts").open("a") as output:
            print(time.time(), file=output)
sys.addaudithook(started)
""")
        x.work()
        stop(lab)
        wait_for(lambda: execute(lab, "SELECT attempts,due,reason FROM pending") == [(1, now+2, "offline")])
        with (database(lab).parent / "sender.lock").open("a") as worker:
            fcntl.flock(worker, fcntl.LOCK_EX)
        self.set_mode("normal")
        clock.write_text(str(now+1))
        stop(lab)
        self.assertEqual(self.calls(), ["status", "brief"])
        clock.write_text(str(now+3))
        self.assertEqual(self.metrics(lab)["waiting"], {"offline": 1})
        self.assertEqual((lab.home / "starts").read_text().splitlines(), [str(now)])
        self.assertEqual(self.calls(), ["status", "brief"])
        x.work()
        wait_for(lambda: self.metrics(lab)["totals"] == {"sent": 1})
        clock.write_text(str(now+63))
        x.call("brief", {}, dict(approval(x), repository_binding=BINDING))
        self.assertEqual(self.calls(), ["status", "brief", "status", "brief", "mask", "turn"])
        self.assertEqual(len(rows(lab)), 1)
        self.assertNotIn("end", rows(lab)[0])

    def test_missing_cli_does_not_wait_and_only_one_advisory(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.lab.env["PATH"] = "/usr/bin:/bin"
                # The disposable package must not discover the developer's Homebrew fallback.
                guard = e.lab.plugin / "hooks/guard.py"
                self.assertTrue(guard.resolve().is_relative_to(e.lab.home))
                with guard.open("a") as module:
                    module.write("\nHOMEBREW = ()\n")
                e.prompt("Check first")
                first = e.projects()
                self.assertIn("Work delivery unavailable", first)
                self.assertEqual(e.stop(), {})
                self.assertNotIn("Work delivery unavailable", e.prompt("Again"))
                self.assertEqual(e.stop(), {})
                self.assertEqual(self.metrics(e.lab)["waiting"], {"cli_missing":2})

    def test_failure_diagnostics_retry_then_recover(self):
        x, _ = self.fixture("unsupported")
        lab=x.lab
        x.work()
        for mode, reason in (("unsupported","unsupported"),("signed_out","signed_out"),("other","identity"),
                             ("read_only","permission"),("old_server","unsupported"),("offline","offline"),("no_mask","masking"),
                             ("retry","offline")):
            with self.subTest(mode=mode):
                self.set_mode(mode)
                execute(lab,"UPDATE pending SET due=0,reason=NULL")
                stop(lab)
                wait_for(lambda: execute(lab,"SELECT reason FROM pending")==[(reason,)])
                self.assertEqual(self.metrics(lab)["waiting"],{reason:1})
                if mode in ("unsupported","signed_out","other","read_only"):
                    self.assertNotIn("brief",self.calls())
                if mode!="retry":
                    self.assertNotIn("turn",self.calls())
        self.set_mode("refresh")
        execute(lab,"UPDATE pending SET due=0")
        # A new request wakes older work even before the new Stop.
        x.work()
        wait_for(lambda: self.metrics(lab)["totals"] == {"sent":1})
        self.assertEqual(self.calls().count("turn"),2)
        self.assertEqual(self.metrics(lab)["totals"],{"sent":1})
        self.assertEqual(len(rows(lab)),1)

    def test_removed_binding_drops_pending_without_secret_or_work_call(self):
        x, _ = self.fixture("denied")
        x.work()
        stop(x.lab)
        wait_for(lambda: not rows(x.lab))
        self.assertEqual(self.calls(),["status","brief"])
        self.assertEqual(self.metrics(x.lab),{"waiting":{},"totals":{"binding":1}})

    def test_session_end_while_checking_projects_needs_no_later_event(self):
        _, client = self.fixture("checking")
        client.work()
        lab = client.lab
        stop(lab)
        try:
            wait_for(lambda: "brief" in self.calls())
            lab.event("SessionEnd")
        finally:
            self.release.touch()
        wait_for(lambda: not rows(lab))
        self.assertFalse(rows(lab))
        self.assertEqual(self.calls().count("turn"), 1)
        self.assertEqual(self.calls().count("session"), 1)

    def report(self, lab, turn, fields=None, *, accepted=True):
        cmd = report_command(lab.plugin / "hooks/report.py", turn, fields or {"title": "Late", "report": "Confirmed"})
        reply = subprocess.check_output(["/bin/sh", "-c", cmd], env=dict(lab.env, CODEX_THREAD_ID=lab.sid),
                                        cwd=lab.repo, text=True)
        result = lab.event("PostToolUse", tool_name="Bash", tool_input={"command":cmd}, tool_response=reply)
        self.assertEqual("Local report recorded" in str(result), accepted)

    def test_replayed_report_during_send_writes_no_supplement(self):
        client, _ = self.fixture("stall")
        lab = client.lab
        client.work()
        turn = rows(lab)[0]["turn"]
        self.report(lab, turn)
        stop(lab)
        try:
            wait_for(lambda: "turn" in self.calls())
            self.report(lab, turn)
        finally:
            self.release.touch()
        wait_for(lambda: not rows(lab))
        self.assertEqual(self.calls().count("turn"), 1)

    def test_handoff_only_after_bound_policy_and_explicit_report(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.lab.env["PATH"] = "/usr/bin:/bin"
                e.prompt("Change topics")
                notice = e.projects()
                self.assertNotIn("sessions[0]", notice)
                self.assertNotIn("handoff=true", notice)
                turn = rows(e.lab)[0]["turn"]
                e.report(turn, dict(handoff=True, outcome="Done", next_steps="Check"), ok=False)
                e.stop()
                self.assertNotIn("session_end", rows(e.lab)[0])

        for client in prepare(self):
            lab = client.lab
            lab.env["PATH"] = "/usr/bin:/bin"
            before = client.resolve()
            self.assertNotIn("sessions[0]", before)
            grant = dict(approval(client), repository_binding=BINDING)
            lab.checkpoint("begin", title="Repair search", goal="Check", plan="Run tests")
            first = client.call("brief", {}, grant)
            self.assertIn("sessions[0]", first)
            self.assertIn("handoff=true", first)
            self.assertIn("memory_brief", first)
            self.assertNotIn("sessions[0]", client.call("brief", {}, grant))
            item = rows(lab)[-1]
            event = SimpleNamespace(case=self, lab=lab, agent=item["agent"])
            for bad in (dict(handoff=True), dict(handoff=True, outcome="Done"),
                        dict(handoff=1, outcome="Done", next_steps="Check")):
                Events.report(event, item["turn"], bad, ok=False)
            fields = dict(outcome="Passed", open_questions="Follow up?")
            Events.report(event, item["turn"], fields)
            self.assertNotIn("session_end", rows(lab)[-1])
            signal = dict(fields, handoff=True)
            self.assertIn("new conversation", Events.report(event, item["turn"], signal))
            self.assertNotIn("new conversation", Events.report(event, item["turn"], signal))
            ready = rows(lab)[-1]
            self.assertTrue(ready["session_end"])
            self.assertNotIn("end", ready)
            self.assertNotEqual(lab.state()["status"], "ended")
            stop(lab)
            self.assertEqual(rows(lab)[-1]["end"]["kind"], "stop")
            client.resolve("Resume here")
            self.assertNotIn("sessions[0]", client.call("brief", {}, grant))
            current = rows(lab)[-1]
            self.assertNotEqual(current["turn"], item["turn"])
            self.assertEqual(current["start_key"], item["start_key"])
            Events.report(event, item["turn"], signal, ok=False)
            self.assertNotIn("session_end", current)
            self.assertNotIn("new conversation", Events.report(event, current["turn"], signal))

    def test_changed_goal_moves_once_between_real_package_hooks(self):
        for index in (1, 0):
            clients = self.fixture("ok")
            source, target = clients[index], clients[1 - index]
            with self.subTest(source=source.identity["agent"]):
                lab = source.lab
                lab.sid = str(uuid.uuid4())
                source.work()
                stop(lab)
                wait_for(lambda: not rows(lab))
                goal = 'Design the next export.\nKeep "β" unchanged.'
                source.resolve(goal)
                lab.checkpoint("pivot", title="Export", goal="A summary only", plan="Hand off")
                source.call("brief", {}, dict(approval(source), repository_binding=BINDING))
                item, = rows(lab)
                signal = dict(handoff=True, outcome="Previous tests passed", next_steps="Read specs",
                              open_questions="Which format?")
                event = SimpleNamespace(case=self, lab=lab, agent=item["agent"])
                notice = Events.report(event, item["turn"], signal)
                self.assertNotIn(goal, notice)
                self.assertRegex(notice, r"pc-[a-f0-9]{20}")
                token = re.search(r"pc-[a-f0-9]{20}", notice)[0]
                self.assertNotIn(token, Events.report(event, item["turn"], signal))
                lab.event("Stop", stop_hook_active=False, prompt=goal)
                wait_for(lambda: not rows(lab))

                def receive(prompt):
                    target.lab.sid = str(uuid.uuid4())
                    target.resolve(prompt)
                    target.lab.checkpoint("begin", title="Resume", goal="Verify", plan="Read")
                    listing = target.call("brief", {}, dict(approval(target), repository_binding=BINDING))
                    self.assertNotIn("Previous tests passed", listing)
                    other = dict(id="ses-" + "f"*32, handoff=dict(outcome="Other device"))
                    response = target.call("brief", CONTEXT, briefing(sessions=[other]))
                    repeated = target.call("brief", CONTEXT, briefing())
                    self.assertNotIn("Previous tests passed", repeated)
                    self.assertNotIn("No confirmed Pantry continuation", repeated)
                    self.assertNotIn("Previous tests passed", str(target.lab.state()))
                    self.assertNotIn("Previous tests passed", target.last_notice)
                    received, = rows(lab)
                    self.assertNotEqual(received["start_key"], item["start_key"])
                    if "Previous tests passed" in response:
                        self.assertEqual(received["pickup_from"], "ses-" + item["start_key"][3:] + "/" + item["turn"])
                    else:
                        self.assertNotIn("pickup_from", received)
                    stop(target.lab)
                    wait_for(lambda: not rows(lab))
                    return response

                self.assertNotIn("Previous tests passed", receive("Separate question"))
                target.resolve("이어서")
                listing = target.call("brief", {}, dict(approval(target), repository_binding=BINDING))
                self.assertNotIn("matched Pantry continuation", listing)
                self.assertNotIn("Previous tests passed", target.call("brief", CONTEXT, briefing()))
                stop(target.lab)
                wait_for(lambda: not rows(lab))
                got = receive("이어서" if index else token)
                for value in (json.dumps(goal, ensure_ascii=False), token, "Previous tests passed",
                              "Read specs", "Which format?", "ses-" + item["start_key"][3:]):
                    self.assertEqual(got.count(value), 1, got)
                self.assertNotIn("Other device", got)
                self.assertNotIn("A summary only", got)
                self.assertNotIn("Previous tests passed", receive(token))
                self.assertNotIn("Previous tests passed", str(execute(lab, "SELECT body FROM receipts")))

    def test_declared_end_and_late_report_use_the_original_turn(self):
        x, _ = self.fixture("ok")
        lab = x.lab
        x.work()
        turn = rows(lab)[0]["turn"]
        stop(lab)
        wait_for(lambda: not rows(lab))
        for _ in range(2):
            self.report(lab, turn)
            wait_for(lambda: not rows(lab))
        self.assertEqual(self.calls().count("turn"),2)
        self.assertNotIn("Confirmed",str(execute(lab,"SELECT body FROM receipts")))
        before = self.calls()
        self.report(lab, turn, {"previous_quality": "accepted"}, accepted=False)
        self.assertFalse(rows(lab))
        self.report(lab, turn, {"next_steps": "Follow up"})
        self.assertEqual(self.metrics(lab)["waiting"], {"session_end": 1})
        self.assertEqual(self.calls(), before)
        lab.event("SessionEnd")
        wait_for(lambda: not rows(lab))
        self.assertEqual(self.calls().count("session"),1)

    def test_report_while_checking_projects_needs_no_later_event(self):
        client, _ = self.fixture("checking")
        client.work()
        lab = client.lab
        turn = rows(lab)[0]["turn"]
        stop(lab)
        try:
            wait_for(lambda: "brief" in self.calls())
            self.report(lab, turn)
        finally:
            self.release.touch()
        wait_for(lambda: not rows(lab))
        self.assertEqual(self.calls().count("turn"), 1)
        proof, = execute(lab, "SELECT body FROM receipts")
        self.assertIn("report", json.loads(proof[0])["filled"])

    def test_pathless_first_request_needs_registration_and_the_same_native_input(self):
        for x in prepare(self):
            with self.subTest(agent=x.identity["agent"]):
                lab = x.lab
                lab.env["PATH"] = "/usr/bin:/bin"
                text = "PRIVATE first pathless"
                notice = x.resolve(text)
                self.assertNotIn(text, str(lab.state()))
                self.assertFalse(rows(lab))
                hint = x.call("brief", {}, dict(approval(x), repository_binding=BINDING))
                turn = rows(lab)[0]["turn"]
                self.assertIn("report.py", notice + hint)
                self.assertIn(turn + " <<'JSON'", notice + hint)
                self.assertNotIn("prompt", rows(lab)[0])
                lab.event("UserPromptSubmit", prompt="A different prompt")
                self.assertNotIn("prompt", rows(lab)[0])
                lab.event("UserPromptSubmit", prompt=text)
                self.assertEqual(len(rows(lab)), 1)
                self.assertEqual(rows(lab)[0]["prompt"], text)
                lab.event("UserPromptSubmit", prompt="Do not save.")
                self.assertFalse(rows(lab))
                self.assertTrue(lab.state()["no_save"])
                lab.event("UserPromptSubmit", prompt=text)
                stop(lab)
                self.assertFalse(rows(lab))

    def test_verified_native_prompt_on_stop_only_fills_an_open_turn(self):
        for agent in ("codex", "claude"):
            with self.subTest(agent=agent):
                e = Events(self, agent)
                prompt = "PRIVATE echoed by host"
                e.prompt(prompt, path=False)
                e.projects()
                e.stop(prompt=prompt)
                e.stop(prompt="other")
                item, = rows(e.lab)
                self.assertEqual(item["prompt"], prompt)
                self.assertNotIn(prompt, str(e.lab.state()))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux synthetic process name")
    def test_agy_end_requires_an_idle_turn_and_a_departed_host(self):
        e = Events(self, "agy")
        lab = e.lab
        lab.env["PATH"] = "/usr/bin:/bin"
        # A temporary shell called agy is the parent of the declared hook, never a live host.
        wrapper = lab.home / "agy"
        wrapper.write_text('#!/bin/sh\necho $$ > "$HOME/test-pid"\n"$@"\nexit $?\n')
        wrapper.chmod(0o700)
        original = lab.run
        lab.run = lambda *args, **kw: original(str(wrapper), *args, **kw)
        e.prompt("First")
        lab.run = original
        e.projects()
        item, = rows(lab)
        dead = int((lab.home / "test-pid").read_text())
        self.assertEqual(item["host_pid"], dead)
        e.stop(fullyIdle=False)
        self.assertNotIn("end", rows(lab)[0])
        e.stop()
        self.assertNotIn("session_end", rows(lab)[0])
        for pid in (None, os.getpid(), dead):
            execute(lab, "UPDATE heads SET marker=json_set(marker,'$.host_pid',?) WHERE start_key=?",
                    (pid, item["start_key"]))
            lab.sid = str(uuid.uuid4())
            e.prompt("Other session")
            self.assertEqual(rows(lab)[0].get("session_end", False), pid == dead)

    def test_late_end_does_not_revoke_a_newer_repository_turn(self):
        for x in prepare(self):
            with self.subTest(agent=x.identity["agent"]):
                lab = x.lab
                lab.env["PATH"] = "/usr/bin:/bin"
                x.work()
                previous = rows(lab)[-1]["native"]
                x.work()
                field = "turn_id" if x.x else "prompt_id"
                lab.event("SessionEnd", **{field: previous})
                old, new = [r for r in rows(lab) if r["agent"] == x.identity["agent"]]
                self.assertEqual(old["end"]["kind"], "SessionEnd")
                self.assertNotIn("end", new)
                self.assertNotEqual(lab.state()["status"], "ended")
                x.call("brief", dict(project="alpha", shared=False), briefing())
                stop(lab)
                self.assertEqual(rows(lab)[-1]["end"]["kind"], "stop")
