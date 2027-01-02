"""Check the public preview's package boundary and metadata."""

import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins/codex/zeta4g-pantry"
SKILLS = {"setup", "doctor", "status", "handoff", "sample"}


class PackageTests(unittest.TestCase):
    def test_catalog(self):
        catalog = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
        self.assertEqual(catalog["name"], "zeta4g")
        entry, = catalog["plugins"]
        self.assertEqual(entry["name"], PLUGIN.name)
        self.assertEqual(entry["source"], {"source": "local", "path": "./plugins/codex/" + PLUGIN.name})
        self.assertEqual(entry["policy"]["installation"], "AVAILABLE")

    def test_manifest(self):
        manifest = json.loads((PLUGIN / "plugin.json").read_text())
        self.assertEqual(manifest["$schema"], "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json")
        self.assertEqual(manifest["name"], PLUGIN.name)
        self.assertEqual(manifest["version"], "0.6.2")
        self.assertEqual(manifest["license"], "LicenseRef-Zeta4G-Workflow-1.0")
        interface = manifest["extensions"]["com.openai"]["interface"]
        self.assertEqual(interface["displayName"], "Zeta4G Pantry")
        self.assertTrue(0 < len(interface["shortDescription"].strip()) <= 30)
        self.assertEqual(interface["category"], "Developer Tools")

    def test_license_files(self):
        for name in ("LICENSE", "LICENSE-APACHE"):
            self.assertEqual((PLUGIN / name).read_bytes(), (ROOT / name).read_bytes())
        license_text = (PLUGIN / "LICENSE").read_text()
        self.assertIn("SaaS", license_text)
        self.assertIn("cloud service", license_text)
        self.assertIn("0.1.0-alpha.1", license_text)

    def test_skills(self):
        for name in SKILLS:
            with self.subTest(skill=name):
                path = PLUGIN / "skills" / name / "SKILL.md"
                opening, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
                self.assertEqual(opening, "")
                metadata = yaml.safe_load(front)
                self.assertEqual(metadata["name"], name)
                self.assertIsInstance(metadata["description"], str)
                self.assertTrue(metadata["description"].strip())
                self.assertTrue(body.strip())
                owner = metadata.get("metadata", {}).get("prompt-optimizer-owner")
                self.assertEqual(owner, "handoff" if name == "handoff" else None)
                delegate = metadata.get("metadata", {}).get("pantry-delegation")
                self.assertEqual(delegate, "v1" if name == "handoff" else None)

    def test_no_default_service(self):
        manifest = json.loads((PLUGIN / "plugin.json").read_text())
        self.assertEqual(set(manifest["extensions"]["com.openai"]), {"interface", "hooks"})
        skill = (PLUGIN / "skills/handoff/SKILL.md").read_text()
        self.assertNotIn("://", skill)
        self.assertNotIn("mcpServers", manifest)

    def test_package_boundary(self):
        files = set()
        for path in PLUGIN.rglob("*"):
            self.assertFalse(path.is_symlink(), path)
            if path.is_file():
                files.add(path.relative_to(PLUGIN).as_posix())
        expected = {
            "LICENSE", "LICENSE-APACHE", "plugin.json",
            "skills/handoff/contract.py", "skills/handoff/GOAL-CONTRACT.md",
            "skills/setup/global-pantry.md", "hooks/sample.py",
        }
        expected.update(f"skills/{name}/SKILL.md" for name in SKILLS)
        expected.update(f"hooks/{name}.py" for name in (
            "artifacts", "away", "connection", "denial", "exclusions", "work", "report", "capture", "transcript", "sender", "wire", "recall", "references", "registrations", "revision", "autosave", "workspaces", "checkout", "discovery", "enrollment", "github", "guard", "global_gate", "checkpoint", "delegation", "lifecycle", "manage", "memory", "run", "state", "title_policy", "titles", "transport"
        ))
        self.assertEqual(files, expected | {"hooks/hooks.json"})

    def test_commands(self):
        hooks = json.loads((PLUGIN / "hooks/hooks.json").read_text())["hooks"]
        self.assertEqual(set(hooks), {
            "SessionStart", "UserPromptSubmit", "PreToolUse", "PermissionRequest", "PostToolUse",
            "PreCompact", "Stop", "Interrupt", "SessionEnd",
        })
        guard = hooks["PreToolUse"].pop()
        # Runs apart from the memory check. The host lets the tool run if this one fails.
        self.assertEqual(guard, {"matcher": "^Bash$", "hooks": [{
            "type": "command", "command": 'python3 -I -B "${PLUGIN_ROOT}/hooks/guard.py"', "timeout": 3}]})
        for event, groups in hooks.items():
            group, = groups
            command, = group["hooks"]
            self.assertEqual(command["type"], "command")
            self.assertEqual(command["command"], 'python3 -I -B "${PLUGIN_ROOT}/hooks/run.py" ' + event)
            self.assertIn(command["timeout"], range(1, 13))

    def test_github_doc_links_exist(self):
        import re
        pattern = re.compile(r"https://github\.com/zeta4lab/zeta4g-plugins/blob/main/([A-Za-z0-9._/-]+)")
        for path in (ROOT / "plugins").rglob("*.md"):
            for target in pattern.findall(path.read_text(encoding="utf-8")):
                self.assertTrue((ROOT / target).exists(), f"{path}: broken link {target}")
