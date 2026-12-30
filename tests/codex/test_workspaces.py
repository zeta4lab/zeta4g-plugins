"""First use from clean homes, policy handshakes, path gate and reservation sharing."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import unittest
import uuid

from tests.autosave import Client, MID, SESSION, result, save_and_check, setup_pair
from tests.claude.lab import write_json
from tests.repositories import BINDING, KEY, Registered, clone, git, prepare

REVISION = "a" * 64
TOOL = "mcp__my-zeta4g__pantry_workspaces"
CONNECT = "mcp__my-zeta4g__pantry_connect"
PROJECT = "repo-" + KEY[:32]


def selector(value="~/personal example", kind="allow", revision=REVISION):
    return hashlib.sha256(f"pantry-workspaces-v1:{revision}:{kind}:{value}".encode()).hexdigest()


def automatic(case, folder="personal", *, gate=True):
    x, c = prepare(case, folder, apply=False)
    target = x.lab.home / ".local/bin/gh"
    target.parent.mkdir(parents=True)
    (x.lab.home / "gh").rename(target)
    clients = []
    for previous in (x, c):
        lab = previous.lab
        lab.policy.unlink()
        if gate:
            lab.manage("setup-global", "--account-workspaces", "--apply")
        else:
            lab.manage("setup-global", "--restore", "--apply")
        case.assertFalse(lab.policy.exists())
        clients.append(Workspace(case, lab, previous.identity["agent"], "unknown"))
    return clients


class Workspace(Registered):
    def policy(self, **changes):
        return dict(version=1, mode="personal", agent=self.identity["agent"],
                    revision=REVISION, rules=[selector()], excluded=[]) | changes

    def metadata(self, **changes):
        return dict(Client.envelope(self, "projects", {}), tool_name=TOOL) | changes

    def lookup(self, **changes):
        return super().lookup(tool_input=dict(repository=KEY, workspace=selector())) | changes

    def response(self, **changes):
        return super().response(workspace=selector()) | changes

    def request(self, prompt="Fix the memory bug"):
        first = str(self.submit(prompt))
        self.case.assertIn("pantry_workspaces once with no arguments", first)
        for private in ("example", "fruit", KEY, str(self.lab.home), "pantry_repository", "memory_projects"):
            self.case.assertNotIn(private, first)
        self.case.assertFalse(self.lab.event("UserPromptSubmit", prompt=prompt))
        event = self.metadata()
        self.pre(event)
        return event

    def resolve(self, prompt="Fix the memory bug"):
        lab = self.lab
        gate = self.x and (lab.home / ".agents/skills/pantry/scripts/pantry.py").exists()
        self.case.assertFalse(lab.event("SessionStart", source="startup"))
        event = self.request(prompt)
        if gate:
            pending = self.gate()
            self.case.assertEqual((pending["scope"], pending["memory_scope"], pending["project"]),
                                  ("workspace", "local", None))
            self.case.assertNotIn("repository", pending)
        self.denied("projects", {})
        notice = self.post(event, self.policy())
        self.case.assertIn("repository=" + KEY + " workspace=" + selector(), notice)
        self.case.assertEqual("global path gate" in notice, self.x)
        if gate:
            status = self.gate()
            self.case.assertEqual((status["scope"], status["workspace"]), ("discovery", selector()))
        call = self.lookup()
        self.pre(call)
        notice = self.post(call, self.response())
        self.case.assertIn("Check account autosave", notice)
        self.case.assertIn("repository_binding=" + BINDING, notice)
        self.case.assertEqual(notice.count("Global Pantry delegates once")
                              + notice.count("The installed Pantry hook owns this turn"), 1)
        self.identity["device"] = re.search(r"and device ([a-z0-9_-]+)", notice)[1]
        self.case.assertRegex(self.identity["device"], "^" + self.identity["agent"] + "-[0-9a-f]{32}$")
        if gate:
            status = self.gate()
            self.case.assertEqual((status["scope"], status["workspace"]), ("personal", selector()))
            self.case.assertEqual(status["device"], self.identity["device"])
            self.case.assertEqual(status["repository_binding"], BINDING)


class AccountWorkspaces(unittest.TestCase):
    def test_explicitly_disabled_creation_keeps_repository_lookup_available(self):
        x, _ = automatic(self, gate=False)
        lab = x.lab
        lab.config.write_text(lab.config.read_text().replace("[mcp_servers.my-zeta4g]",
                              '[mcp_servers.my-zeta4g]\ndisabled_tools=["pantry_connect"]'))
        x.post(x.request(), x.policy())
        lookup = x.lookup()
        x.pre(lookup)
        notice = x.post(lookup, x.response(project=None, binding=None))
        self.assertNotIn("pantry_connect once", notice)
        self.assertIn("deny", str(lab.event("PreToolUse", **x.lookup(tool_name=CONNECT))))
        x.resolve()

    def test_initial_task_title_survives_another_prompt_on_an_automatic_project(self):
        _, c = automatic(self)
        c.post(c.request(), c.policy())
        lookup = c.lookup()
        c.pre(lookup)
        c.post(lookup, c.response(project=PROJECT))
        c.lab.prompt = str(uuid.uuid4())
        output = c.lab.submit("Refactor the parser", session_title="Memory Bug Fix")["hookSpecificOutput"]
        self.assertNotIn("sessionTitle", output)

    def test_first_prompt_connects_only_the_verified_missing_project(self):
        for client in automatic(self):
            with self.subTest(client=client.identity["agent"]):
                lab = client.lab
                welcome = client.submit("핸드오프해.")["hookSpecificOutput"]
                if not client.x:
                    self.assertEqual(welcome.get("sessionTitle"), "핸드오프 작성")
                self.assertNotIn("fruit", str(welcome))
                policy = client.metadata()
                client.pre(policy)
                client.post(policy, client.policy())
                connect = client.lookup(tool_name=CONNECT)
                self.assertIn("deny", str(lab.event("PreToolUse", **connect)))
                lookup = client.lookup()
                client.pre(lookup)
                cue = client.post(lookup, client.response(project=None, binding=None))
                self.assertIn("pantry_connect once with repository=" + KEY + " workspace=" + selector(), cue)
                self.assertNotIn("memory_projects", cue)
                if client.x:
                    self.assertEqual(client.gate()["operation"], "pantry_connect")
                client.denied("projects", {})
                for fake in (client.lookup(), client.lookup(tool_name=CONNECT, tool_input=dict(repository=KEY)),
                             client.lookup(tool_name=CONNECT, tool_input=dict(repository=KEY, workspace="0"*64))):
                    self.assertIn("deny", str(lab.event("PreToolUse", **fake)))
                client.pre(connect)
                self.assertIn("deny", str(lab.event("PreToolUse", **connect)))
                active = client.post(connect, client.response(project=PROJECT))
                self.assertIn("repository_binding=" + BINDING, active)
                self.assertIn("current account project " + PROJECT, active)
                if client.x:
                    self.assertEqual(client.gate()["project"], PROJECT)
                else:
                    self.assertEqual(lab.state()["title"]["status"], "managed")
                self.assertFalse(lab.policy.exists())
                client.denied("context", dict(project=PROJECT, shared=False))
                access = dict(mode="personal", projects=[PROJECT], repository_binding=BINDING,
                              project_access=[dict(project=PROJECT, role="write", write_consent_required=False,
                                                   autosave=False)],
                              personal_autosave=dict(version=1, agent=client.identity["agent"], state="unset",
                                                     revision=None))
                client.call("projects", {}, access)
                client.call("context", dict(project=PROJECT, shared=False), dict(memories=[]), automatic=False)
                self.assertNotIn("id", lab.state()["memory"])

    def test_wrong_project_and_unpaired_connect_cannot_grant_access(self):
        for client in automatic(self):
            for bad in (dict(project="other"), dict(workspace="b"*64), dict(project=None, binding=None)):
                event = client.request()
                client.post(event, client.policy())
                lookup = client.lookup()
                client.pre(lookup)
                client.post(lookup, client.response(project=None, binding=None))
                connect = client.lookup(tool_name=CONNECT)
                client.pre(connect)
                response = client.response(project=PROJECT)
                self.assertNotIn("repository_binding=", client.post(client.lookup(tool_name=CONNECT), response))
                self.assertNotIn("repository_binding=", client.post(connect, response | bad))
                self.assertNotIn("repository_binding=", client.post(connect, response))
                client.denied("projects", {})

    def test_device_folder_requires_current_account_rule_before_connect(self):
        for client in prepare(self):
            for match in (False, True):
                client.submit()
                lookup = client.lookup()
                client.pre(lookup)
                cue = client.post(lookup, client.response(project=None, binding=None))
                self.assertIn("pantry_workspaces once", cue)
                policy = dict(Client.envelope(client, "projects", {}), tool_name=TOOL)
                client.pre(policy)
                rules = dict(version=1, mode="personal", agent=client.identity["agent"], revision=REVISION,
                             rules=[selector()], excluded=[] if match else [selector("~/personal/app", "exclude")])
                notice = client.post(policy, rules)
                if not match:
                    self.assertNotIn("pantry_connect", notice)
                    client.denied("projects", {})
                    continue
                self.assertIn("pantry_connect once", notice)
                connect = client.lookup(tool_name=CONNECT, tool_input=dict(repository=KEY, workspace=selector()))
                client.pre(connect)
                self.assertIn("repository_binding=", client.post(
                    connect, client.response(workspace=selector(), project=PROJECT)))
                if client.x:
                    self.assertEqual(client.gate()["scope"], "personal")

    def test_one_account_same_home_two_clients(self):
        x, c = automatic(self)
        files = [x.lab.config, x.lab.home / ".claude.json", c.lab.config / "settings.json"]
        before = [path.read_bytes() for path in files]
        with ThreadPoolExecutor(2) as workers:
            tasks = [workers.submit(client.work) for client in (x, c)]
            for task in tasks:
                task.result()
        self.assertEqual([path.read_bytes() for path in files], before)
        self.assertFalse(x.lab.policy.exists() or c.lab.policy.exists())
        self.assertNotEqual(x.identity["device"], c.identity["device"])
        self.assertNotEqual(x.lab.state()["memory"]["request"], c.lab.state()["memory"]["request"])
        self.assertIn("memory_save once", x.finish())
        self.assertIn("Another client reserved", c.finish())
        save_and_check(x, result(device=x.identity["device"]))
        self.assertEqual(x.lab.state()["checks"]["memory"], MID)
        self.assertEqual(x.gate().get("session_id"), SESSION)
        self.assertEqual(c.lab.state()["checks"]["memory"], "unchanged")
        self.assertEqual((x.lab.home / "github-log").read_text().splitlines(), ["lookup", "lookup"])

    def test_fresh_homes_no_global_no_manual_profile(self):
        x, _ = automatic(self, gate=False)
        _, c = automatic(self, gate=False)
        for client in (x, c):
            client.work()
            self.assertIn("memory_save once", client.finish())
        self.assertNotEqual(x.identity["device"].split("-")[1], c.identity["device"].split("-")[1])
        proof = result(device=x.identity["device"])
        save_and_check(x, proof)
        save_and_check(c, dict(proof, duplicate=True))
        self.assertNotIn("id", c.lab.state()["memory"])

    def test_no_match_or_invalid_claim_never_contacts_github(self):
        for client in automatic(self):
            for change in (dict(mode="shared"), dict(agent="other"), dict(rules=[], revision=None),
                           dict(rules=[selector("~/personal another"), selector("~/other example")]),
                           dict(excluded=[selector("~/personal/app", "exclude")]),
                           dict(excluded=[selector()]), dict(rules=[selector(), selector()]),
                           dict(revision="b" * 64), dict(version=True), dict(unexpected="extra")):
                with self.subTest(agent=client.identity["agent"], keys=list(change)):
                    notice = client.post(client.request(), client.policy(**change))
                    self.assertNotIn("pantry_repository", notice)
                    client.denied("projects", {})
                    if client.x:
                        self.assertEqual(client.gate()["scope"], "local")
            self.assertFalse((client.lab.home / "github-log").exists())
            self.assertFalse((client.lab.policy.parent / "device.json").exists())

    def test_paired_tools_consume_exact_inputs_once(self):
        for client in automatic(self):
            lab = client.lab

            def denied(event):
                reply = lab.event("PreToolUse", **event)
                self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny", reply)

            self.assertIn("pantry_workspaces", str(client.submit()))
            denied(client.metadata(tool_input={"path": "invalid"}))
            denied(client.lookup())
            if client.x:
                denied(client.metadata(turn_id=str(uuid.uuid4())))
            else:
                denied(client.metadata(mcp_server=dict(name="my-zeta4g", source="project")))
            event = client.metadata()
            client.pre(event)
            denied(client.metadata())
            self.assertNotIn("pantry_repository", client.post(client.metadata(), client.policy()))
            self.assertIn("pantry_repository", client.post(event, client.policy()))
            self.assertNotIn("pantry_repository", client.post(event, client.policy()))
            denied(client.lookup(tool_input={"repository": KEY}))
            denied(client.lookup(tool_input=dict(repository=KEY, workspace="b" * 64)))
            denied(client.lookup(tool_input=dict(repository=KEY, workspace=selector(), owner="example")))
            event = client.lookup()
            client.pre(event)
            denied(client.lookup())
            self.assertNotIn("Check account autosave", client.post(event, client.response(workspace="b" * 64)))
            self.assertNotIn("Check account autosave", client.post(event, client.response()))
            client.denied("projects", {})
        self.assertEqual((lab.home / "github-log").read_text().splitlines(), ["lookup", "lookup"])

    def test_settings_diagnostics_and_opt_out(self):
        for client in automatic(self):
            lab = client.lab
            fail = {"success": False} if client.x else {"ok": False}
            args = ("setup-global", "--account-workspaces")
            report = json.loads(lab.manage("doctor", "--json"))
            self.assertEqual(report["workspace_policy"], "check-at-runtime")
            self.assertEqual(report["memory_scope"], "local")
            self.assertTrue(client.configure("--account").strip().endswith("/oauth/personal-autosave"))
            self.assertIn("Preview only", lab.manage(*args))
            lab.manage(*args, "--apply")
            self.assertFalse(lab.policy.exists())
            for text in ("Hello", "Fix locally. No memory.", "Pantry status", "설명해줘", "/pantry"):
                self.assertNotIn("pantry_workspaces", str(client.submit(text)))
            lab.manage("repository", "--project", "alpha", **fail)
            self.assertFalse((lab.home / "github-log").exists())
            lab.manage("setup-global", "--disable-repositories", "--apply")
            self.assertFalse(json.loads(lab.policy.read_bytes())["account_workspaces"])
            self.assertNotIn("pantry_workspaces", str(client.submit()))
            lab.manage("repository", "--project", "alpha", "--verify-current", **fail)
            lab.manage(*args, "--apply")
            self.assertIn("pantry_workspaces", str(client.submit()))
        self.assertFalse((lab.home / "github-log").exists())
        self.assertIn("github.com/17/29 alpha", lab.manage("repository", "--project", "alpha", "--verify-current"))
        self.assertEqual((lab.home / "github-log").read_text().splitlines(), ["lookup"])

    def test_preview_registration_for_an_existing_personal_checkout(self):
        x, c = setup_pair(self)
        original = str(x.lab.repo)
        clone(x.lab)
        c.lab.repo = x.lab.repo
        gh = x.lab.home / ".local/bin/gh"
        gh.parent.mkdir(parents=True)
        (x.lab.home / "gh").rename(gh)
        for lab in (x.lab, c.lab):
            cfg = json.loads(lab.policy.read_bytes())
            cfg["repositories"][str(lab.repo)] = cfg["repositories"].pop(original)
            write_json(lab.policy, cfg)

        log = x.lab.home / "github-log"
        for client in (x, c):
            lab = client.lab
            saved = lab.policy.read_bytes()
            fail = {"success": False} if client.x else {"ok": False}
            lab.manage("repository", "--project", "other", "--verify-current", **fail)
            preview = lab.manage("repository", "--project", "alpha", "--verify-current")
            self.assertIn("github.com/17/29 alpha", preview)
            self.assertEqual(saved, lab.policy.read_bytes())
            self.assertNotIn("pantry_workspaces", str(client.submit()))
        self.assertEqual(log.read_text().splitlines(), ["lookup", "lookup"])
        self.assertFalse((x.lab.policy.parent / "device.json").exists())

    def test_explicit_exclusions_and_local_only_win_before_discovery(self):
        x, c = automatic(self)
        lab = x.lab
        manual = dict(version=2, repositories={str(lab.repo): dict(mode="read", memory_scope="local",
                      label="Offline", project="alpha", device="standalone")})
        write_json(c.lab.policy, manual)
        self.assertNotIn("pantry_workspaces", str(x.submit()))
        self.assertNotIn("pantry_workspaces", str(c.submit()))
        write_json(c.lab.policy, dict(manual, repositories={}))
        gh = lab.home / ".local/bin/gh"
        c.lab.manage("setup-global", "--device", "workstation", "--personal-root", str(lab.repo.parent),
                     "--github-owner", "example", "--gh", str(gh), "--exclude-root", str(lab.repo), "--apply")
        for client in (x, c):
            self.assertNotIn("pantry_", str(client.submit()))
        self.assertFalse((lab.home / "github-log").exists())

        before = json.loads(c.lab.policy.read_bytes())
        for _ in range(2):
            c.lab.manage("setup-global", "--disable-repositories", "--apply")
            self.assertNotIn("pantry_workspaces", str(x.submit()))
            self.assertNotIn("pantry_", str(c.submit()))
        c.lab.manage("setup-global", "--account-workspaces", "--apply")
        self.assertEqual(json.loads(c.lab.policy.read_bytes()), before)
        self.assertFalse((lab.home / "github-log").exists())

    def test_worktree_requires_both_paths_and_checks_every_exclusion(self):
        x, c = automatic(self)
        for client in (x, c):
            lab = client.lab
            other = lab.home / "trees" / client.identity["agent"]
            git(lab, "worktree", "add", "--detach", str(other))
            lab.repo = other
            both = [selector("~/trees example"), selector()]
            for change in (dict(rules=both[:1]), dict(rules=both[1:]),
                           dict(rules=both, excluded=[selector("~/personal/app", "exclude")]),
                           dict(rules=both, excluded=[selector("~/trees/" + other.name, "exclude")])):
                self.assertNotIn("pantry_repository", client.post(client.request(), client.policy(**change)))
            key = selector("~/trees example")
            message = client.post(client.request(), client.policy(rules=both))
            self.assertIn("workspace=" + key, message)
            lookup = client.lookup(tool_input=dict(repository=KEY, workspace=key))
            client.pre(lookup)
            self.assertIn("Check account autosave", client.post(lookup, client.response(workspace=key)))
        self.assertEqual((lab.home / "github-log").read_text().splitlines(), ["lookup", "lookup"])

    def test_next_prompt_rechecks_regardless_of_stable_alias(self):
        x, c = automatic(self)
        for client in (x, c):
            client.resolve()
            lab = client.lab
            device = client.identity["device"]
            self.assertNotIn("pantry_repository", client.post(client.request(), client.policy(rules=[])))
            client.denied("projects", {})
            client.resolve()
            self.assertEqual(device, client.identity["device"])
            self.assertFalse(client.submit("Thanks"))
            client.denied("projects", {})
        x.resolve()
        gate = x.lab.home / ".agents/skills/pantry/scripts/workspaces.py"
        gate.write_text("raise RuntimeError('modified')\n")
        self.assertEqual(x.gate()["scope"], "local")
        x.denied("projects", {})

    def test_stop_on_changed_origin_home_or_connection(self):
        x, c = automatic(self)
        first, second = x.request(), c.request()
        git(x.lab, "remote", "set-url", "origin", "git@github.com:example/other.git")
        for client, event in ((x, first), (c, second)):
            self.assertNotIn("pantry_repository", client.post(event, client.policy()))
        self.assertFalse((x.lab.home / "github-log").exists())
        git(x.lab, "remote", "set-url", "origin", "git@github.com:example/fruit.git")
        settings = c.lab.repo / ".claude/settings.local.json"
        write_json(settings, {"permissions": {"allow": []}})
        c.resolve()
        c.lab.oauth("https://changed.example.invalid/oauth/mcp")
        c.denied("projects", {})
        write_json(settings, {"enabledPlugins": {"zeta4g-pantry@other": True}})
        self.assertNotIn("pantry_workspaces", str(c.submit()))
        x.resolve()
        (x.lab.policy.parent / "device.json").chmod(0o644)
        self.assertEqual(x.gate()["scope"], "local")
        x.denied("projects", {})

    def test_excluded_directory_inside_checkout_and_linked_worktree(self):
        x, c = automatic(self)
        protected = selector("~/personal/app/private", "exclude")
        root = x.lab.repo
        linked = root.parent / "linked"
        git(x.lab, "worktree", "add", "--detach", str(linked))
        for client, location in ((x, root), (c, linked)):
            lab = client.lab
            folder = location / "private" / "src"
            folder.mkdir(parents=True)
            lab.repo = folder
            message = client.post(client.request(), client.policy(excluded=[protected]))
            self.assertNotIn("pantry_repository", message)
            client.denied("projects", {})
            if client.x:
                self.assertEqual(client.gate()["scope"], "local")
        self.assertFalse((root.parents[1] / "github-log").exists())

        x.lab.repo = root
        rules = x.policy(excluded=[protected])
        self.assertIn("pantry_repository", x.post(x.request(), rules))
        event = x.lookup()
        x.pre(event)
        self.assertIn("Check account autosave", x.post(event, x.response()))
        self.assertEqual(x.gate()["scope"], "personal")
        x.lab.repo = root / "private" / "src"
        self.assertEqual(x.gate()["scope"], "local")
        x.denied("projects", {})

    def test_upgrade_old_offline_checker_without_changing_login_or_policy(self):
        x, _ = automatic(self)
        lab = x.lab
        checker = lab.home / ".agents/skills/pantry/scripts"
        receipt = checker / ".repository-gate.json"
        content = json.loads(receipt.read_bytes())
        content.pop("workspaces.py")
        (checker / "workspaces.py").unlink()
        write_json(receipt, content)
        before = lab.config.read_bytes()
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_path_gate"], "review")
        self.assertNotIn("pantry_workspaces", str(x.submit()))
        self.assertFalse((lab.home / "github-log").exists())
        args = ("setup-global", "--account-workspaces")
        self.assertIn("Preview only", lab.manage(*args))
        self.assertFalse((checker / "workspaces.py").exists())
        lab.manage(*args, "--apply")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_path_gate"], "ready")
        x.resolve()
        self.assertEqual(lab.config.read_bytes(), before)
        self.assertFalse(lab.policy.exists())

    def test_creation_waits_for_a_matching_global_checker_even_with_a_valid_receipt(self):
        x, _ = automatic(self)
        lab = x.lab
        checker = lab.home / ".agents/skills/pantry/scripts"
        receipt = checker / ".repository-gate.json"
        content = json.loads(receipt.read_bytes())
        gate = checker / "global_gate.py"
        gate.write_text(gate.read_text().replace("pantry_connect", "unknown_operation"))
        content[gate.name] = hashlib.sha256(gate.read_bytes()).hexdigest()
        write_json(receipt, content)
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_path_gate"], "review")
        x.post(x.request(), x.policy())
        lookup = x.lookup()
        x.pre(lookup)
        self.assertNotIn("pantry_connect once", x.post(lookup, x.response(project=None, binding=None)))
        self.assertIn("deny", str(lab.event("PreToolUse", **x.lookup(tool_name=CONNECT))))
        lab.manage("setup-global", "--account-workspaces", "--apply")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_path_gate"], "ready")
        self.assertFalse(lab.policy.exists())

    def test_nested_home_matching_concurrent_duplicate_delivery(self):
        for client in automatic(self):
            lab = client.lab
            if client.x:
                root = lab.home / "github/example"
                root.mkdir(parents=True)
                lab.repo.rename(root / "fruit")
            lab.repo = lab.home / "github/example/fruit"
            paired = selector("~/github/example example")
            with ThreadPoolExecutor(2) as pool:
                def race(event, **kwargs):
                    jobs = [pool.submit(lab.event, event, **kwargs) for _ in range(2)]
                    return str([job.result() for job in jobs])

                prompt = race("UserPromptSubmit", prompt="Review the code")
                self.assertEqual(prompt.count("pantry_workspaces once"), 1, prompt)
                event = client.metadata()
                client.pre(event)
                reply = race("PostToolUse", **event,
                             tool_response={"structuredContent": client.policy(rules=[paired])})
                self.assertEqual(reply.count("pantry_repository once"), 1, reply)
                self.assertIn("workspace=" + paired, reply)
                call = client.lookup(tool_input=dict(repository=KEY, workspace=paired))
                client.pre(call)
                reply = race("PostToolUse", **call,
                             tool_response={"structuredContent": client.response(workspace=paired)})
                self.assertEqual(reply.count("Check account autosave"), 1, reply)
            self.assertEqual(lab.state()["events"]["UserPromptSubmit"], 1)
            lab.event("SessionEnd", reason="clear")
            for registration in lab.policy.parent.glob("repository-sessions/*/registration.json"):
                self.assertEqual(set(json.loads(registration.read_bytes())), {"phase", "recent"})
        self.assertEqual((lab.home / "github-log").read_text().splitlines(), ["lookup", "lookup"])

    def test_fresh_install_skips_unconfigured_or_disabled_policy_tool(self):
        x, c = automatic(self, gate=False)
        lab = x.lab
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["global_path_gate"], "absent")
        lab.policy.parent.rmdir()
        before = lab.config.read_text()
        lab.config.write_text(before.replace("[mcp_servers.my-zeta4g]",
                              '[mcp_servers.my-zeta4g]\ndisabled_tools=["pantry_workspaces"]'))
        self.assertNotIn("pantry_workspaces", str(x.submit()))
        self.assertFalse(lab.policy.parent.exists())
        lab.config.write_text(before)
        x.resolve()
        self.assertFalse(lab.policy.exists())
        c.resolve()
        self.assertFalse(c.lab.policy.exists())

    def test_gh_origin_keys_clean_session_end_on_drift_and_permission_request(self):
        x, c = automatic(self)
        # gh CLI writes remote.origin.gh-resolved and users commonly set remote.origin.prune.
        git(x.lab, "config", "remote.origin.gh-resolved", "base")
        git(x.lab, "config", "remote.origin.prune", "true")
        x.resolve()
        c.resolve()
        # Bad discovery PermissionRequest returns {} (defers to host) instead of crashing.
        self.assertEqual(x.lab.event("PermissionRequest", **x.lookup(tool_input={"repository": "0" * 64})), {})
        # Mid-turn remote drift followed by SessionEnd must exit cleanly and clear registration.json.
        git(x.lab, "remote", "set-url", "origin", "git@github.com:other/fruit.git")
        for client in (x, c):
            self.assertEqual(client.lab.event("SessionEnd", reason="other"), {})
        regs = list(x.lab.policy.parent.glob("repository-sessions/*/registration.json"))
        self.assertEqual(len(regs), 2)
        for reg in regs:
            data = json.loads(reg.read_bytes())
            self.assertEqual(data.get("phase"), "blocked")
            self.assertEqual(set(data), {"phase", "recent"})

    def test_worktree_and_subdirectory_exclusions_honor_session_cwd_over_hook_cwd(self):
        x, c = automatic(self)
        protected = selector("~/personal/app/private", "exclude")
        root = x.lab.repo
        linked = x.lab.home / "trees/linked"
        git(x.lab, "worktree", "add", "--detach", str(linked))
        both = [selector("~/trees example"), selector()]
        for client in (x, c):
            lab = client.lab
            # Excluded subdirectory under main checkout or linked worktree must stay blocked even when hook runs in root.
            for base in (root, linked):
                blocked_dir = base / "private/src"
                blocked_dir.mkdir(parents=True, exist_ok=True)
                if client.x:
                    lab.turn = str(uuid.uuid4())
                else:
                    lab.prompt = str(uuid.uuid4())
                prompt = lab.event("UserPromptSubmit", prompt="Fix the memory bug", cwd=blocked_dir, process_cwd=root)
                self.assertIn("pantry_workspaces once with no arguments", str(prompt))
                meta = client.metadata()
                lab.event("PreToolUse", cwd=blocked_dir, process_cwd=root, **meta)
                notice = lab.event("PostToolUse", cwd=blocked_dir, process_cwd=root, **meta,
                                   tool_response={"structuredContent": client.policy(rules=both, excluded=[protected])})
                self.assertNotIn("pantry_repository", str(notice))
            # Allowed subdirectory under linked worktree completes discovery even when hook process runs in main checkout.
            ok_dir = linked / "allowed/src"
            ok_dir.mkdir(parents=True, exist_ok=True)
            if client.x:
                lab.turn = str(uuid.uuid4())
            else:
                lab.prompt = str(uuid.uuid4())
            prompt = lab.event("UserPromptSubmit", prompt="Fix the search bug", cwd=ok_dir, process_cwd=root)
            self.assertIn("pantry_workspaces once with no arguments", str(prompt))
            meta = client.metadata()
            lab.event("PreToolUse", cwd=ok_dir, process_cwd=root, **meta)
            notice = lab.event("PostToolUse", cwd=ok_dir, process_cwd=root, **meta,
                               tool_response={"structuredContent": client.policy(rules=both, excluded=[protected])})
            key = selector("~/trees example")
            self.assertIn("workspace=" + key, str(notice))
            lookup = client.lookup(tool_input=dict(repository=KEY, workspace=key))
            lab.event("PreToolUse", cwd=ok_dir, process_cwd=root, **lookup)
            active = lab.event("PostToolUse", cwd=ok_dir, process_cwd=root, **lookup,
                               tool_response={"structuredContent": client.response(workspace=key)})
            self.assertIn("Check account autosave", str(active))
            # Subsequent memory_projects call with repository_binding also works with mismatched process_cwd.
            check = client.envelope("projects", {})
            pre = lab.event("PreToolUse", cwd=ok_dir, process_cwd=root, **check)
            self.assertNotEqual(pre.get("hookSpecificOutput", {}).get("permissionDecision"), "deny")
        self.assertEqual((root.parents[1] / "github-log").read_text().splitlines(), ["lookup", "lookup"])

    def test_worktree_core_flags_allow_discovery_on_the_first_prompt(self):
        x, c = automatic(self)
        root = x.lab.repo
        git(x.lab, "config", "extensions.worktreeConfig", "true")
        for client, tree, prompt in (
            (c, root / ".claude/worktrees/feature", "리뷰후, 수정진행해."),
            (x, x.lab.home / ".codex/worktrees/task/app", "핸드오프해."),
        ):
            with self.subTest(agent=client.identity["agent"]):
                lab = client.lab
                git(lab, "worktree", "add", "--detach", str(tree))
                lab.repo = tree
                git(lab, "config", "--worktree", "core.untrackedCache", "true")
                if client.x:
                    git(lab, "config", "--worktree", "core.longpaths", "false")
                for skipped in ("변경사항 리뷰해줘", "핸드오프 내용을 확인해 줘", "핸드오프해. 메모리 사용 금지"):
                    self.assertNotIn("pantry_workspaces", str(client.submit(skipped)))
                client.resolve(prompt)
                # A new worktree setting invalidates the active discovery before any memory call.
                git(lab, "config", "--worktree", "core.fsmonitor", "false")
                client.denied("projects", {})
                if client.x:
                    self.assertEqual(client.gate()["scope"], "local")

    def test_worktree_config_is_a_strict_exception_to_the_origin_check(self):
        _, client = automatic(self)
        lab = client.lab
        root = lab.repo
        tree = root / ".claude/worktrees/feature"
        git(lab, "worktree", "add", "--detach", str(tree))
        lab.repo = tree
        config = root / ".git/worktrees/feature/config.worktree"
        common = root / ".git/config.worktree"
        safe = b"[core]\r\n\tuntrackedCache = true\r\n\tlongpaths = false\r\n"
        limit = safe.ljust(1024)

        def check(allowed=False):
            self.assertEqual("pantry_workspaces once" in str(client.submit()), allowed)

        for data in (b"", b"[core]\n", b"longpaths=true\n", b"[core]\nlongpaths=yes\n",
                     safe + b"hooksPath = hooks\n", safe + b"worktree = .\n", safe + b"fsmonitor = true\n",
                     safe + b'[remote "origin"]\nurl = other\n', safe + b'[url "other"]\ninsteadOf = git\n',
                     safe + b"[include]\npath = extra\n", safe + b'[includeIf "onbranch:main"]\npath = extra\n',
                     safe + b"# comment\n", b"[core]\nlongpaths = true ; comment\n",
                     safe + b"\x00", b"[core]\nlongpaths = tr\\\nue\n", limit + b" "):
            with self.subTest(config=data[:80]):
                config.write_bytes(data)
                check()
        config.write_bytes(safe)
        config.chmod(0o666)
        check()
        config.unlink()
        target = tree / "flags"
        target.write_bytes(safe)
        config.symlink_to(target)
        check()
        config.unlink()
        config.hardlink_to(target)
        check()
        config.unlink()
        config.mkdir()
        check()
        config.rmdir()
        common.write_bytes(safe)
        check()
        lab.repo = root
        check()
        common.unlink()
        lab.repo = tree
        for data in (b"[core]\nlongpaths=true", b"[core]\nuntrackedCache=false\n", limit):
            with self.subTest(config=data[:80]):
                config.write_bytes(data)
                check(allowed=True)
        self.assertFalse((lab.home / "github-log").exists())

    def test_host_managed_worktrees_and_account_auto_title(self):
        x, c = automatic(self)
        root = x.lab.repo
        claude_wt = root / ".claude/worktrees/feat"
        codex_wt = x.lab.home / ".codex/worktrees/wt-1/app"
        git(x.lab, "worktree", "add", "--detach", str(claude_wt))
        git(x.lab, "worktree", "add", "--detach", str(codex_wt))
        # Copied .git file in a host-managed worktree path must still be rejected.
        fake_wt = root / ".claude/worktrees/fake"
        fake_wt.mkdir(parents=True)
        (fake_wt / ".git").write_bytes((claude_wt / ".git").read_bytes())
        self.assertNotIn("pantry_workspaces", str(c.lab.event(
            "UserPromptSubmit", prompt="Fix the bug", cwd=fake_wt, process_cwd=root)))
        for client, wt in ((x, codex_wt), (c, claude_wt)):
            lab = client.lab
            prompt = lab.event("UserPromptSubmit", prompt="Fix the memory bug", cwd=wt, process_cwd=root)
            self.assertIn("pantry_workspaces once with no arguments", str(prompt))
            meta = client.metadata()
            lab.event("PreToolUse", cwd=wt, process_cwd=root, **meta)
            notice = lab.event("PostToolUse", cwd=wt, process_cwd=root, **meta,
                               tool_response={"structuredContent": client.policy()})
            self.assertIn("workspace=" + selector(), str(notice))
            lookup = client.lookup(tool_input=dict(repository=KEY, workspace=selector()))
            lab.event("PreToolUse", cwd=wt, process_cwd=root, **lookup)
            active = lab.event("PostToolUse", cwd=wt, process_cwd=root, **lookup,
                               tool_response={"structuredContent": client.response(workspace=selector())})
            self.assertIn("Check account autosave", str(active))
            check = client.envelope("projects", {})
            pre = lab.event("PreToolUse", cwd=wt, process_cwd=root, **check)
            self.assertNotEqual(pre.get("hookSpecificOutput", {}).get("permissionDecision"), "deny")
        # Turn 2 in Claude account-discovered worktree sets sessionTitle once the project is verified.
        c.lab.prompt = str(uuid.uuid4())
        turn2 = c.lab.event("UserPromptSubmit", prompt="메모리 버그 수정해 줘", cwd=claude_wt, process_cwd=root)
        self.assertEqual(turn2["hookSpecificOutput"].get("sessionTitle"), "[alpha] 메모리 오류 수정")
        # Pending discovery cannot name the thread from an unverified project.
        c.lab.prompt = str(uuid.uuid4())
        turn3 = c.lab.event("UserPromptSubmit", prompt="테스트 수정해 줘", cwd=claude_wt, process_cwd=root,
                            session_title="User renamed")
        self.assertNotIn("sessionTitle", turn3["hookSpecificOutput"])

    def test_verified_account_titles_follow_later_edits_and_explicit_protection(self):
        _, c = automatic(self)
        c.resolve()

        def submit(existing, text="Fix the memory bug"):
            c.lab.prompt = str(uuid.uuid4())
            output = c.lab.submit(text, session_title=existing)["hookSpecificOutput"]
            meta = c.metadata()
            c.pre(meta)
            c.post(meta, c.policy())
            lookup = c.lookup()
            c.pre(lookup)
            c.post(lookup, c.response())
            return output.get("sessionTitle")

        proposed = submit("Initial name")
        self.assertEqual(proposed, "[alpha] Memory Bug Fix")
        self.assertIsNone(submit(proposed, "Refactor the parser"))
        self.assertEqual(submit("Later host title", "Refactor the parser"), "[alpha] Code Refactor")
        self.assertNotIn("Later host title", str(c.lab.state()))
        c.lab.checkpoint("protect")
        self.assertIsNone(submit("Protected name"))
        self.assertEqual(c.lab.state()["title"], {"status": "protected", "explicit": True})

    def test_account_title_opt_out_survives_activation(self):
        for client in automatic(self):
            with self.subTest(agent=client.identity["agent"]):
                client.submit("Keep the existing title and fix the memory bug")
                meta = client.metadata()
                client.pre(meta)
                client.post(meta, client.policy())
                lookup = client.lookup()
                client.pre(lookup)
                client.post(lookup, client.response())
                client.lab.checkpoint("begin", title="Repair memory", goal="Fix", plan="Test")
                self.assertEqual(client.lab.state()["title"], {"status": "protected", "explicit": True})
