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


def validate(fields):
    if not isinstance(fields, dict) or not fields:
        raise ValueError
    for key, value in fields.items():
        if key == "derived":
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
        item = work.get(db, turn)
        if (not item or item.get("close_only") or item["start_key"] != work.session(ctx)
                or item["root"] != str(ctx.root)):
            return ""
        report = item.setdefault("model", {})
        if any(report[k] != fields[k] for k in report.keys() & fields.keys()):
            return ""
        report.update(fields)
        work.update(db, item)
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
