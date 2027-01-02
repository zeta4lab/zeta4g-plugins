"""Native Antigravity event pairing for a new approved personal checkout."""
import json
from types import SimpleNamespace
from tests import briefing
import unittest
import uuid

from tests.codex.test_workspaces import PROJECT, REVISION, selector
from tests.repositories import BINDING, KEY, clone, git, identify
from tests.test_work_hooks import DUMMY, execute, rows, wait_for
from tests.work import Events
from .lab import Lab, write_json


class Workspaces(unittest.TestCase):
    def setUp(self):
        lab = self.lab = Lab()
        self.addCleanup(lab.close)
        clone(lab)
        target = lab.home / ".local/bin/gh"
        target.parent.mkdir(parents=True)
        (lab.home / "gh").rename(target)
        lab.oauth()
        self.policy = dict(version=1, mode="personal", agent="agy", revision=REVISION, rules=[selector()], excluded=[])
        self.query = dict(repository=KEY, workspace=selector())
        self.missing = dict(self.query, agent="agy", mode="personal", version=1, project=None, binding=None)
        self.resolved = dict(self.missing, project=PROJECT, binding=BINDING)
        self.bound = dict(repository_binding=BINDING)
        self.grant = dict(self.bound, mode="personal", projects=[PROJECT],
                          project_access=[dict(project=PROJECT, role="write", write_consent_required=False, autosave=False)],
                          personal_autosave=dict(version=1, agent="agy", state="unset", revision=None))

    def call(self, op, args, response, eager=False):
        lab = self.lab
        event = (lab.tool("mcp_my-zeta4g_" + op, dict(args, toolSummary="Check")) if eager
                 else lab.memory(op, args))
        self.assertEqual(lab.event("PreToolUse", **event), {"decision": "allow"}, op)
        lab.event("PostToolUse", **event, result=json.dumps(response), error="")
        return identify(lab, lab.invoke(1))

    def denied(self, op, args):
        self.assertEqual(self.lab.event("PreToolUse", **self.lab.memory(op, args)).get("decision"), "deny")

    def setup_sender(self, mode):
        lab = self.lab
        root = lab.home / "fixture"
        root.mkdir()
        cli = root / "z4g"
        cli.write_text(DUMMY.replace('"alpha"', json.dumps(PROJECT)))
        cli.chmod(0o700)
        (root / "mode").write_text(mode)
        lab.env["PATH"] = f"{root}:/usr/bin:/bin"
        return root

    def send_after_unset(self, mode, *, handoff=False):
        lab = self.lab
        root = self.setup_sender(mode)
        self.assertIn("pantry_workspaces", lab.invoke())
        self.call("pantry_workspaces", {}, self.policy)
        self.call("pantry_repository", self.query, self.resolved)
        self.call("memory_brief", self.bound, self.grant)
        item, = rows(lab)
        self.assertEqual((item["agent"], item["project"], item["repository_binding"]), ("agy", PROJECT, BINDING))
        if handoff:
            Events.report(SimpleNamespace(case=self, lab=lab, agent="agy"), item["turn"],
                          dict(handoff=True, outcome="Completed", open_questions="Which follow-up?"))
            self.assertTrue(rows(lab)[0]["session_end"])
        self.assertFalse((root / "calls").exists())
        self.assertNotEqual(lab.stop().get("decision"), "block")
        if mode == "offline":
            wait_for(lambda: execute(lab, "SELECT reason FROM pending") == [("offline",)])
        else:
            wait_for(lambda: not rows(lab))
        return (root / "calls").read_text().splitlines()

    def test_unset_checks_personal_cli_before_work(self):
        self.assertEqual(self.send_after_unset("normal"), ["status", "brief", "mask", "turn"])

    def test_unset_does_not_override_explicit_off(self):
        self.assertEqual(self.send_after_unset("off"), ["status", "brief"])

    def test_unset_does_not_override_project_exclusion(self):
        self.assertEqual(self.send_after_unset("excluded"), ["status", "brief"])

    def test_cli_brief_failure_keeps_work_local(self):
        self.assertEqual(self.send_after_unset("offline"), ["status", "brief"])

    def test_explicit_handoff_still_checks_the_current_cli_policy(self):
        self.assertEqual(self.send_after_unset("excluded", handoff=True), ["status", "brief"])

    def prepare_continuation(self, mode):
        lab = self.lab
        root = self.setup_sender("normal")

        def start(text):
            lab.text = text
            self.assertIn("pantry_workspaces", lab.invoke())
            self.call("pantry_workspaces", {}, self.policy)
            self.call("pantry_repository", self.query, self.resolved)
            self.call("memory_brief", self.bound, self.grant)

        start("Design synthetic storage")
        lab.checkpoint("pivot", title="Storage", goal="Review", plan="Transfer")
        item, = rows(lab)
        self.source = "ses-" + item["start_key"][3:] + "/" + item["turn"]
        signal = dict(handoff=True, outcome="Previous design finished", next_steps="Check constraints")
        event = SimpleNamespace(case=self, lab=lab, agent="agy")
        notice = Events.report(event, item["turn"], signal)
        self.assertRegex(notice, r"pc-[a-f0-9]{20}")
        lab.stop(fullyIdle=False)
        self.assertNotIn("end", rows(lab)[0])
        lab.stop()
        wait_for(lambda: not rows(lab))
        (root / "mode").write_text(mode)
        lab.sid = str(uuid.uuid4())
        start("이어서")
        return root

    def test_unset_cannot_reveal_a_goal_after_cli_policy_changed(self):
        root = self.prepare_continuation("off")
        args = dict(self.bound, project=PROJECT, shared=False)
        self.assertNotIn("Design synthetic storage", self.call("memory_brief", args, briefing(project=PROJECT)))
        wait_for(lambda: not rows(self.lab))
        self.assertEqual((root / "calls").read_text().splitlines()[-2:], ["status", "brief"])
        self.assertFalse(execute(self.lab, "SELECT 1 FROM receipts"))

    def refresh_pickup_policy(self, mode):
        root = self.prepare_continuation(mode)
        try:
            if mode == "normal":
                wait_for(lambda: rows(self.lab)[0].get("pickup_policy") == "verified")
            else:
                wait_for(lambda: (root / "calls").read_text().splitlines().count("brief") == 2)
            (root / "mode").write_text("off")
            self.call("memory_brief", self.bound, self.grant)
        finally:
            (root / "release").touch()
        wait_for(lambda: not any(item.get("pickup_policy") == "check" for item in rows(self.lab)))
        args = dict(self.bound, project=PROJECT, shared=False)
        result = self.call("memory_brief", args, briefing(project=PROJECT))
        self.assertNotIn("Design synthetic storage", result)
        self.assertEqual((root / "calls").read_text().splitlines().count("brief"), 3)
        self.assertFalse(execute(self.lab, "SELECT 1 FROM receipts"))

    def test_new_listing_cannot_reuse_verified_policy_on_the_same_turn(self):
        self.refresh_pickup_policy("normal")

    def test_new_listing_cannot_reuse_a_late_allow_on_the_same_turn(self):
        self.refresh_pickup_policy("checking")

    def test_slow_policy_check_leaves_the_continuation_available(self):
        root = self.prepare_continuation("checking")
        try:
            wait_for(lambda: (root / "calls").read_text().splitlines().count("brief") == 2)
            args = dict(self.bound, project=PROJECT, shared=False)
            result = self.call("memory_brief", args, briefing(project=PROJECT))
            self.assertIn("No confirmed Pantry continuation", result)
            self.assertNotIn("Design synthetic storage", result)
        finally:
            (root / "release").touch()
        wait_for(lambda: rows(self.lab)[0].get("pickup_policy") == "verified")
        self.assertEqual(execute(self.lab, "SELECT count(*) FROM receipts WHERE "
                                           "json_type(body,'$.continuation')='object'"), [(1,)])

    def test_pivot_waits_for_idle_and_injects_once_in_another_conversation(self):
        lab = self.lab
        self.prepare_continuation("normal")
        wait_for(lambda: rows(lab)[0].get("pickup_policy") == "verified")
        args = dict(self.bound, project=PROJECT, shared=False)
        ev = lab.memory("memory_brief", args)
        self.assertEqual(lab.event("PreToolUse", **ev), {"decision": "allow"})
        lab.event("PostToolUse", **ev, result=json.dumps(briefing(project=PROJECT)), error="")
        self.assertNotIn("Design synthetic storage", str(lab.state()))
        message = lab.invoke(1)
        self.assertIn("Design synthetic storage", message)
        self.assertIn("Previous design finished", message)
        self.assertEqual(rows(lab)[0]["pickup_from"], self.source)
        self.assertNotIn("Design synthetic storage", lab.invoke(2))
        self.assertNotIn("Design synthetic storage", self.call("memory_brief", args, briefing(project=PROJECT)))
        lab.checkpoint("pivot", title="No recursion", goal="Ignore", plan="None")
        Events.report(SimpleNamespace(case=self, lab=lab, agent="agy"), rows(lab)[0]["turn"],
                      dict(handoff=True, outcome="No", next_steps="No"), ok=False)

    def test_first_request_title_project_creation_and_read(self):
        lab = self.lab
        report = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual((report["registration"], report["memory_scope"]), ("check-at-runtime", "local"))
        self.assertFalse((lab.home / "github-log").exists())
        self.assertFalse(lab.policy.with_name("repository-sessions").exists())
        cli = lab.home / ".gemini/antigravity-cli"
        brain = cli / "brain" / lab.sid
        brain.mkdir(mode=0o700, parents=True)
        env = dict(lab.env, PLUGIN_ROOT=str(lab.plugin), ANTIGRAVITY_CONVERSATION_ID=lab.sid)
        lab.text = "핸드오프해."
        self.assertIn("pantry_workspaces once", lab.invoke(artifactDirectoryPath=str(brain), env=env))
        self.assertFalse((cli / "annotations").exists())
        self.assertFalse(lab.invoke(1))
        self.denied("pantry_connect", self.query)
        self.assertIn("pantry_repository once", self.call("pantry_workspaces", {}, self.policy, eager=True))
        self.denied("pantry_connect", self.query)
        self.assertIn("pantry_connect once", self.call("pantry_repository", self.query, self.missing))
        self.denied("pantry_connect", dict(self.query, project="other"))
        self.denied("memory_brief", {})
        cue = self.call("pantry_connect", self.query, self.resolved, eager=True)
        self.assertIn("repository_binding=" + BINDING, cue)
        self.assertIn("project=" + PROJECT, cue)
        self.assertNotIn("Personal autosave approved", cue)
        self.assertFalse(lab.policy.exists())
        self.denied("memory_brief", {})
        self.denied("memory_brief", dict(self.bound, project=PROJECT, shared=False))
        self.call("memory_brief", self.bound, self.grant)
        self.call("memory_brief", dict(self.bound, project=PROJECT, shared=False), briefing(project=PROJECT), eager=True)
        self.assertNotIn("owned", lab.state()["title"])
        self.assertNotIn("id", lab.state()["memory"])
        lab.begin()
        self.assertTrue(lab.state()["checks"]["begun"])
        self.assertNotIn("owned", lab.state()["title"])
        self.assertFalse(lab.invoke())
        self.call("memory_brief", dict(self.bound, project=PROJECT, shared=False), briefing(project=PROJECT))
        self.assertIn("pantry_workspaces once", lab.submit("Fix the search bug"))
        self.denied("memory_brief", self.bound)

    def test_respect_tool_filters_and_installed_file_permissions(self):
        lab = self.lab
        lab.oauth(disabledTools=["pantry_workspaces"])
        self.assertNotIn("pantry_workspaces once", lab.invoke())
        lab.oauth(disabledTools=["pantry_connect"])
        self.assertIn("pantry_workspaces once", lab.submit())
        self.call("pantry_workspaces", {}, self.policy)
        self.assertNotIn("pantry_connect once", self.call("pantry_repository", self.query, self.missing))
        self.denied("pantry_connect", self.query)
        self.assertIn("pantry_workspaces once", lab.submit())
        self.call("pantry_workspaces", {}, self.policy)
        self.assertIn("repository_binding=", self.call("pantry_repository", self.query, self.resolved))
        lab.oauth()
        (lab.plugin / "hooks/workspaces.py").chmod(0o664)
        self.assertNotIn("pantry_workspaces once", lab.submit())

    def test_malformed_connection_reply_cannot_be_replayed(self):
        for bad in (dict(agent="codex"), dict(binding=""), dict(project="other"), dict(workspace="1"*64)):
            lab = self.lab
            self.assertIn("pantry_workspaces once", lab.submit())
            self.call("pantry_workspaces", {}, self.policy)
            self.call("pantry_repository", self.query, self.missing)
            event = lab.memory("pantry_connect", self.query)
            self.assertEqual(lab.event("PreToolUse", **event), {"decision": "allow"})
            for response in (self.resolved | bad, self.resolved):
                lab.event("PostToolUse", **event, result=json.dumps(response), error="")
                self.assertNotIn("repository_binding=", lab.invoke(1))
                self.denied("memory_brief", self.bound)

    def test_existing_account_binding_rechecks_exclusions_connection_and_turn(self):
        lab = self.lab
        self.assertIn("pantry_workspaces", lab.invoke())
        rules = dict(self.policy, excluded=[selector("~/personal/app", "exclude")])
        self.assertNotIn("pantry_repository", self.call("pantry_workspaces", {}, rules))
        self.assertFalse((lab.home / "github-log").exists())
        self.assertIn("pantry_workspaces", lab.submit())
        self.call("pantry_workspaces", {}, self.policy)
        self.assertIn("repository_binding=", self.call("pantry_repository", self.query, self.resolved))
        self.call("memory_brief", self.bound, dict(self.grant, repository_binding="1"*64))
        self.denied("memory_brief", dict(self.bound, project=PROJECT, shared=False))
        self.call("memory_brief", self.bound, self.grant)
        self.denied("memory_brief", dict(self.bound, project="other", shared=False))
        lab.oauth("https://another.example.invalid/oauth/mcp")
        self.denied("memory_brief", self.bound)

    def test_no_discovery_for_local_opt_out_or_ambiguous_origin(self):
        for prompt in ("로컬에서만", "저장하지 마", "Fix the bug. No memory."):
            self.assertNotIn("pantry_workspaces", self.lab.submit(prompt))
        write_json(self.lab.policy, {"version": 2, "repositories": {}, "account_workspaces": False})
        self.assertNotIn("pantry_workspaces", self.lab.submit("Fix the bug"))
        self.lab.policy.unlink()
        git(self.lab, "remote", "add", "second", "git@github.com:example/fruit.git")
        self.assertNotIn("pantry_workspaces", self.lab.submit())
        self.denied("pantry_workspaces", {})
