"""Exercise real App Server title ownership in a throwaway Codex home."""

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
            lab.event("SessionStart", source="startup")
            lab.begin()
            self.assertEqual(read(), "[Example] Repair memory")
            lab.checkpoint("pivot", title="Review tests", goal="Review", plan="Inspect")
            self.assertEqual(read(), "[Example] Review tests")
            rpc.call("thread/name/set", threadId=lab.sid, name="User title")
            lab.checkpoint("pivot", title="Check scope", goal="Check", plan="Test")
            self.assertEqual(read(), "User title")
            self.assertEqual(lab.state()["title"]["status"], "protected")


if __name__ == "__main__":
    unittest.main(verbosity=2)
