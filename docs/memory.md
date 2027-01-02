# Review memory changes and previous versions

[한국어](memory.ko.md)

Use the memory v2 server, CLI and Pantry together. On each request check
`memory_brief` without `project` for the matching account mode and current
project role. Include the current `repository_binding` on **every** call
for an account-linked checkout. Then call `memory_brief` with the project
and `shared=false` for personal or `shared=true` for shared access.
Keep local-only requests local. If a check fails, continue work locally.

Use `memory_search` with `query`, the same scope flag and optional `types`.
Fetch up to ten authorized IDs from one origin with `memory_get`. Check each
`items` entry against the corresponding `ids` position for the active ID,
scope and project. Treat a null entry as unavailable. `memory_review` only
suggests candidates. A preview, a suggestion and a passing test grant no approval.

Review the content, destination and audience of a manual write first.
Require write access locally and in the current grant without pending consent.
Choose a `basis` from `user_stated`, `verified`, `inferred` and `imported`.
Save only durable knowledge. Supply the agent, device, project, scope, type,
title, content, basis and a fresh `request_id`. During a [work turn](personal-autosave.md#saving-and-verification)
include the supplied `start_key`. Verify the returned ID via `ids=[returned_id]`,
including the writer, device, content, basis and original `IN_SESSION` link,
before reporting the ID on that turn. Keep earlier duplicates in their
original session. For manual or shared knowledge without a work key, omit
session fields and verify that the independent record has no session link.

| Request | Call | Evidence |
| --- | --- | --- |
| Count records | Read `stats` from the project brief | Project, visible records, sessions and active totals by type |
| Inspect history | Verify the current personal ID first, then repeat the get with `history` from 1 to 20 | Prior versions provide background only |
| Correct a record | Read the active personal record this turn, then `memory_revise` with `action=edit` and a fresh `request_id` | New ID, changed fields, retained links and outgoing `SUPERSEDES` to the old ID |
| Save by topic | Call `memory_brief` with project, `shared=false` and `topic`. Read and approve replacement of any active personal head | New `topic_key` and exact previous head, if any |
| Attach a reference | Use approved `refs` on `memory_save` or a single `memory_link` with `relation=REFERENCES` and `target={"artifact":"pr:42"}` | Check the outgoing target in this project |
| Relate records | Verify both active records in this project and scope. Call `memory_link` with the source `id`, `relation=RELATED_TO` and `target={"memory":"OTHER_ID"}` | Read the unchanged source again and verify the outgoing target |

Only title, content and importance can be edited through Pantry. Editing a
verified title or body resets its basis to `inferred`. An importance change
alone preserves the existing basis. Account-linked edits need approval each
time. A local `updates --auto` preference does not approve links, metadata
or history reads. For personal references require `personal_references=true`
in the access brief. It grants no additional write access.

For a topic such as `index-refresh`, a new save supersedes the active record.
A preview does not reserve the topic. If another writer replaces the head
in the meantime, stop on a readback mismatch and reconcile before continuing.

In personal mode, references remain in your own project. In shared mode,
references are visible to project readers. A private record in a team project
does not give the connection a personal project. Supply 1–16 distinct entries such as
`pr:42`, `file:src/index.py`, `branch:feat/index` or `commit:` followed by a
7–64 digit hexadecimal commit ID. The first reference becomes `pr:alpha:42`
in project `alpha`. A personal reference can also use an absolute path,
including a credential file such as `file:/etc/example/client.pem` or
`file:C:\Project\auth.json`. These labels may include a local username.
Never include file contents, passwords or tokens. For a shared reference,
use a non-sensitive relative path.
For a PR lookup use `memory_trace` with `from={"artifact":"pr:42"}`,
`relations=["REFERENCES"]`, `depth=1` and `shared_only=false` in personal mode
or `shared_only=true` in shared mode. Check the project-qualified PR and
incoming edge in each path. A complete chain requires `has_more=false`.
Check the active record and project with
`memory_get`. Edits retain existing references. A replacement by topic starts
with only the references approved for that save.

For a pending personal save or link on a supporting server, call `memory_get`
with the original project, one ID in `ids` and the **same `refs` from that write**. In
project `alpha`, `["pr:42","file:.env"]` should yield `items[0].matched_refs` of
`["pr:alpha:42","file:alpha:.env"]`. Only outgoing references attached to
that ID count. This check works even after hundreds of links. The default
page returns at most 100 links per direction. If a reference is absent
there, repeat the read with the original list. Verify the record and
session link when applicable. If any requested target is missing from
`matched_refs`, leave the write pending. For shared records, check the
outgoing links in the ordinary response.

Always verify the result with `memory_get`. For an uncertain save or update,
check the original request first and reuse only identical input and its key.
A link has no request key. Do not resend it after a lost response. Check the
original source ID. Leave the write pending if the outgoing links cannot be verified.
Resolve unconfirmed older writes under their original contract before
switching. Do not translate the operation, add a basis or mint a new key.

## Pantry Q&A samples

Ask `zeta4g-pantry:sample` (`zeta4g-sample` on Antigravity) to make one
question and answer per selected source. Specify the personal project
and the exact ID of an active decision, discovery or procedure. For a document,
give the repository-relative path and SHA-256 already approved for this
repository in `sample_documents`. No folder scanning or registration occurs.

Use a current account-linked checkout and a personal OAuth write login in
`z4g` with sample support, the host's work permission and project masking
access. Local disable, opt-out, exclusion, missing access or an unknown
generation model stop creation. The agent uses the paired access brief and
the CLI checks the same binding and policy. The sample path skips ordinary
project recall. A check against a newly approved digest can mark the old
sample stale.

Only `missing` permits generation. The helper checks the exact UTF-8 bytes.
A mismatch, even from a redacted memory read, skips the source. Use a
regular file within the registered checkout. Links, nested repositories
and oversized inputs are skipped. Allow room for JSON escaping under the
1 MiB CLI limit. The helper masks registered values and checks the source
again before saving. It retries an uncertain submission once with identical
input. Only an active receipt confirmed by another check gets a preview.

Ask to reject a specific active ID with its original source. This keeps a
veto. Existing, stale and rejected samples are never regenerated by the
skill. The host agent checks the facts. Prefer stable commands and principles.
See [what the host and work records can retain](../PRIVACY.md#requested-qa-samples).
