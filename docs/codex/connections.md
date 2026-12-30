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

The [setup skill](../../plugins/codex/zeta4g-pantry/skills/setup/SKILL.md) can preview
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

**Linked Git worktrees** follow the registration of their main checkout,
wherever the worktree is. Pantry checks the Git directory, common directory
and reverse link on every hook. A copied `.git` file, a separate clone, a
submodule or a surrounding directory inherits nothing. `updates --auto` and a
checkout's personal autosave choice also apply in the worktree. Run
`updates --ask` or `autosave --disable --apply` in the worktree to change that
worktree only. Turning a choice off in the main checkout also turns it off in
worktrees without their own choice.

To give one worktree different settings, register it there. Add
`--worktree-of "/absolute/path/to/primary"` to both setup commands, which
writes `"worktree_of"` in an entry under the linked root. That entry replaces
the inherited registration, for example with `--memory-scope local`, and does
not follow the main checkout's local approvals. A path in the device profile's
exclusions is never inherited. Local checkpoint files stay separate per
worktree. After you move into a worktree during a conversation, memory calls
start with your next prompt.

A device with the global `pantry` skill checks paths with an installed copy of
the checker. Repeat `setup-global --apply` with your original options after
updating the plugin so that it recognizes worktrees too.

## Your own remote server

### Codex OAuth (recommended)

