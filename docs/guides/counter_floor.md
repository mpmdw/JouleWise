# Did power have to vary?

An energy display gives cumulative readings between 0 and 1 J at
the start and between 10 and 11 J three seconds later. Could the three
one-second windows have the same mean power? Those two observations
allow 3 W throughout. Two more observations change the answer.

| Time (s) | Cumulative energy (J) | One possible value (J) |
| ---: | ---: | ---: |
| 0 | 0–1 | 1 |
| 0.6 | 5–6 | 5 |
| 1 | No observation | 5 |
| 2 | No observation | 6 |
| 2.4 | 5–6 | 6 |
| 3 | 10–11 | 10 |

Nobody read the counter at 1 or 2 s. The counter never goes backward. At least
4 J therefore goes into the first second, at most 1 J into the middle
second and at least 4 J into the last. The last column attains all
three limits. The **least population variance is 2 W²** and the **least possible
peak in the window means is 4 W**.

## Run the example

These are synthetic limits. Run from the repository root.

~~~python
from joulewise.counter_budget import CounterLimits
from joulewise.counter_floor import minimum_counter_power

ms = 1_000_000
bounds = [(0, 0, 1), (600, 5, 6), (2400, 5, 6), (3000, 10, 11)]
rows = [CounterLimits(t * ms, lo, hi, scope="inlet A, clock 1")
        for t, lo, hi in bounds]
grid = dict(start_ns=0, window_ns=1000 * ms, windows=3)
r = minimum_counter_power(rows, **grid)
assert r.counter_j == (1, 5, 6, 10)  # 0, 0.6, 2.4, 3 s
assert r.edge_j == (1, 5, 6, 10)     # 0, 1, 2, 3 s
assert r.window_means_w == (4, 1, 4)
assert r.minimum_variance_w2 == 2
assert r.minimum_peak_mean_w == 4

ends = minimum_counter_power([rows[0], rows[-1]], **grid)
assert ends.window_means_w == (3, 3, 3)
assert ends.counter_j == (1, 10)
assert ends.edge_j == (1, 4, 7, 10)
~~~

The result is a frozen `CounterFloor`. It keeps every reading in order,
the resolved grid (`start_ns`, `window_ns` and `windows`) and one history
that attains both minima. Each entry in `counter_j` belongs to the
corresponding entry in `readings`. The `windows + 1` entries of `edge_j`
are possible counter values at the grid edges. The two sequences
happen to agree in the first example. The second shows how they can
differ. There is one value in `window_means_w` per requested window.
Outputs in joules, watts and squared watts use exact `Fraction` values.
Other histories can fit the same readings.

## Which question does this answer?

- Positive minimum variance rules out equal window means **under the supplied
  limits**. Zero permits them. Different power within one window can
  produce the same mean. The peak here is the largest window mean.
  A much shorter spike could be higher. One window always has zero
  variance. Its least peak is the smallest possible mean for that window.
- Dividing by the mean of this one history need not bound relative
  variation or the peak-to-average ratio. For example, a counter in
  0–10 J followed by 10, 20 and 20 J at one-second intervals allows
  means of 5, 10 and 0 W at the variance minimum. Their peak is twice
  their average. The same readings allow 10, 10 and 0 W, whose peak
  is only 1.5 times their average.
- A lower bound alone cannot order two traces by their actual variance.
  A larger minimum for split inference could reflect tighter measurement
  limits. For example, exact means of 2 and 4 W force 1 W². A second
  counter that permits a steady 3 W could also permit 0 and 6 W, or
  9 W². A comparison needs additional information.
- This calculation uses one cumulative coordinate. For the combined
  load of two machines, use a counter that covers the intended boundary.
  Adding simultaneous lower and upper limits from separate counters can
  give valid outer limits. They may allow histories impossible for the
  individual counters. A zero on the sum then leaves the question open.
  With readings for distinct parts of one load on a shared clock, use
  [the multiple-counter calculation](counter_sum.md) to keep those
  constraints.
- If you have known **mean power over intervals**, use the
  [interval method](power_bounds.md) under its own conditions. If you
  have a separate allowance for work in each gap, see the
  [counter budget](counter_budget.md).

## Preparing the readings

