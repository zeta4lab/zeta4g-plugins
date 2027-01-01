"""Synthetic stdio peer used only under a disposable test home."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PERSONAL = "mem-" + "a" * 32
PUBLIC = "mem-" + "b" * 32
RECORD = ROOT / "synthetic-record"
PERSONAL_ACCOUNT = ROOT / "personal-account"


def tool(name, args):
    """Two forms of brief, with independent knowledge across devices."""
    with (ROOT / "requests").open("a") as log:
        log.write(json.dumps([name, args]) + "\n")
    personal = PERSONAL_ACCOUNT.exists()
    mode = "personal" if personal else "shared"
    if name == "memory_brief" and not args:
        row = dict(project="alpha", role="write", write_consent_required=False)
        grant = dict(mode=mode, projects=["alpha"], project_access=[row])
        if personal:
            grant["personal_references"] = True
            if (ROOT / "records-policy").exists():
                row["autosave"] = False
                grant["personal_autosave"] = dict(agent="codex", version=1, state="unset", revision=None)
        return grant
    if args["project"] != "alpha":
        raise ValueError
    store = ROOT / "personal-records" if personal else RECORD
    records = json.loads(store.read_text()) if store.exists() else {}
    if name in ("memory_brief", "memory_search") and args["shared"] is not personal:
        result = dict(memories=[dict(id=mid, project=row["project"]) for mid, row in records.items()
                                if args.get("query", "") in row["content"]])
        if name == "memory_brief":
            result.update(sessions=[], artifacts=[], stats=dict(project="alpha", sessions=0, memories=len(records),
                          active=len(records), active_by_type=dict(procedure=len(records))))
        return result
    if name == "memory_save" and args["scope"] == mode and args["basis"] == "verified":
        mid = "mem-" + hashlib.sha256(args["request_id"].encode()).hexdigest()[:32]
        if records.setdefault(mid, args) != args:
            raise ValueError
        store.write_text(json.dumps(records))
        return dict(id=mid, similar=[])
    if name == "memory_get":
        return dict(items=[dict(memory=dict(records[mid], id=mid, status="active", subject="testing"), links=[])
                           if mid in records else None for mid in args["ids"]])
    raise ValueError


def run():
    if ROOT != Path.home().resolve() or Path(__file__).name != "zeta4g-mcp":
        raise SystemExit("Use the disposable lab")
    for line in sys.stdin:
        request = json.loads(line)
        if request["jsonrpc"] != "2.0":
            raise ValueError
        method = request["method"]
        params = request.get("params", {})
        if method == "initialize":
            result = {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                      "serverInfo": {"name": "fixture", "version": "0.0.1"}}
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            operations = ("brief", "get", "search", "save")
            result = {"tools": [{"name": "memory_" + op, "description": "Test only",
                                 "inputSchema": {"type": "object", "properties": {}}}
                                for op in operations]}
        elif method == "tools/call":
            data = tool(params["name"], params["arguments"])
            result = {"content": [{"type": "text", "text": json.dumps(data)}],
                      "structuredContent": data}
        elif method == "ping":
            result = {}
        else:
            raise ValueError
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)


if __name__ == "__main__":
    run()
