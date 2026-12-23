# What can one power average tell us about two phases?

A device reports an average of 42.5 watts over 130 milliseconds. That
fixes the total energy at 5.525 joules. Two operations share the record
equally in time. How many joules belong to the first?

If the device drew 42.5 W throughout, each gets 2.7625 J. If it drew
85 W for the first half and zero for the second, the first gets all
5.525 J. Reversing those halves gives it zero. All three histories
produce the same reading. A more precise timestamp would leave this
ambiguity intact.

## Run the example

From the repository root, run this Python snippet. It uses invented
records and the standard library. The first and last records put the
shared one in context. All times are seconds on one clock.

```python
from joulewise.bundle_read import TracePoint
from joulewise.phase_resolution import audit_split

# Each record ends at the timestamp in the first argument.
records = [
    TracePoint(0.20, 20.0, 0.00, 0.20),
    TracePoint(0.33, 42.5, 0.20, 0.33),
    TracePoint(0.50, 25.0, 0.33, 0.50),
]
result = audit_split(records, split_s=0.265, earliest_s=0.220, latest_s=0.310)
print(f"Assigned  {result.assigned_before_j:.4f} J + "
      f"{result.assigned_after_j:.4f} J = {result.total_j:.4f} J")
for name, change in (
    ("Move the split", result.timing_only),
    ("Vary the power", result.within_record_only),
    ("Allow both", result.joint),
    ("Limit variation to 50% at the fixed split", result.fixed_with_relative_limit(0.5)),
    ("Move the split with the same 50% limit", result.joint_with_relative_limit(0.5)),
):
    print(f"{name}  {change.low_j:+.5f} to {change.high_j:+.5f} J")
```

The proportional assignment gives **6.7625 J before** and **7.0125 J after**
the split. The block always contains **13.775 J**. A positive change adds
to the earlier side and takes exactly as much from the later side.

| What can vary? | Change to the earlier side | Possible earlier energy |
|---|---:|---:|
| Split time alone, from 0.220 to 0.310 s | −1.9125 to +1.9125 J | 4.8500 to 8.6750 J |
| Power inside the record, split fixed | −2.7625 to +2.7625 J | 4.0000 to 9.5250 J |
| Both | −2.7625 to +2.7625 J | 4.0000 to 9.5250 J |
| Power within 50% of the mean, split fixed | −1.38125 to +1.38125 J | 5.38125 to 8.14375 J |
| Power within 50% of the mean, split can move | −2.3375 to +2.3375 J | 4.4250 to 9.1000 J |

**Would the first operation stay within a 9 J budget?** Moving the
timestamp alone keeps it under budget. So does allowing power to vary
by 50% while holding the timestamp fixed. Allow both together and the
first operation could use **9.1 J**. At the latest split, the last
20 milliseconds of the middle record could draw 21.25 W, leaving just
0.425 J after the split in that record. The other 5.1 J, plus the first
record's 4 J, fall before it.

The 50% limit is an **additional assumption**. The records alone supply
no such limit. In particular, the largest average in a trace cannot
establish a peak power.

## How the ranges work

- **Move the split.** Hold each record at its mean power. Multiply watts by
  the seconds swept in each record and add the contributions. Moving
  across a join can give different changes in the two directions.
- **Vary the power.** Assume nonnegative instantaneous power and exact
  record means. A record cut by the split can contribute anywhere from
  zero to its full energy to the earlier side. A split exactly between
  records cuts neither, so this contribution to uncertainty vanishes.
- **Allow both.** With nonnegative power, cumulative energy can only
  increase or stay flat. For the minimum, count only records completed
  by the earliest split. For the maximum, count all records that have
  started strictly before the latest split. The two extremes use the
  same record totals. Adding the two separate maxima would double count
  energy in this example. Across a join the sum can also be too small.
  Imagine a one-second record at 100 W ending exactly at the split.
  Moving 0.01 seconds earlier transfers 1 J under constant power.
  Without a peak limit the last 0.01 seconds could hold all 100 J.
- **Try a limit at the fixed split.** A fraction `r` permits instantaneous
  power between `max(0, 1 − r)` and `1 + r` times the record mean. If
  the two assigned pieces of the cut record are L and R joules, both
  pieces must accommodate the transfer, so at most `r × min(L, R)` can
  move. Each direction is also limited by what its donor holds. A
  constant power on each piece can attain either endpoint.
- **Move the split with a power limit.** Start with the timing-only
  changes. For the minimum, apply the transfer rule to the record cut
  by the earliest split. For the maximum, use the latest split. At an
  exact join there is no extra transfer. In the example the latest split
  leaves 0.85 J at constant power in the last 20 milliseconds. Half of
  that can move, giving a total increase of 1.9125 + 0.425 = 2.3375 J.
  Using the allowance from the original split would overstate the range.

## Use the diagnostic with other records

Pass whole, consecutive interval averages in time order. On an already
validated trace, use the relevant complete records from
`BundleReader.summed_curve()`. Use gross power in watts and a common
time origin for the record starts, ends, timestamps and split limits.
Each timestamp must equal its record end. The records must cover the
time from the earliest to the latest possible split. An omitted limit
defaults to the specified split. Point samples, negative means, gaps
and overlaps raise `ValueError`.

Use finite numbers that a Python float can represent. The calculation
rejects overflowing totals and positive energy products too small for
normal floating-point precision, including subnormal transfers. Returned
values are rounded to floating-point precision. Allow for rounding when
comparing them to a threshold.

**Check how the clock values were made.** A valid bundle can still
contain tiny gaps or overlaps. Computing a start by subtracting a
duration from a large end time can miss the preceding end by one
floating-point step. The error message gives the record index (starting
at zero), both times and the size of the discrepancy. Keep a count of
refusals. Use the original timing evidence to investigate them. A small
discrepancy alone cannot establish continuity. The diagnostic neither
fills gaps nor changes timestamps.

When the intended split is an observed join, reuse the recorded end
directly. For example, `0.1 + 0.2` lands just inside a record starting
at `0.3`. With no peak limit, even that tiny slice could contain all
the energy of the record. For new data with independently established
continuity, compute each shared edge once from the original clock ticks
relative to a common origin. Converting an already rounded timestamp to
relative seconds cannot recover lost precision.

The two assigned energies cover **only the supplied block**, from its
first start to its last end. For a local check, leave contributions from
other records fixed. If a cut record also crosses an outer operation
boundary, its full energy could belong to a third period. A two-way
transfer alone cannot represent that situation. Keep the affected
observation separate and report how many records were usable.

Each result gives signed changes in `low_j` and `high_j`. Use
`max_abs_j` for the larger magnitude. These are compatible allocations
under stated assumptions. They give no probability of an error and no
estimate of sensor accuracy. The caller supplies any timing limits.
The [implementation](../../joulewise/phase_resolution.py) and
[synthetic tests](../../tests/test_phase_resolution.py) are separate from
the code that calculates published measurements. The existing
[fixed-window check](../../scripts/paper/partial_record_enclosure.py)
handles authenticated study bundles. This example isolates one shared
split and lets you vary its time. Neither example output nor a refusal
changes how a study admits runs or decides whether a difference is resolved.
