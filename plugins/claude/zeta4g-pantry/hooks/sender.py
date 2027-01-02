"""One detached, device-wide sender. It never holds a hook lock during I/O."""
from hashlib import sha256
import fcntl
import json
import os
import re
import sys
from pathlib import Path
import subprocess
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import capture
import checkout
import discovery
import guard
import memory
from checkpoint import SESSION as SESSION_ID
from report import CLOSE_FIELDS, SESSION, supplement
from state import AGENT, POLICY, Binding, digest, repository
import transcript
from wire import Reject, Retry, body, check, packets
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

    @classmethod
    def current(cls, ctx):
        executable = guard.z4g()
        if not executable:
            raise Retry("cli_missing")
        url = getattr(ctx, "url", None) or ctx.connection["url"]
        if not url or not url.startswith("https://") or not url.endswith("/oauth/mcp"):
            raise Retry("identity")
        # Only load the local OAuth profile through z4g. Never inherit a bearer
        # override or a project chosen by the hook's working directory.
        env = {k: os.environ[k] for k in ("HOME", "XDG_CONFIG_HOME", "PATH", "LANG") if k in os.environ}
        peer = cls(executable, dict(env, Z4_MEMORY_URL=url))
        if peer.path.resolve().is_relative_to(ctx.root):
            raise Retry("cli_missing")
        for op in (["brief"], ["work"], ["secret", "list"], ["secret", "exec"]):
            if peer.run([*op, "--help"]).returncode:
                raise Retry("unsupported")
        status = peer.run(["status"])
        try:
            state = json.loads(status.stdout)
        except ValueError:
            raise Retry("signed_out") from None
        if status.returncode or not isinstance(state, dict):
            raise Retry("signed_out")
        # An expired OAuth access token is refreshed by the bound brief call.
        if (state.get("connected") is not True
                and not (state.get("connected") is False and state.get("refresh_available") is True)):
            raise Retry("signed_out")
        if state.get("client_id") != "zeta4g-cli" or state.get("resource") != url:
            raise Retry("identity")
        if state.get("write") is not True:
            raise Retry("permission")
        return peer

    def run(self, args, data=b""):
        try:
            return subprocess.run([self.path, "memory", *args], input=data, capture_output=True,
                                  timeout=36, cwd=self.path.parent, env=self.env)
        except (OSError, subprocess.SubprocessError):
            raise Retry("offline") from None

    def mask_command(self, ctx):
        """After a bound brief, return the isolated masker or None for an empty registry."""
        base = ["--project", ctx.project, "secret"]
        result = self.run([*base, "list"])
        if result.returncode:
            raise Retry("masking")
        try:
            entries = json.loads(result.stdout)["secrets"]
            names = sorted({e["name"] for e in entries})
            if (not isinstance(entries, list) or len(entries) != len(names)
                    or not all(re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", n) for n in names)):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise Retry("masking") from None
        if not names:
            return None
        args = [*base, "exec"]
        for name in names:
            args.extend(["--name", name])
        child = [sys.executable, "-I", "-B", str(Path(__file__).resolve().with_name("wire.py"))]
        return [*args, "--", *child, *names]

    def protected(self, ctx, item, record, **options):
        command = self.mask_command(ctx)
        if not command:
            return list(packets(item, record, {}, **options))
        raw = work.encode(dict(item=item, record=record, **options)).encode()
        result = self.run(command, raw)
        if result.returncode == 2:
            raise Reject("invalid")
        if result.returncode or not result.stdout:
            raise Retry("masking")
        parts = []
        for line in result.stdout.split(b"\n"):
            if not line:
                continue
            name, data = line.split(b" ", 1)
            check(name in (b"turn", b"steps", b"review", b"session"))
            message = json.loads(data)
            check(all(message.get(k) == item.get(k) for k in
                      ("agent", "device", "project", "repository_binding", "start_key")))
            parts.append((name.decode(), body(message)))
        return parts

    def __call__(self, op, data):
        args = ["brief", "--stdin"] if op == "brief" else ["work", op]
        run = self.run(args, data)
        if op == "brief" and run.returncode:
            # brief uses exit 1 for both connection errors and HTTP denials.
            if b"memory v2" in run.stderr:
                raise Retry("unsupported")
            if re.search(rb"\b403\b", run.stderr):
                raise Reject("binding")
            raise Retry("signed_out" if re.search(rb"\b401\b", run.stderr) else "offline")
        if run.returncode not in (0, 75):
            raise Reject("refused")
        try:
            reply = json.loads(run.stdout)
        except ValueError:
            raise Retry("offline") from None
        if not isinstance(reply, dict) or not reply:
            raise Retry("offline")
        if run.returncode == 75:
            if reply.get("reason") in ("expected a JSON object on stdin", "memory input exceeds 1 MiB"):
                raise Reject("invalid")
            raise Retry("offline")
        return reply


def resolve(item, target):
    """Reconstruct the current local registration without creating or changing one."""
    root = Path(item["root"])
    policy = checkout.device_policy()
    binding = item.get("repository_binding")
    entry = None
    if binding:
        check(work.HEX.fullmatch(binding) and work.HEX.fullmatch(item.get("repository") or ""), "registration")
        repo, gitdir = repository(root)
        check(root == repo and str(root) not in policy["repositories"], "registration")
        # A native SessionEnd revokes the model's grant. Replay the original local
        # checks, including Git identity and exclusions, then require a fresh CLI grant.
        with work.queue(read=True) as db:
            proof = db.execute("SELECT registration FROM policy WHERE target=?", (target,)).fetchone()
        check(proof and proof[0], "registration")
        evidence = json.loads(proof[0])
        row, info, effective = checkout.validate_registration(root, gitdir, policy, evidence["session"],
                                                             evidence, cwd=root)
        check(row["phase"] == "active" and row["repository"] == item["repository"]
              and row["binding"] == binding and row["project"] == item["project"], "registration")
        profile = checkout.profile(effective)
        _, entry, _, _ = discovery.entry(root, policy, profile, info, row)
        policy["repositories"][str(root)] = entry
    ctx = Binding(root, policy)
    check(ctx.enabled and ctx.repo == root, "registration")
    ctx.sid = item["session"]
    ctx.account_entry = entry
    ctx.repository_binding = binding
    if binding:
        ctx.scope = digest(ctx.scope + binding)[:32]
    if not memory.connection_ready(ctx, {"memory": {}, "checks": {}}):
        raise Reject("registration")
    return ctx


def authorize(item, target, peer):
    check(work.turn_key(item["start_key"], item, item["begin"]) == item["turn"])
    ctx = resolve(item, target)
    check(item["agent"] == AGENT and ctx.scope == item["registration"] and ctx.project == item["project"]
          and ctx.device == item["device"] and str(ctx.root) == item["root"] and ctx.sid == item["session"]
          and ctx.repository_binding == item.get("repository_binding") and work.session(ctx) == item["start_key"]
          and work.target(ctx) == target and work.connection(ctx) == item["connection"] and work.allowed(ctx),
          "registration")
    if peer is None:
        if not ctx.repository_binding:
            raise Retry("identity")
        peer = Cli.current(ctx)
    verify_actor(item, ctx, peer)
    args = dict(repository_binding=ctx.repository_binding) if ctx.repository_binding else {}
    reply = peer("brief", body(args))
    if not work.policy(ctx, reply, agent="cli"):
        raise Reject("policy")
    return ctx, peer


def verify_actor(item, ctx, peer):
    pin = item.get("subject_hash")
    if pin:
        check(work.HEX.fullmatch(pin) and work.subject(ctx) == pin, "registration")
        # A separate CLI login cannot prove a bridge's subject. Require the same pinned peer.
        if not peer.subject_hash:
            raise Retry("identity")
        check(peer.subject_hash == pin and peer.connection == item["connection"], "registration")
    elif not ctx.repository_binding:
        # Matching device, server URL or project names alone cannot identify an account.
        raise Retry("identity")
    if isinstance(peer, Cli):
        expected = getattr(ctx, "url", None) or ctx.connection["url"]
        check(expected and peer.env.get("Z4_MEMORY_URL") == expected, "registration")


def claim(now):
    with work.queue(recover=True) as db:
        work.expire(db, now)
        row = db.execute(
            "SELECT p.body,p.target,p.attempts,p.position,p.batch " + work.READY +
            " ORDER BY p.created,p.rowid LIMIT 1", (POLICY.name, now)).fetchone()
        if row:
            item = json.loads(row[0])
            db.execute("UPDATE pending SET due=? WHERE turn=?", (now + 60, item["turn"]))
            return item, *row[1:]


def active(db, item, target):
    current = work.get(db, item["turn"])
    check(current and work.permitted(db, target), "registration")
    # finish() sends a late handoff or report separately, on the same turn.
    # Neither can alter packets already being prepared or retried.
    expected = dict(item)
    if current.get("session_end") is True:
        expected["session_end"] = True
    if "later" in current:
        expected["later"] = current["later"]
    if current != expected:
        raise Retry("updated")
    latest = work.head(db, item["start_key"])
    if not latest:
        raise Retry
    return latest


def prepare(item, head, registered, ctx, attempts, peer):
    def build(record, **options):
        if registered is None:
            return peer.protected(ctx, item, record, **options)
        return list(packets(item, record, registered(ctx), **options))

    if item.get("close_only"):
        check(head["turn"] == item["turn"], "discarded")
    if item.get("report_only") or item.get("close_only"):
        return build(None, close=True)
    try:
        record = capture.convert(transcript, item, head)
    except capture.Pending:
        if attempts < FLUSH_ATTEMPTS:
            raise
        check(head["turn"] == item["turn"], "discarded")
        record = dict(capture="summary", capture_reason="recording not finalized")
    review = False
    previous = item.get("previous")
    if (item.get("model", {}).get("previous_quality") and previous and previous.get("path")
            and item["path"] == previous["path"] and record["capture"] == "full"):
        try:
            review = capture.convert(transcript, previous, head)["capture"] == "full"
        except (capture.Pending, capture.Discard):
            pass
    return build(record, review=review, close=True)


def transfer(peer, registered, job, clock, cursor):
    item, target, attempts, position, previous = job
    cursor.update(target=target, turn=item["turn"], batch=previous, position=position, confirmed=False)
    ctx, peer = authorize(item, target, peer)
    verify_actor(item, ctx, peer)
    with work.queue() as db:
        head = active(db, item, target)
    parts = prepare(item, head, registered, ctx, attempts, peer)
    # Store only a digest and a cursor. Never spool a second copy of a transcript.
    batch = sha256()
    # Freeze the masked close together with an explicit handoff. A native
    # SessionEnd alone may still append a packet after a turn was claimed.
    for name, data in parts:
        if name != "session" or item.get("close_only") or item.get("model", {}).get("handoff"):
            batch.update(name.encode() + b"\0" + data + b"\n")
    batch.update(body({k: item.get("model", {}).get(k) for k in SESSION}))
    signature = batch.hexdigest()
    if previous and signature != previous:
        raise Reject("changed")
    latest = head["turn"] == item["turn"]
    for index, (op, data) in enumerate(parts):
        if index < position or (op == "session" and not latest):
            continue
        verify_actor(item, ctx, peer)
        with work.queue() as db:
            if active(db, item, target) != head:
                raise Retry("updated")
            db.execute("UPDATE pending SET batch=?,position=?,due=? WHERE turn=?",
                       (signature, index, int(clock()) + 60, item["turn"]))
        cursor.clear()
        reply = peer(op, data)
        if not isinstance(reply, dict) or not reply:
            raise Retry
        check(reply.get("ok", True) is True and not reply.get("isError") and not reply.get("error"), "refused")
        args = json.loads(data)
        for field in ("agent", "project", "start_key", "repository_binding", "turn"):
            if field in reply and field in args:
                check(reply[field] == args[field], "refused")
        if op == "session" and "turn" in args:
            if (reply.get("ended") is not True or not isinstance(reply.get("session_id"), str)
                    or not SESSION_ID.fullmatch(reply["session_id"])):
                raise Retry("incomplete")
            # Only the confirmed close and masked native input can prepare a new conversation.
            if "continuation" in item and item["end"]["kind"] in ("stop", "STOP", "NO_TOOL_CALL", "SessionEnd"):
                goal = next((p["prompt"] for name, raw in parts if name == "turn"
                             and "prompt" in (p := json.loads(raw))), None)
                prepared = dict(item["continuation"], session_id=reply["session_id"], goal=goal,
                                **{k: args[k] for k in SESSION if k in args})
                verified = not item.get("path") or any(name == "steps" for name, _ in parts)
                # Leave room for the hook's instructions. Never truncate a requested task.
                if verified and goal and len(work.encode(prepared).encode()) <= 6000:
                    item["continuation"] = prepared
        if op == "steps" and args.get("final") and reply.get("complete") is not True:
            with work.queue() as db:
                db.execute("UPDATE pending SET position=1 WHERE turn=?", (item["turn"],))
            raise Retry("incomplete")
        if op == "review" and reply.get("linked") is False:
            raise Retry
        # A lost local commit must replay this same close to recover its exact session ID.
        cursor.update(target=target, turn=item["turn"], batch=signature, position=index,
                      confirmed=not (op == "session" and "continuation" in item))
    if not latest and not item.get("closed"):
        # This claim completed the turn only. Do not attest a skipped close in the receipt.
        item.pop("session_end", None)


def finish(db, item, target):
    """Keep only the pending handoff or a report that arrived during a send."""
    current = work.get(db, item["turn"])
    if not current or not work.permitted(db, target):
        return False
    work.delivered(db, item, target)
    latest = work.head(db, item["start_key"])
    closing = (latest and latest["turn"] == item["turn"] and not item.get("session_end"))
    later = current.get("later", {})
    if not closing:
        later = {k: v for k, v in later.items() if k not in CLOSE_FIELDS}
    handoff = {k: v for k, v in current.get("model", {}).items() if closing and k in SESSION}
    if not later and not (closing and (handoff or current.get("session_end"))):
        return False
    pending = work.receipt(db, item["turn"])
    if not pending:
        return False
    supplement(pending, {**handoff, **later})
    if closing and (current.get("session_end") or later.get("handoff")):
        pending["session_end"] = True
    db.execute("UPDATE pending SET body=?,batch=NULL,position=0,attempts=0,due=0,reason=NULL WHERE turn=?",
               (work.encode(pending), item["turn"]))
    return True


def send_one(peer=None, registered=None, *, clock=time.time):
    """Check a pending pickup or send one ended turn without blocking the host."""
    cursor = {}
    reason = None
    try:
        job = claim(int(clock()))
        if not job:
            return "idle"
        item, target, attempts, _, _ = job
        try:
            if item.get("pickup_policy") == "check" and not item.get("end"):
                authorize(item, target, peer)
                with work.queue() as db:
                    db.execute("UPDATE pending SET body=json_set(body,'$.pickup_policy','verified'),"
                               "due=0,attempts=0,reason=NULL WHERE target=? AND turn=? "
                               "AND json_extract(body,'$.pickup_policy')='check' "
                               "AND json_extract(body,'$.pickup_check')=?",
                               (target, item["turn"], item["pickup_check"]))
                return "checked"
            transfer(peer, registered, job, clock, cursor)
            status, reason = "sent", "closed" if item.get("close_only") else "sent"
        except (Reject, capture.Discard, PermissionError, KeyError, ValueError, TypeError) as exc:
            status = "rejected"
            reason = str(exc) if isinstance(exc, Reject) and exc.args else (
                "discarded" if isinstance(exc, capture.Discard) else "registration")
        except (Retry, capture.Pending, OSError, subprocess.SubprocessError) as exc:
            status = "retry" if attempts + 1 < MAX_ATTEMPTS else "expired"
            reason = str(exc) if isinstance(exc, Retry) and exc.args else (
                "recording" if isinstance(exc, capture.Pending) else "offline")
        with work.queue() as db:
            if status == "retry" and reason == "updated":
                # An event raced the policy check. Reclaim its latest state in this
                # worker, with a fresh grant and no network failure penalty.
                work.release_claim(db, cursor)
            elif status == "retry":
                delay = min(21600, 2 ** (attempts + 1))
                db.execute("UPDATE pending SET attempts=attempts+1,due=?,reason=? WHERE target=? AND turn=?",
                           (int(clock()) + delay, reason, target, item["turn"]))
            elif reason in ("policy", "binding"):
                n, = db.execute("SELECT count(*) FROM pending WHERE target=?", (target,)).fetchone()
                work.count(db, reason, n)
                work.forget(db, target)
            else:
                work.count(db, "expired" if status == "expired" else reason)
                if status != "sent" or not finish(db, item, target):
                    db.execute("DELETE FROM pending WHERE target=? AND turn=?", (target, item["turn"]))
        return status
    except work.Busy:
        # Release the claim on the next eligible activity. Only a verified
        # reply advances the frozen batch. An uncertain write keeps its lease.
        if reason in ("policy", "binding"):
            work.attempt(work.cancel, target)
        elif cursor:
            work.attempt(work.defer, cursor)
        return "unavailable"
    except Exception:
        # Keep a failed worker isolated from the native hook and its tool decision.
        return "unavailable"


def main():
    os.umask(0o077)
    # Allow one waiter per profile. Release its slot before checking for
    # work so a wake between the final idle check and unlock has a successor.
    with (work.STORE / "sender.lock").open("a") as worker:
        with (work.STORE / (POLICY.name + ".lock")).open("a") as waiting:
            try:
                fcntl.flock(waiting, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            fcntl.flock(worker, fcntl.LOCK_EX)
        for _ in range(work.MAX_PENDING):
            if send_one() in ("idle", "unavailable"):
                break


if __name__ == "__main__":
    main()
