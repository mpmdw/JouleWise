# How much variance can a meter reading hide?

**23 December 2026 · Tier 1 · Offline calculations on invented inputs**

In the [four-second example](../guides/power_bounds.md), splitting each
reading in proportion to time gives 2.25 W² of variance. **The same
readings allow anything from 0.5 to 18.6875 W².** The difference is
where the energy falls inside readings that straddle a window edge.
Splitting by time assigns equal power on both sides of each edge.

[The new calculation](../../joulewise/power_bounds.py) returns the
attainable range for each of energy, mean power, population variance
of the window means and largest window mean. It returns a trace for
each variance limit. Energy outside the span can vary. For example,
the least variable trace starts after 1 J of the possible 0 to 4 J
before the first window. Trying just the two ends misses the minimum.
The most variable trace peaks at 10 W. Another reaches 11 W.

## What this changes for a split inference experiment

For two disjoint loads with a common clock, a reading from one load
can start between two readings from the other. Combining the loads
preserves the possible cumulative energy at every edge. The calculation
allows each reading to straddle at most one edge, including the start
and end of the experiment. Two cuts could spend the same energy twice.

The [guide](../guides/power_bounds.md#choosing-a-window-length) gives
a way to pick a time scale in advance. If the sum of the widths of the
energy ranges at any edge is at most B joules, the spread of possible
standard deviations is at most `2 × B / T` watts for windows of T
seconds. We checked a case attaining this bound. A proved physical
ceiling can materially reduce B. Even a short overlap can contain the
entire energy of a reading if no ceiling is available.

These bounds require true interval means and complete coverage.
An apparent 10 W under two-second moving averages is compatible with
alternating one-second windows of 20 and 0 W. Treating each observation
as a fresh one-second mean would erase all 100 W² of variance.

## Design and review

The lower calculation uses the least possible peak to find a stretch
of fixed slope, then straightens the remaining path between cumulative
limits after a change of coordinates. The upper calculation tracks the
best path through lower and upper endpoints for each starting choice.
The number of rational operations grows linearly. Integer sizes vary.

Opus derived the lower construction and reviewed what would make a
path physically possible. Astra built an independent small-case search
and tests on actual interval shapes. Neon showed why a local check on
the slopes alone can accept an infeasible path. A preliminary iteration
could also take quadratically many steps or choose a flat path above
the smallest peak. The new algorithm checks feasibility separately,
uses a pair of hulls and returns the lowest flat level when feasible.

At `211a11ee1`, Neon checked 2,000 nonuniform grids and 1,000 traces
with up to three loads. Its one low finding concerned the public import
of `PowerInterval`. We made the export explicit and added four tests
including setup failures before reading a stream, repeated removal of
corners and the worked example. The recheck at `31e06adc3` reported
64 passing tests on each interpreter and agreement on another 120
random cases. Before push, [PR 1088](https://github.com/mpmdw/JouleWise/pull/1088)
added a process note to main. We stopped the pending review, brought
in that note and checked the unchanged implementation again. The PR
records the fresh final Opus 5.6 decision on the updated candidate.

## A reading across the last two edges

Opus 5.6 approved `2c2fbf92f` with two low findings. We verified
both before revising. The implementation already rejected a reading
that crossed the last interior edge and the end of the span, but all
47 tests still passed when we disabled that last check in memory.

Take two windows of 2 ns starting at zero. A 1 W reading from 1 to
5 ns carries 4 nJ. With a 0 W reading before it, neither window
can average more than 2 W. The deliberately broken version accepted
the input and returned a possible peak of 2.5 W. Three assertions now
catch the error. A separate check catches the old numbering in errors.
We now count readings from one like the other modules. Channel
positions still start at zero.

Neon verified both corrections at `32660937b` including the error
paths and the deliberately broken version. The new candidate requires
its own Opus decision. The [PR](https://github.com/mpmdw/JouleWise/pull/1091)
records that decision before merge.

## Follow-up to earlier reviews

[PR 1090](https://github.com/mpmdw/JouleWise/pull/1090) prompted a
regression for a strictly nested range late in a sorted input. Three
deliberately broken versions passed all 17 earlier tests. The revised
test catches all three. The range module now shares the grid iterator
helper. We also recorded the disposition of the final findings from
that PR and [PR 1086](https://github.com/mpmdw/JouleWise/pull/1086)
in the [allocation ledger](../process/model_allocation_ledger.md).

## Verification

With the new tests alone, Python 3.13 and 3.14 both failed to import
the absent module. Both passed 223 focused tests at `211a11ee1` and
227 at `31e06adc3` and 230 at `32660937b`, including the D-165 census and shard and split
checks. We verified the guide output, table, path examples and time
scale calculation separately on both interpreters.

- Independent minimization over faces and enumeration of corners agreed
  on 720 traces. We checked another 120 for feasibility, first-order
  conditions and maxima, and 2,160 exact half-step cases.
- In the prototype, 38 tests caught 75 of 86 targeted changes. Five
  more tests caught the other 11. Against the integrated solver the
  tests caught all 86, and injected faults exercised seven internal
  checks. Three equivalent controls still passed.
- The separate range checks caught all 52 targeted changes. Independent
  arithmetic covered 35,250 channel and limit combinations in both input
  orders, 28 nested inputs, 210 cases with large offsets and 10,507
  distinct boxes of possible sums.

The first quick run with four workers failed in the unrelated simulated
cadence test. Its subprocess reported zero frames. All six tests passed
in isolation and directly on both interpreters. The next two runs at
`211a11ee1` and `31e06adc3` used two workers and passed.

At `32660937b`, the reduced-priority two-worker run again saw zero
frames. We reproduced the same failure on both interpreters by adding
850 ms of startup delay to the fake sampler. Its forced timeout of
500 ms begins before it writes the frames. A local test-only prototype
waiting for the file to close passed with the delay and still failed
with 219 frames in place of 220. This shows a timing race can produce
the failure. It cannot establish the exact cause of either observed
zero count. We left that test and production code unchanged here and
repeated `python3.13 -B scripts/quick_suite.py --tier quick --workers 2`
at normal priority.

```text
QUICK SUMMARY tier=quick modules=310 excluded=269 failures=1 seconds=646.757 result=FAIL
QUICK SUMMARY tier=quick modules=310 excluded=269 failures=0 seconds=922.894 result=PASS
QUICK SUMMARY tier=quick modules=310 excluded=269 failures=0 seconds=830.867 result=PASS
QUICK SUMMARY tier=quick modules=310 excluded=269 failures=1 seconds=963.003 result=FAIL
QUICK SUMMARY tier=quick modules=310 excluded=269 failures=0 seconds=973.921 result=PASS
```

The hosted suite checks the merge tree. The generated state, typed
items, fixture inventory and pin checks passed. The existing sealed
block-5 inventory warning and Python 3.14 warning about a return in
a finally block remain.

## Limits

The calculation assumes complete coverage, exact gain, a shared
clock and known averaging intervals. Physical use requires separate
evidence for those assumptions. No sensor has qualified through this exercise.
This work changes no collection, registered estimate, claim, release
decision or [item 815 hold](../../RUN_STATE.md#L1055).
