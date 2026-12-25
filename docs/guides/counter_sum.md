# How steady could two machines have been together?

One machine reads the prompt. A second generates the reply. What can
their cumulative energy counters tell us about the **total** load on
the power supply?

Consider these synthetic readings, one second apart. The counter on
machine A is exact. The counter on B only tells us that it stayed
between 0 and 1 J.

| Time (s) | A (J) | B limits (J) | One possible B (J) | Total mean since prior reading (W) |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 5 | 0–1 | 0 | — |
| 1 | 7 | 0–1 | 0 | 2 |
| 2 | 8 | 0–1 | 0.5 | 1.5 |
| 3 | 12 | 0–1 | 0.5 | 4 |
| 4 | 13 | 0–1 | 1 | 1.5 |

A added 4 J in the third second. B cannot go backwards. The total
in that second must average at least 4 W. The last column attains
that peak **and** the least population variance, 17/16 W².

If we add the low readings and the high readings at each time first,
the resulting limits admit means of 2, 2, 3 and 2 W. Their variance
is only 3/16 W². Making this happen would require B to lose 1 J
in the third second. Keeping each counter separate rules that out.

The opposite shortcut also fails. If the first machine draws 8 W
then 0 W and the second draws 0 W then 8 W, each has a variance of
16 W² while the total stays at 8 W.

## Run the example

Run from the repository root. Times are integer nanoseconds. Cumulative
energy is in joules.

~~~python
from fractions import Fraction
from joulewise.counter_budget import CounterLimits
from joulewise.counter_sum import CounterSeries, minimum_total_counter_power

second = 1_000_000_000
a = CounterSeries(
    (CounterLimits(t * second, v, v, scope="A inlet, clock 1")
     for t, v in enumerate([5, 7, 8, 12, 13])),
    clock="clock 1",
)
b = CounterSeries(
    (CounterLimits(t * second, 0, 1, scope="B inlet, clock 1")
     for t in range(5)),
    clock="clock 1",
)
r = minimum_total_counter_power([a, b], start_ns=0, window_ns=second, windows=4)
half = Fraction(1, 2)
assert r.series == (a, b)
assert r.edge_j[1] == (0, 0, half, half, 1)
assert r.counter_j == r.edge_j
assert r.window_means_w == (2, 3 * half, 4, 3 * half)
assert r.minimum_variance_w2 == Fraction(17, 16)
assert r.minimum_peak_mean_w == 4
assert r.peak_span == (2, 3)
~~~

The frozen `CounterSumFloor` records the grid and the series in input
order. `counter_j[i]` contains one possible reading at each observation
of series i. `edge_j[i]` gives the same history at the requested grid
edges. These coincide here. In general observations may fall between
edges, outside the requested span and at different times on each
machine. Each history must satisfy them all. Outputs in physical units
are exact fractions. The solver can choose different individual
histories when several attain the minima.

`peak_span` gives two zero-based **edge** indices. Here the interval
runs from 2 s to 3 s. With a longer span, the forced energy divided by
the duration proves that at least one of its windows must reach that
mean or higher. The observed peak may be elsewhere.

## When to use it

- Provide at least two streams. Each needs at least two strictly
  time-ordered `CounterLimits` with a single nonblank scope. Use a
  distinct scope per meter and the same nonblank clock name for each
  stream. Labels compare exactly. The caller must establish actual
  synchronization, disjoint contributions and a stable physical
  boundary. A component and a meter that already includes it would
  count that component twice.
- Each counter must bracket the entire requested grid. Pass a start
  time, a positive width and a positive count explicitly as integers.
  Check the grid size before calling. Each window requires storage.
  For one meter, see [single-counter bounds](counter_floor.md).
- Supply closed limits valid together for the underlying nondecreasing
  counters. Unwrap resets or rollovers only with independent evidence.
  A later upper limit below an earlier lower limit makes the input
  invalid. A screen refresh time alone gives no guarantee about the
  age of the energy reading. Test plausible timing assumptions
  separately and report which ones change the answer.
- Values may be nonnegative finite integers, fractions, floats or
  `Decimal` values with absolute exponent at most 10,000. A float
  represents its exact binary value. Use fractions or decimal inputs
  for exact decimal readings. Account for rounding, response time and
  measurement error when building the limits. Individual confidence
  intervals do not automatically cover all devices and times together.
- Any nondecreasing paths within the limits are allowed. There is no
  instantaneous power cap or shared constraint on the errors. A known
  common calibration error, battery contribution or shared power cap
  may restrict which histories are physically possible. Dropping
  constraints can lower the minima.

