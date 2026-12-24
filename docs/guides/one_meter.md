# What can one USB-C meter tell us about two machines?

Use the same meter on each machine for a first comparison. Keep each
workload, schedule and measurement boundary fixed across repeats. One
channel can tell us about **one input at a time**. It cannot say whether
the two machines peaked together. Sometimes even the most unfavorable
timing cannot change a decision. Check that before adding hardware.

## First check the reader

The KM003C [reader](../../scripts/km003c_monitor.py) requests one reply per
poll. A [reply](../../joulewise/external/km003c_usb.py) holds at most 63
samples. At the default 50 samples/s and 200 ms, about 10 readings arrive
per poll. Changing only the rate to 1,000 samples/s would generate about
200 per poll. Even perfect replies could retrieve only 315 per second.

Run this from the repository root. It reads an existing parser test file.
It never opens a USB device.

```python
from pathlib import Path
from joulewise.external import km003c_parse
from joulewise.external.km003c_transport import audit_transport, poll_margin

print(poll_margin(1000, 0.2))  # -137 slots per poll
print(poll_margin(1000, 0.04))  # 23 slots per poll
path = Path("tests/fixtures/km003c/redelivery1000_slice.jsonl")
report = audit_transport(km003c_parse.parse(path))
print(report["kept"], report["duplicates"], report["full_replies"])
print(report["cautions"])
```

This [short recording](../../tests/fixtures/km003c/provenance.json) has
1,200 retained readings, 27 repeats and one full reply. There are no
interior gaps in the retained counters. The slice has no trailer. It
cannot establish sustained operation at this rate or coverage at the edges.

The [transport diagnostic](../../joulewise/external/km003c_transport.py)
compares the configured rate and actual reply spacing against capacity.
The mean and longest gaps use host receipt times, including empty replies.
A single long gap may be followed by catch-up. A full reply can contain
repeats. Neither by itself proves that a sample was lost. A negative
margin cannot be sustained indefinitely at the specified cadence.
A zero margin leaves no room for jitter or repeats.

Inspect the clock fit separately. The parser falls back to all available
points when fewer than 20 usable fast, uncapped observations remain.
An [invented backlog](../../tests/external/test_km003c_transport.py)
returns 63 consecutive readings per poll at 200 ms spacing. A line fits
the replies perfectly and the counters have no gaps, yet the fit stretches
1.259 seconds of nominal device time to about 3.997 seconds. This
illustrates one possible queue behavior. The meter's actual overflow
policy is unknown. The diagnostic flags the fallback. If you independently
know the allowable relative clock error, pass it as `max_abs_rate_ppm`.
The default reports the rate without applying a tolerance.

These checks supplement the parser's existing flags. They do not certify
timing or change collection, fitting, admission or published results.
A sample every millisecond does not establish a millisecond of averaging.
Do **not** feed these raw readings to the next example as window means.

## Did the recording cover the requested interval?

