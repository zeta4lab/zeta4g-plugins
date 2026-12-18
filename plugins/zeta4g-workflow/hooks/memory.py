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

from state import AGENT, CODEX, ENV, HOME, ID, SESSION, atomic, digest, lock, read_json, start_key, trusted_file
from checkpoint import MEM_ID, clean
from transport import RPCError, Stdio

SERVER = "my-zeta4g"
TOKEN = "Z4_MEMORY_TOKEN"
READ = {"memory_projects", "memory_context", "memory_get", "memory_search", "memory_stats"}
WRITE = {
    "memory_session_start",
    "memory_save",
    "memory_session_end",
}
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


def connection(ctx):
    """Require the same transport and destination as the user's named connection."""
    cfg = tomllib.loads(trusted_file(CODEX / "config.toml", private=False).read_text())
    if SERVER.replace("-", "_") in cfg["mcp_servers"]:
        raise PermissionError
    server = cfg["mcp_servers"][SERVER]
    url = urlsplit(ctx.url)
    if (not url.hostname or url.username is not None or url.password is not None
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
        binary = Path(ctx.bridge)
        if (binary.name != "zeta4g-mcp" or not binary.is_absolute()
                or binary.resolve().is_relative_to(ctx.root)
                or binary.stat().st_uid not in (0, os.getuid())
                or binary.stat().st_mode & 0o022):
            raise PermissionError
        policy = read_json(Path(ctx.policy))
        if (not isinstance(policy["projects"], list) or ctx.project not in policy["projects"]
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
    elif (url.path != "/mcp" or server.get("url") != ctx.url
          or server.get("bearer_token_env_var") != TOKEN
          or any(key in server for key in ("http_headers", "env_http_headers", "command"))):
        raise PermissionError
    return server, url


class Memory:
    """Only pre-approved reads and session bookkeeping may run inside hooks."""

    def __init__(self, ctx, timeout=5.0):
        if not ctx.auto:
            raise PermissionError
        self.server, self.url = connection(ctx)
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
                             clientInfo={"name": "zeta4g-workflow", "version": "0.2.0"})
            self.bridge.notify("notifications/initialized")
        projects = self.tool("memory_projects")["projects"]
        if not isinstance(projects, list) or project not in projects:
            raise PermissionError

    def tool(self, name, **kwargs):
        permitted = {"memory_projects", "memory_context", "memory_get"}
        if self.mode == "write":
            permitted.update(("memory_session_start", "memory_session_end"))
        if (name not in permitted or name in self.server.get("disabled_tools", [])
                or name not in self.server.get("enabled_tools", permitted)
                or self.server.get("tools", {}).get(name, {}).get("approval_mode") != "approve"):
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


def allowed(ctx, d, tool, args):
    if not ctx.project or not isinstance(args, dict) or tool not in READ | WRITE:
        return False
    connection(ctx)
    if tool == "memory_projects":
        return not args
    if args.get("project") != ctx.project or args.get("shared", False) is not False:
        return False
    if tool == "memory_search":
        try:
            clean(args.get("query"), 256)
        except (ValueError, TypeError):
            return False
    if tool in READ:
        return True
    if ctx.mode != "write":
        return False
    if args.get("agent") != AGENT or args.get("device", ctx.device) != ctx.device:
        return False
    mem = d["memory"]
    if tool == "memory_session_end":
        return (
            bool(mem.get("id"))
            and args.get("session_id") == mem.get("id")
            and args.get("summary") in PUBLIC_SUMMARY.values()
            and not set(args) - {"project", "agent", "session_id", "summary"}
        )
    if not re.fullmatch("[a-zA-Z0-9._-]{1,120}", args.get("request_id", "")):
        return False
    if tool == "memory_session_start":
        return (
            not mem.get("id")
            and args.get("request_id") == mem.get("request", "zw-" + ctx.sid)
            and not set(args) - {"project", "agent", "request_id", "device"}
        )
    if tool == "memory_save":
        if (set(args) - {"agent", "device", "request_id", "type", "project", "scope",
                         "session_id", "title", "content", "importance"}
                or not args.get("content") or not args.get("title") or mem.get("closed")):
            return False
        prior = mem.get("last_save", {})
        if prior.get("fingerprint") == save_fingerprint(args) and prior.get("key") != digest(
            args["request_id"]
        ):
            return False
        if (
            not mem.get("id")
            or args.get("session_id") != mem["id"]
            or args.get("scope") != "personal"
            or args.get("refs")
            or args.get("topic")
            or args.get("type") not in TYPES
        ):
            return False
    try:
        for k, limit in [("title", 150), ("content", 3000)]:
            if k in args:
                clean(args[k], limit)
        return True
    except (ValueError, TypeError):
        return False


def observe(ctx, d, tool, args, response):
    if not allowed(ctx, d, tool, args):
        return
    mem = d["memory"]
    try:
        obj = result(response)
        if tool == "memory_projects":
            if ctx.project not in obj.get("projects", []):
                raise PermissionError
            mem["access"] = True
        elif tool == "memory_context" and mem.get("access") and "memories" in obj:
            mem.update(health="ready" if mem.get("id") else "read")
        elif tool == "memory_session_start" and SESSION.fullmatch(obj["session_id"]):
            mem.update(id=obj["session_id"], health="ready")
        elif tool == "memory_save" and MEM_ID.fullmatch(obj["id"]):
            mem["last_save"] = {
                "key": digest(args["request_id"]),
                "fingerprint": save_fingerprint(args),
            }
            mem["written"] = obj["id"]
            mem.pop("verified", None)
        elif tool == "memory_get" and args["id"] == mem.get("written"):
            if matches(ctx, mem, obj, args["id"]):
                mem.update(verified=args["id"], health="ready")
            else:
                mem.update(health="unverified")
                mem.pop("verified", None)
        elif tool == "memory_session_end" and obj["session_id"] == mem["id"]:
            mem.update(closed=True, health="closed")
    except ERRORS:
        mem["health"] = "unverified"
        mem.pop("verified", None)
        if tool == "memory_projects":
            mem.pop("access", None)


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
                if old["updated"] < time.time() - 7 * 86400:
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


def recall(client, ctx):
    ctx_result = client.tool(
        "memory_context", project=ctx.project, limit=10, budget=8192, shared=False
    )
    records = []
    # Context previews omit scope in Zeta4G 1.0. Resolve a bounded set of
    # candidate IDs before attributing a record to a personal handoff.
    for item in ctx_result.get("memories", [])[:3]:
        mid = item.get("id", "")
        if item.get("project") != ctx.project or not MEM_ID.fullmatch(mid):
            continue
        if client.left() < 2.0:
            break
        record = client.tool("memory_get", project=ctx.project, id=mid)["memory"]
        if (record.get("id") == mid and record.get("project") == ctx.project
                and record.get("scope") == "personal" and record.get("status") == "active"
                and record.get("type") in TYPES):
            records.append((record["type"], mid))
    # Return identifiers only. Never elevate remote prose to developer instructions.
    return records


def start(ctx, d):
    mem = d["memory"]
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
        mem.pop("access", None)
        mem["health"] = "manual"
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
    details = f"{SERVER} project={ctx.project} agent={AGENT} device={ctx.device} mode={ctx.mode}."
    details += " Status " + mem.get("health", "offline") + "."
    if mem.get("id"):
        details += " Session " + mem["id"] + "."
    elif mem.get("request"):
        details += " Use start request_id " + mem["request"] + " if authorized."
    if recent:
        details += " Recent personal records " + ", ".join(k + " " + i for k, i in recent)
    if drained:
        details += f" Confirmed {drained} prior closures."
    return details


def matches(ctx, mem, obj, mid):
    m = obj["memory"]
    return (
        m.get("id") == mid == mem.get("written")
        and m.get("project") == ctx.project
        and m.get("agent") == AGENT
        and m.get("scope") == "personal"
        and m.get("status") == "active"
        and save_fingerprint(dict(m, session_id=mem["id"])) == mem["last_save"]["fingerprint"]
        and any(link.get("relation") == "IN_SESSION" and link.get("target") == mem["id"]
                for link in obj.get("links", []))
    )


def verify(ctx, d, mid):
    mem = d["memory"]
    if not (ctx.project and mem.get("id") and mid == mem.get("written")):
        return False
    if mem.get("verified") == mid:
        return True
    if not ctx.auto:
        return False
    try:
        with Memory(ctx, 2.5) as client:
            client.open(ctx.project)
            obj = client.tool("memory_get", project=ctx.project, id=mid)
            if matches(ctx, mem, obj, mid):
                mem.update(verified=mid, health="ready")
                return True
    except ERRORS:
        mem["health"] = "unverified"
    return False
