# Zeta4G Pantry for Antigravity CLI

Development preview `0.3.4`. Requires Git, Python 3.11+, a POSIX shell
and Antigravity CLI. Tested with `agy` 1.6.4 on Linux.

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

Optional automatic conversation titles (`--auto-title` or `manage.py titles --auto`)
set `[<label>] <title>` on untitled root conversations via the local loopback
`ConversationService` while protecting custom titles. Explicit user-requested
renames use the `rename` checkpoint stage. Personal autosave, account-wide
repository registration and automatic sessions are not available in this client.
The host permits a call if a hook times out. Keep server permissions narrow.
See [license](LICENSE) for permitted use.
