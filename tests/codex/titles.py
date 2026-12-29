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
    def test_only_owned_title_changes(self):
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
            # Default title_mode="replace" claims an unowned pre-existing title once in user's language.
            rpc.call("thread/name/set", threadId=lab.sid, name="Auto English Title")
            lab.event("SessionStart", source="startup")
            self.assertEqual(
                lab.event("UserPromptSubmit", prompt="현재 자동제목이 기존 제목을 못 바꾸도록 고정되어 있니?"),
                {},
            )
            self.assertEqual(read(), "[Example] 자동제목 확인")
            self.assertFalse(lab.state()["active"])
            # Development begin refines the initial lightweight title.
            lab.begin()
            self.assertEqual(read(), "[Example] Repair memory")
            lab.checkpoint("pivot", title="Review tests", goal="Review", plan="Inspect")
            self.assertEqual(read(), "[Example] Review tests")
            # A user rename after Pantry owns the title is protected.
            rpc.call("thread/name/set", threadId=lab.sid, name="User title")
            lab.checkpoint("pivot", title="Check scope", goal="Check", plan="Test")
            self.assertEqual(read(), "User title")
            self.assertEqual(lab.state()["title"], {"status": "protected", "reason": "user_edit"})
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
            self.assertEqual(read(), "[Example] 인수인계 작업 재개")
            self.assertTrue(lab.state()["active"])
            self.assertIs(start_seen(), True)

            # The first real prompt may be the first observed event. It must not
            # fabricate a SessionStart or replace a name whose origin is unknown.
            def fresh(folder):
                lab.sid = rpc.call("thread/start", cwd=str(folder), ephemeral=False)["thread"]["id"]
                rpc.call("thread/inject_items", threadId=lab.sid, items=[{
                    "type": "message", "role": "assistant",
                    "content": [{"type": "output_text", "text": "Isolated title fixture."}],
                }])

            fresh(lab.repo)
            lab.event("UserPromptSubmit", prompt="agy 에게 인수인계 받아서 진행해.")
            self.assertEqual(read(), "[Example] 인수인계 작업 재개")
            self.assertNotIn("SessionStart", lab.state()["events"])
            self.assertNotIn("id", lab.state()["memory"])
            self.assertIs(start_seen(), False)
            fresh(lab.repo)
            rpc.call("thread/name/set", threadId=lab.sid, name="User choice")
            lab.event("UserPromptSubmit", prompt="Fix the search tests")
            self.assertEqual(read(), "User choice")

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
            self.assertEqual(read(), "[Example] 업그레이드 계획 확인")
            self.assertFalse(list(lab.data.glob(f"sessions/*/{lab.sid}/state.json")))
            self.assertFalse((lab.policy.parent / "away").exists())
            rpc.call("thread/name/set", threadId=lab.sid, name="My title")
            lab.event("UserPromptSubmit", **outside)
            self.assertEqual(read(), "My title")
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
