"""One optional, version-independent personal skill in Claude Code's own profile."""
import json
import os
from pathlib import Path
import re
import stat

from state import CLAUDE, atomic_bytes, digest, eligible, lock, repository, trusted_file

ROOT = Path(__file__).resolve().parents[1]
NAME = "zeta4g-pantry"
DIRECTORY = CLAUDE / "skills/pantry"
SKILL = DIRECTORY / "SKILL.md"
TEMPLATE = ROOT / "skills/setup/global-pantry.md"
MARK = "<!-- zeta4g-pantry:delegate-v1 -->"
RECEIPT = re.compile(r"<!-- pantry-claude ([0-9a-f]{64}) -->\n")


def read(path, limit=65536):
    if trusted_file(path, private=False).stat().st_size > limit:
        raise ValueError
    return path.read_bytes().decode("utf-8")


def read_project_settings(path, limit=1024 * 1024):
    st = path.lstat()
    if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid()
            or st.st_mode & 0o002 or path.resolve() != path
            or st.st_nlink != 1 or st.st_size > limit):
        raise PermissionError
    return path.read_bytes().decode("utf-8")


def checkout_roots(cwd=None):
    current = Path(cwd) if cwd is not None else Path.cwd()
    root, gitdir = repository(current)
    if not root:
        return []
    from checkout import primary_of
    primary = primary_of(root, gitdir)
    if primary and primary != root and eligible(root, gitdir, {"worktree_of": str(primary)}):
        return [primary, root]
    return [root]


def active_plugins(cwd=None):
    """Inspect settings. A cache directory by itself does not enable a plugin."""
    result = set()
    paths = [(CLAUDE / "settings.json", True)]
    for root in checkout_roots(cwd):
        paths.extend(((root / ".claude/settings.json", False), (root / ".claude/settings.local.json", False)))
    for path, strict in paths:
        if not os.path.lexists(path):
            continue
        raw = read(path, 1024 * 1024) if strict else read_project_settings(path)
        settings = json.loads(raw)
        if not isinstance(settings, dict):
            raise ValueError
        enabled = settings.get("enabledPlugins")
        if enabled is None:
            continue
        if not isinstance(enabled, dict):
            raise ValueError
        for key, value in enabled.items():
            if key.partition("@")[0] in (NAME, "zeta4g-workflow"):
                if value is False:
                    result.discard(key)
                else:
                    result.add(key)
    return result


def duplicate_plugins(cwd=None):
    try:
        enabled = active_plugins(cwd)
    except (OSError, ValueError, AttributeError, TypeError):
        # Keep existing offline/local checkpoint behavior on config errors.
        return False
    return len(enabled) > 1 or any(key.startswith("zeta4g-workflow@") for key in enabled)


def compatible_handoff():
    header = read(ROOT / "skills/handoff/SKILL.md").split("---\n", 2)
    if len(header) != 3 or header[0]:
        return False
    lines = header[1].splitlines()
    if lines.count("metadata:") != 1 or lines.count("name: handoff") != 1:
        return False
    fields = []
    for line in lines[lines.index("metadata:") + 1:]:
        if not line.startswith("  "):
            break
        if line.startswith(("  pantry-delegation:", "  prompt-optimizer-owner:")):
            fields.append(line.strip())
    return sorted(fields) == ["pantry-delegation: v1", "prompt-optimizer-owner: handoff"]


def check_directory(create=False):
    for directory in (CLAUDE, DIRECTORY.parent, DIRECTORY):
        if not os.path.lexists(directory):
            if not create:
                return False
            directory.mkdir(mode=0o700, exist_ok=True)
        st = directory.lstat()
        if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
                or st.st_mode & 0o022 or directory.resolve() != directory):
            raise PermissionError
    return True


def inspect():
    if not check_directory():
        return "absent", None
    if not os.path.lexists(SKILL):
        return ("custom" if any(DIRECTORY.iterdir()) else "absent"), None
    text = read(SKILL)
    if MARK not in text and "<!-- pantry-claude " not in text:
        return "custom", text
    body, _, tail = text.rpartition("<!-- pantry-claude ")
    receipt = RECEIPT.fullmatch("<!-- pantry-claude " + tail)
    if not receipt or body.count(MARK) != 1 or digest(body) != receipt[1]:
        return "changed", text
    return ("linked" if compatible_handoff() else "incompatible"), text


def status():
    try:
        return inspect()[0]
    except (OSError, ValueError, RuntimeError):
        return "unsafe"


