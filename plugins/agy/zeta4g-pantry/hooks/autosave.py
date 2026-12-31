"""Default-on personal autosave with opt-out and shared local deduplication for Antigravity CLI.

Only the native MCP client sends requests. The ledger contains hashes, states
and timestamps only, sharing the same local namespace and receipt format across
local Pantry clients in the same user home.
"""

import json
import os
from pathlib import Path
import re
import time
from types import SimpleNamespace
import unicodedata
import uuid

from checkpoint import MEM_ID, SESSION, title
import artifacts
import memory
import prompts
import references
from state import (AGENT, POLICY, atomic, digest, lock, private_dir, read_json,
                   repository, worktree_stamp)

STORE = POLICY.parent / "autosave"
PREFIX = "pa-"
HEX = re.compile("[0-9a-f]{64}")
HINT = (" Personal autosave approved for verified work. Finish with memory=auto and one sanitized "
        "record. Add known PRs to record.refs and relevant paths to files. Use labels only. "
        "Wait for the checkpoint before starting a session or saving. "
        "Use only its exact native calls. Never auto-close.")
HOLD = "Personal autosave paused. Keep the checkpoint local and review status. Do not start another write."


def fingerprint(obj):
    return digest(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def normalized(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).lower()))


def consent_file(ctx):
    return STORE / ("agy-consent-" + digest(str(ctx.root)) + ".json")


def check_store(ctx):
    if STORE.is_relative_to(ctx.root) or STORE.resolve() != STORE or POLICY.parent.resolve() != POLICY.parent:
        raise PermissionError
    for path in (POLICY.parent, STORE):
        if os.path.lexists(path):
            private_dir(path)


def preference(ctx):
    check_store(ctx)
    path = consent_file(ctx)
    if not os.path.lexists(path):
        return None
    obj = read_json(path)
    if obj.get("version") != 1 or type(obj.get("disabled")) is not bool:
        raise ValueError
    if obj["disabled"]:
        if set(obj) != {"version", "disabled"}:
            raise ValueError
        return obj
    if set(obj) != {"version", "disabled", "binding", "approval"}:
        raise ValueError
    if not HEX.fullmatch(obj["binding"]) or not HEX.fullmatch(obj["approval"]):
        raise ValueError
    return obj


def main_checkout(ctx):
    return SimpleNamespace(**dict(vars(ctx), root=ctx.primary, primary=None, inherited=False))


def choice(ctx):
    row = preference(ctx)
    if row is None and getattr(ctx, "inherited", False):
        ctx = main_checkout(ctx)
        row = preference(ctx)
    return ctx, row


def connection_url(ctx):
    if not ctx.connection or not isinstance(ctx.connection.get("url"), str) or not ctx.connection["url"]:
        raise ValueError
    return ctx.connection["url"]


def binding_pin(ctx):
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        raise ValueError
    return fingerprint([POLICY.name, str(ctx.root), ctx.project, ctx.device, ctx.connection])


def grant(ctx):
    """Default ON for registered personal write checkouts unless explicitly disabled."""
    if getattr(ctx, "repository_binding", None):
        return None
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        return None
    ctx, row = choice(ctx)
    if row is not None and row["disabled"]:
        return None
    pin = binding_pin(ctx)
    if row is not None:
        if row["binding"] != pin:
            raise ValueError
        return row["approval"]
    return fingerprint(["default", pin])


def status(ctx):
    try:
        return "enabled" if grant(ctx) else "off"
    except memory.ERRORS:
        return "review"


