"""Claude Code entry point. Ignore unregistered profiles, fail closed on policy errors."""
import json
import os
from pathlib import Path
import signal
import sys

SECONDS = 7  # Answer before the 10 second limit in hooks.json.
LATE = ("Pantry could not finish checking this call in time. The call was not sent. "
        "Retry it once, then keep work local and run doctor.")


def denied(reason):
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }})


def expire(*_):
    # Skip buffered output and handlers in the interrupted code. The host must read one denial.
    os.write(1, denied(LATE).encode())
    os._exit(0)


if __name__ == "__main__":
    event = sys.argv[1]
    if event == "PreToolUse":
        signal.signal(signal.SIGALRM, expire)
        signal.setitimer(signal.ITIMER_REAL, SECONDS)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from lifecycle import main
        main(event, Path(sys.argv[2]))
    except Exception:
        if event == "PreToolUse":
            print(denied("Pantry could not verify the Claude Code binding."))
        else:
            print(json.dumps({"systemMessage": "Claude Pantry runtime unavailable."}))
    signal.setitimer(signal.ITIMER_REAL, 0)
