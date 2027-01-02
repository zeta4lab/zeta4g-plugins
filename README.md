# Zeta4G Pantry

[한국어](README.ko.md) · **Claude Code · Codex · Antigravity CLI `0.7.0`**

Keep a development checkpoint per checkout. Resume after interruptions and
verify approved handoffs against your own Zeta4G memory service.

## Installation source

For remote memory, switch to Base, MCP and `z4g` 2.0.0 first. Once Pantry
`v0.7.0` is published, use a separate clean checkout pinned to that tag.
Compare `git rev-parse HEAD` with the published release commit and keep the
checkout read-only. The default branch can contain newer hooks under an
older version label. Avoid updating a marketplace that follows `main`.

Codex and Claude Code install `zeta4g-pantry@zeta4g` from their respective
local marketplaces at that root. Antigravity CLI installs a verified folder.

| CLI | Install and configure | Package | Marketplace | Tests |
| --- | --- | --- | --- | --- |
| Codex | [Codex guide](docs/codex/README.md) | [plugins/codex](plugins/codex/zeta4g-pantry/) | [.agents/plugins](.agents/plugins/marketplace.json) | [tests/codex](tests/codex/) |
| Claude Code | [Claude Code guide](docs/claude/README.md) | [plugins/claude](plugins/claude/zeta4g-pantry/) | [.claude-plugin](.claude-plugin/marketplace.json) | [tests/claude](tests/claude/) |
| Antigravity CLI | [Antigravity guide](docs/agy/README.md) | [plugins/agy](plugins/agy/zeta4g-pantry/) | Folder install | [tests/agy](tests/agy/) |

[Manage registrations and diagnose hooks](docs/registrations.md) · [Review memory changes, links and history](docs/memory.md)
· [Work records and opt-out](docs/personal-autosave.md)

## Try a disposable installation

From a trusted checkout with Git, Python 3.11+ and the CLI under test, run
the command for your host. Each test creates its own temporary profile.

```sh
python3 -B -m tests.codex.install
python3 -B -m tests.claude.install
python3 -B -m tests.agy.install
```

On Linux with Codex, Claude Code, OpenSSL and the system `bubblewrap`
package, run `python3 -B -m tests.paired_session`. It checks scoped
reads and independent local reports from both clients with scripted model
replies, one loopback HTTPS service and disposable profiles.

## One account for personal folders and repositories

[Approve a folder and GitHub owner](docs/account-repositories.md) once in
your account. A rule like `~/github/example example` works under each
device's home directory. With `pantry_connect` support, Codex, Claude Code
and agy reuse existing links or create an empty personal project on the
first request. That request can set the session title too.
Keep one installed plugin, reviewed hooks and your existing
OAuth and GitHub logins on each client. Explicit local limits take priority.

## Work records in 0.7.0

Pantry 0.6.2 saved summaries. **Pantry 0.7.0** treats every request in a
registered repository as development work, including questions and short
replies. It respects the requested scope.
Asking for a review or a prompt draft gives no permission to edit or run it.

Pause delivery while switching to [memory v2](docs/memory.md). Resolve
unconfirmed writes under their original contract and keep queued work
with its original keys. The sender checks the current account and
binding with `z4g memory brief --stdin`.
If the CLI or server is older, keep working locally and check delivery.

On eligible personal write projects, Pantry records the original request,
the main agent's messages, tool inputs and results, and any task report by
default. These records can become training material in your own Zeta4G
service. Tool output can include code, logs or private data. Only known
registered values are masked before sending.

**Say “do not save” or “local only”** for one request. To exclude a checkout
in this client, run `manage.py autosave --disable --apply` from its trusted
plugin. An account-wide off switch or an excluded project also stops
collection. Shared, read-only, local and unregistered paths are excluded.

[Check per-device requirements, retention and delivery](docs/personal-autosave.md).
Sending requires a verified repository binding and a separate `z4g` login
with the right project permissions. The sender runs in the background.
If it cannot deliver, continue working and check `doctor --json`.

## One workflow per request

Each package provides setup, doctor, status, handoff and sample skills.
The [sample skill](docs/memory.md#pantry-qa-samples) runs only when you
request Q&A from specific personal sources or reject a sample.
The optional personal `pantry` entry delegates to handoff once. On resume, reuse the
existing goal and evidence. Give each client its own device alias and session.

When a changed goal produces a `pc-` ID, open a **new conversation** in the
same registered checkout and send `Pantry continue` or the exact ID.
After the personal access checks, Pantry attaches the prepared task and
its handoff once. [Steps and client limits](docs/personal-autosave.md#continuing-in-a-new-conversation)

| Host | Hook commands | Events | Separate login file guard |
| --- | ---: | ---: | --- |
| Codex | 10 | 9 | Bash |
| Claude Code | 9 | 8 | Bash, Read, Grep |
| Antigravity CLI | 5 | 4 | Shell and file tools |

When automatic titles are on, `replace` can overwrite existing titles and
later edits. Choose `titles --auto --preserve` or request that one title
stay unchanged. Use `titles --auto --replace` to restore the default.

## When a memory call is denied

The hook names the [cause and the next step](docs/denial-reasons.md), such as a
missing project check, a prompt received in another folder or the field that
failed the content check. It never repeats the rejected text.

## Keeping the z4g login from the model

`z4g memory secret` stores values such as API keys in Zeta4G and passes them to a command without showing them
to the model. The login that `z4g memory login` saves on the device can read those values. Each package
therefore refuses shell and file reading calls that name that login file, and points the model to
`z4g memory secret exec --name NAME -- COMMAND` instead.

This check stops accidents. It does not stop a model that deliberately works around it, and if the check itself
fails the tool still runs. `doctor` reports `secret_guard`: whether the hook is packaged and whether `z4g` was
found on `PATH` or in Homebrew's folder. Whether the host has the hook switched on is shown by the host's own
`/hooks` view. **On each Codex device, review all 10 commands in `/hooks`,
including the separate Bash guard, and renew trust after an update.** Start
a new session. The hooks can remain inactive until you do this.

## Keeping package copies in sync

Each installation works on its own. For shared modules and handoff helpers,
edit the Codex copy listed in [the sync script](scripts/sync_shared.py).
Review the paths with `python3 -B scripts/sync_shared.py --check`, then run
`python3 -B scripts/sync_shared.py --write` and inspect the diff. CI checks
the copies byte for byte. Native adapters stay in their own package.

## Use and distribution

Read [privacy](PRIVACY.md), [security](SECURITY.md) and the
[license](LICENSE). Personal use and internal use on infrastructure you
control are permitted. Providing a hosted, managed, SaaS or cloud service
to others requires separate written permission, even when free. Previous
[Apache-2.0](LICENSE-APACHE) grants remain in effect. The server is licensed
separately.
