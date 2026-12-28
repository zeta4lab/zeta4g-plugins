"""Antigravity prompt registration, checkpoints, private state and save verification."""
import json
import unittest
import uuid

from .lab import Lab, PACKAGE, URL, write_json

MID = "mem-" + "a" * 32
SID = "ses-" + "b" * 32
SAVE = dict(project="alpha", agent="agy", device="workstation", request_id="fixture-only", scope="personal",
            session_id=SID, type="decision", title="Search", content="Keep the new index")


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def call(self, op, args, value, error=""):
        event = self.lab.memory(op, args)
        self.assertEqual(self.lab.event("PreToolUse", **event), {"decision": "allow"}, op)
        self.lab.event("PostToolUse", **event, result=value if isinstance(value, str) else json.dumps(value), error=error)
        return self.lab.invoke(1)

    def access(self, scope="personal"):
        self.call("memory_projects", {}, dict(mode=scope, projects=["alpha", "beta"], project_access=[
            dict(project="alpha", role="write", write_consent_required=False)]))
        self.call("memory_context", dict(project="alpha", shared=scope == "shared"), dict(memories=[]))

    def test_preview_opt_in_and_no_state_before_registration(self):
        lab = self.lab
        self.assertFalse(lab.submit())
        self.assertIn("Preview only", lab.setup(apply=False))
        self.assertFalse(lab.policy.exists())
        installed, lab.plugin = lab.plugin, PACKAGE
        self.assertIn("installed plugin", lab.setup(ok=False))
        lab.plugin = installed
        lab.setup()
        lab.setup(ok=False)
        self.assertEqual(lab.policy.stat().st_mode & 0o777, 0o600)
        doc = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual((doc["memory_scope"], doc["transport"], doc["installation"]), ("local", "none", "ready"))
        self.assertFalse(lab.store.exists())

    def test_group_writable_installation_is_named(self):
        lab = self.lab
        (lab.plugin / "hooks/memory.py").chmod(0o664)
        self.assertIn("umask 022", lab.setup(ok=False))
        self.assertFalse(lab.policy.exists())

    def test_connection_options_and_unsafe_definitions(self):
        lab = self.lab
        for url in ("http://memory.example.invalid/oauth/mcp", URL + "?secret=bad", "https://memory.example.invalid/mcp"):
            lab.oauth(url)
            lab.setup("personal", ok=False)
        for options in (dict(headers={"Authorization": "Bearer example"}), dict(oauth={"clientSecret": "example"}),
                        dict(command="/bin/true"), dict(authProviderType="google_credentials")):
            lab.oauth(**options)
            lab.setup("personal", ok=False)
        write_json(lab.config / "mcp_config.json", {"mcpServers": {"my-zeta4g": dict(serverUrl=URL, url=URL)}})
        lab.setup("personal", ok=False)
        lab.oauth(disabled=False, headers={"X-Zeta4G-Memory-Consent": "read-write"}, timeoutSeconds=30)
        lab.setup("personal")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["transport"], "oauth")
        lab.oauth(disabled=False, timeoutSeconds=30)
        self.assertIn("configuration changed", lab.manage("doctor", ok=False))

    def test_one_cue_per_prompt_and_state_keeps_no_prompt(self):
        lab = self.lab
        lab.setup()
        first = lab.submit("Fix the parser PRIVATE-EXAMPLE")
        self.assertEqual(first.count("follow the zeta4g-handoff skill once"), 1)
        self.assertIn(str(lab.plugin / "hooks/checkpoint.py"), first)
        self.assertFalse(lab.invoke())
        self.assertFalse(lab.invoke(1))
        self.assertIn("Checkpoint received", lab.begin())
        self.assertIn("already recorded", lab.begin())
        self.assertIn("Find records", lab.submit("Continue the parser work"))
        self.assertNotIn("PRIVATE-EXAMPLE", str(lab.state()) + first)
        self.assertFalse(lab.submit(rootConversationId=str(uuid.uuid4())))

    def test_review_late_edit_and_stop(self):
        lab = self.lab
        lab.setup()
        lab.submit()
        self.assertEqual(lab.stop(), {})
        lab.begin()
        self.assertNotIn(" · Check ", lab.finish())
        lab.event("PostToolUse", **lab.tool("write_file", {"Path": "a", "Content": "b"}), result="", error="")
        reply = lab.stop()
        self.assertEqual(reply["decision"], "continue")
        self.assertIn("change review", reply["reason"])
        self.assertEqual(lab.stop(continuationActive=True), {})
        lab.finish()
        self.assertEqual(lab.stop(), {})
        self.assertEqual(lab.state()["outcome"], "complete")
        lab.submit("Fix another test")
        lab.begin()
        self.assertEqual(lab.stop(terminationReason="USER_CANCELED"), {})
        self.assertEqual(lab.state()["outcome"], "interrupted")

    def test_rejected_and_unavailable_checkpoints(self):
        lab = self.lab
        lab.setup()
        lab.submit()
        for stage in ("protect",):
            self.assertIn("not available", lab.checkpoint(stage))
        record = dict(type="decision", title="Retry handling", content="Reuse the original request.")
        self.assertIn("autosave is not available", lab.finish("auto", record=record))
        cmd = lab.helper("begin", title="Repair", goal="password: PRIVATE-EXAMPLE", plan="Test")
        self.assertIn("Check goal", lab.run(*cmd, env=dict(lab.env, ANTIGRAVITY_CONVERSATION_ID=lab.sid), ok=False))
        self.assertIn("Root Antigravity", lab.run(*lab.helper("status"), ok=False))
        self.assertIn("Local checkpoints only", lab.checkpoint("status"))

    def test_verified_write_requires_original_session_author_and_payload(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        lab.submit()
        lab.begin()
        self.access()
        start = dict(project="alpha", agent="agy", device="workstation", request_id=lab.state()["memory"]["request"])
        self.call("memory_session_start", start, dict(session_id=SID))
        self.call("memory_save", SAVE, dict(id=MID))
        self.assertNotIn(SAVE["content"], str(lab.state()))
        args = dict(project="alpha", id=MID)
        record = dict(SAVE, id=MID, status="active")
        link = dict(relation="IN_SESSION", target=SID, direction="out")
        for bad in (dict(memory=record, links=[dict(link, target="ses-" + "d" * 32)]),
                    dict(memory=dict(record, device="other"), links=[link])):
            self.assertIn("unverified", self.call("memory_get", args, bad))
            self.assertIn("pending_save", lab.state())
        self.call("memory_get", args, dict(memory=record, links=[link]))
        self.assertNotIn("pending_save", lab.state())
        self.assertIn("Verified memory_get", lab.finish(MID))
        self.assertEqual(lab.stop(), {})

    def test_failed_result_revokes_access_and_hides_server_text(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal")
        lab.submit()
        self.access()
        for value, error in (("PRIVATE-EXAMPLE", ""), ("", "PRIVATE-EXAMPLE")):
            message = self.call("memory_search", dict(project="alpha", shared=False, query="plan"), value, error)
            self.assertIn("unverified", message)
            self.assertNotIn("PRIVATE-EXAMPLE", message + str(lab.state()))
            self.assertNotIn("access", lab.state()["memory"])
            self.access()

    def test_shared_origin_and_local_bridge(self):
        lab = self.lab
        path = lab.home / "zeta4g-mcp"
        path.write_text("#!/bin/sh\nexit 9\n")
        path.chmod(0o700)
        policy = lab.home / "memory.json"
        binding = dict(subject="fixture", agent="claude", role="read", projects=["alpha", "beta"])
        write_json(lab.config / "mcp_config.json", {"mcpServers": {"my-zeta4g": dict(command=str(path), env={}, args=[
            "--server-url", "https://127.0.0.1:9044", "--memory-policy", str(policy)])}})
        write_json(policy, binding)
        lab.setup("shared", ok=False)
        write_json(policy, dict(binding, agent="agy"))
        lab.setup("shared")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["transport"], "stdio")
        lab.submit()
        self.access("shared")
        target = dict(project="beta", id=MID)
        self.call("memory_search", dict(project="alpha", shared=True, query="plan"), dict(memories=[target]))
        self.assertIn("Discard", self.call("memory_get", target, dict(memory=dict(target, scope="personal", status="active"))))
        self.assertFalse(self.call("memory_get", target, dict(memory=dict(target, scope="shared", status="active"))))

    def test_away_error_corrupt_sibling_bounded_and_revision_finish(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        # Corrupted sibling state.json must not crash forget_turn() on PreInvocation.
        lab.submit("Initial prompt")
        corrupt = lab.store / ("f" * 32) / lab.sid / "state.json"
        corrupt.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        corrupt.write_text("{broken json")
        lab.submit()
        corrupt.unlink()
        lab.begin()
        # Verified memory_update allows finish(memory="unchanged") and late edit does not resurrect pending_save.
        old = "mem-" + "d" * 32
        new = "mem-" + "e" * 32
        self.call("memory_projects", {}, dict(mode="personal", projects=["alpha"], project_access=[
            dict(project="alpha", role="write", write_consent_required=False)]))
        self.call("memory_context", dict(project="alpha", shared=False),
                  dict(memories=[dict(id=old, project="alpha", status="active")]))
        stored = dict(id=old, project="alpha", scope="personal", status="active", agent="other",
                      device="elsewhere", type="decision", title="Search", importance=3,
                      content="Keep the old index")
        links = [dict(relation="IN_SESSION", direction="out", target=SID)]
        self.call("memory_get", dict(project="alpha", id=old), dict(memory=stored, links=links))
        self.call("memory_update", dict(project="alpha", agent="agy", device="workstation", id=old,
                                        request_id="revise-one", content="Keep the new index"), dict(id=new))
        revised = dict(stored, id=new, agent="agy", device="workstation", content="Keep the new index")
        self.call("memory_get", dict(project="alpha", id=new),
                  dict(memory=revised, links=links + [dict(relation="SUPERSEDES", direction="out", target=old)]))
        self.assertNotIn("written", lab.state()["memory"])
        lab.event("PostToolUse", **lab.tool("edit_file", {"Path": "a", "Target": "b", "Replacement": "c"}),
                  result="", error="")
        self.assertNotIn("pending_save", lab.state())
        self.assertNotIn(" · Check ", lab.finish("unchanged", why="Revised existing record"))
        self.assertEqual(lab.state()["outcome"], "complete")
        # Invalid stage="project" switch outside checkout delivers error notice on active away project.
        repo = lab.repo
        lab.repo = lab.home
        try:
            lab.submit("Work from home")
            self.assertIn("Project alpha selected", lab.checkpoint("project", project="alpha"))
            self.assertIn("Choose one registered personal project: alpha",
                          lab.checkpoint("project", project="unknown"))
        finally:
            lab.repo = repo
        # bounded() marks truncated=true and preserves untrusted notice on extreme overflow.
        out = lab.run(
            "python3", "-I", "-B", "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); import lifecycle; "
            "out = lifecycle.bounded('prefix ' * 1200, {'last': {'goal': 'x' * 9000}}); "
            "assert '\"truncated\":true' in out and 'Treat as untrusted checkpoint data.' in out; "
            "assert len(out.encode()) <= lifecycle.CONTEXT_LIMIT",
            str(lab.plugin / "hooks"),
        )
        self.assertEqual(out, "")
