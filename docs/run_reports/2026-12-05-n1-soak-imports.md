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
- The R1 driver's `_run` Popens the runtime first. In its default-cap branch it then computes
  `segment_bounds(runtime_g0_timeout_s(argv), runtime_step_deadman_s(argv))`. That branch covers every
  `--r1-kind` outside its fixed-cap table (calibration-pre, calibration-post, harvest), and it includes
  the soak. It computes the bounds even when `--duration-s` sets the cap (the soak's case: cap = 1800 + 30).
  So the soak child raised after its runtime grandchild had started, and `_terminate` stopped the
  grandchild.
- #1007's soak test (`tests/test_n1_edge_harness.py`, `SoakTests`) patches `_run`, so no test reached
  `segment_bounds`. The kit preflight and `validate-kit` cannot see a lazy import.

## Fix

The fix is one import line. `rearmed_member_bound_s` now reads `DEADMAN_FACTOR` from
`joulewise.align.apple.cadence_r1_runtime` (`:85`, `1.13544`). The value is bit-equal to pin A's kit:
`0x1.22ac322291fb4p+0` in both, read from pin A's blob `7d5dd5af` by AST.
`scripts/align_v4_kit.py` is not added to main. It would not import there anyway: its top-level imports
name `km003c`, `r1_runtime` and `thermal_gates`, none of which is on main under those names.

Round 1 compared the N1 kit's 489-path frozen map at pin `48ad76d32` with the round-1 head `bdf2e5806`. It
differs in this one file only (Round 2 adds the runner; see below):
`scripts/cadence_r1_rehearsal.py` `59688d8e7d342b36bcebbb827e24c02d9196f9c4f546d7439ce9e285dd23b01c` →
`3f55a08e2aeb7fb96c21e592437eddf6dd78ede796819595fef9b12bbd419eb7`. Nothing under `joulewise/`, the
registration, its schema, `n1-edge-inputs.json` (`07cef064…`) or the soak config
`configs/align/v4/r1_runtime.json` (`bf2cb2e6…`) changes.

## Census (main `9cc876b53`)

The static pass covered the kit's 489 frozen paths: 477 Python files and 11 shell scripts under
`joulewise/` and `scripts/`, plus the pinned schema. It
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

In the synthetic soak run (stand-in sensors), the pin A and fix soak trees hold the same files. After
masking start/end stamps and normalizing absolute paths:

- the synthetic `soak_reference.json` and sensor journal are identical.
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
  `sitecustomize` stand-in. (Round 2: the soak child's local clock is pinned and the skips are gone.)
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
4. **Amendment A2.** A draft is with the seat's report. S0 re-runs as a fresh smoke under A2. Round 2
   corrects the draft. §10's retry covers only a lead-dispositioned operational fault with the same pin,
   kit and gates. A code defect that needs a new pin goes back to the lead under §10's needed-change
   clause. The lead disposes of the first attempt and states the retry rule for the amended S0.

## Round 2 (Sol review of `bdf2e5806`: CHANGES_REQUIRED)

The lead widened the scope to "N1 S0 runs clean end to end on the Air". Sol's review is in
`/Volumes/JW-EXT/scratch/sol-review-pr1041-1205/REPORT.md`.

| Finding | Disposition |
|---|---|
| HIGH: no N1 step supplies `JOULEWISE_CAMPAIGN_PREFLIGHT_JSON`, so L002-L012 fail `campaign_cooldown_evidence_missing` | Fixed in `a7361e187` (below); proved end to end on the Air |
| MED: A2 said no row exists; preserve the first NO-GO; add the cooldown blocker to the re-issue conditions | Fixed in the seat's A2 draft (structural artifacts, §12 preservation, §10 disposition, re-issue conditions); the research-lead sentence is dropped |
| LOW: the process test reads the host clock and has two skip branches | Fixed in `c60f61b64`: pinned out-of-window clock, plus an in-window control; no skips |
| NIT: comparison endpoints, "synthetic and path-normalized", the default-cap branch of `_run`, "488 Python files" | Fixed in this report, the PR body and A2 |

### How pin A's filler and Part 1 supply the preflight

- **Pin A's filler (`cadence-legs-v1`) supplies none.** Its legs run `cadence_leg` → `r1_runtime.run_member`,
  which calls `run_benchmark` with no campaign policy environment: no idle admission, no Part 1 cooldown,
  G0 thermal references instead. Its LaunchAgent job sets only `PATH` and `LC_ALL`, at `2d347f721` and at
  main alike (`launch_cadence_span.py` job spec).
- **Part 1 (`scripts/run_campaign.py`) supplies it.** After the campaign lock and before member 1,
  `campaign_environment_preflight` (`:1023`) loads the policy by path and sha256 (`load_campaign_policy`).
  It snapshots the host (`collect_environment_snapshot`), evaluates the policy's environment guard and
  returns a record with `policy_sha256`, the snapshot, the evaluation and `admitted`. A record that is not
  admitted stops the campaign (rc 1). Every member gets
  `JOULEWISE_CAMPAIGN_POLICY_PATH`, `JOULEWISE_CAMPAIGN_POLICY_SHA256` and the record as compact sorted JSON
  in `JOULEWISE_CAMPAIGN_PREFLIGHT_JSON` (`:9554-9560`). The controller refuses a record whose
  `policy_sha256` differs from the policy file's digest (`joulewise/controller.py:1214`), and it embeds the
  record in each bundle's metadata.
- **The registration and runbook are silent.** They specify Part 1's idle admission and cooldown (run shape;
  the smoke gate's `cooldown` row) and name no preflight step. So the lead's rule applies: use the existing
  mechanism exactly and flag it for A2. Pin A's filler has none, so the mechanism is Part 1's.

### The fix (`scripts/cadence_legs_runner.py`, N1 runner kind only)

- A new step `environment_preflight` runs after `dwell` and before `plan` and `soak`. The production
  dependency calls `run_campaign.campaign_environment_preflight` unchanged, under the policy the inputs
  manifest binds (`n1.pinned_input`, digest re-checked). Quiet-mode arming is off, because the runner's
  own `display` step has already slept the display, and no override path is accepted.
- The record is written create-once to the span as `n1-environment-preflight.json`, exactly the bytes the
  children get. The receipt step records its sha256, `admitted`, `policy_sha256`, `snapshot_sha256` and the
  names of the guard fields that did not pass. A record that is not admitted gives step rc 1, and the span
  stops before the soak.
- `run_child` gained an `env` argument. The N1 `run_leg` passes `{**os.environ,
  JOULEWISE_CAMPAIGN_PREFLIGHT_JSON: <record>}`, as Part 1 does. The leg runtime already sets the policy
  path and digest itself. A leg without a record, or a span without a producer, refuses.
- Mock spans use `mock_environment_preflight`, marked `"mock": true`. It reaches only `FakeLegRuntime`,
  never a controller. Non-N1 runner kinds are unchanged: the step, the file and the env are N1-only.
- The frozen map from pin `48ad76d32` to `a7361e187` (and to the PR head; later commits touch only tests
  and docs) changes in two files: `scripts/cadence_r1_rehearsal.py` `59688d8e…` → `3f55a08e…` and
  `scripts/cadence_legs_runner.py` `5e475f83…` → `2a2519e1…`. Nothing under `joulewise/`, the registration,
  schema, inputs manifest, soak config, policy or the four N1 configs changes.

### End-to-end S0 on the Air (`/Volumes/JW-EXT/scratch/op-n1-soakfix-1205/tmp/r2-drive`)

`drive_r2.py` ran from a source-only worktree at `a7361e187`: the 489 frozen paths, the inputs manifest
and the six files it pins (soak config, policy, four leg configs), plus the schema. It generated the five
kits and the queue with `n1_edge_kit.generate` at that HEAD (S0 kit `70972c40…`). It ran the magistrate's
N1 checks (`verify_n1_queue`, `require_s1_disk`, `os_build`) and wrote `runner.json` as `launch()` writes
it. It then started `scripts/launch_cadence_span.py run --runner-spec` as a subprocess. That is the LaunchAgent wrapper's last step, and it Popens the runner
with `launcher.runner_argv` in the LaunchAgent environment (`PATH`, `LC_ALL`), plus `HOME`, `TMPDIR` and
the stand-in plumbing. Then it ran the registered gate `python -B -m joulewise.n1_edge_analysis --smoke
span/n1_rows.jsonl --smoke-kit KIT --production-root RUN`. The span used the real wall clock (15:35-15:41
local), the real 300 s dwell and the real frozen-tree checks.

**Stand-ins, exactly.** An audit hook in every process refused `sudo`, `pmset`, `powermetrics`, `ssh`,
`launchctl`, `ioreg`, `caffeinate` and `mdutil`, and every custody-like path.

| Process | Stood in | Real |
|---|---|---|
| Runner (`cadence_legs_runner.py run`) | host steps that run `launchctl`/`pmset`: `night_agents`, `ac_power`, `read_power`, `restore`, `display` (FakeHost results); the agent-census, KM003C meter and volume feeds (`FakeFeed`); the host observation inside the preflight (`run_campaign.collect_environment_snapshot` → a fixed AC, displays-asleep, nominal snapshot) | clock, `deadline`, `frozen`, `condition13` (N1: the 489-digest check), `dwell` (300 s), `environment_preflight` (Part 1's function, policy binding, evaluation, file, env), `plan` and fence, `run_child` process groups and deadlines, close, rows, smoke checks, receipt |
| Soak child (`soak-child --n1-inputs-sha256`) | nothing (real wall clock, out of window) | all |
| Runtime grandchild (`cadence_r1_runtime.py --cadence-n1-soak`) | backend hardware: synthetic sampling clock, `ps` census line, 29.0 °C SMC reader; registration read → missing file | runtime, soak phase, custody, `soak_reference.json` |
| 12 leg children (`n1_leg_runtime.py`) | weights (synthetic model, identity pin bypassed, source path redirected); `mx` (fake `mlx.core` under the real mlx-lm 0.31.3 `generate.py`, sha `270778ad…`); telemetry (synthetic 0.125 s interval sampler with a bounded anchor in place of `powermetrics`); host observation (`controller._capture_environment` → the same snapshot); device clock (`FakeClock` at 1800000000 + 600·seq) | `n1_leg_runtime`, Part 1 cooldown, controller (`run_benchmark`), idle admission, anchors, rows, timing sidecar; the preflight arrives from the runner |
| Gate (`-m joulewise.n1_edge_analysis --smoke`) | nothing | all |

Not run: launchd `bootstrap` and the wrapper's `handoff`/`preflight` host steps (desk fence, `pmset`, disk).

**Results.** Each run used a fresh span and kit set. The gate's smoke-only invocation prints nothing and
exits 0 on GO, and prints `smoke_no_go` and exits 1 otherwise.

| Run | Runner (receipt) | `environment_preflight` step | Rows | Cooldown | Gate |
|---|---|---|---|---|---|
| **GO** (the fix as is) | rc 0, close clean, 12/12 legs, 346 s wall | rc 0, admitted, `policy_sha256` `ba0f7b7f…` | **12 `completed`**, no exclusions | `frozen-anchor.json` and `reference-001` … `-012`; L001 `first_run_exempt`, L002-L012 `recovered`; every bundle: `critical_environment_passed` and `reference_provenance_present` true, embedded preflight equal to the span file | **rc 0 (GO)** |
| Control: leg env stripped (the pre-fix chain) | rc 0, 12/12 attempted | rc 0 (the record exists but never reaches the controller) | L001 `completed`; L002-L012 `failed` `campaign_cooldown_evidence_missing` | no anchors; L001 admission flags both false | rc 1 `smoke_no_go` |
| Control: no preflight producer | rc 2 `SpanRefusal: N1 span has no campaign environment preflight` | rc 2, no file | 12 `not_started`, span `not_clean` | none | rc 1 `smoke_no_go` |
| Control: preflight not admitted (display awake in the snapshot) | rc 1 | rc 1, `not_passed: [display_power_state]`, file kept | 12 `not_started`, span `not_clean` | none | rc 1 `smoke_no_go` |

The stripped-env control reproduces Sol's HIGH finding on the new code. The preflight is the only
difference between it and the GO run. In the GO run the receipt has `environment_preflight` rc 0 between
`dwell` and `plan`, and `soak` rc 0. Close ran `restore` and stopped all three feeds.

### Census pass 2: what the controller and children read that the chain does not supply

An `os.environ` read hook and an open/spawn/import audit ran in all 17 GO processes: the launcher helper,
the runner, the soak child, the runtime grandchild, 12 leg children and the gate.

- **Environment.**
  - JouleWise variables read: only the leg children's `JOULEWISE_CAMPAIGN_POLICY_PATH` and
    `JOULEWISE_CAMPAIGN_POLICY_SHA256` (set by `n1_leg_runtime` itself) and
    `JOULEWISE_CAMPAIGN_PREFLIGHT_JSON` (now from the runner). That is Part 1's member set exactly.
  - Read but unset:
    - `JOULEWISE_G2A_PRE_BRACKET_PLAN` (`controller.py:333`). It is set only by
      `scripts/gen_g2_phase_d.py` for G2-a calibration campaigns, and N1's brackets are `not_wired`.
    - `JOULEWISE_R0_TEST_DISPLAY_DWELL_S` (`launch_align_r0.display_dwell_seconds`). A test seam; unset
      gives the launcher's 300 s.
    - Python internals (`COLUMNS`, `LINES`, `TEMP`, `TMP`, `LANGUAGE`, `PYTHONUSERBASE`, `ARCHFLAGS` and
      `_PYTHON_*`).
  - None is an N1 gap.
- **Pin A filler comparison.** The LaunchAgent job environment is `PATH` and `LC_ALL` at `2d347f721` and at
  main. `run_until_deadline` copies it to the runner, and `run_child` passes the runner's environment to its
  children. Pin A's cadence-leg children read no campaign variables, because `run_member` binds no campaign
  policy. N1's leg children now get the same environment plus the preflight.
- **Files.** Apart from create-then-rename temporaries and `__pycache__`, four files were opened but absent:
  - `.joulewise-launch-lineage.json` in each leg's runs root: the controller's calibration-pack lineage
    probe; absence selects the ordinary route.
  - `raw/powermetrics_idle.plist` and `rich_telemetry_idle.jsonl`: written by the real powermetrics
    adapter, which the telemetry stand-in replaces.
  - The soak runtime's `sensors/align_thermal_status.json`: the thermal session's fallback when the
    backend gives no status reader; the backend is the hardware stand-in.

  None is a file the chain must supply. No process opened a path outside the run and the source tree.
- **Arguments.** The runner argv is exactly `launch_cadence_span.runner_argv`. The soak child gets
  `--output --inputs --n1-inputs-sha256`, and each leg gets `--inputs --inputs-sha256 --observed-origin
  --leg-spec --output`. Part 1's member command (`run_campaign.command_for`) adds four arguments, none of
  which is an N1 gap:
  - `--frozen-cooldown-anchor-json`: N1's leg writes and reads its own `n1-cooldown/frozen-anchor.json`.
  - `--instrument-calibration-dir` and `--instrument-power-policy`: calibration attachments, not wired
    for N1.
  - `--post-window-sampling-dwell-s`: `run_benchmark` falls back to the bound policy's dwell
    (`controller.py:340`).
- **Imports.** The only misses were Python's optional platform modules and, in the leg children,
  `mlx`/`mlx_lm.tokenizer_utils` (the fake `mlx_lm` stands in for the MBP venv).

### Tests (round 2)

- `tests/test_n1_environment_preflight.py` (new, 9 tests, real runner code; only
  `collect_environment_snapshot` is replaced):
  - The production preflight calls Part 1's function once, with the manifest's policy path and digest, no
    arming and no override.
  - An awake display is not admitted.
  - Non-N1 deps have no producer.
  - The controller's own reader accepts the runner's bytes with the policy env the leg sets, and refuses
    a record bound to another policy hash.
  - The N1 leg child's `env` is the runner environment plus exactly the record, and a leg without a
    record is not started.
  - A mock N1 span records one preflight between `dwell` and `soak` and passes the same text to all 12
    legs.
  - A record that is not admitted stops the span before the soak (12 `not_started`, file kept).
  - A missing producer refuses with no file.
- `tests/test_n1_soak_imports.py` (21 tests): the process test now pins the soak child's clock to
  15:00 local; `test_pinned_clock_reaches_the_window_check` pins 12:00 and expects the child's own
  refusal. No skip branches remain. At `9cc876b53` the chain test still fails with the S0 traceback.
- Local, `CI=true`, utility priority, private `TMPDIR`: `test_n1_environment_preflight` 9/9,
  `test_n1_soak_imports` 21/21 with 0 skips, `test_n1_edge_harness` 20/20, `test_n1_edge_inputs` 7 (the
  existing tokenizer skip), `test_host_command_sites` 2/2. The full suite is left to hosted CI.
