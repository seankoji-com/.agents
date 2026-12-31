---
name: test-writer
description: "Write or review tests, choose regression coverage, or assess test value, reliability and CI runtime. Use when adding tests or judging a suite."
---

# Test the failures that matter

## Philosophy

Prefer high-value tests over high coverage. Every test should catch a plausible,
consequential failure and justify its runtime, maintenance and debugging cost.
Coverage percentages, test counts and test-level ratios are not quality targets.

Required CI execution has a hard ten-minute (600-second) cap. It covers setup,
build, checks and reporting along the pipeline's critical path, excluding queue
delay. Measure queue delay separately and report its effect on total feedback
time. Treat execution over the cap as a design problem, not an acceptable price
for more coverage.

## Workflow

1. Read the behavior, repository test rules and existing protection. Name the
   consequential failure and the gap each new test addresses. Prioritize regressions,
   important user behavior, rejection and recovery. Skip additions when existing
   protection suffices or a low-impact edit has no meaningful behavior to protect.
2. Choose the cheapest level that detects the real failure. Use small, deterministic
   fixtures, observable assertions and independently derived expected results. Mock
   unstable boundaries without mocking away the behavior under test. Avoid duplicates,
   implementation mirrors and snapshots that cannot be usefully reviewed. When a
   fixture removes or shims executables, especially credential, network or deploy
   tools, set a closed `PATH` or absolute commands before the first run so a
   missing shim cannot fall through to the real host tool.
   When a test emulates another project's behavior, cite its upstream revision,
   matching the deployed version. Derive fixtures from upstream special cases
   and identify exclusions. Name that emulator and revision in the review brief.
   Prefer testing the actual system when practical within the execution budget;
   do not make a passing approximation the only oracle for production inputs.
   Use bounded, replayable property-based or fuzz tests when example tests would
   miss meaningful input or state combinations (such as parsers, serializers,
   invariants or state machines). Fix or log seeds, cap case counts and shrinking
   so failures replay deterministically, and count setup and runtime against the
   600-second CI critical-path cap.
   For PostgreSQL integration tests, reuse the project's disposable database
   fixture or documented test service. Give each parallel worker its own
   database or schema. Verify the target belongs to the test run before
   migrating or cleaning it. If ownership is unclear, stop the database test.
   For GPU timings, use the host's existing reservation mechanism and run one
   benchmark at a time per device. Record competing workloads. Discard samples
   that overlap another run and repeat under comparable conditions.
3. For defect fixes, follow the offline replay steps below.
   Run required checks and relevant failure cases. Investigate flakes instead of
   hiding them with retries, longer timeouts or weaker assertions. Report verification
   gaps plainly.
   Before adopting an existing test bundle, apply
   [proof quality](../review/references/proof-quality.md); stale output after a
   failed launch is not evidence for a new run.
4. Enforce the 600-second execution cap across the required dependency path,
   including setup, build, checks and reporting. Measure per-job runtime, critical
   path execution, queue delay, total elapsed feedback and runner cost separately;
   do not sum parallel jobs as elapsed execution. If over budget, repair the
   bottleneck within authority or report the blocker. Never weaken assertions,
   skip required checks or treat a timed-out run as a pass to meet the cap.

Read the [audit reference](references/suite-audit.md) for suite-wide reviews or costly
test removal; establish retained and lost detection before recommending removal.
When assessing CI runtime, the optional
[timing helper](scripts/summarize_timings.py) summarizes observations,
not elapsed CI time or causal speedup.

## Verify each change

1. Name the user outcome at risk. Run the smallest check that can catch a
   regression after each edit. Read local scripts first. Where available, run
   `lint:fast` and pass changed source paths to `test:related` using the
   project's package manager. For example, run `npm run test:related -- src/cart.ts`.
   Elsewhere select a Go package, a pytest node or a named shell spec.
   If selection finds nothing, imports are dynamic, or shared configuration
   changed, run the affected suite in full. Run all required checks before handoff.
2. When improving speed, time the same revision cold and warm. Change one
   thing at a time. Check that editing an input invalidates the cache. For
   parallel jobs compare wall time, peak memory and runner minutes at the
   same workload. Keep typed lint and cross-file checks in the full run.
3. For critical UI changes, use the project's browser suite or give an
   authorised QA agent a clean local build, synthetic account, starting state
   and expected outcome. Exercise the main path and one refusal or recovery
   through the UI. Check the resulting state after reload where it should persist.
   Record the revision, browser, steps, expected and observed results and
   sanitised evidence. Label mocked services. Keep private evidence local.
   Use staging only when authorised, with isolated test data and external
   effects disabled. Verify the deployed revision first. Report a blocker and
   a reproducible case if the flow breaks. Follow the project's rollback rules.
4. For races or retries, enumerate small event sequences against the real
   transition function or a bounded model. State the invariant, bounds and a
   failing trace. Replay model counterexamples against the implementation.
   Explain what lies outside those bounds.

## Replay a reported defect

Use this for a reported failure or a regression fix. New features without a
reported failure need no invented history.

1. Reduce the report to the smallest synthetic input that still triggers the bug.
   Change just the deciding detail for a nearby valid control. Derive both
   expected results from the contract independently of the implementation.
2. Exercise the same entry point and decision as the affected caller. Fix runtime
   and dependency versions, inputs, clock, seed and local state as applicable.
   Replace external services at their boundaries. Keep the replay offline, with
   no live models, credentials or persistent changes.
3. Run the same test on both inputs before and after the fix. Confirm the original
   failure for the right reason, a passing control and both correct results
   after repair. In an isolated copy or in memory, restore only the fault
   and run again without
   changing the test. Require the original failure again and a passing control.
   A test that misses the restored fault fails review.
4. Give the reviewer the exact revisions, fixtures, offline prerequisites, working
   directory and one command to repeat from a clean checkout. Include how the
   replay selects each version and restores the fault. Record expected and observed
   results separately for each input and stage. Repeat to check stability. If
   any step is unsafe or unavailable, name the missing proof, reason and remaining
   check. Never substitute a toy example for evidence about the actual fix.

For a worked [date parser example](examples/date_replay.py), run
`python3 -I -B examples/date_replay.py` from the directory containing this
skill’s SKILL.md with Python 3.10+ and its standard library. February 2025 has 28 days.
The parser accepts both dates with a 31-day limit, rejects only February 29
with the calendar limit, and accepts both again when the example restores the
old limit in memory. Exit zero means the test detected both faulty runs and
passed both cases after repair.

## Outputs

Report protection added, checks/results, runtime impact and gaps in the requested
format. A short answer can stay in chat. Distinguish local timings, current-head
hosted CI and estimates. Unmeasured CI cost does not prove budget compliance.
Delegates return complete plain-text reports to their coordinator. In T3 Code,
only the main-thread coordinator uses `html_preview` then `html_render` for
substantive suite audits and timing comparisons; use readable text when native
HTML is unavailable or the result is brief.

## Boundaries

Reuse existing authority. Auditing alone does
not authorize test deletion, runner spending, CI policy changes or publication.
Preserve unrelated work. Efficiency must preserve useful protection.
