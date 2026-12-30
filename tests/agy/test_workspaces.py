"""Native Antigravity event pairing for a new approved personal checkout."""
import json
import unittest

from tests.codex.test_workspaces import PROJECT, REVISION, selector
from tests.repositories import BINDING, KEY, clone, git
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
                          project_access=[dict(project=PROJECT, role="write", write_consent_required=False)],
                          personal_autosave=dict(version=1, agent="agy", state="unset", revision=None))

    def call(self, op, args, response, eager=False):
        lab = self.lab
        event = (lab.tool("mcp_my-zeta4g_" + op, dict(args, toolSummary="Check")) if eager
                 else lab.memory(op, args))
        self.assertEqual(lab.event("PreToolUse", **event), {"decision": "allow"}, op)
        lab.event("PostToolUse", **event, result=json.dumps(response), error="")
        return lab.invoke(1)

    def denied(self, op, args):
        self.assertEqual(self.lab.event("PreToolUse", **self.lab.memory(op, args)).get("decision"), "deny")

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
        self.assertEqual((cli / "annotations" / (lab.sid + ".pbtxt")).read_text(), 'title:"핸드오프 작성"')
        self.assertFalse(lab.invoke(1))
        self.denied("pantry_connect", self.query)
        self.assertIn("pantry_repository once", self.call("pantry_workspaces", {}, self.policy, eager=True))
        self.denied("pantry_connect", self.query)
        self.assertIn("pantry_connect once", self.call("pantry_repository", self.query, self.missing))
        self.denied("pantry_connect", dict(self.query, project="other"))
        self.denied("memory_projects", {})
        cue = self.call("pantry_connect", self.query, self.resolved, eager=True)
        self.assertIn("repository_binding=" + BINDING, cue)
        self.assertIn("project=" + PROJECT, cue)
        self.assertNotIn("Personal autosave approved", cue)
        self.assertFalse(lab.policy.exists())
        self.denied("memory_projects", {})
        self.denied("memory_context", dict(self.bound, project=PROJECT, shared=False))
        self.call("memory_projects", self.bound, self.grant)
        self.call("memory_context", dict(self.bound, project=PROJECT, shared=False), {"memories": []}, eager=True)
        self.assertEqual(lab.state()["title"]["status"], "managed")
        self.assertNotIn("id", lab.state()["memory"])
        lab.begin()
        self.assertTrue(lab.state()["checks"]["begun"])
        self.assertEqual(lab.state()["title"]["status"], "managed")
        self.assertFalse(lab.invoke())
        self.call("memory_context", dict(self.bound, project=PROJECT, shared=False), {"memories": []})
        self.assertIn("pantry_workspaces once", lab.submit("Fix the search bug"))
        self.denied("memory_projects", self.bound)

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
                self.denied("memory_projects", self.bound)

    def test_existing_account_binding_rechecks_exclusions_connection_and_turn(self):
        lab = self.lab
        self.assertIn("pantry_workspaces", lab.invoke())
        rules = dict(self.policy, excluded=[selector("~/personal/app", "exclude")])
        self.assertNotIn("pantry_repository", self.call("pantry_workspaces", {}, rules))
        self.assertFalse((lab.home / "github-log").exists())
        self.assertIn("pantry_workspaces", lab.submit())
        self.call("pantry_workspaces", {}, self.policy)
        self.assertIn("repository_binding=", self.call("pantry_repository", self.query, self.resolved))
        self.call("memory_projects", self.bound, dict(self.grant, repository_binding="1"*64))
        self.denied("memory_context", dict(self.bound, project=PROJECT, shared=False))
        self.call("memory_projects", self.bound, self.grant)
        self.denied("memory_context", dict(self.bound, project="other", shared=False))
        lab.oauth("https://another.example.invalid/oauth/mcp")
        self.denied("memory_projects", self.bound)

    def test_no_discovery_for_local_opt_out_or_ambiguous_origin(self):
        for prompt in ("Hello", "핸드오프가 뭐야?", "Fix the bug. No memory."):
            self.assertNotIn("pantry_workspaces", self.lab.submit(prompt))
        write_json(self.lab.policy, {"version": 2, "repositories": {}, "account_workspaces": False})
        self.assertNotIn("pantry_workspaces", self.lab.submit("Fix the bug"))
        self.lab.policy.unlink()
        git(self.lab, "remote", "add", "second", "git@github.com:example/fruit.git")
        self.assertNotIn("pantry_workspaces", self.lab.submit())
        self.denied("pantry_workspaces", {})
