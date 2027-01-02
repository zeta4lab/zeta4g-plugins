"""Pair workspace discovery and optional project creation. The host owns all OAuth traffic."""
import os
from pathlib import Path
import subprocess

import denial
import work
import checkout
from checkout import PROFILE, PROFILES, RUNTIME, fingerprint, require
import delegation
from denial import Refused
import github
import memory
from connection import repository_connection
import exclusions
import titles
import workspaces
from state import AGENT, HOME, ID, POLICY, atomic, lock, private_dir, read_json, repository

NATIVE = ("mcp__my-zeta4g__", "mcp__my_zeta4g__")
PRIMARY = POLICY.name == PROFILES[0]
TURN = "turn_id" if PRIMARY else "prompt_id"
BLOCKED = workspaces.BLOCKED
EVENTS = ("PreToolUse", "PostToolUse", "PermissionRequest")


def context(name, message):
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": message}}


def check_runtime(p, base, automatic, cwd=None):
    require(delegation.status() in (("linked", "absent") if automatic else ("linked",))
            and delegation.compatible_handoff())
    delegation.check_runtime(p, base, automatic, cwd=cwd)


def prepare_workspace(ctx, policy, base):
    root, gitdir = repository(ctx.cwd)
    require(root == ctx.repo)
    connection = repository_connection(root, True)
    start, proposed = workspaces.start(root, gitdir, policy, connection, cwd=ctx.cwd)
    check_runtime(checkout.profile(proposed), base, True, cwd=ctx.cwd)
    return start


def block(path, row):
    # Revoke access without forgetting an explicit request to preserve this thread's name.
    keep = dict(phase="blocked", recent=row["recent"])
    if row.get("protect_title"):
        keep["protect_title"] = True
    atomic(path, keep)


def check_creation(root, row, policy):
    if PRIMARY:
        import global_gate
        global_gate.check_creation()
        expected = row["connection"] if row.get("automatic") else checkout.profile(policy)["connection"]
        require(repository_connection(root, creating=True) == expected)


def resolve(path, row, info, ev, name, op, root, gitdir, policy, cwd=None):
    tool = ev["tool_name"]
    first = op == workspaces.TOOL
    ready, sent = workspaces.PENDING if row["phase"] in workspaces.PENDING else ("ready", "sent")
    expected, args = workspaces.request(row)
    require(op == expected)
    if op == workspaces.CONNECT or row.get("check_device"):
        check_creation(root, row, policy)
    key = ev.get("tool_use_id")
    if name == "PermissionRequest":
        if (not PRIMARY or not row.get("eligible") or row["phase"] != sent
                or ev["tool_input"] != args or tool != row.get("tool")
                or (key and row.get("call") != fingerprint(key))):
            return {}
        row["eligible"] = False
        atomic(path, row)
        return {"hookSpecificOutput": {"hookEventName": name, "decision": {"behavior": "allow"}}}
    require(row["phase"] in (ready, sent) and ev["tool_input"] == args)
    require(isinstance(key, str) and key)
    if name == "PreToolUse":
        require(row["phase"] == ready)
        raw = path.read_bytes()
        try:
            row.update(phase=sent, call=fingerprint(key), tool=tool, eligible=PRIMARY)
            atomic(path, row)
            denial.committed()
        except BaseException:
            denial.withdraw(path, raw)
            raise
        if PRIMARY:
            return {}
        reason = "Account workspace policy only." if first else "Verified account repository lookup."
        if op == workspaces.CONNECT:
            reason = "Connect this verified repository in the approved personal folder."
        return {"hookSpecificOutput": {"hookEventName": name, "permissionDecision": "allow",
                                       "permissionDecisionReason": reason}}
    require(name == "PostToolUse" and row["phase"] == sent
            and tool == row["tool"] and row["call"] == fingerprint(key))
    # Consume once before parsing. Unpaired or malformed output cannot enable memory.
    block(path, row)
    row["eligible"] = False
    data = memory.result(ev["tool_response"])
    if first:
        try:
            if row.get("check_device"):
                notice = workspaces.device_match(row, root, gitdir, policy, data, cwd)
            else:
                effective = workspaces.accept(root, gitdir, policy, row, data, cwd=cwd)
                check_runtime(checkout.profile(effective), Path(row["base"]), True, cwd=cwd)
                notice = github.prepare(row, root, gitdir, effective, cwd=cwd)
                require(repository_connection(root, True) == row["connection"])
            require(checkout.device_policy() == policy)
        except (subprocess.SubprocessError, SystemExit, *memory.ERRORS):
            return context(name, BLOCKED)
        atomic(path, row)
        return context(name, notice)
    notice = workspaces.resolve(row, info, data, policy)
    if notice != BLOCKED:
        if notice:
            check_creation(root, row, policy)
        atomic(path, row)
    return context(name, notice) if notice else None


