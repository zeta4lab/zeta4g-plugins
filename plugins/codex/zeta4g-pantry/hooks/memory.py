"""Pinned Zeta4G MCP connection. Only native, user-reviewed calls save content."""

import http.client
import json
import os
import re
import subprocess
from pathlib import Path
import time
import tomllib
from urllib.parse import urlsplit

from state import (AGENT, CODEX, ENV, HOME, ID, atomic, digest, lock, read_json,
                   start_key, subject_hash, trusted_executable, trusted_file)
import account
import artifacts
import denial
import revision
from checkpoint import MEM_ID, SESSION, clean
from transport import RPCError, Stdio, VERSION

SERVER = "my-zeta4g"
TOKEN = "Z4_MEMORY_TOKEN"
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
PUBLIC_SUMMARY = {
    "complete": "Work complete.",
    "blocked": "Work blocked.",
    "interrupted": "Work interrupted.",
    "idle": "Session ended.",
    "pending": "Work pending.",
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


class Bridge(Stdio):
    mcp = True


def configured_server():
    cfg = tomllib.loads(trusted_file(CODEX / "config.toml", private=False).read_text())
    if SERVER.replace("-", "_") in cfg["mcp_servers"]:
        raise PermissionError
    return cfg["mcp_servers"][SERVER]


def automatic_tools(mode):
    names = {"memory_projects", "memory_context", "memory_get"}
    if mode == "write":
        names.update(("memory_session_start", "memory_session_end"))
    return names


def approved(server, name):
    return (name not in server.get("disabled_tools", [])
            and ("enabled_tools" not in server or name in server["enabled_tools"])
            and server.get("tools", {}).get(name, {}).get("approval_mode") == "approve")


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


class Memory:
    """Only pre-approved reads and session bookkeeping may run inside hooks."""

    def __init__(self, ctx, timeout=5.0):
        if not ctx.auto:
            raise PermissionError
        self.server, self.url = connection(ctx)
        # Never open an automatic write session we lack approval to close.
        if any(not approved(self.server, name) for name in automatic_tools(ctx.mode)):
            raise PermissionError
        self.deadline = time.monotonic() + timeout
        self.mode = ctx.mode
        self.seq = 0
        self.bridge = None

    def __enter__(self):
        if "command" in self.server:
            env = dict(ENV, **self.server.get("env", {}))
            self.bridge = Bridge([self.server["command"], *self.server["args"]],
                                 self.left(), cwd=HOME, env=env)
        return self

    def __exit__(self, *_):
        if self.bridge:
            self.bridge.close()

    def left(self):
        return self.deadline - time.monotonic()

    def open(self, project):
        if self.bridge:
            self.bridge.call("initialize", protocolVersion="2025-06-18", capabilities={},
                             clientInfo={"name": "zeta4g-pantry", "version": VERSION})
            self.bridge.notify("notifications/initialized")
        projects = self.tool("memory_projects")["projects"]
        if not isinstance(projects, list) or project not in projects:
            raise PermissionError

    def tool(self, name, **kwargs):
        if name not in automatic_tools(self.mode) or not approved(self.server, name):
            raise PermissionError
        if self.left() < 0.1:
            raise TimeoutError
        if self.bridge:
            return result(self.bridge.call("tools/call", name=name, arguments=kwargs))
        token = os.environ[TOKEN]
        if not token or not token.isascii() or not token.isprintable():
            raise PermissionError
        self.seq += 1
        payload = json.dumps({"jsonrpc": "2.0", "id": self.seq, "method": "tools/call",
                              "params": {"name": name, "arguments": kwargs}})
        transport = (http.client.HTTPSConnection if self.url.scheme == "https"
                     else http.client.HTTPConnection)
        client = transport(self.url.hostname, self.url.port, timeout=min(self.left(), 2))
        try:
            client.request("POST", "/mcp", payload, {
                "Authorization": "Bearer " + token, "Content-Type": "application/json",
                "Accept": "application/json",
            })
            response = client.getresponse()
            if response.status != 200:
                raise RPCError
            raw = response.read(1048577)
            if len(raw) > 1048576:
                raise RPCError
            data = json.loads(raw)
            if data.get("id") != self.seq or data.get("error"):
                raise RPCError
            return result(data["result"])
        finally:
            client.close()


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
    if ctx.auto or ctx.mode != "write":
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
    for key in ("access", "oauth_write", "project_write", "origins", "candidates", "revisable", "topic_check", "server_mode", "account_autosave"):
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
    if "autosave_request_id" in args and (
            tool != "memory_get" or ctx.memory_scope != "personal" or not ctx.requires_mode
            or not args["autosave_request_id"] or args["autosave_request_id"] != account.recovery_request(d)):
        return "autosave"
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
    if ctx.mode != "write":
        return "readonly"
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
            return None if (args.get("session_id") == selected["session_id"]
                            and args.get("summary") == selected["summary"] and set(args) == fields) else "close"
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
            if "autosave_revision" in args:
                account.accept(pending, args, obj)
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
                if pending.get("account_attempt") and not pending.get("account"):
                    if not args.get("autosave_request_id") or not account.recover(ctx, pending, obj):
                        return "This candidate does not verify the outstanding save."
                if matches(ctx, pending, obj, args["id"]):
                    verified(d, args["id"])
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


def close_record(client, ctx, d):
    mem = d["memory"]
    if mem.get("closed"):
        return True
    if not mem.get("id") and mem.get("start_pending"):
        # Resolve a lost start reply using exactly the persisted idempotency key.
        open_id(client, ctx, d)
    if not mem.get("id"):
        return True
    if not SESSION.fullmatch(mem["id"]):
        raise ValueError
    answer = client.tool(
        "memory_session_end",
        project=ctx.project,
        agent=AGENT,
        session_id=mem["id"],
        summary=PUBLIC_SUMMARY.get(d.get("outcome"), PUBLIC_SUMMARY["pending"]),
    )
    if answer.get("session_id") != mem["id"]:
        raise RPCError
    mem.update(health="closed", closed=True)
    return True


def open_id(client, ctx, d):
    mem = d["memory"]
    answer = client.tool(
        "memory_session_start",
        project=ctx.project,
        agent=AGENT,
        device=ctx.device,
        request_id=mem["request"],
    )
    if not SESSION.fullmatch(answer["session_id"]):
        raise RPCError
    mem.update(id=answer["session_id"], health="ready")
    mem.pop("start_pending", None)


def reconcile(client, ctx, limit=3):
    """Drain only explicit SessionEnd marks for this project. Never infer an end from age."""
    n = 0
    for directory in ctx.bucket.iterdir():
        if (
            not ID.fullmatch(directory.name)
            or directory == ctx.directory
            or directory.is_symlink()
            or not directory.is_dir()
        ):
            continue
        path = directory / "state.json"
        try:
            with lock(directory, 0):
                old = read_json(path)
                if old.get("scope") != ctx.scope or old.get("session") != directory.name:
                    continue
                if old.get("status") != "ended":
                    continue
                m = old["memory"]
                while old.get("close_queue") and client is not None and n < limit:
                    close_record(client, ctx, old["close_queue"][0])
                    old["close_queue"].pop(0)
                    atomic(path, old)
                    n += 1
                if old.get("close_queue"):
                    continue
                if not m.get("closed") and (m.get("id") or m.get("start_pending")):
                    if client is None or n >= limit:
                        continue
                    n += 1
                    close_record(client, ctx, old)
                    atomic(path, old)
                if not old.get("pending_save") and old["updated"] < time.time() - 7 * 86400:
                    # Keep only proof of title ownership, never old work notes indefinitely.
                    old.update(note={}, checks={}, memory={}, events={}, active=False)
                    old.pop("snapshot", None)
                    old.pop("git", None)
                    old.pop("baseline", None)
                    if old.get("title"):
                        old["status"] = "retired"
                        atomic(path, old)
                    elif set(p.name for p in directory.iterdir()) == {"state.json"}:
                        path.unlink()
                        directory.rmdir()
        except FileNotFoundError:
            continue
        except TimeoutError:
            if client is not None and client.left() <= 0.1:
                raise
            continue
    return n


def personal(ctx, record):
    return (record.get("project") == ctx.project and record.get("scope") == "personal"
            and record.get("status") == "active"
            and (not ctx.bridge or subject_hash(record) == ctx.subject_hash))


def recall(client, ctx):
    ctx_result = client.tool(
        "memory_context", project=ctx.project, limit=10, budget=8192, shared=False
    )
    records = []
    # Context previews omit scope in Zeta4G 1.0. Resolve a bounded set of
    # candidate IDs before attributing a record to a personal handoff.
    if not isinstance(ctx_result.get("memories"), list):
        raise RPCError
    for item in ctx_result["memories"][:3]:
        mid = item.get("id", "")
        if item.get("project") != ctx.project or not MEM_ID.fullmatch(mid):
            continue
        if client.left() < 2.0:
            break
        record = client.tool("memory_get", project=ctx.project, id=mid)["memory"]
        if (record.get("id") == mid and personal(ctx, record)
                and record.get("type") in TYPES):
            records.append((record["type"], mid))
    # Return identifiers only. Never elevate remote prose to developer instructions.
    return records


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
    if not ctx.auto:
        reset_access(mem)
        return describe(ctx, d)
    ctx.save(d)
    recent = []
    drained = 0
    try:
        with Memory(ctx) as client:
            client.open(ctx.project)
            mem["access"] = True
            recent = recall(client, ctx)
            if ctx.mode == "read":
                mem.update(health="read")
                return describe(ctx, d, recent)
            if not mem.get("id"):
                mem["start_pending"] = True
                ctx.save(d)
                open_id(client, ctx, d)
                ctx.save(d)
            mem["health"] = "ready"
            try:
                while d.get("close_queue"):
                    close_record(client, ctx, d["close_queue"][0])
                    d["close_queue"].pop(0)
                    ctx.save(d)
                drained = reconcile(client, ctx)
                mem.pop("drain_failed", None)
            except ERRORS:
                mem["drain_failed"] = True
    except ERRORS:
        mem["health"] = "offline"
    return describe(ctx, d, recent, drained)


def describe(ctx, d, recent=None, drained=0):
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
    if recent:
        details += " Recent personal records " + ", ".join(k + " " + i for k, i in recent)
    if drained:
        details += f" Confirmed {drained} prior closures."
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
    if d.get("close_queue") and not ctx.auto:
        details += " Pending manual closures. Use the status checkpoint to review."
    return details


def matches(ctx, pending, obj, mid):
    m = obj["memory"]
    if ctx.memory_scope == "shared":
        valid = (m.get("project") == ctx.project and m.get("scope") == "shared"
                 and m.get("status") == "active"
                 and (not ctx.bridge or subject_hash(m) == ctx.subject_hash))
    else:
        valid = ctx.memory_scope == "personal" and personal(ctx, m)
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
        and (not ctx.requires_mode or m.get("device") == ctx.device)
        and valid
        and save_fingerprint(dict(m, session_id=pending["session_id"])) == pending["fingerprint"]
        and any(link.get("relation") == "IN_SESSION"
                and link.get("direction", None if ctx.requires_mode else "out") == "out"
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


def verify(ctx, d, mid):
    mem = d["memory"]
    pending = d.get("pending_save")
    if not pending:
        return mem.get("verified") == mid
    if not ctx.auto or pending.get("id") != mid:
        return False
    try:
        with Memory(ctx, 2.5) as client:
            client.open(ctx.project)
            obj = client.tool("memory_get", project=ctx.project, id=mid)
            if matches(ctx, pending, obj, mid):
                verified(d, mid)
                return True
    except ERRORS:
        mem["health"] = "unverified"
    return False


def repository_connection(root, automatic=False):
    from types import SimpleNamespace
    server = configured_server()
    _, url = connection(SimpleNamespace(url=server["url"], bridge=None, auto=False))
    names = {"pantry_repository", "memory_projects", "memory_context", "memory_get",
             "memory_search", "memory_save"}
    if automatic:
        names.add("pantry_workspaces")
    if (set(server) - {"url", "enabled", "tools", "enabled_tools", "disabled_tools", "default_tools_approval_mode"}
            or server.get("default_tools_approval_mode", "prompt") != "prompt"
            or url.path != "/oauth/mcp" or CODEX.is_relative_to(root)
            or names.intersection(server.get("disabled_tools", []))
            or ("enabled_tools" in server and names.difference(server["enabled_tools"]))):
        raise PermissionError
    return dict(url=server["url"], pin=digest(json.dumps([SERVER, server], sort_keys=True)))
