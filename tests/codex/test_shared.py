"""Common manual policy fixtures and shared-only tests with real hook commands."""

import json
import unittest
import uuid

from .lab import Lab, TOOLS


PROJECT = "alpha"
SESSION = "ses-" + "a" * 32
MID = "mem-" + "1" * 32
OTHER = "mem-" + "2" * 32
CONTEXT = dict(project=PROJECT, shared=True)
WRITE = dict(project=PROJECT, agent="codex", device="lab")
SAVE = dict(WRITE, session_id=SESSION, request_id="one-save", scope="shared",
            type="procedure", title="Review the scope", content="Read back the saved record")
LINK = dict(relation="IN_SESSION", direction="out", target=SESSION)


class ScopedCase(unittest.TestCase):
    scope = "shared"

    def setUp(self):
        self.lab = lab = Lab()
        self.addCleanup(lab.close)
        lab.configure("https://memory.example.invalid/oauth/mcp", "unused", auto=False)
        lab.config.write_text('[mcp_servers.my-zeta4g]\nurl="https://memory.example.invalid/oauth/mcp"\n')
        lab.env.pop("Z4_MEMORY_TOKEN")
        self.configure(self.scope)

    def configure(self, scope="shared", mode="write", auto=False, version=2):
        policy = json.loads(self.lab.policy.read_text())
        entry = policy["repositories"][str(self.lab.repo)]
        entry.update(mode=mode, automatic_sessions=auto)
        entry.pop("memory_scope", None)
        if scope is not None:
            entry["memory_scope"] = scope
        policy.update(version=version)
        self.lab.policy.write_text(json.dumps(policy))

    def begin(self):
        info = self.lab.event("SessionStart", source="startup")
        self.lab.begin()
        return info

    def pre(self, tool, args):
        self.call_id = str(uuid.uuid4())
        return self.lab.event("PreToolUse", tool_name=TOOLS + tool, tool_input=args, tool_use_id=self.call_id)

    def deny(self, tool, args):
        result = self.pre(tool, args)
        self.assertIn("hookSpecificOutput", result, tool)
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny", tool)

    def call(self, tool, args, **output):
        self.assertEqual(self.pre(tool, args), {}, tool)
        return self.lab.event("PostToolUse", tool_name=TOOLS + tool, tool_input=args,
                              tool_use_id=self.call_id, tool_response={"structuredContent": output})

    def projects(self, role="write", pending=False, mode=None):
        return self.call("memory_projects", {}, mode=mode or self.scope, projects=[PROJECT, "beta"], project_access=[
            dict(project=PROJECT, role=role, write_consent_required=pending)])

    def access(self):
        self.projects()
        self.call("memory_context", dict(project=PROJECT, shared=self.scope == "shared"), memories=[])

    def start(self):
        self.begin()
        self.access()
        self.call("memory_session_start", dict(WRITE, request_id=self.lab.state()["memory"]["request"]),
                  session_id=SESSION)

    def readback(self, mid=MID, links=None, **changes):
        return self.call("memory_get", dict(project=PROJECT, id=mid),
                         memory=dict(SAVE, id=mid, status="active", scope=self.scope) | changes,
                         links=[LINK] if links is None else links)


