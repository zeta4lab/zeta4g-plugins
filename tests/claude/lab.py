"""Drive the declared Claude Code hooks in a disposable profile. No live MCP."""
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
PACKAGE = ROOT / "plugins/claude/zeta4g-pantry"
PLUGIN = "zeta4g-pantry@zeta4g"
VERSION = json.loads((PACKAGE / ".claude-plugin/plugin.json").read_text())["version"]
SERVER = "my-zeta4g"
URL = "https://memory.example.invalid/oauth/mcp"
OAUTH = {"clientId": "fixture-public-client", "callbackPort": 23871}
CONSENT = {"X-Zeta4G-Memory-Consent": "read-write"}


def write_json(path, obj):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))
    path.chmod(0o600)


class Lab:
    def __init__(self, install=True):
        self.temp = tempfile.TemporaryDirectory(prefix="pantry claude ")
        self.home = Path(self.temp.name).resolve()
        self.repo = self.home / "project"
        self.repo.mkdir()
        self.config = self.home / ".claude"
        self.policy = self.home / ".config/zeta4g-pantry/claude-policy.json"
        self.entry = self.config / "skills/pantry/SKILL.md"
        self.data = self.config / "plugins/data/zeta4g-pantry-zeta4g"
        self.sid = str(uuid.uuid4())
        self.prompt = str(uuid.uuid4())
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"], LANG="C.UTF-8",
                        TMPDIR=str(self.home), CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
                        DISABLE_AUTOUPDATER="1")
        self.run("/usr/bin/git", "init", "-q", "-b", "main")
        if install:
            self.install()

    def install(self, version=VERSION):
        location = self.config / "plugins/cache/zeta4g/zeta4g-pantry" / version
        copy_tree(PACKAGE, location)
        manifest = location / ".claude-plugin/plugin.json"
        if version != VERSION:
            write_json(manifest, dict(json.loads(manifest.read_text()), version=version))
        write_json(self.config / "settings.json", {"enabledPlugins": {PLUGIN: True}})
        write_json(self.config / "plugins/installed_plugins.json", {"version": 2, "plugins": {
            PLUGIN: [dict(scope="user", installPath=str(location), version=version)]}})
        self.plugin = location

    def run(self, *args, ok=True, env=None, data=None, cwd=None, timeout=12):
        r = subprocess.run(args, cwd=cwd or self.repo, env=env or self.env, input=data or "",
                           capture_output=True, text=True, timeout=timeout)
        if (r.returncode == 0) != ok or "Traceback" in r.stderr:
            raise AssertionError((r.returncode, r.stdout[:600], r.stderr[:600]))
        return r.stdout if ok else r.stderr

    def manage(self, *args, **kwargs):
        return self.run("python3", "-I", "-B", str(self.plugin / "hooks/manage.py"), *args, **kwargs)

    def setup(self, scope="local", *flags, apply=True, **kwargs):
        return self.manage("setup", "--label", "Example", "--project", "alpha", "--device",
                           "workstation", "--memory-scope", scope, *flags,
                           *(["--apply"] if apply else []), **kwargs)

    def oauth(self, url=URL, **options):
        write_json(self.home / ".claude.json", {"mcpServers": {SERVER: dict(type="http", url=url, **options)}})

    def event(self, name, *, cwd=None, process_cwd=None, **fields):
        cwd = cwd or self.repo
        hooks = json.loads((self.plugin / "hooks/hooks.json").read_text())["hooks"]
        spec, = hooks[name][0]["hooks"]
        event = dict(hook_event_name=name, session_id=self.sid, cwd=str(cwd))
        if name != "SessionStart":
            event["prompt_id"] = self.prompt
        event.update(fields)
        env = dict(self.env, CLAUDE_CODE_SESSION_ID=self.sid, CLAUDE_PLUGIN_ROOT=str(self.plugin),
                   CLAUDE_PLUGIN_DATA=str(self.data))
        result = self.run("/bin/sh", "-c", spec["command"], env=env, cwd=process_cwd or cwd,
                          data=json.dumps(event), timeout=spec["timeout"])
        return json.loads(result or "{}")

    def submit(self, text="Fix the search tests", **kw):
        return self.event("UserPromptSubmit", prompt=text, **kw)

    def state(self):
        path, = self.data.glob(f"sessions/*/{self.sid}/state.json")
        return json.loads(path.read_text())

    def checkpoint(self, stage, **kw):
        cmd = ["python3", "-I", "-B", str(self.plugin / "hooks/checkpoint.py"),
               json.dumps(dict(stage=stage, **kw))]
        output = self.run(*cmd, env=dict(self.env, CLAUDE_CODE_SESSION_ID=self.sid))
        response = self.event("PostToolUse", tool_name="Bash", tool_input={"command": shlex.join(cmd)},
                              tool_response={"stdout": output, "stderr": "", "interrupted": False})
        return response["hookSpecificOutput"]["additionalContext"]

    def begin(self):
        return self.checkpoint("begin", title="Repair search", goal="Find records", plan="Run tests")

    def finish(self, memory="local"):
        return self.checkpoint("finish", met=True, reviewed=True, verification="passed",
                               progress="Completed", tests="Round trip passed", issues="None",
                               next="None", handoff="Verified", memory=memory)

    def close(self):
        self.temp.cleanup()
