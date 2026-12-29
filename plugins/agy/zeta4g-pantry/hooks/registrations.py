"""Review explicit checkout registrations offline. Never edit another client's policy."""
import copy
import json
import os
from pathlib import Path
import uuid

from checkpoint import title
from state import (MANUAL_SCOPES, NAME, POLICY, atomic, atomic_bytes, digest,
                   eligible, lock, private_dir, read_json, repository, trusted_file)

CLIENTS = {"codex": "policy.json", "claude": "claude-policy.json", "agy": "agy-policy.json"}


def metadata(entry, version):
    project, device, mode = entry["project"], entry["device"], entry["mode"]
    scope = entry.get("memory_scope")
    if (not NAME.fullmatch(project) or not NAME.fullmatch(device) or mode not in ("read", "write")
            or (version == 2 and scope not in MANUAL_SCOPES)
            or (version == 1 and "memory_scope" in entry)
            or type(entry.get("automatic_sessions", False)) is not bool):
        raise ValueError
    return dict(project=project, label=title(entry["label"]), mode=mode,
                memory_scope=scope or "legacy", worktree="worktree_of" in entry)


def load(path):
    if not os.path.lexists(path):
        return {"version": 2, "repositories": {}}
    if path.parent.resolve() != path.parent or path.parent.stat().st_mode & 0o077:
        raise PermissionError
    data = read_json(path)
    version = data.get("version")
    if (type(version) is not int or version not in (1, 2) or "memory_scope" in data
            or not isinstance(data.get("repositories"), dict)):
        raise ValueError
    for key, entry in data["repositories"].items():
        root = Path(key)
        if (not root.is_absolute() or str(root) != key or ".." in root.parts
                or not isinstance(entry, dict) or path.is_relative_to(root)):
            raise ValueError
        metadata(entry, version)
    return data


def location(root):
    """Only a missing leaf below a reachable, canonical parent is eligible for pruning."""
    try:
        if root.parent.resolve(strict=True) != root.parent or not root.parent.is_dir():
            return "unknown"
        try:
            root.lstat()
        except FileNotFoundError:
            return "missing"
        if root.is_symlink() or not root.is_dir():
            return "unknown"
        return "present"
    except (OSError, RuntimeError):
        return "unknown"


def inventory(policy):
    current, _ = repository(Path.cwd())
    rows = []
    for key, entry in sorted(policy["repositories"].items()):
        root = Path(key)
        rows.append(dict(id=digest(key)[:12], current=root == current, state=location(root),
                         **metadata(entry, policy["version"])))
    return rows


def display(obj, as_json):
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, sort_keys=True))
    else:
        for key, value in obj.items():
            if isinstance(value, (list, dict)):
                values = value.items() if isinstance(value, dict) else enumerate(value, 1)
                for name, fields in values:
                    print(name, "|", " | ".join(f"{k}={v}" for k, v in fields.items()))
            else:
                print(f"{key}={value}")


def listing(args):
    data = load(POLICY)
    rows = inventory(data)
    display(dict(version=data["version"], count=len(rows), registrations=rows), args.json)


def entry_at(data, root, primary):
    """Inspect explicit and inherited peer registrations without importing peer code."""
    entry = data["repositories"].get(str(root))
    if entry is not None or not primary:
        return entry
    excluded = any(root.is_relative_to(x) for profile in ("account_repositories", "paused_account_repositories")
                   for x in data.get(profile, {}).get("exclude", []))
    parent = data["repositories"].get(str(primary))
    if not excluded and parent and "worktree_of" not in parent:
        return dict(parent, worktree_of=str(primary))
    return None


def diagnose(args):
    """Compare registrations in this private profile. Peer settings are data, never executable."""
    if getattr(args, "server", False):
        raise SystemExit("Use --server separately for the current client.")
    root, gitdir = repository(Path.cwd())
    if not root:
        raise SystemExit("Start in a Git checkout.")
    primary = gitdir.parent.parent.parent if gitdir.parent.name == "worktrees" else None
    clients, bindings, device_names = {}, set(), []
    for name, filename in CLIENTS.items():
        path = POLICY.with_name(filename)
        try:
            if not os.path.lexists(path):
                clients[name] = dict(registration="absent")
                continue
            data = load(path)
            entry = entry_at(data, root, primary)
            inherited = str(root) not in data["repositories"]
            if entry is None:
                clients[name] = dict(registration="unregistered")
                continue
            if not eligible(root, gitdir, entry):
                raise ValueError
            row = metadata(entry, data["version"])
            row.pop("label")
            row.pop("worktree")
            link = entry.get("connection") or entry
            if row["memory_scope"] != "local":
                bindings.add((row["project"], row["memory_scope"], link["url"]))
                device_names.append(entry["device"])
            clients[name] = dict(registration="inherited" if inherited else "explicit", **row)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
            clients[name] = dict(registration="review")
    issues = []
    if len(bindings) > 1:
        issues.append("project, scope or server differs")
    if len(device_names) != len(set(device_names)):
        issues.append("device alias reused")
    if any(c["registration"] == "review" for c in clients.values()):
        issues.append("invalid or unsafe registration")
    display(dict(clients=clients, review=", ".join(issues) or "none", live_mcp="not_checked"), args.json)


