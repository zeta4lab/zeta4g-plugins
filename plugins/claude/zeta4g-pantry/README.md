# Zeta4G Pantry for Claude Code

Version `0.7.0`. Requires Git, Python 3.11+ and a current
Claude Code CLI. The native hook tests use Claude Code 2.1.357+ on Linux and macOS.

After release, use the local Zeta4G marketplace pinned to the verified
`v0.7.0` commit. Run `claude plugin install zeta4g-pantry@zeta4g --scope user`.
Review the nine commands across eight events in
`/hooks`. In the desired Git checkout ask `/zeta4g-pantry:setup` for a
preview. Manual setup defaults to local checkpoints. Confirm any registration
before applying it. Use a separate device alias for each client.

Already signed into `my-zeta4g`? Keep the existing user connection. Ask
`/zeta4g-pantry:setup` to preview personal access for this checkout and
optional automatic titles. Once registered, every request
routes to `handoff` once, including when you have linked `/pantry`. The
shortcut is optional. A compatible upgrade keeps the existing link.

| Skill | Use |
| --- | --- |
| [setup](skills/setup/SKILL.md) | Bind a checkout or link the optional personal `/pantry` shortcut |
| [doctor](skills/doctor/SKILL.md) | Check the local binding, conflicts and personal skill |
| [status](skills/status/SKILL.md) | Inspect the current checkpoint and pending work |
| [sample](skills/sample/SKILL.md) | Create or reject a requested personal Q&A sample |
| [handoff](skills/handoff/SKILL.md) | Clarify a request once, recover work and verify a handoff |

Remote memory requires your own `my-zeta4g` user MCP server and an explicit
personal or shared policy. Each prompt requires a fresh
account mode and project grant. Keep private data out of summaries. Review
the project, audience and exact content before approving manual saves.
For account repository registration, ask [setup](skills/setup/SKILL.md)
for the settings link. Approve each home-relative folder and GitHub owner
pair in the browser. With `pantry_connect` the first request can
create an empty personal project for an unlinked repository and set a local
task title. Default profiles on new devices inherit these rules,
check them locally and generate distinct aliases. Keep your user login.
Explicit device policies take priority.

Pantry 0.7.0 can record **every request** for a registered
personal write project by default. Original prompts, assistant messages,
tool inputs and results, and reports can become training material in your
own Zeta4G service. Only known registered values are masked before sending.
Say “do not save” or “local only” for one turn. Run the trusted
`manage.py autosave --disable --apply` in the checkout to stop collection
here. Account disable and project exclusions apply too.

Use Base, MCP and `z4g` 2.0.0 for memory v2. Verify `memory_brief` without
a project, then with the approved project. Resolve any earlier unconfirmed
writes under their original contract before switching.

Per device, the background sender needs a verified repository binding
and a separate `z4g` OAuth login with records and secret access. Pending
reports and fallback prompts can remain in a private plaintext queue
for up to seven days, cleaned on later activity. Check `doctor --json` for
delivery counts. Continue the task if delivery fails.

Use `autosave --account` to review account controls. This host can request
permission for the local report command. Skipping it leaves the turn
eligible for recording without the report.

Resolve unfinished work before removal. Remove the optional shortcut with
the setup skill first. See [license](LICENSE) for permitted use.
