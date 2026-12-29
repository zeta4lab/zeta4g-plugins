"""Claude Code owns the connection. Check scope and receipts without sending any requests."""

import json
import re

import connection
from state import AGENT, ID, atomic, digest, lock, read_json, start_key
import account
import artifacts
import denial
import revision
from checkpoint import MEM_ID, SESSION, clean


class RPCError(ValueError):
    """The tool response did not contain one verifiable result."""


SERVER = connection.SERVER
CONNECTION_CHANGED = ("Cannot verify the approved my-zeta4g configuration. Keep checkpoints local. "
                      "Run doctor before using memory. Leave Claude Code OAuth settings in place.")
ERRORS = (KeyError, ValueError, TypeError, AttributeError, IndexError, OSError, RecursionError)
FILTERS = {"project", "limit", "budget", "shared", "agent", "type", "topic", "session_id"}
READ_ARGS = {
    "memory_projects": set(),
    "memory_context": FILTERS,
    "memory_search": FILTERS | {"query", "include_history"},
    "memory_get": {"project", "id", "history", "autosave_request_id"},
    "memory_stats": {"project"},
    "memory_by_pr": {"project", "pr_number", "shared_only", "limit", "budget"},
}
WRITE = {
    "memory_session_start",
    "memory_save",
    "memory_session_end",
    revision.TOOL,
    artifacts.LINK,
}
STORES = {"memory_save", revision.TOOL, artifacts.LINK}
TYPES = {
    "decision",
    "discovery",
    "bugfix",
    "constraint",
    "preference",
    "procedure",
    "task",
    "episode",
}
PUBLIC_SUMMARY = {
    "complete": "Work complete.",
    "blocked": "Work blocked.",
    "interrupted": "Work interrupted.",
    "idle": "Session ended.",
    "pending": "Work pending.",
}


def result(value):
    """Accept one MCP structured object or one text block containing a JSON object."""
    if isinstance(value, dict):
        if value.get("isError") or value.get("is_error") or value.get("error"):
            raise RPCError
        if "structuredContent" in value or "structured_content" in value:
            value = value.get("structuredContent", value.get("structured_content"))
        elif "content" in value:
            value = value["content"]
    if isinstance(value, list):
        if len(value) != 1 or value[0].get("type") != "text":
            raise RPCError
        value = value[0]["text"]
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict) or value.get("error") or value.get("isError"):
        raise RPCError
    return value


