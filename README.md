# Zeta4G Workflow for Codex

> **[License for 0.2.0-alpha.1 and later](LICENSE)**
> Personal and internal organizational use on infrastructure you control is
> permitted. Offering this software or its functionality to third parties as
> SaaS, hosting, a managed service or a cloud service requires separate written
> permission, even if the service is free.

**Zeta4G is required.** This plugin uses Zeta4G project memory to resume work,
check past decisions and verify handoffs across Codex sessions. Run Zeta4G Base
on your computer or connect to a server you manage. The plugin includes no
database, hosted account, default endpoint or license key.

## Model your own memory

Zeta4G supports custom ontologies. For example, an operations team can model
incidents, root causes, fixes and regression tests as distinct classes, then
query which fixes still lack test coverage. Teams can define their own
properties and relationships in a separate database.

Workflow uses the built-in agent-memory ontology. In Zeta4G 1.0.0,
`memory_save` accepts eight types — `decision`, `discovery`, `bugfix`,
`constraint`, `preference`, `procedure`, `task` and `episode`. Inspect the
model with `zeta4g-mcp --memory-schema` and explore database modeling with
`z4g ontology --help`. Using new types through Workflow also requires a
compatible MCP tool schema and plugin support. Keep experimental models
separate from the built-in memory schema.

## 1. Set up Zeta4G

For a new local installation, follow the [Homebrew and license guide](docs/homebrew.md).
The first steps on a supported machine with Homebrew are

```sh
brew update
brew install zeta4lab/tap/zeta4g
z4g server init --edition base
z4g setup
z4g setup --status
```

Complete email verification in the terminal to obtain the signed Base license.
Then configure and start the database and provision its memory schema.
An existing installation keeps its original registration and data.

For a server you already operate elsewhere, follow the [remote connection
guide](docs/connections.md#your-own-remote-server). The registration and
database setup belong on the server machine.

## 2. Connect Codex

[Configure one Zeta4G memory connection](docs/connections.md) named
`my-zeta4g`. Use a local stdio bridge by default. A user-operated HTTPS
endpoint is also supported. Bind each trusted Git root to its permitted
project in the private workflow policy. Test the connection before saving
any handoff.

## 3. Install and review

Install the development preview from GitHub.

```sh
codex plugin marketplace add zeta4lab/zeta4g-plugins
codex plugin add zeta4g-workflow@zeta4g
```

For local testing, run the first command from the checkout root with
`"$PWD"` in place of `zeta4lab/zeta4g-plugins`. Use one marketplace of this
name at a time.

Open `/hooks`, inspect each of the eight plugin commands and trust only
the ones you accept. Start a new session in the registered repository.
See [lifecycle and recovery](docs/lifecycle.md) for runtimes and limitations.

> Check the Zeta4G connection for this repository. Resume my last personal
> handoff and tell me which checks still need to run.

Review the target and sanitized summary before authorizing a save. A verified
save includes a memory ID. If Zeta4G is unavailable, checkpoints can help
recover interrupted work. The handoff remains unverified until reconnected.

## Development and licensing

See [verification](docs/testing.md), [privacy](PRIVACY.md) and [security](SECURITY.md).
The [Workflow license](LICENSE) allows personal and internal organizational
use, including self-managed remote infrastructure. Third-party SaaS, hosted,
managed or cloud service provision requires separate written permission, even
when free. Earlier [Apache-2.0](LICENSE-APACHE) grants remain in effect.
The server is separately licensed under the terms distributed with its build.
