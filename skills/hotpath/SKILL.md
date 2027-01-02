---
name: hotpath
description: "Find and remove wasted work. Use when diagnosing slow code, improving latency or throughput, or changing a known hot path or scaling bottleneck."
---

# Find out who needs the work

Keep routine fixes simple. A loop alone doesn't justify a performance study.
For advice or diagnosis, stay read-only and describe the experiment that would
test each proposed change.

## Establish the baseline

1. Identify who waits, what they need and when. Choose a metric that captures
   their experience, such as p95 request latency, missed frames or rows per second.
   Record any explicit target and the behavior that must stay intact.
2. Reproduce the workload at representative sizes and concurrency. Record the
   hardware, build, inputs and cache state. Repeat runs to estimate variation.
   Measure end-to-end performance and total work, including background work.
3. Trace the path with a profile, query log or counters. For each step record
   its frequency, cost, consumers and earliest deadline. Include writes, checks,
   ordering guarantees and other required effects even if nobody reads a return value.

## Reduce work in order

1. Remove work with no consumer or required effect. Check for duplicate reads,
   conversions and discarded results.
2. Move invariant work out of loops. Reuse results only while their inputs,
   permissions and freshness requirements hold.
3. Defer work until a consumer needs it. Preserve failure handling, cancellation
   and deadlines. Check queue growth and the cost of the first later use.
4. Profile again. Optimize what still dominates. Check the algorithm and data
   movement before tuning individual instructions. Preserve protective limits.
   Justify any cache with measured reuse, memory cost and an invalidation rule.

For example, if only Download needs a CSV, build it on demand. Starting an
export worker on every dashboard visit still wastes CPU. Check download latency
and whether the export must reflect the original view.

## Measure the remaining gap

Estimate a bound for the limiting resource. Divide unavoidable bytes by
sustained bandwidth, or required cycles by cycles per second across usable
cores. For remote calls, count sequential round trips. State assumptions and
revisit them when the bottleneck moves. A 60 Hz display gives the whole frame
about 16.7 ms. Only part of that budget belongs to your code.

Test one hypothesis at a time. Compare equivalent outputs and side effects
under the same load. Alternate baseline and candidate runs. Keep only repeatable
gains above noise that respect correctness and resource budgets. Check typical
and worst relevant inputs for regressions.

- For a requested budget, stop once repeated measurements meet it.
- For maximum performance or an untargeted hot path, keep testing plausible
  improvements until close to the realistic bound, further gains disappear
  into noise or a constraint prevents another experiment. A single failed
  idea doesn't establish a limit.

Report before and after measurements, variation, total cost, remaining gap
and why you stopped. If you lack representative data or hardware, state what
remains unverified and give a reproducible measurement plan. Never invent a gain.
