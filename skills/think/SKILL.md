---
name: think
description: "Help decide, draw out a personal position or prepare a buildable brief. Use when asked to think through an idea, keep thinking, interview the user or stress-test a plan for implementation."
---

# Think through the decisions that matter

Choose the endpoint from the request. Reuse settled answers. Look up facts
before asking. When the request combines outcomes, do only the requested work
and apply readiness before any implementation handoff.

| Requested outcome | What to do and when to stop |
| --- | --- |
| Advice, analysis or a recommendation | Investigate, explain the tradeoff and recommend a course. End with the answer. Skip the interview, readiness review and artifact menu unless requested. |
| A personal position or a draft in the user's voice | Ask one short question for the missing position. Once known, draft immediately. Leave unconfirmed commitments open. Never send a draft without authority. |
| A brief in chat, including a build-ready brief | Give the brief now with labelled assumptions, acceptance criteria and checks. If asked to interview first, ask only about open choices, then deliver the brief. Stop there. |
| Readiness decision or implementation handoff | Resolve material decisions and obtain independent readiness review below. |

A request to draw out the user's views is an interview about content.
Keep routine technical decisions with the agent. A panel cannot supply the
user's personal views. If standing instructions or the request forbid
questions and the user has not explicitly requested an interview, give
a provisional outline. Label assumptions and leave personal commitments open. Never stall an unattended
task on a routine choice.

## Draft the brief

Use the supplied facts. For reversible details, state a reasonable default
and what would change it. For example, an export brief can assume all filtered
rows in the current sort order and visible columns. Flag permissions or data
exposure for verification before building. Never assume authority.

A request for the brief alone ends with the requested artifact. Skip the
readiness loop and artifact menu. If the user also wants a readiness verdict
or implementation, give the draft first and continue below. An explicit
request for an exhaustive interview still controls the depth.

## Check readiness for implementation

Find the decisions whose answers could materially change the goal, design,
risk or next implementation step. Look up small facts directly; delegate substantial,
independent investigations only when the host supports them and scope permits.
Apply [T3 dispatch preflight](../agent-tuneup/references/t3-dispatch.md) before those T3 investigations.

Ask the currently answerable questions together through the host's question tool,
or numbered text questions when no question tool is available,
with one decision per question, your recommendation first and its tradeoff.
Before asking whether to adopt a proposal, describe the concrete problem in
plain language. Give one observed example when available. If the problem is
still a hypothesis, say what evidence would resolve it.
Write each question for someone reading it cold: say what the thread is for,
use plain words and avoid jargon. In T3 Code, settle sub-choices you are
about 80% sure of, or can settle with the shared Decisions rule's panel, and
list them as decisions made for the user instead of asking.
Defer questions that depend on an unanswered decision. Do not turn routine,
reversible choices into owner decisions.

After the answers, revisit only affected decisions. The stop condition is that
the remaining uncertainty cannot materially change the next implementation step.
When you believe it is met, summarize the
goal, scope, choices, constraints, assumptions, observable acceptance criteria,
verification methods and unresolved gates in a concise brief. Preserve material
rejected alternatives and their reasons; do not exhaust every possible branch.
When an ambiguous multi-state transition is material to the brief, include at
most one optional user-facing Mermaid statechart to settle the states and
transitions, and reuse or link that same diagram downstream (such as in an
issue, saved brief or PR) rather than maintaining a duplicate diagram in
`raise-pr`.
If the user requests an exhaustive interview, continue to that endpoint instead.

Before certifying readiness or handing off implementation, call
[review-loop](../review-loop/SKILL.md) in readiness mode with the brief, original
request, settled decisions, evidence and intended next implementation step.
Use a separate reviewer for prose readiness and carry any stricter reviewer
requirements from the user.
Use the same loop record when a material gap sends a question back to the
user. Resume it after the answer.

If the loop returns incomplete, hold implementation. Still provide the brief
in the requested format, or offer the non-implementation artifact choices
below. Mark the brief incomplete and include the review gate and next action.

After readiness is established, honour an already-requested artifact or
implementation endpoint. A brief requested here ends in chat. Otherwise use the host's ask-user-question tool to ask
what the user wants to create:

1. An issue, with sub-issues when the work warrants them.
2. A Markdown brief saved to a file.
3. Complete the work now in the same session

For a chosen issue endpoint, apply [raise-issue](../raise-issue/SKILL.md) to
prepare and file the accepted brief in the owning repository.

Use numbered text questions only when no question tool is available. Wait for the
user's choice before creating either artifact. Carry the settled decisions,
assumptions, any statechart and unresolved gates into the chosen artifact. Confirm a missing issue
destination only if it cannot be inferred from context. For the Markdown option,
honour any supplied path. Otherwise use the host-approved artifact location,
verifying an ignored directory inside the session worktree when required.
Report the file's absolute path and preserve it for the user's handoff.

This skill alone does not authorize implementation. If implementation is already
requested, continue within that authority once material decisions are settled
and the readiness review establishes the stop condition.
For UI implementation, apply [choose-design](../choose-design/SKILL.md) after
settling product decisions and before editing when its trigger applies.
Preserve explicit constraints.
