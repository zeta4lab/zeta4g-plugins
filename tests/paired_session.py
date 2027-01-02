"""Race both native CLIs in one temporary home against a loopback-only HTTPS peer."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier
import unittest

from tests import briefing

from tests.autosave import REPORT, approval, share_checkout
from tests.work import rows
from tests.claude import session as claude
from tests.codex import session as codex


class PairedSession(unittest.TestCase):
    def test_account_consent_independent_profiles(self):
        self.check_account(False)

    def test_account_repository_independent_profiles(self):
        self.check_account(True)

    def test_account_workspace_independent_profiles(self):
        self.check_account(True, workspace=True)

    def test_new_folder_project_first_prompt(self):
        self.check_account(True, workspace=True, missing=True)

    def check_account(self, registered, workspace=False, missing=False):
        from tests.codex.test_workspaces import PROJECT, REVISION, selector
        from tests.repositories import clone, profile, BINDING, KEY
        project = PROJECT if missing else "alpha"
        x = codex.Lab()
        self.addCleanup(x.close)
        c = claude.Lab(install=False)
        self.addCleanup(c.close)
        self.assertNotEqual(x.home, c.home)
        if registered:
            clone(x, "projects")
            clone(c, "projects" if workspace else "other-personal")
        log = c.home / "synthetic"
        barrier = Barrier(2)

        class Account(claude.Personal):
            def respond(self, name, args):
                if registered:
                    registration = dict(repository=KEY)
                    if workspace:
                        rule = selector("~/projects example")
                        registration["workspace"] = rule
                        if name == "pantry_workspaces" and args == {}:
                            return dict(version=1, agent=self.identity["agent"], mode="personal",
                                        revision=REVISION, rules=[rule], excluded=[])
                    if missing and name == "pantry_repository" and args == registration:
                        return dict(version=1, **registration, binding=None, project=None,
                                    agent=self.identity["agent"], mode="personal")
                    if name == ("pantry_connect" if missing else "pantry_repository") and args == registration:
                        return dict(version=1, **registration, binding=BINDING, project=project,
                                    agent=self.identity["agent"], mode="personal")
                    if args.get("repository_binding") != BINDING:
                        raise AssertionError("Missing repository selection")
                    if "project" in args and args["project"] != project:
                        raise AssertionError("Wrong project")
                if name == "memory_brief" and "project" not in args:
                    grant = dict(approval(self), projects=[project], **args)
                    grant["project_access"][0]["project"] = project
                    return grant
                if name == "memory_brief" and args["project"] == project and args["shared"] is False:
                    return briefing(project=project)
                raise AssertionError("Unexpected account operation")

        left_peer, right_peer = Account(c, barrier), Account(c, barrier)
        right_peer.check_first_title = missing
        left_peer.identity = dict(project="alpha", agent="codex", device="lab")
        left_peer.registered = right_peer.registered = registered
        left_peer.workspace = right_peer.workspace = workspace
        with (claude.https_peer(c, log, right_peer, left_peer) as endpoint, claude.serve(codex.Model) as xm,
              claude.serve(claude.Fixture) as cm):
            cert = c.env["NODE_EXTRA_CA_CERTS"]
            x.env.update(SSL_CERT_FILE=cert, CODEX_CA_CERTIFICATE=cert)
            codex.install(x, endpoint)
            claude.install(c, write=True)
            xm.count, xm.lab, xm.barrier = 0, x, barrier
            cm.counts, cm.personal = [], right_peer
            if registered:
                for lab, device in ((x, "lab"), (c, "workstation")):
                    if workspace:
                        lab.policy.unlink()
                        gh = lab.home / ".local/bin/gh"
                        gh.parent.mkdir(parents=True, exist_ok=True)
                        (lab.home / "gh").rename(gh)
                    else:
                        lab.policy.write_text(json.dumps({"version": 2, "repositories": {}}))
                        lab.manage(*profile(lab, device, lab.repo.parent), "--apply")
            with ThreadPoolExecutor(2) as pool:
                first = pool.submit(codex.native, x, xm)
                second = pool.submit(claude.native, c, cm)
                left, approvals = first.result()
                right, transport = second.result()
        self.assertEqual(transport, "oauth")
        self.assertFalse(barrier.broken)
        expected = dict(memory_brief=4)
        if registered:
            expected["pantry_repository"] = 2
            self.assertNotIn("owned", right["title"])
            self.assertTrue(right["title"]["advised"])
            self.assertEqual(right["pending_title"], "Verify recovery")
            for lab in (x, c):
                self.assertEqual((lab.home / "github-log").read_text().splitlines(), ["lookup"])
        if workspace:
            expected["pantry_workspaces"] = 2
            self.assertFalse(x.policy.exists() or c.policy.exists())
        if missing:
            expected["pantry_connect"] = 2
        self.assertEqual(Counter(log.read_text().splitlines()), expected)
        self.assertEqual(approvals, int(registered) + int(workspace) + int(missing))
        for agent, lab, data in (("codex", x, left), ("claude", c, right)):
            self.assertFalse(list((lab.policy.parent / "autosave").glob("consent-*.json")))
            self.assertEqual(data["outcome"], "complete")
            self.assertEqual(data["checks"]["memory"], "unchanged")
            self.assertNotIn("pending_save", data)
            item, = rows(lab)
            self.assertEqual(item["agent"], agent)
            self.assertEqual(item["session"], lab.sid)
            self.assertEqual(item["model"], REPORT)
            self.assertEqual(item["project"], project)
            self.assertEqual(item.get("repository_binding"), BINDING if registered else None)
            self.assertIn("end", item)

    def test_same_home_separate_local_turns(self):
        x = codex.Lab()
        self.addCleanup(x.close)
        c = claude.Lab(install=False)
        self.addCleanup(c.close)
        share_checkout(x, c)
        log = c.home / "synthetic"
        barrier = Barrier(2)
        personal = claude.Personal(c, barrier)
        left_peer = claude.Personal(c, barrier)
        left_peer.identity = dict(project="alpha", agent="codex", device="lab")
        with (claude.https_peer(c, log, personal, left_peer) as endpoint, claude.serve(codex.Model) as xm,
              claude.serve(claude.Fixture) as cm):
            cert = c.env["NODE_EXTRA_CA_CERTS"]
            x.env.update(SSL_CERT_FILE=cert, CODEX_CA_CERTIFICATE=cert)
            codex.install(x, endpoint)
            claude.install(c, write=True)
            for lab in (x, c):
                self.assertEqual(json.loads(lab.manage("doctor", "--json"))["personal_autosave"], "enabled")
            x.manage("autosave", "--enable", "--both", "--apply")
            for lab in (x, c):
                self.assertEqual(json.loads(lab.manage("doctor", "--json"))["personal_autosave"], "enabled")
            xm.count, xm.lab, xm.barrier = 0, x, barrier
            cm.counts, cm.personal = [], personal
            with ThreadPoolExecutor(2) as pool:
                first = pool.submit(codex.native, x, xm)
                second = pool.submit(claude.native, c, cm)
                left, approvals = first.result()
                right, transport = second.result()

        self.assertEqual(transport, "oauth")
        self.assertFalse(barrier.broken)
        self.assertEqual(Counter(log.read_text().splitlines()), dict(memory_brief=4))
        self.assertEqual(approvals, 0)
        self.assertTrue(xm.completed and personal.completed)
        items = rows(x)
        self.assertEqual({(item["agent"], item["session"]) for item in items},
                         {("codex", x.sid), ("claude", c.sid)})
        self.assertEqual(len({item["start_key"] for item in items}), 2)
        self.assertEqual(len({item["turn"] for item in items}), 2)
        self.assertEqual([item["model"] for item in items], [REPORT, REPORT])
        for data in (left, right):
            self.assertEqual(data["outcome"], "complete")
            self.assertEqual(data["checks"]["memory"], "unchanged")
            self.assertNotIn("pending_save", data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
