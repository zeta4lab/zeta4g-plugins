"""Explicit worker entry point. No hooks launch this module or wait for its results."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

import capture
import checkout
import discovery
import memory
from state import AGENT, POLICY, Binding, digest, repository
import transcript
from wire import SESSION, Reject, Retry, body, check, packets
import work

MAX_ATTEMPTS = 24
FLUSH_ATTEMPTS = 3


class Cli:
    """One explicit client, no shell, no login-file access and no fallback to another account."""
    subject_hash = None

    def __init__(self, executable, env):
        self.path = Path(executable)
        check(self.path.is_absolute() and self.path.name == "z4g")
        self.env = dict(env)

    def __call__(self, op, data):
        args = ["projects", "--stdin"] if op == "projects" else ["work", op]
        try:
            run = subprocess.run([self.path, "memory", *args], input=data, capture_output=True,
                                 timeout=12, cwd=self.path.parent, env=self.env)
        except (OSError, subprocess.SubprocessError):
            raise Retry from None
        if run.returncode not in (0, 75):
            raise Reject
        try:
            reply = json.loads(run.stdout)
        except ValueError:
            raise Retry from None
        if not isinstance(reply, dict) or not reply:
            raise Retry
        if run.returncode == 75:
            if reply.get("reason") in ("expected a JSON object on stdin", "memory input exceeds 1 MiB"):
                raise Reject
            raise Retry
        return reply


def resolve(item, target):
    """Reconstruct the current local registration without creating or changing one."""
    root = Path(item["root"])
    policy = checkout.device_policy()
    binding = item.get("repository_binding")
    entry = None
    if binding:
        check(work.HEX.fullmatch(binding) and work.HEX.fullmatch(item.get("repository") or ""))
        repo, gitdir = repository(root)
        check(root == repo and str(root) not in policy["repositories"])
        # Session end withdraws that thread's discovery record. Wait for a fresh
        # verified session of this exact target, keeping the original start key.
        with work.queue() as db:
            latest = db.execute("SELECT verified_session FROM policy WHERE target=?", (target,)).fetchone()
        check(latest)
        try:
            row, info, effective = checkout.observed(root, gitdir, policy, latest[0], cwd=root)
        except (FileNotFoundError, KeyError, PermissionError):
            raise Retry from None
        check(row["phase"] == "active" and row["repository"] == item["repository"]
              and row["binding"] == binding and row["project"] == item["project"])
        profile = checkout.profile(effective)
        _, entry, _, _ = discovery.entry(root, policy, profile, info, row)
        policy["repositories"][str(root)] = entry
    ctx = Binding(root, policy)
    check(ctx.enabled and ctx.repo == root)
    ctx.sid = item["session"]
    ctx.account_entry = entry
    ctx.repository_binding = binding
    if binding:
        ctx.scope = digest(ctx.scope + binding)[:32]
    if not memory.connection_ready(ctx, {"memory": {}}):
        raise Retry
    return ctx


def authorize(item, target, peer):
    check(work.turn_key(item["start_key"], item, item["begin"]) == item["turn"])
    ctx = resolve(item, target)
    check(item["agent"] == AGENT and ctx.scope == item["registration"] and ctx.project == item["project"]
          and ctx.device == item["device"] and str(ctx.root) == item["root"] and ctx.sid == item["session"]
          and ctx.repository_binding == item.get("repository_binding") and work.session(ctx) == item["start_key"]
          and work.target(ctx) == target and work.connection(ctx) == item["connection"] and work.allowed(ctx))
    verify_actor(item, ctx, peer)
    args = dict(repository_binding=ctx.repository_binding) if ctx.repository_binding else {}
    reply = peer("projects", body(args))
    if not work.policy(ctx, reply):
        with work.queue() as db:
            work.forget(db, target)
        raise Reject
    return ctx


def verify_actor(item, ctx, peer):
    pin = item.get("subject_hash")
    if pin:
        check(work.HEX.fullmatch(pin) and work.subject(ctx) == pin)
        # A separate CLI login cannot prove a bridge's subject. Require the same pinned peer.
        if not peer.subject_hash:
            raise Retry
        check(peer.subject_hash == pin and peer.connection == item["connection"])
    elif not ctx.repository_binding:
        # Matching device, server URL or project names alone cannot identify an account.
        raise Retry
    if isinstance(peer, Cli):
        expected = getattr(ctx, "url", None) or ctx.connection["url"]
        check(expected and peer.env.get("Z4_MEMORY_URL") == expected)


def claim(now):
    with work.queue() as db:
        work.expire(db, now)
        row = db.execute(
            "SELECT p.body,p.target,p.attempts,p.position,p.batch FROM pending p JOIN policy a ON a.target=p.target "
            "WHERE a.profile=? AND p.due<=? AND json_type(p.body,'$.end')='object' "
            "AND (json_type(p.body,'$.close_only') IS NULL OR json_extract(p.body,'$.session_end')=1) "
            "ORDER BY p.created,p.rowid LIMIT 1", (POLICY.name, now)).fetchone()
        if row:
            item = json.loads(row[0])
            db.execute("UPDATE pending SET due=? WHERE turn=?", (now + 60, item["turn"]))
            return item, *row[1:]


def active(db, item, target):
    current = work.get(db, item["turn"])
    check(current and work.permitted(db, target))
    if current != item:
        raise Retry
    latest = work.head(db, item["start_key"])
    if not latest:
        raise Retry
    return latest


def prepare(item, head, registered, ctx, attempts):
    if item.get("close_only"):
        check(head["turn"] == item["turn"])
        return list(packets(item, None, registered(ctx), close=True))
    try:
        record = capture.convert(transcript, item, head)
    except capture.Pending:
        if attempts < FLUSH_ATTEMPTS:
            raise
        check(head["turn"] == item["turn"])
        record = dict(capture="summary", capture_reason="recording not finalized")
    review = False
    previous = item.get("previous")
    if (item.get("model", {}).get("previous_quality") and previous and previous.get("path")
            and item["path"] == previous["path"] and record["capture"] == "full"):
        try:
            review = capture.convert(transcript, previous, head)["capture"] == "full"
        except (capture.Pending, capture.Discard):
            pass
    return list(packets(item, record, registered(ctx), review=review, close=head["turn"] == item["turn"]))


def transfer(peer, registered, job, clock):
    item, target, attempts, position, previous = job
    ctx = authorize(item, target, peer)
    verify_actor(item, ctx, peer)
    with work.queue() as db:
        head = active(db, item, target)
    parts = prepare(item, head, registered, ctx, attempts)
    # Store only a digest and a cursor. Never spool a second copy of a transcript.
    batch = sha256()
    for name, data in parts:
        if name != "session" or item.get("close_only"):
            batch.update(name.encode() + b"\0" + data + b"\n")
    # A late SessionEnd can append a close but cannot change a pending handoff.
    batch.update(body({k: item.get("model", {}).get(k) for k in SESSION}))
    signature = batch.hexdigest()
    check(not previous or signature == previous)
    for index, (op, data) in enumerate(parts):
        if index < position:
            continue
        verify_actor(item, ctx, peer)
        with work.queue() as db:
            if active(db, item, target) != head:
                raise Retry
            db.execute("UPDATE pending SET batch=?,position=?,due=? WHERE turn=?",
                       (signature, index, int(clock()) + 60, item["turn"]))
        reply = peer(op, data)
        if not isinstance(reply, dict) or not reply:
            raise Retry
        check(reply.get("ok", True) is True and not reply.get("isError") and not reply.get("error"))
        args = json.loads(data)
        for field in ("agent", "project", "start_key", "repository_binding", "turn"):
            if field in reply and field in args:
                check(reply[field] == args[field])
        if op == "steps" and args.get("final") and reply.get("complete") is not True:
            with work.queue() as db:
                db.execute("UPDATE pending SET position=1 WHERE turn=?", (item["turn"],))
            raise Retry
        if op == "review" and reply.get("linked") is False:
            raise Retry


def defer_close(db, item):
    """Stop may be delivered before the session ends. Retain just the pending handoff."""
    if item.get("session_end") or item["step"] is not None or not item.get("model", {}).get("outcome"):
        return False
    head = work.head(db, item["start_key"])
    current = work.get(db, item["turn"])
    if not current or not head or head["turn"] != item["turn"]:
        return False
    for field in ("prompt", "previous", "refs", "parent_path", "path"):
        current.pop(field, None)
    current["model"] = {k: current["model"][k] for k in SESSION if k in current["model"]}
    current["close_only"] = True
    db.execute("UPDATE pending SET body=?,batch=NULL,position=0,attempts=0,due=0 WHERE turn=?",
               (work.encode(current), current["turn"]))
    return True


def send_one(peer, registered, *, clock=time.time):
    """Attempt one ended turn. The host never needs a worker to be available."""
    try:
        job = claim(int(clock()))
        if not job:
            return "idle"
        item, target, attempts, _, _ = job
        try:
            transfer(peer, registered, job, clock)
            status = "sent"
        except (Reject, capture.Discard, PermissionError, KeyError, ValueError, TypeError):
            status = "rejected"
        except (Retry, capture.Pending, OSError, subprocess.SubprocessError):
            status = "retry" if attempts + 1 < MAX_ATTEMPTS else "expired"
        with work.queue() as db:
            if status == "retry":
                delay = min(21600, 2 ** (attempts + 1))
                db.execute("UPDATE pending SET attempts=attempts+1,due=? WHERE target=? AND turn=?",
                           (int(clock()) + delay, target, item["turn"]))
            elif status != "sent" or not defer_close(db, item):
                db.execute("DELETE FROM pending WHERE target=? AND turn=?", (target, item["turn"]))
        return status
    except Exception:
        # Keep a failed worker isolated from the native hook and its tool decision.
        return "unavailable"
