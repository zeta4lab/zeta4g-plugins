# Codex lifecycle and recovery

The command hooks require Linux, Git, Python 3.11+ on a trusted PATH and
a supported Codex CLI. The Homebrew formula has a wider platform range.
Only Linux was tested for this preview. Use the [connection guide](connections.md)
before enabling hooks. Review each installed command with `/hooks`. Avoid
enabling another copy of these hooks for the same repository.

| Event | Action |
| --- | --- |
| SessionStart | Verify the exact root, collect Git status and recover a same-project checkpoint. In automatic mode, query Zeta4G and reuse or start the authorized session. |
| UserPromptSubmit | Recognize development intent using a bounded vocabulary, prompt for checkpoints and respect custom titles. |
| PreToolUse | Deny mismatched projects, sessions, writes outside personal scope and unsupported tools on the reserved connection. |
| PostToolUse | Validate explicit checkpoints, track edits and verify saved content and session linkage. |
| PreCompact | Snapshot the most recent checked summary, Git changes and verification flags. |
| Stop | Request missing checks at most once per turn. Report blocked work and skip casual chat. |
| Interrupt | Preserve progress and mark interrupted work for recovery. |
| SessionEnd | Mark the session ended and clean temporary files without MCP calls. |

Only normal Git checkouts with their own .git directory are eligible.
Linked worktrees, symlinked Git directories and unregistered roots do not
inherit parent access. With a policy in place, calls to the reserved
`my-zeta4g` connection outside eligible roots are denied. Without a policy,
the command hooks are inactive. Server permissions remain essential.

Automatic titles are off by default. To opt in, set `title_cli` on a repository
entry to the absolute path of your trusted Codex executable. Only a confirmed
root thread in the same Codex home and working directory qualifies. A changed
or pre-existing title is protected. If ownership cannot be verified, use
`/rename` only for an untitled thread. The App Server does not provide an
atomic conditional rename. Avoid simultaneous manual and automatic edits.

## Recovery

A temporary checkpoint contains only structured progress supplied before the
interruption and selected Git metadata. After a crash, compare the checkpoint
with the working tree and Zeta4G before continuing. A missing SessionEnd is
never inferred from age. With automatic sessions, the next eligible startup
reconciles confirmed SessionEnd markers using fixed summaries. Manual sessions
require an authorized end request. Switching the endpoint, project, device or
mode isolates old state. Finish outstanding work before changing those values.

If recovery fails, inspect the binding and service availability. Do not resend
a write with a new request ID. To stop the plugin, disable it in Codex and
review the remaining MCP configuration separately. Existing server memories
and license files remain under your control.
