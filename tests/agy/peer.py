"""Synthetic memory tools for the disposable Antigravity session test."""
import hashlib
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
                                              "start_key", "type", "title", "content")},
    "memory_update": {name: STRING for name in ("project", "agent", "device", "request_id", "id", "title", "content")},
    "memory_get": {"project": STRING, "id": STRING},
}
REPLIES = {
    "memory_projects": dict(mode="personal", projects=["alpha"], project_access=[
        dict(project="alpha", role="write", write_consent_required=False, autosave=False)],
        personal_autosave=dict(version=1, state="unset", revision=None, agent="agy")),
    "memory_context": dict(memories=[]),
    "memory_session_start": dict(session_id=SESSION),
}


def reply_to(name, args, store):
    """Keep saved records on disk. A replay with the same request ID returns the original."""
    context = store.with_name("context.json")
    if name == "memory_context" and context.exists():
        return json.loads(context.read_text())
    if name in REPLIES:
        return REPLIES[name]
    records = json.loads(store.read_text()) if store.exists() else {}
    if name == "memory_save":
        mid = "mem-" + hashlib.sha256(args["request_id"].encode()).hexdigest()[:32]
        if records.setdefault(mid, args) != args:
            raise ValueError
        store.write_text(json.dumps(records))
        return dict(id=mid, duplicate=False, session_id=SESSION)
    record = records[args["id"]]
    if name == "memory_update":
        mid = "mem-" + hashlib.sha256(("update" + args["request_id"]).encode()).hexdigest()[:32]
        records[mid] = dict(record, **{k: v for k, v in args.items() if k != "id"}, supersedes=args["id"])
        store.write_text(json.dumps(records))
        return dict(id=mid)
    links = [dict(relation="IN_SESSION", target=SESSION, direction="out")]
    if "supersedes" in record:
        links.append(dict(relation="SUPERSEDES", target=record["supersedes"], direction="out"))
    return dict(memory=dict(record, id=args["id"], status="active", subject="fixture"), links=links)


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
        reply = reply_to(params["name"], params["arguments"], record.with_name("records.json"))
        return {"content": [{"type": "text", "text": json.dumps(reply)}], "structuredContent": reply}
    return {}


if __name__ == "__main__":
    for line in sys.stdin:
        message = json.loads(line)
        if "id" in message:
            result = response(message, Path(__file__).with_name("synthetic"))
            print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=result)), flush=True)
