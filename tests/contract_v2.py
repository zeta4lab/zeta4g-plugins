"""Opt-in contract. Use python3 -B -m tests.contract_v2 --current or --v2."""
from hashlib import sha256
import json
from pathlib import Path
import re
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

from tests import test_knowledge as knowledge
from tests import test_sender as delivery
from tests.work import CLIENTS, Events, rows

V2 = "--v2" in sys.argv
LISTING = "brief" if V2 else "projects"
sender, work = delivery.sender, delivery.work


class Queue(unittest.TestCase):
    """Start at the saved 3bdeb26 cursor. Resolve only the disposable test registration."""

    def setUp(self):
        self.lab = delivery.Delivery()
        self.addCleanup(self.lab.doCleanups)
        self.lab.setUp()
        fixture = Path(__file__).with_name("fixtures") / "pantry-070-pending.json"
        data = json.loads(fixture.read_bytes())
        self.job = data["pending"]
        self.item = self.job["body"]
        ctx = self.lab.ctx
        self.assertEqual(self.item.pop("root"), "$CHECKOUT")
        self.item["root"] = str(ctx.root)
        self.assertEqual(data["policy"].pop("checkout"), "$CHECKOUT_SHA256")
        data["policy"]["checkout"] = delivery.digest(str(ctx.root))
        # Replace the entire synthetic setup. Do not regenerate keys, packets or cursor.
        with work.queue() as db:
            db.execute("DELETE FROM pending")
            db.execute("DELETE FROM heads")
            db.execute("DELETE FROM policy")
            db.execute("INSERT INTO policy VALUES (:target,:profile,:checkout,:inherited_from,:registration)",
                       data["policy"])
            db.execute("INSERT INTO heads VALUES (:start_key,:target,:created,:marker)",
                       dict(data["heads"], marker=work.encode(data["heads"]["marker"])))
            db.execute("INSERT INTO pending VALUES (:turn,:target,:start_key,:created,:body,"
                       ":attempts,:due,:position,:batch,:reason)", dict(self.job, body=work.encode(self.item)))
        self.assertNotIn("subject_hash", self.item)
        self.assertEqual(work.session(ctx), self.item["start_key"])
        self.assertEqual(self.lab.current(), self.item)
        self.lab.mock.return_value = data["capture"]
        self.step_hash = data["steps_sha256"]
        self.calls = []
        self.access = delivery.grant()
        self.code = 0
        self.lab.now = self.job["due"]

    def run_cli(self, args, data=b""):
        self.calls.append((args, data))
        code = 0
        if args in (["projects", "--stdin"], ["brief", "--stdin"]):
            self.assertEqual(json.loads(data), {"repository_binding": self.item["repository_binding"]})
            result = self.access
        elif args == ["--project", self.item["project"], "secret", "list"]:
            result = dict(secrets=[])
        else:
            self.assertEqual(args[0], "work", "policy command changed")
            message = json.loads(data)
            for key in ("agent", "device", "project", "start_key", "repository_binding"):
                self.assertEqual(message[key], self.item[key])
            if args[1] != "session":
                self.assertEqual(message["turn"], self.job["turn"])
            if args[1] == "steps":
                self.assertEqual(sha256(data).hexdigest(), self.step_hash)
                self.assertTrue(message["final"])
                self.assertEqual([r["order"] for r in message["steps"]], [0, 1, 2])
            code = self.code
            if code:
                result = dict(status="retry" if code == 75 else "rejected")
            else:
                result = dict(episode="mem-"+"1"*32, complete=True)
            if args[1] == "session":
                self.assertNotIn("turn", message)
                result = dict(session_id="ses-"+"1"*32, ended=True)
        return SimpleNamespace(returncode=code, stdout=work.encode(result).encode(), stderr=b"")

    def send(self):
        # Start a new CLI adapter for every claim, with no real process, token or host.
        peer = sender.Cli("/fixture/z4g", {"Z4_MEMORY_URL": self.lab.ctx.url})
        with patch.object(peer, "run", self.run_cli):
            return sender.send_one(peer, clock=lambda: self.lab.now)

    def test_frozen_75_replay_and_late_end(self):
        self.lab.now -= 1
        self.assertEqual(self.send(), "idle")
        self.assertFalse(self.calls)
        self.lab.now += 1
        self.code = 75
        self.assertEqual(self.send(), "retry")
        with work.queue(read=True) as db:
            self.assertEqual(db.execute("SELECT batch,position,attempts FROM pending").fetchall(),
                             [(self.job["batch"], 1, 2)])
        self.lab.now += 4
        self.code = 0
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.calls[2], self.calls[5])
        self.assertIsNone(self.lab.current())
        for _ in range(2):
            with work.queue() as db:
                work.finish_session(db, self.job["turn"], self.job["target"])
        self.assertEqual(self.send(), "sent")
        self.assertEqual(self.send(), "idle")
        check = [[LISTING, "--stdin"], ["--project", "alpha", "secret", "list"]]
        self.assertEqual([a for a, _ in self.calls], check + [["work", "steps"]] + check +
                         [["work", "steps"], ["work", "turn"]] + check + [["work", "session"]])

    def test_revoked_before_capture(self):
        self.access["repository_binding"] = "a"*64
        self.assertEqual(self.send(), "rejected")
        self.lab.mock.assert_not_called()
        self.assertEqual([a for a, _ in self.calls], [[LISTING, "--stdin"]])
        self.assertIsNone(self.lab.current())

    def test_deferred_ack_advances_only_the_confirmed_packet(self):
        # 3bdeb26 can leave an ack file if a second SQLite writer holds the lock.
        cursor = {k: self.job[k] for k in ("target", "turn", "position", "batch", "created")}
        for note, expected in ((dict(cursor, batch="b"*64, confirmed=True), 1),
                               (dict(cursor, confirmed=False), 1),
                               (dict(cursor, confirmed=True), 2),
                               (dict(cursor, confirmed=True), 2)):
            work.defer(note)
            self.assertTrue(work.pending_file(note).is_file())
            with work.queue(recover=True) as db:
                self.assertEqual(db.execute("SELECT position FROM pending").fetchall(), [(expected,)])
            self.assertFalse(work.pending_file(note).exists())
        self.assertEqual(self.send(), "sent")
        self.assertEqual([a[1] for a, _ in self.calls if a[0] == "work"], ["turn"])

    def test_changed_batch_before_retry(self):
        self.lab.mock.return_value["steps"][0]["content"] = "changed"
        self.assertEqual(self.send(), "rejected")
        self.assertFalse(any(a[0] == "work" for a, _ in self.calls))
        self.assertIsNone(self.lab.current())

    def test_refusal_does_not_replay(self):
        self.code = 1
        self.assertEqual(self.send(), "rejected")
        self.assertEqual(self.calls[-1][0], ["work", "steps"])
        self.assertIsNone(self.lab.current())

    def test_seven_day_expiry(self):
        self.assertEqual(work.MAX_AGE, 7*86400)
        self.lab.now = self.job["created"] + 7*86400
        self.assertEqual(self.send(), "idle")
        self.assertFalse(self.calls)
        self.assertIsNone(self.lab.current())


