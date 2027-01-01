"""Account registry, worktrees and device isolation for the shared queue."""
import json
from concurrent.futures import ThreadPoolExecutor
import unittest

from tests.work import rows
from tests.repositories import BINDING, KEY, git, identify, prepare, profile


class AccountRepositories(unittest.TestCase):
    def test_both_hosts_one_checkout(self):
        x, c = prepare(self)
        for client in (x, c):
            client.work()
            self.assertNotIn(str(client.lab.repo), json.loads(client.lab.policy.read_bytes())["repositories"])
        self.assertNotEqual(x.lab.state()["memory"]["request"], c.lab.state()["memory"]["request"])
        queued = rows(x.lab)
        self.assertEqual(len(queued), 2)
        self.assertEqual({item["agent"] for item in queued}, {"codex", "claude"})
        self.assertEqual({item["repository_binding"] for item in queued}, {BINDING})
        self.assertEqual({item["repository"] for item in queued}, {KEY})
        self.assertNotEqual(queued[0]["start_key"], queued[1]["start_key"])
        self.assertEqual((x.lab.home / "github-log").read_text().splitlines(), ["lookup", "lookup"])

    def test_other_device_different_root_and_worktree(self):
        x, _ = prepare(self)
        _, c = prepare(self, "projects")
        other = c.lab.repo.parent / "linked"
        git(c.lab, "worktree", "add", "--detach", str(other))
        c.lab.repo = other
        for client in (x, c):
            client.work()
            item, = rows(client.lab)
            self.assertEqual(item["root"], str(client.lab.repo))
            self.assertEqual(item["repository_binding"], BINDING)
        self.assertNotIn("id", c.lab.state()["memory"])


    def test_setup_and_registration_do_not_change_oauth(self):
        x, c = prepare(self, apply=False)
        files = [x.lab.config, x.lab.home / ".claude.json", c.lab.config / "settings.json"]
        before = [path.read_bytes() for path in files]
        for client in (x, c):
            lab = client.lab
            command = profile(lab, client.identity["device"], lab.repo.parent)
            self.assertIn("Preview only", lab.manage(*command))
            self.assertNotIn("account_repositories", json.loads(lab.policy.read_bytes()))
            lab.manage(*command, "--apply")
            saved = lab.policy.read_bytes()
            lab.manage(*command, "--apply")
            self.assertIn("github.com/17/29 alpha", lab.manage("repository", "--project", "alpha"))
            self.assertEqual(lab.policy.read_bytes(), saved)
            self.assertTrue(client.configure("--account").strip().endswith("/oauth/personal-autosave"))
            self.assertEqual(json.loads(lab.manage("doctor", "--json"))["registration"], "check-at-runtime")
        self.assertEqual([path.read_bytes() for path in files], before)
        self.assertIn("github.py", str(x.lab.event("UserPromptSubmit", prompt="Hello")))
        self.assertNotIn("pantry_repository", str(c.submit("Fix search. Local only.")))
        self.assertEqual((x.lab.home / "github-log").read_text().splitlines(), ["lookup", "lookup"])

    def test_initial_profile_without_a_manual_checkout_or_global_link(self):
        clients = prepare(self, apply=False)
        for client in clients:
            lab = client.lab
            lab.manage("setup-global", "--restore", "--apply")
            lab.policy.unlink()
        for client in clients:
            lab = client.lab
            command = profile(lab, client.identity["device"], lab.repo.parent)
            self.assertIn("Preview only", lab.manage(*command))
            self.assertFalse(lab.policy.exists())
            lab.manage(*command, "--apply")
            self.assertEqual(json.loads(lab.policy.read_bytes())["repositories"], {})
            client.work()

    def test_all_requests_enter_discovery_and_optouts_stay_offline(self):
        for client in prepare(self):
            for prompt in ("Test the connection", "Verify status", "연결 테스트만 해줘", "ok", "왜?"):
                self.assertIn("pantry_repository", str(client.submit(prompt)))
            count = (client.lab.home / "github-log").read_bytes()
            self.assertNotIn("pantry_repository", str(client.submit("Fix the bug. No memory.")))
            self.assertEqual(count, (client.lab.home / "github-log").read_bytes())
            client.denied("projects", {})

    def test_only_trusted_root_real_checkout_and_history(self):
        x, c = prepare(self)
        lab = x.lab
        log = lab.home / "github-log"
        root = lab.repo
        for url in ("https://example.invalid/example/fruit.git", "git@github.com:another/fruit.git",
                    "https://a@github.com/example/fruit", "https://github.com/example/fruit?token=test",
                    "file:///private/fruit", "https://github.com/example/../fruit"):
            git(lab, "remote", "set-url", "origin", url)
            self.assertNotIn("pantry_repository", str(x.submit()))
            x.denied("projects", {})
        git(lab, "remote", "set-url", "origin", "https://github.com/Example/Fruit.git")
        git(lab, "remote", "add", "other", "git@github.com:example/fruit.git")
        self.assertNotIn("pantry_repository", str(x.submit()))
        git(lab, "remote", "remove", "other")
        (root / ".mcp.json").write_text("{}")
        self.assertNotIn("pantry_repository", str(x.submit()))
        (root / ".mcp.json").unlink()
        linked = root.parent / "linked"
        git(lab, "worktree", "add", "--detach", str(linked))
        copied = root.parent / "copied"
        copied.mkdir()
        (copied / ".git").write_bytes((linked / ".git").read_bytes())
        lab.repo = copied
        self.assertNotIn("pantry_repository", str(x.submit()))
        lab.repo = root
        self.assertFalse(log.exists())
        path = lab.home / "github-response"
        data = json.loads(path.read_text())
        original = path.read_bytes()
        repo = data["data"]["repository"]
        for name, bad in [("isFork", True), ("isArchived", True), ("isDisabled", True),
                          ("databaseId", False), ("owner", {"databaseId": 0}),
                          ("nameWithOwner", "other/fruit"),
                          ("defaultBranchRef", {"target": {"history": {"nodes": [{"oid": "0"*40}]}}})]:
            value = repo[name]
            repo[name] = bad
            path.write_text(json.dumps(data))
            self.assertNotIn("pantry_repository", str(c.submit()), name)
            c.denied("projects", {})
            repo[name] = value
        path.write_bytes(original)
        lab.repo = linked
        x.resolve()
        (linked / ".git").unlink()
        x.denied("projects", {})
        self.assertEqual(x.gate()["scope"], "local")

    def test_late_unmatched_wrong_agent_or_revoked(self):
        for client in prepare(self):
            client.submit()
            event = client.lookup()
            self.assertNotIn("Include repository_binding", client.post(event, client.response()))
            client.denied("projects", {})
            bad = client.lookup(tool_input={"repository": "f"*64})
            self.assertIn("deny", str(client.lab.event("PreToolUse", **bad)))
            client.pre(event)
            self.assertIn("deny", str(client.lab.event("PreToolUse", **client.lookup())))
            self.assertNotIn("Include repository_binding", client.post(event, client.response(agent="other")))
            self.assertNotIn("Include repository_binding", client.post(event, client.response()))
            client.denied("projects", {})
            client.resolve()
            client.denied("projects", {"repository_binding": "4"*64})
            client.denied("context", {"project": "alpha", "shared": False})
            client.submit()
            client.denied("projects", {})
            removal = client.lookup()
            client.pre(removal)
            self.assertIn("Keep work local", client.post(removal, client.response(project=None, binding=None)))
            client.denied("projects", {})
            if client.x:
                self.assertEqual(client.gate()["scope"], "local")

    def test_explicit_limits_and_other_host_exclusions_take_priority(self):
        x, c = prepare(self)
        lab = c.lab
        path = lab.policy
        original = json.loads(path.read_text())
        for scope, mode in [("local", "read"), ("shared", "write"), ("personal", "read")]:
            entry = dict(project="alpha", label="Fruit", memory_scope=scope, mode=mode,
                         device="workstation", connection=original["account_repositories"]["connection"])
            if scope == "local":
                entry.pop("connection")
            path.write_text(json.dumps(dict(original, repositories={str(lab.repo): entry})))
            self.assertNotIn("pantry_repository", str(x.submit()))
            self.assertNotIn("pantry_repository", str(c.submit()))
        path.write_text(json.dumps(original))
        lab.manage(*profile(lab, "workstation", lab.repo.parent, "--exclude-root", str(lab.repo)), "--apply")
        for client in (x, c):
            self.assertNotIn("pantry_repository", str(client.submit()))
        self.assertFalse((lab.home / "github-log").exists())

    def test_connection_change_clone_change_or_local_opt_out(self):
        x, c = prepare(self)
        x.work()
        c.work()
        c.lab.oauth(url="https://changed.example.invalid/oauth/mcp")
        c.denied("context", dict(project="alpha", shared=False))
        git(x.lab, "remote", "set-url", "origin", "git@github.com:example/not-fruit.git")
        x.denied("context", dict(project="alpha", shared=False))
        self.assertEqual(x.gate()["scope"], "local")
        git(x.lab, "remote", "set-url", "origin", "git@github.com:example/fruit.git")
        x.configure("--disable", "--apply")
        x.submit()
        event = x.lookup()
        x.pre(event)
        notice = x.post(event, x.response())
        self.assertNotIn("Check account autosave", notice)
        self.assertNotIn("save_probe", x.lab.state())
        self.assertNotIn("save_grant", x.lab.state())
        x.lab.manage("setup-global", "--disable-repositories", "--apply")
        x.denied("projects", {})
        self.assertEqual(x.gate()["scope"], "local")

    def test_slow_provider_does_not_block_another_client(self):
        x, c = prepare(self)
        tool = x.lab.home / "gh"
        tool.write_text(tool.read_text().replace("set -eu", "set -eu\nsleep 1"))
        with ThreadPoolExecutor(2) as workers:
            calls = [workers.submit(client.submit) for client in (x, c)]
            for task in calls:
                self.assertIn("pantry_repository", str(task.result()))
        self.assertEqual((x.lab.home / "github-log").read_text().splitlines(), ["lookup", "lookup"])
        for name in ("work", "report", "autosave", "workspaces", "checkout", "enrollment", "github", "discovery"):
            self.assertEqual((x.lab.plugin / "hooks" / (name + ".py")).read_bytes(),
                             (c.lab.plugin / "hooks" / (name + ".py")).read_bytes())

    def test_global_gate_integrity_and_ambiguous_workspaces(self):
        x, c = prepare(self)
        script = x.lab.home / ".agents/skills/pantry/scripts/checkout.py"
        script.write_text(script.read_text() + "\n# unmanaged edit\n")
        self.assertNotIn("pantry_repository", str(x.submit()))
        x.lab.manage(*profile(x.lab, "lab", x.lab.repo.parent), "--apply", success=False)
        c.lab.manage(*profile(c.lab, "lab", c.lab.repo.parent), "--apply", ok=False)
        c.lab.manage(*profile(c.lab, "workstation", c.lab.home), "--apply", ok=False)
        c.lab.manage(*profile(c.lab, "workstation", c.lab.repo), "--apply", ok=False)
        self.assertFalse((x.lab.home / "github-log").exists())

    def test_verified_project_must_be_current_personal_write_only(self):
        from tests.autosave import approval
        for client in prepare(self):
            client.resolve()
            grant = dict(approval(client), repository_binding=BINDING)
            for change in [dict(repository_binding="e"*64), dict(mode="shared"), dict(projects=["alpha","beta"]),
                           dict(project_access=[dict(project="alpha", role="read", write_consent_required=True)])]:
                notice = client.call("projects", {}, dict(grant, **change))
                self.assertNotIn("Local work report", str(notice))
                client.denied("context", dict(project="alpha", shared=False))

    def test_worktree_device_profile_when_hook_runs_in_main_checkout(self):
        x, c = prepare(self)
        root = x.lab.repo
        linked = root.parent / "linked-mismatch"
        git(x.lab, "worktree", "add", "--detach", str(linked))
        sub = linked / "sub"
        sub.mkdir()
        for client in (x, c):
            lab = client.lab
            prompt = lab.event("UserPromptSubmit", prompt="Fix the memory bug", cwd=sub, process_cwd=root)
            self.assertIn("pantry_repository once with repository=", str(identify(lab, prompt, sub)))
            lookup = client.lookup()
            pre = lab.event("PreToolUse", cwd=sub, process_cwd=root, **lookup)
            self.assertNotEqual(pre.get("hookSpecificOutput", {}).get("permissionDecision"), "deny")
            active = lab.event("PostToolUse", cwd=sub, process_cwd=root, **lookup,
                               tool_response={"structuredContent": client.response()})
            self.assertIn("repository_binding=", str(active))
            check = client.envelope("projects", {})
            pre_mem = lab.event("PreToolUse", cwd=sub, process_cwd=root, **check)
            self.assertNotEqual(pre_mem.get("hookSpecificOutput", {}).get("permissionDecision"), "deny")
        # Host-managed worktrees under ~/.codex/worktrees/<id>/<repo> and <primary>/.claude/worktrees/<name>.
        codex_wt = x.lab.home / ".codex/worktrees/wt-1/app"
        claude_wt = root / ".claude/worktrees/feat"
        git(x.lab, "worktree", "add", "--detach", str(codex_wt))
        git(x.lab, "worktree", "add", "--detach", str(claude_wt))
        for client, wt in ((x, codex_wt), (c, claude_wt)):
            lab = client.lab
            prompt = lab.event("UserPromptSubmit", prompt="Fix the search bug", cwd=wt, process_cwd=root)
            self.assertIn("pantry_repository once with repository=", str(identify(lab, prompt, wt)))
            lookup = client.lookup()
            pre = lab.event("PreToolUse", cwd=wt, process_cwd=root, **lookup)
            self.assertNotEqual(pre.get("hookSpecificOutput", {}).get("permissionDecision"), "deny")
            active = lab.event("PostToolUse", cwd=wt, process_cwd=root, **lookup,
                               tool_response={"structuredContent": client.response()})
            self.assertIn("repository_binding=", str(active))
