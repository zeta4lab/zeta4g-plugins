"""Device trust boundaries and the owner-only registration preview."""
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

import checkout
from checkout import PAUSED, PROFILE, PROFILES, require
import delegation
import github
import memory
from connection import repository_connection
import workspaces
from state import NAME, POLICY, atomic, lock, private_dir, read_json, repository


def policy():
    return checkout.device_policy()


def proposal(args, current):
    require(type(current.get("version")) is int and current["version"] == 2
            and isinstance(current["repositories"], dict) and "memory_scope" not in current)
    changed = current.copy()
    if args.disable_repositories or args.account_workspaces:
        require(not any((args.device, args.personal_root, args.exclude_root, args.github_owner, args.gh)))
        if args.disable_repositories:
            if PROFILE in changed:
                require(PAUSED not in current)
                changed[PAUSED] = changed.pop(PROFILE)
            changed["account_workspaces"] = False
        else:
            if PAUSED in changed:
                require(PROFILE not in current and current.get("account_workspaces") is False)
                changed[PROFILE] = changed.pop(PAUSED)
                checkout.profile(changed)
            changed.pop("account_workspaces", None)
        return changed
    changed.pop(PAUSED, None)
    changed.pop("account_workspaces", None)
    if not args.device or not args.personal_root or not args.github_owner:
        raise SystemExit("Specify --device, --personal-root and --github-owner together.")
    roots = sorted({str(checkout.workspace(v)) for v in args.personal_root})
    exclude = sorted(set(args.exclude_root or []))
    for value in exclude:
        path = Path(value)
        require(path.is_absolute() and path.resolve() == path and any(path.is_relative_to(r) for r in roots))
    tool = github.executable(args.gh or shutil.which("gh") or "", roots)
    require(not any(delegation.ROOT.is_relative_to(root) or delegation.DIRECTORY.is_relative_to(root)
                    for root in roots))
    connection = repository_connection(Path(roots[0]))
    spec = dict(version=1, device=args.device, roots=roots, exclude=exclude, gh=str(tool),
                owners=sorted({x.lower() for x in args.github_owner}), connection=connection)
    changed[PROFILE] = spec
    checkout.profile(changed)
    if POLICY.name == PROFILES[0]:
        import global_gate
        global_gate.legacy_profile(spec)
    for name in PROFILES:
        if name == POLICY.name or not os.path.lexists(POLICY.with_name(name)):
            continue
        other = read_json(POLICY.with_name(name))
        if PAUSED in other:
            require(PROFILE not in other and other.get("account_workspaces") is False)
            other[PROFILE] = other[PAUSED]
        if PROFILE in other:
            peer = checkout.profile(other)
            require(peer["device"] != spec["device"] and peer["connection"]["url"] == connection["url"])
    return changed


def setup(args):
    if not any((args.personal_root, args.exclude_root, args.github_owner, args.device, args.gh,
                args.disable_repositories, args.account_workspaces)):
        return delegation.setup(args)
    if args.restore:
        raise SystemExit("Restore the global skill separately after disabling account discovery.")
    delegation.check_installation()
    current = policy()
    changed = proposal(args, current)
    if args.disable_repositories:
        print("Disable account repository discovery on this client. Keep manual policies and login.")
    elif args.account_workspaces:
        print("Enable account discovery. Keep explicit checkout policies and existing local limits.")
        if PROFILE in changed:
            spec = checkout.profile(changed)
            print("Device profile takes priority. Folders", spec["roots"], "| excluded", spec["exclude"],
                  "| owners", spec["owners"])
    else:
        spec = changed[PROFILE]
        print("Device", spec["device"], "| OAuth", spec["connection"]["url"], "| GitHub CLI", spec["gh"])
        print("Trusted personal folders", spec["roots"], "| excluded", spec["exclude"], "| owners", spec["owners"])
        print("Verify GitHub identity and history. Look up this fingerprint via native OAuth. "
              "A new project also needs a matching account folder. Setup makes no account or OAuth edits.")
    if not args.disable_repositories:
        if POLICY.name == PROFILES[0]:
            import global_gate
            global_gate.install(preview=True)
        delegation.setup(args)
    if not args.apply:
        print("Preview only. Review the device change and repeat with --apply.")
        return
    with lock(private_dir(POLICY.parent)):
        delegation.check_installation()
        require(policy() == current and proposal(args, current) == changed)
        if not args.disable_repositories:
            require(delegation.status() == "linked")
            if POLICY.name == PROFILES[0]:
                import global_gate
                global_gate.install(preview=False)
        if changed != current:
            atomic(POLICY, changed)
            require(read_json(POLICY) == changed)
    print("Device policy verified. Existing explicit checkouts retain their settings.")


