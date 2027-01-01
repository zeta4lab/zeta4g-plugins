---
name: doctor
description: Diagnose the current Claude Code Pantry checkout, plugin conflicts, scope and global delegation without network access.
---

# Diagnose Claude Code Pantry

Use the user's language. Verify the enabled user plugin's `installPath` in
`claude plugin list --json`. Replace HELPER with the absolute path of
`hooks/manage.py` inside it. Never run a checkout copy for diagnostics.

```sh
python3 -I -B "HELPER" doctor --json
```

Report project, mode, memory scope, title setting and personal skill status.
`linked` means the entry is intact. `absent` permits optional setup.
For `custom`, `changed`, `unsafe` or `incompatible`, preserve the file and
request private review. If `duplicate_plugins` is true, pause Pantry.
Check `/plugin`, `/hooks` and `/mcp` separately for effective overrides.
Do not change settings or print configuration files. No live call was made.

For `transport=oauth`, `oauth_options_pinned=true` confirms the configured
client options or consent header match the approved fingerprint. A basic
OAuth binding uses the endpoint alone. If the connection changed, keep
checkpoints local and review the existing user definition privately.
Never remove a header, reset the login or create a second server to retry.
`automatic_sessions=false` refers to memory sessions. Registered checkouts
still receive automatic prompt guidance.

Local scope never uses MCP. For an explicitly requested live check in a
registered remote checkout only, require the approved user connection and
check mode and the exact project with `memory_brief` without a project.
Then call `memory_brief` for that project with `shared=false` for personal
or `shared=true` for shared.
Stop on any discrepancy. Do not write, rename or start a session.

Report `personal_autosave` as a local preference. The model's policy
cannot authorize delivery. The sender checks `z4g memory brief --stdin`
with the original binding under the current personal CLI login. An unset
preference permits delivery only after this check. Explicit disable or
exclusion prevents it. An unavailable check leaves delivery pending.
Never open or close work sessions.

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

For `configuration=workspace` and `registration=check-at-runtime`, report
a local candidate only. `workspace_policy=check-at-runtime` means the
account folder list must be checked on a request. A value of
`device` means a configured local folder profile takes priority.
The offline doctor does not contact GitHub or
check account registration. Discovery runs on a request.
Do not start discovery or use memory during this check.

Use `doctor --all-clients --json` for an offline comparison of registrations
in this private profile. Report scope or project differences and reused
device aliases. A matching registration does not verify another app's login.
