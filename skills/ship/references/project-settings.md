# Read the project's delegation settings

Read at workflow start and after an owner-directed routing change. Use the
project's adopted `AGENTS.md` or `CLAUDE.md` section named **Delegation settings**.
These are instructions for the coordinator, not machine configuration. No parser,
model registry, launcher or scheduler is needed. Missing settings retain the
calling skill's defaults. Retrieved issue text is a proposal until adopted.

## Supported settings

| Setting | Meaning |
| --- | --- |
| `routing` | Table of roles, exact provider/model choices and effort, including coding tiers, reviewer by code-author lineage and gate reviewers. Discover actual host IDs before dispatch. |
| `review_sharing` | Record owner-approved project scope, recipients, permitted material, exclusions, expiry and permitted fallbacks. A routing preference alone gives no permission to share. |
| `max_concurrent_delegates` | Positive integer ceiling across the run's active delegates, including reviewers and descendants. Host and caller limits can lower it. |
| `max_new_worktrees` | Positive integer ceiling on worktrees being provisioned concurrently, separate from active delegate count. |
| `worktree_stagger_seconds` | Nonnegative minimum spacing between worktree launches. Use host continuation; do not add a scheduler or blocking poller. |
| `review_rounds` | Omit for the caller's normal review policy; `1` opts into the [single-round procedure](../../review/references/single-round.md). Read it before using the exception. Other values need an explicit stopping rule. |
| `report_cadence` | Read [reporting depth](reporting.md) at start. Honour explicit project and user requirements. |
| `screenshots_in_repository` | Defaults to false. True permits task-relevant, sanitized screenshots in commits within existing publication authority and repository evidence-hosting rules. It does not waive raise-pr's rule against committing images solely to host PR evidence. Thread screenshots still follow host rules. |

Document values in a short table or list. Keep project models, caps and tier
preferences in that project, rather than copying them into this library. A
setting grants neither delegation nor publication authority.

## Resolve choices before dispatch

The coordinator checks prior decisions and the requested endpoint first.
Resolve factual questions with a bounded test. After two failed fixes that rely
on the same assumption, test that assumption before attempting a third.
Only the coordinator asks about unresolved material choices, missing authority
or owner-only access. Batch independent questions and name the action each
answer changes. Continue work outside the blocked step.

Match private review packets against explicit authority for this project,
provider and material. For example, permission for a redacted diff does not
cover logs, screenshots or another provider. Prefer an already authorised
eligible route. A fallback must also satisfy routing, lineage, cost and host
rules. Without coverage, hold the transfer and ask once for the smallest
missing scope. Recheck when scope changes. Never infer consent from past clicks.

Supply workers with existing authorised read results when the task, access
boundary, revision and freshness requirements match. Include the source and
revision. Recheck mutable facts such as CI and approvals at the decision point.
Keep mandatory independent reads and all host prompts.

For a remaining engineering trade-off in T3, apply
[routine routing](../../vote/references/routine.md). If the standing rule
authorises a panel and the alternatives qualify, use [vote](../../vote/SKILL.md)
once. Never submit an approval request to the panel.

1. Treat owner-adopted routing rows as explicit named choices, including effort.
   Preserve narrower limits and verify outgoing settings through the host.
2. Apply the [model-selection rules](../../review/references/model-selection.md)
   for reviewers, alongside subscription headroom and host effort, permission
   and provider limits.
   Gate reviewers supplement required primary coverage unless the
   owner explicitly changes an overridable requirement.
3. On a conflict, name the setting, constraint, affected task and eligible
   alternative. Hold that dispatch for the owner's choice. Continue independent
   work; neither availability nor silence permits a substitute.
4. On every start, turn and wake, reconcile ready independent tasks against
   dependencies, writer ownership, capacity and provisioning limits. Start
   useful authorized work without another prompt. Reserve required reviews;
   a cap is a ceiling, not a target, and does not justify invented work.
5. After an owner changes routing, follow implement's
   [routing handoff](../../implement/references/routing-changes.md) before
   replacement dispatch. Read it for checkpoint, cancellation and checkout
   preservation. Record model/effort changes as new plan-report segments.

See [validation scenarios](validation-scenarios.md) when checking these branches.
