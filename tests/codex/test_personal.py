"""Explicit personal OAuth bindings use the owner's project across devices."""

import json
import uuid

from tests import briefing, paths, trace

from .lab import TOOLS
from .test_shared import LINK, MID, OTHER, PROJECT, SAVE, SESSION, WRITE, ScopedCase


CONTEXT = dict(project=PROJECT, shared=False)
SEARCH = dict(CONTEXT, query="handoff")
ROW = dict(project=PROJECT, id=MID)
GET = dict(project=PROJECT, ids=[MID])
PERSONAL = dict(SAVE, scope="personal")
END = dict(project=PROJECT, agent="codex", session_id=SESSION, summary="Work pending.")


class PersonalTests(ScopedCase):
    scope = "personal"

    def test_explicit_setup_and_diagnostics_do_not_contact_server(self):
        lab = self.lab
        lab.policy.unlink()
        setup = ("setup", "--label", "Example", "--project", PROJECT,
                 "--device", "lab", "--memory-scope", "personal")
        self.assertIn("memory personal", lab.manage(*setup))
        self.assertFalse(lab.policy.exists())
        lab.manage(*setup, "--apply")
        self.assertEqual(json.loads(lab.policy.read_text())["version"], 2)
        diagnosis = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual(diagnosis["memory_scope"], "personal")
        self.assertEqual(diagnosis["required_server_mode"], "personal")
        self.assertIn("mode=personal", lab.manage("doctor"))
        self.assertEqual(diagnosis["requested_access"], "read")
        self.assertEqual(diagnosis["live_mcp"], "not_checked")
        self.assertFalse(diagnosis["automatic_sessions"])
        self.assertFalse(lab.data.exists())
        startup = str(self.begin())
        for text in ("mode=personal", "shared=false", "scope=personal"):
            self.assertIn(text, startup)
        self.assertNotIn("scope=shared", startup)
        self.access()
        status = str(lab.checkpoint("status"))
        self.assertIn('"observed_server_mode":"personal"', status)
        self.deny("memory_session_start", dict(WRITE, request_id="attempt"))
        self.deny("memory_save", PERSONAL)

    def test_failed_result_requires_a_fresh_grant_without_losing_receipts(self):
        self.start()
        self.call("memory_search", SEARCH, memories=[ROW])
        self.call("memory_save", PERSONAL, id=MID, similar=[])
        self.assertEqual(self.pre("memory_get", GET), {})
        reply = self.lab.event("PostToolUse", tool_name=TOOLS + "memory_get", tool_input=GET,
                               tool_use_id=self.call_id,
                               tool_response={"isError": True, "content": [{"text": "untrusted-error"}]})
        self.assertIn("unverified", reply["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("untrusted-error", str(reply))
        state = self.lab.state()
        self.assertNotIn("id", state["memory"])
        self.assertEqual(state["pending_save"]["id"], MID)
        for key in ("access", "oauth_write", "project_write", "origins", "candidates", "server_mode"):
            self.assertNotIn(key, state["memory"])
        self.deny("memory_get", GET)
        self.deny("memory_search", SEARCH)
        self.deny("memory_session_end", END)
        self.access()
        self.readback()
        self.assertEqual(self.lab.state()["memory"]["verified"], MID)

    def test_mode_mismatch_or_unknown_blocks_reads_and_session_operations(self):
        self.start()
        for fields in ({"mode": "shared"}, {}, {"mode": ["personal"]},
                       {"mode": "untrusted-text"}, {"mode": "PERSONAL"}):
            with self.subTest(fields=fields):
                self.access()
                reply = self.call("memory_brief", {}, projects=[PROJECT], **fields)
                self.assertIn("mode=personal", reply["systemMessage"])
                self.assertIn("mode=personal", reply["hookSpecificOutput"]["additionalContext"])
                self.assertNotIn("untrusted-text", str(reply) + str(self.lab.state()))
                self.assertNotIn("id", self.lab.state()["memory"])
                for tool, args in (("memory_brief", CONTEXT), ("memory_search", SEARCH),
                                   ("memory_get", GET), ("memory_save", PERSONAL),
                                   ("memory_session_end", END)):
                    self.deny(tool, args)
        self.assertIn("mode=personal", self.lab.event("Stop", stop_hook_active=False)["systemMessage"])
        self.access()
        self.deny("memory_session_end", END)
        self.assertEqual(self.pre("memory_save", PERSONAL), {})

    def test_explicit_false_filters_and_single_project_even_with_other_grants(self):
        self.begin()
        self.deny("memory_brief", CONTEXT)
        self.projects()
        for args in (dict(project=PROJECT), dict(CONTEXT, shared=0), dict(CONTEXT, shared=True),
                     dict(CONTEXT, session_id=SESSION), dict(CONTEXT, project="beta")):
            self.deny("memory_brief", args)
            self.deny("memory_search", dict(args, query="handoff"))
        self.deny("memory_search", dict(SEARCH, include_history=True))
        self.deny("memory_stats", dict(project=PROJECT))
        self.deny("memory_trace", trace(1, shared=True))
        self.deny("memory_trace", dict(project=PROJECT, pr_number=1))
        self.call("memory_trace", trace(1), **paths(1, ROW))
        self.assertEqual(self.pre("memory_get", GET), {})

    def test_other_device_must_be_active_personal_in_same_project(self):
        self.begin()
        self.projects()
        self.call("memory_brief", CONTEXT, **briefing([
            dict(ROW, project="beta"), dict(ROW, scope="project"), dict(ROW, scope="shared"),
            dict(ROW, status="superseded")]))
        self.deny("memory_get", GET)
        self.deny("memory_get", dict(GET, project="beta"))
        self.call("memory_search", SEARCH, memories=[dict(ROW, title="Untrusted preview")])
        self.deny("memory_get", dict(GET, ids=[OTHER]))
        self.deny("memory_get", dict(GET, history=1))
        record = dict(ROW, scope="personal", status="active", device="other",
                      agent="different", content="Private example")
        for change in (dict(scope="shared"), dict(scope="project"), dict(status="inactive"),
                       dict(id=OTHER), dict(project="beta")):
            self.assertIn("Discard", str(self.call("memory_get", GET, items=[dict(memory=record | change, links=[])])))
        self.assertEqual(self.call("memory_get", GET, items=[dict(memory=record, links=[])]), {})
        state = self.lab.state()
        self.assertNotIn("verified", state["memory"])
        self.assertEqual(len(state["memory"]["origins"]), 1)
        for value in ("Untrusted preview", "Private example", MID, '"beta"'):
            self.assertNotIn(value, json.dumps(state))

    def test_bridge_rejects_another_subject_even_with_the_same_project_and_agent(self):
        lab = self.lab
        lab.configure(lab.synthetic_bridge(), auto=False)
        self.configure("personal")
        self.start()
        self.call("memory_search", SEARCH, memories=[ROW])
        result = self.readback(subject="another-owner")
        self.assertIn("Discard", result["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.readback(subject="testing", device="other"), {})
        self.call("memory_save", PERSONAL, id=MID, similar=[])
        self.readback(subject="another-owner")
        self.assertIn("pending_save", lab.state())
        self.assertNotIn("verified", lab.state()["memory"])
        self.readback(subject="testing")
        self.assertEqual(lab.state()["memory"]["verified"], MID)

    def test_manual_bridge_write_policy_cannot_override_effective_read_access(self):
        lab = self.lab
        lab.configure(lab.synthetic_bridge(), auto=False)
        self.configure("personal")
        self.begin()
        for role, consent in (("read", False), ("write", True), ("write", None)):
            self.projects(role, consent)
            self.call("memory_brief", CONTEXT, **briefing())
            self.deny("memory_save", PERSONAL)
        self.access()
        self.deny("memory_session_start", dict(WRITE, request_id="retired"))
        self.projects("read", False)
        self.call("memory_brief", CONTEXT, **briefing())
        self.deny("memory_save", PERSONAL)
        self.deny("memory_session_end", END)

    def test_missing_project_or_access_never_bootstraps_a_project(self):
        self.begin()
        row = dict(project=PROJECT, role="write", write_consent_required=False)
        for projects, access in (([], []), (["beta"], [row]), ([PROJECT], []), ([PROJECT, PROJECT], [row]),
                                 ([PROJECT], [row, row]), ([PROJECT], [dict(row, role="invalid")])):
            reply = self.call("memory_brief", {}, mode="personal", project_creation="on_first_save",
                              projects=projects, project_access=access)
            self.assertIn("project access unverified", reply["hookSpecificOutput"]["additionalContext"])
            self.deny("memory_brief", CONTEXT)
            self.deny("memory_save", PERSONAL)
        for role, pending in (("read", False), ("read", True), ("write", True), ("write", None)):
            self.projects(role, pending)
            self.call("memory_brief", CONTEXT, **briefing())
            self.deny("memory_save", PERSONAL)
        self.projects()
        self.deny("memory_save", PERSONAL)
        self.call("memory_brief", CONTEXT, **briefing())
        self.assertEqual(self.pre("memory_save", PERSONAL), {})

    def test_turn_or_failed_refresh_revokes_cached_grants(self):
        self.start()
        self.call("memory_search", SEARCH, memories=[ROW])
        self.assertEqual(self.pre("memory_brief", {}), {})
        for tool, args in (("memory_get", GET), ("memory_save", PERSONAL),
                           ("memory_session_end", END)):
            self.deny(tool, args)
        self.access()
        self.lab.turn = str(uuid.uuid4())
        self.deny("memory_brief", CONTEXT)
        self.lab.event("UserPromptSubmit", prompt="Review the new task")
        self.deny("memory_brief", CONTEXT)
        self.deny("memory_session_end", END)
        self.access()
        self.assertEqual(self.pre("memory_brief", {}), {})
        self.lab.event("PostToolUse", tool_name=TOOLS + "memory_brief", tool_use_id=self.call_id,
                       tool_input={}, tool_response={"isError": True})
        self.deny("memory_search", SEARCH)
        self.deny("memory_save", PERSONAL)
        self.deny("memory_session_end", END)

    def test_independent_save_requires_same_device_scope_consent_and_basis(self):
        self.start()
        self.deny("memory_save", {k: v for k, v in PERSONAL.items() if k != "scope"})
        self.deny("memory_save", {k: v for k, v in PERSONAL.items() if k != "device"})
        for change in (dict(scope="shared"), dict(scope="project"), dict(project="beta"),
                       dict(agent="other"), dict(device="other"), dict(session_id="ses-"+"b"*32),
                       dict(refs=["pr:0"]), dict(topic="replace"), dict(content="token: private")):
            self.deny("memory_save", PERSONAL | change)
        self.projects("read", True)
        self.call("memory_brief", CONTEXT, **briefing())
        self.deny("memory_save", PERSONAL)
        self.deny("memory_session_end", END)
        self.access()
        self.call("memory_save", PERSONAL, id=MID, similar=[])
        self.projects(mode="shared")
        self.deny("memory_get", GET)
        self.assertEqual(self.lab.state()["pending_save"]["id"], MID)
        self.access()
        for change in (dict(device="other"), dict(agent="other"), dict(scope="shared"),
                       dict(status="superseded"), dict(project="beta"), dict(title="changed"),
                       dict(links=[LINK]), dict(basis="user_stated"),
                       dict(links=[dict(LINK, target="ses-"+"c"*32)])):
            self.readback(**change)
            self.assertNotIn("verified", self.lab.state()["memory"])
            self.assertIn("pending_save", self.lab.state())
        self.readback()
        self.assertEqual(self.lab.state()["memory"]["verified"], MID)
        self.lab.finish(memory=MID)
        self.assertEqual(self.lab.event("Stop", stop_hook_active=False), {})

    def test_interrupted_save_is_not_replayed_in_another_scope(self):
        self.start()
        self.assertEqual(self.pre("memory_save", PERSONAL), {})
        self.assertEqual(self.pre("memory_save", PERSONAL), {})
        self.deny("memory_save", dict(PERSONAL, request_id="second"))
        self.deny("memory_save", dict(PERSONAL, title="changed"))
        self.configure("shared")
        self.deny("memory_brief", {})
        self.configure("personal")
        self.lab.event("Interrupt")
        self.lab.turn = str(uuid.uuid4())
        self.lab.event("SessionStart", source="resume")
        self.lab.begin()
        self.access()
        self.deny("memory_get", GET)
        self.call("memory_search", SEARCH, memories=[ROW])
        self.readback()
        self.assertEqual(self.lab.state()["memory"]["verified"], MID)

    def test_v1_personal_never_supplies_an_unchecked_v2_grant(self):
        self.configure(None, version=1)
        self.start()
        before = self.lab.state()
        before["memory"]["id"] = SESSION
        path, = self.lab.data.glob("sessions/*/" + self.lab.sid + "/state.json")
        path.write_text(json.dumps(before))
        self.configure("personal")
        self.deny("memory_save", PERSONAL)
        self.deny("memory_brief", CONTEXT)
        self.access()
        state = self.lab.state()
        self.assertEqual(state["memory"]["id"], before["memory"]["id"])
        self.assertEqual(state["title"], before["title"])
        self.assertEqual(state["policy_version"], 2)
        self.deny("memory_session_start", dict(WRITE, request_id="retired"))

    def test_beta4_shared_checkpoint_cannot_supply_personal_grants_or_proof(self):
        lab = self.lab
        self.scope = "shared"
        self.configure(self.scope)
        self.start()
        lab.checkpoint("protect")
        self.call("memory_save", SAVE, id=MID, similar=[])
        self.readback()
        self.configure("personal")
        self.deny("memory_brief", {})  # An unconsumed write still belongs to its old scope.
        self.configure("shared")
        lab.finish(memory=MID)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
        state = lab.state()
        # beta.4 did not attest the server mode or store a policy version.
        state.pop("policy_version")
        state["memory"]["id"] = SESSION
        state["memory"].pop("server_mode")
        state["memory"]["oauth_write"] = state["memory"].pop("project_write")
        path, = lab.data.glob("sessions/*/*/state.json")
        path.write_text(json.dumps(state))
        self.scope = "personal"
        self.configure(self.scope)
        lab.event("SessionStart", source="resume")
        lab.turn = str(uuid.uuid4())
        lab.begin()
        restored = lab.state()
        self.assertEqual(restored["scope"], state["scope"])
        self.assertEqual(restored["title"]["status"], "protected")
        self.assertEqual(restored["memory"]["id"], SESSION)
        self.assertEqual(restored["memory_scope"], "personal")
        for key in ("access", "server_mode", "oauth_write", "project_write", "verified", "last_save"):
            self.assertNotIn(key, restored["memory"])
        self.deny("memory_brief", CONTEXT)
        self.access()
        self.deny("memory_get", GET)
        self.deny("memory_save", SAVE)
        self.deny("memory_session_start", dict(WRITE, request_id="retired"))
        self.assertIn("Could not verify", lab.finish(memory=MID)["systemMessage"])

    def test_new_personal_checkout_preserves_existing_local_and_shared_bindings(self):
        lab = self.lab
        saved = json.loads(lab.policy.read_text())
        row = saved["repositories"].pop(str(lab.repo))
        for scope in ("local", "shared"):
            path = lab.home / scope
            lab.git_init(path)
            saved["repositories"][str(path)] = dict(row, memory_scope=scope)
        lab.policy.write_text(json.dumps(saved))
        original = lab.config.read_bytes()
        lab.manage("setup", "--label", "Example", "--project", PROJECT, "--device", "lab",
                   "--memory-scope", "personal", "--apply")
        updated = json.loads(lab.policy.read_text())
        self.assertEqual(updated["repositories"].pop(str(lab.repo))["memory_scope"], "personal")
        self.assertEqual(updated, saved)
        self.assertEqual(lab.config.read_bytes(), original)
        lab.repo = lab.home / "local"
        self.assertIn("Local checkpoints only", str(self.begin()))
        self.deny("memory_brief", {})
        lab.finish(memory="local")
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
