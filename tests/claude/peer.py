"""Two read-only tools for the disposable Claude Code session test."""
import json
from pathlib import Path
import sys


def run():
    home = Path.home().resolve()
    if Path(__file__).resolve() != home / "zeta4g-mcp" or not (home / "synthetic").exists():
        raise SystemExit("Use the disposable profile")
    schemas = {"memory_projects": {}, "memory_context": {"project": {"type": "string"},
                                                         "shared": {"type": "boolean"}}}
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        method = request["method"]
        params = request.get("params", {})
        if method == "initialize":
            result = {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                      "serverInfo": {"name": "fixture", "version": "0.0.1"}}
        elif method == "tools/list":
            result = {"tools": [{"name": name, "description": "Synthetic read-only fixture",
                                 "inputSchema": {"type": "object", "properties": props}}
                                for name, props in schemas.items()]}
        elif method == "tools/call":
            name = params["name"]
            if name == "memory_projects":
                reply = dict(mode="personal", projects=["alpha"], project_access=[
                    dict(project="alpha", role="read", write_consent_required=False)])
            elif name == "memory_context" and params["arguments"] == dict(project="alpha", shared=False):
                reply = {"memories": []}
            else:
                raise ValueError
            with (home / "synthetic").open("a") as log:
                print(name, file=log)
            result = {"content": [{"type": "text", "text": json.dumps(reply)}], "structuredContent": reply}
        elif method == "ping":
            result = {}
        else:
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)


if __name__ == "__main__":
    run()
