"""Pin the user's Antigravity MCP definition. Never launch the server or read OAuth credentials."""
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit

from state import AGENT, AGY, digest, read_json, trusted_file

SERVER = "my-zeta4g"
CONSENT_HEADER = "x-zeta4g-memory-consent"
TLS_ENV = {
    "ZETA4G_TRANSPORT_TRUST_DOMAIN", "ZETA4G_TRANSPORT_CLUSTER_ID",
    "ZETA4G_MCP_UPSTREAM_ROOTS_REF", "ZETA4G_MCP_UPSTREAM_CRLS_REF",
    "ZETA4G_MCP_WORKLOAD_ROOTS_REF", "ZETA4G_MCP_WORKLOAD_CRLS_REF",
    "ZETA4G_MCP_WORKLOAD_CERT_REF", "ZETA4G_MCP_WORKLOAD_KEY_REF",
}


# Host controls that do not select a different server. They are still pinned.
OPTIONS = {"disabled", "enabledTools", "disabledTools", "tools", "timeoutSeconds"}


def pin(server):
    return digest(json.dumps({k: v for k, v in server.items() if k != "disabled"}, sort_keys=True))


def endpoint(value):
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.port == 0
            or url.username is not None or url.password is not None or url.query or url.fragment
            or url.geturl() != value or any(c.isspace() or c in "$\\" for c in value)):
        raise ValueError
    return url


def bridge(root, server, project, mode):
    if (set(server) - {"command", "args", "env"} - OPTIONS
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
            "subject_hash": digest(binding["subject"]), "server_hash": pin(server)}


def oauth(server):
    """Pin the static connection options without handling a login or token."""
    if set(server) - {"serverUrl", "url", "oauth", "headers"} - OPTIONS or ("serverUrl" in server) == ("url" in server):
        raise PermissionError
    url = server.get("serverUrl", server.get("url"))
    if endpoint(url).path != "/oauth/mcp":
        raise PermissionError
    if "oauth" in server:
        options = server["oauth"]
        if (not isinstance(options, dict) or set(options) != {"clientId"} or not isinstance(options["clientId"], str)
                or not re.fullmatch(r"[A-Za-z0-9._:~-]{1,128}", options["clientId"])):
            raise PermissionError
    if "headers" in server:
        # A discovery hint never supplies a project grant or authorizes a write.
        headers = server["headers"]
        if not isinstance(headers, dict) or len(headers) > 1:
            raise PermissionError
        for name, value in headers.items():
            if not name.isascii() or name.lower() != CONSENT_HEADER or value != "read-write":
                raise PermissionError
    return {"transport": "oauth", "url": url, "server_hash": pin(server)}


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def servers(path):
    if trusted_file(path, private=False).stat().st_size > 1024 * 1024:
        raise ValueError
    found = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys).get("mcpServers", {})
    if not isinstance(found, dict):
        raise ValueError
    return found


WORKSPACES = (".agents", ".agent", "_agents", "_agent")


def reserved(name):
    return name.strip().lower().replace("_", "-") == SERVER


def reject_reserved(config_path):
    if os.path.lexists(config_path) and any(reserved(name) for name in servers(config_path)):
        raise PermissionError


def scan_plugins(plugins_dir):
    if not os.path.lexists(plugins_dir):
        return
    if plugins_dir.is_symlink() or not plugins_dir.is_dir():
        raise PermissionError
    for child in plugins_dir.iterdir():
        if child.is_symlink():
            raise PermissionError
        if child.is_dir():
            reject_reserved(child / "mcp_config.json")


def scan_workspace_dir(directory):
    for ws in WORKSPACES:
        base = directory / ws
        if not os.path.lexists(base):
            continue
        if base.is_symlink():
            raise PermissionError
        reject_reserved(base / "mcp_config.json")
        scan_plugins(base / "plugins")


def configured(root, project, mode, cwd=None, *, required=()):
    path = AGY / "mcp_config.json"
    if path.is_relative_to(root):
        raise PermissionError
    # Refuse any workspace or plugin-bundled definition of the reserved server.
    scan_plugins(AGY / "plugins")
    folder = cwd or root
    if folder != root and not folder.is_relative_to(root):
        scan_workspace_dir(folder)
        scan_workspace_dir(root)
    else:
        for directory in (folder, *folder.parents):
            scan_workspace_dir(directory)
            if directory == root:
                break
    found = servers(path)
    if [name for name in found if reserved(name)] != [SERVER]:
        raise PermissionError
    server = found[SERVER]
    if server.get("disabled", False) is not False:
        raise PermissionError
    for key in ("enabledTools", "disabledTools"):
        if not required or key not in server:
            continue
        names = server[key]
        if (not isinstance(names, list) or not all(isinstance(n, str) for n in names)
                or (set(required).difference(names) if key == "enabledTools" else set(required).intersection(names))):
            raise PermissionError
    return bridge(root, server, project, mode) if "command" in server else oauth(server)


def matches(ctx):
    return ctx.connection == configured(ctx.root, ctx.project, ctx.mode, getattr(ctx, "outside", ctx.cwd))


def origins(ctx, projects):
    if ctx.connection["transport"] == "stdio":
        return projects.intersection(read_json(Path(ctx.connection["memory_policy"]))["projects"])
    return projects


def same_subject(ctx, record):
    if ctx.connection["transport"] != "stdio":
        return True
    subject = record.get("subject")
    return isinstance(subject, str) and digest(subject) == ctx.connection["subject_hash"]
