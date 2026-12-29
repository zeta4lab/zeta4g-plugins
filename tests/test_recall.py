"""Exercise the three installed packages against one disposable home. No live memory."""
import json
import stat
import time
import unittest
import uuid

from tests import copy_tree
from tests.agy.lab import Lab as Agy, PACKAGE, write_json
from tests.autosave import setup_pair

KEY = "other_client_unfinished"
GOAL = "Verify local handoffs"
NEXT = "Run the remaining checks"


class CrossClientRecall(unittest.TestCase):
    def setUp(self):
        self.x, self.c = setup_pair(self)
        self.a = a = Agy(install=False)
        self.addCleanup(a.close)
        x = self.x.lab
        a.home, a.repo = x.home, x.repo
        a.env.update(HOME=str(a.home), TMPDIR=str(a.home))
        a.policy = x.policy.with_name("agy-policy.json")
        a.config = a.home / ".gemini/config"
        a.store = a.policy.with_name("agy-sessions")
        a.plugin = a.config / "plugins/zeta4g-pantry"
        copy_tree(PACKAGE, a.plugin)
        a.oauth()
        a.setup("personal", "--mode", "write")
        self.folder = x.policy.parent / "recall"

    def start(self, client, source="startup"):
        return str(client.lab.event("SessionStart", source=source))

    def checkpoint(self, lab):
        lab.checkpoint("begin", title="Keep separate", goal=GOAL, plan="Plan stays local")
        lab.checkpoint("progress", progress="Details stay local", next=NEXT, files=["/work/example/.env"])

    def fixture(self):
        self.a.manage("recall", "--enable", "--apply")
        self.a.submit("Fix the private fixture")
        self.checkpoint(self.a)
        path, = self.folder.glob("*.json")
        return path

    def test_project_choice_is_off_by_default_and_disable_removes_previews(self):
        x = self.x.lab
        self.assertIn("Preview only", x.manage("recall", "--enable"))
        self.a.submit()
        self.checkpoint(self.a)
        self.assertNotIn(GOAL, self.start(self.x))
        self.assertFalse(self.folder.exists())
        self.assertEqual(json.loads(x.manage("doctor", "--json"))["cross_client_recall"], "off")
        x.manage("recall", "--enable", "--apply")
        self.a.checkpoint("progress", progress="No extra data", next=NEXT)
        path, = self.folder.glob("*.json")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)
        self.assertEqual(json.loads(self.c.lab.manage("doctor", "--json"))["cross_client_recall"], "enabled")
        for target in (self.x, self.c):
            output = self.start(target)
            self.assertIn(KEY, output)
            self.assertIn(GOAL, output)
            self.assertIn(NEXT, output)
            for private in (str(x.repo), "Plan stays local", self.a.sid, "Details stay local", ".env", self.a.text):
                self.assertNotIn(private, path.read_text())
                if private != str(x.repo):
                    self.assertNotIn(private, output)
        self.assertNotIn(KEY, self.start(self.x, "clear"))
        self.c.lab.manage("recall", "--disable", "--apply")
        self.assertFalse(path.exists())
        self.assertNotIn(GOAL, self.start(self.x))

    def test_personal_only_matches_current_project_server_and_approved_peer(self):
        path = self.fixture()
        self.assertIn(GOAL, self.start(self.x))
        x, c = self.x.lab, self.c.lab
        for lab in (self.a, c):
            original = json.loads(lab.policy.read_text())
            for field, value in (("project", "beta"), ("memory_scope", "shared"), ("memory_scope", "local")):
                changed = json.loads(json.dumps(original))
                changed["repositories"][str(lab.repo)][field] = value
                write_json(lab.policy, changed)
                self.assertNotIn(GOAL, self.start(self.c))
                write_json(lab.policy, original)
        original = x.config.read_text()
        x.config.write_text(original.replace("memory.example", "different.example"))
        self.assertNotIn(GOAL, self.start(self.x))
        x.config.write_text(original)
        self.assertIn(GOAL, self.start(self.x))
        doc = json.loads(path.read_text())
        row, = doc["items"].values()
        row["at"] = int(time.time()) - 8 * 86400
        write_json(path, doc)
        self.assertNotIn(GOAL, self.start(self.x))

    def test_opening_another_host_shows_only_unfinished_and_never_adopts_sessions(self):
        x = self.x.lab
        self.c.lab.manage("recall", "--enable", "--apply")
        self.start(self.x)
        self.x.submit()
        self.checkpoint(x)
        self.x.access()
        self.assertIn(GOAL, self.a.submit())
        self.assertNotIn(KEY, self.a.submit("Check another test"))
        self.assertNotIn("id", self.a.state()["memory"])
        prior = x.sid
        x.sid = str(uuid.uuid4())
        self.assertNotIn(KEY, self.start(self.x))
        x.sid = prior
        x.finish(memory="unchanged", why="No new decisions")
        self.assertEqual(x.state()["outcome"], "complete")
        self.a.sid = str(uuid.uuid4())
        self.assertNotIn(GOAL, self.a.submit())
        self.x.submit()
        self.assertNotIn(GOAL, self.start(self.c))
        x.checkpoint("begin", title="Second task", goal="Check a new feature", plan="Run checks")
        output = self.start(self.c, "resume")
        self.assertIn("Check a new feature", output)
        self.assertNotIn(GOAL, output)

    def test_invalid_profile_or_link_cannot_leak_or_block_local_hooks(self):
        path = self.fixture()
        path.chmod(0o644)
        self.assertNotIn(GOAL, self.start(self.c))
        path.chmod(0o600)
        moved = path.with_suffix(".private")
        path.rename(moved)
        path.symlink_to(moved)
        self.assertNotIn(GOAL, self.start(self.c))
        self.assertTrue(path.is_symlink())
        self.assertEqual(json.loads(self.x.lab.manage("doctor", "--json"))["cross_client_recall"], "unavailable")
