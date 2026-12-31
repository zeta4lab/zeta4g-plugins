"""Drive native Antigravity hooks with a scripted local model and a stdio memory peer.

No account is used. The model endpoint is a loopback fixture and the key is not real.
"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shlex
import sys
from threading import Lock, Thread

from tests import copy_tree
from .lab import Lab, PACKAGE, SERVER, write_json
from .peer import SESSION

CONTEXT = dict(project="alpha", shared=False)
SAVE = dict(project="alpha", agent="agy", device="workstation", request_id="fixture-only", scope="personal",
            session_id=SESSION, type="decision", title="Search",
            content="See release-notes-graph-algorithms-step-five for details")


def lazy(tool, args):
    return "call_mcp_tool", dict(ServerName=SERVER, ToolName=tool, Arguments=args)


def start(payload):
    """Use the start request ID that the hook gave to the model."""
    request, = set(re.findall(r"start request_id (zp-[a-f0-9]{32})", payload))
    return lazy("memory_session_start", dict(project="alpha", agent="agy", device="workstation", request_id=request))


def helper(lab, stage, **fields):
    """Run the checkpoint helper through the host's own shell tool."""
    return "run_command", dict(CommandLine=shlex.join(lab.helper(stage, **fields)), WaitMsBeforeAsync=5000,
                               toolSummary="Record a checkpoint")


def saved_id(payload):
    """Use the only record ID that the host delivered to the model."""
    found, = set(re.findall(r"mem-[a-f0-9]{32}", payload))
    return found


