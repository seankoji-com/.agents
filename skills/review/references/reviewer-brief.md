# Prepare a reviewer to inspect the right work

Use this before dispatching a reviewer. Include these constraints in its brief,
alongside scope, acceptance criteria, expected reviewer model/effort and verified
author identities. Include any explicit user reassignment of reviewer settings.
For a follow-up to a running reviewer who still has the brief, identify the
task or revision and send only what changed. Give every new reviewer and
every recheck a self-contained brief, including limits and authority.

## Freeze the source

Name the repository, absolute checkout path, reviewed SHA and comparison base.
For committed scope, read immutable objects with `git show <sha>:<path>` and
`git diff <base>..<sha>`; report the revision covered and any observed HEAD
movement. A decision review names its fixed brief instead.

Freeze edits and commits in a shared reviewed checkout until the report arrives,
or use supported worktree isolation. For explicitly authorised dirty scope, name
the paths and freeze that state or supply a fixed snapshot. Do not substitute
whatever happens to be in the working tree for the requested revision.

A host checkpoint attributed to a read-only child does not establish authorship.
Compare it with concurrent coordinator activity and the child's actual write
operations before alleging a violation.

## Define permitted checks and scratch writes

For supervised Gemini reviewers, supply the frozen diff, relevant source files
and check results up front. Give them a files-only brief when Git or shell
access needs approval. Have them identify missing evidence. If a required
check needs execution, keep that gate open until an eligible reviewer can run it.

Read-only forbids repairs and changes to reviewed source, branches, remotes,
GitHub state or live systems. It permits scoped tests, probes and evidence writes
only within the authority and locations specified in the brief. If tests need
to alter the source checkout, use an authorised disposable copy or report the
check unavailable. Full-access runtime mode does not broaden this task scope.

Give the exact verified interpreter/environment, test commands, collection roots
and relevant prerequisites when checks are expected. Require results for checks
run and reasons for checks omitted. Do not instruct the reviewer to discover an
environment the coordinator already knows.

Name the permitted evidence writes. The child resolves its recorded workspace
with `t3_worktree_status` when exposed and chooses a literal task-owned path.
Verify it with `git check-ignore` in the child's recorded worktree, or use the
child's registered scratch root or the session-specific fallback allowed by its
harness. `attached: false` alone grants no write location. The frozen source may
be in a sibling checkout. Put profiles, logs and test temp roots in owned scratch.

Specify what evidence must survive for the parent. Verify the parent can open the
handoff paths before removing disposable inputs. Report any refused deletion by
exact path once and leave it in place. If there is no authorized output location,
report that gap separately from a failed check.

## Worked cases

| Situation | Action and stop condition |
| --- | --- |
| Frozen source in a sibling checkout | Read the requested revision there. Write only to the child's owned location. Return baseline and after evidence paths for parent readback and verify the reviewed checkout has no task changes. |
| `attached: false` with no verified fallback | Use allowed read-only checks. Mark checks requiring output unavailable until the harness supplies an authorized location. |
| Cleanup denied after handoff | Return the exact refused path once and stop cleanup at that path. |
