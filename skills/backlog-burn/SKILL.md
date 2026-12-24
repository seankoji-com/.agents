---
name: backlog-burn
description: "Clear a repository's open issues and pull requests, or cover every repository in a named organisation. Use when asked to clear, burn down or get the backlog to zero."
---

# Burn the backlog to zero

Bring open issues and pull requests to zero. Close delivered or obsolete work
with evidence and start ready fixes while you triage the rest.

The coordinator owns triage, questions, closures, PR watches, merges and reports.
Use native T3 delegate_task for implementation and independent review.
Read [plan-report](../plan-report/SKILL.md) before proposals, task completion
updates, handback and requested reports.

## Scope and authority

Issues and PRs share one scope: the current repository, unless the owner names
an organisation. For an organisation, read [org mode](references/org-mode.md)
before discovery. Keep one queue for all repositories.

- A burn-down request ("clear", "burn down", "get to zero") authorises:
  implementing through T3 delegates, pushing scoped branches,
  opening PRs, requesting independent review, squash-merging when the
  repository's gates are green, babysitting unowned open PRs, closing PRs
  unmerged under [the PR rules](references/pull-requests.md), and closing
  ordinary issues under [the classification rubric](references/classification.md).
- Merging includes any automatic post-merge deployment; name it in the report.
- "Inventory", "triage only" or "ask me" requests are read-only:
  no writes, dispatch or merges.
- When a decision arises, read [the decision ladder](references/questions.md#decision-ladder):
  decide routine choices. Check authority for each manual deployment, live-host,
  secret or destructive action. Ask about uncovered spending, protected
  issues, material risk, closing a draft or unique PR, owner-only blockers and
  repository rules.
- Explicit read-only, no-merge, no-close or release holds override all of the
  above. Never bypass a required approval or force-push a shared branch.

## 1. Prepare the run

1. Read the repository's `AGENTS.md`, contribution guide and known-live-issues
   index. For careynas.net, also read [its profile](references/careynas-net.md).
2. Before discovery read and initialise or resume the [ledger](references/ledger.md). On wake run its
   resume checklist first. Respect existing live owners including legacy
   workflow runs. Never start a second writer.
3. List open issues and PRs through T3, then GitHub MCP, then gh as needed.
   Paginate both to exhaustion. Record counts, IDs and gaps. Classify headers
   first and verify current evidence before acting. Read-only requests end
   with inventory and proposed actions, without model questions or delegates.

## 2. Confirm models before dispatch

1. Call `orchestrator_capabilities` once per thread. Apply
   [dispatch preflight](../agent-tuneup/references/t3-dispatch.md) before
   dispatch and [review selection](../review/references/model-selection.md)
   when choosing reviewers. Without native T3 delegation report the gap and
   return the authorised read-only inventory.
2. For each new burn ask the owner through the main thread's native question
   tool in one batch:
   - Which model should implement fixes and repairs?
   - Which model should independently review them?
   Offer available provider/model choices and settings with recommendations
   first. Include any named choices. Require explicit confirmation of both
   roles before any dispatch. Continue read-only discovery while waiting.
   Silence, defaults and past runs never confirm a selection.
3. Verify the pair. Code reviewers must differ in family from every material
   code author, including repairers. Recheck adopted heads. For conflicts,
   unavailable routes or substitutions, explain and ask for an eligible
   replacement. Hold affected tasks. Never switch silently.
4. Record confirmed routes, effort and answer receipts in the ledger. Reuse
   them on resume within this run only. Pin every `delegate_task` using
   `target.providerInstanceId`, `target.model` and supported `target.options`.
   Check actual settings and stop mismatched work. Follow the host's returned
   `next` without polling.

## 3. Keep one queue

- **Qwen4 has a hard ceiling of three concurrent streams.** Apply the
  [capacity check](references/ledger.md#delegate-capacity) before every
  dispatch, retry and resume. Count aliases and all roles sharing local
  inference across repositories. Require one stream per delegate, no nested
  workers or parallel model calls. Respect smaller host and service limits.
- Before assignment read [PR ownership rules](references/pull-requests.md) first. Link covered
  issues to their PR. Prioritise adopted PRs, repairs and reviews.
- Apply the [classification rubric](references/classification.md) before
  assigning a fix. For authorised closures give evidence and verify the
  resulting state and reason. Separate completed work from retirement.
- Use the [question playbook](references/questions.md) for blockers. Record
  answers directly and resume affected work. Continue independent tasks.
- Refill freed slots with verified independent work. Serialise overlapping
  changes. On shared service failure pause affected dispatch, preserve
  partial work and verify recovery before a bounded retry.
- End the brief for each launched top-level worker thread by telling it to run
  [settle](../settle/SKILL.md) when complete. Not for `delegate_task` children.

## 4. Deliver each fix

1. Read [issue status](../ship/references/issue-status.md) before starting an
   issue, opening a PR or verifying release. Dispatch one implementation task with
   `isolation: "worktree"` in the target project. Require workers to read the
   [worker card](../review/references/implementation-participant.md) at its absolute path. Supply
   scope, base, acceptance tests, restrictions and repository rules.
   Require a local commit, SHA, worktree, checks and remaining risks.
   Reserve publishing, owner questions and merges for the coordinator.
2. Apply [review](../review/SKILL.md) to the exact commit. Give a fresh
   read-only review delegate access to that immutable revision. Route findings
   to the confirmed implementer in the same checkout when available. Verify
   fixes and obtain fresh independent review for changed heads. Resolve or
   track findings under repository rules.
3. After checks and review, publish the verified commit and open or update
   the scoped PR within authority. Link it immediately. Reconcile the remote
   head and state before retrying any write. Cancel obsolete tasks with
   `task_cancel`. Never recreate a merged PR or reuse an occupied branch.
4. Apply [babysitter](../babysitter/SKILL.md) gates to every owned PR.
   Merge promptly when authorised and green at the reviewed SHA. Only the
   coordinator calls `watch_pull_request`. Batch all missing watches as the
   final parallel calls per the ledger, then end the turn. Release watches with `unwatch_pull_request` at
   handback. Check merge, deployment and live acceptance separately.

## 5. Reconcile and report

Repeat discovery on wake and before handback. At completion read the
[retrospective](../ship/references/retrospective.md) and run it once.
Apply the ledger's completion audit. Report zero only after fresh complete
lists show both counts at zero and required verification is complete.
Otherwise give coverage, outstanding owners, questions and next actions.

When changing this skill exercise the [validation cases](references/validation.md).
