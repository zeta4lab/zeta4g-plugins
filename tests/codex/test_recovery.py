"""Replay interruption, identity and completion boundaries without a running service."""

import json
import subprocess
import unittest
import uuid

from .lab import Lab, TOOLS, grant

SESSION = "ses-" + "1" * 32
MID = "mem-" + "2" * 32
SAVE = dict(project="alpha", agent="codex", device="lab", scope="personal",
            type="decision", title="Index plan", content="Keep exact search",
            basis="verified", request_id="first-save")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)
        self.lab.configure("https://memory.example.invalid/mcp", "dummy", auto=False)

    def pre(self, name, args):
        return self.lab.event("PreToolUse", tool_use_id=str(uuid.uuid4()), tool_name=TOOLS + name, tool_input=args)

    def observe(self, name, args, result):
        return self.lab.paired(name, args, result)

    def access(self):
        self.lab.access("write")

    def start(self):
        self.lab.event("SessionStart", source="startup")
        self.lab.begin()
        self.access()

    def readback(self, session=None, mid=MID, data=SAVE):
        links = [dict(relation="IN_SESSION", direction="out", target=session)] if session else []
        self.observe("memory_get", dict(project="alpha", ids=[mid]), dict(items=[
            dict(memory=dict(data, id=mid, status="active"), links=links)]))

    def test_local_subject_switch_isolates_checkpoints_and_sessions(self):
        lab = self.lab
        policy = lab.home / "memory.json"
        bridge = lab.home / "zeta4g-mcp"
        bridge.touch(mode=0o700)
        lab.configure(dict(url="http://127.0.0.1:9999", bridge=str(bridge),
                           memory_policy=str(policy)), auto=False)

        def switch(subject):
            policy.write_text(json.dumps(dict(subject=subject, projects=["alpha"], role="write")))
            policy.chmod(0o600)

        switch("first-subject")
        self.start()
        lab.checkpoint("progress", progress="First private progress")
        old = lab.state()
        self.assertNotIn("first-subject", json.dumps(old))
        switch("second-subject")
        output = json.dumps(lab.event("SessionStart", source="resume"))
        self.assertNotIn(SESSION, output)
        self.assertNotIn("First private progress", output)
        self.assertIn("hookSpecificOutput", self.pre("memory_save", SAVE))
        self.assertEqual(len(list(lab.data.glob("sessions/*/*/state.json"))), 2)
        switch("first-subject")
        self.assertIn("First private progress", json.dumps(lab.event("SessionStart", source="resume")))

    def test_resume_after_save_before_verification(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID, "similar": []})
        lab.event("Interrupt")
        lab.turn = str(uuid.uuid4())
        output = lab.event("SessionStart", source="resume")
        self.assertIn(MID, json.dumps(output))
        lab.begin()
        self.access()
        self.readback(session="ses-" + "3" * 32)
        self.assertNotIn("verified", lab.state()["memory"])
        self.readback()
        lab.finish(memory=MID)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
        self.assertEqual(lab.state()["outcome"], "complete")
        self.assertNotIn(SAVE["content"], json.dumps(lab.state()))

    def test_local_readback_must_match_the_bound_subject(self):
        lab = self.lab
        lab.configure(lab.synthetic_bridge(), auto=False)
        self.start()
        self.observe("memory_save", SAVE, {"id": MID, "similar": []})
        self.readback(data=dict(SAVE, subject="other"))
        self.assertNotIn("verified", lab.state()["memory"])
        self.readback(data=dict(SAVE, subject="testing"))
        self.assertEqual(lab.state()["memory"]["verified"], MID)

    def test_invalid_arguments_never_start_an_attempt(self):
        self.start()
        for importance in (True, 0, 6, "unreviewed"):
            self.assertIn("hookSpecificOutput", self.pre("memory_save", dict(SAVE, importance=importance)))
        self.assertNotIn("pending_save", self.lab.state())
        for tool, extra in (
            ("memory_get", {"id": "invalid"}),
            ("memory_brief", {"limit": 51, "shared": False}),
            ("memory_search", {"query": "hello", "shared": False, "topic": "password=unsafe"}),
            ("memory_stats", {"unknown": "unreviewed"}),
        ):
            self.assertIn("hookSpecificOutput", self.pre(tool, dict(project="alpha", **extra)))

    def test_malformed_second_save_cannot_use_first_verification(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID, "similar": []})
        self.readback()
        second = dict(SAVE, request_id="another-save", title="Revised plan")
        self.observe("memory_save", second, {"id": ""})
        lab.finish(memory=MID)
        lab.event("Stop", stop_hook_active=False)
        self.assertNotEqual(lab.state()["outcome"], "complete")
        self.assertNotIn("verified", lab.state()["memory"])
        self.assertIn("hookSpecificOutput", self.pre("memory_save", dict(second, request_id="other")))
        self.assertIn("hookSpecificOutput", self.pre("memory_save", dict(second, content="Changed")))
        self.access()
        new_id = "mem-" + "4" * 32
        self.observe("memory_save", second, {"id": new_id, "similar": []})
        self.readback(mid=new_id, data=second)
        lab.finish(memory=new_id)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_recheck_on_changed_or_failed_readback_and_on_replay(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID, "similar": []})
        self.readback()
        self.readback(data=dict(SAVE, content="A revised record"))
        self.assertNotIn("verified", lab.state()["memory"])
        self.assertEqual(lab.state()["pending_save"]["id"], MID)
        self.readback()
        self.assertEqual(lab.state()["memory"]["verified"], MID)
        self.observe("memory_save", SAVE, {"id": "mem-" + "6" * 32, "similar": []})
        self.access()
        self.assertEqual(lab.state()["pending_save"]["id"], MID)
        self.assertNotIn("verified", lab.state()["memory"])
        self.readback()
        lab.finish(memory=MID)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_declined_attempt_does_not_hide_a_previous_approved_save(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID, "similar": []})
        self.readback()
        self.assertEqual(self.pre("memory_save", dict(SAVE, title="Second", request_id="second")), {})
        lab.checkpoint("cancel-save", why="The second request was never dispatched")
        lab.finish(memory="unchanged", why="No new decision")
        self.assertNotEqual(lab.state()["outcome"], "complete")
        self.readback()
        lab.finish(memory=MID)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_interrupt_between_verification_and_finish(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID, "similar": []})
        self.readback()
        lab.event("Interrupt")
        lab.turn = str(uuid.uuid4())
        lab.event("SessionStart", source="resume")
        lab.begin()
        self.access()
        lab.finish(memory="unchanged", why="No new decision")
        self.assertNotEqual(lab.state()["outcome"], "complete")
        self.readback()
        lab.finish(memory=MID)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_failed_or_unpaired_brief_cannot_enable_manual_knowledge(self):
        self.start()
        lab = self.lab
        for invalid in ({"projects": "alphabet"}, {"projects": ["alpha"]}):
            self.observe("memory_brief", {}, invalid)
            self.assertIn("hookSpecificOutput", self.pre("memory_save", SAVE))
        reply = lab.event("PostToolUse", tool_name=TOOLS + "memory_brief", tool_input={},
                          tool_use_id=str(uuid.uuid4()), tool_response={"structuredContent": grant()})
        self.assertIn("unpaired", str(reply))
        self.assertIn("hookSpecificOutput", self.pre("memory_save", SAVE))
        self.observe("memory_brief", {}, grant())
        self.assertIn("hookSpecificOutput", self.pre("memory_save", SAVE))
        self.observe("memory_brief", dict(project="alpha", shared=False), {"memories": "invalid"})
        self.assertIn("hookSpecificOutput", self.pre("memory_save", SAVE))
        self.access()
        self.assertEqual(self.pre("memory_save", SAVE), {})

    def test_ended_or_previous_thread_never_authorizes_model_closure(self):
        lab = self.lab
        self.start()
        first = lab.sid
        lab.event("SessionEnd")
        previous = lab.state(first)
        lab.sid, lab.turn = str(uuid.uuid4()), str(uuid.uuid4())
        self.start()
        args = dict(project="alpha", agent="codex", session_id=SESSION, summary="Work pending.")
        for op in ("memory_session_end", "memory_work_session"):
            self.assertIn("hookSpecificOutput", self.pre(op, args))
        self.assertEqual(lab.state(first), previous)
        self.assertNotIn(SESSION, str(lab.checkpoint("status")))
        with self.assertRaises(subprocess.CalledProcessError):
            lab.checkpoint("close", session_id=SESSION)

    def test_uncertain_write_can_be_recovered_by_search_and_exact_readback(self):
        lab = self.lab
        self.start()
        self.assertEqual(self.pre("memory_save", SAVE), {})
        lab.event("Interrupt")
        lab.turn = str(uuid.uuid4())
        lab.begin()
        self.assertNotIn(SAVE["request_id"], json.dumps(lab.state()))
        self.assertIn("hookSpecificOutput", self.pre("memory_save", dict(SAVE, request_id="new")))
        self.access()
        self.observe("memory_search", dict(project="alpha", query="Index", shared=False),
                     dict(memories=[dict(project="alpha", id=MID)]))
        self.readback(data=dict(SAVE, content="Other decision"))
        self.assertNotIn("verified", lab.state()["memory"])
        self.readback()
        self.assertEqual(lab.state()["memory"]["verified"], MID)

    def test_declined_save_only_clears_unknown_attempt(self):
        lab = self.lab
        self.start()
        self.assertEqual(self.pre("memory_save", SAVE), {})
        lab.checkpoint("cancel-save", why="Request never sent")
        self.assertNotIn("pending_save", lab.state())
        self.observe("memory_save", SAVE, {"id": MID, "similar": []})
        lab.checkpoint("cancel-save", why="Request never sent")
        self.assertEqual(lab.state()["pending_save"]["id"], MID)
        lab.finish(memory="unchanged", why="No new decision")
        self.assertNotEqual(lab.state()["outcome"], "complete")

    def test_late_shell_edit_invalidates_finish_even_on_dirty_path(self):
        lab = self.lab
        self.start()
        path = lab.repo / "work.py"
        path.write_text("first")
        lab.finish(memory="unchanged", why="No new decision")
        path.write_text("second")
        lab.event("PostToolUse", tool_name="Bash", tool_input={"command": "generate"},
                  tool_response="updated")
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
        self.assertNotEqual(lab.state()["outcome"], "complete")
        lab.finish(memory="unchanged", why="No new decision")
        self.assertEqual(lab.event("Stop", stop_hook_active=True), {})

    def test_late_staged_edit_with_same_status_and_filename(self):
        lab = self.lab
        self.start()
        path = lab.repo / "work in progress"
        for value in ("first", "later"):
            path.write_text(value)
            subprocess.run(["git", "add", path.name], cwd=lab.repo, env=lab.env, check=True)
            if value == "first":
                lab.finish(memory="unchanged", why="No new decision")
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_compaction_preserves_priorities_within_declared_limit(self):
        lab = self.lab
        self.start()
        for i in range(20):
            (lab.repo / (str(i) + "abc.def." * 15)).touch()
        files = [f"dir{i}/" + "abc.def." * 15 for i in range(20)]
        lab.checkpoint("progress", progress="In progress", decisions="Keep exact search",
                       next="Test restart", issues="Not checked", files=files)
        lab.event("PreCompact", trigger="auto")
        result = lab.event("SessionStart", source="compact")["hookSpecificOutput"]["additionalContext"]
        limit = lab.hooks["SessionStart"][0]["hooks"][0]["additionalContextLimit"]
        self.assertLessEqual(len(result.encode()), limit)
        summary = json.loads(result[result.index("{"):])
        for key in ("goal", "decisions", "next", "issues"):
            self.assertEqual(summary["last"][key], lab.state()["note"][key])
        self.assertEqual(lab.state()["note"]["files"], files)

    def test_multi_byte_interrupt_message_is_valid_and_bounded(self):
        lab = self.lab
        self.start()
        files = [f"dir{i}/" + "가" * 120 for i in range(20)]
        lab.checkpoint("progress", progress="가" * 300, decisions="Keep exact search",
                       next="Test restart", issues="Not checked", files=files)
        lab.event("Interrupt")
        lab.turn = str(uuid.uuid4())
        msg = lab.event("UserPromptSubmit", prompt="Continue")["hookSpecificOutput"]["additionalContext"]
        limit = lab.hooks["UserPromptSubmit"][0]["hooks"][0]["additionalContextLimit"]
        self.assertLessEqual(len(msg.encode()), limit)
        self.assertIn("Test restart", str(json.loads(msg[msg.index("{"):])))
        self.assertEqual(lab.state()["note"]["files"], files)


if __name__ == "__main__":
    unittest.main()
