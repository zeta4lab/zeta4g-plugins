"""Exercise the installed CLI hook without a title tool or local service."""
import hashlib
import json
import os
import time
import unittest
import uuid

from .lab import Lab


class FirstTitle(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)
        self.cli = self.lab.home / ".gemini/antigravity-cli"
        self.annotations = self.cli / "annotations"

    def start(self, prompt="릴리스 계획 확인해 줘", *, env=None, step=1, number=0, **fields):
        lab = self.lab
        self.brain = self.cli / "brain" / lab.sid
        self.brain.mkdir(mode=0o700, parents=True, exist_ok=True)
        native = dict(lab.env, PLUGIN_ROOT=str(lab.plugin), ANTIGRAVITY_CONVERSATION_ID=lab.sid)
        native.update(env or {})
        fields.setdefault("artifactDirectoryPath", str(self.brain))
        lab.text, lab.step = prompt, step
        return lab.invoke(number, env=native, **fields)

    @property
    def annotation(self):
        return self.annotations / (self.lab.sid + ".pbtxt")

    def test_first_question_and_handoff_use_only_the_classified_title(self):
        self.lab.setup("local", "--auto-title")
        for prompt, title in [("릴리스 계획 확인해 줘", "릴리스 계획 확인"),
                              ("이전 담당자에게 인수인계 받아서 진행해.", "인수인계 작업 재개"),
                              ("첫 요청에서 제목이 자동으로 바뀌게 해 줘.", "자동제목 변경"),
                              ("Fix the auth bug. PRIVATE-TOKEN", "Auth Bug Fix")]:
            with self.subTest(prompt=prompt):
                self.lab.sid = str(uuid.uuid4())
                cue = self.start(prompt)
                self.assertNotIn("stage=title", cue)
                expected = "[Example] " + title
                self.assertEqual(self.annotation.read_text(), 'title:"' + expected + '"')
                self.assertEqual(self.annotation.stat().st_mode & 0o777, 0o600)
                self.assertEqual(self.lab.state()["title"], {
                    "owned": hashlib.sha256(expected.encode()).hexdigest(), "status": "managed", "initial": True})
                self.assertNotIn("PRIVATE", json.dumps(self.lab.state()))
                self.assertFalse(self.lab.state()["active"])

    def test_worktree_inherits_first_prompt_routing(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write", "--auto-title")
        lab.run("/usr/bin/git", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                "commit", "--allow-empty", "-qm", "Init")
        tree = lab.home / "linked"
        lab.run("/usr/bin/git", "worktree", "add", "-q", "--detach", str(tree))
        lab.run("/usr/bin/git", "config", "extensions.worktreeConfig", "true")
        lab.run("/usr/bin/git", "config", "--worktree", "core.untrackedCache", "true", cwd=tree)
        for prompt, title, dev in (("리뷰후, 수정진행해.", "변경", True),
                                   ("리뷰 후 고쳐줘", "오류 수정", True),
                                   ("핸드오프해.", "핸드오프 작성", True),
                                   ("핸드오프를 저장해줘", "핸드오프 작성", True),
                                   ("핸드오프 받고 진행해", "인수인계 작업 재개", True),
                                   ("Prepare a handoff", "Prepare Handoff", True),
                                   ("핸드오프 내용을 확인해 줘", "세션 확인", False),
                                   ("리뷰해줘. 수정은 하지 마", None, False)):
            with self.subTest(prompt=prompt):
                lab.sid = str(uuid.uuid4())
                cue = self.start(prompt, cwd=tree)
                self.assertEqual("Personal autosave approved" in cue, dev)
                if title:
                    self.assertEqual(self.annotation.read_text(), f'title:"[Example] {title}"')
                else:
                    self.assertFalse(self.annotation.exists())

    def native_title(self, content='title:"Host title"', *, age=0, offset=0):
        self.lab.sid = str(uuid.uuid4())
        presence = self.cli / "presence" / (self.lab.sid + ".lock")
        presence.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.annotations.mkdir(mode=0o700, exist_ok=True)
        presence.touch(mode=0o600)
        self.annotation.write_text(content)
        self.annotation.chmod(0o600)
        created = time.time() - age - 0.05
        os.utime(presence, (created, created))
        os.utime(self.annotation, (created + offset, created + offset))

    def test_first_interactive_host_title_is_claimed_once_in_replace_mode(self):
        self.lab.setup("local", "--auto-title")
        self.native_title()
        self.annotation.chmod(0o644)
        self.assertNotIn("stage=title", self.start())
        self.assertEqual(self.annotation.read_text(), 'title:"[Example] 릴리스 계획 확인"')
        self.assertEqual(self.annotation.stat().st_mode & 0o777, 0o600)
        self.assertTrue(self.lab.state()["title"]["initial"])
        self.assertNotIn("Host title", json.dumps(self.lab.state()))
        saved = 'title:"Chosen by user"'
        self.annotation.write_text(saved)
        self.start("Check the deployment plan", step=5)
        self.assertEqual(self.annotation.read_text(), saved)

    def test_preserve_older_ambiguous_or_protected_titles(self):
        self.lab.setup("local", "--auto-title")
        for kwargs in [dict(age=30), dict(offset=-10), dict(content='title:"Test"\npinned:true'),
                       dict(content='title:"Name"\nother:"Kept"'), dict(content="unknown"),
                       dict(content='title:""'), dict(content='title:"  "')]:
            with self.subTest(kwargs=kwargs):
                self.native_title(**kwargs)
                before = self.annotation.read_bytes()
                self.assertNotIn("stage=title", self.start())
                self.assertEqual(self.annotation.read_bytes(), before)
                self.assertEqual(self.lab.state()["title"]["status"], "protected")
        self.native_title()
        self.annotation.chmod(0o664)
        self.start()
        self.assertEqual(self.annotation.read_text(), 'title:"Host title"')
        self.lab.manage("titles", "--auto", "--preserve", "--apply")
        self.native_title()
        self.start()
        self.assertEqual(self.annotation.read_text(), 'title:"Host title"')
        self.assertEqual(self.lab.state()["title"]["status"], "protected")

    def test_concurrent_rename_is_detected_after_staging(self):
        self.lab.setup("local", "--auto-title")
        self.native_title()
        # Simulate the user renaming in the CLI while Pantry flushes its temp file.
        entry = self.lab.plugin / "hooks/run.py"
        entry.write_text("""import os
from pathlib import Path
original = os.fsync
def rename_once(fd):
    os.fsync = original
    target = Path.home() / ".gemini/antigravity-cli/annotations" / (os.environ["ANTIGRAVITY_CONVERSATION_ID"] + ".pbtxt")
    target.write_text('title:"User rename"')
    original(fd)
os.fsync = rename_once
""" + entry.read_text())
        self.start()
        self.assertEqual(self.annotation.read_text(), 'title:"User rename"')
        self.assertEqual(self.lab.state()["title"], dict(status="protected", reason="race"))
        self.assertEqual(list(self.annotations.iterdir()), [self.annotation])

    def test_never_replace_unrelated_metadata_or_recreate_a_title_on_resume(self):
        self.lab.setup("local", "--auto-title")
        self.annotations.mkdir(mode=0o700, parents=True)
        saved = 'title:"User title"\npinned:true\n'
        self.annotation.write_text(saved)
        self.assertNotIn("stage=title", self.start())
        self.assertEqual(self.annotation.read_text(), saved)
        self.assertEqual(self.lab.state()["title"]["status"], "protected")
        self.assertNotIn("User title", json.dumps(self.lab.state()))
        self.lab.sid = str(uuid.uuid4())
        self.start()
        self.annotation.unlink()
        self.start()
        self.start("Fix the auth bug", step=5)
        self.assertFalse(self.annotation.exists())

    def test_title_protection_requested_in_a_question_survives_the_next_prompt(self):
        self.lab.setup("local", "--auto-title")
        self.assertNotIn("stage=title", self.start("배포 계획 확인해 줘. 기존 제목 유지."))
        self.assertNotIn("stage=title", self.start("릴리스 계획 확인해 줘", step=5))
        self.assertEqual(self.lab.state()["title"], {"status": "protected", "explicit": True})
        self.assertFalse(self.annotations.exists())

    def test_ignore_unbound_non_initial_and_opted_out_prompts(self):
        self.lab.setup()
        self.start()
        self.assertFalse(self.annotations.exists())
        self.lab.manage("titles", "--auto", "--apply")
        for kwargs in [
            dict(prompt="안녕"), dict(prompt="인수인계 받고 진행해. 기존 제목 유지."),
            dict(prompt="설정이 바뀌게 해 줘. 제목은 그대로 둬."),
            dict(step=5), dict(number=1), dict(rootConversationId=str(uuid.uuid4())),
            dict(artifactDirectoryPath=str(self.lab.repo)),
            dict(env={"ANTIGRAVITY_CONVERSATION_ID": str(uuid.uuid4())}),
            dict(env={"ANTIGRAVITY_ROOT_CONVERSATION_ID": str(uuid.uuid4())}),
            dict(env={"PLUGIN_ROOT": str(self.lab.repo)}),
            dict(env={"ANTIGRAVITY_CSRF_TOKEN": "incomplete"}),
            dict(env={"ANTIGRAVITY_LS_ADDRESS": "example.invalid:1234"}),
        ]:
            with self.subTest(kwargs=kwargs):
                self.lab.sid = str(uuid.uuid4())
                self.start(**kwargs)
                self.assertFalse(self.annotations.exists())

    def test_unsafe_directory_or_link_cannot_redirect_a_title_write(self):
        self.lab.setup("local", "--auto-title")
        self.cli.mkdir(mode=0o700, parents=True)
        self.annotations.symlink_to(self.lab.repo, target_is_directory=True)
        self.assertIn("follow the zeta4g-handoff", self.start())
        self.assertFalse((self.lab.repo / self.annotation.name).exists())
        self.annotations.unlink()
        self.annotations.mkdir()
        self.annotations.chmod(0o777)
        self.lab.sid = str(uuid.uuid4())
        self.start()
        self.assertFalse(self.annotation.exists())
        self.annotations.chmod(0o700)
        self.lab.sid = str(uuid.uuid4())
        self.annotation.symlink_to(self.lab.home / "missing")
        self.start()
        self.assertTrue(self.annotation.is_symlink())
        self.assertFalse((self.lab.home / "missing").exists())

    def test_one_named_project_outside_git_does_not_select_it(self):
        self.lab.oauth()
        self.lab.setup("personal", "--auto-title")
        self.start("Check PR #23 for alpha", cwd=self.lab.home)
        self.assertIn("[Example]", self.annotation.read_text())
        self.assertFalse(self.lab.store.exists())
        self.assertFalse((self.lab.policy.parent / "away" / (self.lab.sid + ".json")).exists())
