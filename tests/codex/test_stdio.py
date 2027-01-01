"""A bridge may be configured. Hooks may not start it."""
import json
import unittest

from .bridge_fixture import PERSONAL, PUBLIC
from .lab import Lab


class StdioTests(unittest.TestCase):
    def setUp(self):
        lab = self.lab = Lab()
        self.addCleanup(lab.close)
        self.connection = lab.synthetic_bridge()
        lab.configure(self.connection)

    def requests(self, tool=None):
        log = self.lab.home / "requests"
        if not log.exists():
            return []
        items = [json.loads(line) for line in log.read_text().splitlines()]
        return [args for name, args in items if name == tool] if tool else items

    def test_session_and_end_events_never_start_a_bridge(self):
        lab = self.lab
        for source in ("startup", "resume", "compact"):
            message = str(lab.event("SessionStart", source=source))
            self.assertNotIn(PERSONAL, message)
            self.assertNotIn(PUBLIC, message)
            self.assertNotIn("id", lab.state()["memory"])
        lab.begin()
        lab.finish(memory="unchanged", why="No connection")
        lab.event("Stop", stop_hook_active=False)
        lab.event("SessionEnd")
        self.assertEqual(self.requests(), [])

    def test_unavailable_bridge_still_allows_checkpoints(self):
        lab = self.lab
        (lab.home / "zeta4g-mcp").unlink()
        lab.event("SessionStart", source="startup")
        lab.begin()
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
        self.assertNotIn("access", lab.state()["memory"])
        self.assertEqual(self.requests(), [])
