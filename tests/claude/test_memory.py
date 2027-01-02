"""Exercise Claude Code's user-scoped MCP event envelopes without any network."""
import json
import unittest
import uuid

from tests import briefing, trace

from .lab import CONSENT, OAUTH, Lab, SERVER, URL, write_json

MID = "mem-" + "a" * 32
SID = "ses-" + "b" * 32
IDENTITY = dict(project="alpha", agent="claude", device="workstation")
SAVE = dict(IDENTITY, request_id="fixture-only", scope="personal", basis="verified",
            type="decision", title="Search", content="Keep the new index")
CONTEXT = dict(project="alpha", shared=False)


class Memory(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def begin(self, scope="personal", mode="write"):
        lab = self.lab
        if not (lab.home / ".claude.json").exists() and scope != "local":
            lab.oauth()
        lab.setup(scope, "--mode", mode)
        lab.event("SessionStart", source="startup")
        lab.submit()
        lab.begin()

    def envelope(self, tool, args, **kw):
        return dict(tool_use_id="toolu_" + uuid.uuid4().hex, tool_name="mcp__my-zeta4g__memory_" + tool,
                    tool_input=args, mcp_server=dict(name=SERVER, source="user")) | kw

    def deny(self, tool, args, **kw):
        event = self.lab.event("PreToolUse", **self.envelope(tool, args, **kw))
        self.assertEqual(event["hookSpecificOutput"]["permissionDecision"], "deny")

    def call(self, tool, args, result, **kw):
        fields = self.envelope(tool, args, **kw)
        response = self.lab.event("PreToolUse", **fields)
        self.assertEqual(response, {}, tool)
        return self.lab.event("PostToolUse", **fields, tool_response=result)

    def projects(self, mode="personal", role="write", consent=False):
        grant = dict(project="alpha", role=role, write_consent_required=consent)
        reply = dict(mode=mode, projects=["alpha", "beta"], project_access=[grant, dict(project="beta", role="read")])
        return self.call("brief", {}, {"structuredContent": reply})

    def context(self):
        self.call("brief", CONTEXT, [{"type": "text", "text": json.dumps(briefing())}])

    def start(self):
        self.begin()
        self.projects()
        self.context()
        self.deny("session_start", dict(IDENTITY, request_id="retired"))

    def test_unregistered_local_and_untrusted_source(self):
        self.begin("local", "read")
        self.deny("brief", {})
        self.deny("brief", CONTEXT)
        self.deny("save", SAVE)
        self.deny("brief", {}, cwd=self.lab.home)
        self.assertFalse((self.lab.home / ".claude.json").exists())

    def test_only_user_server_and_paired_results(self):
        self.begin()
        self.deny("brief", {}, agent_id="worker")
        self.deny("brief", {}, prompt_id=str(uuid.uuid4()))
        self.deny("brief", {}, prompt_id=None)
        for source in (None, "plugin", "project", "local", "sdk"):
            self.deny("brief", {}, mcp_server={"name": SERVER, "source": source})
        self.deny("brief", {}, mcp_server=None)
        self.deny("brief", {}, mcp_server={"name": "my_zeta4g", "source": "user"})
        self.deny("brief", CONTEXT)
        reply = dict(mode="personal", projects=["alpha"], project_access=[dict(project="alpha", role="read")])
        self.lab.event("PostToolUse", **self.envelope("brief", {}), tool_response=reply)
        self.deny("brief", CONTEXT)
        self.projects()
        self.context()
        self.lab.oauth("https://changed.example.invalid/oauth/mcp")
        self.deny("brief", CONTEXT)
        self.lab.manage("doctor", ok=False)

    def test_mode_role_consent_and_grant_reset(self):
        self.begin()
        for mode in ("shared", None):
            self.projects(mode)
            self.deny("brief", CONTEXT)
        for role, consent in (("read", False), ("write", True)):
            self.projects(role=role, consent=consent)
            self.context()
            self.deny("save", SAVE)
        self.projects()
        self.context()
        self.deny("save", dict(SAVE, agent="codex"))
        self.deny("save", dict(SAVE, device="other"))
        self.deny("save", dict(SAVE, request_id=""))
        query = self.lab.event("PreToolUse", **self.envelope("brief", {}))
        self.assertEqual(query, {})
        self.deny("brief", CONTEXT)
        self.projects()
        self.lab.prompt = str(uuid.uuid4())
        self.lab.submit()
        self.deny("brief", CONTEXT)

    def test_oauth_consent_hint_never_grants_write_access(self):
        self.lab.oauth(oauth=OAUTH, headers=CONSENT)
        self.begin()
        self.deny("brief", CONTEXT)
        self.projects(mode="shared")
        self.deny("brief", CONTEXT)
        for role, consent in (("read", False), ("write", True)):
            self.projects(role=role, consent=consent)
            self.context()
            self.deny("save", SAVE)
        self.projects()
        self.context()
        self.deny("save", dict(SAVE, agent="codex"))
        self.call("save", SAVE, dict(id=MID, similar=[]))
        self.deny("save", dict(SAVE, request_id="other"))

    def test_recheck_oauth_options_before_calls_and_before_trusting_results(self):
        lab = self.lab
        lab.oauth(oauth=OAUTH, headers=CONSENT)
        self.begin(mode="read")
        self.projects()
        self.context()
        self.deny("save", SAVE)
        lab.oauth(oauth=dict(OAUTH, clientId="different"), headers=CONSENT)
        self.deny("brief", CONTEXT)
        self.assertNotIn("access", lab.state()["memory"])
        lab.oauth(oauth=OAUTH, headers=CONSENT)
        self.deny("brief", CONTEXT)
        self.projects()
        fields = self.envelope("brief", CONTEXT)
        self.assertFalse(lab.event("PreToolUse", **fields))
        lab.oauth(oauth=OAUTH)
        result = lab.event("PostToolUse", **fields, tool_response=briefing())
        self.assertIn("unverified", str(result))
        self.assertNotIn("access", lab.state()["memory"])
        self.deny("brief", {})
        lab.oauth(oauth=OAUTH, headers=CONSENT)
        self.projects(role="read")
        self.context()

    def test_personal_and_shared_scope_are_distinct(self):
        self.begin(mode="read")
        self.projects()
        self.deny("brief", dict(project="alpha"))
        self.deny("brief", dict(project="alpha", shared=True))
        self.deny("search", dict(CONTEXT, session_id=SID, query="design"))
        self.deny("brief", dict(CONTEXT, project="beta"))
        self.call("brief", CONTEXT, briefing([dict(project="beta", id=MID)]))
        self.deny("get", dict(project="beta", ids=[MID]))
        self.deny("get", dict(project="alpha", ids=[MID]))
        self.deny("save", SAVE)

    def test_shared_origin_and_active_scope_required(self):
        self.begin("shared", "read")
        self.projects("shared")
        self.deny("brief", CONTEXT)
        target = dict(project="beta", id=MID)
        self.call("search", dict(project="alpha", shared=True, query="plan"),
                  json.dumps({"memories": [target]}))
        get = dict(project="beta", ids=[MID])
        self.deny("get", dict(get, project="alpha"))
        self.deny("get", dict(get, project="other"))
        self.deny("trace", trace(4))
        for scope, status in (("personal", "active"), ("shared", "archived")):
            item = dict(memory=dict(target, scope=scope, status=status), links=[])
            self.assertIn("Discard", str(self.call("get", get, dict(items=[item]))))
        item = dict(memory=dict(target, scope="shared", status="active"), links=[])
        self.assertFalse(self.call("get", get, dict(items=[item])))

    def test_independent_write_requires_basis_author_and_payload(self):
        self.start()
        self.deny("save", dict(SAVE, scope="shared"))
        self.deny("save", dict(SAVE, agent="codex"))
        self.call("save", SAVE, dict(id=MID, similar=[]))
        self.deny("save", dict(SAVE, request_id="changed"))
        self.deny("save", dict(SAVE, content="Changed payload"))
        args = dict(project="alpha", ids=[MID])
        record = dict(SAVE, id=MID, status="active")
        link = dict(relation="IN_SESSION", target=SID, direction="out")
        self.assertNotIn(SAVE["content"], str(self.lab.state()))
        for item in (dict(memory=record, links=[link]), dict(memory=dict(record, device="other"), links=[]),
                     dict(memory=dict(record, basis="inferred"), links=[])):
            self.call("get", args, dict(items=[item]))
            self.assertIn("pending_save", self.lab.state())
        self.call("get", args, dict(items=[dict(memory=record, links=[])]))
        self.assertNotIn("pending_save", self.lab.state())
        self.assertIn("Verified memory_get", self.lab.finish(MID))
        self.assertFalse(self.lab.event("Stop", stop_hook_active=False))

    def test_unsafe_endpoint_or_literal_bearer_rejected(self):
        lab = self.lab
        for url in ("http://memory.example.invalid/oauth/mcp", URL + "?secret=bad", URL + "#fragment"):
            lab.oauth(url)
            lab.setup("personal", ok=False)
        server = dict(type="http", url="https://memory.example.invalid/mcp",
                      headers={"Authorization": "Bearer private-example"})
        write_json(lab.home / ".claude.json", {"mcpServers": {SERVER: server}})
        lab.setup("personal", ok=False)
        server["headers"]["Authorization"] = "Bearer ${Z4_MEMORY_TOKEN}"
        write_json(lab.home / ".claude.json", {"mcpServers": {SERVER: server}})
        self.begin(mode="read")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["transport"], "bearer")
        self.assertNotIn("Authorization", lab.policy.read_text())
        self.projects()

    def test_local_bridge_subject_and_policy_bound_to_checkout(self):
        lab = self.lab
        path = lab.home / "zeta4g-mcp"
        path.write_text("#!/bin/sh\nexit 9\n")
        path.chmod(0o700)
        policy = lab.home / "memory.json"
        binding = dict(subject="fixture", agent="claude", role="read", projects=["alpha"])
        write_json(policy, binding)
        server = dict(type="stdio", command=str(path), env={}, args=[
            "--server-url", "https://127.0.0.1:9044", "--memory-policy", str(policy)])
        write_json(lab.home / ".claude.json", {"mcpServers": {SERVER: server}})
        lab.setup("personal", "--mode", "write", ok=False)
        self.begin(mode="read")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["transport"], "stdio")
        self.projects()
        candidate = dict(project="alpha", id=MID)
        self.call("brief", CONTEXT, briefing([candidate]))
        record = dict(candidate, scope="personal", status="active", subject="other")
        item = dict(memory=record, links=[])
        self.assertIn("Discard", str(self.call("get", dict(project="alpha", ids=[MID]), dict(items=[item]))))
        write_json(policy, dict(binding, subject="other"))
        self.deny("brief", {})
        lab.manage("doctor", ok=False)
