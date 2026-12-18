# Question playbook

## Decision ladder

Use the owner's decision rules. Settle routine engineering choices from
precedent, tests or a reversible default. Escalate unresolved trade-offs
under those rules. Ask the owner for material preferences, missing authority,
spending, owner-only access and decisions reserved by repository rules.
Never vote on authority. Ask for model confirmation before dispatch even
when recommendations are clear. Apply the following batch rules to item
decisions after model confirmation.

## Batch protocol

- Ask up to 10 independent decisions per round through the host's question tool.
  If it caps the batch (Claude Code allows four), split the round across calls
  without waiting between calls.
- One decision per question. Do not combine "choose the behaviour and approve the
  deploy" into one answer.
- Recommendation first, with the tradeoff and the evidence. Include issue numbers
  and the consequence of each option.
- Defer questions that depend on an unanswered one.
- Do not ask what the code, issue body, comments or repository docs already
  answer.
- If the request was inventory or triage only, stop after classification. Do not
  close issues, dispatch or merge.
- Question-only requests also propose actions. Autonomous closure, dispatch and
  merge require clear, burn-down or implement intent within the requested scope.
- After the answers, restate the decisions in the ledger before acting.
- Dispatch newly ready issues before returning to unrelated triage or reporting.
  A released hold or approved fix without a task receipt is still actionable.
- Before a question that blocks or ends the turn, fill available slots with ready
  independent work and record dispatch receipts. If dispatch itself requires a
  yield, preserve the unsent question and submit it on the next permitted turn.
- If the owner requests evidence before choosing, investigate it, then explicitly
  submit the remaining decision. A recommendation ending "say the word" is not
  a pending question unless the question was actually asked.

Recommended question shape:

> **#123 — which compatibility window should the fix keep?**
> Recommended: keep the current two releases because the migration is already
> deployed. Cost: the old path stays until the next major.
> Options: two releases (recommended), drop immediately, defer.

### Protected closure or material risk decision

Ordinary evidence-supported obsolete, already-done and low-value closures need
no question during burn-down. Apply the classification rubric and report the
verified closure. A protected issue, a material risk decision or a stricter
repository rule takes an owner question.

> **#456 — retire this protected issue about an already-retired component?**
> Evidence: current source and #400 confirm retirement; the protected label
> requires your review. Recommended: close as not-planned with this evidence.
> Alternative: keep open if a related live risk remains.

For these cases, wait for the recorded answer before closure. Never present a
proposed closure as already done.

### A live-write approval

Check the request and
standing instructions for the exact action. Proceed if covered. Otherwise ask
only when necessary for the requested outcome. Include in the proposal:

- exact host and command or API call;
- what will change and the blast radius;
- the rollback or restoration path;
- the verification after the action;
- the window and whether a restart is involved.

Check automatic deployment against the repository's merge authority. Honour
owner-only rules. If required authority is missing, stop at the proposal
and record the blocker. Votes cannot authorise live changes.

### A scope split

Split it yourself if scope and priorities stay intact. Use a routine ladder
question for an unresolved engineering trade-off.

> **#789 is three independent outcomes. Split into #789a/b/c and implement a first?**
> Recommended: split, because each has a separate acceptance test and owner.

### A pull request closure or dependency migration

Closing a draft or a PR whose changes exist nowhere else takes an owner
question with the evidence and the recommended disposition. A dependency bump
that needs a real migration is routine: migrate now, or close with an ignore
rule for that version.

> **#46 — the hono 4.13 → 5.0 bump breaks routing across three modules.**
> Recommended: close with an ignore rule for 5.x until the router migration is
> planned. Cost: the service stays on 4.x. Alternative: migrate in this PR.

### An explicit hold

If the owner does not want the work, record an owner hold with the reason, owner
and next review trigger. A hold is not a closure unless the owner also confirms
the closure.

### A blocker the agent cannot resolve

Missing live access, an unavailable approval path, an outside party or an
unanswered external dependency is a blocker, not a hold. Ask the owner how to
proceed. A `blocked-external` issue stays open and is reported until the owner
decides. Only the owner's answer can end the loop.
