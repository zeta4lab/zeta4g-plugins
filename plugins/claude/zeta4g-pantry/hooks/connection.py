"""Pin the user's Claude MCP definition. Never launch the server or read OAuth credentials."""
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit

from state import AGENT, CLAUDE, HOME, digest, read_json, trusted_file

SERVER = "my-zeta4g"
CONSENT_HEADER = "x-zeta4g-memory-consent"
TLS_ENV = {
    "ZETA4G_TRANSPORT_TRUST_DOMAIN", "ZETA4G_TRANSPORT_CLUSTER_ID",
    "ZETA4G_MCP_UPSTREAM_ROOTS_REF", "ZETA4G_MCP_UPSTREAM_CRLS_REF",
    "ZETA4G_MCP_WORKLOAD_ROOTS_REF", "ZETA4G_MCP_WORKLOAD_CRLS_REF",
    "ZETA4G_MCP_WORKLOAD_CERT_REF", "ZETA4G_MCP_WORKLOAD_KEY_REF",
}


def endpoint(value):
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.port == 0
            or url.username is not None or url.password is not None or url.query or url.fragment
            or url.geturl() != value or any(c.isspace() or c in "$\\" for c in value)):
        raise ValueError
    return url


def bridge(root, server, project, mode):
    if (set(server) - {"type", "command", "args", "env"}
            or set(server.get("env", {})) - TLS_ENV):
        raise PermissionError
    command = Path(server["command"])
    path = command.resolve(strict=True)
    st = path.stat()
    if (not command.is_absolute() or command.name != "zeta4g-mcp" or command.is_relative_to(root)
            or command.parent.resolve().is_relative_to(root) or path.is_relative_to(root)
            or not stat.S_ISREG(st.st_mode) or st.st_uid not in (0, os.getuid())
            or st.st_mode & 0o022 or not os.access(command, os.X_OK)):
        raise PermissionError
    args = server["args"]
    if len(args) != 4 or args[::2] != ["--server-url", "--memory-policy"]:
        raise ValueError
    url = endpoint(args[1])
    policy = Path(args[3])
    if (url.hostname != "127.0.0.1" or url.path or not url.port or not policy.is_absolute()
            or policy.is_relative_to(root)):
        raise PermissionError
    binding = read_json(policy)
    if (binding["agent"] != AGENT or not isinstance(binding["subject"], str)
            or not binding["subject"].strip() or not isinstance(binding["projects"], list)
            or project not in binding["projects"] or binding["role"] not in ("read", "write")
            or (mode == "write" and binding["role"] != "write")):
        raise PermissionError
    return {"transport": "stdio", "url": args[1], "memory_policy": str(policy),
            "subject_hash": digest(binding["subject"]), "server_hash": digest(json.dumps(server, sort_keys=True))}


def oauth(server):
    """Pin Claude's static OAuth options without handling its login or tokens."""
    if set(server) - {"type", "url", "oauth", "headers"}:
        raise PermissionError
    binding = {"transport": "oauth", "url": server["url"]}
    if "oauth" not in server and "headers" not in server:
        # Preserve the original beta.7 policy and checkpoint directory.
        return binding
    if "oauth" in server:
        options = server["oauth"]
        if not isinstance(options, dict) or not options or set(options) - {"clientId", "callbackPort"}:
            raise PermissionError
        if "clientId" in options:
            client = options["clientId"]
            if not isinstance(client, str) or not re.fullmatch(r"[A-Za-z0-9._:~-]{1,128}", client):
                raise PermissionError
        if "callbackPort" in options:
            port = options["callbackPort"]
            if type(port) is not int or not 1 <= port <= 65535:
                raise PermissionError
    if "headers" in server:
        # A discovery hint never supplies a project grant or authorizes a write.
        headers = server["headers"]
        if not isinstance(headers, dict) or len(headers) != 1:
            raise PermissionError
        (name, value), = headers.items()
        if not name.isascii() or name.lower() != CONSENT_HEADER or value != "read-write":
            raise PermissionError
        server = dict(server, headers={CONSENT_HEADER: value})
    binding["server_hash"] = digest(json.dumps(server, sort_keys=True))
    return binding


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def configured(root, project, mode):
    path = HOME / ".claude.json" if CLAUDE == HOME / ".claude" else CLAUDE / ".claude.json"
    if path.is_relative_to(root) or trusted_file(path).stat().st_size > 8 * 1024 * 1024:
        raise ValueError
    servers = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)["mcpServers"]
    if SERVER.replace("-", "_") in servers:
        raise PermissionError
    server = servers[SERVER]
    if server.get("type") == "stdio":
        return bridge(root, server, project, mode)
    if server.get("type") not in ("http", "streamable-http"):
        raise PermissionError
    url = endpoint(server["url"])
    if url.path == "/oauth/mcp":
        return oauth(server)
    if (url.path == "/mcp" and set(server) == {"url", "type", "headers"}
            and server["headers"] == {"Authorization": "Bearer ${Z4_MEMORY_TOKEN}"}):
        return {"transport": "bearer", "url": server["url"]}
    raise PermissionError


def matches(ctx):
    return ctx.connection == configured(ctx.root, ctx.project, ctx.mode)


def origins(ctx, projects):
    if ctx.connection["transport"] == "stdio":
        return projects.intersection(read_json(Path(ctx.connection["memory_policy"]))["projects"])
    return projects


def same_subject(ctx, record):
    if ctx.connection["transport"] != "stdio":
        return True
    subject = record.get("subject")
    return isinstance(subject, str) and digest(subject) == ctx.connection["subject_hash"]


def repository_connection(root, automatic=False, *, creating=False):
    current = configured(root, "", "write")
    if current["transport"] != "oauth":
        raise PermissionError
    return current
