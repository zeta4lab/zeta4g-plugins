# Privacy

Zeta4G Workflow requires your own Zeta4G installation. The plugin supplies no
hosted service or telemetry. You choose the local bridge or HTTPS endpoint,
project, identity and access mode. The separate Base registration and renewal
process is described in the [Homebrew guide](docs/homebrew.md).

Codex processes prompts and task-relevant files under its own data handling
settings. The prompt hook examines a short prefix for task classification.
The plugin does not read transcripts. It stores session identifiers, filtered
Git metadata, checkpoint summaries, verification flags, memory IDs and title
ownership hashes under Codex's private plugin data directory. Do not put
private information in branch names, filenames, task titles or summaries.
Filters cannot detect every secret.

Local snapshots can survive a crash. Automatic write sessions prune completed
records on later starts after seven days when closure is confirmed. Manual,
read-only or unclosed records can remain until you clear plugin data. Review
unresolved work before removal. Uninstalling does not erase server records.

The selected Zeta4G service receives project-scoped queries and approved
memory content. Automatic sessions additionally exchange identifiers and a
generic outcome. Session metadata may be visible to project members. Personal
memories are isolated by server identity. Use separate subjects and grants
for separate users. Ask your server operator about retention and deletion.
