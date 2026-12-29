"""Explicit manual closure for an ended or long-idle session of this client and binding."""

import time

from checkpoint import SESSION
from state import ID, atomic, lock, read_json

PUBLIC_SUMMARY = {
    "complete": "Work complete.",
    "blocked": "Work blocked.",
    "interrupted": "Work interrupted.",
    "idle": "Session ended.",
    "pending": "Work pending.",
}
IDLE_SECONDS = 7 * 86400
ERRORS = OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError


def eligible(ctx, record, owner):
    if (record.get("version") != 1 or record.get("scope") != ctx.scope
            or record.get("session") != owner or record.get("memory_scope", "personal") != ctx.memory_scope
            or record.get("policy_version", 2) != getattr(ctx, "policy_version", 2)
            or record.get("pending_save") or record.get("automatic_save")):
        return
    for row in record.get("close_queue", []):
        yield row, None
    if record.get("status") == "ended":
        yield record, None
        return
    # No SessionEnd was observed. Never infer consent from elapsed time.
    updated = record.get("updated")
    if (owner != ctx.sid and ctx.requires_mode and type(updated) is int
            and 0 < updated <= time.time() - IDLE_SECONDS
            and record.get("status") in ("open", "interrupted") and record.get("active") is False
            and not record.get("inflight") and not record.get("save_calls")
            and not record["memory"].get("written") and not record["memory"].get("start_pending")):
        yield record, updated


def entries(ctx, record, owner):
    for row, idle in eligible(ctx, record, owner):
        mem = row["memory"]
        sid = mem.get("id")
        if sid and SESSION.fullmatch(sid) and not mem.get("closed"):
            choice = dict(session_id=sid, owner=owner,
                          summary=PUBLIC_SUMMARY.get(row.get("outcome"), PUBLIC_SUMMARY["pending"]))
            if idle is not None:
                choice["idle_since"] = idle
            yield choice, row


def available(ctx):
    return not getattr(ctx, "auto", False) and ctx.mode == "write" and ctx.memory_scope != "local"


def candidates(ctx, d):
    if not available(ctx):
        return
    for choice, _ in entries(ctx, d, ctx.sid):
        yield choice
    for directory in ctx.bucket.iterdir():
        if directory == ctx.directory or directory.is_symlink() or not ID.fullmatch(directory.name):
            continue
        try:
            old = read_json(directory / "state.json")
            for choice, _ in entries(ctx, old, directory.name):
                if choice["session_id"] != d["memory"].get("id"):
                    yield choice
        except ERRORS:
            continue


def status(ctx, d):
    result = dict(manual_closures=0, ended=[], stale=[])
    for choice in candidates(ctx, d):
        result["manual_closures"] += 1
        rows = result["stale" if "idle_since" in choice else "ended"]
        if len(rows) < 10:
            rows.append({k: v for k, v in choice.items() if k != "owner"})
    return result


def select(ctx, d, sid):
    d.pop("selected_close", None)
    if not available(ctx):
        return "Manual closure is not available. Use the original registered write checkout."
    matches = [choice for choice in candidates(ctx, d) if choice["session_id"] == sid]
    if len(matches) == 1 and d.get("turn") and not d.get("pending_save") and not d.get("automatic_save"):
        selected, = matches
        d["selected_close"] = selected
        return f"Selected {sid} for this turn. Use the fixed summary exactly as shown. {selected['summary']}"
    return "No matching ended or idle manual session. Do not send a close request."


def check(ctx, d, *, confirm=False):
    """Recheck the original state under its lock at dispatch and on a matching receipt."""
    selected = d["selected_close"]
    owner = selected["owner"]

    def visit(record):
        for choice, row in entries(ctx, record, owner):
            if choice == selected:
                if confirm:
                    if row is record:
                        record["memory"].update(closed=True, health="closed")
                    else:
                        record["close_queue"].remove(row)
                return
        raise ValueError

    if owner == ctx.sid:
        visit(d)
    else:
        if not ID.fullmatch(owner) or selected["session_id"] == d["memory"].get("id"):
            raise ValueError
        directory = ctx.bucket / owner
        with lock(directory):
            path = directory / "state.json"
            old = read_json(path)
            visit(old)
            if confirm:
                atomic(path, old)
    if confirm:
        d.pop("selected_close")


def matches(ctx, d, args):
    try:
        selected = d["selected_close"]
        if args.get("session_id") != selected["session_id"] or args.get("summary") != selected["summary"]:
            return False
        check(ctx, d)
        return True
    except ERRORS:
        return False
