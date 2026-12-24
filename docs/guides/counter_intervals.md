# Checking one counter interval

Use `joulewise.counter_intervals.compare` for **one pair of shared measurement
boundaries**. Pass one channel per name. Call it separately for distinct
intervals. The caller must establish simultaneity. The function reads no
files, infers no alignment and never changes readings.

For example, a synthetic falling counter alone permits two explanations.
A second channel restricts the common duration to 2,000 ns.

```python
from fractions import Fraction
from joulewise.counter_intervals import Bounds, Channel, compare

elapsed = Bounds(500, 3000)
fall = Channel(before_uj=9, after_uj=3, power_w=2, rollover_uj=10)
single = compare({"fall": fall}, elapsed, clock="integer")
assert single.verdict == "ambiguous"
assert single.common.energy_ns.witness == 2000
assert single.common.offset_ns.witness == 750
assert single.common.overlap_ns is None

anchor = Channel(0, 5, Fraction(5, 2))
joint = compare({"fall": fall, "anchor": anchor}, elapsed, clock="integer")
assert joint.verdict == "energy_only"
assert joint.common.energy_ns.witness == 2000
assert joint.common.offset_ns is None
```

## Inputs

- Supply exact nonnegative built-in integer counters in µJ. The optional
  `rollover_uj` is a positive built-in integer per channel. A fall requires a
  declared amount to test either recipe. No amount is assumed or estimated.
  A sensitivity check may intentionally put a reading at or above this
  amount. The result flags those names under `out_of_range`. For a
  particular `Channel`, `within_rollover` reports whether both readings
  are in [0, M), or `None` when M was omitted.
- Supply a scalar or `Bounds(low, high)` for watts and elapsed ns. Endpoints
  are included unless `low_closed=False` or `high_closed=False`. A scalar is
  an exact singleton. Use `None` for a missing power value. Zero is data.
  Watts must be nonnegative and every admitted duration must be positive.
  For example, `Bounds(0, 90, low_closed=False)` excludes zero.
- Endpoint values may be finite built-in integers, floats, `Decimal` or
  `Fraction`. Floats retain their exact binary value. Use `Decimal` for
  decimal text. Absolute decimal exponents above 10,000 are rejected by the
  shared numeric validator. Booleans, unbounded or empty intervals and
  malformed values raise `ValueError`. The exponent guard also applies to
  zero. Large exact integers can exceed Python's digit limit during decimal
  display, including in a result's `repr`. Use the numeric fields directly.
- Choose `clock="integer"` for whole nanoseconds or `clock="rational"` to
  allow fractions of a nanosecond. Encode any known timing or power
  uncertainty in the supplied bounds. There is no extra tolerance. A
  `Bounds` value on its own carries neither units nor clock mode. Read
  the field name and the comparison's `clock` together.

## Arithmetic and scope

Let `D = after_uj - before_uj` and `t` be elapsed ns. For `D >= 0`, both
recipes use `1000 D / t` watts. For `D < 0`, test one declared amount `M`.

| Window | Formula for a fall | Meaning |
| --- | --- | --- |
| `energy_ns` | `1000 (D + M) / t` | Add µJ before dividing. |
| `offset_ns` | `1000 D / t + M` | Add the same number after converting to watts. This is a units diagnostic only. |

The solver intersects exact inequalities. For a power band from L to H
and prediction `a/t + b`, positive time gives `(L - b)t <= a` and
`(b - H)t <= -a`. Strict endpoints give strict inequalities. A zero
coefficient gives a constant check. Integer mode retains just the admitted
whole ticks. Each recipe must work at one time for **all** channels.

Inspect `verdict` before using `common`. The result retains the
`supplied_elapsed_ns` bounds. Its `elapsed_ns` restricts them to the
chosen clock. Integer mode rounds the bounds inward to include only
admitted whole ticks and returns `None` if none exist. Each nonempty
window has a `witness` in ns. It uses the low end when included and
otherwise the midpoint. This is one feasible value without a likelihood
or accuracy ranking. Use the joint witness for a joint claim.

| Verdict | Interpretation |
| --- | --- |
| `no_time` | There is no whole tick inside the given time bounds in integer mode. |
| `incomplete` | A required reading or rollover amount is missing. The full comparison is unavailable. |
| `inconsistent` | Neither recipe admits one common duration. |
| `ordinary` | All differences are nonnegative and a common duration exists. |
| `energy_only`, `offset_only` | Only that recipe admits a common duration. |
| `ambiguous` | At least one counter fell and each recipe has a feasible duration. |

For ambiguity, `common.overlap_ns` contains times feasible for both
recipes. They can fit at different times with no overlap. A wide power
band can also admit unequal predictions at one time. With a positive M,
the predictions for a fall coincide exactly at 1,000 ns.

Each entry of `channels` includes its original `channel`, difference
`delta_uj`, `missing` fields and individual `windows`. The comparison,
channel results and windows are output records. Obtain them from
`compare` after validating the inputs. `tested` intersects the usable subset, or is `None` if that subset
is empty. If any channel is incomplete, `common` is `None`. A tested
recipe with no feasible time has a `None` window. A contradiction in the
known channels remains visible through `tested` even on an incomplete
row. An empty integer clock takes precedence in the verdict, even with
missing fields.

## Why a positive difference can still hide a wrap

For a modulo counter, check the actual range M and independently establish
that the true increase is **strictly less than M** over the interval. For
example, a justified power upper bound times the longest allowed duration,
in consistent units, can provide that check. Both readings must be in
[0, M) with no reset. These are assumptions about the source. The equations
alone cannot establish them.

Suppose two counters each wrap once in 2,000 ns. With M = 10 µJ a change
from 9 to 3 can consume 4 µJ at 2 W. A change from 2 to 8 can consume
16 µJ at 8 W and look like an ordinary increase of 6 µJ. All four readings
are in range. The second increase exceeds M, violating the condition above.

```python
from joulewise.counter_intervals import Bounds, Channel, compare

inputs = {"fall": Channel(9, 3, 2, 10), "rise": Channel(2, 8, 8, 10)}
check = compare(inputs, Bounds(500, 3000), clock="integer")
assert check.out_of_range == ()
assert check.verdict == "offset_only"
assert check.common.offset_ns.witness == 750
```

That result is correct for the two tested equations. It would mislead
anyone treating it as proof of a units bug. This check cannot verify a
modulus, identify a particular exporter, diagnose resets, establish elapsed
time or validate physical power. Never use the offset formula to repair data.
