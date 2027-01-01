"""Checkout preferences. A local override cannot enable an excluded project."""
import os
from pathlib import Path
import re
from types import SimpleNamespace
from urllib.parse import urlsplit
import uuid

from checkout import fingerprint
import delegation
import memory
from state import HOME, POLICY, atomic, digest, lock, private_dir, read_json, repository

STORE = POLICY.parent / "autosave"
PROFILES = ("policy.json", "claude-policy.json")
HEX = re.compile("[0-9a-f]{64}")


def consent_file(ctx):
    return STORE / ("consent-" + digest(str(ctx.root)) + ".json")


def check_store(ctx):
    if STORE.is_relative_to(ctx.root) or STORE.resolve() != STORE or POLICY.parent.resolve() != POLICY.parent:
        raise PermissionError
    for path in (POLICY.parent, STORE):
        if os.path.lexists(path):
            private_dir(path)


def grants(ctx):
    check_store(ctx)
    path = consent_file(ctx)
    if not os.path.lexists(path):
        return {}
    obj = read_json(path)
    if obj.get("version") != 1 or not isinstance(obj.get("profiles"), dict):
        raise ValueError
    for name, pair in obj["profiles"].items():
        if name in PROFILES and pair is None:  # Explicit checkout opt-out, including inherited approval.
            continue
        if (name not in PROFILES or not isinstance(pair, dict) or set(pair) != {"binding", "approval"}
                or not HEX.fullmatch(pair["binding"]) or not HEX.fullmatch(pair["approval"])):
            raise ValueError
    return obj["profiles"]


def profile(ctx, name):
    from checkout import device_policy, registration
    policy = device_policy() if name == POLICY.name else read_json(POLICY.with_name(name))
    if getattr(ctx, "account_entry", None):
        if name != POLICY.name or str(ctx.root) in policy["repositories"]:
            raise PermissionError
        entry = ctx.account_entry
    else:
        entry = registration(policy, ctx.root, ctx.primary)
        if entry is None:
            raise PermissionError
    if (policy.get("version") != 2 or "memory_scope" in policy or entry.get("mode") != "write"
            or entry.get("memory_scope") != "personal" or entry.get("automatic_sessions", False) is not False
            or entry.get("project") != ctx.project or not entry.get("device")):
        raise ValueError
    endpoint = entry.get("url") if name == "policy.json" else entry["connection"]["url"]
    if not isinstance(endpoint, str) or not endpoint:
        raise ValueError
    binding = [name, str(ctx.root), entry]
    if entry.get("bridge"):
        if name != POLICY.name:
            raise ValueError
        binding.append(ctx.subject_hash)
    return entry, endpoint, fingerprint(binding)


def configure(ctx, args):
    """Review the named profiles together without altering either host's policy."""
    delegation.check_installation()
    if args.account:
        if args.apply or args.both:
            raise SystemExit("--account only shows the trusted sign-in link. Use it without --apply or --both.")
        if not oauth_endpoint(ctx):
            raise SystemExit("Use a registered personal OAuth write checkout.")
        print("Open this link in your browser and check the expected account and issuer before saving.")
        print(urlsplit(connection_url(ctx))._replace(path="/oauth/personal-autosave").geturl())
        return
    if not args.enable:
        # Revocation must also work after policy removal or OAuth drift.
        root, _ = repository(Path.cwd())
        if not root:
            raise SystemExit("Start in the checkout whose approval you want to revoke.")
        ctx = SimpleNamespace(root=root)
    elif delegation.status() not in ("linked", "absent"):
        raise SystemExit("Review the existing global skill before enabling personal autosave.")
    names = PROFILES if args.both else (POLICY.name,)
    if args.both and POLICY.parent != HOME / ".config/zeta4g-pantry":
        raise SystemExit("Use both default profiles in the same user home.")

    def proposal():
        current = grants(ctx)
        pins = {}
        if args.enable:
            rows = [profile(ctx, name) for name in names]
            if args.both:
                url = urlsplit(rows[0][1])
                if (url.scheme != "https" or url.path != "/oauth/mcp" or rows[0][1] != rows[1][1]
                        or rows[0][0].get("bridge") or rows[1][0]["connection"].get("transport") != "oauth"
                        or rows[0][0]["device"] == rows[1][0]["device"]):
                    raise SystemExit("Both profiles require the same user OAuth endpoint and distinct devices.")
            pins = {name: row[2] for name, row in zip(names, rows)}
        return current, pins

    try:
        previous, bindings = proposal()
    except memory.ERRORS:
        raise SystemExit("Check the selected version 2 personal write registrations and private permissions.")
    action = "Enable locally" if args.enable else "Disable" if args.disable else "Inherit account"
    target = f"project {ctx.project} | " if args.enable else ""
    print(f"{action} personal autosave | {target}this checkout | {', '.join(names)}")
    if args.enable:
        print("Allow local work records for this checkout when the account and project permit them.")
    updated = previous.copy()
    for name in names:
        if args.disable:
            updated[name] = None
        elif args.inherit:
            updated.pop(name, None)
        elif (previous.get(name) or {}).get("binding") != bindings[name]:
            updated[name] = dict(binding=bindings[name], approval=digest(uuid.uuid4().hex))
    if updated != previous:
        if not args.apply:
            print("Preview only. Repeat with --apply after explicit checkout and profile approval.")
            return
        with lock(private_dir(STORE)):
            if proposal() != (previous, bindings):
                raise SystemExit("Preference or registration changed. Preview again.")
            atomic(consent_file(ctx), dict(version=1, profiles=updated))
    if args.disable and args.apply:
        import work
        try:
            work.disable(ctx.root, names)
        except Exception:
            raise SystemExit("Preference saved. Local queue unavailable. Retry disable to clear pending turns.")
    print("No changes." if updated == previous else "Personal autosave preference saved.")


def main_checkout(ctx):
    """The registered main checkout as its own context. Its approvals keep their original binding."""
    return SimpleNamespace(**dict(vars(ctx), root=ctx.primary, primary=None, inherited=False))


def choice(ctx):
    """This checkout's local choice, or the main checkout's for a worktree that follows it."""
    profiles = grants(ctx)
    if getattr(ctx, "inherited", False) and POLICY.name not in profiles:
        ctx = main_checkout(ctx)
        profiles = grants(ctx)
    return ctx, profiles


def enabled(ctx):
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        return False
    selected, profiles = choice(ctx)
    if profiles.get(POLICY.name, True) is None:
        return False
    if getattr(ctx, "account_entry", None):
        primary = ctx.account_entry.get("worktree_of")
        if primary and grants(SimpleNamespace(root=Path(primary))).get(POLICY.name, True) is None:
            return False
    row = profiles.get(POLICY.name)
    if row and row["binding"] != profile(selected, POLICY.name)[2]:
        raise ValueError
    return True


def connection_url(ctx):
    return ctx.url if POLICY.name == "policy.json" else ctx.connection["url"]


def oauth_endpoint(ctx):
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        return None
    endpoint = connection_url(ctx)
    url = urlsplit(endpoint)
    if (url.scheme != "https" or url.path != "/oauth/mcp"
            or (POLICY.name == PROFILES[0] and ctx.bridge)
            or (POLICY.name == PROFILES[1] and ctx.connection.get("transport") != "oauth")):
        return None
    return endpoint


def status(ctx):
    try:
        return "enabled" if enabled(ctx) else "off"
    except memory.ERRORS:
        return "review"
