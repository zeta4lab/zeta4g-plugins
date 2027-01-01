"""Pinned Zeta4G MCP connection. Only native, user-reviewed calls save content."""

import http.client
import json
import re
import subprocess
from pathlib import Path
import tomllib
from urllib.parse import urlsplit

from state import (AGENT, CODEX, digest, read_json,
                   start_key, subject_hash, trusted_executable, trusted_file)
import artifacts
import closures
from closures import PUBLIC_SUMMARY
import denial
import revision
from checkpoint import MEM_ID, SESSION, clean
from transport import RPCError

SERVER = "my-zeta4g"
TOKEN = "Z4_MEMORY_TOKEN"
FILTERS = {"project", "limit", "budget", "shared", "agent", "type", "topic", "session_id"}
READ_ARGS = {
    "memory_projects": set(),
    "memory_context": FILTERS,
    "memory_search": FILTERS | {"query", "include_history"},
    "memory_get": {"project", "id", "refs", "history"},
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
ERRORS = (
    KeyError,
    ValueError,
    TypeError,
    AttributeError,
    IndexError,
    OSError,
    subprocess.SubprocessError,
    RPCError,
    http.client.HTTPException,
)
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


def result(value):
    if (
        not isinstance(value, dict)
        or value.get("isError")
        or value.get("is_error")
        or value.get("error")
    ):
        raise RPCError
    data = value.get("structuredContent") or value.get("structured_content")
    if not data:
        data = json.loads(value["content"][0]["text"])
    if not isinstance(data, dict) or data.get("error"):
        raise RPCError
    return data


def configured_server():
    cfg = tomllib.loads(trusted_file(CODEX / "config.toml", private=False).read_text())
    if SERVER.replace("-", "_") in cfg["mcp_servers"]:
        raise PermissionError
    return cfg["mcp_servers"][SERVER]


def connection(ctx):
    """Require the same transport and destination as the user's named connection."""
    server = configured_server()
    url = urlsplit(ctx.url)
    if (not url.hostname or url.port == 0 or url.username is not None or url.password is not None
            or url.query or url.fragment or any(c.isspace() for c in ctx.url)
            or server.get("enabled", True) is not True):
        raise PermissionError
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname == "127.0.0.1" and url.port
    ):
        raise PermissionError
    if ctx.bridge:
        if (url.hostname != "127.0.0.1" or url.path or not url.port or "url" in server
                or server.get("command") != ctx.bridge or server.get("env_vars")):
            raise PermissionError
        trusted_executable(ctx.bridge, ctx.root, "zeta4g-mcp")
        policy = read_json(Path(ctx.policy))
        if (subject_hash(policy) != ctx.subject_hash
                or not isinstance(policy["projects"], list) or ctx.project not in policy["projects"]
                or policy.get("agent", AGENT) != AGENT
                or policy["role"] not in ("read", "write")
                or (ctx.mode == "write" and policy["role"] != "write")):
            raise PermissionError
        args = ["--server-url", ctx.url, "--memory-policy", ctx.policy]
        if url.scheme == "http":
            args += ["--profile", "local-test", "--no-auth"]
        if server.get("args") != args:
            raise PermissionError
        allowed_env = {"ZETA4G_TRANSPORT_TRUST_DOMAIN", "ZETA4G_TRANSPORT_CLUSTER_ID",
                       "ZETA4G_MCP_UPSTREAM_ROOTS_REF", "ZETA4G_MCP_UPSTREAM_CRLS_REF",
                       "ZETA4G_MCP_WORKLOAD_ROOTS_REF", "ZETA4G_MCP_WORKLOAD_CRLS_REF",
                       "ZETA4G_MCP_WORKLOAD_CERT_REF", "ZETA4G_MCP_WORKLOAD_KEY_REF"}
        if set(server.get("env", {})) - allowed_env:
            raise PermissionError
    else:
        if server.get("url") != ctx.url or any(
            key in server for key in ("http_headers", "env_http_headers", "command")
        ):
            raise PermissionError
        if url.path == "/oauth/mcp":
            # Native Codex owns OAuth discovery, consent and refresh. Hooks never
            # read its credentials or use the direct HTTP client for this route.
            if (url.scheme != "https" or ctx.auto or any(
                key in server for key in ("bearer_token_env_var", "oauth_client_secret")
            )):
                raise PermissionError
        elif url.path != "/mcp" or server.get("bearer_token_env_var") != TOKEN:
            raise PermissionError
    return server, url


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
            if "start_key" in args:
                attempt.update(start_key=args["start_key"], turn=d["work"]["turn"])
            if "topic" in args and (head := mem["topic_check"].get("head")):
                attempt["heads"] = [head]
        mem.pop("topic_check", None)
        previous = mem.get("last_save", {})
        if previous.get("input") == attempt["input"]:
            attempt["id"] = previous["id"]
        d["pending_save"] = attempt
    mem.pop("verified", None)
    d["checks"].pop("memory", None)
    d.update(active=True, outcome="pending")


