# W1 registration: Stage A gate, second signing (RL-247)

Verdict: ADMIT

- **Gate.** The gate of RL-247 §1.4 on the bound diff of W1's re-sign, by the number test of RL-247 §1.2. Under §1.4's last paragraph, and by the lead's decision, the re-sign carries PR-A alone. PR-B (#1025, the desk-seal fix) is not in it, so W1's public views are held (section 5).
- **Reviewer.** Claude Opus 5.5 (`claude-opus-5-5`), seat `op-w1gate-pra-1205`, 2026-12-05. This is an executing seat; no earlier round on these PRs was in its context.
- **Standing.** PR-A's commit names Claude Opus 5.5 as the builder who finished it after Sol 6.2. This seat is the same model. RLD:22548 asks for a gate seat of a model that did not build the thing reviewed. The lead decides whether this report stands as the gate.
- **Ruling.** RL-247, in `docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md` on the branch `audit/2026-11-10-fable` at `a3b1c4f8e`, RLD:30996-31355.
- **A**, the first signing commit, which the void receipt names: `61a28284e42182beb861eead48cb26664ad937c4`.
- **Reviewed heads**, both against `ops/2026-11-28-w1-receipt` at `63fe921859ae75ae791089b427ecb00053fb7362`:
  - PR-A #1024, the session fix: `673e71555943ea94ee68ab62c04f67ac9cc8bff8`.
  - PR-C #1026, the harvest print, outside the signed set: `b44cbb7a31985bc01d0e2e12c2e0826410de6909`.
- **Signing commit.** The commit that merges PR-A and PR-C and adds section 6's records. This report is one of that commit's files, so it cannot name the commit's id. The receipt names it.

## 1. What the verdict covers

The bound diff from `A` to a signing commit that merges the two heads above onto the receipt branch, adds section 6's records, and holds whatever step 1 regenerates. Step 1 regenerated nothing at the merged candidate (section 2, part 1). Any other changed bound path returns to the research lead before the receipt is signed.

**RL-227's verdict carries on every blob unchanged since `A`.** Of the 337 bound paths, two differ between `A` and the merged candidate: `scripts/align_v4_session.py` and `docs/align/v4/DEVIATIONS.md`. Their diff is read in section 2. The first gate file, `docs/align/v4/W1-STAGE-A-GATE.md`, is unchanged byte for byte (sha256 `41e0523e2bf1be88bf7ef82350709e3958ba166247aaa5538f4dd548e7bfac0a` at `A` and at both heads).

## 2. PR-A #1024: the number test, one row a hunk

`scripts/align_v4_session.py` (SES) has sha256 `037753232e5355c0ecf26a7b76e221d554798e627eeee731941f0c535344c0ee` at `A` and `d48c2911a7f48c97bb56c897083c678f3656bbfff61a219a25e05f00c3ac000b` at the head. `docs/align/v4/DEVIATIONS.md` (DV) has `83d01eb2d1b9a6bdfef02172f4ab037edb43d33c06cca9d2ac21c938a4257ed5` at `A` and `92462ad87474e56e7805ffbc6568d4290df40d89abc58efbd6f9e656bd7da56f` at the head. Lines below are at the head.

| # | Hunk | Fix | 1 Paths | 2 Records | 3 Views | 4 Refusals | 5 The fault |
|---|---|---|---|---|---|---|---|
| 1 | SES:51-58, new `kit_root_notice(source)`: one `realpath` comparison, no import added | N1-15's condition (RL-247 §1.1) | Pass: a source file | Pass: writes nothing itself | Pass: no view | Pass: no check; no test changed | Pass: rows 2 and 5 record it |
| 2 | SES:116, prepare records `prepare_kit_root` | N1-15's condition | Pass | Pass: `session.json` gains only `prepare_kit_root`, named in the PR body before the run | Pass | Pass: no check | Pass: recorded `true` for the source checkout |
| 3 | SES:1549, `arm_checks` gains `artifact_root=None` | N1-2 | Pass | Pass: default keeps `A`'s behaviour | Pass | Pass: see row 4 | Pass: see row 4 |
| 4 | SES:1644, the arm hashes `artifact_root or measurement_root` | N1-2 | Pass | Pass: equal digest and equal arm record on a plain checkout | Pass | Pass: a planted bound byte moves the digest at the head through the view; at `A` it moves on a plain checkout and not through the view | Pass: through the view `A` hashes the all-missing set, the head hashes the source checkout |
| 5 | SES:1914, install checks the kit and registration at `state.get('source_measurement_root') or measurement_root`; SES:1918 records `install_kit_root` | N1-1; N1-15's condition | Pass | Pass: `session.json` gains only `install_kit_root`, named in the PR body; arm and dwell records equal | Pass | Pass: a planted bound byte is refused at `A` and at the head; a series session with no source root is refused at both | Pass: `A` refuses "W1 is not registered" through the view; the head installs and reaches the arm |
| 6 | SES:2228, `_arm_and_install` passes `artifact_root=binding_root` | N1-2 | Pass | Pass: on a plain checkout `binding_root` is the measurement root | Pass | Pass: as row 4 | Pass: as row 4 |
| 7 | DV:64, row `NEON-N1-ARM-ROOT` | RL-247 §1.5 | Pass: DV is allowed | Pass: no output | Pass | Pass | Pass: byte-equal to RLD:31146 |

