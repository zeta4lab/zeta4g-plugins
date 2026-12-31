# Zeta4G Pantry

[한국어](README.ko.md) · **Claude Code · Codex · Antigravity CLI `0.6.1`**

Keep a development checkpoint per checkout. Resume after interruptions and
verify approved handoffs against your own Zeta4G memory service.

Choose the package for the CLI you use. Codex and Claude Code install
`zeta4g-pantry@zeta4g` from their own marketplace at the repository root.
Antigravity CLI installs its package folder directly.

| CLI | Install and configure | Package | Marketplace | Tests |
| --- | --- | --- | --- | --- |
| Codex | [Codex guide](docs/codex/README.md) | [plugins/codex](plugins/codex/zeta4g-pantry/) | [.agents/plugins](.agents/plugins/marketplace.json) | [tests/codex](tests/codex/) |
| Claude Code | [Claude Code guide](docs/claude/README.md) | [plugins/claude](plugins/claude/zeta4g-pantry/) | [.claude-plugin](.claude-plugin/marketplace.json) | [tests/claude](tests/claude/) |
| Antigravity CLI | [Antigravity guide](docs/agy/README.md) | [plugins/agy](plugins/agy/zeta4g-pantry/) | Folder install | [tests/agy](tests/agy/) |

[Manage registrations and diagnose hooks](docs/registrations.md) · [Review memory changes, links and history](docs/memory.md)
· [Personal autosave and file paths](docs/personal-autosave.md)

## Try a disposable installation

From a trusted checkout with Git, Python 3.11+ and the CLI under test, run
the command for your host. Each test creates its own temporary profile.

```sh
python3 -B -m tests.codex.install
python3 -B -m tests.claude.install
python3 -B -m tests.agy.install
```

On Linux with both CLIs, OpenSSL and the system `bubblewrap` package,
run `python3 -B -m tests.paired_session`
to race two disposable installations against one local HTTPS memory fixture.
It uses scripted model replies and no real login.

## One account for personal folders and repositories

[Approve a folder and GitHub owner](docs/account-repositories.md) once in
your account. A rule like `~/github/example example` works under each
device's home directory. With `pantry_connect` support, Codex, Claude Code
and agy reuse existing links or create an empty personal project on the
first development request. That request can set the session title too.
Keep one installed plugin, reviewed hooks and your existing
OAuth and GitHub logins on each client. Explicit local limits take priority.

## Personal autosave (default on for personal write)

For registered personal write checkouts across **Codex**, **Claude Code**, and
**Antigravity CLI**, verified personal autosave is enabled by default (opt out
per checkout with `manage.py autosave --disable --apply`). On a compatible
Zeta4G server, Codex and Claude Code also honor [account-wide personal autosave](docs/personal-autosave.md)
and project exclusions via `autosave --account`.

Pantry saves at most one verified, de-identified outcome per task and shares
local deduplication across clients in the same home. Concurrent attempts with
the same normalized summary in the same personal project return one original
record. Shared, read-only, and local checkouts never autosave.

## One workflow per request

Every package provides setup, doctor, status and handoff skills. Codex has
nine native hooks, Claude Code has eight and Antigravity CLI has four (with
local personal autosave and managed conversation titles). All three clients
share a bilingual Korean/English prompt classifier that separates casual chat,
lightweight title-only questions/analysis, and full development checkpoints.
When automatic titles are enabled, the default `replace` mode can overwrite
an existing title or a later edit by you or the host. Use `titles --auto --preserve`
to protect both, or ask Pantry to keep the title of one conversation.
Use `titles --auto --replace` to restore the default. The optional
personal `pantry` shortcut delegates to the active host's handoff skill. That
skill clarifies a development request once, including after a resume. A
prompt-only request returns a draft.

For manual setup, register each checkout in each CLI. Give each client its own
device alias and session. A compatible plugin upgrade keeps the linked
personal skill in place. Review changed hooks in the relevant CLI.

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
`/hooks` view. Codex asks you to trust the plugin's hooks again after this update. Until you do, the check does
not run there.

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
