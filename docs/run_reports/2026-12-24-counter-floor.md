# What a cumulative counter can prove about power variation

24 December 2026. The new [offline calculation](../../joulewise/counter_floor.py)
finds the least population variance and least peak of equal-duration
window means that a single counter permits. It returns a history
attaining both. The [guide](../guides/counter_floor.md) gives the
assumptions, proof and an example where two intermediate readings rule
out equal means. The implementation reuses the existing
[edge solver](../../joulewise/power_bounds.py) without changing it.

A positive lower bound can establish that the window means differed.
A comparison of lower bounds alone cannot rank two actual workloads.
The calculation has no connection to capture, hardware control, study
admission or release. We made no new power measurements.

## Three observations suffice in one public example

This analysis adapts [HeteroServe](https://github.com/CEaussadawut/HeteroServe/tree/27ce999fbb6bba7a5b4aa8e6790ccdece4280583),
© 2026 Aussadawut Phathong, KMITL CE69-43, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [data terms](https://github.com/CEaussadawut/HeteroServe/blob/27ce999fbb6bba7a5b4aa8e6790ccdece4280583/LICENSE-DATA).
We selected windows and derived bounds. No endorsement is implied.

Take the first laptop-only 1,548-token request in the
[PH2 strip file](https://github.com/CEaussadawut/HeteroServe/blob/27ce999fbb6bba7a5b4aa8e6790ccdece4280583/testbed/results/ph2_20261028_122445/strip.csv),
SHA-256 `9290edc8bb6d2736e0a7b3f135fe865e8d82fe31cbf59d4bb7980a834204434f`.
Use the 52 s service slot from Unix time 1793165256288535400 ns,
including idle time. Both laptop and Jetson outlets count. The two
registers together give these limits after subtracting a common origin
of 5,140,263 ticks.

| Seconds since dispatch | Lower limit in ticks | Upper limit in ticks |
| ---: | ---: | ---: |
| 0 | 0 | 33 |
| 32 | 377 | 396 |
| 52 | 495 | 514 |

Each tick represents 0.001 Wh or 3.6 J. We assume ordered, cumulative
readings, a stable quantizer and at most one second of reporting delay
in the sense specified below. These assumptions are unverified.

For each outlet separately use the last display value received by
time t as the lower limit. For the upper limit use the first change
whose **preceding poll** was sent at or after t + 1 s, plus one tick.
This requires that the changed display includes consumption through
at least the previous poll's send time minus one second. Use
`wall_time` as send time and add `rtt_s` for receipt. Use
`o1_aenergy_total` and `o3_aenergy_total` in Wh. Reject failed polls,
resets and brackets spanning a gap above 600 ms between poll midpoints.
Sum the two lower limits and the two upper limits. A constant shift
of the counter origins leaves the inferred increments unchanged.

At least 344 ticks went into the first 32 seconds. The last 20 took
at most 137 ticks. Their mean powers therefore differ by at least
38.70 − 24.66 = 14.04 W. Even if each part is internally steady,
the population variance must be at least
`(32 × 20 / 52²) × 14.04² = 46.656 W²`.

~~~python
from fractions import Fraction
from joulewise.counter_budget import CounterLimits
from joulewise.counter_floor import minimum_counter_power

tick = Fraction(18, 5)
limits = {0: (0, 33), 32: (377, 396), 52: (495, 514)}
rows = [CounterLimits(t * 10**9, lo * tick, hi * tick,
                      scope="PH2 outlets 1 and 3, poll clock")
        for t, (lo, hi) in limits.items()]
for width in (1, 4):
    result = minimum_counter_power(
        rows, start_ns=0, window_ns=width * 10**9, windows=52 // width,
    )
    assert result.minimum_peak_mean_w == Fraction(387, 10)
    assert result.minimum_variance_w2 == Fraction(5832, 125)
    assert result.window_means_w == (
        (Fraction(387, 10),) * (32 // width)
        + (Fraction(1233, 50),) * (20 // width)
    )
~~~

Only the three stated times have input limits. Restoring the limits
derived at every whole second gave the same path of window means.
This is a bound on a model of the displayed readings. Different
clock or delay assumptions can change it.

## Implementation checks

Opus 5.6 worked out the common-value case and how to include
observations between edges (CF-1224-1 and CF-1224-5). Astra built
the calculation (CF-1224-2). An independent Astra check (CF-1224-4)
reconstructed the public limits and verified the two minima.

A separate exploratory replay used 130 public spans, two sets of
outlets, two widths, four assumed delays and three origins per span.
These are repeated checks on the same data. All 6,240 pairs of minima
agreed exactly with the earlier calculations on that archive, including
1,252 positive variances and 4,988 zeros. The four-second calculations
retained 124,848 intermediate constraints across all settings. Those
constraints made no difference to these particular minima. Synthetic
tests cover cases where they do. The public data informed the design.
They cannot establish calibration or general performance.

Astra's tests (CF-1224-3) check the returned history and compare the variance derivative
against feasible integer directions on 625 small sets of limits.
A separate Astra check (CF-1224-6) used dynamic programming on the original
constraints of 610 synthetic records with intermediate observations.
It verified 472 feasible cases and 138 conflicts. Removing the extra
observations would have missed 46 conflicts. It also rejected 13
invalid inputs. Both Python versions reproduced those counts.

The 130 spans include 12 PH2 service slots and early and late portions
of the 59 ordinary requests in the four [speculative decoding sessions](https://github.com/CEaussadawut/HeteroServe/tree/27ce999fbb6bba7a5b4aa8e6790ccdece4280583/testbed/results)
from spec4 through spec4d. Use 52 or 160 seconds from dispatch for PH2
at the shorter or longer prompt length. For the other requests use
48 seconds starting 20 and 108 seconds after dispatch. Include the
whole strip or just outlets 1 and 3 for PH2 and 1 through 3 for the
other sessions. Move each start by −1, 0 or +1 second. Allow delays
of 0, 0.5, 1 or 2 seconds and use 1 or 4 second windows. Of these
130 spans, 52 had a positive minimum under at least one of 48 settings.
Nine had a positive minimum under all 48. The settings are sensitivity
checks on the same records. They do not count as independent trials.

Another Astra check (CF-1224-9) kept every input time and inserted a
variable at every missing edge. It minimized a linear function of the
whole history to check the variance derivative, and used constraints
on changes between readings to check the peak. It certified 910
feasible cases, 687 with no observations on any edge, and confirmed
623 infeasible cases and 41 other rejections. The checker matched 216
small exhaustive comparisons. It accepted seven known histories and
rejected four deliberately broken ones.

## What changed during review

Astra (CF-1224-3) found the error in the reported index. Gemini 4
Neon (CF-1224-7) identified the need for unobserved edges, the
dependence on private helpers, late validation of the width, gaps in
the guide and missing tests. Astra (CF-1224-8) reproduced those issues
and revised the implementation. The 44 tests then caught all 48
deliberate edits in the initial set.

- A single counter can stay flat if all the limits overlap. The
  minimum in that case is zero for both quantities. We handle it
  directly. Applying the interval solver without that step could
  construct a counter that moves backwards.
- In the first prototype, limits of 10–11 J, 0–20 J and 8–9 J
  produced an error at the first observation. The third is the
  first one to conflict with the earlier readings. We now report
  the third, at index 2.
- The next prototype required a reading at each edge. The guide's
  four observations could only be used by adding extra bounds at
  two unobserved times. The explicit grid now keeps input readings
  and inferred edge values separate. Invalid grid parameters also
  fail before consuming the observations.
- The calculation uses private helpers in the existing interval
  solver. We retained that code in place and documented the conditions
  in the new module. Tests cover a single window, overlapping limits
  and a common intersection. Future changes to the shared helpers
  should run both sets of tests.
- The guide illustrates why the history that attains the lower
  bounds need not minimize a ratio. Tests cover the new grid,
  invalid observations, changing the window width and the distinction
  between supplied and inferred values.

Neon's integrated review (CF-1224-10) found a gap in the uniform
grid test and imprecise evidence links. Replacing a comparison of
unequal times with a check for late readings alone left the earlier
tests green. Astra (CF-1224-12) confirmed that this would accept times
of 0, 2, 3 and 6 ns as a regular grid. The revised tests reject both
early and late interior readings even when the last observation is on
schedule. They also check the specific diagnostic. The ledger now
points to the relevant checks. The pull request records Neon's recheck
(CF-1224-13) and the final Opus decision (CF-1224-11).

## Local verification

Python 3.13 and 3.14 each passed 258 focused tests across ten modules
and five additional partition checks. The 44 new tests caught all
50 deliberate single edits to the new calculation. Both code examples
ran on both versions. The 3.14 partition check also reported the
existing warning about a return inside a finally block in the cadence
rehearsal.

~~~sh
python3 -B -m unittest tests.test_counter_floor tests.test_counter_budget \
  tests.test_counter_intervals tests.test_energy_consistency \
  tests.test_power_reference tests.test_power_variance tests.test_power_stages \
  tests.test_power_bounds tests.test_power_ranges tests.test_outer_bounds
python3 -B -m unittest tests.test_shard_tests.ShardPartitionInvariantTests
~~~

The pull request records the integrated reviews and the hosted suite.
