# How well does the meter follow a reference?

Imagine a load alternating between 10 W and 30 W every 100 ms. The meter
shows the same two power levels in the opposite order. Over two seconds
both instruments give 40 J. They even agree on power variance at each
scale. Yet every 100 ms window is off by 20 W, or 2 J. A power budget for
one phase of a request could be wrong even if the total is right.

| Aligned windows | Mean power | Variance on each instrument | Largest absolute difference | Mean squared difference |
|---|---:|---:|---:|---:|
| Twenty 100 ms windows | 20 W | 100 W² | 20 W | 400 W² |
| Two 1 s windows | 20 W | 0 W² | 0 W | 0 W² |

## Reproduce the example

Run this from the repository root. The two invented instruments report
averages over 100 ms and 50 ms respectively. The second takes two readings
at each level. All times are in integer nanoseconds on the same clock.

```python
from joulewise.power_reference import PowerInterval, compare_power_windows

def intervals(watts, width):
    return [PowerInterval(i * width, (i + 1) * width, w)
            for i, w in enumerate(watts)]

meter = intervals([30, 10] * 10, 100_000_000)
reference = intervals([10, 10, 30, 30] * 10, 50_000_000)
for width, count in [(100_000_000, 20), (1_000_000_000, 2)]:
    report = compare_power_windows(
        meter=meter, reference=reference, start_ns=0, window_ns=width, windows=count,
    )
    worst = report.worst_window
    print(width, report.meter_j, report.reference_j, report.variance_ratio,
          report.mean_squared_difference_w2, worst.start_ns, worst.difference_j)
```

Expected output, in order of window width, two energies, variance ratio,
mean squared difference, first worst start time and signed energy difference
in that window.

```text
100000000 40 40 1 400 0 2
1000000000 40 40 None 0 0 0
```

## What the diagnostic compares

Each `PowerInterval` gives a start, an excluded end and a mean power in
watts. Both streams must cover the entire requested span once, in order,
with at least two windows. The [comparison](../../joulewise/power_reference.py)
multiplies each native mean by its duration and divides the accumulated
energy by the comparison window's duration. Native intervals can differ
inside a window. At each window edge both streams must have a boundary.

Missing, extra, out-of-order or overlapping intervals fail the comparison.
An interval crossing an edge by even one nanosecond also fails. Its mean
cannot tell us how to divide the energy across that edge. Keep the original
times. Never round them to make the comparison work. When studying a
shorter span, select only complete intervals at predeclared edges and
account for time outside the span separately.

### Reading the report

All differences use **meter minus reference**. Check the window count,
width and start time together with these four questions.

| Question | Report fields | What to watch for |
|---|---|---|
| Do the totals agree? | `meter_j`, `reference_j`, `energy_difference_j`, `energy_fraction` | Opposite differences can cancel. The fraction uses total reference joules. |
| Which windows differ most? | `lowest`, `highest`, `worst_window` | These give the smallest signed, largest signed and largest absolute difference. The first window wins ties. Each row includes joules, watts and a signed `relative_difference` against that window's reference. |
| How large are the swings? | `meter_variance_w2`, `reference_variance_w2`, `variance_difference_w2`, `variance_ratio` | These are population variances of the window means around each instrument's own mean. The ratio divides meter variance by reference variance. Two opposite swings can give a ratio of one. |
| Do paired windows agree? | `mean_difference_w`, `paired_difference_variance_w2`, `mean_squared_difference_w2` | The last value equals the square of the first plus the second. A constant 2 W offset contributes 4 W² to this average and zero to the variance of paired differences. |

A zero denominator gives `None`. Near zero, inspect absolute differences
and both denominators before interpreting ratios. A tiny positive
reference variance can produce an arbitrarily large ratio.

### Preserving the supplied numbers

Use built-in integers for times and counts. Power can be an `int`,
`float`, `Decimal` or `Fraction` of finite, nonnegative value. Negative
readings, even small ones at idle, fall outside this model. Clipping them
to zero could bias the comparison. Reuse lists or supply fresh iterators
for each scale. The two streams cannot share a single iterator.

The stored decimal exponent must be between −10,000 and 10,000 inclusive.
This bounds the expansion of short literals when converting to fractions.
Choose input sizes responsibly. Very long coefficients or unrelated large
denominators can still make exact arithmetic expensive.

Results are exact fractions of the supplied numbers. Use `Decimal("0.1")`
from the original text of a decimal log. Consider a reference averaging
0.1 W and 0.2 W for equal times, then reading 0.15 W for a whole window.
In decimal both means are 0.15 W. With binary float inputs the reference
variance is 2⁻¹¹⁴ W². Converting the floats later cannot recover the original
precision. The calculation applies no tolerance.

## What stays hidden

Changes inside a window can cancel. Imagine six half-second meter readings
of 30, 50, 50, 30, 30 and 50 W against a steady 40 W. Every one-second
window starting at a whole second agrees exactly. Start at half a second
and the two complete windows differ by **+10 J and −10 J**. Set the
widths and offsets before inspecting the data. A second view of the same
trace adds no independent replication.

The grid check cannot establish real clock alignment. For example, suppose
both devices average uniformly over a duration T, their relative shift
is at most d, and the underlying power stays within a range of width R
at all times. Only a fraction of at most min(1, d/T) of each window can
differ in coverage. The difference in true means due to that shift is at
most R × min(1, d/T). With a 40 W range and a 2 ms shift this gives 0.8 W
at 100 ms and 0.08 W at one second. Bounds for independent edge movements,
filtering and uncertain instantaneous power need separate evidence.

## What it would take to use this on a bench

Compare simultaneous measurements of **the same input**. A reference at
the wall includes adapter loss. A processor counter covers only part of
the load. Neither directly validates a DC input meter. Account for probe
placement, cabling, common sources of error and the effect of inserting
another instrument. A discrepancy could come from either channel.

Establish each device's averaging intervals, response and clock uncertainty
independently. The current KM003C recordings lack established averaging
intervals. They cannot be used here, even when the
[recording has no gaps](one_meter.md). Use a separately characterized
reference with an uncertainty budget for the loads and time scales under
test. Freeze corrections on different data. Repeat across power levels,
transitions at different offsets and independent setups. Include failed
comparisons in the study's coverage count.

The time scales here are illustrative. This offline calculation does
not qualify a sensor or assign a pass mark. It changes no study or
admission decision. To examine two disjoint loads together, use the
[simultaneous power calculation](power_variance.md).
