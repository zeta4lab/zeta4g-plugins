"""Manage Antigravity conversation titles from the first prompt.

The CLI can omit ConversationService details from PreInvocation. In that case
only a new root conversation can receive a local title annotation.
With ConversationService, replace mode can refresh a changed title unless
the user explicitly protected it. Preserve mode also keeps existing names
and later edits. ConversationService has no compare-and-swap, so automatic updates
re-check the current title right before UpdateConversation to narrow the race
window and fail closed to protected when a concurrent change is observed.
"""

import http.client
import json
import os
from pathlib import Path
import re
import stat
import time
from types import SimpleNamespace
import urllib.error
import urllib.request

import away
import prompts
import title_policy
from checkpoint import title
from state import AGY, Context, atomic_bytes, device_policy, digest, lock, trusted_file

LOOPBACK = re.compile(r"^(?:localhost|127\.0\.0\.1|\[::1\]):([1-9]\d{0,4})$")
METHODS = frozenset(("GetConversation", "UpdateConversation"))
MAX_RESPONSE = 65536
ERRORS = (OSError, ValueError, KeyError, TypeError, TimeoutError,
          urllib.error.URLError, http.client.HTTPException)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def endpoint():
    """Return a verified loopback (address, csrf_token) pair, or None."""
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "")
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "")
    match = LOOPBACK.fullmatch(addr)
    if not match or not 1 <= int(match.group(1)) <= 65535:
        return None
    if not csrf or len(csrf) > 512 or any(ord(c) < 0x20 or ord(c) > 0x7E for c in csrf):
        return None
    return addr, csrf


