"""Synthetic memory tools for the disposable Antigravity session test."""
import json
from pathlib import Path
import sys

STRING, FLAG = {"type": "string"}, {"type": "boolean"}
SESSION = "ses-" + "b" * 32
SCHEMAS = {
    "memory_projects": {},
    "memory_context": {"project": STRING, "shared": FLAG},
    "memory_session_start": {name: STRING for name in ("project", "agent", "device", "request_id")},
    "memory_save": {name: STRING for name in ("project", "agent", "device", "request_id", "scope",
                                              "session_id", "type", "title", "content")},
}
REPLIES = {
    "memory_projects": dict(mode="personal", projects=["alpha"], project_access=[
        dict(project="alpha", role="write", write_consent_required=False)]),
    "memory_context": dict(memories=[]),
    "memory_session_start": dict(session_id=SESSION),
}


def response(request, record):
    method, params = request["method"], request.get("params", {})
    if method == "initialize":
        return {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                "serverInfo": {"name": "fixture", "version": "0.0.1"}}
    if method == "tools/list":
        return {"tools": [{"name": name, "description": "Synthetic local fixture",
                           "inputSchema": {"type": "object", "properties": props}}
                          for name, props in SCHEMAS.items()]}
    if method == "tools/call":
        with record.open("a") as log:
            print(params["name"], json.dumps(params["arguments"], sort_keys=True), file=log)
        reply = REPLIES[params["name"]]
        return {"content": [{"type": "text", "text": json.dumps(reply)}], "structuredContent": reply}
    return {}


if __name__ == "__main__":
    for line in sys.stdin:
        message = json.loads(line)
        if "id" in message:
            result = response(message, Path(__file__).with_name("synthetic"))
            print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=result)), flush=True)
