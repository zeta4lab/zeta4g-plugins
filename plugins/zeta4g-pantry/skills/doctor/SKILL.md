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
2. For a requested local Base check, repeat with `--server`. It runs
   `z4g setup --status` and `z4g server doctor` with child output suppressed.
   A legacy installation can use a different registration mechanism. Do not
   re-register it to fix a status check. A remote server needs its own operator.
3. Confirm hook trust in `/hooks` and the reserved connection in `/mcp`.
   Only when a live check is requested and project policy permits it, verify
   `memory_projects` and then `memory_context` for the exact project.
   Check `doctor --json` first. For `memory_scope=shared` require `shared=true`.
   For `memory_scope=personal` use `shared=false`. Skip all memory calls in
   local mode or on conflicting instructions. Do not include record contents
   in diagnostics. Make no writes and never change scope to retry.
4. Report configuration, server checks, trust and live access separately.
   Mark any checks that did not run. Never treat static configuration as a
   successful MCP call.