def configure(ctx, args):
    if args.disable:
        root, _ = repository(Path.cwd())
        if not root:
            raise SystemExit("Start in the checkout whose personal autosave you want to disable.")
        target_ctx = SimpleNamespace(root=root)
        check_store(target_ctx)
        previous = preference(target_ctx)
        updated = dict(version=1, disabled=True)
        print("Disable personal autosave | this checkout")
    else:
        if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
            raise SystemExit("Personal autosave requires a registered personal write checkout.")
        target_ctx = ctx
        check_store(target_ctx)
        previous = preference(target_ctx)
        pin = binding_pin(target_ctx)
        if previous and not previous["disabled"] and previous["binding"] == pin:
            updated = previous
        else:
            updated = dict(version=1, disabled=False, binding=pin, approval=digest(uuid.uuid4().hex))
        print(f"Enable personal autosave | project {ctx.project} | this checkout")
    if updated == previous:
        print("No changes.")
        return
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing this checkout.")
        return
    with lock(private_dir(STORE)):
        if preference(target_ctx) != previous:
            raise SystemExit("Autosave preference changed. Preview again.")
        atomic(consent_file(target_ctx), updated)
    print("Personal autosave preference saved. Applies to new development prompts.")


def prompt_key(prompt, info):
    if not isinstance(prompt, str) or not prompt.strip():
        return ""
    if not prompts.saves(info) or info.opt_out_autosave or info.opt_out_memory:
        return ""
    return digest(normalized(prompt))


def enter(ctx, d, prompt, info):
    key = prompt_key(prompt, info)
    if not key or d.get("pending_save") or d.get("automatic_save"):
        return ""
    try:
        approval = grant(ctx)
        if not approval or not memory.allowed(ctx, d, "memory_projects", {}):
            return ""
    except memory.ERRORS:
        return " " + HOLD if info.dev else ""
    d["save_grant"] = approval
    d["prompt_hash"] = key
    return HINT


def open_turn(d):
    return (d.get("active") and not d.get("save_complete") and d.get("turn")
            and d["status"] == "open" and not d["memory"].get("closed"))


def current(ctx, d):
    if not open_turn(d):
        return False
    return bool(d.get("save_grant") and d["save_grant"] == grant(ctx))


def authorized(ctx, d):
    m = d["memory"]
    return (current(ctx, d) and m.get("access") is True and m.get("health") in ("read", "ready")
            and m.get("server_mode") == "personal" and m.get("project_write") is True)


def directory(ctx):
    check_store(ctx)
    namespace = fingerprint(["personal", connection_url(ctx), ctx.project])
    return private_dir(private_dir(STORE) / namespace)


def keys(record, stamp, prompt_hash):
    return [fingerprint(["body", normalized(record["content"])]),
            fingerprint(["work", stamp, record["type"], normalized(record["title"])]),
            fingerprint(["task", stamp, prompt_hash])]


def receipt(folder, key):
    if not HEX.fullmatch(key):
        raise ValueError
    path = folder / (key + ".json")
    if not os.path.lexists(path):
        return None
    row = read_json(path)
    if (row.get("state") not in ("reserved", "sent", "verified")
            or type(row.get("time")) is not int or not HEX.fullmatch(row.get("owner", ""))):
        raise ValueError
    return row


def record_state(folder, intent, state):
    row = dict(owner=intent["owner"], state=state, time=int(time.time()))
    for key in intent["keys"]:
        atomic(folder / (key + ".json"), row)


def reserve(ctx, intent):
    folder = directory(ctx)
    with lock(folder):
        for key in intent["keys"]:
            row = receipt(folder, key)
            if not row:
                continue
            if row["state"] == "verified":
                return "duplicate"
            if row["state"] == "sent":
                return "unconfirmed"
            if time.time() - row["time"] < 900:
                return "busy"
        record_state(folder, intent, "reserved")
    return "reserved"


def transition(ctx, intent, expected, target=None):
    folder = directory(ctx)
    with lock(folder):
        for key in intent["keys"]:
            row = receipt(folder, key)
            if target == "release":
                if row and row["owner"] == intent["owner"] and row["state"] == expected:
                    (folder / (key + ".json")).unlink()
            elif not row or row["owner"] != intent["owner"]:
                raise PermissionError
            elif row["state"] != expected and not (target == "verified" and row["state"] == "verified"):
                raise PermissionError
        if target and target != "release":
            record_state(folder, intent, target)


def abandon(ctx, d, *, confirmed_unsent=False):
    intent = d.get("automatic_save")
    if intent and (not intent.get("sent") or confirmed_unsent):
        transition(ctx, intent, "sent" if intent.get("sent") else "reserved", "release")
        d.pop("automatic_save")
    for field in ("save_grant", "prompt_hash", "save_seen", "save_complete"):
        d.pop(field, None)


