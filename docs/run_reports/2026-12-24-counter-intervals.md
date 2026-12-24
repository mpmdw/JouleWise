# Can four power channels agree on elapsed time?

Several channels may agree with their own counter changes over different
durations. For simultaneous samples, they must admit one duration together.
The [offline comparison](../../joulewise/counter_intervals.py) tests this
condition across exact power and time intervals. The [guide](../guides/counter_intervals.md)
shows a pair of channels that resolve an ambiguous reading, and a case
where a rising counter hides a wrap.

This check takes values supplied by the caller. It does not read a sensor,
choose a counter range, infer a shared clock or change a measurement.
Neither collection nor any eligibility or release decision uses its result.

## Why compare two equations?

When a counter falls, adding the counter range to the change in energy
before dividing by time can describe a wrap. Adding the same number to
watts after division mixes units. The second calculation is useful for
recognizing a pattern in a recorded series. It must never repair data.

Each formula gives two linear inequalities after multiplying by a positive
duration. Intersect all admissible times for the same formula. Respect
excluded endpoints and keep only whole ticks when the caller chooses an
integer clock. The output retains the two different feasible sets, their
overlap if any, and each channel's evidence. Any missing input required
for a comparison leaves the full result unavailable. For a falling
counter, a missing range is such an input.

Before interpreting a wrap, verify the range, check all readings against
it, rule out resets and establish that less than one range of energy
could have accumulated. Even one wrap may leave a rising counter.
Neither the numerical fit nor an empty list of range warnings proves
these assumptions.

## Public data check

We used three existing four-channel CPU records from Vercellino et al.,
[Dataset of Generative AI Workload Power Profiles](https://data.nlr.gov/submissions/312)
and its [associated publication](https://doi.org/10.1016/j.adapen.2026.100320).
Credit DOE/NLR/ALLIANCE. See the [data terms](https://data.nlr.gov/node/312/license).
This report gives derived checks only. These records informed the design.
Rechecking them tests the implementation and does not provide independent
evidence of a measurement's physical accuracy.

Under `00_raw_datasets` we used the following members, identified by their
uncompressed SHA-256 digests.

| Workload | Member | Digest |
| --- | --- | --- |
| Offline | `inference_offline_llama3_70b/rapl_wattameter_x3115c0s33b0n0.log` | `584bfcfecc87f37f6b959c5b3108b3a1b2c31773195bb3a28c6b78c9b479b8a4` |
| Online finite | `inference_online_finite_llama3_70b/rapl_wattameter_11763012-x3101c0s37b0n0.log` | `1832617af99e81c7a8c5217ea02f1678692889fe1e1e890789971481a6f7b918` |
| Online rate | `inference_online_rate_llama3_70b/rapl_wattameter_12146821-x3104c0s13b0n0.log` | `4697dd25f8ecf6501e1504e354891fce100d97faabe92a1c64376375442846b2` |

Pair each numeric row with the next row in its own file. Use its four
readings in µJ, the four powers on the earlier row, and a trial range
of 65,532,610,987 µJ for a fall. Keep every fall, each incomplete row
with a successor and every 1,000th complete non-falling comparison by
one-based pair index in each file. Parse watts as binary64, then take
the exact fractions with a closed band of ±0.001 W, clipped at zero.
Compare on integer ns with bounds around the printed µs differences.

| Duration allowed | Ordinary, of 1,760 | Offline falls, of 192 | Finite falls, of 267 | Rate falls, of 227 |
| --- | ---: | ---: | ---: | ---: |
| Printed duration only | 1,677 | 1 | 248 | 219 |
| Within 1 µs | 1,760 | 190 | 267 | 227 |
| Within 5 µs | 1,760 | 192 | 267 | 227 |
| From 1 ns through 10 s | 1,760 | 192 | 267 | 227 |

Counts indicate that at least one equation can fit. With the widest
interval, all offline falls admitted only the watt offset. All online
falls admitted only the energy addition. All 516 incomplete intervals
remained incomplete. Three end rows had no successor. These timing
bands test sensitivity. They are not estimates of clock accuracy.

Adding 1 W to one falling channel at a time left **186 of 192** offline
comparisons compatible in that wide window. None of the 494 online
comparisons remained compatible. The large offset can absorb a change
that would be obvious in a different series. A passing test cannot
establish that a record is intact or that the fields are independent.

The integrated Python 3.13 replay reproduced the earlier public tables.
We checked feasible integer endpoints by direct substitution and
rejected the adjacent ticks outside each window. A separate sensitivity
used powers within half, one, two and four binary64 spacings of the
supplied value. A half spacing rejected 1,757 ordinary and 684 falling
rows. Four admitted all complete rows. A multistep export calculation
can differ from rounding the exact result once. Do not infer a general
tolerance from these data.

## Code checks

The new tests first failed on the base with the module absent.
Six checks then failed on the first implementation, including failures
to expose the input evidence. The revised code passes all 30 tests.
Separate direct and geometric checks on both Python versions covered
3,960 fractional-clock cases, 2,160 integer grids, 48 touching-endpoint
cases and 1,500 multichannel trials. They found no disagreement.

The independent review raised two interpretation risks, one API
concern, one documentation concern and one display limitation. The
revised comparison exposes out-of-range inputs and retains the time
bounds both before and after restriction to the selected clock.
The guide demonstrates the wrap assumption and clarifies the witness.
Invalid window values are rejected at construction. Python's display
limit for extremely large integers remains in force. The tests exercise
numerical correctness on such inputs without converting them to text.

Both Python 3.13 and 3.14 passed 175 focused tests and five shard
partition checks. Python 3.14 also reported a pre-existing warning about
a return inside a finally block in the cadence rehearsal. Five focused
Python 3.13 processes on the Air took 0.206, 0.215, 0.227, 0.233 and
0.254 seconds under development load. Their median sets the new
[scheduling weight](../../scripts/test_timings.json).

~~~sh
python3 -B -m unittest tests.test_counter_intervals tests.test_energy_consistency \
  tests.test_power_reference tests.test_power_variance tests.test_power_stages \
  tests.test_power_bounds tests.test_power_ranges tests.test_outer_bounds \
  tests.test_shard_tests.ShardPartitionInvariantTests
~~~

The examples and regression tests require only the standard library.
The larger replay and numerical audits used local analysis programs.
No physical measurement was made.
