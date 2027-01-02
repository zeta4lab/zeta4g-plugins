# Why a memory call was denied

[한국어](denial-reasons.ko.md) · [Repository](../README.md)

A denied `my-zeta4g` call names its cause and one next step. Fixed messages
never repeat the rejected value, an ID, a path or a server reply. For an
account link keep `repository_binding` on both calls to `memory_brief`.

| The message says | Meaning | Next step |
| --- | --- | --- |
| Project access is unconfirmed | Each user prompt needs a new check | `memory_brief` without `project`, then with it |
| Project access is confirmed, but context is not | Only the project check ran | `memory_brief` for the project, then retry |
| Pantry did not record this prompt | The prompt arrived while the host was in another folder, or a hook missed it | Stay in the checkout and send a new prompt |
| Outside a Git checkout | No project is chosen for this conversation | Name one of the listed projects with the project checkpoint |
| Not registered | This checkout has no approved registration, or Git cannot read it | Run doctor |
| The content check rejected a field | The named field broke the named rule | Reword that field. Permissions are not the cause |
| `request_id` or `start_key` | An ID is missing, reused for other input or belongs elsewhere | Reuse a request ID only for the same input. Use the hook's exact work key |
| Scope, project, arguments, agent or device | The call differs from the registration or the operation's fields | Correct the named part |
| An earlier save is unverified | A previous save has no confirmed readback | Verify it with `memory_get` first |
| Read the current record first | An update needs a verified read of that exact record in this turn, and a replaced record cannot be updated | `memory_get` with `ids=[id]`, then retry the edit |
| Check this topic | A save can replace the active record for a topic | Check the exact topic and read its current record before approving replacement |
| Read both active records | A link needs verified endpoints | Read both IDs in the current project and scope |
| Pantry updates only personal records | The checkout uses shared memory | Keep the correction local, or approve a new record |
| Read-only, or no confirmed write access | The checkout or account does not permit writing | Keep the summary local |
| Connection, policy, account mode or account lookup | The local configuration or account link no longer matches | Keep work local and run doctor |
| Already sent, or another hook is using the state | A repeated or concurrent delivery | Wait for the result |
| Could not finish checking this call in time | Git or the disk was too slow, so Pantry stopped before the host's limit. The call was not sent and its local record was undone | Retry it once, then keep work local and run doctor |
| Could not clear its local record | The call was not sent, but the disk was too slow to undo its record | For a save, use one `cancel-save` checkpoint in the same turn, then check the status checkpoint. Otherwise keep work local and run doctor |

Content rules cover formatting, length, line breaks, addresses, paths,
credential labels and shapes, IP addresses, long numbers, credential
filenames and unbroken runs of 32 or more characters. A long hyphenated
file name also matches the last rule. Describe the file in ordinary words
in the summary. Personal [reference labels](memory.md) can include absolute
paths and names of authentication files in `refs` or checkpoint `files`.
Keep secrets and file contents out of these fields.

A conversation can work on a registered personal project from a folder outside
any checkout. The agent names the project once and Pantry applies that
checkout's registration for the rest of the conversation. A conversation that
moves into a checkout can also save there from its next prompt. A different
repository that is not registered never inherits the choice, even when Git cannot
read it. `updates --auto` does not apply there. A linked worktree is not outside:
it follows its main checkout's registration and approvals. Repositories
linked only through your account still need a prompt in their checkout.

Do not retry an unchanged call, switch projects or sign in again unless the
message says so. If the hook itself fails or runs out of time, Claude Code
blocks the call. In Codex, Pantry denies a check that takes longer than two
seconds, but a hook that cannot start, for example without Python, or cannot
answer within Codex's three second limit, for example during a blocked disk
write, falls back to Codex's own approval settings. The Antigravity package replies with a denial when
Python or the hook is broken.
