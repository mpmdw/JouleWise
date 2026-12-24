# Do the energy numbers describe the same work?

A broad total can agree with the reported joules per response and
joules per token separately even when the two ratios contradict each
other. [The worked example](../guides/energy_consistency.md) uses a
5 kJ display, 64 responses and 9,600 output tokens. The reported ratios
imply about 5,486 J and 4,800 J. Both round to the displayed total.
A shared total cannot fit both.

The [offline checker](../../joulewise/energy_consistency.py) takes
explicit bounds, integer counts and a common scope. It finds a witness
when the used rows can agree, a conflicting pair when they cannot, or
returns insufficient evidence. In every case the result records which
rows contributed and why others were skipped. It reads no record by
itself and has no role in a collection, eligibility or claim decision.

## Why checking one pair can be enough

Each usable row permits a single interval in joules. With nonnegative
inputs the extrema of a product occur at corresponding endpoints. The
exception to including both endpoints is a positive lower bound on watts
with a time range starting at zero. The energy can approach zero without
reaching it. A positive duration is necessary to define the time average.

Take the highest floor and the lowest ceiling across all the rows. If
they cross, or if they meet at an excluded endpoint, the two rows giving
those bounds suffice to show the conflict. Otherwise the ceiling is in
every interval. For the power row, that energy divided by a positive
minimum wattage bounds the time from above. Use the longest allowed time
up to that bound. With no positive minimum use the reported maximum
time. This gives a positive duration and a compatible mean. Exact counts
turn the same total into both per-unit values by division.

The calculation assumes independent bands. A fit cannot establish that
the readings are accurate, the denominator is truthful, or the client
and the producer used the same definition of work.

## Verification

Codex Astra built the implementation and the tests. Claude Opus 5.6
proposed the interval method. A separate Astra check enumerated possible
energy and duration points using direct division. Across 230,496 small
invented records, 104,733 had a witness, 91,971 were inconsistent and
33,792 had fewer than two usable rows. The implementation agreed on all
records and on both limits whenever a shared range existed.

Gemini 4 Neon independently tested the first version with a half-plane
solver and identified five issues. I verified them and made the
following changes.

1. **High.** Unspecified scope could pass a weakened implementation
   without failing a test. The new regression pairs an unknown request
   scope with unknown labels on all four rows. None is comparable.
2. **Medium.** The first version skipped a time interval containing
   only zero. It now rejects it before considering missing values or
   label differences. A count of zero is still valid.
3. **Medium.** The row names and skip reasons now have literal types.
   The guide defines tie and skip order.
4. **Medium.** Added cases for tied bounds, single rows, zero counts,
   precedence of skips and invalid subclasses.
5. **Low.** The separate checker now tests the endpoints and inclusion
   of the floor as well as the witness. The guide gives the decimal
   exponent limits and links to the implementation.

Astra repeated the comparison on 6,820 inputs for the geometric check
and 20,000 generated rational cases. Eight deliberate regressions each
failed a corresponding unit assertion. Both Python 3.13 and 3.14 gave
the same classifications. The [tests](../../tests/test_energy_consistency.py)
also exercise conversion of finite watt readings and failure messages
through the shared helper.

In another synthetic check, none of 810 coherent reports was called
inconsistent. Of 2,430 with a wrong denominator, 1,539 conflicted and
891 still admitted a witness. These are properties of the constructed
examples. They are not estimates of sensitivity or false alarms. An
independent count of completed work matters even with perfect arithmetic.

## Integration

On both Python 3.13 and 3.14 the new test file first failed to import
the new reading type on the base revision. After integration 145 tests
passed, including the 25 new cases. All five shard partition checks
passed on both interpreters. The module coverage check failed before we
added its scheduling entry, naming exactly this test file.

Five local Python 3.13 runs took 0.253, 0.259, 0.263, 0.273 and
0.285 seconds including interpreter startup under other development
load. The [test schedule](../../scripts/test_timings.json) uses the
0.263 second median. No exemption or scheduling rule changed.

## Reproduce the focused checks

Run from the instrument directory using the standard library.

~~~sh
python3 -B -m unittest tests.test_energy_consistency tests.test_power_reference \
  tests.test_power_variance tests.test_power_stages tests.test_power_bounds \
  tests.test_power_ranges tests.test_outer_bounds \
  tests.test_shard_tests.ShardPartitionInvariantTests
~~~

The standalone example and the regression inputs are in the guide and
unit tests. The larger exploratory input grids were local cross-checks.
No physical measurement was made.
