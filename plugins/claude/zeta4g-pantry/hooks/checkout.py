"""Offline checks shared by the installed hooks and the optional global path gate."""
import json
import os
from pathlib import Path
import re
import stat

from state import AGENT, HOME, ID, NAME, POLICY, digest, eligible, git, read_json, repository, trusted_file

HEX = re.compile("[0-9a-f]{64}")
OID = re.compile("[0-9a-f]{40}")
OWNER = re.compile("[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?")
ORIGIN = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                    r"([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,104})")
PROFILE = "account_repositories"
PAUSED = "paused_account_repositories"
PROFILES = ("policy.json", "claude-policy.json", "agy-policy.json")
RUNTIME = POLICY.parent / "repository-sessions"


def require(ok):
    if not ok:
        raise PermissionError


def device_policy():
    if os.path.lexists(POLICY):
        return read_json(POLICY)
    return {"version": 2, "repositories": {}}


def primary_of(root, gitdir):
    """The main checkout that a linked worktree names. Only eligible() can confirm the link."""
    return gitdir.parent.parent.parent if root and gitdir.parent.name == "worktrees" else None


def registration(policy, root, primary):
    """Return a checkout's own entry, or its main checkout's entry for a linked worktree.

    An entry or an exclusion for the worktree itself always wins.
    """
    entries = policy["repositories"]
    entry = entries.get(str(root))
    if entry is not None or not primary:
        return entry
    parent = entries.get(str(primary))
    if (not parent or "worktree_of" in parent
            or any(root.is_relative_to(path) for name in (PROFILE, PAUSED)
                   for path in policy.get(name, {}).get("exclude", []))):
        return None
    return dict(parent, worktree_of=str(primary))


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")))


def managed_directory(path):
    st = path.lstat()
    require(path.resolve(strict=True) == path and stat.S_ISDIR(st.st_mode)
            and st.st_uid == os.getuid() and not st.st_mode & 0o002)
    return [st.st_dev, st.st_ino]


def workspace(value):
    path = Path(value)
    require(path.is_absolute() and str(path) == value and path != HOME and path.is_relative_to(HOME)
            and not POLICY.is_relative_to(path) and ".." not in path.parts)
    managed_directory(path)
    require(not repository(path)[0])
    return path


def profile(policy):
    p = policy[PROFILE]
    require(type(policy["version"]) is int and policy["version"] == 2 and "memory_scope" not in policy
            and isinstance(policy["repositories"], dict)
            and set(p) == {"version", "device", "roots", "owners", "exclude", "gh", "connection"}
            and type(p["version"]) is int and p["version"] == 1 and NAME.fullmatch(p["device"])
            and all(isinstance(p[k], list) and len(p[k]) <= 64 for k in ("roots", "owners", "exclude"))
            and p["roots"] and p["owners"] and all(OWNER.fullmatch(v) for v in p["owners"])
            and isinstance(p["connection"], dict))
    return p


def managed_worktree(root, primary):
    """True only for a host-managed linked worktree under <primary>/.<agent>/worktrees/<name>
    or ~/.<agent>/worktrees/<id>/<name>, with user-owned, non-symlink directories."""
    if not primary or root == primary:
        return False
    agent_dir = f".{AGENT}"
    base1 = primary / agent_dir / "worktrees"
    if root.parent == base1 and root.name and not root.name.startswith("."):
        for folder in (primary / agent_dir, base1, root):
            managed_directory(folder)
        return True
    base2 = HOME / agent_dir / "worktrees"
    if (root.parent.parent == base2
            and root.parent.name and not root.parent.name.startswith(".")
            and root.name and not root.name.startswith(".")):
        for folder in (HOME / agent_dir, base2, root.parent):
            managed_directory(folder)
            require(not os.path.lexists(folder / ".git"))
        managed_directory(root)
        return True
    return False


def personal_path(path, p):
    require(path.is_relative_to(HOME) and path.resolve(strict=True) == path
            and not any(path.is_relative_to(x) for x in p["exclude"]))
    roots = [Path(r) for r in p["roots"] if path != Path(r) and path.is_relative_to(r)]
    require(roots)
    root = workspace(str(max(roots, key=lambda item: len(item.parts))))
    for parent in path.parents:
        managed_directory(parent)
        require(not os.path.lexists(parent / ".git"))
        if parent == root:
            break
    return managed_directory(path)


