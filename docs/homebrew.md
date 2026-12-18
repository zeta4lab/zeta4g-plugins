# Install Zeta4G Base with Homebrew

Choose the path that fits your setup.

| Goal | Where to start |
| --- | --- |
| Draft or review a handoff in the current chat | Install only the [Codex plugin](../README.md). |
| Use an existing authorized memory service | Skip Base installation and [configure your connection](#connect-to-your-own-memory-service). |
| Run Base on your own machine | Follow the steps below on the machine you control. |

## Install on a new machine

The [official tap](https://github.com/zeta4lab/homebrew-tap) supports Apple
Silicon Macs and Linux on ARM64 or x86_64. Install [Homebrew](https://brew.sh/)
first. Follow its shell setup instructions so the Homebrew bin directory
is on PATH. Run these commands as your normal user.

```sh
brew update
brew install zeta4lab/tap/zeta4g
z4g --version
zeta4gd --version
zeta4g-mcp --version
zeta4g-index --version
```

The formula provides the CLI, Base server, MCP bridge and indexer. Base has
separate [registration terms](https://license.zeta4.net/terms). Read the
[privacy notice](https://license.zeta4.net/privacy) before registering.

### First initialization and registration

For a **new** Homebrew installation, check that you intend to use the Homebrew
data directory. If you already have a data directory or an installation key,
follow the existing installation section instead.

```sh
export ZETA4G_HOME="$(brew --prefix)/var/zeta4g"
z4g server init --edition base
z4g setup
z4g setup --status
```

Complete the email verification in the same terminal. Keep the sign-in link,
registration and installation key private. Do not paste them into a chat.

### Existing installation

Check your configured data directory and registration before changing anything.

```sh
brew list --versions zeta4g
z4g setup --status
```

Keep the data directory and installation key. Before upgrading, back up the
data and stop the service using its existing service manager. Follow the
[tap upgrade instructions](https://github.com/zeta4lab/homebrew-tap#upgrading-and-running-the-service).

### Database and memory service

Configure authentication and TLS before starting Base. If you use Homebrew
Services with the default data directory, run the following after configuration.

```sh
brew services start zeta4g
brew services info zeta4g
```

This starts the database only. The operator must separately provision the
memory schema and service identity, restrict project access and configure a
memory-only bridge. Check `zeta4g-mcp --help` for `--memory-init`,
`--memory-policy` and `--memory-accounts`. Use a separate memory database
when existing graph constraints could conflict. Start with read access.
Running the bridge without a memory policy can expose general graph tools.

## Connect to your own memory service

The plugin has no default host, proxy or account. An existing approved Codex
connection can be used as-is. Otherwise, for an operator-provided HTTPS
memory endpoint, have your secret manager supply `Z4_MEMORY_TOKEN` to the
Codex process. Set `Z4_MEMORY_URL` to your own approved full HTTPS URL ending
in `/mcp`. Never put credentials in the URL or include them in Git.

If the Zeta4G CLI is installed, check access with `z4g memory projects`.
Stop if the expected project is missing. Verify the URL and token belong to
the same environment before making a request.

To register a new connection in Codex, choose an unused name. The example
below writes to your Codex configuration. Check `codex mcp list` first.

```sh
codex mcp add my-zeta4g --url "${Z4_MEMORY_URL:?Set your approved HTTPS memory URL}" --bearer-token-env-var Z4_MEMORY_TOKEN
```

Start a new Codex session with the token available. Ask for a read-only check
of the authorized project before requesting a save. Use a separate credential
and connection for each trust boundary. The server must enforce these grants.
If you no longer need this example connection, use `codex mcp remove my-zeta4g`.
