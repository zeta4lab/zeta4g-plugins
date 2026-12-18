# Verification

Run from the checkout with Linux, Git, Python 3.11+, PyYAML and Codex CLI.
Use a disposable environment for all server tests.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/install.py
python3 -B tests/titles.py
```

The unit tests execute declared commands with synthetic event envelopes.
The installation check asks Codex to install the checkout into a temporary
profile and list skills and hooks. It leaves trust pending. The title check
creates a disposable thread and uses official App Server calls.

## Live Zeta4G integration

This developer test requires `zeta4gd` and `zeta4g-mcp` on PATH and an
existing valid offline test registration supplied by absolute path in
`ZETA4G_REGISTRATION_FILE`. Use an isolated machine or network namespace.
The Base fixture uses unauthenticated local-test mode on loopback, which
other local processes could reach. Never point it at production data.
Do not use a v2 lease as an offline registration file.

```sh
python3 -B tests/integration.py
```

The suite creates temporary data directories and a private Codex home.
It exercises the real database, MCP bridge and App Server tool calls, then
replays their inputs and results through the plugin commands. It covers
session reuse, personal saves, idempotent retries, search, readback, closure,
access failures and recovery. It does not need a model request. The test
does not contact an external memory service or change your global hooks.

The HTTPS case also requires OpenSSL. It creates a temporary CA and a
loopback TLS listener in front of the real memory bridge, verifies the
certificate and exercises bearer authentication. The ontology case adds an
independent incident model to the disposable Base server and reads it back.
