# When can a timing error change the budget decision?

On the three invented records in the [worked example](../guides/phase_resolution.md),
neither the timing band alone nor 50% power variation at the recorded split
can push the earlier operation over 9 J. Together they allow **4.425 to
9.100 J**. The upper endpoint is attainable. A power of 21.25 W over the
last 20 ms and about 46.36 W over the preceding 110 ms gives the recorded
42.5 W mean and puts 5.1 J before the latest split in that record.

The 50% limit is an assumption. This exercise provides no evidence of
actual peak power, sensor accuracy or the chance of crossing a threshold.

## Scope and provenance

This is a Tier 1 offline diagnostic. It has no call path from a collector,
registered reducer, admission check or paper renderer. No study requires
these calculations. The [implementation](../../joulewise/phase_resolution.py)
accepts complete interval averages and one shared split. It keeps the
total fixed and reports how much energy can move across that split.

On the Air, the six-file December 21 patch was reconstructed from the edit
history and checked against its recorded SHA-256
`64eb88becb266b5602acf31b3c28c13e1313bf0e355f90be5b96c6dafe59b7c5`
before extending it on `7998a3901`. The new method applies the power limit
at the two ends of the timing band. At an exact join, neither adjoining
record is cut. The implementation sums transferred energy directly to
retain small changes after large, unaffected records.

No study data, private material, pilot changes or desktop configuration
are part of the patch. [Item 815](../../RUN_STATE.md#L1055) continues to
hold both pilots and calibration. All checks here used synthetic inputs
or repository fixtures. No hardware validation was attempted.

## Independent review and disposition

The three initial readers ran the original 21 tests and their own synthetic
checks. These counts describe separate reviews with different probes.

| Reader | Evidence | Disposition |
|---|---|---|
| Astra 6.3 | 3,000 timing bands and 21,000 power limits checked with rationals | One documentation omission, shared with Opus |
| Opus 5.6 | 20,000 traces checked with rationals, including joins | Same omission |
| Gemini 4 Neon | 286 triples of split times at six limits, plus 500 constructive trials | No issue reported |

**Verified LOW, fixed.** The first guide omitted refusals for subnormal
energy products. A two-second record at the smallest positive normal
float, split in half with a 50% limit, reproduced the refusal. Both
methods now have a regression test and the guide states the limit.

On `8473c9be4`, fresh Astra and Neon reviews ran the expanded 25 tests.
Astra matched 8,976 cases with exact power profiles. Neon checked 2,548
cases with rational arithmetic. Both covered asymmetric intervals,
joins, invalid limits and the 9.1 J example. Neither found a new issue.

## Verification

- The 96 bundle and fixed-window tests passed before the change.
- Both endpoints in the worked example were obtained with the existing
  integrator on more finely divided synthetic records. The two histories
  gave 4.425 J and 9.1 J before the split, each with a 13.775 J total.
- All 25 [diagnostic tests](../../tests/test_phase_resolution.py) passed
  under Python 3.13 and 3.14. The new cases first failed on the recovered
  version because it had no combined bounded calculation.
- The committed two-record oracle enumerates power histories at four
  limits and all 56 ordered triples of integer times. A separate local
  calculation intersected the feasible energy before each endpoint with
  the constraints on the remainder using exact fractions. All 24,500
  comparisons agreed to relative tolerance `1e-14` with no absolute slack.
- Seven in-memory changes produced failures. These included using the
  wrong record, using the longer piece, ignoring the donor cap, dropping
  variation and subtracting large totals. The last broke only the small
  transfer test.
- The focused suite passed 160 tests across phase resolution, bundle
  reading, fixed-window enclosure, documentation and test scheduling.
  The bridge and documentation suite passed 93 tests. The template,
  bridge documentation and freshness suite passed 78. The suites overlap.
  State, pointer, typed items and all 16 pin families passed. The pin
  checker also reports the existing differences from the sealed Block 5
  inventory. Those sealed files were left alone.
- The first quick run in the partial clone had five modules fail on
  historical Git reads. Nine of 682 objects were missing locally at
  the seal check. After fetching them, the isolated quick runner passed
  all 111 tests in `test_repin`, `test_harvest_b5_sources` and
  `test_b5_seal_landing`. For `test_run_state_items` and
  `test_b6_r12_session_fixture`, the pinned public state file and 812
  fixture source files were checked locally before repeating the suite
  with on-demand fetching disabled. Git integrity checks passed.
  No pin, fixture or assertion was changed for these errors.

The [approval rule](../process/PIPELINE.md#6-model-routing-and-approval-for-main)
requires Opus 5.6 to decide on the exact candidate. The PR records that
decision, the reviewed commit and the full suite on the merge tree. Hosted
CI runs the full shards and exclusive jobs. A local check cannot certify
those jobs.

## Final review

Opus 5.6 approved `fad6c9d08` against `7998a3901` subject to the local quick
suite, full hosted CI and merge-tree checks on the unchanged candidate.
All 25 diagnostic tests passed. Its independent calculation agreed in
24,000 cases, including 2,839 traces with a band endpoint at a join.
The D-072 amendment records the approval role. The tier summary now
points to section 6, and the ledger records the decision.

[PR #1083](https://github.com/mpmdw/JouleWise/pull/1083) merged as
`4fa0afe0b`. All 301 quick modules and 18 required checks passed. The
[hosted suite](https://github.com/mpmdw/JouleWise/actions/runs/51304288159)
reported 28,144 tests, 234 skips, no errors and no failures. The reviewed,
hosted and landed trees all matched `048ecc011d063fbba0b4c9bdd4f239f747c47011`.
