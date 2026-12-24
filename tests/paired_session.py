"""Race both native CLIs in one temporary home against a loopback-only HTTPS peer."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier
import unittest

from tests.autosave import MID, RECORD, share_checkout
from tests.claude import session as claude
from tests.codex import session as codex


class PairedSession(unittest.TestCase):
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