For one owner using several clients, use the **same full HTTPS MCP endpoint**
ending in `/oauth/mcp`, the same account and the same exact project. Use a
distinct device alias and sign in independently on each device. Never copy
token files or session IDs between clients. A remote HTTPS connection can be
personal even when several clients use it. Separate users need their own
accounts and authorized project grants.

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
OAuth uses manual sessions. Codex handles approvals and authentication.
The preview checks the local mapping. When memory use is permitted,
verify the [mode and project](#manual-memory-scopes) before sending context
or search requests. A write binding still requires effective write rights
for that exact project without outstanding consent.

For scripts and agents, run the installed helper with `doctor --json`.
It reports the project, requested access and transport. The value
`"live_mcp": "not_checked"` means that server access remains unverified.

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

## Manual memory scopes

For a new version 2 profile add the chosen `--memory-scope` to both the
setup preview and its approved `--apply` command. Choose each root
individually and keep `automatic_sessions` off. A local skill's path approval
such as `scope=personal` only authorizes a checkout. The checkout's
`mode=read` or `mode=write` limits access. Its `memory_scope` determines
the required account mode, query flags and record audience.

| `--memory-scope` | Required `memory_projects.mode` | Context and search | Exact PR query | Approved save |
| --- | --- | --- | --- | --- |
| `personal` | `personal` | `shared=false` | `shared_only=false` | `scope=personal` |
| `shared` | `shared` | `shared=true` | `shared_only=true` | `scope=shared` |
| `local` | Skip MCP | None | None | Local checkpoint only |

For example, this checkout may read personal records in one project.
It cannot save records or start a session.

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
      "memory_scope": "personal"
    }
  }
}
```

### One owner on multiple devices

For personal OAuth writes, [approve personal folders and GitHub owners](../account-repositories.md).
Approve the home-relative folder and GitHub owner pair in the browser once.
The installed hook can request `pantry_workspaces` with empty arguments.
Only a local match leads to GitHub verification and a `pantry_repository`
request with the exact repository and workspace selectors. Existing device
folder profiles look up the repository alone first. To create a project they
must also match an account rule. Only the paired hook can request
`pantry_connect` with the two exact selectors.
The response must be paired with the original tool call. The project is
usable only after a matching `memory_projects` grant. Include the hook's
`repository_binding` on every memory request in this flow. An older server,
a denied creation or an unavailable GitHub check leaves the checkout
local. Do not retry with an empty binding. Existing manual checkouts keep
their own registration and normal argument list.

Select `personal` for clients of the same authenticated owner. Keep the
current project fixed even if the server lists other projects. Check
`memory_projects` first each working turn. Stop unless the response
confirms the required mode and the current project. Version 2 requires
one matching `project_access` row with role `read` or `write`. Pantry never
creates a missing project through a first save. A failed check clears
current grants and preview candidates. Keep outstanding receipts local
and review the approved connection. Never retry on another account or scope.

After confirmation, use `memory_context` and `memory_search` with the
current project and the explicit flag in the table. Omit agent, session
and history filters for cross-device recall. Previews may lack a scope.
Use `memory_get` with an observed project and ID pair or the current
project's pending save ID. Check the exact ID, project, active status
and configured scope before using any content.

For writes require local write access, effective `role=write`
and `write_consent_required=false` on the current project. Reuse only the
current thread's open session. Start a session only for authorized work
using the supplied request ID, project, agent and device. Obtain approval
for the exact project, audience and sanitized summary. With the optional
[personal autosave](../personal-autosave.md) approval the hook supplies the
save request ID for one eligible outcome. Account mode also supplies
`autosave_revision` and either `session_id` or `start_request_id`. A new
session in that mode belongs to the winning save. Keep `automatic_sessions=false`
and the original OAuth login. For manual saves use a fresh request ID.
Always set the scope explicitly. Verify the stored ID, active scope, project,
agent, device, type, title, content and outgoing `IN_SESSION` link to the
original session. Another device can read the record without using that
session. Keep session closure explicit.

To correct a personal record from a verified checkout, read it
with `memory_get`, approve the exact change and send `memory_update` with a fresh
request ID. The server creates a new active record and marks the old one as
replaced. Verify the new ID, kept fields, session link and link to the old ID
before another write. Shared records cannot be revised. Account-linked updates
require the current repository binding and approval for each change. Autosave
never sends an update. See [manual memory operations](../memory.md).

The host asks before each update. Run the installed `hooks/manage.py` with
`updates --auto` once in a checkout to stop the question in every client that uses
the same server there under a local registration. Codex and Claude Code then
also skip it for ordinary `memory_get` calls. History reads still ask.
A new server or project needs a new choice, and so does an approval from before
beta.17. It also covers linked worktrees that follow the checkout, and
nothing else outside it. `updates --ask` restores the question. New manual saves still ask.

### Shared-only memory

Use a separately approved shared account and project grants for distinct
users. The same turn, consent, candidate and receipt checks apply. A
shared search may include records of other scopes and records from other
authorized projects. Look up each candidate in its authorized origin
and accept only active `shared` records. Always save in the current
project. Project-only writes and automatic scope changes are disabled.
A personal account's write role never grants sharing.

### Upgrading a manual policy

Version 1 retains its implicit personal storage behavior. Keep version 1
for automatic sessions. Version 2 requires an explicit scope per root.
The beta.4 client only understands `shared` and `local` in version 2.
Upgrade all clients that read a policy to beta.5 or later before selecting
explicit `personal`. Never downgrade a policy to bypass verification.

Pause concurrent memory work, reconcile outstanding saves in the original
scope and back up the private policy outside the checkout. Review every
root with the owner. Preserve paths, worktree relationships, server pins,
access levels, identities and private permissions. For a version 1 migration
confirm all roots are manual before setting `version` to 2 and adding
`memory_scope` to each root. For version 2 change only the reviewed entries.

Run `doctor --json` in each checkout. Check `memory_scope`, `requested_access`
and, for networked version 2 roots, `required_server_mode`. Review the hooks
and refresh the conversation. The same binding preserves the local work,
title and open session ID. A policy change resets cached grants and proof.
A pending save or unconsumed receipt blocks a scope change. Restore the
original binding to reconcile it. Never transfer approvals or requests
between audiences. Existing records retain their original visibility.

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
Keep `memory_save` and `memory_update` subject to user review. If the host filters the token
from hook environments, use manual mode. Keep server-side permissions narrow
even when the hooks are enabled.
