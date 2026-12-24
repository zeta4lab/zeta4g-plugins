# Connect your Zeta4G memory service

Use one connection named `my-zeta4g` per Codex profile. Check `codex mcp list`
before changing anything. Reserve the normalized name `my_zeta4g` as well.
Do not configure a second server with that alias. Use a separate OS account or isolated environment
for unrelated personal and organizational data. Never put credentials, keys,
registration files or a real Pantry policy in the repository.

## Local Base and stdio

Finish [Base registration and startup](homebrew.md). Use a dedicated memory
database. Provision the MCP service identity and TLS trust before use.

### First-time administrator setup

For a **new, empty** database, register the agent-memory ontology before
initializing constraints and the search index. The schema POST replaces an
existing ontology with the same name. Back up existing installations and
follow the server's migration procedure for older data.

Run in a private directory outside the project. Supply the production database
URL in `ZETA4G_MCP_SERVER_URL`, its CA certificate path in `DATABASE_CA` and
the path to a private file containing the administrator's authorization header
in `ADMIN_HEADER`. Keep the file out of Codex and the MCP workload. The
administrator runs the first two commands after setting the umask.

```sh
umask 077
zeta4g-mcp --memory-schema > agent-memory.json
curl --fail --cacert "${DATABASE_CA:?Set the CA path}" \
  --header "@${ADMIN_HEADER:?Set the private header path}" \
  --header 'Content-Type: application/json' --data-binary @agent-memory.json \
  "${ZETA4G_MCP_SERVER_URL:?Set the HTTPS database URL}/api/ontology"
```

After the POST succeeds, run `zeta4g-mcp --memory-init` as the provisioned
MCP workload with the same server URL and its TLS environment from the example
below. Leave MCP listener and memory policy settings unset during initialization.
Keep administrator privileges out of the plugin and service identity.

### Configure the bridge

Use a private directory outside the checkout. Replace the examples with your
own absolute paths, project and server settings. Set each JSON file to mode
0600 and the containing directory to 0700.

```sh
umask 077
mkdir -p "$HOME/.config/zeta4g-pantry"
command -v zeta4g-mcp
```

For one approved project, a local `memory.json` for the bridge can contain

```json
{"subject":"developer-one","agent":"codex","projects":["alpha"],"role":"write"}
```

Use a distinct subject per user. Choose `read` for read-only access.
Configure the bridge in the user-level Codex `config.toml`. The executable must
be the absolute path to the installed `zeta4g-mcp`. Keep this argument order.
No inbound MCP port is needed. The URL is the loopback **database** listener.

```toml
[mcp_servers.my-zeta4g]
command = "/opt/homebrew/bin/zeta4g-mcp"
args = ["--server-url", "https://127.0.0.1:9044", "--memory-policy", "/absolute/private/memory.json"]

[mcp_servers.my-zeta4g.env]
ZETA4G_TRANSPORT_TRUST_DOMAIN = "example.org"
ZETA4G_TRANSPORT_CLUSTER_ID = "local"
ZETA4G_MCP_UPSTREAM_ROOTS_REF = "file:/absolute/private/db-ca.crt"
ZETA4G_MCP_UPSTREAM_CRLS_REF = "file:/absolute/private/db-ca.crl"
ZETA4G_MCP_WORKLOAD_ROOTS_REF = "file:/absolute/private/workload-ca.crt"
ZETA4G_MCP_WORKLOAD_CRLS_REF = "file:/absolute/private/workload-ca.crl"
ZETA4G_MCP_WORKLOAD_CERT_REF = "file:/absolute/private/mcp.crt"
ZETA4G_MCP_WORKLOAD_KEY_REF = "file:/absolute/private/mcp.key"
```

The database certificate must cover the loopback IP. Keep the private key
accessible only to the service identity. Do not set an MCP listener port.

### Bind a checkout

The [setup skill](../plugins/zeta4g-pantry/skills/setup/SKILL.md) can preview
and add a root from the connection above. See the [terminal demo](demo.md).
It defaults to read-only access. For manual configuration, the following
example shows an explicitly authorized **write** binding in the separate
user-owned `~/.config/zeta4g-pantry/policy.json`. Use the canonical Git root
and the same executable, URL and bridge policy as above.

