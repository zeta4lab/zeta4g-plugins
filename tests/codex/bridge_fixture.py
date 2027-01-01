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
PERSONAL_ACCOUNT = ROOT / "personal-account"


def personal_tool(name, args):
    """One synthetic owner with two independently opened client sessions."""
    store = ROOT / "personal-records"
    records = json.loads(store.read_text()) if store.exists() else {}
    if name in ("memory_context", "memory_search") and args.get("shared") is False:
        return {"memories": [{"id": mid, "project": row["project"]} for mid, row in records.items()
                             if args.get("query", "") in row["content"]]}
    if name == "memory_save" and args.get("scope") == "personal":
        mid = "mem-" + hashlib.sha256(args["request_id"].encode()).hexdigest()[:32]
        if records.setdefault(mid, args) != args:
            raise ValueError
        store.write_text(json.dumps(records))
        return {"id": mid}
    if name == "memory_get":
        data = records[args["id"]]
        return {"memory": dict(data, id=args["id"], status="active", subject="testing"),
                "links": [{"direction": "out", "relation": "IN_SESSION", "target": data["session_id"]}]}
    raise ValueError


def tool(name, args):
    with (ROOT / "requests").open("a") as log:
        log.write(json.dumps([name, args]) + "\n")
    if name == "memory_projects":
        mode = "personal" if PERSONAL_ACCOUNT.exists() else "shared"
        if mode == "personal" and (ROOT / "records-policy").exists():
            return dict(mode=mode, projects=["alpha"], project_access=[
                dict(project="alpha", role="write", write_consent_required=False, autosave=False)],
                personal_autosave=dict(agent="codex", version=1, state="unset", revision=None))
        return {"mode": mode, "projects": ["alpha"], "project_access": [
            {"project": "alpha", "role": "write", "write_consent_required": False}]}
    if args["project"] != "alpha":
        raise ValueError
    if PERSONAL_ACCOUNT.exists() and name not in ("memory_session_start", "memory_session_end"):
        return personal_tool(name, args)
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
