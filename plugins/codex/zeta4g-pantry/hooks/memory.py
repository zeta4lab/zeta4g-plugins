"""Paired memory v2 calls and readback proofs. Each host checks its own connection."""

import json
import re

import connection
from state import AGENT, digest
import artifacts
import denial
import revision
from checkpoint import MEM_ID, SESSION, clean


class RPCError(ValueError):
    """The tool response did not contain one verifiable result."""


SERVER = connection.SERVER
CONNECTION_CHANGED = ("Cannot verify the approved my-zeta4g configuration. Keep checkpoints local. "
                      "Run doctor before using memory. Leave sign-in settings in place.")
ERRORS = (KeyError, ValueError, TypeError, AttributeError, IndexError, OSError, RecursionError)
FILTERS = {"project", "limit", "budget", "shared", "agent", "types", "topic"}
READ_ARGS = {
    "memory_brief": FILTERS | {"task"},
    "memory_search": FILTERS | {"query", "entity", "as_of", "include_history"},
    "memory_get": {"project", "ids", "refs", "history"},
    "memory_trace": {"project", "from", "depth", "relations", "shared_only", "limit", "budget"},
    "memory_review": {"project", "kinds", "limit", "budget", "shared"},
}
STORES = {"memory_save", revision.TOOL, artifacts.LINK}
BASES = {"verified", "user_stated", "inferred", "imported"}
REVIEWS = {"duplicate", "conflict", "unverified", "stale_task"}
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


def listing(tool, args):
    return tool == "memory_brief" and isinstance(args, dict) and "project" not in args


def result(value):
    """Some hosts pass the MCP envelope, others just its structured or text part."""
    if isinstance(value, str):
        value = json.loads(value)
    if isinstance(value, dict):
        if value.get("isError") or value.get("is_error") or value.get("error"):
            raise RPCError
        structured = value.get("structuredContent", value.get("structured_content"))
        if "content" in value:
            if not isinstance(value["content"], list):
                raise RPCError
            text = result(value["content"])
            if structured is not None and revision.seal(text) != revision.seal(structured):
                raise RPCError
            value = text
        elif structured is not None:
            value = structured
    if isinstance(value, list):
        if len(value) != 1 or value[0].get("type") != "text":
            raise RPCError
        value = value[0]["text"]
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict) or value.get("error") or value.get("isError") or value.get("is_error"):
        raise RPCError
    return value


