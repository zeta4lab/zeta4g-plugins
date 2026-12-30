"""Two installed, isolated clients with separate OAuth registrations. No network."""
import json
import re
import shlex
import shutil
import uuid

from tests import copy_tree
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
    workspace = b"pantry_workspaces once with no arguments" in payload
    if workspace:
        if number == 0:
            return "pantry_workspaces", {}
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
    discovery = b"Check account autosave" in payload
    if b"Personal autosave approved" not in payload and not (discovery and number <= 1):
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
        return "memory_context", dict(CONTEXT, project=author["project"])
    if number == 4 and discovery:
        save = re.search(rb"start_request_id=(zp-[a-f0-9]{32}) autosave_revision=([a-f0-9]{64}) "
                         rb"request_id=(pa-[a-f0-9]{32})", payload)
        if save:
            return "memory_save", dict(author, **RECORD, scope="personal", start_request_id=save[1].decode(),
                                       autosave_revision=save[2].decode(), request_id=save[3].decode())
    if number == 4 and b"memory_session_start once" in payload:
        start = re.search(rb"request_id=(zp-[a-f0-9]{32})", payload)
        if start:
            return "memory_session_start", dict(author, request_id=start[1].decode())
    if number == 5 and b"memory_save once" in payload:
        save = re.search(rb"session_id=(ses-[a-f0-9]{32}) request_id=(pa-[a-f0-9]{32})", payload)
        if save:
            return "memory_save", dict(author, **RECORD, scope="personal", session_id=save[1].decode(),
                                       request_id=save[2].decode())
    if number == (5 if b"Account mode." in payload else 6):
        readback = re.search(rb"Now call memory_get for project=([a-z0-9_-]+) id=(mem-[a-f0-9]{32})", payload)
        if readback and readback[1].decode() == author["project"]:
            return "memory_get", dict(project=author["project"], id=readback[2].decode())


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
        self.case.assertNotIn("Personal autosave approved", str(message))
        if enabled:
            self.case.assertIn("Check account autosave", str(message))
            self.case.assertIn("save_grant", self.lab.state())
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

    def call(self, op, args, obj, *, automatic=True):
        event = self.envelope(op, args)
        self.pre(event, automatic=automatic)
        return self.post(event, obj)

    def access(self, *, automatic=True, grant=ACCESS):
        message = self.call("projects", {}, grant, automatic=automatic)
        row = grant["project_access"][0]
        if automatic and row["role"] == "write" and not row["write_consent_required"]:
            self.case.assertIn("Personal autosave approved", message)
        else:
            self.case.assertFalse(message)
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
        return reply


def approval(client, *, state="enabled", revision="e"*64, eligible=True, agent=None):
    return dict(ACCESS, personal_autosave=dict(version=1, state=state, revision=revision,
                                               agent=agent or client.identity["agent"]),
                project_access=[dict(ACCESS["project_access"][0], autosave=eligible)])


def approved(client, *, prompt="Fix the memory bug", references=True):
    client.lab.event("SessionStart", source="startup")
    msg = str(client.submit(prompt))
    client.case.assertIn("Check account autosave", msg)
    client.case.assertNotIn("Personal autosave approved", msg)
    client.lab.checkpoint("begin", title="Repair memory", goal="Verify access", plan="Run tests")
    grant = approval(client)
    if references is not None:
        grant["personal_references"] = references
    client.case.assertIn("Personal autosave approved", client.call("projects", {}, grant))
    client.call("context", CONTEXT, dict(memories=[]))


def account_save(client, record=RECORD):
    d = client.lab.state()
    m = d["memory"]
    binding = (dict(session_id=m["id"]) if m.get("id")
               else dict(start_request_id=m["request"]))
    return dict(client.identity, **record, **binding, scope="personal",
                autosave_revision="e"*64, request_id=d["automatic_save"]["request"])


def result(agent="codex", device="lab", record=RECORD, duplicate=False, sid=SESSION, mid=MID):
    import hashlib
    fields = [agent, device, sid, record["type"], record["title"], record["content"]]
    proof = hashlib.sha256(json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return dict(duplicate=duplicate, agent=agent, device=device, session_id=sid, id=mid, record_hash=proof)


def reference_links(refs):
    return [dict(relation="REFERENCES", direction="out", target=item.replace(":", ":alpha:", 1))
            for item in refs]


def readback(proof, record=RECORD):
    item = dict(record, scope="personal", project="alpha", agent=proof["agent"], device=proof["device"],
                id=proof["id"], status="active")
    return dict(memory=item, links=[dict(LINK, target=proof["session_id"])])


def save_and_check(client, authorship, record=RECORD, original=RECORD):
    args = account_save(client, record)
    reply = client.call("save", args, authorship)
    client.case.assertIn("memory_get", reply)
    client.case.assertNotIn(record["content"], str(client.lab.state()))
    reply = client.call("get", dict(project="alpha", id=authorship["id"]), readback(authorship, original))
    client.case.assertIn("Existing record verified" if authorship["duplicate"] else "autosave verified", reply)
    client.case.assertEqual(client.lab.state()["outcome"], "complete")
    client.case.assertNotIn("pending_save", client.lab.state())
    client.case.assertNotIn("automatic_save", client.lab.state())
    client.case.assertEqual(client.lab.event("Stop", stop_hook_active=False), {})
