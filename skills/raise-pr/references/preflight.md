# Check delivery gates before creating a PR

Read this at delivery start, or before creating a PR when there was no earlier
preflight. Refresh it when the intended base, diff or repository policy changes.

## Read only what the task needs

In T3, start with native reads when they cover the repository and fields.
Use `pull_request_read` with the needed checks, threads, comments or diff.
Include resolved threads when needed and follow cursors. Use
`pull_request_list` for the current repository, `list_issues` or `read_issue`
for tracker data and `ci_logs` for check logs. Check the target, head,
coverage and freshness before sharing evidence with workers. A review
thread list cannot prove every review verdict.

Use the approved provider for missing data. Workflow definitions, run lists
and job metadata can need Actions reads. Use an authorised local checkout
for file or search results only when revision and search scope match.
Reuse a verified identity within the same authenticated context unless
the provider requires another check. If ruleset access fails, keep the gate
unknown. Retry only after correcting the scope or restoring access.
Never infer account, team, project or region state from a different service.

## Plan visual captures

Before editing visible UI, name the baseline and the expected after-capture
target, such as a local build, branch preview, staging or production. Check the
supported browser or device, login and test data for the relevant flows and
viewports. For a preview that does not exist yet, check how it is produced and
probe an existing equivalent route when practical. Record what the probe
establishes and which access still depends on the actual build. Apply
[HTTP evidence rules](../../review/references/proof-quality.md#validate-http-access-claims)
when using a read-only HTTP probe.

If no pre-merge path is available, identify it early. Ask in the opening batch
when the owner must choose access, post-release verification or a disclosed gap.
Apply [raise-pr's visual evidence rules](../SKILL.md#include-visual-evidence)
to any missing captures. Preflight grants no deployment or access changes.

Record any preview tab ID this thread opens. After evidence handoff, follow
[settle's cleanup rules](../../settle/SKILL.md#clean-up) for that ID.

## Verify head and reconcile creation

Before `pull_request_create`, verify the local branch and reviewed SHA, remote
branch and observed SHA (or absence), and intended base. In the nightly's native
tool `head` selects a local branch, including one in another worktree. Confirm
the supported mapping before allowing the tool to push. Preserve mismatched
upstreams and foreign locks. Report unsupported mappings or use an authorized
supported route under the active host rules. Never submit through a browser form.

An error after a possible push calls for remote SHA and open PR readback by
repository, head and base before any retry. Verify the returned or recovered PR
URL, reviewed SHA and base, then follow the host's linking contract.

| Situation | Action and stop condition |
| --- | --- |
| Local and remote head names match | Verify the mapping and confirm URL, reviewed SHA and base after creation. |
| Local and remote names differ | Check the tool's mapping support. Stop on an unsupported mapping unless an authorized route can preserve it. |
| Tool returns an existing PR | Confirm its repository, head SHA and base. Reuse the verified PR. |
| Push succeeds but registration or response fails | Read the remote and query the targeted open PR. Reuse a match. Retry once only after verifying absence and the expected remote SHA. |
| Remote head has an unexpected SHA | Stop and reconcile ownership before any push, retry or claim of creation. |

## Push when no person can answer

T3's `pull_request_create` can ask a person to approve running push hooks. When
nobody sees that card, the call hangs for about 65 minutes. A run is unattended
when it is:

- scheduled or delegated
- a top-level thread that an agent launched, in any turn the owner did not start

Do not call `pull_request_create` in an unattended run. When the host's rules
allow it, use this route from the first attempt. Otherwise report the blocker:

1. Push with `git push <remote> <src>:<dst>` as its own tool call. In Claude Code
   run it outside the sandbox from the start; the sandbox adds Git settings that
   a push hook can refuse.
2. Read back the remote SHA.
3. Create the PR with the GitHub MCP tool, verify its URL, head and base, then
   link it to the thread.

The repository's hooks still run. Never switch to this route after a person
declined, while an approval is pending, or to escape a refusal.

## Failed push recovery

1. Record the repository, destination, branch, local SHA, observed remote SHA
   and sanitised failure in the task handoff. Check for the matching PR and
   read back the remote ref even if creation reported failure. If either read
   is inconclusive, hold the write. Reuse a verified match.
2. If T3 hid the cause and the dotfiles audit is installed, run
   `python3 ~/.dotfiles/scripts/t3-approval-audit.py --pr-attempts` in the
   originating thread. Match the UTC start time to the failed call and pass
   the label back at handoff. If the match is ambiguous, treat the cause as
   unknown. Missing history or a generic Git error cannot justify a retry.
3. For a hook exit, inspect permitted diagnostics and run the relevant
   non-pushing checks. Never push to collect output. A refusal stands.
   For a transport error, verify recovery with a read. If the push landed
   but the PR did not, use the reconciliation rule above.
4. Retry at most once per task and target branch after evidence of repair or
   recovery, with current authority, matching head and all hooks enabled.
   Repair commits, new turns, handoffs and prior approvals never reset the limit.
   If blocked, retain the evidence and continue independent work.

## Hand off preview evidence

Record the retained capture and its parent-accessible path before cleanup.

| Tab state | Action and stop condition |
| --- | --- |
| Two tabs are open, one belongs to this thread and one to another | Close only this thread's task-owned tab after handoff, unless the user wants it kept. |
| Owned tab already closed | Record its closed state and stop. |
| Native close unavailable or denied | Report the tab ID and gap. Leave the tab in place. |

## Read effective rules and their producers

Read effective base-branch rules, including inherited rulesets, through the
supported API. On GitHub, `GET /repos/{owner}/{repo}/rules/branches/{branch}`
complements classic branch protection. A classic-protection 404 is not proof of
an unprotected branch. Include applicable classic requirements and repository
settings rather than treating either source as complete on its own.

Record required status contexts and their app identities, review requirements,
linear history, code-scanning requirements and allowed merge methods. Merge-method
availability also comes from repository settings. Carry the permitted method into
delivery. If reads fail, report unknown requirements rather than an empty list.

For required checks, identify an actual producer and whether it can report for
this PR's events and base. Producers can be workflows, GitHub Apps or external
services. Inspect the revisions GitHub uses for each event; a new workflow in the
PR may not bootstrap a default-branch `pull_request_target` or `workflow_run`
producer. For code scanning, check the required tool's base analysis and applicable
configuration. Absent evidence is a gate, not proof the requirement is satisfied.

When a producer cannot report, raise the concrete owner decision early. Recommend
an appropriate bootstrap or configuration repair; explicit owner-approved bypass
or exclusion is a separate option only where supported. Do not change rules,
create synthetic success statuses or bypass protections under this preflight.

## Immediately before every merge

Refresh effective rulesets, classic protection and repository merge settings,
even when the base and policy appear unchanged. Reconcile the exact head/base,
current-head checks, approvals, thread dispositions and applicable review
exceptions. Failed reads leave requirements unknown. Pass the explicit allowed
merge method and expected head SHA where supported; honor queues.

A dead required check is a concrete owner question. Identify its producer,
current evidence, affected head and proposed repair or exception. Existing
authority must name the check and scope before bypass. Never infer permission
from runner delay or manufacture a success status. A general admin bypass may
waive more than one check: if the host cannot restrict it, establish that all
other gates pass and obtain explicit authority for the actual broader mechanism,
or hold. Do not alter rules or waive human gates under a named-check exception.
Record the named exception and owner authority in the merge/squash commit
message, and read back that message. If the API cannot preserve the required
message, report the limitation before merging.

Read back GitHub's merged state, landed commit, parents, message and resulting
base. Compare them with the requested method and source. Two parents identify a
merge commit; one parent is consistent with squash but also with rebase or
fast-forward. Confirm the method using the merge action and landed changes,
not parent count alone. Queue-generated results follow the queue's semantics.
Unexpected results remain an explicit delivery discrepancy; never rewrite
shared history to disguise them.

## Check validation skipped by a stacked base

For a non-default base, inspect relevant validation workflows against the scoped
diff. List workflows whose path selection applies but whose branch selection
excludes that base. Report these in the PR's verification section as outstanding
validation gates even when GitHub lists no required context for them. Filters or
workflow chains you cannot evaluate remain unknown, not inapplicable.

Clear such a gate with a successful equivalent run on the same source tree, or
an explicit operator waiver recorded in the PR. Compare relevant base/merge tree,
event, workflow version, configuration, permissions and secrets availability; tree
equality alone does not make different execution conditions equivalent. A
`workflow_dispatch` run or another PR can supply evidence only after that comparison.
This adds no authority to trigger privileged workflows or alter their filters.

## Make carried dependencies visible

When the PR carries unmerged commits from another open PR, prefer a supported CI
route that preserves the intended stack base. If it must target another base,
show the dependency in the title, for example `[after #123]`, keep draft status,
and explain in the body and handoff that merging first also lands the dependency's
commits, under this PR's title when squash-merging.

Use an existing do-not-merge label or blocking mechanism only when verified and
authorised. Do not create labels, checks or rules. State when no such mechanism
or authority exists. After the prerequisite merges, reconcile the actual remaining
diff and review before removing the dependency hold and stale title/metadata.

If the dependent PR merges first, record the landed commits and merge commit,
the prerequisite PR's resulting state and leftover commits, and the review
coverage that still applies. Notify its owner through an already-authorised
coordination route, or report the notification needed. Do not close or rewrite
the prerequisite PR without its owner's authority.

## Scan credential-shaped examples before pushing

When adding credential-shaped fixtures or documentation examples, run the
repository-configured scanner at its pinned version and configuration across
the full outgoing PR commit range before pushing, including later pushes that
add such strings. A clean final tree does not clear a finding in an earlier
commit. Prefer obviously synthetic values compatible with the test's purpose;
do not remove the behavior a security test is meant to exercise merely to pass
the scanner. Allowlisting needs a recorded, scoped justification.

Repair unpushed commits within existing authority. Pushed-history rewrites still
need the applicable authority. If the repository has no configured scanner or
the pin cannot be used within scope, report scanning as unverified. Do not
silently substitute an unpinned tool. Diffs without credential-shaped additions
add no scan requirement under this rule.
