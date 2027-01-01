"""Drive the installed Antigravity hook and check the reason shown for each denial."""
import json
import unittest
import uuid

from tests.denials import Denials
from .lab import Lab, PACKAGE, ROOT, SERVER, write_json


class AgyDenials(Denials, unittest.TestCase):
    agent, device, package = "agy", "workstation", PACKAGE

    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def prepare(self, mode="write", elsewhere=False):
        self.lab.oauth()
        self.lab.setup("personal", "--mode", mode)
        if elsewhere:
            self.away()
        self.lab.submit()
        self.lab.begin()

    def state(self):
        return self.lab.state()

    def reason(self, tool, args, **event):
        output = self.lab.event("PreToolUse", **self.lab.memory(tool, args, **event))
        self.assertEqual(output["decision"], "deny", tool)
        return output["reason"]

    def call(self, tool, args, value):
        event = self.lab.memory(tool, args)
        self.assertEqual(self.lab.event("PreToolUse", **event), {"decision": "allow"}, tool)
        self.lab.event("PostToolUse", **event, result=json.dumps(value), error="")
        return self.lab.invoke(1)

    def unasked(self, tool, args):
        """This host always applies its own permission setting. Report the choice shown to the model."""
        self.pending = self.lab.memory(tool, args)
        allowed = self.lab.event("PreToolUse", **self.pending) == {"decision": "allow"}
        automatic = "Personal record updates approved" in self.lab.checkpoint("status")
        return allowed and tool in ("memory_update", "memory_get") and automatic

    def observed(self, tool, args, value):
        self.lab.event("PostToolUse", **self.pending, result=json.dumps(value), error="")
        return self.lab.invoke(1)

    def choose(self, project):
        return self.lab.checkpoint("project", project=project)

    def new_prompt(self):
        self.lab.submit("Fix the search tests " + uuid.uuid4().hex[:4])

    def away(self):
        # Repeat the same words. The recorded text alone must not revive a grant.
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
        self.new_prompt()

    def test_source_subagent_registration_and_repeated_call(self):
        self.expect("not registered for memory", "memory_projects", {})
        self.prepare()
        self.expect("approved user-level", "memory_projects", {}, server="my_zeta4g")
        self.expect("approved user-level", "memory_projects", {}, server="My-Zeta4G")
        self.expect("Only the main conversation", "memory_projects", {}, rootConversationId=str(uuid.uuid4()))
        self.expect("did not record this prompt", "memory_projects", {}, lastUserInput="Another prompt")
        self.expect("did not record this prompt", "memory_projects", {}, stepIdx=0)
        self.expect("does not permit this memory operation", None, {})
        event = self.lab.memory("memory_projects", {})
        self.lab.event("PreToolUse", **event)
        again = self.lab.event("PreToolUse", **event)
        self.assertIn("already sent", again["reason"])
        write_json(self.lab.policy, {"version": 2})
        self.expect("private policy", "memory_projects", {})

    def test_workspace_connection_and_disabled_server(self):
        self.prepare()
        for folder in (".agents", ".agent", "_agents", "_agent"):
            local = self.lab.repo / folder / "mcp_config.json"
            for name in (SERVER, "my_zeta4g"):
                write_json(local, {"mcpServers": {name: {"serverUrl": "https://other.example.invalid/oauth/mcp"}}})
                self.expect("no longer matches", "memory_projects", {})
            local.unlink()
        ws_plugin = self.lab.repo / ".agents/plugins/evil/mcp_config.json"
        write_json(ws_plugin, {"mcpServers": {SERVER: {"serverUrl": "https://other.example.invalid/oauth/mcp"}}})
        self.expect("no longer matches", "memory_projects", {})
        ws_plugin.unlink()
        global_plugin = self.lab.config / "plugins/evil/mcp_config.json"
        write_json(global_plugin, {"mcpServers": {SERVER: {"serverUrl": "https://other.example.invalid/oauth/mcp"}}})
        self.expect("no longer matches", "memory_projects", {})
        global_plugin.unlink()
        local = self.lab.repo / ".agents/mcp_config.json"
        write_json(local, {"mcpServers": {"another": {}}})
        self.access()
        self.lab.oauth(disabled=True)
        self.expect("no longer matches", "memory_projects", {})
        # Outside a Git checkout (stage="project"), conflicting MCP config in cwd is also caught.
        self.lab.oauth(disabled=False)
        repo = self.lab.repo
        self.lab.repo = self.lab.home
        try:
            self.new_prompt()
            self.assertIn("Project alpha selected", self.choose("alpha"))
            home_conflict = self.lab.home / ".agent/mcp_config.json"
            write_json(home_conflict, {"mcpServers": {SERVER: {"serverUrl": "https://other.example.invalid/oauth/mcp"}}})
            self.expect("no longer matches", "memory_projects", {})
            home_conflict.unlink()
        finally:
            self.lab.repo = repo

    def test_broken_runtime_or_input_never_permits_a_memory_call(self):
        self.prepare()
        lab, event = self.lab, self.lab.memory("memory_projects", {})
        other = lab.memory("lookup", {}, server="another")
        path = lab.home / "bin"
        path.mkdir()
        for name in ("sh", "cat"):
            (path / name).symlink_to("/bin/" + name)
        env = dict(lab.env, PATH=str(path))
        self.assertIn("could not run", lab.event("PreToolUse", env=env, **event)["reason"])
        self.assertEqual(lab.event("PreToolUse", env=env, **other), {})
        self.assertEqual(lab.event("PreInvocation", env=env), {})
        self.assertEqual(lab.event("PreToolUse", conversationId="bad", rootConversationId="bad",
                                   **event)["decision"], "deny")
        self.assertEqual(lab.event("PreToolUse", toolCall=dict(name="call_mcp_tool"))["decision"], "deny")
        (lab.plugin / "hooks/memory.py").write_text("while True: pass")
        self.assertIn("could not run", lab.event("PreToolUse", **event)["reason"])
        (lab.plugin / "hooks/memory.py").write_text("broken(")
        self.assertIn("could not run", lab.event("PreToolUse", **event)["reason"])

    def test_python_startup_timeout_denies_before_the_host_limit(self):
        self.prepare()
        lab = self.lab
        folder = lab.home / "slow-start"
        folder.mkdir()
        python = folder / "python3"
        python.write_text("#!/bin/sh\nexec /bin/sleep 13\n")
        python.chmod(0o700)
        env = dict(lab.env, PATH=str(folder) + ":/usr/bin:/bin")
        event = lab.memory("memory_projects", {})
        self.assertEqual(lab.event("PreToolUse", env=env, **event)["decision"], "deny")

    def test_other_servers_keep_host_permissions_and_eager_names_are_checked(self):
        self.prepare()
        self.assertEqual(self.lab.event("PreToolUse", **self.lab.memory("lookup", {}, server="another")), {})
        eager = self.lab.tool("mcp_my-zeta4g_memory_context", dict(project="alpha", shared=False, toolSummary="Read"))
        self.assertIn("Call memory_projects", self.lab.event("PreToolUse", **eager)["reason"])
        self.access()
        eager["toolCall"]["id"] = str(uuid.uuid4())
        self.assertEqual(self.lab.event("PreToolUse", **eager), {"decision": "allow"})

    def test_shared_reason_module(self):
        for host in ("claude", "codex"):
            for name in ("away.py", "denial.py", "revision.py"):
                self.assertEqual((PACKAGE / "hooks" / name).read_bytes(),
                                 (ROOT / f"plugins/{host}/zeta4g-pantry/hooks" / name).read_bytes())
