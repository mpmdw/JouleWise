# Do the reported energy figures agree?

Suppose a benchmark reports 5 kJ for an inference batch, plus 0.5000 J per
output token and 85.714 J per response. It records 9,600 output tokens and
64 responses. If the energy was rounded to the nearest kilojoule, either
ratio could fit the displayed total on its own. Together the two ratios
require different totals.

Use [the consistency check](../../joulewise/energy_consistency.py) to
find the rows that disagree, or produce one set of values satisfying
all the comparable rows. It works with a single record supplied by the
caller. It does not read a log or alter a result.

## A reproducible example

The intervals below assume rounding to nearest with either tie accepted.
The numbers and workload are invented.

```python
from decimal import Decimal
from fractions import Fraction

from joulewise.energy_consistency import Count, Reported, check_energy_consistency

scope = "batch 12, GPU 0, request window, gross joules pooled"
record = dict(
    scope=scope,
    energy_j=Reported(4500, 5500, scope),
    j_per_token=Reported(Decimal("0.49995"), Decimal("0.50005"), scope),
    tokens=Count(9600, scope),
    j_per_response=Reported(Decimal("85.7135"), Decimal("85.7145"), scope),
    responses=Count(64, scope),
)
bad = check_energy_consistency(**record)
assert bad.status == "incompatible"
assert bad.conflict == ("responses", "tokens")
rows = dict(bad.rows)
assert rows["responses"].low_j == Fraction("5485.664")
assert rows["tokens"].high_j == Fraction("4800.48")

record["j_per_response"] = Reported(Decimal("74.9995"), Decimal("75.0005"), scope)
fit = check_energy_consistency(**record)
assert fit.status == "compatible"
assert fit.skipped == (("power", "missing"),)
assert fit.feasible.low_j == Fraction("4799.968")
assert fit.feasible.high_j == Fraction("4800.032")
assert fit.witness.energy_j == 64 * fit.witness.j_per_response
assert fit.witness.energy_j == 9600 * fit.witness.j_per_token
```

The first comparison identifies a **685.184 J gap**. The per-response row
requires at least 5,485.664 J. The per-token row allows at most 4,800.480 J.
A more precise reading of the total cannot reconcile them. After correcting
one figure, the check returns the narrow interval of totals that fit.
The witness uses its upper end. It is one solution among potentially many.

## What to supply

Declare one scope for the check and a label on each field. A matching label
means the same runs, equipment, electrical boundary, time window, treatment
of idle energy and way of pooling observations. Use `None` for an unknown
label. `None` never matches, even against `None`. Other labels must be
nonblank strings and match exactly, including case and whitespace.
The function cannot verify the declaration.
An inspector who only has a ratio and a different record's count should
leave the missing count out.

| Row | Required inputs | Required interpretation |
|---|---|---|
| Energy | `energy_j` | Total joules over the declared span |
| Power | `mean_w`, `elapsed_s` | Time-weighted watts over exactly that many seconds |
| Tokens | `j_per_token`, `tokens` | Total joules divided by the exact number of output tokens |
| Responses | `j_per_response`, `responses` | Total joules divided by the exact number of responses |

- Convert units before calling. Convert the rounding allowance too. For
  example, 1.33 Wh rounded to the nearest 0.01 Wh allows 4,770 to 4,806 J.
  Use the producer's known formatting and arithmetic rules. A JSON number
  can lose trailing zeros. A displayed zero might denote missing telemetry.
- Bound every reported quantity with an inclusive interval of possible
  values. Use `Decimal` or `Fraction` to preserve decimals. A float
  represents its exact binary value. For example, treating a printed
  approximation to 4,800/27 as exact can create an artificial conflict.
  If the uncertainty is unknown, omit the field.
- Counts are exact nonnegative integers. Omit rounded counts. A window
  can consume energy with no completed work. A zero count leaves its
  per-unit ratio undefined and skips that row, even if the ratio reads zero.
- An unweighted average over uneven polls can differ from a time average.
  A mean of per-run ratios can differ from a pooled ratio. For example,
  10 J for one response and 90 J for three responses yield a mean of
  20 J per response across runs and a pooled value of 25 J per response.

### When time displays as zero

**A supplied duration must allow a positive value.** A time-weighted
mean divides energy by elapsed time. An exact `[0, 0]` s interval gives
no valid window and raises `ValueError`, even if power is absent or the
labels differ. Omit unknown or missing times.

If `0.00 s` means rounding to the nearest hundredth, supply
`Reported(0, Decimal("0.005"), scope)` to allow either tie rule.
At exactly 40 W, the possible energies are greater than zero and at
most 0.2 J. Zero joules becomes attainable if the power band includes
zero. Any positive time in the declared range is allowed. Supply a
positive lower bound if the clock or workload justifies one.

## How to read the answer

**Inspect `skipped` even when the answer is `compatible`.** In the example
above, the total and both ratios agree after the correction. No power
comparison took place. `rows` retains each usable row and its joule range,
even if only one row is usable. The upper end is included. Check
`includes_low` for the lower end.

The checker validates every supplied field before considering skips.
Use finite nonnegative `int`, `float`, `Fraction` or `Decimal` endpoints
in increasing or equal order. Decimal exponents must be between −10,000
and 10,000 inclusive. Counts require `int`. Booleans and subclasses are
rejected. Malformed values raise `ValueError` even on unused rows.

Each unused row gets the first applicable reason in this order.

1. `missing` means no input for the row. `incomplete` means only one of
   two required inputs is present.
2. `scope` means an unknown or differing label.
3. `zero denominator` means an exact count of zero.

| Status | Meaning |
|---|---|
| `insufficient` | Fewer than two rows were comparable. `feasible`, `witness` and `conflict` are all `None`. |
| `incompatible` | The row demanding the most joules and the one permitting the fewest cannot both hold. `conflict` names them in that order. |
| `compatible` | `feasible` is the intersection of all used ranges. `witness` gives values that realize one total. Unused rate and duration fields stay empty. |

The checker reports one conflicting pair. For equal lower bounds, an
open endpoint is tighter. Other ties favor the first row in the order
`energy`, `power`, `tokens`, `responses`. Inspect all of `rows` for other
conflicts.

Multiplication of independent nonnegative intervals gives every value
between the endpoint products, subject to positive denominators. All four
rows share one unknown total. A feasible total at the smallest upper end
therefore suffices. For the power row, choose the largest duration that
keeps the implied power at or above its minimum. Dividing the total by
that duration yields a power inside the declared range. Each other rate
follows by division by its known count. This witness illustrates a fit.
It does not estimate the actual energy, power or duration.

## What agreement leaves open

A conflict means at least one number, label, definition or uncertainty
allowance needs investigation. Agreement proves only arithmetic compatibility
of the used rows. A shared gain error, a missing run, ratios computed
from the same total or a wrong count used consistently can all pass.
Pooling may cancel opposite errors. Check individual runs when available.
Retain the numerator, the counted work, the units and the aggregation rule.
An independently recorded request count can provide a stronger check.

The check assumes the bands can vary independently. A closed rounding
band may admit an endpoint the producer excludes. Additional constraints
such as rates sharing the same rounded time, component sums or unknown
integer counts require separate checks. Sensor accuracy requires physical
comparison evidence. A conflict cannot identify the faulty field, an actor
or intent.
