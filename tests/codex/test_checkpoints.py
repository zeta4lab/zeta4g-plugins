"""Exercise the helper and Bash PostToolUse together, including failed commands."""

import json
import shlex
import subprocess
import unittest

from .lab import Lab, TOOLS


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)
        self.start = self.lab.event("SessionStart", source="startup")
        self.prompt = self.lab.event("UserPromptSubmit", prompt="Fix the memory bug")
        self.lab.checkpoint("protect")

    def rejected(self, data, hint):
        lab = self.lab
        raw = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        cmd = ["python3", "-I", "-B", str(lab.plugin / "hooks/checkpoint.py"), raw]
        state, = lab.data.glob("sessions/*/*/state.json")
        before = state.read_bytes()
        proc = subprocess.run(cmd, text=True, cwd=lab.repo, capture_output=True, timeout=5,
                              env=dict(lab.env, CODEX_THREAD_ID=lab.sid))
        self.assertEqual((proc.returncode, proc.stdout), (1, ""))
        response = lab.event("PostToolUse", tool_name="Bash",
                             tool_input={"command": shlex.join(cmd)},
                             tool_response={"exit_code": 1, "output": proc.stderr})
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual(set(response), {"systemMessage"})
        self.assertIn("No data sent", proc.stderr)
        self.assertIn("Checkpoint rejected", response["systemMessage"])
        self.assertIn("No automatic retries", response["systemMessage"])
        for text in (proc.stderr, response["systemMessage"]):
            self.assertIn(hint, text)
            self.assertNotIn("PRIVATE", text)
            self.assertNotIn("123456789", text)
            self.assertNotIn("Traceback", text)

    def test_required_title_even_when_protected(self):
        for response in (self.start, self.prompt):
            self.assertIn("title, goal and plan", response["hookSpecificOutput"]["additionalContext"])
        for stage in ("begin", "pivot"):
            with self.subTest(stage=stage):
                fields = dict(goal="점검", plan="검사 실행")
                self.rejected(dict(stage=stage, **fields), "Missing title")
                result = self.lab.checkpoint(stage, title="검사 검토", **fields)
                self.assertIn("Checkpoint received", result["hookSpecificOutput"]["additionalContext"])
                self.assertEqual(self.lab.state()["title"], {"status": "protected", "explicit": True})
                self.assertEqual(self.lab.state()["note"], fields)

    def test_rejections_give_only_safe_field_hints(self):
        for data, hint in (
            (dict(stage="begin", title="Review"), "Missing goal, plan"),
            (dict(stage="pivot", title="검" * 55, goal="Review", plan="Test"), "54"),
            (dict(stage="begin", title="PRIVATE@invalid", goal="Review", plan="Test"), "title"),
            (dict(stage="progress", progress="PRIVATE 123456789"), "progress"),
            (dict(stage="progress", progress="Done", handoff="https://PRIVATE.invalid"), "handoff"),
            (dict(stage="progress", progress="Done", title="PRIVATE"), "title"),
            (dict(stage="PRIVATE"), "stage"),
            (dict(stage="progress", progress="Done", PRIVATE=True), "field"),
            (dict(stage="progress", progress="Done", memory={"PRIVATE": 1}), "memory"),
            (dict(stage="progress", progress="Done", files=["../PRIVATE"]), "files"),
            ('{"PRIVATE":', "JSON"),
            (" " * 6400 + '{"stage":"chat"}', "6400"),
        ):
            with self.subTest(hint=hint):
                self.rejected(data, hint)

    def test_handoff_examples_are_accepted_by_both_checks(self):
        skill = self.lab.plugin / "skills/handoff/SKILL.md"
        stages = []
        for line in skill.read_text(encoding="utf-8").splitlines():
            if line.startswith('python3 -I -B "CHECKPOINT" '):
                data = json.loads(shlex.split(line)[4])
                stages.append(data["stage"])
                if data["stage"] == "project":
                    # Valid only outside a checkout. The denial tests apply it there.
                    self.assertRaisesRegex(AssertionError, "only outside a Git checkout", self.lab.checkpoint, **data)
                    continue
                self.lab.checkpoint(**data)
        self.assertTrue({"begin", "pivot", "progress"} <= set(stages))

    def test_missing_stamp_is_distinct_from_invalid_policy(self):
        lab = self.lab
        cmd = ["python3", "-I", "-B", str(lab.plugin / "hooks/checkpoint.py"),
               '{"stage":"progress","progress":"Done"}']
        args = dict(tool_name="Bash", tool_input={"command": shlex.join(cmd)},
                    tool_response="Z4CHECK1 " + "0" * 64)
        before = lab.state()
        response = lab.event("PostToolUse", **args)
        self.assertIn("stamp", response["systemMessage"])
        self.assertEqual(lab.state(), before)
        lab.policy.chmod(0o644)
        self.assertIn("Invalid hook input, policy or state",
                      lab.event("PostToolUse", **args)["systemMessage"])
        blocked = lab.event("PreToolUse", tool_name=TOOLS + "memory_projects", tool_input={})
        self.assertEqual(blocked["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_invalid_state_still_prevents_checkpoint_processing(self):
        lab = self.lab
        path, = lab.data.glob("sessions/*/*/state.json")
        before = json.dumps(dict(lab.state(), scope="different")).encode()
        path.write_bytes(before)
        cmd = ["python3", "-I", "-B", str(lab.plugin / "hooks/checkpoint.py"),
               '{"stage":"pivot","goal":"Review","plan":"Test"}']
        response = lab.event("PostToolUse", tool_name="Bash",
                             tool_input={"command": shlex.join(cmd)}, tool_response="")
        self.assertIn("Invalid hook input, policy or state", response["systemMessage"])
        self.assertEqual(path.read_bytes(), before)
