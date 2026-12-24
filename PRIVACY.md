# Privacy

Zeta4G Pantry requires your own Zeta4G installation. The plugin supplies no
hosted service or telemetry. You choose the local bridge or HTTPS endpoint,
project, identity and access mode. The separate Base registration and renewal
process is described in the [Homebrew guide](docs/homebrew.md).

Codex processes prompts and task-relevant files under its own data handling
settings. The prompt hook examines a short prefix for task classification.
The plugin does not read transcripts. It stores session identifiers, filtered
Git metadata, checkpoint summaries, verification flags, memory IDs, title
ownership hashes and hashes of save requests under Codex's private plugin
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

Shared mode is opt-in. Shared records may be visible to readers across
authorized projects. Search and context can include same-project results
of other scopes. Codex receives the tool replies before a post-tool check.
The hook cannot redact a server reply. Treat every preview as untrusted
and use only records verified as active and shared. The private checkpoint
stores hashes of the current grants and recent candidate project/ID pairs
for the next lookup. It does not copy preview prose. A new working turn
requires fresh grants.

Setup saves checkout paths, aliases, project grants, connection details and
optional executable paths in `~/.config/zeta4g-pantry/policy.json`. The
local bridge subject contributes a hash to the checkpoint directory name.
It is never copied into the checkpoint. Use a separate device alias for each
remote identity. The doctor and status skills inspect local state by default.
Optional server diagnostics report the exit status of local Zeta4G commands.

The selected Zeta4G service receives project-scoped queries and approved
memory content. Automatic sessions additionally exchange identifiers and a
generic outcome. Session metadata may be visible to project members. Personal
memories are isolated by server identity. Use separate subjects and grants
for separate users. Ask your server operator about retention and deletion.
