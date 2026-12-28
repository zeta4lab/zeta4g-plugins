"""Drive the declared Antigravity hooks in a disposable home. No live MCP or model."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import uuid

from tests import copy_tree

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "plugins/agy/zeta4g-pantry"
VERSION = json.loads((PACKAGE / "plugin.json").read_text())["version"]
SERVER = "my-zeta4g"
URL = "https://memory.example.invalid/oauth/mcp"


def write_json(path, obj):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))
    path.chmod(0o600)


class Lab:
    def __init__(self, install=True):
        self.temp = tempfile.TemporaryDirectory(prefix="pantry agy ")
        self.home = Path(self.temp.name).resolve()
        self.repo = self.home / "project"
        self.repo.mkdir()
        self.config = self.home / ".gemini/config"
        self.plugin = self.config / "plugins/zeta4g-pantry"
        self.policy = self.home / ".config/zeta4g-pantry/agy-policy.json"
        self.store = self.policy.with_name("agy-sessions")
        self.sid = str(uuid.uuid4())
        self.text = "Fix the search tests"
        self.step = 1
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"], LANG="C.UTF-8", TMPDIR=str(self.home))
        self.run("/usr/bin/git", "init", "-q", "-b", "main")
        if install:
            copy_tree(PACKAGE, self.plugin)

    def run(self, *args, ok=True, env=None, data=None, cwd=None, timeout=12):
        r = subprocess.run(args, cwd=cwd or self.repo, env=env or self.env, input=data or "",
                           capture_output=True, text=True, timeout=timeout)
        if (r.returncode == 0) != ok or "Traceback" in r.stderr:
            raise AssertionError((r.returncode, r.stdout[:600], r.stderr[:600]))
        return r.stdout if ok else r.stderr

    def manage(self, *args, **kwargs):
        return self.run("python3", "-I", "-B", str(self.plugin / "hooks/manage.py"), *args, **kwargs)

    def setup(self, scope="local", *flags, apply=True, **kwargs):
        return self.manage("setup", "--label", "Example", "--project", "alpha", "--device", "workstation",
                           "--memory-scope", scope, *flags, *(["--apply"] if apply else []), **kwargs)

    def oauth(self, url=URL, **options):
        write_json(self.config / "mcp_config.json", {"mcpServers": {SERVER: dict(serverUrl=url, **options)}})

    def event(self, name, *, cwd=None, env=None, **fields):
        """Run the declared command from the plugin folder, as the host does."""
        group = json.loads((self.plugin / "hooks.json").read_text())["zeta4g-pantry"][name][0]
        spec = group["hooks"][0] if "hooks" in group else group
        event = dict(hookEventName=name, conversationId=self.sid, rootConversationId=self.sid,
                     cwd=str(cwd or self.repo), workspacePaths=[str(cwd or self.repo)],
                     lastUserInput=self.text) | fields
        return json.loads(self.run("/bin/sh", "-c", spec["command"], cwd=self.plugin, env=env,
                                   data=json.dumps(event), timeout=spec["timeout"]))

    def invoke(self, number=0, **fields):
        output = self.event("PreInvocation", invocationNum=number, initialNumSteps=self.step, **fields)
        return "\n".join(step["systemMessage"]["systemMessage"] for step in output.get("injectSteps", []))

    def submit(self, text=None, **fields):
        self.text = text or self.text
        self.step += 10
        return self.invoke(**fields)

    def tool(self, name, args, **fields):
        return dict(stepIdx=self.step + 1, toolCall=dict(id=str(uuid.uuid4()), name=name, args=args)) | fields

    def memory(self, op, args, *, server=SERVER, **fields):
        return self.tool("call_mcp_tool", dict(ServerName=server, ToolName=op, Arguments=args), **fields)

    def state(self):
        path, = self.store.glob(f"*/{self.sid}/state.json")
        return json.loads(path.read_text())

    def helper(self, stage, **fields):
        return ["python3", "-I", "-B", str(self.plugin / "hooks/checkpoint.py"), json.dumps(dict(stage=stage, **fields))]

    def checkpoint(self, stage, **fields):
        cmd = self.helper(stage, **fields)
        output = self.run(*cmd, env=dict(self.env, ANTIGRAVITY_CONVERSATION_ID=self.sid,
                                         ANTIGRAVITY_ROOT_CONVERSATION_ID=self.sid))
        call = self.tool("run_command", dict(CommandLine=shlex.join(cmd)))
        self.event("PostToolUse", **call, result="Command output:\n" + output, error="")
        return self.invoke(1)

    def begin(self):
        return self.checkpoint("begin", title="Repair search", goal="Find records", plan="Run tests")

    def finish(self, memory="local", **fields):
        return self.checkpoint("finish", met=True, reviewed=True, verification="passed", progress="Completed",
                               tests="Round trip passed", issues="None", next="None", handoff="Verified",
                               memory=memory, **fields)

    def stop(self, **fields):
        return self.event("Stop", **dict(executionNum=0, terminationReason="NO_TOOL_CALL", error="",
                                         fullyIdle=True, continuationActive=False) | fields)

    def close(self):
        self.temp.cleanup()
