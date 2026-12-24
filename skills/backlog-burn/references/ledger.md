# Ledger

Keep one markdown ledger for the run. Prefer an ignored directory in the session
worktree, for example `out/backlog-burn/ledger.md`; confirm it with
`git check-ignore`. If the repository has no suitable ignored path, use a
session-owned temporary directory and record its absolute path in the report.

## Header

```markdown
# Backlog burn — <owner/repo> — <YYYY-MM-DD>

Start count: N issues, N PRs
Current count: N issues, N PRs
Discovery cursor: <page/cursor or complete>
Unexamined issue and PR IDs: <IDs; never imply the backlog is fully classified>
Ready queue: <issue IDs, acceptance scope and overlap constraints>
Slots: <host ceiling and scope/evidence; run cap <=20; active workers/reviewers;
reserved streams; available capacity; review headroom; contention limits>
Unused capacity: <specific reason and next discovery or dispatch action>
Implementation model and effort: <confirmed route and answer receipt>
Confirmed reviewer route: <provider/model and lineage eligibility>
Board read: yes | no (<reason>)
Authority: standing merge on gates; ordinary evidence-based closures;
protected closures and material risk acceptance need owner review; live writes per action.
Ship plan and execution manifest: <parent plan and task/thread evidence>
Retrospective: pending | complete | incomplete; <history boundary, coverage,
remaining read/time budget, proposal URLs or drafts>
```

## Table

| Issue | Title | Class | Evidence / missing | PR | State | Next action | Owner |
| --- | --- | --- | --- | --- | --- | --- | --- |

Classes: `unexamined`, `dev-ready`, `decision`, `evidence`, `live-only`, `duplicate`,
`already-done`, `substantially-done`, `obsolete`, `low-value`, `in-flight`,
`hold` (owner-declared), `blocker` (agent cannot proceed).

States: `queued`, `dispatched`, `in-review`, `checks`, `mergeable`, `merged`,
`acceptance-pending`, `closed`, `question`, `blocked`.

Keep open PRs in a second table:

| PR | Title | Author | Head SHA | Class | Evidence | Owner / watch | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- |

PR classes follow [the PR rules](pull-requests.md): `in-flight-elsewhere`,
`adopt`, `retire`, `ask`. For in-flight-elsewhere rows record the owner link,
the evidence it is live and the next trigger. For adopted rows record the watch
receipt. For closed rows record the evidence comment and read-back state.

For dispatched work record the task/thread handle, bound worktree, base/head,
model/effort and scoped owner. For a question record the actual submitted prompt
or request receipt, its affected issue/action and the answer when received.
For pending PRs or runtime acceptance record the current gate and continuation
receipt or the exact unsupported route. A plan entry is not a dispatch receipt;
an assignee or stale branch is not verified active ownership.

For closures record the verified useful outcome, current evidence, retired
residue, closure comment and read-back state reason. Separate completed from
not-planned retirement; an unfixed retired defect stays described as unfixed.

## Delegate capacity

1. Only the coordinator reserves slots. Limit total delegates to the smaller
   of 20 and available host capacity. Honour lower owner limits.
2. Before Qwen4 dispatch verify a shared backend concurrency limit of three
   or fewer, or verified exclusive admission through one coordinator for
   that backend. Separate ledgers and snapshots cannot prevent concurrent
   launches. Without either safeguard hold local tasks and report the gap.
   Never reconfigure the service to satisfy this check.
   Count distinct reservations and queued, active or interrupted
   tasks without confirmed termination across the shared service. Include
   known outside use, repairs, retries and reviewers on that backend.
   Resolve provider aliases by backend. Never budget three per role or repo.
3. Reserve before each launch. Allow at most
   `min(free host slots, max(0, 3 - occupied local streams))` new local tasks.
   Never submit overflow to the provider queue. Bind each receipt to its
   reservation once. Remote reviewers use only host capacity.
4. Release on confirmed rejection, completion or cancellation. A timeout or
   lost receipt leaves the slot occupied. Reconcile uncertain launches from
   T3 evidence before retrying. If occupancy cannot be established, hold
   affected dispatch and report the gap. Passive PR watches use no streams.
