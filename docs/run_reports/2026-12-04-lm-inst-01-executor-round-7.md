# lm-inst-01 executor round 7, PR #986

2026-12-04. Sol 6.2 builder. Started at `c60560bfa`. RL-236a at audit commit `64a14f5de` governs the four findings from gate r6. Mythos 5.2 built round 4. Sol 6.2 built rounds 5–7. Gate r3b returned CHANGES_REQUIRED, and round 5 incorporated its HIGH finding.

| Finding | Implemented and checked |
| --- | --- |
| LOW-1 | `Leg._meter` boot-tests every receipt-listed stream overlapping the capture before choosing a source or returning an ambiguity. The P11 regression covers a late start with a closed or open end and a mismatch alongside another covering stream. An earlier stream ending before the capture remains outside the check. |
| LOW-2 | `IndexedEmptyCloses` now checks refusal of a stamped, indexed receipt with no member rows and no `ended`. The real condition passed. In memory, gate mutant m5 omitted only the `closed` predicate and the test failed because no refusal was raised. |
| LOW-3 | When all streams miss the capture, the P2 worker regression expects the existing `stream.none` return, including the canonical notice, count, and exit 2. The same test checks that a covering stream that fails the clean check still scores `meter_contaminated`. |
| NIT-1 | `_indexed_empty_closes` passes `sampled=False`. The census already refuses an empty span named in the row-7 sample. |

The P11 and P2 regressions failed first on the round-6 executor. The executable inventory required a refresh only for `description_native.py`. The scorer, registered wording, schemas and frozen suite are unchanged. Local checks used invented fixtures with `taskpolicy -c utility` and at most two jobs. The seat handoff records test counts and hosted run IDs. [PR #986](https://github.com/mpmdw/JouleWise/pull/986)

RL-236a accepts gate r6 on its exact head. The builder hands round 7 to a fresh executing non-Sol delta review under the ruling's terms.
