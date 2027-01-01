"""A global entry must keep working when only the active plugin is replaced."""
from concurrent.futures import ThreadPoolExecutor
import json
import stat
import unittest
import uuid

from tests import copy_tree
from .lab import Lab, PLUGIN, TOOLS


GATE = """---
name: pantry
description: Synthetic device guard
---

# Zeta4G Pantry

## 현재 경로 확인

~/.agents/skills/pantry/scripts/pantry.py status
session_owner=plugin
PRIVATE-DEVICE-GUARD

"""
OPTIMIZER = """## 개발 요청과 인수인계 자동 정리

실질적인 개발·검토 요청

- **담당 선택** — prompt-optimizer
- **전역 처리** — legacy
- **초안만 요청한 경우** — legacy
- **재사용** — legacy

"""
WORKFLOW = """## 요청에 맞는 절차

- **설정과 진단** — legacy
- **상태와 연결 시험** — legacy
- **개발과 재개** — legacy
- **인수인계** — legacy
"""
CUE = "Let handoff alone clarify this request once"


class DelegationTests(unittest.TestCase):
    def setUp(self):
        lab = self.lab = Lab()
        self.addCleanup(lab.close)
        version = json.loads((PLUGIN / "plugin.json").read_text())["version"]
        lab.plugin = lab.config.parent / "plugins/cache/zeta4g/zeta4g-pantry" / version
        copy_tree(PLUGIN, lab.plugin)
        lab.env["PLUGIN_ROOT"] = str(lab.plugin)
        with lab.config.open("a") as config:
            config.write('\n[plugins."zeta4g-pantry@zeta4g"]\nenabled = true\n')
        self.skill = lab.home / ".agents/skills/pantry/SKILL.md"
        self.backup = self.skill.with_name(".before-delegation")
        self.helper = self.skill.parent / "scripts/pantry.py"
        self.settings = {p: p.read_bytes() for p in (lab.policy, lab.config)}

    def setup_global(self, *args, **kw):
        return self.lab.manage("setup-global", *args, **kw)

    def legacy(self, optimizer=True):
        self.helper.parent.mkdir(parents=True, mode=0o700)
        self.helper.write_text("raise RuntimeError('never execute this helper during setup')")
        self.skill.write_text(GATE + (OPTIMIZER if optimizer else "") + WORKFLOW)
        self.skill.chmod(0o600)
        return self.skill.read_bytes()

    def doctor(self):
        return json.loads(self.lab.manage("doctor", "--json"))

    def test_first_install_preview_idempotency_and_removal(self):
        self.assertEqual(self.doctor()["global_skill"], "absent")
        self.assertIn("Preview only", self.setup_global())
        self.assertFalse((self.lab.home / ".agents").exists())
        self.assertIn("linked", self.setup_global("--apply"))
        entry = self.skill.read_text()
        self.assertEqual(stat.S_IMODE(self.skill.stat().st_mode), 0o600)
        self.assertNotIn(str(self.lab.home), entry)
        self.assertNotIn(self.lab.plugin.name, entry)
        self.assertNotIn("plugins/cache", entry)
        self.assertIn("zeta4g-pantry:handoff", entry)
        self.assertIn("pantry-delegation: v1", entry)
        self.assertIn("every request in a registered repository", entry)
        self.assertIn("keep work local", entry)
        self.assertNotIn("older plugin", entry)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.doctor()["global_skill"], "linked")
        original = self.skill.stat()
        self.assertIn("already linked", self.setup_global("--apply"))
        self.assertIn("Preview only", self.setup_global("--restore"))
        self.assertEqual(self.skill.stat().st_ino, original.st_ino)
        self.assertEqual(self.skill.stat().st_mtime_ns, original.st_mtime_ns)
        self.assertIn("restored", self.setup_global("--restore", "--apply"))
        self.assertFalse(self.skill.exists())
        self.assertFalse(self.lab.data.exists())
        for path, raw in self.settings.items():
            self.assertEqual(path.read_bytes(), raw)

    def test_legacy_migration_and_restore(self):
        old = self.legacy()
        helper = self.helper.read_bytes()
        self.assertEqual(self.doctor()["global_skill"], "legacy")
        self.assertIn("Legacy global", str(self.lab.event("SessionStart", source="startup")))
        self.assertIn("back up", self.setup_global())
        self.assertEqual(self.skill.read_bytes(), old)
        self.assertFalse(self.backup.exists())
        self.setup_global("--apply")
        self.assertTrue(self.skill.read_text().startswith(GATE))
        self.assertNotIn("## 개발 요청과", self.skill.read_text())
        self.assertNotIn("## 요청에 맞는", self.skill.read_text())
        self.assertEqual(self.backup.read_bytes(), old)
        self.assertEqual(stat.S_IMODE(self.backup.stat().st_mode), 0o600)
        self.assertEqual(self.helper.read_bytes(), helper)
        message = str(self.lab.event("SessionStart", source="resume"))
        self.assertIn("Global pantry delegates here", message)
        self.assertNotIn("PRIVATE-DEVICE-GUARD", message + self.lab.manage("doctor"))
        self.assertEqual(message.count("zeta4g-pantry:handoff"), 1)
        self.setup_global("--restore", "--apply")
        self.assertEqual(self.skill.read_bytes(), old)
        self.setup_global("--apply")
        self.assertEqual(self.backup.read_bytes(), old)
        for path, raw in self.settings.items():
            self.assertEqual(path.read_bytes(), raw)

    def test_setup_refreshes_an_older_unmodified_entry(self):
        template = self.lab.plugin / "skills/setup/global-pantry.md"
        current = template.read_text()
        self.assertNotIn("/usr/bin/python3", current)
        for old in (None, self.legacy):
            template.write_text(current.replace("`python3 -I", "`/usr/bin/python3 -I"))
            original = old() if old else None
            self.setup_global("--apply")
            stale = self.skill.read_bytes()
            self.assertIn(b"/usr/bin/python3", stale)
            template.write_text(current)
            # An older entry stays valid until the owner refreshes it.
            self.assertEqual(self.doctor()["global_skill"], "linked")
            self.assertIn("refresh the managed", self.setup_global())
            self.assertEqual(self.skill.read_bytes(), stale)
            if old:
                self.backup.write_text("PRIVATE-EDIT")
                self.assertIn("already linked", self.setup_global("--apply"))
                self.assertEqual(self.skill.read_bytes(), stale)
                self.backup.write_bytes(original)
            self.setup_global("--apply")
            fresh = self.skill.read_text()
            self.assertNotIn("/usr/bin/python3", fresh)
            self.assertEqual(self.doctor()["global_skill"], "linked")
            self.assertIn("already linked", self.setup_global("--apply"))
            if old:
                self.assertTrue(fresh.startswith(GATE))
                self.assertEqual(self.backup.read_bytes(), original)
            self.setup_global("--restore", "--apply")
            if old:
                self.assertEqual(self.skill.read_bytes(), original)

    def test_concurrent_initial_setup_keeps_one_backup_and_one_route(self):
        old = self.legacy()
        self.setup_global("--app", success=False)
        self.assertFalse(self.backup.exists())
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.setup_global("--apply"), range(4)))
        self.assertEqual(sum("Global Pantry linked." in msg for msg in results), 1)
        self.assertEqual(self.backup.read_bytes(), old)
        self.assertEqual(self.skill.read_text().count("zeta4g-pantry:handoff"), 1)
        self.assertFalse(list(self.skill.parent.glob(".zp-*")))

    def test_legacy_without_optimizer_and_conflicting_backup(self):
        old = self.legacy(optimizer=False)
        self.assertEqual(self.doctor()["global_skill"], "legacy")
        self.backup.write_text("PRIVATE-COPY")
        self.assertIn("Different recovery", self.setup_global("--apply", success=False))
        self.assertEqual(self.skill.read_bytes(), old)
        self.backup.unlink()
        self.setup_global("--apply")
        linked = self.skill.read_bytes()
        self.backup.write_text("PRIVATE-EDIT")
        self.setup_global("--restore", "--apply", success=False)
        self.assertEqual(self.skill.read_bytes(), linked)
        self.helper.unlink()
        self.assertEqual(self.doctor()["global_skill"], "unsafe")

    def test_custom_changes_are_never_reset_by_setup_or_hooks(self):
        self.legacy()
        for value in ["unrelated", GATE + WORKFLOW + "\n## Custom\n", GATE + OPTIMIZER]:
            self.skill.write_text(value)
            self.assertEqual(self.doctor()["global_skill"], "custom")
            self.setup_global("--apply", success=False)
            self.assertEqual(self.skill.read_text(), value)
        self.skill.write_text(GATE + WORKFLOW)
        self.setup_global("--apply")
        edited = self.skill.read_text() + "PRIVATE-EDIT\n"
        self.skill.write_text(edited)
        self.assertEqual(self.doctor()["global_skill"], "changed")
        msg = str(self.lab.event("SessionStart", source="startup"))
        self.assertIn("Unverified global", msg)
        self.assertNotIn("PRIVATE-EDIT", msg)
        self.setup_global("--apply", success=False)
        self.setup_global("--restore", "--apply", success=False)
        self.assertEqual(self.skill.read_text(), edited)

    def test_refuse_unsafe_paths_and_uninstalled_helper(self):
        lab = self.lab
        target = lab.home / "foreign"
        target.mkdir()
        alias = lab.home / ".agents"
        alias.symlink_to(target)
        self.assertEqual(self.doctor()["global_skill"], "unsafe")
        self.setup_global("--apply", success=False)
        self.assertFalse(list(target.iterdir()))
        alias.unlink()
        self.legacy()
        original = self.skill.rename(target / "original")
        for link in (self.skill.symlink_to, self.skill.hardlink_to):
            link(original)
            self.setup_global("--apply", success=False)
            self.assertEqual(self.doctor()["global_skill"], "unsafe")
            self.skill.unlink()
        original.rename(self.skill)
        self.skill.chmod(0o666)
        self.setup_global("--apply", success=False)
        self.skill.chmod(0o600)
        self.skill.parent.chmod(0o777)
        self.setup_global("--apply", success=False)
        self.skill.parent.chmod(0o700)
        lab.plugin = PLUGIN
        self.assertIn("installed setup", self.setup_global("--apply", success=False))
        self.assertFalse(self.backup.exists())

    def test_conflict_stops_event_processing_without_disabling_any_plugin(self):
        lab = self.lab
        self.setup_global("--apply")
        second = '\n[plugins."zeta4g-pantry@other"]\nenabled = true\n'
        lab.config.write_bytes(self.settings[lab.config] + second.encode())
        before = lab.config.read_bytes()
        self.assertTrue(self.doctor()["duplicate_plugins"])
        self.setup_global("--apply", success=False)
        self.assertIn("Conflicting", lab.event("SessionStart", source="startup")["systemMessage"])
        self.assertFalse(lab.event("UserPromptSubmit", prompt="Fix the memory bug"))
        denied = lab.event("PreToolUse", tool_name=TOOLS + "memory_projects", tool_input={})
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertFalse(list(lab.data.rglob("state.json")))
        self.assertEqual(lab.config.read_bytes(), before)
        lab.config.write_bytes(self.settings[lab.config] + second.replace("true", "false").encode())
        self.assertFalse(self.doctor()["duplicate_plugins"])
        self.assertIn("delegates here", str(lab.event("SessionStart", source="startup")))

    def test_link_never_registers_a_root_or_grants_local_memory_access(self):
        lab = self.lab
        policy = json.loads(lab.policy.read_text())
        policy["version"] = 2
        policy["repositories"][str(lab.repo)]["memory_scope"] = "local"
        lab.policy.write_text(json.dumps(policy))
        self.setup_global("--apply")
        other = lab.home / "another checkout"
        lab.git_init(other)
        self.assertFalse(lab.event("SessionStart", cwd=other, source="startup"))
        self.assertFalse(lab.data.exists())
        self.assertIn("Local checkpoints only", str(lab.event("SessionStart", source="startup")))
        for cwd in (lab.repo, other):
            result = lab.event("PreToolUse", cwd=cwd, tool_name=TOOLS + "memory_projects", tool_input={})
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(json.loads(lab.policy.read_text()), policy)
        self.assertEqual(lab.config.read_bytes(), self.settings[lab.config])

    def test_incompatible_handoff_cannot_claim_by_body_or_duplicate_field(self):
        lab = self.lab
        self.setup_global("--apply")
        original = self.skill.read_bytes()
        handoff = lab.plugin / "skills/handoff/SKILL.md"
        current = handoff.read_text()
        marker = "  pantry-delegation: v1"
        for invalid in ("", "  pantry-delegation: unknown", marker + "\n" + marker):
            with self.subTest(invalid=invalid):
                handoff.write_text(current.replace(marker, invalid) + "\n" + marker + "\n")
                self.assertEqual(self.doctor()["global_skill"], "incompatible")
                self.assertIn("Unverified global", str(lab.event("SessionStart", source="startup")))
                self.setup_global("--apply", success=False)
                self.assertEqual(self.skill.read_bytes(), original)

    def test_replay_cannot_reopen_finished_work_but_a_new_draft_starts_work(self):
        lab = self.lab
        self.setup_global("--apply")
        lab.event("SessionStart", source="startup")
        lab.begin()
        lab.event("PostToolUse", tool_name=TOOLS + "memory_projects", tool_input={},
                  tool_response={"structuredContent": {"projects": ["alpha"]}})
        lab.event("PostToolUse", tool_name=TOOLS + "memory_context",
                  tool_input={"project": "alpha", "shared": False},
                  tool_response={"structuredContent": {"memories": []}})
        lab.finish(memory="unchanged", why="Read access")
        self.assertFalse(lab.event("Stop", stop_hook_active=False))
        self.assertEqual(lab.state()["outcome"], "complete")
        for source in ("compact", "resume"):
            lab.event("SessionStart", source=source)
            self.assertFalse(lab.event("UserPromptSubmit", prompt="Fix the memory bug"))
            self.assertFalse(lab.state()["active"])
            self.assertEqual(lab.state()["outcome"], "complete")
        lab.turn = str(uuid.uuid4())
        draft = lab.event("UserPromptSubmit", prompt="다음 프롬프트만 다듬어 줘. 오류를 고쳐 줘")
        self.assertIn(CUE, str(draft))
        self.assertTrue(lab.state()["active"])
        self.assertFalse(lab.event("UserPromptSubmit", prompt="다음 프롬프트만 다듬어 줘. 오류를 고쳐 줘"))

    def test_one_cue_per_turn_across_concurrent_delivery_compact_resume_and_update(self):
        lab = self.lab
        self.setup_global("--apply")
        original = self.skill.read_bytes()
        lab.event("SessionStart", source="startup")

        def submit(_=None):
            msg = lab.event("UserPromptSubmit", prompt="검색 테스트를 개선해 줘. PRIVATE-INPUT")
            if not msg:
                return 0
            context = msg["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(context.count("zeta4g-pantry:handoff"), 1)
            self.assertEqual(context.count(CUE), 1)
            return 1

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(submit, range(4))), 1)
        lab.checkpoint("protect")
        lab.event("PreCompact", trigger="auto")
        for source in ("compact", "resume"):
            lab.event("SessionStart", source=source)
            self.assertEqual(submit(), 0)
        old = lab.plugin
        lab.plugin = old.with_name("99.0.0-fixture.1")
        old.rename(lab.plugin)
        lab.env["PLUGIN_ROOT"] = str(lab.plugin)
        manifest = lab.plugin / "plugin.json"
        manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), version=lab.plugin.name)))
        (lab.plugin / "skills/setup/global-pantry.md").write_text("A changed future setup template")
        self.assertEqual(self.doctor()["global_skill"], "linked")
        msg = lab.event("SessionStart", source="resume")["hookSpecificOutput"]["additionalContext"]
        self.assertIn(lab.plugin.name, msg)
        self.assertNotIn(old.name, msg)
        self.assertEqual(submit(), 0)
        lab.turn = str(uuid.uuid4())
        self.assertEqual(submit(), 1)
        self.assertEqual(submit(), 0)
        self.assertEqual(lab.state()["title"]["status"], "protected")
        self.assertNotIn("PRIVATE-INPUT", str(lab.state()))
        self.assertEqual(self.skill.read_bytes(), original)
        self.assertEqual(len(list(lab.data.rglob("state.json"))), 1)
