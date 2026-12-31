"""Drive the declared Codex hook and check the reason shown for each denial."""
import json
import unittest
import uuid

from tests.repositories import BINDING, KEY, git, prepare
from tests.denials import RETRY, Deadline, Denials, decision, reply, stalled
from .lab import Lab, PLUGIN, TOOLS

URL = "https://memory.example.invalid/oauth/mcp"


class CodexDenials(Deadline, Denials, unittest.TestCase):
    agent, device, package = "codex", "lab", PLUGIN

    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)
        self.lab.configure(URL, "unused", auto=False)
        self.lab.env.pop("Z4_MEMORY_TOKEN")

    def policy(self, **changes):
        policy = json.loads(self.lab.policy.read_text())
        policy["version"] = 2
        policy["repositories"][str(self.lab.repo)].update(changes)
        self.lab.policy.write_text(json.dumps(policy))

    def connect(self, url):
        self.lab.config.write_text(f'[mcp_servers.my-zeta4g]\nurl="{url}"\n')

    def prepare(self, mode="write", elsewhere=False):
        self.connect(URL)
        self.policy(memory_scope="personal", mode=mode)
        self.lab.event("SessionStart", source="startup", **(dict(cwd=self.lab.home) if elsewhere else {}))
        self.lab.begin()

    def state(self):
        return self.lab.state()

    def envelope(self, tool, args, **event):
        return dict(tool_use_id=str(uuid.uuid4()), tool_name=TOOLS + tool, tool_input=args) | event

    def reason(self, tool, args, **event):
        output = self.lab.event("PreToolUse", **self.envelope(tool, args, **event))
        self.assertEqual(decision(output), "deny", tool)
        return output["hookSpecificOutput"]["permissionDecisionReason"]

    def call(self, tool, args, value):
        event = self.envelope(tool, args)
        self.assertEqual(self.lab.event("PreToolUse", **event), {}, tool)
        return self.lab.event("PostToolUse", **event, tool_response=reply(value))

    def unasked(self, tool, args):
        """Whether the hook answers the host's permission question."""
        self.pending = self.envelope(tool, args)
        if self.lab.event("PreToolUse", **self.pending):
            return False
        answer = self.lab.event("PermissionRequest", **self.pending)
        return answer.get("hookSpecificOutput", {}).get("decision", {}).get("behavior") == "allow"

    def observed(self, tool, args, value):
        return self.lab.event("PostToolUse", **self.pending, tool_response=reply(value))

    def choose(self, project):
        return json.dumps(self.lab.checkpoint("project", project=project))

    def new_prompt(self):
        self.lab.turn = str(uuid.uuid4())
        self.lab.event("UserPromptSubmit", prompt="Fix the search tests")

    def away(self):
        self.lab.turn = str(uuid.uuid4())
        self.assertFalse(self.lab.event("UserPromptSubmit", prompt="Fix the search tests", cwd=self.lab.home))

    def change_connection(self):
        self.connect("https://changed.example.invalid/oauth/mcp")

    def register_another_server(self):
        self.change_connection()
        self.policy(url="https://changed.example.invalid/oauth/mcp")

    def local(self):
        self.policy(memory_scope="local", mode="read")

    def test_subagent_registration_and_policy(self):
        self.prepare()
        self.expect("Only the main conversation", "memory_projects", {}, agent_id="worker")
        other = self.lab.home / "other"
        self.lab.git_init(other)
        self.expect("not registered for memory", "memory_projects", {}, cwd=other)
        self.lab.policy.write_text('{"version": 2}')
        self.expect("private policy", "memory_projects", {})


    def test_shared_records_cannot_be_revised(self):
        self.prepare()
        self.policy(memory_scope="shared")
        self.new_prompt()
        self.call("memory_projects", {}, dict(mode="shared", projects=["alpha"], project_access=[
            dict(project="alpha", role="write", write_consent_required=False)]))
        self.call("memory_context", dict(project="alpha", shared=True), dict(memories=[]))
        self.expect("updates only personal records", "memory_update", self.update())


