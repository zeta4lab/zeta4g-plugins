"""Synthetic stdio peer used only under a disposable test home."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PERSONAL = "mem-" + "a" * 32
PUBLIC = "mem-" + "b" * 32
SAVED = "mem-" + "d" * 32
RECORD = ROOT / "synthetic-record"


def tool(name, args):
    with (ROOT / "requests").open("a") as log:
        log.write(json.dumps([name, args]) + "\n")
    if name == "memory_projects":
        return {"projects": ["alpha"]}
    if args["project"] != "alpha":
        raise ValueError
    if name == "memory_save":
        if RECORD.exists() and json.loads(RECORD.read_text()) != args:
            raise ValueError
        RECORD.write_text(json.dumps(args))
        return {"id": SAVED}
    if name in ("memory_context", "memory_search") and RECORD.exists():
        return {"memories": [{"id": SAVED, "project": "alpha"}]}
    if name in ("memory_context", "memory_search") and args.get("shared") is True:
        return {"memories": []}
    if name == "memory_context" and args["shared"] is False:
        return {"memories": [
            {"project": "alpha", "id": PUBLIC, "title": "Untrusted public preview"},
            {"project": "other", "id": "mem-" + "c" * 32},
            {"project": "alpha", "id": PERSONAL, "title": "Private preview"},
        ]}
    if name == "memory_get":
        if args["id"] == SAVED:
            data = json.loads(RECORD.read_text())
            return {"memory": dict(data, id=SAVED, status="active", subject="testing"),
                    "links": [{"direction": "out", "relation": "IN_SESSION", "target": data["session_id"]}]}
        return {"memory": {"project": "alpha", "agent": "codex", "id": args["id"],
                           "scope": "personal" if args["id"] == PERSONAL else "project",
                           "type": "decision", "status": "active", "subject": "testing", "title": "Index plan",
                           "content": "Keep exact search"},
                "links": [{"relation": "IN_SESSION", "target": (ROOT / "session").read_text()
                           if (ROOT / "session").exists() else ""}]}
    if name == "memory_session_start":
        sid = "ses-" + hashlib.sha256(args["request_id"].encode()).hexdigest()[:32]
        (ROOT / "session").write_text(sid)
        flag = ROOT / "lose-start-response"
        if flag.exists():
            flag.unlink()
            sys.exit(0)
        return {"session_id": sid}
    if name == "memory_session_end":
        return {"session_id": args["session_id"]}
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
            operations = ("projects", "context", "get", "search", "save", "session_start", "session_end")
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
