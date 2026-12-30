"""Apply the same opt-in title protection across standalone clients."""

from state import digest


def protected(ctx, state):
    """Only explicit choices survive a switch to replace, including on older checkpoints."""
    return state.get("explicit") is True or (
        ctx.title_mode == "preserve" and state.get("status") == "protected"
    )


def observe(ctx, state, current):
    """A changed name may come from the host. Keep only the hash of titles we set."""
    if protected(ctx, state):
        return
    owned = state.get("owned")
    if owned and owned == digest(current or ""):
        return
    if owned or state.get("status") == "protected":
        state.clear()
    if ctx.title_mode == "preserve" and (owned or current):
        state.update(status="protected", reason="user_edit" if owned else "existing")
