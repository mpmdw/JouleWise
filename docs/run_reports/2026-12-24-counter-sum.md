# Bounding total power variation from separate meters

24 December 2026. The [new offline calculation](../../joulewise/counter_sum.py)
finds the least population variance and peak of summed mean power over
equal windows. It returns one history per meter that attains both
minima. It changes no acquisition, study decision, reducer or paper
claim. No new power measurements were made.

The [example](../guides/counter_sum.md) shows why each counter matters.
Pooling the reading intervals gives a 3 W peak even though one inlet
alone requires at least 4 W in one second. It also understates the
minimum variance by a factor of 17/3. The separate calculation
finds an attainable total of 2, 1.5, 4 and 1.5 W. A different
example has two varying inputs whose total stays constant.

## Method and scope

Opus 5.6 checked the two-profile argument and derived a deadline
allocation method. Astra implemented [the search](../../joulewise/_counter_levels.py)
with a heap and an explicit stack. It keeps intervening gaps in the same
problem so a shared allowance only gets spent once. The public function
checks that the candidate fits each meter, prices every allowed change
at constant readings to certify the variance minimum and verifies a
tight peak interval. The [guide](../guides/counter_sum.md#check-a-result-without-trusting-the-search)
gives the proof. An inconsistent series fails before the search.

Neon's prototype review identified limits of the earlier private code.
This implementation uses explicit exceptions, checks the candidate's
exact types and signs, carries the peak interval out of the search,
and works directly with fractions without scaling all meters to one
common denominator. It retains all observations before, on, between
and after grid edges. Tests cover irregular times, many denominators
and a constant total forced by a late peak on one of seven meters.
Highly unbalanced partitions and large fractions can still be costly.

The meters must cover separate contributions on one real time base.
Two overlapping views of one machine do not meet this contract.
Clock labels and scope strings cannot establish physical alignment
or disjointness. The answer depends on the supplied error limits
and on allowing all nondecreasing histories they permit.

## Existing observations

This is a retrospective sensitivity analysis of
[HeteroServe](https://github.com/CEaussadawut/HeteroServe/tree/27ce999fbb6bba7a5b4aa8e6790ccdece4280583),
© 2026 Aussadawut Phathong, KMITL CE69-43, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [data terms](https://github.com/CEaussadawut/HeteroServe/blob/27ce999fbb6bba7a5b4aa8e6790ccdece4280583/LICENSE-DATA).
We selected spans and derived limits and histories. No endorsement
is implied. These public observations informed the design.

We revisited the [single-counter replay](2026-12-24-counter-floor.md#implementation-checks)
with the same 130 spans, outlet sets, clock shifts and assumed delays.
For each outlet, take the last display received by time t and the
first changed display for which the preceding poll was sent at or
after t plus the assumed delay. Use those readings as lower and upper
limits, adding one tick to the upper. A tick is 3.6 J. This assumes
ordered accumulation, stable quantization and a bound on display age.
None of these assumptions was independently calibrated.

Keep the limits separately at every second, including inside the
four-second windows. Pass one `CounterSeries` per selected outlet
and use the chosen start as the time origin. For every result, check
the reconstructed one-second histories against the original limits,
their order and their coincidence with every grid edge. Compare all
total window means with an earlier independent allocation and both
minima with the previous pooled calculation.

| Window | Settings | Equal total means possible | Variation required |
| --- | ---: | ---: | ---: |
| 1 s | 3,120 | 2,472 | 648 |
| 4 s | 3,120 | 2,516 | 604 |

Both Python versions reproduced every pair of minima and every
reference vector of window means. Nine spans required variation
under all 48 settings, 43 under some settings and 78 under none.
The settings reuse observations. They are not independent trials.
Agreement with the pooled calculation was known to be possible
before this replay. Its role here is regression testing.
These results alone cannot rank split against single-machine inference.

## Independent checks

The following are local development checks. Their generators and
logs are separate from the committed unit suite.

- Astra checked histories on 483 small grids with an independent
  linear optimization over the original timeline. On a second set
  the new search agreed with both earlier implementations on all
  2,556 synthetic grids, including 2,420 with two or more meters
  passed through the public API. The sets can overlap.
- Neon tested the optimality conditions against independent
  calculations on the complete timeline. Astra then ran the public
  function on 1,000 further synthetic grids from Neon's generator
  with seed 8112403, two to five meters and one to six windows.
  Every total agreed with the reference. Every history passed the
  original-time linear cost check and tight peak check. Pooling the
  intervals lowered the least variance in 127 cases, the least peak
  in 345 and at least one of the two in 367. In 21 cases only the
  pooled calculation allowed a constant total. These counts depend
  on the generator and say nothing about prevalence in the field.
- A separate Astra exercise changed one implementation detail at a
  time in memory. The initial 29 tests missed 11 of 42 changes.
  Added examples cover multiple overloads, limits outside the grid,
  the third meter, second-meter optimality, invalid peak intervals
  and both sides of the energy constraints. With 32 tests, two
  detections still relied on which error surfaced first. A direct
  check of the certificate now rejects both before reconstructing
  observations. All 42 selected edits were caught on both versions
  even when ignoring error text. With 33 tests, two changes intended
  to preserve the public behavior passed as well.

## Review follow-up

On `9cef32ffa`, Neon found three gaps in the tests. Astra reproduced
each on Python 3.13 and 3.14. Production code already checks these
conditions. The revised tests cover the following cases.

- Two different streams with the same scope must fail. Scope names
  that differ only by case or trailing whitespace remain distinct.
- Either end of the grid can fall outside the first stream as well
  as the second. Check both inputs before allocating a large grid.
- Reject clock changes in either direction on a third meter. Check
  that invalid arguments leave the iterable alone. Reject subclasses
  of the required types and malformed containers from the solver.

Astra tried 25 targeted edits, including changes to reported indices
and two guards for reconstructing the history. On both versions the
old tests missed 24 and the revised tests caught all 25. The two
sets of edits overlap. A new direct test gives the history helper
an inconsistent path that cannot reach it via the public API.
This also catches one of the original two control edits, which
removed a redundant check on the next edge. The other control
still passes. All original 42 selected changes still fail.
These counts only describe the specified edits.

On `ed9b73840`, Opus identified two more cases the tests could miss.
Astra reproduced them by changing the sign of an energy adjustment
for each limit separately and by ending a scan of a flat run one edge
early. The original solver passed all examples. The revised tests
catch each of the three changes on both Python versions.

- Pin an idle meter at the endpoints. Separate peaks in another meter
  must leave all intervening increments intact, including a zero.
- A constant suffix may reach the final edge. The two-window example
  requires 1 W then 2 W. Lowering the first meter's last reading alone
  would violate monotonicity.

Hosted shard 5 failed on that revision. Local replay of its third
worker found a diagnostic using wording retired under D-165.
The new error for an empty clock label names the shared time base.
The argument checks and the repository wording test are unchanged.

## Local verification

Python 3.13 and 3.14 each passed 299 focused tests, including the
40 new tests. The new tests also passed under optimization. The
examples in both guides ran. Five shard partition checks passed on
each version after adding the measured scheduling weight for the
new test module. Python 3.14 still reports the existing warning about
a return in a finally block in the cadence rehearsal.

~~~sh
python3 -B -m unittest tests.test_counter_sum tests.test_counter_floor \
  tests.test_counter_budget tests.test_counter_intervals \
  tests.test_energy_consistency tests.test_power_reference \
  tests.test_power_variance tests.test_power_stages tests.test_power_bounds \
  tests.test_power_ranges tests.test_outer_bounds
python3 -BO -m unittest tests.test_counter_sum
python3 -B -m unittest tests.test_d165_rationale_census
python3 -B -m unittest tests.test_shard_tests.ShardPartitionInvariantTests
~~~

The pull request carries the independent reviews, exact revision
decision and hosted suite evidence.
