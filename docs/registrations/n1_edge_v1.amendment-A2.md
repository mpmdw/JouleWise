# N1 edge v1: amendment A2, the N1 pin after the first S0 NO-GO (lead, 2026-12-05)

**Date.** Saturday 2026-12-05, after the first S0 smoke attempt and before any counted span. No counted span has armed.
**Who ruled.** The lead (Claude Opus 5.5), under the standing authority to rule on preregistration changes, recorded publicly per §12. This file is the §12 deviation-log entry: date, reason, who ruled and whether data existed. As for A1, the research lead (Mythos 5.2) reviews it in its batch from Mon 2026-12-07 21:00 PST.
**Whether data existed.** The first S0 attempt (`cq-n1-edge-smoke-a1` at pin `48ad76d32`, kit `b48fa81e…`) armed at 13:17:14 Sat and refused at its soak (RUN_STATE 756 and 757). No leg started. It produced no completed leg, no run bundle, no leg measurement and no analysis record. Its disclosed artifacts are structural:
- the span row: `S0`, not counted, `close_status` `not_clean`;
- 12 run rows, all `not_started` (rows sha256 `8c11fde35757c0dc762609f7c5159a760bb3071506448deeb21fc0f3493df647`);
- the terminal runner receipt: rc 2, `REFUSED`, `0/12 legs run`, every feed proven stopped (receipt sha256 `9faf57b82e8bfff6ebf03c2ca3c40e200a3c9601fe6ddad9ffb397f39ec06fd8`);
- the smoke gate's `smoke_no_go` (gate rc 1).

The span's feeds were active. The meter feed started, which `MeterFeed.start` reports only after a fresh sample batch (`scripts/run_align_r1_smoke.py:228-247`), and it ran through the display dwell and the soak: item 757's receipt line records the meter present, 1,515 polls and proven stopped. Those samples and the span's other files remain unopened by this amendment and are preserved where they are. Item 757 also discloses that the magistrate read the tail of `n1-smoke-checks.json` and `soak.stderr.log` to find the cause; no leg had run, so neither held an energy, power, timing or phase value.

**What the smoke showed.** §10 requires an amendment the smoke forces to name what the smoke showed. The S0 soak child raised `ModuleNotFoundError: No module named 'scripts.align_v4_kit'`, and the span refused before its first leg. In its default-cap branch, which the soak takes, `_run` in `scripts/cadence_r1_rehearsal.py` computes `segment_bounds`. Through `rearmed_member_bound_s`, that read `DEADMAN_FACTOR` from `scripts/align_v4_kit.py`, a file that exists only on the ALIGN line (pin A `2d347f721`) and has never been on main. The kit preflight and `validate-kit` cannot see a lazy import, and #1007's soak test replaced the function that holds it.

**What the review found that the smoke never reached.** Sol's executing review of PR #1041 (round 1, 2026-12-05) ran the import-fixed runner on synthetic inputs and found a second code defect. No N1 step produced the campaign environment preflight that the controller reads as `JOULEWISE_CAMPAIGN_PREFLIGHT_JSON` (`joulewise/controller.py:1191`). Idle admission therefore admitted L001 without reference provenance, L001 wrote no cooldown anchor, and L002 to L012 failed with `campaign_cooldown_evidence_missing`. The smoke gate's cooldown predicate (§10) could never pass. Both defects are code defects at the pin, not operational faults.

**Rulings.**

