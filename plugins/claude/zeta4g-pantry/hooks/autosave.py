"""Account consent and optional checkout grants for both native Pantry clients.

Keep this module identical in both standalone packages. Only the native MCP
client sends requests. The ledger contains hashes, states and timestamps only.
"""
import os
from pathlib import Path
import re
import signal
import time
from types import SimpleNamespace
from urllib.parse import urlsplit
import uuid

import account
from account import fingerprint, normalized
import delegation
import artifacts
import denial
import memory
import prompts
import references
from checkpoint import MEM_ID, SESSION, title
from state import (AGENT, HOME, POLICY, atomic, atomic_bytes, digest, lock, private_dir, read_json,
                   repository, worktree_stamp)


STORE = POLICY.parent / "autosave"
PROFILES = ("policy.json", "claude-policy.json")
PREFIX = "pa-"
HEX = account.HEX
DISCOVER = (" Check account autosave with native memory_projects once. Wait for the hook's current "
            "approval before using memory=auto. Never change account settings from a tool.")
HINT = (" Personal autosave approved for verified work. Finish with memory=auto and one sanitized "
        "record. Add known PRs to record.refs and relevant paths to files. Use labels only. "
        "Wait for the checkpoint before starting a session or saving. "
        "Use only its exact native calls. Never auto-close.")
HOLD = "Personal autosave paused. Keep the checkpoint local and review status. Do not start another write."


def consent_file(ctx):
    return STORE / ("consent-" + digest(str(ctx.root)) + ".json")


def check_store(ctx):
    if STORE.is_relative_to(ctx.root) or STORE.resolve() != STORE or POLICY.parent.resolve() != POLICY.parent:
        raise PermissionError
    for path in (POLICY.parent, STORE):
        if os.path.lexists(path):
            private_dir(path)


def grants(ctx):
    check_store(ctx)
    path = consent_file(ctx)
    if not os.path.lexists(path):
        return {}
    obj = read_json(path)
    if obj.get("version") != 1 or not isinstance(obj.get("profiles"), dict):
        raise ValueError
    for name, pair in obj["profiles"].items():
        if name in PROFILES and pair is None:  # Explicit checkout opt-out, including inherited approval.
            continue
        if (name not in PROFILES or not isinstance(pair, dict) or set(pair) != {"binding", "approval"}
                or not HEX.fullmatch(pair["binding"]) or not HEX.fullmatch(pair["approval"])):
            raise ValueError
    return obj["profiles"]


def profile(ctx, name):
    from checkout import device_policy, registration
    policy = device_policy() if name == POLICY.name else read_json(POLICY.with_name(name))
    if getattr(ctx, "account_entry", None):
        if name != POLICY.name or str(ctx.root) in policy["repositories"]:
            raise PermissionError
        entry = ctx.account_entry
    else:
        entry = registration(policy, ctx.root, ctx.primary)
        if entry is None:
            raise PermissionError
    if (policy.get("version") != 2 or "memory_scope" in policy or entry.get("mode") != "write"
            or entry.get("memory_scope") != "personal" or entry.get("automatic_sessions", False) is not False
            or entry.get("project") != ctx.project or not entry.get("device")):
        raise ValueError
    endpoint = entry.get("url") if name == "policy.json" else entry["connection"]["url"]
    if not isinstance(endpoint, str) or not endpoint:
        raise ValueError
    binding = [name, str(ctx.root), entry]
    if entry.get("bridge"):
        if name != POLICY.name:
            raise ValueError
        binding.append(ctx.subject_hash)
    return entry, endpoint, fingerprint(binding)


