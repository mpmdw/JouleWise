# Test hardening, 2026-12-04

This [AGENT] run covers the X5 test gaps from PR #1012, the ctl reader test
and documentation nits from PR #1010, and the P2-VPF preparation-allowance
test that intermittently timed out on hosted CI.

The X5 fixture round-trips frozen fit predictions, rebuilds pass cells at
the wider divisor, and checks the CLI's JSON and Markdown against the frozen
evaluator. The new case failed against all five surviving review mutants
(M3, M4, M9, M10 and M11) and passed with the shipped tool. The pack-wide
divisor applies to every pass cell, including fit passes, and to the measured
half-width inside each tier-deviation interval.

The ctl regression removes the optional planner budget from one synthetic
recorded row, re-anchors its span, and exercises both reader routes. The
fixture-generator docstring changes four chained test manifest digests.
The synthetic archive and its digest are preserved. The
P2-VPF regression advances a test clock beyond the session check's budget
and verifies that the preparation budget is still available when the capture
begins.

Local verification was limited to targeted synthetic tests as directed.
The PR ledger records the hosted suite on the merged tree and the checks on
the final PR head.
