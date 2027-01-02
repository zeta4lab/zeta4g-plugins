"""Manage Pantry for a checkout. Only explicit sample operations use the memory CLI."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autosave
import connection
import guard
import work
import memory
import registrations
import recall
import revision
import sample
from state import (AGY, Binding, MANUAL_SCOPES, POLICY, atomic, check_installation_files, device_policy,
                   lock, private_dir, repository)

ROOT = Path(__file__).resolve().parents[1]


def installed():
    """Name the usual cause. A permissive umask leaves installed hooks group-writable."""
    if ROOT != AGY / "plugins/zeta4g-pantry":
        return "not-installed"
    try:
        check_installation_files(ROOT)
    except OSError:
        return "writable-by-others"
    return "ready"


def check_installation():
    state = installed()
    if state == "not-installed":
        raise SystemExit("Run the helper from the installed plugin, not from a checkout.")
    if state != "ready":
        raise SystemExit("Other users can change the installed hooks. Set umask 022, uninstall and install "
                         "the plugin again from a source without group write access.")


def binding(policy):
    ctx = Binding(Path.cwd(), policy)
    if not ctx.enabled:
        raise SystemExit("No matching Git checkout. Check the root and worktree registration.")
    if ctx.requires_mode and not connection.matches(ctx):
        raise SystemExit("The user-level my-zeta4g configuration changed. Check the approved connection.")
    return ctx


def setup(args):
    root, _ = repository(Path.cwd())
    if not root:
        raise SystemExit("Start in the Git checkout to register.")
    entry = dict(label=args.label, project=args.project, device=args.device, mode=args.mode,
                 auto_title=args.auto_title, memory_scope=args.memory_scope)
    if args.preserve:
        entry["title_mode"] = "preserve"
    if args.worktree_of:
        entry["worktree_of"] = str(Path(args.worktree_of).resolve(strict=True))
    if args.memory_scope != "local":
        try:
            entry["connection"] = connection.configured(root, args.project, args.mode, Path.cwd())
        except memory.ERRORS:
            raise SystemExit("Check the user-level my-zeta4g definition, supported options and any workspace copy. "
                             "Leave the existing sign-in in place.")
    elif args.mode != "read":
        raise SystemExit("Local checkpoints do not require write access.")

    def proposal():
        policy = device_policy()
        if str(root) in policy["repositories"]:
            raise SystemExit("Already registered. Run doctor or review the private policy.")
        policy["repositories"][str(root)] = entry
        binding(policy)
        return policy

    proposed = proposal()
    print(f"Project {args.project} | {args.mode} | memory {args.memory_scope} | "
          f"independent knowledge | automatic titles {args.auto_title}")
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing this checkout.")
        return
    check_installation()
    with lock(private_dir(POLICY.parent)):
        if proposal() != proposed:
            raise SystemExit("Policy changed. Preview again.")
        atomic(POLICY, proposed)
    print("Added this checkout to Pantry for Antigravity. Review /hooks and start a new conversation.")


def configure_updates(args):
    check_installation()
    revision.configure(binding(device_policy()), args)


def configure_autosave(args):
    check_installation()
    ctx = binding(device_policy()) if args.enable else None
    autosave.configure(ctx, args)


def configure_titles(args):
    desired = bool(args.auto)
    mode = "preserve" if args.preserve else "replace" if args.replace else None

    def proposal():
        policy = device_policy()
        ctx = binding(policy)
        if ctx.inherited:
            raise SystemExit("This linked worktree follows its main checkout. Configure titles in the main "
                             "checkout, or register this worktree separately with --worktree-of.")
        entry = policy["repositories"][str(ctx.root)]
        entry["auto_title"] = desired
        if desired:
            if mode == "preserve":
                entry["title_mode"] = "preserve"
            elif mode == "replace":
                entry["title_mode"] = "replace"
            else:
                entry.setdefault("title_mode", "replace")
        binding(policy)
        return ctx, policy

    ctx, proposed = proposal()
    effective = proposed["repositories"][str(ctx.root)].get("title_mode", "replace") if desired else "off"
    print(f"Project {ctx.project} | automatic titles {desired} | title mode {effective}")
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing this checkout.")
        return
    check_installation()
    with lock(private_dir(POLICY.parent)):
        if proposal()[1] != proposed:
            raise SystemExit("Policy changed. Preview again.")
        atomic(POLICY, proposed)
    print(f"Updated automatic titles to {'enabled (' + effective + ')' if desired else 'disabled'} for this checkout.")


def doctor(args):
    if args.all_clients:
        return registrations.diagnose(args)
    policy = device_policy()
    candidate = Binding(Path.cwd(), policy)
    if not candidate.enabled:
        import discovery
        import workspaces
        check_installation()
        root, gitdir = repository(candidate.cwd)
        if (not root or root != candidate.repo or str(root) in policy["repositories"]
                or not workspaces.eligible(policy)):
            raise SystemExit("No matching Git checkout. Check the root and worktree registration.")
        workspaces.start(root, gitdir, policy, discovery.configured(candidate), cwd=candidate.cwd)
        result = dict(configuration="workspace", registration="check-at-runtime", project=None,
                      workspace_policy="check-at-runtime", memory_scope="local", transport="oauth",
                      personal_autosave="off", live_mcp="not_checked", automatic_sessions=False,
                      work_delivery=work.diagnostics(), secret_guard=guard.status(ROOT / "hooks.json"),
                      auto_title=True, title_mode="replace", installation="ready")
        print(json.dumps(result, sort_keys=True) if args.json else
              f"Personal workspace candidate. Work delivery {result['work_delivery']}")
        return
    ctx = binding(policy)
    report = dict(configuration="matched", registration="worktree" if ctx.inherited else "checkout",
                  project=ctx.project, requested_access=ctx.mode,
                  memory_scope=ctx.memory_scope, personal_autosave=autosave.status(ctx), automatic_sessions=False,
                  auto_title=ctx.auto_title,
                  title_mode=ctx.title_mode if ctx.auto_title else "off",
                  cross_client_recall=recall.status(ctx),
                  personal_updates="automatic" if revision.automatic(ctx) else "ask",
                  transport=ctx.connection["transport"] if ctx.requires_mode else "none",
                  live_mcp="not_checked", installation=installed(),
                  work_delivery=work.diagnostics(), secret_guard=guard.status(ROOT / "hooks.json"))
    if ctx.requires_mode:
        report["required_server_mode"] = ctx.memory_scope
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(" | ".join(f"{key}={value}" for key, value in report.items()))
        print("Check agy plugin list, /hooks and /mcp separately.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    register = commands.add_parser("setup", allow_abbrev=False)
    register.add_argument("--label", required=True)
    register.add_argument("--project", required=True)
    register.add_argument("--device", required=True)
    register.add_argument("--mode", choices=("read", "write"), default="read")
    register.add_argument("--memory-scope", choices=MANUAL_SCOPES, default="local")
    register.add_argument("--auto-title", action="store_true")
    register.add_argument("--preserve", action="store_true",
                          help="Protect existing titles and later edits when automatic titles are enabled.")
    register.add_argument("--worktree-of")
    register.add_argument("--apply", action="store_true")
    register.set_defaults(run=setup)
    title_cmd = commands.add_parser("titles", allow_abbrev=False,
                                    help="Preview or apply optional automatic conversation titles.")
    title_mode = title_cmd.add_mutually_exclusive_group(required=True)
    title_mode.add_argument("--auto", action="store_true")
    title_mode.add_argument("--off", action="store_true")
    title_policy = title_cmd.add_mutually_exclusive_group()
    title_policy.add_argument("--replace", action="store_true",
                              help="Allow automatic updates to replace existing titles and later edits (default).")
    title_policy.add_argument("--preserve", action="store_true",
                              help="Protect existing titles and later edits.")
    title_cmd.add_argument("--apply", action="store_true")
    title_cmd.set_defaults(run=configure_titles)
    automatic = commands.add_parser("autosave", allow_abbrev=False,
                                    help="Review local work record settings.")
    action = automatic.add_mutually_exclusive_group(required=True)
    action.add_argument("--enable", action="store_true")
    action.add_argument("--disable", action="store_true", help="Stop work records and clear this checkout's queue.")
    action.add_argument("--inherit", action="store_true", help="Clear the checkout override and follow the account.")
    automatic.add_argument("--apply", action="store_true")
    automatic.set_defaults(run=configure_autosave)
    revision.arguments(commands, configure_updates)
    sample.arguments(commands)
    check = commands.add_parser("doctor", allow_abbrev=False)
    check.add_argument("--json", action="store_true")
    recall.arguments(commands, binding, guard=check_installation)
    registrations.arguments(commands, check, binding, guard=check_installation,
                            configured=connection.configured)
    check.set_defaults(run=doctor)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        args.run(args)
    except (subprocess.SubprocessError, *memory.ERRORS):
        raise SystemExit("Invalid checkout, configuration or permissions. Review settings privately.")


if __name__ == "__main__":
    main()
