"""Check revisions of the owner's personal records. Keep this module identical in every package.

The server stores a revision under a new ID, marks the old record as replaced
and keeps its scope, type and session links. State holds digests, never prose or the IDs of recalled records.
"""
import json
import os

from checkpoint import MEM_ID
from state import AGENT, POLICY, atomic, digest, lock, private_dir, read_json

TOOL = "memory_revise"
CHANGES = ("title", "content", "importance")
FIELDS = {"project", "agent", "device", "id", "request_id", "action", *CHANGES}
LIMIT = 20
APPROVALS = POLICY.parent / "updates.json"


def seal(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True))


def targets(obj, relation):
    return sorted({link["target"] for link in obj.get("links", [])
                   if link.get("relation") == relation and link.get("direction") == "out"
                   and isinstance(link.get("target"), str)})


def facts(obj, *, links=True):
    """Fields that a revision keeps unless the caller changes them."""
    record = obj["memory"]
    result = dict({key: seal(record.get(key)) for key in ("type", "basis", *CHANGES)},
                  sessions=seal(targets(obj, "IN_SESSION")))
    if "topic_key" in record:
        result["topic_key"] = seal(record["topic_key"])
    if links:
        result["links"] = seal([targets(obj, key) for key in ("REFERENCES", "RELATED_TO")])
    return result


def remember(mem, obj):
    """Keep verified facts for linking and, in personal mode, revising a record."""
    rows = mem.get("revisable", [])
    key = digest(obj["memory"]["id"])
    writer = seal([obj["memory"].get(k) for k in ("agent", "device", "subject")])
    row = dict(key=key, facts=facts(obj), writer=writer)
    mem["revisable"] = [r for r in rows if r["key"] != key][1 - LIMIT:] + [row]


def original(mem, mid):
    return next((row["facts"] for row in mem.get("revisable", []) if row["key"] == digest(mid)), None)


def refusal(d, args):
    """Return a fixed reason key, or None. The caller checks access, identity and prose."""
    if (args.get("action") != "edit" or set(args) - FIELDS or not set(args) & set(CHANGES)
            or any(key in args and not args[key] for key in ("title", "content"))
            or "importance" in args and (type(args["importance"]) is not int or not 1 <= args["importance"] <= 5)
            or not MEM_ID.fullmatch(args.get("id", ""))):
        return "arguments"
    mem, current = d["memory"], seal(args)
    pending = d.get("pending_save")
    if pending:
        # Only the identical request can resolve a lost reply. The old record may already be replaced.
        return None if pending["input"] == current else "pending"
    prior = mem.get("last_save", {})
    if prior.get("key") == digest(args["request_id"]) and prior.get("input") != current:
        return "request"
    return None if original(mem, args["id"]) else "unread"


def receipt(d, args):
    expected = dict(original(d["memory"], args["id"]), **{key: seal(args[key]) for key in CHANGES if key in args})
    # An edit to verified text removes that verification. Changing only the
    # importance keeps it. A record predating basis receives the server default.
    if (expected["basis"] == seal(None)
            or expected["basis"] == seal("verified") and ("title" in args or "content" in args)):
        expected["basis"] = seal("inferred")
    return dict(key=digest(args["request_id"]), input=seal(args), revises=digest(args["id"]), expected=expected)


def matches(pending, obj, mid, agent, device):
    """Compare the new record, its writer and its link to the replaced ID with the receipt."""
    record = obj["memory"]
    expected = pending["expected"]
    current = facts(obj)
    return bool(MEM_ID.fullmatch(mid) and digest(mid) != pending["revises"]
                and record.get("id") == mid == pending.get("id", mid)
                and record.get("agent") == agent and record.get("device") == device
                and pending["revises"] in map(digest, targets(obj, "SUPERSEDES"))
                and current == expected)


def approvals():
    if not os.path.lexists(APPROVALS):
        return {}
    data = read_json(APPROVALS)
    if set(data) != {"version", "checkouts"} or data["version"] != 1 or not isinstance(data["checkouts"], dict):
        raise ValueError
    return data["checkouts"]


def supported(ctx):
    return (ctx.requires_mode and ctx.mode == "write" and ctx.memory_scope == "personal"
            and not getattr(ctx, "repository_binding", None))


def choice(ctx):
    """An approval ends when the project, the server or a bridge's owner changes."""
    link = getattr(ctx, "connection", None) or vars(ctx)
    return dict(project=ctx.project, server=seal([link["url"], link.get("subject_hash")]))


def automatic(ctx):
    """The owner's choice for this checkout. Any doubt, or work from outside it, means ask.

    A worktree that follows its main checkout's registration also follows this choice.
    """
    try:
        if not supported(ctx) or hasattr(ctx, "outside"):
            return False
        rows, key = approvals(), str(ctx.root)
        if ctx.inherited and key not in rows:
            key = str(ctx.primary)
        return rows.get(key) == choice(ctx)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def approved(ctx, d, op, args):
    """Require a matching allowed edit or a single read of that edit's receipt."""
    if not isinstance(args, dict):
        return False
    pending = d.get("pending_save", {})
    edit = op == TOOL and args.get("action") == "edit"
    readback = (op == "memory_get" and pending.get("contract") == 2
                and pending.get("revises") and pending.get("id")
                and set(args) == {"project", "ids"} and args["ids"] == [pending["id"]])
    return bool((edit or readback) and automatic(ctx))


def configure(ctx, args):
    if not supported(ctx):
        raise SystemExit("Use a checkout registered on this device with personal write access.")
    with lock(private_dir(APPROVALS.parent)):
        rows = approvals()
        rows.pop(str(ctx.root), None)
        if args.auto:
            rows[str(ctx.root)] = choice(ctx)
        elif ctx.inherited:
            rows[str(ctx.root)] = None  # Ask here even if the main checkout does not.
        atomic(APPROVALS, dict(version=1, checkouts=rows))
    print(f"Personal record updates in {ctx.project}: {'automatic' if args.auto else 'ask every time'}, "
          "for every Pantry client that uses this server in this checkout.")


def arguments(commands, run):
    parser = commands.add_parser("updates", allow_abbrev=False,
                                 help="Choose whether personal record updates ask each time.")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--auto", action="store_true", help="Approve verified updates without asking.")
    action.add_argument("--ask", action="store_true", help="Ask before each update.")
    parser.set_defaults(run=run)
