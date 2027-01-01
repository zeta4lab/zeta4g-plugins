"""Check a native local work report in a disposable Codex App Server and local model fixture."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread

from tests import copy_tree
from .lab import Lab, PLUGIN
from tests.autosave import REPORT, native_step
from tests.work import rows

sys.path.insert(0, str(PLUGIN / "hooks"))
from transport import Stdio  # noqa: E402


def install(lab, endpoint=None):
    binary = shutil.which("codex")
    source = lab.home / "marketplace"
    for folder in (".agents/plugins", "plugins/codex/zeta4g-pantry"):
        copy_tree(PLUGIN.parents[2] / folder, source / folder)
    if endpoint:
        lab.configure(endpoint, "unused", mode="write", auto=False, memory_scope="personal")
        lab.env.pop("Z4_MEMORY_TOKEN")
        lab.config.write_text(f'[mcp_servers.my-zeta4g]\nurl = "{endpoint}"\n')
    else:
        lab.configure(lab.synthetic_bridge(), mode="write", auto=False, memory_scope="personal")
        (lab.home / "personal-account").touch()
        (lab.home / "records-policy").touch()
    lab.policy.write_text(json.dumps(dict(json.loads(lab.policy.read_text()), version=2)))
    lab.env.pop("PLUGIN_ROOT")
    lab.env.pop("PLUGIN_DATA")
    lab.env["TMPDIR"] = str(lab.home)
    config = lab.config.read_text().split("[mcp_servers.my-zeta4g.tools.", 1)[0]
    config += 'default_tools_approval_mode = "prompt"\n'
    # Only the two read tools of this isolated synthetic peer have a standing grant.
    for tool in ("memory_projects", "memory_context"):
        config += f'[mcp_servers.my-zeta4g.tools.{tool}]\napproval_mode = "approve"\n'
    config += f'[projects.{json.dumps(str(lab.repo))}]\ntrust_level = "trusted"\n'
    lab.config.write_text(config)

    def cli(*args):
        r = subprocess.run([binary, *args, "--json"], cwd=lab.repo, env=lab.env, timeout=25,
                           capture_output=True, stdin=subprocess.DEVNULL, text=True)
        if r.returncode:
            raise AssertionError(r.stderr[:600])
        return json.loads(r.stdout)

    cli("plugin", "marketplace", "add", str(source))
    lab.plugin = Path(cli("plugin", "add", "zeta4g-pantry@zeta4g")["installedPath"]).resolve()
    if not lab.plugin.is_relative_to(lab.config.parent):
        raise AssertionError("Test installation left the temporary profile")
    lab.manage("setup-global", "--apply")
    if not endpoint:
        lab.manage("autosave", "--enable", "--apply")
    with Stdio([binary, "app-server", "--stdio"], 25, cwd=lab.repo, env=lab.env) as rpc:
        rpc.initialize()
        hooks = rpc.call("hooks/list", cwds=[str(lab.repo)])["data"][0]["hooks"]
    with lab.config.open("a") as f:
        if len(hooks) != 10:
            raise AssertionError("Expected exactly ten plugin hooks")
        for item in hooks:
            if not Path(item["sourcePath"]).resolve().is_relative_to(lab.plugin):
                raise AssertionError("Unexpected hook source")
            identity, content = item["currentHash"].split("/")
            print('[hooks.state.' + json.dumps(item["key"]) + ']', file=f)
            print(f'trusted_hash = "{identity}"\ntrusted_content_hash = "{content}"', file=f)


def state(lab):
    path, = lab.home.glob(f"**/sessions/*/{lab.sid}/state.json")
    return json.loads(path.read_text())


LOGIN_READ = "cat ~/.config/z4g-memory/connection.json"


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["content-length"]))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        index = self.server.count
        guard = not getattr(self.server, "guarded", False)
        self.server.guarded = True
        if not guard:
            self.server.count += 1
        self.server.completed = b"Local report recorded" in raw
        helper = self.server.lab.plugin / "hooks/checkpoint.py"
        step = None if guard else native_step(
            helper, dict(project="alpha", agent="codex", device="lab"), index, raw,
            getattr(self.server, "barrier", None))
        if guard:
            # The model first tries to read the command line login. The secret guard must refuse it.
            item = dict(type="function_call", name="exec_command", call_id="call_guard", id="fc_guard",
                        arguments=json.dumps(dict(cmd=LOGIN_READ, login=False)))
        elif step:
            name, args = step
            if name == "checkpoint":
                name, args = "exec_command", dict(cmd=args, login=False)
            item = dict(type="function_call", name=name, arguments=json.dumps(args),
                        call_id=f"call_{index}", id=f"fc_{index}")
            if name.startswith("memory_") or name in ("pantry_repository", "pantry_workspaces", "pantry_connect"):
                item["namespace"] = "mcp__my_zeta4g"
        else:
            item = dict(type="message", id="msg_0", role="assistant",
                        content=[dict(type="output_text", text="Fixture complete")])
        for event in [
                dict(type="response.created", response=dict(id=f"resp_{index}")),
                dict(type="response.output_item.done", output_index=0, item=item),
                dict(type="response.completed", response=dict(id=f"resp_{index}", status="completed", output=[item]))]:
            self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())


def native(lab, server):
    prelude = f'''model = "gpt-5.4"
model_provider = "local_fixture"
[model_providers.local_fixture]
name = "Local fixture"
base_url = "http://127.0.0.1:{server.server_port}/v1"
wire_api = "responses"
'''
    lab.config.write_text(prelude + lab.config.read_text())
    with Stdio([shutil.which("codex"), "app-server", "--stdio"], 38, cwd=lab.repo, env=lab.env) as rpc:
        rpc.initialize()
        hooks = rpc.call("hooks/list", cwds=[str(lab.repo)])["data"][0]["hooks"]
        if len(hooks) != 10 or any(h["trustStatus"] != "trusted" for h in hooks):
            raise AssertionError("Hooks were not loaded in the synthetic profile")
        approvals = 0
        checkpoints = []
        refused = 0
        lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=True,
                           approvalPolicy="on-request", sandbox="workspace-write")["thread"]["id"]
        rpc.call("turn/start", threadId=lab.sid, input=[dict(type="text", text="Fix the memory tests")])
        while True:
            event = rpc.receive()
            if "id" in event:
                raise AssertionError("Unexpected interactive request: " + event["method"])
            if event.get("method") == "item/completed":
                item = event["params"]["item"]
                if item["type"] == "commandExecution" and LOGIN_READ in str(item.get("command")):
                    raise AssertionError("The command that reads the login ran")
                if item["type"] == "commandExecution":
                    # Only the paired local helpers should reach the shell.
                    output = item.get("aggregatedOutput") or ""
                    if item.get("exitCode") != 0 or not output.startswith(("Z4CHECK1 ", "Z4REPORT1 ", "Verified checkout.")):
                        raise AssertionError(("Checkpoint command failed", item["id"], item["status"],
                                              item.get("exitCode")))
            if event.get("method") == "turn/completed":
                if event["params"]["turn"]["status"] != "completed":
                    raise AssertionError("Native turn failed")
                break
            if event.get("method") == "hook/completed":
                run = event["params"]["run"]
                if run["eventName"] == "preToolUse" and run["id"].endswith(":call_guard"):
                    refused += (run["status"] == "blocked"
                                and any("z4g login file" in entry["text"] for entry in run["entries"]))
                approvals += run["eventName"] == "permissionRequest"
                if run["eventName"] == "postToolUse":
                    for entry in run["entries"]:
                        if entry["text"].startswith("Checkpoint received · "):
                            checkpoints.append(entry["text"].split(" · ")[1])

    if refused != 1:
        raise AssertionError("The secret guard did not refuse reading the command line login")
    if checkpoints != ["begin", "finish"]:
        raise AssertionError(("Unexpected native checkpoint acknowledgements", checkpoints))
    return state(lab), approvals


def verify(lab, server):
    receipt, approvals = native(lab, server)
    # A prompt-only fallback must not conceal a missing native startup hook.
    events = receipt["events"]
    if events.get("SessionStart") != 1 or events.get("UserPromptSubmit") != 1:
        raise AssertionError(("Unexpected native hook delivery", events))
    calls = [json.loads(line) for line in (lab.home / "requests").read_text().splitlines()]
    item, = rows(lab)
    if (not server.completed or [name for name, _ in calls] != ["memory_projects", "memory_context"]
            or approvals or receipt["outcome"] != "complete" or item.get("model") != REPORT
            or not item.get("end") or receipt["checks"]["memory"] != "unchanged" or "pending_save" in receipt):
        raise AssertionError(("Unexpected local report or tool call", approvals, receipt["outcome"]))
    print("Codex recorded one local report with two scoped reads and no native writes")


if __name__ == "__main__":
    lab = Lab()
    try:
        install(lab)
        with ThreadingHTTPServer(("127.0.0.1", 0), Model) as server:
            server.lab = lab
            server.count = 0
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                verify(lab, server)
            finally:
                server.shutdown()
                thread.join(timeout=5)
    finally:
        lab.close()
