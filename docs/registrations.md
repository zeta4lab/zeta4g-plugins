# Review checkout registrations

[한국어](registrations.ko.md) · [Home](../README.md)

Run the installed setup skill's `hooks/manage.py` from a trusted checkout.
Use its absolute path for `$HELPER`. These commands work offline and leave
sessions, remote data and login settings alone.

| Command after `python3 -I -B "$HELPER"` | What to review |
| --- | --- |
| `list --json` | Explicit registrations for this client, a short ID for each root, and which one is current. No absolute paths or connection values. |
| `edit --label Example --mode read` | Changes to the current explicit entry. You can also set `--project`, `--device` and `--memory-scope personal\|shared\|local`. |
| `remove` | Remove just this checkout's explicit registration. The main worktree or account may supply a fallback. |
| `prune` | Remove registrations for missing directories only when their immediate parents are accessible. Uncertain paths and symbolic links stay in the list. |
| `doctor --all-clients --json` | Compare registrations, project, memory scope, server and reused device aliases in the same private profile. Run each client's doctor separately for its actual connection settings. |

Changes are previews. Add `--apply` only after checking the affected entries.
Pantry locks the private policy, checks it again and saves a private backup
beside it before replacement. Keep this backup private. For rollback, stop
editing the policy, check for intervening changes and restore the matching
backup with owner-only permissions. Reopen the checkout and run `doctor`.
Removing a registration does not revoke server access, remove approval files
or delete a checkout. For local-only use, choose `edit --memory-scope local`.
This selects read mode. Review automatic saving before choosing personal write
access. A changed binding may require new approval.

## Codex version 1 policies

Migrate manual entries together. Check for unfinished writes and review
automatic sessions first. A single entry takes `migrate --memory-scope personal`
or another explicit scope. With multiple entries use the IDs from `list`.

```sh
python3 -I -B "$HELPER" migrate --scope "$FIRST=personal" --scope "$SECOND=shared"
```

Specify every ID once, then repeat the reviewed command with `--apply`.
Pantry never infers account mode from a legacy registration. Version 2
requires a matching server mode for any remote call.

## Codex starts without a checkpoint

On Linux, `doctor --hooks --json` checks the running local App Server for the
nine hooks from this installation. It never changes trust. A saved configuration
can still refer to an older package. If a hook is modified or untrusted, review
the installed version and its commands in `/hooks`, then reopen the checkout.
If the daemon is unavailable, use `/hooks` directly. Confirm a new session
actually receives the Pantry startup context. Trust alone cannot establish that
a hook ran or that memory is reachable.
