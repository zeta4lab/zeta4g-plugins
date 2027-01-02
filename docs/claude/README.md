# Zeta4G Pantry · Claude Code

[한국어](README.ko.md) · [Package](../../plugins/claude/zeta4g-pantry/) · [Repository](../../README.md)

**Version `0.7.0`** · Claude Code 2.1.357+, Git and Python 3.11+.
Keep your personal skill and user MCP connection on [update](#update-and-remove).
For personal OAuth writes, [approve folders and GitHub owners once per account](../account-repositories.md)
to connect eligible repositories. With `pantry_connect`, a first request can create an empty personal project. The first checkpoint can set a task title. Use the manual steps for separate profiles or checkouts.

[Optional cross-client handoff and previous sessions](../registrations.md#pick-up-work-in-another-client) · [Work records and opt-out](../personal-autosave.md)

**Pantry 0.7.0 uses [memory v2](../memory.md) and work records.**
Pantry 0.6.2 saved summaries. For remote memory, switch to Base, MCP
and `z4g` 2.0.0 before updating Pantry.

## Install from this checkout

For a fresh profile, run these commands at the root of the
[verified `v0.7.0` checkout](../../README.md#installation-source). A local
marketplace can load code directly from this folder. Keep one source
named `zeta4g` per profile.

```sh
claude plugin validate .claude-plugin/marketplace.json --strict
claude plugin validate plugins/claude/zeta4g-pantry --strict
claude plugin marketplace add "$PWD"
claude plugin install zeta4g-pantry@zeta4g --scope user
claude plugin details zeta4g-pantry@zeta4g
```

Check that one copy provides five skills and nine hook commands across eight events. Review `/hooks`
and restart Claude Code. This package does not install an MCP server.

## Bind one checkout

Run `/zeta4g-pantry:setup` from the target Git checkout. Ask for a preview
with the project, display label and a device alias dedicated to this client.
Choose local checkpoints, personal memory or a separately approved shared scope.
For direct terminal use, find the enabled user plugin's `installPath` with
`claude plugin list --json`. Set `PANTRY` to that absolute installed directory.
The following commands show a local-only preview and a separate optional link.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device workstation --memory-scope local
python3 -I -B "$PANTRY/hooks/manage.py" setup-global
```

Review each action and repeat only the requested command with `--apply`.
Add `--auto-title` to the registration (or run `manage.py titles --auto [--preserve] --apply`)
if wanted. All requests in a registered checkout follow the same workflow.
Questions and reviews keep the scope you requested. Default
`replace` mode can replace an existing title. If Claude Code reports a later
edit, Pantry can propose a new title on the next eligible prompt. Use
`--preserve` to keep existing titles and later edits, or `--replace` to switch
back. An explicit `stage="protect"` keeps one session's title in either mode.
Outside a checkout, name exactly one registered personal project on the first
line. The title uses its label and title policy without selecting the
project or opening memory. A linked worktree, including one that Claude Code
creates, follows its main checkout's registration and
[automatic approvals](../codex/connections.md#bind-a-checkout). Register it
with `--worktree-of` only to give it different settings. After you move into a
worktree during a conversation, memory starts with your next prompt.

The default policy is `~/.config/zeta4g-pantry/claude-policy.json`. A separate
profile uses `$CLAUDE_CONFIG_DIR/zeta4g-pantry/claude-policy.json`. The
optional `/pantry` shortcut resides at `~/.claude/skills/pantry/SKILL.md`
in the default profile. It delegates to the active `zeta4g-pantry:handoff`
without pinning a cache path. Existing custom skills are preserved. Inspect
`/zeta4g-pantry:doctor` for the local binding, duplicates and link status.
Use `/zeta4g-pantry:status` to inspect pending work.
Use `/zeta4g-pantry:sample` for an explicit [Q&A sample request](../memory.md#pantry-qa-samples).

## Reuse an existing OAuth connection

Leave the user-scoped `my-zeta4g` server and login in place. Verify the
connection in `/mcp`. From the checkout, ask `/zeta4g-pantry:setup` to preview
personal memory using the existing connection, a dedicated device alias and
automatic titles. The equivalent preview with the installed helper is

```sh
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device claude-workstation --memory-scope personal --mode read --auto-title
```

Substitute your approved project, label and device. After review, repeat with
`--apply`. Restart Claude Code and check `/zeta4g-pantry:doctor`. Expect
`transport=oauth`, `memory_scope=personal` and `duplicate_plugins=false`.
`oauth_options_pinned=true` means Pantry verified additional OAuth options.
An unchanged basic beta.7 connection keeps its original binding and reports
`false`. The diagnostic reads local files only.

The HTTPS `/oauth/mcp` connection can include either or both of Claude Code's
[preconfigured OAuth fields](https://code.claude.com/docs/en/mcp#use-pre-configured-oauth-credentials).
Pantry accepts an opaque `oauth.clientId` of 1–128 ASCII letters, digits or
`._:~-` and an integer `oauth.callbackPort` from 1 through 65535. The sole
optional static header is `X-Zeta4G-Memory-Consent: read-write`. It can request
consent during discovery. Every write still needs an approved write policy,
server grant and user authorization. Inline credentials, other headers,
dynamic helpers and metadata overrides are rejected. Keep authentication
in Claude Code. If the approved definition changes, stop and review it privately.

In a registered checkout, try a request such as “Review the parser tests”.
`SessionStart` supplies context. `UserPromptSubmit` routes the request to
`handoff` for one clarification and an optional title. You can skip `/pantry`.
Repeated delivery, compaction and resume reuse the same prompt's work.
New prompts require a fresh account and project check. A denied call
[names its cause](../denial-reasons.md) and one next step. Local-only and
unverified checkouts cannot use memory. When needed, one empty policy
lookup precedes the local check. A match permits one GitHub check and one
registration lookup.

## Optional Zeta4G memory

Only add a server if you have no existing user-scoped `my-zeta4g` definition.
Replace the reserved host with the approved endpoint. Authenticate in
`/mcp` before previewing a networked checkout.

```sh
claude mcp add --scope user --transport http my-zeta4g https://memory.example.invalid/oauth/mcp
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device workstation --memory-scope personal
```

The alternative HTTPS `/mcp` connection accepts only the literal header
reference `Authorization: Bearer ${Z4_MEMORY_TOKEN}`. A local stdio bridge
uses an absolute, trusted `zeta4g-mcp` outside the checkout with the arguments
`--server-url https://127.0.0.1:9044 --memory-policy /absolute/private/memory.json`.
Use your own loopback port and TLS settings. Its private policy must specify a
subject, `agent=claude`, the exact projects and a read or write role.

The default access is read-only. Request `--mode write` explicitly if needed.
A version 2 policy checks mode, scope, connection and project access
on each request. Keep shared writes and direct memory saves under
individual review. Check `memory_brief` without `project`, then with the
project. Use `memory_get` with `ids=[id]` to verify the save, its basis
and any original session link. Manual and shared knowledge without a
work key remains independent.

Registered personal write checkouts can record prompts, assistant replies,
tool input and output, and reports by default. The sender manages work
sessions and needs a verified account repository binding and a separate
`z4g` OAuth login with records and secret access. See
[work records](../personal-autosave.md). Say “do not save” or “local only”
for one request. Use `autosave --disable --apply` for a checkout or
`autosave --account` to review account settings and project exclusions.
Claude Code may prompt before running the installed report helper. Even
without a report, the turn can be recorded. Check `doctor --json` for
delivery counts. A delivery failure does not stop work.

Inspect [privacy](../../PRIVACY.md) and [security](../../SECURITY.md).

## Correct a personal record

Ask for the correction. Pantry reads the record, sends `memory_revise` with `action=edit` and
verifies the new ID. The server keeps the replaced record. Claude Code asks
each time unless you run `manage.py updates --auto` once in the checkout. It covers
linked worktrees too. It still asks elsewhere or after the server changes.
Only personal records can be revised. An account-linked checkout requires the
current binding and approval for each edit. See [manual memory operations](../memory.md).

## Update and remove

Confirm that the marketplace uses the verified release commit before running
`claude plugin update zeta4g-pantry@zeta4g --scope user`. Review the hooks
and restart. A compatible update uses the same personal entry. To remove the shortcut,
preview `setup-global --restore` using the installed helper and repeat with
`--apply` after approval. Resolve pending work before uninstalling. Use
`claude plugin uninstall zeta4g-pantry@zeta4g --scope user --keep-data` to
retain plugin data. This leaves the separate checkout policy in place.

## Verify in disposable profiles

```sh
python3 -B -m unittest discover -s tests/claude -t . -v
python3 -B -m tests.claude.install
python3 -B -m tests.claude.session
```

The last two checks need Claude Code. The session test also uses OpenSSL.
It drives the real CLI against scripted loopback servers over stdio and HTTPS,
checking the existing OAuth options, header, prompt delivery and scoped reads.
It uses no production service and skips browser sign-in and token exchange.
See the Claude Code [marketplace guide](https://code.claude.com/docs/en/plugins/create-marketplace)
and [hook reference](https://code.claude.com/docs/en/hooks) for host behavior.
