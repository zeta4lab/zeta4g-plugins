# Zeta4G Pantry

[한국어](README.ko.md) · **Claude Code `0.3.0-beta.8` · Codex `0.3.0-beta.7`**

Keep a development checkpoint per checkout. Resume after interruptions and
verify approved handoffs against your own Zeta4G memory service.

Choose the package for the CLI you use. Each CLI installs
`zeta4g-pantry@zeta4g` from its own marketplace at the repository root.

| CLI | Install and configure | Package | Marketplace | Tests |
| --- | --- | --- | --- | --- |
| Codex | [Codex guide](docs/codex/README.md) | [plugins/codex](plugins/codex/zeta4g-pantry/) | [.agents/plugins](.agents/plugins/marketplace.json) | [tests/codex](tests/codex/) |
| Claude Code | [Claude Code guide](docs/claude/README.md) | [plugins/claude](plugins/claude/zeta4g-pantry/) | [.claude-plugin](.claude-plugin/marketplace.json) | [tests/claude](tests/claude/) |

## Try a disposable installation

From a trusted checkout with Git, Python 3.11+ and the CLI under test, run
the command for your host. Each test creates its own temporary profile.

```sh
python3 -B -m tests.codex.install
python3 -B -m tests.claude.install
```

Claude Code beta.8 reuses an existing user OAuth connection, including a
registered client and fixed callback port. [Register each checkout once](docs/claude/README.md#reuse-an-existing-oauth-connection)
to enable automatic handoffs. The two packages are versioned independently.

## One workflow per request

Both packages provide `setup`, `doctor`, `status` and `handoff`. Each has
eight native hooks. The optional personal `pantry` shortcut delegates to the
active host's handoff skill. That skill clarifies a development request once,
including after a resume. A prompt-only request returns a draft.

Register each checkout separately in each CLI. Give each client its own
device alias and session. A compatible plugin upgrade keeps the linked
personal skill in place. Review changed hooks in the relevant CLI.

## Use and distribution

Read [privacy](PRIVACY.md), [security](SECURITY.md) and the
[license](LICENSE). Personal use and internal use on infrastructure you
control are permitted. Providing a hosted, managed, SaaS or cloud service
to others requires separate written permission, even when free. Previous
[Apache-2.0](LICENSE-APACHE) grants remain in effect. The server is licensed
separately.
