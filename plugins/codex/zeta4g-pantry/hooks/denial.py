"""Fixed reasons for denied memory calls. Keep this module identical in every package.

A reason explains a decision made elsewhere and never changes one. Messages
contain no rejected text, identifiers, paths or server fields.
"""

UNKNOWN = "Could not verify the policy, connection or local state. Keep work local and run doctor before retrying."
REASONS = {
    "subagent": "Only the main conversation can use memory. Return the findings there.",
    "outside": "The working directory is outside a Git checkout. If this request concerns a registered project, "
               "name it once with the project checkpoint, then call memory_projects.",
    "unregistered": "This checkout or turn is not registered for memory. Keep work local. "
                    "Run doctor if this checkout should be registered.",
    "turn": "Pantry did not record this prompt in this checkout. Stay in the checkout and wait for a new "
            "user prompt, then start with memory_projects.",
    "policy": "Could not match the session, checkout and private policy. Keep work local and run doctor.",
    "workspace": "Could not reverify the account-linked checkout. Keep work local and run doctor.",
    "lookup": "The account lookup is incomplete or does not match the hook's request. "
              "Follow the latest lookup notice exactly, or keep work local.",
    "binding": "Include the current repository_binding from the hook on every memory call.",
    "source": "This call did not come from the approved user-level my-zeta4g connection. Use only that connection.",
    "connection": "The my-zeta4g configuration is unavailable or no longer matches this checkout's approval. "
                  "Keep work local and run doctor. Do not change the login.",
    "local": "This checkout uses local checkpoints only. Do not call memory.",
    "tool": "Pantry does not permit this memory operation here. Use a documented memory operation.",
    "busy": "Another Pantry hook is using this state. Wait for it, then retry the same call once.",
    "inflight": "This call was already sent or too many results are outstanding. Wait for the results.",
    "uncleared": "Pantry could not clear its local record of this call. The call was not sent. For a save, use one "
                 "cancel-save checkpoint now, then check the status checkpoint. Otherwise keep work local and "
                 "run doctor.",
    "projects": "Current project access is unconfirmed. Call memory_projects with no arguments, then memory_context.",
    "mode": "The account mode does not match this checkout's memory scope. Stop memory calls and run doctor.",
    "context": "Project access is confirmed, but context is not. Call memory_context for this project, then retry.",
    "unverified": "An earlier result could not be verified. Call memory_projects, then memory_context, "
                  "and verify any pending save.",
    "project": "Use only the project registered for this checkout.",
    "scope": "The sharing scope does not match. Use the scope and the shared or shared_only value "
             "from the session guidance.",
    "arguments": "An argument is missing, unsupported or out of range. Check the operation's fields and value types.",
    "candidate": "Fetch only a pending save or an ID returned by memory_context, memory_search or memory_by_pr "
                 "in this turn.",
    "readonly": "This checkout is registered as read-only. Keep the summary local.",
    "role": "The account has no confirmed write access to this project. Keep the summary local. "
            "Do not request broader access.",
    "identity": "The agent or device does not match this checkout's registration. Use both from the session guidance.",
    "session": "The session does not match this conversation. Use the session from the status checkpoint. "
               "If there is none, start one if authorized.",
    "started": "This conversation already has a memory session. Reuse it from the status checkpoint.",
    "closed": "This memory session is closed. Do not write to it.",
    "start": "Use the exact start request_id from the status checkpoint. Do not create one.",
    "request": "The request_id is missing, malformed or already used for different input. Reuse an ID only for "
               "identical input, and use a new one for a new record.",
    "duplicate": "This record was already sent under another request_id. Verify the original with memory_get.",
    "unread": "Read the current record first. Call memory_get for its exact ID in this turn, then retry the update. "
              "A replaced record cannot be updated.",
    "link": "Read both active records with memory_get in the current project before linking them.",
    "topic": "Check this topic with memory_context using only project, shared=false and topic. "
             "Read any current record and confirm replacement with the user.",
    "revision": "Pantry updates only personal records from a verified checkout. "
                "Keep the correction local, or ask the user to approve a new record.",
    "pending": "An earlier save is unverified. Check the status checkpoint and verify that save with memory_get "
               "before sending another.",
    "close": "The closing request does not match the session or its fixed summary. Check the status checkpoint.",
    "autosave": "This call does not match the current autosave step or its approval. Check the status checkpoint. "
                "Do not start another write.",
}
FIELDS = {"title", "content", "query", "agent", "topic"}
RULES = {
    "format": "Use text with no leading or trailing spaces.",
    "length": "It is empty or too long.",
    "control": "Remove line breaks, control characters and invisible characters.",
    "address": "Remove email addresses, handles and URLs.",
    "path": "Remove local or parent paths.",
    "label": "Remove labels for credentials or personal data.",
    "credential": "Remove text shaped like a credential.",
    "identifier": "Remove or reword unbroken runs of 32 or more letters, digits, hyphens, underscores or "
                  "similar symbols, including long file names.",
    "network": "Remove IP addresses.",
    "number": "Remove runs of nine or more digits.",
    "keyfile": "Remove names of credential files.",
}


class Refused(PermissionError):
    """Carry a reason key across a fail-closed path."""

    def __init__(self, reason):
        super().__init__()
        self.reason = reason


def text(field, exc):
    """Name the field and kind of rule. Never include the text that matched."""
    return field + "." + getattr(exc, "rule", "format")


def message(reason):
    field, _, rule = (reason or "").partition(".")
    if field in FIELDS and rule in RULES:
        return f"The content check rejected {field}. {RULES[rule]} The connection and permissions are not the cause."
    return REASONS.get(reason, UNKNOWN)


def explain(exc):
    if isinstance(exc, Refused):
        return message(exc.reason)
    # Only the private state lock raises this. Git and provider timeouts have another type.
    return message("busy" if isinstance(exc, TimeoutError) else None)


def committed():
    """The record of an approved call is complete. A later deadline must not contradict it."""
    import signal
    signal.setitimer(signal.ITIMER_REAL, 0)


def withdraw(path, raw):
    """Roll back a call denied by the PreToolUse deadline before host dispatch."""
    from state import atomic_bytes
    try:
        if path.read_bytes() != raw:
            atomic_bytes(path, raw)
    except BaseException:
        raise Refused("uncleared") from None
