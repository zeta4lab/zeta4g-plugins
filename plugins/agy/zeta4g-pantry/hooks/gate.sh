#!/bin/sh
# Antigravity permits a tool call when its hook fails. Turn a missing or broken
# runtime into an explicit denial for calls that mention the reserved server.
event=$1
input=$(cat)
if output=$(printf '%s' "$input" | python3 -I -B ./hooks/run.py "$event" 2>/dev/null) && [ -n "$output" ]; then
    printf '%s\n' "$output"
    exit 0
fi
case "$event:$input" in
PreToolUse:*[Zz][Ee][Tt][Aa]4[Gg]*)
    printf '%s\n' '{"decision":"deny","reason":"zeta4g-pantry · The Pantry hook could not run. Check Python 3.11+ and the installed plugin. Keep work local."}' ;;
*)
    printf '%s\n' '{}' ;;
esac
