"""Manage Claude Code session titles using fixed bilingual vocabulary."""

import away
from checkpoint import title
import prompts
import title_policy
from state import digest


def observe(ctx, d, event):
    """The host may omit session_title on a later event."""
    current = event.get("session_title")
    if ctx.auto_title and isinstance(current, str):
        title_policy.observe(ctx, d["title"], current)


def propose(ctx, d, candidate, output):
    """Set or replace an unowned session title on UserPromptSubmit."""
    t = d["title"]
    if ctx.auto_title and candidate and not title_policy.protected(ctx, t) and not t.get("owned"):
        wanted = f"[{ctx.label}] {candidate}"
        output["hookSpecificOutput"]["sessionTitle"] = wanted
        d["title"] = {"status": "managed", "owned": digest(wanted)}


def look_up(ctx, d, text, info=None):
    """A question, look-up or analysis turn gets a title only. It starts no development workflow."""
    info = info or prompts.classify(text)
    if info.tier not in ("lookup", "analysis") or not info.title:
        return {}
    output = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit"}}
    propose(ctx, d, info.title, output)
    return output if "sessionTitle" in output["hookSpecificOutput"] else {}


def outside(policy, event):
    """Title a prompt sent outside any checkout if it names one registered project.

    This selects no project, grants nothing and keeps no record.
    """
    match = away.named_title(policy, event.get("prompt"))
    if not match:
        return {}
    _, entry, candidate = match
    if entry.get("auto_title") is not True:
        return {}
    label = title(entry["label"])
    existing = event.get("session_title")
    if existing:
        if entry.get("title_mode", "replace") == "preserve" or existing.startswith(f"[{label}] "):
            return {}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                   "sessionTitle": f"[{label}] {candidate}"}}


def intent(text):
    return prompts.dev_intent(text)


def survey(text):
    return prompts.lookup_title(text)
