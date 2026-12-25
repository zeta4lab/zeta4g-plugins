"""Device trust boundaries and the owner-only registration preview."""
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

import checkout
from checkout import PROFILE, PROFILES, require
import delegation
import github
import memory
from state import NAME, POLICY, atomic, lock, private_dir, read_json, repository


def policy():
    if os.path.lexists(POLICY):
        return read_json(POLICY)
    return {"version": 2, "repositories": {}}


def proposal(args, current):
    require(type(current.get("version")) is int and current["version"] == 2
            and isinstance(current["repositories"], dict) and "memory_scope" not in current)
    changed = current.copy()
    if args.disable_repositories:
        require(not any((args.device, args.personal_root, args.exclude_root, args.github_owner, args.gh)))
        changed.pop(PROFILE, None)
        return changed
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
    connection = memory.repository_connection(Path(roots[0]))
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
        if PROFILE in other:
            peer = checkout.profile(other)
            require(peer["device"] != spec["device"] and peer["connection"]["url"] == connection["url"])
    return changed


def setup(args):
    if not any((args.personal_root, args.exclude_root, args.github_owner, args.device, args.gh,
                args.disable_repositories)):
        return delegation.setup(args)
    if args.restore:
        raise SystemExit("Restore the global skill separately after disabling account discovery.")
    delegation.check_installation()
    current = policy()
    changed = proposal(args, current)
    if args.disable_repositories:
        print("Disable account repository discovery on this client. Keep manual policies and login.")
    else:
        spec = changed[PROFILE]
        print("Device", spec["device"], "| OAuth", spec["connection"]["url"], "| GitHub CLI", spec["gh"])
        print("Trusted personal folders", spec["roots"], "| excluded", spec["exclude"], "| owners", spec["owners"])
        print("Verify GitHub identity and history. Resolve only this fingerprint via native OAuth. "
              "Inherit personal write access only for an owner-registered project. No account or OAuth edits.")
        if POLICY.name == PROFILES[0]:
            import global_gate
            global_gate.install(preview=True)
        delegation.setup(args)
    if not args.apply:
        print("Preview only. Review the folders and repeat with --apply once per client.")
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
    p = checkout.profile(current)
    root, gitdir = repository(Path.cwd())
    require(root and NAME.fullmatch(args.project) and memory.repository_connection(root) == p["connection"])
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
    global_entry.add_argument("--disable-repositories", action="store_true")
    global_entry.set_defaults(run=command)
    entry = commands.add_parser("repository", allow_abbrev=False,
                                help="Print a verified owner registration line and settings link.")
    entry.add_argument("--project", required=True)
    entry.set_defaults(run=command)


def account_link(current, args):
    root, gitdir = repository(Path.cwd())
    if not root or PROFILE not in current or str(root) in current["repositories"]:
        return False
    if args.both or args.apply:
        raise SystemExit("--account only displays the owner's sign-in link.")
    delegation.check_installation()
    try:
        checkout.inspect(root, gitdir, current)
        connection = checkout.profile(current)["connection"]
        require(memory.repository_connection(root) == connection and delegation.status() == "linked")
    except (subprocess.SubprocessError, *memory.ERRORS):
        raise SystemExit("Check the approved personal workspace and connection.")
    print(urlsplit(connection["url"])._replace(path="/oauth/personal-autosave").geturl())
    return True


def diagnose(current, args):
    root, gitdir = repository(Path.cwd())
    if not root or PROFILE not in current or str(root) in current["repositories"]:
        return False
    if getattr(args, "server", False):
        raise SystemExit("Use the server host for Base checks.")
    try:
        p = checkout.profile(current)
        require(memory.repository_connection(root) == p["connection"] and delegation.status() == "linked")
        checkout.inspect(root, gitdir, current)
    except (subprocess.SubprocessError, *memory.ERRORS):
        raise SystemExit("No verified personal workspace. Check local exclusions, Git and connection settings.")
    report = dict(configuration="workspace", registration="check-at-runtime", transport="oauth",
                  memory_scope="local", project=None, automatic_sessions=False,
                  account_autosave="check-at-runtime", personal_autosave="off", live_mcp="not_checked",
                  global_skill=delegation.status(), duplicate_plugins=delegation.duplicate_plugins())
    if args.json:
        import json
        print(json.dumps(report, sort_keys=True))
    else:
        print("Personal workspace only. No live grant checked. Verify GitHub and account registration "
              "in a development prompt. Use status in that same session.")
    return True
