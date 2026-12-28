"""Claude Code delivery, installed skill routing, private state and recovery."""
from concurrent.futures import ThreadPoolExecutor
import json
import unittest
import uuid

from .lab import Lab, PACKAGE, PLUGIN, write_json


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def test_isolated_opt_in_and_no_implicit_credential_or_policy_migration(self):
        lab = self.lab
        other = lab.policy.with_name("policy.json")
        write_json(other, {"version": 2, "repositories": {str(lab.repo): {"mode": "write"}}})
        before = other.read_bytes()
        self.assertEqual(lab.event("SessionStart", source="startup"), {})
        self.assertIn("Preview only", lab.setup(apply=False))
        self.assertFalse(lab.policy.exists())
        lab.setup()
        lab.setup(ok=False)
        self.assertEqual(lab.policy.stat().st_mode & 0o777, 0o600)
        doc = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual((doc["memory_scope"], doc["transport"]), ("local", "none"))
        self.assertFalse(doc["duplicate_plugins"])
        self.assertEqual(other.read_bytes(), before)
        self.assertFalse((lab.home / ".agents").exists())
        self.assertFalse((lab.home / ".codex").exists())
        self.assertFalse((lab.home / ".claude.json").exists())
        self.assertFalse(lab.data.exists())

    def test_alternate_claude_profile_has_no_default_checkout_grant(self):
        lab = self.lab
        lab.setup()
        lab.manage("setup-global", "--apply")
        default_policy = lab.policy.read_bytes()
        default_skill = lab.entry.read_bytes()
        lab.config = lab.home / "separate profile"
        lab.env["CLAUDE_CONFIG_DIR"] = str(lab.config)
        lab.data = lab.config / "plugins/data/zeta4g-pantry-zeta4g"
        lab.install()
        self.assertFalse(lab.event("SessionStart", source="startup"))
        lab.manage("doctor", ok=False)
        lab.setup()
        self.assertTrue((lab.config / "zeta4g-pantry/claude-policy.json").is_file())
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_skill"], "absent")
        self.assertIn("Local checkpoints", str(lab.event("SessionStart", source="startup")))
        self.assertEqual(lab.policy.read_bytes(), default_policy)
        self.assertEqual(lab.entry.read_bytes(), default_skill)

    def test_approval_link_upgrade_restore_and_preserve_custom_file(self):
        lab = self.lab
        lab.setup()
        before = lab.policy.read_bytes()
        self.assertIn("Preview only", lab.manage("setup-global"))
        self.assertFalse(lab.entry.exists())
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda _: lab.manage("setup-global", "--apply"), range(3)))
        original = lab.entry.read_bytes(), lab.entry.stat().st_ino, lab.entry.stat().st_mtime_ns
        self.assertEqual(original[0].count(b"zeta4g-pantry:handoff"), 1)
        self.assertNotIn(str(lab.plugin).encode(), original[0])
        self.assertEqual(lab.entry.stat().st_mode & 0o777, 0o600)
        lab.install("99.0.0-fixture.1")
        (lab.plugin / "skills/setup/global-pantry.md").write_text("Future template")
        self.assertIn("already linked", lab.manage("setup-global", "--apply"))
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_skill"], "linked")
        self.assertEqual((lab.entry.read_bytes(), lab.entry.stat().st_ino, lab.entry.stat().st_mtime_ns), original)
        self.assertIn(str(lab.plugin), str(lab.event("SessionStart", source="startup")))
        lab.manage("setup-global", "--restore")
        self.assertTrue(lab.entry.exists())
        lab.manage("setup-global", "--restore", "--apply")
        self.assertFalse(lab.entry.exists())
        lab.entry.write_text("My custom entry")
        lab.manage("setup-global", "--apply", ok=False)
        lab.manage("setup-global", "--restore", "--apply", ok=False)
        self.assertEqual(lab.entry.read_text(), "My custom entry")
        self.assertEqual(lab.policy.read_bytes(), before)

    def test_tampered_link_untrusted_helper_and_duplicate_plugins(self):
        lab = self.lab
        lab.setup()
        installed, lab.plugin = lab.plugin, PACKAGE
        lab.manage("setup-global", "--apply", ok=False)
        lab.plugin = installed
        lab.manage("setup-global", "--apply")
        lab.entry.write_text(lab.entry.read_text() + "Edited by user")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_skill"], "changed")
        lab.manage("setup-global", "--apply", ok=False)
        write_json(lab.config / "settings.json", {"enabledPlugins": {PLUGIN: True, "zeta4g-pantry@other": True}})
        self.assertTrue(json.loads(lab.manage("doctor", "--json"))["duplicate_plugins"])
        self.assertIn("Conflicting", str(lab.event("SessionStart", source="startup")))
        self.assertFalse(list(lab.data.rglob("state.json")))

    def test_one_cue_per_prompt_across_compact_resume_and_upgrade(self):
        lab = self.lab
        lab.setup("local", "--auto-title")
        lab.manage("setup-global", "--apply")
        self.assertIn("Global pantry delegates here", str(lab.event("SessionStart", source="startup")))
        def submit(_):
            return lab.submit("검색 테스트를 개선해 줘. PRIVATE-EXAMPLE")

        with ThreadPoolExecutor(4) as pool:
            answers = list(pool.map(submit, range(4)))
        self.assertEqual(sum(bool(answer) for answer in answers), 1)
        context = next(a["hookSpecificOutput"] for a in answers if a)
        self.assertEqual(context["additionalContext"].count("Let handoff alone clarify"), 1)
        self.assertEqual(context["additionalContext"].count("zeta4g-pantry:handoff"), 1)
        self.assertTrue(context["sessionTitle"].startswith("[Example]"))
        self.assertIn("Checkpoint received", lab.begin())
        lab.event("PreCompact", trigger="auto")
        lab.install("99.0.0-fixture.1")
        for source in ("compact", "resume"):
            self.assertIn(str(lab.plugin), str(lab.event("SessionStart", source=source)))
            self.assertEqual(submit(0), {})
            self.assertIn("Checkpoint received", lab.checkpoint("progress", progress="Resuming checks"))
        old, lab.prompt = lab.prompt, str(uuid.uuid4())
        self.assertIn("Let handoff alone", str(submit(0)))
        self.assertFalse(lab.submit(prompt_id=old))
        self.assertEqual(lab.state()["turn"], lab.prompt)
        self.assertNotIn("PRIVATE-EXAMPLE", str(lab.state()) + str(answers))
        self.assertEqual(len(list(lab.data.rglob("state.json"))), 1)

    def test_renamed_mid_session_and_incompatible_handoff(self):
        lab = self.lab
        lab.setup("local", "--auto-title")
        lab.manage("setup-global", "--apply")
        lab.event("SessionStart", source="startup")
        self.assertIn("sessionTitle", lab.submit()["hookSpecificOutput"])
        lab.prompt = str(uuid.uuid4())
        self.assertNotIn("sessionTitle", lab.submit(session_title="User choice")["hookSpecificOutput"])
        self.assertEqual(lab.state()["title"], {"status": "protected"})
        handoff = lab.plugin / "skills/handoff/SKILL.md"
        handoff.write_text(handoff.read_text().replace("pantry-delegation: v1", "pantry-delegation: v2"))
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_skill"], "incompatible")
        lab.manage("setup-global", "--apply", ok=False)

    def test_interrupted_request_resumes_without_a_second_begin_or_title(self):
        lab = self.lab
        lab.setup("local", "--auto-title")
        lab.event("SessionStart", source="startup")
        task = "Refactor the parser"
        self.assertEqual(lab.submit(task)["hookSpecificOutput"]["sessionTitle"], "[Example] 리팩터링")
        lab.begin()
        lab.checkpoint("progress", progress="Parser reviewed")
        lab.event("Interrupt", reason="user")
        lab.event("SessionStart", source="resume")
        self.assertFalse(lab.submit(task))
        self.assertIn("already recorded", lab.begin())
        self.assertEqual(lab.state()["note"]["progress"], "Parser reviewed")
        self.assertNotIn(" · Check ", lab.finish())
        self.assertFalse(lab.event("Stop", stop_hook_active=False))
        lab.prompt = str(uuid.uuid4())
        next_prompt = lab.submit("이 기능을 구현해 줘")["hookSpecificOutput"]
        self.assertNotIn("sessionTitle", next_prompt)
        self.assertEqual(next_prompt["additionalContext"].count("Let handoff alone clarify"), 1)
        self.assertNotIn("already recorded", lab.begin())

    def test_manual_title_is_never_replaced_and_chat_is_quiet(self):
        lab = self.lab
        lab.setup("local", "--auto-title")
        lab.event("SessionStart", source="startup", session_title="Private custom title")
        for text in ("안녕하세요", "다음 프롬프트만 다듬어 줘. 오류를 고쳐 줘", "How do I test the plugin?"):
            lab.prompt = str(uuid.uuid4())
            self.assertFalse(lab.submit(text))
        lab.prompt = str(uuid.uuid4())
        output = lab.submit()
        self.assertNotIn("sessionTitle", output["hookSpecificOutput"])
        self.assertIn("protected", lab.begin())
        self.assertNotIn("Private custom title", str(lab.state()))
        self.assertEqual(lab.state()["title"]["status"], "protected")

    def test_review_late_edit_interrupt_resume_and_end(self):
        lab = self.lab
        lab.setup()
        lab.event("SessionStart", source="startup")
        self.assertNotIn("sessionTitle", lab.submit()["hookSpecificOutput"])
        lab.begin()
        lab.checkpoint("progress", progress="Preparing tests")
        self.assertIn("Local checkpoints only", lab.checkpoint("status"))
        self.assertNotIn(" · Check ", lab.finish())
        self.assertEqual(lab.state()["outcome"], "complete")
        lab.event("PostToolUse", tool_name="Edit", tool_input={}, tool_response={})
        self.assertEqual(lab.event("Stop", stop_hook_active=False)["decision"], "block")
        self.assertNotIn("decision", lab.event("Stop", stop_hook_active=True))
        lab.event("Interrupt", reason="user")
        self.assertEqual(lab.state()["status"], "interrupted")
        self.assertIn("Find records", str(lab.event("SessionStart", source="resume")))
        lab.prompt = str(uuid.uuid4())
        lab.submit()
        lab.begin()
        lab.finish()
        self.assertFalse(lab.event("Stop", stop_hook_active=False))
        self.assertFalse(lab.submit())
        self.assertFalse(lab.state()["active"])
        lab.event("SessionEnd", reason="other")
        self.assertEqual(lab.state()["status"], "ended")

    def test_unregistered_wrong_session_subagent_and_missing_prompt_id(self):
        lab = self.lab
        lab.setup()
        self.assertFalse(lab.event("SessionStart", cwd=lab.home, source="startup"))
        self.assertIn("Invalid", str(lab.submit(session_id=str(uuid.uuid4()))))
        self.assertFalse(lab.submit(agent_id="worker"))
        self.assertIn("Invalid", str(lab.submit(prompt_id="")))
        self.assertFalse(list(lab.data.rglob("state.json")))
        cmd = ("python3", "-I", "-B", str(lab.plugin / "hooks/checkpoint.py"))
        self.assertIn("Claude Code", lab.run(*cmd, '{"stage":"status"}', ok=False))
        self.assertIn("Invalid", lab.run(*cmd, '{"stage":"progress","progress":"token=abc"}',
                                         env=dict(lab.env, CLAUDE_CODE_SESSION_ID=lab.sid), ok=False))

    def test_project_settings_mode_null_and_false_override(self):
        lab = self.lab
        lab.setup()
        local = lab.repo / ".claude/settings.local.json"
        write_json(local, {"enabledPlugins": None})
        local.chmod(0o664)
        self.assertFalse(json.loads(lab.manage("doctor", "--json"))["duplicate_plugins"])
        write_json(lab.config / "settings.json",
                   {"enabledPlugins": {PLUGIN: True, "zeta4g-pantry@other": True}})
        write_json(local, {"enabledPlugins": {"zeta4g-pantry@other": False}})
        local.chmod(0o664)
        self.assertFalse(json.loads(lab.manage("doctor", "--json"))["duplicate_plugins"])
        self.assertIn("Local checkpoints", str(lab.event("SessionStart", source="startup")))
