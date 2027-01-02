"""Exercise the real Claude Code marketplace in an isolated home without an account."""
import json
from pathlib import Path
import shutil
import uuid

from tests import copy_tree
from .lab import Lab, PLUGIN, ROOT, VERSION


def verify(lab):
    catalog = lab.home / "marketplace"
    for folder in (".claude-plugin", "plugins/claude"):
        copy_tree(ROOT / folder, catalog / folder)
    source = catalog / "plugins/claude/zeta4g-pantry"
    for target in (catalog / ".claude-plugin/marketplace.json", source):
        checks = ["--profile", "directory"] if target == source else []
        lab.run("claude", "plugin", "validate", str(target), "--strict", *checks, timeout=30)
    print("Claude marketplace and plugin passed strict validation")

    def plugin(*args):
        return lab.run("claude", "plugin", *args, timeout=30)

    def installed():
        return [r for r in json.loads(plugin("list", "--json")) if r["id"] == PLUGIN]

    def select(version):
        row, = installed()
        cache = lab.config / "plugins/cache/zeta4g/zeta4g-pantry" / version
        if (not row["enabled"] or row["scope"] != "user" or row["version"] != version
                or Path(row["installPath"]) != cache or cache.resolve() != cache):
            raise AssertionError("Unexpected Claude installation")
        lab.plugin = cache
        for path in source.rglob("*"):
            if path.is_file() and path.read_bytes() != (cache / path.relative_to(source)).read_bytes():
                raise AssertionError("Stale file in plugin cache")
        inventory = plugin("details", PLUGIN)
        for component in ("Skills (5)", "Hooks (8)", "MCP servers (0)", "handoff", "setup", "status", "doctor", "sample"):
            if component not in inventory:
                raise AssertionError("Missing Claude component " + component)

    plugin("marketplace", "add", str(catalog))
    plugin("install", PLUGIN, "--scope", "user")
    select(VERSION)
    print("Discovered", PLUGIN, VERSION, "with 5 skills and 8 hook events")
    lab.setup("local", "--auto-title")
    lab.manage("setup-global")
    if lab.entry.exists():
        raise AssertionError("Preview wrote a global skill")
    lab.manage("setup-global", "--apply")
    before = lab.entry.read_bytes(), lab.entry.stat().st_ino, lab.entry.stat().st_mtime_ns
    if "Global pantry delegates here" not in str(lab.event("SessionStart", source="startup")):
        raise AssertionError("Missing global delegation")
    if "sessionTitle" not in lab.submit()["hookSpecificOutput"] or lab.submit():
        raise AssertionError("Expected one title and one routing cue")
    lab.begin()
    if " · Check " in lab.finish() or lab.event("Stop", stop_hook_active=False):
        raise AssertionError("Incomplete local handoff")

    # Only the disposable marketplace gets a simulated next version.
    manifest = source / ".claude-plugin/plugin.json"
    next_version = "99.0.0-fixture.1"
    manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), version=next_version)))
    with (source / "skills/handoff/SKILL.md").open("a") as skill:
        skill.write("\nFixture-only upgrade.\n")
    plugin("update", PLUGIN, "--scope", "user")
    select(next_version)
    if json.loads(lab.manage("doctor", "--json"))["global_skill"] != "linked":
        raise AssertionError("Link did not survive an update")
    if before != (lab.entry.read_bytes(), lab.entry.stat().st_ino, lab.entry.stat().st_mtime_ns):
        raise AssertionError("Upgrade rewrote the global skill")
    if next_version not in str(lab.event("SessionStart", source="resume")) or lab.submit():
        raise AssertionError("Stale install or duplicate prompt on resume")
    lab.prompt = str(uuid.uuid4())
    if not lab.submit() or lab.submit():
        raise AssertionError("New prompt did not route exactly once")
    lab.manage("setup-global", "--restore", "--apply")
    plugin("uninstall", PLUGIN, "--scope", "user")
    plugin("marketplace", "remove", "zeta4g")
    if installed() or lab.entry.exists():
        raise AssertionError("Claude removal failed")
    print("Verified local handoff, upgrade, deduplication, restoration and removal")


if __name__ == "__main__":
    profile = Lab(install=False)
    try:
        verify(profile)
    finally:
        profile.close()
