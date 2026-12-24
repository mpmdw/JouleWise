# Can meter uncertainty reverse a comparison of power variance?

**23 December 2026 · Tier 1 · Offline arithmetic on invented inputs**

Yes. In the [worked example](../guides/power_ranges.md), two placements
each cover four one-second windows. At ±0.50 W on each input, either
placement can consume between 76 and 84 J.
The two inputs are disjoint. Their pairing is unknown.

| Allowance on each input | Largest variance for A | Smallest variance for B | Ordering |
|---|---:|---:|---|
| ±0.50 W | 4 W² | 4.5 W² | A always has less variance |
| ±0.55 W | 4.41 W² | 4.205 W² | Either can have less variance |

Both comparisons use population variance of the sums of window means.
The [new module](../../joulewise/power_ranges.py) finds the inclusive
endpoints for mean, energy, variance, peak window mean and the number
of complete windows strictly above a threshold. It retains exact decimal,
rational and binary inputs. [The earlier calculation](../guides/one_meter.md)
is the special case of a single possible value per reading.

## What can and cannot be combined

Use ranges covering all readings at once. Each input must admit one
ranking that orders both its lower and upper endpoints. Ties, partial
overlap and equal endpoints are allowed. The code rejects a range
strictly inside another on both ends. Sorting endpoints independently
could separate measurements from their own allowances. The endpoints
are attainable under the stated freedom of choices and pairings. They
need not occur together. Additional constraints can shrink the set.

Opus checked the sorting argument, including zero-width ranges and the
need to apply limits to the inputs separately. Neon tested the earlier
equal-width argument and found counterexamples to extending it to
arbitrary bounds on the sum. For the chosen design, opposite ranks
give the minimum variance. Minimize over a common center to handle the
resulting sum intervals, which need not share an endpoint ordering.
For the maximum, equal ranks give ordered sum intervals. Try every
cut between lower and upper choices.

## Changes after preliminary review

Neon found six issues in the prototype. I removed an unreachable
empty-count branch and a private type alias in public annotations.
I used the existing [exact conversion](../../joulewise/_power_value.py)
with its limit on decimal exponents. The guide distinguishes a
threshold crossing of the window mean from remaining above a threshold
at all times. It defines population variance and includes the missing
minimization and differentiability steps in the proof.

The original nine tests passed on both interpreters during review.
Five additions cover strict nesting, a minimizing center of 13/3 W,
equal lower endpoints, binary versus decimal comparisons and the
exponent limit. One seeded change could initially pass the shared
iterator test because exhausting a shared input still raised a later
error. The test now checks the reason and that nothing was consumed.

## Regression tests from earlier reviews

[The stage review](https://github.com/mpmdw/JouleWise/pull/1089)
identified two gaps. In one visit, loads of 0 and 7 W switch places.
The summed peak remains 7 W and the within-visit variance is zero.
The new check rejects separately summed peaks both within a visit and
across the full trace. It also rejects the sum of channel variances.
The reference tests now reject a reversed interval above the origin,
in addition to the earlier reversal at zero.

[The meter window review](https://github.com/mpmdw/JouleWise/pull/1086)
also prompted three regressions. They check missing slots before the first sample,
the boundary of the clock precision check and rejection of a malformed
stream before reading a batch of windows. I reproduced seven deliberately
wrong implementations across these modules. Every one passed the
old relevant tests and failed the revised tests on both interpreters.
No behavior of these modules changed.

## Verification

With just the new tests in place, both interpreters failed on the
absent module. At `c0b4f6545` both Python 3.13 and 3.14 passed 177
focused tests, including the D-165 census and shard and split checks.
I ran the [guide example](../guides/power_ranges.md) and compared its
output with the quoted text. The 14 range tests caught all 52
deliberately changed variants in that local exercise. These checks
cover specified mistakes.

A separate exact calculation enumerated pairings and used face
minimization and vertex enumeration to check both endpoints. Both
interpreters agreed with it on 35,250 combinations of ordered channel
lists and limits, with the two input orders checked. There were 28
strict-nesting refusals and 210 further examples with large offsets and
variable widths over two to six windows. The calculation checked
10,507 distinct summed boxes.

Five Python 3.13 process timings per changed test module gave local
medians of 0.143 seconds for ranges, 0.140 for reference, 0.104 for
stages and 0.188 for meter windows. These supersede the older local
medians for those modules in the shard weights. The previous entries
retain their original observations.

## Review of the integrated code

Neon executed 73 focused tests per interpreter at `c0b4f6545`. Three
findings concerned the tests. I reproduced the gaps, updated the tests
and verified that the same changes now fail.

1. Supply each invalid channel in both positions. This includes a longer
   second list, a reversed second range and a record of the wrong type.
2. Check a positive-width nested range in a three-reading list. Comparing
   only the first and last upper endpoints would miss this violation.
3. Test a unique maximum with the first three readings at their lower
   endpoints. With three [0, 1] ranges and one [10, 20] range opposite
   four zeros the maximum is 75 W² and the minimum is 243/16 W².

I added checks for validation before consumption, frozen output, a
keyword-only window, a numeric subclass and both decimal exponent
boundaries. The result describes the order of the extrema. No production
arithmetic changed. Nine additional deliberately altered versions passed
the old 14 tests and failed the revised 17 tests on both interpreters.

At `84c0daaa7` both interpreters passed 180 focused tests and repeated
the guide, enumeration and earlier mutation checks above. The new
five-run median of 0.128 seconds for ranges supersedes the 0.143-second
observation. Neon ran 76 tests per interpreter, independently matched
440 random cases against enumeration and checked 1,000 random lists
for the common endpoint ordering. All three findings were closed. I
checked both frozen input fields and 24 subclass refusals manually
on each interpreter after the recheck. These optional extra checks
exercise shared numeric conversion and dataclass behavior.

Both runs of `python3.13 -B scripts/quick_suite.py --tier quick --workers 4`
passed. The first used `c0b4f6545` content and the second used `84c0daaa7`.
The tier checks 308 modules. It excludes 269 by weight.

```text
QUICK SUMMARY tier=quick modules=308 excluded=269 failures=0 seconds=573.483 result=PASS
QUICK SUMMARY tier=quick modules=308 excluded=269 failures=0 seconds=427.417 result=PASS
```

Generated state, typed items, fixture inventory and all 16 pin families
passed. The existing sealed block-5 inventory warning and Python 3.14
warning about a return in a finally block remain. The PR records the
full hosted suite on the merge tree and the required final Opus 5.6
decision on the candidate.

## Limits

Equal-duration coverage, comparable service, physical boundaries,
simultaneous error coverage and the freedom of the pairings are
assumptions. Repeated runs measured on different hosts do not supply
two marginals from a shared run merely by having the same length.
These examples use invented data only. They do not change collection,
an estimator in a registered analysis, paper claims, release decisions
or the [item 815 hold](../../RUN_STATE.md#L1055).
