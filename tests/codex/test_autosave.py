"""Only checkout settings remain. A preference cannot override account policy."""
import json
import stat
import unittest

from tests.autosave import approved, setup_pair
from tests.work import rows


class Preferences(unittest.TestCase):
    def setUp(self):
        self.x, self.c = setup_pair(self)

    def test_disabling_one_profile_keeps_the_other_clients_turn(self):
        approved(self.x)
        approved(self.c)
        items = rows(self.x.lab)
        self.assertEqual({item["agent"] for item in items}, {"codex", "claude"})
        self.assertEqual(len({item["start_key"] for item in items}), 2)
        self.x.configure("--disable", "--apply")
        self.assertEqual(rows(self.c.lab), [item for item in items if item["agent"] == "claude"])
        self.x.configure("--disable", "--both", "--apply")
        self.assertFalse(rows(self.c.lab))

    def test_single_approval_and_selective_revocation_without_profile_writes(self):
        x, c = self.x, self.c
        paths = (x.lab.policy, c.lab.policy, x.lab.config, c.lab.config / "settings.json",
                 c.lab.home / ".claude.json", c.lab.entry, x.lab.home / ".agents/skills/pantry/SKILL.md")
        before = {p: p.read_bytes() for p in paths}
        self.assertEqual((x.status(), c.status()), ("enabled", "enabled"))
        self.assertFalse(x.store.exists())
        self.assertIn("Preview only", x.configure("--both", "--enable"))
        self.assertFalse(x.store.exists())
        self.assertIn("saved", x.configure("--both", "--enable", "--apply"))
        self.assertEqual((x.status(), c.status()), ("enabled", "enabled"))
        receipt, = x.store.iterdir()
        self.assertEqual(stat.S_IMODE(x.store.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o600)
        original = receipt.read_bytes()
        self.assertIn("No changes", c.configure("--enable", "--both", "--apply"))
        self.assertEqual(receipt.read_bytes(), original)
        self.assertIn("Preview only", c.configure("--disable"))
        c.configure("--disable", "--apply")
        self.assertEqual((x.status(), c.status()), ("enabled", "off"))
        x.configure("--both", "--disable", "--apply")
        self.assertEqual((x.status(), c.status()), ("off", "off"))
        self.assertEqual(before, {p: p.read_bytes() for p in paths})
        self.assertFalse(x.lab.data.exists() or c.lab.data.exists())
        for module in ("hooks/autosave.py", "hooks/work.py", "hooks/exclusions.py", "hooks/report.py"):
            self.assertEqual((x.lab.plugin / module).read_bytes(), (c.lab.plugin / module).read_bytes())

    def test_pair_must_match_and_revocation_survives_policy_removal(self):
        x, c = self.x, self.c
        original = json.loads(c.lab.policy.read_bytes())
        for key, value in (("project", "other"), ("device", "lab"),
                           ("connection", dict(transport="oauth", url="https://other.invalid/oauth/mcp"))):
            cfg = json.loads(json.dumps(original))
            cfg["repositories"][str(x.lab.repo)][key] = value
            c.lab.policy.write_text(json.dumps(cfg))
            x.configure("--enable", "--both", "--apply", ok=False)
            self.assertFalse(x.store.exists())
        c.lab.policy.write_text(json.dumps(original))
        c.configure("--enable", "--both", "--apply")
        x.lab.policy.rename(x.lab.policy.with_suffix(".backup"))
        x.configure("--disable", "--both", "--apply")
        self.assertEqual(c.status(), "off")
