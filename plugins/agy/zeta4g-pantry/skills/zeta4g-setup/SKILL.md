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

## Approved personal folders

With an existing user-level `my-zeta4g` HTTPS OAuth connection, trusted GitHub
CLI and a current account rule for a folder and GitHub owner, a
request can connect a fresh repository to an empty personal project. The
first checkpoint can set a title. Discovery itself creates no local
registration or work session. The account owner
can review **Personal folders and GitHub owners** in the issuer's settings.
Keep company, shared, excluded and ambiguous folders out of discovery.
Never run discovery or call `pantry_connect` during setup.

## Explicit checkout registration

From the selected Git checkout use the user's project, label and a device
alias dedicated to this client. Preview before writing. Local checkpoints
need no server. A linked worktree already follows its registered main checkout.
Register it with `--worktree-of` and the approved main checkout only when the
user wants different settings there.

```sh
python3 -I -B "HELPER" setup --project alpha --label Example --device agy-workstation --memory-scope local
```

Add `--auto-title` to set `[<label>] <title>` in the user's language on a
recognizable first request without another command. When the CLI omits
the local service details, the hook can store a title for a verified new
conversation. In `replace` mode it treats a title-only file created and seen
within the first two seconds as host-generated. Use `--preserve` to protect
even manual titles set during startup.
With the local `ConversationService`, default `replace` mode can overwrite
existing titles and later edits. Use `--preserve` to keep both or `--replace`
to switch back. Explicit `stage="protect"` requests apply in either mode.
For an already registered checkout, preview or toggle automatic titles without
re-registering:

```sh
python3 -I -B "HELPER" titles --auto
python3 -I -B "HELPER" titles --auto --preserve
python3 -I -B "HELPER" titles --auto --replace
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
enabled, its hooks deny `my-zeta4g` memory calls from unverified and
local-only paths. After approval repeat the same command with `--apply`.
Review the five commands across four events in `/hooks` and run doctor in a new conversation.

## Personal work records

Explain that all requests in an eligible personal write checkout can become
training material in the owner's service. Records can include the original
prompt, assistant messages, tool input and output, Git references and
reports. The sender masks only known registered values before sending.
An unset preference permits records. Honor “do not save”, “local only”,
account disable and project exclusions. Shared, read-only, outside, local
and unregistered work stays out of the queue.

Use matching memory v2 builds on every device. The general command
`z4g memory brief` must be available. Only the sender checks the bound
project with `brief --stdin` before delivery. A missing binding, an
account mismatch or a failed check stops uploads. The agy model can see
`unset` even if its owner disabled saving. The personal CLI checks again.

Use a separate `z4g` OAuth login on each device. Delivery requires a
verified account repository binding, matching write access, `records` for
the agent and project secret access. Never ask for credentials. The private
plaintext queue can hold a report or a fallback prompt after a policy check.
It expires work on later activity after seven days. Missing CLI, login or
service access must not interrupt the task.

Preview `autosave --disable` in the affected checkout. Add `--apply` only
when requested. This clears pending work here for the selected profile.
Use `--inherit` to remove an override. A local `--enable` never overrides
an account exclusion.

## Automatic approval of record updates

When the owner asks to stop the question before each personal `memory_revise` edit, run this
once in the checkout. It covers every Pantry client that uses this server there
and in linked worktrees that follow the checkout, not conversations elsewhere.
Run it again after the server changes. `--ask` undoes it. In a worktree, either
option changes that worktree only.

```sh
python3 -I -B "$HOME/.gemini/config/plugins/zeta4g-pantry/hooks/manage.py" updates --auto
```

This CLI also applies its own permission setting. Keep host prompts in
place. A tool-wide rule would cover more than approved edits.

## Manage explicit registrations

Use this installation's helper with `list --json` to identify the current entry.
Preview `edit` with only the requested label, project, device, mode or memory scope.
Preview `remove` for the current explicit registration or `prune` for missing
checkout directories. Explain any inherited or account access that could
resume after removal. Keep the private backups local. Apply only the reviewed
changes with `--apply`, then check the list and doctor again.

## Optional local handoff

Cross-client recall is off by default. If requested, preview
`python3 -I -B "HELPER" recall --enable` in the registered personal checkout.
Explain that this shares just the unfinished goal and next step with other
installed clients in the same private profile, checkout, project and server.
After approval add `--apply`. Check `cross_client_recall` with `doctor --json`.
Use `recall --disable --apply` to stop sharing and clear the local previews.
This choice is independent of autosave and never grants memory access.