def require_readback(d):
    """Retain the last unconsumed receipt across a turn or session boundary."""
    mem = d["memory"]
    if mem.get("written") and mem.get("last_save"):
        d.setdefault("pending_save", dict(mem["last_save"]))
    mem.pop("verified", None)
    d["checks"].pop("memory", None)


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
    for key in ("access", "oauth_write", "project_write", "origins", "candidates", "revisable", "topic_check",
                "personal_references", "server_mode"):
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
                or (ctx.bridge and project not in read_json(Path(ctx.policy))["projects"])):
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
    """A change after registration also invalidates any previous grant in this turn."""
    if ctx.memory_scope == "local":
        return True
    try:
        _, url = connection(ctx)
        return url
    except ERRORS:
        reset_access(d["memory"])
        d["memory"]["health"] = "unverified"
        require_readback(d)
        d.pop("save_calls", None)
        return None


def refusal(ctx, d, tool, args):
    """Return a fixed reason key, or None to permit the call. This is the only decision."""
    if not ctx.project or ctx.memory_scope == "local":
        return "local"
    if not isinstance(args, dict):
        return "arguments"
    if tool not in READ_ARGS and tool not in WRITE:
        return "tool"
    url = connection_ready(ctx, d)
    if not url:
        return "connection"
    if tool == "memory_projects":
        return "arguments" if args else None
    if tool == "memory_get" and "refs" in args and not artifacts.reference_read_allowed(ctx, d, args):
        return "arguments"
    mem = d["memory"]
    # Older clients cached project access without verifying the account mode.
    if ctx.requires_mode:
        if mem.get("server_mode") != ctx.memory_scope:
            return "mode" if mem.get("server_mode") else "projects"
        if tool in READ_ARGS:
            return scoped_refusal(ctx, d, tool, args)
    if args.get("project") != ctx.project:
        return "project"
    if args.get("shared", False) is not False:
        return "scope"
    if tool in READ_ARGS:
        return read_refusal(tool, args)
    if ctx.mode != "write" or d.get("no_save"):
        return "readonly"
    work_key = d.get("work", {}).get("start_key")
    if work_key and tool in ("memory_session_start", "memory_session_end"):
        return "session"
    if tool == artifacts.LINK:
        return access_refusal(mem) or artifacts.link_refusal(ctx, d, args)
    if d.get("pending_save") and (d["pending_save"].get("link")
                                  or ctx.requires_mode and tool not in STORES):
        return "pending"
    if args.get("agent") != AGENT or args.get("device", ctx.device) != ctx.device:
        return "identity"
    if ctx.requires_mode:
        if reason := access_refusal(mem):
            return reason
    elif url.path == "/oauth/mcp" and mem.get("oauth_write") is not True and tool != "memory_session_end":
        return "role" if mem.get("access") else "projects"
    if tool == "memory_session_end":
        fields = {"project", "agent", "session_id", "summary"}
        selected = d.get("selected_close")
        if selected and not ctx.auto:
            return None if set(args) == fields and closures.matches(ctx, d, args) else "close"
        if not mem.get("id") or args.get("session_id") != mem.get("id"):
            return "session"
        if args.get("summary") not in PUBLIC_SUMMARY.values():
            return "close"
        return "arguments" if set(args) - fields else None
    if ctx.requires_mode and args.get("device") != ctx.device:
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
                         "session_id", "start_key", "title", "content", "importance"}
                or not args.get("content") or not args.get("title")):
            return "arguments"
        if mem.get("closed"):
            return "closed"
        if args.get("scope") != ctx.memory_scope:
            return "scope"
        if work_key or "start_key" in args:
            import work
            if (not work_key or args.get("start_key") != work_key or "session_id" in args
                    or args.get("type") in ("task", "episode") or work.session(ctx) != work_key
                    or not work.allowed(ctx)):
                return "session"
        elif not mem.get("id") or args.get("session_id") != mem["id"]:
            return "session"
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
    if ctx.requires_mode:
        reset_access(mem)
        mode = obj.get("mode")
        if mode != ctx.memory_scope:
            mem.update(health="unverified", server_mode=mode if mode in ("shared", "personal") else "unknown")
            require_readback(d)
            return mode_warning(ctx, mem)
    if not isinstance(obj.get("projects"), list) or ctx.project not in obj["projects"]:
        raise PermissionError
    if ctx.requires_mode or urlsplit(ctx.url).path == "/oauth/mcp":
        access = obj.get("project_access")
        rows = [row for row in access if isinstance(row, dict)
                and row.get("project") == ctx.project] if isinstance(access, list) else []
        if ctx.requires_mode and (obj["projects"].count(ctx.project) != 1 or len(rows) != 1
                                  or rows[0].get("role") not in ("read", "write")):
            raise PermissionError
        # A local write policy is only a ceiling. Version 2 uses the effective
        # grant on all transports, including a bridge with a narrower server role.
        writable = (len(rows) == 1 and rows[0].get("role") == "write"
                    and rows[0].get("write_consent_required") is False)
        mem["project_write" if ctx.requires_mode else "oauth_write"] = writable
    if ctx.requires_mode:
        # The owner's other projects are never eligible personal origins.
        projects = {ctx.project}
        if ctx.memory_scope == "shared":
            projects = {p for p in obj["projects"] if isinstance(p, str) and p}
            if ctx.bridge:
                projects.intersection_update(read_json(Path(ctx.policy))["projects"])
            if len(projects) > 512:
                raise RPCError
        mem["origins"] = sorted(digest(p) for p in projects)
        mem["server_mode"] = ctx.memory_scope
        if ctx.memory_scope == "personal" and obj.get("personal_references") is True:
            mem["personal_references"] = True
    mem["access"] = True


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
            if ctx.requires_mode:
                remember_candidates(ctx, mem, obj)
                artifacts.remember_topic(mem, args, obj)
            mem.update(health="ready" if mem.get("id") else "read")
        elif ctx.requires_mode and tool in ("memory_search", "memory_by_pr"):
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
            if pending.get("start_key"):
                if (not SESSION.fullmatch(obj["session_id"]) or type(obj.get("duplicate")) is not bool
                        or pending.get("session_id") not in (None, obj["session_id"])):
                    raise ValueError
                pending.update(session_id=obj["session_id"], duplicate=obj["duplicate"])
            pending["id"] = obj["id"]
            mem["last_save"] = dict(pending)
            if tool == "memory_save":
                mem["written"] = obj["id"]
            mem.pop("revisable", None)
        elif tool == "memory_get":
            if ctx.requires_mode:
                record = obj["memory"]
                if (record.get("id") != args["id"] or record.get("project") != args["project"]
                        or record.get("scope") != ctx.memory_scope or record.get("status") != "active"
                        or (ctx.memory_scope == "personal" and not personal(ctx, record))):
                    return f"Discard this result. Its ID, origin or active {ctx.memory_scope} scope was not verified."
            if "history" in args and ctx.requires_mode and not artifacts.valid_history(args, obj):
                return "Discard this result. The prior revisions could not be verified."
            pending = d.get("pending_save")
            if (pending and args["project"] == ctx.project
                    and pending.get("id", args["id"]) == args["id"]):
                proof = pending
                if pending.get("start_key"):
                    import work
                    proof = work.origin(pending, obj)
                if matches(ctx, proof, obj, args["id"], selected="refs" in args):
                    if proof is not pending:
                        d.pop("pending_save")
                        mem.pop("written", None)
                        mem["health"] = "read"
                        return "Existing record verified in another session. Omit it from derived."
                    verified(d, args["id"])
                elif (pending.get("references") and mem.get("personal_references") is True
                      and "refs" not in args and not artifacts.references_match(pending, obj, False)):
                    return ("References unverified. Read the same ID with memory_get and the exact refs "
                            "from the original write. Do not repeat the write.")
                elif ctx.requires_mode and not pending.get("id"):
                    return "This candidate does not verify the outstanding save."
                else:
                    raise ValueError
            if ctx.requires_mode and args["project"] == ctx.project:
                revision.remember(mem, obj)
        elif tool == "memory_session_end":
            if obj["session_id"] != args["session_id"]:
                raise ValueError
            if obj["session_id"] == d.get("selected_close", {}).get("session_id"):
                closures.check(ctx, d, confirm=True)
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


