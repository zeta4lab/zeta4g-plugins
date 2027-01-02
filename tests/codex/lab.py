"""Replay Codex JSON events through the commands declared by the plugin."""

import errno
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import uuid

from tests import briefing

PLUGIN = Path(__file__).resolve().parents[2] / "plugins/codex/zeta4g-pantry"
TOOLS = "mcp__my-zeta4g__"


def grant(role="write", consent=False):
    return dict(mode="personal", projects=["alpha"], personal_references=True,
                project_access=[dict(project="alpha", role=role, write_consent_required=consent)])


class Lab:
    def __init__(self, plugin=PLUGIN):
        self.temp = tempfile.TemporaryDirectory(prefix="pantry lab ")
        self.home = Path(self.temp.name).resolve()
        self.plugin = plugin
        self.data = self.home / "data"
        self.repo = self.home / "checkout"
        self.sid = str(uuid.uuid4())
        self.turn = str(uuid.uuid4())
        self.policy = self.home / ".config/zeta4g-pantry/policy.json"
        self.config = self.home / ".codex/config.toml"
        self.policy.parent.mkdir(parents=True, mode=0o700)
        self.config.parent.mkdir()
        self.env = dict(HOME=str(self.home), CODEX_HOME=str(self.config.parent),
                        PLUGIN_ROOT=str(plugin), PLUGIN_DATA=str(self.data),
                        PATH=os.environ["PATH"], LANG="C.UTF-8")
        self.git_init(self.repo)
        self.configure()
        self.hooks = json.loads((plugin / "hooks/hooks.json").read_text())["hooks"]

    def git_init(self, path):
        # Use the same system Git as the hook. On macOS this initializes
        # the command-line tool shim before the bounded identity read.
        subprocess.run(["/usr/bin/git", "init", "-q", "-b", "main", str(path)],
                       check=True, env=self.env, timeout=12)

    def close(self):
        # An App Server subprocess may still be winding down its temporary
        # marketplace clone. Retry only a transient directory race, bounded;
        # permissions, other errors and persistent leftovers remain failures.
        pauses = (0.05, 0.10, 0.20, 0.40, 0.80)
        for pause in (*pauses, None):
            try:
                self.temp.cleanup()
                return
            except OSError as exc:
                if pause is None or exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                    raise
                time.sleep(pause)

    def synthetic_bridge(self):
        binary = self.home / "zeta4g-mcp"
        fixture = Path(__file__).with_name("bridge_fixture.py").read_text()
        binary.write_text(f"#!{sys.executable} -I\n" + fixture)
        binary.chmod(0o700)
        policy = self.home / "memory.json"
        policy.write_text(json.dumps(dict(subject="testing", projects=["alpha"], role="write")))
        policy.chmod(0o600)
        return dict(bridge=str(binary), memory_policy=str(policy), url="http://127.0.0.1:9966")

    def manage(self, *args, cwd=None, success=True):
        env = dict(self.env)
        for key in ("PLUGIN_ROOT", "PLUGIN_DATA"):
            env.pop(key, None)
        command = ["python3", "-I", "-B", str(self.plugin / "hooks/manage.py"), *args]
        proc = subprocess.run(command, cwd=cwd or self.repo, text=True, capture_output=True,
                              env=env, timeout=8, stdin=subprocess.DEVNULL)
        output = proc.stdout + proc.stderr
        if (proc.returncode == 0) != success or "Traceback" in output:
            raise AssertionError(f"Unexpected configuration result: {output}")
        return output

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
        for tool in ("brief", "search", "get"):
            config.extend([f'[mcp_servers.my-zeta4g.tools.memory_{tool}]',
                           'approval_mode = "approve"'])
        self.config.write_text("\n".join(config))
        self.config.chmod(0o600)
        self.policy.write_text(json.dumps({"version": 1, "repositories": {str(self.repo): binding}}))
        self.policy.chmod(0o600)

    def event(self, name, *, cwd=None, process_cwd=None, sid=None, **kwargs):
        cwd = cwd or self.repo
        event = dict(hook_event_name=name, session_id=sid or self.sid,
                     cwd=str(cwd), turn_id=kwargs.pop("turn_id", self.turn), **kwargs)
        command = self.hooks[name][0]["hooks"][0]
        proc = subprocess.run(["/bin/sh", "-c", command["command"]], env=self.env,
                              cwd=process_cwd or cwd,
                              input=json.dumps(event), capture_output=True, text=True,
                              timeout=command["timeout"], check=True)
        return json.loads(proc.stdout or "{}")

    def paired(self, name, args, result, **kwargs):
        event = dict(tool_name=TOOLS + name, tool_input=args, tool_use_id=str(uuid.uuid4()), **kwargs)
        decision = self.event("PreToolUse", **event)
        if decision != {}:
            raise AssertionError(f"Unexpected pre-call decision for {name}")
        return self.event("PostToolUse", **event, tool_response={"structuredContent": result})

    def access(self, role="read", **kwargs):
        self.paired("memory_brief", {}, grant(role), **kwargs)
        self.paired("memory_brief", dict(project="alpha", shared=False), briefing(), **kwargs)

    def state(self, sid=None):
        files = list(self.data.glob("sessions/*/" + (sid or self.sid) + "/state.json"))
        if len(files) != 1:
            raise AssertionError("Expected exactly one matching checkpoint")
        return json.loads(files[0].read_text())

    def checkpoint(self, stage, **kwargs):
        cmd = ["python3", "-I", "-B", str(self.plugin / "hooks/checkpoint.py"),
               json.dumps(dict(stage=stage, **kwargs), ensure_ascii=False)]
        output = subprocess.check_output(cmd, text=True, cwd=self.repo, stderr=subprocess.PIPE,
                                         env=dict(self.env, CODEX_THREAD_ID=self.sid))
        result = self.event("PostToolUse", tool_name="Bash",
                            tool_input={"command": shlex.join(cmd)}, tool_response=output)
        if "hookSpecificOutput" not in result:
            raise AssertionError(f"Checkpoint failed at {stage}; hook response: {result!r}")
        return result

    def begin(self):
        self.event("UserPromptSubmit", prompt="Fix the memory bug")
        return self.checkpoint("begin", title="Repair memory", goal="Repair recall",
                               plan="Test and inspect changes")

    def finish(self, **extras):
        return self.checkpoint("finish", met=True, reviewed=True, verification="passed",
                               progress="Completed", tests="Round trip passed", issues="None",
                               next="None", handoff="Verification complete", **extras)
