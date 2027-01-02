"""Check the same queue and report contract through all three packaged hooks."""
from contextlib import closing
import json
import os
import sqlite3
import subprocess
import time
import unittest
import uuid

from tests.work import CLIENTS, Events, rows


class Work(unittest.TestCase):
    def test_all_registered_requests_share_one_path_and_sync_no_bodies(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                first = e.start()
                self.assertRegex(first["start_key"], "^zs-[a-f0-9]{32}$")
                self.assertRegex(first["turn"], "^zt-[a-f0-9]{32}$")
                self.assertEqual(first["begin"], {})
                self.assertNotIn("prompt", first)
                self.assertNotIn("model", first)
                self.assertEqual(e.stop(), {})
                self.assertEqual(e.database.stat().st_mode & 0o777, 0o600)
                self.assertEqual(e.folder.stat().st_mode & 0o777, 0o700)
                for sentence in ("왜?", "Review", "ok", "ok", "PRIVATE prompt"):
                    self.assertIn("Local work report", e.prompt(sentence))
                    e.prompt(sentence, new=False)
                    self.assertEqual(e.stop(), {})
                    self.assertEqual(e.stop(), {})
                items = rows(e.lab)
                self.assertEqual(len(items), 6)
                self.assertEqual(len({r["turn"] for r in items}), 6)
                self.assertEqual({r["start_key"] for r in items}, {first["start_key"]})
                self.assertTrue(all("end" in item for item in items))
                self.assertNotIn("PRIVATE", str(items) + str(e.lab.state()))
                self.assertNotIn("automatic_save", e.lab.state())

    def test_policy_precedes_file_access_and_rejection_revokes_pending(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                audit = e.audit()
                e.prompt("Review")
                e.projects(paired=False)
                self.assertFalse(e.database.exists())
                for parameters in (dict(state="disabled"), dict(state="enabled", excluded=True), dict(actor="other"),
                                   dict(role="read"), dict(personal_autosave={}), dict(repository_binding="b" * 64)):
                    e.prompt("yes")
                    e.projects(**parameters)
                    self.assertEqual(rows(e.lab), [])
                self.assertFalse(audit.exists())
                e.prompt("Review")
                e.projects("enabled")
                self.assertEqual(len(rows(e.lab)), 1)
                self.assertEqual(audit.read_text().splitlines(), ["stat"])
                e.projects("disabled")
                self.assertEqual(rows(e.lab), [])
                self.assertEqual(e.stop(), {})
                e.prompt("다음")
                self.assertEqual(rows(e.lab), [])
                self.assertEqual(audit.read_text().splitlines(), ["stat"])

    def test_changed_scope_revokes_cached_access_on_paired_response(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.projects(mode="shared")
                self.assertEqual(rows(e.lab), [])
                e.prompt("new request")
                self.assertEqual(rows(e.lab), [])

    def test_explicit_refusal_on_redelivery_cancels_only_that_turn(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                first = e.start()
                e.stop()
                e.prompt("Read-only review.")
                a, b = rows(e.lab)
                self.assertEqual(first["turn"], a["turn"])
                e.prompt("Read-only review. 저장은 하지 마", new=False)
                e.stop()
                self.assertEqual(rows(e.lab), [a])
                e.report(b["turn"], {"title": "Late"}, ok=False)
                with closing(sqlite3.connect(e.database)) as db:
                    marker = json.loads(db.execute("SELECT marker FROM heads").fetchone()[0])
                    self.assertEqual(marker["turn"], a["turn"])
                e.prompt("Continue")
                self.assertNotIn("previous", rows(e.lab)[1])

    def test_opt_out_breaks_the_previous_quality_link(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.stop()
                e.prompt("Do not save")
                e.stop()
                e.prompt("Continue")
                self.assertNotIn("previous", rows(e.lab)[1])

    def test_idle_replay_after_delivery_is_still_the_same_request(self):
        e = Events(self, "agy")
        e.start()
        e.path.write_text("synthetic response\n")
        e.stop()
        with closing(sqlite3.connect(e.database)) as db:
            db.execute("DELETE FROM pending")
            db.commit()
        self.assertFalse(e.lab.invoke(transcriptPath=str(e.path)))
        self.assertEqual(rows(e.lab), [])

    def test_agy_ps_fallback_waits_for_a_queued_idle_turn(self):
        e = Events(self, "agy")
        # Exercise the no-procfs branch on Linux too, without querying real processes.
        entry = e.lab.plugin / "hooks/run.py"
        self.assertTrue(entry.resolve().is_relative_to(e.lab.home))
        entry.write_text('''import os
import subprocess
from pathlib import Path
exists = Path.exists
Path.exists = lambda path: str(path) != "/proc/self/stat" and exists(path)
check_output = subprocess.check_output
def ps(argv, **kwargs):
    if argv[0] != "/bin/ps":
        return check_output(argv, **kwargs)
    with (Path.home() / "probes").open("a") as log:
        print(os.getppid(), file=log)
    assert argv == ["/bin/ps", "-p", str(os.getppid()), "-o", "ppid=,comm="]
    return "1 /fixture/agy"
subprocess.check_output = ps
''' + entry.read_text())
        probes = e.lab.home / "probes"
        e.prompt("Review")
        e.projects("disabled")
        e.stop()
        e.prompt("Do not save")
        e.stop()
        e.start()
        e.stop(fullyIdle=False)
        self.assertFalse(probes.exists())
        e.stop()
        e.stop()
        item, = rows(e.lab)
        self.assertEqual(probes.read_text().splitlines(), [str(item["host_pid"])])
        with closing(sqlite3.connect(e.database)) as db:
            marker = json.loads(db.execute("SELECT marker FROM heads").fetchone()[0])
        self.assertEqual(marker["host_pid"], item["host_pid"])

    def test_changed_connection_drops_the_old_target_before_the_next_prompt(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.stop()
                lab = e.lab
                other = "https://second.example.invalid/oauth/mcp"
                if agent == "codex":
                    lab.config.write_text(lab.config.read_text().replace("memory.example.invalid", "second.example.invalid"))
                else:
                    lab.oauth(other)
                self.assertIn("handoff", e.prompt("Continue locally"))
                self.assertEqual(rows(lab), [])
                self.assertEqual(e.stop(), {})

    def test_explicit_memory_limits_survive_removing_the_prompt_classifier(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.stop()
                audit = e.audit()
                for text in ("메모리 쓰지 말고 버그 고쳐줘", "메모리는 사용해 주지 마", "메모리 조회는 하지 마",
                             "No memory for this request"):
                    e.prompt(text)
                    self.assertTrue(e.lab.state()["local"], text)
                    self.assertNotIn("work", e.lab.state())
                    e.stop()
                for text in ("메모리에 쓰지 마", "기록을 남기지 마", "Don't write to memory",
                             "읽기 전용으로 분석해줘", "읽기 전용 모드로 분석해줘",
                             "읽기 전용 모드에서 확인해줘", "읽기 전용 모드를 유지하고 분석해줘",
                             "Debug the login error in read-only mode"):
                    e.prompt(text)
                    self.assertTrue(e.lab.state()["no_save"], text)
                    self.assertNotIn("work", e.lab.state())
                    e.stop()
                self.assertFalse(audit.exists())
                self.assertEqual(len(rows(e.lab)), 1)
                for text in ("읽기 전용 모드에서 발생하는 버그를 고쳐줘", "저장해 주지 않는 버그를 고쳐줘",
                             "Implement the cache without memory leaks", "Fix the read-only mode bug"):
                    self.assertIn("Local work report", e.prompt(text))
                    e.stop()
                self.assertEqual(len(rows(e.lab)), 5)

    def test_refusal_local_opt_out_and_children_never_queue(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.stop()
                audit = e.audit()
                # A previous eligible item may still be ready when the user opts out.
                cli = e.lab.home / "z4g"
                cli.write_text("#!/bin/sh\nexit 1\n")
                cli.chmod(0o700)
                # Shadow only z4g. The host's system Python may not run these hooks.
                path = e.lab.env["PATH"]
                e.lab.env["PATH"] = str(e.lab.home) + os.pathsep + path
                for prompt in ("저장하지 마", "로컬에서만 해", "Do not save", "Local only", "기록 금지",
                               "No memory please.", "메모리 읽기 전용", "로컬 전용", "저장 거부", "No storage"):
                    self.assertNotIn("Local work report", e.prompt(prompt))
                    state = e.lab.state()
                    self.assertNotIn("work", state)
                    self.assertTrue(state["active"] and state["no_save"], prompt)
                    self.assertEqual(e.stop(), {})
                e.prompt("Parent", child=True)
                self.assertEqual(len(rows(e.lab)), 1)
                self.assertNotIn("Local work report", e.prompt("Child", child=True))
                self.assertFalse(audit.exists())
                e.lab.env["PATH"] = path
                e.lab.manage("autosave", "--disable", "--apply")
                self.assertEqual(rows(e.lab), [])
                e.prompt("ok")
                self.assertEqual(rows(e.lab), [])
                self.assertFalse(audit.exists())
                e.lab.manage("autosave", "--inherit")
                self.assertNotIn("Local work report", e.projects())
                self.assertEqual(rows(e.lab), [])
                e.lab.manage("autosave", "--inherit", "--apply")
                e.prompt("New task")
                self.assertEqual(rows(e.lab), [])
                self.assertIn("Local work report", e.projects())
                self.assertEqual(len(rows(e.lab)), 1)

    def test_unregistered_local_and_shared_do_not_create_a_queue(self):
        for agent in CLIENTS:
            for scope in (None, "local", "shared"):
                with self.subTest(agent=agent, scope=scope):
                    e = Events(self, agent, scope)
                    self.assertNotIn("Local work report", e.prompt("Explain"))
                    self.assertNotIn("block", str(e.stop()))
                    self.assertFalse(e.database.exists())

    def test_stop_and_late_model_reports_are_independent_and_immutable(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                first = e.start()
                e.report(first["turn"], dict(request="PRIVATE goal"), replace=dict(request="changed"), ok=False)
                self.assertNotIn("model", rows(e.lab)[0])
                e.report(first["turn"], dict(request="PRIVATE goal", acceptance="test"))
                e.path.write_text("PRIVATE transcript\n")
                e.stop()
                e.prompt("다음")
                e.report(first["turn"], dict(title="제목", report="PRIVATE report", result="done", checks="ok",
                                             verification="passed"))
                e.report(first["turn"], dict(title="제목"))
                e.report(first["turn"], dict(title="Changed", outcome="conflict"), ok=False)
                e.report(first["turn"], dict(prompt="PRIVATE"), ok=False)
                e.report(first["turn"], dict(outcome="no"), sid=str(uuid.uuid4()), ok=False)
                e.report(first["turn"], dict(outcome="no"), cwd=e.lab.home, ok=False)
                nested = e.lab.repo / "nested"
                subprocess.run(["/usr/bin/git", "init", "-q", str(nested)], check=True, env=e.lab.env)
                e.report(first["turn"], dict(outcome="no"), cwd=nested, ok=False)
                e.report(first["turn"], dict(request="x" * 65537), ok=False)
                e.report(first["turn"], dict(title="bad\0"), ok=False)
                a, b = rows(e.lab)
                self.assertEqual(a["end"]["mark"]["size"], e.path.stat().st_size)
                self.assertEqual(a["model"]["title"], "제목")
                self.assertNotIn("outcome", a["model"])
                self.assertNotIn("PRIVATE transcript", str(a))
                self.assertNotIn("model", b)
                self.assertNotIn("PRIVATE", str(e.lab.state()))
                e.report(b["turn"], dict(previous_quality="corrected"))
                self.assertEqual(rows(e.lab)[1]["model"], {"previous_quality": "corrected"})

    def test_ephemeral_fallback_only_at_start_and_after_verified_policy(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.stop()
                e.prompt("PRIVATE fallback", path=False)
                e.stop()
                a, b = rows(e.lab)
                self.assertNotIn("prompt", a)
                self.assertEqual(b["prompt"], "PRIVATE fallback")
                self.assertEqual(b["capture"], "summary")
                self.assertNotIn("PRIVATE fallback", str(e.lab.state()))

    def test_first_turn_without_path_uses_only_verified_native_redelivery(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                prompt = "PRIVATE first"
                e.prompt(prompt, path=False)
                self.assertFalse(e.database.exists())
                self.assertNotIn(prompt, str(e.lab.state()))
                e.projects()
                first, = rows(e.lab)
                if agent == "agy":
                    self.assertEqual(first["prompt"], prompt)
                else:
                    self.assertNotIn("prompt", first)
                    e.prompt("unrelated", path=False, new=False)
                    self.assertNotIn("prompt", rows(e.lab)[0])
                    e.prompt(prompt, path=False, new=False)
                    self.assertEqual(rows(e.lab)[0]["prompt"], prompt)
                e.stop()
                e.prompt("other", path=False)
                second = rows(e.lab)[1]
                self.assertEqual(second["previous"]["turn"], first["turn"])
                self.assertNotIn(prompt, str(second))
                e.projects("disabled")
                self.assertEqual(rows(e.lab), [])
                with closing(sqlite3.connect(e.database)) as db:
                    self.assertIsNone(db.execute("SELECT 1 FROM heads").fetchone())

    def test_late_output_and_session_end_leave_the_stop_boundary_intact(self):
        for agent in ("codex", "claude"):
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.path.write_text("first\n")
                e.stop()
                first = rows(e.lab)[0]["end"]
                e.path.write_text("first\nother\n")
                e.stop(last_assistant_message="PRIVATE response")
                e.lab.event("SessionEnd")
                item, = rows(e.lab)
                self.assertTrue(item["session_end"])
                self.assertEqual(first["mark"], item["end"]["mark"])
                self.assertEqual(item["end"]["kind"], "stop")
                self.assertIn("answer_hash", item["end"])
                self.assertNotIn("PRIVATE", str(item))

    def test_unreadable_queue_never_blocks_prompt_or_stop(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                e.database.chmod(0o644)
                self.assertIn("handoff", e.prompt("A new question?"))
                self.assertEqual(e.stop(), {})
                e.database.chmod(0o600)
                self.assertEqual(len(rows(e.lab)), 1)

    def test_nonblocking_sqlite_contention_and_retry(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.start()
                with closing(sqlite3.connect(e.database)) as db:
                    db.execute("BEGIN IMMEDIATE")
                    start = time.monotonic()
                    self.assertEqual(e.stop(), {})
                    self.assertLess(time.monotonic() - start, 2)
                    self.assertNotIn("end", rows(e.lab)[0])
                e.stop()
                self.assertIn("end", rows(e.lab)[0])
                with closing(sqlite3.connect(e.database)) as db:
                    db.execute("BEGIN IMMEDIATE")
                    self.assertIn("handoff", e.prompt("retry me"))
                    self.assertEqual(len(rows(e.lab)), 1)
                self.assertIn("Local work report", e.prompt("retry me", new=False))
                self.assertNotIn("Local work report", e.prompt("retry me", new=False))
                self.assertEqual(len(rows(e.lab)), 2)

    def test_busy_stop_preserves_first_boundary_and_skips_excluded_activity(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                first = e.start()
                e.path.write_text("PRIVATE first\n")
                size = e.path.stat().st_size
                with closing(sqlite3.connect(e.database)) as db:
                    db.execute("BEGIN EXCLUSIVE")
                    self.assertEqual(e.stop(), {})
                    with e.path.open("a") as out:
                        print("PRIVATE tail", file=out)
                    self.assertEqual(e.stop(), {})
                marker, = e.folder.glob("*.pending")
                self.assertEqual(marker.stat().st_mode & 0o777, 0o600)
                self.assertNotIn("PRIVATE", marker.read_text())
                e.prompt("Do not save")
                e.stop()
                self.assertNotIn("end", rows(e.lab)[0])
                e.prompt("Next eligible request")
                old, current = rows(e.lab)
                self.assertEqual(old["turn"], first["turn"])
                self.assertEqual(old["end"]["mark"]["size"], size)
                self.assertNotIn("end", current)
                self.assertFalse(marker.exists())

    def test_late_stop_cannot_revive_a_withdrawal_during_lock(self):
        for action in ("withdraw", "reject"):
            with self.subTest(action=action):
                e = Events(self, "codex")
                first = e.start()
                with closing(sqlite3.connect(e.database)) as db:
                    db.execute("BEGIN EXCLUSIVE")
                    self.assertEqual(e.stop(), {})
                    if action == "withdraw":
                        e.prompt("Do not save", new=False)
                    else:
                        e.projects("disabled")
                cancellation, = e.folder.glob("*.cancel")
                e.lab.manage("doctor", "--json")
                self.assertTrue(cancellation.exists())
                e.stop()
                e.prompt("Allowed again")
                e.projects()
                item, = rows(e.lab)
                self.assertNotEqual(item["turn"], first["turn"])
                self.assertNotIn("end", item)
                self.assertFalse(list(e.folder.glob("*.cancel")))

    def test_deferred_first_turn_cannot_survive_revocation(self):
        for action in ("reject", "disable", "withdraw"):
            with self.subTest(action=action):
                e = Events(self, "codex")
                e.prompt("PRIVATE deferred")
                e.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                e.database.touch(mode=0o600, exist_ok=False)
                with closing(sqlite3.connect(e.database)) as db:
                    db.execute("BEGIN EXCLUSIVE")
                    e.projects()
                    self.assertEqual(e.stop(), {})
                    marker, = e.folder.glob("*.pending")
                    self.assertNotIn("PRIVATE", marker.read_text())
                    if action == "withdraw":
                        e.prompt("Do not save", new=False)
                    if action == "reject":
                        e.prompt("Check policy")
                        e.projects("disabled")
                if action == "disable":
                    e.lab.manage("autosave", "--disable", "--apply")
                    e.lab.manage("autosave", "--inherit", "--apply")
                self.assertFalse(marker.exists())
                e.prompt("Allowed again")
                e.projects()
                item, = rows(e.lab)
                self.assertNotIn("end", item)

    def test_interrupt_compaction_late_and_duplicate_stops(self):
        for agent in ("codex", "claude"):
            with self.subTest(agent=agent):
                e = Events(self, agent)
                first = e.start()
                key = "turn_id" if agent == "codex" else "prompt_id"
                e.lab.event("PreCompact", trigger="auto")
                e.lab.event("SessionStart", source="compact")
                self.assertNotIn("end", rows(e.lab)[0])
                e.prompt("same")
                e.stop(**{key: first["native"], "last_assistant_message": "PRIVATE first"})
                a, b = rows(e.lab)
                self.assertIn("answer_hash", a["end"])
                self.assertNotIn("end", b)
                with closing(sqlite3.connect(e.database)) as db:
                    head = json.loads(db.execute("SELECT marker FROM heads").fetchone()[0])
                    self.assertEqual(head["turn"], b["turn"])
                    self.assertNotIn("end", head)
                e.lab.event("Interrupt")
                e.stop()
                self.assertEqual(rows(e.lab)[1]["end"]["kind"], "Interrupt")
                e.lab.event("SessionStart", source="resume")
                e.prompt("same")
                self.assertEqual(rows(e.lab)[2]["start_key"], first["start_key"])

    def test_child_return_and_rewind_reusing_step(self):
        e = Events(self, "agy")
        e.start()
        e.path.write_text("synthetic response\n")
        e.stop(fullyIdle=False)
        e.lab.step += 2
        e.lab.invoke()
        e.stop(continuationActive=True)
        self.assertNotIn("end", rows(e.lab)[0])
        e.stop()
        self.assertIn("end", rows(e.lab)[0])
        e.lab.step -= 2
        self.assertFalse(e.lab.invoke(transcriptPath=str(e.path)))
        self.assertEqual(len(rows(e.lab)), 1)
        e.path.write_text("synthetic rewind\n")
        e.lab.invoke(transcriptPath=str(e.path))
        self.assertEqual(len(rows(e.lab)), 2)
        e.stop(terminationReason="USER_CANCELED")
        self.assertEqual(rows(e.lab)[1]["end"]["kind"], "USER_CANCELED")

    def reference_events(self):
        e = Events(self, "codex")
        # Real Git with state.git's normal timeout in this disposable copy only.
        # Exercise the optional metadata deadline separately from path selection.
        module = e.lab.plugin / "hooks/work.py"
        self.assertTrue(module.resolve().is_relative_to(e.lab.home))
        with module.open("a") as hook:
            hook.write('''
_real_git = git
def git(cwd, *args, timeout):
    if (HOME / "git-timeout").exists():
        raise subprocess.TimeoutExpired(args, timeout)
    return _real_git(cwd, *args)
''')
        return e

    def test_git_reference_timeout_keeps_turn(self):
        for phase in ("start", "stop"):
            with self.subTest(phase=phase):
                e = self.reference_events()
                slow = e.lab.home / "git-timeout"
                if phase == "start":
                    slow.touch()
                first = e.start()
                self.assertEqual("files" in first["baseline"], phase == "stop")
                (e.lab.repo / "new.md").touch()
                if phase == "stop":
                    slow.touch()
                else:
                    slow.unlink()
                e.stop()
                item, = rows(e.lab)
                self.assertEqual(item["turn"], first["turn"])
                self.assertEqual(item["end"]["kind"], "stop")
                self.assertNotIn("refs", item)
                self.assertNotIn("baseline", item)

    def test_git_references_only(self):
        e = self.reference_events()
        path = e.lab.repo / "example.md"
        path.write_text("synthetic")
        def git(*args):
            subprocess.run(["/usr/bin/git", "-c", "user.name=Lab", "-c", "user.email=lab@example.invalid", *args],
                           check=True, cwd=e.lab.repo, env=e.lab.env, capture_output=True)
        git("add", "example.md")
        git("commit", "-m", "initial")
        e.start()
        path.write_text("PRIVATE change")
        git("commit", "-am", "second")
        (e.lab.repo / "more.md").write_text("PRIVATE other")
        outside = e.lab.home / "private-example"
        outside.write_text("PRIVATE link target")
        (e.lab.repo / "link").symlink_to(outside)
        for i in range(20):
            (e.lab.repo / f"z-{i}.txt").touch()
        e.stop()
        item, = rows(e.lab)
        self.assertEqual(len(item["refs"]), 16)
        self.assertTrue(any(ref.startswith("commit:") for ref in item["refs"]))
        self.assertIn("file:example.md", item["refs"])
        self.assertIn("file:more.md", item["refs"])
        self.assertIn("file:link", item["refs"])
        self.assertNotIn("private-example", str(item["refs"]))
        self.assertNotIn("baseline", item)
        self.assertNotIn("PRIVATE", str(item))
