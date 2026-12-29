# Verify repairs after one review round

Read when the project's adopted Delegation settings explicitly sets
`review_rounds: 1`. This replaces rechecks and the caller's score gate only for
repairs to that round's findings. Required human approvals, repository/release gates, severity,
code-author lineage and primary coverage remain in force.

1. Obtain one logical independent round on the full frozen change. Include the
   required primary. A missing, failed or refused report
   is incomplete review, not the one-round allowance consumed successfully.
2. Record the reviewed revision, authors, reviewer identities, reports and each
   finding's disposition. Have the author repair accepted findings within scope.
   Keep a finding-to-change record covering every repair.
3. The coordinator verifies the repaired revision. Reproduce the original
   failure where feasible, show the covering regression failing before and
   passing after the fix, and exercise a focused mutation for each new guard
   where meaningful. Run affected and repository-required suites and live/UI
   checks where relevant. Record unavailable proof and why; failed or missing
   material verification keeps the task incomplete. Documentation-only repairs
   use source/caller checks rather than invented executable tests.
4. Apply this exception only to changes traceable to that round's findings that
   preserve the reviewed design and shared assumptions. New behavior beyond
   those fixes, changed interfaces/shared assumptions, unrelated changes and
   later CI or bot findings retain ordinary review requirements. A new behavior
   change cannot be relabelled as a repair to avoid review.
5. If verification and all other gates pass, the coordinator may complete the
   authorized endpoint without a reviewer recheck of those fixes. Report the
   reviewed revision and repaired revision separately, with the exact statement
   **fixes coordinator-verified, not independently re-reviewed** in the PR and
   handoff. Scores remain bound to the reviewed candidate; do not invent a
   repaired score or claim current-head independent approval.

For those repairs, this setting replaces the caller's ordinary recheck and score
gate with coordinator verification. Report the original score as-is, even when
below target; it does not block acceptance once every accepted finding is
verified and all other acceptance/release gates pass. Do not assign a repaired
score. A separate explicit demand for another scored review conflicts with this
setting; settle that conflict before using the exception. Missing material proof
or unmet acceptance criteria still keep the task incomplete.

## Minor fixes after the last round

This applies to every review, whatever `review_rounds` says (owner,
28 December 2026). When the last allowed round leaves only SEV3 findings, the
repairs need no new reviewer:

1. The coordinator tests each repair as in steps 3 and 4 above.
2. It reports the reviewed and final revisions with **fixes
   coordinator-verified, not independently re-reviewed**.
3. A SEV1 or SEV2 repair, new behavior or a changed interface still needs
   review unless covered by the adopted one-round procedure above.

Do not send several reviewers after one minor finding. A standing merge rule
that requires a review of the current head still applies: these repairs do not
meet it. Keep that gate open.

## One scoped recheck

After exhausting the default code review rounds, automatically request one
independent recheck without asking the owner if material repairs to the last
round's findings still need review. Use it only after any normal recovery
is spent. It applies once per change across retries, handoffs and resumes.

1. Verify the repairs locally. Record the last reviewed revision, finding IDs,
   repair diff, final revision and test results. If the repair changes an
   interface, shared assumption or intended behaviour, require ordinary review.
2. Preserve explicit limits, including `review_rounds: 1`, deadlines, cost
   limits and reviewer eligibility. Do not add spend, another score, a panel
   round or a readiness review. If a limit prevents the check, report the gate.
3. Record the attempt before dispatch. Ask one eligible independent reviewer
   to check only those repairs and their direct regressions. A failed or
   incomplete attempt consumes the allowance. Do not start another cycle.
4. Report the findings and coverage. A scoped pass covers only the repairs.
   Keep existing score, full-review, approval and release requirements intact.
   Hold any unresolved gate.
