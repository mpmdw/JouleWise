# How averaging changes a two-machine power comparison

## Decision and scope

The [worked example](../guides/power_variance.md) has two synthetic placements.
Both use 32 J in 400 ms. Placement B has the smaller variance in aligned
50 ms means. Grouping adjacent readings into 100 ms means reverses that
ordering. A third case changes only the relative timing of the two
machines. Its total stays constant even though both machines fluctuate.

The [diagnostic](../../joulewise/power_variance.py) measures variation over
time in W². A caller must supply simultaneous interval means on one time
grid. A new sampling rate, the age of a sensor reading and clock calibration
cannot be inferred here. The mathematical bounds assume exact averages
and, for the optional upper bound, a valid physical ceiling on combined
power. No such ceiling is established by the example.

Tier 1, offline. The module has no call path from a collector, registered
estimator, admission check or claim renderer. No hardware, study data,
state changes, changes to calibration or changes to campaign settings.
[Item 815](../../RUN_STATE.md#L1055) remains in force. This adds no
hardware verdict to the [Phase 3 checklist](../phase_3/phase_3_exit_checklist.md).
The first commit also closes the [review documentation follow-up from
PR #1083](2026-12-23-phase-resolution.md#final-review).

## Evidence

- Before the change, 122 existing tests of the split, bundle reader and
  idle estimator passed. The new test module first failed to import the
  missing implementation.
- The [14 tests](../../tests/test_power_variance.py) passed on Python 3.13
  and 3.14. They include all 625 four-tick histories taking integer
  values from 0 to 4 W. Replacing pairs with their exact means produced
  a lower bound and a 4 W ceiling produced an upper bound. Histories at
  the two extremes attained the upper bound. The tests separately check
  three-channel covariance on an irregular grid against expanded ticks.
- A desk cross-check used seed 12232026 for 4,000 cases with one to four
  channels, groups of one to four records, and record lengths of one to
  three ticks. It expanded records to unit ticks and summed all unordered
  squared pairwise differences divided by the squared tick count. The
  native results, covariance contribution and ceiling agreed after float
  conversion. Grouped results agreed to relative tolerance 1e-14 with no
  absolute slack. The guide example ran as printed.
- The 311 focused tests covered both diagnostics, bundle reading, idle
  dependence, the USB meter parser, scheduling, the ledger and documentation.
  The state and typed item checks passed, as did all 16 pin families. The
  existing Block 5 inventory differences remain disclosed. No sealed
  source was changed to silence a warning.

## Findings and disposition

An initial version rounded three equal-weight group contributions
separately. For two readings each at 0, 3 and 7 W, grouping pairs
reported 8.222222222222223 W² instead of 8.222222222222221 W². Grouping
flat pairs should preserve the result exactly. The failing regression
now passes. Flat groups reuse the native value and rounded grouped
variance is bounded by the native value.

The 302-module quick suite passed on `5eefee7a9`. Nine deliberate
in-memory changes to the calculation or its input checks each caused at
least one test failure. They altered the covariance sign, a second moment,
duration, the ceiling, grid matching, stream length, gaps, grouping and
the largest group mean. The fixture census returned an empty array.

The historical receipt check initially refused when the temporary
checkout could not import a historical schema. A local object check
found 115 unavailable source or pack objects out of 1,385 queried across
the nine pinned packs. I retrieved them from the repository. All 99
historical receipts then passed with lazy fetching disabled. Git
connectivity passed. No pin, assertion or fixture was changed for this
failure.

The PR records the independent Gemini 4 Neon review of `5eefee7a9`,
the explicit Claude Opus 5.6 decision for the final candidate, and hosted
verification on the merge tree. All three are required before merge.
Only the lead may execute the merge on the reviewed candidate.
