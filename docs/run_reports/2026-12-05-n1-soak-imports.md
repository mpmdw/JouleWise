# N1 soak imports, 2026-12-05

N1 edge v1's S0 smoke at pin `48ad76d32` refused at its soak (RUN_STATE 757) with
`ModuleNotFoundError: No module named 'scripts.align_v4_kit'` at
`scripts/cadence_r1_rehearsal.py:104` (`rearmed_member_bound_s`). This builder task (Claude Opus 5.5,
branch `fix/2026-12-05-n1-soak-imports`) finds every N1-reachable import that names something absent at
main, fixes the one that N1 reaches, and shows the soak computes what pin A (`2d347f721`) computes.

## Cause

- `scripts/align_v4_kit.py` has never been on main. PR #1007 (merge `dc2675e9b`) brought in
  `080c9b0fb` ("Import the pin-A cadence envelope and runtime sources"). That commit added
  `scripts/align_r1_rehearsal.py` with its lazy `from scripts.align_v4_kit import DEADMAN_FACTOR`, but not
  the kit. `5812bb353` then renamed the rehearsal to `scripts/cadence_r1_rehearsal.py`. RUN_STATE 757 says
  `f8977e1d3` deleted the kit. That commit is not on main, and it only edits the kit on the ALIGN line.