**Part 1, paths.**
- `git diff --name-only` over the 337 bound paths, evaluated from the registration module's code: empty from `A` to `63fe92185`; SES and DV from `A` to PR-A's head and to the merged candidate; empty from `A` to PR-C's head; DV alone from `e0242030576e41d19e37dcd7e319611ed5ce7050` to `A`. The registration module is unchanged at every commit named, so the bound list is the same.
- No number file is touched.
- **Step 1.** At the merged candidate, from a clean checkout, the kit generator and the plan-template regenerator write no changed file (`git status --porcelain` empty), as they do at `A`. The lead's step-1 tool itself is not in the repository and was not run. `align_v4_kit.py --check` there refuses on the void receipt ("digest drift … strict tier: re-register"), as it should.

**Part 2, records.** Same input for all runs: a real clone of the merged candidate with the receipt re-issued locally at that commit, as signing will do. `A`'s code ran twice and the head's once.
- **Install and arm, on a plain checkout,** with and without a recorded source root. Forty-eight fields differ between `A`'s two runs: clocks, timing receipts and span ids. They were set aside. Outside them, the only difference is `session.json.install_kit_root`. The arm record and the dwell record are otherwise equal. The arm digest is the same in all three runs.
- **Prepare.** `pilot.prepare` was replaced by a fixed staged state; that code is unchanged by PR-A. `A`'s two runs are equal. The only difference is `session.json.prepare_kit_root`.
- RL-247 names the arm record's `next_arm_triage.derived.artifact_set_sha256`. It does not differ on a plain checkout and differs by design through the view, where `A` does not complete.

**Part 3, views.** No hunk touches a sealed public view or its writer. `PILOT.json` takes only `session_id` from `session.json`. Session and arm records are not public views.

**Part 4, refusals.** No existing test file changes; PR-A adds one test module.
- **Install's kit and registration check (row 5):** one byte appended to a bound source file.
  - `A` on a plain checkout refuses with "registration_receipt digest drift: … (strict tier: re-register)".
  - The head on the launch view refuses with the same message.
  - A T1, C2 or D1 series session with no `source_measurement_root` raises `KeyError` before any host call at both `A` and the head.
- **The arm digest (rows 3, 4 and 6):** one byte appended to bound `scripts/run_night.py` after install.
  - At the head, through the view, the arm's digest moves from the HEAD digest.
  - At `A` on a plain checkout it moves too.
  - At `A` through the view it stays at the all-missing value. That is N1-2.

**Part 5, the fault.** The source checkout is a real clone with the W1 kit, registration and receipt as committed. The launch view is built by the real `bytes_h_session.measurement_view`. `install`, `_arm_and_install` and `arm_checks` run whole. Only host and hardware seams are stubbed: the host-state directory through the code's own seam, pmset and launchctl, the clock-frequency preflights, the volume census, the battery read, the meter probe and watchdog acceptance. The packet builder is a recorder.
- **At `A`'s bound bytes:**
  - None of the 337 bound files can be read through the view.
  - The view's digest is the all-missing value (`876875ea…`).
  - Install refuses: "registration_receipt.json missing or unreadable; W1 is not registered".
  - `A`'s arm on the view, called directly, hashes the all-missing value.
- **At the head:**
  - Install passes its kit and registration checks at the source and reaches the arm.
  - The arm hashes `artifact_set_digest_at` of the source's HEAD, not the all-missing value.
  - `install_kit_root` records `in_source_checkout: true`.
  - Every remaining refusal comes from the harness's empty packet and absent battery log.
- **No third site.** On the repository's synthetic packet scenario, these all return the same result through the view as on the source: the real packet rebuild, the record-commit check, the record-binding check, the held-window check, the Git evidence and the committed digest. Only the artifact-set digest differs.
- **PR-A's own test** (`tests/align/test_v4_neon_arm_root.py`) fails at `63fe92185` with two errors and one failure, and passes at the head.

## 3. PR-C #1026: outside the signed set

RL-247 asks one ordinary cold review for it (§1.3). The five results are given for completeness.

| # | Hunk | 1 Paths | 2 Records | 3 Views | 4 Refusals | 5 The fault |
|---|---|---|---|---|---|---|
| 1 | `scripts/align_v4_harvest_off.py:623-625`, `printed()` for `pack` and `unpack` | Pass: the script and its test are not among the 337 bound paths; bound diff from `A` is empty | Pass: `cmd_pack` and `cmd_unpack` return the same dicts; the transport manifest and unpack receipt are unchanged | Pass: stdout loses `bytes` and `payload_bytes` and gains the constant `sizes` marker that `reduce` already prints; `files`, `elapsed_s` and the digests stay, as RL-247 §1.3 keeps `elapsed_s` | Pass: no check touched; no test changed | Pass: the new test, on real finalize, pack and unpack, fails at `63fe92185` (pack prints both totals) and passes at the head |

