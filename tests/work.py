"""Synthetic native events and the packaged local report command. No live accounts or transcripts."""
from contextlib import closing
import json
import shlex
import sqlite3
import subprocess
import uuid

from tests import copy_tree
from tests.agy.lab import Lab as Agy
from tests.claude.lab import Lab as Claude
from tests.codex.lab import Lab as Codex

CLIENTS = {"codex": Codex, "claude": Claude, "agy": Agy}
ENV = {"codex": "CODEX_THREAD_ID", "claude": "CLAUDE_CODE_SESSION_ID", "agy": "ANTIGRAVITY_CONVERSATION_ID"}


def report_command(helper, turn, fields):
    executable = shlex.join(["python3", "-I", "-B", str(helper.with_name("report.py")), turn])
    return executable + " <<'JSON'\n" + json.dumps(fields) + "\nJSON"


def rows(lab):
    path = lab.home / ".local/state/zeta4g-pantry/work.sqlite3"
    if not path.exists():
        return []
    with closing(sqlite3.connect(path)) as db:
        return [json.loads(r[0]) for r in db.execute("SELECT body FROM pending ORDER BY rowid")]


class Events:
    def __init__(self, case, agent, scope="personal"):
        self.case = case
        self.agent = agent
        self.lab = lab = CLIENTS[agent]()
        case.addCleanup(lab.close)
        self.path = lab.home / "synthetic.jsonl"
        self.database = lab.home / ".local/state/zeta4g-pantry/work.sqlite3"
        self.folder = self.database.parent
        if agent == "codex":
            if scope is None:
                lab.policy.unlink()
                return
            lab.configure("https://memory.example.invalid/oauth/mcp", "unused", auto=False)
            lab.config.write_text('[mcp_servers.my-zeta4g]\nurl="https://memory.example.invalid/oauth/mcp"\n'
                                  '[plugins."zeta4g-pantry@zeta4g"]\nenabled=true\n')
            version = json.loads((lab.plugin / "plugin.json").read_text())["version"]
            installed = lab.config.parent / "plugins/cache/zeta4g/zeta4g-pantry" / version
            copy_tree(lab.plugin, installed)
            lab.plugin = installed
            lab.env["PLUGIN_ROOT"] = str(installed)
            lab.env.pop("Z4_MEMORY_TOKEN")
            cfg = json.loads(lab.policy.read_text())
            cfg["version"] = 2
            cfg["repositories"][str(lab.repo)]["memory_scope"] = scope
            lab.policy.write_text(json.dumps(cfg))
        elif scope is not None:
            if scope == "local":
                lab.setup()
            else:
                lab.oauth()
                lab.setup(scope, "--mode", "write")
        if agent != "agy":
            lab.event("SessionStart", source="startup")

    def prompt(self, text, *, new=True, path=True, child=False):
        lab = self.lab
        if self.agent == "agy":
            if new:
                lab.step += 10
            lab.text = text
            extra = {"conversationId": str(uuid.uuid4())} if child else {}
            return lab.invoke(transcriptPath=str(self.path) if path else "", **extra)
        if new:
            lab.turn = lab.prompt = str(uuid.uuid4())
        extra = {"agent_id": "child"} if child else {}
        return str(lab.event("UserPromptSubmit", prompt=text, transcript_path=str(self.path) if path else "", **extra))

    def projects(self, state="unset", *, excluded=False, paired=True, actor=None, role="write", **changes):
        lab = self.lab
        value = dict(mode="personal", personal_references=True, projects=["alpha"], project_access=[
            dict(project="alpha", role=role, write_consent_required=False, autosave=state == "enabled" and not excluded)],
            personal_autosave=dict(agent=actor or self.agent, version=1, state=state,
                                   revision=None if state == "unset" else "a" * 64)) | changes
        if self.agent == "agy":
            fields = lab.memory("memory_brief", {})
            if paired:
                self.case.assertEqual(lab.event("PreToolUse", **fields), {"decision": "allow"})
            lab.event("PostToolUse", **fields, result=json.dumps(value), error="")
            return lab.invoke(1)
        fields = dict(tool_use_id=str(uuid.uuid4()), tool_name="mcp__my-zeta4g__memory_brief", tool_input={},
                      mcp_server=dict(name="my-zeta4g", source="user"))
        if paired:
            self.case.assertEqual(lab.event("PreToolUse", **fields), {})
        return str(lab.event("PostToolUse", **fields, tool_response={"structuredContent": value}))

    def stop(self, **fields):
        if self.agent == "agy":
            return self.lab.stop(**fields)
        return self.lab.event("Stop", stop_hook_active=False, **fields)

    def report(self, turn, fields, *, ok=True, sid=None, cwd=None, root=None, replace=None):
        lab = self.lab
        env = dict(lab.env, **{ENV[self.agent]: sid or lab.sid})
        if root:
            env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = root
        helper = lab.plugin / "hooks/report.py"
        command = report_command(helper, turn, fields)
        result = subprocess.run(["/bin/sh", "-c", command], env=env, cwd=cwd or lab.repo,
                                capture_output=True, text=True, timeout=3)
        self.case.assertIn(result.returncode, (0, 1))
        self.case.assertNotIn("PRIVATE", result.stdout + result.stderr)
        self.case.assertNotIn("Traceback", result.stderr)
        if result.returncode == 0:
            self.case.assertRegex(result.stdout, "^Z4REPORT1 [a-f0-9]{64}\n$")
        if replace:
            command = report_command(helper, turn, replace)
        if self.agent == "agy":
            call = lab.tool("run_command", dict(CommandLine=command))
            lab.event("PostToolUse", **call, result=result.stdout, error="")
            response = lab.invoke(1)
        else:
            response = lab.event("PostToolUse", tool_name="Bash", tool_input=dict(command=command),
                                 tool_response=result.stdout)
        self.case.assertEqual("Local report recorded" in str(response), ok)
        return str(response)

    def start(self):
        self.prompt("A synthetic question?")
        self.case.assertIn("Local work report", self.projects())
        return rows(self.lab)[0]

    def audit(self):
        """Instrument only this fixture's hook copy. Record event types, never arguments."""
        entry = self.lab.plugin / "hooks/run.py"
        self.case.assertTrue(entry.resolve().is_relative_to(self.lab.home))
        counter = self.lab.home / "access-count"
        self.path.write_text("PRIVATE synthetic record\n")
        header = '''
import os, sys
watched = os.path.join(os.environ["HOME"], "synthetic.jsonl")
def record(event):
    with open(os.path.join(os.environ["HOME"], "access-count"), "a") as output:
        print(event, file=output)
def count(event, args):
    if event == "open" and args[0] == watched:
        record("open")
    if event == "socket.connect" or event == "subprocess.Popen" and args[0] != "/usr/bin/git":
        record("external")
sys.addaudithook(count)
def watch(fn):
    def trace(path, *args, **kwargs):
        if not isinstance(path, int) and os.fspath(path) == watched:
            record("stat")
        return fn(path, *args, **kwargs)
    return trace
os.stat = watch(os.stat)
os.lstat = watch(os.lstat)
'''
        entry.write_text(header + entry.read_text())
        return counter
