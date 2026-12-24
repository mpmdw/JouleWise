# Elapsed time limits and mixed counter directions

The [counter comparison](../guides/counter_intervals.md) passed its existing
tests with three individual mistakes deliberately introduced in memory.
The optional test suggestions from the [original review](https://github.com/mpmdw/JouleWise/pull/1095)
led to these **verified, low severity coverage gaps**. The unmodified
implementation gives the expected answers in every case.

* A rise of 3 µJ at 1 to 2 W permits 1,500 through 3,000 ns. When the
  caller excludes either limit, an equal closed limit derived from power
  must leave that time excluded. Changing the strict lower comparison
  in the intersection to inclusive breaks one subtest. Making the
  corresponding change at the upper limit breaks the other.
* A fall from 9 to 3 µJ with a 10 µJ range implies a 4 µJ increment under
  the one-wrap hypothesis. At 2 W it takes 2,000 ns. The mixed-unit
  diagnostic gives 750 ns by solving `10 - 6000/t = 2` with t in ns.
  A simultaneous 3 µJ rise at 1 to 5 W allows both durations. Requiring
  every counter to fall before checking for ambiguity breaks the test
  in both channel orders.

Each change individually survived the prior 30 tests. The two additional
tests caught all three changes under Python 3.13 and 3.14. To repeat the
comparison, run the following with each interpreter and each individual
change above, first at the parent and then with the added tests.

```sh
python3.13 -BS -m unittest tests.test_counter_intervals
```

With the original implementation, both interpreters passed all 32 tests,
177 including the related energy and power checks, and five separate
shard partition checks. Python 3.14 also printed an existing warning about
a return in a finally block in the cadence rehearsal. The PR records the
full suite and the independent review decisions. No production code or
measurement changed.
