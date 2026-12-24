# Counter limits and adjacent spans of excess energy

24 December 2026. This test-only follow-up covers six low severity findings
from the Opus reviews of the [interval tests](https://github.com/mpmdw/JouleWise/pull/1096)
and the [counter budget](https://github.com/mpmdw/JouleWise/pull/1097).
Astra (CL-1224-1) verified all six by introducing individual errors in
memory. The existing implementations give the expected answers.

## Counter budget

Two findings belong to seat BGT-1224-9.

* A counter in joules reads 0, 2, then 4 to 6, then 9 to 12. Each gap
  permits up to 1 J of declared work. The first gap requires at least
  1 J extra. The next two together require at least another 5 J.
  The path 0, 2, 4, 9 with 1 J declared per gap attains 6 J extra.
  At the opposite extreme the calculation returns 0, 2, 4, 12 with
  zero declared, attaining 12 J extra. The exact reading of 2 J ends
  the first span. Combining the last payment with that closed span
  instead of the most recent one gives the wrong breakdown.
* For a rise from 1 to 2 J, declaring 2 J exceeds the increment.
  Comparing to the ending reading alone misses the error.

## Counter intervals

Four findings belong to seat CT-1224-5.

* The counter drops from 3 to 2 µJ with a range of 5 µJ. One wrap
  gives a 4 µJ increment at 2 W, requiring 2,000 ns. The diagnostic
  that mixes units solves `5 - 1000/t = 2` with t in ns, giving
  1,000/3 ns. Both fit the allowed 1 through 3,000 ns. The new test
  catches changing `< 0` to `< -1` separately in the ambiguity check,
  the range selection and the mixed-unit calculation.
* A range of 1 µJ allows 0 at both ends. Requiring a range larger
  than one refuses this valid reading.
* On a nondegenerate interval with limits 1 and 2, dropping the check
  for a boolean upper closure flag would allow `None`.
* Dropping the exact string type check for the clock would allow a
  subclass that compares equal to `"integer"`.

## Checks

The six cases above cover eight single edits. Each triggers a failure
or an unexpected error in a new test or subtest. Seven survived the
prior 34 budget and 32 interval tests. The change to range selection
already failed a test for a missing rollover. Its new failure covers
a supplied rollover.

In the independent review Neon (CL-1224-2) identified a ninth change
that the first revision missed. Allowing any integer as an upper
closure flag still rejected `None`. Astra (CL-1224-3) reproduced this gap and
exercised both flags with `0`, `1` and `None` on a wide interval.
This revision also clarifies the maximum path, the closed span and
who verified the original suggestions.
The revised tests catch all nine changes on both interpreters.

Run each edit separately with the original tests and again with the
revised tests. With the original implementation Python 3.13 and 3.14
each passed 35 budget and 34 interval tests, 214 tests including the
related modules and five additional partition checks. Python 3.14
also flagged the existing return inside a finally block in the cadence
rehearsal during the partition checks.

~~~sh
python3 -B -m unittest tests.test_counter_budget tests.test_counter_intervals \
  tests.test_energy_consistency tests.test_power_reference tests.test_power_variance \
  tests.test_power_stages tests.test_power_bounds tests.test_power_ranges \
  tests.test_outer_bounds
python3 -B -m unittest tests.test_shard_tests.ShardPartitionInvariantTests
~~~

The pull request records the independent reviews and full sharded run.
This follow-up changes no measurement or production code.
