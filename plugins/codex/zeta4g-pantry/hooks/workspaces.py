"""Project-independent account metadata. All folder and owner comparisons stay local."""
import os
from pathlib import Path
import re
import stat
import uuid

import checkout
from checkout import HEX, PAUSED, PROFILE, PROFILES, require
from state import (AGENT, HOME, NAME, POLICY, atomic, digest, lock, private_dir, read_json,
                   repository)

TOOL = "pantry_workspaces"
PENDING = ("policy_ready", "policy_sent")
KEY = POLICY.parent / "device.json"
SEGMENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}")
NOTICE = ("Personal workspace policy check only. Use native my-zeta4g pantry_workspaces once with "
          "no arguments ({}). Never send a path, project, owner or repository. This is not a "
          "memory grant. Wait for the paired hook. On failure or no match keep work local.")


def eligible(policy):
    return (type(policy.get("version")) is int and policy["version"] == 2
            and PROFILE not in policy and PAUSED not in policy and "memory_scope" not in policy
            and policy.get("account_workspaces", True) is True
            and isinstance(policy.get("repositories"), dict))


def device(create=False):
    """A private per-home random value is shared by both clients. Never use the host name."""
    skills = POLICY.with_name("skills.json")
    if POLICY.name == PROFILES[0] and os.path.lexists(skills):
        alias = read_json(skills)["device"]
        require(NAME.fullmatch(alias))
        return alias
    if create and not os.path.lexists(KEY):
        with lock(private_dir(KEY.parent)):
            if not os.path.lexists(KEY):
                atomic(KEY, dict(version=1, id=uuid.uuid4().hex))
    seed = read_json(KEY)
    require(set(seed) == {"version", "id"} and type(seed["version"]) is int and seed["version"] == 1
            and re.fullmatch("[0-9a-f]{32}", seed["id"]))
    return AGENT + "-" + digest(AGENT + ":" + seed["id"])[:32]


def validate(data):
    require(isinstance(data, dict) and set(data) == {
        "version", "mode", "agent", "revision", "rules", "excluded"
    } and type(data["version"]) is int and data["version"] == 1
            and data["mode"] == "personal" and data["agent"] == AGENT
            and HEX.fullmatch(data["revision"]) and data["rules"])
    seen = set()
    for name in ("rules", "excluded"):
        require(type(data[name]) is list and len(data[name]) <= 32)
        for item in data[name]:
            require(HEX.fullmatch(item) and item not in seen)
            seen.add(item)


def selector(revision, kind, value):
    return digest(f"pantry-workspaces-v1:{revision}:{kind}:{value}")


def select(path, login, rules):
    """Before a response, only check topology. A positive match needs an exact ancestor pair."""
    relative = path.relative_to(HOME)
    require(len(relative.parts) > 1 and not any(part.startswith(".") for part in relative.parts))
    approved = None
    for index in range(1, len(relative.parts) + 1):
        folder = HOME.joinpath(*relative.parts[:index])
        label = "~/" + folder.relative_to(HOME).as_posix()
        if rules:
            require(selector(rules["revision"], "exclude", label) not in rules["excluded"])
        if index == len(relative.parts):
            break
        checkout.managed_directory(folder)
        require(not os.path.lexists(folder / ".git"))
        if not rules:
            if index == 1:
                require(SEGMENT.fullmatch(relative.parts[0]))
                approved = str(folder), None
        elif index <= 12 and len(label) <= 194 and all(SEGMENT.fullmatch(x) for x in relative.parts[:index]):
            key = selector(rules["revision"], "allow", label + " " + login)
            if key in rules["rules"]:
                approved = str(folder), key
    require(approved)
    return approved


def check_subfolders(root, primary, rules, cwd=None):
    # Exclusions can start inside an approved repository. Test the same relative
    # subdirectory under the primary checkout when working from a linked tree.
    current = Path(cwd) if cwd is not None else Path.cwd()
    require(current.is_absolute() and current.resolve(strict=True) == current and current.is_dir())
    subpath = current.relative_to(root)
    for index in range(1, len(subpath.parts) + 1):
        part = Path(*subpath.parts[:index])
        checkout.managed_directory(root / part)
        if rules:
            for base in {root, primary}:
                label = "~/" + (base / part).relative_to(HOME).as_posix()
                require(selector(rules["revision"], "exclude", label) not in rules["excluded"])


