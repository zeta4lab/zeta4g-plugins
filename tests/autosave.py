"""Two installed, isolated clients with separate OAuth registrations. No network."""
from tests import briefing
import json
import re
import shlex
import uuid

from tests import copy_tree
from tests.work import report_command
from tests.claude.lab import Lab as Claude, CONSENT, OAUTH, URL, write_json
from tests.codex.lab import Lab as Codex, PLUGIN, TOOLS

REPORT = dict(request="Verify recovery", title="Retry checks", report="Reviewed retries", result="done",
              verification="passed", checks="Concurrent delivery checked")
FINISH = dict(met=True, reviewed=True, verification="passed", memory="unchanged", why="Local report only",
              progress="Reviewed", tests="Concurrent deliveries passed", issues="None", next="None",
              handoff="Change checked")
ACCESS = dict(mode="personal", personal_references=True, projects=["alpha"],
              project_access=[dict(project="alpha", role="write", write_consent_required=False)])
CONTEXT = dict(project="alpha", shared=False)


def native_step(helper, author, number, payload, barrier=None):
    """Respond only to the next instruction delivered to the local model fixture."""
    workspace = b"pantry_workspaces once with no arguments" in payload
    if workspace:
        if number == 0:
            return "pantry_workspaces", {}
        number -= 1
    if b"Check this checkout once with python3" in payload:
        if number == 0:
            return "checkpoint", shlex.join(["python3", "-I", "-B", str(helper.with_name("github.py"))])
        number -= 1
    repository = re.search(rb"pantry_repository once with repository=([a-f0-9]{64})(?: workspace=([a-f0-9]{64}))?", payload)
    if repository:
        if number == 0:
            args = dict(repository=repository[1].decode())
            if workspace:
                args["workspace"] = repository[2].decode()
            return "pantry_repository", args
        if b"pantry_connect once with repository=" in payload:
            if number == 1:
                return "pantry_connect", dict(repository=repository[1].decode(), workspace=repository[2].decode())
            number -= 1
        if workspace:
            target = re.search(rb"current account project ([a-z0-9_-]+) and device ([a-z]+-[a-f0-9]{32})", payload)
            if not target:
                return None
            author = dict(author, project=target[1].decode(), device=target[2].decode())
        proof = re.search(rb"Include repository_binding=([a-f0-9]{64})", payload)
        if not proof:
            return None
        step = memory_step(helper, author, number - 1, payload, barrier)
        if step and step[0] != "checkpoint":
            return step[0], dict(step[1], repository_binding=proof[1].decode())
        return step
    return memory_step(helper, author, number, payload, barrier)


def memory_step(helper, author, number, payload, barrier):
    if number in (0, 4):
        checkpoint = (dict(stage="begin", title="Verify recovery", goal="Restore work", plan="Run tests")
                      if number == 0 else dict(stage="finish", **FINISH))
        return "checkpoint", shlex.join(["python3", "-I", "-B", str(helper), json.dumps(checkpoint)])
    if number == 1:
        return "memory_brief", {}
    if number == 2:
        return "memory_brief", dict(CONTEXT, project=author["project"])
    if number == 3:
        if barrier:
            barrier.wait(timeout=15)
        turn = re.search(rb"Local work report for (zt-[a-f0-9]{32})", payload)
        if not turn:
            raise AssertionError("Missing validated turn key")
        return "checkpoint", report_command(helper, turn[1].decode(), REPORT)


def share_checkout(x, c):
    c.home, c.repo = x.home, x.repo
    c.config = c.home / ".claude"
    c.entry = c.config / "skills/pantry/SKILL.md"
    c.policy = x.policy.with_name("claude-policy.json")
    c.data = c.config / "plugins/data/zeta4g-pantry-zeta4g"
    c.env.update(HOME=str(c.home), TMPDIR=str(c.home))


