# Verification

## Local checks

Use Python 3.11+, PyYAML, Git and Codex CLI. On Linux, install the system
`bubblewrap` package for the sandboxed checkpoint commands in the native
session and paired session tests. On Ubuntu 24.04, check the
[Codex prerequisites](https://developers.openai.com/codex/concepts/sandboxing#prerequisites)
for the `bwrap-userns-restrict` AppArmor profile. From the repository root run

```sh
python3 -B -m unittest discover -s tests -t . -v
# With an explicit public CLI and a synthetic HTTPS peer
python3 -B -m tests.cli_delivery /absolute/path/to/z4g
python3 -B -m tests.codex.install
python3 -B -m tests.codex.titles
python3 -B -m tests.codex.session
# With both CLIs on Linux and a working bubblewrap sandbox
python3 -B -m tests.paired_session
python3 -B -m tests.codex.integration CodexMemory.test_simulated_stdio \
  CodexMemory.test_shared_manual_stdio CodexMemory.test_personal_manual_stdio
```

Run Python with `-B` to keep the plugin free of bytecode caches. Install
PyYAML in a development environment if necessary. The plugin itself uses
the standard library. These checks use temporary homes, synthetic settings
and disposable repositories. They require no OpenAI account, Zeta4G license
or external model request. The native session uses a loopback HTTP fixture.

| Check | What it exercises |
| --- | --- |
| Package | Marketplace identity, version, licenses, five skill manifests, ten hook commands and the exact included files |
| Setup and doctor | No-write preview, private permissions, exact checkout grants, malformed connections and redacted local checks |
| Global delegation | Fresh and legacy entries, preserved device checks, rollback, unsafe paths, duplicate plugins and simultaneous delivery across resume and upgrade |
| Lifecycle and recovery | Checkout and subject isolation, interrupted saves, confirmed readback, independent knowledge, context limits and changes after review |
| Checkpoints | Rejected helper commands replayed through PostToolUse, redacted hints, unchanged state, protected titles and handoff examples |
| Denial reasons | One fixed message per cause on each host, the original reports, unchanged private state and no echo of rejected text |
| Account repository | Trusted roots, owner IDs, Git history, worktree links, exclusions, connection drift, single-use results and an offline global path gate |
| Account folders | Clean homes, empty policy request, exact folder and owner pairs, excluded worktrees, revocation, replay, stable aliases, legacy profiles and the offline gate |
| Paired clients | Different temporary homes, one simulated GitHub query and registration check per client, two scoped reads per client and independent reports |
| Work records | Exclusions, native boundaries, local reports, simultaneous stops, registered-value masking, retries and original session verification |
| Native session | Disposable App Server, local scripted model, two scoped reads and a local work report without a native write |
| Stdio fixture | A synthetic MCP subprocess, scoped manual grants and readback, local startup and shutdown without starting a bridge |
| Personal mode | Two devices in one project, independent sessions, bidirectional lookup, wrong owner or device, read-only access, consent, interrupted saves, beta.4 migration and mixed local policies |
| Shared-only mode | Explicit manual opt-in, account mode changes and missing modes, read-only and consent gates, origin and ID pairs, mixed scopes, stale grants, lost replies and readback without a session |
| Goal contract | Outcome-to-task coverage, same-revision evidence, blockers, exact PR links, and installed helper refusing an unverified goal |
| Installation | Actual Codex install and discovery, one global setup, reinstall, changed handoff at a new version with an unchanged global entry, and plugin removal |
| Title ownership | Actual App Server threads, later edits, opt-in protection, switching modes and explicit renames |
| Simulated round trip | Actual App Server calls to a synthetic peer, a single turn across compaction, no extra writes and independent saves |
| Public CLI (manual) | Secret lookup and masking with a synthetic HTTPS peer, encoded batch sizes, refusals and retryable errors |

The [CI workflow](../../.github/workflows/ci.yml) runs the automated checks on Linux
x86-64, Linux ARM64 and Apple Silicon macOS. The native session runs on
Linux x86-64 in CI. No repository secrets are required.
A passing fixture test does not establish that a production server is available.

## Live Zeta4G integration

This separate test needs `zeta4gd`, `zeta4g-mcp`, Codex CLI, OpenSSL and
a valid **offline test registration** supplied by absolute path in
`ZETA4G_REGISTRATION_FILE`. A v2 lease is not an offline registration.
Use an isolated machine or network namespace. The test uses unauthenticated
local-test mode on loopback, which other local processes could reach.
Never point it at production data or commit a registration.

```sh
python3 -B -m tests.codex.integration
```

The fixture starts a temporary Base, registers its agent-memory ontology,
initializes the constraints and runs the real memory bridge. The suite
passes tool calls through a temporary Codex App Server, then replays their
inputs and responses through the plugin. It checks independent knowledge, idempotent
saves, interruption before readback, scoped search in a fresh thread, the
absence of an unsolicited session link, read-only access and connection failures. No model
call or external memory service is needed. A separate case adds an independent
incident ontology.

The HTTPS test uses a temporary CA and loopback TLS listener in front of the
memory bridge. It checks certificate validation and bearer authentication.
It does not exercise production workload certificates or registration renewal.

## Before declaring a stable release

- Run the CI matrix and the isolated live suite against the target Base build.
- Try setup, hook trust, resume, a reviewed personal save, recovery and removal
  in fresh Linux and Apple Silicon macOS profiles.
- Verify the documented Homebrew paths, TLS and authentication on those hosts.
- Review package contents, licensing and privacy. Keep the GitHub package and
  the proposed OpenAI directory submission separate.