def preview(args):
    delegation.check_installation()
    current = policy()
    root, gitdir = repository(Path.cwd())
    require(root and NAME.fullmatch(args.project))
    if PROFILE not in current:
        if not args.verify_current:
            raise SystemExit("To query GitHub for this checkout only, review its origin and use --verify-current.")
        # A foreground request can verify this repository for browser registration.
        # It never installs a local folder profile or authorizes a memory call.
        connection = repository_connection(root, True)
        _, current = workspaces.start(root, gitdir, current, connection, registering=True)
    p = checkout.profile(current)
    require(repository_connection(root) == p["connection"])
    info = checkout.inspect(root, gitdir, current, registering=True)
    require(info["project"] in (None, args.project))
    _, owner, repo = github.verify(root, gitdir, current, registering=True)
    print("Verify the personal repository", info["owner"] + "/" + info["name"], "and existing project", args.project)
    print("Registration line")
    print(f"github.com/{owner}/{repo} {args.project}")
    print("Sign in as the owner. Review the IDs and register once. Do not submit from a tool.")
    print(urlsplit(p["connection"]["url"])._replace(path="/oauth/personal-autosave").geturl())


def command(args):
    try:
        if getattr(args, "project", None) is not None:
            return preview(args)
        return setup(args)
    except (subprocess.SubprocessError, *memory.ERRORS):
        raise SystemExit("Could not verify the trusted workspace, GitHub history, installation or private settings. "
                         "Keep work local and review the device configuration.") from None


def arguments(global_entry, commands):
    global_entry.add_argument("--device")
    global_entry.add_argument("--personal-root", action="append", help="Absolute trusted personal parent directory.")
    global_entry.add_argument("--exclude-root", action="append", help="Exclude this folder and its descendants.")
    global_entry.add_argument("--github-owner", action="append", help="Trusted personal GitHub owner or organization.")
    global_entry.add_argument("--gh", help="Absolute path to a trusted GitHub CLI.")
    mode = global_entry.add_mutually_exclusive_group()
    mode.add_argument("--disable-repositories", action="store_true")
    mode.add_argument("--account-workspaces", action="store_true",
                      help="Restore account discovery or refresh an earlier global path checker.")
    global_entry.set_defaults(run=command)
    entry = commands.add_parser("repository", allow_abbrev=False,
                                help="Print a verified owner registration line and settings link.")
    entry.add_argument("--project", required=True)
    entry.add_argument("--verify-current", action="store_true",
                       help="Verify this checkout with GitHub once without setting up a device profile.")
    entry.set_defaults(run=command)


def check_offline(root, gitdir, current):
    if PROFILE in current:
        p = checkout.profile(current)
        require(repository_connection(root) == p["connection"] and delegation.status() == "linked")
        checkout.inspect(root, gitdir, current)
        return p
    delegation.check_installation()
    require(delegation.status() in ("absent", "linked") and delegation.compatible_handoff())
    connection = repository_connection(root, True)
    _, proposed = workspaces.start(root, gitdir, current, connection)
    return checkout.profile(proposed)


def account_link(current, args):
    root, gitdir = repository(Path.cwd())
    if not root or checkout.registration(current, root, checkout.primary_of(root, gitdir)):
        return False
    if args.both or args.apply:
        raise SystemExit("--account only displays the owner's sign-in link.")
    delegation.check_installation()
    try:
        connection = check_offline(root, gitdir, current)["connection"]
    except (subprocess.SubprocessError, *memory.ERRORS):
        raise SystemExit("Check the approved personal workspace and connection.")
    print(urlsplit(connection["url"])._replace(path="/oauth/personal-autosave").geturl())
    return True


def diagnose(current, args):
    root, gitdir = repository(Path.cwd())
    if not root or checkout.registration(current, root, checkout.primary_of(root, gitdir)):
        return False
    if getattr(args, "server", False):
        raise SystemExit("Use the server host for Base checks.")
    try:
        candidate = check_offline(root, gitdir, current)
    except (subprocess.SubprocessError, *memory.ERRORS):
        raise SystemExit("No verified personal workspace. Check local exclusions, Git and connection settings.")
    import work
    import guard
    report = dict(work_delivery=work.diagnostics(), secret_guard=guard.status(Path(__file__).with_name("hooks.json")),
                  configuration="workspace", registration="check-at-runtime", transport="oauth",
                  memory_scope="local", project=None, automatic_sessions=False,
                  account_autosave="check-at-runtime", personal_autosave="off", live_mcp="not_checked",
                  global_skill=delegation.status(), duplicate_plugins=delegation.duplicate_plugins())
    report["workspace_policy"] = "device" if PROFILE in current else "check-at-runtime"
    if POLICY.name == PROFILES[0]:
        import global_gate
        try:
            native = global_gate.legacy_profile(candidate)
            report["global_path_gate"] = global_gate.check_files(native, PROFILE not in current)
            if report["global_path_gate"] == "ready":
                global_gate.check_creation()
        except memory.ERRORS:
            report["global_path_gate"] = "review"
    if not args.json:
        print(f"Work delivery {report['work_delivery']}")
    if args.json:
        import json
        print(json.dumps(report, sort_keys=True))
    elif report.get("global_path_gate") == "review":
        print("Global path checker needs review. Keep work local. Preview setup-global --account-workspaces.")
    else:
        print("No live grant checked. Verify the personal workspace, GitHub and account registration "
              "on the next eligible request. Use status in that same session.")
    return True
