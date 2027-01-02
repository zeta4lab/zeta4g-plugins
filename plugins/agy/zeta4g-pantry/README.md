# Zeta4G Pantry for Antigravity CLI

Version `0.7.0`. Requires Git, Python 3.11+, a POSIX shell and Antigravity CLI.
The first-prompt title checks use `agy` 1.6.5.

After release, verify the `v0.7.0` ZIP against `SHA256SUMS` before installing
its folder with `agy plugin install`. Review the five commands across four events in
`/hooks`. In the desired Git checkout ask `/zeta4g-setup` for a preview. Setup
defaults to local checkpoints. Use a separate device alias for each client.

| Skill | Use |
| --- | --- |
| [zeta4g-setup](skills/zeta4g-setup/SKILL.md) | Register a checkout |
| [zeta4g-doctor](skills/zeta4g-doctor/SKILL.md) | Check the local registration and installation |
| [zeta4g-status](skills/zeta4g-status/SKILL.md) | Inspect the current checkpoint and pending work |
| [zeta4g-sample](skills/zeta4g-sample/SKILL.md) | Create or reject a requested personal Q&A sample |
| [zeta4g-handoff](skills/zeta4g-handoff/SKILL.md) | Clarify a request once, recover work and verify a handoff |

Remote memory requires your own user-level `my-zeta4g` MCP server and an
explicit personal or shared policy. Each prompt requires a fresh account mode
and project grant. A denied call names its cause and next step. Review the
project, audience and exact content before approving a save.

Enable `--auto-title` or run `manage.py titles --auto --apply`. The first
prompt can use the project ID for a temporary title. The checkpoint
supplies the task title when the local service is available.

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

On an approved personal folder and GitHub owner match, the hook can request
`pantry_connect` to create an empty personal project. The sender verifies
policy before delivery. A later invocation can close a prior idle work
session when its host has exited. An eight-second timeout protects the MCP
check inside the host deadline. If the host skips the hook, server permissions
still apply.

See [license](LICENSE) for permitted use.
