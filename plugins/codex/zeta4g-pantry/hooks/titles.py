"""Rename only the root thread identified by a real hook.

Default title_mode="replace" claims an unowned (e.g. host-generated) title once
while protecting explicit stage="protect" choices and any later user rename after
Pantry owns the title. title_mode="preserve" keeps any pre-existing title untouched.
"""

import json
import os
from pathlib import Path
import socket
import subprocess
import time
from types import SimpleNamespace

import away

from checkpoint import title
import prompts
from state import HOME, CODEX, ENV, digest, repository, trusted_executable
from transport import Unix, Stdio, RPCError

ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError, RPCError)


REFUSED = ("The title_cli executable is missing, owned by another user or writable by group or others. "
           "Reinstall Codex with umask 022 or choose a trusted executable.")


def connect(mode, left, executable):
    # npm's Codex entry point uses /usr/bin/env node. Homebrew and CI
    # install node beside the CLI rather than in /usr/bin.
    env = dict(ENV, PATH=ENV["PATH"] + os.pathsep + str(executable.parent))
    if mode == "daemon":
        r = subprocess.run(
            [executable, "app-server", "daemon", "version"],
            cwd=HOME,
            env=env,
            timeout=min(left(), 1.3),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            check=True,
        )
        socket_path = Path(json.loads(r.stdout)["socketPath"])
        if socket_path.parent != CODEX / "app-server-control":
            raise RPCError
        return Unix(socket_path, left())
    return Stdio([executable, "app-server", "--stdio"], left(), cwd=HOME, env=env)


def same_checkout(thread_cwd, ctx):
    if hasattr(ctx, "outside"):
        return thread_cwd == ctx.outside
    if thread_cwd == ctx.cwd:
        return True
    if not ctx.repo:
        return False
    repo, _ = repository(thread_cwd)
    return repo is not None and repo in {ctx.repo, ctx.primary}


def current(client, ctx):
    thread = client.call("thread/read", threadId=ctx.sid, includeTurns=False)["thread"]
    if (
        thread.get("id") != ctx.sid
        or thread.get("sessionId") != ctx.sid
        or thread.get("parentThreadId") is not None
        or thread.get("ephemeral") is not False
        or not same_checkout(Path(thread["cwd"]).resolve(), ctx)
        or "name" not in thread
    ):
        raise RPCError
    name = thread["name"]
    if name is not None and not isinstance(name, str):
        raise RPCError
    return name


def outside(ctx, policy, event):
    """Only name an empty root thread. Do not create a project binding or session."""
    match = away.named_title(policy, event.get("prompt"))
    if not match:
        return
    root, entry, candidate = match
    if entry.get("title_cli"):
        target = SimpleNamespace(root=root, outside=ctx.cwd, sid=ctx.sid, codex=entry["title_cli"],
                                 label=title(entry["label"]), title_mode="preserve")
        manage(target, {"title": {}}, candidate, initial=True)


def manage(ctx, d, requested, pivot=False, *, explicit=False, initial=False, keep_existing=False):
    t = d["title"]
    if not explicit and t.get("status") == "protected":
        return "protected"
    wanted = f"[{ctx.label}] {title(requested)}"
    if not ctx.codex:
        t.pop("refused", None)
        t["status"] = "manual"
        return "manual"
    try:
        executable = trusted_executable(ctx.codex, ctx.root, "codex")
    except ERRORS:
        t.update(status="manual", refused=True)
        return "manual"
    t.pop("refused", None)
    deadline = time.monotonic() + 3.3

    def left():
        delta = deadline - time.monotonic()
        if delta < 0.1:
            raise TimeoutError
        return delta

    sent = False
    modes = ("daemon", "stdio") if hasattr(socket, "SO_PEERCRED") else ("stdio",)
    for mode in modes:
        try:
            with connect(mode, left, executable) as client:
                info = client.initialize()
                if info.get("codexHome") != str(CODEX):
                    raise RPCError
                old = current(client, ctx)
                if not explicit:
                    if t.get("owned") and digest(old or "") != t["owned"]:
                        t.clear()
                        t.update(status="protected", reason="user_edit")
                        return "protected"
                    if not t.get("owned") and old and (keep_existing or ctx.title_mode == "preserve"):
                        t.clear()
                        t.update(status="protected", reason="existing")
                        return "protected"
                    if t.get("owned") and not pivot and t["owned"] != digest(wanted):
                        # The skill must explicitly identify a change of primary purpose.
                        t["status"] = "managed"
                        return "managed"
                    if old == wanted and t.get("owned") == digest(wanted):
                        t["status"] = "managed"
                        return "managed"
                    # No compare-and-swap. Narrow the race and fail closed on change.
                    if current(client, ctx) != old:
                        t.clear()
                        t.update(status="protected", reason="race")
                        return "protected"
                elif old == wanted and t.get("owned") == digest(wanted):
                    t["status"] = "managed"
                    return "managed"
                sent = True
                client.call("thread/name/set", threadId=ctx.sid, name=wanted)
                if current(client, ctx) != wanted:
                    raise RPCError
                t.clear()
                t.update(status="managed", owned=digest(wanted), via=mode)
                if initial:
                    t["initial"] = True
                return "managed"
        except (AttributeError, *ERRORS):
            if sent:
                break
    t["status"] = "manual"
    return "manual"


def intent(text):
    return prompts.dev_intent(text)


def survey(text):
    return prompts.lookup_title(text)
