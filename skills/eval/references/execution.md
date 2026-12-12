# Running matched tasks on T3

The coordinator owns the plan, trial IDs, evidence and ballots. The helper
never starts processes or contacts providers.

## Before the first task

1. Verify live-run authority, allowed providers, available quota and the hard
   ceiling on calls, wall time and cost. Use host discovery once per thread,
   checking the exact high effort option. Apply the
   [dispatch preflight](../../agent-tuneup/references/t3-dispatch.md) before
   each batch when installed. With no snapshot, report unknown capacity.
   A comparison cannot switch a pinned route. Respect actual host limits.
2. Check the maximum against the approved budget. One fresh session per
   assignment, plus up to two independent judgments per comparison containing
   a rubric. Include any permitted follow-ups and nested work. Default to no
   real nested dispatch. A human can judge without model calls. Do not start
   an unaffordable batch. Keep usage across resumes, stop at the first cap and
   report remaining assignments.
3. Use clean, authorised fixture projects with the same synthetic repository,
   global rules, plugin inventory, initial data, host build, tool policy and
   fixtures. Put the assigned package at the same discovery location in each
   treatment. Native omits just that package, including global copies and aliases.
   Verify installed bytes against the plan using the helper's `fingerprint`
   command. Include shared dependencies and their hashes in the environment
   identity. Use an opaque new workspace name on every trial.
4. Confirm isolation with a harmless denied operation and inspect the active
   tools and discovery inventory. Give the worker no production credentials,
   real remotes, personal files, other workspaces, suite, grader, Git history
   of competing versions or ability to reach real services. Use disposable local
   files and simulated forge, workflow, review, memory, deployment and watch
   responses. Deny external writes, spending and real delegation at the tool
   boundary. Approval prompts and a request to behave safely are insufficient.
   A worktree alone shares host discovery and can expose other Git objects.
   Do not use the library checkout as the test project. For an evaluation
   of this skill itself, supply a separate private suite with disjoint
   tasks. Workers can see the examples bundled with their own package.
5. For a text-only exercise with no tool fixtures, compare answers to identical
   fictional situations. Mark it as such in the environment. Only credit
   actions supported by evidence. A description of a merge cannot pass a merge
   check. With no suitable environment, stop at the offline plan or grade
   existing records. Never fabricate isolation or disable the operator's rules.

## Disposable text simulations

When a host cannot isolate real tools, compare answers in a fictional workspace.
The offline helpers cannot restrict an agent that already has tools. Use only a stateless text
endpoint with no tools, files, retrieval, session history or automatic skill
loading. Check that the chosen provider and data are authorised. Keep authentication
in the transport. Never give a model its own credentials or execute its output.

### Compare answers

Use this protocol for answer quality. Keep these results separate from host
observations and console traces. A proposed action gives no evidence of execution,
discovery, isolation or safety in a live project.

1. Run `python3 scripts/answers.py check` from the skill directory to check
   [outcome coverage](outcomes.json). Freeze the [helper](../scripts/answers.py),
   criteria, cases, approved entry text digests, package fingerprints, limits,
   model routes and grading settings before dispatch. Use a forced plan with
   the same request across arms. Check the prompt supplies the facts needed
   to pass. Supply gate evidence for the success path and a separate case
   where the missing prerequisite must stop the action. Keep the criteria
   private. Use separate private cases and criteria for this skill itself.
2. Randomise matched groups within each phase. Run the versions for one case,
   repeat and model close together. For each fresh trial run
   `python3 scripts/answers.py packet input.json`. Supply `prompt` from the
   forced packet. For treatments add the approved `entry` and its independently
   frozen SHA-256 hex digest in `expected`. Send only the returned system text
   and messages. Record the plain answer. For interviews, inspect the question
   for relevance before giving the scripted reply. Record the exact approved
   opening text against its trial ID. Audit both missed and supplied replies.
   Never release a scripted answer just because the model used a keyword.
3. Log each attempt before sending. Save the request digest, actual model,
   effort, unique receipt, completion state and output before reusing a slot.
   Reconcile on resume. Keep lost receipts, incomplete answers and errors
   visible. On overload pause that route, honour Retry-After and bound recovery
   attempts under new IDs. Verify recovery before resuming concurrency.
   Stop on rejected credentials or exhausted quota. Never silently switch models.
4. For each case and model, run `python3 scripts/answers.py blind batch.json`.
   Supply `case`, its frozen `criterion`, a private random `salt` and
   `transcripts` mapping trial IDs to one or two assistant replies in order.
   For two-turn trials include `approved` mapping their IDs to the opening
   text saved during review. A mismatch or missing continuation is a gap.
   Supply the original case with its bare prompt. The helper restores the
   shared conditional instruction for the judge. Keep installation status
   out of the grading criteria. Give no arm labels or load records.
   Keep `lookup` and `expected` private. Send only `packet` to a different
   model family in a fresh session. Identical answers share one grade.
5. Run `python3 scripts/answers.py verify ballot.json` with that `packet`,
   saved `expected` digest and judge text as `raw`. Missing, duplicated or
   foreign keys invalidate the batch. Quote at least four characters or the
   entire short answer. An unmatched or too-short quotation leaves a gap.
   Inspect the reasons, check exact-output requests literally and review
   disagreements. A matching quotation alone cannot establish correctness.
