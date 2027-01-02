# Privacy

Remote memory requires your own Zeta4G installation. Pantry supplies no
hosted service or telemetry. You choose the local bridge or HTTPS endpoint,
project, identity and access mode. The separate Base registration and renewal
process is described in the [Homebrew guide](docs/codex/homebrew.md).

This development version changes what Pantry reads. In a registered
personal write checkout, every request can become a **work record**,
including questions, drafts and interrupted work. Collection is on by default
when the personal project and its policy have been verified. Your Zeta4G
service can retain the records as material for future training. This plugin
does not train a model or export a training set.

**To opt out**, say “do not save” for this request or “local only” to avoid
memory access. For a whole checkout, use the trusted plugin's
`manage.py autosave --disable --apply` in that checkout before starting work.
An account disable or project exclusion also stops collection. See
[work records and exclusions](docs/personal-autosave.md) before enabling a
sensitive repository.

The host handles its own prompts, files and transcript retention. Separately,
Pantry keeps local checkpoints with session IDs, filtered Git metadata,
task summaries, verification flags, memory IDs, title hashes and receipts
for direct memory writes. Local-only work can still have a checkpoint.
Avoid private details in titles, summaries, branch names and filenames.

Local snapshots can survive a crash. Checkpoints and title ownership metadata
can remain until you clear plugin data. The seven-day queue lifetime does
not limit checkpoint retention. Review unresolved work before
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
can request the account policy on a request in a candidate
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
request can send both fingerprints to `pantry_connect`. The
server stores the repository fingerprint on an empty personal project
under the account namespace. Repeated requests reuse that project.
Changing folder rules invalidates the previous binding. It does not delete
projects or records. Work records require a separate project and policy check.

Claude Code and agy can set a local task title before an account reply.
Codex can include a verified repository or project
label in a local thread title. Ask to keep a title to prevent replacement.

Default profiles share a private random device value in
`~/.config/zeta4g-pantry/device.json` for distinct client aliases. An existing
pinned alias takes precedence. Keep this file on the device. Under
`repository-sessions` beside it, the hook keeps private thread state
including turn IDs, a prompt fingerprint, policy selectors, a common commit,
the plugin data location, connection details and lookup identifiers. For
automatic titles this can include a title suggestion, a hash of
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

## Requested Q&A samples

The sample skill uses the current registered checkout and personal CLI login.
It checks one selected memory ID or approved relative path and SHA-256.
Only a missing sample allows reading that source. The installed helper uses
the project's existing secret masking access before returning evidence to
the host agent and before sending Q&A. Unknown values can remain visible.
An unavailable check stops sampling. No new permissions are requested.

The sample service stores Q&A, source ID or path and hash, project, owner,
agent, device, actual model ID, time and status. Rejection preserves a veto.
The agent can show a short preview after confirmation. Host conversations
and ordinary work records can include the tool inputs, masked evidence
and examples. Consider that exposure before requesting samples. Pantry
adds no separate provider call, local draft store or training job.

## Work records and local retention

- The hook takes request and stop markers. A separate sender can read the
  host's transcript for the identified session, including earlier lines needed
  to find the active branch. It sends the matched request and main agent's
  steps. These can include assistant messages, native model IDs when present,
  commands, tool arguments and results. Child sessions are excluded. A main
  agent's own message may repeat information it received from another tool.
- A record can also contain a refined request, acceptance criteria, a work
  report, tests, result, explicit feedback on the previous answer, session
  handoff and links to verified knowledge. The hook may add the new Git
  commit and relative names of changed files, up to 16 references. It does
  not open the files to build those references. Tool output itself can
  include absolute paths, file contents, personal information and secrets.
- A host policy of `unset` permits local queueing on eligible personal projects.
  The sender still checks current access and account policy using a separate
  CLI login and the original repository binding. An explicit refusal, an
  exclusion or an unverified identity prevents delivery. Work and export
  permissions belong only on the CLI connection.
- The sender masks literal values registered in the selected project and
  their JSON spellings before splitting the data. Other text can pass
  through unchanged. Masking applies to delivery. It cannot remove a value
  from the host transcript, local queue, screenshots or earlier copies.
- Shared, read-only, local, outside and unregistered work is excluded.
  Before the first policy check a prompt marker can include a hash and
  transcript path. No prompt body is queued on that basis. Without a path,
  a verified turn can keep the original prompt temporarily. If the host
  never repeats the input after the first check, that turn can lack the
  original. Uncertain boundaries can produce a summary or a discarded turn.
- The device queue is a **plaintext** SQLite file at
  `~/.local/state/zeta4g-pantry/work.sqlite3` in a private directory.
  It can hold checkout and transcript paths, file metadata, project and
  device identifiers, registration evidence, policy and request fingerprints,
  report text, fallback prompts, timing, retry positions and counts.
  The sender reconstructs steps from the host's file. It keeps a digest
  and position for retries. Pending rows and delivery receipts are each
  limited to 1,024 across the three clients in one home.
- While SQLite is busy, private plaintext `*.pending` files beside the
  queue can hold turn and session identifiers, paths, file boundaries,
  change references, hashes and a delivery cursor. They contain no prompt,
  answer, transcript text or authorization grant. The next eligible activity
  can recover them. A first turn without a committed policy needs a new
  matching policy check. The same seven-day expiry applies. Empty
  `*.cancel` files use hashed identifiers to carry a withdrawal through
  a lock. They are removed when the deletion commits.
- Successful delivery drops queued content. A handoff can wait until
  session end. Receipts and session markers support late events.
  A goal change paired with an explicit handoff can also leave a
  **plaintext** continuation in the receipt. It holds the original request
  and handoff notes after registered-value masking, the confirmed session
  ID, a matching fingerprint and a one-use ID. Hooks remove that content
  on pickup in another chat. The receiving host can retain hook context
  in its own history. An ID alone grants no access. The receiving work
  record includes the source session ID and turn key in `capture_reason`.
  The user's literal message and native steps retain their own content.
  The seven-day window starts when the original turn enters the queue.
  Expired receipts cannot be picked up. Rows are removed on subsequent
  queue activity, so an idle device can retain expired rows.
  Registration checks and aggregate diagnostics can remain longer. Row
  removal does not guarantee erasure of database pages or backups.
  Checkout preferences live under `~/.config/zeta4g-pantry/autosave/`
  for default profiles.
- An explicit local disable clears matching pending work. A remote
  opt-out takes effect when observed. Offline devices can retain pending
  work until the next check. If a setting is changed back while offline,
  the sender sees the current policy. Disabling does not recall a request
  already sent or delete server records. Use the service's retention and
  deletion process for existing data.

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
checkpoints. The last 32 prompt IDs help detect duplicate delivery.
Removing the plugin leaves the global skill and any backup in place.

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
`.agents/mcp_config.json`. It stores the endpoint and a fingerprint. The sender can read the selected
conversation file. The host owns its sign-in store. Removing the plugin can
leave the policy and checkpoints intact. See the [guide](docs/agy/README.md).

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

The selected Zeta4G service receives project-scoped queries and eligible
work records as well as directly approved memory writes. Sessions exchange
identifiers and may include the closing report. Session metadata may be visible to project members. Personal
memories are isolated by server identity. Use separate subjects and grants
for separate users. Ask your server operator about retention and deletion.