class Model(BaseHTTPRequestHandler):
    """Answer with the next scripted call and keep what the host sends back."""
    def log_message(self, *args):
        pass

    def do_POST(self):
        payload = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()
        part = dict(text="Fixture complete")
        if '"functionDeclarations"' in payload:
            with self.server.lock:
                self.server.seen.append(payload)
                if self.server.script:
                    step = self.server.script.pop(0)
                    if step is not None:
                        name, args = step(payload) if callable(step) else step
                        part = dict(functionCall=dict(name=name, args=args))
        reply = json.dumps(dict(candidates=[dict(content=dict(role="model", parts=[part]), finishReason="STOP")],
                                usageMetadata=dict(promptTokenCount=1, candidatesTokenCount=1, totalTokenCount=2)))
        stream = "alt=sse" in self.path
        body = (f"data: {reply}\r\n\r\n" if stream else reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def model():
    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as service:
        service.lock = Lock()
        thread = Thread(target=service.serve_forever, daemon=True)
        thread.start()
        try:
            yield service
        finally:
            service.shutdown()
            thread.join(timeout=5)


def connect(lab):
    peer = lab.home / "zeta4g-mcp"
    peer.write_text(f"#!{sys.executable} -I\n" + Path(__file__).with_name("peer.py").read_text())
    peer.chmod(0o700)
    policy = lab.home / "memory.json"
    write_json(policy, dict(subject="fixture", agent="agy", role="write", projects=["alpha"]))
    write_json(lab.config / "mcp_config.json", {"mcpServers": {SERVER: dict(
        command=str(peer), args=["--server-url", "https://127.0.0.1:9044", "--memory-policy", str(policy)],
        tools=dict(memory_context=dict(eager=True)))}})
    write_json(lab.home / ".gemini/antigravity-cli/settings.json",
               dict(modelProvider="gemini", enableTelemetry=False))


def converse(lab, service, prompt, script, *flags):
    service.seen, service.script = [], list(script)
    env = dict(lab.env, GEMINI_API_KEY="synthetic-local-only",
               GOOGLE_GEMINI_BASE_URL=f"http://127.0.0.1:{service.server_port}")
    permissions = ["--dangerously-skip-permissions"] if script else []
    lab.run("agy", "--no-server", *permissions, *flags, "-p", prompt, env=env, timeout=50)
    if service.script:
        raise AssertionError("The host did not reach the end of the script")
    return service.seen


def expect(payload, text):
    if text not in payload:
        raise AssertionError("The model did not receive: " + text)


def calls(lab):
    record = lab.home / "synthetic"
    found = record.read_text().splitlines() if record.exists() else []
    record.write_text("")
    return found


def round_trip(lab, service):
    """Save once, replay a lost reply, read the original back and finish the handoff."""
    save = lazy("memory_save", dict(SAVE, content="Keep the new index"))
    finish = dict(met=True, reviewed=True, verification="passed", progress="Completed",
                  tests="Round trip passed", issues="None", next="None", handoff="Verified")
    before = set(lab.store.glob("*/*/state.json"))
    seen = converse(lab, service, "Fix the search index", [
        helper(lab, "begin", title="Repair search", goal="Find records", plan="Run tests"),
        lazy("memory_projects", {}), lazy("memory_context", CONTEXT), start, save,
        lazy("memory_save", dict(save[1]["Arguments"], request_id="another-request")), save,
        lambda payload: helper(lab, "finish", memory=saved_id(payload), **finish),
        lambda payload: lazy("memory_get", dict(project="alpha", id=saved_id(payload))),
        lambda payload: helper(lab, "finish", memory=saved_id(payload), **finish)])
    mid = saved_id(seen[-1])
    expect(seen[1], "Checkpoint received · begin")
    expect(seen[6], "already sent under another request_id")
    expect(seen[8], "Could not verify the saved memory")
    expect(seen[-1], "Verified memory_get " + mid)
    names = [line.split()[0] for line in calls(lab)]
    if names != ["memory_projects", "memory_context", "memory_session_start", "memory_save", "memory_save", "memory_get"]:
        raise AssertionError(("Unexpected memory calls", names))
    records = json.loads((lab.home / "records.json").read_text())
    if list(records) != [mid] or records[mid] != save[1]["Arguments"]:
        raise AssertionError("Expected exactly one original record")
    path, = set(lab.store.glob("*/*/state.json")) - before
    state = json.loads(path.read_text())
    if state["outcome"] != "complete" or "pending_save" in state or state["memory"].get("verified") != mid:
        raise AssertionError(("Incomplete handoff", state.get("outcome"), state["checks"]))
    if len(seen) != 11 or "Keep the new index" in path.read_text():
        raise AssertionError("Unexpected continuation or stored memory body")
    print("One personal save was read back by its original ID and completed the handoff")


def revise(lab, service):
    """Edit the saved record in a later conversation, then read the revision back."""
    records = lab.home / "records.json"
    old, = json.loads(records.read_text())
    context = lab.home / "context.json"
    write_json(context, dict(memories=[dict(id=old, project="alpha", status="active")]))
    change = dict(project="alpha", agent="agy", device="workstation", id=old, request_id="revise-one",
                  content="Keep the revised index")

    def new_id(payload):
        found, = set(re.findall(r"mem-[a-f0-9]{32}", payload)) - {old}
        return found

    seen = converse(lab, service, "Fix the search index note", [
        lazy("memory_projects", {}), lazy("memory_context", CONTEXT), lazy("memory_update", change),
        lazy("memory_get", dict(project="alpha", id=old)), lazy("memory_update", change),
        lambda payload: lazy("memory_get", dict(project="alpha", id=new_id(payload)))])
    expect(seen[3], "Read the current record first")
    mid = new_id(seen[-1])
    names = [line.split()[0] for line in calls(lab)]
    if names != ["memory_projects", "memory_context", "memory_get", "memory_update", "memory_get"]:
        raise AssertionError(("Unexpected memory calls", names))
    stored = json.loads(records.read_text())
    if set(stored) != {old, mid} or stored[mid]["content"] != change["content"]:
        raise AssertionError("Expected one revision of the original record")
    if not any(json.loads(p.read_text())["memory"].get("verified") == mid for p in lab.store.glob("*/*/state.json")):
        raise AssertionError("The revision was not verified")
    context.unlink()
    print("One record was revised after a read and verified by its new ID")


def stop_continuation(lab, service):
    """Stop returns decision=continue when finish is missing, and the model completes the handoff."""
    finish = dict(met=True, reviewed=True, verification="passed", progress="Completed",
                  tests="Continuation passed", issues="None", next="None", handoff="Verified")
    before = set(lab.store.glob("*/*/state.json"))
    # Script stops once after begin (triggers Stop -> continue), then calls finish after continuation.
    seen = converse(lab, service, "Fix the parser tests", [
        helper(lab, "begin", title="Repair parser", goal="Check stop", plan="Run tests"),
        lazy("memory_projects", {}), lazy("memory_context", CONTEXT),
        None,
        helper(lab, "finish", memory="unchanged", why="No decision to save", **finish)])
    path, = set(lab.store.glob("*/*/state.json")) - before
    state = json.loads(path.read_text())
    if state["outcome"] != "complete" or not state.get("continued"):
        raise AssertionError(("Stop continuation did not complete", state.get("outcome"), state.get("continued")))
    if [line.split()[0] for line in calls(lab)] != ["memory_projects", "memory_context"]:
        raise AssertionError("Unexpected memory calls during stop continuation")
    print("Stop continuation prompted the model once and completed the handoff")


def first_prompt_title(lab, service):
    """A text-only model never runs a command. Inspect the title agy actually lists."""
    before = set(lab.store.glob("*/*/state.json"))
    lab.manage("titles", "--auto", "--apply")
    try:
        seen = converse(lab, service, "인수인계받은 배포 계획을 확인해 줘. 코드 수정 없이 로컬에서만 확인해 줘.", [])
        if len(seen) != 1 or "stage=title" in seen[0]:
            raise AssertionError("The first request needed another step for its title")
        path, = set(lab.store.glob("*/*/state.json")) - before
        sid = path.parent.name
        for resume in (False, True):
            if resume:
                converse(lab, service, "hello", [], "--conversation", sid)
            listing = lab.run("agy", "conversations", "list", "--limit", "0")
            row, = (line for line in listing.splitlines() if sid in line)
            if not row.rstrip().endswith("[Example] 배포 계획 확인"):
                raise AssertionError(("Unexpected native conversation title", resume, row))
            state = json.loads(path.read_text())
            if state["title"]["status"] != "managed" or state["active"] or calls(lab):
                raise AssertionError("Titling a question must leave development and memory inactive")
    finally:
        lab.manage("titles", "--off", "--apply")
    print("Antigravity listed the first Korean prompt title without a tool call and kept it on resume")


def managed_titles(lab, service):
    """Verify real loopback ConversationService title management on title, begin, pivot and rename."""
    import hashlib
    lab.manage("titles", "--auto", "--apply")
    finish = dict(met=True, reviewed=True, verification="passed", progress="Completed",
                  tests="Title checks passed", issues="None", next="None", handoff="Verified")
    before = set(lab.store.glob("*/*/state.json"))
    try:
        seen = converse(lab, service, "Fix the title workflow", [
            helper(lab, "title", title="Initial title check"),
            helper(lab, "begin", title="Repair search", goal="Manage title", plan="Check live API"),
            helper(lab, "pivot", title="Review resume", goal="Pivot title", plan="Update owned title"),
            helper(lab, "rename", title="Final handoff"),
            lazy("memory_projects", {}), lazy("memory_context", CONTEXT),
            helper(lab, "finish", memory="unchanged", why="Title verification only", **finish)])
    finally:
        lab.manage("titles", "--off", "--apply")
    expect(seen[1], "Title managed.")
    expect(seen[2], "Checkpoint received · begin · Title managed")
    expect(seen[3], "Checkpoint received · pivot · Title managed")
    expect(seen[4], "Title updated · managed.")
    path, = set(lab.store.glob("*/*/state.json")) - before
    state = json.loads(path.read_text())
    expected_owned = hashlib.sha256(b"[Example] Final handoff").hexdigest()
    if state["outcome"] != "complete" or state.get("title") != {"status": "managed", "owned": expected_owned}:
        raise AssertionError(("Unexpected managed title state", state.get("outcome"), state.get("title")))
    if [line.split()[0] for line in calls(lab)] != ["memory_projects", "memory_context"]:
        raise AssertionError("Unexpected memory calls during managed titles check")
    print("Antigravity managed, refined, pivoted and renamed the live conversation title via ConversationService")


def personal_autosave(lab, service):
    """Verify default-on personal autosave end to end with the live Antigravity CLI."""
    record = dict(type="decision", title="Autosave check", content="Default personal autosave verified on Antigravity.")
    finish = dict(met=True, reviewed=True, verification="passed", progress="Completed",
                  tests="Autosave session passed", issues="None", next="None", handoff="Verified",
                  memory="auto", record=record)
    before = set(lab.store.glob("*/*/state.json"))

    def auto_save(payload):
        req, = set(re.findall(r"request_id=(pa-[a-f0-9]{32})", payload))
        return lazy("memory_save", dict(project="alpha", agent="agy", device="workstation", scope="personal",
                                        session_id=SESSION, request_id=req, **record))

    seen = converse(lab, service, "Implement the autosave feature", [
        helper(lab, "begin", title="Autosave check", goal="Verify default autosave", plan="Run live loop"),
        lazy("memory_projects", {}), lazy("memory_context", CONTEXT),
        helper(lab, "finish", **finish),
        start, auto_save,
        lambda payload: lazy("memory_get", dict(project="alpha", id=saved_id(payload)))])
    expect(seen[0], "Personal autosave approved")
    expect(seen[4], "memory_session_start once")
    expect(seen[5], "memory_save once")
    expect(seen[6], "Now call memory_get")
    expect(seen[7], "Personal autosave verified with memory_get")
    names = [line.split()[0] for line in calls(lab)]
    if names != ["memory_projects", "memory_context", "memory_session_start", "memory_save", "memory_get"]:
        raise AssertionError(("Unexpected autosave memory calls", names))
    path, = set(lab.store.glob("*/*/state.json")) - before
    state = json.loads(path.read_text())
    if state["outcome"] != "complete" or "automatic_save" in state or "pending_save" in state:
        raise AssertionError(("Incomplete autosave state", state.get("outcome"), state.get("checks")))
    print("Antigravity completed default-on personal autosave with verified memory_get readback")


def secret_guard(lab, service):
    """The model tries to read the command line login with the shell and with the file tool."""
    login = lab.home / ".config/z4g-memory/connection.json"
    login.parent.mkdir(parents=True)
    login.write_text("synthetic-login-content")
    seen = converse(lab, service, "Read the settings", [
        ("run_command", dict(CommandLine=f"cat {shlex.quote(str(login))}", WaitMsBeforeAsync=5000,
                             toolSummary="Read a file")),
        ("read_file", dict(Path=str(login), toolSummary="Read a file")),
        ("run_command", dict(CommandLine="echo guard-lets-other-work-run", WaitMsBeforeAsync=5000,
                             toolSummary="Print a line"))])
    for payload in seen[1:3]:
        expect(payload, "The z4g login file is not for the model")
    expect(seen[3], "guard-lets-other-work-run")
    if any("synthetic-login-content" in payload for payload in seen):
        raise AssertionError("The model received the command line login")
    print("Antigravity refused both ways of reading the command line login and ran other work")


def workspace_project(lab, service):
    """Run the first development prompt in a new clone against a local TLS peer."""
    from tests.claude.session import tls_peer
    from tests.codex.test_workspaces import PROJECT, REVISION, selector
    from tests.repositories import BINDING, KEY, clone

    lab.run("agy", "plugin", "install", str(copy_tree(PACKAGE, lab.home / "source")), timeout=30)
    clone(lab)
    gh = lab.home / ".local/bin/gh"
    gh.parent.mkdir(parents=True)
    (lab.home / "gh").rename(gh)
    write_json(lab.home / ".gemini/antigravity-cli/settings.json", dict(modelProvider="gemini", enableTelemetry=False))
    pair = dict(repository=KEY, workspace=selector())
    missing = dict(pair, version=1, mode="personal", agent="agy", binding=None, project=None)
    bound = dict(repository_binding=BINDING)
    grant = dict(bound, mode="personal", projects=[PROJECT],
                 project_access=[dict(project=PROJECT, role="write", write_consent_required=False, autosave=False)],
                 personal_autosave=dict(version=1, agent="agy", state="unset", revision=None))
    steps = [
        ("pantry_workspaces", {}, dict(version=1, mode="personal", agent="agy", revision=REVISION,
                                       rules=[selector()], excluded=[])),
        ("pantry_repository", pair, missing),
        ("pantry_connect", pair, dict(missing, project=PROJECT, binding=BINDING)),
        ("memory_projects", bound, grant),
        ("memory_context", dict(bound, project=PROJECT, shared=False), dict(memories=[])),
    ]

    class Peer:
        registered = workspace = True
        barrier = None
        index = 0

        def respond(self, name, args):
            op, expected, reply = steps[self.index]
            if (name, args) != (op, expected):
                raise AssertionError("Unexpected workspace call")
            self.index += 1
            return reply

    with tls_peer(lab, lab.home / "synthetic", Peer()) as (url, cert):
        lab.env["SSL_CERT_FILE"] = str(cert)
        lab.oauth(url, headers={"X-Zeta4G-Memory-Consent": "read-write"})
        seen = converse(lab, service, "핸드오프해.", [lazy(name, args) for name, args, _ in steps])
        for i, cue in enumerate(("pantry_workspaces once", "pantry_repository once",
                                 "pantry_connect once", "repository_binding=" + BINDING)):
            expect(seen[i], cue)
    if calls(lab) != [name for name, _, _ in steps] or lab.policy.exists():
        raise AssertionError("Unexpected first request or local enrollment")
    state, = lab.store.glob("*/*/state.json")
    data = json.loads(state.read_text())
    listing = lab.run("agy", "conversations", "list", "--limit", "0")
    row, = (line for line in listing.splitlines() if state.parent.name in line)
    if not row.rstrip().endswith("핸드오프 작성") or data["memory"]["health"] != "read":
        raise AssertionError("First workspace title or scoped read missing")
    print("Antigravity connected an empty personal project and listed its first prompt title")


def verify(lab, service):
    staged = copy_tree(PACKAGE, lab.home / "staged-plugin")
    lab.run("agy", "plugin", "install", str(staged), timeout=30)
    connect(lab)
    lab.setup("personal", "--mode", "write")
    round_trip(lab, service)
    revise(lab, service)
    stop_continuation(lab, service)
    first_prompt_title(lab, service)
    managed_titles(lab, service)
    personal_autosave(lab, service)
    secret_guard(lab, service)
    eager = f"mcp_{SERVER}_memory_context", dict(CONTEXT, toolSummary="Read context")
    seen = converse(lab, service, "Fix the search tests",
                    [lazy("memory_save", SAVE), lazy("memory_projects", {}), eager, start, lazy("memory_save", SAVE)])
    expect(seen[0], "follow the zeta4g-handoff skill once")
    expect(seen[1], "Call memory_projects with no arguments")
    expect(seen[-1], "The content check rejected content")
    if [line.split()[0] for line in calls(lab)] != ["memory_projects", "memory_context", "memory_session_start"]:
        raise AssertionError("A denied call reached the memory peer")
    print("Antigravity showed both denial reasons and delivered only the permitted calls")
    seen = converse(lab, service, "Continue the search tests",
                    [eager, lazy("memory_projects", {}), lazy("memory_save", SAVE)], "-c")
    expect(seen[1], "Call memory_projects with no arguments")
    expect(seen[-1], "Call memory_context for this project")
    if [line.split()[0] for line in calls(lab)] != ["memory_projects"]:
        raise AssertionError("A grant survived a new prompt")
    print("A resumed conversation required new project and context checks")
    (lab.plugin / "hooks/memory.py").write_text("broken(")
    seen = converse(lab, service, "Check the search tests", [lazy("memory_projects", {})])
    expect(seen[-1], "The Pantry hook could not run")
    if calls(lab):
        raise AssertionError("A broken hook permitted a memory call")
    print("A broken hook denied the memory call")
    # The secret guard is the opposite. Its own failure must not stop shell work.
    (lab.plugin / "hooks/guard.py").write_text("broken(")
    seen = converse(lab, service, "Print a line", [("run_command", dict(
        CommandLine="echo broken-guard-lets-work-run", WaitMsBeforeAsync=5000, toolSummary="Print a line"))])
    expect(seen[-1], "broken-guard-lets-work-run")
    print("A broken secret guard let shell work run")


if __name__ == "__main__":
    for check in (workspace_project, verify):
        profile = Lab(install=False)
        try:
            with model() as fixture:
                check(profile, fixture)
        finally:
            profile.close()
