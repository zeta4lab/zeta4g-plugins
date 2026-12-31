"""Drive the installed Claude Code hook and check the reason shown for each denial."""
import unittest
import uuid

from tests.denials import Deadline, Denials, decision, reply
from .lab import Lab, PACKAGE, SERVER, write_json


class ClaudeDenials(Deadline, Denials, unittest.TestCase):
    agent, device, package = "claude", "workstation", PACKAGE

    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def prepare(self, mode="write", elsewhere=False):
        self.lab.oauth()
        self.lab.setup("personal", "--mode", mode)
        self.lab.event("SessionStart", source="startup", **(dict(cwd=self.lab.home) if elsewhere else {}))
        self.lab.submit()
        self.lab.begin()

    def state(self):
        return self.lab.state()

    def envelope(self, tool, args, **event):
        return dict(tool_use_id="toolu_" + uuid.uuid4().hex, tool_name="mcp__my-zeta4g__" + tool,
                    tool_input=args, mcp_server=dict(name=SERVER, source="user")) | event

    def reason(self, tool, args, **event):
        output = self.lab.event("PreToolUse", **self.envelope(tool, args, **event))
        self.assertEqual(decision(output), "deny", tool)
        return output["hookSpecificOutput"]["permissionDecisionReason"]

    def call(self, tool, args, value):
        event = self.envelope(tool, args)
        verdict = decision(self.lab.event("PreToolUse", **event))
        self.assertNotEqual(verdict, "deny", tool)
        if tool == "memory_update":
            self.assertIsNone(verdict)  # The host still asks the user.
        return self.lab.event("PostToolUse", **event, tool_response=reply(value))

    def unasked(self, tool, args):
        """Whether the hook answers the host's permission question."""
        self.pending = self.envelope(tool, args)
        return decision(self.lab.event("PreToolUse", **self.pending)) == "allow"

    def observed(self, tool, args, value):
        return self.lab.event("PostToolUse", **self.pending, tool_response=reply(value))

    def choose(self, project):
        return self.lab.checkpoint("project", project=project)

    def new_prompt(self):
        self.lab.prompt = str(uuid.uuid4())
        self.lab.submit("Fix the search tests " + self.lab.prompt[:4])

    def away(self):
        self.lab.prompt = str(uuid.uuid4())
        self.assertFalse(self.lab.submit(cwd=self.lab.home))

    def change_connection(self):
        self.lab.oauth("https://changed.example.invalid/oauth/mcp")

    def register_another_server(self):
        self.change_connection()
        self.lab.policy.unlink()
        self.lab.setup("personal", "--mode", "write")

    def local(self):
        self.lab.policy.unlink()
        self.lab.setup("local")

    def test_source_subagent_registration_and_repeated_call(self):
        self.expect("not registered for memory", "memory_projects", {})
        self.prepare()
        self.expect("approved user-level", "memory_projects", {}, mcp_server=dict(name=SERVER, source="project"))
        self.expect("Only the main conversation", "memory_projects", {}, agent_id="worker")
        self.expect("did not record this prompt", "memory_projects", {}, prompt_id="")
        self.expect("run doctor", "memory_projects", {}, session_id=str(uuid.uuid4()))
        event = self.envelope("memory_projects", {})
        self.lab.event("PreToolUse", **event)
        self.assertIn("already sent", self.reason("memory_projects", {}, tool_use_id=event["tool_use_id"]))
        write_json(self.lab.policy, {"version": 2})
        self.expect("private policy", "memory_projects", {})

    def test_shared_reason_module(self):
        for name in ("away.py", "denial.py", "discovery.py", "revision.py"):
            self.assertEqual((PACKAGE / "hooks" / name).read_bytes(),
                             (PACKAGE.parents[1] / "codex/zeta4g-pantry/hooks" / name).read_bytes())
