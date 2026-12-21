# N1 edge v1 amendment A4 — schedule the decode boundary after the third S0 NO-GO

**Date.** Tuesday 2026-12-08, after the third S0 smoke and before any counted span. S1 had not armed when item 773 reported the NO-GO.

**Who ruled.** Research lead Mythos 5.2, 2026-12-07 10:10 PST, seat `dispatch-1207/mythos-n1-gap-ruling` (RL-253). This is the dated §12 deviation record for the prospective amendment under §10.

**Whether data existed.** The uncounted third S0 attempt (`n1-edge-v1-a3/cq-n1-edge-smoke-a1`, pin `1b958d692`, kit `f58e87d2…`) armed at 02:35:34 PST Monday and closed clean. RUN_STATE item 773 is the source for the following records.

- **Receipt.** SHA-256 `861dd9060e01a9ca769936220777e08f95849def96d6c64d9dff000c2b04adfb`. The receipt was non-mock with rc 0, 12 of 12 legs complete, feeds proven stopped and `RECEIPT_ENV_PREFLIGHT_RC0_BEFORE_SOAK=yes`.
- **Rows.** SHA-256 `56c574f981a8efe731af10b5ee8896d6b3066762b8fb81814d22226adec993ee`. The S0 span row is uncounted with a clean close and no span exclusion. All 12 runs completed, with zero exclusions.
- **Check.** `smoke_no_go`, `GATE_RC=1`, `S0_NO_GO`, `CHECK_DONE`. The close record has `ARMED_AT=1796639734 < RECEIPT_AT=1796643407 < CHECKED_AT=1796643551`.

Item 773 discloses reading only the runner's structural `n1-smoke-checks.json` under §10, as in items 757 and 766. The amendment uses the public item text.

**What the smoke showed.** `soak_pass`, `quiet_records_pass` and `phase_wait_pass` were true. All 12 phase waits overshot by 0.19–0.29 ms, within the 0–5 ms bar. `sync1000_gap_pass` was false. The four gaps were 1007.13 (L002), 1007.02 (L005), 1006.33 (L010) and 1007.47 ms (L011), against 1000 ± 5 ms. Sync0 gaps were 0.65–1.18 ms. Every sync leg recorded zero decode submissions before the fence.

At the A3 pin the sampler waited the full second after the fence and returned to the generator before it prepared the first decode step. The second sampler callback stamped `decode_submit` only after that preparation. The excess was systematic and consistent with post-idle host latency. Item 773 did not localize the excess between the first wake and the submission stamp. The fix uses one fence-anchored deadline regardless of that split.

## Rulings

1. **Command the gap.** PR #1052 sets the deadline once at fence return (`prefill_complete`, t_d) plus 1,000 ms. For sync1000 the sampler idles until 20 ms before that deadline and emits `gap_idle_end`. The stock generator prepares the first decode step, the sampler emits `decode_ready`, and a second blocking wait ends at the same deadline. The sampler immediately stamps `decode_submit` (t_r). If preparation overruns the lead, the final wait returns immediately and the existing bars judge the realized gap. The lead is fixed at 20 ms. Every bar remains as registered and none is derived anew.
2. **Departure from §3.1.** The single 1,000 ms sleep becomes two blocking waits ending 1,000 ms after t_d, with stock decode-step preparation between them in the last 20 ms. No model step is submitted before t_r. Include this sentence wherever the sync1000 arm is described in print: “The gap runs from the fence return to the host's submission call; the host prepared the first decode step during the gap's last 20 ms.”
   - `decode_submit` remains the pre-submission host bound with its existing metadata. `decode_submitted` records the first submission call's return for both sync arms. This controls the host stamp. The device start remains unmeasured by that stamp.
   - Sync0 has no added wait or `decode_ready`. Its idle-end witness is renamed, and it gains the post-submission witness. The native arm follows its existing path. The A3 timer and `critical_timer_check()` carry forward.
   - The Check relays `decode_prep_remaining_ms` and `submit_call_ms` ranges by arm from `n1-smoke-checks.json`. These additions have no decision bar.
3. **Preserve attempt 3.** Its systematic code defect is a §10 needed change. It remains a NO-GO with its root `/Users/edr/campaign-out/n1-edge-v1-a3`, clone `/Users/edr/code/jw-wt/n1-edge-1b958d69` and launcher job directory preserved in place. Attempts one and two are also preserved. Their files supply no inputs to the fresh smoke. The unused §10 retry attaches to the A4 pin and requires a dated lead disposition of an operational fault with the same pin, kit and gates. Refer a non-operational fourth NO-GO to the research lead before any further build.
4. **Move both commits.** The N1 pin and `analysis_commit` move from `1b958d692a1de3f6c68f6ad1b227599ba3c6767b` to `f5cc50b711504dab290e6336ba6ef36654a10c86`, the merge of PR #1052. As in A3 ruling 3, the close requires the `joulewise/` tree to agree with `analysis_commit`. PR #1052 changed `joulewise/adapters/n1_mlx.py` and `joulewise/adapters/n1_timing.py`, so the old analysis commit cannot serve.
5. **Use a new root.** Stage the regenerated artifacts under the new collection root `/Users/edr/campaign-out/n1-edge-v1-a4` using a fresh clone at `/Users/edr/code/jw-wt/n1-edge-f5cc50b7`. The root distinguishes the attempts. The five span IDs and queue plan IDs remain A3's.