- The R1 driver's `_run` Popens the runtime first and then computes
  `segment_bounds(runtime_g0_timeout_s(argv), runtime_step_deadman_s(argv))` for every `--r1-kind`
  argv. It does this even when `--duration-s` sets the cap (the soak's case: cap = 1800 + 30). So the soak
  child raised after its runtime grandchild had started, and `_terminate` stopped the grandchild.
- #1007's soak test (`tests/test_n1_edge_harness.py`, `SoakTests`) patches `_run`, so no test reached
  `segment_bounds`. The kit preflight and `validate-kit` cannot see a lazy import.

## Fix

The fix is one import line. `rearmed_member_bound_s` now reads `DEADMAN_FACTOR` from
`joulewise.align.apple.cadence_r1_runtime` (`:85`, `1.13544`). The value is bit-equal to pin A's kit:
`0x1.22ac322291fb4p+0` in both, read from pin A's blob `7d5dd5af` by AST.
`scripts/align_v4_kit.py` is not added to main. It would not import there anyway: its top-level imports
name `km003c`, `r1_runtime` and `thermal_gates`, none of which is on main under those names.

The kit's frozen tree (489 paths) differs from pin `48ad76d32`'s in this one file only:
`scripts/cadence_r1_rehearsal.py` `59688d8e7d342b36bcebbb827e24c02d9196f9c4f546d7439ce9e285dd23b01c` →
`3f55a08e2aeb7fb96c21e592437eddf6dd78ede796819595fef9b12bbd419eb7`. Nothing under `joulewise/`, the
registration, its schema, `n1-edge-inputs.json` (`07cef064…`) or the soak config
`configs/align/v4/r1_runtime.json` (`bf2cb2e6…`) changes.

## Census (main `9cc876b53`)

The static pass covered the 488 Python files under `joulewise/` and `scripts/` that the kit freezes. It
listed every lazy import, `importlib` call, `spec_from_file_location` and subprocess script literal that
names something absent. It then ran a scope-aware call-graph reachability from the N1 entry points
(`n1_edge_kit`, `launch_cadence_span`, `cadence_legs_runner`, `n1_leg_runtime`, `n1_edge_analysis`).

| Site at main | Absent name | N1 reaches it? | Evidence | Disposition |
|---|---|---|---|---|
| `scripts/cadence_r1_rehearsal.py:104` `rearmed_member_bound_s` | `scripts.align_v4_kit.DEADMAN_FACTOR` | **Yes**, every soak (`_run` → `segment_bounds`) | S0 traceback; real soak drive fails at main, passes at fix | **Fixed**: runtime's `DEADMAN_FACTOR`, bit-equal |
| `cadence_r1_rehearsal.py:1163` `w1_inter_member_idle_s`, `:1260` `night_worst_case_s` (`joulewise.b6.plan_inputs`), `:1418` `l1_evaluation`, `:1681` `run` (`r1_g0_timeout_s`) | `scripts.align_v4_kit`, `joulewise.b6` | No: the R1 night driver (`run`/`main`) only | static: unreachable; sentinels uncalled in the soak drive | Left (pin-A night code) |
| `joulewise/align/apple/cadence_r1_registration.py:385` `_amendment_chains`, `:516` `validate_receipt`, `:571` `require_registration`, `:581` `derive_u3`, `:600` `validate_u3`, `:774` `desk_diagnostics` | `scripts.align_v4_kit`, `v4_battery`, `v4_u3` | No: N1's soak passes `bound_config`, which skips the W1 registration path | static; sentinels | Left |
| `joulewise/align/apple/cadence_thermal_desk.py:314` `identical_pair` | `v4_registration.u3_margin` | No | static; sentinel | Left |
| `joulewise/align/apple/cadence_r1_runtime.py:1564` `make_backend` | `tests.align.r1_synthetic` | No: only for a non-production config; N1's soak config is `production` | test | Left |
| `scripts/align_r1_part_c.py` (68 rows), `b6_r12_orchestrate.py` (11), `b6_r12_runtime.py` (2), `bytes_oos_*.py` (4), `p1_explore.py` (2) | Part C, B6, BYTES modules | No: no N1 process imports these files | static; audit logs | Out of N1 scope |
| `mlx`, `mlx_lm` (8 rows), `transformers` (1) | third-party | Leg child only, from the MBP's pinned venv | not a main-vs-pin difference | n/a |
| `launch_align_r0.py:232` `launch` runs `scripts/align_r0_checks.py` | file | No: `launch_cadence_span` forwards only `handoff`/`preflight`/`clear` to it | code read | Left |
| 145 path strings in N1-loaded modules (mostly `cadence_r1_registration`'s executed-source lists; `runtime_argv_from_inputs`'s `align_r1_runtime.py`; `run_align_r1_smoke.part_argv`) | files | No: hash lists and non-N1 branches only (`bound_config` set) | code read | Left |
| Dynamic loads in N1-loaded modules (`identity_pins` mint script, the runtime's inventory reader, the analysis's enclosure script, `joulewise.adapters` lazy getters) | none absent | Yes | all targets exist at main | — |

## Dynamic drives (Air, hardware, meter and weights stood in)

The drives ran with an audit `sitecustomize` on `PYTHONPATH`. Its finder logs every import lookup in every
process, and its hook logs every uncaught exception. Only the R1 runtime grandchild got a hardware
stand-in: a fake clock, stubbed host commands and a 28.0 °C SMC reader, as in #1007's test. The
registration read pointed at a missing file.

| Drive | At main `9cc876b53` | At the fix `de66e20c7` |
|---|---|---|
| Soak: `production_deps(...).run_soak` → `run_child` → `cadence_legs_runner.py soak-child --n1-inputs-sha256` → real `_run` → `cadence_r1_runtime.py` grandchild | `SpanRefusal: soak exit 1`, same traceback as S0 | 3 processes, `soak_reference.json` written, 0 import misses |
| Leg: `run_leg` → `scripts/n1_leg_runtime.py`, S0 kit specs L001-L002 | (unchanged code) | reaches `prepare`: `model_identity_mismatch` (no weights), L002 `campaign_cooldown_evidence_missing`; only miss `mlx` |
| Leg with fake `mx` over the real mlx-lm 0.31.3 loop (op-gate-pr1007r2 probes) | — | 12 legs through the real controller, `write_n1_rows` and the #1008 readers, 0 misses |
| Receipt writer: `cadence_legs_runner.py mock` on the real S0 kit at `de66e20c7` | — | rc 0, 12 legs, `runner_receipt.json`, `n1_rows.jsonl`, `n1-smoke-checks.json`, 0 misses |
| Smoke gate: `python -m joulewise.n1_edge_analysis --smoke` on the real S0 kit (9 scenarios) | — | 9/9 as expected, 10 processes, 0 misses |

The leg children and the gate never load `cadence_r1_rehearsal`, `cadence_r1_registration` or
`cadence_r1_runtime`. Only the runner and the soak child do.

## Pin A parity

Pin A's own driver (`scripts/align_r1_rehearsal.py` and `scripts/align_v4_kit.py` at `2d347f721`) and the
fix were run on the N1 soak config. Every number is `float.hex`-identical:
`DEADMAN_FACTOR` `0x1.22ac322291fb4p+0`; `rearmed_member_bound_s(1580)` `0x1.c9ffd8adab9f6p+11`;
`segment_bounds(1200, 1580)` `0x1.683fec56d5cfbp+12` for all five kinds; `aba_leg_bound_s`
`0x1.2fffec56d5cfbp+12`; `release_segment_bound_s`, the twelve driver constants, the OS batch window
and the `idle_soak` phase plan; `soak_seconds` 1800; `r1_soak_cap_s` 1950; `_run`'s cap for the soak argv
1830.

The pin A and fix soak trees hold the same files. After masking start/end stamps and absolute paths:

- `soak_reference.json` and the sensor journal are identical.
- Every other difference is the runtime process's PID (the stand-in's census line), the file digests that
  follow from it, or the real wall time of the in-process soak (`os_load.wall_s` and the
  `required_samples` computed from it).

