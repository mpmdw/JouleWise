# Can a slower meter reverse a placement decision?

Imagine two ways to run the same work on a pair of machines. Both consume
32 joules in 400 milliseconds. Which draws steadier power?

The answer changes when we average over a longer interval. In this invented
example, placement B has the smaller power swings over 50 ms. At 100 ms,
A appears perfectly steady. A rule allowing at most 110 W in each aligned
50 ms interval would rule out A. The 100 ms readings alone cannot settle
that rule for either placement.

| Placement | Energy | Largest 50 ms mean | Largest 100 ms mean | Variance at 50 ms | Variance at 100 ms |
|---|---:|---:|---:|---:|---:|
| A, both machines alternate between 60 and 20 W together | 32 J | 120 W | 80 W | 1,600 W² | 0 W² |
| B, both machines draw 50 W for half the time and 30 W for the rest | 32 J | 100 W | 100 W | 400 W² | 400 W² |

## Run the comparison

From the repository root, use Python 3.11 or later. Every input below is
synthetic. No model, meter or study data is needed.

```python
from joulewise.bundle_read import TracePoint
from joulewise.power_variance import audit_power_variance

def node(watts):
    return [TracePoint((i + 1) / 20, w, i / 20, (i + 1) / 20)
            for i, w in enumerate(watts)]

a = node([60, 20] * 4)
b = node([50] * 4 + [30] * 4)
for label, first, second in [
    ("A", a, a),
    ("B", b, b),
    ("Alternating", a, node([20, 60] * 4)),
]:
    report = audit_power_variance(first, second, group_size=2)
    print(label, f"{report.energy_j:.2f} J")
    for view in (report.native, report.grouped):
        print(f"  {view.windows} windows, peak mean {view.peak_mean_w:.2f} W,"
              f" variance {view.variance_w2:.2f} W²")
    print(f"  covariance contribution {report.covariance_term_w2:+.2f} W²")
```

The third case keeps each machine's individual variance at 400 W², as
in A. The two machines take turns drawing high power. Their total is a
steady 80 W. The difference is **covariance**, a measure of whether the
machines draw more power at the same time. The contribution to total
variance is twice the sum of all distinct pairwise covariances. It changes
from +800 W² in A to −800 W² when the machines alternate.

## What the numbers mean

Supply one or more streams of **interval averages**, each in watts. The
start and end times are seconds on the same clock. Each interval's weight
is its duration divided by the full duration. For a summed mean power
`p` in each interval, compute the weighted mean `m` and then the weighted
mean of `(p - m)²`. This is population variance over the recorded time.
The square root is a standard deviation in watts. Request energy varies
across repetitions in J² and needs a different analysis.

- `native` uses every original interval. `channel_variances_w2` and
  `covariance_term_w2` refer to that grid. Their sum gives the total
  native variance up to rounding.
- `grouped` combines consecutive whole records starting at the first
  edge. Each group uses its own energy divided by its duration.
  `group_size` counts records. Check `shortest_s` and `longest_s`
  before assigning a time scale. Irregular intervals can remain irregular.
- `peak_mean_w` is the largest mean on that grid. Shorter peaks can be
  higher. An interval search over all possible starting times could also
  give a different maximum.
- If these are exact, complete interval averages, native variance is a
  **lower bound** on instantaneous variance. The missing term is the
  duration-weighted mean of the variances inside the intervals. Constant
  power within each interval attains the lower bound.
- A positive average can hide arbitrarily brief high draws. By default
  `upper_variance_w2` is then `None`. If independent evidence establishes
  a hard instantaneous limit `M` on the total, pass `ceiling_w=M`.
  Since `0 ≤ P ≤ M` implies `P² ≤ M × P`, the upper bound is
  `m × (M - m)`. A zero mean forces zero variance for nonnegative power.
  A meter average, an operating budget and a nameplate rating each need
  further evidence before serving as a hard limit.

## When the allocation changes

[Separate changes in configuration from fluctuations during a visit](power_stages.md)
when the same loads stay in view. A server can return to an earlier
allocation and draw a different mean power on the second visit.

## When a window cuts through a reading

If the readings are complete means on a common clock, use the
[bounds for windows that cut readings](power_bounds.md). They allow
each load to have its own intervals. Each reading may cross at most
one grid edge, including the start and end of the requested span.
The bounds show how much the unknown split of energy could change
the result. They require no assumption of steady power inside a reading.

## When the pairings are missing

[What can one meter tell us?](one_meter.md) bounds variance, peak window
means and time over a limit if only the two lists of means are known.
It also checks how quickly the host can retrieve the readings.

## Before using real traces

[The diagnostic](../../joulewise/power_variance.py) accepts a single
interval-supported `BundleReader.summed_curve()` or multiple simultaneous
curves covering disjoint electrical loads. Count each load once. A meter
upstream of both machines can serve as a separate comparison with the
sum of the two downstream meters. Adding all three would double count.

Prove the clock alignment and the sensors' averaging behavior separately.
Matching timestamps alone cannot establish either property. Preserve the
original supports. A sequence of instantaneous samples, including USB
meter samples of unknown averaging duration, cannot simply be labelled
as complete intervals. Two independent runs on different machines cannot
supply simultaneous covariance. Grouping simulates an ideal average over
known supports. Real filters, gaps and clock offsets require validation.

The function refuses point observations, misaligned grids, gaps, overlaps,
negative powers, invalid times, totals above the supplied ceiling, partial
groups and fewer than two complete groups. Inputs use finite built-in
integers or floats. Native moments use exact arithmetic on the supplied
values. Outputs round to floats. Overflow or a nonzero statistic or
group contribution rounding to zero raises `ValueError`. Compare close
results with a margin that covers sensor error and rounding.

This calculation has no role in admission, calibration, registered
estimates or claims. The [phase split example](phase_resolution.md)
addresses how much energy an uncertain time boundary can move.
