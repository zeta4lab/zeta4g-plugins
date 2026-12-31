"""Translate native invocation and tool receipts into the shared workspace checks."""
import json
import os
import subprocess
from types import SimpleNamespace

import checkout
from checkout import RUNTIME, require
import connection
import github
import memory
import prompts
from state import (AGENT, AGY, HOME, POLICY, Context, atomic, check_installation_files, device_policy,
                   digest, forget_turn, lock, private_dir, read_json, repository)
import titles
import workspaces


def configured(ctx, *, creating=False):
    require(titles.installed() and AGY.resolve() == AGY and not AGY.is_relative_to(ctx.repo))
    check_installation_files(AGY / "plugins/zeta4g-pantry")
    names = {workspaces.TOOL, workspaces.LOOKUP, "memory_projects", "memory_context", "memory_search", "memory_get"}
    if creating:
        names.add(workspaces.CONNECT)
    pin = connection.configured(ctx.repo, "", "write", ctx.cwd, required=names)
    require(pin["transport"] == "oauth")
    if ctx.primary:
        require(not AGY.is_relative_to(ctx.primary)
                and connection.configured(ctx.primary, "", "write") == pin)
    return pin


def block(path, row):
    keep = dict(phase="blocked", recent=row["recent"])
    if row.get("title", {}).get("explicit"):
        keep["title"] = row["title"]
    atomic(path, keep)


def begin(ctx, ev, policy, gitdir, path, previous, start):
    prompt, step = ev["lastUserInput"], ev["initialNumSteps"]
    require(type(step) is int and step >= 0 and isinstance(prompt, str))
    key = digest(prompt)
    turn = digest(json.dumps([ctx.sid, step, key]))
    recent = previous.get("recent", [])
    if turn in recent:
        return {}
    forget_turn(ctx.sid)
    row = dict(version=1, agent=AGENT, session=ctx.sid, prompt=key, turn=turn,
               first_step=step, recent=(recent + [turn])[-32:])
    if previous.get("title", {}).get("explicit"):
        row["title"] = previous["title"]
    if previous:
        block(path, row)
    info = prompts.classify(prompt, continuing=previous.get("phase") == "active")
    if not prompts.saves(info) or info.opt_out_memory:
        return {}
    if start is None:
        start, _ = workspaces.start(ctx.repo, gitdir, policy, configured(ctx), cwd=ctx.cwd)
    require(device_policy() == policy)
    row.update(start)
    if info.opt_out_title:
        row["title"] = dict(status="protected", explicit=True)
    elif not previous:
        # The interactive CLI accepts a title at conversation creation, before
        # any account selector or project label can be trusted.
        target = SimpleNamespace(sid=ctx.sid, label=None, auto_title=True, title_mode="replace")
        titles.initial(target, row, info.title, ev)
    atomic(path, row)
    return workspaces.NOTICE + prompts.advice_hint(info)


def observe(ctx, policy, gitdir):
    row, info, _ = checkout.observed(ctx.repo, gitdir, policy, ctx.sid, cwd=ctx.cwd)
    require(row.get("automatic") is True and row["connection"] == configured(ctx))
    return row, info


def active(ctx, policy, row, info):
    require(row["phase"] == "active")
    entry = dict(label=workspaces.label(row, info), project=row["project"], device=row["device"],
                 mode="write", memory_scope="personal", connection=row["connection"],
                 auto_title=True, title_mode="replace")
    if ctx.repo != info["primary"]:
        entry.update(worktree_of=str(info["primary"]))
    return Context(dict(conversationId=ctx.sid, cwd=str(ctx.cwd)),
                   resolved=(ctx.repo, entry, row["binding"], policy))


def title_context(ctx):
    """Recover only the current verified conversation for the installed title helper."""
    root, gitdir = repository(ctx.cwd)
    require(root == ctx.repo)
    policy = device_policy()
    path = checkout.record_path(root, ctx.sid)
    if not os.path.lexists(path):
        return ctx
    with lock(path.parent):
        row, info = observe(ctx, policy, gitdir)
        return active(ctx, policy, row, info)