## Tests

`tests/test_n1_soak_imports.py` has 20 tests. At `9cc876b53`, 17 fail or error and the S0 traceback
reproduces line for line. At the fix all 20 pass, in about 1.3 s locally.

- **Values.** Pin A's kit constants are read from blob `7d5dd5af`. The test skips locally if the blob is
  absent, and fails under `CI`, where the checkout has the ALIGN branches. The soak numbers are compared
  to pin A's `float.hex` literals.
- **In-process drive.** The soak child runs with the real `_run`, and the runtime's `main` runs on the
  stand-in.
- **Process drive.** A real soak-child process and a real runtime grandchild run with a temporary
  `sitecustomize` stand-in. The test skips only when the host clock puts the soak inside the 11:45-13:15
  window.
- **Per-site sentinels.** There is one test per remaining site, with a spy proving the patch sees
  `segment_bounds`.
- **AST census.** It asserts the sentinel list covers every lazy absent import in the soak child's
  modules.

Run locally: `tests.test_n1_soak_imports`, `tests.test_n1_edge_harness`, `tests.test_n1_edge_inputs`,
`tests.test_host_command_sites`. All passed; one test skipped for absent tokenizer files, which it
already did before this change. `tests.test_shard_tests` was left to CI.

## What the lead redoes after merge

1. **New N1 pin.** The runner refuses unless HEAD equals the kit's `frozen.commit` and all 489 digests
   match. The new pin is a main commit that contains this PR, normally its merge commit.
2. **Kits.** Regenerate all five kits, the queue and the index with the runbook's `n1_edge_kit.py`
   command at the new pin. Every kit digest changes, because the frozen commit and one file digest change.
   The schedules are seed-derived and do not change. `n1-edge-inputs.json` (`07cef064…`) carries over.
3. **Freeze file.** `docs/registrations/n1_edge_v1.freeze.json` names `n1_pin` and the S0-S4 kit paths
   and digests. `n1_edge_analysis` refuses rows whose header `n1_pin` or `kit_sha256` differs from it. It
   needs a new freeze at the new pin. `analysis_commit` can stay `48ad76d32` if the lead wishes, because
   this PR changes nothing under `joulewise/`, the enclosure script or the registration.
4. **Amendment A2.** A draft is with the seat's report. S0 re-runs as a fresh smoke under A2. Whether
   that uses or spares the registration §10 retry is the lead's decision.
