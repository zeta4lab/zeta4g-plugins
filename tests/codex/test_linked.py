"""Approvals and the global path gate in linked worktrees that follow a registered main checkout."""
import json
import subprocess
import sys
import unittest
import uuid

from tests.autosave import URL, approved, setup_pair
from tests.claude.lab import write_json
from tests.repositories import HOOKS, git, prepare
from tests.work import rows

DATA = "3" * 64
STATUS = "import sys, json; sys.path.insert(0, sys.argv[1]); import global_gate; print(json.dumps(global_gate.status(True)))"


def link(clients):
    lab = clients[0].lab
    main, tree = lab.repo, lab.home / "linked"
    git(lab, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "Fixture")
    git(lab, "worktree", "add", "-q", "--detach", str(tree))
    enter(clients, tree)
    return main, tree


def enter(clients, root):
    for client in clients:
        client.lab.repo = root
        client.lab.sid = str(uuid.uuid4())


class LinkedApprovals(unittest.TestCase):
    def setUp(self):
        self.pair = self.x, self.c = setup_pair(self)

    def states(self):
        return self.x.status(), self.c.status()

    def test_main_checkout_approval_covers_the_worktree_until_changed_there(self):
        self.c.configure("--both", "--enable", "--apply")
        main, tree = link(self.pair)
        self.assertEqual(self.states(), ("enabled", "enabled"))
        for client in self.pair:
            client.begin()
            client.access()
        self.assertEqual({item["agent"] for item in rows(self.c.lab)}, {"codex", "claude"})
        self.c.configure("--disable", "--apply")
        self.assertEqual(self.states(), ("enabled", "off"))
        self.assertEqual([item["agent"] for item in rows(self.c.lab)], ["codex"])
        enter(self.pair, main)
        self.assertEqual(self.states(), ("enabled", "enabled"))
        self.c.configure("--both", "--disable", "--apply")
        enter(self.pair, tree)
        self.assertEqual(self.states(), ("off", "off"))
        self.assertEqual(rows(self.c.lab), [])
        self.assertNotIn("Check account autosave", str(self.x.submit()))
        # A choice made in the worktree applies there only.
        self.x.configure("--both", "--enable", "--apply")
        self.assertEqual(self.states(), ("enabled", "enabled"))
        enter(self.pair, main)
        self.assertEqual(self.states(), ("off", "off"))

    def test_revoked_or_changed_main_registration_ends_the_approval(self):
        self.c.configure("--both", "--enable", "--apply")
        link(self.pair)
        self.x.begin()
        self.x.access()
        cfg = json.loads(self.x.lab.policy.read_bytes())
        entry, = cfg["repositories"].values()
        entry["device"] = "other"
        write_json(self.x.lab.policy, cfg)
        self.assertEqual(self.states(), ("review", "enabled"))
        write_json(self.x.lab.policy, dict(cfg, repositories={}))
        self.x.denied("brief", {})

    def test_account_approval(self):
        link(self.pair)
        for client in self.pair:
            approved(client)


class LinkedGate(unittest.TestCase):
    def setUp(self):
        self.x, _ = prepare(self)
        lab = self.x.lab
        policy = json.loads(lab.policy.read_bytes())
        self.connection = policy["account_repositories"]["connection"]
        self.main = lab.repo
        policy["repositories"][str(lab.repo)] = dict(
            label="Example", project="alpha", device="lab", mode="write", url=URL,
            automatic_sessions=False, memory_scope="personal")
        write_json(lab.policy, policy)
        self.tree = lab.home / "linked"
        git(lab, "worktree", "add", "-q", "--detach", str(self.tree))
        enter([self.x], self.tree)

    def test_worktree_is_personal_only_while_its_main_checkout_is_registered(self):
        lab = self.x.lab
        lab.event("SessionStart", source="startup")
        report = self.x.gate()
        self.assertEqual((report["scope"], report["project"], report["registration"]),
                         ("personal", "alpha", "checkout"), report)
        self.assertNotIn("start_request_id", report)
        self.assertNotIn("session_id", report)
        policy = json.loads(lab.policy.read_bytes())
        policy["repositories"] = {}
        write_json(lab.policy, policy)
        self.assertEqual(self.x.gate()["scope"], "local")

    def legacy(self):
        lab = self.x.lab
        scripts = lab.home / ".agents/skills/pantry/scripts"
        output = subprocess.check_output([sys.executable, "-I", "-B", "-c", STATUS, str(scripts)], text=True,
                                         cwd=lab.repo, env=dict(lab.env, CODEX_THREAD_ID=lab.sid))
        return json.loads(output)

    def test_legacy_allowlist_needs_the_main_checkout(self):
        lab = self.x.lab
        with lab.config.open("a") as output:
            print('[marketplaces.zeta4g]\nsource = "https://github.com/zeta4lab/zeta4g-plugins.git"', file=output)
        keys = [f"zeta4g-pantry@zeta4g:hooks/hooks.json:{name}:0:0" for name in HOOKS if name != "permission_request"]
        native = dict(pin=self.connection["pin"], plugin_data=DATA, hook_keys=keys, extra_paths={},
                      paths={str(self.main.relative_to(lab.home)): "alpha"})
        skills = lab.policy.with_name("skills.json")
        write_json(skills, dict(version=2, server="my-zeta4g", device="lab", codex_pantry=native, paths={}))
        self.assertEqual(self.legacy()["session_status"], "awaiting_hook")
        lab.event("SessionStart", source="startup")
        report = self.legacy()
        self.assertEqual((report["scope"], report["project"]), ("personal", "alpha"), report)
        self.assertNotIn("start_request_id", report)
        self.assertNotIn("session_id", report)
        write_json(skills, dict(version=2, server="my-zeta4g", device="lab", paths={},
                                codex_pantry=dict(native, paths={})))
        self.assertEqual(self.legacy()["scope"], "local")
        lab.repo = self.main
        self.assertEqual(self.legacy()["reason"], "unregistered")