def save_fingerprint(args):
    # Retain no prose. Replays are safe only under the original request_id.
    payload = {
        k: args.get(k) for k in ("type", "title", "content", "basis", "scope", "project")
    }
    return digest(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def receipt(args):
    # The server compares the complete input for idempotency. Only fields
    # returned by memory_get are suitable for verifying a stored record.
    return {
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
            if "start_key" in args:
                attempt.update(start_key=args["start_key"], turn=d["work"]["turn"])
            if "topic" in args and (head := mem["topic_check"].get("head")):
                attempt["heads"] = [head]
        attempt["contract"] = 2
        mem.pop("topic_check", None)
        previous = mem.get("last_save", {})
        if previous.get("contract") == 2 and previous.get("input") == attempt["input"]:
            attempt["id"] = previous["id"]
        d["pending_save"] = attempt
    mem.pop("verified", None)
    d["checks"].pop("memory", None)
    d.update(active=True, outcome="pending")


def require_readback(d):
    """Retain the last unconsumed receipt across a turn or session boundary."""
    mem = d["memory"]
    if mem.get("written") and mem["written"] == mem.get("last_save", {}).get("id"):
        d.setdefault("pending_save", dict(mem["last_save"]))
    mem.pop("verified", None)
    d["checks"].pop("memory", None)


def read_refusal(tool, args, shared=False):
    """Allow a bounded subset of the server schema. The host supplies the binding separately."""
    if set(args) - READ_ARGS[tool]:
        return "arguments"
    if tool == "memory_trace":
        if args.get("shared_only") is not shared:
            return "scope"
        source = args.get("from")
        if (type(args.get("depth")) is not int or args["depth"] != 1
                or args.get("relations") != ["REFERENCES"] or not isinstance(source, dict)
                or set(source) != {"artifact"} or not isinstance(source["artifact"], str)
                or not re.fullmatch(r"pr:[1-9][0-9]{0,15}", source["artifact"])
                or int(source["artifact"][3:]) >= 1 << 53):
            return "arguments"
    elif tool == "memory_get":
        ids = args.get("ids")
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 10
                or not all(isinstance(mid, str) and MEM_ID.fullmatch(mid) for mid in ids)):
            return "arguments"
    elif args.get("shared") is not shared:
        return "scope"
    for name, choices in (("types", TYPES), ("kinds", REVIEWS)):
        if name in args:
            values = args[name]
            if (not isinstance(values, list) or not 1 <= len(values) <= len(choices)
                    or not all(isinstance(v, str) and v in choices for v in values)
                    or len(set(values)) != len(values)):
                return "arguments"
    if args.get("include_history", False) is not False:
        return "arguments"
    for name, low, high in (("limit", 1, 50), ("budget", 256, 65536), ("history", 1, 20)):
        if name in args and (type(args[name]) is not int or not low <= args[name] <= high):
            return "arguments"
    if "as_of" in args:
        from datetime import datetime
        try:
            if datetime.fromisoformat(args["as_of"]).tzinfo is None:
                return "arguments"
        except (ValueError, TypeError):
            return "arguments"
    fields = [("query", 512)] if tool == "memory_search" else []
    for name, limit in fields + [(k, n) for k, n in (("task", 512), ("agent", 128), ("topic", 128),
                                                     ("entity", 128)) if k in args]:
        try:
            clean(args.get(name), limit)
        except (ValueError, TypeError) as exc:
            return denial.text(name, exc)
    return None


def reset_access(mem):
    """A manual grant and its preview IDs live only for the current turn."""
    for key in ("access", "project_write", "origins", "candidates", "revisable", "topic_check",
                "personal_references", "server_mode", "work_policy"):
        mem.pop(key, None)
    mem["health"] = "manual"


def refresh(mem, calls):
    """Late replies to the previous grant must not undo a newer refusal."""
    calls.clear()
    reset_access(mem)


def mode_warning(ctx, mem):
    """Report a fixed diagnostic without echoing untrusted server fields."""
    mode = mem.get("server_mode")
    if mode is None or mode == ctx.memory_scope:
        return None
    if mode == "personal":
        reason = "memory_brief reported mode=personal. Project write access cannot enable sharing."
    elif mode == "shared":
        reason = "memory_brief reported mode=shared. This checkout requires a personal account."
    else:
        reason = "memory_brief did not confirm the connection mode."
    return (reason + f" This policy requires mode={ctx.memory_scope}. Keep the checkpoint local. "
            "Stop memory calls and review the approved connection. Do not switch scope.")


def candidate_key(project, mid):
    return digest(json.dumps([project, mid]))


def remember_candidates(ctx, mem, rows):
    # Shared search is inclusive. Same-project results can have other scopes,
    # and some previews omit scope. Use the preview only to authorize a get.
    if not isinstance(rows, list):
        raise RPCError
    candidates = mem.get("candidates", [])
    origins = set(mem["origins"])
    for row in rows[:100]:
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
    if tool != "memory_get":
        return None if args.get("project") == ctx.project else "project"
    project, ids = args.get("project"), args["ids"]
    pending = d.get("pending_save", {})
    if pending and len(ids) != 1:
        return "pending"
    if "history" in args and not artifacts.history_allowed(ctx, d, args):
        return "arguments"
    if (not isinstance(project, str) or (not shared and project != ctx.project)
            or digest(project) not in mem.get("origins", [])
            or not connection.origins(ctx, {project})):
        return "project"
    for mid in ids:
        if (project == ctx.project and (pending.get("id") == mid or pending.get("link") == digest(mid)
                                        or revision.original(mem, mid))
                or candidate_key(project, mid) in mem.get("candidates", [])):
            continue
        return "candidate"
    return None


def access_refusal(mem):
    """Point to the next step for a manual grant that cannot write yet."""
    if not mem.get("access"):
        return "projects"
    health = mem.get("health")
    if health not in ("read", "ready"):
        return {"manual": "context", "unverified": "unverified"}.get(health, "projects")
    return None if mem.get("project_write") is True else "role"


def connection_ready(ctx, d):
    """A change after registration also invalidates any previous grant in this prompt."""
    if ctx.memory_scope == "local":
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
    d.pop("save_calls", None)
    return False


def refusal(ctx, d, tool, args):
    """Return a fixed reason key, or None to permit the call. This is the only decision."""
    if not ctx.project or ctx.memory_scope == "local":
        return "local"
    if not isinstance(args, dict):
        return "arguments"
    if tool not in READ_ARGS and tool not in STORES:
        return "tool"
    if not connection_ready(ctx, d):
        return "connection"
    if listing(tool, args):
        return "arguments" if args else None
    if tool == "memory_get" and "refs" in args and not artifacts.reference_read_allowed(ctx, d, args):
        return "arguments"
    mem = d["memory"]
    if mem.get("server_mode") != ctx.memory_scope:
        return "mode" if mem.get("server_mode") else "projects"
    if tool in READ_ARGS:
        return scoped_refusal(ctx, d, tool, args)
    if args.get("project") != ctx.project:
        return "project"
    if ctx.mode != "write" or d.get("no_save"):
        return "readonly"
    if reason := access_refusal(mem):
        return reason
    pending = d.get("pending_save", {})
    if pending and (pending.get("contract") != 2 or pending.get("link")):
        return "pending"
    if tool == artifacts.LINK:
        return artifacts.link_refusal(ctx, d, args)
    if args.get("agent") != AGENT or args.get("device") != ctx.device:
        return "identity"
    if not re.fullmatch("[a-zA-Z0-9._-]{1,120}", args.get("request_id", "")):
        return "request"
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
                         "basis", "start_key", "title", "content", "importance"}
                or not args.get("content") or not args.get("title")):
            return "arguments"
        if args.get("scope") != ctx.memory_scope:
            return "scope"
        if args.get("basis") not in BASES or args.get("type") not in TYPES - {"episode", "task"}:
            return "arguments"
        work_key = d.get("work", {}).get("start_key")
        if work_key or "start_key" in args:
            import work
            if (not work_key or args.get("start_key") != work_key or work.session(ctx) != work_key
                    or not mem.get("work_policy") or not work.allowed(ctx)):
                return "session"
        current = receipt(args)
        prior = mem.get("last_save", {})
        if prior.get("key") == current["key"] and prior.get("input") != current["input"]:
            return "request"
        if prior.get("fingerprint") == current["fingerprint"] and prior.get("key") != current["key"]:
            return "duplicate"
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


