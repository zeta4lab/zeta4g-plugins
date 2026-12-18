"""Entry point for all eight opt-in Codex command hooks."""
import json
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    event, = sys.argv[1:]
    policy = Path.home() / ".config/zeta4g-workflow/policy.json"
    if not os.path.lexists(policy):
        sys.exit(0)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from lifecycle import main
    except Exception:
        if event == "PreToolUse":
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": event,
                "permissionDecision": "deny",
                "permissionDecisionReason": "Zeta4G Workflow could not check the policy.",
            }}))
        else:
            print(json.dumps({"systemMessage": "Zeta4G Workflow runtime unavailable."}))
    else:
        main(event)
