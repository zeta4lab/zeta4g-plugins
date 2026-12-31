# Zeta4G Pantry for Antigravity CLI

Version `0.6.1`. Requires Git, Python 3.11+, a POSIX shell and Antigravity CLI.
The first-prompt title checks use `agy` 1.6.5.

Install this folder with `agy plugin install`. Review the four hook events in
`/hooks`. In the desired Git checkout ask `/zeta4g-setup` for a preview. Setup
defaults to local checkpoints. Use a separate device alias for each client.

| Skill | Use |
| --- | --- |
| [zeta4g-setup](skills/zeta4g-setup/SKILL.md) | Register a checkout |
| [zeta4g-doctor](skills/zeta4g-doctor/SKILL.md) | Check the local registration and installation |
| [zeta4g-status](skills/zeta4g-status/SKILL.md) | Inspect the current checkpoint and pending work |
| [zeta4g-handoff](skills/zeta4g-handoff/SKILL.md) | Clarify a request once, recover work and verify a handoff |

Remote memory requires your own user-level `my-zeta4g` MCP server and an
explicit personal or shared policy. Each prompt requires a fresh account mode
and project grant. A denied call names its cause and next step. Review the
project, audience and exact content before approving a save.

Enable `--auto-title` or run `manage.py titles --auto --apply` to set
`[<label>] <title>` in the user's language when a new conversation starts
with a recognizable request. No extra command or tool call is needed.
When agy CLI omits the local service details, the first hook can store a
title in `~/.gemini/antigravity-cli/annotations/` for the verified new
conversation. The CLI records no author. In `replace` mode, a title-only
file created and seen within the first two seconds is presumed to be
host-generated. Use `--preserve` to protect even a title set during startup.
Pantry skips other metadata and never edits a transcript.
With the local `ConversationService`, default `replace` mode can overwrite
existing titles and later edits. Use `--preserve` to keep both or `--replace`
to switch back. Explicit `protect` requests apply in either mode.
Only explicit user requests permit `rename`.

Verified personal autosave is enabled by default for registered personal write
checkouts (opt out with `manage.py autosave --disable --apply`), while shared
and read-only checkouts stay manual. On an approved personal folder and GitHub
owner match, the hook can request `pantry_connect` for an unlinked repository.
That creates an empty personal project without a session or autosave grant.
The host permits a call if a hook times out. Keep server permissions narrow.
See [license](LICENSE) for permitted use.