def setup_pair(case, *, url=URL):
    x = Codex()
    case.addCleanup(x.close)
    x.configure(url, "unused", auto=False)
    x.env.pop("Z4_MEMORY_TOKEN")
    x.config.write_text(f'[mcp_servers.my-zeta4g]\nurl = "{url}"\n'
                        '[plugins."zeta4g-pantry@zeta4g"]\nenabled = true\n')
    version = json.loads((PLUGIN / "plugin.json").read_text())["version"]
    x.plugin = x.config.parent / "plugins/cache/zeta4g/zeta4g-pantry" / version
    copy_tree(PLUGIN, x.plugin)
    x.env.update(PLUGIN_ROOT=str(x.plugin), TMPDIR=str(x.home))
    cfg = json.loads(x.policy.read_bytes())
    cfg.update(version=2)
    cfg["repositories"][str(x.repo)].update(memory_scope="personal")
    write_json(x.policy, cfg)
    c = Claude(install=False)
    case.addCleanup(c.close)
    share_checkout(x, c)
    c.install()
    c.oauth(url, oauth=OAUTH, headers=CONSENT)
    c.setup("personal", "--mode", "write", "--auto-title")
    for lab in (x, c):
        lab.manage("setup-global", "--apply")
    return Client(case, x, "codex", "lab"), Client(case, c, "claude", "workstation")


class Client:
    def __init__(self, case, lab, agent, device):
        self.case, self.lab = case, lab
        self.identity = dict(agent=agent, device=device, project="alpha")
        self.x = isinstance(lab, Codex)
        self.store = lab.policy.parent / "autosave"

    def configure(self, *args, ok=True):
        return self.lab.manage("autosave", *args, **({"success": ok} if self.x else {"ok": ok}))

    def status(self):
        return json.loads(self.lab.manage("doctor", "--json"))["personal_autosave"]

    def submit(self, prompt="Fix the memory bug"):
        self.lab.turn = self.lab.prompt = str(uuid.uuid4())
        return self.lab.event("UserPromptSubmit", prompt=prompt)

    def begin(self, enabled=True):
        self.lab.event("SessionStart", source="startup")
        message = self.submit()
        self.case.assertIn("handoff", str(message))
        self.lab.checkpoint("begin", title="Repair memory", goal="Check recall", plan="Run tests")
        return message

    def envelope(self, op, args):
        return dict(tool_name=TOOLS + "memory_" + op, tool_input=args,
                    tool_use_id=str(uuid.uuid4()), mcp_server=dict(name="my-zeta4g", source="user"))

    def pre(self, ev, *, automatic=True):
        reply = self.lab.event("PreToolUse", **ev)
        if self.x:
            self.case.assertEqual(reply, {})
            rule = self.lab.event("PermissionRequest", **ev)
            if automatic:
                self.case.assertEqual(rule["hookSpecificOutput"]["decision"], {"behavior": "allow"})
                self.case.assertEqual(self.lab.event("PermissionRequest", **ev), {})
            else:
                self.case.assertEqual(rule, {})
        elif automatic:
            self.case.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "allow")
        else:
            self.case.assertEqual(reply, {})

    def denied(self, op, args):
        reply = self.lab.event("PreToolUse", **self.envelope(op, args))
        self.case.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny", reply)

    def post(self, ev, obj):
        reply = self.lab.event("PostToolUse", **ev, tool_response={"structuredContent": obj})
        self.last_notice = reply.get("systemMessage", "")
        return reply.get("hookSpecificOutput", {}).get("additionalContext", reply.get("systemMessage", ""))

    def call(self, op, args, obj, *, automatic=False):
        event = self.envelope(op, args)
        self.pre(event, automatic=automatic)
        return self.post(event, obj)

    def access(self):
        grant = approval(self, state="unset", revision=None, eligible=False)
        self.call("brief", {}, grant)
        self.call("brief", CONTEXT, briefing())


def approval(client, *, state="enabled", revision="e"*64, eligible=True, agent=None):
    return dict(ACCESS, personal_autosave=dict(version=1, state=state, revision=revision,
                                               agent=agent or client.identity["agent"]),
                project_access=[dict(ACCESS["project_access"][0], autosave=eligible)])


def approved(client):
    client.begin()
    client.access()
    client.case.assertIn("turn", client.lab.state()["work"])
