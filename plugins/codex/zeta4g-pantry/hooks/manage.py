"""Manage Pantry for a checkout. Never print connection values."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autosave
import delegation
import enrollment
import guard
import work
import memory
import connection
import registrations
import recall
import revision
import sample
import titles
from state import (Binding, CODEX, HOME, MANUAL_SCOPES, POLICY, atomic, lock, private_dir, read_json,
                   repository, trusted_executable)


def binding(policy):
    ctx = Binding(Path.cwd(), policy)
    if not ctx.enabled:
        raise SystemExit("No matching checkout. Check the exact root and worktree_of setting.")
    if ctx.auto:
        raise SystemExit("Pantry uses the CLI for work sessions. Review pending work before disabling automatic_sessions.")
    try:
        connection.configured(ctx)
    except memory.ERRORS:
        raise SystemExit("Check my-zeta4g in config.toml, the endpoint, bridge and project grants.")
    if ctx.codex:
        try:
            trusted_executable(ctx.codex, ctx.root, "codex")
        except memory.ERRORS:
            raise SystemExit(titles.REFUSED + " Or disable automatic titles.")
    return ctx


def transport_name(url, bridge):
    if bridge:
        return "local bridge"
    return ("remote HTTPS (Codex OAuth)" if urlsplit(url).path == "/oauth/mcp"
            else "remote HTTPS (bearer environment)")


def setup(args):
    root, _ = repository(Path.cwd())
    if not root:
        raise SystemExit("Start in the Git checkout to register.")
    if POLICY.is_relative_to(root):
        raise SystemExit("Keep the Pantry policy outside the checkout.")
    try:
        server = connection.configured_server()
    except memory.ERRORS:
        raise SystemExit("Configure one my-zeta4g server in the user Codex config first.")
    entry = dict(label=args.label, project=args.project, device=args.device,
                 mode=args.mode, automatic_sessions=False)
    if args.auto_title:
        cli = args.title_cli or shutil.which("codex")
        if not cli:
            raise SystemExit("Codex executable not found. Pass --title-cli with a trusted path.")
        trusted_executable(cli, root, "codex")
        entry["title_cli"] = str(cli)
    if args.preserve:
        entry["title_mode"] = "preserve"
    if args.worktree_of:
        entry["worktree_of"] = str(Path(args.worktree_of).resolve(strict=True))
    if "command" in server:
        argv = server.get("args", [])
        if len(argv) != 4 or argv[0::2] != ["--server-url", "--memory-policy"]:
            raise SystemExit("Use the documented production stdio bridge arguments.")
        entry.update(bridge=server["command"], url=argv[1], memory_policy=argv[3])
    else:
        entry["url"] = server["url"]
    if not entry["url"].startswith("https://"):
        raise SystemExit("Setup requires HTTPS, including for a local database.")

    def proposal():
        config = (read_json(POLICY) if os.path.lexists(POLICY)
                  else {"version": 2 if args.memory_scope else 1, "repositories": {}})
        entries = config["repositories"]
        if str(root) in entries:
            raise SystemExit("This root already has a policy. Run doctor or edit it privately.")
        if config["version"] == 2 and not args.memory_scope:
            raise SystemExit("Version 2 requires an explicit --memory-scope personal, shared or local.")
        if config["version"] == 1 and args.memory_scope:
            raise SystemExit("Review all manual bindings and migrate the policy to version 2 first.")
        if args.memory_scope:
            entry["memory_scope"] = args.memory_scope
        entries[str(root)] = entry
        binding(config)
        return config

    proposed = proposal()
    print(f"Project {args.project} | {args.mode} | memory {args.memory_scope or 'personal'} | independent knowledge | "
          f"{transport_name(entry['url'], 'bridge' in entry)}")
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing the checkout and connection.")
        return
    with lock(private_dir(POLICY.parent)):
        if proposal() != proposed:
            raise SystemExit("Policy changed during setup. Preview again.")
        atomic(POLICY, proposed)
    print("Added this checkout to the private Pantry policy. Review /hooks and restart Codex.")


def configure_autosave(args):
    if args.enable and not os.path.lexists(POLICY):
        raise SystemExit("Register this checkout before configuring personal autosave.")
    if args.account and enrollment.account_link(enrollment.policy(), args):
        return
    autosave.configure(binding(read_json(POLICY)) if args.enable or args.account else None, args)


def configure_updates(args):
    ctx = binding(enrollment.policy())
    if Path(__file__).resolve().is_relative_to(ctx.root):
        raise SystemExit("Run the helper from outside the target checkout.")
    revision.configure(ctx, args)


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
        if desired:
            cli = args.cli or entry.get("title_cli") or shutil.which("codex")
            if not cli:
                raise SystemExit("Codex executable not found. Pass --cli with a trusted path.")
            trusted_executable(cli, ctx.root, "codex")
            entry["title_cli"] = str(cli)
            if mode == "preserve":
                entry["title_mode"] = "preserve"
            elif mode == "replace":
                entry["title_mode"] = "replace"
            else:
                entry.setdefault("title_mode", "replace")
        else:
            entry.pop("title_cli", None)
        binding(policy)
        return ctx, policy

    ctx, proposed = proposal()
    effective = proposed["repositories"][str(ctx.root)].get("title_mode", "replace") if desired else "off"
    print(f"Project {ctx.project} | automatic titles {desired} | title mode {effective}")
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing this checkout.")
        return
    with lock(private_dir(POLICY.parent)):
        if proposal()[1] != proposed:
            raise SystemExit("Policy changed. Preview again.")
        atomic(POLICY, proposed)
    print(f"Updated automatic titles to {'enabled (' + effective + ')' if desired else 'disabled'} for this checkout.")


def hook_status(result, manifest):
    if result.get("errors"):
        return dict(hook_trust="unavailable")
    declared = json.loads(manifest.read_text())["hooks"]
    events = {name[0].lower() + name[1:]: len(groups) for name, groups in declared.items()}
    hooks = [h for h in result["hooks"] if h["source"] == "plugin"
             and h["key"].startswith("zeta4g-pantry@")]
    # One event can hold more than one command, such as the secret guard beside the memory check.
    if (len(hooks) != sum(events.values()) or len({h["key"] for h in hooks}) != len(hooks)
            or any(sum(h["eventName"] == event for h in hooks) != n for event, n in events.items())):
        return dict(hook_trust="missing-or-duplicate")
    if any(Path(h["sourcePath"]) != manifest for h in hooks):
        return dict(hook_trust="different-installation")
    statuses = {}
    for h in hooks:
        status = "disabled" if h["enabled"] is not True else h["trustStatus"]
        if statuses.get(h["eventName"], "trusted") == "trusted":
            statuses[h["eventName"]] = status
    return dict(hook_trust="trusted" if set(statuses.values()) == {"trusted"} else "review",
                events=statuses)


def hook_report(args):
    """Query a running, same-owner daemon. Never start a host or change its trust."""
    from transport import RPCError, Unix
    if args.server or args.all_clients:
        raise SystemExit("Use --hooks separately for this client.")
    report = dict(hook_trust="unavailable", live_mcp="not_checked")
    try:
        with Unix(CODEX / "app-server-control/app-server-control.sock", 3) as rpc:
            if rpc.initialize().get("codexHome") != str(CODEX):
                raise RPCError
            result, = rpc.call("hooks/list", cwds=[str(Path.cwd())])["data"]
        report.update(hook_status(result, Path(__file__).resolve().with_name("hooks.json")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RPCError):
        pass
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print("Hook trust:", report["hook_trust"])
        for event, status in sorted(report.get("events", {}).items()):
            print(event, status)
        print("Review changed hooks in /hooks and reopen the checkout. Trust alone cannot verify execution.")


def doctor(args):
    if args.hooks:
        return hook_report(args)
    if args.all_clients:
        return registrations.diagnose(args)
    policy = enrollment.policy()
    if enrollment.diagnose(policy, args):
        return
    ctx = binding(policy)
    transport = ("stdio" if ctx.bridge else
                 "oauth" if urlsplit(ctx.url).path == "/oauth/mcp" else "bearer")
    global_skill = delegation.status()
    duplicate = delegation.duplicate_plugins()
    if args.json:
        report = {"configuration": "matched", "project": ctx.project,
                  "registration": "worktree" if ctx.inherited else "checkout",
                  "requested_access": ctx.mode, "transport": transport,
                  "automatic_sessions": ctx.auto, "memory_scope": ctx.memory_scope,
                  "auto_title": bool(ctx.codex),
                  "title_mode": ctx.title_mode if ctx.codex else "off",
                  "personal_autosave": autosave.status(ctx),
                  "global_skill": global_skill, "duplicate_plugins": duplicate,
                  "cross_client_recall": recall.status(ctx),
                  "personal_updates": "automatic" if revision.automatic(ctx) else "ask",
                  "live_mcp": "not_checked",
                  "work_delivery": work.diagnostics(),
                  "secret_guard": guard.status(Path(__file__).with_name("hooks.json"))}
        if ctx.requires_mode:
            report["required_server_mode"] = ctx.memory_scope
        print(json.dumps(report, sort_keys=True))
        return
    print(f"Policy and my-zeta4g configuration match | project {ctx.project} | {ctx.mode} | "
          f"{'automatic' if ctx.auto else 'manual'} | {transport_name(ctx.url, ctx.bridge)} | "
          f"memory {ctx.memory_scope}")
    if ctx.inherited:
        print("This linked worktree follows its main checkout's registration.")
    print(f"Cross-client recall {recall.status(ctx)}")
    print(f"Personal autosave: {autosave.status(ctx)}")
    print(f"Personal record updates: {'automatic' if revision.automatic(ctx) else 'ask'}")
    print(f"Global Pantry skill: {global_skill}")
    print(f"Work delivery {work.diagnostics()}")
    print(f"Secret guard: {guard.status(Path(__file__).with_name('hooks.json'))}")
    if duplicate:
        print("Conflicting Pantry plugins. Enable only one copy. Pantry hooks are paused.")
    elif global_skill in ("absent", "legacy"):
        print("Optional one-time delegation available. Preview with setup-global.")
    elif global_skill != "linked":
        print("Review the global skill privately. Automatic migration is unavailable.")
    if ctx.requires_mode:
        print(f"Require memory_brief without project and mode={ctx.memory_scope} before any other memory call.")
    if args.server:
        if not ctx.bridge:
            raise SystemExit("Run Base checks on the server host for a remote connection.")
        try:
            executable = trusted_executable(shutil.which("z4g"), ctx.root, "z4g")
        except memory.ERRORS:
            raise SystemExit("Use a trusted z4g installation outside the checkout.")
        failed = False
        for command in (["setup", "--status"], ["server", "doctor"]):
            result = subprocess.run([executable, *command], cwd=HOME,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=30, check=False)
            failed |= result.returncode != 0
            print("z4g", *command, "failed" if result.returncode else "passed")
        if failed:
            raise SystemExit("Review failed checks privately. Do not re-enroll an existing installation.")
    print("Check /hooks trust and /mcp separately. No MCP connection was tested.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    register = commands.add_parser("setup", help="Preview a new checkout binding.")
    register.add_argument("--label", required=True)
    register.add_argument("--project", required=True)
    register.add_argument("--device", required=True)
    register.add_argument("--mode", choices=("read", "write"), default="read")
    register.add_argument("--memory-scope", choices=MANUAL_SCOPES,
                          help="Explicit version 2 memory policy for this manual checkout.")
    register.add_argument("--auto-title", action="store_true", help="Enable automatic thread titles.")
    register.add_argument("--title-cli", help="Trusted Codex executable path for automatic titles.")
    register.add_argument("--preserve", action="store_true",
                          help="Protect existing titles and later edits when automatic titles are enabled.")
    register.add_argument("--worktree-of", help="Primary checkout for a Git linked worktree.")
    register.add_argument("--apply", action="store_true", help="Add the reviewed root to the policy.")
    register.set_defaults(run=setup)
    title_cmd = commands.add_parser("titles", allow_abbrev=False,
                                    help="Preview or apply optional automatic thread titles.")
    title_mode = title_cmd.add_mutually_exclusive_group(required=True)
    title_mode.add_argument("--auto", action="store_true")
    title_mode.add_argument("--off", action="store_true")
    title_cmd.add_argument("--cli", help="Trusted Codex executable path for automatic titles.")
    title_policy = title_cmd.add_mutually_exclusive_group()
    title_policy.add_argument("--replace", action="store_true",
                              help="Allow automatic updates to replace existing titles and later edits (default).")
    title_policy.add_argument("--preserve", action="store_true",
                              help="Protect existing titles and later edits.")
    title_cmd.add_argument("--apply", action="store_true")
    title_cmd.set_defaults(run=configure_titles)
    entry = commands.add_parser("setup-global", allow_abbrev=False,
                                help="Preview optional one-time global delegation.")
    entry.add_argument("--apply", action="store_true", help="Apply the reviewed device-wide change.")
    entry.add_argument("--restore", action="store_true", help="Return to the pre-delegation skill.")
    enrollment.arguments(entry, commands)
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
    check = commands.add_parser("doctor", help="Validate settings without contacting MCP.")
    output = check.add_mutually_exclusive_group()
    output.add_argument("--server", action="store_true", help="Also run the local z4g checks.")
    output.add_argument("--json", action="store_true", help="Print local status JSON, without secrets.")
    check.add_argument("--hooks", action="store_true", help="Read the running app server's hook trust.")
    recall.arguments(commands, binding)
    registrations.arguments(commands, check, binding, legacy=True)
    check.set_defaults(run=doctor)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        args.run(args)
    except memory.ERRORS:
        raise SystemExit("Invalid checkout, private settings or command. Review local permissions and input.")


if __name__ == "__main__":
    main()
