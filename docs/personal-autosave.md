# Personal memory autosave

[한국어](personal-autosave.ko.md) · [Codex](codex/README.md) · [Claude Code](claude/README.md)

Pantry beta.9 can accept one standing approval for both clients on one
checkout on this machine. It defaults to off. For a verified development
request the active handoff skill may save one new, de-identified outcome.
Exclude raw prompts, code, logs, identifiers, personal or company data and
secrets. Shared memory still needs approval for each write.

## Enable once

1. Install beta.9 and check for a single active plugin in each client. Keep
   any existing global `pantry` link. Review changed hooks in each host.
   Codex has nine including `PermissionRequest` and Claude Code has eight.
2. Check both `doctor` reports in the intended checkout. Both version 2
   registrations must show `memory_scope=personal` and `requested_access=write`.
   Use the default profiles in the same home with the same personal account,
   HTTPS `/oauth/mcp` endpoint and project. Use distinct device aliases and
   sessions. An endpoint match cannot establish who is signed in.
3. Ask either installed `zeta4g-pantry:setup` skill to preview personal
   autosave for both clients. Review the checkout, project, personal
   audience, clients and permitted summaries before granting standing
   approval. If your own instructions require approval per record, explicitly
   authorize this bounded exception for that checkout. Host controls and
   server permissions still apply.

For manual setup, set `$PANTRY` to the absolute directory of **one installed
user plugin**. Run the preview from the registered checkout. Never grant
access with a checkout copy of the helper.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" autosave --enable --both
```

After approving that selection, apply once.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" autosave --enable --both --apply
python3 -I -B "$PANTRY/hooks/manage.py" doctor --json
```

Omit `--both` in both commands to select just the current client. Check
`personal_autosave=enabled` in each selected installation. Leave
`automatic_sessions=false`. The preference leaves OAuth, the global skill,
checkout registrations and hook trust untouched. Compatible plugin upgrades
preserve consent. Review new checkouts or changed registrations separately.

## What gets saved

- Beginning with the next recognized development prompt, handoff checks
  the grant, personal mode, context and existing records. Skip chat, draft
  prompts, diagnostics and requests for read-only work.
- After review and passing tests, choose a decision, bug fix, discovery,
  procedure or verified handoff. Reuse the thread's open session or start
  one only when needed. A successful `memory_save` needs `memory_get` proof
  of the ID, project, active personal scope, author, device, type, title,
  body and outgoing link to the original session.
- The clients share a lock and fingerprints per endpoint and project in the
  default home. A normalized body match, the same request at the same Git
  state, or the same type and title at that state identifies a duplicate.
  The first reservation wins. A second client records `unchanged` while
  another client owns the reservation. An unconfirmed dispatch pauses a
  competing save until reconciliation. Give distinct reviews specific task names.
- Across machines, compare existing records during recall. Independent
  machines do not share a lock. Strict deduplication of concurrent writes
  across machines would need server support. Different prompts and summaries
  describing the same idea may escape these checks.

## Pause or revoke

`status` reports `autosave_pending` for a reservation or outstanding write.
If a reply is lost, reconcile the original attempt in the original thread.
Never generate a new request ID to retry it. An undispatched reservation
can be reclaimed after 15 minutes. Dispatched writes never expire
automatically. Review the existing binding and consent if doctor reports
`review`. Autosave never ends a memory session or conversation.

Preview `autosave --disable --both` in the same checkout, then append
`--apply` to revoke. Omit `--both` for one client. Revocation preserves
existing memories and pending receipts. See [privacy](../PRIVACY.md)
and [security](../SECURITY.md).
