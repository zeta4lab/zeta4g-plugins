"""Drive the installed helper without PLUGIN_DATA, real settings or a server."""
import json
import os
import stat
import unittest

from .lab import Lab

SETUP = ("setup", "--label", "Example", "--project", "alpha", "--device", "lab")


class ManageTests(unittest.TestCase):
    def setUp(self):
        lab = self.lab = Lab()
        self.addCleanup(lab.close)
        lab.policy.unlink()
        self.original = lab.config.read_bytes()

    def local(self, role="read"):
        lab = self.lab
        policy = lab.home / "memory.json"
        policy.write_text(json.dumps(dict(subject="private-subject", role=role, agent="codex",
                                          projects=["alpha"])))
        policy.chmod(0o600)
        bridge = lab.home / "zeta4g-mcp"
        bridge.write_text("#!/bin/sh\ntouch bridge-executed\nexit 1\n")
        bridge.chmod(0o700)
        args = ["--server-url", "https://127.0.0.1:9044", "--memory-policy", str(policy)]
        lab.config.write_text("[mcp_servers.my-zeta4g]\ncommand = " + json.dumps(str(bridge))
                              + "\nargs = " + json.dumps(args) + "\n")
        return bridge, policy

    def test_fresh_preview_then_apply_and_offline_diagnosis(self):
        lab = self.lab
        lab.policy.parent.rmdir()
        self.assertIn("setup", lab.manage("doctor", success=False))
        preview = lab.manage(*SETUP)
        self.assertIn("Preview only", preview)
        self.assertFalse(lab.policy.parent.exists())
        applied = lab.manage(*SETUP, "--apply")
        self.assertIn("Added", applied)
        self.assertEqual(stat.S_IMODE(lab.policy.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(lab.policy.parent.stat().st_mode), 0o700)
        entry, = json.loads(lab.policy.read_text())["repositories"].values()
        self.assertEqual(entry["mode"], "read")
        self.assertIs(entry["automatic_sessions"], False)
        self.assertNotIn("dummy", lab.policy.read_text())
        doctor = lab.manage("doctor")
        self.assertIn("remote HTTPS", doctor)
        self.assertIn("No MCP connection", doctor)
        self.assertIn("on the server host", lab.manage("doctor", "--server", success=False))
        self.assertEqual(lab.config.read_bytes(), self.original)
        self.assertFalse(lab.data.exists())
        for text in (preview, applied, doctor):
            for private in ("dummy", "memory.example.invalid", str(lab.home)):
                self.assertNotIn(private, text)

    def test_setup_preserves_other_roots_and_refuses_overwrite(self):
        lab = self.lab
        lab.manage(*SETUP, "--apply")
        raw = lab.policy.read_bytes()
        self.assertIn("already", lab.manage(*SETUP, "--apply", "--mode", "write", success=False))
        self.assertEqual(lab.policy.read_bytes(), raw)
        another = lab.home / "another checkout"
        lab.git_init(another)
        lab.manage(*SETUP, "--apply", "--mode", "write", cwd=another)
        entries = json.loads(lab.policy.read_text())["repositories"]
        self.assertEqual(entries[str(lab.repo)], json.loads(raw)["repositories"][str(lab.repo)])
        self.assertEqual(entries[str(another)]["mode"], "write")
        self.assertIn("manual", lab.manage("doctor", cwd=another))

    def test_refuse_ambiguous_insecure_or_incomplete_connections(self):
        lab = self.lab
        orig = self.original.decode()
        for text in (
            orig + "\n[mcp_servers.my_zeta4g]\n",
            orig.replace("https://", "http://"),
            orig.replace("memory.example.invalid", "name:password@memory.example.invalid"),
            orig.replace("/mcp", "/mcp?data=private"),
            orig.replace("Z4_MEMORY_TOKEN", "ANOTHER_NAME"),
            orig.replace("url =", "enabled = false\nurl ="),
            orig.replace("url =", "http_headers = {}\nurl ="),
            "no usable server",
        ):
            lab.config.write_text(text)
            msg = lab.manage(*SETUP, "--apply", success=False)
            self.assertFalse(lab.policy.exists())
            self.assertNotIn("name:password", msg)
        lab.config.write_bytes(self.original)
        lab.config.chmod(0o666)
        lab.manage(*SETUP, "--apply", success=False)
        self.assertFalse(lab.policy.exists())

    def test_native_oauth_is_manual_and_passes_no_credentials_to_hooks(self):
        lab = self.lab
        native = ('[mcp_servers.my-zeta4g]\n'
                  'url = "https://memory.example.invalid/oauth/mcp"\n')
        lab.config.write_text(native)
        self.assertIn("Codex OAuth", lab.manage(*SETUP, "--mode", "write"))
        lab.manage(*SETUP, "--mode", "write", "--apply")
        self.assertIn("manual | remote HTTPS (Codex OAuth)", lab.manage("doctor"))
        raw = lab.manage("doctor", "--json")
        report = json.loads(raw)
        # Whether z4g is found depends on the device that runs this test.
        self.assertIn(report.pop("secret_guard"), ("installed,z4g_found", "installed,z4g_missing"))
        self.assertEqual(report, {
            "configuration": "matched", "registration": "checkout", "project": "alpha", "requested_access": "write",
            "transport": "oauth", "automatic_sessions": False, "memory_scope": "personal",
            "auto_title": False, "title_mode": "off",
            "global_skill": "absent", "duplicate_plugins": False, "personal_autosave": "off", "personal_updates": "ask",
            "cross_client_recall": "off", "live_mcp": "not_checked",
            "work_delivery": {"waiting": {}, "totals": {}}})
        self.assertNotIn("memory.example.invalid", raw)
        lab.manage("doctor", "--server", "--json", success=False)
        for suffix in ('bearer_token_env_var = "Z4_MEMORY_TOKEN"\n',
                       'http_headers = {}\n', 'oauth_client_secret = "dummy"\n'):
            lab.config.write_text(native + suffix)
            self.assertNotIn("dummy", lab.manage("doctor", success=False))
        lab.config.write_text(native.replace("https:", "http:"))
        lab.manage("doctor", success=False)
        lab.config.write_text(native)
        policy = json.loads(lab.policy.read_text())
        policy["repositories"][str(lab.repo)]["automatic_sessions"] = True
        lab.policy.write_text(json.dumps(policy))
        self.assertIn("manual MCP sessions", lab.manage("doctor", success=False))
        self.assertFalse(lab.data.exists())

    def test_bridge_permissions_and_project_grants(self):
        lab = self.lab
        bridge, policy = self.local()
        lab.manage(*SETUP, "--mode", "write", "--apply", success=False)
        lab.manage(*SETUP, "--project", "other", "--apply", success=False)
        bridge.chmod(0o600)
        lab.manage(*SETUP, "--apply", success=False)
        bridge.chmod(0o700)
        policy.chmod(0o644)
        lab.manage(*SETUP, "--apply", success=False)
        policy.chmod(0o600)
        self.assertFalse(lab.policy.exists())
        msg = lab.manage(*SETUP, "--apply") + lab.manage("doctor")
        self.assertIn("local bridge", msg)
        self.assertNotIn("private-subject", msg + lab.policy.read_text())
        self.assertFalse(list(lab.home.rglob("bridge-executed")))
        old = lab.policy.rename(lab.home / "old")
        lab.policy.symlink_to(old)
        lab.manage("doctor", success=False)
        lab.manage(*SETUP, "--apply", success=False)

    def test_doctor_never_recommends_tool_grants_for_automatic_sessions(self):
        lab = self.lab
        self.local()
        lab.manage(*SETUP, "--apply")
        config = json.loads(lab.policy.read_text())
        config["repositories"][str(lab.repo)]["automatic_sessions"] = True
        lab.policy.write_text(json.dumps(config))
        self.assertIn("manual MCP sessions", lab.manage("doctor", success=False))
        with lab.config.open("a") as config:
            for op in ("projects", "context", "get", "session_start", "session_end"):
                config.write(f'\n[mcp_servers.my-zeta4g.tools.memory_{op}]\napproval_mode = "approve"\n')
        self.assertIn("manual MCP sessions", lab.manage("doctor", success=False))
        self.assertFalse(list(lab.home.rglob("bridge-executed")))

    def test_opt_in_local_checks_suppress_output_and_preserve_failure(self):
        lab = self.lab
        self.local()
        lab.manage(*SETUP, "--apply")
        binary = lab.home / "bin/z4g"
        binary.parent.mkdir()
        binary.write_text('#!/bin/sh\necho "$@" >> "$HOME/calls"\necho private-value\n'
                          'echo private-value >&2\ntest "$1" = setup\n')
        binary.chmod(0o700)
        lab.env["PATH"] = str(binary.parent) + os.pathsep + lab.env["PATH"]
        lab.manage("doctor")
        self.assertFalse((lab.home / "calls").exists())
        output = lab.manage("doctor", "--server", success=False)
        self.assertEqual((lab.home / "calls").read_text().splitlines(),
                         ["setup --status", "server doctor"])
        self.assertNotIn("private-value", output)
        self.assertIn("setup --status passed", output)
        self.assertIn("server doctor failed", output)
        binary.rename(lab.repo / "z4g")
        lab.env["PATH"] = str(lab.repo) + os.pathsep + lab.env["PATH"]
        self.assertIn("trusted z4g", lab.manage("doctor", "--server", success=False))

    def test_titles_subcommand_and_v2_default_autosave(self):
        lab = self.lab
        native = '[mcp_servers.my-zeta4g]\nurl = "https://memory.example.invalid/oauth/mcp"\n'
        lab.config.write_text(native)
        codex = lab.home / "bin/codex"
        codex.parent.mkdir(exist_ok=True)
        codex.write_text("#!/bin/sh\nexit 0\n")
        codex.chmod(0o755)
        lab.manage(*SETUP, "--mode", "write", "--memory-scope", "personal", "--apply")
        report = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual(report["personal_autosave"], "enabled")
        self.assertEqual((report["auto_title"], report["title_mode"]), (False, "off"))
        preview = lab.manage("titles", "--auto", "--cli", str(codex))
        self.assertIn("Preview only", preview)
        self.assertFalse(json.loads(lab.manage("doctor", "--json"))["auto_title"])
        lab.manage("titles", "--auto", "--cli", str(codex), "--apply")
        report = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual((report["auto_title"], report["title_mode"]), (True, "replace"))
        lab.manage("titles", "--auto", "--preserve", "--apply")
        report = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual((report["auto_title"], report["title_mode"]), (True, "preserve"))
        lab.manage("titles", "--off", "--apply")
        report = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual((report["auto_title"], report["title_mode"]), (False, "off"))

    def test_daemon_hook_diagnosis_checks_current_content_and_installation(self):
        import subprocess
        import sys
        code = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import manage
manifest = Path(sys.argv[1]) / "hooks.json"
hooks = [dict(source="plugin", key="zeta4g-pantry@zeta4g:" + name + str(index),
              eventName=name[0].lower() + name[1:], sourcePath=str(manifest),
              enabled=True, trustStatus="trusted")
         for name, groups in json.loads(manifest.read_text())["hooks"].items() for index in range(len(groups))]
assert len(hooks) == 10
def status(rows):
    return manage.hook_status(dict(hooks=rows, errors=[]), manifest)["hook_trust"]
assert status(hooks) == "trusted"
assert status(hooks[:-1]) == "missing-or-duplicate"
assert status(hooks + hooks) == "missing-or-duplicate"
p, g = [i for i, h in enumerate(hooks) if h["eventName"] == "preToolUse"]
assert status([*hooks[:g], hooks[p], *hooks[g + 1:]]) == "missing-or-duplicate"
assert status([*hooks[:g], dict(hooks[g], eventName="stop"), *hooks[g + 1:]]) == "missing-or-duplicate"
for key, value, expected in (("enabled", False, "review"), ("trustStatus", "modified", "review"),
                             ("trustStatus", "untrusted", "review"), ("sourcePath", "old", "different-installation")):
    assert status([dict(hooks[0], **{key:value}), *hooks[1:]]) == expected
    # The secret guard is the second command before a tool call.
    guard = [i for i, h in enumerate(hooks) if h["eventName"] == "preToolUse"][1]
    assert status([*hooks[:guard], dict(hooks[guard], **{key:value}), *hooks[guard + 1:]]) == expected
assert manage.hook_status(dict(hooks=hooks, errors=[{}]), manifest)["hook_trust"] == "unavailable"
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.lab.plugin / "hooks")],
                       env=self.lab.env, check=True)
