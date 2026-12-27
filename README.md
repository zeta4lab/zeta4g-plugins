# Zeta4G Pantry

[한국어](README.ko.md) · **Claude Code · Codex · Antigravity CLI `0.3.0-beta.13`**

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
device's home directory. Link each repository to an existing personal
project once. Codex and Claude Code then check eligible clones and worktrees
automatically. Keep one installed plugin, reviewed hooks and your existing
OAuth and GitHub logins on each client. Explicit local limits take priority.

## Optional personal autosave

On a compatible Zeta4G server, approve [personal autosave](docs/personal-autosave.md)
once in your browser. Both clients on all your devices inherit that decision
for registered personal projects with write access. Ask the installed `setup`
skill for the `autosave --account` link. Exclude individual projects or turn
it off in the same place. This feature starts off.

Pantry saves at most one verified, de-identified outcome per task. Concurrent
attempts with the same normalized summary in the same personal project
return one original record. Shared writes still require individual approval.

## One workflow per request

Every package provides setup, doctor, status and handoff skills. Codex has
nine native hooks, Claude Code has eight and Antigravity CLI has four with
manual memory only. The optional personal `pantry` shortcut delegates to the
active host's handoff skill. That skill clarifies a development request once,
including after a resume. A prompt-only request returns a draft.

For manual setup, register each checkout in each CLI. Give each client its own
device alias and session. A compatible plugin upgrade keeps the linked
personal skill in place. Review changed hooks in the relevant CLI.

## When a memory call is denied

The hook names the [cause and the next step](docs/denial-reasons.md), such as a
missing project check, a prompt received in another folder or the field that
failed the content check. It never repeats the rejected text.

## Use and distribution

Read [privacy](PRIVACY.md), [security](SECURITY.md) and the
[license](LICENSE). Personal use and internal use on infrastructure you
control are permitted. Providing a hosted, managed, SaaS or cloud service
to others requires separate written permission, even when free. Previous
[Apache-2.0](LICENSE-APACHE) grants remain in effect. The server is licensed
separately.
