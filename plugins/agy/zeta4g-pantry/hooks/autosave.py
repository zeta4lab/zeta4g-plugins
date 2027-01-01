"""Personal checkout preferences for Antigravity CLI."""
import os
from pathlib import Path
import re
from types import SimpleNamespace
import uuid

from checkout import fingerprint
import memory
from state import POLICY, atomic, digest, lock, private_dir, read_json, repository

STORE = POLICY.parent / "autosave"
HEX = re.compile("[0-9a-f]{64}")


def consent_file(ctx):
    return STORE / ("agy-consent-" + digest(str(ctx.root)) + ".json")


def check_store(ctx):
    if STORE.is_relative_to(ctx.root) or STORE.resolve() != STORE or POLICY.parent.resolve() != POLICY.parent:
        raise PermissionError
    for path in (POLICY.parent, STORE):
        if os.path.lexists(path):
            private_dir(path)


def preference(ctx):
    check_store(ctx)
    path = consent_file(ctx)
    if not os.path.lexists(path):
        return None
    obj = read_json(path)
    if obj.get("version") != 1 or type(obj.get("disabled")) is not bool:
        raise ValueError
    if obj["disabled"]:
        if set(obj) != {"version", "disabled"}:
            raise ValueError
        return obj
    if set(obj) != {"version", "disabled", "binding", "approval"}:
        raise ValueError
    if not HEX.fullmatch(obj["binding"]) or not HEX.fullmatch(obj["approval"]):
        raise ValueError
    return obj


def main_checkout(ctx):
    return SimpleNamespace(**dict(vars(ctx), root=ctx.primary, primary=None, inherited=False))


def choice(ctx):
    row = preference(ctx)
    if row is None and getattr(ctx, "inherited", False):
        ctx = main_checkout(ctx)
        row = preference(ctx)
    return ctx, row


def binding_pin(ctx):
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        raise ValueError
    return fingerprint([POLICY.name, str(ctx.root), ctx.project, ctx.device, ctx.connection])


def enabled(ctx):
    if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
        return False
    selected, row = choice(ctx)
    if getattr(ctx, "account_entry", None) and ctx.account_entry.get("worktree_of"):
        primary = preference(SimpleNamespace(root=Path(ctx.account_entry["worktree_of"])))
        if primary and primary["disabled"]:
            return False
    return not row or not row["disabled"] and row["binding"] == binding_pin(selected)


def status(ctx):
    try:
        return "enabled" if enabled(ctx) else "off"
    except memory.ERRORS:
        return "review"


def configure(ctx, args):
    if args.disable or args.inherit:
        root, _ = repository(Path.cwd())
        if not root:
            raise SystemExit("Start in the checkout whose work record preference you want to change.")
        target_ctx = SimpleNamespace(root=root)
        check_store(target_ctx)
        previous = preference(target_ctx)
        updated = None if args.inherit else dict(version=1, disabled=True)
        print("Inherit personal autosave | this checkout" if args.inherit else "Disable personal autosave | this checkout")
    else:
        if not ctx.requires_mode or ctx.memory_scope != "personal" or ctx.mode != "write":
            raise SystemExit("Personal autosave requires a registered personal write checkout.")
        target_ctx = ctx
        check_store(target_ctx)
        previous = preference(target_ctx)
        pin = binding_pin(target_ctx)
        if previous and not previous["disabled"] and previous["binding"] == pin:
            updated = previous
        else:
            updated = dict(version=1, disabled=False, binding=pin, approval=digest(uuid.uuid4().hex))
        print(f"Enable personal autosave | project {ctx.project} | this checkout")
    if updated != previous:
        if not args.apply:
            print("Preview only. Repeat with --apply after reviewing this checkout.")
            return
        with lock(private_dir(STORE)):
            if preference(target_ctx) != previous:
                raise SystemExit("Autosave preference changed. Preview again.")
            if args.inherit:
                consent_file(target_ctx).unlink()
            else:
                atomic(consent_file(target_ctx), updated)
    if args.disable and args.apply:
        import work
        try:
            work.disable(target_ctx.root, (POLICY.name,))
        except Exception:
            raise SystemExit("Preference saved. Local queue unavailable. Retry disable to clear pending turns.")
    print("No changes." if updated == previous else "Personal autosave preference saved.")
