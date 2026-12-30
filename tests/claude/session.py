"""Drive native Claude Code hooks with scripted responses and local stdio and HTTPS peers."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shlex
import shutil
import ssl
import sys
from threading import Thread

from tests import copy_tree
from .lab import CONSENT, OAUTH, Lab, PLUGIN, ROOT, SERVER, write_json
from .peer import response
from tests.autosave import ACCESS, CONTEXT, LINK, MID, SESSION, native_step

TOOLS = ["mcp__my-zeta4g__memory_projects", "mcp__my-zeta4g__memory_context"]


class Personal:
    """Script a native save through the installed plugin without allowing any MCP tool globally."""
    def __init__(self, lab, barrier=None):
        self.barrier = barrier
        self.helper = lab.home / "marketplace/plugins/claude/zeta4g-pantry/hooks/checkpoint.py"
        self.identity = dict(project="alpha", agent="claude", device="workstation")
        self.written = None
        self.completed = False
        self.expected = None

    def step(self, number, payload):
        self.completed = b"Personal autosave verified" in payload
        self.expected = native_step(self.helper, self.identity, number, payload, self.barrier)
        if self.expected:
            name, args = self.expected
            if name == "checkpoint":
                return "Bash", dict(command=args)
            return "mcp__my-zeta4g__" + name, args

    def respond(self, name, args):
        if not self.barrier and self.expected != (name, args):
            raise AssertionError("Unexpected MCP call")
        if name == "memory_projects":
            return ACCESS
        if name == "memory_context":
            return {"memories": []}
        if name == "memory_session_start":
            return dict(session_id=SESSION)
        if name == "memory_save" and not self.written:
            self.written = dict(args, status="active", id=MID)
            return dict(id=MID)
        if name == "memory_get" and self.written:
            return dict(memory=self.written, links=[LINK])
        raise AssertionError("Unexpected synthetic MCP call")


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = self.rfile.read(length)
        if not self.path.startswith("/v1/messages") or "count_tokens" in self.path:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"input_tokens":1}')
            return
        request = json.loads(payload)
        route = next((tag for tag in (b"pantry_workspaces once with no arguments",
                                     b"pantry_repository once with repository=") if tag in payload),
                     b"Let handoff alone clarify")
        primary = route in payload
        number = len(self.server.counts) if primary else 2
        if primary:
            self.server.counts.append(payload.count(route))
        step = None
        if primary and self.server.personal:
            step = self.server.personal.step(number, payload)
        elif primary and number < 2:
            step = TOOLS[number], {} if number == 0 else CONTEXT
        call = step is not None
        if call:
            name, args = step
            block = dict(type="tool_use", id=f"toolu_fixture_{number}", name=name, input=args)
            delta = dict(type="input_json_delta", partial_json=json.dumps(args))
        else:
            block = dict(type="text", text="Fixture complete")
            delta = dict(type="text_delta", text=block["text"])
        reason = "tool_use" if call else "end_turn"
        usage = dict(input_tokens=1, output_tokens=1)
        message = dict(type="message", role="assistant", id=f"msg_fixture_{number}", model=request["model"],
                       stop_reason=reason, stop_sequence=None, content=[block], usage=usage)
        self.send_response(200)
        if not request.get("stream"):
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(message).encode())
            return
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        events = [
            dict(type="message_start", message=dict(message, content=[], stop_reason=None)),
            dict(type="content_block_start", index=0,
                 content_block=dict(block, input={}) if call else dict(block, text="")),
            dict(type="content_block_delta", index=0, delta=delta),
            dict(type="content_block_stop", index=0),
            dict(type="message_delta", delta=dict(stop_reason=reason, stop_sequence=None), usage=usage),
            dict(type="message_stop"),
        ]
        for event in events:
            self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())


class MemoryHandler(BaseHTTPRequestHandler):
    """Use the OAuth endpoint shape with no issuer, login, token store or real credentials."""
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_error(405)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        if self.path != "/oauth/mcp" or not 0 < size <= 1024 * 1024:
            return self.send_error(400)
        headers = self.headers.get_all("X-Zeta4G-Memory-Consent")
        paired = self.server.personal and self.server.personal.barrier
        if headers != ["read-write"] and not (paired and headers is None):
            return self.send_error(403)
        personal = self.server.codex if headers is None and self.server.codex else self.server.personal
        reply = response(json.loads(self.rfile.read(size)), self.server.record, personal)
        body = json.dumps(reply).encode() if reply else b""
        self.send_response(200 if reply else 202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def serve(handler, tls=None):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as service:
        if tls:
            service.socket = tls.wrap_socket(service.socket, server_side=True)
        thread = Thread(target=service.serve_forever, daemon=True)
        thread.start()
        try:
            yield service
        finally:
            service.shutdown()
            thread.join(timeout=5)


@contextmanager
def tls_peer(lab, record, personal=None, codex=None):
    """A loopback endpoint shared by clients with separate native MCP configs."""
    cert, key = lab.home / "test.pem", lab.home / "test.key"
    lab.run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-nodes", "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
            "-addext", "basicConstraints=critical,CA:FALSE", "-keyout", str(key), "-out", str(cert))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    with serve(MemoryHandler, tls) as service:
        service.record = record
        service.personal = personal
        service.codex = codex
        yield f"https://127.0.0.1:{service.server_port}/oauth/mcp", cert


@contextmanager
def https_peer(lab, record, personal=None, codex=None):
    with tls_peer(lab, record, personal, codex) as (url, cert):
        definition = dict(type="http", url=url, headers=CONSENT, oauth=OAUTH)
        lab.run("claude", "mcp", "add-json", "--scope", "user", SERVER, json.dumps(definition))
        lab.env["NODE_EXTRA_CA_CERTS"] = str(cert)
        yield url
        if json.loads((lab.home / ".claude.json").read_text())["mcpServers"][SERVER] != definition:
            raise AssertionError("Claude OAuth settings changed")


@contextmanager
def stdio_peer(lab, record):
    peer = lab.home / "zeta4g-mcp"
    peer.write_text(f"#!{sys.executable} -I\n" + Path(__file__).with_name("peer.py").read_text())
    peer.chmod(0o700)
    policy = lab.home / "memory.json"
    write_json(policy, dict(subject="fixture", agent="claude", role="read", projects=["alpha"]))
    lab.run("claude", "mcp", "add", "--scope", "user", SERVER, "--", str(peer),
            "--server-url", "https://127.0.0.1:9044", "--memory-policy", str(policy))
    yield


def install(lab, write):
    source = lab.home / "marketplace"
    for folder in (".claude-plugin", "plugins/claude"):
        copy_tree(ROOT / folder, source / folder)
    lab.run("claude", "plugin", "marketplace", "add", str(source))
    lab.run("claude", "plugin", "install", PLUGIN, "--scope", "user")
    rows = json.loads(lab.run("claude", "plugin", "list", "--json"))
    lab.plugin = Path(next(item["installPath"] for item in rows if item["id"] == PLUGIN))
    lab.setup("personal", "--auto-title", "--mode", "write" if write else "read")
    lab.manage("setup-global", "--apply")


def native(lab, server):
    doctor = json.loads(lab.manage("doctor", "--json"))
    if doctor["global_skill"] != "linked" or doctor["duplicate_plugins"] or doctor["automatic_sessions"]:
        raise AssertionError("Expected a single handoff owner with manual memory sessions")
    env = dict(lab.env, ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_port}",
               ANTHROPIC_API_KEY="synthetic-local-only", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
               CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1", CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL="1",
               ENABLE_TOOL_SEARCH="false")
    if server.personal:
        permission = f"Bash(python3 -I -B {shlex.quote(str(server.personal.helper))}:*)"
        tools = ["--tools", "Bash", "--allowedTools", permission]
    else:
        tools = ["--tools", "", "--allowedTools", *TOOLS]
    named = getattr(server.personal, "check_first_title", False)
    run = lab.run("claude", "-p", "--session-id", lab.sid, *tools,
                  *(["--name", "Host title"] if named else []),
                  "--permission-mode", "dontAsk", "--output-format", "json", "Fix the memory tests",
                  env=env, timeout=45)
    state = lab.state()
    events = state["events"]
    account = doctor.get("registration") == "check-at-runtime"
    if (events.get("UserPromptSubmit") != 1 or events.get("SessionEnd") != 1
            or (not account and (events.get("SessionStart") != 1 or state["title"].get("status") != "managed"))
            or (account and not state.get("repository_binding"))
            or named and state["title"].get("status") != "managed"
            or not server.counts or set(server.counts) != {1}):
        raise AssertionError(("Unexpected delivery", events, server.counts))
    if json.loads(run).get("permission_denials"):
        raise AssertionError("Unexpected Claude permission prompt")
    return state, doctor["transport"]


def verify(lab, server, record):
    install(lab, bool(server.personal))
    if server.personal:
        lab.manage("autosave", "--enable", "--apply")
    state, transport = native(lab, server)
    if server.personal:
        expected = ["memory_projects", "memory_context", "memory_session_start", "memory_save", "memory_get"]
        if (not server.personal.completed or record.read_text().splitlines() != expected
                or state.get("outcome") != "complete" or state["memory"].get("verified") != MID
                or state["checks"].get("memory") != MID or "pending_save" in state or "automatic_save" in state):
            raise AssertionError(("Check native autosave", state["events"], record.read_text(),
                                  state.get("outcome"), state.get("checks")))
        print("Claude verified one native personal save through OAuth without per-call MCP approvals")
        return
    if record.read_text().splitlines() != ["memory_projects", "memory_context"] or state["memory"].get("health") != "read":
        raise AssertionError(("Check native tool events", state["events"], record.read_text(), state["memory"].get("health")))
    print("Claude delivered one prompt, one title and one scoped read through", transport)


if __name__ == "__main__":
    for peer, write in ((stdio_peer, False), (https_peer, False), (https_peer, True)):
        profile = Lab(install=False)
        try:
            record = profile.home / "synthetic"
            record.touch()
            personal = Personal(profile) if write else None
            with peer(profile, record, **({"personal": personal} if write else {})), serve(Fixture) as service:
                service.counts = []
                service.personal = personal
                verify(profile, service, record)
        finally:
            profile.close()
