"""Use real disposable linked worktrees. Only a verified link to a registered main checkout is inherited."""
import json
import subprocess
import unittest
import uuid

from .lab import Lab, TOOLS, grant


class WorktreeTests(unittest.TestCase):
    def setUp(self):
        lab = self.lab = Lab()
        self.addCleanup(lab.close)
        self.tree = lab.home / "linked checkout"

        def git(*args):
            subprocess.run(["git", *args], check=True, cwd=lab.repo, env=lab.env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "--allow-empty", "-m", "Fixture")
        git("worktree", "add", "--detach", str(self.tree))
        self.policy = json.loads(lab.policy.read_text())

    def bind(self, **settings):
        entries = self.policy["repositories"]
        entries[str(self.tree)] = dict(entries[str(self.lab.repo)], **settings)
        self.lab.policy.write_text(json.dumps(self.policy))

    def access(self, cwd, **kwargs):
        self.lab.event("UserPromptSubmit", cwd=cwd, prompt="Read the project", **kwargs)
        self.lab.paired("memory_brief", {}, grant("read"), cwd=cwd, **kwargs)

    def pre(self, cwd, **kwargs):
        return self.lab.event("PreToolUse", cwd=cwd, tool_name=TOOLS + "memory_brief",
                              tool_use_id=str(uuid.uuid4()), tool_input={"project": "alpha", "shared": False}, **kwargs)

    def test_explicit_binding_wins_and_no_parent_state(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.begin()
        self.assertIn("hookSpecificOutput", self.pre(self.tree))
        self.access(self.tree)
        self.assertEqual(self.pre(self.tree), {})
        self.bind()
        self.assertIn("hookSpecificOutput", self.pre(self.tree))
        self.bind(worktree_of=str(lab.home))
        self.assertIn("hookSpecificOutput", self.pre(self.tree))
        self.bind(worktree_of=str(lab.repo))
        output = lab.event("SessionStart", source="startup", cwd=self.tree)
        self.assertIn("hookSpecificOutput", output)
        self.assertNotIn("Repair recall", json.dumps(output))
        self.access(self.tree)
        self.assertEqual(self.pre(self.tree), {})
        nested = self.tree / "sub"
        nested.mkdir()
        self.assertEqual(self.pre(nested), {})
        self.assertEqual(len(list(lab.data.glob("sessions/*/*/state.json"))), 2)
        self.bind(worktree_of=str(lab.repo), project="other")
        self.assertIn("hookSpecificOutput", self.pre(self.tree))

    def test_excluded_worktree_does_not_inherit(self):
        self.assertIn("project alpha", self.lab.manage("doctor", cwd=self.tree))
        for name in ("account_repositories", "paused_account_repositories"):
            self.lab.policy.write_text(json.dumps(dict(self.policy, **{name: dict(exclude=[str(self.tree)])})))
            output = self.lab.event("PreToolUse", cwd=self.tree, tool_name=TOOLS + "memory_brief", tool_input={})
            self.assertEqual(output["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_copied_or_symlinked_gitfile_never_authorizes(self):
        lab = self.lab
        self.bind(worktree_of=str(lab.repo))
        dotgit = self.tree / ".git"
        copied = lab.home / "copy"
        copied.mkdir()
        (copied / ".git").write_bytes(dotgit.read_bytes())
        self.policy["repositories"][str(copied)] = self.policy["repositories"][str(self.tree)]
        lab.policy.write_text(json.dumps(self.policy))
        self.assertIn("hookSpecificOutput", self.pre(copied))
        target = dotgit.rename(self.tree / "other")
        dotgit.symlink_to(target)
        self.assertIn("hookSpecificOutput", self.pre(self.tree))

    def test_registration_checks_the_primary_root(self):
        lab = self.lab
        args = ("setup", "--label", "Second", "--project", "alpha",
                "--device", "lab", "--apply")
        lab.manage(*args, cwd=self.tree, success=False)
        lab.manage(*args, "--worktree-of", lab.home, cwd=self.tree, success=False)
        self.assertEqual(json.loads(lab.policy.read_text()), self.policy)
        lab.manage(*args, "--worktree-of", lab.repo, cwd=self.tree)
        entries = json.loads(lab.policy.read_text())["repositories"]
        self.assertEqual(entries[str(self.tree)]["worktree_of"], str(lab.repo))
        self.assertIn("project alpha", lab.manage("doctor", cwd=self.tree))
        self.access(self.tree)
        self.assertEqual(self.pre(self.tree), {})

    def test_worktree_and_subdirectory_succeed_when_hook_runs_in_main_checkout(self):
        lab = self.lab
        nested = lab.repo / "nested/dir"
        nested.mkdir(parents=True)
        # Hook process runs in main checkout while session cwd is the linked worktree or a subdirectory.
        self.assertIn("hookSpecificOutput", lab.event("SessionStart", source="startup", cwd=self.tree, process_cwd=lab.repo))
        self.access(self.tree, process_cwd=lab.repo)
        self.assertEqual(self.pre(self.tree, process_cwd=lab.repo), {})
        self.access(nested, process_cwd=lab.repo)
        self.assertEqual(self.pre(nested, process_cwd=lab.repo), {})
        # Security checks still reject files, symlinks, relative paths, and excluded worktrees.
        regular = lab.repo / "plain.txt"
        regular.write_text("x")
        link = lab.home / "tree-link"
        link.symlink_to(self.tree)
        for bad in (regular, link, "relative/path"):
            self.assertEqual(self.pre(bad, process_cwd=lab.repo)["hookSpecificOutput"]["permissionDecision"], "deny", bad)
        lab.policy.write_text(json.dumps(dict(self.policy, account_repositories=dict(exclude=[str(self.tree)]))))
        denied = lab.event("PreToolUse", cwd=self.tree, process_cwd=lab.repo,
                           tool_name=TOOLS + "memory_brief", tool_input={})
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
