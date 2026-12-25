"""One metadata lookup per development prompt. The host owns all OAuth traffic."""
import os
from pathlib import Path
import re
import subprocess

import autosave
import checkout
from checkout import HEX, PROFILE, PROFILES, RUNTIME, fingerprint, require
import delegation
import github
import memory
import titles
from state import AGENT, ID, NAME, POLICY, atomic, lock, private_dir, read_json, repository

NATIVE = ("mcp__my-zeta4g__", "mcp__my_zeta4g__")
LOOKUP = "pantry_repository"
PRIMARY = POLICY.name == PROFILES[0]
TURN = "turn_id" if PRIMARY else "prompt_id"
BLOCKED = "No verified account repository for this turn. Keep work local."
EVENTS = ("PreToolUse", "PostToolUse", "PermissionRequest")


def prompt(row, ctx, policy, ev):
    text = ev.get("prompt")
    continuing = row.pop("continuing", False)
    if not isinstance(text, str) or not text.strip():
        return {}
    head = text.strip().splitlines()[0][:480]
    if (autosave.inspection(head) or re.search(
            r"(?i)^(?:/|\$|안녕|고마워|감사|thanks\b|hello\b)|[?？]\s*$|"
            r"(?:설명|질문|프롬프트.{0,12}(?:작성|다듬|최적화))|\b(?:explain|what|why|how)\b", head)
            or re.search(r"(?i)\b(?:local[- ]only|no memory|without memory|do not (?:use|access) memory)\b"
                         r"|로컬(?:에)?서?만|메모리.{0,8}(?:사용|조회).{0,5}(?:금지|말고|하지\s*마)", text)):
        return {}
    title = titles.intent(text)
    key = autosave.prompt_key(text, title, continuing)
    if not (title or key or re.search(
            r"(?i)^(?:please )?(?:review|resume|debug|implement|fix|refactor|test)\b"
            r"|(?:코드|개발|구현|버그|테스트|작업|변경사항).{0,22}(?:검토|개선|재개|해줘|수정|계속)", head[:240])):
        return {}
    root, gitdir = repository(ctx.cwd)
    require(root == ctx.root)
    proof, _, _ = github.verify(root, gitdir, policy)
    row.update(**proof, phase="ready", prompt=key)
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": (
        "Trusted personal workspace. For development only, check the global path gate if installed. "
        "Use native my-zeta4g pantry_repository once with repository=" + row["repository"] +
        ". This checks the account registration only. Wait for the paired hook before any memory or "
        "checkpoint call. If missing or rejected, keep work local. Do not repeat discovery.")}}


def resolve(path, row, info, ev, name):
    tool = ev["tool_name"]
    require(ev["tool_input"] == {"repository": row["repository"]})
    key = ev.get("tool_use_id")
    if name == "PermissionRequest":
        if not row.get("eligible"):
            return {}
        require(PRIMARY and row["phase"] == "sent" and row.pop("eligible", False)
                and tool == row["tool"] and (not key or row["call"] == fingerprint(key)))
        atomic(path, row)
        return {"hookSpecificOutput": {"hookEventName": name, "decision": {"behavior": "allow"}}}
    require(isinstance(key, str) and key)
    if name == "PreToolUse":
        require(row["phase"] == "ready")
        row.update(phase="sent", call=fingerprint(key), tool=tool, eligible=PRIMARY)
        atomic(path, row)
        if PRIMARY:
            return {}
        return {"hookSpecificOutput": {"hookEventName": name, "permissionDecision": "allow",
                                       "permissionDecisionReason": "Verified account repository lookup."}}
    require(name == "PostToolUse" and row["phase"] == "sent"
            and tool == row["tool"] and row["call"] == fingerprint(key))
    # Consume once before parsing. Unpaired or malformed output cannot enable memory.
    row.update(phase="blocked", eligible=False)
    atomic(path, row)
    data = memory.result(ev["tool_response"])
    require(set(data) == {"version", "agent", "mode", "repository", "binding", "project"}
            and type(data["version"]) is int and data["version"] == 1
            and data["agent"] == AGENT and data["mode"] == "personal"
            and data["repository"] == row["repository"])
    if data["project"] is None and data["binding"] is None:
        return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": BLOCKED}}
    require(HEX.fullmatch(data["binding"]) and NAME.fullmatch(data["project"])
            and info["project"] in (None, data["project"]))
    row.update(phase="active", binding=data["binding"], project=data["project"])
    atomic(path, row)
    return None


