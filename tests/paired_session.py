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
        x = codex.Lab()
        self.addCleanup(x.close)
        c = claude.Lab(install=False)
        self.addCleanup(c.close)
        self.assertNotEqual(x.home, c.home)
        log = c.home / "synthetic"
        barrier = Barrier(2)
        lock, receipts = Lock(), []

        class Account(claude.Personal):
            def respond(self, name, args):
                if name == "memory_projects":
                    return approval(self)
                if name == "memory_context":
                    return {"memories": []}
                if name == "memory_save":
                    with lock:
                        if (args.get("autosave_revision") != "e"*64 or "session_id" in args
                                or not args["start_request_id"].startswith("zp-")
                                or args["agent"] != self.identity["agent"]):
                            raise AssertionError("Incorrect personal autosave")
                        receipt = (dict(receipts[0], duplicate=True) if receipts
                                   else result(args["agent"], args["device"]))
                        receipts.append(receipt)
                        return receipt
                if name == "memory_get" and args["id"] == MID:
                    return readback(receipts[0])
                raise AssertionError("Unexpected account operation")

        left_peer, right_peer = Account(c, barrier), Account(c, barrier)
        left_peer.identity = dict(project="alpha", agent="codex", device="lab")
        with (claude.https_peer(c, log, right_peer, left_peer) as endpoint, claude.serve(codex.Model) as xm,
              claude.serve(claude.Fixture) as cm):
            cert = c.env["NODE_EXTRA_CA_CERTS"]
            x.env.update(SSL_CERT_FILE=cert, CODEX_CA_CERTIFICATE=cert)
            codex.install(x, endpoint)
            claude.install(c, write=True)
            xm.count, xm.lab, xm.barrier = 0, x, barrier
            cm.counts, cm.personal = [], right_peer
            with ThreadPoolExecutor(2) as pool:
                first = pool.submit(codex.native, x, xm)
                second = pool.submit(claude.native, c, cm)
                left, approvals = first.result()
                right, transport = second.result()
        self.assertEqual(transport, "oauth")
        self.assertFalse(barrier.broken)
        self.assertEqual(Counter(log.read_text().splitlines()), dict(
            memory_projects=2, memory_context=2, memory_save=2, memory_get=2))
        self.assertEqual([r["duplicate"] for r in receipts], [False, True])
        self.assertEqual(approvals, 4)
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
                self.assertEqual(json.loads(lab.manage("doctor", "--json"))["personal_autosave"], "off")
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
