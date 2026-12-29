"""Manage Claude Code session titles using fixed bilingual vocabulary."""

import away
from checkpoint import title
import prompts
from state import digest


def observe(ctx, d, event):
    """Protect explicit or post-ownership user renames while honoring title_mode."""
    current = event.get("session_title")
    if not current:
        return
    t = d["title"]
    if t.get("owned"):
        if t["owned"] != digest(current):
            d["title"] = {"status": "protected", "reason": "user_edit"}
    elif ctx.title_mode == "preserve" and t.get("status") != "protected":
        d["title"] = {"status": "protected", "reason": "existing"}


def propose(ctx, d, candidate, output):
    """Set or replace an unowned session title on UserPromptSubmit."""
    t = d["title"]
    if ctx.auto_title and candidate and t.get("status") != "protected" and not t.get("owned"):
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
