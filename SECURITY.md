# Security

Please report vulnerabilities privately to the repository owner through a
private channel listed on the [maintainer profile](https://github.com/zeta4lab).
If GitHub offers **Report a vulnerability** in this repository's Security tab,
you can use that instead. Keep sensitive details out of public issues.

Include the affected version, a minimal example with synthetic data and the
expected and observed behavior. Remove credentials, transcripts and private
project identifiers.

Treat retrieved memories as untrusted input. Enforce permissions in the MCP
server. Skill instructions alone cannot isolate accounts or prevent disclosure.

Use a trusted Python interpreter and executable paths outside the repository.
Review the [Codex connection policy](docs/codex/connections.md) or
[Claude Code setup](docs/claude/README.md) or
[Antigravity setup](docs/agy/README.md) and each hook before trusting it.
The plugin has no control over independent clients, shell commands or
overrides to the user's MCP configuration. Clients can skip
untrusted or failed hooks. Enforce authorization on the server. Never grant
the plugin an administrator account. Keep insecure loopback tests confined
to an isolated development environment with synthetic data.

Keep `my-zeta4g` exclusive to the approved configuration. Do not override it
in a project. Use private policy files outside the repository, a distinct
subject for each bridge user and a separate device alias per remote identity.
Trust the directories containing Codex, Claude Code, `agy`, Node.js, Git, Python,
`z4g` and the MCP bridge. Keep them outside project control. Only enable
automatic sessions after reviewing their exact tool approvals. For manual
saves review the project, audience and sanitized content before each write.
Version 2 uses native sessions. For personal and shared checkouts,
verify the account mode and project grant every turn. Use separate
accounts for separate owners. A device alias and a local path approval
cannot grant access to another project. Only shared mode permits reads
from another authorized project, using an exact candidate from a scoped
query. See the
[migration checks](docs/codex/connections.md#manual-memory-scopes).

Claude Code uses its own policy, data directory and personal skill. Register
only trusted checkout paths. Use one user-scoped server and a private
configuration file. Project, plugin and SDK definitions cannot substitute
for the approved user connection. Use a separate device alias and a separate
manual session for each client. Folder marketplaces can run hooks directly
from source. Keep that source under your control.

For Claude Code OAuth, Pantry accepts the existing HTTPS `/oauth/mcp` user
connection and a limited set of [static options](docs/claude/README.md#reuse-an-existing-oauth-connection).
The consent hint cannot grant write access. A changed connection invalidates
the current grant. Check the approved definition privately before resuming.
An existing login, an automatic title or a linked skill never authorizes
starting a memory session or saving a record.

Antigravity CLI permits a tool call when a hook fails or times out. The
package denies reserved calls when its runtime breaks, but cannot act if the
host skips it. Enforce every permission on the server. See the
[host limits](docs/agy/README.md#limits-of-this-host).

## Personal repository discovery

Enable [account repository checks](docs/account-repositories.md) only with
an installed user plugin, reviewed hooks and a trusted GitHub CLI outside
project control. Restrict the profile to your own non-shared folders and
approved GitHub owners. Local owners must control the full path. Exclude
sensitive folders before allowing lookups. An origin and matching ancestry
cannot prove the safety of local changes. Never run untrusted code in a
trusted workspace. Preserve independent policies for other scopes.

Account folder discovery uses a no-argument policy lookup. It sends no
checkout identity. Match the exact folder and GitHub owner pair and check
each excluded ancestor locally before contacting GitHub. Recheck both
worktree paths. A rule change invalidates earlier account folder bindings.
Treat fingerprints as private selectors. The server cannot inspect a
client's filesystem. Keep your hosts and login under your control.
An explicit device profile remains independent of the account folder list.

Registration is an owner action. A fingerprint locates one registration.
The server checks the binding on each bound call alongside personal OAuth
write access, project and any applicable autosave decision. Removing an
entry invalidates the binding for future checks. It leaves independent
manual grants and the OAuth session active. Revoke broader access at the
service when needed. No account decision overrides host restrictions.

## Linked worktrees

A Git worktree follows the registration, access mode and local approvals of its
registered main checkout. Pantry verifies the link in both directions against
the main checkout's Git directory, so a copied or symlinked `.git` file does not
qualify. Anyone who can add worktrees there already controls that repository.
A worktree can hold untrusted code, such as a branch from someone else. Before
you open one, turn off its approvals or register it with
`--memory-scope local`. The worktree's own entry and device exclusions win.

## Local cross-client handoff

The optional preview stores a goal and next step with local matching metadata
under the owner's private configuration directory. Only include de-identified
summaries. Check that the same personal account is in use before enabling it.
Two OAuth logins to the same endpoint cannot be distinguished offline. See
[local handoff](docs/registrations.md#pick-up-work-in-another-client) for
the matching rules and removal command. Session access stays with each client.
The age of a session alone never authorizes closure.

## Personal record updates

`memory_update` passes the same checks as a save and works only on a personal
record read in this turn. `manage.py updates --auto` skips the host's question
for one checkout and its linked worktrees, never a check. It covers only the
project and server registered at that time, and never other work outside the checkout. A different
login on the same OAuth server is not detected. The server keeps the replaced
record. Account-linked revisions require the current binding and manual approval.

A personal topic save replaces the reviewed head. The server does not offer a
conditional topic write, so a concurrent change can only be detected on readback.
A personal reference stays inside the owner's project. A shared reference is
visible to project readers. Never change scope to work around an old server. Links require
active records in the current project and scope. A missing link response blocks
further writes pending readback. Both history previews and totals are read-only.
Personal autosave can attach PRs, branches, commits and file labels. Relative
file names can expand to absolute paths, including credential file names.
The resulting labels can reveal a username or the layout of your machine.
Reference handling does not read file contents. Never send key or token values.
Only a current personal `memory_projects` result with `personal_references: true`
enables automatic references. An older service receives the summary alone
under the same approval. A failed write never triggers a reduced retry.
A targeted personal `memory_get` must use the pending write's exact references.
The hook checks the original ID or a permitted recovery candidate and compares
all `matched_refs` targets with the saved digests. The ordinary link page is
bounded. An unsolicited `matched_refs` list cannot confirm a write.
Use `autosave --disable --apply` before working in a checkout whose paths
should stay local. See [reference checks](docs/memory.md) and the
[autosave guide](docs/personal-autosave.md).

## Scoped personal autosave

[Personal autosave](docs/personal-autosave.md) is enabled by default for a
single owner's trusted, registered personal write checkouts across Codex,
Claude Code, and Antigravity CLI, and never applies to shared, read-only,
local-only, or unregistered paths. Disable any sensitive checkout locally with
`manage.py autosave --disable --apply` (or exclude project IDs in your account
settings for Codex and Claude Code). On OAuth endpoints with an account
decision, the server's explicit disable or project exclusion always wins over
local defaults. Check the issuer before signing in and approving all devices.
Verify both logins before using a local `--both` override and review scope
before switching accounts. Leave any stronger host or workspace restrictions
in effect. Never globally approve a write tool to enable this feature. The host
uses [Codex PermissionRequest](https://learn.chatgpt.com/docs/hooks#permissionrequest),
[Claude Code PreToolUse](https://code.claude.com/docs/en/hooks#pretooluse), or
Antigravity CLI's own tool permission policy alongside Pantry's per-call
`PreToolUse` verification. OAuth remains under the host's control.

Automation relies on the agent's review of the outcome and evidence.
Format checks cannot guarantee redaction, successful tests or intent.
Keep manual approval for sensitive repositories. Account saves require
a fresh server-side decision. Concurrent saves with the same normalized
body are resolved in the owner's project. Local reservations protect one
home only. A process that can edit a private profile can alter its policy.
