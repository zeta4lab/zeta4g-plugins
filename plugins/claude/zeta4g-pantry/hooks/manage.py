"""Manage Pantry for a checkout. Only explicit sample operations use the memory CLI."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connection
import autosave
import delegation
import enrollment
import guard
import work
import memory
import registrations
import recall
import revision
import sample
from state import Binding, MANUAL_SCOPES, POLICY, atomic, lock, private_dir, read_json, repository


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
            entry["connection"] = connection.configured(root, args.project, args.mode)
        except memory.ERRORS:
            raise SystemExit("Check the user-level my-zeta4g definition and supported connection options. "
                             "Leave existing OAuth settings in place.")
    elif args.mode != "read":
        raise SystemExit("Local checkpoints do not require write access.")

    def proposal():
        policy = (read_json(POLICY) if os.path.lexists(POLICY)
                  else {"version": 2, "repositories": {}})
        if str(root) in policy["repositories"]:
            raise SystemExit("Already registered. Run doctor or review the private policy.")
        policy["repositories"][str(root)] = entry
        binding(policy)
        return policy

    proposed = proposal()
    print(f"Project {args.project} | {args.mode} | memory {args.memory_scope} | "
          f"independent knowledge | automatic titles {args.auto_title}")
    if entry.get("connection", {}).get("transport") == "oauth":
        print("Reuse Claude Code OAuth. Only the checkout policy will be written.")
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing this checkout.")
        return
    delegation.check_installation()
    with lock(private_dir(POLICY.parent)):
        if proposal() != proposed:
            raise SystemExit("Policy changed. Preview again.")
        atomic(POLICY, proposed)
    print("Added this checkout to Claude Pantry. Review /hooks and start a new session.")


def configure_autosave(args):
    if args.enable and not os.path.lexists(POLICY):
        raise SystemExit("Register this checkout before configuring personal autosave.")
    if args.account and enrollment.account_link(enrollment.policy(), args):
        return
    autosave.configure(binding(read_json(POLICY)) if args.enable or args.account else None, args)


def configure_updates(args):
    delegation.check_installation()
    revision.configure(binding(enrollment.policy()), args)


def configure_titles(args):
    desired = bool(args.auto)
    mode = "preserve" if args.preserve else "replace" if args.replace else None

    def proposal():
        policy = read_json(POLICY)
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
    delegation.check_installation()
    with lock(private_dir(POLICY.parent)):
        if proposal()[1] != proposed:
            raise SystemExit("Policy changed. Preview again.")
        atomic(POLICY, proposed)
    print(f"Updated automatic titles to {'enabled (' + effective + ')' if desired else 'disabled'} for this checkout.")


def doctor(args):
    if args.all_clients:
        return registrations.diagnose(args)
    policy = enrollment.policy()
    if enrollment.diagnose(policy, args):
        return
    ctx = binding(policy)
    report = dict(configuration="matched", registration="worktree" if ctx.inherited else "checkout",
                  project=ctx.project, requested_access=ctx.mode,
                  memory_scope=ctx.memory_scope, personal_autosave=autosave.status(ctx),
                  cross_client_recall=recall.status(ctx),
                  personal_updates="automatic" if revision.automatic(ctx) else "ask",
                  automatic_sessions=False, auto_title=ctx.auto_title,
                  title_mode=ctx.title_mode if ctx.auto_title else "off",
                  transport=ctx.connection["transport"] if ctx.requires_mode else "none", live_mcp="not_checked",
                  global_skill=delegation.status(), duplicate_plugins=delegation.duplicate_plugins(),
                  work_delivery=work.diagnostics(), secret_guard=guard.status(Path(__file__).with_name("hooks.json")))
    if ctx.requires_mode:
        report["required_server_mode"] = ctx.memory_scope
        if report["transport"] == "oauth":
            report["oauth_options_pinned"] = "server_hash" in ctx.connection
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(" | ".join(f"{key}={value}" for key, value in report.items()))
        print("Check the active plugin, /hooks and any user MCP connection separately.")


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
                                    help="Preview or apply optional automatic session titles.")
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
    personal = commands.add_parser("setup-global", allow_abbrev=False)
    personal.add_argument("--apply", action="store_true")
    personal.add_argument("--restore", action="store_true")
    enrollment.arguments(personal, commands)
    automatic = commands.add_parser("autosave", allow_abbrev=False,
                                    help="Review local work record settings.")
    action = automatic.add_mutually_exclusive_group(required=True)
    action.add_argument("--account", action="store_true", help="Print the account settings link without contacting the server.")
    action.add_argument("--enable", action="store_true")
    action.add_argument("--disable", action="store_true", help="Block local and account autosaves here.")
    action.add_argument("--inherit", action="store_true", help="Clear the checkout override and follow the account.")
    automatic.add_argument("--both", action="store_true", help="Review both registered default clients.")
    automatic.add_argument("--apply", action="store_true", help="Apply the reviewed selection.")
    automatic.set_defaults(run=configure_autosave)
    revision.arguments(commands, configure_updates)
    sample.arguments(commands)
    check = commands.add_parser("doctor", allow_abbrev=False)
    check.add_argument("--json", action="store_true")
    recall.arguments(commands, binding, guard=delegation.check_installation)
    registrations.arguments(commands, check, binding, guard=delegation.check_installation,
                            configured=connection.configured)
    check.set_defaults(run=doctor)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        args.run(args)
    except memory.ERRORS:
        raise SystemExit("Invalid checkout, configuration or permissions. Review settings privately.")


if __name__ == "__main__":
    main()
