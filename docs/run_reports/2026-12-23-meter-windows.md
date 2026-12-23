# Which part of the requested power window was recorded?

**23 December 2026 · Tier 1 · Offline diagnostic**

The [guide](../guides/one_meter.md#did-the-recording-cover-the-requested-interval)
shows how to check both measurement and baseline windows from the same
parsed stream. This change leaves the collector, parser, clock fit,
energy estimates, flags, admission rules and published results intact.

## Why the count matters

The parser multiplies the average power of samples in a window by the
duration requested. A stream can have consecutive counters and end
halfway through that window. In a synthetic example at 50 samples/s,
a 10 W baseline precedes a 20-second target. Only the first 10 seconds
at 30 W are observed. The parser reports 600 J and a difference of
400 J above baseline. Two full continuations at 0 W and 80 W give
300 J and 1,100 J respectively. Neither a low drop count nor a
successful transport check distinguishes the two. A numeric difference
can also be meter-only when there is no usable battery reading.

The [new module](../../joulewise/external/km003c_windows.py) reports
500 missing positions and no usable battery pairs in the partial window.
It counts positions on an uninterrupted grid aligned to the first
retained meter reading. It uses the same rounding as the parser for the
two half-open boundaries. The gap calculation includes both edges. The
grid is hypothetical outside the observed span. An absent position
cannot establish when the instrument started or whether a packet was lost.

In the [20-second test recording](../../tests/fixtures/km003c/provenance.json)
the first fitted timestamp is 21.728 ms after the declared start. At the
declared start the next 20 seconds contain 999 of 1,000 expected
positions. Starting at the first fitted timestamp instead gives 1,000.
The two windows differ. The original worked example still has 500
baseline samples and 250 target samples. There is no basis here to
attribute the recording to a particular laptop or apply its limits to
another adapter.

## Verification

- Before implementation, 68 parser, monitor and transport tests finished
  with one skip and no failures. The new module's tests first reported
  a missing import. The [window tests](../../tests/external/test_km003c_windows.py)
  cover all four acquisition rates, rounding at both boundaries, missing
  samples and battery pairs, short and empty intervals, long extrapolation,
  inconsistent clocks and all three recorded parser tests. The
  [transport regression](../../tests/external/test_km003c_transport.py)
  checks nonpositive or nonfinite fitted rates and the adjacent positive rate.
- An independent enumeration compared all 661,248 windows from four
  rates, three slopes, two clock origins, 32 masks and 861 boundary
  pairs per grid. Enumerating the actual grid positions agreed with the
  search algorithm on Python 3.13 and 3.14. The guide examples reproduced.
- Three of the first 26 in-memory changes survived. I added tests that
  isolate boolean starts and collapsed timestamps. A counter comparison
  was redundant. Equal counters necessarily map to equal fitted times.
  The final implementation checks strict time order and consistency with
  the positive fit. All 26 changes to the final implementation were
  detected on both Python versions, including removal of the precision
  check that replaced the redundant comparison.
- Gemini 4 Neon independently identified the boolean test and another
  case of timestamp collapse. Both were verified LOW. With an invented
  clock of one nanosecond per tick, distinct recorded timestamps can
  conceal indistinguishable positions between them or far beyond them.
  I reproduced three predicted positions in a one-nanosecond window in
  the first example and 769 in the second. The code now requires 16
  binary64 spacings at the signed clock limit, 32,768 ns. This leaves
  room for rounding in conversion, multiplication and addition on
  both sides of an interval. The shortest nominal period is 1 ms.
  The two regressions now raise a precision error. The 1 ms grid
  still reports 1,000 positions in a second at the clock limit.
  Independent enumeration of another 137,362 windows at extreme
  boundaries agreed on both interpreters. All 48 low-precision fits
  in that additional check were refused.
- The first local quick suite had one failure in an existing Mac census
  test. The real filter ignored 22 processes and the replay ignored 21.
  Its diagnostic lists only the first 20. The test required the name
  of a process beyond the display limit. The [test fixture](../../tests/test_agent_identity.py)
  now observes the full result of the same filter call, verifies both
  reason sets and separately checks the bounded diagnostic. The production
  gate, hazard code and process classifications have no changes. The
  independent review of this test change found no issue.
- A second quick run passed the census module and timed out in a
  separate synthetic R12 child-clock test. The isolated replay completed
  in 54.448 seconds, 86 tests including 14 skips, with no failures.
  I left the clock fixture and its 90-second subprocess limit unchanged.
- The focused suite at `223947bca` passed all 230 tests on Python
  3.13 and 3.14. The state, typed-item, historical receipt and 16 pin
  family checks passed, with the existing Block 5 inventory differences
  disclosed. The fixture orphan census returned an empty array.
- All 232 focused tests passed on Python 3.13 and 3.14 at the final code
  revision `33a57e2f4`. The subsequent quick suite passed. Its timing
  warnings concern scheduling weights. Five local observations give
  a median of 0.113 seconds for the new window module.

```
QUICK SUMMARY tier=quick modules=305 excluded=269 failures=0 seconds=193.201 result=PASS
```

## Limits

A fitted grid can agree with counters even if transport backlog distorts
the host clock. The number of battery pairs can overstate the number
of independent gauge readings. No hardware, clock accuracy, physical
averaging response or completeness standard was validated. This does
not change the [item 815 hold](../../RUN_STATE.md#L1055) or provide a
measurement release. The PR must record independent review, Opus's
decision on the exact revision and hosted verification before merge.
