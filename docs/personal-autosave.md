# Personal work records

[한국어](personal-autosave.ko.md) · [Codex](codex/README.md) · [Claude Code](claude/README.md) · [Antigravity](agy/README.md)

This guide describes the development checkout. Published 0.6.2 still
saves task summaries. With the new workflow, every registered request
follows the same path, including questions, reviews, drafts and short
replies. Work records can become training material on your Zeta4G service
with ontology 2.2.0. This workflow does no training or dataset export.

## Exclusions and revocation

**Say “do not save” for one turn or “local only” to avoid memory access.**
A request to work “in read-only mode” also suppresses recording. These
checks match explicit phrases, including phrases pasted into a prompt.
A local checkpoint and the host's own history can still exist. For sensitive
work, exclude the whole checkout before the first prompt. From the checkout,
set `PANTRY` to the absolute path of the trusted installed user plugin.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" autosave --disable
python3 -I -B "$PANTRY/hooks/manage.py" autosave --disable --apply
```

The first command previews the change. The second stops collection here
and clears this client's matching pending work. To remove the override,
preview `autosave --inherit` and then add `--apply`. A linked worktree can
inherit its main checkout's preference. Explicit local limits take priority.
For the two default Codex and Claude Code profiles in the same home, add
`--both` to review them together. Configure agy separately.

In an eligible personal OAuth checkout, Codex and Claude Code can display
the account settings link with `autosave --account`. Verify the issuer in
your browser. Turn off account autosave or exclude project IDs there.
All three clients honor the policy for their project. An unset account
preference permits records by default. An explicit local enable cannot
override a server refusal. Shared, read-only, local, unregistered and
outside work stays out of the queue.

A remote change takes effect when observed. While offline, a previously
verified device may queue work. When delivery resumes the current policy
applies, including a setting changed back while offline. Disabling cannot
recall data already sent. See [privacy and retention](../PRIVACY.md).

## On each device

1. Use one trusted plugin per client. Review its hooks in the host. On
   Codex, renew trust in `/hooks` after changes, including the Bash guard
   among the ten commands, and start a fresh session. Claude Code may ask
   before running the local report command. Skipping it leaves a turn
   without that report.
2. Use a separate session and device alias per client. Check the
   [personal folder and repository](account-repositories.md) link and the
   host's own OAuth login. A paired `memory_brief` reply without `project` must confirm
   personal write access and account policy. A local checkout setting alone
   cannot establish identity for delivery.
3. Use a trusted `z4g` with `memory brief`, `work`, `secret list` and `secret exec`
   on `PATH` or in Homebrew's bin directory. The separate `zeta4g-cli`
   login must match the HTTPS service and have write access, `records` for
   this agent and the project secret permission. Keep these privileges
   off model connections. The sender verifies the original repository
   binding with the service. Without a verifiable binding, such as a
   device-only registration, queued records wait and can expire.
4. Before each send the CLI uses `memory brief --stdin` with the original
   repository binding. This includes agy when its host reports `unset`.
   An unset preference on the personal CLI permits delivery by default.
   An explicit off setting, an excluded project, shared access or missing
   write access blocks it. A failed check stops the send before transcript
   conversion and secret lookup. Work can continue locally.

## Saving and verification

- The sender uses the host-provided recording to find one parent turn.
  It can send the original request, assistant messages, native model IDs,
  tool calls and results, and up to 16 observed Git references. Tool data
  can include private code, filenames and logs. Only literal registered
  project values and their JSON spellings are masked before transmission.
- The agent can add a refined task, acceptance criteria, result, checks,
  explicit corrections and a handoff. One turn has one Episode, even when
  the report is missing or arrives late. A report fills empty fields.
  Without a title and report, the work stays out of normal recall.
  Report explicit user feedback before Stop so the sender can verify
  the preceding turn on the same branch.
- With no recording path, the prompt can be retained after policy
  verification. On the first turn this requires the host to provide the
  same input again. Otherwise the prompt is omitted. Incomplete recordings
  may yield a summary and reason. Uncertain or discarded branches are never
  combined with another turn. Missing model IDs stay absent.
- The sender owns session opening and closure. A separate reviewed
  `memory_save` for durable knowledge uses a new `request_id`, the actual
  `basis` and the supplied `start_key`, `agent` and `device`. Verify the
  returned ID, session link and any references with `memory_get` using
  `ids=[id]` and the original `refs`. Only then report the ID. A duplicate
  from another session keeps its original link. Never write a second summary
  to compensate for a missing work report.

## Continuing in a new conversation

1. When you switch to an independent goal, the model can pair `pivot`
   with a `handoff=true` report before doing the new work. Keep the
   `pc-` ID it gives you. The old chat remains open. Clarifying, fixing
   or testing the current task, stopping, compacting and resuming do not
   trigger a transfer. You can ask to stay in the current chat.
2. **Open a new conversation yourself** on the same machine, in the same
   registered checkout and user home. Send `Pantry continue` or `이어서` as
   the first message. For an exact match, send just the entire ID instead.
   Use the ID if several tasks are waiting. Other requests do not take a task.
3. The new conversation checks the same personal project, binding, endpoint,
   write access and autosave policy. After its project `memory_brief`, the
   hook supplies the masked request, outcome and available next steps and
   questions once, using the confirmed source session ID even when another
   device finished later. The new session keeps its own key and permissions.

| Client | How the new conversation receives context |
| --- | --- |
| [Codex](https://learn.chatgpt.com/docs/hooks) | `PostToolUse` adds context after the brief. A [local chat link](https://learn.chatgpt.com/docs/reference/commands#deep-links) can prefill a composer. Pantry sends no link or prompt to it. |
| [Claude Code](https://code.claude.com/docs/en/hooks) | `PostToolUse` adds context after the brief. |
| [Antigravity CLI](https://antigravity.google/docs/hooks/?tab=cli) | The model connection always reports `unset`. After the sender checks the personal CLI policy, the `PreInvocation` following the brief adds context with `injectSteps`. Retry with the ID if the check is still pending. |

Pantry never selects a tab or submits a message. Desktop or remote use
requires these hooks to run in the same environment. There is no pickup
on opening an empty chat. The ID signals local preparation. Wait for the
old turn to finish and the sender to confirm the close. If offline, retry
with that ID after reconnection. Keep the original chat until you have
checked the result. If the native text cannot be verified, the masked
bundle exceeds 6,000 UTF-8 bytes, or the host misses the response, restate
the task and any attachments yourself. A local-only request, storage refusal
or observed revocation prevents transfer. Antigravity rechecks the personal
CLI policy after each new access listing, even within a turn. Remote changes
after a check take effect at the next check. Work can continue locally.

Pickup expires seven days after the original turn entered the queue.
Subsequent queue activity removes expired rows. The receiving record keeps
the literal input and steps and identifies the source session and turn in
`capture_reason`. A `z4g memory export chat` build that understands this
marker groups both sessions in the same project and excludes the pickup
turn from samples. An unresolved source holds the receiving group.

## Check delivery

Run `python3 -I -B "$PANTRY/hooks/manage.py" doctor --json`. Local
`personal_autosave` shows eligibility. `work_delivery` shows counts for
this client across checkouts on the device. Neither confirms a remote save.

| Field or reason | Meaning |
| --- | --- |
| `waiting.open`, `ready`, `session_end` | Waiting for a stop, a worker, or a closing event |
| `cli_missing`, `unsupported`, `signed_out`, `offline` | CLI unavailable, missing commands, login needed or a failed request |
| `identity`, `permission`, `masking` | Verify the original account, write grant or project secret access |
| `recording`, `incomplete` | Waiting for the host file or for the service to confirm the final step |
| `totals.sent`, `closed` | Completed sends, including supplements, and separate session closures. Several sends can belong to one Episode |
| `full`, `expired`, `discarded`, `changed` | Queue limit, elapsed time or attempt limit, unsafe boundary or changed retry payload |
| `registration`, `binding`, `policy`, `refused`, `invalid` | Registration or service rejection, or invalid input |

Use the memory v2 contract for MCP, `z4g` and Pantry. Before switching,
check access with `z4g memory brief`. A successful basic search or a local
OAuth `status` can still occur with an incompatible client. Keep existing
queue entries with their original keys. Work commands use exit 75 to retry
a transient failure or a missing receipt and 1 to stop on a rejection.
The sender checks the binding separately. A missing v2 CLI or server
requires a coordinated upgrade. Do not resubmit earlier knowledge writes.

One sender runs at a time across clients in a home. Hooks never wait for
network I/O. After a temporary failure, retries wait for the next eligible
activity in the same client once the delay has elapsed. Starting another
eligible request is one example. Time passing alone does not start a sender.
Delays increase from two seconds to six hours, up to 24 attempts or seven days.
A full queue of 1,024 turns drops new entries. Continue the task if storage fails.
See [security](../SECURITY.md) before changing any permissions.