def check_worktree_config(path):
    # Match the literal file, without Git's include, comment or continuation handling.
    with trusted_file(path, private=False).open("rb") as src:
        data = src.read(1025)
    require(len(data) <= 1024)
    lines = [line.strip(b" \t") for line in data.lower().replace(b"\r\n", b"\n").split(b"\n")]
    lines = [line for line in lines if line]
    require(len(lines) >= 2 and lines[0] == b"[core]")
    for line in lines[1:]:
        require(re.fullmatch(rb"(?:untrackedcache|longpaths)[ \t]*=[ \t]*(?:true|false)", line))


def origin(root, common, gitdir):
    # Read the literal local remote. Never ask Git to expand URLs or contact a remote.
    config = trusted_file(common / "config", private=False)
    require(config.stat().st_size <= 262144)
    for path in (common / "objects/info/alternates", common / "info/grafts", common / "config.worktree"):
        require(not os.path.lexists(path))
    worktree_config = gitdir / "config.worktree"
    if os.path.lexists(worktree_config):
        require(gitdir.parent == common / "worktrees")
        check_worktree_config(worktree_config)
    require(not git(root, "for-each-ref", "--count=1", "refs/replace"))
    rows = git(root, "config", "--local", "--no-includes", "-z", "--list").decode().split("\0")
    urls = []
    for row in rows:
        key, _, value = row.partition("\n")
        key = key.lower()
        if key == "remote.origin.url":
            urls.append(value)
        elif (key.startswith(("remote.", "include.", "includeif.", "url.", "filter."))
              and key not in ("remote.origin.fetch", "remote.origin.tagopt",
                              "remote.origin.gh-resolved", "remote.origin.prune")) or key in (
                "core.worktree", "core.alternaterefscommand", "extensions.partialclone"):
            raise PermissionError
    url, = urls
    match = ORIGIN.fullmatch(url)
    require(match)
    owner, name = match[1].lower(), match[2].removesuffix(".git").lower()
    require(OWNER.fullmatch(owner) and name not in ("", ".", "..") and len(name) <= 100)
    return owner, name


def constraints(root, primary, p, registering=False, automatic=False, cwd=None):
    # An explicit limit, conflicting personal project, or ambiguous ancestor wins
    # even if the other client is still using a manual checkout policy.
    projects = set()
    current = Path(cwd) if cwd is not None else Path.cwd()
    require(current.is_absolute() and current.resolve(strict=True) == current and current.is_dir())
    relative = current.relative_to(root)
    locations = {root / relative, primary / relative}
    for name in PROFILES:
        path = POLICY.with_name(name)
        if not os.path.lexists(path):
            continue
        current = read_json(path)
        if automatic:
            require(type(current.get("version")) is int and current["version"] == 2
                    and "memory_scope" not in current)
        for value, entry in current["repositories"].items():
            registered = Path(value)
            require(registered.is_absolute() and ".." not in registered.parts)
            if registered not in (root, primary):
                require(not any(item.is_relative_to(registered) for item in locations))
                continue
            require((registering or registered != root or name != POLICY.name)
                    and current["version"] == 2 and "memory_scope" not in current
                    and entry["memory_scope"] == "personal" and entry["mode"] == "write"
                    and entry.get("automatic_sessions", False) is False and not entry.get("bridge")
                    and entry.get("worktree_of") == (str(primary) if registered != primary else None))
            connection = entry.get("connection", {})
            require(entry.get("url", connection.get("url")) == p["connection"]["url"]
                    and (name == PROFILES[0] or connection.get("transport") == "oauth"))
            if name != POLICY.name:
                require(entry["device"] != p["device"])
            projects.add(entry["project"])
        if PAUSED in current:
            require(PROFILE not in current and current.get("account_workspaces") is False)
            current[PROFILE] = current[PAUSED]
        if PROFILE in current:
            other = profile(current)
            require(not any(item.is_relative_to(x) for x in other["exclude"] for item in locations))
            if automatic:
                require(p["owners"][0] in other["owners"])
                personal_path(primary, other)
                if root != primary and not managed_worktree(root, primary):
                    personal_path(root, other)
            if name != POLICY.name:
                require(other["device"] != p["device"] and other["connection"]["url"] == p["connection"]["url"])
    skills = POLICY.with_name("skills.json")
    if POLICY.name == PROFILES[0] and os.path.lexists(skills):
        settings = read_json(skills)
        native = settings[AGENT + "_pantry"]
        require(settings["version"] == 2 and settings["server"] == "my-zeta4g")
        for path in (primary, root):
            key = str(path.relative_to(HOME))
            if key in native["paths"]:
                require(str(path) in read_json(POLICY.with_name(PROFILES[0]))["repositories"])
                projects.add(native["paths"][key])
    require(len(projects) <= 1)
    return next(iter(projects), None)


