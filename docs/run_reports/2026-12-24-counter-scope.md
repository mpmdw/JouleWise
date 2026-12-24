# Counter scope and declaration tests

24 December 2026. Synthetic checks only. The tests exercise public constructors,
the counter budget audit and the single-counter power calculation. This change
leaves production code, data, release conditions and measurements alone.

## What went uncovered

The final Opus 5.6 review (CF-1224-11) of [#1099](https://github.com/mpmdw/JouleWise/pull/1099)
found that a one-sided scope comparison passed the tests. All the mismatched
labels in the power tests sorted later than the reference label. The new case
uses the same inlet name with an earlier-sorting clock label. The budget
tests use each kind of mismatch on the left reading, right reading and
declaration. Both calculations require identical scope labels.

Opus 5.6 (CL-1224-5) found a second gap in [#1098](https://github.com/mpmdw/JouleWise/pull/1098).
It concerns allocations supplied by a caller. A declaration can
exceed the energy available between two readings even when the total work
fits. Each of these examples must identify the offending gap, starting at zero.

| Counter readings in J | Work per gap in J | Invalid gap |
| --- | --- | ---: |
| 0, 1, 3 | 2, 0 | 0 |
| 0, 1, 2 | 0, 2 | 1 |
| 0, 1, 2, 3 | 0, 2, 0 | 1 |
| 0, 2, 1, 3 | 1, 0, 1 | 1 |
| 1, 0, 3 | 0, 1 | 0 |
| 0, 3, 2 | 1, 0 | 1 |

CL-1224-5 also caught a wording error in the earlier
[report](2026-12-24-counter-limits.md#checks). The clock example added
an input to an existing test. The other failures involved new tests or
subtests. The earlier PR recorded this distinction.

Neon (CS-1224-2) verified the original twelve edits and identified two
omissions in this report and the ledger. We added the budget audit to the
description and traced the prior findings to the two Opus decisions.
Astra also followed up on two suggestions from that review. The fourth
example catches a decrease even with no work declared in that gap. The
power test now checks which reading had a different scope.

## Local checks

Astra (CS-1224-1) initially checked twelve single edits, nine of which
had passed the original tests. Neon (CS-1224-2) confirmed them and noted
the missing budget audit description and attribution. The earlier findings
were from CF-1224-11 (scope ordering) and CL-1224-5 (multi-gap allocations
and the clock example wording). See [the examples above](#what-went-uncovered).

Astra (CS-1224-4) expanded the comparison to sixteen edits, thirteen
missed before this change. Neon (CS-1224-5) reproduced all sixteen and
asked for clearer ledger evidence and the original counts here. Its
additional probes also prompted checks on the interior reading and
the index in both messages for a later gap.

Astra (CS-1224-6) applied each of nineteen changes separately
in memory against the original and proposed tests. The new tests catch
all nineteen. Sixteen had passed the original tests.

- In the floor scope check, replace inequality with greater-than or
  less-than. Try greater-than just on non-final readings as well.
  Separately, always name reading zero in the error. The original tests
  missed both greater-than changes and the wrong index.
- In the budget scope equality chain, replace one equality at a time with
  either non-strict ordering. The original tests missed less-than or equal
  between the readings and greater-than or equal between the second reading
  and the budget. Also multiply the gap index by ten in either of two
  messages, one about scope and one about mismatched times. The original
  tests missed both index errors.
- In allocation validation, check only the first gap, only the last, only
  the two ends, or only the total. Replace each rise with the rise from
  that gap's start to the final reading, the whole path's rise or the
  absolute value of the local change. Separately, report every bad gap
  as gap zero, or multiply each index by ten. The original tests missed
  all nine.
  A word boundary after the index distinguishes gap 1 from gap 10.

Neon (CS-1224-7) confirmed all nineteen at `a7a0b6e2d`. Opus
(CS-1224-3) confirmed the counts and found a further gap. A regression
confined to the second interval could miss a change in scope. The same
review identified two ways to compare only part of a label and a gap in
coverage for declines at either end. Existing production code rejected
the invalid examples.

Astra (CS-1224-8) extended the second interval to test its final reading,
its declaration and a matching change to both. The new labels differ by
clock, inlet or case. The last two rows in the table put the decline at
each end in turn. We repeated the nineteen edits and added ten more.

- For budget checks after the first gap, relax the first equality to
  less-than or equal, relax the second equality in each direction, or
  ignore the final reading.
- In each calculation, compare only the part after the comma, or compare
  case-insensitively.
- Take the absolute change only in the first or only in the last gap.

The tests now catch all 29. Of the ten additions, only permitting a
larger declaration label already failed both earlier suites. The other
nine passed both the original tests and those at `a7a0b6e2d`.
Overall 25 of the 29 passed the tests at the base of this change.

With the implementation unchanged, 36 budget tests and 44 floor tests
passed on Python 3.13 and 3.14. The broader selection below includes those
80 tests and passed all 259 on each interpreter. Five separate tests checked
that the suite still partitions correctly on each version.

~~~sh
python3 -B -m unittest tests.test_counter_budget tests.test_counter_floor \
  tests.test_counter_intervals tests.test_energy_consistency \
  tests.test_power_reference tests.test_power_variance tests.test_power_stages \
  tests.test_power_bounds tests.test_power_ranges tests.test_outer_bounds
python3 -B -m unittest tests.test_shard_tests.ShardPartitionInvariantTests
~~~
