"""Claude Code entry point. Ignore unregistered profiles, fail closed on policy errors."""
import json
import os
from pathlib import Path
import signal
import sys

SECONDS = 7  # Answer before the 10 second limit in hooks.json.
GRACE = 0.5  # For clearing local records after that.
LATE = ("Pantry could not finish checking this call in time. The call was not sent. "
        "Retry it once, then keep work local and run doctor.")
UNCLEARED = ("Pantry could not clear its local record of this call. The call was not sent. For a save, use one "
             "cancel-save checkpoint now, then check the status checkpoint. Otherwise keep work local and run doctor.")


class Expired(BaseException):
    """Not an Exception, so no fail-closed handler can mistake it for its own error."""


def denied(reason):
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }})


def answer(reason):
    # Skip buffered output. The host must read one denial.
    os.write(1, denied(reason).encode())
    os._exit(0)


def expire(*_):
    # Unwind first, so the interrupted code can clear its record of a call that never leaves.
    signal.signal(signal.SIGALRM, lambda *_: answer(UNCLEARED))
    signal.setitimer(signal.ITIMER_REAL, GRACE)
    raise Expired


def run(event, base):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from lifecycle import main
        main(event, base)
    except Exception:
        if event == "PreToolUse":
            print(denied("Pantry could not verify the Claude Code binding."))
        else:
            print(json.dumps({"systemMessage": "Claude Pantry runtime unavailable."}))


if __name__ == "__main__":
    event = sys.argv[1]
    try:
        if event == "PreToolUse":
            signal.signal(signal.SIGALRM, expire)
            signal.setitimer(signal.ITIMER_REAL, SECONDS)
        run(event, Path(sys.argv[2]))
        signal.setitimer(signal.ITIMER_REAL, 0)
    except Expired:
        answer(LATE)
