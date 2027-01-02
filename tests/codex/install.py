"""Exercise a fresh install, update and removal in a disposable Codex profile."""

import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from tests import copy_tree
from .lab import Lab

ROOT = Path(__file__).resolve().parents[2]
CODEX = shutil.which("codex")
PLUGIN = "zeta4g-pantry@zeta4g"


def check_helpers(path):
    """Use files installed in the cache, in a separate synthetic checkout."""
    lab = Lab(plugin=path)
    try:
        lab.policy.unlink()
        args = ("setup", "--label", "Example", "--project", "alpha", "--device", "workstation")
        preview = lab.manage(*args)
        if lab.policy.exists() or "Preview only" not in preview:
            raise RuntimeError("Expected a read-only setup preview")
        lab.manage(*args, "--apply")
        if "remote HTTPS" not in lab.manage("doctor"):
            raise RuntimeError("Installed doctor could not verify the synthetic policy")
        lab.event("SessionStart", source="startup")
        lab.begin()
        status = lab.checkpoint("status")["hookSpecificOutput"]["additionalContext"]
        if "project=alpha" not in status or lab.state()["note"]["goal"] != "Repair recall":
            raise RuntimeError("Installed checkpoint and status helpers did not interact")
    finally:
        lab.close()


def check_installed_contract(path, scratch):
    """The installed skill must reach its helper and not treat a plan as proof."""
    folder = path / "skills/handoff"
    plan = (folder / "GOAL-CONTRACT.md").read_text().split("```json\n", 1)[1].split("\n```", 1)[0]
    file = scratch / "contract.json"
    file.write_text(plan)
    result = subprocess.run(
        [os.sys.executable, "-I", "-B", str(folder / "contract.py"), "plan",
         str(file), "--require-complete"],
        cwd=scratch, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
    )
    if result.returncode != 1 or json.loads(result.stdout)["completion_evidence_present"]:
        raise RuntimeError("Installed contract did not hold the unverified goal open")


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

    source = home / "marketplace"
    for package in (".agents/plugins", "plugins/codex/zeta4g-pantry"):
        copy_tree(ROOT / package, source / package)
    manifest = source / "plugins/codex/zeta4g-pantry/plugin.json"
    metadata = json.loads(manifest.read_text())
    run("plugin", "marketplace", "add", str(source), "--json")

    def install():
        installed = json.loads(run("plugin", "add", PLUGIN, "--json"))
        path = Path(installed["installedPath"]).resolve()
        if (installed["pluginId"] != PLUGIN or installed["version"] != metadata["version"]
                or not path.is_relative_to(config) or json.loads((path / "plugin.json").read_text()) != metadata):
            raise RuntimeError("Unexpected plugin identity, location or version")
        return path

    path = install()
    entry = home / ".agents/skills/pantry/SKILL.md"

    def setup_global(*flags):
        return subprocess.run(
            [os.sys.executable, "-I", "-B", str(path / "hooks/manage.py"), "setup-global", *flags],
            cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=10, check=True,
        ).stdout

    print("Installed", PLUGIN, metadata["version"])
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

    async def check(active, linked=False):
        row, hooks = await asyncio.wait_for(discover(), 20)
        matches = [s for s in row["skills"] if s["name"].startswith("zeta4g-pantry:")]
        items = [h for h in hooks["hooks"] if h["source"] == "plugin"]
        if row.get("errors") or hooks.get("errors"):
            raise RuntimeError("Discovery returned errors")
        global_skills = [s for s in row["skills"] if s["name"] == "pantry" and s["enabled"]]
        if [Path(s["path"]) for s in global_skills] != ([entry] if linked else []):
            raise RuntimeError("Unexpected global Pantry discovery")
        if not active:
            if matches or items:
                raise RuntimeError("Removed plugin is still active")
            return
        expected = {"zeta4g-pantry:" + name for name in ("setup", "doctor", "status", "handoff", "sample")}
        if (len(matches) != len(expected) or {s["name"] for s in matches} != expected
                or not all(s["enabled"] and Path(s["path"]).is_relative_to(active) for s in matches)):
            raise RuntimeError("Expected five enabled Pantry skills")
        handoff, = [Path(s["path"]) for s in matches if s["name"] == "zeta4g-pantry:handoff"]
        if ("pantry-delegation: v1" not in handoff.read_text().split("---\n")[1]
                or handoff.read_bytes() != (manifest.parent / "skills/handoff/SKILL.md").read_bytes()):
            raise RuntimeError("The installed delegation target is stale or incompatible")
        names = {h["eventName"] for h in items}
        if len(items) != 10 or names != {
            "sessionStart", "userPromptSubmit", "preToolUse", "permissionRequest", "postToolUse",
            "preCompact", "stop", "interrupt", "sessionEnd"
        } or any(h["trustStatus"] != "untrusted"
                 or not Path(h["sourcePath"]).is_relative_to(active) for h in items):
            raise RuntimeError("Expected exactly ten hooks pending review")

    asyncio.run(check(path))
    print("Discovered setup, doctor, status, handoff and sample with 10 hooks awaiting review")
    check_helpers(path)
    check_installed_contract(path, scratch)
    print("Checked the installed helpers in an isolated checkout")
    if "Preview only" not in setup_global() or entry.exists():
        raise RuntimeError("Global preview wrote a skill")
    if "linked" not in setup_global("--apply"):
        raise RuntimeError("One-time global setup did not succeed")
    original = entry.read_bytes(), entry.stat().st_ino, entry.stat().st_mtime_ns
    asyncio.run(check(path, linked=True))
    if install() != path:
        raise RuntimeError("Repeated installation changed the cache location")
    # Simulate a newer version in the fixture only. No tag or release is created.
    metadata["version"] = "99.0.0-fixture.1"
    manifest.write_text(json.dumps(metadata))
    with (manifest.parent / "skills/handoff/SKILL.md").open("a") as skill:
        skill.write("\nFixture-only change in the active workflow.\n")
    upgraded = install()
    asyncio.run(check(upgraded, linked=True))
    if path == upgraded:
        raise RuntimeError("Update did not use its own versioned cache")
    if original != (entry.read_bytes(), entry.stat().st_ino, entry.stat().st_mtime_ns):
        raise RuntimeError("Plugin upgrade rewrote the global entry")
    print("One global entry follows the updated handoff with ten unique plugin hooks")
    removed = json.loads(run("plugin", "remove", PLUGIN, "--json"))
    if removed["pluginId"] != PLUGIN or upgraded.exists():
        raise RuntimeError("Plugin removal did not clear its active cache")
    asyncio.run(check(None, linked=True))
    run("plugin", "marketplace", "remove", "zeta4g", "--json")
    print("Removed the plugin and marketplace from the test profile")


if __name__ == "__main__":
    if not CODEX:
        raise SystemExit("Install Codex CLI before running this check")
    with tempfile.TemporaryDirectory(prefix="plugin-check-") as directory:
        verify(Path(directory).resolve())
