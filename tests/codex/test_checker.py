"""Updating the older global path checker that some devices still use."""
import hashlib
import json
import subprocess
import sys
import unittest

from .lab import Lab, PLUGIN

INSTALL = """import sys; sys.path.insert(0, sys.argv[1]); import global_gate as g; g.OLD, g.OLD_STATE = sys.argv[2:4]
g.install(preview=len(sys.argv) > 4)
print(g.check_files({}, True) if len(sys.argv) == 4 else "preview")"""
BODY = '"""Synthetic checker."""\ndef run(command):\n    report = inspect(cwd, root, gitdir, command == "doctor")\n    return report\n'
STATE = 'def repository(cwd):\n    lines = git(cwd, "rev-parse", "--show-toplevel", "--absolute-git-dir").decode().splitlines()\n'


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class CheckerUpdate(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)
        self.scripts = self.lab.home / ".agents/skills/pantry/scripts"
        self.scripts.mkdir(parents=True, mode=0o700)
        self.put("checkpoint.py", "# Synthetic checkpoint helper\n")
        self.put("state.py", STATE)

    def put(self, name, text):
        path = self.scripts / name
        path.write_text(text)
        path.chmod(0o600)

    def files(self):
        return {p.name: p.read_text() for p in self.scripts.iterdir() if p.is_file()}

    def install(self, *preview):
        return subprocess.run([sys.executable, "-I", "-B", "-c", INSTALL, str(PLUGIN / "hooks"),
                               sha("#!/usr/bin/python3\n" + BODY), sha(STATE), *preview],
                              cwd=self.lab.repo, env=self.lab.env, capture_output=True, text=True)

    def test_known_checker_updates_with_any_python_path_and_keeps_it(self):
        for first in ("#!/usr/bin/python3\n", "#!/opt/homebrew/bin/python3\n", "#!/usr/local/bin/python3.13\n"):
            with self.subTest(first):
                for path in self.scripts.iterdir():
                    path.unlink()
                self.seed(first)
                before = self.files()
                self.assertEqual(self.install("preview").returncode, 0)
                self.assertEqual(self.files(), before)
                result = self.install()
                self.assertIn("ready", result.stdout, result.stderr)
                after = self.files()
                self.assertTrue(after["pantry.py"].startswith(first))
                self.assertIn("global_gate.status(legacy=True)", after["pantry.py"])
                self.assertEqual(after[".before-repositories"], first + BODY)
                self.assertEqual(after["state.py"], STATE.replace('-dir")', '-dir", timeout=2.0)'))
                self.assertEqual(json.loads(after[".repository-gate.json"])["state.py"], sha(after["state.py"]))
                self.assertIn("ready", self.install().stdout)
                self.assertEqual(self.files(), after)

    def seed(self, first):
        self.put("checkpoint.py", "# Synthetic checkpoint helper\n")
        self.put("state.py", STATE)
        self.put("pantry.py", first + BODY)

    def test_a_changed_checker_is_left_alone(self):
        for text in ("#!/usr/bin/python3\n" + BODY + "# local edit\n", "#!/bin/sh\n" + BODY,
                     "#!/usr/bin/env python3\n" + BODY, "#!/usr/bin/python3 -i\n" + BODY,
                     "\n#!/usr/bin/python3\n" + BODY, BODY):
            with self.subTest(text[:30]):
                self.put("pantry.py", text)
                before = self.files()
                self.assertNotEqual(self.install().returncode, 0)
                self.assertEqual(self.files(), before)

    def test_a_changed_helper_is_kept_and_a_later_update_can_follow(self):
        self.seed("#!/usr/bin/python3\n")
        self.put("state.py", STATE + "# local edit\n")
        self.assertIn("ready", self.install().stdout)
        after = self.files()
        self.assertEqual(after["state.py"], STATE + "# local edit\n")
        self.assertNotIn("state.py", json.loads(after[".repository-gate.json"]))
        # A receipt from before the helper was tracked still accepts the released helper.
        self.put("state.py", STATE)
        self.assertIn("ready", self.install().stdout)
        self.assertIn("timeout=2.0", self.files()["state.py"])

    def test_a_tracked_helper_that_changes_later_needs_review(self):
        self.seed("#!/usr/bin/python3\n")
        self.install()
        self.put("state.py", self.files()["state.py"] + "# local edit\n")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import global_gate as g; g.check_files({}, True)"
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(PLUGIN / "hooks")],
                                cwd=self.lab.repo, env=self.lab.env, capture_output=True, text=True)
        self.assertIn("PermissionError", result.stderr)


if __name__ == "__main__":
    unittest.main()
