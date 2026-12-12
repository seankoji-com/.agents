# Check the workflow before launch or resume

Confirm T3 Workflows is enabled, `~/.t3/workflows/backlog-burn.ts` exists
and the operator's hook file `~/.config/t3-workflows/backlog-burn.curl`
exists. Check presence only. If only the hook is missing and setup is
authorised on a workflow host, run
`python3 ~/.dotfiles/scripts/t3-workflows.py hooks --source ~/.agents/workflows`
once outside the sandbox through the host's approval path. Recheck without
printing any URL. Preserve a skills-only host and explicit no-install limits.

If unavailable, report `backlog-burn needs T3 Workflows` and the missing
capability. Preserve any active ledger, ownership, pending approvals and watches.
Never start duplicate work on a failed resume. Give the supported recovery
action. No automatic permission changes.

- For a workflow-only request, explicit stop, unclear scope, organisation-wide
  launch or missing read authority, stop there.
- For a repository backlog outcome, use authorised read-only issue and PR
  lists if available. Honour the requested scope and repository rules. Group
  actionable, owned and blocked items. State listing caps, missing pages,
  known active jobs and what remains unverified. Return that inventory as
  partial progress. Never claim a completed burn or zero from this fallback.
- No fallback dispatch, changes, closures, messages, merges or installations.
  If the operator separately requests ordinary delegated work without this
  skill, use that request's scope and normal protections. Do not transfer
  workflow-specific authority or simulate its ledger manually.
