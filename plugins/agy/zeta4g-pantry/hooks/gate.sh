#!/bin/sh
# Antigravity permits a tool call when its hook fails. Turn a missing or broken
# runtime into an explicit denial for calls that mention the reserved server.
event=$1
if [ "$event" != "PreToolUse" ]; then
    if output=$(python3 -I -B ./hooks/run.py "$event" 2>/dev/null) && [ -n "$output" ]; then
        printf '%s\n' "$output"
    else
        printf '%s\n' '{}'
    fi
    exit 0
fi
input=$(cat)
# Guard startup too. The host runs the tool after 10 s, even if Python never starts.
# Leave the independent shell/file guard and non-MCP invocations untouched.
check_mcp() {
    if [ -x /usr/bin/timeout ]; then
        /usr/bin/timeout -k 1 8 python3 -I -B ./hooks/run.py PreToolUse
    elif [ -x /usr/bin/perl ]; then
        /usr/bin/perl -e 'alarm 8; exec @ARGV or exit 1' python3 -I -B ./hooks/run.py PreToolUse
    else
        return 1
    fi
}
if output=$(printf '%s' "$input" | check_mcp 2>/dev/null) && [ -n "$output" ]; then
    printf '%s\n' "$output"
    exit 0
fi
case "$input" in
*[Zz][Ee][Tt][Aa]4[Gg]*)
    printf '%s\n' '{"decision":"deny","reason":"zeta4g-pantry · The Pantry hook could not run. Check Python 3.11+ and the installed plugin. Keep work local."}' ;;
*)
    printf '%s\n' '{}' ;;
esac