def inspect(root, gitdir, policy, *, registering=False, cwd=None):
    p = profile(policy)
    require(root and gitdir and root.is_absolute() and not POLICY.is_relative_to(root))
    primary = root if gitdir == root / ".git" else gitdir.parent.parent.parent
    pair = {"worktree_of": str(primary)} if primary != root else {"direct": True}
    require(eligible(root, gitdir, pair))
    common = primary / ".git"
    if primary != root:
        require(repository(primary) == (primary, common))
        if managed_worktree(root, primary):
            require(not any(root.is_relative_to(x) for x in p["exclude"]))
            dirs = [managed_directory(root), managed_directory(gitdir),
                    personal_path(primary, p), managed_directory(common)]
        else:
            dirs = [personal_path(root, p), managed_directory(gitdir),
                    personal_path(primary, p), managed_directory(common)]
    else:
        dirs = [personal_path(root, p), managed_directory(gitdir)]
    require(not any(os.path.lexists(path / name) for path in (root, primary)
                    for name in (".mcp.json", f".{AGENT}/config.toml")))
    owner, name = origin(root, common, gitdir)
    require(owner in p["owners"])
    automatic = policy.get("_workspace", False)
    if automatic:
        for directory in {root, primary}:
            for filename in ("settings.json", "settings.local.json"):
                settings = directory / f".{AGENT}" / filename
                if os.path.lexists(settings):
                    require(trusted_file(settings, private=False).stat().st_size <= 1024 * 1024)
                    local_settings = json.loads(settings.read_text())
                    # Ordinary local tool permissions do not change the MCP source.
                    require(isinstance(local_settings, dict)
                            and not set(local_settings) - {"$schema", "permissions"}
                            and isinstance(local_settings.get("permissions", {}), dict))
    project = constraints(root, primary, p, registering, automatic, cwd=cwd)
    key = [AGENT, str(root), str(primary), dirs, owner, name, p, project]
    if automatic:
        observed_files = []
        for filename in (*PROFILES, "skills.json"):
            file = POLICY.with_name(filename)
            if os.path.lexists(file):
                meta = trusted_file(file).stat()
                observed_files.append((filename, meta.st_ino, meta.st_ctime_ns))
        local = fingerprint([*key, observed_files])
    else:
        # Preserve the beta.11 manual profile and its installed offline checker.
        meta = trusted_file(POLICY).stat()
        local = fingerprint([*key, meta.st_ino, meta.st_ctime_ns])
    return dict(owner=owner, name=name, primary=primary, project=project, local=local)


def validate_anchor(root, anchor):
    require(OID.fullmatch(anchor))
    git(root, "--no-replace-objects", "merge-base", "--is-ancestor", anchor, "HEAD")


def record_path(root, sid):
    require(ID.fullmatch(sid))
    return RUNTIME / fingerprint([AGENT, str(root), sid]) / "registration.json"


def observed(root, gitdir, policy, sid, *, cwd=None):
    return validate_registration(root, gitdir, policy, sid, read_json(record_path(root, sid)), cwd=cwd)


def validate_registration(root, gitdir, policy, sid, row, *, cwd=None):
    import workspaces
    effective = workspaces.effective(root, gitdir, policy, row, cwd=cwd)
    info = inspect(root, gitdir, effective, cwd=cwd)
    require(type(row["version"]) is int and row["version"] == 1 and row["agent"] == AGENT
            and row["session"] == sid and row["local"] == info["local"])
    if row["phase"] == "identify":
        require(all(k not in row for k in ("binding", "repository", "anchor")))
        return row, info, effective
    if row["phase"] in workspaces.PENDING:
        require(row["automatic"] is True and all(k not in row for k in ("repository", "binding", "workspace")))
        return row, info, effective
    require(HEX.fullmatch(row["repository"]) and row["phase"] in ("ready", "sent", "active"))
    validate_anchor(root, row["anchor"])
    if row["phase"] == "active":
        require(HEX.fullmatch(row["binding"]) and NAME.fullmatch(row["project"])
                and (not info["project"] or info["project"] == row["project"]))
    return row, info, effective
