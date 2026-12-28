---
name: zeta4g-setup
description: Preview or apply a Zeta4G Pantry checkout registration for Antigravity CLI.
---

# Set up Pantry in Antigravity CLI

Reply in the user's language. Use the installed helper at
`~/.gemini/config/plugins/zeta4g-pantry/hooks/manage.py`. Replace HELPER with
its verified absolute path. Never run setup from a source checkout. Keep
credentials, transcripts and user settings private. Never create sessions,
register another checkout or change a connection as a side effect.

From the selected Git checkout use the user's project, label and a device
alias dedicated to this client. Preview before writing. Local checkpoints
need no server. A linked worktree already follows its registered main checkout.
Register it with `--worktree-of` and the approved main checkout only when the
user wants different settings there.

```sh
python3 -I -B "HELPER" setup --project alpha --label Example --device agy-workstation --memory-scope local
```

Add `--auto-title` to let `begin` set `[<label>] <title>` on an untitled root
conversation and `pivot` update only a Pantry-owned title over the local
loopback `ConversationService`. Existing or user-renamed titles stay protected.
For an already registered checkout, preview or toggle automatic titles without
re-registering:

```sh
python3 -I -B "HELPER" titles --auto
python3 -I -B "HELPER" titles --off
```

Repeat with `--apply` after review.

For remote memory verify the one user-level `my-zeta4g` connection in `/mcp`.
Specify the approved `--memory-scope personal` or `--memory-scope shared`.
Keep `--mode read` unless the user authorizes `--mode write`.

Keep the existing sign-in and definition intact. The helper accepts an HTTPS
`/oauth/mcp` address with an optional `oauth.clientId` and the optional
`X-Zeta4G-Memory-Consent: read-write` discovery hint, or a private local
`zeta4g-mcp` bridge whose policy names agent `agy`. A hint does not authorize
writing. A `my-zeta4g` entry in a workspace `.agents/mcp_config.json` is
refused. If the helper rejects a configuration, stop and diagnose it
privately. Do not remove options or change scopes to retry.

The policy is `~/.config/zeta4g-pantry/agy-policy.json`. Once the plugin is
enabled, its hooks deny `my-zeta4g` memory calls from unregistered and
local-only paths. After approval repeat the same command with `--apply`.
Review the four hook events in `/hooks` and run doctor in a new conversation.

Personal autosave, account-wide repository registration and automatic sessions
are not available in this client. Request individual approval for every save.

## Automatic approval of record updates

When the owner asks to stop the question before each `memory_update`, run this
once in the checkout. It covers every Pantry client that uses this server there
and in linked worktrees that follow the checkout, not conversations elsewhere.
Run it again after the server changes. `--ask` undoes it. In a worktree, either
option changes that worktree only.

```sh
python3 -I -B "$HOME/.gemini/config/plugins/zeta4g-pantry/hooks/manage.py" updates --auto
```

This CLI also applies its own permission setting. The user can allow
`mcp(my-zeta4g/memory_update)` there.
