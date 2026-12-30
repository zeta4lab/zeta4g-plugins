"""Rename only the root thread identified by a real hook.

By default a host or user edit can be replaced at the next title update.
Use preserve for existing names and later edits, or protect one conversation.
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
import title_policy
from state import HOME, CODEX, ENV, digest, repository, trusted_executable
from transport import Unix, Stdio, RPCError

ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError, RPCError)


REFUSED = ("The title_cli executable is missing, owned by another user or writable by group or others. "
           "Reinstall Codex with umask 022 or choose a trusted executable.")


def default_cli(root, primary):
    """Discover a user or system installation without searching a checkout's PATH."""
    for path in (HOME / ".local/bin/codex", HOME / ".npm-global/bin/codex", HOME / ".codex/bin/codex",
                 Path("/opt/homebrew/bin/codex"), Path("/usr/local/bin/codex"), Path("/usr/bin/codex"),
                 Path("/home/linuxbrew/.linuxbrew/bin/codex"), Path("/Applications/Codex.app/Contents/Resources/codex")):
        if not os.path.lexists(path):
            continue
        try:
            for folder in (root, primary):
                trusted_executable(path, folder, "codex")
            for candidate in (path, path.resolve(strict=True)):
                if candidate.is_relative_to(HOME):
                    if repository(candidate.parent)[0]:
                        return None
                    for folder in candidate.parents:
                        if folder == HOME:
                            break
                        meta = folder.lstat()
                        if folder.is_symlink() or meta.st_uid != os.getuid() or meta.st_mode & 0o022:
                            return None
            return str(path)
        except ERRORS:
            return None
    return None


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
    """Use the named project's title policy without creating a binding or session."""
    match = away.named_title(policy, event.get("prompt"))
    if not match:
        return
    root, entry, candidate = match
    if entry.get("title_cli"):
        target = SimpleNamespace(root=root, outside=ctx.cwd, label_only=True, sid=ctx.sid, codex=entry["title_cli"],
                                 label=title(entry["label"]), title_mode=entry.get("title_mode", "replace"))
        manage(target, {"title": {}}, candidate, initial=True)


def manage(ctx, d, requested, pivot=False, *, explicit=False, initial=False):
    t = d["title"]
    if not explicit and title_policy.protected(ctx, t):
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
                    if getattr(ctx, "label_only", False) and old and old.startswith(f"[{ctx.label}] "):
                        return "managed"
                    title_policy.observe(ctx, t, old)
                    if title_policy.protected(ctx, t):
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
