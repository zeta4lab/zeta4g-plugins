# Zeta4G Pantry for Claude Code

Version `0.6.1`. Requires Git, Python 3.11+ and a current
Claude Code CLI. The native hook tests use Claude Code 2.1.357+ on Linux and macOS.

Install from the Zeta4G marketplace with `claude plugin install zeta4g-pantry@zeta4g --scope user`.
Review the eight commands in
`/hooks`. In the desired Git checkout ask `/zeta4g-pantry:setup` for a
preview. Manual setup defaults to local checkpoints. Confirm any registration
before applying it. Use a separate device alias for each client.

Already signed into `my-zeta4g`? Keep the existing user connection. Ask
`/zeta4g-pantry:setup` to preview personal access for this checkout and
optional automatic titles. Once registered, a recognized development prompt
routes to `handoff` once, including when you have linked `/pantry`. The
shortcut is optional. A compatible upgrade keeps the existing link.

| Skill | Use |
| --- | --- |
| [setup](skills/setup/SKILL.md) | Bind a checkout or link the optional personal `/pantry` shortcut |
| [doctor](skills/doctor/SKILL.md) | Check the local binding, conflicts and personal skill |
| [status](skills/status/SKILL.md) | Inspect the current checkpoint and pending work |
| [handoff](skills/handoff/SKILL.md) | Clarify a request once, recover work and verify a handoff |

Remote memory requires your own `my-zeta4g` user MCP server and an explicit
personal or shared policy. Use manual sessions. Each prompt requires a fresh
account mode and project grant. Keep private data out of summaries. Review
the project, audience and exact content before approving manual saves.
For account repository registration, ask [setup](skills/setup/SKILL.md)
for the settings link. Approve each home-relative folder and GitHub owner
pair in the browser. With `pantry_connect` the first development request can
create an empty personal project for an unlinked repository and set a local
task title. Default profiles on new devices inherit these rules,
check them locally and generate distinct aliases. Keep your user login.
Explicit device policies take priority.

For a registered personal write checkout, verified personal autosave is enabled
by default (opt out with `manage.py autosave --disable --apply`). Ask
[setup](skills/setup/SKILL.md) for the `autosave --account` link to manage
account-wide approval and project exclusions in the browser.
Existing OAuth settings remain intact. Shared writes stay manual.

Resolve unfinished work before removal. Remove the optional shortcut with
the setup skill first. See [license](LICENSE) for permitted use.
