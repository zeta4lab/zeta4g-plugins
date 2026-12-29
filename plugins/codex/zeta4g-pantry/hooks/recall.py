"""Opt-in local handoff. Never open a peer's conversation or session store."""

import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

from checkpoint import clean
import registrations
from state import AGENT, POLICY, atomic, digest, lock, private_dir, read_json, repository, trusted_file

FOLDER = POLICY.parent / "recall"
KEEP = 7 * 86400
LIMIT = 16
ERRORS = OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError


def path_for(root):
    return FOLDER / (digest(str(root)) + ".json")


def identity(ctx):
    if (not ctx.requires_mode or ctx.memory_scope != "personal" or getattr(ctx, "outside", None)
            or getattr(ctx, "repository_binding", None)):
        raise ValueError
    if hasattr(ctx, "connection"):
        link = ctx.connection
        url, transport, subject = link["url"], link["transport"], link.get("subject_hash")
    else:
        url = ctx.url
        transport = "stdio" if ctx.bridge else "oauth" if urlsplit(url).path == "/oauth/mcp" else "bearer"
        subject = getattr(ctx, "subject_hash", None)
    if transport == "stdio" and not subject:
        raise ValueError
    return digest(json.dumps([str(ctx.root), ctx.project, transport, url, subject]))


def grant(ctx, name):
    # Check the current private registration again. A change invalidates old previews.
    policy = registrations.load(POLICY.with_name(registrations.CLIENTS[name]))
    entry = registrations.entry_at(policy, ctx.root, ctx.primary)
    if (policy["version"] != 2 or not entry or entry.get("memory_scope") != "personal"
            or entry["project"] != ctx.project):
        raise ValueError
    return digest(json.dumps(entry, sort_keys=True))


def load(path):
    if path.parent.resolve() != path.parent or path.parent.stat().st_mode & 0o077:
        raise PermissionError
    doc = read_json(path)
    if (doc.get("version") != 1 or not isinstance(doc.get("items"), dict)
            or not re.fullmatch("[0-9a-f]{64}", doc.get("binding", ""))):
        raise ValueError
    return doc


def status(ctx):
    path = path_for(ctx.root)
    if not os.path.lexists(path):
        return "off"
    try:
        return "enabled" if load(path)["binding"] == identity(ctx) else "off"
    except ERRORS:
        return "unavailable"


def configure(args):
    root, _ = repository(Path.cwd())
    if not root:
        raise SystemExit("Start in the checkout whose local handoff preference you want to change.")
    if args.apply and args.guard:
        args.guard()
    path = path_for(root)
    binding = None
    if args.enable:
        ctx = args.bind(registrations.load(POLICY))
        try:
            binding = identity(ctx)
            grant(ctx, AGENT)
        except ERRORS:
            raise SystemExit("Use a registered version 2 personal checkout for cross-client recall.")
    print(("Enable" if binding else "Disable and clear") +
          " local cross-client recall for this checkout. Only unfinished goals and next steps are shown.")
    if not args.apply:
        print("Preview only. Repeat with --apply to save this choice.")
        return
    with lock(private_dir(POLICY.parent)):
        if binding and identity(args.bind(registrations.load(POLICY))) != binding:
            raise SystemExit("Registration changed. Review the choice again.")
        if os.path.lexists(path):
            if not binding:
                trusted_file(path).unlink()
                print("Disabled. Removed local handoff previews.")
                return
            if load(path)["binding"] == binding:
                print("Already enabled.")
                return
        if binding:
            private_dir(FOLDER)
            atomic(path, dict(version=1, binding=binding, items={}))
    print("Enabled." if binding else "Disabled.")


def arguments(commands, bind, guard=None):
    cmd = commands.add_parser("recall", allow_abbrev=False, help="Opt into local cross-client handoff.")
    choice = cmd.add_mutually_exclusive_group(required=True)
    choice.add_argument("--enable", action="store_true")
    choice.add_argument("--disable", action="store_true")
    cmd.add_argument("--apply", action="store_true")
    cmd.set_defaults(run=configure, bind=bind, guard=guard)


def current(ctx, path):
    doc = load(path)
    if doc["binding"] != identity(ctx):
        raise ValueError
    # Use only this installation's offline connection checks.
    if hasattr(ctx, "connection"):
        import connection
        if not connection.matches(ctx):
            raise ValueError
    else:
        import memory
        memory.connection(ctx)
    return doc


def fields(note):
    return {k: clean(note[k], 240) for k in ("goal", "next") if note.get(k)}


def recent(row, now):
    return (isinstance(row, dict) and type(row.get("at")) is int
            and now - KEEP <= row["at"] <= now)


def publish(ctx, d):
    """Run after the private checkpoint commits. An optional preview must never block it."""
    path = path_for(ctx.root)
    if not os.path.lexists(path):
        return
    try:
        with lock(POLICY.parent):
            doc = current(ctx, path)
            now = int(time.time())
            items = {k: v for k, v in doc["items"].items() if recent(v, now)}
            key = digest(AGENT + ctx.scope + ctx.sid)
            if d.get("outcome") not in ("pending", "blocked", "interrupted"):
                items.pop(key, None)
            elif d.get("checks", {}).get("begun"):
                # New prompts retain the previous note until a fresh begin or pivot.
                # Never republish a finished goal during that interval.
                old = items.pop(key, None)
                try:
                    note = fields(d.get("note", {}))
                except ERRORS:
                    note = {}
                if note.get("goal"):
                    row = dict(client=AGENT, grant=grant(ctx, AGENT), **note)
                    # Unrelated hook traffic must not keep an old summary alive.
                    if old and row == {k: v for k, v in old.items() if k != "at"}:
                        items[key] = old
                    else:
                        items[key] = dict(row, at=now)
            if items != doc["items"]:
                keys = sorted(items, key=lambda k: items[k]["at"], reverse=True)[:LIMIT]
                atomic(path, dict(doc, items={k: items[k] for k in keys}))
    except ERRORS:
        return


def include(ctx, summary):
    path = path_for(ctx.root)
    if not os.path.lexists(path):
        return
    try:
        now = int(time.time())
        doc = current(ctx, path)
        grant(ctx, AGENT)
        rows = [row for row in doc["items"].values() if recent(row, now)]
        selected = []
        for row in sorted(rows, key=lambda r: r["at"], reverse=True):
            try:
                client = row["client"]
                if client == AGENT or grant(ctx, client) != row["grant"]:
                    continue
                note = fields(row)
                if note.get("goal") and note not in selected:
                    selected.append(note)
                if len(selected) == 2:
                    break
            except ERRORS:
                continue
        if selected:
            summary["other_client_unfinished"] = selected
    except ERRORS:
        return
