# Can two power measurements agree on total energy and variance but disagree in every window?

**23 December 2026 · Tier 1 · Offline diagnostic**

Yes. In the [worked example](../guides/power_reference.md), two invented
instruments each report 40 J in two seconds. Both have a variance of
100 W² across the twenty 100 ms windows. The instruments disagree by
20 W in every window. Their mean squared difference is 400 W². Repeating
the comparison with one-second windows hides the entire discrepancy.

[Compare the two streams](../../joulewise/power_reference.py) only when
each reading represents a known interval mean and both streams cover the
same input over the same interval. A pair of instruments on opposite
sides of a power adapter would measure different things. Consecutive
KM003C timestamps cannot establish the physical averaging intervals.

## Review of the prototype

Claude Opus 5.6 proposed retaining both extremes, the ratio of variances
and discrepancies for paired windows. Gemini 4 Neon reproduced five
groups of issues in the initial implementation. Each was checked
independently against an example or the source and covered by the
[expanded tests](../../tests/test_power_reference.py) or guide.

1. **VERIFIED MED.** The binary floats for 0.1 and 0.2, averaged over
   equal durations, differ from the binary float for 0.15. This can
   turn zero variance into 2⁻¹¹⁴ W² and change which window wins a tie.
   Decimal text can now enter as `Decimal`, and rational inputs retain
   their exact values. Binary inputs retain their original rounding.
2. **VERIFIED MED.** Reversing the order of readings within windows
   can produce a variance ratio of one and zero mean squared difference.
   The guide limits all conclusions to the specified windows. A second
   example shows how a half-second shift reveals +10 J and −10 J.
3. **VERIFIED LOW.** Intervals that cross a boundary by even 1 ns
   still fail. Without an assumption about the response inside an
   interval, its two parts cannot be separated. The guide now calls for
   selecting complete spans and accounting for any time left out.
4. **VERIFIED LOW.** A non-iterable reference previously consumed the
   first meter window. The comparison now obtains both iterators before
   reading and refuses a shared iterator.
5. **VERIFIED LOW.** Population variance, signed differences, the
   earliest tie rule and the origin and width of the grid are explicit.
   Tests cover zero denominators, offset and gain, unequal durations,
   order, exact types, invalid input and both ends of the span.
   I verified links and the example at the final guide location.

A separate Neon review identified the cost of expanding short decimal
literals with very large exponents (**VERIFIED LOW**). The shared
[power conversion](../../joulewise/_power_value.py) limits the stored
exponent to ±10,000. Four probes on the previous implementation failed
to reject larger exponents. The new checks cover both channels and signs.
Long coefficients and growing denominators can still be expensive.
A second design review informed the move of interval validation into a
[shared module](../../joulewise/_power_grid.py).

## Original verification

- The test module first failed to import on Python 3.13 and 3.14. All
  19 tests passed after implementation. At `407e95164` all 163 focused
  tests passed on each version, including the existing variance, unpaired
  power, meter, transport and test scheduling checks.
- Direct expansion into unit intervals agreed on 9,216 small cases and
  12,000 mixed-rate pairs. An additional test of ordered inputs found
  six complete combinations and rejected the other 240,194.
- Two early mutations survived. The new cases require both streams to
  respect the last internal edge and stop at the first extra record.
  The final tests detected all 49 changes on both Python versions.
- Gemini 4 Neon reviewed `407e95164` against `c60acb1da`, reran the 19
  tests and checked the guide, decimal traps, invalid inputs, iterator
  behavior and 1,000 randomized trials. No findings remained.
- The state and typed-item checks passed. The orphan census was empty.
  All 16 pin families were current. The existing warning about differences
  from the sealed block-5 inventory remains. No seal was changed.
- Five local runs on Python 3.13 gave a median scheduling weight of
  0.083 seconds. The local quick suite ran with four workers.

```
QUICK SUMMARY tier=quick modules=306 excluded=269 failures=0 seconds=370.832 result=PASS
```

## Revised verification

The original candidate at `c6bc5d6bc` had a failure on the Python 3.13
worker assigned to shard 5. The available hosted log did not include
the assertion. Running the worker's 25 units locally produced 662 tests,
six skips and a single failure. The D-165 terminology census flagged a
retired phrase in the new module docstring. **VERIFIED.** The docstring
now describes the declared windows directly. No exception or change to
the census was needed.

Claude Opus 5.6 also identified a **VERIFIED LOW** gap in the first
review. The implementation subtracts the start from the end correctly,
but three incorrect duration expressions had survived the tests. A new
regression at −31 ns, 23 ns and 2⁶² + 7 ns detects all three.

At `ee04ceac8` the revised module has 20 tests. The paired, variance,
unpaired, sharding and complete D-165 census checks passed together,
111 tests per interpreter on Python 3.13 and 3.14. The latter also
reported an existing warning about a return inside a finally block in
`scripts/cadence_r1_rehearsal.py`. Both interpreters reproduced the
9,216 and 12,000 direct comparisons, the 240,194 refusals and six
acceptances, and detection of the original 49 mutations and three
additional duration changes. State checks and all 16 pin families
passed with the existing sealed-inventory warning.

The new scheduling median is 0.080 seconds for five runs. The revised
local quick result was

```
QUICK SUMMARY tier=quick modules=306 excluded=269 failures=0 seconds=231.674 result=PASS
```

Gemini 4 Neon repeated the independent review at `ee04ceac8`. Both
interpreters passed 42 tests over the three power modules, guide
reproduction and 1,500 randomized checks per interpreter. Its **VERIFIED
LOW** documentation finding is addressed in this section and the
allocation ledger. For clarity, negative nonzero readings are rejected
even at supported decimal exponents, and the largest start in the
new regression fits in a signed 64-bit integer. Approval of the first
candidate does not carry over to the new head.

## Scope

This is arithmetic on supplied intervals. A physical comparison still
requires a characterized reference, response measurements and independent
clock and uncertainty evidence. No sensor has been qualified. There is no
change to acquisition, existing reductions, registration, published
claims or the [item 815 hold](../../RUN_STATE.md#L1055). The PR records
the decision on the exact head and the hosted checks before merge.
