"""Personal account contract. Native MCP alone handles OAuth and sends requests."""
import json
import re
import unicodedata

from checkpoint import MEM_ID, SESSION
from state import AGENT, NAME, digest


HEX = re.compile("[0-9a-f]{64}")
# Wire values in original-writer receipts from the account service.
WRITERS = ("codex", "claude")


def fingerprint(obj):
    return digest(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def normalized(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).lower()))


def policy(obj, project):
    """Strictly distinguish an absent extension from a partial or revoked grant."""
    row, = [a for a in obj["project_access"] if isinstance(a, dict) and a.get("project") == project]
    if "personal_autosave" not in obj and "autosave" not in row:
        return "legacy"
    value = obj.get("personal_autosave")
    if (not isinstance(value, dict) or set(value) != {"version", "state", "agent", "revision"}
            or type(value["version"]) is not int or value["version"] != 1
            or value["agent"] != AGENT or type(row.get("autosave")) is not bool):
        return "blocked"
    if value["state"] == "unset" and value["revision"] is None and not row["autosave"]:
        return "legacy"
    if (value["state"] == "enabled" and row["autosave"] and isinstance(value["revision"], str)
            and HEX.fullmatch(value["revision"])):
        return value["revision"]
    return "blocked"


def fields(mem, revision):
    session = ({"session_id": mem["id"]} if mem.get("id")
               else {"start_request_id": mem["request"]})
    return dict(session, autosave_revision=revision)


def valid_input(d, args):
    mem = d["memory"]
    revision = mem.get("account_autosave")
    if "autosave_revision" in args or "start_request_id" in args:
        if (not revision or not HEX.fullmatch(revision) or args.get("scope") != "personal"
                or d.get("automatic_save", {}).get("revision") != revision):
            return False
        expected = fields(mem, revision)
        return {k: args[k] for k in ("session_id", "start_request_id", "autosave_revision")
                if k in args} == expected
    return bool(mem.get("id") and args.get("session_id") == mem["id"])


def accept(pending, args, obj):
    """Store only proof of the original writer. Never adopt another client's session."""
    duplicate = obj.get("duplicate")
    if (type(duplicate) is not bool or not SESSION.fullmatch(obj["session_id"])
            or obj["agent"] not in WRITERS or not NAME.fullmatch(obj["device"])
            or not HEX.fullmatch(obj["record_hash"])):
        raise ValueError
    fields = [obj["agent"], obj["device"], obj["session_id"]]
    if not duplicate and (
            fields[:2] != [AGENT, args["device"]]
            or args.get("session_id", fields[2]) != fields[2]
            or fingerprint(fields + [args[k] for k in ("type", "title", "content")]) != obj["record_hash"]):
        raise ValueError
    proof = dict(duplicate=duplicate, writer=fingerprint(fields), record=obj["record_hash"],
                 body=digest(normalized(args["content"])))
    if "account" in pending and pending["account"] != proof:
        raise ValueError
    pending.update(account=proof, session_id=fields[2])


def matches(pending, obj, mid):
    """Compare the returned ID, exact record and outgoing session link with the receipt."""
    proof = pending["account"]
    record = obj["memory"]
    author = [record["agent"], record["device"], pending["session_id"]]
    links = [link.get("target") for link in obj.get("links", [])
             if link.get("relation") == "IN_SESSION" and link.get("direction") == "out"]
    return (MEM_ID.fullmatch(mid) and mid == record.get("id") == pending.get("id")
            and links == [pending["session_id"]] and fingerprint(author) == proof["writer"]
            and fingerprint(author + [record[k] for k in ("type", "title", "content")]) == proof["record"]
            and digest(normalized(record["content"])) == proof["body"])


def attempt(args):
    if "autosave_revision" not in args:
        return {}
    return {"account_attempt": {"body": digest(normalized(args["content"])),
                                "record": fingerprint([args[k] for k in ("type", "title", "content")])}}


def recovery_request(d):
    """Expose a single read-only reconciliation key only after an uncertain dispatch."""
    pending = d.get("pending_save", {})
    intent = d.get("automatic_save", {})
    request = intent.get("request", "")
    if (pending.get("account_attempt") and not pending.get("id") and intent.get("sent")
            and re.fullmatch(r"pa-[0-9a-f]{32}", request) and digest(request) == pending.get("key")):
        return request


def recover(ctx, pending, obj):
    """Validate a returned original receipt before updating any pending state."""
    proof, m = obj.get("autosave_receipt"), obj["memory"]
    attempted = pending["account_attempt"]
    if (not isinstance(proof, dict) or proof.get("id") != m.get("id")
            or digest(normalized(m["content"])) != attempted["body"]):
        return False
    if proof.get("duplicate") is not True and (
            fingerprint([m[k] for k in ("type", "title", "content")]) != attempted["record"]
            or (pending.get("session_id") and proof.get("session_id") != pending["session_id"])):
        return False
    candidate = dict(pending, id=m["id"])
    accept(candidate, dict(m, device=ctx.device), proof)
    if not matches(candidate, obj, m["id"]):
        return False
    pending.update(candidate)
    return True
