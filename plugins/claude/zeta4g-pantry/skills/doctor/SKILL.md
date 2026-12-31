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
verify `memory_projects` mode and access to the exact project for this prompt.
Stop on any discrepancy. Do not write, rename or start a session.

Report `account_autosave` separately. `check-at-runtime` indicates a local
candidate only. The live account decision and effective project access
come from `memory_projects`. Never print a revision or an account identifier.
Report the checkout preference `personal_autosave` from `doctor --json` separately from
`automatic_sessions`. `enabled` is a local preference for verified
personal work. `uses-account` means the account setting decides. `off` saves nothing. `review` means the approval or binding needs
attention. Use setup only on request. Session closure always needs its own
authorization for this feature.

For `configuration=workspace` and `registration=check-at-runtime`, report
a local candidate only. `workspace_policy=check-at-runtime` means the
account folder list must be checked on a development prompt. A value of
`device` means a configured local folder profile takes priority.
The offline doctor does not contact GitHub or
check account registration. Discovery runs on a development prompt.
Do not start discovery or use memory during this check.

Use `doctor --all-clients --json` for an offline comparison of registrations
in this private profile. Report scope or project differences and reused
device aliases. A matching registration does not verify another app's login.
