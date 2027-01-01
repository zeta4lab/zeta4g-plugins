---
name: doctor
description: Check Zeta4G Pantry configuration and diagnose bridge, Base registration, policy or connection problems in the current checkout.
---

# Diagnose a Pantry installation

Use the user's language. Do not edit settings, grant access, start the server,
refresh licenses or change identities during diagnosis.

1. Resolve `../../hooks/manage.py` relative to this installed skill and substitute
   its absolute path for HELPER. From the intended Git checkout run

   ```sh
   python3 -I -B "HELPER" doctor
   ```

   This reads local configuration only. When it fails, explain the reported
   issue and suggest the smallest correction. For a missing binding use setup.
   Check the private policy, exact root, project, device and permissions.
   Never paste full configs, tokens or certificates.
   Check `duplicate_plugins` and `global_skill` in `doctor --json`. For a
   conflict, pause Pantry operations and keep only one active plugin.
   `linked` means the global entry is intact. `absent` and `legacy` allow
   optional one-time setup. For `custom`, `changed`, `incompatible` or `unsafe`, advise
   private review without rewriting files. Also inspect Codex's active skills
   and hooks for project overrides, disabled skills or extra copies.
2. For a requested local Base check, repeat with `--server`. It runs
   `z4g setup --status` and `z4g server doctor` with child output suppressed.
   A legacy installation can use a different registration mechanism. Do not
   re-register it to fix a status check. A remote server needs its own operator.
3. Confirm hook trust in `/hooks` and the reserved connection in `/mcp`.
   Run `doctor --json` first. Skip all memory calls for local checkpoints
   or conflicting instructions. Only when a live check is requested and
   allowed, use `memory_brief` without a project to verify the current project. If the
   report includes `required_server_mode`, require that exact response
   `mode` and one matching project grant. Stop on any failure
   or missing field. Write access cannot override an account mismatch.
   Then use `memory_brief` in the current project with `shared=false` for
   personal and `shared=true` for shared memory. Keep diagnostics free of
   record contents. Never write, start a session or change scope to retry.
4. Report configuration, server checks, trust and live access separately.
   Mark any checks that did not run. Never treat static configuration as a
   successful MCP call.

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
When present, report `global_path_gate` separately. `absent` is normal for
a plugin-only installation. `device-only` supports earlier local folder
profiles. For `review`, keep work local and suggest previewing
`setup-global --account-workspaces` from the installed helper.

Use `doctor --all-clients --json` for an offline comparison of registrations
in this private profile. Report scope or project differences and reused
device aliases. A matching registration does not verify another app's login.

For missing session or title hooks, use `doctor --hooks --json` on Linux to
check the running local App Server's trust decisions. Review modified or
untrusted hooks with the user in `/hooks`. Check all ten commands,
including the separate Bash guard. The user renews trust on each device.
Reopen the checkout and verify startup separately. Never change trust as part of diagnosis.
