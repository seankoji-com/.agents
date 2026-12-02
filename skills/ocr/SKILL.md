---
name: ocr
description: "Run OpenCodeReview on a frozen diff and return one grouped report. Use when the user asks for OCR or OpenCodeReview."
---

# Run OpenCodeReview

Run OpenCodeReview (OCR) on a frozen diff when the user requests it. Choose the
backend and return grouped findings separately from formal reviewer coverage.
For routing and failure examples, read [standalone OCR walkthroughs](references/validation-scenarios.md).

The caller supplies the repository, the frozen revision, the code-author
lineage of every model that materially wrote the scope, and whether the
repository is public or private. Missing lineage: ask once, then stop.
Missing visibility: ask once; if it stays unknown, treat it as private.
Public visibility is not permission to send the diff. If sharing authority
is missing, ask once for the smallest packet and the intended roster. A
refusal blocks every route.

Every route reviews the same frozen revision. Committed scope names the base
and head SHAs. An authorised dirty scope names the paths and a fixed snapshot
or a frozen checkout. A child that lacks those changes is a failed leg.

## Choose the route

A public repository tries the free route first, including a dirty workspace.
Use the free route's discovery result to decide whether the paid fallback may run.

A private repository, or unknown visibility, tries the local route first and
falls back to the paid route. Neither sends the diff to a free public model.
The run fails only when the local route is unavailable and the paid route is
also unavailable or fails after its one rerun.

## Free route

The free route is not the `ocr` CLI. Dispatch one async delegate on a
low-powered model. That delegate owns the draw, the three reviewers, and the
single report. It is not a reviewer, so its family does not matter. The caller
receives nothing until that report.

Run `opencode models` in the same installation, account and configuration as
the review legs. Capture the complete listing and exit status. A failed or
truncated listing leaves coverage incomplete. T3 catalog `search` can confirm
an exact listed ID. Listing membership governs CLI runnability.

Match literal `opencode/*-free` IDs against the `opencode` provider record in
`https://models.dev/api.json`. Require `tool_call: true`, a known family distinct
from every material code author, and sharing authority for the recipient. Reuse
metadata for 24 hours. A known null or missing family makes the model ineligible.
A failed metadata fetch leaves eligibility unresolved.

Draw up to three eligible models at random and record the draw against the
frozen revision. Reuse it for that revision. A new revision draws again.
With fewer than three eligible models, run all of them. Disclose any partial
inventory or unresolved eligibility alongside the draw and its results.

The delegate runs the reviewers itself. It starts no child delegate and no
child agent. Each leg is one `opencode run` in the frozen checkout.
Write each log under a directory that `git check-ignore` confirms is ignored.
A directory that check does not accept is not an output path.

```sh
opencode run --model opencode/<model>#<variant> --auto --format json \
  "<review brief>" > /path/ignored/<model>.log 2>&1
```

Use `#high` when that model exposes a high variant. Otherwise omit `#variant`.
Confirm the flag in `opencode run --help` before the first live run. The
brief contains the [assigned-reviewer card](../review/references/assigned-reviewer.md)
text, the scope, the revision, and the acceptance criteria, and it tells the
model to run a check only when a finding depends on that check. Do not pipe
the command through `tail`, `head`, or `grep`. A killed process drops a
buffered pipe, and the log is the only copy of the report.

Run each leg as a background shell and wait for it with `t3_background_wait`
on its shell ID. Do not hold one foreground shell open for the whole budget.
Budget 60 minutes per leg for a high-effort review of a handful of files, so
three sequential legs need 180 minutes. Run the three commands in parallel
when the host allows three concurrent processes. Record each shell ID and PID.
On cancel, stop those PIDs only. If the host exposes no `t3_background_wait`,
set the shell wait to the whole leg budget instead.

A usable log names the assigned revision and required scope, and either lists
findings or says there are none. A wrong revision, a missing scope, a non-zero
exit, a cancellation, or an empty log is a failed leg. Read each log after
its process exits.

Group findings that cite the same file and the same claim. Keep every
distinct claim, including a claim from only one model, and name the models
that reported it. Record a leg that found nothing and a leg that failed. Do
not change a severity and do not drop a claim. One usable report makes the
free route succeed. With complete inventory and resolved eligibility, zero
eligible models or failed results from every selected leg permits the caller
to use the authorized paid fallback. With incomplete inventory or unresolved
eligibility and no usable leg, return `blocked: inventory incomplete` and the
missing evidence. Neither paid nor LAN inference runs in that case.

## Local route

The local route keeps the diff on the owner's LAN. It is the paid route below
with one change: the backend is the configured `litellm` provider's
`local-flash-next` model. That model is Qwen3.8-Flash-Next, served by Strata
on the owner's GPU host, and it has no cloud fallback.

- The route is eligible only when no Qwen model wrote material code in the
  scope. Otherwise skip it and use the paid route.
- Send `--provider litellm --model local-flash-next`. Record the backend as
  Qwen.
- The host serves one request at a time. Give the watcher a `--timeout` of
  exactly double the paid route's. The watcher's one rerun doubles that once
  more; nothing raises it further.
- The model is only on the owner's LAN. Where it is not configured or not
  reachable, such as from a clone of this library, skip to the paid route.
- An unreachable model, a 5xx, a context-window refusal, a budget expiry after
  the watcher's one rerun, or an empty report makes the local route
  unavailable. Then run the paid route and say the local route failed and why.

## Paid route

Dispatch one async delegate on a low-powered model. It is a watcher, not a
reviewer, so its family does not matter. Give it the
[OCR watcher card](references/ocr-watcher.md) at its absolute path when
dispatching it. The brief
names the repository, the frozen revision, the scope, the provider, the model,
the `--timeout` minutes, an output directory that `git check-ignore` confirms
is ignored, and whether this invocation is the one allowed rerun. A missing
field is a gap, and the watcher runs nothing. It runs the
`ocr` CLI as a background shell, waits with `t3_background_wait` on its shell
ID, and returns one report. The orchestrator gets nothing until that report,
including the one budget rerun.
Dispatch it with `delegate_task` in `async` mode. A `wait` call returns
within 45 seconds and does not stop the child.

The backend is DeepSeek Flash V4.1 on an authorised configured provider.
When DeepSeek Flash V4.1 wrote material code in the scope, use Qwen 3.8 Flash
(`qwen3.8-flash`) and the control that sends high reasoning effort. `--effort
high` is OCR's review depth, not that reasoning effort. Record the two
separately, and do not claim a reasoning effort the run did not verify. If
Qwen also wrote that code,
or Qwen is unavailable or unauthorised, the paid route is unavailable. Do not
use DeepSeek to review its own code. Select the backend per run with
`--provider` and `--model`. Change no global `ocr` configuration, add no
provider, and add no wrapper or SDK. Unlisted backends need the user's
authority. Record the backend. The `ocr` tool name is not a model lineage.

On budget expiry the watcher reruns once, on the same frozen revision and the
same model, with double the expired `--timeout`. A second expiry or failure
makes the route unavailable. There is no further retry and no swap to an
ineligible backend.

## Report

Return one report to the caller. Include the route, each model's identity,
the revision, which legs failed, and whether the paid fallback ran. Inline
the findings. A path inside a delegate workspace is not enough. A paid-route
report also includes `status`, terminal state, coverage, the retry report,
the session ID, and the budget-expiry classification from the watcher card.
OCR's own post-filter stands. Relaying unchanged means unchanged from that
output.
