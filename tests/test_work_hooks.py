"""Launch the packaged hooks in disposable homes. The test CLI never opens a socket."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
import sqlite3
import sys
import uuid
import subprocess
import time
import unittest

from tests.repositories import BINDING, approval, prepare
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
    sys.exit(int(mode=="unsupported"))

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
if args==["projects","--stdin"]:
    assert json.load(sys.stdin)=={"repository_binding":"d"*64}
    log("projects")
    if mode=="checking":
        for _ in range(120):
            if (root/"release").exists():
                break
            time.sleep(.05)
        else:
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

    def test_missing_cli_does_not_wait_and_only_one_advisory(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self,agent)
                e.lab.env["PATH"] = "/usr/bin:/bin"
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
                             ("read_only","permission"),("offline","offline"),("no_mask","masking"),
                             ("retry","offline")):
            with self.subTest(mode=mode):
                self.set_mode(mode)
                execute(lab,"UPDATE pending SET due=0,reason=NULL")
                stop(lab)
                wait_for(lambda: execute(lab,"SELECT reason FROM pending")==[(reason,)])
                self.assertEqual(self.metrics(lab)["waiting"],{reason:1})
                if mode in ("unsupported","signed_out","other","read_only"):
                    self.assertNotIn("projects",self.calls())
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
        self.assertEqual(self.calls(),["status","projects"])
        self.assertEqual(self.metrics(x.lab),{"waiting":{},"totals":{"binding":1}})

    def test_session_end_while_checking_projects_needs_no_later_event(self):
        _, client = self.fixture("checking")
        client.work()
        lab = client.lab
        stop(lab)
        try:
            wait_for(lambda: "projects" in self.calls())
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
            wait_for(lambda: "projects" in self.calls())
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
                hint = x.call("projects", {}, dict(approval(x), repository_binding=BINDING))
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
                x.call("context", dict(project="alpha", shared=False), dict(memories=[]))
                stop(lab)
                self.assertEqual(rows(lab)[-1]["end"]["kind"], "stop")
