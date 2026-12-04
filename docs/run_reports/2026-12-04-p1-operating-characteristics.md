# Paper 1 Appendix L operating characteristics, 2026-12-04

RL-246 §7.4 at ruling commit `c7364113c` authorizes a desk simulation and a standalone appendix draft. The harness takes no data inputs. It creates its packs in memory from the three printed manuscript tables and uses the existing arithmetic functions. The independent recomputation supplies the common-mode floor arithmetic. The appendix records the input scales, timing and drift models, and the sampling design.

## Verification

- Ran `taskpolicy -c utility python3.13 -B scripts/p1_operating_characteristics.py -j2` with the scratch directory as `TMPDIR`. The complete grid contains 648 worlds with 2,000 sessions and 1,000 disjoint dominance pairs per world. Offset and effect settings share draws where the model allows it.
- Ran `taskpolicy -c utility python3.13 -B -m unittest tests.test_p1_operating_characteristics`. The focused tests cover the registered shape, AR(1) and independent world census, timing translation, ABBA drift cancellation, both Holm hypotheses, the twin replay and deterministic output.
- Checked the full synthetic output for the world census, coverage and outcome denominators, and exact rendering of the appendix.
- Local test scope was limited to the new module. The draft PR ledger records the whole-suite result from GitHub Actions on the PR merge tree and the final head's CI status.

## Independent review and disposition

The read-only non-author Codex review checked the pinned ruling, the three printed input tables, the implementation and the focused test module. The reviewer's guarded Python 3.13 execution passed all six tests. The reviewer confirmed the pack shape, the 648-world grid, the guard and drift ordering, the contrast and Holm rules, and the two distinct common-mode vertices at zero local width.

The reviewer made one wording finding. The appendix now states that the directional family has no equivalence margin and uses the four outcomes specified in Section 4.8. The review found no blocking defects.

The first GitHub Actions run failed the shard census because the new test module had no scheduling weight. The timing map now records the 13.040-second local Python 3.13 observation for the six synthetic tests.