A positive variance rules out equal window means under these assumptions.
A zero allows them. Even a constant mean permits short spikes inside a
window. One window always has zero variance. Comparing two lower bounds
cannot establish which configuration actually ran steadier. Use the
same arrivals, work, quality, deadlines, idle period, power boundary and
time grid when designing that comparison.

## Check a result without trusting the search

1. **Feasibility.** For each meter merge its observations and grid
   edges in time order. Require equality at coincident times, membership
   in every interval and no decrease. Sum the increments across meters
   in each window. Divide by window duration in seconds to get watts.
2. **Peak.** At each edge j let L(j) be the greatest lower limit seen
   through j and U(j) the least upper limit from j onward, separately
   for each meter. For edges a and b from `peak_span`, each meter
   contributes at least `max(0, L(b) − U(a))` joules. The sum equals
   the largest returned window mean times the span duration. Thus no
   feasible history can have a smaller peak.
3. **Variance.** Work in joules since all windows last equally long.
   Write x for the vector of total increments. Give each window a price
   p equal to its increment minus the mean increment. The price just
   outside each end is zero. Check each meter separately for a possible
   reduction in the linear cost, the sum of its increments times p.

For the last check, number edges from 0 through n. Let p(i) be the
price of the window ending at i, with p(0) and p(n+1) zero. Consider
a maximal run of equal edge readings, from s through t. A small
decrease can touch only a prefix of this run and cannot cross an
edge at its lower limit. For every such prefix s through i require
`p(i+1) ≥ p(s)`. A small increase can touch only a suffix and cannot
cross an edge at its upper limit. For every such suffix i through t
require `p(i) ≥ p(t+1)`. Include single edges and whole runs.

These checks suffice. On each equal run, the difference between any
other feasible path and this one is nondecreasing. Its negative part
is a sum of prefix decreases and its positive part a sum of suffix
increases. Every term has nonnegative cost by the checks above.
Summing over meters, any other feasible increments y satisfy
`p · (y − x) ≥ 0`. Expanding the squares gives

~~~text
n Var(y) = n Var(x) + 2 p · (y − x) + n Var(y − x).
~~~

The last term is nonnegative too. Scaling both sides by the inverse
squared duration proves the claim in W². The implementation checks
both certificates on every call and raises `ArithmeticError` if a
proposed result fails.

## How the search works

For each counter tighten the limits forwards and backwards as in
step 2. Project them onto the grid. A nondecreasing path through these
edge intervals can always be extended. At each intermediate reading
use the greater of the preceding level and the reading's lower limit.
Before the first edge start from zero. The upper limits propagated
backwards and the lower limits propagated forwards ensure that this
fits the next reading and the next edge.

Think of each small share of energy as having a first possible window
and a last permitted window, as determined by the upper and lower
limits. Some shares can also arrive before or after the grid.
The [search](../../joulewise/_counter_levels.py) builds two profiles.
One spreads only the required energy as evenly as possible. The other
does the same with every available share placed inside the grid.
These are profiles of total increments. They need not bound every
feasible increment at each time.

For either profile, try constant increments at the mean. Serve the
earliest deadlines first. If a deadline is missed, trace the interval
of forced work back to the last gap or later deadline. Split out
overloaded runs, solve their forced portions separately and keep all
remaining windows together. A single allowance can span several gaps.
Use an explicit stack for these smaller problems.

Clip a common level between the two profiles in each window. Choose
the lowest level equal to the mean after clipping, then allocate
those totals back to the meters in deadline order. A tight peak
interval comes from the first highest run in the required profile.
The [public calculation](../../joulewise/counter_sum.py) verifies
the returned paths and minima independently as described above.

With m meters, n windows and r input observations, storage is
O(r + mn). A split level costs O(mn log(m+1)) arithmetic and
comparison operations. There can be up to n levels. Balancing
takes O(n log n) and the final checks take O(r + mn). Exact
fraction operations also depend on numerator and denominator size.

Related work includes [Yao, Demers and Shenker on scheduling with
deadlines](https://people.cs.pitt.edu/~kirk/cs3150spring2010/yds.pdf#page=2)
and [Tamir on least majorized elements](https://www.math.tau.ac.il/~atamir/least_95.pdf#page=1).
The certificate above depends only on the supplied limits and returned
history. See the [test report](../run_reports/2026-12-24-counter-sum.md)
for independent checks and the limits of the archive comparison.