Use at least two `CounterLimits`, each with the same nonblank `scope`
naming one boundary and clock. Supply strictly increasing integer
nanoseconds. The first time can be negative. Use nonnegative, closed
limits in joules for one continuous, nondecreasing counter. For input
number types see [counter units](counter_budget.md#inputs). A binary
float keeps its exact binary value.

Keep the observation times unchanged. Choose how to specify the windows.

- **Arbitrary observation times.** Supply an integer `start_ns`, positive
  integer `window_ns` and positive integer `windows`. The observations
  must bracket the grid. The first reading must occur at or before
  `start_ns` and the last at or after `start_ns + windows * window_ns`.
  Every reading applies, even outside the grid. No edge needs an exact
  observation. Only the requested windows count toward the two minima.
- **Every edge observed.** With `window_ns` alone, begin at the first
  reading and finish at the last. Supply a reading at every edge.
  Include readings inside the windows at their actual times.
- **Every observation is an edge.** Omit all three arguments. The
  times must be equally spaced.

For a new grid on the same trace call the function again with the
same observations. If using `dataclasses.replace`, the stored grid
carries over unless you change it. The function rejects mixed scopes,
incomplete grids and readings that cannot belong to a nondecreasing
history. Reading numbers start at zero. Split or reconstruct the
counter at a reset or rollover before fitting.

The limits must hold together. Allow for rounding, time alignment,
display age, calibration and gaps before using these results to describe
an instrument. A strict inequality replaced by an inclusive limit can
admit an endpoint the instrument cannot reach. In that case the returned
history attains the bound in the enlarged model only.

Keep the timescale fixed for comparison. Moving an exact 10 J reading
from 1.1 s back to 1 s, between 0 J at 0 s and 10 J at 2 s, could
falsely force 10 and 0 W when 5 and 5 W fit. Also solve each scale
separately. Averaging a fine-scale solution can overstate the minimum
at a coarser scale.

## Why both minima are attainable

**Enforce all readings.** Replace each lower limit with the largest
lower limit up to that reading, and each upper limit with the smallest
upper limit from there to the end. Both sequences now increase or stay
flat. A running lower limit above that reading’s **original** upper
limit proves a conflict. Otherwise the running lower limits themselves give a feasible
history.

At a grid edge take the running lower limit from the last observation
at or before the edge. Take the remaining upper limit from the first
observation at or after it. Every nondecreasing set of edge values in
these bands extends to the readings. Before the first edge use the
running lower limit. From each edge onward take the greater of the
latest edge value and the running lower limit. Neither can exceed the
next edge value, if there is one. Neither can exceed the current
tightened upper limit. This uses the assumption that instantaneous
power has no cap.
The location within the window matters only through the order of the
observations.

**Work on the edges.** Divide the tightened edge limits and the
cumulative values by the window duration in seconds. Call the scaled
values `S[j]` and their limits `L[j]` and `U[j]`. Differences
`x[j] = S[j] - S[j-1]` are now mean watts. If one value fits at all
edges, a constant counter attains zero for both objectives. Otherwise
the last lower limit exceeds the first upper limit. Every solution
has positive overall mean. Every peak must be at least

~~~text
P = max over i < k of (L[k] - U[i]) / (k - i).
~~~

At least one window in each span must reach its average. The
[edge solver](power_bounds.md#why-the-ranges-are-exact) constructs a
path with peak P and the least population variance over all paths in
the tightened bands. The calculation checks both the forcing span and
the peak it returns.

**Check the direction of each turn.** Put the mean of all window
powers just outside each end of the trace. At edge j the derivative
of population variance with respect to `S[j]` is
`(2 / windows) × (x[j] - x[j+1])`. The path may fall in power only at a lower limit
and rise only at an upper limit. Then every feasible direction has
nonnegative derivative. Variance is convex, so these conditions
certify a global minimum. The endpoint checks use the tightened
limits too.

This rule excludes a backward step. A maximal run of strictly negative powers
would start at a lower limit and end at an upper limit, since the
outside mean is positive. The end upper limit is at least the start
lower limit. A falling cumulative value cannot join them. Finally the
implementation checks nonnegative increments and the completed history
against the original readings. Tightening and extending add linear
work and storage in the number of readings plus the requested window count. Rational arithmetic can
cost more as numerators and denominators grow.