def personal(ctx, record):
    return (record.get("project") == ctx.project and record.get("scope") == "personal"
            and record.get("status") == "active"
            and (not ctx.bridge or subject_hash(record) == ctx.subject_hash))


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
    if key := d.get("work", {}).get("start_key"):
        details += f" Use start_key={key} only for durable knowledge. Pantry handles work sessions."
    elif mem.get("id"):
        details += " Session " + mem["id"] + "."
    elif mem.get("request") and ctx.memory_scope == "shared":
        details += " Use start request_id " + mem["request"] + " if authorized."
    if revision.automatic(ctx):
        details += " Personal record updates approved for this checkout."
    pending = d.get("pending_save")
    if pending:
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
    if d.get("close_queue") and not ctx.auto:
        details += " Pending manual closures. Use the status checkpoint to review."
    return details


def matches(ctx, pending, obj, mid, *, selected=False):
    m = obj["memory"]
    if ctx.memory_scope == "shared":
        valid = (m.get("project") == ctx.project and m.get("scope") == "shared"
                 and m.get("status") == "active"
                 and (not ctx.bridge or subject_hash(m) == ctx.subject_hash))
    else:
        valid = ctx.memory_scope == "personal" and personal(ctx, m)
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
        and (not ctx.requires_mode or m.get("device") == ctx.device)
        and valid
        and pending.get("session_id")
        and save_fingerprint(dict(m, session_id=None if pending.get("start_key") else pending["session_id"]))
        == pending["fingerprint"]
        and any(link.get("relation") == "IN_SESSION"
                and link.get("direction", None if ctx.requires_mode else "out") == "out"
                and link.get("target") == pending["session_id"]
                for link in obj.get("links", []))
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
        if not mem.get("id"):
            mem["health"] = "read"
    else:
        mem["written"] = mid


def verify(ctx, d, mid):
    mem = d["memory"]
    pending = d.get("pending_save")
    if not pending:
        return mem.get("verified") == mid
    return False


def repository_connection(root, automatic=False, *, creating=False):
    from types import SimpleNamespace
    server = configured_server()
    _, url = connection(SimpleNamespace(url=server["url"], bridge=None, auto=False))
    names = {"pantry_repository", "memory_projects", "memory_context", "memory_get",
             "memory_search", "memory_save"}
    if automatic or creating:
        names.add("pantry_workspaces")
    if creating:
        names.add("pantry_connect")
    if (set(server) - {"url", "enabled", "tools", "enabled_tools", "disabled_tools", "default_tools_approval_mode"}
            or server.get("default_tools_approval_mode", "prompt") != "prompt"
            or url.path != "/oauth/mcp" or CODEX.is_relative_to(root)
            or names.intersection(server.get("disabled_tools", []))
            or ("enabled_tools" in server and names.difference(server["enabled_tools"]))):
        raise PermissionError
    return dict(url=server["url"], pin=digest(json.dumps([SERVER, server], sort_keys=True)))
