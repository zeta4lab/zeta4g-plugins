# Install Zeta4G Base with Homebrew

For a local Pantry setup, run Zeta4G Base and its memory-only MCP bridge on
this computer. Install and register Base once. For an existing installation,
[check its status](#existing-installation) and keep its data. If you manage
a server elsewhere, use the [HTTPS guide](connections.md#your-own-remote-server).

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

Homebrew installs the binaries. The interactive `z4g setup` step obtains
the signed license required to run Base.

1. Choose the currency, review the terms and the transfer notice, and continue
   only if you agree.
2. Enter your email and paste the sign-in link into the same terminal.
3. After verification, the CLI stores the signed lease in
   `$ZETA4G_HOME/license-v2/lease.json`. Its installation key is
   `$ZETA4G_HOME/license-v2/install.pk8`. Keep both files and the login link
   private. No manual download or upload to Codex is required.
4. Verify the cached lease with `z4g setup --status` before starting Base.
   The running server refreshes it. See the [registration guide](https://github.com/zeta4lab/homebrew-tap#register-and-manage-base)
   for the trial, account and renewal terms.

Registration and renewal contact the licensing service. The plugin never
handles your sign-in link, license or installation key.

### Existing installation

Check your configured data directory and registration before changing anything.

```sh
brew list --versions zeta4g
z4g setup --status
z4g server doctor
```

The status check above applies to v2 enrollment. If your server uses an
explicit registration file or an older registration, verify it through the
existing server setup. Preserve the original key and registration. Do not
enroll again to fix a missing file.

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

Continue to [local memory setup and connection verification](connections.md#local-base-and-stdio).
