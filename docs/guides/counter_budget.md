# How much energy could a work record leave unexplained?

One cumulative energy reading ends an interval and starts the next.
Both intervals have to agree on its value. Checking them separately
can miss a burst. A single comparison of the whole run can miss it too.

Use `joulewise.counter_budget` for one offline cross-check when you have
a continuous counter and an independent range of plausible energy for
the work in each gap. If they agree on at least one explanation, the
result gives the least and most additional energy the record allows.
It cannot identify an actor, intent or a missing job.

## A burst hidden by the total

A meter reports seven readings one second apart, each within 2 J of
true cumulative energy. Assume the work we know about, including the
background load, could take 8 to 10 J in each second.

```python
from joulewise.counter_budget import CounterLimits, EnergyBudget, audit_counter_budget

second = 1_000_000_000
scope = "supply A, clock 1"
values = [100, 108, 120, 132, 144, 152, 160]
readings = [CounterLimits(i * second, v - 2, v + 2, scope=scope)
            for i, v in enumerate(values)]
budgets = [EnergyBudget(a.at_ns, b.at_ns, 8, 10, scope=scope)
           for a, b in zip(readings, readings[1:])]
result = audit_counter_budget(readings, budgets)
assert not result.under
assert result.minimum.extra_j == 2
assert result.maximum.extra_j == 16
span, = result.over
assert (span.start_ns, span.end_ns, span.energy_j) == (second, 4 * second, 2)
```

Each separate gap can fit. Even the total of 56 to 64 J overlaps the
work budget of 48 to 60 J. But from 1 s to 4 s the lowest possible end
is 142 J and the highest possible start is 110 J. At least 32 J went in.
Three seconds of declared work can explain at most 30 J.

Two histories attain the bounds.

| History | Cumulative readings (J) | Declared work in successive gaps (J) | Remaining (J) |
| --- | --- | --- | ---: |
| Least extra | 102, 110, 120, 130, 142, 152, 162 | 8, 10, 10, 10, 10, 10 | 2 |
| Most extra | 98, 106, 118, 130, 142, 150, 162 | 8, 8, 8, 8, 8, 8 | 16 |

The reported span locates a necessary discrepancy. These examples
show possible assignments. They do not tell us when within that span
the difference actually arose.

## Inputs

- Use one continuously increasing or flat energy counter, in joules.
  At each timestamp, bound the true cumulative reading, including
  quantization and any allowance for the age of the displayed value.
  Use the [counter interval check](counter_intervals.md) separately
  if you suspect mixed units. Split at resets or wraps unless you can
  first reconstruct the correct unwrapped values.
- Supply integer nanoseconds on one common clock, in strictly increasing
  order. Negative times relative to a trigger are fine. Give one budget
  per consecutive pair of timestamps. A budget is **joules for that
  whole gap**. Convert a justified mean in watts using the duration.
  A few samples of instantaneous watts do not bound the integral.
- Use the same nonblank `scope` string on every row. Name the physical
  boundary and the time base. Unequal labels and mismatched edges raise
  `ValueError`. Indices start at zero. Equal labels cannot verify the
  wiring or clock.
- All limits are closed and nonnegative. Use built-in integers, floats,
  `Fraction` or `Decimal`. Arithmetic preserves the exact value supplied,
  including the binary value of a float. A `Decimal` must have a finite
  value and an exponent from −10,000 to 10,000. An upper budget of `None`
  leaves it unbounded. If a gap has no work information, use
  `EnergyBudget(start_ns, end_ns, 0, None, scope=scope)`.
- Bounds must hold together. A collection of per-gap 95% intervals is
  seldom a 95% band for the run. Include uncertainty from clock alignment,
  load overlap and meter response. Calibrate budgets separately on the
  same physical boundary. Comparing a display to an integral from a
  different meter field may expose a reporting discrepancy alone.

For exact decimal data, preserve the printed digits during conversion.
For example, a justified mean of 0.1 W over three seconds gives 0.3 J.

```python
from decimal import Decimal
from fractions import Fraction

start_ns, end_ns = 0, 3_000_000_000
joules = Fraction(Decimal("0.1")) * Fraction(end_ns - start_ns, 1_000_000_000)
assert joules == Fraction(3, 10)
```

With floats, three budgets of exactly `0.1` J sum to slightly more than
a total rise of exactly `0.3` J. Even that difference rules out the
model. Compute bounds exactly or round them outward. Account separately
for uncertainty in the physical value.

## Reading the result

`readings` and `budgets` retain the inputs. For any possible explanation,
the counter increment in each gap equals the declared joules in that
gap plus some nonnegative extra joules.

- **Check `under` first.** It lists spans where the largest possible
  rise falls short of the declared minima. One such span rules out every
  explanation, even with extra work. Both `minimum` and `maximum` are
  then `None`. Any `over` spans only diagnose conflicting limits.
  Check for lag or a shifted work record. Never report an excess or
  subtract the shortfalls in this case.
- `over` lists spans where the smallest possible rise is larger than
  the sum of the declared maxima. Each amount is the difference.
- Within a list the spans have disjoint interiors. Adjacent spans can
  share a reading. The lists give enough evidence for the bounds. Other
  overlapping spans can also disagree.
- If `under` is empty, `minimum` and `maximum` each expose one possible
  `counter_j` sequence, one `declared_j` sequence and their total
  difference `extra_j`. With no forced excess the minimum is zero.
  For example, a 1 J rise with a budget of 0 to 1 J leaves room for up
  to 1 J of unexplained work. A cause could be a fan or battery charging.
- If even a nondecreasing counter is impossible, the inputs raise
  `ValueError`. A later high below any earlier low is sufficient.

Use the result records returned by `audit_counter_budget`. Constructing
a `CounterAudit` by hand skips the calculation and cannot verify bounds.

Audit each meter separately when possible. Summing the meters can let
unused room on one machine conceal a discrepancy on another. If a job
could use its budget anywhere across several gaps, combine those gaps
first or provide valid bounds on each. The calculation allows every
combination inside the supplied limits. Correlated errors or a shared
rate across all gaps can narrow the true feasible range.

## Why the bounds are attainable

Start at the first high reading. In each gap, add at most the budget
ceiling and stop at the next high. If that falls below the next low,
supply exactly the missing energy to reach it. Since the last time a
high bound limited the rise, the cumulative amount supplied this way
equals the current low minus that earlier high and the intervening
ceilings. Extend the same span when another payment is forced before
the next limiting high. A reading with equal low and high always
starts a fresh span. For a feasible model the disjoint spans certify
a lower bound on the total extra joules.

Apply the same scan with reading intervals `[-high, -low]` and
negated budget minima as ceilings. A forced payment in this direction
is a shortfall. Otherwise, every earlier low plus all minima through a
later reading fits under that later high. The first scan's path is also
at least that large, since each finite ceiling covers its minimum.

Go backward through that path. Lower an earlier reading only as far as
needed to meet the next minimum. The condition above keeps each adjusted
reading at or above its low. A gap whose left endpoint drops now has exactly
its minimum increment. When only its right endpoint drops, the increment
shrinks. Neither change can increase the required excess. Assign the
smaller of the increment and the ceiling to declared work in every
gap. The result attains the span lower bound.

For the other extreme, start at the first low, increase by each minimum
or as needed to reach the next low, then raise the last reading to its
high. Assign the minima to work. No greater increment or lower total
declaration is possible. The two scans and reconstruction take a linear
number of arithmetic operations and store a linear number of values.
Their size depends on the inputs. Sums of fractions with unrelated
denominators can grow large.
