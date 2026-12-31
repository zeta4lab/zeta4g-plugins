"""Entry point for all nine opt-in Codex command hooks."""
import json
import os
from pathlib import Path
import signal
import sys

# Codex runs the tool if this hook reaches the 3 second limit in hooks.json. Answer first.
# Changing hooks.json instead would skip the hook until the user trusts it again.
SECONDS = 2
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
    event, = sys.argv[1:]
    if event == "PreToolUse":
        signal.signal(signal.SIGALRM, expire)
        signal.setitimer(signal.ITIMER_REAL, SECONDS)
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
    signal.setitimer(signal.ITIMER_REAL, 0)
