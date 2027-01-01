# Codex lifecycle and recovery

Use Git at `/usr/bin/git`, Python 3.11+ on a trusted PATH and Codex CLI.
See [verification](testing.md) for the Linux and Apple Silicon macOS test
targets. Configure the [connection](connections.md), inspect the commands
in `/hooks` and enable one copy of the hooks per repository.

| Event | Action |
| --- | --- |
| SessionStart | Check the exact root, global delegation and enabled copies. Recover a local checkpoint. In automatic mode, verify the project and reuse or start the authorized memory session. |
| UserPromptSubmit | Recognize development requests with a limited vocabulary, prompt for checkpoints and respect user titles. |
| PreToolUse (MCP) | Check the reserved connection, project, session and configured memory scope. Record a pending save before dispatch. |
| PreToolUse (Bash) | A separate local guard refuses commands that name the `z4g` login file. If the guard fails, the command can run. MCP checks keep their own rules. |
| PermissionRequest | For opted-in personal work, allow one exact native memory operation already checked by PreToolUse in this turn. Leave other approvals to Codex. |
| PostToolUse | Validate explicit checkpoints, track edits and compare saved content with the original session. |
| PreCompact | Snapshot the last progress summary, Git status and verification flags. |
| Stop | Compare Git status with the reviewed state and request missing development checks at most once per turn. |
| Interrupt | Preserve progress and outstanding save receipts for recovery. |
| SessionEnd | Mark the session ended locally and clean temporary files without an MCP call. |

A completed turn leaves the conversation open. The skill does not authorize
a commit, push, deployment or conversation closure.

## Account-linked checkouts

For an [account-linked repository](../account-repositories.md) with no
explicit checkout entry, `SessionStart` grants no project. A development
prompt checks existing local limits. When needed the offline global path
gate reports `scope=workspace` for one empty `pantry_workspaces` request.
After a local folder and owner match and GitHub verification, it reports
`scope=discovery` for one `pantry_repository` request. A device profile
looks up the repository first and only needs the account rule for a missing
link. If the paired hook and gate both request `pantry_connect`, use the
two supplied selectors once. Recheck the gate at each step.
Only the matching result for the same tool, session, turn and fingerprint
activates the usual checkpoint workflow. Recheck the path, then send
`repository_binding` with `memory_projects` and all later memory calls.
Require one current personal project and effective write access. Discovery
does not start a memory session. Losing local trust stops the hook. Removal
on the account rejects the old binding on the next server check.

## Global delegation