## Freeze and kits

Two generations used the seed `n1-edge-v1/2026-12-04` and the existing not-before dates (S0 Dec 5, S1/S2 Dec 6, S3/S4 Dec 7). They gave identical bytes, with the same five schedules as A3. The queue expires 2026-12-10 at 11:00 PST under S-4.

| Artifact | SHA-256 |
| --- | --- |
| Index | `c2e7e4b809733bc0f8be27a20805d753326791d514f7bf3648a5bbc8dbab50b6` |
| Queue | `c26fd82c5c4a7109de70507c4a1fb0b6ed81a38d079019f84482d18e85a97ff3` |
| S0 `n1-edge-smoke` | `54c351620f8148c860550d5cbb6e702ca749ef69d9a6e8ef25ad2d38ad4a0bd1` |
| S1 `n1-edge-s1` | `944003f1dd764c65681c1378738cedcc365e96a6e25cdc2bec3f72d518747b92` |
| S2 `n1-edge-s2` | `c925a09dc5e67cfb67c9d4e0db2d758e6653d482a0dd0ec3fcfb36ee46f738bc` |
| S3 `n1-edge-s3` | `a873a6a53783dd39ba80dcf4937af256d6487b722082360678d52c26520d0bf9` |
| S4 `n1-edge-s4` | `39acf0b632237298e7dbe040c81b53e926ed6b0350d584fbf3d8b84577373475` |

The freeze at `docs/registrations/n1_edge_v1.freeze.json` binds the A4 pin and analysis commit, the regenerated five kits, the existing four configs, and Part 1 OS build `25G83`. Freeze SHA-256 `6fa30a8223f9be8a5b8df0abbee690fbdb8c9d93304ebd3c63944e4680ed8f18`. PR #1052 changed four frozen source paths. The full pin move includes five inherited paths from intervening main commits, recorded in the run report. The registration, inputs, configs, schema and frozen analysis are byte-identical across the pins.

## Conditions for issuing the fresh S0

1. **Pin and freeze.** A4 and the regenerated freeze are on main with the reviewed bytes. CI is green on the final head.
2. **Rehearsal.** PR #1052's R0–R5 meet the ruling's conditions, including random-weight real-MLX parity and honored timing bounds. The independent executing Opus review reruns R2, R3 and R5.
3. **Timer Preflight.** A3 condition 3 carries forward. Before each census the MBP's pinned Python runs `critical_timer_check()` from the pin. The Preflight requires one JSON line with `"ok": true`, `"waits": 1` and `"refused_timer": "OSError errno 22"`. The 0.65 s wait must complete 0–5 ms late with one timer wait, and the malformed registration must refuse.
4. **Whole-item drives.** Run them serially with the real clock and A3's stand-ins. The generator's first decode preparation and first `async_eval` cost 8 and 6 ms after at least 0.5 s idle, and 1 and 2 ms otherwise. The A4 item must give `S0_GO`. Item 769 at `1b958d692` must give `S0_NO_GO`, with `sync1000_gap_pass` the only false summary boolean.
5. **Environment and Check.** A3 condition 5 carries forward. S0 GO requires the receipt's admitted `environment_preflight` step, with rc 0, before `soak`. Relay the two structural timing ranges by arm at Check. The harness remains PROVISIONAL through S0.

**Schedule.** Under S-3 and S-4 take the first lawful band after active fences and their Checks. BYTES item 781 has priority while its fence is armed. Apply the 60-minute S-3 separation to the whole BYTES operation before any issued N1 T0 and keep the Thursday 11:00 PST expiry. Refer a missed final band to the lead.

## Ruling G (research lead, 2026-12-08, RL-260)

1. **Correction to A1, recorded here and not by editing A1's file.** A1 line 5's "PR #1008" is PR #1007; #1008 is the registration and the frozen analysis.
2. **A1 item 2, amended.** After A1's disclosure sentence, add: "N1's D42 runs therefore do not include the first-use kernel dispatch that Part 1's measured D42 prefill carried." The disclosure prints in every D42 cell paragraph that carries an estimate, beside the registered D42 limitation, and in any published use of N1's E1 for a D42 cell.
3. A1 to A3 are confirmed as issued. A4 is recorded as ruled on 2026-12-07 10:10 PST (RL-253).
