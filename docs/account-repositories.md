# Approve personal folders and link GitHub repositories

[한국어](account-repositories.ko.md) · [Codex](codex/README.md) · [Claude Code](claude/README.md)

With Pantry `0.3.0-beta.12`, approve a folder and GitHub owner once in
your account. For example, `~/github/example` covers both
`/home/alice/github/example` on Linux and `/Users/alice/github/example`
on macOS. If your devices use different layouts, list each relative path.

| Where | What to do |
| --- | --- |
| Once per account | Approve personal folder and GitHub owner pairs |
| Once per repository | Link it to an existing personal project. Earlier registrations still work |
| Optional account choice | Enable [personal autosave](personal-autosave.md) and manage exclusions |
| Each client on each device | Install one plugin, review the hooks and check your existing user-level `my-zeta4g` OAuth and GitHub CLI logins |

Both the Zeta4G authorization server and MCP must support the
`pantry_workspaces` policy check. Zeta4G 1.5.0 supports device-specific
folders only. Use the default user profile with Git, Python 3.11+ and a
trusted [GitHub CLI](https://cli.github.com/manual/gh_api). Fresh devices
need no folder list, owner list, manual alias or copied profile. Pantry
generates a distinct per-client alias and preserves an existing pinned alias.

## 1. Approve folders and owners in your account

Ask the installed `setup` skill for the personal folder settings link.
For a manual check, set `PANTRY` to the absolute path of the trusted user
installation for your client. Never run a setup helper from the checkout.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" autosave --account
```

This prints the existing connection's settings link. Open it in your
browser, verify the service and account, then enter the complete list
under **Personal folders and GitHub owners**.

```text
~/github/example example
~/src/notes notes-owner
!~/github/example/private
```

- Each line pairs a folder with exactly one owner. The first folder above
  accepts only `example`. A line starting with `!` excludes a subfolder and
  its descendants for every owner.
- Choose personal parent folders you control on every device. Keep your
  home root, company work, shared or mixed folders and repositories
  themselves out of the list. Keep the plugin and `gh` outside these folders.
- Use up to 32 pairs and 32 exclusions. Paths have up to 12 segments and
  192 characters after `~/`. A segment starts with an ASCII letter or digit
  and uses up to 64 ASCII letters, digits, dots, underscores or hyphens.
  Folder names are case-sensitive. GitHub logins compare in lowercase.

Check the all-devices approval box yourself and select **Save personal
workspaces**. Existing repository registrations, autosave preferences and
OAuth connections stay in place. Reopen the page for each additional change.
Every submission consumes one form.

## 2. Register new repositories

Skip this step for an existing link. For a new one, check the trusted
clone's `origin` first. The following command sends the owner and repository
name to GitHub to verify numeric IDs and common history. Use the exact ID
of an existing personal project with write access.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" repository --project alpha --verify-current
```

Omit `--verify-current` with an existing device folder profile. The preview
only prints a registration line and a sign-in link. In **Personal repositories**,
paste the result in the format `github.com/OWNER_ID/REPOSITORY_ID alpha`
under **Registration line**, confirm personal use and select **Register
repository**. You can link up to 128 repositories. Repeating the same entry
preserves its binding.

## 3. Check an automatic connection

`doctor --json` runs offline. A report with `workspace_policy=check-at-runtime`,
`registration=check-at-runtime` and `memory_scope=local` awaits the live
checks on a development prompt. Chat, status checks and local-only requests
skip discovery.

1. The hook checks local limits. When it needs account rules, it asks for
   `pantry_workspaces` once with empty arguments. The optional Codex global
   gate's `scope=workspace` permits only this request.
2. The hook compares the actual path, owner and exclusions locally. On a
   match, it sends the candidate owner and repository name to GitHub,
   even before it knows if a registration exists. Use one github.com
   `origin` over HTTPS or Git SSH. One of the latest 100 default branch
   commits must occur among up to 4,096 local HEAD ancestors. Both a
   worktree and its primary checkout must meet the rules (verified host-managed
   linked worktrees under `<primary>/.claude/worktrees/<name>` and
   `~/.codex/worktrees/<id>/<name>` follow their primary checkout's workspace
   rule while still enforcing exclusions). Forks, archived
   repositories, extra remotes, URL rewrites and nested clones are ineligible.
3. At `scope=discovery`, use one `pantry_repository` lookup with the exact
   repository and workspace selectors from the hook. Only its paired result
   can activate the project. Include the resulting `repository_binding` on
   every memory call. Require `memory_projects` to confirm a single matching
   personal project with write access. Missing or failed checks keep work local.
4. Global and plugin skills share one workflow per prompt. Devices and
   clients keep separate sessions. When autosave is enabled, matching
   normalized summaries in one personal project resolve to a single
   original record and its original session. Both clients verify them.

## Existing profiles and removal

- Explicit local, read-only and shared checkouts and device-specific folder
  limits take priority. A profile with `workspace_policy=device` uses its
  own allowed folders and skips the account folder lookup.
- The global skill is optional on a fresh device. To refresh an older
  Codex offline checker, preview `setup-global --account-workspaces` and
  repeat with `--apply` after review. The helper preserves policies and
  stops on conflicting custom code. A different Python path on the first
  line of the older checker is not a conflict. Codex `doctor --json` reports
  `global_path_gate=review` when the helper needs attention. Other states
  include `absent` for plugin-only use and `device-only` for a previous checker.
  `ready` means the installed files match their receipt. An older checker can
  still report `ready` and reject linked worktrees with safe Git settings.
  Refresh it to use the new rules. The command also resumes discovery, so
  skip it if discovery should stay paused. Configure separate Claude profiles manually.
- For a device profile, keep using `setup-global` with `--personal-root`,
  `--github-owner`, `--device`, `--gh` and any `--exclude-root` paths.
  To pause discovery on one client, preview `setup-global --disable-repositories`.
  To restore it, preview `setup-global --account-workspaces`. Repeat either
  command with `--apply` after review.
- Choose **Clear personal workspaces** to revoke the account folder list or
  **Remove** to revoke a repository on the next server check. Remove and
  register again after a project or owner change. Existing records, logins and
  independent local approvals remain intact. To disable autosave alone, use the
  account exclusion list or the checkout's `autosave --disable` option.
