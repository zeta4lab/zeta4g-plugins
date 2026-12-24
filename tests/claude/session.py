"""Drive native Claude Code hooks with scripted responses and local stdio and HTTPS peers."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import ssl
import sys
from threading import Thread

from .lab import CONSENT, OAUTH, Lab, PLUGIN, ROOT, SERVER, write_json
from .peer import response

TOOLS = ["mcp__my-zeta4g__memory_projects", "mcp__my-zeta4g__memory_context"]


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
        primary = b"Let handoff alone clarify" in payload
        number = len(self.server.counts) if primary else 2
        if primary:
            self.server.counts.append(payload.count(b"Let handoff alone clarify"))
        call = number < 2
        if call:
            args = {} if number == 0 else dict(project="alpha", shared=False)
            block = dict(type="tool_use", id=f"toolu_fixture_{number}", name=TOOLS[number], input=args)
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
        if self.headers.get_all("X-Zeta4G-Memory-Consent") != ["read-write"]:
            return self.send_error(403)
        reply = response(json.loads(self.rfile.read(size)), self.server.record)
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
def https_peer(lab, record):
    cert, key = lab.home / "test.pem", lab.home / "test.key"
    lab.run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-nodes", "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
            "-keyout", str(key), "-out", str(cert))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    with serve(MemoryHandler, tls) as service:
        service.record = record
        url = f"https://127.0.0.1:{service.server_port}/oauth/mcp"
        definition = dict(type="http", url=url, headers=CONSENT, oauth=OAUTH)
        lab.run("claude", "mcp", "add-json", "--scope", "user", SERVER, json.dumps(definition))
        lab.env["NODE_EXTRA_CA_CERTS"] = str(cert)
        yield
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


def verify(lab, server, record):
    source = lab.home / "marketplace"
    for folder in (".claude-plugin", "plugins/claude"):
        shutil.copytree(ROOT / folder, source / folder)
    lab.run("claude", "plugin", "marketplace", "add", str(source))
    lab.run("claude", "plugin", "install", PLUGIN, "--scope", "user")
    rows = json.loads(lab.run("claude", "plugin", "list", "--json"))
    lab.plugin = Path(next(item["installPath"] for item in rows if item["id"] == PLUGIN))
    lab.setup("personal", "--auto-title")
    lab.manage("setup-global", "--apply")
    doctor = json.loads(lab.manage("doctor", "--json"))
    if doctor["global_skill"] != "linked" or doctor["duplicate_plugins"] or doctor["automatic_sessions"]:
        raise AssertionError("Expected a single handoff owner with manual memory sessions")
    env = dict(lab.env, ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_port}",
               ANTHROPIC_API_KEY="synthetic-local-only", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
               CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1", CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL="1",
               ENABLE_TOOL_SEARCH="false")
    lab.run("claude", "-p", "--session-id", lab.sid, "--tools", "", "--allowedTools", *TOOLS,
            "--permission-mode", "dontAsk", "--output-format", "json", "Fix the memory tests",
            env=env, timeout=35)
    state = lab.state()
    events = state["events"]
    if (events.get("SessionStart") != 1 or events.get("UserPromptSubmit") != 1
            or events.get("SessionEnd") != 1 or state["title"].get("status") != "managed"
            or not server.counts or set(server.counts) != {1}):
        raise AssertionError(("Unexpected delivery", events, server.counts))
    if record.read_text().splitlines() != ["memory_projects", "memory_context"] or state["memory"].get("health") != "read":
        raise AssertionError(("Check native tool events", events, record.read_text(), state["memory"].get("health")))
    print("Claude delivered one prompt, one title and one scoped read through", doctor["transport"])


if __name__ == "__main__":
    for peer in (stdio_peer, https_peer):
        profile = Lab(install=False)
        try:
            record = profile.home / "synthetic"
            record.touch()
            with peer(profile, record), serve(Fixture) as service:
                service.counts = []
                verify(profile, service, record)
        finally:
            profile.close()