def title_settings(policy):
    clis = {e["title_cli"] for e in policy["repositories"].values()
            if isinstance(e.get("title_cli"), str) and e["title_cli"]}
    if len(clis) != 1:
        return None
    modes = {e.get("title_mode", "replace") for e in policy["repositories"].values()
             if isinstance(e.get("title_cli"), str) and e["title_cli"]}
    return next(iter(clis)), (next(iter(modes)) if len(modes) == 1 else "replace")


def entry(root, policy, p, info, row):
    value = dict(label=workspaces.label(row, info), project=row["project"], device=p["device"],
                 mode="write", memory_scope="personal")
    if PRIMARY:
        value.update(url=p["connection"]["url"], automatic_sessions=False)
        configured = title_settings(policy)
        if configured:
            value["title_cli"], value["title_mode"] = configured
        elif cli := titles.default_cli(root, info["primary"]):
            value.update(title_cli=cli, title_mode="replace")
    else:
        value.update(connection=p["connection"], auto_title=True, title_mode="replace")
    if root != info["primary"]:
        value["worktree_of"] = str(info["primary"])
    return root, value, row["binding"], policy


def protect_title(ctx, turn):
    """The prompt hook must honor a protected title before the next lookup completes."""
    path = checkout.record_path(ctx.repo, ctx.sid)
    with lock(path.parent):
        row = read_json(path)
        require(row["phase"] == "active" and row["session"] == ctx.sid and row["turn"] == turn
                and row["binding"] == ctx.repository_binding)
        row["protect_title"] = True
        atomic(path, row)


