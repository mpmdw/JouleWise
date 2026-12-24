# How much power variance comes from changing the allocation?

**23 December 2026 · Tier 1 · Offline arithmetic**

In a [six-second example](../guides/power_stages.md), two invented loads
consume 100 J together. Their summed one-second means have a population
variance of 140/9 W². Three contributions account for it exactly.

| Source of variation | W² |
|---|---:|
| Changes during a visit | 8/3 |
| Changes in mean between visits to the same configuration | 36/5 |
| Differences in the pooled means of configurations | 256/45 |

The two visits to A averaged 12 W and 18 W. The second lasted longer,
so the pooled mean was 15.6 W. A single split window gives zero variation
within that visit by construction. It tells us little about how stable
split inference would be over many requests.

[The implementation](../../joulewise/power_stages.py) adds simultaneous
loads before calculating these moments. Keep the same electrical boundary
and the same averaging period. Assign all windows, including idle time
and transitions, before inspecting the readings. Differences in work,
backlog, cooling or order can affect all three terms. Drawing conclusions
about the allocation requires comparable service and an experimental
design.

## What changed after review

The [stage tests](../../tests/test_power_stages.py) first failed to
import the proposed module on both interpreters. In the prototype,
substituting the final value for the peak survived the original tests.
An invalid time origin was paired with a second error. The tests now put
the peak early and supply valid streams to isolate invalid grids.

I verified the following findings by Gemini 4 Neon against the original
and revised code. The first three had failing examples before the fixes.

1. **VERIFIED MED.** Re-reading a subclass's stage fields after validation
   could silently drop the final visit. The schedule now saves each pair
   of validated values in a fresh immutable record before asking for
   another stage.
2. **VERIFIED LOW.** A generator's internal `TypeError` was reported as
   an invalid argument. Only failure to obtain an iterator is translated.
3. **VERIFIED LOW.** A visit also passed the type check for a pooled
   configuration. Both now inherit separately from the summary type.
4. **VERIFIED LOW.** The guide now explains single-window zeros, strict
   string labels and the effect of counting idle and transition labels.
   [Grid validation](../../joulewise/_power_grid.py) is shared with the
   reference comparison.
5. **VERIFIED LOW.** Additional cases cover repeated visits, multiple
   channels, shifted origins, labels, exact zero and visit-level results.

The calculation has stayed fixed since `a15eeb39d`. Further execution
reviews found the following test gaps.

| Reviewed version | Finding and resolution |
|---|---|
| `a15eeb39d` | **Two VERIFIED LOW.** Bool and integer subclasses could escape a test that also failed on alignment. Mutability and output container types were untested. Nine edits passed the old tests and failed the revised ones. |
| `2dcada58c` | **VERIFIED LOW.** Tests detected reuse of the supplied stage object but allowed the whole schedule to be fetched before validating the first stage. A generator now checks the order of field access. Both eager list and tuple copies fail. |
| `1a31934f1` | **VERIFIED LOW.** Tests allowed eagerly copying the channels after checking iterator identity. They also missed an early read when the second input was noniterable. All three probes now fail. The test permits either channel to supply a window first. |

I also verified two LOW findings from the last power-reference review.
Replacing `right <= left` with `right == left` accepted a reversed
interval followed by a compensating one. A [new case](../../tests/test_power_reference.py)
detects this. The tests also detect unfreezing `PowerInterval`. The
[ledger](../process/model_allocation_ledger.md) carries dated corrections
to the two finding counts already confirmed in the [previous report](2026-12-23-power-reference.md).

## Execution evidence

An independent Astra calculation used weighted pairwise squared
differences and direct residuals. Each implementation reproduced all
three terms, energy and totals exactly for 5,456 binary cases, 120 mixed
cases and ten transformations. The module also refused 35 invalid cases.
I ran the comparison on Python 3.13 and 3.14.

At `11db1ed89`, on each interpreter, all 131 focused tests passed. They
include the four power modules, the D-165 census and the shard and split
tests. I executed the guide example and checked the fractions above.
The 20 stage tests caught all 47 original seeded changes and the later
probes described above. The quick-suite loader separately passed all 20
stage and 20 reference tests. Medians of five fresh 3.13 process runs
were 0.103 and 0.133 seconds respectively.

## Local suite under load

The quick suite ran in several passes as the tests changed. It selected
307 modules and excluded 269 by design. At the first code revision with
four workers an existing real-clock gap test missed its one-millisecond
tolerance by about 0.59 ms. Both separate replays passed. The two-worker
suite passed in 641.007 seconds.

At `2dcada58c`, with two workers, the mock cadence probe timed out before
recording any of 220 expected frames. The same module failed twice more
under the isolated quick loader. Its six tests passed directly on 3.13
and 3.14. In an instrumented replay the fake sampler finished writing as
late as 0.4801 seconds into a 0.5-second allowance. Scheduling is a
plausible explanation. The failed attempts did not record the startup
latency. I changed neither test nor timeout.

At `1a31934f1`, with one worker, both affected modules passed along
with the rest of the quick suite. The only later edits outside the
report and ledger add the channel-order test and refresh local weights.
The two affected power modules passed again as described above.

```
QUICK SUMMARY tier=quick modules=307 excluded=269 failures=0 seconds=1427.982 result=PASS
```

Generated state and typed items checked cleanly. There were no orphan
fixtures. All 16 pin families were current. The existing sealed block-5
inventory warning and Python 3.14 warning about a return in a finally
block remain. No seal or existing calculation changed.

## Final review and limits

Gemini 4 Neon reviewed `11db1ed89` against `c386925cd`, ran the 40
stage and reference tests and checked 100 varied schedules on each
interpreter. The checks included shifted origins, multiple channels,
mixed numeric inputs, energy, pooled variance, reader failure and
exhaustion. No findings remained. The PR records the required Opus 5.6
decision on the exact candidate and the full hosted suite.

These are synthetic data and software tests only. No measurement,
registration, claim, release or [item 815 hold](../../RUN_STATE.md#L1055)
changes. Physical intervals, synchronization and comparable work are
prerequisites for interpreting real traces.
