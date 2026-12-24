# How much can power vary when windows cut through the readings?

Two loads have separate meters. We want their combined mean power in four
one-second windows, but each meter averages over its own intervals. A
reading cut by a window edge fixes an energy without saying how much fell
on each side.

Splitting every reading by time assumes constant power inside it. In this
invented example that gives a variance of 2.25 W². **With a 10 W ceiling on the
first load and no known ceiling on the second, the same readings allow
any variance from 0.5 to 18.6875 W².**

| Trace that fits every reading | Window means, W | Mean, W | Variance, W² |
|---|---|---:|---:|
| Split by time | 4.6, 3.2, 7, 6.4 | 5.3 | 2.25 |
| Least variance | 5, 4, 6, 5 | 5 | 0.5 |
| Greatest variance | 8, 0, 10, 1 | 4.75 | 18.6875 |
| One with the highest peak | 4, 0, 8, 11 | 5.75 | 17.1875 |

Variance is the population variance of the window means. A peak is the
largest window mean, so a shorter spike can be higher.

## Run the example

All inputs are synthetic. The first load is read every second, starting
0.2 s before the span. The second is read every two seconds, starting 1 s
before it, and has no known ceiling. Both ends of the span cut a reading
of each load. Run from the repository root with Python 3.11 or later.

```python
from joulewise.power_bounds import PowerChannel, bound_power_variance
from joulewise.power_reference import PowerInterval

MS = 1_000_000

def load(ceiling_w, first_ms, step_ms, means):
    edges = [(first_ms + i * step_ms) * MS for i in range(len(means) + 1)]
    return PowerChannel(ceiling_w, map(PowerInterval, edges, edges[1:], means))

r = bound_power_variance(
    load(10, -200, 1000, [4, 2, 8, 3, 5]),
    load(None, -1000, 2000, [1, 0, 3]),
    start_ns=0, window_ns=1000 * MS, windows=4,
)
print("energy", r.minimum_energy_j, "to", r.maximum_energy_j, "J")
print("mean", r.minimum_mean_w, "to", r.maximum_mean_w, "W")
print("peak", r.minimum_peak_mean_w, "to", r.maximum_peak_mean_w, "W")
for trace in (r.minimum, r.maximum):
    print("variance", trace.variance_w2, "windows", *trace.window_means_w,
          "before", trace.before_j)
```

```text
energy 15 to 27 J
mean 15/4 to 27/4 W
peak 6 to 11 W
variance 1/2 windows 5 4 6 5 before 1
variance 299/16 windows 8 0 10 1 before 0
```

The last number is the energy in joules that the first readings place
before the span. This least-variance example places 1 J there, strictly
between the limits of 0 and 4 J. Trying only those limits would miss the
minimum.

Each range is exact on its own, but two extremes can need different
traces. The most variable trace peaks at 10 W. Another reaches 11 W.
The two variance limits also have different means, so dividing both by
one mean does not bound relative variability. A least variance of zero means only that the
readings cannot rule out equal window means.

## What the readings must satisfy

- **True means on one clock.** Each reading is the mean power over its
  whole stated interval. All loads share one clock, with endpoints in
  integer nanoseconds. Point samples do not qualify.
- **Complete coverage.** The readings for each load follow one another
  without gaps or overlaps. The first contains the start of the span and
  the last covers the span up to its end. Omit earlier and later readings.
  Use an independent iterator for each channel.
