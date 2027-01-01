"""Simulated GitHub identity, real Git checkouts and disposable host profiles."""
from tests import briefing
import hashlib
import json
import subprocess
import sys

from tests.autosave import Client, CONTEXT, URL, approval, setup_pair
from tests.claude.lab import write_json
from tests.work import CLIENTS, ENV

KEY = hashlib.sha256(b"github.com:17:29").hexdigest()
BINDING = "d" * 64
HOOKS = ("session_start", "user_prompt_submit", "pre_tool_use", "permission_request",
         "post_tool_use", "pre_compact", "stop", "interrupt", "session_end")


def git(lab, *args):
    return subprocess.check_output(["/usr/bin/git", *args], cwd=lab.repo, env=lab.env,
                                   stderr=subprocess.DEVNULL, text=True).strip()


def clone(lab, folder="personal"):
    root = lab.home / folder
    root.mkdir()
    lab.repo = lab.repo.rename(root / "app")
    git(lab, "-c", "user.name=Example", "-c", "user.email=fixture@example.invalid",
        "commit", "--allow-empty", "-qm", "initial")
    git(lab, "remote", "add", "origin", "git@github.com:example/fruit.git")
    meta = dict(databaseId=29, owner=dict(databaseId=17), nameWithOwner="example/fruit",
                isArchived=False, isFork=False, isDisabled=False,
                defaultBranchRef=dict(name="main", target=dict(history=dict(nodes=[dict(oid=git(lab, "rev-parse", "HEAD"))]))))
    write_json(lab.home / "github-response", {"data": {"repository": meta}})
    gh = lab.home / "gh"
    gh.write_text("""#!/bin/sh
set -eu
test "$PWD" = "$HOME" && test "$1" = api && test "$2" = --hostname && test "$3" = github.com || exit 2
test "$4" = graphql && test "$8" = owner=example && test "${10}" = name=fruit || exit 3
test -z "${GH_TOKEN:-}" && test -z "${GITHUB_TOKEN:-}" || exit 4
echo lookup >> "$HOME/github-log"
cat "$HOME/github-response"
""")
    gh.chmod(0o700)
    return root


def profile(lab, device, root, *extra):
    return ("setup-global", "--personal-root", str(root), "--github-owner", "example",
            "--gh", str(lab.home / "gh"), "--device", device, *extra)


def prepare(case, folder="personal", *, apply=True, url=URL):
    x, c = setup_pair(case, url=url)
    root = clone(x.lab, folder)
    c.lab.repo = x.lab.repo
    x.lab.data = x.lab.config.parent / "plugins/data/agent-plugins" / ("3" * 64)
    x.lab.env["PLUGIN_DATA"] = str(x.lab.data)
    with x.lab.config.open("a") as output:
        for name in HOOKS:
            print(f'[hooks.state."zeta4g-pantry@zeta4g:hooks/hooks.json:{name}:0:0"]', file=output)
            print('trusted_hash = "fixture"\ntrusted_content_hash = "fixture"', file=output)
    clients = []
    for client in (x, c):
        lab = client.lab
        write_json(lab.policy, {"version": 2, "repositories": {}})
        if apply:
            lab.manage(*profile(lab, client.identity["device"], root), "--apply")
        clients.append(Registered(case, lab, client.identity["agent"], client.identity["device"]))
    return clients


def identify(lab, message, cwd=None):
    """Act as the model only when prompted. The hook itself must not call gh."""
    if "github.py" not in str(message):
        return message
    name = next(ENV[key] for key, cls in CLIENTS.items() if isinstance(lab, cls))
    done = subprocess.run(["python3", "-I", "-B", str(lab.plugin / "hooks/github.py")],
                          cwd=cwd or lab.repo, env=dict(lab.env, **{name: lab.sid}), text=True,
                          capture_output=True, timeout=6)
    if done.returncode:
        return {}
    return done.stdout


class Registered(Client):
    def submit(self, prompt="Fix the memory bug"):
        return identify(self.lab, super().submit(prompt))

    def post(self, ev, obj):
        return identify(self.lab, super().post(ev, obj))


    def envelope(self, op, args):
        return super().envelope(op, dict({"repository_binding": BINDING}, **args))

    def gate(self):
        lab = self.lab
        path = lab.home / ".agents/skills/pantry/scripts/pantry.py"
        return json.loads(subprocess.check_output([sys.executable, "-I", "-B", str(path), "status"],
                          cwd=lab.repo, env=dict(lab.env, CODEX_THREAD_ID=lab.sid), text=True))

    def lookup(self, **changes):
        event = super().envelope("brief", {"repository": KEY})
        return dict(event, tool_name="mcp__my-zeta4g__pantry_repository") | changes

    def response(self, **changes):
        return dict(version=1, mode="personal", repository=KEY, agent=self.identity["agent"],
                    project="alpha", binding=BINDING) | changes

    def resolve(self, prompt="Fix the memory bug"):
        self.lab.event("SessionStart", source="startup")
        notice = self.submit(prompt)
        self.case.assertIn("repository=" + KEY, str(notice))
        event = self.lookup()
        self.case.assertNotIn("Check account autosave", str(notice))
        self.case.assertEqual(self.lab.event("UserPromptSubmit", prompt=prompt), {})
        if self.x:
            self.case.assertEqual(self.gate()["scope"], "discovery")
        self.case.assertEqual(self.lab.event("PreToolUse", **event),
                              {} if self.x else {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                              "permissionDecision": "allow",
                              "permissionDecisionReason": "Verified account repository lookup."}})
        if self.x:
            rule = self.lab.event("PermissionRequest", **event)["hookSpecificOutput"]
            self.case.assertEqual(rule["decision"]["behavior"], "allow")
        message = self.post(event, self.response())
        self.case.assertIn("repository_binding=" + BINDING, message)
        self.case.assertIn("memory_brief", message)
        if self.x:
            report = self.gate()
            self.case.assertEqual(report["scope"], "personal", report)
            self.case.assertEqual(report["project"], "alpha")
            self.case.assertEqual(report["registration"], "account")
            self.case.assertNotIn("start_request_id", report)

        return message

    def work(self):
        notice = self.resolve()
        self.lab.checkpoint("begin", title="Repair memory", goal="Verify access", plan="Run tests")
        grant = dict(approval(self), repository_binding=BINDING)
        self.case.assertEqual((notice + self.call("brief", {}, grant)).count("Local work report"), 1)
        self.call("brief", CONTEXT, briefing())
