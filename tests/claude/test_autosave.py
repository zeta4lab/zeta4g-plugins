"""A native read or registration does not authorize the retired summary path."""
import unittest

from tests.autosave import setup_pair


class Settings(unittest.TestCase):
    def test_legacy_finish_does_not_trigger_an_mcp_save(self):
        for client in setup_pair(self):
            lab = client.lab
            client.begin()
            client.access()
            result = lab.event("PreToolUse", **client.envelope("save", dict(autosave_revision="a" * 64)))
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertNotIn("pending_save", lab.state())
            self.assertNotIn("automatic_save", lab.state())
            self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
