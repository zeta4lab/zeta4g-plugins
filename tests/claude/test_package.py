"""The Claude package can be installed from its own directory with no sibling runtime."""
import json
import re
import unittest

from .lab import PACKAGE, ROOT, VERSION


class Package(unittest.TestCase):
    def test_marketplace_selects_claude_only(self):
        catalog = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        self.assertEqual(catalog["name"], "zeta4g")
        entry, = catalog["plugins"]
        self.assertEqual(entry["name"], "zeta4g-pantry")
        self.assertEqual(entry["source"], "./plugins/claude/zeta4g-pantry")
        self.assertEqual((ROOT / entry["source"]).resolve(), PACKAGE)
        manifest = json.loads((PACKAGE / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(manifest["name"], entry["name"])
        self.assertEqual(VERSION, "0.6.2")
        self.assertNotIn("hooks", manifest)  # Claude discovers hooks/hooks.json automatically.
        self.assertNotIn("mcpServers", manifest)
        self.assertNotIn("hooks", entry)
        self.assertNotIn("mcpServers", entry)
        self.assertNotIn("version", entry)
        self.assertEqual(manifest["license"], "LicenseRef-Zeta4G-Workflow-1.0")

    def test_exact_package_no_cross_host_or_absolute_paths(self):
        files = {"LICENSE", "LICENSE-APACHE", ".claude-plugin/plugin.json", ".claude-plugin/icon.svg", "hooks/hooks.json",
                 "skills/handoff/contract.py", "skills/handoff/GOAL-CONTRACT.md",
                 "skills/setup/global-pantry.md", "README.md"}
        files.update(f"skills/{skill}/SKILL.md" for skill in ("handoff", "setup", "doctor", "status"))
        files.update(f"hooks/{name}.py" for name in ("account", "artifacts", "away", "closures", "denial", "prompts", "recall", "references", "registrations", "revision", "autosave", "workspaces", "checkout", "discovery", "enrollment", "github", "guard", "checkpoint", "connection", "delegation",
                                                     "lifecycle", "manage", "memory", "run", "state", "title_policy", "titles"))
        actual = set()
        for path in PACKAGE.rglob("*"):
            self.assertFalse(path.is_symlink())
            if path.is_file():
                actual.add(path.relative_to(PACKAGE).as_posix())
                if path.suffix in (".md", ".py", ".json"):
                    text = path.read_text()
                    if path == PACKAGE / "hooks/registrations.py":
                        names = 'CLIENTS = {"codex": "policy.json", "claude": "claude-policy.json", "agy": "agy-policy.json"}'
                        self.assertEqual(text.splitlines().count(names), 1)
                        text = text.replace(names, "", 1)
                    if path == PACKAGE / "hooks/account.py":
                        # A server receipt can name either writer. The package must still be standalone.
                        protocol = 'WRITERS = ("codex", "claude")'
                        self.assertEqual(text.splitlines().count(protocol), 1)
                        text = text.replace(protocol, "", 1)
                    self.assertNotRegex(text, r"(?i)\bcodex\b|CODEX_|\.agents/|\$\{PLUGIN_ROOT}")
        self.assertEqual(actual, files)
        for name in ("LICENSE", "LICENSE-APACHE"):
            self.assertEqual((PACKAGE / name).read_bytes(), (ROOT / name).read_bytes())

    def test_each_event_has_a_single_native_handler(self):
        hooks = json.loads((PACKAGE / "hooks/hooks.json").read_text())["hooks"]
        self.assertEqual(set(hooks), {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
                                      "PreCompact", "Stop", "Interrupt", "SessionEnd"})
        guard = hooks["PreToolUse"].pop()
        # Runs apart from the memory check and without onFailure, so its own failure never stops shell or file work.
        self.assertEqual(guard, {"matcher": "^(Bash|Read|Grep)$", "hooks": [{
            "type": "command", "command": 'python3 -I -B "${CLAUDE_PLUGIN_ROOT}/hooks/guard.py"', "timeout": 5}]})
        for event, (group,) in hooks.items():
            command, = group["hooks"]
            self.assertEqual(command["type"], "command")
            self.assertEqual(command["command"],
                             'python3 -I -B "${CLAUDE_PLUGIN_ROOT}/hooks/run.py" ' + event + ' "${CLAUDE_PLUGIN_DATA}"')
            self.assertIn(command["timeout"], range(1, 13))
            # Without this the host sends a memory call whose check crashed, hung or could not start.
            self.assertEqual(command.get("onFailure"), "block" if event == "PreToolUse" else None)
            if event in ("PreToolUse", "PostToolUse"):
                matcher = re.compile(group["matcher"])
                self.assertTrue(matcher.fullmatch("mcp__my-zeta4g__memory_get"))
                self.assertFalse(matcher.fullmatch("mcp__another__memory_get"))
                self.assertEqual(bool(matcher.fullmatch("Edit")), event == "PostToolUse")

    def test_one_handoff_owner_and_no_secondary_hook_declarations(self):
        for skill in ("handoff", "doctor", "setup", "status"):
            text = (PACKAGE / "skills" / skill / "SKILL.md").read_text()
            opening, front, body = text.split("---\n", 2)
            self.assertFalse(opening)
            self.assertIn(f"name: {skill}\n", front)
            self.assertIn("description: ", front)
            self.assertNotIn("hooks:", front)
            self.assertEqual(front.count("pantry-delegation: v1"), int(skill == "handoff"))
            self.assertEqual(front.count("prompt-optimizer-owner: handoff"), int(skill == "handoff"))
            self.assertTrue(body.strip())
        global_entry = (PACKAGE / "skills/setup/global-pantry.md").read_text()
        self.assertEqual(global_entry.count("zeta4g-pantry:handoff"), 1)
        self.assertNotIn(VERSION, global_entry)
        self.assertNotIn("plugins/cache", global_entry)
