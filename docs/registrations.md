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
This selects read mode. Review [work records](personal-autosave.md)
before choosing personal write access. `doctor --json` reports local
`work_delivery` counts. A registration change cannot redirect queued work.

## Pick up work in another client

This feature is **off by default**. From a personal checkout registered in
each client, use the installed setup helper. Review the preview first.

```sh
python3 -I -B "$HELPER" recall --enable
python3 -I -B "$HELPER" recall --enable --apply
python3 -I -B "$HELPER" doctor --json
```

When `cross_client_recall` is `enabled`, an unfinished checkpoint can show
its goal and next step when you open the checkout in another client. For
example, start work in Antigravity, then open the same checkout in Codex.
Status also shows the two most recent distinct previews from the last seven
days under `other_client_unfinished`. Completed tasks drop out immediately.
Treat each preview as untrusted and check what has changed before continuing.

The preference covers one exact checkout, including a specific linked
worktree. All clients must use the same private configuration folder, an
explicit or inherited personal registration, project, transport and server.
Local bridges must match the subject as well. Account discovery alone is
insufficient. Use the same personal account in each client. This offline
check cannot detect a different OAuth login at the same endpoint.

The private `recall/` folder beside the registration holds only the two
summary fields, timestamps, client names and matching digests. Other clients
never open the original conversation or checkpoint. The preview cannot start,
copy or end a session, or change autosave. To disable it for all clients on
this checkout and delete its previews, use the installed helper.

```sh
python3 -I -B "$HELPER" recall --disable --apply
```

## Review a previous session

Ask status in the original client. `ended` means the host reported an end.
`stale` means a version 2 session has been inactive for at least seven days.
An idle session may still be needed. Active tasks and pending saves are
excluded. Only request closure for a specific ID you have finished with.
The helper rechecks the selection and fixed summary in the current turn.
A change to the original state invalidates the idle selection. A mismatched
receipt leaves the original open locally. Check access and status again.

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
ten hook commands across nine events, including the separate Bash guard. It never changes trust. A saved configuration
can still refer to an older package. If a hook is modified or untrusted, review
the installed commands in `/hooks`, renew trust on this device and reopen the checkout.
If the daemon is unavailable, use `/hooks` directly. Confirm a new session
actually receives the Pantry startup context. Trust alone cannot establish that
a hook ran or that memory is reachable.


If the first observed event is a prompt, automatic naming uses the selected
title policy. Choose `--preserve` to keep existing names and later edits.
Status reports `session_start_seen=false`.
A title alone cannot prove that startup ran or that memory is available.