def effective(root, gitdir, policy, row, *, selecting=False, cwd=None):
    """Reconstruct an ephemeral profile on every event. Never enroll a checkout or copy a grant."""
    if PROFILE in policy:
        require(not row.get("automatic") and "workspace" not in row)
        return policy
    require(eligible(policy) and row.get("automatic") is True and root and gitdir
            and POLICY.parent == HOME / ".config/zeta4g-pantry")
    rules = row.get("policy")
    pending = row["phase"] in PENDING
    require((rules is None) == pending)
    if not pending:
        validate(rules)
    primary = root if gitdir == root / ".git" else gitdir.parent.parent.parent
    require(primary.is_relative_to(HOME) and root.is_relative_to(HOME))
    require(checkout.eligible(root, gitdir, {"direct": True} if primary == root
                              else {"worktree_of": str(primary)}))
    login, _ = checkout.origin(root, primary / ".git", gitdir)
    require("--" not in login)
    if root != primary and checkout.managed_worktree(root, primary):
        folder, match = select(primary, login, rules)
        other = folder
        if rules:
            for base_dir in (root, root.parent):
                if base_dir.is_relative_to(HOME):
                    label = "~/" + base_dir.relative_to(HOME).as_posix()
                    require(selector(rules["revision"], "exclude", label) not in rules["excluded"])
    else:
        folder, match = select(root, login, rules)
        other = select(primary, login, rules)[0] if root != primary else folder
    check_subfolders(root, primary, rules, cwd=cwd)
    roots = sorted({folder, other})
    require(not any(KEY.is_relative_to(d) or Path(row["gh"]).resolve().is_relative_to(d) for d in roots))
    if selecting:
        require(match and github_cli() == row["gh"])
        row.update(device=device(create=True), workspace=match)
    elif not pending:
        require(row["workspace"] == match and row["device"] == device())
    value = dict(version=1, roots=roots, owners=[login], exclude=[], connection=row["connection"],
                 gh=row["gh"], device=row["device"])
    return dict(policy, account_repositories=value, _workspace=True)


def accept(root, gitdir, policy, row, data, *, cwd=None):
    row.update(phase="ready", policy=data)
    return effective(root, gitdir, policy, row, selecting=True, cwd=cwd)


def github_cli():
    # No PATH, shell startup files, project shims or project configuration.
    for exe in (HOME / ".local/bin/gh", Path("/opt/homebrew/bin/gh"),
                Path("/usr/local/bin/gh"), Path("/usr/bin/gh"), Path("/home/linuxbrew/.linuxbrew/bin/gh")):
        if not os.path.lexists(exe):
            continue
        real = exe.resolve(strict=True)
        meta = real.stat()
        require(os.access(exe, os.X_OK) and stat.S_ISREG(meta.st_mode)
                and meta.st_uid in (0, os.getuid()) and not meta.st_mode & 0o022)
        for item in (exe, real):
            if item.is_relative_to(HOME):
                require(not repository(item.parent)[0] and item.parent == item.parent.resolve())
                for directory in item.parents:
                    if directory == HOME:
                        break
                    checkout.managed_directory(directory)
        return str(exe)
    raise PermissionError


def start(root, gitdir, policy, connection, *, registering=False, cwd=None):
    """Reject local exclusions or ambiguous paths before even suggesting a policy check."""
    skills = POLICY.with_name("skills.json")
    alias = device() if POLICY.name == PROFILES[0] and os.path.lexists(skills) else AGENT
    require(eligible(policy) and connection["url"].startswith("https://"))
    row = dict(automatic=True, connection=connection, phase="policy_ready",
               device=alias, gh=github_cli())
    proposed = effective(root, gitdir, policy, row, cwd=cwd)
    row["local"] = checkout.inspect(root, gitdir, proposed, registering=registering, cwd=cwd)["local"]
    return row, proposed
