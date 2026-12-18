"""Replay Codex JSON events through the commands declared by the plugin."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import uuid

PLUGIN = Path(__file__).resolve().parents[1] / "plugins/zeta4g-workflow"
TOOLS = "mcp__my-zeta4g__"


class Lab:
    def __init__(self, plugin=PLUGIN):
        self.temp = tempfile.TemporaryDirectory(prefix="workflow lab ")
        self.home = Path(self.temp.name).resolve()
        self.plugin = plugin
        self.data = self.home / "data"
        self.repo = self.home / "checkout"
        self.sid = str(uuid.uuid4())
        self.turn = str(uuid.uuid4())
        self.policy = self.home / ".config/zeta4g-workflow/policy.json"
        self.config = self.home / ".codex/config.toml"
        self.policy.parent.mkdir(parents=True)
        self.config.parent.mkdir()
        self.env = dict(HOME=str(self.home), CODEX_HOME=str(self.config.parent),
                        PLUGIN_ROOT=str(plugin), PLUGIN_DATA=str(self.data),
                        PATH=os.environ["PATH"], LANG="C.UTF-8")
        self.git_init(self.repo)
        self.configure()
        self.hooks = json.loads((plugin / "hooks/hooks.json").read_text())["hooks"]

    def git_init(self, path):
        subprocess.run(["git", "init", "-q", "-b", "main", str(path)],
                       check=True, env=self.env)

    def close(self):
        self.temp.cleanup()

    def configure(self, url=None, token=None, mode="write", auto=True, **entry):
        if url is None:
            url, token, mode, auto = "https://memory.example.invalid/mcp", "dummy", "read", False
        binding = dict(label="Example", mode=mode, project="alpha", device="lab",
                       automatic_sessions=auto, **entry)
        config = ['[mcp_servers.my-zeta4g]']
        if isinstance(url, dict):
            binding.update(url)
            args = ["--server-url", binding["url"], "--memory-policy", binding["memory_policy"],
                    "--profile", "local-test", "--no-auth"]
            config.extend(["command = " + json.dumps(binding["bridge"]),
                           "args = " + json.dumps(args)])
        else:
            binding["url"] = url
            self.env["Z4_MEMORY_TOKEN"] = token
            config.extend([f'url = "{url}"', 'bearer_token_env_var = "Z4_MEMORY_TOKEN"'])
        for tool in ("projects", "context", "session_start", "session_end", "get"):
            config.extend([f'[mcp_servers.my-zeta4g.tools.memory_{tool}]',
                           'approval_mode = "approve"'])
        self.config.write_text("\n".join(config))
        self.config.chmod(0o600)
        self.policy.write_text(json.dumps({"version": 1, "repositories": {str(self.repo): binding}}))
        self.policy.chmod(0o600)

    def event(self, name, *, cwd=None, sid=None, **kwargs):
        cwd = cwd or self.repo
        event = dict(hook_event_name=name, session_id=sid or self.sid,
                     cwd=str(cwd), turn_id=self.turn, **kwargs)
        command = self.hooks[name][0]["hooks"][0]
        proc = subprocess.run(["/bin/sh", "-c", command["command"]], env=self.env, cwd=cwd,
                              input=json.dumps(event), capture_output=True, text=True,
                              timeout=command["timeout"], check=True)
        return json.loads(proc.stdout or "{}")

    def state(self, sid=None):
        files = list(self.data.glob("sessions/*/" + (sid or self.sid) + "/state.json"))
        if len(files) != 1:
            raise AssertionError("Expected exactly one matching checkpoint")
        return json.loads(files[0].read_text())

    def checkpoint(self, stage, **kwargs):
        cmd = ["python3", "-I", "-B", str(self.plugin / "hooks/checkpoint.py"),
               json.dumps(dict(stage=stage, **kwargs))]
        output = subprocess.check_output(cmd, text=True, cwd=self.repo, stderr=subprocess.PIPE,
                                         env=dict(self.env, CODEX_THREAD_ID=self.sid))
        result = self.event("PostToolUse", tool_name="Bash",
                            tool_input={"command": shlex.join(cmd)}, tool_response=output)
        if "hookSpecificOutput" not in result:
            raise AssertionError(f"Checkpoint failed at {stage}")
        return result

    def begin(self):
        self.event("UserPromptSubmit", prompt="Fix the memory bug")
        return self.checkpoint("begin", title="Repair memory", goal="Repair recall",
                               plan="Test and inspect changes")

    def finish(self, **extras):
        return self.checkpoint("finish", met=True, reviewed=True, verification="passed",
                               progress="Completed", tests="Round trip passed", issues="None",
                               next="None", handoff="Verification complete", **extras)
