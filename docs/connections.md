# Connect your Zeta4G memory service

Use one connection named `my-zeta4g` per Codex profile. Check `codex mcp list`
before changing anything. Reserve the normalized name `my_zeta4g` as well.
Do not configure a second server with that alias. Use a separate OS account or isolated environment
for unrelated personal and organizational data. Never put credentials, keys,
registration files or a real workflow policy in the repository.

## Local Base and stdio

Finish [Base registration and startup](homebrew.md). Use a dedicated memory
database. The database administrator must provision the agent-memory ontology,
the MCP service identity and TLS trust before use. Check the schema with
`zeta4g-mcp --memory-schema`. Run `zeta4g-mcp --memory-init` once with the
configured database URL and workload credentials, before setting any listener
or policy options. This creates constraints. Back up existing data first.

Use a private directory outside the checkout. Replace the examples with your
own absolute paths, project and server settings. Set each JSON file to mode
0600 and the containing directory to 0700.

```sh
umask 077
mkdir -p "$HOME/.config/zeta4g-workflow"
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
The following file is the plugin's separate, user-owned
`~/.config/zeta4g-workflow/policy.json`. Use the canonical Git root and the
same executable, URL and bridge policy as above.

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

## Your own remote server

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

In the workflow policy above, omit `bridge` and `memory_policy` and set
`url` to that same full HTTPS endpoint. This selects the remote transport.
No endpoint is supplied by the plugin. The only plaintext transport permitted
for integration tests uses numeric IPv4 loopback and an explicit port.

## Verify and optionally automate

Restart Codex in the registered root. Check the server in `/mcp`, request
`memory_projects`, and verify your project is present. Confirm access with
`memory_context` using `shared=false`. If unavailable, check permissions,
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