The print is correct as RL-247 §1.1 and §1.3 state it.

## 4. The second re-sign: no arm, run, Part C or smoke loads SEAL

This checks RL-247 §1.4's claim by a static import walk over every module under `joulewise/` and `scripts/` at the merged candidate. Imports inside functions are told apart from imports at module level. The entry points walked:
- the arm, install and install-only rehearsal: `align_v4_session`, `bytes_h_session`, `align_pilot_session`, the packet builder, the series module and the kit;
- the night spine and the endpoint;
- the two Part C scripts;
- the smoke;
- prequalification;
- every Python program in `v4_registration.STRICT_SCRIPTS`.

**At module level, no entry point's import closure holds SEAL.** Its one module-level importer is `rl176.py`, which no entry point reaches.

**SEAL is reached only through imports inside seven functions:**
- `align_v4_session.desk` and `powermode_desk_check`;
- `align_pilot_session.desk` and `_desk`;
- `km003c.seal_non_benign`, which only `powermode_desk_check` calls;
- `align_v4_thermal_desk.main`;
- `align_v4_w1_synthetic.desk_oracle_input`.

None of the seven is called by any of these:
- install or the arm;
- the night: `b5.driver` takes only `_probe_meter_live` from the session script;
- the smoke: its prepare child, the install CLI, the night-agent installer, the prequal probe and `run_night`;
- Part C: it takes `member_record` from `joulewise/align/apple/thermal_desk.py`, which does not import SEAL;
- prequalification: prepare, the install CLI and watchdog acceptance.

The Part C scripts and the smoke bind no artifact-set digest or receipt identity. **The claim holds.** The desk, `triage`, the thermal desk and the synthetic oracle do load SEAL; they are what section 5 holds.

## 5. The anti-hindsight list

Lines 1 to 14 stand as `W1-STAGE-A-GATE.md` §4 has them.

| # | Change | Ruling |
|---|---|---|
| 15 | The Neon fix: a W1 install and arm read the registration and the code identity at the source checkout. W1's public views are held: no triage or desk runs on W1's bundle until a re-signed receipt carries the seal fix. Not analysis rules. | RL-247 §§1.3-1.4 |

## 6. Conditions

All of these are records. None changes reviewed code.

1. **DV in the signing commit:**
   - PR-A's row `NEON-N1-ARM-ROOT`, which is byte-equal to RL-247 §1.5;
   - in place of `NEON-N6-2-SEAL`, the row `NEON-N6-2-HELD`, verbatim from RL-247 §1.5 (RLD:31152).
2. **RL-247 §1.2 items 3 to 5:**
   - step 1 at the signing commit, from a clean checkout, to its fixed point;
   - the three-blob check, the census, and CI green on the merged head;
   - the receipt, `--check` exit 0 and the file list's changed rows;
   - the record that the Stage B paths have the same blobs as at `A`.
3. **The hold (RL-247 §1.4; RL-149 §3 item 4).** Nobody runs `triage --out`, `align_v4_session.desk` or any seal path on W1's bundle until a second re-signed receipt carries the seal fix.
4. **N1-15's condition (RL-247 §1.1).** Each v4 prepare and install notice records the session's `prepare_kit_root` or `install_kit_root`, which hold the session script's resolved path and whether it lies in the source checkout.
5. **What was owed already, at the exact head:** Part C, the install-only rehearsal, prequalification and the smoke on the MBP, and step 6's install and arm dry run on the Air.

## 7. Observations, not failures

- **Plan read.** Install reads `collection_plan.json` through the view (SES:1917, unchanged) after it checks the kit at the source. In a view made by `prepare`, the view's kit directory links to the source's, so the two are one file. A view altered after `prepare` is not checked again here. On every input where `A` completes, the two roots are one directory.
- **C and T arms.** The ruled N1-2 expression also changes a C or T arm on a launch view, from the all-missing value to the source's digest. That is not W1's path, and those windows arm on a later receipt. C1 keeps its own branch unchanged.

## 8. Not covered

- **Out of scope:** PR-B and any seal path.
- **Not run:**
  - the lead's step-1 tool;
  - the Air dry run, Part C, prequalification and the smoke;
  - CI on the merged candidate (PR-A and PR-C each have green CI on their own heads);
  - the whole suite (targeted modules only were run).
- **Data:** no custody, energy, power, meter, transcript, withheld, key, sealed, restricted or registration-value data was opened, and nothing under the night roots. Production code read the committed registration files of a scratch clone in process; no value from them was printed.
