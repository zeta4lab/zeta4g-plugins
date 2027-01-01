"""Verify memory metadata. Keep only digests of reviewed text, references and candidate IDs."""

import re

from checkpoint import MEM_ID, clean, file_name
import references
import revision
from state import digest

LINK = "memory_link"


def valid_refs(ctx, d, refs):
    if ctx.memory_scope == "personal" and not d["memory"].get("personal_references"):
        return False
    if not references.valid(refs):
        return False
    # A shared reference is visible to project readers. Keep absolute and
    # credential paths in the owner's personal namespace only.
    if ctx.memory_scope == "shared":
        for item in refs:
            if item.startswith(("file:", "branch:")):
                try:
                    file_name(item.partition(":")[2])
                except ValueError:
                    return False
    return True


def reference_keys(args):
    return sorted(digest(f"{kind}:{args['project']}:{value}") for kind, value in
                  (item.split(":", 1) for item in args.get("refs", [])))


def reference_read_allowed(ctx, d, args):
    """A targeted read can only check the pending write's exact set of labels."""
    pending = d.get("pending_save", {})
    ids = args.get("ids")
    if not isinstance(ids, list) or len(ids) != 1:
        return False
    mid = ids[0]
    if (not ctx.requires_mode or ctx.memory_scope != "personal"
            or d["memory"].get("personal_references") is not True
            or args.get("project") != ctx.project or not isinstance(mid, str) or not MEM_ID.fullmatch(mid)
            or not references.valid(args.get("refs")) or pending.get("references") != reference_keys(args)):
        return False
    # Ordinary candidate, lost-reply and project checks still run in memory.
    return pending.get("id", mid) == mid and ("link" not in pending or pending["link"] == digest(mid))


def references_match(proof, obj, selected):
    if selected:
        # The ordinary link page can omit the most recent references. Never
        # trust this extra field on an unsolicited or unpaired result.
        matches = obj.get("matched_refs")
        return (isinstance(matches, list) and len(matches) == len(proof["references"])
                and all(isinstance(value, str) for value in matches)
                and sorted(map(digest, matches)) == proof["references"])
    actual = {digest(target) for target in revision.targets(obj, "REFERENCES")}
    return actual.issuperset(proof["references"])


def remember_topic(mem, args, obj):
    """A save by topic replaces the current head. Only accept an unfiltered exact preview."""
    if set(args) != {"project", "topic", "shared"} or args["shared"] is not False:
        return
    mem.pop("topic_check", None)
    rows = obj["memories"]
    if len(rows) > 1:
        return
    check = {"topic": digest(args["topic"])}
    if rows:
        row = rows[0]
        if (row.get("project") != args["project"] or row.get("topic") != args["topic"]
                or row.get("status") != "active" or row.get("scope", "personal") != "personal"
                or not MEM_ID.fullmatch(row.get("id", ""))):
            return
        check["head"] = digest(row["id"])
    mem["topic_check"] = check


def save_refusal(ctx, d, args):
    if "topic" not in args and "refs" not in args:
        return None
    if not ctx.requires_mode:
        return "arguments"
    if "refs" in args and not valid_refs(ctx, d, args["refs"]):
        return "arguments"
    if "topic" not in args:
        return None
    # Shared and project records can use the same public topic. Never replace across scopes.
    try:
        topic = clean(args["topic"], 64)
    except ValueError:
        return "arguments"
    if ctx.memory_scope != "personal" or not re.fullmatch("[a-z0-9가-힣][a-z0-9가-힣._-]*", topic):
        return "arguments"
    if d.get("pending_save", {}).get("input") == revision.seal(args):
        return None
    mem = d["memory"]
    check = mem.get("topic_check", {})
    if check.get("topic") != digest(topic):
        return "topic"
    if "head" in check and not any(row["key"] == check["head"]
                                   and row["facts"].get("topic_key") == revision.seal(topic)
                                   for row in mem.get("revisable", [])):
        return "unread"
    return None


def metadata(args):
    proof = {}
    if "topic" in args:
        proof["topic"] = revision.seal(args["topic"])
    if "refs" in args:
        proof["references"] = reference_keys(args)
    if "importance" in args:
        proof["importance"] = args["importance"]
    return proof


def matches(proof, obj, *, selected=False):
    record = obj["memory"]
    if "importance" in proof and (type(record.get("importance")) is not int
                                  or record["importance"] != proof["importance"]):
        return False
    if "topic" in proof:
        if (revision.seal(record.get("topic_key")) != proof["topic"]
                or list(map(digest, revision.targets(obj, "SUPERSEDES"))) != proof.get("heads", [])):
            return False
    if "references" in proof and not references_match(proof, obj, selected):
        return False
    if "related" in proof and proof["related"] not in map(digest, revision.targets(obj, "RELATED_TO")):
        return False
    if "link" in proof:
        return (digest(record["id"]) == proof["link"] and revision.facts(obj, links=False) == proof["expected"]
                and revision.seal([record.get(k) for k in ("agent", "device", "subject")]) == proof["writer"])
    return True


def link_refusal(ctx, d, args):
    if not ctx.requires_mode:
        return "tool"
    if d.get("pending_save"):
        return "pending"
    mid = args.get("id")
    target = args.get("target")
    if (set(args) != {"project", "id", "relation", "target"} or not isinstance(mid, str)
            or not MEM_ID.fullmatch(mid) or not isinstance(target, dict)):
        return "arguments"
    if args["relation"] == "REFERENCES" and set(target) == {"artifact"}:
        if not valid_refs(ctx, d, [target["artifact"]]):
            return "arguments"
    elif args["relation"] == "RELATED_TO" and set(target) == {"memory"}:
        other = target["memory"]
        if not isinstance(other, str) or not MEM_ID.fullmatch(other) or other == mid:
            return "arguments"
        if not revision.original(d["memory"], other):
            return "link"
    else:
        return "arguments"
    if not revision.original(d["memory"], mid):
        return "link"
    return None


def link_receipt(mem, args):
    key = digest(args["id"])
    row = next(row for row in mem["revisable"] if row["key"] == key)
    target = args["target"]
    proof = (dict(related=digest(target["memory"])) if "memory" in target else
             dict(references=reference_keys(dict(project=args["project"], refs=[target["artifact"]]))))
    return dict(link=key, input=revision.seal(args), writer=row["writer"],
                expected={k: v for k, v in row["facts"].items() if k != "links"}, **proof)


def history_allowed(ctx, d, args):
    return (ctx.memory_scope == "personal" and not d.get("pending_save")
            and all(revision.original(d["memory"], mid) for mid in args["ids"]))


def valid_history(args, obj, mid):
    """Prior versions are untrusted previews. They never authorize a get, update or link."""
    rows = obj.get("history")
    if not isinstance(rows, list) or len(rows) > args["history"]:
        return False
    seen = {mid}
    current = obj["memory"]
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get("id"), str)
                or not MEM_ID.fullmatch(row["id"]) or row["id"] in seen
                or row.get("project") != args["project"] or row.get("status") != "superseded"
                or row.get("scope", "personal") != "personal"
                or "subject" in row and row["subject"] != current.get("subject")):
            return False
        seen.add(row["id"])
    return True


def valid_stats(ctx, obj, types):
    def count(value):
        return type(value) is int and value >= 0

    totals = obj.get("active_by_type")
    return (obj.get("project") == ctx.project and isinstance(totals, dict)
            and all(count(obj.get(key)) for key in ("sessions", "memories", "active"))
            and all(key in types and count(value) for key, value in totals.items())
            and sum(totals.values()) == obj["active"] <= obj["memories"])
