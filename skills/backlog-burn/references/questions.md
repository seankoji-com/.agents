# Question playbook

The point of asking is to remove the decision that blocks the next action. A
question that does not change what happens next is noise.

## Decision ladder

Read this before triage, a decide turn, a ladder turn or a live action. In
T3 Code the owner's standing Decisions rule says who settles each decision.
Classify it first:

| Class | Backlog examples | Who settles it |
|---|---|---|
| Spending | Raising a budget, spend or usage cap. | Owner question: omit `ladder`. |
| Owner-only | Access, a credential or an outside party only the owner can supply. A repository rule that names the owner, such as careynas.net's protected issues, wiki edits and undocumented topology. `reviewOverlapApproval`. Authority the request did not grant. | Owner question: omit `ladder`. The ladder never widens authority or overrides a repository or host rule. |
| Risky | Closing a protected issue. Accepting a material risk. Closing a draft or a PR whose changes exist nowhere else. | `ladder: "risky"`. |
| Risky live action | Each manual deployment, live-host, secret or destructive-data action. | Not a workflow item: see [a live-write approval](#a-live-write-approval). |
| Routine | Behaviour, scope, compatibility or priority choices. Splitting an epic. Migrating now versus ignoring a dependency major. Implementer questions. | Decide yourself when about 80% sure; otherwise `ladder: "routine"`. |

### In triage

1. **Routine, about 80% sure:** classify the item directly (`dispatch`,
   `close` or `adopt`) and add `{ ref, choice, reason }` to `decisionsMade`.
   Ask no question.
2. **Routine, in doubt:** return the question with `ladder: "routine"` and
   `recommendedChoice` naming your choice.
3. **Risky:** return the question with `ladder: "risky"`. An ask to close a
   PR also carries `headSha`, the head your evidence assessed.
4. Start no panel in triage. The workflow sends a ladder turn for each
   tagged question when it reaches it, including one held back by the
   ten-question cap. A triage-only run starts no panel: ladder questions go
   to the owner as proposals.

### In a ladder turn

The turn names the question ID, choices, answer scope and the exact
`t3 workflow store set` command.

1. **Routine:** start
   [challenge's ladder second opinion](../../challenge/SKILL.md#ladder-second-opinion).
   If it agrees, record the recommended choice with source
   `challenge:<thread-id>`. If it disagrees, run a `routine` ladder
   [vote](../../vote/SKILL.md) on the question's choices. Record the majority,
   or the recommendation when there is none, with source `vote:<run-id>`.
   Include `reason` when the choice needs guidance.
2. **Risky:** start a `risky` ladder vote with the options `Do: <the proceed
   choice>` and `Hold: do nothing now and ask the owner`. Vote only on an act
   that serves the run's objective and spends nothing. Record the proceed
   choice, with source `vote:<run-id>` and `"riskyQualified": true`, only when
   the **Do** option wins **and** the result shows `riskyQualified: true`.
   `riskyQualified` checks the panel, not the winner: a qualified Hold, no
   majority or `riskyQualified: false` means record nothing. Set the vote's
   `deadlineMinutes` to the value the turn gives.
3. Begin the vote question or challenge brief with the turn's
   `[backlog-burn <run> <question> record-only]` tag and put the record
   command in its context. The vote result turn repeats the question, so the
   tag survives several panels in flight.
4. Return `started: true` with the challenge thread or vote run ID, or
   `started: false` when the panel cannot start. A risky start without the
   vote run ID counts as not started. End the turn.
5. **Record-only.** When a tagged result turn arrives, act on it only by
   running the record command. Never close, merge, deploy or message from it:
   the workflow acts after it reads the record, with its own checks. This
   replaces vote's "Act or return" step for tagged votes.

The workflow waits up to 12 minutes after a started panel, less near the run
deadline; with under five minutes left, or at a spend cap, it skips the panel.
Without a recorded result, a routine question takes `recommendedChoice` and a
risky question opens the owner card. A late result for an open owner card is
signalled as in [answers received in chat](#answers-received-in-chat). The
workflow rejects a record whose class does not match: a panel source
(`vote:`, `challenge:`, `coordinator`) never answers an owner question, a risky
question accepts only a proceed choice from the vote the ladder turn reported,
with `riskyQualified: true`. Routine records are not bound to one panel ID,
because a disagreeing challenge hands over to a vote. A PR close question
binds the head triage assessed: if the head has moved when the question opens,
the question is withdrawn for re-triage, and the workflow re-reads the head
after T3's detail cache before closing. A push between that read and the close
write is still possible; T3 has no head-conditional close.

### In a decide turn

An implementer question arrives as a decide turn. Return `decided` with the
choice when about 80% sure, `routine` with your recommended choice when in
doubt, `risky` for a risky step, or `owner` for spending, an owner-only
blocker or a repository rule. A `routine` verdict needs a listed choice, and
"Proceed with my guidance" needs the guidance in `reason`. A failed or
incomplete verdict asks the owner. For `routine` and `risky` a ladder turn
follows.

### In the report

List every decision that did not come from an owner message under
**Decisions made for you**: the result's `decisionsMade` and each question
whose `source` is `coordinator`, `ladder default`, `vote:` or `challenge:`.
Give the item, the choice and who made it.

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

## What to ask

### Answers received in chat

When the owner answers in the coordinator thread, relay the answer in that turn.
Use the workflow run, question ID, wait name and item/action scope from the
host or triage receipt. Read the owner-authored message. A recommendation,
assistant recap or issue comment is not approval.

For an open wait with a matching choice, use the host workflow signal. The
T3 CLI calls the workflow MCP tool when it is hidden from the thread:

```sh
t3 workflow signal '{"choice":"Approve the scoped edit"}' \
  --run <run-id> --wait <exact-wait-name> --id <stable-answer-id>
```

For backlog-burn version 10 or later, record an exact choice that arrived
after timeout:

```sh
t3 workflow store set 'backlog-burn/<run-id>/answers/<question-id>' \
  '{"choice":"Approve the scoped edit","items":["issue:#123 dispatch"],"source":"<owner-message-id>"}'
```

Copy the question card's **Answer scope** entries exactly. Issues use
`issue:#123 dispatch` and PRs use `pullRequest:123 adopt`, even when triage
called the PR action dispatch. The workflow derives approval from the
question's proceed choices. Include the owner's guidance in `reason` when
the choice requires it. If the owner chose a different approach, replace the
question with options that reflect the decision and relay the authorized choice
when the replacement opens. A different item or action needs its own authority.

If a recorded answer has an open wait, withdraw it after saving the answer so
the workflow reads the record immediately:

```sh
t3 workflow withdraw --run <run-id> --wait <exact-wait-name>
```

Verify the signal or recorded decision. An expired answer is reconciled on the
next pass while the run is active. Carry it into the next run if this run ended.
Report the handoff if the host rejects it.

### A decision that makes an issue dev-ready

This is routine: settle it under the [decision ladder](#decision-ladder). When
it needs a ladder question, name the missing choice, the two or three viable
answers, the evidence, and what each answer unblocks. Offer "defer" when the
work may not be wanted now.

### Protected closure or material risk decision

Ordinary evidence-supported obsolete, already-done and low-value closures need
no question during burn-down. Apply the classification rubric and report the
verified closure. A protected issue or a material risk decision takes a risky
ladder question. A stricter repository rule that names the owner takes an
owner question.

> **#456 — retire this protected issue about an already-retired component?**
> Evidence: current source and #400 confirm retirement; the protected label
> requires your review. Recommended: close as not-planned with this evidence.
> Alternative: keep open if a related live risk remains.

For these cases, wait for the recorded answer before closure. Never present a
proposed closure as already done.

### A live-write approval

A live action is not a workflow item: the workflow can only close, dispatch
or adopt. The coordinator settles it in its own turn, one action at a time,
after the repo-side work merges or in a merge turn. Run a `risky` ladder vote
on the action and carry it out only when the **Do** option wins and the result
shows `riskyQualified: true`. Otherwise ask the owner through the host's question
tool. Put these in the vote's `context` and in any owner question:

- exact host and command or API call;
- what will change and the blast radius;
- the rollback or restoration path;
- the verification after the action;
- the window and whether a restart is involved.

A merge that already triggers an automatic deployment is covered by the standing
merge authority, not by this vote. A repository rule that names the owner for
the action keeps the owner question. If no vote qualifies and the owner cannot
answer, stop at the proposal and record the blocker.

### A scope split

Routine. Split it yourself when about 80% sure; otherwise use a routine ladder
question:

> **#789 is three independent outcomes. Split into #789a/b/c and implement a first?**
> Recommended: split, because each has a separate acceptance test and owner.

### A pull request closure or dependency migration

Closing a draft or a PR whose changes exist nowhere else takes a risky ladder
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

## Stop condition

Stop asking once the issue closes under the rubric or the owner declares a hold. Every
blocker the agent cannot resolve becomes a question first. Continue independent
work; do not turn the round into a status request.

An unanswered question pauses only its dependent work. Continue discovery,
dispatch and delivery for independent issues where the host permits. Before a
voluntary yield, apply backlog-burn's queue audit. A watch tool that says "end
your turn" is called last, after the audit, not first. If a tool forces an
earlier yield, preserve the discovery cursor, ready queue and task/watch
receipts for the next wake rather than claiming background progress.

Report "awaiting owner" only when all remaining issues and PRs are explicitly
held, in flight elsewhere or await actually submitted questions, with at least
one unanswered. Keep questions
and continuation active; without a question tool, ask the same batch explicitly
as plain text. Unexamined work, approved-but-undispatched work, investigations,
live steps without exact approval questions and owned PRs with actionable gates
cannot justify this pause. An owned PR whose only remaining action depends on a
submitted unanswered question may pause with its watch and ownership retained. Work with a verified live owner elsewhere needs no ownership question:
record its owner link and next trigger without claiming to own or monitor it.
Silence is not approval, and a status report is not completion.

## Anti-patterns

- Asking the owner a routine or risky decision the ladder settles.
- Asking one question per turn when ten independent decisions are ready.
- Asking the owner to choose something the code already settles.
- Asking for confirmation of an ordinary closure already authorized by the rubric.
- Presenting a recommendation without the tradeoff.
- Treating silence as approval.
- Calling an agent blocker an owner hold.
- Asking for a blanket "yes to all live changes" instead of per-action approval.
- Stopping a whole backlog because one issue needs an answer or one PR is watched.
