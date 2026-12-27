# Why a memory call was denied

[한국어](denial-reasons.ko.md) · [Repository](../README.md)

From Pantry `0.3.0-beta.13` a denied `my-zeta4g` call names its cause and one
next step. The rules that permit or deny a call are unchanged. Messages use
fixed text. They never repeat the rejected value, an ID, a path or a server reply.

| The message says | Meaning | Next step |
| --- | --- | --- |
| Project access is unconfirmed | Each user prompt needs a new check | `memory_projects` with no arguments, then `memory_context` |
| Context is not confirmed | Only the project check ran | `memory_context` for the project, then retry |
| Pantry did not record this prompt | The prompt arrived while the host was in another folder, or a hook missed it | Stay in the checkout and send a new prompt |
| Outside a Git checkout, or not registered | The host's working directory has no approved registration | Return to the checkout, or run doctor |
| The content check rejected a field | The named field broke the named rule | Reword that field. Permissions are not the cause |
| `request_id`, start request or session | An ID is missing, reused for other input or belongs elsewhere | Read the status checkpoint. Never invent a start request ID |
| Pantry issued no start `request_id` | The conversation started outside the checkout, so Codex or Claude Code can recall but not save | Keep the summary local, or start a new conversation in the checkout |
| Scope, project, arguments, agent or device | The call differs from the registration or the operation's fields | Correct the named part |
| An earlier save is unverified | A previous save has no confirmed readback | Verify it with `memory_get` first |
| Read the current record first | An update needs a verified read of that exact record in this turn, and a replaced record cannot be updated | `memory_get` for the ID, then retry |
| Pantry updates only personal records | The checkout uses shared memory or an account link | Keep the correction local, or approve a new record |
| Read-only, or no confirmed write access | The checkout or account does not permit writing | Keep the summary local |
| Connection, policy, account mode or account lookup | The local configuration or account link no longer matches | Keep work local and run doctor |
| Already sent, or another hook is using the state | A repeated or concurrent delivery | Wait for the result |

Content rules cover formatting, length, line breaks, addresses, paths,
credential labels and shapes, IP addresses, long numbers, credential
filenames and unbroken runs of 32 or more characters. A long hyphenated
file name also matches the last rule. Describe the file in ordinary words.

A prompt received in another folder is never registered later. Returning to
the checkout during the same turn does not reopen memory. This is intended.
A new prompt in the checkout reopens recall.

To save in Codex or Claude Code, the conversation itself must also start in the
checkout, because Pantry issues the start request ID at that point. If it started
elsewhere, open a new conversation in the checkout. The Antigravity package
issues the ID with each prompt, so a new prompt there is enough. Repositories
registered through your account can also receive the ID after the account lookup.

Do not retry an unchanged call, switch projects or sign in again unless the
message says so. If the hook itself fails, Codex and Claude Code follow their
own failure rules. The Antigravity package replies with a denial when Python
or the hook is broken.
