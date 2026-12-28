"""Exercise the real Antigravity CLI plugin commands in an isolated home without an account."""
import json

from tests import copy_tree
from .lab import Lab, PACKAGE


def verify(lab):
    def plugin(*args):
        return lab.run("agy", "plugin", *args, timeout=30)

    staged = copy_tree(PACKAGE, lab.home / "staged-plugin")
    plugin("validate", str(staged), "--strict")
    print("Antigravity plugin passed strict validation")
    # The CLI keeps source modes. Install from a copy with the documented umask.
    plugin("install", str(staged))
    if "zeta4g-pantry" not in plugin("list"):
        raise AssertionError("Plugin is not listed")
    files = [path for path in PACKAGE.rglob("*") if path.is_file()]
    for path in files:
        copy = lab.plugin / path.relative_to(PACKAGE)
        if copy.read_bytes() != path.read_bytes() or copy.stat().st_mode & 0o022:
            raise AssertionError("Unexpected installed file")
    print("Installed", len(files), "files for the current user only")
    if "Preview only" not in lab.setup(apply=False) or lab.policy.exists():
        raise AssertionError("Preview wrote a policy")
    lab.setup()
    if json.loads(lab.manage("doctor", "--json"))["installation"] != "ready":
        raise AssertionError("Installation is not ready")
    if "follow the zeta4g-handoff skill once" not in lab.submit():
        raise AssertionError("Missing routing cue")
    lab.begin()
    if " · Check " in lab.finish() or lab.stop():
        raise AssertionError("Incomplete local handoff")
    plugin("install", str(staged))
    if lab.state()["outcome"] != "complete" or not lab.policy.exists():
        raise AssertionError("Reinstall changed private state")
    plugin("uninstall", "zeta4g-pantry")
    if (lab.plugin / "hooks.json").exists() or not lab.policy.exists():
        raise AssertionError("Unexpected removal result")
    print("Verified local handoff, reinstall and removal")


if __name__ == "__main__":
    profile = Lab(install=False)
    try:
        verify(profile)
    finally:
        profile.close()
