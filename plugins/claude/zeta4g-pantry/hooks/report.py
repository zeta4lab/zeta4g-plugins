"""Fill empty fields of one local turn. Read a JSON object on stdin, never print its contents."""
import json
import os
from pathlib import Path
import re
import shlex
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkpoint import MEM_ID
from checkout import fingerprint
from state import AGENT, ROOT_ENV, SESSION_ENV, repository

STRINGS = {"request": 65536, "acceptance": 16384, "title": 512, "report": 65536, "checks": 16384,
           "outcome": 16384, "next_steps": 16384, "open_questions": 16384}
CHOICES = {"result": ("done", "failed", "blocked"), "verification": ("passed", "failed", "not_run"),
           "previous_quality": ("accepted", "corrected")}
SESSION = ("outcome", "next_steps", "open_questions")
CLOSE_FIELDS = {*SESSION, "handoff"}


def validate(fields):
    if not isinstance(fields, dict) or not fields:
        raise ValueError
    for key, value in fields.items():
        if key == "handoff":
            if (value is not True or not fields.get("outcome")
                    or not (fields.get("next_steps") or fields.get("open_questions"))):
                raise ValueError
        elif key == "derived":
            if (not isinstance(value, list) or not 1 <= len(value) <= 32 or len(set(value)) != len(value)
                    or any(not MEM_ID.fullmatch(mid) for mid in value)):
                raise ValueError
        elif key in CHOICES:
            if value not in CHOICES[key]:
                raise ValueError
        elif (key not in STRINGS or not isinstance(value, str) or not value.strip() or "\0" in value
              or len(value) > STRINGS[key]):
            raise ValueError


def stamp(sid, root, turn, fields):
    if not sid or not root or not re.fullmatch("zt-[0-9a-f]{32}", turn):
        raise ValueError
    validate(fields)
    return "Z4REPORT1 " + fingerprint([AGENT, sid, str(root), turn, fields])


def supplement(item, fields):
    """Only a session close can carry handoff fields. Wait for it without calling the CLI."""
    item.pop("continuation", None)
    item["model"] = fields
    if fields.keys() - CLOSE_FIELDS:
        item.pop("close_only", None)
    else:
        item["close_only"] = True


def receive(ctx, d, command, output):
    """Only the paired hook writes outside the model's workspace sandbox."""
    import work
    header, _, body = command.strip().partition("\n")
    suffix = " <<'JSON'"
    if not header.endswith(suffix) or not body.endswith("\nJSON"):
        return ""
    argv = shlex.split(header[:-len(suffix)])
    if (len(argv) != 5 or argv[:4] != ["python3", "-I", "-B", str(Path(__file__).resolve())]
            or not d.get("work") or not work.allowed(ctx)):
        return ""
    turn, fields = argv[-1], json.loads(body[:-5])
    if stamp(ctx.sid, ctx.root, turn, fields) not in str(output):
        return ""
    with work.queue() as db:
        key = work.target(ctx)
        if not work.permitted(db, key):
            return ""
        item = work.get(db, turn)
        resumed = item is None
        if resumed:
            item = work.receipt(db, turn)
        if (not item or item["start_key"] != work.session(ctx) or item["root"] != str(ctx.root)
                or not set(fields.get("derived", [])) <= set(d.get("verified_knowledge", {}).get(turn, []))):
            return ""
        handoff = fields.get("handoff")
        if handoff:
            grant = d.get("memory", {})
            latest = work.head(db, item["start_key"])
            if (d["work"].get("pickup") or not ctx.repository_binding
                    or ctx.repository_binding != item.get("repository_binding")
                    or item.get("repository") != d.get("repository") or item["connection"] != work.connection(ctx)
                    or item.get("subject_hash") != work.subject(ctx)
                    or grant.get("server_mode") != "personal" or not grant.get("access")
                    or not grant.get("project_write") or not grant.get("work_policy")
                    or d.get("turn") != item["native"] or d["work"].get("turn") != turn
                    or not latest or latest["turn"] != turn):
                return ""
        filled = item.get("filled", {})
        if any(filled[k] != fingerprint(fields[k]) for k in filled.keys() & fields.keys()):
            return ""
        known = {**item.get("model", {}), **item.get("later", {})}
        if any(known[k] != fields[k] for k in known.keys() & fields.keys()):
            return ""
        fields = {k: v for k, v in fields.items() if k not in filled and k not in known}
        if fields:
            # Never modify a packet after a possible dispatch, even on a lost reply.
            frozen = not resumed and db.execute("SELECT batch FROM pending WHERE turn=?", (turn,)).fetchone()[0]
            if item.get("closed") or frozen and item.get("session_end"):
                if fields.keys() & CLOSE_FIELDS:
                    return ""
            # A receipt alone cannot establish the previous transcript branch.
            if frozen or item.get("report_only"):
                fields.pop("previous_quality", None)
                if not fields:
                    return ""
            if not frozen and item.get("report_only"):
                supplement(item, {**known, **fields})
            else:
                item.setdefault("later" if frozen else "model", {}).update(fields)
            if fields.get("handoff") and d.get("checks", {}).get("pivot") and not item.get("end"):
                item["continuation"] = dict(id="pc-" + fingerprint([key, turn])[:20],
                                            scope=work.handoff_scope(ctx, d))
            if resumed:
                if not work.resume(db, item, key):
                    return ""
            else:
                work.update(db, item)
            if handoff:
                work.finish_session(db, turn, key)
    if fields.get("handoff") and "continuation" in item:
        d["handoff_advised"] = True
        return ("Local report recorded. Do not begin the new task here. Tell the user to open a new conversation "
                "in this checkout and send 이어서 or Pantry continue. Give the one-time ID "
                + item["continuation"]["id"] + " for exact selection. Delivery is pending. Never close the chat "
                "or claim a switch.")
    if fields.get("handoff") and not d.get("handoff_advised"):
        d["handoff_advised"] = True
        return ("Local report recorded. Suggest a new conversation once for the next topic. "
                "Let the user choose. Never close the conversation or claim remote delivery.")
    return "Local report recorded."


def main():
    try:
        turn, = sys.argv[1:]
        sid = os.environ[SESSION_ENV]
        if os.environ.get(ROOT_ENV, sid) != sid or os.environ.get("ZETA4G_PANTRY_CHILD") == "1":
            raise ValueError
        raw = sys.stdin.buffer.read(1048577)
        if len(raw) > 1048576:
            raise ValueError
        root, _ = repository(Path.cwd())
        print(stamp(sid, root, turn, json.loads(raw)))
    except Exception:
        print("Local report unavailable or rejected. Continue the task.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
