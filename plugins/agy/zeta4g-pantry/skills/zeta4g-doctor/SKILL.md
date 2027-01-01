---
name: zeta4g-doctor
description: Diagnose the current Zeta4G Pantry checkout, installation and memory scope in Antigravity CLI without network access.
---

# Diagnose Pantry in Antigravity CLI

Use the user's language. Replace HELPER with the absolute path of the
installed `~/.gemini/config/plugins/zeta4g-pantry/hooks/manage.py`.

```sh
python3 -I -B "HELPER" doctor --json
```

Report project, mode, memory scope, `auto_title`, transport and `installation`. For
`writable-by-others`, other local users could change the hooks. Ask the user
to reinstall with `umask 022`. `not-installed` means the wrong helper ran.
Check `agy plugin list`, `/hooks` and `/mcp` separately. Do not change settings
or print configuration files. No live call was made.

For `registration=check-at-runtime`, report a local candidate. A
request can verify the account folder and connect a repository.
Do not run discovery or create a project during a check.

If the connection changed, keep checkpoints local and review the existing
definition privately. Never remove a header, reset the sign-in or create a
second server to retry. Local scope never uses MCP. For an explicitly requested
live check in a registered remote checkout only, verify `memory_projects` mode
and access to the exact project for this prompt. Do not write or start a session.

Use `doctor --all-clients --json` for an offline comparison of registrations
in this private profile. Report scope or project differences and reused
device aliases. A matching registration does not verify another app's login.

Read `work_delivery.waiting` and `work_delivery.totals` as per-client
counts for this home. Give the reason and count without printing queued
data. `open` and `session_end` can be normal. For `identity` check the
original account and binding. For `masking` check project secret access.
`sent` includes supplements. It cannot verify a particular memory.
Keep working locally on failure. Never redirect, inspect or edit the queue.