def check_installation(installation=ROOT, cwd=None):
    """A checkout or --plugin-dir must never install a personal skill."""
    roots = checkout_roots(cwd)
    version = json.loads(read(installation / ".claude-plugin/plugin.json"))["version"]
    if (installation.name != version or installation.parent.name != NAME
            or installation.parents[2] != CLAUDE / "plugins/cache"
            or any(p.is_relative_to(repo) for repo in roots for p in (ROOT, installation, DIRECTORY))):
        raise SystemExit("Use the installed user plugin outside project control.")
    plugin = NAME + "@" + installation.parents[1].name
    settings = json.loads(read(CLAUDE / "settings.json", 1024 * 1024))
    records = json.loads(read(CLAUDE / "plugins/installed_plugins.json", 4 * 1024 * 1024))
    rows = records["plugins"].get(plugin, [])
    if (active_plugins(cwd) != {plugin} or settings["enabledPlugins"].get(plugin) is not True
            or len(rows) != 1 or rows[0].get("scope") != "user"
            or rows[0].get("installPath") != str(installation) or rows[0].get("version") != version):
        raise SystemExit("Enable exactly one user installation of Pantry first.")


def check_runtime(profile, base, automatic=False, cwd=None):
    """A directory marketplace can execute its source even after a user install."""
    if (base.parent != CLAUDE / "plugins/data" or not base.name.startswith(NAME + "-")
            or any(ROOT.is_relative_to(path) for path in profile["roots"])):
        raise PermissionError
    if ROOT.is_relative_to(CLAUDE / "plugins/cache"):
        check_installation(cwd=cwd)
        return
    markets = json.loads(read(CLAUDE / "plugins/known_marketplaces.json", 4 * 1024 * 1024))
    plugin, = active_plugins(cwd)
    market = plugin.partition("@")[2]
    if not re.fullmatch("[A-Za-z0-9_-]{1,80}", market):
        raise PermissionError
    record = markets[market]
    folder = Path(record["installLocation"])
    if (record.get("source") != {"source": "directory", "path": str(folder)}
            or folder.resolve() != folder or ROOT != folder / "plugins/claude" / NAME):
        raise PermissionError
    version = json.loads(read(ROOT / ".claude-plugin/plugin.json"))["version"]
    if not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+[-.a-z0-9]*", version):
        raise PermissionError
    installed = CLAUDE / "plugins/cache" / market / NAME / version
    check_installation(installed, cwd=cwd)
    # A stale directory, partial update or extra executable must not participate.
    def names(root):
        return {p.name for p in (root / "hooks").iterdir()}

    if names(ROOT) != names(installed):
        raise PermissionError
    files = [Path("hooks") / name for name in names(ROOT)]
    for name in [*files, ".claude-plugin/plugin.json", "skills/handoff/SKILL.md"]:
        if read(ROOT / name) != read(installed / name):
            raise PermissionError


def setup(args):
    check_installation()
    # The publisher briefly exposes a staged file, then two names for one inode.
    # Inspect an existing directory under its write lock. Preview must not create it.
    if check_directory():
        with lock(DIRECTORY):
            current = inspect()
    else:
        current = "absent", None
    state, _ = current
    if args.restore:
        if state != "linked":
            raise SystemExit("Only an unchanged Claude Pantry entry can be removed.")
        replacement = None
        action = "Remove the linked personal Pantry skill"
    else:
        if state == "linked":
            print("Global Pantry is already linked. No changes.")
            return
        if state != "absent" or not compatible_handoff():
            raise SystemExit("Review the existing skill and handoff privately. No changes.")
        body = read(TEMPLATE)
        if body.count(MARK) != 1:
            raise ValueError
        replacement = body + f"<!-- pantry-claude {digest(body)} -->\n"
        action = "Create the personal Pantry skill"
    print(action + " | Claude profile skills/pantry/SKILL.md | no policy or hook changes")
    if not args.apply:
        print("Preview only. Repeat with --apply after approval.")
        return
    check_directory(create=True)
    with lock(DIRECTORY):
        check_installation()
        latest = inspect()
        if latest != current:
            if not args.restore and latest == ("linked", replacement):
                print("Global Pantry is already linked. No changes.")
                return
            raise SystemExit("Personal skill changed. Preview again.")
        if args.restore:
            SKILL.unlink()
        else:
            atomic_bytes(SKILL, replacement.encode(), replace=False)
        if inspect()[1] != replacement:
            raise SystemExit("Could not verify the personal skill.")
    print("Personal Pantry entry removed." if args.restore else "Global Pantry linked. Reload skills.")
