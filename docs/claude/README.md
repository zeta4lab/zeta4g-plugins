# Zeta4G Pantry · Claude Code

[한국어](README.ko.md) · [Package](../../plugins/claude/zeta4g-pantry/) · [Repository](../../README.md)

This preview targets Claude Code 2.1.357, Git and Python 3.11+. The tests use
Linux, disposable profiles and synthetic data. Use a trusted checkout containing
`.claude-plugin/marketplace.json` and `plugins/claude/zeta4g-pantry`. The older
published beta.7 tag predates the Claude package.

## Install from this checkout

Run from the repository root. A local marketplace can load code directly from
this folder. Keep it under your control and inspect changes before updating.

```sh
claude plugin validate .claude-plugin/marketplace.json --strict
claude plugin validate plugins/claude/zeta4g-pantry --strict
claude plugin marketplace add "$PWD"
claude plugin install zeta4g-pantry@zeta4g --scope user
claude plugin details zeta4g-pantry@zeta4g
```

Check that one copy provides four skills and eight hooks. Review `/hooks`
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
Add `--auto-title` to the registration if wanted. The prompt hook proposes
a title from a limited vocabulary on the first recognized development task
with no custom title. Existing titles remain protected. A linked worktree
needs its own registration and `--worktree-of` pointing to its main checkout.

The default policy is `~/.config/zeta4g-pantry/claude-policy.json`. A separate
profile uses `$CLAUDE_CONFIG_DIR/zeta4g-pantry/claude-policy.json`. The
optional `/pantry` shortcut resides at `~/.claude/skills/pantry/SKILL.md`
in the default profile. It delegates to the active `zeta4g-pantry:handoff`
without pinning a cache path. Existing custom skills are preserved. Inspect
`/zeta4g-pantry:doctor` for the local binding, duplicates and link status.
Use `/zeta4g-pantry:status` to inspect pending work.

## Optional Zeta4G memory

Use only one user-scoped `my-zeta4g` definition and check it in `/mcp`.
For a server you operate, replace the reserved example host and authenticate
through Claude Code before previewing a networked checkout.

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
Only manual sessions are supported. A version 2 policy checks account mode,
scope, connection provenance and project grants on each prompt. Use
`--memory-scope shared` only for an approved shared audience. Review the
exact summary before saving, then verify the record and original session link.
Inspect [privacy](../../PRIVACY.md) and [security](../../SECURITY.md).

## Update and remove

Run `claude plugin update zeta4g-pantry@zeta4g --scope user` after the chosen
marketplace has a newer version. Review the changed hooks and restart. A
compatible update uses the same personal entry. To remove the shortcut,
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

The last two checks need Claude Code. The session test runs a scripted
loopback endpoint and a synthetic user MCP process. It checks native prompt
delivery and scoped reads without a model subscription or production server.
See the Claude Code [marketplace guide](https://code.claude.com/docs/en/plugins/create-marketplace)
and [hook reference](https://code.claude.com/docs/en/hooks) for host behavior.