def configure(ctx, args):
    """Review the named profiles together without altering either host's policy."""
    delegation.check_installation()
    if args.account:
        if args.apply or args.both:
            raise SystemExit("--account only shows the trusted sign-in link. Use it without --apply or --both.")
        if not oauth_endpoint(ctx):
            raise SystemExit("Use a registered personal OAuth write checkout.")
        print("Open this link in your browser and check the expected account and issuer before saving.")
        print(urlsplit(connection_url(ctx))._replace(path="/oauth/personal-autosave").geturl())
        return
    if not args.enable:
        # Revocation must also work after policy removal or OAuth drift.
        root, _ = repository(Path.cwd())
        if not root:
            raise SystemExit("Start in the checkout whose approval you want to revoke.")
        ctx = SimpleNamespace(root=root)
    elif delegation.status() not in ("linked", "absent"):
        raise SystemExit("Review the existing global skill before enabling personal autosave.")
    names = PROFILES if args.both else (POLICY.name,)
    if args.both and POLICY.parent != HOME / ".config/zeta4g-pantry":
        raise SystemExit("Use both default profiles in the same user home.")

    def proposal():
        current = grants(ctx)
        pins = {}
        if args.enable:
            rows = [profile(ctx, name) for name in names]
            if oauth_endpoint(ctx) and os.path.lexists(account_marker(ctx)):
                raise SystemExit("This server requires account approval. Review --account or remove a local "
                                 "opt-out with --inherit. A new checkout grant cannot override it.")
            if args.both:
                url = urlsplit(rows[0][1])
                if (url.scheme != "https" or url.path != "/oauth/mcp" or rows[0][1] != rows[1][1]
                        or rows[0][0].get("bridge") or rows[1][0]["connection"].get("transport") != "oauth"
                        or rows[0][0]["device"] == rows[1][0]["device"]):
                    raise SystemExit("Both profiles require the same user OAuth endpoint and distinct devices.")
            pins = {name: row[2] for name, row in zip(names, rows)}
        return current, pins

    try:
        previous, bindings = proposal()
    except memory.ERRORS:
        raise SystemExit("Check the selected version 2 personal write registrations and private permissions.")
    action = "Enable locally" if args.enable else "Disable" if args.disable else "Inherit account"
    target = f"project {ctx.project} | " if args.enable else ""
    print(f"{action} personal autosave | {target}this checkout | {', '.join(names)}")
    if args.enable:
        print("Only for one owner. Allow verified, sanitized decisions, fixes, findings, procedures and "
              "handoffs without per-record review. Includes scoped recall, session start if needed, "
              "one personal save with references (including absolute file paths) and readback. "
              "No automatic session end or shared writes.")
    updated = previous.copy()
    for name in names:
        if args.disable:
            updated[name] = None
        elif args.inherit:
            updated.pop(name, None)
        elif (previous.get(name) or {}).get("binding") != bindings[name]:
            updated[name] = dict(binding=bindings[name], approval=digest(uuid.uuid4().hex))
    if updated == previous:
        print("No changes.")
        return
    if not args.apply:
        print("Preview only. Repeat with --apply after explicit checkout and profile approval.")
        return
    with lock(private_dir(STORE)):
        if proposal() != (previous, bindings):
            raise SystemExit("Consent or registration changed. Preview again.")
        atomic(consent_file(ctx), dict(version=1, profiles=updated))
    print("Personal autosave preference saved. Applies to new development prompts.")


def main_checkout(ctx):
    """The registered main checkout as its own context. Its approvals keep their original binding."""
    return SimpleNamespace(**dict(vars(ctx), root=ctx.primary, primary=None, inherited=False))


def choice(ctx):
    """This checkout's local choice, or the main checkout's for a worktree that follows it."""
    profiles = grants(ctx)
    if getattr(ctx, "inherited", False) and POLICY.name not in profiles:
        ctx = main_checkout(ctx)
        profiles = grants(ctx)
    return ctx, profiles


def grant(ctx):
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        return None
    if getattr(ctx, "account_entry", None):
        return None
    ctx, profiles = choice(ctx)
    if POLICY.name in profiles and profiles[POLICY.name] is None:
        return None
    row = profiles.get(POLICY.name)
    entry, endpoint, pin = profile(ctx, POLICY.name)
    if (entry["device"] != ctx.device
            or endpoint != connection_url(ctx) or delegation.status() not in ("linked", "absent")):
        raise ValueError
    if row is not None and pin != row["binding"]:
        raise ValueError
    # Once this device has seen an account decision, a downgraded server
    # or an absent claim cannot silently resurrect an older checkout grant.
    if oauth_endpoint(ctx) and os.path.lexists(account_marker(ctx)):
        return None
    return row["approval"] if row is not None else fingerprint(["default", pin])


def account_marker(ctx):
    return STORE / ("account-" + digest(connection_url(ctx)) + ".json")


def connection_url(ctx):
    return ctx.url if POLICY.name == "policy.json" else ctx.connection["url"]


def oauth_endpoint(ctx):
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        return None
    endpoint = connection_url(ctx)
    url = urlsplit(endpoint)
    if (url.scheme != "https" or url.path != "/oauth/mcp"
            or (POLICY.name == PROFILES[0] and ctx.bridge)
            or (POLICY.name == PROFILES[1] and ctx.connection.get("transport") != "oauth")):
        return None
    return endpoint


