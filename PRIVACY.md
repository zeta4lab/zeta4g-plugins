# Privacy

Remote memory requires your own Zeta4G installation. Pantry supplies no
hosted service or telemetry. You choose the local bridge or HTTPS endpoint,
project, identity and access mode. The separate Base registration and renewal
process is described in the [Homebrew guide](docs/codex/homebrew.md).

Each CLI processes prompts and task-relevant files under its own data handling
settings. The prompt hook examines a short prefix for task classification.
The plugin does not read transcripts. It stores session identifiers, filtered
Git metadata, checkpoint summaries, verification flags, memory IDs, title
ownership hashes and hashes of save requests under the host's private plugin
data directory. Pending saves retain the original session and any returned
record ID. They store no copy of the submitted memory body. A reviewed
checkpoint can still contain the same information in its own summary. Do not put
private information in branch names, filenames, task titles or summaries.
Filters cannot detect every secret.

Local snapshots can survive a crash. Automatic write sessions prune completed
records on later starts after seven days when closure is confirmed. They can
retain title ownership metadata. Manual, read-only, unresolved and unclosed
records can remain until you clear plugin data. Review unresolved work before
removal. Uninstalling does not erase server records.

One owner can use personal records across clients signed into the same
account for the same project. A device alias identifies the writer. It
does not isolate users. Shared records may reach other readers across
authorized projects. Obtain separate approval for each audience.

In version 2, local mode keeps checkpoints without MCP. Both networked
modes require fresh grants each turn. The checkpoint stores a fixed mode
label and hashes of eligible projects and recent candidate project/ID pairs.
It omits preview prose. Previews can omit scope or include other scopes.
The host receives replies before PostToolUse runs. The hook cannot redact a
reply. Use only active records whose origin, ID and scope were verified.

## Optional account repository checks

[Account registration](docs/account-repositories.md) starts off. Device setup
saves approved parent folders, exclusions, GitHub owner names, the location of
the GitHub CLI, the client alias and a connection fingerprint alongside the
private policy. A repository preview or eligible development prompt sends
the owner and repository name to GitHub through the local CLI. This can
happen before the account has a match. The check compares recent commit
IDs locally. It does not upload local commit IDs, files or prompts.

The owner's browser submits numeric owner and repository IDs and a project
ID for encrypted account storage. On discovery, the host sends a deterministic
fingerprint of one numeric pair to its existing Zeta4G service. The result
can include the project and an opaque binding used for subsequent calls.
Fingerprints can be guessed and should be kept private. Under
`repository-sessions` beside the policy, the hook keeps private thread
state including turn IDs, a prompt fingerprint, a common commit, plugin data
location, project and lookup identifiers. Entries can persist after removal.
Disabling discovery stops future use. It leaves local history and existing
registrations on the server intact. Remove account entries in the browser.

## Optional personal autosave

[Personal autosave](docs/personal-autosave.md) is off by default. For a
covered task, the hook checks the prompt locally for opt-outs. It retains
a normalized request hash and hashes of recent verified record bodies in
the private thread checkpoint. The host processes the chosen summary as
a checkpoint argument and as a native memory tool input. Its own history
and privacy controls apply. No transcript is opened by Pantry.

A registered personal OAuth write checkout uses native `memory_projects` on
a development prompt to check account consent. Account-linked checkouts
supply their verified binding. Explicit entries use no arguments.
The account settings link opens the owner's existing sign-in service.
The server keeps the decision and project exclusions. It checks the current
approval revision for an automatic save and records scoped fingerprints
for duplicate detection and read-only receipt recovery. A second device
can send its summary before learning that it matches an existing record.
Both devices verify the original record and its session link. The local
thread may retain the approval revision and receipt metadata. The revision
grants no access on its own.

The two default profiles share `~/.config/zeta4g-pantry/autosave/`. A custom
Claude profile stores this directory beside its own policy. A checkout
receipt contains the selected policy names, registration fingerprints and
approval identifiers or a checkout opt-out. A marker keyed by the endpoint
hash prevents fallback to a checkout grant after an account decision.
The project directory holds hashed duplicate keys,
random claim fingerprints, timestamps and states. It stores no summary,
session ID or OAuth credential. Treat fingerprints as private because an
observer can test guesses against them. The helper reads both registration
entries only when reviewing or enabling `--both`. Each client checks its
own active connection before making calls.

Disabling autosave revokes future automatic grants. It leaves the duplicate
history and any unresolved receipt intact. These files survive a plugin
upgrade or uninstall. Reconcile uncertain writes before clearing the local
history. Clearing it can allow a later checkout-only duplicate. It leaves
remote memories and account settings in place.

## Codex

Setup saves checkout paths, aliases, project grants, connection details and
optional executable paths in `~/.config/zeta4g-pantry/policy.json`. The
local bridge subject contributes a hash to the checkpoint directory name.
It is never copied into the checkpoint. Use a separate device alias for each
remote identity. The doctor and status skills inspect local state by default.
Optional server diagnostics report the exit status of local Zeta4G commands.

Optional global setup creates or migrates `~/.agents/skills/pantry/SKILL.md`.
Migration keeps a private copy of the prior file as `.before-delegation`.
The entry contains local fingerprints for detecting edits. Session startup
and doctor check compatibility locally without copying skill text into
checkpoints. Duplicate prompt delivery is detected with the last guided
turn ID. Removing the plugin leaves the global skill and any backup in place.

## Claude Code

The default profile uses a separate checkout policy at
`~/.config/zeta4g-pantry/claude-policy.json`. It holds the approved checkout,
aliases, access and scope, optional title preference and selected connection
details. For a bridge these include a private policy path and hashes of the
server definition and subject. The hook checks the user MCP definition in
`~/.claude.json` for networked access. Claude Code handles authentication.
For a preconfigured OAuth connection, the policy stores the endpoint and
a fingerprint of the supported server definition. Pantry leaves the original
client ID, callback port and consent header in the Claude profile. It never
copies those options into a checkpoint or opens the OAuth credential store.

The personal entry lives in `~/.claude/skills/pantry/SKILL.md` and survives
plugin removal. The session checkpoint under `CLAUDE_PLUGIN_DATA` tracks up
to 32 recent prompt IDs and hashes of outstanding tool calls to prevent
replay. Claude Code can remove plugin data on uninstall. Resolve outstanding
writes first and use `--keep-data` if you need to retain local checkpoints.
See the [Claude Code guide](docs/claude/README.md) for details.

## Server records

The selected Zeta4G service receives project-scoped queries and approved
memory content. Automatic sessions additionally exchange identifiers and a
generic outcome. Session metadata may be visible to project members. Personal
memories are isolated by server identity. Use separate subjects and grants
for separate users. Ask your server operator about retention and deletion.
