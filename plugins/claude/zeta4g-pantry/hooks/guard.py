"""Keep the z4g command line login away from the model. Its token can read every stored secret value.

Runs by itself before shell and file reading tools. It decides on this device only.
Any failure here lets the tool run. Memory calls are checked elsewhere and keep their own rules.
"""
import json
import os
from pathlib import Path
import re
import shutil
import sys

# The login is connection.json in this folder of the user's configuration directory on every platform.
# Naming the folder alone is fine, so that work on z4g itself is not refused.
LOGIN = re.compile(r"z4g-memory[/\\]|z4g-memory.*connection\.json|connection\.json.*z4g-memory", re.S)
REASON = ("zeta4g-pantry · The z4g login file is not for the model. "
          "Use `z4g memory secret exec --name NAME -- COMMAND` to run a command with a stored value.")
HOMEBREW = ("/opt/homebrew/bin", "/home/linuxbrew/.linuxbrew/bin", "/usr/local/bin")


def texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from texts(item)


def touches_login(args):
    return any(LOGIN.search(text) for text in texts(args))


def decide(event):
    """Answer in the shape of the host that asked."""
    call = event.get("toolCall")
    if isinstance(call, dict):
        return {"decision": "deny", "reason": REASON} if touches_login(call.get("args")) else {}
    if touches_login(event.get("tool_input")):
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": REASON}}
    return {}


def z4g():
    """Homebrew installs z4g outside the default PATH on some devices."""
    found = shutil.which("z4g")
    if found:
        return found
    for folder in HOMEBREW:
        path = os.path.join(folder, "z4g")
        if os.access(path, os.X_OK):
            return path
    return None


def status(hooks):
    """For doctor, which never runs z4g. Whether the host has the hook switched on is visible only in the host."""
    try:
        installed = Path(__file__).name in Path(hooks).read_text(encoding="utf-8")
    except OSError:
        installed = False
    return ("installed" if installed else "off") + "," + ("z4g_found" if z4g() else "z4g_missing")


if __name__ == "__main__":
    try:
        answer = decide(json.load(sys.stdin))
    except Exception:
        answer = {}
    print(json.dumps(answer))
