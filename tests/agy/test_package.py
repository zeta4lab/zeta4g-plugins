"""The Antigravity package is standalone and declares only native hooks."""
import json
import re
import unittest

from .lab import PACKAGE, ROOT, VERSION

SKILLS = ("handoff", "setup", "doctor", "status", "sample")


class Package(unittest.TestCase):
    def test_manifest_has_no_server(self):
        manifest = json.loads((PACKAGE / "plugin.json").read_text())
        self.assertEqual(manifest["$schema"], "https://antigravity.google/schemas/v1/plugin.json")
        self.assertEqual(manifest["name"], "zeta4g-pantry")
        self.assertEqual(VERSION, "0.6.2")
        self.assertEqual(manifest["license"], "LicenseRef-Zeta4G-Workflow-1.0")
        self.assertTrue((PACKAGE / manifest["logo"]).is_file())

    def test_exact_package_no_cross_host_or_absolute_paths(self):
        files = {"LICENSE", "LICENSE-APACHE", "README.md", "plugin.json", "hooks.json", "assets/logo.svg",
                 "hooks/gate.sh", "hooks/sample.py",
                 "skills/zeta4g-handoff/contract.py", "skills/zeta4g-handoff/GOAL-CONTRACT.md"}
        files.update(f"skills/zeta4g-{name}/SKILL.md" for name in SKILLS)
        files.update(f"hooks/{name}.py" for name in ("autosave", "checkpoint", "connection", "artifacts", "away", "denial", "exclusions", "work", "report", "capture", "transcript", "sender", "wire", "recall", "references", "registrations", "revision", "lifecycle", "manage",
                                                     "memory", "run", "state", "title_policy", "titles",
                                                     "checkout", "github", "guard", "workspaces", "discovery"))
        actual = set()
        for path in PACKAGE.rglob("*"):
            self.assertFalse(path.is_symlink())
            if path.is_file():
                actual.add(path.relative_to(PACKAGE).as_posix())
                if path.suffix in (".md", ".py", ".json", ".sh"):
                    text = path.read_text()
                    if path == PACKAGE / "hooks/checkout.py":
                        names = 'PROFILES = ("policy.json", "claude-policy.json", "agy-policy.json")'
                        self.assertEqual(text.splitlines().count(names), 1)
                        text = text.replace(names, "", 1)
                    if path == PACKAGE / "hooks/registrations.py":
                        # Only policy inventory and checkout constraints name sibling policies.
                        names = 'CLIENTS = {"codex": "policy.json", "claude": "claude-policy.json", "agy": "agy-policy.json"}'
                        self.assertEqual(text.splitlines().count(names), 1)
                        text = text.replace(names, "", 1)
                    self.assertNotRegex(text, r"(?i)\bcodex\b|\bclaude\b|CLAUDE_|CODEX_")
        self.assertEqual(actual, files)
        for name in ("LICENSE", "LICENSE-APACHE"):
            self.assertEqual((PACKAGE / name).read_bytes(), (ROOT / name).read_bytes())

    def test_native_events_and_matchers(self):
        group, = json.loads((PACKAGE / "hooks.json").read_text()).values()
        self.assertEqual(set(group), {"PreInvocation", "PreToolUse", "PostToolUse", "Stop"})
        guard = group["PreToolUse"].pop()
        # Not through gate.sh, which denies on failure. This one lets the tool run if it fails.
        self.assertEqual(guard, {"matcher": "^(run_command|read_file)$", "hooks": [
            dict(type="command", command="python3 -I -B ./hooks/guard.py", timeout=5)]})
        for event, (entry,) in group.items():
            command = entry
            if event in ("PreToolUse", "PostToolUse"):
                command, = entry["hooks"]
                matcher = re.compile(entry["matcher"])
                for name in ("call_mcp_tool", "mcp_my-zeta4g_memory_get", "mcp_my_zeta4g_memory_get"):
                    self.assertTrue(matcher.search(name))
                self.assertFalse(matcher.search("mcp_another_memory_get"))
                self.assertEqual(bool(matcher.search("run_command")), event == "PostToolUse")
            self.assertEqual(command, dict(type="command", command="sh ./hooks/gate.sh " + event, timeout=10))

    def test_skill_names_match_folders(self):
        for name in SKILLS:
            opening, front, body = (PACKAGE / f"skills/zeta4g-{name}/SKILL.md").read_text().split("---\n", 2)
            self.assertFalse(opening)
            self.assertIn(f"name: zeta4g-{name}\n", front)
            self.assertIn("description: ", front)
            self.assertTrue(body.strip())
