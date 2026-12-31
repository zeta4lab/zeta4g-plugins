"""The same guard file ships in every package. Run the codex copy as the host would."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "plugins/codex/zeta4g-pantry/hooks"
sys.path.insert(0, str(HOOKS))
import guard  # noqa: E402

LOGIN = "/home/someone/.config/z4g-memory/connection.json"


def ask(payload):
    done = subprocess.run([sys.executable, "-I", "-B", str(HOOKS / "guard.py")], input=payload,
                          capture_output=True, text=True, timeout=10)
    return done.returncode, json.loads(done.stdout)


class GuardTest(unittest.TestCase):
    def test_refuses_reading_the_login(self):
        for tool, args in (("Read", {"file_path": LOGIN}),
                           ("Grep", {"pattern": "token", "path": LOGIN}),
                           ("Bash", {"command": "cat ~/.config/z4g-memory/connection.json"}),
                           ("Bash", {"command": "cp ~/Library/Application\\ Support/z4g-memory/* /tmp/x"}),
                           ("Bash", {"command": "cd ~/.config/z4g-memory\ncat connection.json"})):
            code, answer = ask(json.dumps({"tool_name": tool, "tool_input": args}))
            self.assertEqual(code, 0)
            self.assertEqual(answer["hookSpecificOutput"]["permissionDecision"], "deny", args)
            self.assertEqual(answer["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        code, answer = ask(json.dumps({"toolCall": {"name": "view_file", "args": {"AbsolutePath": LOGIN}}}))
        self.assertEqual((code, answer["decision"]), (0, "deny"))

    def test_lets_other_work_and_secret_commands_through(self):
        for command in ("z4g memory secret exec --name API_KEY -- ./deploy.sh",
                        "z4g memory secret list", "z4g memory secret set API_KEY --file .env.key",
                        "grep -rn z4g-memory crates/", "cat crates/zeta4g-memory/src/lib.rs", "cat connection.json", "ls"):
            self.assertEqual(ask(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})), (0, {}))
            self.assertEqual(ask(json.dumps({"toolCall": {"name": "run_command", "args": {"CommandLine": command}}})),
                             (0, {}))

    def test_its_own_failure_never_stops_the_tool(self):
        for payload in ("", "not json", "[]", "null", '{"tool_input": 3}', '{"toolCall": {"args": null}}'):
            self.assertEqual(ask(payload), (0, {}), payload)

    def test_doctor_status_names_the_hook_and_the_tool(self):
        for client, path in (("codex", "hooks/hooks.json"), ("claude", "hooks/hooks.json"), ("agy", "hooks.json")):
            state, tool = guard.status(ROOT / "plugins" / client / "zeta4g-pantry" / path).split(",")
            self.assertEqual(state, "installed")
            self.assertIn(tool, ("z4g_missing", "z4g_found"))
        self.assertTrue(guard.status(ROOT / "missing.json").startswith("off,"))


if __name__ == "__main__":
    unittest.main()