5. On resume inspect saved work, branch ownership and live PR state first.
   Continue from the verified commit. Preserve uncommitted changes and avoid
   a second writer. Record the next safe action if recovery is blocked.

## Shared GitHub API limit

The coordinator and its workers share one hourly limit. Put these rules in
worker briefs.

1. Prefer one combined query to many small ones.
2. Poll no more often than every two minutes.
3. On the first limit reply, stop and wait for the stated reset.

## Round log

After each question round, record the decisions and their consequences:

```markdown
## Round 1 — <date>

- #123: owner chose two-release compatibility → dispatch.
- #456: retired component verified in current source; closed not-planned with evidence.
- #457: useful outcome verified; optional checklist residue retired, no replacement issue.
- #789: split approved; filed #789a–c.
- #999: live write approved for <exact action>; executed and verified.
```

## Resume checklist

1. Refresh GitHub: issue states, PR heads, checks, reviews and threads.
2. Re-list open issues and PRs and reconcile the ledger against both live
   counts; mark stale rows. Classify new PRs and recheck in-flight-elsewhere
   owners under the PR rules.
3. Re-check every owned PR's current head and base; discard stale-head results.
4. Verify one receipt per owned PR waiting on checks or approval. Reuse
   existing watches. Release watches for merged or closed PRs.
   Hold no watch on in-flight-elsewhere PRs.
5. On every completion, PR notification, answer or continuation wake, reconcile
   active and reserved slots and refill capacity. Apply settled answers and dispatch ready
   work before submitting blocking questions. If the ready queue is empty,
   resume discovery from the cursor. At full delegate capacity, continue classification,
   investigation and owner questions, queueing ready fixes. Record receipts,
   unused-capacity reasons and questions unsent because dispatch required a yield.
   Keep the same issue owner and preserve the implementation model policy.
6. Report any ledger row that has no owner and no next action.
7. Resume the same ship plan and manifest; preserve retrospective coverage,
   cursors and budgets. An owner-question pause does not finish that stage.
   Record it as pending; missing authority or blocked filing for warranted
   proposals is incomplete, with drafts and an owner question. Newly filed target issues
   re-enter the queue without starting another retrospective or resetting budgets.

## Yield and completion audit

Record the reason for each yield: host-required continuation, actual unanswered
owner questions, or a terminal blocker. Submit all missing watches together as the final parallel tool batch,
one per pending PR with `until: "merged"`. End the turn after the batch.
If parallel registration is unavailable or a call fails, record uncovered
PRs as blocked with their next trigger and report missing coverage.
On the next wake reconcile missing receipts first. Preserve cursor, queued issue IDs, active
receipts and the first action on wake. Voluntary awaiting-owner requires no
unexamined, ready, approved-but-undispatched, investigable, unasked or actionable
owned work. An owned PR waiting only on a submitted question keeps its watch and
ownership through the pause. Work with a verified live owner elsewhere needs its owner link, evidence
and next trigger, not an assumed watch or hold.
Every residual item must instead have an explicit hold, a verified live owner
elsewhere or an actual unanswered question; silence and a status recommendation
do not qualify.

Zero requires fresh paginated issue and PR lists and verified delivery or
justified, authorized retirement for every closure. A handback where every
remaining item is held or in flight elsewhere stays "not zero". An owned PR,
an acceptance-pending issue or an unavailable continuation remains unfinished
and retains its owner and next trigger.

## Handoff

The ledger stays with the task artifacts until the run ends. Because the worktree
may be pruned, the final report must contain the complete open-item tables, not
just a pointer to the ledger.

The final report states:

- before and after issue and PR counts at a stated time, and items opened during the run;
- merged PRs with commit SHAs, and PRs closed unmerged with their reasons;
- completed versus retired issues and why, and follow-ups filed;
- still-open items by class, owner and next trigger, including in-flight-elsewhere owner links;
- the ledger path, discovery coverage and task/watch receipts;
- models and effort, retrospective coverage and proposals. Preserve the ledger while any issue, PR, follow-up
filing or hold remains. Follow the owner’s retention rules.