def probe(ctx):
    """Only a registered, still-pinned personal write profile may discover account policy."""
    endpoint = oauth_endpoint(ctx)
    if not endpoint:
        return None
    _, profiles = choice(ctx)
    if getattr(ctx, "account_entry", None):
        primary = ctx.account_entry.get("worktree_of")
        if primary and grants(SimpleNamespace(root=Path(primary))).get(POLICY.name, True) is None:
            return None
    if POLICY.name in profiles and profiles[POLICY.name] is None:
        return None
    entry, registered, pin = profile(ctx, POLICY.name)
    if (registered != endpoint or entry["device"] != ctx.device
            or delegation.status() not in ("linked", "absent")):
        raise PermissionError
    return fingerprint([pin, profiles.get(POLICY.name)])


def account_status(ctx):
    try:
        return "check-at-runtime" if probe(ctx) else "off"
    except memory.ERRORS:
        return "review"


def live_status(ctx, d):
    policy = d["memory"].get("account_autosave")
    status = account_status(ctx)
    if status != "check-at-runtime" or not policy:
        return status
    if policy == "legacy":
        return "not-configured"
    return "enabled" if HEX.fullmatch(policy) and d["memory"].get("project_write") else "off"


def status(ctx):
    """The checkout's own choice. Without one, an available account setting decides."""
    try:
        return "enabled" if grant(ctx) else "uses-account" if probe(ctx) else "off"
    except memory.ERRORS:
        return "review"


def inspection(head):
    """Setup and connection checks grant neither discovery nor automatic saving."""
    return prompts.is_inspection(head)


def prompt_key(prompt, recognized, continuing=False):
    """Recognize development follow-ups independently of automatic title ownership."""
    if not isinstance(prompt, str) or not prompt.strip():
        return ""
    info = prompts.classify(prompt, continuing=bool(continuing))
    if not (recognized or prompts.saves(info)):
        return ""
    if prompts.is_inspection(prompt) or info.opt_out_autosave or info.opt_out_memory:
        return ""
    return digest(normalized(prompt))


def enter(ctx, d, prompt, recognized):
    return activate(ctx, d, prompt_key(prompt, recognized, d.get("note", {}).get("goal")), recognized)


def activate(ctx, d, key, recognized):
    if not key or d.get("pending_save") or d.get("automatic_save"):
        return ""
    try:
        approval = grant(ctx)
        discovery = probe(ctx)
        if not (approval or discovery) or not memory.allowed(ctx, d, "memory_projects", {}):
            return ""
    except memory.ERRORS:
        return " " + HOLD if recognized else ""
    if discovery:
        d["save_probe"] = discovery
    if approval:
        d["save_grant"] = approval
    d["prompt_hash"] = key
    # Even an older checkout grant must wait for any account exclusion or revocation.
    return DISCOVER if discovery else HINT


def open_turn(d):
    return (d.get("active") and not d.get("save_complete") and d.get("turn")
            and d["status"] == "open" and not d["memory"].get("closed"))


def discovering(ctx, d):
    return bool(open_turn(d) and d.get("save_probe") and probe(ctx) == d["save_probe"])


def current(ctx, d):
    if not open_turn(d):
        return False
    if d.get("save_probe"):
        if not discovering(ctx, d):
            return False
        policy = d["memory"].get("account_autosave")
        if policy != "legacy":
            return bool(policy and HEX.fullmatch(policy))
    return bool(d.get("save_grant") and d["save_grant"] == grant(ctx))


def authorized(ctx, d):
    m = d["memory"]
    return (current(ctx, d) and m.get("access") is True and m.get("health") in ("read", "ready")
            and m.get("server_mode") == "personal" and m.get("project_write") is True)


def directory(ctx, intent):
    check_store(ctx)
    key = ["personal", connection_url(ctx), ctx.project]
    if intent.get("revision"):
        key.append(intent["revision"])
    namespace = fingerprint(key)
    return private_dir(private_dir(STORE) / namespace)


def keys(record, stamp, prompt_hash):
    # Two clients may describe the same task differently at the same revision.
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
    folder = directory(ctx, intent)
    with lock(folder):
        for key in intent["keys"]:
            row = receipt(folder, key)
            if not row:
                continue
            if row["state"] == "verified":
                return "duplicate"
            # Only undispatched reservations can expire. A missing response cannot.
            if row["state"] == "sent":
                return "unconfirmed"
            if time.time() - row["time"] < 900:
                return "busy"
        record_state(folder, intent, "reserved")
    return "reserved"


