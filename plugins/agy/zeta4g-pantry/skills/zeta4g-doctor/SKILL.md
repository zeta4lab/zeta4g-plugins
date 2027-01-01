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
live check in a registered remote checkout only,
check mode and the exact project with `memory_brief` without a project.
Then call `memory_brief` for that project with `shared=false` for personal
or `shared=true` for shared. Do not write or start a session.

Use `doctor --all-clients --json` for an offline comparison of registrations
in this private profile. Report scope or project differences and reused
device aliases. A matching registration does not verify another app's login.

Report `personal_autosave` as a local preference. The model's policy
cannot authorize delivery. The sender checks `z4g memory brief --stdin`
with the original binding under the current personal CLI login. An unset
preference permits delivery only after this check. Explicit disable or
exclusion prevents it. An unavailable check leaves delivery pending.
Never open or close work sessions.
The agy model can receive `unset` even when the account has opted out.

For an account-linked live check, include `repository_binding` on both
calls. Confirm the same binding and project before reading a project brief.
For `unsupported`, check the matching v2 CLI, plugin and server versions.
Never switch to an older tool name.

Read `work_delivery.waiting` and `work_delivery.totals` as per-client
counts for this home. Give the reason and count without printing queued
data. `open` and `session_end` can be normal. For `identity` check the
original account and binding. For `masking` check project secret access.
`sent` includes supplements. It cannot verify a particular memory.
Keep working locally on failure. Never redirect, inspect or edit the queue.