A recording can have perfect counters and still end early. Suppose a
50/s meter records 30 W for the first ten seconds of a 20-second window
and then stops. The [parser's sample mean](../../joulewise/external/km003c_parse.py)
times 20 seconds gives 600 J. If the load then dropped to zero the actual
total would be 300 J. If it rose to 80 W the total would be 1,100 J.
The first 500 readings are identical in both cases.

Check the target **and its baseline** on the raw monotonic clock. This
[offline diagnostic](../../joulewise/external/km003c_windows.py) also
accepts overlapping windows. This example compares two different start
times for a 20-second interval on the same test recording.

```python
from joulewise.external import km003c_parse
from joulewise.external.km003c_windows import audit_windows

s = km003c_parse.parse("tests/fixtures/km003c/repo_live_50sps.jsonl")
starts = [s.header["start_raw_ns"], s.host_ns[0]]
for r in audit_windows(s, [(t, t + 20_000_000_000) for t in starts]):
    print(r["samples"], r["expected_slots"], r["leading_missing"],
          r["battery_pairs"], r["cautions"])
```

The window starting at the recorder's declared start contains 999 of
1,000 expected timestamps. The first sample arrives on the fitted grid
21.728 ms after that start, leaving one predicted position uncovered.
Starting at the first fitted sample gives 1,000 of 1,000. This depends
on the clock fit and does not establish a lost USB packet. Choose the
origin before comparing runs. Moving it changes the question.

- Each slot is a predicted timestamp, using the device step and the
  parser's rounded fit. The grid extends before the first sample and
  after the last. The start is included and the stop excluded. Without a
  fit or with irregular off-grid counters, the calculation raises a
  `ValueError`. It also requires a fitted spacing of at least 32,768 ns
  to keep adjacent positions distinguishable across the signed 64-bit
  clock range. The shortest nominal period is 1,000,000 ns. This is
  a numerical safeguard. Check the transport report separately.
- `missing_slots` counts expected positions without a reading. When the
  interval contains no samples the three location counts are undefined
  (`None`), even when the interval is shorter than a sample period.
  `max_sample_gap_ns` includes the distance from either edge to the nearest
  sample inside the window. An empty window has a gap of its full width.
- `battery_pairs` counts polls with finite current and positive finite
  voltage. Zero current is a reading. `battery_unread` means no usable
  pair and `battery_partial` means only some polls have a pair. Inspect
  `max_battery_gap_ns` even when every poll has a pair. Polls can be sparse
  or repeat a single gauge update. The parser can return a meter-only
  energy difference when `battery_term_available` is false.
- Timing coverage does not establish sensor accuracy, continuous physical
  coverage, a battery correction or a host profile. A laptop using a
  different adapter needs its own evidence for voltage and gain limits.
  The diagnostic produces no energy estimates or admission decisions.

## Would a reference show the same changes in power?

After establishing the averaging intervals on both channels, compare
the readings over [the same complete windows](power_reference.md).
Two channels can agree on total energy and variance while placing
every high reading in a different window. Identical timestamps
alone cannot establish agreement. The current raw KM003C
timestamps do not tell us when each average began or ended.

## How much does unknown timing matter?

Imagine two disjoint loads. For each, we know the same number of
complete 50 ms window means. We know nothing about their pairing.
Use invented values to try two placements.

```python
from joulewise.power_variance import bound_unpaired_power

for name, watts in [("A", [60, 20] * 4), ("B", [50] * 4 + [30] * 4)]:
    r = bound_unpaired_power(watts, watts, window_ns=50_000_000, threshold_w=110)
    print(name, r.energy_j, tuple(map(float, r.variance_w2)),
          tuple(map(float, r.peak_mean_w)), r.windows_over)
```

| Placement | Energy | Variance of sums | Largest window mean | Windows strictly above 110 W |
|---|---:|---:|---:|---:|
| A | 32 J | 0 to 1,600 W² | 80 to 120 W | 0 to 4 of 8 |
| B | 32 J | 0 to 400 W² | 80 to 100 W | 0 of 8 |

B meets the example limit for every pairing. A could exceed it for
200 ms in total, or never. The variance ranges overlap, so this example
cannot choose the steadier placement. The [simultaneous example](power_variance.md)
shows what knowing the pairing adds and how a longer averaging interval
can reverse the ranking.

### Why these endpoints are attainable

The [calculation](../../joulewise/power_variance.py) sorts both lists.
The mean of the sum is fixed. To maximize variance, maximize the sum of
pairwise products. For two values on each side, matching larger with
larger instead of smaller increases that sum by the product of the two
nonnegative differences. Repeated exchanges give equal ranks for the
maximum and opposite ranks for the minimum. The same exchange toward
opposite ranks cannot raise the largest sum. Equal ranks put the two
largest values together.

Threshold counts need their own calculation. Try the smallest remaining
value on the left with the largest on the right. If even this misses the
threshold, that left value cannot score a hit. Otherwise take the hit.
Swapping that partner away from a larger left value cannot cost a hit
overall. Reverse the roles of large and small and count sums **at or
below** the threshold to get the smallest possible number of hits.
With both lists equal to 0, 1, 2 W and a strict 2 W threshold, equal ranks
give one hit. Pairing 1 with 2 twice gives two hits.

### What if each reading has an error allowance?

Use [ranges for the individual means](power_ranges.md) when a defensible
lower and upper value are available for every window. In a worked
example, a change of 0.05 W in each allowance is enough to leave two
placements in either order. Moving a meter also changes which run you
observe. Neither calculation guarantees a repeated workload.

### Conditions on every interpretation

- Each input is a finite list of nonnegative integer or floating-point
  watts. Lists must have equal length, at least two entries. The caller
  attests that every mean spans the same positive integer `window_ns`
  in nanoseconds. The function has no timestamps to verify this. It
  cannot handle missing windows, point samples or unequal durations.
- The bounds are exact for the supplied values over all permutations.
  Results use Python fractions, including the exact binary values of
  float inputs. Each endpoint has a witness. Intermediate values may
  be impossible and different endpoints may require different pairings.
  The threshold applies to the window mean, never the instantaneous peak.
- These are conditional ranges. Moving a meter between runs does not prove
  that either distribution would recur during a joint run. Scheduling,
  backpressure, temperature, battery state, measurement error and changes
  in bin origin can all change the lists. Assess those separately.
  If the distributions fail to repeat, withdraw the comparison.
- For total wall power, one suitable common upstream instrument can
  observe both adapters and any included switch directly. Its boundary
  includes conversion losses. For coincidence at the two USB-C inputs,
  use independently validated, synchronized channels. The current reader
  [selects by vendor and product](../../joulewise/external/km003c_usb.py),
  with no selector for two identical devices on one host.
