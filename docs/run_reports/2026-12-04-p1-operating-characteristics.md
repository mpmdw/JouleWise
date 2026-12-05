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

## Round 2

The Opus 5.5 executing review of `fbf173790` required changes to the null-quad calibration, sensitivity disclosure, notation and rate tests. The corrected half-widths are 0.38754, 0.46017, 0.40687 and 0.57452 J in table order. On the fixed calibration draws, the frozen medians matched the four comparative floors printed in Table 3 within 0.002 J. A test checks the frozen estimator against literal Table 3 targets. The separate full-grid draws gave reference-count medians of 2.94544, 3.42091, 3.78120 and 4.40202 J.

The dominance table gives the extrema over all-shared, half-local and all-local allocations. The shared/local split enters only the dominance replay. The second implementation's full corner calculation checks the equal-width shortcut for all three splits on the first draw of every setting. In the eight-unit no-drift probe, Branch A went from 0.00% to 46.00% with independent noise and from 0.05% to 93.30% with AR(1) noise. The appendix reports the heavier-tail, value-dependent screening and full first-kind shift results with Monte Carlo error bounds.

The rerun covered 648 worlds at 2,000 sessions each and four separate 2,000-draw sensitivity probes. Its coverage counts and outcome counts agree across all 648 worlds with round 1. All 144 cell-gate percentile entries agree as well. The full-grid validator checked denominators, the comparative medians on separate draws, and byte equality with the standalone appendix.

The fresh code-only non-author reviewer checked the calibration, replay and F1–F4 disposition. I added the reviewer's suggested rate assertion for an interior maximum in the branch-change range. The review execution passed all 12 focused tests in 15.116 seconds. My execution passed all 12 in 14.736 seconds, which is the updated scheduling weight. The focused tests killed all 16 of the Opus review's mutations and a seventeenth that dropped the midpoint when computing the range.

An earlier reviewer overread adjacent manuscript material. I stopped that review and recorded the overread in the handoff. The gate uses the fresh code-only review.

## Round 3, 2026-12-05

Opus 5.5 returned ACCEPT_WITH_NITS on `f9da0cae6`. The appendix now states the fresh-draw median errors and the two 1.7B intervals that exclude their Table 3 floors. It identifies the three-split scope of the branch-change range, the AR(1) crossover, both zero-coverage energy shifts, and the calibration and probe seeds.

The frozen floor reproduced the review's four medians and approximate 95% intervals on 4,000 draws per cell at seeds 99001–99004. I rendered the appendix from the verified Round 2 synthetic grid and compared every table row with `f9da0cae6`. All rows match.

All 14 focused tests passed in 16.515 seconds. The 8B prefill calibration call caught C1, C4 and C5. The known-answer sensitivity test caught S1 through S6. The preceding Opus review supplies the independent review evidence. The lead owns the final delta check.
