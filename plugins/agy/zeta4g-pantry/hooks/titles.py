"""Manage Antigravity conversation titles over the local loopback ConversationService.

Default title_mode="replace" claims an unowned (e.g. host-generated) title once
while protecting explicit stage="protect" choices and any later user rename after
Pantry owns the title. title_mode="preserve" keeps any pre-existing title
untouched. ConversationService has no compare-and-swap, so automatic updates
re-check the current title right before UpdateConversation to narrow the race
window and fail closed to protected when a concurrent change is observed.
"""

import http.client
import json
import os
from pathlib import Path
import re
import time
from types import SimpleNamespace
import urllib.error
import urllib.request

import away
from checkpoint import title
from state import AGY, Context, device_policy, digest, lock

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


def manage(ctx, d, requested, *, pivot=False, explicit=False, initial=False):
    """Set or update a root conversation title while protecting explicit/user-edited titles."""
    t = d.setdefault("title", {})
    if not explicit:
        if not ctx.auto_title:
            return None
        if t.get("status") == "protected":
            return "protected"
    wanted = f"[{ctx.label}] {title(requested)}"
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
            if t.get("owned") and digest(old) != t["owned"]:
                t.clear()
                t.update(status="protected", reason="user_edit")
                return "protected"
            if not t.get("owned") and old and ctx.title_mode == "preserve":
                t.clear()
                t.update(status="protected", reason="existing")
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


def outside(ctx, policy, event):
    """An unambiguous prompt may fill an empty title without opening memory."""
    if not installed() or not endpoint():
        return
    match = away.named_title(policy, event.get("lastUserInput"))
    if not match:
        return
    _, entry, candidate = match
    if entry.get("auto_title") is True:
        target = SimpleNamespace(sid=ctx.sid, auto_title=True, label=title(entry["label"]),
                                 title_mode="preserve")
        manage(target, {}, candidate, initial=True)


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
        status = manage(
            ctx, d, data["title"],
            pivot=(stage == "pivot" or (stage == "begin" and was_initial)),
            explicit=(stage == "rename"),
            initial=(stage == "title"),
        )
        if json.dumps(d.get("title"), sort_keys=True) != before:
            ctx.save(d)
        return status
