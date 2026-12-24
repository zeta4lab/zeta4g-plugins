"""Two installed, isolated clients with separate OAuth registrations. No network."""
import json
import re
import shlex
import shutil
import uuid

from tests.claude.lab import Lab as Claude, CONSENT, OAUTH, URL, write_json
from tests.codex.lab import Lab as Codex, PLUGIN, TOOLS

RECORD = dict(type="decision", title="Check retries", content="Reuse the verified result across requests.")
FINISH = dict(met=True, reviewed=True, verification="passed", memory="auto", progress="Reviewed",
              tests="Concurrent deliveries passed", issues="None", next="None", handoff="Change checked")
ACCESS = dict(mode="personal", projects=["alpha"],
              project_access=[dict(project="alpha", role="write", write_consent_required=False)])
CONTEXT = dict(project="alpha", shared=False)
SESSION = "ses-" + "a" * 32
MID = "mem-" + "b" * 32
LINK = dict(direction="out", relation="IN_SESSION", target=SESSION)


def native_step(helper, author, number, payload, barrier=None):
    """Respond only to the next instruction delivered to the local model fixture."""
    if b"Personal autosave approved" not in payload:
        return None
    if barrier and number in (3, 4):
        # Compete at finish, then ensure both reviewed the reservation before dispatch.
        barrier.wait(timeout=15)
    if number in (0, 3):
        checkpoint = (dict(stage="begin", title="Verify recovery", goal="Restore work", plan="Run tests")
                      if number == 0 else dict(stage="finish", record=RECORD, **FINISH))
        return "checkpoint", shlex.join(["python3", "-I", "-B", str(helper), json.dumps(checkpoint)])
    if number == 1:
        return "memory_projects", {}
    if number == 2:
        return "memory_context", CONTEXT
    if number == 4 and b"memory_session_start once" in payload:
        start = re.search(rb"request_id=(zp-[a-f0-9]{32})", payload)
        if start:
            return "memory_session_start", dict(author, request_id=start[1].decode())
    if number == 5 and b"memory_save once" in payload:
        save = re.search(rb"session_id=(ses-[a-f0-9]{32}) request_id=(pa-[a-f0-9]{32})", payload)
        if save:
            return "memory_save", dict(author, **RECORD, scope="personal", session_id=save[1].decode(),
                                       request_id=save[2].decode())
    if number == 6:
        readback = re.search(rb"Now call memory_get for project=alpha id=(mem-[a-f0-9]{32})", payload)
        if readback:
            return "memory_get", dict(project="alpha", id=readback[1].decode())


def share_checkout(x, c):
    c.home, c.repo = x.home, x.repo
    c.config = c.home / ".claude"
    c.entry = c.config / "skills/pantry/SKILL.md"
    c.policy = x.policy.with_name("claude-policy.json")
    c.data = c.config / "plugins/data/zeta4g-pantry-zeta4g"
    c.env.update(HOME=str(c.home), TMPDIR=str(c.home))


def setup_pair(case):
    x = Codex()
    case.addCleanup(x.close)
    x.configure(URL, "unused", auto=False)
    x.env.pop("Z4_MEMORY_TOKEN")
    x.config.write_text(f'[mcp_servers.my-zeta4g]\nurl = "{URL}"\n'
                        '[plugins."zeta4g-pantry@zeta4g"]\nenabled = true\n')
    version = json.loads((PLUGIN / "plugin.json").read_text())["version"]
    x.plugin = x.config.parent / "plugins/cache/zeta4g/zeta4g-pantry" / version
    shutil.copytree(PLUGIN, x.plugin)
    x.env.update(PLUGIN_ROOT=str(x.plugin), TMPDIR=str(x.home))
    cfg = json.loads(x.policy.read_bytes())
    cfg.update(version=2)
    cfg["repositories"][str(x.repo)].update(memory_scope="personal")
    write_json(x.policy, cfg)
    c = Claude(install=False)
    case.addCleanup(c.close)
    share_checkout(x, c)
    c.install()
    c.oauth(oauth=OAUTH, headers=CONSENT)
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
        self.case.assertEqual("Personal autosave approved" in str(message), enabled, message)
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
        return reply.get("hookSpecificOutput", {}).get("additionalContext", reply.get("systemMessage", ""))

    def call(self, op, args, obj, *, automatic=True):
        event = self.envelope(op, args)
        self.pre(event, automatic=automatic)
        return self.post(event, obj)

    def access(self, *, automatic=True, grant=ACCESS):
        self.case.assertFalse(self.call("projects", {}, grant, automatic=automatic))
        self.case.assertFalse(self.call("context", CONTEXT, dict(memories=[]), automatic=automatic))

    def finish(self, record=RECORD):
        msg = self.lab.checkpoint("finish", record=record, **FINISH)
        return msg["hookSpecificOutput"]["additionalContext"] if self.x else msg

    def start_args(self):
        return dict(self.identity, request_id=self.lab.state()["memory"]["request"])

    def save_args(self, record=RECORD):
        return dict(self.identity, **record, session_id=SESSION, scope="personal",
                    request_id=self.lab.state()["automatic_save"]["request"])

    def start(self):
        args = self.start_args()
        reply = self.call("session_start", args, dict(session_id=SESSION))
        self.case.assertIn("memory_save once", reply)
        self.case.assertIn(self.save_args()["request_id"], reply)

    def save(self, record=RECORD):
        args = self.save_args(record)
        self.case.assertIn("memory_get", self.call("save", args, dict(id=MID)))
        return args

    def verify(self, record=RECORD):
        item = dict(self.identity, **record, id=MID, scope="personal", status="active")
        reply = self.call("get", dict(project="alpha", id=MID), dict(memory=item, links=[LINK]))
        self.case.assertIn("autosave verified", reply)
        self.case.assertEqual(self.lab.state()["outcome"], "complete")
        self.case.assertNotIn("automatic_save", self.lab.state())
        self.case.assertNotIn("pending_save", self.lab.state())
        self.case.assertEqual(self.lab.event("Stop", stop_hook_active=False), {})
