# Can two uncertain traces still tell us which placement is steadier?

Suppose two placements complete the same work on time. Each has two
disjoint power inputs. For each input we have four one-second means, in
watts, and an allowance of ±0.5 W on each. We have lost the timing
between the two lists. **A is steadier for every permitted pairing and
every choice of power inside these ranges.** Increasing each allowance
to ±0.55 W leaves the ranking open.

| Placement | First input | Second input | Possible variance | Possible largest mean | Windows above 25 W |
|---|---|---|---:|---:|---:|
| A | 9, 9, 10, 10 | 10, 10, 11, 11 | 0 to 4 W² | 19 to 22 W | 0 |
| B | 5, 10, 11, 16 | 8, 9, 10, 11 | 4.5 to 34 W² | 23 to 28 W | 0 to 1 |

Each placement can use 76 to 84 J. The variance decision leaves a
different question open. B might have a one-second mean above 25 W.
For example, half a second at 56 W and half at zero would average 28 W.
A common upstream reference or two synchronized channels could help
if the uncertainty after measurement is small enough.

Variance here is the population variance of the window means. Divide
the sum of squared deviations from their mean by the number of windows.
For instance, 18, 18, 22 and 22 W give 4 W².

## Try the invented example

All inputs are synthetic. The table uses half a watt on **each** channel.
Run from the repository root.

```python
from decimal import Decimal

from joulewise.power_ranges import PowerRange, bound_unpaired_ranges

def around(means, allowance):
    return [PowerRange(x - allowance, x + allowance) for x in means]

for allowance in [Decimal("0.5"), Decimal("0.55")]:
    for name, first, second in [
        ("A", [9, 9, 10, 10], [10, 10, 11, 11]),
        ("B", [5, 10, 11, 16], [8, 9, 10, 11]),
    ]:
        bounds = bound_unpaired_ranges(
            around(first, allowance), around(second, allowance),
            window_ns=1_000_000_000, threshold_w=25,
        )
        print(allowance, name, *bounds.variance_w2, bounds.windows_over)
```

```text
0.5 A 0 4 (0, 0)
0.5 B 9/2 34 (0, 1)
0.55 A 0 441/100 (0, 0)
0.55 B 841/200 3501/100 (0, 1)
```

With the larger allowance, one possible A varies by 4.41 W² and one
possible B by 4.205 W². The original readings also remain possible. No
probability is assigned to either order.

## What the calculation assumes

Use one closed range for each complete mean on each input. The lists
must contain the same number of windows, at least two. Give their common
duration in positive integer nanoseconds. The two loads must represent
the same joint workload and averaging grid, up to the unknown pairing.
Moving one meter between machines on separate runs cannot by itself
establish this. A change in timing, scheduling, heat or battery state
could change the two lists.

- Allow every pairing and every combination of values inside the
  ranges. This assumes simultaneous coverage across all windows. Marginal
  confidence intervals alone cannot justify it. Known shared biases,
  timing constraints or a known total energy can narrow the true range.
- Ranges are finite and nonnegative. Use built-in integers or floats,
  `Decimal` or `Fraction`. Results preserve binary values of floats.
  Decimal exponents must be between −10,000 and 10,000 inclusive to
  bound the expansion of short literals during exact conversion.
  Apply each allowance to the appropriate input before summing. Clipping
  a single uncertainty interval around the sum at zero is a different
  problem.
- Within each list a single ordering must put both endpoints in
  nondecreasing order. Equal endpoints and partial overlap are fine.
  A range strictly inside another on both ends fails this condition. For
  instance, do not replace a missing measurement by [0, 80] W among
  known 30 W readings and silently sort low and high values separately.
  They belong to specific readings.
- Every pair of extrema gives inclusive endpoints. Different outcomes
  may need different pairings. Even within a single metric some
  intermediate values can be impossible. A threshold uses **strictly
  greater than** for each whole-window mean. A short spike inside the
  window may exceed both the mean and the threshold.

## Why the endpoints are attainable

Sort the allowed ranges of each channel as described above. Select one
value inside each. Sorting the chosen values still gives a feasible
selection. At position k, at least k of the original values were no
larger than the k-th upper endpoint, and at most k − 1 could be smaller
than the k-th lower endpoint.

For fixed selected values, [opposite ranks minimize variance and equal
ranks maximize it](one_meter.md#why-these-endpoints-are-attainable).
Thus it suffices to use one pairing of ranges for each extreme and
optimize the values inside those sums. Every value between a sum's lower
and upper endpoints is achievable by its two contributors, and each
input occurs only once.

**Minimum.** Add opposite ranks. For any selection, the mean minimizes
the sum of squared distances to a common center c. Dividing that minimum
by n gives its variance. To minimize over both c and the values, first
fix c and take the nearest point in each summed range. Each squared
distance is zero inside its interval and quadratic outside, with
derivative zero at either endpoint. The sum is convex and differentiable.
Its derivative vanishes when c equals the mean of the selected points.
Between consecutive endpoints, only points pinned to an endpoint affect
the derivative. Track their count and sum in order to find c. A common
intersection gives zero variance.

**Maximum.** Add equal ranks. The summed ranges still have both endpoints
in nondecreasing order. A maximizing selection can be sorted, since
sorting preserves feasibility and variance. With all other selections
fixed, variance is strictly convex in one coordinate. Every interval of
positive width must therefore contribute an endpoint. A selected upper
endpoint must be above the overall mean, since otherwise decreasing it
would raise variance. A selected lower endpoint must be below the mean
by the same argument. Fixed points can sit on either side of the cut.
Try all n + 1 cuts between a prefix of lower and a suffix of upper
endpoints, updating the sum and sum of squares.

For energy, peak and threshold counts, increasing any reading cannot
decrease the statistic. Use all lower endpoints for the minima and all
upper endpoints for the maxima. The [known-list method](one_meter.md)
then gives each extreme. Sorting dominates the number of comparisons.
Exact rational arithmetic also depends on the sizes of the numbers.

Before using any allowance, [compare each meter with an independent
reference](power_reference.md). The [range calculation](../../joulewise/power_ranges.py)
does not establish sensor response, missing time, calibration or any
study decision. Use [simultaneous power](power_variance.md) when timing
is actually known.