class SharedTests(ScopedCase):
    def test_explicit_opt_in_no_downgrade_or_automatic_session(self):
        for scope, version, auto in (("shared", 1, False), (None, 2, False),
                                    ("personal", 2, True), ("project", 2, False),
                                    ("personal", 1, False), ("local", 2, True),
                                    ("shared", 2, True), ("shared", True, False)):
            with self.subTest(scope=scope, version=version, auto=auto):
                self.configure(scope, version=version, auto=auto)
                self.deny("memory_projects", {})
                self.lab.manage("doctor", success=False)
        self.configure()
        diagnosis = json.loads(self.lab.manage("doctor", "--json"))
        self.assertEqual(diagnosis["memory_scope"], "shared")
        self.assertIn("shared=true", str(self.begin()))
        self.assertIn("scope=shared", str(self.lab.event("UserPromptSubmit", prompt="Fix a bug")))

    def test_local_binding_keeps_checkpoints_without_mcp(self):
        self.configure("local")
        self.assertIn("Local checkpoints only", str(self.begin()))
        for tool, args in (("memory_projects", {}), ("memory_context", CONTEXT),
                           ("memory_get", dict(project=PROJECT, id=MID)), ("memory_save", SAVE)):
            self.deny(tool, args)
        self.lab.finish(memory="local")
        self.assertEqual(self.lab.event("Stop", stop_hook_active=False), {})

    def test_manual_shared_filters_and_project_restrictions(self):
        self.begin()
        self.deny("memory_context", CONTEXT)
        self.projects()
        for args in (dict(project=PROJECT), dict(CONTEXT, shared=False), dict(CONTEXT, shared=1),
                     dict(CONTEXT, project="beta"), dict(CONTEXT, session_id=SESSION)):
            self.deny("memory_context", args)
            self.deny("memory_search", dict(args, query="design"))
        self.deny("memory_search", dict(CONTEXT, query="design", include_history=True))
        self.deny("memory_stats", dict(project=PROJECT))
        self.deny("memory_by_pr", dict(project=PROJECT, pr_number=5, shared_only=False))
        self.call("memory_by_pr", dict(project=PROJECT, pr_number=5, shared_only=True),
                  memories=[dict(project=PROJECT, id=OTHER)])
        self.assertEqual(self.pre("memory_get", dict(project=PROJECT, id=OTHER)), {})

    def test_candidate_requires_grant_and_exact_origin_and_id(self):
        self.begin()
        self.projects()
        self.call("memory_context", CONTEXT, memories=[
            dict(project="gamma", id=MID), dict(project=PROJECT, id=MID, scope="personal"),
            dict(project=PROJECT, id=OTHER, scope="project"),
            dict(project="beta", id=OTHER, status="superseded")])
        for origin, mid in (("gamma", MID), (PROJECT, MID), (PROJECT, OTHER), ("beta", OTHER)):
            self.deny("memory_get", dict(project=origin, id=mid))
        self.call("memory_search", dict(CONTEXT, query="design"), memories=[
            dict(project="beta", id=MID, title="Discard this preview")])
        get = dict(project="beta", id=MID)
        self.deny("memory_get", dict(get, id=OTHER))
        self.deny("memory_get", dict(get, project=PROJECT))
        self.deny("memory_get", dict(get, history=1))
        record = dict(get, scope="shared", status="active", agent="other")
        for changes in (dict(scope="personal"), dict(scope="project"), dict(status="inactive"),
                        dict(id=OTHER), dict(project=PROJECT)):
            reply = self.call("memory_get", get, memory=record | changes)
            self.assertIn("Discard", reply["systemMessage"])
        self.assertEqual(self.call("memory_get", get, memory=record), {})
        state = json.dumps(self.lab.state())
        for value in ("Discard this preview", MID, '"beta"'):
            self.assertNotIn(value, state)
        self.assertNotIn("verified", self.lab.state()["memory"])
        self.projects()
        self.deny("memory_get", get)

    def test_write_consent_revalidation_and_turn_expiry(self):
        self.begin()
        req = dict(WRITE, request_id=self.lab.state()["memory"]["request"])
        for role, pending in (("read", False), ("write", True)):
            self.projects(role, pending)
            self.call("memory_context", CONTEXT, memories=[])
            self.deny("memory_session_start", req)
        self.projects()
        self.deny("memory_session_start", req)
        self.call("memory_context", CONTEXT, memories=[])
        self.deny("memory_session_start", dict(req, request_id="different"))
        self.call("memory_session_start", req, session_id=SESSION)
        self.assertEqual(self.pre("memory_projects", {}), {})  # no refresh reply
        self.deny("memory_save", SAVE)
        self.access()
        self.lab.turn = str(uuid.uuid4())
        self.deny("memory_save", SAVE)
        self.lab.event("UserPromptSubmit", prompt="Test the implementation")
        self.deny("memory_save", SAVE)
        self.deny("memory_context", CONTEXT)
        self.access()
        self.deny("memory_session_start", req)
        self.assertEqual(self.pre("memory_save", SAVE), {})

    def test_read_only_even_with_server_write_consent(self):
        self.configure(mode="read")
        self.begin()
        self.access()
        self.deny("memory_session_start", dict(WRITE, request_id="ignored"))
        self.deny("memory_save", SAVE)

    def test_personal_connection_with_write_role_stops_before_context(self):
        self.begin()
        req = dict(WRITE, request_id=self.lab.state()["memory"]["request"])
        reply = self.projects(mode="personal")
        for message in (reply.get("systemMessage", ""),
                        reply.get("hookSpecificOutput", {}).get("additionalContext", "")):
            self.assertIn("mode=personal", message)
            self.assertIn("mode=shared", message)
        for tool, args in (("memory_context", CONTEXT),
                           ("memory_search", dict(CONTEXT, query="design")),
                           ("memory_by_pr", dict(project=PROJECT, pr_number=1, shared_only=True)),
                           ("memory_session_start", req), ("memory_save", SAVE)):
            self.deny(tool, args)
        compact = self.lab.event("SessionStart", source="compact")
        self.assertIn("mode=personal", compact["systemMessage"])
        self.assertNotIn("Use start request_id", str(compact))
        self.assertIn("mode=personal", self.lab.event("Stop", stop_hook_active=False)["systemMessage"])
        self.assertNotEqual(self.lab.state()["outcome"], "complete")
        self.access()
        self.assertEqual(self.pre("memory_session_start", req), {})

    def test_missing_or_untrusted_mode_never_grants_shared_access(self):
        self.configure(mode="read")
        self.begin()
        for fields in ({}, {"mode": None}, {"mode": True}, {"mode": ["shared"]},
                       {"mode": "SHARED"}, {"mode": "unexpected-service-text"}):
            with self.subTest(fields=fields):
                self.projects()
                reply = self.call("memory_projects", {}, projects=[PROJECT], **fields)
                self.assertIn("mode=shared", reply.get("systemMessage", ""))
                self.assertNotIn("unexpected-service-text", str(reply) + str(self.lab.state()))
                self.deny("memory_context", CONTEXT)
                self.assertNotIn("access", self.lab.state()["memory"])

    def test_changed_mode_revokes_grants_and_preserves_pending_readback(self):
        self.start()
        self.call("memory_search", dict(CONTEXT, query="record"),
                  memories=[dict(project="beta", id=OTHER)])
        self.call("memory_save", SAVE, id=MID)
        previous = self.lab.state()
        self.projects(mode="personal")
        blocked = self.lab.state()
        for key in ("oauth_write", "project_write", "access", "origins", "candidates"):
            self.assertNotIn(key, blocked["memory"])
        self.assertEqual(previous["pending_save"], blocked["pending_save"])
        self.assertEqual(blocked["memory"]["id"], SESSION)
        self.deny("memory_get", dict(project="beta", id=OTHER))
        self.deny("memory_get", dict(project=PROJECT, id=MID))
        self.deny("memory_save", SAVE)
        self.deny("memory_session_end", dict(project=PROJECT, agent="codex",
                                             session_id=SESSION, summary="Work pending."))
        self.access()
        self.readback()
        self.assertEqual(self.lab.state()["memory"]["verified"], MID)

    def test_grants_from_a_client_without_a_mode_check_require_refresh(self):
        self.start()
        path, = self.lab.data.glob("sessions/*/" + self.lab.sid + "/state.json")
        state = self.lab.state()
        state["memory"].pop("server_mode", None)
        path.write_text(json.dumps(state))
        self.deny("memory_context", CONTEXT)
        self.deny("memory_save", SAVE)
        self.access()
        self.assertEqual(self.pre("memory_save", SAVE), {})

    def test_save_and_retrieve_exact_session_proof(self):
        self.start()
        self.deny("memory_save", {k: v for k, v in SAVE.items() if k != "scope"})
        for change in (dict(scope="personal"), dict(scope="project"), dict(project="beta"),
                       dict(agent="other"), dict(device="other"), dict(session_id="ses-" + "b"*32),
                       dict(topic="overwrite"), dict(refs=["pr:0"]), dict(content="token: private")):
            self.deny("memory_save", SAVE | change)
        self.call("memory_save", SAVE, id=MID)
        self.assertIn("pending_save", self.lab.state())
        self.deny("memory_save", dict(SAVE, request_id="another"))
        self.deny("memory_get", dict(project="beta", id=MID))
        self.readback()
        state = self.lab.state()
        self.assertNotIn("pending_save", state)
        self.assertEqual(state["memory"]["verified"], MID)
        for value in (SAVE["content"], SAVE["title"], SAVE["request_id"]):
            self.assertNotIn(value, json.dumps(state))
        self.lab.finish(memory=MID)
        self.assertEqual(self.lab.event("Stop", stop_hook_active=False), {})
        self.assertEqual(self.lab.state()["outcome"], "complete")

    def test_shared_artifacts_need_valid_formats_and_exact_outgoing_project_links(self):
        self.start()
        refs = ["pr:5", "file:src/main.rs", "commit:" + "b" * 40, "branch:feat/test"]
        for bad in ([], [7], "pr:2", ["pr:5"] * 2, ["file:../project"], ["file:/etc/hosts"], ["file:.env"],
                    ["branch:feat//fix"], ["branch:feat/x.lock"], ["branch:secret/key.pem"],
                    ["commit:abc"], ["pr:-1"], ["pr:42x"], [f"pr:{i}" for i in range(1, 18)]):
            self.deny("memory_save", dict(SAVE, refs=bad))
        self.call("memory_save", dict(SAVE, refs=refs), id=MID)
        links = [LINK] + [dict(relation="REFERENCES", direction="out", target=ref.replace(":", ":alpha:"))
                          for ref in refs]
        self.readback(links=links[0:-1])
        self.assertIn("pending_save", self.lab.state())
        self.readback(links=links)
        self.assertNotIn("pending_save", self.lab.state())
        self.assertNotIn("src/main.rs", json.dumps(self.lab.state()))
        self.call("memory_link", dict(project=PROJECT, id=MID, refs=["pr:6"]), id=MID)
        self.readback(links=links + [dict(relation="REFERENCES", direction="out", target="pr:beta:6")])
        self.assertIn("pending_save", self.lab.state())
        self.readback(links=links + [dict(relation="REFERENCES", direction="out", target="pr:alpha:6")])
        self.assertNotIn("pending_save", self.lab.state())

    def test_lost_save_reply_requires_same_input_or_matching_shared_readback(self):
        self.start()
        self.assertEqual(self.pre("memory_save", SAVE), {})
        self.assertEqual(self.pre("memory_save", SAVE), {})
        self.deny("memory_save", dict(SAVE, request_id="second-key"))
        self.deny("memory_save", dict(SAVE, title="Other content"))
        self.deny("memory_get", dict(project=PROJECT, id=MID))
        self.lab.event("Interrupt")
        self.lab.turn = str(uuid.uuid4())
        self.lab.event("SessionStart", source="resume")
        self.lab.begin()
        self.access()
        self.call("memory_search", dict(CONTEXT, query="record"),
                  memories=[dict(project=PROJECT, id=mid) for mid in (MID, OTHER)])
        self.assertIn("does not verify", str(self.readback(OTHER, content="Different")))
        self.assertIn("pending_save", self.lab.state())
        self.readback()
        self.assertEqual(self.lab.state()["memory"]["verified"], MID)

    def test_setup_requires_each_binding_and_never_switches_a_v1_policy(self):
        lab = self.lab
        new = lab.home / "additional"
        lab.git_init(new)
        setup = ("setup", "--label", "Example", "--project", PROJECT, "--device", "lab")
        self.assertIn("explicit", lab.manage(*setup, cwd=new, success=False))
        self.configure(None, version=1)
        initial = lab.policy.read_bytes()
        self.assertIn("migrate", lab.manage(*setup, "--memory-scope", "shared", "--apply",
                                           cwd=new, success=False))
        self.assertEqual(lab.policy.read_bytes(), initial)
        lab.policy.unlink()
        self.assertIn("memory shared", lab.manage(*setup, "--memory-scope", "shared"))
        self.assertFalse(lab.policy.exists())
        lab.manage(*setup, "--memory-scope", "shared", "--apply")
        self.assertEqual(json.loads(lab.policy.read_text())["version"], 2)
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["memory_scope"], "shared")

    def test_wrong_readback_never_completes_a_shared_save(self):
        self.start()
        self.call("memory_save", SAVE, id=MID)
        for change in (dict(scope="personal"), dict(status="inactive"), dict(agent="other"),
                       dict(content="Other"), dict(links=[]), dict(links=[dict(LINK, direction="in")]),
                       dict(links=[dict(LINK, target="ses-" + "2"*32)])):
            self.readback(**change)
            self.assertNotIn("verified", self.lab.state()["memory"])
            self.assertIn("pending_save", self.lab.state())
        self.readback()
        self.assertEqual(self.lab.state()["memory"]["verified"], MID)

    def test_manual_migration_keeps_identity_but_not_personal_proof(self):
        self.configure(None, version=1)
        self.begin()
        self.projects()
        self.call("memory_context", dict(project=PROJECT, shared=False), memories=[])
        req = dict(WRITE, request_id=self.lab.state()["memory"]["request"])
        self.call("memory_session_start", req, session_id=SESSION)
        before = self.lab.state()
        self.configure()
        self.deny("memory_save", SAVE)
        self.access()
        state = self.lab.state()
        self.assertEqual(state["title"], before["title"])
        self.assertEqual(state["memory"]["id"], SESSION)
        self.deny("memory_session_start", req)
        self.call("memory_save", SAVE, id=MID)
        self.configure(None, version=1)
        self.deny("memory_projects", {})
        self.assertEqual(self.lab.state()["pending_save"]["id"], MID)
