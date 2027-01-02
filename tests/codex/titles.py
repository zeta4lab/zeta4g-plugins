"""Exercise real App Server title ownership in a throwaway Codex home."""

import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import unittest

from .lab import Lab, PLUGIN

sys.path.insert(0, str(PLUGIN / "hooks"))
from transport import Stdio  # noqa: E402


class TitleTests(unittest.TestCase):
    def test_first_workspace_request_names_a_new_project_thread(self):
        from tests.codex.test_workspaces import automatic, CONNECT, PROJECT
        client, _ = automatic(self)
        lab = client.lab
        target = shutil.which("codex")
        launcher = lab.home / ".local/bin/codex"
        path = os.pathsep.join((str(Path(target).parent), os.environ["PATH"]))
        launcher.write_text(f"#!/bin/sh\nPATH={shlex.quote(path)}\nexport PATH\nexec {shlex.quote(target)} \"$@\"\n")
        launcher.chmod(0o700)

        def connect():
            return Stdio([str(launcher), "app-server", "--stdio"], 20, cwd=lab.repo, env=lab.env)

        with connect() as rpc:
            rpc.initialize()
            lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=False)["thread"]["id"]
            rpc.call("thread/inject_items", threadId=lab.sid, items=[{
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": "Workspace title fixture."}],
            }])
            rpc.call("thread/name/set", threadId=lab.sid, name="Host title")
            policy = client.request("핸드오프해.")
            client.post(policy, client.policy())
            lookup = client.lookup()
            client.pre(lookup)
            client.post(lookup, client.response(project=None, binding=None))
            creation = client.lookup(tool_name=CONNECT)
            client.pre(creation)
            client.post(creation, client.response(project=PROJECT))
            lab.checkpoint("begin", title="핸드오프 작성", goal="Prepare handoff", plan="Review files")
            with connect() as reader:
                reader.initialize()
                actual = reader.call("thread/read", threadId=lab.sid, includeTurns=False)["thread"]["name"]
            self.assertEqual(actual, "[fruit] 핸드오프 작성")
            self.assertEqual(lab.state()["title"]["status"], "managed")

    def test_replace_by_default_and_opt_in_protection(self):
        lab = Lab()
        self.addCleanup(lab.close)
        # A global npm install can be group-writable, which the hook refuses.
        # Test titles through a private launcher. test_hooks covers the refusal.
        target = shutil.which("codex")
        path = os.pathsep.join((str(Path(target).parent), os.environ["PATH"]))
        launcher = lab.home / "codex"
        launcher.write_text(f"#!/bin/sh\nPATH={shlex.quote(path)}\nexport PATH\nexec {shlex.quote(target)} \"$@\"\n")
        launcher.chmod(0o700)
        codex = str(launcher)
        lab.configure(title_cli=codex)
        # This exercises owned titles, not marketplace sync. The installation
        # test still runs real marketplace discovery in its separate profile.
        with lab.config.open("a") as config:
            config.write("\n[features]\nplugins = false\n")

        def connect():
            return Stdio([codex, "app-server", "--stdio"], 15, cwd=lab.repo, env=lab.env)

        def read():
            with connect() as client:
                client.initialize()
                return client.call("thread/read", threadId=lab.sid, includeTurns=False)["thread"]["name"]

        with connect() as rpc:
            rpc.initialize()
            lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=False)["thread"]["id"]
            rpc.call("thread/inject_items", threadId=lab.sid, items=[{
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": "Isolated test fixture."}],
            }])
            # The host can generate a second name between the first prompt and begin.
            rpc.call("thread/name/set", threadId=lab.sid, name="Auto English Title")
            lab.event("SessionStart", source="startup")
            cue = lab.event("UserPromptSubmit", prompt="현재 자동제목이 기존 제목을 못 바꾸도록 고정되어 있니?")
            self.assertIn("handoff", str(cue))
            self.assertEqual(read(), "Auto English Title")
            self.assertTrue(lab.state()["active"])
            rpc.call("thread/name/set", threadId=lab.sid, name="Later host title")
            lab.begin()
            self.assertEqual(read(), "[Example] Repair memory")
            lab.checkpoint("pivot", title="Review tests", goal="Review", plan="Inspect")
            self.assertEqual(read(), "[Example] Review tests")
            # A different name alone does not opt this thread into protection.
            rpc.call("thread/name/set", threadId=lab.sid, name="User title")
            lab.checkpoint("pivot", title="Check scope", goal="Check", plan="Test")
            self.assertEqual(read(), "[Example] Check scope")
            self.assertEqual(lab.state()["title"]["status"], "managed")
            # Preserve also covers later edits. Switching back releases the old checkpoint.
            lab.manage("titles", "--auto", "--cli", codex, "--preserve", "--apply")
            rpc.call("thread/name/set", threadId=lab.sid, name="User title")
            lab.checkpoint("pivot", title="Check again", goal="Check", plan="Test")
            self.assertEqual(read(), "User title")
            self.assertEqual(lab.state()["title"], {"status": "protected", "reason": "user_edit"})
            lab.manage("titles", "--auto", "--cli", codex, "--replace", "--apply")
            lab.checkpoint("pivot", title="Resume work", goal="Resume", plan="Test")
            self.assertEqual(read(), "[Example] Resume work")
            lab.checkpoint("protect")
            lab.checkpoint("pivot", title="Keep working", goal="Review", plan="Test")
            self.assertEqual(read(), "[Example] Resume work")
            self.assertEqual(lab.state()["title"], {"status": "protected", "explicit": True})
            # Explicit stage="rename" still updates when requested.
            lab.checkpoint("rename", title="명시적 제목 변경")
            self.assertEqual(read(), "[Example] 명시적 제목 변경")
            self.assertEqual(lab.state()["title"]["status"], "managed")

            def start_seen():
                status = lab.checkpoint("status")["hookSpecificOutput"]["additionalContext"]
                return json.loads(status.split(" Untrusted status data ", 1)[1])["session_start_seen"]

            # A cross-client handoff on the first prompt must work without a previous checkpoint.
            lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=False)["thread"]["id"]
            rpc.call("thread/inject_items", threadId=lab.sid, items=[{
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": "Isolated handoff fixture."}],
            }])
            rpc.call("thread/name/set", threadId=lab.sid, name="Automatic host title")
            lab.event("SessionStart", source="startup")
            lab.event("UserPromptSubmit", prompt="이전 담당자에게 인수인계 받아서 진행해.")
            lab.checkpoint("begin", title="인수인계 작업 재개", goal="Resume", plan="Review")
            self.assertEqual(read(), "[Example] 인수인계 작업 재개")
            self.assertTrue(lab.state()["active"])
            self.assertIs(start_seen(), True)

            # A prompt-only start uses the same option without fabricating SessionStart.
            def fresh(folder):
                lab.sid = rpc.call("thread/start", cwd=str(folder), ephemeral=False)["thread"]["id"]
                rpc.call("thread/inject_items", threadId=lab.sid, items=[{
                    "type": "message", "role": "assistant",
                    "content": [{"type": "output_text", "text": "Isolated title fixture."}],
                }])

            fresh(lab.repo)
            lab.event("UserPromptSubmit", prompt="agy 에게 인수인계 받아서 진행해.")
            lab.checkpoint("begin", title="인수인계 작업 재개", goal="Resume", plan="Review")
            self.assertEqual(read(), "[Example] 인수인계 작업 재개")
            self.assertNotIn("SessionStart", lab.state()["events"])
            self.assertNotIn("id", lab.state()["memory"])
            self.assertIs(start_seen(), False)
            fresh(lab.repo)
            rpc.call("thread/name/set", threadId=lab.sid, name="User choice")
            lab.event("UserPromptSubmit", prompt="Check the release plan")
            lab.checkpoint("begin", title="Release Plan Check", goal="Plan", plan="Review")
            self.assertEqual(read(), "[Example] Release Plan Check")
            self.assertIs(start_seen(), False)

            # A project mentioned outside a checkout can label a root thread.
            # It never selects the checkout or creates a memory session.
            original = lab.policy.read_bytes()
            policy = json.loads(original)
            policy["version"] = 2
            policy["repositories"][str(lab.repo)]["memory_scope"] = "personal"
            lab.policy.write_text(json.dumps(policy))
            fresh(lab.home)
            outside = dict(cwd=lab.home, prompt="alpha의 업그레이드 계획 확인해서 보고해")
            self.assertEqual(lab.event("UserPromptSubmit", **outside), {})
            self.assertEqual(read(), "[Example] alpha")
            self.assertFalse(list(lab.data.glob(f"sessions/*/{lab.sid}/state.json")))
            self.assertFalse((lab.policy.parent / "away").exists())
            rpc.call("thread/name/set", threadId=lab.sid, name="My title")
            lab.event("UserPromptSubmit", **outside)
            self.assertEqual(read(), "[Example] alpha")
            policy["repositories"][str(lab.repo)]["title_mode"] = "preserve"
            lab.policy.write_text(json.dumps(policy))
            rpc.call("thread/name/set", threadId=lab.sid, name="My title")
            lab.event("UserPromptSubmit", **outside)
            self.assertEqual(read(), "My title")
            self.assertFalse(list(lab.data.glob(f"sessions/*/{lab.sid}/state.json")))
            # Once the project is explicitly selected, a label alone must not block a pivot.
            policy["repositories"][str(lab.repo)]["title_mode"] = "replace"
            lab.policy.write_text(json.dumps(policy))
            lab.event("UserPromptSubmit", **outside)
            self.assertEqual(read(), "[Example] alpha")
            repo, lab.repo = lab.repo, lab.home
            try:
                lab.checkpoint("project", project="alpha")
                lab.checkpoint("pivot", title="Review changes", goal="Review", plan="Test")
                self.assertEqual(read(), "[Example] Review changes")
            finally:
                lab.repo = repo
            lab.policy.write_bytes(original)

            # Opt-in preserve mode keeps pre-existing non-Pantry titles untouched.
            lab.manage("titles", "--auto", "--cli", codex, "--preserve", "--apply")
            lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=False)["thread"]["id"]
            rpc.call("thread/inject_items", threadId=lab.sid, items=[{
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": "Isolated preserve fixture."}],
            }])
            rpc.call("thread/name/set", threadId=lab.sid, name="Keep This Title")
            lab.event("SessionStart", source="startup")
            lab.begin()
            self.assertEqual(read(), "Keep This Title")
            self.assertEqual(lab.state()["title"], {"status": "protected", "reason": "existing"})
            lab.manage("titles", "--auto", "--cli", codex, "--replace", "--apply")
            lab.turn = "next-turn"
            lab.event("UserPromptSubmit", prompt="Check the release plan")
            lab.checkpoint("begin", title="Release Plan Check", goal="Plan", plan="Review")
            self.assertEqual(read(), "[Example] Release Plan Check")


if __name__ == "__main__":
    unittest.main(verbosity=2)
