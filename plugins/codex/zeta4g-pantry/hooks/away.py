"""Work on one registered project from a folder outside any checkout. Keep this module identical in every package.

The conversation names a registered personal project once. Hooks then treat
its events as if they came from that checkout, with every usual check.
"""
import os
import re
from pathlib import Path
import time

from checkpoint import CheckpointError
from state import ID, POLICY, atomic, private_dir, read_json

STORE = POLICY.parent / "away"
KEEP = 30 * 86400


def exists(path):
    try:
        path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    except PermissionError:
        return True
    return True


def apart(cwd):
    """Whether no Git repository holds this folder. One that Git cannot read still counts as a repository."""
    return not any(exists(folder / ".git") or exists(folder / "objects") and exists(folder / "refs")
                   for folder in (cwd, *cwd.parents))


def projects(policy):
    """Linked worktrees share the project of their primary checkout."""
    found = {}
    if policy["version"] == 2:
        for root, entry in policy["repositories"].items():
            if entry.get("memory_scope") == "personal" and "worktree_of" not in entry:
                found.setdefault(entry["project"], []).append(root)
    return found


def names(policy):
    return ", ".join(sorted(name for name, roots in projects(policy).items() if len(roots) == 1))


def named_title(policy, text):
    """Identify one personal label from the first line without selecting a project."""
    import exclusions
    if not isinstance(text, str) or not text.strip() or exclusions.protected(text):
        return None
    line = text.strip().splitlines()[0][:200]
    named = [roots for project, roots in projects(policy).items()
             if re.search(rf"(?<![\w.-]){re.escape(project)}(?![A-Za-z0-9_-]|\.[A-Za-z0-9])", line, re.I)]
    if len(named) != 1 or len(named[0]) != 1:
        return None
    root = Path(named[0][0])
    if not root.is_absolute() or root.resolve() != root or not root.is_dir():
        return None
    entry = policy["repositories"][str(root)]
    if entry.get("title_mode", "replace") not in ("replace", "preserve"):
        return None
    return root, entry, entry["project"]


def record(sid):
    if not ID.fullmatch(sid):
        raise ValueError
    return STORE / (sid + ".json")


def choose(policy, sid, project):
    if len(projects(policy).get(project, [])) != 1:
        raise CheckpointError(f"Choose one registered personal project: {names(policy) or 'none'}.")
    private_dir(POLICY.parent)
    for old in private_dir(STORE).glob("*.json"):
        try:
            if old.lstat().st_mtime < time.time() - KEEP:
                old.unlink(missing_ok=True)
        except FileNotFoundError:
            continue
    atomic(record(sid), dict(project=project))


def enter(policy, sid):
    """Move this hook process to the chosen checkout. Return its path, or None without a current choice."""
    path = record(sid)
    if not os.path.lexists(path):
        return None
    roots = projects(policy).get(read_json(path).get("project"), [])
    if len(roots) != 1:
        return None
    target = Path(roots[0])
    try:
        if not target.is_absolute() or target.resolve(strict=True) != target or not target.is_dir():
            return None
        os.chdir(target)
    except OSError:
        return None
    return target


def leave(sid):
    record(sid).unlink(missing_ok=True)
