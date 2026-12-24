"""Replay interruption, identity and completion boundaries without a running service."""

import json
import subprocess
import unittest
import uuid

from .lab import Lab, TOOLS

SESSION = "ses-" + "1" * 32
MID = "mem-" + "2" * 32
SAVE = dict(project="alpha", agent="codex", device="lab", scope="personal",
            type="decision", title="Index plan", content="Keep exact search",
            session_id=SESSION, request_id="first-save")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)
        self.lab.configure("https://memory.example.invalid/mcp", "dummy", auto=False)

    def pre(self, name, args):
        return self.lab.event("PreToolUse", tool_name=TOOLS + name, tool_input=args)

    def observe(self, name, args, result):
        self.assertEqual(self.pre(name, args), {})
        return self.lab.event("PostToolUse", tool_name=TOOLS + name, tool_input=args,
                              tool_response={"structuredContent": result})

    def access(self):
        self.observe("memory_projects", {}, {"projects": ["alpha"]})
        self.observe("memory_context", {"project": "alpha", "shared": False}, {"memories": []})

    def start(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.begin()
        self.access()
        self.observe("memory_session_start", dict(project="alpha", agent="codex", device="lab",
                     request_id=lab.state()["memory"]["request"]), {"session_id": SESSION})

    def readback(self, session=SESSION, mid=MID, data=SAVE):
        self.observe("memory_get", dict(project="alpha", id=mid), {
            "memory": dict(data, id=mid, status="active"),
            "links": [{"relation": "IN_SESSION", "target": session}],
        })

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
        self.observe("memory_save", SAVE, {"id": MID})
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
        self.observe("memory_save", SAVE, {"id": MID})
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
            ("memory_context", {"limit": 51}),
            ("memory_search", {"query": "hello", "topic": "password=unsafe"}),
            ("memory_stats", {"unknown": "unreviewed"}),
        ):
            self.assertIn("hookSpecificOutput", self.pre(tool, dict(project="alpha", **extra)))

    def test_malformed_second_save_cannot_use_first_verification(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID})
        self.readback()
        second = dict(SAVE, request_id="another-save", title="Revised plan")
        self.observe("memory_save", second, {"id": ""})
        lab.finish(memory=MID)
        lab.event("Stop", stop_hook_active=False)
        self.assertNotEqual(lab.state()["outcome"], "complete")
        self.assertNotIn("verified", lab.state()["memory"])
        self.assertIn("hookSpecificOutput", self.pre("memory_save", dict(second, request_id="other")))
        self.assertIn("hookSpecificOutput", self.pre("memory_save", dict(second, content="Changed")))
        new_id = "mem-" + "4" * 32
        self.observe("memory_save", second, {"id": new_id})
        self.readback(mid=new_id, data=second)
        lab.finish(memory=new_id)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_recheck_on_changed_or_failed_readback_and_on_replay(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID})
        self.readback()
        self.readback(data=dict(SAVE, content="A revised record"))
        self.assertNotIn("verified", lab.state()["memory"])
        self.assertEqual(lab.state()["pending_save"]["id"], MID)
        self.readback()
        self.assertEqual(lab.state()["memory"]["verified"], MID)
        self.observe("memory_save", SAVE, {"id": "mem-" + "6" * 32})
        self.assertEqual(lab.state()["pending_save"]["id"], MID)
        self.assertNotIn("verified", lab.state()["memory"])
        self.readback()
        lab.finish(memory=MID)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_declined_attempt_does_not_hide_a_previous_approved_save(self):
        lab = self.lab
        self.start()
        self.observe("memory_save", SAVE, {"id": MID})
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
        self.observe("memory_save", SAVE, {"id": MID})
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

    def test_failed_project_check_cannot_enable_a_manual_session(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.begin()
        start = dict(project="alpha", agent="codex", device="lab",
                     request_id=lab.state()["memory"]["request"])
        self.observe("memory_projects", {}, {"projects": "alphabet"})
        self.assertIn("hookSpecificOutput", self.pre("memory_session_start", start))
        self.observe("memory_projects", {}, {"projects": ["alpha"]})
        self.assertIn("hookSpecificOutput", self.pre("memory_session_start", start))
        self.observe("memory_context", {"project": "alpha"}, {"memories": "invalid"})
        self.assertIn("hookSpecificOutput", self.pre("memory_session_start", start))
        self.access()
        self.assertEqual(self.pre("memory_session_start", start), {})

    def test_manual_closure_needs_selection_and_matching_response(self):
        lab = self.lab
        self.start()
        lab.event("SessionEnd")
        lab.turn = str(uuid.uuid4())
        lab.event("SessionStart", source="resume")
        lab.begin()
        self.access()
        args = dict(project="alpha", agent="codex", session_id=SESSION, summary="Work pending.")
        self.assertIn("hookSpecificOutput", self.pre("memory_session_end", args))
        self.assertIn(SESSION, json.dumps(lab.checkpoint("status")))
        lab.checkpoint("close", session_id=SESSION)
        self.assertIn("hookSpecificOutput", self.pre("memory_session_end", dict(args, summary="Work complete.")))
        self.observe("memory_session_end", args, {"session_id": "ses-" + "5" * 32})
        self.assertTrue(lab.state()["close_queue"])
        self.observe("memory_session_end", args, {"session_id": SESSION})
        self.assertFalse(lab.state().get("close_queue"))
        self.assertIn("hookSpecificOutput", self.pre("memory_session_end", args))

    def test_close_previous_thread_does_not_end_active_one(self):
        lab = self.lab
        self.start()
        first = lab.sid
        lab.event("SessionEnd")
        lab.sid, lab.turn = str(uuid.uuid4()), str(uuid.uuid4())
        lab.event("SessionStart", source="startup")
        lab.begin()
        self.access()
        active = "ses-" + "4" * 32
        self.observe("memory_session_start", dict(project="alpha", agent="codex", device="lab",
                     request_id=lab.state()["memory"]["request"]), {"session_id": active})
        args = dict(project="alpha", agent="codex", session_id=SESSION, summary="Work pending.")
        self.assertIn(SESSION, json.dumps(lab.checkpoint("status")))
        lab.checkpoint("close", session_id=SESSION)
        self.assertIn("hookSpecificOutput", self.pre("memory_session_end", dict(args, session_id=active)))
        failed = self.observe("memory_session_end", args, {"session_id": active})
        self.assertIn("unconfirmed", failed["systemMessage"])
        self.assertEqual(lab.state()["memory"]["health"], "ready")
        self.assertIn("hookSpecificOutput", lab.event(
            "PreToolUse", tool_name=TOOLS + "memory_session_end", tool_input=args,
            turn_id=str(uuid.uuid4())))
        self.observe("memory_session_end", args, {"session_id": SESSION})
        self.assertTrue(lab.state(first)["memory"]["closed"])
        self.assertEqual(lab.state()["memory"]["id"], active)
        self.assertNotIn("closed", lab.state()["memory"])
        self.assertNotIn(SESSION, json.dumps(lab.checkpoint("status")))

    def test_uncertain_write_can_be_recovered_by_search_and_exact_readback(self):
        lab = self.lab
        self.start()
        self.assertEqual(self.pre("memory_save", SAVE), {})
        lab.event("Interrupt")
        lab.turn = str(uuid.uuid4())
        lab.begin()
        self.assertNotIn(SAVE["request_id"], json.dumps(lab.state()))
        self.assertIn("hookSpecificOutput", self.pre("memory_save", dict(SAVE, request_id="new")))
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
        self.observe("memory_save", SAVE, {"id": MID})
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
        self.assertEqual(lab.event("Stop", stop_hook_active=False).get("decision"), "block")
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
        self.assertEqual(lab.event("Stop", stop_hook_active=False).get("decision"), "block")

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
