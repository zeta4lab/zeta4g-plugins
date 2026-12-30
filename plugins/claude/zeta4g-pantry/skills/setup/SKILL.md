---
name: setup
description: Preview or apply a Claude Code Pantry checkout registration, personal skill link or personal autosave preference.
---

# Set up Pantry in Claude Code

Reply in the user's language. Use the installed `hooks/manage.py` under the
single enabled user plugin's `installPath` in `claude plugin list --json`.
Check the plugin ID and version privately. A folder marketplace may load
skills directly from source. Use the installed copy for setup in that case.
Replace HELPER below with its verified absolute path.
Never run setup from the checkout. Keep credentials, transcripts and
user settings private. Never enable hooks, create sessions, register another
checkout or change a connection as a side effect.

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
the same pairs. Explain that a matching development checkout sends its
owner and repository name to GitHub for verification before registration is
known. Only the owner can check the approval box and select **Save personal
workspaces**. Saving replaces the list. **Clear personal workspaces** stops
this route. A change affects the next check. Reopen the page to make any
other change. Never submit a browser decision from a tool.

A verified repository in an approved account folder can connect on its
first development request. If no link exists, the hook can request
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

## Register one checkout

From the selected Git checkout use the user's project, label and device alias.
Preview before writing. Local checkpoints need no server. Titles are manual
unless the user requests `--auto-title` (or later toggles them with
`manage.py titles --auto [--preserve] --apply`). Default `replace` mode can
overwrite existing titles and later edits. Use `--preserve` to keep both or
`--replace` to switch back. Explicit `protect` requests apply in either mode.
A linked worktree already
follows its registered main checkout. Register it with `--worktree-of` and the
approved main checkout only when the user wants different settings there.

```sh
python3 -I -B "HELPER" setup --project alpha --label Example --device workstation --memory-scope local
```

For remote memory verify the one user-scoped `my-zeta4g` connection in
`/mcp`. Use the user's HTTPS OAuth endpoint, approved bearer environment
reference or private local stdio bridge. Specify the approved
`--memory-scope personal` or `--memory-scope shared`. Keep `--mode read`
unless the user authorizes `--mode write`. Registered personal write checkouts
enable personal autosave by default (opt out with `autosave --disable --apply`
or via the account settings page).

For an existing user OAuth connection, keep the login and configuration
intact. Never re-add the server or copy tokens. The HTTPS `/oauth/mcp`
definition supports a static `oauth.clientId`, `oauth.callbackPort` and
the optional `X-Zeta4G-Memory-Consent: read-write` discovery hint. A hint
does not authorize writing. If the helper rejects a configuration, stop
and diagnose it privately. Do not remove options or change scopes to retry.

Use this preview when the user requests personal memory and automatic titles.

```sh
python3 -I -B "HELPER" setup --project alpha --label Example --device claude-workstation --memory-scope personal --mode read --auto-title
```

Explain the private policy change at `~/.config/zeta4g-pantry/claude-policy.json`.
A separate Claude profile uses `$CLAUDE_CONFIG_DIR/zeta4g-pantry/claude-policy.json`.
After the first registration, the hooks deny `my-zeta4g` access from
unregistered and local-only paths. Review the intended checkout with the user.
After approval repeat the same command with `--apply`. Review the eight
commands in `/hooks` and run doctor in a new session. Do not copy credentials
or a session from another installation.

Once registered, recognized development requests route to handoff automatically.
An existing global link remains valid. Never install a second prompt hook or
run another optimizer. An already registered checkout needs no extra setup.

## Link the optional personal skill

This is a separate, device-wide action for a user-scope installation.
Run only this section when the user asks for the global link.

```sh
python3 -I -B "HELPER" setup-global
```

Preview the change to `skills/pantry/SKILL.md` under the user's Claude
configuration directory. After approval repeat with `--apply`. Use
`--restore` in both steps only when asked to remove this exact linked entry.
Leave custom skills untouched. Reload the plugin and check doctor. The entry
follows compatible upgrades without copying a version, hooks or credentials.

## Account-wide personal autosave

Explain that a personal autosave may include PRs, commits, branches and
absolute paths to task files, including credential file names. Labels may
reveal a device username. File contents and secrets stay out of references.

On the owner's request, use the installed helper in a registered version 2
personal write checkout or an approved personal workspace with native OAuth. Display the settings link locally.

```sh
python3 -I -B "HELPER" autosave --account
```

The command only shows the link. The owner checks the expected service and
issuer, signs in and saves the decision in a browser. It covers both clients
on every device for current and future registered personal write projects,
except the listed project IDs. The same page can revoke it. Never submit the
form for the owner or infer approval from a prompt. No new OAuth grant,
local enable command, session copy or blanket tool permission is needed
for an already configured client. Installation, hook trust, login and safe
workspace checks remain local. Do not register unknown paths.

Use `memory_projects` only when authorized. Verify personal mode, the exact
write row with no pending consent, the current agent, enabled account policy
and `autosave=true` for the project. A setup or connection test stays read-only.
An explicit account decision supersedes older local grants. To block inheritance
here, preview `autosave --disable`. To clear the local override, preview
`autosave --inherit`. Add `--both` for both default profiles and `--apply` only
after review. Keep pending receipts intact.

## Optional checkout-only approval

Use only on the owner's request, from the intended registered checkout.
Confirm version 2 personal write access, one active plugin and trusted
hooks. Check the existing user connection and current project privately.
Confirm the same owner, project, HTTPS OAuth endpoint and distinct device
aliases for both default clients. To cover both in **one** approval run

```sh
python3 -I -B "HELPER" autosave --enable --both
```

Omit `--both` for this client alone. Explain the selected checkout, project,
clients and personal audience. The standing approval covers the necessary
native checks, optional session start, one de-identified decision, fix,
finding, procedure or handoff after verified development, and readback.
It excludes shared writes, raw material and session closure. Check any
stricter instructions with the owner before enabling. Never change such
instructions, hook trust or tool permissions implicitly.

Only after this approval repeat the same command with `--apply`. Check
`personal_autosave` with doctor in each selected client. The preference
starts on the next recognized development prompt. It survives compatible
plugin upgrades. To revoke, preview `autosave --disable` with the same
client selection and apply on request. Preserve outstanding receipts.

## Automatic approval of record updates

When the owner asks to stop the question before each `memory_update`, run this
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

## Optional local handoff

Cross-client recall is off by default. If requested, preview
`python3 -I -B "HELPER" recall --enable` in the registered personal checkout.
Explain that this shares just the unfinished goal and next step with other
installed clients in the same private profile, checkout, project and server.
After approval add `--apply`. Check `cross_client_recall` with `doctor --json`.
Use `recall --disable --apply` to stop sharing and clear the local previews.
This choice is independent of autosave and never grants memory access.
