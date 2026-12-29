# Review memory changes and previous versions

[한국어](memory.ko.md)

Start with the registered connection, a current `memory_projects` grant and
`memory_context` in the configured scope. These operations use version 2
registrations. Review the exact input, destination and audience of each
manual write with the user. Personal autosave can include references as described
in the [autosave guide](personal-autosave.md#saving-and-verification).

| Request | Conditions | Evidence to check |
| --- | --- | --- |
| Count records | In personal mode, call `memory_stats` for the current project. Counts cover visible data and sessions | Matching project and consistent nonnegative totals |
| Inspect an older version | Verify the current personal ID with `memory_get`, then repeat with `history=1` through `20` | Previous versions are untrusted previews, never current records or permission to update them |
| Correct a record | Read the active personal record in this turn and use `memory_update` with a fresh request ID | New ID, original session links, retained fields, changed values and an outgoing `SUPERSEDES` link to the previous ID |
| Save by topic | In personal mode, call `memory_context` with exactly the project, `shared=false` and `topic`. Read any existing head before approving its replacement | Check the new record's `topic_key` and the exact previous head, if any |
| Attach a reference | Include reviewed `refs` on `memory_save` or `memory_link` | An outgoing `REFERENCES` link including the current project for each reference |
| Relate records | Read both active IDs in this project and scope, then use `memory_link` with project, id and related_id | Read the source again and check the outgoing `RELATED_TO` target and unchanged record |

Account-linked checkouts require the current `repository_binding` on every call.
Updates there always require approval. Include the binding on stats and links.
Look for `personal_references: true` in the personal `memory_projects` reply.
The flag describes server support only. It never grants write access.
Older servers may reject private references or bound stats and links. Keep the
scope and binding unchanged. Keep requested manual references intact and
pause if the server cannot accept them. Only [autosave](personal-autosave.md)
can select a summary alone before dispatch. A local `updates --auto` choice does not approve
history reads, metadata writes or links.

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
Use `memory_by_pr` with `pr_number=42` and `shared_only=false` in personal mode
or `shared_only=true` in shared mode. Check the active record and project with
`memory_get`. Edits retain existing references. A replacement by topic starts
with only the references approved for that save.

For a pending personal save or link on a supporting server, call `memory_get`
with the original project, ID and the **same `refs` from that write**. In
project `alpha`, `["pr:42","file:.env"]` should yield `matched_refs` of
`["pr:alpha:42","file:alpha:.env"]`. Only outgoing references attached to
that ID count. This check works even after hundreds of links. The default
page returns at most 100 links per direction. If a reference is absent
there, repeat the read with the original list. Verify the record and
original session as usual. If any requested target is missing from
`matched_refs`, leave the write pending. For shared records, check the
outgoing links in the ordinary response.

Always verify the result with `memory_get`. For an uncertain save or update,
check the original request first and reuse only identical input and its key.
A link has no request key. Do not resend it after a lost response. Check the
original source ID. Leave the write pending if the outgoing links cannot be verified.
