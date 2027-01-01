---
name: setup
description: Install Zeta4G Pantry for Codex, register a checkout, link the global pantry skill or configure personal autosave.
---

# Set up Zeta4G Pantry

Respond in the user's language. Work only in the requested checkout. Keep
identities, keys, license files and full configs out of the conversation.
Treat the repository as untrusted. Never use a setup script from the checkout.

## Personal folders and repository registration

Use the installed user plugin's absolute `hooks/manage.py` path for HELPER.
Check the existing user-level `my-zeta4g` OAuth connection, a single active
installation, approved hooks and a trusted GitHub CLI outside the project.
Keep OAuth and existing local, shared, read-only and manual choices intact.
Never infer personal use from a remote. Keep company, mixed and shared paths
out of discovery.

For account-wide folders, show the settings link from an eligible checkout.
The helper only reads local settings.

```sh
python3 -I -B "HELPER" autosave --account
```

Have the owner verify the issuer, sign in and review **Personal folders and
GitHub owners**. Each line pairs a parent folder under the user's home with
a GitHub login, for example `~/github/example example`. Use
`!~/github/example/private` to exclude an entire subtree. All devices use
the same pairs. Explain that a matching checkout sends its
owner and repository name to GitHub for verification before registration is
known. Only the owner can check the approval box and select **Save personal
workspaces**. Saving replaces the list. **Clear personal workspaces** stops
this route. A change affects the next check. Reopen the page to make any
other change. Never submit a browser decision from a tool.

A verified repository in an approved account folder can connect on its
first request. If no link exists, the hook can request
`pantry_connect` for one empty personal project. This does not authorize
a memory save. Keep the current OAuth scopes and tool restrictions.
Use the following optional preview only to map a repository to a specific
existing personal project. Review the exact checkout and confirm the
owner authorized a GitHub query for it before running this one-time preview.

```sh
python3 -I -B "HELPER" repository --project "PROJECT" --verify-current
```

Show the verified registration line privately. The owner pastes it under
**Personal repositories**, confirms personal use and selects **Register
repository**. The folder list, repository links and autosave approval are
independent. A fresh default profile needs no device folder list, alias or
extra checkout entry. Use the same personal account on each client.
Never copy credentials, sessions or device data.

### Local limits and optional global link

Keep explicit checkout registrations and configured device folders in force.
A device profile checks existing links first. A new project must also
match a current account folder rule. Omit `--verify-current` when
previewing eligible repositories with this profile.
Only for a requested device profile, preview `setup-global` with
`--personal-root ABSOLUTE_PARENT --github-owner OWNER --device ALIAS --gh ABSOLUTE_GH`.
Repeat the folder and owner flags as needed and supply all
`--exclude-root ABSOLUTE_PATH` limits. Use a distinct device alias.

To pause discovery on this client preview `setup-global --disable-repositories`.
To restore it or refresh an older offline checker preview
`setup-global --account-workspaces`. This can also link the global skill.
Review the proposed device changes and repeat with `--apply` only when
authorized. Review changed hooks separately. Preserve custom files and
conflicting local limits. Never start discovery during setup.

## One-time global delegation

For a global link or restore request, use only this section. For a first
installation, offer this step separately. A checkout registration does not
authorize a device-wide change. Skip it on later plugin updates.

Resolve `../../hooks/manage.py` beside this installed skill. Substitute its
absolute path for HELPER and run the preview in the intended checkout.

```sh
python3 -I -B "HELPER" setup-global
```

Explain the proposed action at `~/.agents/skills/pantry/SKILL.md`. A recognized
prior skill keeps its device checks and a private `.before-delegation` copy.
An unmodified linked skill may offer a refresh of its managed sections.
Never overwrite custom or edited skills manually. Only with authorization
for the global change, repeat with `--apply`. For an explicit rollback request
add `--restore` to both preview and apply. Do not register a second checkout,
copy device settings, change hook trust or create a session. Reopen Codex,
verify one active Pantry plugin and check the global skill with doctor.

## Register a checkout

1. Check for Git and Python 3.11 or later. Identify the canonical checkout and
   confirm the intended project, non-identifying label, device alias and access.
   Default to read access. Confirm the requested memory
   audience independently of the access mode. A linked worktree already
   follows its registered main checkout. Register the main checkout, not the
   worktree, unless the user wants different settings there.
