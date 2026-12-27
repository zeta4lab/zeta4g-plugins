"""Drive native Antigravity hooks with a scripted local model and a stdio memory peer.

No account is used. The model endpoint is a loopback fixture and the key is not real.
"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
from threading import Lock, Thread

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
    lab.run("agy", "--no-server", "--dangerously-skip-permissions", *flags, "-p", prompt, env=env, timeout=50)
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


def verify(lab, service):
    lab.run("agy", "plugin", "install", str(PACKAGE), timeout=30)
    connect(lab)
    lab.setup("personal", "--mode", "write")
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


if __name__ == "__main__":
    profile = Lab(install=False)
    try:
        with model() as fixture:
            verify(profile, fixture)
    finally:
        profile.close()