def observe_access(ctx, d, obj):
    if any(key in obj for key in ("stats", "memories", "sessions", "artifacts")):
        raise PermissionError
    if obj.get("repository_binding") != getattr(ctx, "repository_binding", None):
        raise PermissionError
    if getattr(ctx, "repository_binding", None):
        access = obj.get("project_access")
        if (obj.get("projects") != [ctx.project]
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
        readable = {row["project"] for row in access if isinstance(row, dict)
                    and isinstance(row.get("project"), str) and row.get("role") in ("read", "write")}
        origins = connection.origins(ctx, {p for p in projects if isinstance(p, str) and p in readable})
        if len(origins) > 512:
            raise RPCError
    if mode == "personal" and ctx.requires_mode:
        import work
        mem["work_policy"] = work.policy(ctx, obj)
    if mode == "personal" and obj.get("personal_references") is True:
        mem["personal_references"] = True
    mem.update(access=True, server_mode=mode, origins=sorted(digest(p) for p in origins),
               project_write=rows[0]["role"] == "write" and rows[0].get("write_consent_required") is False)


def trace_candidates(ctx, args, obj):
    if not isinstance(obj.get("paths"), list) or type(obj.get("has_more")) is not bool:
        raise RPCError
    artifact = "pr:" + ctx.project + ":" + args["from"]["artifact"][3:]
    rows = []
    for path in obj["paths"]:
        origin, row = path["nodes"]
        if (origin != {"artifact": artifact} or path["relations"] != ["REFERENCES"]
                or path["directions"] != ["in"] or row.get("project") != ctx.project
                or row.get("scope") != ctx.memory_scope or row.get("status") != "active"):
            raise RPCError
        rows.append(row)
    return rows


def review_candidates(args, obj):
    if not isinstance(obj.get("items"), list):
        raise RPCError
    rows = []
    for item in obj["items"]:
        if item["kind"] not in args.get("kinds", REVIEWS):
            raise RPCError
        rows.append(item["memory"])
        if "other" in item:
            rows.append(item["other"])
    return rows


def readback(ctx, d, args, obj):
    ids = args["ids"]
    items = obj["items"]
    if not isinstance(items, list) or len(items) != len(ids):
        raise RPCError
    # Validate the entire ordered response before retaining any proof.
    for mid, item in zip(ids, items):
        if not isinstance(item, dict):
            return "Discard this result. A requested memory is unavailable."
        record = item["memory"]
        if (record.get("id") != mid or record.get("project") != args["project"]
                or record.get("scope") != ctx.memory_scope or record.get("status") != "active"
                or not isinstance(item.get("links"), list)
                or ctx.memory_scope == "personal" and not connection.same_subject(ctx, record)):
            return f"Discard this result. Its ID, origin or active {ctx.memory_scope} scope was not verified."
        if "history" in args and not artifacts.valid_history(args, item, mid):
            return "Discard this result. The prior revisions could not be verified."
    if args["project"] != ctx.project:
        return
    mem = d["memory"]
    pending = d.get("pending_save")
    if pending and len(ids) == 1 and pending.get("id", ids[0]) == ids[0]:
        mid, item = ids[0], items[0]
        if pending.get("contract") != 2:
            return "Unconfirmed earlier write. Reconcile before switching. Never translate or resend it."
        if pending.get("references") and ctx.memory_scope == "personal" and "refs" not in args:
            return ("References unverified. Read the same ID with memory_get and the exact refs "
                    "from the original write. Do not repeat the write.")
        proof = pending
        if pending.get("start_key"):
            import work
            proof = work.origin(pending, item)
        if not matches(ctx, proof, item, mid, selected="refs" in args):
            if not pending.get("id"):
                return "This candidate does not verify the outstanding save."
            raise ValueError
        if proof is not pending:
            d.pop("pending_save")
            mem.pop("written", None)
            mem["health"] = "read"
            return "Existing record verified in another session. Omit it from derived."
        verified(d, mid)
    for item in items:
        revision.remember(mem, item)


def observe(ctx, d, tool, args, response):
    """The lifecycle adapter pairs the call with this prompt before observation."""
    pending = d.get("pending_save", {})
    if tool == artifacts.LINK:
        # A second dispatch of a link is never authorized.
        if (not pending.get("link") or pending["input"] != revision.seal(args)
                or not connection_ready(ctx, d)):
            return
    elif not allowed(ctx, d, tool, args):
        return
    mem = d["memory"]
    # Only a single-ID readback can renew a receipt. A batch of already
    # verified candidates must not create a pending write.
    if tool == "memory_get" and args["ids"] == [mem.get("written")]:
        require_readback(d)
    obj = None
    try:
        obj = result(response)
        if listing(tool, args):
            return observe_access(ctx, d, obj)
        if tool == "memory_brief":
            if (not mem.get("access") or not artifacts.valid_stats(ctx, obj["stats"], TYPES)
                    or not isinstance(obj["sessions"], list) or not isinstance(obj["artifacts"], list)):
                raise PermissionError
            remember_candidates(ctx, mem, obj["memories"])
            artifacts.remember_topic(mem, args, obj)
            mem["health"] = "read"
            if d.get("work", {}).get("pickup") and args.get("shared") is False:
                d["work"]["briefed"] = True
        elif tool == "memory_search":
            remember_candidates(ctx, mem, obj["memories"])
        elif tool == "memory_trace":
            remember_candidates(ctx, mem, trace_candidates(ctx, args, obj))
        elif tool == "memory_review":
            remember_candidates(ctx, mem, review_candidates(args, obj))
        elif tool == "memory_get":
            return readback(ctx, d, args, obj)
        elif tool == artifacts.LINK:
            if obj.get("id") != args["id"]:
                raise ValueError
            pending["id"] = obj["id"]
        elif tool in STORES:
            if (not pending or pending["input"] != revision.seal(args)
                    or not MEM_ID.fullmatch(obj["id"]) or pending.get("id", obj["id"]) != obj["id"]
                    or obj["id"] == args.get("id")):
                raise ValueError
            if tool == "memory_save":
                if not isinstance(obj.get("similar"), list):
                    raise ValueError
                if pending.get("start_key"):
                    if (not SESSION.fullmatch(obj["session_id"]) or type(obj.get("duplicate")) is not bool
                            or pending.get("session_id", obj["session_id"]) != obj["session_id"]):
                        raise ValueError
                    pending.update(session_id=obj["session_id"], duplicate=obj["duplicate"])
                elif "session_id" in obj or "duplicate" in obj:
                    raise ValueError
                mem["written"] = obj["id"]
            pending["id"] = obj["id"]
            mem["last_save"] = dict(pending)
            mem.pop("revisable", None)
    except ERRORS:
        # Keep a pending receipt through failures. A mismatched record can be
        # checked again by ID, without promoting its contents to a candidate.
        if tool != "memory_get" or obj is None or not isinstance(obj.get("items"), list):
            reset_access(mem)
        mem["health"] = "unverified"
        require_readback(d)
        if listing(tool, args) and obj is not None:
            return ("Current project access unverified. Check the approved project's listing and role. "
                    "Keep the checkpoint local. Do not create a project or switch accounts.")


def start(ctx, d):
    mem = d["memory"]
    if ctx.memory_scope == "local":
        return "Local checkpoints only. Do not use MCP for this checkout."
    if d["status"] in ("ended", "retired"):
        d["status"] = "opening"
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
    if key := d.get("work", {}).get("start_key"):
        details += f" Use start_key={key} only for durable knowledge. Pantry handles work sessions."
    else:
        details += " Approved knowledge is independent. Omit session_id and start_key."
    if revision.automatic(ctx):
        details += " Personal record updates approved for this checkout."
    pending = d.get("pending_save")
    if pending:
        if pending.get("contract") != 2:
            return details + " Unconfirmed earlier write. Reconcile before switching. Never translate or resend it."
        if pending.get("references") and mem.get("personal_references") is True:
            details += " Include the original refs in memory_get and verify every matched_refs target."
        if pending.get("id"):
            details += f" Verify pending memory {pending['id']} with memory_get before another save."
        else:
            details += (" Link result unknown. Recheck the original ID with memory_get. Do not resend."
                        if pending.get("link") else
                        " Save result unknown. Check existing records before retrying identical input.")
        if pending.get("session_id"):
            details += f" Original session {pending['session_id']}."
    return details


def matches(ctx, pending, obj, mid, *, selected=False):
    m = obj["memory"]
    valid = (m.get("project") == ctx.project and m.get("scope") == ctx.memory_scope
             and m.get("status") == "active" and connection.same_subject(ctx, m))
    if not artifacts.matches(pending, obj, selected=selected):
        return False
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
        and save_fingerprint(m) == pending["fingerprint"]
        and revision.targets(obj, "IN_SESSION") == ([pending["session_id"]] if pending.get("start_key") else [])
    )


def verified(d, mid):
    proof = d.pop("pending_save")
    mem = d["memory"]
    mem.update(verified=mid, last_save=dict(proof, id=mid), health="ready")
    if proof.get("start_key"):
        seen = d.setdefault("verified_knowledge", {})
        records = seen.setdefault(proof["turn"], [])
        if mid not in records and len(records) < 32:
            records.append(mid)
        if len(seen) > 32:
            del seen[next(iter(seen))]
    if "revises" in proof or "link" in proof:
        mem.pop("written", None)
        mem["health"] = "read"
    else:
        mem["written"] = mid


def verify(d, mid):
    return not d.get("pending_save") and d["memory"].get("verified") == mid