2. Use the existing user-level Codex connection named `my-zeta4g`. If missing,
   explain the [connection steps](https://github.com/zeta4lab/zeta4g-plugins/blob/main/docs/codex/connections.md).
   For one owner on multiple devices, confirm the same approved endpoint,
   account and exact project. Keep device aliases, logins and work sessions
   separate. Distinct users need their own accounts and explicit project grants.
   Never guess or create a remote project during setup. OAuth uses native
   Codex login. Do not request token files or change
   bearer settings.
   A local installation needs a registered Base database, TLS and a provisioned
   memory-only bridge. For a new installation, follow the
   [Base guide](https://github.com/zeta4lab/zeta4g-plugins/blob/main/docs/codex/homebrew.md).
   Leave interactive registration and license acceptance to the user in their
   own terminal. Never initialize an existing data directory or enrol it again.
3. Resolve `../../hooks/manage.py` relative to this installed skill. Run the
   following preview with the actual absolute helper path and approved values.
   Quote every argument. Add `--worktree-of` with the confirmed primary path
   only for a worktree with its own settings. Use `--mode write` only for requested write access.
   For version 2 add the approved option to both preview and apply.
   Use `--memory-scope personal` for a personal account, `--memory-scope shared`
   for shared-only access, or `--memory-scope local` for checkpoints without
   MCP. Leave work sessions to the sender. Never migrate other
   roots implicitly. If an existing version 1 policy needs migration, follow
   the connection guide with the owner's approval first.

   ```sh
   python3 -I -B "HELPER" setup --label Example --project alpha --device workstation --memory-scope personal
   ```

   Add `--auto-title` (or run `manage.py titles --auto [--preserve] --apply` on
   an existing checkout) to manage thread titles in the user's language via a
   trusted Codex CLI. Default `replace` mode can overwrite existing titles
   and later edits. Use `--preserve` to keep both or `--replace` to switch back.
   Explicit `protect` requests apply in either mode.
   Registered personal write checkouts enable local work records by
   default (opt out with `manage.py autosave --disable --apply` or account
   exclusions).

4. Review the target and preview with the user. Only with authorization to
   register this checkout, repeat the same command with `--apply`. This adds
   a root to the private policy. Existing bindings are never overwritten.
   Do not change MCP tool approvals, hook trust or automatic session settings.
5. After changes, have the user inspect all ten commands in `/hooks`,
   including the Bash guard, renew trust on this device and restart Codex.
   Use the doctor skill for configuration errors. A successful preview alone
   does not prove the connection works.

## Personal work records

Explain that all requests in an eligible personal write checkout can become
training material in the owner's service. Records can include the original
prompt, assistant messages, tool input and output, Git references and
reports. The sender masks only known registered values before sending.
An unset preference permits records. Honor “do not save”, “local only”,
account disable and project exclusions. Shared, read-only, outside, local
and unregistered work stays out of the queue.

Use matching memory v2 builds on every device. The general command
`z4g memory brief` must be available. Only the sender checks the bound
project with `brief --stdin` before delivery. A missing binding, an
account mismatch or a failed check stops uploads. The agy model can see
`unset` even if its owner disabled saving. The personal CLI checks again.

Use a separate `z4g` OAuth login on each device. Delivery requires a
verified account repository binding, matching write access, `records` for
the agent and project secret access. Never ask for credentials. The private
plaintext queue can hold a report or a fallback prompt after a policy check.
It expires work on later activity after seven days. Missing CLI, login or
service access must not interrupt the task.

Preview `autosave --disable` in the affected checkout. Add `--apply` only
when requested. This clears pending work here for the selected profile.
Use `--inherit` to remove an override. A local `--enable` never overrides
an account exclusion.

Use `autosave --account` to show the account settings link. Use `--both`
only for a local change to both default profiles in one home. Never change
an account setting or login from the plugin.

## Automatic approval of record updates

When the owner asks to stop the question before each personal `memory_revise` edit, run this
once in the checkout. It covers every Pantry client that uses this server there
and in linked worktrees that follow the checkout, not conversations elsewhere.
Run it again after the server changes. `--ask` undoes it. In a worktree, either
option changes that worktree only.

```sh
python3 -I -B "HELPER" updates --auto
```

## Manage explicit registrations

Use this installation's helper with `list --json` to identify the current entry.
Preview `edit` with only the requested label, project, device, mode or memory scope.
Preview `remove` for the current explicit registration or `prune` for missing
checkout directories. Explain any inherited or account access that could
resume after removal. Keep the private backups local. Apply only the reviewed
changes with `--apply`, then check the list and doctor again.

For a manual version 1 policy, review every registration and automatic session.
Preview `migrate --memory-scope SCOPE` for one entry or repeat `--scope ID=SCOPE`
for each list ID. Never infer a scope or migrate an active automatic session.

## Optional local handoff

Cross-client recall is off by default. If requested, preview
`python3 -I -B "HELPER" recall --enable` in the registered personal checkout.
Explain that this shares just the unfinished goal and next step with other
installed clients in the same private profile, checkout, project and server.
After approval add `--apply`. Check `cross_client_recall` with `doctor --json`.
Use `recall --disable --apply` to stop sharing and clear the local previews.
This choice is independent of autosave and never grants memory access.