def save_fingerprint(args):
    # Retain no prose. Replays are safe only under the original request_id.
    payload = {
        k: args.get(k) for k in ("type", "title", "content", "session_id", "scope", "project")
    }
    return digest(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def receipt(args):
    # The server compares the complete input for idempotency. Only fields
    # returned by memory_get are suitable for verifying a stored record.
    return {
        **account.attempt(args),
        "session_id": args.get("session_id"),
        "key": digest(args["request_id"]),
        "input": digest(json.dumps(args, ensure_ascii=False, sort_keys=True)),
        "fingerprint": save_fingerprint(args),
        **artifacts.metadata(args),
    }


def before_save(d, tool, args):
    """Invalidate the old proof before dispatch, even when the reply is lost."""
    mem = d["memory"]
    if not d.get("pending_save"):
        if tool == artifacts.LINK:
            attempt = artifacts.link_receipt(mem, args)
        elif tool == revision.TOOL:
            attempt = revision.receipt(d, args)
        else:
            attempt = receipt(args)
            if "topic" in args and (head := mem["topic_check"].get("head")):
                attempt["heads"] = [head]
        mem.pop("topic_check", None)
        previous = mem.get("last_save", {})
        if previous.get("input") == attempt["input"]:
            attempt["id"] = previous["id"]
        d["pending_save"] = attempt
    mem.pop("verified", None)
    if d["checks"].get("memory") != "auto":
        d["checks"].pop("memory", None)
    d.update(active=True, outcome="pending")


def require_readback(d):
    """Retain the last unconsumed receipt across a turn or session boundary."""
    mem = d["memory"]
    if mem.get("written") and mem.get("last_save"):
        d.setdefault("pending_save", dict(mem["last_save"]))
    mem.pop("verified", None)
    if d["checks"].get("memory") != "auto":
        d["checks"].pop("memory", None)


def closure_records(record):
    for row in record.get("close_queue", []):
        yield row
    if record.get("status") == "ended":
        yield record


def manual_closures(ctx, d):
    """Only the same binding's explicit SessionEnd markers qualify."""
    if ctx.mode != "write":
        return

    def entries(record):
        for row in closure_records(record):
            m = row["memory"]
            sid = m.get("id")
            if sid and SESSION.fullmatch(sid) and not m.get("closed"):
                yield sid, PUBLIC_SUMMARY.get(row.get("outcome"), PUBLIC_SUMMARY["pending"]), record["session"]

    yield from entries(d)
    for directory in ctx.bucket.iterdir():
        if directory == ctx.directory or directory.is_symlink() or not ID.fullmatch(directory.name):
            continue
        try:
            old = read_json(directory / "state.json")
            if old.get("scope") == ctx.scope and old.get("session") == directory.name:
                yield from entries(old)
        except ERRORS:
            continue


def select_closure(ctx, d, sid):
    d.pop("selected_close", None)
    for target, summary, owner in manual_closures(ctx, d):
        if sid == target and d.get("turn"):
            d["selected_close"] = {"session_id": sid, "summary": summary, "owner": owner}
            return f"Selected {target} for this turn. Use only the fixed summary: {summary}"
    return "No matching ended manual session. Do not send a close request."


def confirm_closure(ctx, d):
    selected = d["selected_close"]

    def update(record):
        for row in closure_records(record):
            if row["memory"].get("id") == selected["session_id"]:
                if row is record:
                    record["memory"].update(closed=True, health="closed")
                else:
                    record["close_queue"].remove(row)
                return
        raise ValueError

    owner = selected["owner"]
    if owner == ctx.sid:
        update(d)
    else:
        if not ID.fullmatch(owner):
            raise ValueError
        directory = ctx.bucket / owner
        with lock(directory):
            path = directory / "state.json"
            old = read_json(path)
            if old.get("scope") != ctx.scope or old.get("session") != owner:
                raise ValueError
            update(old)
            atomic(path, old)
    d.pop("selected_close")


def read_refusal(tool, args, shared=False):
    """Return a fixed reason key, or None for valid read arguments."""
    if set(args) - READ_ARGS[tool]:
        return "arguments"
    if tool == "memory_by_pr":
        number = args.get("pr_number")
        if type(number) is not int or not 1 <= number <= (1 << 53) - 1:
            return "arguments"
        if args.get("shared_only") is not shared:
            return "scope"
    if tool == "memory_get" and not MEM_ID.fullmatch(args.get("id", "")):
        return "arguments"
    if "session_id" in args and not SESSION.fullmatch(args["session_id"]):
        return "arguments"
    if "type" in args and args["type"] not in TYPES:
        return "arguments"
    if "include_history" in args and type(args["include_history"]) is not bool:
        return "arguments"
    for name, low, high in (("limit", 1, 50), ("budget", 256, 65536), ("history", 1, 20)):
        if name in args and (type(args[name]) is not int or not low <= args[name] <= high):
            return "arguments"
    fields = [("query", 256)] if tool == "memory_search" else []
    for name, limit in fields + [(name, 128) for name in ("agent", "topic") if name in args]:
        try:
            clean(args.get(name), limit)
        except (ValueError, TypeError) as exc:
            return denial.text(name, exc)
    return None


def reset_access(mem):
    """A manual grant and its preview IDs live only for the current turn."""
    for key in ("access", "project_write", "origins", "candidates", "revisable", "topic_check", "server_mode", "account_autosave"):
        mem.pop(key, None)
    mem["health"] = "manual"


def mode_warning(ctx, mem):
    """Report a fixed diagnostic without echoing untrusted server fields."""
    mode = mem.get("server_mode")
    if not ctx.requires_mode or mode is None or mode == ctx.memory_scope:
        return None
    if mode == "personal":
        reason = "memory_projects reported mode=personal. Project write access cannot enable sharing."
    elif mode == "shared":
        reason = "memory_projects reported mode=shared. This checkout requires a personal account."
    else:
        reason = "memory_projects did not confirm the connection mode."
    return (reason + f" This policy requires mode={ctx.memory_scope}. Keep the checkpoint local. "
            "Stop memory calls and review the approved connection. Do not switch scope.")


def candidate_key(project, mid):
    return digest(json.dumps([project, mid]))


def remember_candidates(ctx, mem, obj):
    # Shared search is inclusive. Same-project results can have other scopes,
    # and some previews omit scope. Use the preview only to authorize a get.
    rows = obj["memories"]
    if not isinstance(rows, list):
        raise RPCError
    candidates = mem.get("candidates", [])
    origins = set(mem["origins"])
    for row in rows[:50]:
        if not isinstance(row, dict):
            continue
        project, mid = row.get("project"), row.get("id")
        if (not isinstance(project, str) or not isinstance(mid, str)
                or not MEM_ID.fullmatch(mid) or digest(project) not in origins
                or row.get("scope", ctx.memory_scope) != ctx.memory_scope
                or row.get("status", "active") != "active"):
            continue
        key = candidate_key(project, mid)
        if key in candidates:
            candidates.remove(key)
        candidates.append(key)
    mem["candidates"] = candidates[-100:]


def scoped_refusal(ctx, d, tool, args):
    mem = d["memory"]
    shared = ctx.memory_scope == "shared"
    if not mem.get("access"):
        return "projects"
    if reason := read_refusal(tool, args, shared=shared):
        return reason
    if tool == "memory_get":
        project, mid = args.get("project"), args["id"]
        if "history" in args and not artifacts.history_allowed(ctx, d, args):
            return "arguments"
        if (not isinstance(project, str) or (not shared and project != ctx.project)
                or digest(project) not in mem.get("origins", [])
                or not connection.origins(ctx, {project})):
            return "project"
        pending = d.get("pending_save", {})
        if (project == ctx.project and (pending.get("id") == mid or pending.get("link") == digest(mid)
                                        or revision.original(mem, mid))
                or candidate_key(project, mid) in mem.get("candidates", [])):
            return None
        return "candidate"
    if args.get("project") != ctx.project:
        return "project"
    if tool == "memory_stats":
        if shared:
            return "tool"
        return None if mem.get("health") in ("read", "ready") else "context"
    if tool == "memory_by_pr":
        return None  # read_refusal requires the matching explicit shared_only flag.
    if tool not in ("memory_context", "memory_search"):
        return "tool"
    if args.get("shared") is not shared:
        return "scope"
    return "arguments" if "session_id" in args or args.get("include_history", False) is not False else None


def access_refusal(mem):
    """Point to the next step for a manual grant that cannot write yet."""
    if not mem.get("access"):
        return "projects"
    health = mem.get("health")
    if health not in ("read", "ready"):
        return {"manual": "context", "closed": "closed", "unverified": "unverified"}.get(health, "projects")
    return None if mem.get("project_write") is True else "role"


def connection_ready(ctx, d):
    """A change after registration also invalidates any previous grant in this prompt."""
    if not ctx.requires_mode:
        return True
    try:
        if connection.matches(ctx):
            return True
    except ERRORS:
        pass
    reset_access(d["memory"])
    d["memory"]["health"] = "unverified"
    require_readback(d)
    d.pop("inflight", None)
    return False


def refusal(ctx, d, tool, args):
    """Return a fixed reason key, or None to permit the call. This is the only decision."""
    if not ctx.requires_mode:
        return "local"
    if not isinstance(args, dict):
        return "arguments"
    if tool not in READ_ARGS and tool not in WRITE:
        return "tool"
    if not connection_ready(ctx, d):
        return "connection"
    if tool == "memory_projects":
        return "arguments" if args else None
    if "autosave_request_id" in args and (
            tool != "memory_get" or ctx.memory_scope != "personal" or not ctx.requires_mode
            or not args["autosave_request_id"] or args["autosave_request_id"] != account.recovery_request(d)):
        return "autosave"
    mem = d["memory"]
    if mem.get("server_mode") != ctx.memory_scope:
        return "mode" if mem.get("server_mode") else "projects"
    if tool in READ_ARGS:
        return scoped_refusal(ctx, d, tool, args)
    if args.get("project") != ctx.project:
        return "project"
    if ctx.mode != "write":
        return "readonly"
    if tool == artifacts.LINK:
        return access_refusal(mem) or artifacts.link_refusal(ctx, d, args)
    if d.get("pending_save") and (d["pending_save"].get("link")
                                  or ctx.requires_mode and tool not in STORES):
        return "pending"
    if args.get("agent") != AGENT:
        return "identity"
    if reason := access_refusal(mem):
        return reason
    if tool == "memory_session_end":
        fields = {"project", "agent", "session_id", "summary"}
        selected = d.get("selected_close")
        if selected:
            return None if (args.get("session_id") == selected["session_id"]
                            and args.get("summary") == selected["summary"] and set(args) == fields) else "close"
        if not mem.get("id") or args.get("session_id") != mem.get("id"):
            return "session"
        if args.get("summary") not in PUBLIC_SUMMARY.values():
            return "close"
        return "arguments" if set(args) - fields else None
    if args.get("device") != ctx.device:
        return "identity"
    if not re.fullmatch("[a-zA-Z0-9._-]{1,120}", args.get("request_id", "")):
        return "request"
    if tool == "memory_session_start":
        if mem.get("id"):
            return "started"
        if not mem.get("access"):
            return "projects"
        if mem.get("health") != "read":
            return access_refusal(mem) or "context"
        if args.get("request_id") != mem.get("request", "zp-" + ctx.sid):
            return "start"
        return "arguments" if set(args) - {"project", "agent", "request_id", "device"} else None
    if tool == revision.TOOL:
        # Discovery already required the current binding on the native request.
        if not ctx.requires_mode or ctx.memory_scope != "personal":
            return "revision"
        if reason := revision.refusal(d, args):
            return reason
    if tool == "memory_save":
        if "importance" in args and (type(args["importance"]) is not int
                                     or not 1 <= args["importance"] <= 5):
            return "arguments"
        if reason := artifacts.save_refusal(ctx, d, args):
            return reason
        if (set(args) - {"agent", "device", "request_id", "type", "project", "scope", "topic", "refs",
                         "session_id", "title", "content", "importance", "autosave_revision", "start_request_id"}
                or not args.get("content") or not args.get("title")):
            return "arguments"
        if mem.get("closed"):
            return "closed"
        if args.get("scope") != ctx.memory_scope:
            return "scope"
        if not account.valid_input(d, args):
            return "autosave" if "autosave_revision" in args or "start_request_id" in args else "session"
        if args.get("type") not in TYPES:
            return "arguments"
        current = receipt(args)
        prior = mem.get("last_save", {})
        if prior.get("key") == current["key"] and prior.get("input") != current["input"]:
            return "request"
        if prior.get("fingerprint") == current["fingerprint"] and prior.get("key") != current["key"]:
            return "duplicate"
        pending = d.get("pending_save")
        if pending and pending["input"] != current["input"]:
            return "pending"
    for name, limit in (("title", 150), ("content", 3000)):
        if name in args:
            try:
                clean(args[name], limit)
            except (ValueError, TypeError) as exc:
                return denial.text(name, exc)
    return None


def allowed(ctx, d, tool, args):
    return refusal(ctx, d, tool, args) is None


def observe_projects(ctx, d, obj):
    if getattr(ctx, "repository_binding", None):
        access = obj.get("project_access")
        if (obj.get("repository_binding") != ctx.repository_binding or obj.get("projects") != [ctx.project]
                or not isinstance(access, list) or len(access) != 1 or access[0].get("role") != "write"
                or access[0].get("write_consent_required") is not False
                or obj.get("personal_autosave", {}).get("agent") != AGENT):
            raise PermissionError
    mem = d["memory"]
    reset_access(mem)
    mode = obj.get("mode")
    if mode != ctx.memory_scope:
        mem.update(health="unverified", server_mode=mode if mode in ("shared", "personal") else "unknown")
        require_readback(d)
        return mode_warning(ctx, mem)
    projects = obj.get("projects")
    access = obj.get("project_access")
    if (not isinstance(projects, list) or projects.count(ctx.project) != 1
            or not isinstance(access, list)):
        raise PermissionError
    rows = [row for row in access if isinstance(row, dict) and row.get("project") == ctx.project]
    if len(rows) != 1 or rows[0].get("role") not in ("read", "write"):
        raise PermissionError
    origins = {ctx.project}
    if ctx.memory_scope == "shared":
        origins = connection.origins(ctx, {p for p in projects if isinstance(p, str) and p})
        if len(origins) > 512:
            raise RPCError
    mem.update(access=True, server_mode=mode, origins=sorted(digest(p) for p in origins),
               project_write=rows[0]["role"] == "write" and rows[0].get("write_consent_required") is False)


def observe(ctx, d, tool, args, response):
    if tool == artifacts.LINK:
        # This operation has no request key. A second dispatch is never authorized.
        pending = d.get("pending_save", {})
        if (not pending.get("link") or pending["input"] != revision.seal(args)
                or not connection_ready(ctx, d)):
            return
    elif not allowed(ctx, d, tool, args):
        return
    mem = d["memory"]
    if tool in STORES:
        before_save(d, tool, args)
    elif tool == "memory_get" and mem.get("written") == args.get("id"):
        require_readback(d)
    obj = None
    try:
        obj = result(response)
        if tool == "memory_projects":
            return observe_projects(ctx, d, obj)
        elif tool == artifacts.LINK:
            if obj.get("id") != args["id"]:
                raise ValueError
            pending["id"] = obj["id"]
        elif tool == "memory_stats":
            if not artifacts.valid_stats(ctx, obj, TYPES):
                return "Discard these statistics. The project or counts could not be verified."
        elif tool == "memory_context":
            if not mem.get("access") or not isinstance(obj.get("memories"), list):
                raise PermissionError
            remember_candidates(ctx, mem, obj)
            artifacts.remember_topic(mem, args, obj)
            mem.update(health="ready" if mem.get("id") else "read")
        elif tool in ("memory_search", "memory_by_pr"):
            remember_candidates(ctx, mem, obj)
        elif tool == "memory_session_start":
            if not SESSION.fullmatch(obj["session_id"]):
                raise ValueError
            mem.update(id=obj["session_id"], health="ready")
        elif tool in STORES:
            pending = d["pending_save"]
            if (not MEM_ID.fullmatch(obj["id"]) or pending.get("id", obj["id"]) != obj["id"]
                    or obj["id"] == args.get("id")):
                raise ValueError
            if "autosave_revision" in args:
                account.accept(pending, args, obj)
            pending["id"] = obj["id"]
            mem["last_save"] = dict(pending)
            if tool == "memory_save":
                mem["written"] = obj["id"]
            mem.pop("revisable", None)
        elif tool == "memory_get":
            record = obj["memory"]
            if (record.get("id") != args["id"] or record.get("project") != args["project"]
                    or record.get("scope") != ctx.memory_scope or record.get("status") != "active"
                    or (ctx.memory_scope == "personal" and not connection.same_subject(ctx, record))):
                return f"Discard this result. Its ID, origin or active {ctx.memory_scope} scope was not verified."
            if "history" in args and ctx.requires_mode and not artifacts.valid_history(args, obj):
                return "Discard this result. The prior revisions could not be verified."
            pending = d.get("pending_save")
            if (pending and args["project"] == ctx.project
                    and pending.get("id", args["id"]) == args["id"]):
                if pending.get("account_attempt") and not pending.get("account"):
                    if not args.get("autosave_request_id") or not account.recover(ctx, pending, obj):
                        return "This candidate does not verify the outstanding save."
                if matches(ctx, pending, obj, args["id"]):
                    verified(d, args["id"])
                elif not pending.get("id"):
                    return "This candidate does not verify the outstanding save."
                else:
                    raise ValueError
            if ctx.requires_mode and args["project"] == ctx.project:
                revision.remember(mem, obj)
        elif tool == "memory_session_end":
            if obj["session_id"] != args["session_id"]:
                raise ValueError
            if obj["session_id"] == d.get("selected_close", {}).get("session_id"):
                confirm_closure(ctx, d)
            elif obj["session_id"] == mem.get("id"):
                mem.update(closed=True, health="closed")
    except ERRORS:
        # Revoke failed calls, but allow another lookup of a mismatched
        # receipt under an intact grant. Never discard a pending write.
        if tool == "memory_projects" or (ctx.requires_mode and (
                obj is None or tool != "memory_get" or not isinstance(obj.get("memory"), dict))):
            reset_access(mem)
        if tool == "memory_session_end" and d.get("selected_close"):
            return "Previous session closure unconfirmed. Check status before retrying."
        mem["health"] = "unverified"
        require_readback(d)
        if ctx.requires_mode and tool == "memory_projects" and obj is not None:
            return ("Current project access unverified. Check the approved project's listing and role. "
                    "Keep the checkpoint local. Do not create a project or switch accounts.")


def start(ctx, d):
    mem = d["memory"]
    if ctx.memory_scope == "local":
        return "Local checkpoints only. Do not use MCP for this checkout."
    if d["status"] in ("ended", "retired") or mem.get("closed"):
        if not mem.get("closed") and (mem.get("id") or mem.get("start_pending")):
            d.setdefault("close_queue", []).append(
                {
                    "memory": {k: mem[k] for k in ("id", "request", "start_pending") if k in mem},
                    "outcome": d.get("outcome", "idle"),
                }
            )
        mem = d["memory"] = {}
        d["status"] = "opening"
    if ctx.mode == "write":
        mem.setdefault("request", start_key())
    reset_access(mem)
    return describe(ctx, d)


def describe(ctx, d):
    mem = d["memory"]
    if ctx.memory_scope == "local":
        return "Local checkpoints only. Do not use MCP for this checkout."
    details = f"{SERVER} project={ctx.project} agent={AGENT} device={ctx.device} mode={ctx.mode}."
    details += f" Memory scope={ctx.memory_scope}."
    details += " Status " + mem.get("health", "offline") + "."
    issue = mode_warning(ctx, mem)
    if issue:
        return details + " " + issue
    if mem.get("id"):
        details += " Session " + mem["id"] + "."
    elif mem.get("request"):
        details += " Use start request_id " + mem["request"] + " if authorized."
    if revision.automatic(ctx):
        details += " Personal record updates approved for this checkout."
    pending = d.get("pending_save")
    if pending:
        if pending.get("id"):
            details += f" Verify pending memory {pending['id']} with memory_get before another save."
        else:
            details += (" Link result unknown. Recheck the original ID with memory_get. Do not resend."
                        if pending.get("link") else
                        " Save result unknown. Check existing records before retrying identical input.")
        if request := account.recovery_request(d):
            details += f" Use memory_get on a verified project candidate with autosave_request_id={request}. Do not save."
        if pending.get("session_id"):
            details += f" Original session {pending['session_id']}."
    if d.get("close_queue"):
        details += " Pending manual closures. Use the status checkpoint to review."
    return details


def matches(ctx, pending, obj, mid):
    m = obj["memory"]
    valid = (m.get("project") == ctx.project and m.get("scope") == ctx.memory_scope
             and m.get("status") == "active" and connection.same_subject(ctx, m))
    if not artifacts.matches(pending, obj):
        return False
    if "account" in pending:
        return valid and account.matches(pending, obj, mid)
    if "link" in pending:
        return valid and m.get("id") == mid == pending.get("id", mid)
    if "revises" in pending:
        return valid and revision.matches(pending, obj, mid, AGENT, ctx.device)
    return (
        MEM_ID.fullmatch(mid)
        and m.get("id") == mid == pending.get("id", mid)
        and m.get("agent") == AGENT
        and m.get("device") == ctx.device
        and valid
        and save_fingerprint(dict(m, session_id=pending["session_id"])) == pending["fingerprint"]
        and any(link.get("relation") == "IN_SESSION"
                and link.get("direction") == "out"
                and link.get("target") == pending["session_id"]
                for link in obj.get("links", []))
    )


def verified(d, mid):
    proof = d.pop("pending_save")
    mem = d["memory"]
    mem.update(verified=mid, last_save=dict(proof, id=mid), health="ready")
    if "revises" in proof or "link" in proof:
        if not mem.get("id"):
            mem["health"] = "read"
    else:
        mem["written"] = mid
    if "account" in proof:
        if proof["account"]["duplicate"]:
            mem.pop("written", None)
            mem["health"] = "ready" if mem.get("id") else "read"
        else:
            mem["id"] = proof["session_id"]


def verify(d, mid):
    return not d.get("pending_save") and d["memory"].get("verified") == mid


def repository_connection(root, automatic=False):
    current = connection.configured(root, "", "write")
    if current["transport"] != "oauth":
        raise PermissionError
    return current