1. **The campaign preflight.** N1 adopts the Part 1 / pin-A campaign preflight mechanism as built in PR #1041. As built, it is Part 1's own producer, `campaign_environment_preflight` in `scripts/run_campaign.py`, unchanged:
   - it runs once per span, after the display step and dwell and before the plan and the soak (Part 1: once per campaign, after the lock and before member 1);
   - under the policy that the inputs manifest binds by digest (`configs/campaign_policies/quiet_mac_p2_b5.json`, `ba0f7b7f…`), with no quiet-mode arming (the runner's display step has already slept the display) and no override;
   - the runner writes the record once to `n1-environment-preflight.json` in the span, records its sha256 in the receipt step `environment_preflight`, and passes the same compact JSON to every leg in `JOULEWISE_CAMPAIGN_PREFLIGHT_JSON`, which the controller binds to the policy hash;
   - a preflight that is not admitted stops the span before the soak.

   The registration specifies Part 1's idle admission and cooldown and named no preflight step; this ruling names it. Pin A's cadence filler (`cadence-legs-v1`) runs no campaign preflight, as PR #1041 records, so N1's legs follow Part 1's member path.
2. **The first attempt.** The first S0 attempt (`cq-n1-edge-smoke-a1` at pin `48ad76d32`) is preserved as a NO-GO under §12, with the artifacts listed above. Its cause is a code defect, so it falls under §10's "needed change" clause, and this amendment is that prospective amendment. It is not the single §10 retry. The amended S0 is a fresh smoke, and the §10 retry slot stays unused: the amended S0 keeps §10's single retry for a lead-dispositioned operational fault at pin `e8858b3fd`, with the same kit and gates. Nothing from the first attempt is reused.
3. **The pin.** The N1 pin moves to `e8858b3fd83d4cf2368f178ee713a5f98c0d6598`, the merge of PR #1041. `analysis_commit` stays `48ad76d32e282a52a66b2e9b451130085933fe51`, because the frozen analysis accepts it:
   - Every file the analysis binds to `analysis_commit` is identical at the new pin: `git diff --quiet 48ad76d32 e8858b3fd -- joulewise scripts/paper/partial_record_enclosure.py docs/registrations/n1_edge_v1.md` passes.
   - `48ad76d32` is an ancestor of this amendment's freeze commit.
   - The real `_analyse_committed` of the pinned analysis, run in a scratch clone on a synthetic freeze commit holding this freeze file and a synthetic close commit, passed every identity check (`_freeze_identities` against a collection root with the five new kits and the four configs, the registration bytes, `check_registered_pins`, the `joulewise/` and enclosure diff) and `_close_selection`, and selected `cq-n1-edge-s1-a1` for S1. Only the row reader and the estimator were stubbed, because no S1 rows exist. The same run with `analysis_commit` set to `e8858b3fd` also passed; the registered commit is kept.
4. **The first attempt's files stay untouched where they are.** That is `/Users/edr/campaign-out/n1-edge-v1` with everything in it, the clone `/Users/edr/code/jw-wt/n1-edge-48ad76d3`, and the launcher job directory under the fence root. They are never offloaded, moved or edited.

**What changed in the code (PR #1041).** From pin `48ad76d32` to pin `e8858b3fd`, the N1 kit's 489-path frozen map (477 Python files, 11 shell scripts and the schema) changes in two files only:
- `scripts/cadence_r1_rehearsal.py`, `59688d8e…` to `3f55a08e…`: `rearmed_member_bound_s` reads `DEADMAN_FACTOR` from `joulewise/align/apple/cadence_r1_runtime.py`, which holds the same constant with the same float bits as pin A's kit (`0x1.22ac322291fb4p+0`);
- `scripts/cadence_legs_runner.py`, `5e475f83…` to `2a2519e1…`: the N1 runner kind runs the preflight of ruling 1.

The following are byte-identical between the two pins: `joulewise/`, the registration, its schema, the inputs manifest (`07cef064…`), the soak config, the campaign policy and the four N1 configs. In Sol's pin-A comparison every soak bound, cap and constant matched in `float.hex`.

**Pins.** The five kits, the queue and the index were regenerated at `e8858b3fd` with the registered seed `n1-edge-v1/2026-12-04` and the same date plan as before: S0 2026-12-05, S1 2026-12-06, S2 2026-12-06, S3 2026-12-07, S4 2026-12-07 (not-before dates), queue expiry `2026-12-10T11:00:00-08:00`. Two generations gave identical bytes. The five seed-derived schedules are unchanged.
- Kit index `a544f026306d9d1a5ed8966b0f1de9f262435cfc0c7b0b12c5963b3159aec9be`; queue `5f1020a3f3af1bd478ea477ba618e6085b1458e45dd7ea3c094f5f8e596f493c`.
- S0 `8bca3fb896ae67aceab6dce10a9a6048fcf9f4270f07cd021aee9975f9c93a63`
- S1 `cb9041a0c84785c60dea8e9a94ef8c76a49725a42634f7ece17d32da3ff4a72c`
- S2 `563c5eb4b94ba0cde73e8f3520475eae36f6d2dd48d94f3ac9dfb1b9ca81eec9`
- S3 `db7531355a64e13a093450528c274400ce9cf9998501724c44b51bcada888867`
- S4 `4f3bb298bb05cb1b055109782416555421df3dbeaf12894e150165c9960e4578`

The freeze record `docs/registrations/n1_edge_v1.freeze.json` is re-recorded in the same commit as this amendment, with `n1_pin` `e8858b3fd`, these kits, the same four configs and `part1_os_build` `25G83` (file sha256 `4b8e0a864c3df4dd692677f99c0fb5dd5d436e5f7cd8b6e15ff61779783d1f58`). Every kit and freeze at `48ad76d32` is void for counted spans.

**Where the amended spans write.** The amended spans use a new collection root, `/Users/edr/campaign-out/n1-edge-v1-a2`, and a new clone, `/Users/edr/code/jw-wt/n1-edge-e8858b3f`. Attempt names stay the queue's plan ids (`cq-n1-edge-smoke-a1`, `cq-n1-edge-s1-a1`, and so on):
- the regenerated queue authorizes attempt 1 of each span, and the launcher refuses any other (`verify_n1_queue`); the output directory name is not bound to the queue, so the plan id is kept;
- the close reader takes only the S1 to S4 slots, requires unique attempt ids and rows paths ending in `<id>/n1_rows.jsonl`, and requires every counted arm after the freeze commit; the first attempt is an S0 attempt and never enters the close manifest;
- the S0 item's guards (`n1-base-exists`, `output-exists`, `already-armed`) and the launcher's "campaign output must be a new record directory" act per root, so the old root's records cannot be overwritten, and a new root never meets them.

The two S0 attempts are therefore named by root and pin: `n1-edge-v1/cq-n1-edge-smoke-a1` (pin `48ad76d32`, kit `b48fa81e…`, NO-GO) and `n1-edge-v1-a2/cq-n1-edge-smoke-a1` (pin `e8858b3fd`, kit `8bca3fb8…`).

**Conditions for re-issuing S0.** S0 runs again as a fresh smoke under this amendment once all of these hold:
1. The pin contains both PR #1041 changes (`e8858b3fd` does).
2. The freeze, the five kits and the queue are regenerated at the pin (above).
3. A synthetic end-to-end S0 has passed at the pin through the S0 item's own Arm block, to the registered gate's GO. The permitted stand-ins are: hardware, the meter, weights and MLX; the launchd bootstrap and bootout; the host's process observation (the agent census and the Arm block's `ps`); the volume census; and Spotlight's STOP/CONT, no-oped so a shared machine's Spotlight is not frozen. Everything else runs as committed at the pin. The result is recorded in `docs/run_reports/2026-12-05-n1-a2-reissue.md`.
4. The S0 run sheet checks that the receipt's `environment_preflight` step has rc 0, was admitted, and comes before `soak`, and S0's GO requires it.

The registration file (`docs/registrations/n1_edge_v1.md`) and the frozen analysis are not edited. This file is the dated record that §12 asks for.