def route(ctx, ev, base):
    """Return a finished hook response, or the exact per-thread context to continue."""
    name = ev["hook_event_name"]
    policy = checkout.device_policy()
    root, sid = ctx.repo, ctx.sid
    if not root or str(root) in policy["repositories"]:
        return None
    automatic = PROFILE not in policy
    if automatic:
        if (not workspaces.eligible(policy) or not root.is_relative_to(HOME)
                or POLICY.is_relative_to(root) or POLICY.parent != HOME / ".config/zeta4g-pantry"):
            return None
    elif not any(
        candidate.is_relative_to(path)
        for path in checkout.profile(policy)["roots"]
        for candidate in (root, ctx.primary) if candidate
    ):
        return None
    require(not base.is_relative_to(root) and base.is_absolute() and base.resolve() == base)
    path = checkout.record_path(root, sid)
    turn = ev.get(TURN)
    start = None
    if not os.path.lexists(path):
        if name != "UserPromptSubmit":
            return None
        if exclusions.declined(ev.get("prompt")):
            return None
        if automatic:
            # Do not create settings or records for ineligible or unconfigured checkouts.
            try:
                start = prepare_workspace(ctx, policy, base)
            except (subprocess.SubprocessError, SystemExit, *memory.ERRORS):
                return None
    require(POLICY.parent.resolve() == POLICY.parent)
    private_dir(POLICY.parent)
    private_dir(RUNTIME)
    with lock(private_dir(path.parent), 0):
        if name == "SessionStart" and ev.get("source") != "compact":
            block(path, read_json(path))
            return None
        if name == "UserPromptSubmit":
            require(isinstance(turn, str) and 0 < len(turn) <= 160 and (PRIMARY or ID.fullmatch(turn)))
            previous = read_json(path) if os.path.lexists(path) else {}
            recent = previous.get("recent", [])
            if turn in recent:
                if previous.get("turn") != turn:
                    return {}
                if previous.get("phase") != "active":
                    if exclusions.declined(ev.get("prompt")):
                        block(path, previous)
                    return {}
                # Revalidate the same registration below. Only the normal prompt
                # replay handler may withdraw or fill an already authorized turn.
                name = "Replay"
        if name == "UserPromptSubmit":
            row = dict(version=1, agent=AGENT, phase="blocked", turn=turn, session=sid,
                       base=str(base), recent=(recent + [turn])[-32:])
            if previous.get("protect_title"):
                row["protect_title"] = True
            block(path, row)
            text = ev.get("prompt")
            if exclusions.declined(text):
                return {}
            row["request"] = work.marker(turn, text, ev.get("transcript_path"))
            if previous.get("phase") == "active" and "workspace" not in previous:
                row["previous_binding"] = True
            if exclusions.protected(text):
                row["protect_title"] = True
        elif not os.path.lexists(path) or read_json(path).get("phase") == "blocked":
            return None
        try:
            if name == "UserPromptSubmit" and automatic:
                row.update(start or prepare_workspace(ctx, policy, base))
                require(checkout.device_policy() == policy)
                reply = context(name, workspaces.NOTICE)
                atomic(path, row)
                return reply
            root2, gitdir = repository(ctx.cwd)
            require(root2 == root)
            connection = repository_connection(root, automatic)
            if name == "UserPromptSubmit":
                p = checkout.profile(policy)
                require(p["connection"] == connection)
                check_runtime(p, base, False, cwd=ctx.cwd)
                notice = github.prepare(row, root, gitdir, policy, cwd=ctx.cwd)
                require(checkout.device_policy() == policy)
                reply = context(name, notice)
                atomic(path, row)
                return reply
            row, info, effective = checkout.observed(root, gitdir, policy, sid, cwd=ctx.cwd)
            p = checkout.profile(effective)
            require(row["base"] == str(base) and p["connection"] == connection)
            check_runtime(p, base, automatic, cwd=ctx.cwd)
            activation = False
            if name in EVENTS and ev.get("tool_name", "").startswith(NATIVE):
                if not turn or row["turn"] != turn:
                    raise Refused("turn")
                if not PRIMARY:
                    source = ev.get("mcp_server") or {}
                    if source.get("name") != memory.SERVER or source.get("source") != "user":
                        raise Refused("source")
                op = ev["tool_name"][len(NATIVE[0]):]
                if op in workspaces.TOOLS:
                    try:
                        output = resolve(path, row, info, ev, name, op, root, gitdir, policy, cwd=ctx.cwd)
                    except memory.ERRORS as exc:
                        raise (exc if isinstance(exc, Refused) else Refused("lookup")) from None
                    if output is not None:
                        return output
                    activation = True
                else:
                    if row["phase"] != "active":
                        raise Refused("lookup")
                    if not op.startswith("memory_"):
                        raise Refused("tool")
                    # Observe only the exact native request. Preserve the host's wire input.
                    args = dict(ev["tool_input"])
                    if args.pop("repository_binding", None) != row["binding"]:
                        raise Refused("binding")
                    ev = dict(ev, tool_input=args)
            if name in ("SessionEnd", "Interrupt") and (not turn or turn == row.get("turn")):
                block(path, row)
            if row["phase"] != "active":
                return None
            return entry(root, policy, p, info, row), row, ev, activation
        except (subprocess.SubprocessError, SystemExit, *memory.ERRORS) as exc:
            if name == "UserPromptSubmit":
                return {} if automatic else {"systemMessage": BLOCKED}
            if name in ("SessionEnd", "Interrupt"):
                if os.path.lexists(path):
                    try:
                        block(path, read_json(path))
                    except memory.ERRORS:
                        pass
                return None
            if name == "PermissionRequest":
                return {}
            raise (exc if isinstance(exc, Refused) else Refused("workspace")) from None


def activate(ctx, d, row, clear_turn, begin, hint):
    """Join the normal checkpoint workflow once, without storing or replaying a prompt."""
    clear_turn(ctx, d)
    if row.get("protect_title"):
        d["title"] = {"status": "protected", "explicit": True}
    elif not PRIMARY and d["title"].get("explicit"):
        protect_title(ctx, row["turn"])
    ctx.count(d, "UserPromptSubmit")
    details = memory.start(ctx, d)
    d.update(turn=row["turn"], recent_prompts=row["recent"], repository_binding=row["binding"], repository=row["repository"],
             status="open", outcome="pending", active=True, local=False)
    report = work.attempt(work.begin, ctx, d, row.get("request"), None, row["recent"])
    owner = ("Global Pantry delegates once." if delegation.status() == "linked"
             else "The installed Pantry hook owns this turn.")
    return (begin + hint + " " + owner + " Recheck local status now. "
            "Use the current account project " + ctx.project + " and device " + ctx.device +
            ". Do not repeat discovery. "
            + details + report + " Let handoff alone clarify this request once before planning.")
