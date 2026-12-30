# Choose the reviewer

Read before selecting any reviewer or judge, including rechecks, additional
opinions and reviews inside implement.

For [Hillclimb scoring](../../hillclimb/references/judges.md), use its confirmed
roster. Apply this reference to Hillclimb's formal delivery review as usual.

1. Preserve explicit reviewer/settings choices within the route restrictions
   below, and preserve narrower fallback limits.
   If an explicitly named reviewer is lineage-ineligible, report the conflict
   and first eligible alternative; hold dependent review until the user accepts
   it or names another eligible reviewer. Standing defaults are not named overrides.
   A model the user gives for the whole task ("use Opus for this") picks the
   workers. It is not a named reviewer and does not limit the review: choose an
   eligible reviewer from another family as usual, without a waiver card. A
   reviewer is named only when the user ties the model to the review itself, or
   says no other model may be used.
   Default unspecified effort to high. With no named reviewer, apply the gates in
   rule 2, then take the highest-scored eligible provider. For written code,
   exclude every material code author's family, including repairers. Count
   orchestrators only if they wrote material code. Prose readiness requires a
   separate reviewer and allows the brief author's family. In mixed scope,
   apply the code gate to the written-code review. Honor stricter caller rules
   for plans, prose and visual judgments.
2. Before dispatch, apply [T3 preflight](../../agent-tuneup/references/t3-dispatch.md)
   and call its limits snapshot with `detail: "brief"`. After the lineage,
   permission, tool-support and authorised-model gates, take the provider with the
   highest `providers[].paceScore`. `null` is unknown, never zero, and an unscored
   provider cannot win. Match the model inside that provider to the role's
   difficulty. When no candidate is scored, or the tool is absent or erroring,
   record capacity as unknown and keep this static order, minus the routes that
   preflight step 3 excludes: Sol high, Opus high, Sonnet high via AGY, Grok 4.7
   high, Neon high, Hydrogen high, DeepSeek Flash V4.1.
   AGY means the Antigravity provider route, not native Claude or OpenCode.
   Opus and Sonnet share the Anthropic lineage; routing Sonnet through AGY does
   not change it. Skip lineage-ineligible and gated routes.
   Try each candidate at most once per selection; never cycle.
3. Score-driven choice may hand a review to a weaker family than a fixed chain
   would; that trade-off is accepted, and lineage, the difficulty match and high
   effort are the remaining protections. Grok 4.7, Neon, Hydrogen and DeepSeek
   Flash V4.1 are ordinary candidates, including for primary review. Every
   unlisted model, including Argon and Muse/Wonder Full, requires the user's
   explicit selection.
   Dispatch DeepSeek Flash V4.1 directly through the host. For T3's OpenCode
   LiteLLM route, verify `litellm/deepseek-v4.1-flash`, set effort under rule 5
   and apply the T3 permissions rule. Apply DeepSeek family eligibility even
   when the model runs through a different provider.
   - LiteLLM tries OpenDesign, Command Code and OpenCode Go before paid DeepSeek
     and OpenRouter. Tell the owner that fallback can spend credit. Check gateway
     records before claiming a charge or exhaustion. Another model's quota and
     a local variant error say nothing about DeepSeek capacity.
   - Preserve the owner's 24 December 2026 permission for OpenRouter review
     credit only. It covers no other purpose or paid route. For a no-spend
     review, verify that paid fallback is disabled before dispatch.
   - On a 402 (credit exhausted), stop using it and report. Never top up or
     switch to another paid route.
   - Its place in the order is unchanged, so eligible free routes ranked above
     it go first.

   Any Gemini model through LiteLLM (`litellm/*gemini*`) is a different, prepaid
   route. It is not eligible without the user's say-so for that review. Neon and
   Hydrogen here mean the Antigravity login. On a 402, follow the credit rule above.

   `vote` ballot seats are not reviewers or judges: they follow the fixed roster
   and fallback in its T3 workflow, and this reference does not apply to them.
   When a vote seat is unavailable, that workflow makes the single DeepSeek
   substitution; read the [vote skill](../../vote/SKILL.md) for how to start it.
4. Record each chosen score with its basis, the gates applied and every lineage
   exclusion. Other failures do not
   establish exhausted credits or insufficient headroom. If no authorised eligible route
   remains, report the gate and hold dependent review for the user's choice.
   Cost optimisation, automatic upgrades, additional judges and requests for
   another opinion do not expand these eligibility rules or raise the default effort.
5. For every selection, named, default or fallback, verify the outgoing model and effort
   options through the host. Give the reviewer its expected identity/settings in
   the brief. Compare available execution metadata and the reviewer's self-report
   before accepting the report. Conflicts block acceptance; missing evidence stays
   unverified. A user-directed reassignment supersedes the earlier choice; record
   that authority and the revised settings instead of treating it as substitution.
   Use high effort for every listed model. Set it through the host's control where
   one exists. Where a route exposes none, as Gemini can, select its high-named
   variant. With neither a control nor such a variant, keep the provider default
   and record effort as not applicable. Verify high through the host option or
   model variant for the other listed models; do not infer it from an inherited
   default.

Additional opinions cannot replace a required independent primary.
Raising effort above these defaults still needs the user's explicit choice.

For a second opinion requiring an unused lineage, apply that exclusion to the same
gates and score selection.

## Selection examples

| Situation | Primary reviewer |
| --- | --- |
| Best-scored provider did not author the code | its difficulty-matched model at high effort |
| Best-scored provider authored the code | the next best-scored eligible provider |
| Sonnet via AGY outscores Sol; no lineage conflict | Sonnet high via AGY |
| Grok 4.7 outscores Sol and Opus; no lineage conflict | Grok 4.7 high |
| DeepSeek Flash V4.1 is the eligible named reviewer; the host lists the OpenCode LiteLLM route with no options | Dispatch it directly with no option; effort is not applicable |
| DeepSeek materially authored the code; DeepSeek Flash V4.1 is named | Report the family conflict and offer an eligible alternative |
| The user said "use Opus for this whole task" and Opus wrote the code | The best eligible provider outside Anthropic; no waiver card |
| Only a Gemini route through LiteLLM is left | Report the gate and ask; it spends prepaid credit |
| No candidate is scored | The first route in the static order that preflight does not exclude |
| Explicitly named Sol; Sol authored | Offer an eligible alternative and hold |
| Sol orchestrates; Opus/Fable wrote the code | Sol eligible, no waiver |
| Opus wrote a prose brief and Anthropic has the best quota pace | A separate eligible Anthropic reviewer may check readiness. |
| Sol wrote prose and Opus wrote code in a mixed change | Exclude Anthropic from written-code review. Sol's prose adds no exclusion. |
| The owner explicitly requires a different family for prose readiness | Enforce that rule before quota ranking and stop if the required route is unavailable. |
