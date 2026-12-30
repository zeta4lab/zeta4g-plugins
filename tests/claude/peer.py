"""Synthetic native tools for the disposable Claude Code session test."""
import json
from pathlib import Path
import sys


def response(request, record, personal=None):
    if "id" not in request:
        return None
    schemas = {"memory_projects": {}, "memory_context": {"project": {"type": "string"},
                                                         "shared": {"type": "boolean"}}}
    if personal:
        common = ("project", "agent", "device", "request_id")
        for name, keys in {
                "memory_session_start": common,
                "memory_save": common + ("session_id", "scope", "type", "title", "content",
                                         "autosave_revision", "start_request_id"),
                "memory_get": ("project", "id")}.items():
            schemas[name] = {key: {"type": "string"} for key in keys}
        if getattr(personal, "registered", False):
            for props in schemas.values():
                props["repository_binding"] = {"type":"string"}
            schemas["pantry_repository"] = {"repository": {"type": "string"}}
            if getattr(personal, "workspace", False):
                schemas["pantry_repository"]["workspace"] = {"type": "string"}
                schemas["pantry_workspaces"] = {}
                schemas["pantry_connect"] = schemas["pantry_repository"].copy()
    method = request["method"]
    params = request.get("params", {})
    if method == "initialize":
        result = {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fixture", "version": "0.0.1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": name, "description": "Synthetic local fixture",
                             "inputSchema": {"type": "object", "properties": props}}
                            for name, props in schemas.items()]}
    elif method == "tools/call":
        name = params["name"]
        if personal:
            reply = personal.respond(name, params["arguments"])
        elif name == "memory_projects":
            reply = dict(mode="personal", projects=["alpha"], project_access=[
                dict(project="alpha", role="read", write_consent_required=False)])
        elif name == "memory_context" and params["arguments"] == dict(project="alpha", shared=False):
            reply = {"memories": []}
        else:
            raise ValueError
        with record.open("a") as log:
            print(name, file=log)
        result = {"content": [{"type": "text", "text": json.dumps(reply)}], "structuredContent": reply}
    elif method == "ping":
        result = {}
    else:
        return None
    return {"jsonrpc": "2.0", "id": request["id"], "result": result}


def run():
    home = Path.home().resolve()
    record = home / "synthetic"
    if Path(__file__).resolve() != home / "zeta4g-mcp" or not record.exists():
        raise SystemExit("Use the disposable profile")
    for line in sys.stdin:
        reply = response(json.loads(line), record)
        if reply is not None:
            print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    run()