def transition(ctx, intent, expected, target=None):
    folder = directory(ctx, intent)
    with lock(folder):
        for key in intent["keys"]:
            row = receipt(folder, key)
            if target == "release":
                # An expired reservation can now belong to the other client.
                if row and row["owner"] == intent["owner"] and row["state"] in expected:
                    (folder / (key + ".json")).unlink()
            elif not row or row["owner"] != intent["owner"]:
                raise PermissionError
            elif row["state"] != expected and not (target == "verified" and row["state"] == "verified"):
                # A crash between receipt updates may leave a partially verified claim.
                raise PermissionError
        if target and target != "release":
            record_state(folder, intent, target)


def abandon(ctx, d, *, confirmed_unsent=False):
    """Never release a dispatched write on interrupt, resume or a change of scope."""
    intent = d.get("automatic_save")
    if intent and (not intent.get("sent") or confirmed_unsent):
        # An interrupted update can leave some receipts sent and others reserved.
        transition(ctx, intent, ("reserved", "sent") if confirmed_unsent else ("reserved",), "release")
        d.pop("automatic_save")
    for field in ("save_grant", "save_probe", "prompt_hash", "save_seen", "save_complete"):
        d.pop(field, None)


def committed():
    """The record of an approved call is complete. A later deadline must not contradict it."""
    signal.setitimer(signal.ITIMER_REAL, 0)


def withdraw(path, raw, ctx=None, intent=None):
    """Restore the record of a call that this hook is about to deny. The host never sends it.

    Pass an intent only if this hook marked it sent. Earlier dispatches stay sent.
    """
    try:
        if intent:
            folder = directory(ctx, intent)
            with lock(folder):
                for key in intent["keys"]:
                    row = receipt(folder, key)
                    if row and row["owner"] == intent["owner"] and row["state"] == "sent":
                        atomic(folder / (key + ".json"), dict(row, state="reserved"))
        if path.read_bytes() != raw:
            atomic_bytes(path, raw)
    except BaseException:
        raise denial.Refused("uncleared") from None


def instruction(ctx, d):
    text = next_call(ctx, d)
    binding = getattr(ctx, "repository_binding", None)
    if binding and text != HOLD:
        return text.replace(" No other fields.", "") + f" Include repository_binding={binding}."
    return text


def next_call(ctx, d):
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
    if intent.get("revision"):
        fields = " ".join(f"{k}={v}" for k, v in account.fields(m, intent["revision"]).items())
        return (f"Now call native memory_save once with the {references.save_fields(intent)} and "
                f"project={ctx.project} scope=personal agent={AGENT} device={ctx.device} "
                f"{fields} request_id={intent['request']}. No other fields. Never start a separate session.")
    if not m.get("id"):
        return (f"Call native memory_session_start once for project={ctx.project} agent={AGENT} "
                f"device={ctx.device} request_id={m['request']}. Wait for its receipt.")
    fields = references.save_fields(intent)
    return (f"Now call native memory_save once with the {fields} and "
            f"project={ctx.project} scope=personal agent={AGENT} device={ctx.device} "
            f"session_id={m['id']} request_id={intent['request']}. No other fields.")


def replay(ctx, d, record):
    """A duplicate finish event cannot reopen or invalidate an already verified save."""
    record = references.for_save(ctx, d, record)
    intent = d.get("automatic_save")
    if intent:
        if intent["record"] == fingerprint(record) and reviewed(ctx, d):
            return references.instructions(instruction(ctx, d), record, intent)
        return HOLD
    if (d["save_complete"] == fingerprint(record) and d.get("review_stamp")
            and d["review_stamp"] == worktree_stamp(ctx) and d["checks"].get("stage") == "finish"):
        return "Personal autosave skipped. Already verified. No new session or save."
    return HOLD


def prepare(ctx, d, record):
    """Reserve before starting a session. The model supplies only the reviewed record."""
    checks = d["checks"]
    m = d["memory"]
    stamp = d.get("review_stamp")
    if (not stamp or not checks.get("begun") or not authorized(ctx, d) or d.get("save_complete")
            or d.get("pending_save") or m.get("written") or d.get("selected_close")
            or not (SESSION.fullmatch(m.get("id", "")) or re.fullmatch(r"zp-[0-9a-f]{32}", m.get("request", "")))
            or d.get("prompt_hash") in (digest(normalized(record[k])) for k in ("title", "content"))):
        raise PermissionError
    record = references.for_save(ctx, d, record)
    intent = dict(keys=keys(record, stamp, d["prompt_hash"]), owner=digest(uuid.uuid4().hex),
                  record=fingerprint(record), request=PREFIX + uuid.uuid4().hex, stamp=stamp)
    if d.get("save_probe") and HEX.fullmatch(m.get("account_autosave", "")):
        intent["revision"] = m["account_autosave"]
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
    if not (d.get("save_probe") or d.get("save_grant")):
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
    policy = d["memory"].get("account_autosave", "")
    revision = policy if HEX.fullmatch(policy) else None
    return (authorized(ctx, d) and intent.get("revision") == revision
            and d.get("active") and checks.get("stage") == "finish"
            and checks.get("met") is True and checks.get("reviewed") is True
            and checks.get("verification") == "passed" and checks.get("memory") == "auto"
            and intent["stamp"] == d.get("review_stamp") == worktree_stamp(ctx))