```json
{
  "version": 1,
  "repositories": {
    "/absolute/path/to/checkout": {
      "label": "Example",
      "project": "alpha",
      "device": "workstation",
      "mode": "write",
      "url": "https://127.0.0.1:9044",
      "bridge": "/opt/homebrew/bin/zeta4g-mcp",
      "memory_policy": "/absolute/private/memory.json",
      "automatic_sessions": false
    }
  }
}
```

Use non-identifying labels. Project and device names start with a lowercase
letter and contain up to 49 lowercase letters, digits, hyphens or underscores.
Use a unique device alias per identity. Modes are `read` and `write`.
Changing a local bridge's subject isolates its checkpoints even at the same
policy path. A remote identity is opaque to the plugin. Change the device
alias or use a different OS profile when the remote account changes.

**Linked Git worktrees** require a separate entry under the linked root
with `"worktree_of": "/absolute/path/to/primary"`. From the linked checkout
add `--worktree-of "/absolute/path/to/primary"` to both setup commands.
Pantry checks the Git directory, common directory and reverse link. Neither
the primary root nor a surrounding directory grants access to another tree.
Two roots explicitly bound to the same project and identity can recall the
same server memories. Their local checkpoint files remain independent.

## Your own remote server

### Codex OAuth (recommended)

On both clients, use the **same full HTTPS MCP endpoint** ending in
`/oauth/mcp`. The transport is remote HTTPS even when Codex runs on the same
host as that service. Use the same account and exact memory project on both
machines, but use a distinct device alias for each Codex install. Log in
independently on each device; do not copy token files between them.

Check `codex mcp list` first. If `my-zeta4g` already points to the approved
endpoint, reuse it. If it points elsewhere, do not overwrite it until pending
handoffs are reconciled and the owner approves the change. For a new connection,
use your server's full endpoint, not the authorization issuer URL:

```sh
codex mcp add my-zeta4g --url "${Z4_MEMORY_URL:?Set the approved HTTPS OAuth MCP endpoint}"
# To sign in explicitly, or after the server asks for consent again:
codex mcp login my-zeta4g --scopes memory:read,memory:write
# On a headless host, use the same login command with --no-browser.
```

Request only `memory:read` for read-only use. Finish consent in the browser
as the account owner, and keep callback URLs out of chats and logs. The MCP
server advertises its OAuth issuer. Pantry does not copy, store or refresh
Codex OAuth tokens, and never runs its direct HTTP client for this route.
Use manual sessions; Codex handles approvals and authentication. The Pantry
preview checks the checkout mapping, not live OAuth consent. From Codex,
check `memory_projects` and `memory_context` before resuming. A write binding
does not grant write access: the server must report effective write rights
for that exact project without outstanding write consent.

For scripts and agents, run the installed helper with `doctor --json`.
It reports the project, requested mode and transport, but returns
`"live_mcp": "not_checked"`; use the native MCP checks above to prove access.

### Existing bearer-token connections

Register and run Zeta4G on a machine you control. Provision the memory schema,
TLS, server-side project grants and a separate bearer credential for each user.
Expose only the memory service at HTTPS path `/mcp`. Use a trusted certificate.
The client needs no local Base installation for this path.

Have a secret manager supply `Z4_MEMORY_TOKEN` to Codex and set
`Z4_MEMORY_URL` to your approved full HTTPS endpoint. Never place a token in
a URL, command argument, policy or chat. Register the connection once.

```sh
codex mcp add my-zeta4g --url "${Z4_MEMORY_URL:?Set your own HTTPS memory URL}" --bearer-token-env-var Z4_MEMORY_TOKEN
```

Use the [setup skill](demo.md) or, in the Pantry policy above, omit
`bridge` and `memory_policy` and set
`url` to that same full HTTPS endpoint. This selects the remote transport.
No endpoint is supplied by the plugin. The only plaintext transport permitted
for integration tests uses numeric IPv4 loopback and an explicit port.

