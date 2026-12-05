# C1 line: D's INCONCLUSIVE U3 keeps its calibrators and passes the full desk (PR #1039)

Builder: Claude Opus 5.5, the c1-du3 seat, 2026-12-05. Branch `fix/2026-12-05-c1-d-u3-eligibility`, from `ops/2026-11-26-w1-signing` at `6fe0b9df6` (PR #1020). Draft PR #1039 targets that line.

## Round 1: eligibility

`WindowRecord.eligibility` in `scripts/align_v4_next_arm_packet.py` counted a benign calibrator only when U1, U2 and U3 of its model window all passed. RL-20 V4-05 and RL-227 §4 bar only FAIL, and D's U3 is INCONCLUSIVE by registration in every C and T window (RL-218 §11.1, RL-219 §1). Every C window therefore counted 0/0, and `calibration_complete` could not be reached. Sol found it twice: in the review of PR #1022 (round 3, HIGH) and in the cold read of PR #1027 (finding 1).

The builder now has one U1-U3 predicate, `u1_u3_fail`, with the ruling text. The eligibility count uses it. The structural bar, the thermal check and the cohort pool check already read FAIL only and now call it. U1 and U2 follow RL-20 V4-05, which names all three.

## Round 2: the full desk gate (LEAD DECISION (a), Mythos confirms)

Round 1 found a second block. `light_triage.u_checks` writes each U1-U3 verdict as `status == 'pass'`, so D's registered U3 is a false desk check. The production desk's `full_desk_gate.pass` is then false, and the builder's `desk_passes` refused the arm after W1, the arm after every C window, and the R17 provisional route.

The lead decided option (a) at 12:48 on 2026-12-05, under RL-227 §4 and RL-20 V4-05, for Mythos to confirm on Mon 12-07. The builder now reads the status behind each false U1-U3 check:
- **Where the status comes from:** `desk_u_statuses` reads the committed thermal desk report (`extra_checks.thermal.model_windows`) in the PILOT.json of the same final sources as the desk.
- **What is excused:** `u_inconclusive_checks` excuses only a check that is `False` and whose status is `inconclusive`.
- **How the gate is re-derived:** `desk_passes` re-derives the desk's own conjunction with only those checks excused. A FAIL, a false check with no readable status, any other false check, and a desk whose harvest is not `ok` still refuse.
- **Where it applies:** both arm-path readers, `last_desk_state` (which also decides R17's `provisional_allowed`) and the `full_desk_gate` check. The packet discloses the excused checks as `u1_u3_inconclusive_not_failing`.
- **What stays unchanged:** `light_triage.u_checks` and every other W1-bound desk file.

RL-247 §2 left one question to C1's rehearsal (RLD:31182): "Whether C windows can still arm back to back on a provisional adjudication." With this fix and production desks, they can. In the tests:
- C2 arms on a provisional C1 (`full_desk_gate: deferred`).
- C3 arms on a provisional C2 that carries C1's final sources.
- Every final arm from C1 to T1 is admitted.

## W1

Not affected. W1's arm reads a previous R1 window, where the eligibility checks are `not_applicable`, and W1's desk and close never call `WindowRecord.eligibility`. Round 2 changes only how the builder reads a desk W1 has already written. With W1's production desk, the C1 arm is refused at the base and admitted with this fix.

## Open for the lead and the research lead

1. **Mythos** confirms LEAD DECISION (a) on Mon 12-07.
2. **PR #1022** should drop `size_pool_ok`, `SIZE_POOL_RULE` and `all_u_pass` for `u1_u3_fail` when it rebases; it conflicts at the changed line. Its rule excludes an INCONCLUSIVE U1 or U2, which RL-20 V4-05 counts.
3. **PR #1027** needs a committed release test on its own branch with D's U3 INCONCLUSIVE in every C window; the release module is not on this base.
4. **One residual of round 2.** The desk's gate also fails when it cannot read its own member list (`members is None` in `align_v4_session.desk`). That is not recorded in desk.json, so the builder's re-derivation cannot see it. With `harvest_status: ok`, every other component of the desk's evidence-aware verdict is a recorded check.

## Tests

`tests/align/test_v4_d_u3_inconclusive_pool.py` (new; 17 tests).

Round 1 runs a committed synthetic W1 and C1 to C8 on the frozen manifest's roster with D's U3 INCONCLUSIVE:
- The production builder counts it, the arm's triage judges it and the series validator re-reads it: 7/7 a window, 56/56, `calibration_complete`, and the T1 arm admitted.
- U1, U2 or U3 FAIL bars.

Round 2 writes each desk as the production desk writes it (`light_triage.u_checks`, `session.full_desk_gate_pass`, the PILOT status rule):
- Every arm from W1 to T1 is admitted, and so is the R17 route.
- A U FAIL, another false gate check and a U check with no committed status each refuse.
- Unit tests run on a real `thermal_desk.window_report`.

PR #1039's body records the regressions, the mutants and the release probe on the tree merged with PR #1027.

## Process Trace

- Active stop card at start: none
- Skills/playbooks used: none
- Subagents / delegated sessions: none
- Worktrees / branches / PRs: `/Volumes/JW-EXT/jw-wt/c1-du3` on `fix/2026-12-05-c1-d-u3-eligibility`. Scratch worktrees under `/Volumes/JW-EXT/scratch/op-c1-du3-1205/tmp`: the base, trees merged with PR #1027 at the base and at the fix, mutant trees, and the round-1 head. PR #1039 (draft).
- Invocation manifest path, if any: none
- Ephemeral artifacts:
  - path: `/Volumes/JW-EXT/scratch/op-c1-du3-1205/tmp/probes/` (full-desk probe, release probe, mutant harnesses) and `logs/`
  - sha256 or stable id: none
  - promoted_to: PR #1039's body
  - not_promoted_reason: scratch probes on synthetic worlds; the committed tests carry the builder paths
- Stop state at end: draft PR open; reviews and CI on the final head owed; Mythos confirms the lead decision
