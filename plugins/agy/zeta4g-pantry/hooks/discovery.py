"""Translate native invocation and tool receipts into the shared workspace checks."""
import json
import os
import subprocess

import checkout
from checkout import RUNTIME, require
import connection
import github
import memory
import exclusions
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
    if exclusions.declined(prompt):
        return {}
    if start is None:
        start, _ = workspaces.start(ctx.repo, gitdir, policy, configured(ctx), cwd=ctx.cwd)
    require(device_policy() == policy)
    row.update(start)
    if exclusions.protected(prompt):
        row["title"] = dict(status="protected", explicit=True)
    atomic(path, row)
    return workspaces.NOTICE


def observe(ctx, policy, gitdir):
    row, info, _ = checkout.observed(ctx.repo, gitdir, policy, ctx.sid, cwd=ctx.cwd)
    require(row.get("automatic") is True and row["connection"] == configured(ctx))
    return row, info


def entry(root, policy, profile, info, row):
    require(row["phase"] == "active")
    value = dict(label=workspaces.label(row, info), project=row["project"], device=profile["device"],
                 mode="write", memory_scope="personal", connection=profile["connection"],
                 auto_title=True, title_mode="replace")
    if root != info["primary"]:
        value.update(worktree_of=str(info["primary"]))
    return root, value, row["binding"], policy


def active(ctx, policy, row, info):
    return Context(dict(conversationId=ctx.sid, cwd=str(ctx.cwd)), resolved=entry(ctx.repo, policy, row, info, row))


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
        notice = github.prepare(row, ctx.repo, gitdir, effective, cwd=ctx.cwd)
        require(device_policy() == policy and configured(ctx) == row["connection"])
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
        if exclusions.declined(ev["lastUserInput"]):
            return None
        try:
            start, _ = workspaces.start(root, gitdir, policy, configured(ctx), cwd=ctx.cwd)
        except (subprocess.SubprocessError, *memory.ERRORS):
            return None
    private_dir(POLICY.parent)
    private_dir(RUNTIME)
    with lock(private_dir(path.parent), 0):
        previous = read_json(path) if os.path.lexists(path) else {}
        if first and not (previous.get("phase") == "active"
                          and previous.get("prompt") == digest(ev["lastUserInput"])
                          and (previous.get("child_pending") or previous["first_step"] == ev["initialNumSteps"])):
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
        if name == "Stop":
            row["child_pending"] = ev.get("fullyIdle") is False
            atomic(path, row)
        elif first and row.pop("child_pending", None):
            atomic(path, row)
        if call:
            server, op, args = call
            require(server == memory.SERVER and isinstance(args, dict)
                    and args.get("repository_binding") == row["binding"])
            call = server, op, {k: v for k, v in args.items() if k != "repository_binding"}
        return active(ctx, policy, row, info), row, call
