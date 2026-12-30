"""Race both native CLIs in one temporary home against a loopback-only HTTPS peer."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier, Lock
import unittest

from tests.autosave import MID, RECORD, approval, readback, result, share_checkout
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
        lock, receipts = Lock(), []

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
                    if name != "memory_projects" and args.get("project") != project:
                        raise AssertionError("Wrong project")
                if name == "memory_projects":
                    grant = dict(approval(self), projects=[project], **args)
                    grant["project_access"][0]["project"] = project
                    return grant
                if name == "memory_context":
                    return {"memories": []}
                if name == "memory_save":
                    with lock:
                        if (args.get("autosave_revision") != "e"*64 or "session_id" in args
                                or not args["start_request_id"].startswith("zp-")
                                or args["agent"] != self.identity["agent"]
                                or workspace and not args["device"].startswith(args["agent"] + "-")):
                            raise AssertionError("Incorrect personal autosave")
                        receipt = (dict(receipts[0], duplicate=True) if receipts
                                   else result(args["agent"], args["device"]))
                        receipts.append(receipt)
                        return receipt
                if name == "memory_get" and args["id"] == MID:
                    detail = readback(receipts[0])
                    detail["memory"]["project"] = project
                    return detail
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
        expected = dict(memory_projects=2, memory_context=2, memory_save=2, memory_get=2)
        if registered:
            expected["pantry_repository"] = 2
            for lab in (x, c):
                self.assertEqual((lab.home / "github-log").read_text().splitlines(), ["lookup"])
        if workspace:
            expected["pantry_workspaces"] = 2
            self.assertFalse(x.policy.exists() or c.policy.exists())
            self.assertEqual(right["title"]["status"], "managed")
        if missing:
            expected["pantry_connect"] = 2
        self.assertEqual(Counter(log.read_text().splitlines()), expected)
        self.assertEqual([r["duplicate"] for r in receipts], [False, True])
        self.assertEqual(approvals, 4 + int(registered) + int(workspace) + int(missing))
        for agent, lab, data in (("codex", x, left), ("claude", c, right)):
            self.assertFalse(list((lab.policy.parent / "autosave").glob("consent-*.json")))
            self.assertEqual(data["outcome"], "complete")
            winner = agent == receipts[0]["agent"]
            self.assertEqual(data["checks"]["memory"], MID if winner else "unchanged")
            self.assertEqual("id" in data["memory"], winner)
            self.assertNotIn("pending_save", data)
            self.assertNotIn("automatic_save", data)

    def test_one_approval_one_native_save(self):
        x = codex.Lab()
        self.addCleanup(x.close)
        c = claude.Lab(install=False)
        self.addCleanup(c.close)
        share_checkout(x, c)
        log = c.home / "synthetic"
        barrier = Barrier(2)
        personal = claude.Personal(c, barrier)
        with (claude.https_peer(c, log, personal) as endpoint, claude.serve(codex.Model) as xm,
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
        self.assertEqual(Counter(log.read_text().splitlines()), dict(
            memory_projects=2, memory_context=2, memory_session_start=1, memory_save=1, memory_get=1))
        winner = personal.written["agent"]
        self.assertIn(winner, ("codex", "claude"))
        self.assertEqual(approvals, 5 if winner == "codex" else 2)
        self.assertEqual(personal.written["scope"], "personal")
        self.assertEqual({k: personal.written[k] for k in RECORD}, RECORD)
        for agent, data, verified in (("codex", left, xm.completed), ("claude", right, personal.completed)):
            self.assertEqual(data["outcome"], "complete")
            self.assertEqual(data["checks"]["memory"], MID if agent == winner else "unchanged")
            self.assertEqual("id" in data["memory"], agent == winner)
            self.assertEqual(verified, agent == winner)
            self.assertNotIn("pending_save", data)
            self.assertNotIn("automatic_save", data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