def instruction(ctx, d):
    intent = d["automatic_save"]
    m = d["memory"]
    if intent.get("sent"):
        pending = d.get("pending_save", {})
        if pending.get("id"):
            refs = (" Include the same refs as memory_save and check matched_refs."
                    if intent.get("has_refs") and m.get("personal_references") is True else "")
            return f"Now call memory_get for project={ctx.project} id={pending['id']}.{refs} Verify the original session."
        return HOLD
    if intent.get("starting"):
        return HOLD
    if not m.get("id"):
        return (f"Call native memory_session_start once for project={ctx.project} agent={AGENT} "
                f"device={ctx.device} request_id={m['request']}. Wait for its receipt.")
    fields = references.save_fields(intent)
    return (f"Now call native memory_save once with the {fields} and "
            f"project={ctx.project} scope=personal agent={AGENT} device={ctx.device} "
            f"session_id={m['id']} request_id={intent['request']}. No other fields.")


def replay(ctx, d, record):
    record = references.for_save(ctx, d, record)
    intent = d.get("automatic_save")
    if intent:
        if intent["record"] == fingerprint(record) and reviewed(ctx, d):
            return references.instructions(instruction(ctx, d), record, intent)
        return HOLD
    if (d.get("save_complete") == fingerprint(record) and d.get("review_stamp")
            and d["review_stamp"] == worktree_stamp(ctx) and d["checks"].get("stage") == "finish"):
        return "Personal autosave skipped. Already verified. No new session or save."
    return HOLD


def prepare(ctx, d, record):
    checks = d["checks"]
    m = d["memory"]
    stamp = d.get("review_stamp")
    if (not stamp or not checks.get("begun") or not authorized(ctx, d) or d.get("save_complete")
            or d.get("pending_save") or m.get("written")
            or not (SESSION.fullmatch(m.get("id", "")) or re.fullmatch(r"zp-[0-9a-f]{32}", m.get("request", "")))
            or d.get("prompt_hash") in (digest(normalized(record[k])) for k in ("title", "content"))):
        raise PermissionError
    record = references.for_save(ctx, d, record)
    intent = dict(keys=keys(record, stamp, d["prompt_hash"]), owner=digest(uuid.uuid4().hex),
                  record=fingerprint(record), request=PREFIX + uuid.uuid4().hex, stamp=stamp)
    if intent["keys"][0] in d.get("save_seen", []):
        result = "duplicate"
    else:
        result = reserve(ctx, intent)
    if result == "duplicate":
        d["save_complete"] = intent["record"]
        checks["memory"] = "unchanged"
        d["note"]["why"] = "A matching personal record was already verified."
        return "Personal autosave skipped. Already verified. No new session or save."
    if result == "busy":
        checks["memory"] = "unchanged"
        d["note"]["why"] = "Another client reserved this outcome. No additional write from this thread."
        return ("Personal autosave skipped. Another client reserved this outcome. "
                "Verification is still pending there. Do not save separately.")
    if result == "unconfirmed":
        raise PermissionError
    references.plan(intent, record, m, fingerprint)
    d["automatic_save"] = intent
    return references.instructions(instruction(ctx, d), record, intent)


def paused(ctx, d):
    """Name a missing step when a finish reserved nothing. Every other cause keeps the general hold."""
    m = d["memory"]
    if d.get("pending_save") or d.get("automatic_save") or m.get("closed") or d["status"] != "open":
        return HOLD
    if not (d.get("save_grant")):
        return ("Personal autosave paused. This request did not open autosave, so no save was reserved. "
                "Keep the checkpoint local.")
    # Access starts as manual on every request. Any other state was already checked and refused.
    if m.get("health") != "manual":
        return HOLD
    if m.get("access") is not True:
        step = "Call memory_projects, then memory_context"
    elif authorized(ctx, dict(d, memory=dict(m, health="read"))):
        step = "Call memory_context"
    else:
        return HOLD
    return (f"Personal autosave paused. No save was reserved. {step} for project={ctx.project} shared=false. "
            "Then send the same finish again.")


