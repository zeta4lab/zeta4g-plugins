"""Validate the pinned Codex connection without opening a network connection."""
import json
from pathlib import Path
import tomllib
from urllib.parse import urlsplit

from state import AGENT, CODEX, digest, read_json, subject_hash, trusted_executable, trusted_file

SERVER = "my-zeta4g"
TOKEN = "Z4_MEMORY_TOKEN"


def configured_server():
    cfg = tomllib.loads(trusted_file(CODEX / "config.toml", private=False).read_text())
    if SERVER.replace("-", "_") in cfg["mcp_servers"]:
        raise PermissionError
    return cfg["mcp_servers"][SERVER]


def configured(ctx):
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


def matches(ctx):
    configured(ctx)
    return True


def origins(ctx, projects):
    if ctx.bridge:
        return projects.intersection(read_json(Path(ctx.policy))["projects"])
    return projects


def same_subject(ctx, record):
    return not ctx.bridge or subject_hash(record) == ctx.subject_hash


def repository_connection(root, automatic=False, *, creating=False):
    from types import SimpleNamespace
    server = configured_server()
    _, url = configured(SimpleNamespace(url=server["url"], bridge=None, auto=False))
    names = {"pantry_repository", "memory_brief", "memory_get",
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
