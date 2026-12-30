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

## Personal folders and repository checks

[Account folders](docs/account-repositories.md) start empty. The owner
submits home-relative folder and GitHub owner pairs and optional excluded
subfolders in the browser. The authorization server stores the list in a
separate encrypted account record. Its authenticated settings page can
display the list. The MCP service and client receive revision-specific
fingerprints. They can reveal likely values by guessing. Keep them private.

A reviewed user installation with a matching personal OAuth connection
can request the account policy on a development prompt in a candidate
checkout. The request has no arguments and can occur before a folder is
known to match. No project, repository or folder is sent in this request.
After a local match, or when explicitly verifying a checkout for registration,
the GitHub CLI sends the owner and repository name to GitHub. This happens
before Pantry knows if the account has a matching repository. The hook
compares recent commit IDs locally. It does not upload local commits,
files or prompts to GitHub.

An optional manual registration stores numeric GitHub owner and repository
IDs and the chosen project ID in encrypted account settings. Removing one
retains its fingerprint to prevent automatic reconnection. The hook sends a
fingerprint of the numeric pair and, for account folders, the matching rule
fingerprint. For an unlinked repository in an approved folder, the first
development request can send both fingerprints to `pantry_connect`. The
server stores the repository fingerprint on an empty personal project
under the account namespace. Repeated requests reuse that project.
Changing folder rules invalidates the previous binding. It does not delete
projects or records. Creating a project grants no autosave consent.

Claude Code and agy can set a local task title before an account reply.
It uses fixed vocabulary. Codex can include a verified repository or project
label in a local thread title. Ask to keep a title to prevent replacement.

Default profiles share a private random device value in
`~/.config/zeta4g-pantry/device.json` for distinct client aliases. An existing
pinned alias takes precedence. Keep this file on the device. Under
`repository-sessions` beside it, the hook keeps private thread state
including turn IDs, a prompt fingerprint, policy selectors, a common commit,
the plugin data location, connection details and lookup identifiers. For
automatic titles this can include a fixed-vocabulary suggestion, a hash of
the title Pantry proposed and an explicit protection preference. A
completed session end discards the selection and keeps replay protection.
Interrupted records can persist. Explicit device profiles retain configured
folder limits, owners, exclusions, aliases, CLI paths and connection
fingerprints when paused. Remove account entries separately in the browser.
Existing logins and memories stay intact.

## Work from outside a checkout

An eligible prompt that names one registered personal project can supply a
title when automatic titles are enabled. The default `replace` policy can
overwrite a title you edited. Use `--preserve` to keep existing titles and
later edits. Titling alone leaves memory access unchanged.
Pantry stores the chosen project name under `~/.config/zeta4g-pantry/away/` with
the conversation ID as the file name. A later choice removes files older than 30
days.

## Local handoff between clients

[Cross-client recall](docs/registrations.md#pick-up-work-in-another-client)
is off by default. Enabling it for a checkout creates a private file under
`recall/` beside the registration files. It holds up to 16 unfinished goals
and next steps with client names, timestamps and matching hashes. The other
client can display up to two from the last seven days. Older entries are
ignored and removed on a later matching write. Use `recall --disable --apply`
in the checkout to clear the file. Use the same personal account across
clients. Offline checks cannot detect an OAuth account switch on one endpoint.

Registration edits also leave a private backup beside the policy. Keep the
backup protected like the policy itself. Removing a registration leaves
existing checkpoints, backups and server data in place.

## Personal record updates

An update sends the changed fields to Zeta4G, which keeps the replaced record.
Pantry stores only digests of the records it read. `updates --auto` stores the
checkout path, project name and a digest of the server connection locally until
`updates --ask`.

## Personal autosave and file references

[Personal autosave](docs/personal-autosave.md) is enabled by default for
eligible registered personal write checkouts. Shared, local and read-only
checkouts are excluded. Use `autosave --disable --apply` before working with
paths that should stay local. For a covered task, the hook checks the prompt
locally for opt-outs. It retains
a normalized request hash and hashes of recent verified record bodies in
the private thread checkpoint. The host processes the chosen summary as
a checkpoint argument and as a native memory tool input. Its own history
and privacy controls apply. No transcript is opened by Pantry.

The host and selected service can receive up to 16 [references](docs/memory.md)
per save. These can include PR numbers, branches, commit IDs and paths from
the checkpoint. Personal autosave can include both a relative label and its
absolute checkout path. Paths can reveal local usernames, directory names
and the location of authentication files. Reference handling never opens
those files or resolves symlinks. Keep file contents and secret values out of
the labels. Personal references stay in the owner's project. References
added to shared records are visible to project readers. To verify a pending
personal save or link, the client can send the same labels again in a read
of the original record. The check returns only targets attached to that ID.

If the service does not advertise personal reference support, autosave
sends just the approved summary under the same grant. Pantry reports any
omitted references after verifying the save. It never resends a failed
write with different fields.

A registered personal OAuth write checkout uses native `memory_projects` on
a development prompt to check account consent. Account-linked checkouts
supply their verified binding. Explicit entries use no arguments.
The account settings link opens the owner's existing sign-in service.
The server keeps the decision and project exclusions. It checks the current
approval revision for an automatic save and records scoped fingerprints
for duplicate detection and read-only receipt recovery. A second device
can send its summary before learning that it matches an existing record.
References on a duplicate can be added to the original personal record.
Both devices verify the original record and its session link. The local
thread may retain the approval revision and receipt metadata. The revision
grants no access on its own.

The default profiles share `~/.config/zeta4g-pantry/autosave/`. A custom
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

## Antigravity CLI

The checkout policy is `~/.config/zeta4g-pantry/agy-policy.json`. Checkpoints
are kept in `agy-sessions` beside it. They hold a hash of the current prompt,
step numbers and hashes of outstanding tool calls. The hook reads the
`my-zeta4g` definition in `~/.gemini/config/mcp_config.json` and any workspace
`.agents/mcp_config.json`. It stores the endpoint and a fingerprint. It never
opens a transcript or the sign-in store. Removing the plugin leaves both
places intact. See the [guide](docs/agy/README.md).

With automatic titles enabled, the first hook can save the project label
and a short task title in the CLI's local conversation list. If the hook
has no local title service details, it checks the conversation ID,
artifact directory and local file metadata. It can read and write the
matching title annotation under `~/.gemini/antigravity-cli/annotations/`.
The CLI does not identify the author. In `replace` mode, a title-only file
created and observed in the first two seconds can be replaced once. Use
`--preserve` to keep all existing titles. The hook keeps an ownership hash
in the checkpoint. Titling does not open a memory session.

## Server records

The selected Zeta4G service receives project-scoped queries and approved
memory content. Automatic sessions additionally exchange identifiers and a
generic outcome. Session metadata may be visible to project members. Personal
memories are isolated by server identity. Use separate subjects and grants
for separate users. Ask your server operator about retention and deletion.
