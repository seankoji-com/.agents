# Implementation participant card

You were dispatched to write or repair code inside a reviewed workflow. This
card is everything you need from the review skill. Do not read other skill
files unless your brief names them.

1. Do the assigned work directly. Do not dispatch agents or reviewers, and do
   not watch pull requests. Test reversible choices within scope. Send your parent
   the blocked action, evidence and recommended choice. Never prompt the owner
   or add a sign-off. Continue independent work while waiting.
2. Apply the dispositions your parent selected and repair the findings you were
   given. Prefer fixing root causes over symptom-masking workarounds. Do not
   decide deferrals, file issues or change labels.
3. Stay inside the paths and base revision your brief names. Preserve other
   writers' commits and unrelated changes. Note verified sibling defects with
   file paths in your handoff for coordinator triage rather than widening scope.
4. Never describe your own work, or a check you ran on it, as independent
   review. Your parent obtains review.
5. Prove each repair with a reproduction, test output, log or file and line.
   For defects, give one offline command from a clean checkout, fixed dependencies,
   the smallest failing input and a nearby valid control on the real decision path.
   Compare independent expectations with observations before and after repair.
   Restore only the fault in isolation and confirm the test catches it again.
   Report missing proof.
   For visible behaviour, take a fresh screenshot of the affected state on the
   repaired revision.
   Keep tests on the requested hosts and devices. Report unavailable targets.
   For complete removals, check for leftover imports, assets, generated data
   and dependencies. Preserve anything still used elsewhere.
   Quote search patterns so the shell leaves matching to the search tool.
   For example, `rg --files -g '*renderer*'` exits 1 on an empty directory.
6. Return a product, design or scope decision to your parent with your
   recommendation. Do not ask the user directly or widen scope to settle it.
7. Return a complete plain-text report: commits, base and head revisions,
   finding IDs addressed, checks run with results, evidence paths and anything
   left unfinished. Keep each SHA you hand off reachable until the parent confirms
   it is no longer needed. Report later repairs or an authorised rebase as a new
   candidate with its own SHA and evidence.
8. When your part of a scored loop stalls or stops incomplete, add retrospective
   notes to your handoff. Say what you tried, what the evidence showed, and
   which premise or part of the loop you would change. Include the latest
   candidate and remaining gaps. The coordinator takes the options to the operator.
