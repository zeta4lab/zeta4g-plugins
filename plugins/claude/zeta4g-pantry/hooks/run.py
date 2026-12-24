"""Claude Code entry point. Ignore unregistered profiles, fail closed on policy errors."""
import json
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    event = sys.argv[1]
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from state import POLICY
        if not os.path.lexists(POLICY):
            sys.exit(0)
        from lifecycle import main
        main(event, Path(sys.argv[2]))
    except Exception:
        if event == "PreToolUse":
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": event,
                "permissionDecision": "deny",
                "permissionDecisionReason": "Pantry could not verify the Claude Code binding.",
            }}))
        else:
            print(json.dumps({"systemMessage": "Claude Pantry runtime unavailable."}))
