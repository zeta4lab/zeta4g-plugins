"""Entry point for the nine opt-in Codex command hooks that Pantry's workflow uses. guard.py runs by itself."""
import json
import os
from pathlib import Path
import signal
import sys

# Codex runs the tool if this hook reaches the 3 second limit in hooks.json. Answer first.
# Changing hooks.json instead would skip the hook until the user trusts it again.
SECONDS = 2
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


def run(event):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from lifecycle import main
    except Exception:
        if event == "PreToolUse":
            print(denied("Zeta4G Pantry could not check the policy."))
        else:
            print(json.dumps({"systemMessage": "Zeta4G Pantry runtime unavailable."}))
    else:
        main(event)


if __name__ == "__main__":
    event, = sys.argv[1:]
    try:
        if event == "PreToolUse":
            signal.signal(signal.SIGALRM, expire)
            signal.setitimer(signal.ITIMER_REAL, SECONDS)
        run(event)
        signal.setitimer(signal.ITIMER_REAL, 0)
    except Expired:
        answer(LATE)