def reviewed(ctx, d):
    intent = d["automatic_save"]
    checks = d["checks"]
    return (authorized(ctx, d) and d.get("active") and checks.get("stage") == "finish"
            and checks.get("met") is True and checks.get("reviewed") is True
            and checks.get("verification") == "passed" and checks.get("memory") == "auto"
            and intent["stamp"] == d.get("review_stamp") == worktree_stamp(ctx))


def matches(ctx, d, op, args):
    if not current(ctx, d):
        return False
    intent = d.get("automatic_save")
    if not intent or not reviewed(ctx, d):
        return False
    if op == "memory_get":
        mid = d.get("pending_save", {}).get("id")
        return bool(intent.get("sent") and mid and args.get("id") == mid and args.get("project") == ctx.project
                    and not set(args) - {"project", "id", "refs"}
                    and ("refs" not in args or artifacts.reference_read_allowed(ctx, d, args)))
    author = dict(project=ctx.project, agent=AGENT, device=ctx.device)
    if op == "memory_session_start":
        return args == dict(author, request_id=d["memory"].get("request"))
    if op == "memory_save":
        record = {key: args[key] for key in ("type", "title", "content", "refs") if key in args}
        return (args == dict(author, **record, session_id=d["memory"].get("id"),
                             request_id=intent["request"], scope="personal")
                and references.matches(intent, record, d["memory"], fingerprint))
    return False


def pre(ctx, d, op, args):
    intent = d.get("automatic_save")
    if (op in memory.STORES and not intent and ctx.requires_mode and ctx.memory_scope == "personal"
            and re.fullmatch(PREFIX + "[0-9a-f]{32}", args.get("request_id", ""))):
        raise PermissionError
    if intent and op in memory.WRITE:
        if intent.get("sent") or not matches(ctx, d, op, args):
            raise PermissionError
        if op == "memory_session_start":
            if intent.get("starting"):
                raise PermissionError
            transition(ctx, intent, "reserved")
            intent["starting"] = True
        else:
            transition(ctx, intent, "reserved", "sent")
            intent["sent"] = True
        return True
    return False


def observe(ctx, d, op, args, reply):
    intent = d.get("automatic_save")
    m = d["memory"]
    if (op == "memory_get" and current(ctx, d) and m.get("server_mode") == "personal"
            and m.get("access") and memory.allowed(ctx, d, op, args)):
        record = memory.result(reply)["memory"]
        if (record.get("scope") == "personal" and record.get("project") == ctx.project
                and record.get("status") == "active" and record.get("id") == args.get("id")
                and isinstance(record.get("content"), str)):
            seen = d.setdefault("save_seen", [])
            d["save_seen"] = (seen + [fingerprint(["body", normalized(record["content"])])])[-100:]
    if not intent:
        return None
    if (op == "memory_session_start" and intent.get("starting") and m.get("id")
            and SESSION.fullmatch(m["id"]) and m.get("health") == "ready"):
        intent.pop("starting")
        return instruction(ctx, d) if reviewed(ctx, d) else HOLD
    if op == "memory_save" and intent.get("sent"):
        return instruction(ctx, d) if reviewed(ctx, d) else HOLD
    if (op == "memory_get" and intent.get("sent") and not d.get("pending_save")
            and m.get("verified") == args.get("id") and MEM_ID.fullmatch(m["verified"])
            and m.get("last_save", {}).get("key") == digest(intent["request"])):
        transition(ctx, intent, "sent", "verified")
        d.pop("automatic_save")
        d["save_complete"] = intent["record"]
        notice = references.confirmation(d, intent)
        if (d["checks"].get("stage") == "finish" and d["checks"].get("memory") == "auto"
                and intent["stamp"] == d.get("review_stamp") == worktree_stamp(ctx)):
            d["checks"]["memory"] = m["verified"]
            return "Personal autosave verified with memory_get. Finish recorded. Do not save again." + notice
        return "Original personal write verified. Review the current work separately." + notice
    return None