- **Disjoint loads.** [Count each load once](power_variance.md#before-using-real-traces).
- **At most one edge strictly inside a reading**, counting both ends of
  the span. Two cuts would share one energy. Treating them as independent
  could put all of it before the first edge and again after the second,
  so both variance limits could be impossible. The function refuses such
  readings. Windows at least as long as every reading avoid them.
- **Optional ceilings on individual loads.** Each limits instantaneous
  power and needs evidence beyond these readings. A rating, a budget or the largest
  reading does not establish one. Pass `None` instead. If a ceiling is too
  low, the ranges are too narrow, and the function notices only when a
  reading exceeds it. A limit shared by several loads cannot be entered.
  The ranges stay valid without it but can be much wider.

Supply at least one load and at least two equal windows of positive
duration. Use ordinary integers for times and counts. For power use
nonnegative finite `int`, `float`, `Fraction` or `Decimal` values, excluding
booleans and subclasses. Decimal exponents must lie between −10,000
and 10,000 inclusive. Results preserve binary floats exactly.

The calculation omits gain error, clock offsets and missing time.
[Compare each meter with an independent reference](power_reference.md)
first. Nothing here shows that a particular meter qualifies.

For instance, a rolling two-second mean of 10 W at every second
can conceal a load alternating between 20 and 0 W. Labelling the
readings as separate one-second means gives a variance of 0 W² for a
pair of windows whose true variance is 100 W².

## Choosing a window length

Suppose the widths of the possible energy ranges across loads sum to
at most B joules at any one edge. For windows of T seconds, any two
paths differ by at most `2 × B / T` watts in each window. The difference
between their population standard deviations can be no larger. By the
triangle inequality it is bounded by the standard deviation of the
difference, which is at most its root mean square.

That factor of two is attainable. Take two one-second windows. Center
a separate 1 J reading on each of the three edges, with each reading
lasting half a second. The two gaps between these readings contain 0 J
and 2 J respectively, each measured in full. With no ceiling, cumulative
energies of 0, 2, 4 J and 1, 1, 5 J are both possible. The window means
are then 2, 2 W or 0, 4 W. Their standard deviations differ by 2 W.
Choose the time scale before looking at the ordering of the loads.

## Why the ranges are exact

Number the edges 0 to n. Let `S[j]` be the combined energy before edge j,
divided by the window length and counted from the start of each load's
first reading. Window j has mean `x[j] = S[j] - S[j-1]`. The span has mean
`m = (S[n] - S[0]) / n`.

**Edges move independently.** Suppose an edge cuts a reading of energy e
into durations a and b. The energy z before the edge can be anything from
0 to e. A ceiling c narrows this to `max(0, e - c × b) ≤ z ≤ min(e, c × a)`.
Constant powers `z / a` and `(e - z) / b` attain each value, and uncut
readings can stay at their means. No reading is cut twice and there are no
joint constraints, so one edge never restricts another.
Adding the loads gives `L[j] ≤ S[j] ≤ U[j]` at each edge. **A path fits
the readings exactly when it stays inside these limits.** In the example
they are 0 to 4, 6 to 8, 8 to 10, 16 to 18 and 19 to 27. Such paths form
a box, so each statistic takes every value between its extremes.

**Mean and peak.** The least mean uses `U[0]` and `L[n]`, and the greatest
uses `L[0]` and `U[n]`. The greatest peak is the largest `U[j] - L[j-1]`.
For the least peak, note that the windows from edge i to edge k average at
least `(L[k] - U[i]) / (k - i)`. Let P be the largest such value. No peak
is lower. Start at `U[0]` and take `S[j] = min(U[j], S[j-1] + P)`. Every
`S[j]` equals some `U[i] + P × (j - i)`, which is at least `L[j]` by the
choice of P. No window on this path exceeds P.

**Greatest variance.** Moving one edge alone changes the variance V as a
quadratic with positive second derivative, 4/n inside the span and
2(n − 1)/n² at either end. A greatest variance therefore has every edge at
a limit. Fix the start at one of its limits. For each limit y of a later
edge, keep the largest sum of squared window means that ends there.

```text
Q[j](y) = largest of Q[j-1](z) + (y - z)² for z = L[j-1] and z = U[j-1]
```

The two ends fix m, so `Q[n](y) / n - m²` is the greatest variance for
that pair. Take the largest of the four pairs. The start must be kept
because a larger sum of squares can come with a larger mean. In the
example, paths ending at 27 have sums up to 249 from a start at 0 and 201
from a start at 4, yet the second start allows more variance.

**Least variance.** Add an imaginary window with mean m at each end, so
`x[0] = x[n+1] = m`. The derivative of V in `S[j]` is then
`2 × (x[j] - x[j+1]) / n` at every edge, including both ends. V is convex,
so a fitting path has the least variance exactly when it obeys this rule.

> Window mean power falls across an edge only where `S[j] = L[j]` and
> rises only where `S[j] = U[j]`.

**One stretch is known.** Let i and k attain P. Some path of least variance
is straight from `U[i]` to `L[k]`.

If the least variance is positive, take a longest run of windows at the
path's peak. The windows beside it are lower, counting the imaginary ones.
By the rule the run starts at an upper limit and ends at a lower one, so
the peak is at most P and must equal P. From i to k the path gains at least
`P × (k - i)`. Every window there is therefore at P, and the path meets
`U[i]` and `L[k]`.

If a flat path fits, its power is at least P. The line of power P through
`U[i]` and `L[k]` then fits too. After i, it clears the lower limits by the
choice of P. Before i, it lies on or above the flat path. The same argument
from k covers the upper limits. The code returns this lowest flat level,
which also keeps the least peak exact.

**View the rest from the midpoint.** Let `g[j] = 2 × j - i - k`. Take the
other edges in the order k, …, n, 0, …, i and plot each at

```text
u[j] = -1 / g[j]
v[j] = (2 × S[j] - U[i] - L[k]) / g[j]
```

The height `v[j]` is the mean power between edge j and the middle of the
stretch. The positions `u[j]` increase in this order and pass zero between
n and 0. Edges k and i both have height P. A straight piece of path with
power p becomes a line that crosses `u = 0` at height p. Its slope through
point j is `g[j] × (p - v[j])`, so the slope changes there by
`g[j] × (x[j+1] - x[j])`.

After the stretch, g is positive and directions are kept. Before it, g is
negative, so rises and falls swap, and so do upper and lower limits. The
line from point n to point 0 is the image of the line through `S[0]` and
`S[n]`. It has power m and stands for both imaginary windows. The rule thus
keeps its form. Slope falls only at a lower limit and rises only at an
upper one.

With both ends fixed, this is the condition for the least sum of
`(change in v)² / (change in u)`. That sum is strictly convex, so only one
path obeys the rule. It must be the image of the path above. Mapping back
gives `S[j] = (U[i] + L[k] + g[j] × v[j]) / 2`.

**Pull a string.** That path is a string pulled tight between the limits.
From its latest corner, keep one hull of lower limits with decreasing
slopes and one of upper limits with increasing slopes. A straight line
fits while the first slope of the lower hull does not exceed that of the
upper. When a new edge breaks this, the nearer first vertex is the next
corner. The other hull has just lost everything except the old corner and
the newest point. Its lost points lie on or beyond the line through the
old and new corners. The newest point and the vertices still held lie on
the other side, which is where the rule lets the string bend. The string
cannot reach a lost point, so that hull restarts with the new corner and
the newest point. At the last edge both limits coincide and one line fits.

**Count operations.** To find P, scan k upward against a hull of earlier
upper limits. Drop the first vertex once the second gives a line to `L[k]`
at least as steep. The first could set a later record only if the second
did better still. Each edge enters a hull once and leaves it at most once,
and each test compares two slopes. The greatest variance needs at most eight
transitions per window. The total number of rational operations grows
linearly with the number of readings plus the number of windows. The
fractions can grow, so the running time need not be linear.

[The code](../../joulewise/power_bounds.py) checks both returned paths
against every limit, and the least-variance path against the rule and P.
A flat path obeys the rule even outside the limits, so neither check
replaces the other.