def rpc(addr, csrf, method, payload, timeout):
    if method not in METHODS or timeout <= 0.05:
        raise ValueError
    req = urllib.request.Request(
        f"http://{addr}/product.v1.ConversationService/{method}",
        data=json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    with _OPENER.open(req, timeout=timeout) as resp:
        raw = resp.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ValueError
    obj = json.loads(raw.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError
    return obj


def current(addr, csrf, sid, timeout):
    conv = rpc(addr, csrf, "GetConversation", {"conversationId": sid}, timeout)
    meta = conv.get("metadata") or {}
    ann = conv.get("annotations") or {}
    if (conv.get("id") != sid or not isinstance(meta, dict) or not isinstance(ann, dict)
            or meta.get("rootConversationId") != sid or meta.get("parentConversationId")):
        raise ValueError
    name = ann.get("title")
    if name is not None and not isinstance(name, str):
        raise ValueError
    return name or ""


def display(ctx, requested):
    return f"[{ctx.label}] {title(requested)}" if ctx.label else title(requested)


def manage(ctx, d, requested, *, pivot=False, explicit=False, initial=False):
    """Set or update a root conversation title subject to the selected policy."""
    t = d.setdefault("title", {})
    if not explicit:
        if not ctx.auto_title:
            return None
        if title_policy.protected(ctx, t):
            return "protected"
    wanted = display(ctx, requested)
    conn = endpoint()
    if conn is None:
        t["status"] = "manual"
        return "manual"
    addr, csrf = conn
    deadline = time.monotonic() + 2.8

    def left():
        delta = deadline - time.monotonic()
        if delta < 0.1:
            raise TimeoutError
        return delta

    try:
        old = current(addr, csrf, ctx.sid, min(left(), 1.2))
        if not explicit:
            if getattr(ctx, "label_only", False) and old.startswith(f"[{ctx.label}] "):
                return "managed"
            title_policy.observe(ctx, t, old)
            if title_policy.protected(ctx, t):
                return "protected"
            if t.get("owned") and not pivot and t["owned"] != digest(wanted):
                # Keep the owned title until the workflow explicitly pivots.
                t["status"] = "managed"
                return "managed"
            if old == wanted and t.get("owned") == digest(wanted):
                t["status"] = "managed"
                return "managed"
            # Narrow the race without compare-and-swap; fail closed on concurrent edit.
            if current(addr, csrf, ctx.sid, min(left(), 1.0)) != old:
                t.clear()
                t.update(status="protected", reason="race")
                return "protected"
        elif old == wanted and t.get("owned") == digest(wanted):
            t["status"] = "managed"
            return "managed"
        rpc(addr, csrf, "UpdateConversation",
            {"conversationId": ctx.sid, "annotations": {"title": wanted}},
            min(left(), 1.2))
        if current(addr, csrf, ctx.sid, min(left(), 1.0)) != wanted:
            raise ValueError
        t.clear()
        t.update(status="managed", owned=digest(wanted))
        if initial:
            t["initial"] = True
        return "managed"
    except ERRORS:
        t["status"] = "manual"
        return "manual"


def installed():
    return Path(__file__).resolve().parents[1] == AGY / "plugins/zeta4g-pantry"


def _check_cli_directory(path):
    st = path.lstat()
    if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
            or st.st_mode & 0o022 or path.resolve() != path):
        raise PermissionError


def _first_annotation(ctx, path):
    """Recognize the interactive CLI's title-only write during conversation creation."""
    if ctx.title_mode != "replace":
        return None
    presence = path.parent.parent / "presence"
    _check_cli_directory(presence)
    started = trusted_file(presence / (ctx.sid + ".lock"), private=False).stat().st_mtime_ns
    # The interactive CLI creates 0644 annotations under the usual 022 umask.
    existing = trusted_file(path, private=False).stat()
    # The CLI does not tag the author. Limit takeover to the first two seconds
    # of a new conversation and never discard pins or any other metadata.
    now = time.time_ns()
    if (not started <= existing.st_mtime_ns <= now <= started + 2_000_000_000
            or existing.st_mode & 0o111 or existing.st_size > 2048):
        return None
    raw = path.read_bytes()
    if not raw.startswith(b'title:"') or not raw.endswith(b'"'):
        return None
    try:
        # The CLI's single quoted string is also valid JSON. Reject extra fields.
        if not json.loads(raw[len(b"title:"):]).strip():
            return None
    except ValueError:
        return None
    return existing


def _cli_title(ctx, d, requested, event):
    # agy 1.6.5 supplies the CLI workspace and current conversation to hooks,
    # but reserves the loopback service credentials for commands. Match both
    # identities and the first user step. A resumed chat can also have number 0.
    root = AGY.parent / "antigravity-cli"
    brain = root / "brain" / ctx.sid
    if ("ANTIGRAVITY_LS_ADDRESS" in os.environ or "ANTIGRAVITY_CSRF_TOKEN" in os.environ
            or type(event.get("initialNumSteps")) is not int or event["initialNumSteps"] != 1
            or event.get("artifactDirectoryPath") != str(brain)
            or os.environ.get("ANTIGRAVITY_CONVERSATION_ID") != ctx.sid
            or os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID", ctx.sid) != ctx.sid
            or os.environ.get("PLUGIN_ROOT") != str(AGY / "plugins/zeta4g-pantry")):
        return
    directory = root / "annotations"
    path = directory / (ctx.sid + ".pbtxt")
    try:
        wanted = display(ctx, requested)
        raw = ("title:" + json.dumps(wanted, ensure_ascii=False)).encode("utf-8")
        for folder in (AGY.parent, root, brain.parent, brain):
            _check_cli_directory(folder)
        directory.mkdir(mode=0o700, exist_ok=True)
        _check_cli_directory(directory)
        if os.path.lexists(path):
            try:
                before = _first_annotation(ctx, path)
            except (OSError, RuntimeError):
                before = None
            if before is None:
                d["title"] = dict(status="protected", reason="existing")
                return
        else:
            before = None
        try:
            atomic_bytes(path, raw, replace=before is not None, expected=before)
        except (FileExistsError, FileNotFoundError):
            d["title"] = dict(status="protected", reason="race")
            return
        if trusted_file(path).stat().st_size != len(raw) or path.read_bytes() != raw:
            d["title"] = dict(status="protected", reason="race")
            return
        d["title"] = dict(status="managed", owned=digest(wanted), initial=True)
    except (OSError, ValueError, RuntimeError):
        # A different CLI layout or inaccessible profile must not block the turn.
        return


def _title_wording(text):
    # Treat the indirect Korean request "바뀌게 해 줘" like "바꿔 줘"
    # for the fixed-vocabulary title only. Never change the autosave intent.
    return re.sub(r"바뀌(?:게|도록)\s*(?:해|만들어)(?=\s*(?:줘|주세|주실))", "바꿔", text)


def initial(ctx, d, requested, event):
    """Set a first title without a model action."""
    t = d.get("title", {})
    if (not ctx.auto_title or t.get("owned") or title_policy.protected(ctx, t)
            or not installed() or type(event.get("invocationNum")) is not int or event["invocationNum"] != 0):
        return
    if not requested:
        text = event["lastUserInput"]
        wording = _title_wording(text)
        if wording == text or not (requested := prompts.classify(wording).title):
            return
    if endpoint():
        manage(ctx, d, requested, initial=True)
    else:
        _cli_title(ctx, d, requested, event)


def outside(ctx, policy, event):
    """Use the named project's title policy without opening memory."""
    if not installed() or not isinstance(event.get("lastUserInput"), str):
        return
    match = away.named_title(policy, _title_wording(event["lastUserInput"]))
    if not match:
        return
    _, entry, candidate = match
    if entry.get("auto_title") is True:
        target = SimpleNamespace(sid=ctx.sid, auto_title=True, label=title(entry["label"]),
                                 title_mode=entry.get("title_mode", "replace"), label_only=True)
        initial(target, {}, candidate, event)


def apply(data, sid):
    """Apply title management during a verified checkpoint command in the installed plugin."""
    stage = data.get("stage")
    if stage not in ("title", "begin", "pivot", "rename"):
        return None
    if not installed():
        return "manual" if stage == "rename" else None
    cwd = Path.cwd().resolve()
    policy = device_policy()
    ctx = Context({"conversationId": sid, "cwd": str(cwd)})
    if not ctx.enabled and ctx.repo:
        import discovery
        ctx = discovery.title_context(ctx)
    if not ctx.enabled and not ctx.repo and away.apart(ctx.cwd):
        root = away.enter(policy, sid)
        if root:
            ctx = Context({"conversationId": sid, "cwd": str(root)})
    if not ctx.enabled or not ctx.path.exists():
        return "manual" if stage == "rename" else None
    with lock(ctx.directory):
        d = ctx.load()
        if stage == "begin" and d["checks"].get("begun"):
            return None
        before = json.dumps(d.get("title"), sort_keys=True)
        was_initial = bool(d.get("title", {}).get("initial"))
        if stage == "begin" and was_initial and d["title"].get("owned") and not endpoint():
            # The standalone CLI already persisted and verified its first title.
            return "managed"
        status = manage(
            ctx, d, data["title"],
            pivot=(stage == "pivot" or (stage == "begin" and was_initial)),
            explicit=(stage == "rename"),
            initial=(stage == "title"),
        )
        if json.dumps(d.get("title"), sort_keys=True) != before:
            ctx.save(d)
        return status
