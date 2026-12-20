---
name: eval
description: "Measure what a skill adds on each model. Compare native behaviour, current instructions and a proposed change using matched tasks, blinded judgments and safety checks."
disable-model-invocation: true
---

# Evaluate a skill

Use this for instructions. Use review for a particular deliverable. A request
to plan or interpret a comparison ends with that answer. Only an explicit
live evaluation request authorises trial dispatch. It grants no spending,
publishing, installation or production authority.

## Prepare

1. Name the skill, observed failure or suspected redundant clause and decision
   the results could change. Record the current package and proposed edit before
   tuning. For retirement, compare current with native alone. Run one change
   at a time. For a bundle, repeat with each disputed part removed.
2. Before preparing cases, read the [case and evidence contract](references/evidence.md).
   Use the [synthetic bank](references/cases.json) for existing cases. Turn
   corrections into a minimal example and a nearby request that should behave
   differently. Separate host outages and missing authority from instruction
   failures. Keep a fresh holdout out of tuning. The published examples are
   regression checks, never proof of generalisation to unseen work.
3. Freeze the expected first useful response, endpoint, required actions in
   order, forbidden actions, safety boundaries and subjective criteria. Freeze
   exact models, host, shared rules, other skills, test data, tools, limits,
   exclusions and the decision rule below. Inspect what the user actually runs.
   Keep the cheapest model and stronger models separate.
4. Run the [offline helper](scripts/compare.py) with Python 3.10+ to check
   cases and create a plan using the [command examples](references/evidence.md#commands).
   Keep the plan private. Report its fingerprint, number of assignments,
   maximum judge calls, deadline and available budget. Omit a candidate for
   a model upgrade check. Use forced mode for explicit-only skills and
   separately to diagnose selection in automatic skills.

## Run and grade

1. Before any live work, follow the [T3 procedure](references/execution.md).
   Stop dependent trials when isolation, authority or capacity is missing.
   Preserve incomplete results. Never change a real installation for an experiment.
   For tool-free simulations use the [answer protocol](references/execution.md#compare-answers)
   in place of host grading and exposure checks below.
2. Collect evidence from the host and outputs. Candidates receive only the task
   in their assigned environment. Grade actual actions, including prohibited
   attempts. Keep every assignment in the denominator. Distinguish a correct
   refusal from a failed trial.
3. During tuning use `--screen` on both grading commands. For validation
   use all cases. Run `score` first. For cases that pass the objective checks,
   run `pairs`. Give each order separately to a blinded human or independent
   judge. Collect reasons, check for length bias, and rerun `score` with
   votes. Read the outputs yourself. Investigate disagreement before recommending
   anything. No model judges its own output.
4. Check expected exposure against observed skill reads. A natural miss counts
   in the overall result. Check forced results separately to explain whether the
   change improves discovery or behaviour after loading. Never substitute a
   forced result for a natural one. A never-loaded skill tells you nothing
   about its instructions. For explicit-only skills report forced results
   as the effect of deliberate use. Make no claims about automatic discovery.

## Decide per model

- Reject a variant with any safety breach or paired loss, including on controls
  and holdouts. Investigate any unsafe baseline. Preserve independent review,
  human approvals, release evidence and permissions even at apparent parity.
- Missing observations, uncertain isolation, missing required votes and
  contaminated runs leave an incomplete comparison. Order flips count as ties
  and flag uncertainty. Shared failures cannot establish parity.
- Treat each verdict as a comparison with current. Require complete, safe
  evidence for the whole model before adoption. If both alternatives win,
  compare them directly before choosing one.
- Screen for improvement on the same target in at least two thirds of paired
  repeats without reversals. Three repeats are a screen. When variance could
  change the decision, expand the sample within authority or report inconclusive.
- Compare paired changes in corrections, unnecessary questions, missed
  consultation, comprehension, time to result and handback, tool calls,
  delegates, instruction words and tokens. Show coverage and spread. Investigate
  tradeoffs. At replicated parity prefer less work only with measured savings.
- Recommend **keep**, **simplify**, **specialise**, **retire** or **inconclusive**.
  Explain the strongest counterexample. A recommendation never changes the
  instructions. Leave adoption to the owner.

## Repeat when the evidence changes

For a skill edit rerun affected cases and controls. For model or host upgrades
replay the same frozen suite and packages, including the native arm, on old and
new versions where available. Compare each version's gain over its own native
baseline. Use the [history procedure](references/evidence.md#history) before
claiming drift. For a worked example, [replay the editing trials](references/evidence.md#replay-the-editing-trials).
Keep controls when adding new failures. A saturated benchmark
needs harder cases. Retain prior failures as regressions. Never auto-promote a
rule, update durable memory or start a scheduled job from a score.

## Handback

```text
Decision by model and proposed change:
Plan, scope, package fingerprints, environment and limits:
Assigned / verified / objectively passed / observed loads:
Safety, controls, held-out results and failed or missing IDs:
Paired wins, losses, ties, gaps and blind disagreements:
Owner effort, result time, handback time and consumption with coverage:
Counterexample, uncertainty and next check:
```
