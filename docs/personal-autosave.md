# Personal memory autosave

[한국어](personal-autosave.ko.md) · [Codex](codex/README.md) · [Claude Code](claude/README.md)

With Pantry 0.6.0, verified personal autosave is **enabled by default** on
registered personal write checkouts across **Codex**, **Claude Code**, and
**Antigravity CLI** (opt out per checkout with `manage.py autosave --disable --apply`).
On compatible Zeta4G authorization and MCP servers, Codex and Claude Code also
inherit **account-wide** approval and project exclusions managed once in the
browser via `autosave --account`. Shared, read-only, and local checkouts never
autosave.

## Approve once

1. Install one active copy of the plugin in each client you use. Review
   its hooks. Keep the existing user-level `my-zeta4g` OAuth login and
   separate sessions. Account workspace discovery generates a distinct
   alias per client and machine.
2. [Approve a personal folder and GitHub owner](account-repositories.md)
   or use an explicit version 2 checkout in each client with
   `memory_scope=personal`, `mode=write` and `automatic_sessions=false`.
   The server must confirm the project before any save. The account's autosave
   decision applies across eligible registrations.
3. Ask either installed `setup` skill for the account settings link.
   To display the link yourself, set `PANTRY` to the absolute path of the
   trusted installed user plugin. Run this in any eligible checkout.

   ```sh
   python3 -I -B "$PANTRY/hooks/manage.py" autosave --account
   ```

4. Check the familiar service address and open it in a browser. Verify
   the expected issuer and sign in as the owner. Choose whether to allow
   both clients on all devices and save. List any excluded project IDs
   one per line. Opening the link, signing in or granting an application
   OAuth access leaves autosave unchanged.
5. On the next development prompt the hook checks `memory_projects` for
   the current account decision, client and effective project access.
   In `doctor --json`, `account_autosave=check-at-runtime` means that the
   local profile is eligible for this check. `personal_autosave` describes
   the older checkout choice. `uses-account` means that the account decides. Check `status` and the paired hook output
   for live eligibility. A linked worktree follows its main checkout's
   registration and choice.

Keep company, shared, local-only, unregistered and read-only work outside
this grant. Installation, login, path checks and hook trust stay
local. Never copy tokens or sessions, approve a general tool or use an
untrusted helper from a repository to grant permission.

## Saving and verification

- After review and passing tests, handoff can save one de-identified
  decision, fix, discovery, procedure or handoff per task. Exclude raw
  prompts, code, logs, secrets and personal data. Skip chat, drafts,
  connection tests and requests that opt out. Design advice and reviews
  of the project can be saved too. "Without code changes" limits edits, not
  saving. Pantry then reminds the agent to leave files unchanged but does not
  block its edit tools. A short approval such as "Go ahead" continues an
  earlier development goal of the same conversation and never starts one. Both the plugin and the
  server screen summaries. Exclude sensitive projects because filters
  cannot identify every private detail.
- Include known PRs, commits, branches or files from the task in `record.refs`,
  for example `["pr:42","file:.env"]`. Use the checkpoint's `files` list for
  other relevant paths. Pantry keeps explicit references first and adds
  declared files and their absolute checkout paths up to 16 distinct labels.
  An absolute path is used as supplied. Credential file names are allowed.
  Paths can reveal a username or folder. Attaching a reference does not
  open a file or follow a symlink. Never put file contents or keys in a label.
  Use the exact ordered list returned by the hook in `memory_save`.
  [Reference formats and visibility](memory.md) also apply to manual saves.
- The hook checks for `personal_references: true` in the current personal
  `memory_projects` reply. Earlier MCP servers such as 1.7.1 reject private
  references. When support is absent, the hook sends only the approved
  summary under the same personal grant. After verification it reports
  **References omitted** if there were labels. No retry or second write is
  made. Upgrade the MCP service to include references on future saves.
- Clients in one home share local reservations. Across devices the server
  identifies the same normalized body in the same owner's personal project.
  It normalizes Unicode compatibility forms, lowercases text and compares
  sequences of words separated by whitespace or punctuation. Different
  wording for the same idea can remain distinct.
- The server reuses the caller's open session or starts one only for the
  new record that needs it. A duplicate returns the original ID. Both
  callers verify the active personal record, author, device, type, title,
  body and original outgoing session link via `memory_get`. When references
  were sent, pass exactly those `refs` with the ID and check `matched_refs`
  against every expected target, including for a duplicate or a recovered
  response. This checks up to 16 labels even if older links fill the first
  100 places. When two devices submit the same summary, the server
  adds any new references once. The duplicate keeps the original ID and
  completes as `unchanged` without adopting the other session. A missing
  reference leaves the save unverified. Never retry in a different scope.
- An outage or stale approval stops account writes. For a missing receipt
  use the original thread and `status`. Reconcile a candidate from scoped
  recall with `memory_get` and the supplied `autosave_request_id`. Keep the
  attempt pending until the original receipt and session link match.
  Never generate a new save request to resolve uncertainty. Session closing
  and shared writes still require separate approval.

## Exclusions and revocation

Reopen `autosave --account` to disable autosave everywhere or change
exclusions. The next server authorization check uses that decision.
Existing records and OAuth sessions remain intact.

To block a particular checkout locally, preview `--disable`. To remove the
local choice and inherit the account decision, preview `--inherit`.
Append `--apply` to the chosen command after review. Omit `--both` for
only this client.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" autosave --disable --both
python3 -I -B "$PANTRY/hooks/manage.py" autosave --inherit --both
```

Where an account decision has never been used, the older `--enable` option
still supports a checkout-only grant. It coordinates clients in a single
home. Once a device observes an account decision, that endpoint requires
current account approval. See [privacy](../PRIVACY.md) and
[security](../SECURITY.md).
