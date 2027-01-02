# Zeta4G Pantry · Antigravity CLI

[한국어](README.ko.md) · [Package](../../plugins/agy/zeta4g-pantry/) · [Repository](../../README.md)

**Version `0.7.0`** · Antigravity CLI (`agy`) 1.6.5, Git, a POSIX shell and Python 3.11+.
This package uses the [native plugin format](https://antigravity.google/docs/build-plugins)
with a root `plugin.json` and `hooks.json`. The Codex and Claude Code packages
do not run here. Do not convert the Claude package with `agy plugin import`.

[Optional cross-client handoff and previous sessions](../registrations.md#pick-up-work-in-another-client) · [Work records and opt-out](../personal-autosave.md)

**Pantry 0.7.0 uses [memory v2](../memory.md) and work records.**
Pantry 0.6.2 saved summaries. For remote memory, switch to Base, MCP
and `z4g` 2.0.0 before updating Pantry.

## Install the release

Once the [0.7.0 release](https://github.com/zeta4lab/zeta4g-plugins/releases/tag/v0.7.0)
is published, download `zeta4g-pantry-agy-0.7.0.zip` and `SHA256SUMS` into
a new directory. In that directory, verify the archive and install the
extracted folder. Existing checkout settings stay in place.

```sh
umask 022
shasum -a 256 -c SHA256SUMS &&
  unzip -q zeta4g-pantry-agy-0.7.0.zip &&
  agy plugin validate zeta4g-pantry --strict &&
  agy plugin install zeta4g-pantry &&
  agy plugin list
```

## Install from this checkout

Install the folder from the [verified `v0.7.0` checkout](../../README.md#installation-source).
The CLI keeps source file modes, so use `umask 022` before cloning and
installing. The plugin refuses files that other local users can change.

```sh
umask 022
agy plugin validate plugins/agy/zeta4g-pantry --strict
agy plugin install plugins/agy/zeta4g-pantry
agy plugin list
```

The files are copied to `~/.gemini/config/plugins/zeta4g-pantry`. Review the
five hook commands across four events in `/hooks` and open a new conversation. No MCP server is
installed.

## Connect from an approved personal folder

[Approve a folder and GitHub owner](../account-repositories.md) and keep the
existing user-level OAuth connection. With `pantry_connect`, the first request
can connect a new repository to an empty personal project. Offline
`registration=check-at-runtime` means the account check is still pending.

## Bind one checkout

Ask `/zeta4g-setup` for a preview from the target Git checkout. The
equivalent command shows a local-only registration.

```sh
PANTRY="$HOME/.gemini/config/plugins/zeta4g-pantry"
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device agy-workstation --memory-scope local
python3 -I -B "$PANTRY/hooks/manage.py" doctor
```

Repeat with `--apply` after review. Add `--auto-title` or run
`manage.py titles --auto --apply` on an existing checkout. When the local title service is missing, the first prompt of a
verified new conversation can use the registered project ID as a
placeholder. A checkout with the label `Example` and project `alpha`
can appear as `[Example] alpha` in `/resume`.

agy CLI 1.6.5 can omit the local title service details from the first hook.
In that case, Pantry verifies the new conversation ID and artifact directory
and stores the title under `~/.gemini/antigravity-cli/annotations/`. The
interactive CLI can write a title first. Its files lack author information,
so `replace` treats a new title-only file seen by the first hook within two
seconds of conversation creation as host-generated. Use `--preserve` to keep
even a manual title set in that interval. Pantry skips files with other
metadata and resumed conversations. This operation never reads or modifies
the transcript or conversation database.

When the local `ConversationService` is available, `begin` can refine the
first title and `pivot` can update it. The default `replace` mode can replace
existing titles and later edits by you or the host. Use `--preserve` to keep
both or `--replace` to switch back. `stage="protect"` protects one conversation.
The service has no compare-and-swap, so Pantry checks again just before
updating and stops if it detects a concurrent edit. Only an explicit rename
request permits `/zeta4g-handoff` to use `stage="rename"`.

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

Outside Git, with automatic titles enabled, mention one registered personal
project to use its title policy. This leaves the project unselected and memory
closed.

## Use it

| Skill | Use |
| --- | --- |
| `/zeta4g-setup` | Preview or apply a registration |
| `/zeta4g-doctor` | Check the installation and binding offline |
| `/zeta4g-sample` | Create or reject a selected [Q&A sample](../memory.md#pantry-qa-samples) |
| `/zeta4g-status` | Inspect checkpoints and pending saves |
| `/zeta4g-handoff` | Clarify a request once and verify a handoff |

Call `memory_brief` without `project` and then with the approved project on
each request. Include the exact binding for an account link. The agy
`unset` reply alone cannot authorize sending. The separate CLI checks
current policy before delivery. A denial [names its cause](../denial-reasons.md).
Keep shared writes and direct memory saves under individual review. Read a
personal record before correcting it and verify the new ID afterwards.
`manage.py updates --auto` applies only to the same server and checkout
and linked worktrees that follow it. The host retains its own permissions.

On registered personal write projects all requests can produce
[work records](../personal-autosave.md) by default. These can include
the original prompt, responses, tool inputs and results, and a report.
Say “do not save” or “local only” for a single turn. Run
`manage.py autosave --disable --apply` to exclude the checkout and use
`--inherit` to clear the override. The sender checks the original account
repository binding and policy through a separate `z4g` OAuth login with
records and secret access. Check `doctor --json` for delivery counts.
Continue the task if delivery fails.

## Limits of this host

- The first invocation identifies a request by conversation, step and
  prompt fingerprint. When available, file markers distinguish a rewind.
  Identical input at the same step without a changed recording can look
  like a replay.
- A host timeout can allow the tool after ten seconds. An eight-second
  timeout around the reserved MCP check lets the hook deny a stalled
  call. A host that skips hooks is outside this protection. The separate
  `run_command` and `read_file` guard lets ordinary work continue if it fails.
- A memory result reaches the model via the next invocation.
- Stop marks an idle turn. There is no session end event. A later invocation
  for the same target can close a prior idle work session when its host
  process is gone. Without that evidence it stays open. Manual and shared saves
  need no session. The global `pantry` shortcut is unavailable.

## Update and remove

Reinstall from the verified release folder and review the hooks.
Use `agy plugin uninstall zeta4g-pantry` to remove it. The policy and
checkpoints remain until you delete them. Resolve pending saves first.

## Verify in disposable profiles

```sh
umask 022
python3 -B -m unittest discover -s tests/agy -t . -v
python3 -B -m tests.agy.install
python3 -B -m tests.agy.session
# In a separate network namespace with only loopback
python3 -B -m tests.agy.guard_session
```

The last three need `agy`. The guard test checks a normal MCP call, startup
failure and timeout, and confirms that ordinary shell and file operations
can continue. The session test drives the real CLI against a
scripted loopback model and a synthetic stdio memory peer. It saves one record,
reads it back by its original ID and completes a handoff. It uses no account
and skips the browser sign-in. A production OAuth connection with this client,
including a readback by another client, is not verified yet. CI runs the first command only.
See the [hook reference](https://antigravity.google/docs/hooks) and
[MCP guide](https://antigravity.google/docs/mcp) for host behavior.
