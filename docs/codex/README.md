# Zeta4G Pantry · Codex

[한국어](README.ko.md) · [Connection guide](connections.md) · [Recovery](lifecycle.md) · [Installation demo](demo.md)

Save a decision in Codex and pick up the work in your next session. Pantry
pairs a local development checkpoint with a handoff you can verify against
your own Zeta4G memory service.

**Version `0.6.2`** · Codex CLI · Git · Python 3.11+
Linux and Apple Silicon macOS are the test targets. See [verification](testing.md)
for what has run. This checkout is under development.

> **[License](../../LICENSE)** — Personal and internal organizational use on
> infrastructure you control is permitted. Providing the software or its
> functionality to others as SaaS, hosting, a managed service or a cloud
> service requires separate written permission, even when free.

For personal OAuth writes, [approve folders and GitHub owners once per account](../account-repositories.md)
to connect eligible repositories. On servers with `pantry_connect`, the first
development request can create an empty personal project and set the thread
title. The same guide covers updating an older offline path checker. Follow
the manual instructions below for local, read-only, shared or individual grants.

[Optional cross-client handoff and previous sessions](../registrations.md#pick-up-work-in-another-client) · [Work records and opt-out](../personal-autosave.md)

**This checkout uses [memory v2](../memory.md) and work records.** Switch
the server, `z4g` and Pantry together. Published 0.6.2 saves summaries.

## How a handoff works

```mermaid
flowchart LR
    Start["1 · Start<br/>Check the project and resume"] --> Title["2 · Title<br/>Apply the chosen title policy"]
    Title --> Work["3 · Develop<br/>Implement, test, review"]
    Work <--> Context["4 · Checkpoint<br/>Recover after interruption"]
    Work --> End["6 · Finish<br/>Check results and hand off"]
    Memory[("5 · Zeta4G MCP<br/>Reviewed decisions")] -->|Recall| Start
    End -->|Approved save and readback| Memory
```

Ten [hook commands](lifecycle.md) handle nine Codex events. After an update,
review all ten, including the Bash guard, in `/hooks` and renew trust on
each device. Start a new session. Optional `titles --auto` defaults to
`replace`. Add `--preserve` to protect existing names and later edits.

Every request follows the same workflow. Questions and reviews can also
be recorded. Check the [work record policy](../personal-autosave.md)
before the first request. Keep working locally if delivery fails.

For every request, [handoff](lifecycle.md#automatic-prompt-optimization)
clarifies the goal, constraints and completion checks once in the current model.
It reuses that work when global `pantry` is also active. Asking only for a
better prompt returns a draft without executing the task inside it.

For direct memory calls, [choose a scope per checkout](connections.md#manual-memory-scopes).
One person can use the same project on multiple devices with
`--memory-scope personal`. Give each device its own alias and session.
Use `shared` only for a separately approved audience, or `local` to keep
checkpoints without MCP. Version 2 requires a matching server mode and
current project access before recall or storage. On each request use
`memory_brief` without `project`, then with the project and explicit scope
flag. Use the v2 server, CLI and plugin together. An upgrade leaves existing records and permissions intact.

## Install the GitHub preview

Use the checkout containing `plugins/codex/zeta4g-pantry`. From the repository root
run the following in a trusted shell.

```sh
codex plugin marketplace add "$PWD"
codex plugin add zeta4g-pantry@zeta4g
```

Once your chosen GitHub branch contains this package, you can use
`codex plugin marketplace add zeta4lab/zeta4g-plugins` in place of the first
command for the default branch. Use one source named `zeta4g` per profile. If a development copy such as
`zeta4g-local` is also installed, leave only the intended Pantry copy enabled.
The source name does not decide where memory is stored. Keep any pending
handoff in the old copy until it is reconciled; switching the enabled copy
does not migrate local checkpoints.
To try a disposable install first, run `python3 -B -m tests.codex.install`.
[See the expected output and removal steps](demo.md).

## Link global Pantry once per device

To use `$pantry` as a shortcut, ask `zeta4g-pantry:setup` to preview the
[one-time link](demo.md#one-time-global-setup). This also works on an
already registered device. Review the proposed change before applying it.
The global skill keeps existing device checks and delegates the workflow
to one active `zeta4g-pantry:handoff`. It adds no hooks.

For most compatible releases, update only the plugin. Version `0.6.2` adds a
`PreToolUse` guard for Bash commands that name the `z4g` login file.
After updating, Codex asks you to trust the hooks again. Review them in
`/hooks` before reopening Codex. The guard cannot block calls until you
trust it. The global file stays in place. The
[doctor skill](lifecycle.md#global-delegation) checks the link and
flags duplicate enabled plugins. Each device keeps its own permissions,
credentials and checkpoint data.

If you already use the optional Codex global path checker for account
discovery, [refresh that checker](../account-repositories.md#existing-profiles-and-removal)
to pick up the new linked worktree rules. An older checker can still report
`ready`. Plugin-only setups need no global installation. Keep your OAuth login.

## Move from the Workflow preview

Back up your private policy and finish or reconcile pending memory saves before
switching. Remove `zeta4g-workflow@zeta4g`, refresh the GitHub marketplace, then
install Pantry. Reuse the existing approved `my-zeta4g` connection and verify
your exact project and checkout with the setup and doctor skills. Review the
Pantry hooks anew. Do not delete your Zeta4G data or old pending checkpoints
to force a clean installation.

## Connect a project

1. **Choose your Zeta4G installation.** For a new local database follow
   [Homebrew and Base registration](homebrew.md). For a server you run
   elsewhere use the [HTTPS guide](connections.md#your-own-remote-server).
   The plugin includes no database, hosted account, endpoint or license key.
2. **Configure one user-level MCP server** named `my-zeta4g` using the
   [connection guide](connections.md). Reserve this name for Pantry.
   Select a memory-only service with the minimum project grants you need.
3. **Open the intended checkout in Codex.** Ask the setup skill to preview
   your project, label, device alias and approved memory scope. It defaults to read access. Approve the exact root before applying. Linked Git
   worktrees [follow this registration](connections.md#bind-a-checkout).
4. **Inspect the ten commands in `/hooks`** and trust only those you accept.
   Check both `PreToolUse` entries, one for MCP and one for Bash.
   Restart Codex in the registered root. Check `/mcp` and ask for a live
   project check. Verify the configured scope before using a record.

| Skill | Try asking Codex |
| --- | --- |
| `zeta4g-pantry:setup` | “Preview read access for project alpha on this checkout. Use Example and workstation as aliases.” |
| `zeta4g-pantry:doctor` | “Check Pantry settings without contacting MCP.” |
| `zeta4g-pantry:sample` | “Create one [Q&A sample](../memory.md#pantry-qa-samples) from this procedure ID.” |
| `zeta4g-pantry:status` | “Which project is active, and which handoffs still need verification?” |
| `zeta4g-pantry:handoff` | “Resume the last verified decision and list the checks still to run.” |

Registered personal write checkouts can record original prompts, model
replies, tool inputs and results, and task reports by default. Use “do not
save” or “local only” for one request. To stop collection here use
`autosave --disable --apply`. Use `autosave --account` for account settings
and project exclusions. Sending requires a verified repository binding
and a separate `z4g` OAuth login with records and secret access. Check
`doctor --json` for delivery counts. Verify direct memory writes against
the approved scope, content, basis, project, agent and any session link.
Manual and shared knowledge without a work key stays independent.

Use [goal-to-handoff](../../plugins/codex/zeta4g-pantry/skills/handoff/GOAL-CONTRACT.md)
to plan from a broad outcome, check revision-bound evidence, and preserve why
a choice was made. For exact PR evidence use `memory_trace` from the PR in
the current project. Verify incoming `REFERENCES` and read the matching
records with `memory_get` and `ids`.

## Memory model and distribution

Pantry uses Zeta4G's built-in agent-memory ontology. Its eight record types
are `decision`, `discovery`, `bugfix`, `constraint`, `preference`, `procedure`,
`task` and `episode`. Inspect the model with `zeta4g-mcp --memory-schema`.
For custom models, such as incidents related to fixes and regression tests,
use a separate database and `z4g ontology --help`. New memory types also
require compatible MCP and plugin support.

Read [privacy](../../PRIVACY.md), [security](../../SECURITY.md) and [testing](testing.md).
This release is installed from GitHub.

The [Zeta4G Workflow License](../../LICENSE) covers Pantry. Earlier
[Apache-2.0](../../LICENSE-APACHE) grants remain in effect. The Zeta4G server is
licensed separately under the terms distributed with its build.
