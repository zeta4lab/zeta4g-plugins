"""Offline, synthetic private policies for all supported clients."""
import json
import unittest

from tests.agy.lab import Lab as Agy
from tests.claude.lab import Lab as Claude
from tests.codex.lab import Lab as Codex

CLIENTS = (Codex, Claude, Agy)
URL = "https://memory.example.invalid/oauth/mcp"


class Registrations(unittest.TestCase):
    def profile(self, client):
        lab = client()
        self.addCleanup(lab.close)
        if client == Codex:
            lab.policy.unlink()
            lab.config.write_text('[mcp_servers.my-zeta4g]\nurl = "' + URL + '"\n')
            lab.manage("setup", "--project", "alpha", "--device", "workstation", "--label", "Example",
                       "--memory-scope", "personal", "--mode", "write", "--apply")
        else:
            lab.oauth()
            lab.setup("personal", "--mode", "write")
        return lab

    def reject(self, lab, *args):
        return lab.manage(*args, **({"success": False} if isinstance(lab, Codex) else {"ok": False}))

    def test_list_edit_remove_are_scoped_and_backed_up(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                lab = self.profile(client)
                before = lab.policy.read_bytes()
                output = lab.manage("list", "--json")
                item, = json.loads(output)["registrations"]
                self.assertTrue(item["current"])
                self.assertEqual((item["project"], item["mode"], item["state"]), ("alpha", "write", "present"))
                change = ("edit", "--label", "Revised", "--mode", "read", "--device", "laptop")
                output += lab.manage(*change)
                self.assertIn("Preview only", output)
                self.assertEqual(lab.policy.read_bytes(), before)
                self.assertFalse(list(lab.policy.parent.glob("*.before-*")))
                self.reject(lab, "edit", "--project", "bad/project", "--apply")
                self.assertEqual(lab.policy.read_bytes(), before)
                output += lab.manage(*change, "--apply")
                entry, = json.loads(lab.policy.read_bytes())["repositories"].values()
                self.assertEqual((entry["label"], entry["mode"], entry["device"]), ("Revised", "read", "laptop"))
                backup, = lab.policy.parent.glob("*.before-edit-*")
                self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
                self.assertEqual(backup.read_bytes(), before)
                self.assertIn("No changes", lab.manage(*change, "--apply"))
                self.assertIn("Preview only", lab.manage("remove"))
                self.assertEqual(json.loads(lab.manage("list", "--json"))["count"], 1)
                output += lab.manage("remove", "--apply")
                self.assertEqual(json.loads(lab.policy.read_bytes())["repositories"], {})
                self.assertTrue(lab.repo.is_dir())
                self.assertNotIn(str(lab.home), output)
                self.assertNotIn("example.invalid", output)
                self.assertNotIn("laptop", output)

    def test_edit_rechecks_connection_and_scope(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                lab = self.profile(client)
                lab.manage("edit", "--memory-scope", "local", "--apply")
                doc = json.loads(lab.manage("doctor", "--json"))
                self.assertEqual((doc["memory_scope"], doc["requested_access"]), ("local", "read"))
                self.reject(lab, "edit", "--mode", "write", "--apply")
                lab.manage("edit", "--memory-scope", "shared", "--apply")
                self.assertEqual(json.loads(lab.manage("doctor", "--json"))["required_server_mode"], "shared")
                before = lab.policy.read_bytes()
                if client == Codex:
                    lab.config.write_text(lab.config.read_text().replace("memory.", "other."))
                else:
                    lab.oauth(URL.replace("memory.", "other."))
                self.reject(lab, "edit", "--mode", "write", "--apply")
                self.assertEqual(lab.policy.read_bytes(), before)

    def test_prune_only_missing_leaf_and_never_remove_work_or_state(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                lab = self.profile(client)
                data = json.loads(lab.policy.read_bytes())
                symlink = lab.home / "alias"
                symlink.symlink_to(lab.repo)
                gone = lab.home / "gone"
                detached = lab.home / "unmounted/checkout"
                for key in (gone, detached, symlink):
                    data["repositories"][str(key)] = dict(data["repositories"][str(lab.repo)])
                data["account_workspaces"] = False
                lab.policy.write_text(json.dumps(data))
                before = lab.policy.read_bytes()
                self.assertIn("1 registration", lab.manage("prune"))
                self.assertEqual(lab.policy.read_bytes(), before)
                lab.manage("prune", "--apply")
                del data["repositories"][str(gone)]
                self.assertEqual(json.loads(lab.policy.read_bytes()), data)
                self.assertTrue(symlink.is_symlink())
                self.assertIn("No changes", lab.manage("prune", "--apply"))
                old = lab.policy.rename(lab.home / "untouched")
                lab.policy.symlink_to(old)
                self.reject(lab, "prune", "--apply")
                self.assertEqual(json.loads(old.read_bytes()), data)

    def test_all_clients_reports_mismatch_without_exposing_private_data(self):
        for client in CLIENTS:
            with self.subTest(client=client):
                lab = self.profile(client)
                data = json.loads(lab.policy.read_bytes())
                entry = data["repositories"][str(lab.repo)]
                entry.update(project="beta")
                peer = lab.policy.with_name("policy.json" if client != Codex else "agy-policy.json")
                peer.write_text(json.dumps(data))
                peer.chmod(0o600)
                output = lab.manage("doctor", "--all-clients", "--json")
                report = json.loads(output)
                self.assertEqual(set(report["clients"]), {"codex", "claude", "agy"})
                self.assertEqual(report["live_mcp"], "not_checked")
                self.assertIn("differs", report["review"])
                self.assertIn("device alias reused", report["review"])
                for private in (str(lab.home), "example.invalid", "workstation"):
                    self.assertNotIn(private, output)
                peer.chmod(0o644)
                self.assertIn("invalid or unsafe", lab.manage("doctor", "--all-clients"))

    def test_v1_migration_requires_explicit_choices_for_every_root(self):
        lab = Codex()
        self.addCleanup(lab.close)
        data = json.loads(lab.policy.read_bytes())
        first = data["repositories"][str(lab.repo)]
        second = lab.home / "second"
        lab.git_init(second)
        data["repositories"][str(second)] = dict(first, project="beta", mode="write")
        lab.policy.write_text(json.dumps(data))
        before = lab.policy.read_bytes()
        items = json.loads(lab.manage("list", "--json"))["registrations"]
        alpha, beta = [item["id"] for item in sorted(items, key=lambda x: x["project"])]
        use = ("migrate", "--scope", alpha + "=shared")
        self.reject(lab, "migrate", "--memory-scope", "personal", "--apply")
        self.reject(lab, *use, "--apply")
        self.reject(lab, *use, "--scope", alpha + "=local", "--apply")
        args = (*use, "--scope", beta + "=local")
        self.assertIn("Preview only", lab.manage(*args))
        self.assertEqual(lab.policy.read_bytes(), before)
        lab.manage(*args, "--apply")
        data["version"] = 2
        first.update(memory_scope="shared")
        data["repositories"][str(second)].update(memory_scope="local", mode="read")
        self.assertEqual(json.loads(lab.policy.read_bytes()), data)
        backup, = lab.policy.parent.glob("*.before-migrate-*")
        self.assertEqual(backup.read_bytes(), before)
        self.reject(lab, *args, "--apply")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["memory_scope"], "shared")

    def test_v1_single_manual_migration_and_automatic_rejection(self):
        lab = Codex()
        self.addCleanup(lab.close)
        data = json.loads(lab.policy.read_bytes())
        row, = data["repositories"].values()
        row.update(automatic_sessions=True)
        lab.policy.write_text(json.dumps(data))
        args = ("migrate", "--memory-scope", "personal", "--apply")
        self.reject(lab, *args)
        self.assertEqual(json.loads(lab.policy.read_bytes()), data)
        row.update(automatic_sessions=False)
        lab.policy.write_text(json.dumps(data))
        lab.manage(*args)
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["required_server_mode"], "personal")

    def test_hook_check_without_a_daemon_never_grants_trust(self):
        lab = self.profile(Codex)
        before = lab.config.read_bytes()
        report = json.loads(lab.manage("doctor", "--hooks", "--json"))
        self.assertEqual(report, dict(hook_trust="unavailable", live_mcp="not_checked"))
        self.assertEqual(lab.config.read_bytes(), before)
        self.reject(lab, "doctor", "--hooks", "--all-clients")