class AccountDenials(unittest.TestCase):
    """Reasons that only account registrations and autosave reach, on both hosts."""
    def expect(self, client, text, event):
        reply = client.lab.event("PreToolUse", **event)["hookSpecificOutput"]
        self.assertEqual(reply["permissionDecision"], "deny")
        reason = reply["permissionDecisionReason"]
        self.assertIn(text, reason)
        for private in (KEY, BINDING, "example", "fruit", str(client.lab.home)):
            self.assertNotIn(private, reason)

    def test_lookup_and_binding(self):
        for client in prepare(self):
            with self.subTest(client=client.identity["agent"]):
                client.lab.event("SessionStart", source="startup")
                client.submit()
                self.expect(client, "account lookup is incomplete", client.lookup(tool_input=dict(repository="0" * 64)))
                self.expect(client, "account lookup is incomplete", client.envelope("projects", {}))
                client.resolve("Fix another memory bug")
                for binding in ({"repository_binding": "0" * 64}, {}):
                    event = dict(client.envelope("projects", {}), tool_input=binding)
                    self.expect(client, "Include the current repository_binding", event)

    def test_advice_without_edits_opens_the_account_lookup(self):
        for client in prepare(self):
            with self.subTest(client=client.identity["agent"]):
                client.lab.event("SessionStart", source="startup")
                self.assertEqual(client.submit("코드 수정 없이 캐시 구조를 검토해줘. 저장하지 마"), {})
                notice = str(client.submit("코드 수정 없이 캐시 구조를 검토해줘"))
                self.assertIn("repository=" + KEY, notice)
                self.assertIn("Do not edit files", notice)
                self.assertNotIn("Do not edit files", str(client.submit("Fix the cache bug")))

    def test_unsent_lookup_can_be_retried(self):
        for client in prepare(self):
            with self.subTest(client=client.identity["agent"]):
                client.lab.event("SessionStart", source="startup")
                client.submit()
                with stalled(client.lab, "/registration.json"):
                    self.expect(client, RETRY, client.lookup())
                self.assertNotEqual(decision(client.lab.event("PreToolUse", **client.lookup())), "deny")

    def test_account_revision_requires_the_current_binding_and_manual_approval(self):
        for client in prepare(self):
            with self.subTest(client=client.identity["agent"]):
                client.work()
                args = dict(client.identity, project="alpha", id="mem-" + "a" * 32, request_id="revise-one",
                            title="Changed")
                self.expect(client, "Read the current record first", client.envelope("update", args))
                get = dict(project="alpha", id=args["id"])
                client.call("context", dict(project="alpha", shared=False), dict(memories=[get]))
                original = dict(get, scope="personal", status="active", type="procedure", importance=3,
                                title="Previous", content="Use one index")
                client.call("get", get, dict(memory=original, links=[]))
                self.expect(client, "Include the current repository_binding",
                            dict(client.envelope("update", args), tool_input=args))
                client.denied("update", dict(args, repository_binding="0" * 64))
                client.denied("stats", dict(project="alpha", repository_binding="1" * 64))
                client.call("stats", dict(project="alpha"), dict(project="alpha", memories=1, active=1,
                            sessions=0, active_by_type={"procedure": 1}), automatic=False)
                client.denied("link", dict(get, refs=["pr:9"], repository_binding="0" * 64))
                client.call("link", dict(get, refs=["pr:9"]), dict(id=get["id"]), automatic=False)
                reference = dict(relation="REFERENCES", direction="out", target="pr:alpha:9")
                client.call("get", get, dict(memory=original, links=[reference]), automatic=False)
                self.assertNotIn("pending_save", client.lab.state())
                new = "mem-" + "d" * 32
                client.call("update", args, dict(id=new), automatic=False)
                self.assertEqual(client.lab.state()["pending_save"]["id"], new)
                reply = dict(memory=dict(original | client.identity, id=new, title="Changed"),
                             links=[reference, dict(relation="SUPERSEDES", direction="out", target=args["id"])])
                client.call("get", dict(get, id=new), reply, automatic=False)
                self.assertEqual(client.lab.state()["memory"]["verified"], new)
                self.assertNotIn("pending_save", client.lab.state())

    def test_changed_repository(self):
        for client in prepare(self):
            with self.subTest(client=client.identity["agent"]):
                client.resolve()
                git(client.lab, "remote", "set-url", "origin", "git@github.com:other/fruit.git")
                self.expect(client, "Could not reverify the account-linked checkout", client.envelope("projects", {}))
                git(client.lab, "remote", "set-url", "origin", "git@github.com:example/fruit.git")

    def test_autosave_step(self):
        for host in (0, 1):
            # One client may own a record, so each needs its own profile.
            client = prepare(self)[host]
            with self.subTest(client=client.identity["agent"]):
                client.work()
                client.finish()
                args = client.save_args() | dict(content="Another result", start_request_id="zp-" + "0" * 32,
                                                 autosave_revision="0" * 64)
                args.pop("session_id")
                self.expect(client, "does not match the current autosave step", client.envelope("save", args))