class Native(unittest.TestCase):
    call = knowledge.Knowledge.call

    def test_codex_dispatch_is_not_an_approval(self):
        root = Path(__file__).resolve().parents[1] / "plugins/codex/zeta4g-pantry"
        hooks = json.loads((root / "hooks/hooks.json").read_bytes())["hooks"]

        def matches(phase, op):
            name = "mcp__my-zeta4g__memory_" + op
            return any(re.fullmatch(group["matcher"], name) for group in hooks[phase])

        # Pre/post must still handle calls omitted from the narrower permission matcher.
        for op in ("get", "save", "link", "work_turn", "work_export", "secret_get"):
            self.assertTrue(matches("PreToolUse", op) and matches("PostToolUse", op))
        for op in ("work_turn", "work_export", "secret_get", "link", "supersede"):
            self.assertFalse(matches("PermissionRequest", op))
        self.assertTrue(matches("PermissionRequest", "get"))
        self.assertEqual(matches("PermissionRequest", "update"), not V2)
        self.assertEqual(matches("PermissionRequest", "revise"), V2)
        if V2:
            for op in ("session_start", "session_end", "projects", "context"):
                self.assertFalse(matches("PermissionRequest", op))

    def test_model_never_uploads_or_exports(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                events = Events(self, agent)
                events.prompt("Fixture check")
                for op in ("work_turn", "work_steps", "work_review", "work_session", "work_export",
                           "secret_set", "secret_delete", "secret_list", "secret_get", "supersede"):
                    self.call(events, op, dict(project="alpha"), deny=True)
                self.assertFalse(rows(events.lab))

    def test_boundaries_and_exact_readback(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.prompt("Synthetic contract")
                policy = delivery.grant(agent=agent, binding=None)
                self.call(e, LISTING, {}, policy)
                self.call(e, "projects" if V2 else "brief", {}, deny=True)
                [item] = rows(e.lab)
                project = dict(project="alpha")
                own = dict(project, shared=False)
                context = "brief" if V2 else "context"
                self.call(e, context, dict(own, project="other"), deny=True)
                self.call(e, context, dict(own, shared=True), deny=True)
                stats = dict(project, memories=0, active=0, active_by_type={}, sessions=0)
                self.call(e, context, own, dict(memories=[], sessions=[], artifacts=[], stats=stats))
                self.call(e, "search", dict(own, query="fixture"), {"memories": []})
                if V2:
                    for tool in ("context", "stats", "by_pr", "session_start", "session_end", "update"):
                        self.call(e, tool, project, deny=True)
                    trace = dict(project, depth=1, relations=["REFERENCES"], shared_only=False)
                    trace["from"] = dict(artifact="pr:71")
                    self.call(e, "trace", trace, dict(paths=[], has_more=False))
                    self.call(e, "review", own, dict(items=[]))
                else:
                    self.call(e, "stats", project, stats)
                    self.call(e, "by_pr", dict(project, pr_number=71, shared_only=False),
                              dict(artifact_id="pr:alpha:71", memories=[], has_more=False))

                sid, mid = knowledge.SID, knowledge.MID
                body = dict(project, agent=agent, device=item["device"], scope="personal", type="decision",
                            title="Knowledge", content="Verified by the fixture")
                save = dict(body, request_id="chosen", start_key=item["start_key"])
                if V2:
                    self.call(e, "save", save, deny=True)
                    body["basis"] = save["basis"] = "verified"
                else:
                    self.call(e, "save", dict(save, basis="verified"), deny=True)
                self.call(e, "save", save, dict(session_id=sid, id=mid, duplicate=False, similar=[]))
                query = dict(project, ids=[mid]) if V2 else dict(project, id=mid)
                other = dict(project, id=mid) if V2 else dict(project, ids=[mid])
                self.call(e, "get", other, deny=True)
                if V2:
                    self.call(e, "get", dict(project, ids=[mid, "mem-"+"3"*32]), deny=True)
                entry = dict(memory=dict(body, id=mid, status="active"),
                             links=[dict(relation="IN_SESSION", direction="out", target=sid)])
                self.call(e, "get", query, {"items": [entry]} if V2 else entry)
                self.assertEqual(e.lab.state()["memory"]["verified"], mid)
                e.report(item["turn"], {"derived": [mid]})
                self.assertEqual(rows(e.lab)[0]["model"], {"derived": [mid]})
                self.verify_link_and_revision(e, item, entry, query)

    def verify_link_and_revision(self, events, item, entry, query):
        mid = entry["memory"]["id"]
        project = item["project"]
        target = dict(artifact="pr:71")
        link = dict(project=project, id=mid)
        if V2:
            self.call(events, "link", dict(link, relation="DERIVED_FROM", target=target), deny=True)
            link.update(relation="REFERENCES", target=target)
        else:
            link.update(refs=["pr:71"])
        self.call(events, "link", link, dict(id=mid))
        self.assertIn("pending_save", events.lab.state())
        entry["links"].append(dict(direction="out", relation="REFERENCES", target=f"pr:{project}:71"))
        self.call(events, "get", query, {"items": [entry]} if V2 else entry)
        self.assertNotIn("pending_save", events.lab.state())
        new = "mem-"+"4"*32
        edit = dict(project=project, agent=events.agent, device=item["device"], id=mid,
                    request_id="revision", title="Corrected")
        if V2:
            self.call(events, "revise", dict(edit, action="replace"), deny=True)
            edit.update(action="edit")
        self.call(events, "revise" if V2 else "update", edit, dict(id=new))
        self.assertIn("pending_save", events.lab.state())
        revised = dict(memory=dict(entry["memory"], id=new, title="Corrected"),
                       links=entry["links"] + [dict(direction="out", relation="SUPERSEDES", target=mid)])
        read = dict(project=project, ids=[new]) if V2 else dict(project=project, id=new)
        self.call(events, "get", read, {"items": [revised]} if V2 else revised)
        self.assertNotIn("pending_save", events.lab.state())


if __name__ == "__main__":
    if sys.argv[1:] not in (["--current"], ["--v2"]):
        raise SystemExit("Choose --current or --v2")
    unittest.main(argv=sys.argv[:1], verbosity=2)