## Shared-only memory

Version 1 policies keep their personal-memory behavior after an upgrade.
Sharing changes the audience of new records. Review each root and its server
grants before opting in. A separate path-approval field such as
`scope=personal` in a local skill is independent of this choice.

For a new manual profile add `--memory-scope shared` to both setup commands.
For checkpoints without memory access choose `--memory-scope local`.
Both require policy version 2. For example, the following binding can read
shared records and cannot save or start memory sessions.

```json
{
  "version": 2,
  "repositories": {
    "/absolute/path/to/checkout": {
      "label": "Example",
      "project": "alpha",
      "device": "workstation",
      "mode": "read",
      "url": "https://memory.example.invalid/oauth/mcp",
      "automatic_sessions": false,
      "memory_scope": "shared"
    }
  }
}
```

To migrate an existing manual profile, reconcile outstanding saves in the
original scope and back up the private policy outside the checkout. Stop
concurrent memory work. Verify that each root already uses manual sessions.
After updating Pantry, set the top-level `version` to 2 and explicitly mark
each reviewed entry with `"memory_scope": "shared"` or
`"memory_scope": "local"`. Preserve all paths, worktree relationships, server
pins, modes, identities, file ownership and private permissions. Do not opt
in an unreviewed project. If a root must continue using personal memories
or automatic sessions, keep its profile on version 1. Earlier clients reject
version 2. Adding a scope to a version 1 file is not a migration.

Run `doctor --json` in each checkout. Check `memory_scope` and
`requested_access` separately. Refresh the loaded hooks or reopen the
conversation. Existing local work, title ownership and the open session ID
stay with the same binding. The new scope requires fresh grant and record
checks. A pending save or unconsumed receipt blocks a scope change. Restore
the original policy to reconcile it. Never replay a private save as shared.

In shared mode, start each working turn with `memory_projects`. Use
`shared=true` explicitly for context and search in the current project,
without session or history filters. A search can include other scopes.
Only use a record after `memory_get` confirms the exact origin, ID, active
status and shared scope. The hook permits only candidates from a currently
authorized project observed in a recent result, or the current project's
pending save ID. Exact PR reads require `shared_only=true`.
For a reviewed write use `scope=shared` and the current project and device.
Verify the stored record and its original session link. Never switch scope
to retry. Local mode denies the reserved memory tools.

## Verify and optionally automate

The following personal-mode instructions apply to version 1. The automatic
hook transport is for the existing stdio and bearer
configurations only. For OAuth, leave `automatic_sessions` off; the handoff
skill uses native Codex MCP calls.

Restart Codex in the registered root. Check the server in `/mcp`, request
`memory_projects`, and verify your project is present. Confirm access with
`memory_context` using `shared=false`. This excludes cross-project recall.
Check the scope and status with `memory_get` before treating a same-project
result as personal. If unavailable, check permissions,
the project mapping and the database before retrying. Do not change identities
to bypass a denial.

By default the agent uses Codex tools with your normal approval settings.
To authorize automatic startup reads, set `automatic_sessions` to `true`
and explicitly approve the following narrow list in the same user-level
`config.toml`. In write mode this also authorizes session bookkeeping.
Omit the last two entries in read mode. Review the effect on all Codex
sessions using this server before changing tool approvals.

```toml
[mcp_servers.my-zeta4g.tools.memory_projects]
approval_mode = "approve"
[mcp_servers.my-zeta4g.tools.memory_context]
approval_mode = "approve"
[mcp_servers.my-zeta4g.tools.memory_get]
approval_mode = "approve"
[mcp_servers.my-zeta4g.tools.memory_session_start]
approval_mode = "approve"
[mcp_servers.my-zeta4g.tools.memory_session_end]
approval_mode = "approve"
```

In automatic mode the hook uses this approved subset directly through the
configured stdio bridge or HTTPS endpoint. It never sends a memory body.
Keep `memory_save` subject to user review. If the host filters the token
from hook environments, use manual mode. Keep server-side permissions narrow
even when the hooks are enabled.