def matches(ctx, d, op, args):
    """Never authorize a general MCP tool or grant for a later invocation."""
    if op == "memory_projects":
        return args == {} and (discovering(ctx, d) or current(ctx, d))
    if not current(ctx, d):
        return False
    intent = d.get("automatic_save")
    if op in ("memory_context", "memory_search"):
        fields = {"project", "shared", "limit", "budget"}
        if op == "memory_search":
            fields.add("query")
            try:
                query = title(args.get("query"))
            except ValueError:
                return False
            if d.get("prompt_hash") == digest(normalized(query)):
                return False
        return (args.get("project") == ctx.project and args.get("shared") is False
                and not set(args) - fields)
    if op == "memory_get" and not intent and not d.get("pending_save"):
        # memory.allowed has already checked this exact personal candidate ID.
        return set(args) == {"project", "id"} and args["project"] == ctx.project
    if not intent or not reviewed(ctx, d):
        return False
    if op == "memory_get":
        mid = d.get("pending_save", {}).get("id")
        return bool(intent.get("sent") and mid and args.get("id") == mid and args.get("project") == ctx.project
                    and not set(args) - {"project", "id", "refs"}
                    and ("refs" not in args or artifacts.reference_read_allowed(ctx, d, args)))
    author = dict(project=ctx.project, agent=AGENT, device=ctx.device)
    if op == "memory_session_start":
        return not intent.get("revision") and args == dict(author, request_id=d["memory"].get("request"))
    if op == "memory_save":
        record = {key: args[key] for key in ("type", "title", "content", "refs") if key in args}
        binding = (account.fields(d["memory"], intent["revision"]) if intent.get("revision")
                   else dict(session_id=d["memory"].get("id")))
        return (args == dict(author, **record, **binding, request_id=intent["request"], scope="personal")
                and references.matches(intent, record, d["memory"], fingerprint))
    return False


def pre(ctx, d, op, args):
    """Called under the session lock, only after the native connection and tool gates."""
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
            transition(ctx, intent, "reserved")
            # Mark it first. An interrupted update must be known as this hook's own.
            intent["sent"] = True
            transition(ctx, intent, "reserved", "sent")
        return True
    return matches(ctx, d, op, args)


def observe(ctx, d, op, args, reply):
    """Consume only verified results. Never copy remote text into a follow-up instruction."""
    intent = d.get("automatic_save")
    m = d["memory"]
    if op == "memory_projects" and discovering(ctx, d) and m.get("access") and m.get("server_mode") == "personal":
        data = memory.result(reply)
        policy = account.policy(data, ctx.project)
        # Never persist the grant itself. Both clients remember only that
        # this endpoint now requires a current account decision.
        marker = account_marker(ctx)
        if policy != "legacy" and not os.path.lexists(marker):
            with lock(private_dir(STORE)):
                atomic(marker, dict(version=1))
        if policy == "legacy" and (os.path.lexists(marker) or getattr(ctx, "account_entry", None)):
            policy = "blocked"
        m["account_autosave"] = policy
        if policy == "blocked":
            return "Account autosave is off or excluded here. Do not autosave or change settings."
        if m.get("project_write") is True and current(ctx, d):
            if policy == "legacy":
                return HINT.strip()
            return HINT.strip() + " Account mode. The server starts a session only for a new record."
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
            if m["last_save"].get("account", {}).get("duplicate"):
                d["checks"]["memory"] = "unchanged"
                d["note"]["why"] = "Server returned a matching personal record. Original session verified."
                return "Personal autosave skipped. Existing record verified with memory_get. Do not save again." + notice
            d["checks"]["memory"] = m["verified"]
            return "Personal autosave verified with memory_get. Finish recorded. Do not save again." + notice
        if m["last_save"].get("account", {}).get("duplicate"):
            return "Existing personal record verified. No additional session or save." + notice
        return "Original personal write verified. Review the current work separately." + notice
    return None
