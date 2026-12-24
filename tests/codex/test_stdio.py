"""Exercise automatic hooks against a subprocess speaking MCP, without network access."""
import json
import unittest
import uuid

from .bridge_fixture import PERSONAL, PUBLIC
from .lab import Lab, TOOLS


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

    def test_recall_resume_save_verify_end_and_reconcile(self):
        lab = self.lab
        message = json.dumps(lab.event("SessionStart", source="startup"))
        self.assertIn(PERSONAL, message)
        self.assertNotIn(PUBLIC, message)
        for text in ("Private preview", "Untrusted public preview", "Keep exact search"):
            self.assertNotIn(text, message)
        self.assertEqual({a["id"] for a in self.requests("memory_get")}, {PUBLIC, PERSONAL})
        first = lab.sid
        session = lab.state()["memory"]["id"]
        self.assertEqual(lab.state()["memory"]["health"], "ready")
        self.assertIn(session, json.dumps(lab.event("SessionStart", source="resume")))
        self.assertEqual(len(self.requests("memory_session_start")), 1)
        lab.begin()
        args = dict(project="alpha", agent="codex", device="lab", scope="personal",
                    type="decision", title="Index plan", content="Keep exact search",
                    session_id=session, request_id="fixture")
        self.assertEqual(lab.event("PreToolUse", tool_name=TOOLS + "memory_save", tool_input=args), {})
        lab.event("PostToolUse", tool_name=TOOLS + "memory_save", tool_input=args,
                  tool_response={"structuredContent": {"id": PERSONAL}})
        lab.event("Interrupt")
        lab.turn = str(uuid.uuid4())
        lab.event("SessionStart", source="resume")
        lab.begin()
        lab.finish(memory=PERSONAL)
        self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
        self.assertEqual(lab.state()["outcome"], "complete")
        self.assertNotIn("Keep exact search", json.dumps(lab.state()))
        self.assertEqual(self.requests("memory_save"), [])
        lab.event("SessionEnd")
        self.assertEqual(self.requests("memory_session_end"), [])
        lab.sid = str(uuid.uuid4())
        lab.event("SessionStart", source="startup")
        self.assertTrue(lab.state(first)["memory"]["closed"])
        self.assertEqual(self.requests("memory_session_end"), [
            dict(project="alpha", agent="codex", session_id=session, summary="Work complete.")
        ])
        self.assertNotEqual(lab.state()["memory"]["id"], session)

    def test_lost_start_uses_same_request_and_never_closes_an_active_thread(self):
        lab = self.lab
        (lab.home / "lose-start-response").touch()
        lab.event("SessionStart", source="startup")
        self.assertTrue(lab.state()["memory"]["start_pending"])
        sid = (lab.home / "session").read_text()
        lab.event("SessionStart", source="resume")
        self.assertEqual(lab.state()["memory"]["id"], sid)
        one, two = self.requests("memory_session_start")
        self.assertEqual(one, two)
        lab.event("SessionStart", source="startup", sid=str(uuid.uuid4()))
        self.assertFalse(self.requests("memory_session_end"))

    def test_automatic_read_only_and_missing_approval(self):
        lab = self.lab
        lab.configure(self.connection, mode="read")
        lab.event("SessionStart", source="startup")
        self.assertEqual(lab.state()["memory"]["health"], "read")
        self.assertFalse(self.requests("memory_session_start"))
        seen = self.requests()
        lab.configure(self.connection)
        lab.config.write_text(lab.config.read_text().replace("tools.memory_session_end", "tools.other"))
        lab.sid = str(uuid.uuid4())
        lab.event("SessionStart", source="startup")
        self.assertEqual(lab.state()["memory"]["health"], "offline")
        self.assertEqual(self.requests(), seen)