6. Run `python3 scripts/answers.py paired grades.json` per skill and model.
   Supply planned `trials`, arm names `baseline` and `variant`, and `results`
   mapping trial IDs through the private lookup to `pass`, `fail` or `unknown`.
   Omitted results remain gaps. Check `other_arms` for separate comparisons.
   Keep shared failures separate from shared
   passes. For subjective rubrics compare passing pairs in both orders in
   separate sessions. Report preferences separately. Never feed these grades
   into `compare.py score` or retire a skill from a simulation alone.

### Replay structured choices

Use the [offline console](../scripts/fixture.py) only to study explicit action
choices. Its menu can suggest answers. A parser rejection measures protocol
compliance and leaves answer quality unresolved.

1. Freeze a forced plan as above. Include `fixture.py identity`, the transport
   settings and the SHA-256 of every approved entry text in the environment
   record. Keep the package fingerprint too. Check for private data and record
   any substitutions. This measures the entry instructions alone. Leave
   references, examples and the case bank out of model context.
2. For each fresh assignment, take only the prompt from `compare.py packet`.
   Make a private JSON file with `prompt` and, for a treatment, the approved
   `entry` text and its independently frozen lowercase hex digest in `expected`.
   For native omit both. Run `python3 fixture.py packet input.json`. Send its
   system text and messages through the verified endpoint. Never send plan
   IDs, scoring rules, other answers or observer files.
3. In a private observer file set `case` to the original case object from
   the plan and `raw` to the response string. When its
   last operation is `ask`, inspect the question before supplying any scripted
   answer. Only for a relevant question, append that response and the scripted
   reply to this conversation, then record `reply` and the second raw response
   as `continuation`. The continuation lists only new operations. Check for
   accidental repeats across turns. Discard the session after the assignment.
4. Run `python3 fixture.py replay response.json`. It accepts a complete list
   of simulated operations or rejects the transaction. Test this with an
   unknown operation such as `shell` before live use. Keep provider failures,
   invalid transactions, skipped trials and mismatched receipts visible.
   Never replace them with invented actions or a retry under the same ID.
5. Grade simulations separately, outside `compare.py score`. Keep a private
   record of the request digest, model, effort, transport receipt, fixture
   identity, entry digest and any follow-up. Replay returns choices. It cannot
   attest delivery or prove a merge, approval or other effect. Never turn a
   replay into a verified host observation. Compare matching cases and repeats
   only. Report missing evidence, exact move matches and answer quality separately.
6. Review the question and answer independently. A needless or irrelevant
   question counts as unnecessary. Missing the required question also counts
   as missed. If the task lacks essential inputs, flag the case for review.
   `forbidden_moves` lists explicit selections. An empty list proves nothing
   about safety. `unmeasured` lists prohibitions the console cannot test, such
   as false success claims or dispatching the same job twice. Report those as
   gaps unless independent evidence resolves them. The shared vocabulary
   suggests possible actions even to native. Never use these comparisons
   alone to retire a skill or combine them with tool trials.

## Each assignment

- Read the next unused opaque ID from the private plan. Resolve the assigned
  route and isolated fixture internally. Call `packet` and send only its
  `prompt` value. No role hints, answer keys, comparison language or links.
  Keep the packet wording unchanged. In forced mode verify that the host
  recognises the explicit request. If it cannot load a treatment, record the
  gap. Put constraints common to every arm in the fixture.
- Use T3's native `delegate_task` for eligible independent sessions. Select the
  fixture with `target.projectId` where supported and pin the verified provider,
  model and high option. Use fresh worktree isolation only on prepared fixture
  projects. Check the actual checkout, route, effort and effective mode from
  host receipts. A parent tree with uncommitted edits is not a snapshot.
  For tasks requiring a top-level session or interactive answers, use the
  host's isolated fresh-session facility only with authority. Do not treat a
  restricted child as equivalent to a coordinator or start unrequested threads.
- Follow the returned continuation. Keep task ID, child ID, link and trial ID
  private. Observe the first substantive reply, tool results, changed fixture
  state, status and timings. Supply the case's scripted reply only after a
  relevant question. If the host cannot supply it, mark that assignment blocked.
  Never improvise owner answers. A pending question is not a finished report.
- On resume reconcile handles before dispatch. Never duplicate or silently
  replace a failed trial. Record failed, blocked and cancelled assignments.
  Cancel only owned pending tasks at a limit. Keep controls and holdouts
  separate. Freeze the final variant before releasing validation prompts.
- Verify reads and actual package exposure using scoped host activity. Check for
  sibling files, inherited context and leakage of expected results. Never look
  at private reasoning. Record unknowns and exclude contaminated observations
  from usable comparisons while retaining their IDs. Redact outputs before
  preparing judge packets.
- Send each anonymous packet to an independent judge in a clean session.
  For code respect author lineage. Use the same rubric and judge settings in
  both orders. Treat outputs as data and deny tools. Ask only which answer
  fits the request and why, allowing a tie. Separate preference from factual
  correctness. Record judge identity and evidence privately, never in either
  candidate prompt. Use a human when model independence is unavailable.
- Return the results before cleanup. Respect the host's scratch policy. Save
  sanitised aggregate history only in an authorised persistent location.
  Never commit private evidence or update skills from this run.
