"""Install the checkout in a disposable Codex home and check skill discovery."""

import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CODEX = shutil.which("codex")
PLUGIN = "zeta4g-workflow@zeta4g"


def verify(home):
    work = home / "work"
    work.mkdir()
    config = home / ".codex"
    config.mkdir()
    scratch = home / "scratch"
    scratch.mkdir()
    env = {
        "HOME": str(home),
        "CODEX_HOME": str(config),
        "PATH": os.environ["PATH"],
        "TMPDIR": str(scratch),
        "LANG": "C.UTF-8",
    }

    def run(*args):
        result = subprocess.run(
            [CODEX, *args], cwd=work, env=env, stdin=subprocess.DEVNULL, text=True,
            stdout=subprocess.PIPE, timeout=30, check=True,
        )
        return result.stdout

    run("plugin", "marketplace", "add", str(ROOT), "--json")
    installed = json.loads(run("plugin", "add", PLUGIN, "--json"))
    if installed["pluginId"] != PLUGIN:
        raise RuntimeError("Unexpected plugin identity")
    requests = [
        {"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "package_test", "version": "1.0.0"},
        }},
        {"method": "initialized"},
        {"id": 2, "method": "skills/list", "params": {
            "cwds": [str(work)], "forceReload": True,
        }},
        {"id": 3, "method": "hooks/list", "params": {"cwds": [str(work)]}},
    ]

    async def discover():
        server = await asyncio.create_subprocess_exec(
            CODEX, "app-server", "--stdio", cwd=work, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            limit=2**20,
        )
        try:
            rows = []
            for request in requests:
                server.stdin.write((json.dumps(request) + "\n").encode())
                await server.stdin.drain()
                if "id" not in request:
                    continue
                while True:
                    line = await server.stdout.readline()
                    if not line:
                        raise RuntimeError("App Server closed before discovery")
                    response = json.loads(line)
                    if response.get("id") == request["id"] and "method" not in response:
                        if request["id"] != 1:
                            rows.append(response["result"]["data"][0])
                        break
            return rows
        finally:
            server.stdin.close()
            try:
                await asyncio.wait_for(server.wait(), 3)
            except asyncio.TimeoutError:
                server.kill()
                await server.wait()

    async def check():
        row, hooks = await asyncio.wait_for(discover(), 20)
        matches = [s for s in row["skills"] if s["name"] == "zeta4g-workflow:handoff"]
        if len(matches) != 1 or not matches[0]["enabled"] or row.get("errors"):
            raise RuntimeError("Expected one enabled handoff skill")
        items = [h for h in hooks["hooks"] if h["source"] == "plugin"]
        names = {h["eventName"] for h in items}
        if hooks.get("errors") or len(items) != 8 or names != {
            "sessionStart", "userPromptSubmit", "preToolUse", "postToolUse",
            "preCompact", "stop", "interrupt", "sessionEnd"
        } or any(h["trustStatus"] != "untrusted" for h in items):
            raise RuntimeError("Expected exactly eight hooks pending review")
        print("Installed", PLUGIN, "and discovered one skill and eight untrusted hooks")

    asyncio.run(check())


if __name__ == "__main__":
    if not CODEX:
        raise SystemExit("Install Codex CLI before running this check")
    with tempfile.TemporaryDirectory(prefix="plugin-check-") as directory:
        verify(Path(directory).resolve())
