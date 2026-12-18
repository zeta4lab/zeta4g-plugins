# Zeta4G Plugins

Carry a development task into the next Codex session. The **Zeta4G Workflow**
preview includes one skill, `zeta4g-workflow:handoff`. It helps you check
what changed, which tests ran and what to do next.

## Choose your setup

- **Chat only** — install the plugin below. No database is required.
- **Self-hosted** — [install Zeta4G Base with Homebrew](docs/homebrew.md)
  using `brew install zeta4lab/tap/zeta4g`, then initialize and register Base.
- **Existing server** — [connect your own memory service](docs/homebrew.md#connect-to-your-own-memory-service).
  No server address, shared account or hosted service is included.

## Install in Codex CLI

```sh
codex plugin marketplace add zeta4lab/zeta4g-plugins
codex plugin add zeta4g-workflow@zeta4g
```

Open a new Codex session in your repository. Try a handoff without a server.

> Use Zeta4G Workflow to draft a handoff in this chat. Include the tests
> still needed and the next step. Do not save it.

Paste the result into your next session and ask the skill to compare it
with the current working tree before continuing.

## Optional Zeta4G memory

If you already have an authorized Zeta4G memory MCP connection, identify the
connection and the exact project approved for this repository. Ask for a
project lookup or review a proposed personal summary before saving it.
Check the returned memory ID and verification result. An unavailable service
leaves you with a draft in chat.

This preview contains instructions only. It ships no server, credentials,
automatic hooks or background sync. It does not configure accounts or enforce
access controls. Set project permissions on the server. See [Privacy](PRIVACY.md).

## Development

The catalog is in [marketplace.json](.agents/plugins/marketplace.json).
Review the [skill](plugins/zeta4g-workflow/skills/handoff/SKILL.md) and
[manifest](plugins/zeta4g-workflow/plugin.json) before installation.

Run the package checks with Python 3.10+ and PyYAML installed.

```sh
python3 -m unittest discover -s tests -v
```

An isolated installation check also requires Codex CLI on PATH.

```sh
python3 tests/install.py
```

The next milestones are self-hosted connection validation and opt-in lifecycle
hooks. No official directory
listing is available yet.

## License

[Apache-2.0](LICENSE) covers the files in this repository. External services
and separately installed software have their own terms.
