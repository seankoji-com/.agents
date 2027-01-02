# Trigger evals for hotpath

## Should fire

1. Bring dashboard p95 below 300 ms without slowing downloads.
2. Find why imports time out only at a million rows.
3. Push this scanner as close to sustained memory bandwidth as possible.
4. Change the particle update in our busiest frame loop.
5. Profile why the build is slow.

## Should not fire

1. Fix the typo in this rarely used error message. (expect: none)
2. Explain what an HTTP timeout means. (expect: none)
3. Rename the loop variable in a tutorial. (expect: none)
4. Write regression tests for invalid dates. (expect: test-writer)
5. Review this PR for correctness. (expect: review)
