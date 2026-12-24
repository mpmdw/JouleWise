# Counter scope and declaration tests

24 December 2026. Synthetic checks only. The tests exercise public constructors
and the single-counter power calculation. No production code, recorded data,
release condition or measurement changes.

## What went uncovered

The final Opus 5.6 review of [#1099](https://github.com/mpmdw/JouleWise/pull/1099)
found that a one-sided scope comparison passed the tests. All the mismatched
labels in the power tests sorted later than the reference label. The new case
uses the same inlet name with an earlier-sorting clock label. The budget
tests use each kind of mismatch on the left reading, right reading and
declaration. Both calculations require identical scope labels.

A second gap concerns allocations supplied by a caller. A declaration can
exceed the energy available between two readings even when the total work
fits. Each of these examples must identify the offending gap, starting at zero.

| Counter readings in J | Work per gap in J | Invalid gap |
| --- | --- | ---: |
| 0, 1, 3 | 2, 0 | 0 |
| 0, 1, 2 | 0, 2 | 1 |
| 0, 1, 2, 3 | 0, 2, 0 | 1 |

## Local checks

Astra applied each of twelve changes separately in memory against the
original and proposed tests. The new tests catch all twelve. Nine had
passed the original tests.

- In the floor scope check, replace inequality with greater-than or
  less-than. The original tests missed greater-than.
- In the budget scope equality chain, replace one equality at a time with
  either non-strict ordering. The original tests missed less-than or equal
  between the readings and greater-than or equal between the second reading
  and the budget.
- In allocation validation, check only the first gap, only the last, only
  the two ends, or only the total. Separately, report every bad gap as gap
  zero, or multiply each index by ten. The original tests missed all six.
  A word boundary after the index distinguishes gap 1 from gap 10.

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
