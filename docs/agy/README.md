# Zeta4G Pantry · Antigravity CLI

[한국어](README.ko.md) · [Package](../../plugins/agy/zeta4g-pantry/) · [Repository](../../README.md)

**Development preview `0.5.0`** · Antigravity CLI (`agy`) 1.6.4, Git, a POSIX shell and Python 3.11+.
This package uses the [native plugin format](https://antigravity.google/docs/build-plugins)
with a root `plugin.json` and `hooks.json`. The Codex and Claude Code packages
do not run here. Do not convert the Claude package with `agy plugin import`.

[Optional cross-client handoff and previous sessions](../registrations.md#pick-up-work-in-another-client) · [Autosave and file paths](../personal-autosave.md)

## Install from this checkout

There is no documented custom marketplace for this CLI. Install the folder.
The CLI keeps source file modes, so use `umask 022` before cloning and
installing. The plugin refuses files that other local users can change.

```sh
umask 022
agy plugin validate plugins/agy/zeta4g-pantry --strict
agy plugin install plugins/agy/zeta4g-pantry
agy plugin list
```

The files are copied to `~/.gemini/config/plugins/zeta4g-pantry`. Review the
four hook events in `/hooks` and open a new conversation. No MCP server is
installed.

## Bind one checkout

Ask `/zeta4g-setup` for a preview from the target Git checkout. The
equivalent command shows a local-only registration.

```sh
PANTRY="$HOME/.gemini/config/plugins/zeta4g-pantry"
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device agy-workstation --memory-scope local
python3 -I -B "$PANTRY/hooks/manage.py" doctor
```

Repeat with `--apply` after review. Add `--auto-title` (or run
`manage.py titles --auto --apply` on an existing checkout) to let `begin` and
lightweight `stage="title"` set `[<label>] <title>` in the user's prompt
language over the local loopback `ConversationService`, while `pivot` updates
a Pantry-owned title and `begin` refines a lightweight `title`-stage title.
Default `title_mode="replace"` claims an unowned host-generated title once,
while explicit `stage="protect"` and any later user rename after Pantry owns
the title stay protected (`--preserve` protects all pre-existing titles).
Because `ConversationService` has no compare-and-swap, Pantry re-checks the
current title right before updating to narrow the race window and fails closed
to protected if a concurrent edit is observed. When you explicitly ask to
rename a session to a Pantry title, `/zeta4g-handoff` can use `stage="rename"`.
The policy is `~/.config/zeta4g-pantry/agy-policy.json` and checkpoints stay
in `agy-sessions` beside it. A linked worktree follows its main checkout's
registration. Use `--worktree-of` only to register different settings for it.

For remote memory keep your existing user-level `my-zeta4g` entry in
`~/.gemini/config/mcp_config.json` and its sign-in. Check it in `/mcp`, then
use `--memory-scope personal` or an approved `shared` scope. The default mode
is read-only. Pantry accepts an HTTPS `/oauth/mcp` address or a private local
`zeta4g-mcp` bridge whose policy names `agent=agy`. It refuses a `my-zeta4g`
entry in workspace `.agents`, `.agent`, `_agents` or `_agent` MCP files, or in
plugin `mcp_config.json` files.

If automatic titles are enabled, the first recognized prompt can name a
conversation when the local title service is available. Outside Git, mention
one registered personal project to fill an empty title. This leaves the
project unselected and memory closed. An existing name is preserved.

## Use it

| Skill | Use |
| --- | --- |
| `/zeta4g-setup` | Preview or apply a registration |
| `/zeta4g-doctor` | Check the installation and binding offline |
| `/zeta4g-status` | Inspect checkpoints and pending saves |
| `/zeta4g-handoff` | Clarify a request once and verify a handoff |

Each user prompt needs `memory_projects` and `memory_context` before other
memory calls. A denial [names its cause](../denial-reasons.md). Registered
personal write checkouts enable verified personal autosave by default (sharing
the local deduplication ledger in `~/.config/zeta4g-pantry/autosave/`; opt out
with `manage.py autosave --disable --apply`). Shared writes and opted-out
checkouts still ask for individual approval. You can also correct a personal
record after reading it. The update creates a new ID that Pantry reads back.
To approve updates for one checkout, run `manage.py updates --auto` once. It
also covers linked worktrees that follow the checkout. It does not apply
elsewhere or after the server changes. This CLI also applies its own permission
setting.

Older servers receive only the summary and the hook reports omitted references.
For [personal references](../memory.md) include PR numbers in `record.refs`
and relevant files in `files`. Autosave adds absolute paths too. A credential
file name may identify a local account. Keep file contents and secrets out.

## Limits of this host

- The host has no prompt-submit event. Pantry records a prompt at its first
  model invocation. The host sends no turn ID, so Pantry matches the prompt
  text and step number. If you send the same text twice and the hook misses the
  second one, the checks from the first still apply.
- The host permits a tool call when a hook crashes or exceeds its 10 second
  limit. The hook command stops after 7 seconds and turns a failure into a
  denial. A host that skips hooks entirely is outside this protection. Keep
  server permissions narrow.
- Results of a memory call reach the model as a hook message on its next step.
- The host reports no session end. After seven idle days, status can show
  a previous session for explicit manual closure. Check the exact ID first.
- Account-wide repository discovery, browser account autosave settings, and the
  global `pantry` shortcut are not available in this host; personal autosave
  uses checkout-level default-on policy and the shared local ledger.

## Update and remove

Run the install command again from the newer checkout and review the hooks.
Use `agy plugin uninstall zeta4g-pantry` to remove it. The policy and
checkpoints remain until you delete them. Resolve pending saves first.

## Verify in disposable profiles

```sh
umask 022
python3 -B -m unittest discover -s tests/agy -t . -v
python3 -B -m tests.agy.install
python3 -B -m tests.agy.session
```

The last two need `agy`. The session test drives the real CLI against a
scripted loopback model and a synthetic stdio memory peer. It saves one record,
reads it back by its original ID and completes a handoff. It uses no account
and skips the browser sign-in. A production OAuth connection with this client,
including a readback by another client, is not verified yet. CI runs the first command only.
See the [hook reference](https://antigravity.google/docs/hooks) and
[MCP guide](https://antigravity.google/docs/mcp) for host behavior.