def entry(root, policy, info, row):
    p = checkout.profile(policy)
    value = dict(label=row["project"], project=row["project"], device=p["device"],
                 mode="write", memory_scope="personal")
    if PRIMARY:
        value.update(url=p["connection"]["url"], automatic_sessions=False)
    else:
        value.update(connection=p["connection"], auto_title=False)
    if root != info["primary"]:
        value["worktree_of"] = str(info["primary"])
    return root, value, row["binding"], policy


def route(ctx, ev, base):
    """Return a finished hook response, or the exact per-thread context to continue."""
    name = ev["hook_event_name"]
    policy = read_json(POLICY)
    root, sid = ctx.repo, ctx.sid
    if not root or PROFILE not in policy or str(root) in policy["repositories"]:
        return None
    p = checkout.profile(policy)
    if not any(root.is_relative_to(path) for path in p["roots"]):
        return None
    require(not base.is_relative_to(root) and base.is_absolute() and base.resolve() == base)
    path = checkout.record_path(root, sid)
    turn = ev.get(TURN)
    if name != "UserPromptSubmit" and not os.path.lexists(path):
        return None
    private_dir(RUNTIME)
    # Slow provider I/O for one session must not block a different checkout or client.
    with lock(private_dir(path.parent)):
        if name == "SessionStart" and ev.get("source") != "compact":
            atomic(path, dict(read_json(path), phase="blocked"))
            return None
        if name == "UserPromptSubmit":
            require(isinstance(turn, str) and 0 < len(turn) <= 160 and (PRIMARY or ID.fullmatch(turn)))
            previous = read_json(path) if os.path.lexists(path) else {}
            recent = previous.get("recent", [])
            if turn in recent:
                return {}
            row = dict(version=1, agent=AGENT, phase="blocked", turn=turn, session=sid,
                       base=str(base), recent=(recent + [turn])[-32:], continuing=previous.get("phase") == "active")
            atomic(path, row)
        elif not os.path.lexists(path):
            return None
        try:
            delegation.check_runtime(p, base)
            require(delegation.status() == "linked" and p["connection"] == memory.repository_connection(root))
            if name == "UserPromptSubmit":
                output = prompt(row, ctx, policy, ev)
                require(read_json(POLICY) == policy)
                atomic(path, row)
                return output
            if read_json(path).get("phase") == "blocked":
                return None
            root2, gitdir = repository(ctx.cwd)
            require(root2 == root)
            row, info = checkout.observed(root, gitdir, policy, sid)
            require(row["base"] == str(base))
            activation = False
            if name in EVENTS and ev.get("tool_name", "").startswith(NATIVE):
                require(turn and row["turn"] == turn)
                if not PRIMARY:
                    source = ev.get("mcp_server") or {}
                    require(source.get("name") == memory.SERVER and source.get("source") == "user")
                op = ev["tool_name"][len(NATIVE[0]):]
                if op == LOOKUP:
                    output = resolve(path, row, info, ev, name)
                    if output is not None:
                        return output
                    activation = True
                else:
                    require(row["phase"] == "active" and op.startswith("memory_"))
                    # Observe only the exact native request. Preserve the host's wire input.
                    args = dict(ev["tool_input"])
                    require(args.pop("repository_binding") == row["binding"])
                    ev = dict(ev, tool_input=args)
            if row["phase"] != "active":
                return None
            if name in ("SessionEnd", "Interrupt"):
                atomic(path, dict(row, phase="blocked"))
            return entry(root, policy, info, row), row, ev, activation
        except (subprocess.SubprocessError, SystemExit, *memory.ERRORS):
            if name == "UserPromptSubmit":
                return {"systemMessage": BLOCKED}
            raise PermissionError from None


def activate(ctx, d, row, clear_turn, begin, hint):
    """Join the normal checkpoint workflow once, without storing or replaying a prompt."""
    clear_turn(ctx, d)
    ctx.count(d, "UserPromptSubmit")
    details = memory.start(ctx, d)
    d.update(turn=row["turn"], repository_binding=row["binding"], status="open",
             outcome="pending", active=True, guided_turn=row["turn"])
    automatic = autosave.activate(ctx, d, row["prompt"], True)
    return (begin + hint + " Global Pantry delegates once. Recheck local status now. "
            "Use the current account project " + ctx.project + " and device " + ctx.device +
            ". Do not repeat discovery. "
            + details + automatic + " Let handoff alone clarify this request once before planning.")
