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

## Account repository registration

Use this path when the owner wants personal GitHub repositories to follow
their account. Keep ordinary checkout setup for local, shared, read-only or
non-OAuth work. A global shortcut alone grants no workspace trust.

Use the absolute path of this installed user plugin's `hooks/manage.py` for
HELPER. Check the existing user OAuth connection first. Preview one device
profile per client. Choose a distinct device alias and a trusted GitHub CLI
outside project control. The user selects personal-only parent folders and
GitHub owners. Never infer trust from a remote, other registrations or a
company folder. Repeat the folder and owner flags as needed. Use
`--exclude-root ABSOLUTE_PATH` for subtrees that must remain outside discovery.

```sh
python3 -I -B "HELPER" setup-global --personal-root "ABSOLUTE_PARENT" --github-owner "OWNER" --device "ALIAS" --gh "ABSOLUTE_GH"
```

Explain the proposed private policy, global path checks and GitHub metadata
lookup. Apply the reviewed settings with `--apply` only when authorized.
Review changed hooks separately. Keep OAuth and existing explicit checkout
choices intact. To stop future discovery here, preview `setup-global
--disable-repositories` before applying it.

Once per repository, from a verified checkout, use the following with the
owner's exact existing personal project ID. This contacts GitHub and prints
a registration line and a sign-in link. It does not register anything.

```sh
python3 -I -B "HELPER" repository --project "PROJECT"
```

Show the owner the verified identifiers and project privately. Only the owner
may sign in, paste the line, confirm personal use and press **Register repository**.
Removal is on the same page. Never submit an account decision from a tool.
Automatic saving uses the independent account choice. Another machine only
needs the device profile above, approved hooks and existing logins.
Do not create a duplicate checkout entry after a successful registration.


## Register one checkout

From the selected Git checkout use the user's project, label and device alias.
Preview before writing. Local checkpoints need no server. Titles are manual
unless the user requests `--auto-title`. A linked worktree also needs
`--worktree-of` with the approved main checkout.

```sh
python3 -I -B "HELPER" setup --project alpha --label Example --device workstation --memory-scope local
```

For remote memory verify the one user-scoped `my-zeta4g` connection in
`/mcp`. Use the user's HTTPS OAuth endpoint, approved bearer environment
reference or private local stdio bridge. Specify the approved
`--memory-scope personal` or `--memory-scope shared`. Keep `--mode read`
unless the user authorizes `--mode write`. Write access alone leaves personal autosave off.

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
