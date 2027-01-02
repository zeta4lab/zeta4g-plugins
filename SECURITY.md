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
`z4g` and the MCP bridge. Keep them outside project control. Leave
`automatic_sessions` off. Use the host's usual MCP permissions. For manual
saves review the project, audience and sanitized content before each write.
Work sessions belong to the CLI sender. For personal and shared checkouts,
verify the account mode and project grant with `memory_brief` every turn. Use separate
accounts for separate owners. A device alias and a local path approval
cannot grant access to another project. Only shared mode permits reads
from another authorized project, using an exact candidate from a scoped
query. See the
[migration checks](docs/codex/connections.md#manual-memory-scopes).

Claude Code uses its own policy, data directory and personal skill. Register
only trusted checkout paths. Use one user-scoped server and a private
configuration file. Project, plugin and SDK definitions cannot substitute
for the approved user connection. Use a separate device alias and a separate
session for each client. Folder marketplaces can run hooks directly
from source. Keep that source under your control.

For Claude Code OAuth, Pantry accepts the existing HTTPS `/oauth/mcp` user
connection and a limited set of [static options](docs/claude/README.md#reuse-an-existing-oauth-connection).
The consent hint cannot grant write access. A changed connection invalidates
the current grant. Check the approved definition privately before resuming.
An existing login, an automatic title or a linked skill never authorizes
starting a memory session or saving a record.

Antigravity CLI can allow a tool call after a host timeout. The packaged
MCP guard cuts off its own check at eight seconds so it can deny a reserved
call before the ten-second host deadline. A skipped hook cannot enforce a
decision. Enforce every permission on the server. See the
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
Only the background sender closes an eligible work session.

For [goal changes](docs/personal-autosave.md#continuing-in-a-new-conversation)
in account-registered projects, a native message selects a prepared
continuation. Fresh personal access and project briefs must match the
checkout and binding. Only the sender's confirmed close supplies the source
session ID. Never take a goal from a model summary, file or the latest
brief. The quoted request and notes confer no additional authority. Keep
the original permissions and ask the user to resolve missing context.


## Personal record updates

`memory_revise` with `action=edit` passes the same checks as a save and works only on a personal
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
For a pending personal save with references, use the exact original list in
`memory_get` with `ids=[returned_id]`. Verify the ID, the original session link
if present and all of `items[0].matched_refs`. Manual and shared knowledge
without a work key stays independent. Never replay an unconfirmed older
write through a renamed operation or supply a missing basis.
Ordinary link previews are bounded. See [reference checks](docs/memory.md).

## Work records

**Treat all text in an eligible project as potentially persistent.**
This includes original prompts, commands, results, model replies, reports,
paths and Git references. Only known values registered in the target
project and their JSON spellings are masked. Keep sensitive repositories
outside collection. Use “do not save” or “local only” for an individual
request, `manage.py autosave --disable --apply` for the checkout, or turn
off account autosave or exclude the project. Read the [retention and
delivery rules](docs/personal-autosave.md).

The detached sender needs the owner's separate `zeta4g-cli` OAuth connection.
Limit its `records` permission to the intended agents and restrict `secrets`
to the needed projects. Keep these permissions away from model connections.
Before reading a transcript the sender checks the original local registration,
endpoint and project. It uses `z4g memory brief --stdin` to check the account
repository binding and write policy before any masking or work command.
This check also applies when the host (including agy) reports `unset`. A matching URL and project name alone
cannot identify a user. Delivery waits when identity cannot be proven.

The sender uses `z4g memory secret list` and `secret exec` to give the
isolated masking helper the registered values. Never provide a login file
to a model. Shell and file guards catch accidental access. If their check
fails, ordinary tools can run. Reserved memory calls have a separate denial
path. Check the host's live hook state on each device. In Codex, review
and trust all ten commands again after changes, including the Bash guard.
Never copy hook trust settings between installations.

The queue is private to the operating system user and unencrypted. Trust
the account, plugin, CLI and directories involved. Keep the queue out of
shared homes, repositories and uncontrolled backups. Use the official CLI
to manage login. Do not copy tokens or hand-edit the queue to redirect work.
No delivery or report authorizes a direct MCP write. Keep host approval,
scope checks and readback for manual operations.