def migrate(policy, args):
    if policy["version"] != 1 or not policy["repositories"]:
        raise SystemExit("Migration requires a nonempty version 1 policy.")
    entries = policy["repositories"]
    scopes = {}
    for assignment in args.scope:
        key, sep, value = assignment.partition("=")
        if not sep or key in scopes or value not in MANUAL_SCOPES:
            raise SystemExit("Use one --scope ID=personal, ID=shared or ID=local per registration.")
        scopes[key] = value
    if args.memory_scope:
        if len(entries) != 1:
            raise SystemExit("Use list and --scope ID=SCOPE for every registration.")
        scopes[digest(next(iter(entries)))[:12]] = args.memory_scope
    if len(scopes) != len(entries) or set(scopes) != {digest(k)[:12] for k in entries}:
        raise SystemExit("Use list and --scope ID=SCOPE for every registration.")
    for key, entry in entries.items():
        if entry.get("automatic_sessions", False) is not False:
            raise SystemExit("Review automatic sessions privately before migration. No policy was changed.")
        entry["memory_scope"] = scopes[digest(key)[:12]]
        if entry["memory_scope"] == "local":
            entry["mode"] = "read"
        metadata(entry, 2)
    policy["version"] = 2


def proposal(current, args, bind, configured):
    proposed = copy.deepcopy(current)
    entries = proposed["repositories"]
    if args.operation == "migrate":
        migrate(proposed, args)
        return proposed
    if args.operation == "prune":
        for key in list(entries):
            if location(Path(key)) == "missing":
                del entries[key]
        return proposed
    root, gitdir = repository(Path.cwd())
    entry = entries.get(str(root))
    if not root or not entry or not eligible(root, gitdir, entry):
        raise SystemExit("Choose an explicitly registered checkout. Inherited entries belong to the main checkout.")
    if args.operation == "remove":
        del entries[str(root)]
        return proposed
    if proposed["version"] != 2 or entry.get("automatic_sessions", False):
        raise SystemExit("Migrate the manual policy to version 2 first.")
    for field in ("label", "project", "device", "mode", "memory_scope"):
        value = getattr(args, field)
        if value is not None:
            entry[field] = value
    if entry["memory_scope"] == "local":
        if args.mode == "write":
            raise SystemExit("Local checkpoints require read mode.")
        entry["mode"] = "read"
        entry.pop("connection", None)
    elif configured and "connection" not in entry:
        entry["connection"] = configured(root, entry["project"], entry["mode"])
    bind(proposed)
    return proposed


def change(args):
    if args.apply and args.guard:
        args.guard()
    current = load(POLICY)
    proposed = proposal(current, args, args.bind, args.configured)
    if current == proposed:
        print("No changes.")
        return
    changes = []
    for key, old in sorted(current["repositories"].items()):
        entry = proposed["repositories"].get(key)
        if entry == old:
            continue
        row = metadata(entry or old, proposed["version"])
        changes.append(dict(id=digest(key)[:12], device_changed=bool(entry and entry["device"] != old["device"]),
                            **row))
    print(f"{args.operation} | {len(changes)} registration(s)")
    display(dict(changes=changes), False)
    if args.operation in ("migrate", "edit") and any(
            row["mode"] == "write" and row["memory_scope"] == "personal" for row in changes):
        print("Personal write registrations can enable verified autosave. Review preferences separately.")
    if args.operation in ("remove", "prune"):
        print("Only explicit registrations are removed. Worktree inheritance or account discovery can apply again.")
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing this change.")
        return
    with lock(private_dir(POLICY.parent)):
        if load(POLICY) != current or proposal(current, args, args.bind, args.configured) != proposed:
            raise SystemExit("Policy or checkout changed. Preview again.")
        raw = trusted_file(POLICY).read_bytes()
        if json.loads(raw) != current:
            raise SystemExit("Policy changed. Preview again.")
        backup = POLICY.with_name(POLICY.name + ".before-" + args.operation + "-" + uuid.uuid4().hex[:12])
        atomic_bytes(backup, raw, replace=False)
        if trusted_file(backup).read_bytes() != raw or trusted_file(POLICY).read_bytes() != raw:
            raise SystemExit("Backup or policy changed. Review privately.")
        atomic(POLICY, proposed)
        if load(POLICY) != proposed:
            raise SystemExit("Review the policy and backup privately.")
    print(f"Updated the private registration policy. Backup file {backup.name}")


def arguments(commands, doctor, bind, *, guard=None, configured=None, legacy=False):
    doctor.add_argument("--all-clients", action="store_true", help="Compare private registrations offline.")
    view = commands.add_parser("list", allow_abbrev=False, help="List explicit registrations without paths.")
    view.add_argument("--json", action="store_true")
    view.set_defaults(run=listing)
    actions = ["edit", "remove", "prune"]
    if legacy:
        actions.append("migrate")
    for name in actions:
        parser = commands.add_parser(name, allow_abbrev=False)
        if name == "edit":
            for field in ("label", "project", "device"):
                parser.add_argument("--" + field)
            parser.add_argument("--mode", choices=("read", "write"))
            parser.add_argument("--memory-scope", choices=MANUAL_SCOPES)
        if name == "migrate":
            scope = parser.add_mutually_exclusive_group(required=True)
            scope.add_argument("--memory-scope", choices=MANUAL_SCOPES)
            scope.add_argument("--scope", action="append", default=[], metavar="ID=SCOPE")
        parser.add_argument("--apply", action="store_true", help="Back up and replace the reviewed private policy.")
        parser.set_defaults(run=change, operation=name, bind=bind, guard=guard, configured=configured)
