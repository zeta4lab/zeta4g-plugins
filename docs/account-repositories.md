# Register a personal GitHub repository once per account

[한국어](account-repositories.ko.md) · [Codex](codex/README.md) · [Claude Code](claude/README.md)

With Pantry 0.3.0-beta.11 or later, one owner can use the same personal
project from verified clones and linked Git worktrees on different machines.
Local folder names may differ.

| Choice | When |
| --- | --- |
| Install one user plugin, review its hooks, sign in and select personal folders and GitHub owners | Once per client and device. Review any changes |
| Link a GitHub repository to an existing personal project | Once per repository in the owner's account |
| [Personal autosave](personal-autosave.md) | Optional, once per account. Existing decisions and exclusions still apply |

Both the Zeta4G authorization server and MCP must support account repository
registration. Version 1.4.0 alone lacks this feature. Keep the existing
user-level `my-zeta4g` OAuth connection on each client. You need a personal
account with write access to a project that already exists.

## 1. Select the trusted personal workspace on each client

Ask the installed `setup` skill for a workspace preview. For manual setup
set `PANTRY` to the absolute path of the active user installation. Use Git,
Python 3.11+ and a trusted [GitHub CLI](https://cli.github.com/manual/gh_api)
signed in to github.com. Never run the helper from a repository copy.

Replace the example values. Use a different alias for each client on each
machine. Keep an existing alias if your global path policy pins it.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" setup-global \
  --personal-root "$HOME/personal" --github-owner example \
  --exclude-root "$HOME/personal/private" \
  --device laptop-codex --gh "$(command -v gh)"
```

- Select an existing parent folder inside your home under your exclusive
  control. Keep Git repositories, your home itself, company folders,
  shared folders and mixed-use areas out of the root list. Keep the plugin
  and `gh` outside these folders. Repeat folder, exclusion and owner flags
  for multiple values. Specify the full set again for changes.
- A development prompt can send an eligible owner and repository name to
  GitHub before account registration is known. Exclude sensitive subfolders
  before enabling the feature.
- Review the OAuth address, installation and folder list. Apply the same
  command with `--apply`. This creates or reuses the global link. Codex
  also checks the global path helper. A conflicting custom helper stops
  setup. Restart the client and review changed hooks separately.

## 2. Register once from a trusted clone

Use the exact existing personal project ID.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" repository --project alpha
```

The preview checks numeric GitHub owner and repository IDs and common
history. It displays a registration line and an account settings link.
Check the issuer and sign in yourself. Paste the line in the format
`github.com/OWNER_ID/REPOSITORY_ID alpha`, confirm personal use and press
**Register repository**. You can link up to 128 repositories. Repeating
the same entry preserves the binding. Other clients and machines can skip
per-checkout setup.

## 3. Verify or remove a link

- `doctor --json` reports `configuration=workspace`,
  `registration=check-at-runtime` and `memory_scope=local` offline.
  On a development prompt, the hook checks GitHub and looks up a single
  fingerprint of the numeric pair. The Codex global gate's `scope=discovery`
  allows only this lookup. After the matching hook confirms the binding,
  include it on every memory call. `memory_projects` must confirm exactly
  one matching personal project and a write grant. Missing or failed
  checks leave work local.
- Use one github.com `origin` over HTTPS or Git SSH. A commit from the
  latest 100 default branch commits must occur among up to 4,096 local
  HEAD ancestors. Both a worktree and its main checkout must be in approved
  folders. Forks, archived repositories, extra remotes, URL rewrites, nested
  clones and stale or shallow histories without a match are ineligible.
- Explicit registrations keep their existing permissions, including local,
  read-only and shared scopes. Each client uses a separate session. When
  both autosave the same normalized summary in one personal project, the
  server keeps one original. Both clients check it and its session link.
- Choose **Remove** in account settings to revoke the link on the next
  server check. Remove and register again after a project or owner change.
  Existing records, logins and independent local approvals remain intact.
  To stop discovery on this client, preview `setup-global --disable-repositories`
  and repeat with `--apply`. To disable autosave alone, use the account
  exclusion list or the checkout's `autosave --disable` option.
