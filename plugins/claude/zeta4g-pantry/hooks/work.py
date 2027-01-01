"""Private device queue. Hooks record boundaries only and never wait for delivery."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import time

import autosave
from checkout import fingerprint
import exclusions
import references
from state import AGENT, HOME, POLICY, digest, git, private_dir, trusted_file

STORE = HOME / ".local/state/zeta4g-pantry"
DATABASE = STORE / "work.sqlite3"
REPORT = shlex.quote(str(Path(__file__).with_name("report.py")))
LIMIT = 65536
MAX_PENDING = 1024
MAX_AGE = 7 * 86400
HEX = re.compile("[0-9a-f]{64}")


@contextmanager
def queue(create=False):
    """One short transaction per event. No transcript, Git or model work under this lock."""
    import sqlite3
    if not create and not DATABASE.exists():
        raise FileNotFoundError
    private_dir(STORE)
    if create:
        try:
            os.close(os.open(DATABASE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except FileExistsError:
            pass
    trusted_file(DATABASE)
    db = sqlite3.connect(DATABASE, timeout=0)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if create:
                db.execute("CREATE TABLE IF NOT EXISTS policy (target TEXT PRIMARY KEY, profile TEXT, "
                           "checkout TEXT, inherited_from TEXT, verified_session TEXT)")
                db.execute("CREATE TABLE IF NOT EXISTS pending (turn TEXT PRIMARY KEY, target TEXT, "
                           "start_key TEXT, created INTEGER, body TEXT, attempts INTEGER DEFAULT 0, "
                           "due INTEGER DEFAULT 0, position INTEGER DEFAULT 0, batch TEXT)")
                db.execute("CREATE INDEX IF NOT EXISTS by_target ON pending(target)")
                db.execute("CREATE TABLE IF NOT EXISTS heads (start_key TEXT PRIMARY KEY, target TEXT, "
                           "created INTEGER, marker TEXT)")
            yield db
    finally:
        db.close()


def encode(item):
    return json.dumps(item, ensure_ascii=False, separators=(",", ":"))


def target(ctx):
    # The local registration and connection are pinned, never inferred from a Git remote.
    # A device-only pin is not proof of the signed-in subject at delivery time.
    return fingerprint([AGENT, ctx.scope, ctx.project, ctx.device, ctx.repository_binding])


def session(ctx):
    return "zs-" + fingerprint([target(ctx), ctx.sid])[:32]


def subject(ctx):
    return getattr(ctx, "subject_hash", None) or (getattr(ctx, "connection", None) or {}).get("subject_hash")


def connection(ctx):
    return fingerprint(getattr(ctx, "url", None) or getattr(ctx, "connection", None))


def expire(db, now):
    db.execute("DELETE FROM pending WHERE created<=?", (now - MAX_AGE,))
    db.execute("DELETE FROM heads WHERE created<=?", (now - MAX_AGE,))


def allowed(ctx):
    return (ctx.enabled and ctx.repo and not getattr(ctx, "outside", None)
            and ctx.requires_mode and ctx.memory_scope == "personal" and ctx.mode == "write"
            and autosave.enabled(ctx))


def policy(ctx, obj):
    """Use only the matched, validated native projects response. Unset is on."""
    if not isinstance(obj, dict) or not isinstance(obj.get("project_access"), list):
        return False
    rule = obj.get("personal_autosave")
    rows = [r for r in obj.get("project_access", []) if isinstance(r, dict) and r.get("project") == ctx.project]
    if (obj.get("mode") != "personal" or not isinstance(obj.get("projects"), list)
            or obj["projects"].count(ctx.project) != 1
            or ctx.repository_binding and (obj["projects"] != [ctx.project] or len(obj["project_access"]) != 1)
            or obj.get("repository_binding") != ctx.repository_binding or len(rows) != 1
            or rows[0].get("role") != "write" or rows[0].get("write_consent_required") is not False
            or not isinstance(rule, dict) or rule.get("agent") != AGENT or type(rule.get("version")) is not int
            or rule["version"] != 1 or type(rows[0].get("autosave")) is not bool):
        return False
    if rule.get("state") == "unset":
        return rule.get("revision", False) is None and not rows[0]["autosave"]
    return (rule.get("state") == "enabled" and rows[0]["autosave"]
            and isinstance(rule.get("revision"), str) and HEX.fullmatch(rule["revision"]) is not None)


def permitted(db, key):
    return db.execute("SELECT 1 FROM policy WHERE target=?", (key,)).fetchone() is not None


def forget(db, key):
    db.execute("DELETE FROM policy WHERE target=?", (key,))
    db.execute("DELETE FROM pending WHERE target=?", (key,))
    db.execute("DELETE FROM heads WHERE target=?", (key,))


def revoke(ctx):
    if DATABASE.exists():
        with queue() as db:
            forget(db, target(ctx))


def disable(root, profiles):
    """A checkout preference can change between prompts or after removal of a binding."""
    if not DATABASE.exists():
        return
    checkout = digest(str(root))
    with queue() as db:
        for profile in profiles:
            keys = db.execute("SELECT target FROM policy WHERE profile=? AND "
                              "(checkout=? OR inherited_from=?)", (profile, checkout, checkout)).fetchall()
            for (key,) in keys:
                forget(db, key)


def withdraw(ctx, d, native):
    """A repeated event may explicitly withdraw just this request."""
    request = d.pop("work", {}) if native and d.get("work", {}).get("native") == native else {}
    if native and DATABASE.exists():
        turn = request.get("turn") or "zt-" + fingerprint([session(ctx), native])[:32]
        with queue() as db:
            item = get(db, turn)
            db.execute("DELETE FROM pending WHERE target=? AND turn=?", (target(ctx), turn))
            latest = head(db, session(ctx))
            if latest and latest["turn"] == turn:
                if item and item.get("previous"):
                    remember(db, item["previous"], target(ctx))
                else:
                    db.execute("DELETE FROM heads WHERE start_key=?", (session(ctx),))


def boundary(path):
    """A missing or late file is distinct from a session with no recording path."""
    if not path:
        return None
    try:
        info = Path(path).lstat()
        if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid():
            return dict(device=info.st_dev, inode=info.st_ino, size=info.st_size, mtime_ns=info.st_mtime_ns)
    except (OSError, ValueError):
        pass
    return {}


def snapshot(ctx):
    """Only local Git metadata. Skip external filters and slow or unavailable repositories."""
    try:
        try:
            git(ctx.root, "config", "--get-regexp", r"^filter\..*\.(clean|process)$", timeout=0.04)
            return {}
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 1:
                return {}
        raw = git(ctx.root, "status", "--porcelain=v2", "--branch", "--no-renames", "-z",
                  "--untracked-files=normal", "--ignore-submodules=all", timeout=0.1)
        if len(raw) > 65536:
            return {}
        status = {}
        files = []
        for field in raw.decode().split("\0"):
            if field.startswith("# branch.oid ") and re.fullmatch("[0-9a-f]{40,64}", field[13:]):
                status["head"] = field[13:]
            elif field.startswith(("1 ", "? ")) and len(files) < 16:
                name = field.split(" ", 8)[-1] if field.startswith("1 ") else field[2:]
                if references.valid(["file:" + name]):
                    files.append(name)
        return dict(status, files=files)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def changed(ctx, before):
    if not before:
        return []
    after = snapshot(ctx)
    refs = []
    if before.get("head") and after.get("head") and before["head"] != after["head"]:
        refs.append("commit:" + after["head"])
        try:
            names = git(ctx.root, "diff", "--name-only", "--no-ext-diff", "--no-textconv", "--no-renames",
                        "--ignore-submodules=all", "-z", before["head"], after["head"], "--", timeout=0.06)
            if len(names) <= 65536:
                for name in names.decode().split("\0"):
                    if len(refs) == references.LIMIT:
                        break
                    if references.valid(["file:" + name]):
                        refs.append("file:" + name)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    refs.extend("file:" + p for p in after.get("files", []) if p not in before["files"])
    return list(dict.fromkeys(refs))[:references.LIMIT]


def marker(native, text, path, step=None):
    """Only an opaque request marker may wait for a first account lookup."""
    if not isinstance(native, str) or not 0 < len(native) <= 160 or exclusions.declined(text):
        return None
    if path is not None and (not isinstance(path, str) or len(path) > 4096
                             or path and (not Path(path).is_absolute() or "\0" in path)):
        return None
    return dict(native=native, prompt_hash=digest(text), path=path or "", step=step)


def begin(ctx, d, request, text=None, recent=None):
    import memory
    previous = d.pop("work", {})
    if not allowed(ctx):
        if getattr(ctx, "repo", None) and not getattr(ctx, "outside", None):
            revoke(ctx)
        return ""
    if not request:
        return ""
    # This is the existing local configuration check. No OAuth or server probe.
    if not memory.connection_ready(ctx, d):
        revoke(ctx)
        return ""
    # A skipped or declined prompt breaks adjacency even if it has no queue row.
    history = recent if recent is not None else d.get("recent_prompts")
    if previous.get("turn") and (history is None or history[-2:] == [previous["native"], request["native"]]):
        request["prior"] = previous["turn"]
    d["work"] = request
    if not DATABASE.exists():
        return ""
    with queue() as db:
        if not permitted(db, target(ctx)):
            return ""
    return open_turn(ctx, d, text)


def retry(ctx, d, native, text):
    """A busy first delivery can retry on an identical active request, without a second turn."""
    request = d.get("work")
    if (d.get("active") and request and request["native"] == native
            and isinstance(text, str) and request["prompt_hash"] == digest(text)):
        if not request.get("turn"):
            return begin(ctx, d, request, text)
        if not request["path"] and allowed(ctx):
            fallback(ctx, request, text)
    return ""


def observed(ctx, d, response, text=None):
    import memory
    # An unavailable peer leaves an existing offline queue alone. A paired
    # reply denying the mode or project invalidates that local permission.
    obj = memory.result(response)
    if not d["memory"].get("access"):
        d.pop("work", None)
        revoke(ctx)
        return ""
    return projects(ctx, d, obj, text)


def projects(ctx, d, obj, text=None):
    """Do not change normal MCP authorization, even if the queue is unavailable."""
    if not allowed(ctx) or not policy(ctx, obj):
        d.pop("work", None)
        revoke(ctx)
        return ""
    if not d.get("work"):
        return ""
    parent = (getattr(ctx, "account_entry", None) or {}).get("worktree_of")
    if ctx.inherited:
        parent = ctx.primary
    with queue(create=True) as db:
        db.execute("INSERT OR REPLACE INTO policy VALUES (?,?,?,?,?)",
                   (target(ctx), POLICY.name, digest(str(ctx.root)), digest(str(parent)) if parent else None, ctx.sid))
    if not d["work"].get("turn"):
        return open_turn(ctx, d, text)
    if not d["work"]["path"]:
        fallback(ctx, d["work"], text)
    return ""


def fallback(ctx, request, text):
    """A repeated native prompt may arrive after the first paired policy check."""
    if (exclusions.declined(text) or len(text) > LIMIT or "\0" in text
            or digest(text) != request["prompt_hash"]):
        return
    with queue() as db:
        item = get(db, request["turn"])
        if (item and permitted(db, target(ctx)) and item["start_key"] == session(ctx)
                and not item["path"] and not item.get("prompt") and not item.get("end")):
            item.update(prompt=text, capture_reason="no transcript path")
            update(db, item)


def head(db, start_key):
    row = db.execute("SELECT marker FROM heads WHERE start_key=?", (start_key,)).fetchone()
    return json.loads(row[0]) if row else None


def remember(db, item, key):
    # Only one branch marker per session. Do not copy content or chain prior markers.
    fields = ("turn", "session", "start_key", "native", "path", "parent_path", "step",
              "prompt_hash", "begin", "end")
    marker = {k: item[k] for k in fields if k in item}
    db.execute("INSERT OR REPLACE INTO heads VALUES (?,?,?,?)",
               (item["start_key"], key, int(time.time()), encode(marker)))


def turn_key(start_key, request, mark):
    identity = [start_key, request["native"]]
    if request["step"] is not None:
        # A rewind can reuse both the step index and the same wording.
        identity += [request["step"], request["prompt_hash"], mark]
    return "zt-" + fingerprint(identity)[:32]


def open_turn(ctx, d, text=None):
    request = d["work"]
    start_key = session(ctx)
    mark = boundary(request["path"])
    turn = turn_key(start_key, request, mark)
    item = dict(request, agent=AGENT, project=ctx.project, device=ctx.device,
                session=ctx.sid, start_key=start_key, turn=turn, root=str(ctx.root),
                registration=ctx.scope, connection=connection(ctx),
                begin=mark, baseline=snapshot(ctx))
    if ctx.repository_binding:
        item.update(repository_binding=ctx.repository_binding, repository=d.get("repository"))
    if subject(ctx):
        item["subject_hash"] = subject(ctx)
    if not request["path"]:
        item.update(capture="summary", capture_reason="no transcript path")
        if text and digest(text) == request["prompt_hash"] and len(text) <= LIMIT and "\0" not in text:
            item["prompt"] = text
        else:
            item["capture_reason"] = "prompt unavailable before policy check or outside wire limits"
    with queue() as db:
        key = target(ctx)
        if not permitted(db, key):
            return ""
        now = int(time.time())
        expire(db, now)
        previous = head(db, start_key)
        if previous and previous["turn"] != turn:
            db.execute("DELETE FROM pending WHERE turn=? AND json_extract(body,'$.close_only')=1",
                       (previous["turn"],))
        if db.execute("SELECT count(*) FROM pending").fetchone()[0] >= MAX_PENDING:
            return ""
        if previous and previous["turn"] != turn:
            if previous.get("end") and previous["turn"] == request.get("prior"):
                item["previous"] = previous
            parent = previous.get("parent_path") if previous["path"] == item["path"] else previous["path"]
            if parent:
                item["parent_path"] = parent
        added = db.execute("INSERT OR IGNORE INTO pending (turn,target,start_key,created,body) VALUES (?,?,?,?,?)",
                           (turn, key, start_key, now, encode(item)))
        if added.rowcount:
            remember(db, item, key)
    request["turn"] = turn
    return (f" Local work report for {turn}. Run python3 -I -B {REPORT} {turn} <<'JSON' "
            "with one JSON object and a final JSON line. "
            "Supply request, acceptance, title, report, result, verification and checks when known. "
            "Did the user explicitly accept or correct the previous answer? Only then include "
            "previous_quality=accepted or corrected. Never wait for storage.")


def get(db, turn):
    row = db.execute("SELECT body FROM pending WHERE turn=?", (turn,)).fetchone()
    return json.loads(row[0]) if row else None


def update(db, item):
    db.execute("UPDATE pending SET body=? WHERE turn=?", (encode(item), item["turn"]))


def replay(ctx, d, path):
    """agy may replay an idle invocation or reuse the step on a different branch."""
    request = d.get("work", {})
    if not request.get("turn") or (path or "") != request["path"]:
        return False
    with queue() as db:
        item = get(db, request["turn"]) or head(db, session(ctx))
    return bool(item and item["turn"] == request["turn"] and item.get("end")
                and boundary(path) == item["end"]["mark"])


def end(ctx, d, native, kind, answer=None, path=None):
    if not native or not allowed(ctx):
        return
    request = d.get("work", {})
    if native == request.get("native"):
        turn = request.get("turn")
    else:
        # A late stop belongs to its native request, never to the newest turn.
        turn = "zt-" + fingerprint([session(ctx), native])[:32]
    if not turn or not DATABASE.exists():
        return
    with queue() as db:
        item = get(db, turn)
    if not item or item["start_key"] != session(ctx):
        return
    if item.get("end"):
        # Never widen an already observed boundary, including a late disk flush.
        if kind == "SessionEnd" or (answer and "answer_hash" not in item["end"]):
            with queue() as db:
                item = get(db, turn)
                if item and item.get("end"):
                    if kind == "SessionEnd":
                        item["session_end"] = True
                    elif item["end"]["kind"] == kind and isinstance(answer, str):
                        item["end"].setdefault("answer_hash", digest(answer))
                    update(db, item)
        return
    last = dict(kind=kind, mark=boundary(path or item["path"]))
    if path and path != item["path"]:
        last["path"] = path
    if isinstance(answer, str) and answer:
        last["answer_hash"] = digest(answer)
    refs = changed(ctx, item["baseline"]) if native == request.get("native") else []
    with queue() as db:
        item = get(db, turn)
        if item and not item.get("end"):
            item["end"] = last
            item.pop("baseline", None)
            if kind == "SessionEnd":
                item["session_end"] = True
            if refs:
                item["refs"] = refs
            update(db, item)
            latest = head(db, item["start_key"])
            if latest and latest["turn"] == turn:
                remember(db, item, target(ctx))


def record(ctx, d, args, result):
    if not isinstance(args, dict):
        return ""
    cmd = args.get("CommandLine" if AGENT == "agy" else "command")
    if not isinstance(cmd, str) or "report.py" not in cmd or len(cmd) > 1052672:
        return ""
    import report
    return report.receive(ctx, d, cmd, result)


def attempt(action, *args):
    """Storage is optional. Its failure must never approve or block a tool."""
    try:
        return action(*args) or ""
    except Exception:
        return ""
