# Goal contract and PR evidence
Start from a broad intent, inspect the repository and its current tests, agree
what a user should be able to observe, and say what isn't part of the job.
Propose measurable checks rather than numbers with no baseline. An unresolved
consequential choice is a blocker; reversible defaults can be documented as
decisions. Do not put credentials, private records or raw test logs in this file.

Use one private JSON file for an ongoing job. This example is synthetic:

```json
{
  "version": 1,
  "project": "example",
  "objective": "Show a clear result after reconnecting",
  "out_of_scope": ["Change authentication policy"],
  "revision": null,
  "blockers": [],
  "acceptance": [
    {"id": "outcome", "scenario": "A tester reconnects", "check": "Exercise the app reconnect flow", "expected": "The tester sees the current connection state", "kind": "device", "status": "pending", "basis": "agent-inferred", "requires_confirmation": false, "evidence": []}
  ],
  "tasks": [
    {"id": "reconnect", "objective": "Map connection results to UI states", "depends_on": [], "acceptance_ids": ["outcome"], "criteria": [
      {"id": "error-state", "scenario": "A request expires", "check": "Run reconnect regression tests", "expected": "Show retry, not success", "kind": "test", "status": "pending", "basis": "agent-inferred", "requires_confirmation": false, "evidence": []}
    ]}
  ],
  "decisions": [
    {"choice": "Keep retry explicit", "why": "An expired request does not establish a connection", "tradeoff": "A tester may need one extra tap", "criterion_ids": ["error-state"]}
  ],
  "next_step": "Read the existing reconnect state machine"
}
```

Run the installed helper against the private file, from any directory:

```sh
python3 -I -B "ABSOLUTE_HANDOFF_SKILL_DIR/contract.py" plan "PATH_TO_PRIVATE_JSON"
python3 -I -B "ABSOLUTE_HANDOFF_SKILL_DIR/contract.py" plan "PATH_TO_PRIVATE_JSON" --require-complete --current-revision "OBSERVED_FULL_SHA"
```

A blocker has `question`, `reason`, and `resolution` (null until resolved).
Use exact full Git SHA for `revision`; null is fine before implementation.
Before closing, get the current SHA from Git and pass `--current-revision`
to reject stale records. Do not attach clean-tree evidence to a run on a
dirty or unobserved checkout. In the record, `basis` is `proposed`,
`agent-inferred` for a safe, reasoned default, or `user-confirmed`. Set
`requires_confirmation` for a consequential choice. Do not promote a
proposal just because the evidence format is valid.
Each evidence entry has `kind`, `revision`, `source` (safe HTTPS permalink
or an `artifact:relative-name`), observed `checkout` (`clean`, `dirty` or `unknown`), `observed`, and `verdict` (`pass` or
`fail`). Use kinds `source`, `test`, `ci`, `emulator`, `device`,
`operational`, or `review`. CI is not device or operational evidence.
A skipped, blocked, failed, or pending criterion is unfinished. Structural
validation cannot confirm that an assertion or source is true. The agent
must check actual evidence and separately get any required approvals.
Exit status 2 means invalid input; 1 means completion evidence is missing
when explicitly required; 0 otherwise does not certify a product outcome.
The handoff output carries the objective, boundary, decision reasons, exact
revision, outcome checks, and the first unfinished task with satisfied
dependencies. A blocking question suppresses the runnable task. An outcome
check can remain pending even after every task passes. Use this data to
write the next agent's prompt, not to grant permissions.

For a PR-chain read, pass the complete `memory_trace` result as `lookup`.
Use the current project, `{"from":{"artifact":"pr:71"},"relations":["REFERENCES"],"depth":1}`
with the requested number and explicit `shared_only`. Require `has_more=false`
and the exact project-qualified PR at the start of each incoming path.
Under `records`, give a separate `memory_get` result with a single `items` entry
for each role (`review`, `implementation`, `verification`). Include the approved
`project`, `repository` as owner/name, `pr_number` and full `pr_head` at the
top level. Under `pr_source`, include the
authenticated Git hosting read of `repository`, `number` and `head`.
The project-to-repository binding must be independently verified; do not
derive it from a memory title. A changed PR head keeps historical notes as
context but cannot establish evidence for the current revision. Run the same helper with `chain` instead
of `plan`. It checks the exact PR anchor, active project records, and the
two directed links. It does not choose records, resolve truncated windows,
infer causality, or turn generic related links into semantic predicates.
Reconcile the evidence with the source before answering or proceeding.
Do not copy private payloads to shared checkouts or change scope to make a
lookup succeed. Neither command saves memory, opens URLs or runs a check.