The optional [one-time setup](demo.md#one-time-global-setup) installs a
stable entry for `$pantry`. It selects the active installed handoff by name
and checks its `metadata.pantry-delegation: v1` declaration. Future workflow
changes belong in the plugin. Keep the v1 declaration and the legacy
optimizer ownership marker on compatible releases. No checkout copy,
newest cache folder, shell alias or versioned path selects the workflow.
The global skill adds no process, hook, credential, session or model call.

On registered checkouts `SessionStart` checks the entry without changing it.
`doctor --json` reports these local `global_skill` values.

| Value | Meaning |
| --- | --- |
| `absent` | Plugin-only use. The global entry is optional. |
| `legacy` | A recognized older device skill can be migrated. |
| `linked` | The entry is intact and the installed handoff declares the expected capability. |
| `custom`, `changed`, `unsafe`, `incompatible` | Review the skill, permissions and installed package privately before combining workflows. |

When user configuration explicitly enables competing Pantry installations
or an older Workflow copy, `duplicate_plugins` warns of the conflict. These
hooks pause and deny calls to the reserved server. Other versions and
project-level hooks can act independently. Check Codex's actual skills and
`/hooks` list as well. A local diagnostic cannot establish hook trust or
authorize memory access. Keep the existing path, scope and session checks.

## Automatic prompt optimization

Before planning, [handoff](../../plugins/codex/zeta4g-pantry/skills/handoff/SKILL.md)
uses the original request and relevant verified context to clarify what to
deliver and how to check it. Clear requests stay as written. A follow-up
updates the affected constraints. A handoff reuses the goal and evidence to
draft one next task or blocking question. Asking only to rewrite a prompt
does not authorize the work described inside it.

The active skill declares `metadata.prompt-optimizer-owner: handoff`. A
compatible global `pantry` defers to this declaration. With an older plugin
or no active handoff, global Pantry can apply the same principles itself.
Only the active installed skill determines ownership. This choice does not
change session ownership or memory permissions.

`UserPromptSubmit` adds a fixed reminder on the first recognized development
request of a new turn. The per-thread lock and last guided turn ID suppress
another start or clarification on repeated delivery, compaction and resume.
Required scope guidance can still appear. Its limited vocabulary can miss requests. The skill
also handles direct use, repeated reminders and resumes. The hook does not
rewrite the input. Prompt preparation requires no second model call,
separate optimizer installation or additional storage.

## Personal autosave

[Personal autosave](../personal-autosave.md) is enabled by default for
registered personal write checkouts (opt out with `manage.py autosave --disable --apply`)
and accepts one `memory=auto` finish after review and passing tests. A
registered personal OAuth writer also checks `memory_projects` with no
arguments so the paired hook can apply any active account decision or project
exclusion. The server creates a session only for a new record that needs one. A
competing device retrieves the original record without adopting its session.
The local ledger coordinates clients in one home. Shell commands, shared
writes, and session closure remain outside this grant.

## Checkout and title controls

The policy matches a canonical Git root. A linked worktree follows its main
checkout's [registration](connections.md#bind-a-checkout). With a policy in
place, calls to the reserved `my-zeta4g` connection outside eligible roots
are denied by the hook. Outside any checkout, the conversation can
[name one registered personal project](../denial-reasons.md) instead. Each denial [names its cause](../denial-reasons.md)
and one next step without repeating the rejected value. Without a policy the
hooks are inactive. Server permissions remain essential.

Automatic titles are off by default. To opt in, use `manage.py titles --auto --apply`
(or set `title_cli` on the repository entry to the absolute path of your trusted
Codex executable). Pantry refuses a file that group or others can write. A global
npm install under `umask 002` creates such a file with any Codex version. The
checkpoint and doctor then name the cause. Reinstall Codex with `umask 022`.
Only a confirmed root thread in the same Codex home and working directory
qualifies. Linux can use an owner-verified daemon socket. The stdio App
Server also works without a daemon and is the path used on macOS.
With automatic titles enabled, `UserPromptSubmit` or `stage="title"` can set a
first title in the user's language. `begin` can refine it and `pivot` can
update it when the goal changes. In the default `replace` mode, these updates
can overwrite existing names and later edits by you or Codex. They also retry
titles that earlier versions automatically protected after an edit.

Use `titles --auto --preserve` to keep existing names and later edits, or
`titles --auto --replace` to switch back. Review the preview before adding
`--apply`. An explicit `stage="protect"` keeps one thread's name in either
mode. Only use `stage="rename"` on request. Pantry checks the name again
before an automatic write and skips that write if the name changed concurrently.

## Diagnose a rejected checkpoint

Use the [handoff examples](../../plugins/codex/zeta4g-pantry/skills/handoff/SKILL.md#checkpoint-protocol).
Every `begin` and `pivot` needs a short task `title`, `goal` and `plan`, even
when the conversation title is protected. Use `progress` for updates to the
same goal. The `title` field is valid on `begin`, `pivot`, `title` and `rename`.

The helper validates its JSON argument before emitting a thread-specific
stamp. PostToolUse independently checks the argument and stamp before
recording the checkpoint. On beta.2 a rejected argument could produce both
`Invalid or sensitive checkpoint` and `Invalid hook input, policy or state`.
In beta.3 a recognized checkpoint failure reports `Checkpoint rejected`
with a field or stamp hint. A rejected checkpoint leaves the previous
record intact. Review the input locally and look for `Checkpoint received`
after correcting it. Keep validation enabled and never paste rejected values
into diagnostics.

If a valid command still reports a hook, policy or state error, check the
event, checkout binding, file ownership and private permissions. Preserve
pending state and use the doctor steps below before changing settings.

## Resume or diagnose

1. Ask the **status** skill for the project, last observed connection health,
   pending save and ended or long-idle manual sessions. It also lists up to two recent
   unfinished checkpoints under the same binding. Another thread may still
   be active. A fresh start cannot infer its end from age.
2. If the project, device or access looks wrong, run **doctor**. It checks
   local connection settings, bridge grants and explicit automatic approvals.
   For a local Base check, `doctor --server` invokes `z4g setup --status`
   and `z4g server doctor` without showing child output. It reports their
   exit status. Inspect detailed diagnostics privately. It does not enroll,
   renew, modify settings or verify MCP connectivity.
3. Compare the checkpoint with the working tree. The hook keeps its restart
   message within 8,000 UTF-8 bytes, shortening file lists and lower priority
   fields in the displayed copy first. The stored note is unchanged.
4. Check the [configured scope](connections.md#manual-memory-scopes). Local
   checkouts skip MCP. For manual memory, verify the current project with
   `memory_projects` each turn. Version 2 requires a matching account mode.
   Keep the checkpoint local if the mode or project grant is missing or
   mismatched. Use `shared=false` for personal recall and `shared=true`
   for shared recall. Check the exact ID, project, scope and active status
   with `memory_get`. Keep each device's work session separate.

## If a save was interrupted

- **An ID was returned.** Read that record again and check the project,
  authoring agent, device, configured scope, active status, title, type, content and
  `IN_SESSION` link to the original session. A newer failed save invalidates
  the earlier verification.
- **The result is unknown.** Search the approved project and verify candidate
  records. Retry only the same authorized input with its original request ID.
  Pantry stores fingerprints, so it cannot reconstruct lost text. If the
  original request is unavailable, report the unresolved write.
- **The request was demonstrably never sent.** The handoff skill can clear
  an attempt without an ID using `cancel-save` and a reason. This only changes
  local state. A known ID still requires readback.

After `finish`, another patch or a changed Git snapshot requires fresh
review and tests. The snapshot includes HEAD, staged object IDs and metadata
for dirty or untracked paths. Ignored files, submodule contents and changes
that leave all observed metadata identical are outside this check. If Git
cannot be checked safely, including repositories with executable clean or
process filters, report the limitation and review manually.

## When the first event is a prompt

If no startup event reached Pantry, a recognized first prompt can still
apply the selected title policy to a verified root thread.
Status reports `session_start_seen=false`. Check hook trust and try a new
thread to verify startup. Outside Git, naming one registered personal project
uses that project's title policy without selecting it or opening memory.

## When a session ends

In automatic write mode the next eligible start can close explicitly ended
sessions with fixed summaries. In manual mode ask **status** to list ended
and long-idle sessions, then explicitly authorize one ID. Version 2 marks
inactive sessions as `stale` after seven days if no save needs verification.
Resuming the old thread invalidates its selection. The skill checks the selected
ID and fixed summary and confirms the response. It cannot infer permission
to close the rest. Project members can see session summaries.

Changing the endpoint, project, device, access mode, automation setting,
worktree binding or local bridge subject isolates old state. Review pending
work before making such changes. The [removal guide](demo.md#update-or-remove)
explains where to review remaining settings.
