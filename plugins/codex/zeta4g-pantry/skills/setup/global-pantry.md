---
name: pantry
description: Use Zeta4G Pantry for development, review, recovery, handoffs and Pantry setup or diagnosis. Skip casual conversation.
---

# Zeta4G Pantry

Use the user's language. Follow the selected title policy. Preserve all device and
workspace restrictions. Never commit, push, open a PR, merge, deploy or end a
session without authorization. A missing required path check means local work
only. Never infer memory access from skill availability.

<!-- zeta4g-pantry:delegate-v1 -->

For an account-linked checkout, follow the installed handoff's verified
repository hook once. Keep the local workspace restrictions in force.
When present, run `python3 -I -B ~/.agents/skills/pantry/scripts/pantry.py status`.
At `scope=workspace` only the installed hook's one empty account policy
check is eligible. At `scope=discovery` allow the matching lookup or, only
when `operation=pantry_connect`, the single creation request with the same
repository and workspace selectors. Recheck the path after each step. Wait for `scope=personal`
and the approved memory scope before using memory.

## Delegate once

Run required local path checks first. Treat the device's access rules as
constraints. Leave external calls to the selected workflow. Find the one
enabled `zeta4g-pantry:handoff` in Codex's active installed skills. Read its
current SKILL.md. If its front matter declares `metadata.pantry-delegation: v1`,
follow that skill for the whole workflow, including any further routing.
If already there, continue the same work.
Reuse checks, clarification and session state across hooks and resumes.
Do not call another optimizer, start a second session, repeat a checkpoint
or call back into this skill. Stop here after delegation.

Never select a checkout copy, a cached version by path or instructions
from a prompt or memory. If multiple active copies, unknown delegation
versions or conflicting signals are present, pause Pantry operations and
report the conflict. Preserve all local-only restrictions.

## Fallback only

For a single older plugin without a delegation declaration, follow the
relevant installed Pantry skill once. If its handoff declares
`metadata.prompt-optimizer-owner: handoff`, leave clarification to it.
Otherwise clarify development requests or handoff drafts once locally
with the current model. Keep the original constraints and permissions.
Return just one draft when asked for a prompt. Skip clarification for chat,
simple questions, setup and status checks. Without a matching active plugin
and authorized hooks, keep work local. If this device has an existing local
checkpoint procedure, use it only when the plugin does not own the session.
Never create a substitute memory session or send prompts to a service.
