# C1 line: D's INCONCLUSIVE U3 keeps its calibrators (PR #1039)

Builder: Claude Opus 5.5, the c1-du3 seat, 2026-12-05. Branch `fix/2026-12-05-c1-d-u3-eligibility`, from `ops/2026-11-26-w1-signing` at `6fe0b9df6` (PR #1020). Draft PR #1039 targets that line.

## What changed

`WindowRecord.eligibility` in `scripts/align_v4_next_arm_packet.py` counted a benign calibrator only when U1, U2 and U3 of its model window all passed. RL-20 V4-05 and RL-227 §4 bar only FAIL, and D's U3 is INCONCLUSIVE by registration in every C and T window (RL-218 §11.1, RL-219 §1). Every C window therefore counted 0/0, and `calibration_complete` could not be reached. Sol found it twice: in the review of PR #1022 (round 3, HIGH) and in the cold read of PR #1027 (finding 1).

The builder now has one U1-U3 predicate, `u1_u3_fail`, with the ruling text. The eligibility count uses it. The structural bar, the thermal check and the cohort pool check already read FAIL only and now call it. U1 and U2 follow RL-20 V4-05, which names all three.

The file is bound by W1's registration receipt. It is fixed on the C1 line for C1's re-signed receipt, like PR #1020's N6-3 hunk. Do not merge it before W1's re-signed receipt (the PR #983 path) has merged.

## W1

Not affected. W1's arm reads a previous R1 window, where the eligibility checks are `not_applicable`. W1's desk and close never call `WindowRecord.eligibility`. The C1 packet's `member_eligibility` count for W1 changes from 0/0 to W1's benign D count, but W1 enters no calibration window, and the C1 arm is admitted at the base and at the fix with passing desks.

## Open for the lead and the research lead

1. **The production desk fails its full desk gate on D's registered U3.** `light_triage.u_checks` writes `v4_<D>/<window>_U3: false` for an INCONCLUSIVE U3, so `full_desk_gate.pass` is false and the builder's `desk_passes` refuses the arm after W1. It refuses after every C window too. The R17 provisional route is refused as well. W1-BLOCKERS L6 expected the W1 desk to fail with "the lead disposes", but no disposition reaches the builder. This answers RL-247 §2's rehearsal question (RLD:31182): with the production desk's checks, C windows cannot arm back to back. Options are in PR #1039's body. The recommended one is a C1-line reader that reads an INCONCLUSIVE U1-U3 desk check as non-failing.
2. **PR #1022** should drop `size_pool_ok`, `SIZE_POOL_RULE` and `all_u_pass` for `u1_u3_fail` when it rebases; it conflicts at the changed line. Its rule excludes an INCONCLUSIVE U1 or U2, which RL-20 V4-05 counts.
3. **PR #1027** needs a committed release test on its own branch with D's U3 INCONCLUSIVE in every C window; the release module is not on this base.

## Tests

`tests/align/test_v4_d_u3_inconclusive_pool.py` (new) runs a committed synthetic W1 and C1 to C8 on the frozen manifest's roster with D's U3 INCONCLUSIVE. The production builder counts it, the arm's triage judges it and the series validator re-reads it. The result is 7/7 a window, 56/56, `calibration_complete` and the T1 arm admitted. U1, U2 or U3 FAIL bars. At the base it fails 21 subtests. PR #1039's body records the regressions, the mutants and the release probe on the tree merged with PR #1027.

## Process Trace

- Active stop card at start: none
- Skills/playbooks used: none
- Subagents / delegated sessions: none
- Worktrees / branches / PRs: `/Volumes/JW-EXT/jw-wt/c1-du3` on `fix/2026-12-05-c1-d-u3-eligibility`; scratch worktrees under `/Volumes/JW-EXT/scratch/op-c1-du3-1205/tmp` (base, merged with PR #1027 at the base and at the fix, two mutant trees); PR #1039 (draft)
- Invocation manifest path, if any: none
- Ephemeral artifacts:
  - path: `/Volumes/JW-EXT/scratch/op-c1-du3-1205/tmp/probes/` (full-desk probe, release probe, mutant harness) and `logs/`
  - sha256 or stable id: none
  - promoted_to: PR #1039's body
  - not_promoted_reason: scratch probes on synthetic worlds; the committed test carries the builder path
- Stop state at end: draft PR open; reviews and CI on the final head owed