def paired(ctx, ev, call, receipt, path, row, info, gitdir, policy):
    op, args = workspaces.request(row)
    require(call == (memory.SERVER, op, args))
    ready, sent = workspaces.PENDING if op == workspaces.TOOL else ("ready", "sent")
    key, signature = receipt(ev)
    if ev["hookEventName"] == "PreToolUse":
        require(row["phase"] == ready)
        row.update(phase=sent, call=key, signature=signature)
        atomic(path, row)
        return {"decision": "allow"}
    require(ev["hookEventName"] == "PostToolUse" and row["phase"] == sent
            and row.pop("call") == key and row.pop("signature") == signature)
    block(path, row)
    require(not ev.get("error"))
    data = memory.result(ev["result"])
    if op == workspaces.TOOL:
        effective = workspaces.accept(ctx.repo, gitdir, policy, row, data, cwd=ctx.cwd)
        proof, _, _ = github.verify(ctx.repo, gitdir, effective, cwd=ctx.cwd)
        require(device_policy() == policy and configured(ctx) == row["connection"])
        row.update(proof)
        notice = ("Use native my-zeta4g pantry_repository once with repository=" + row["repository"]
                  + " workspace=" + row["workspace"] + ". Wait for the paired hook before using memory.")
    else:
        notice = workspaces.resolve(row, info, data, policy)
        if notice and row.get("connecting"):
            require(configured(ctx, creating=True) == row["connection"])
    if notice != workspaces.BLOCKED:
        if notice:
            row["notice"] = notice
        atomic(path, row)
    return {}


def route(ctx, ev, call, receipt):
    """Return a native decision, one pending notice, or a verified context and call."""
    policy = device_policy()
    if (not workspaces.eligible(policy) or not ctx.repo.is_relative_to(HOME)
            or str(ctx.repo) in policy["repositories"] or POLICY.is_relative_to(ctx.repo)):
        return None
    name = ev["hookEventName"]
    path = checkout.record_path(ctx.repo, ctx.sid)
    first = name == "PreInvocation" and ev.get("invocationNum") == 0
    if not os.path.lexists(path) and not first:
        return None
    root, gitdir = repository(ctx.cwd)
    require(root == ctx.repo)
    start = None
    if not os.path.lexists(path):
        # Do not create discovery state for chats, unsafe paths or unconfigured installations.
        info = prompts.classify(ev["lastUserInput"])
        if not prompts.saves(info) or info.opt_out_memory:
            return None
        try:
            start, _ = workspaces.start(root, gitdir, policy, configured(ctx), cwd=ctx.cwd)
        except (subprocess.SubprocessError, *memory.ERRORS):
            return None
    private_dir(POLICY.parent)
    private_dir(RUNTIME)
    with lock(private_dir(path.parent)):
        previous = read_json(path) if os.path.lexists(path) else {}
        if first:
            return begin(ctx, ev, policy, gitdir, path, previous, start)
        if previous.get("phase") == "blocked":
            return None
        row, info = observe(ctx, policy, gitdir)
        require(row["prompt"] == digest(ev["lastUserInput"]))
        if name in ("PreToolUse", "PostToolUse"):
            require(type(ev.get("stepIdx")) is int and ev["stepIdx"] >= row["first_step"])
        if call and call[1] in workspaces.TOOLS:
            return paired(ctx, ev, call, receipt, path, row, info, gitdir, policy)
        if row["phase"] != "active":
            if name == "PreInvocation" and "notice" in row:
                notice = row.pop("notice")
                atomic(path, row)
                return notice
            return None
        if call:
            server, op, args = call
            require(server == memory.SERVER and isinstance(args, dict)
                    and args.get("repository_binding") == row["binding"])
            call = server, op, {k: v for k, v in args.items() if k != "repository_binding"}
        return active(ctx, policy, row, info), row, call
