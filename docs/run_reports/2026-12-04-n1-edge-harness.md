# N1 edge harness

RL-238 assigned this [AGENT] build to Sol with an Opus executing gate.
Mission M0 used RUN_STATE item 714, the unarmed pointer and the inactive stop
card. Development used source code, rulings and synthetic inputs. Live smoke
and collection are magistrate steps.

Main did not contain the cadence executable, launcher, queue parser or
supporting R1 source. The first commit imports the required source paths at
pin A `2d347f721` byte-for-byte. The N1 dispatch and timing changes are in
the subsequent commit. The new kind keeps the existing span process-group
teardown, fresh soak, feed polling, fence admission and operational desk
projection. The N1 child uses Part 1 idle admission and cooldown. It does
not use the legacy R1 workload's CPU-load redo rule.

The pin-A readiness implementation for KM003C is in
`joulewise/cadence/meter.py`. Main already provides the meter launcher and
process supervisor. A synthetic readiness test requires a fresh complete
batch and checks that a truncated batch does not satisfy readiness.

The sampler callback hooks pinned mlx-lm 0.31.3 before decode lookahead.
The native stream uses its stock model and sampler path. The N1 timestamp
row records the live clock-grid forecast, the final realized support
fraction, paired host stamps and token-sequence digest. The synchronization
return and decode pre-submission are host witnesses. Release requires the
Opus executing gate and structure-only smoke.

The registration schema arrived from the Opus registration seat and was
reconciled against `09e6e41f0`. The harness emits the registered
`n1_rows.jsonl` shape, including failed, over-cap and unstarted rows.
Brackets are disabled under RL-238 decision 5. The operator commands and
kit timing are in `docs/process/cadence/n1-edge-v1.md`.

Focused local verification uses fake MLX, a fake-clock full span, queue and
kit determinism, pin-A fence refusals and legacy-path regression checks.
Both existing cadence kinds reproduced their pin-A synthetic plan, receipt,
stage journal, leg spec, leg record and leg summary bytes. The first hosted
fence check identified the powermetrics source pin. N1 now gets the live
reference through its own module. The N1 registry keeps the existing
controller, adapter and launcher bytes at main and the pin-A R1 helpers use
cadence-specific module names. The existing HAZARD refusal and battery
guards retain their original allowlists. The Part C fixture keeps its
existing import boundary.
The host-command inventory carries 45 exact entries from pin A, with only
the two cadence-specific source paths adjusted. The original seam text and
command fingerprints support the migration. The inventory test passed
locally.
The full suite runs in hosted CI. Gate evidence belongs on the full-tier
PR body and the final head/CI record is in the seat report.

## Round 2

Opus 5.5 ran the executing gate on `6e6fea29d49cdbd24e9a3fe44baee3e0c2de4e40`
and returned `CHANGES_REQUIRED`. The gate seat's report is
`/Volumes/JW-EXT/scratch/op-gate-pr1007-1204/REPORT.md`. A delta pass on the
revised measurement and admission paths remains an independent review step.

- HIGH-1 and MED-5. A cooldown sidecar binds a gate to the preceding and
  following slots. The following bundle and row inherit a cap hit. The gate
  uses an eligible preceding baseline or a frozen clean anchor. With no
  valid evidence the policy flags or aborts the affected request. The initial
  request is exempt. Bundle measurement-quality exclusions travel with the
  row. Request-window contention remains unobserved. The lead owns the
  corresponding registration wording in #1008.
- MED-1 and MED-2. A scoped mlx-lm generation proxy counts eval and async
  eval submissions before the fence, excluding the pinned prompt chunk and
  the explicit final-prompt eval. The gap and phase waits use monotonic
  deadlines and blocking polls. Smoke records the realized gap and requires
  ±5 ms for `sync1000` and at most 5 ms phase-wait overshoot.
- MED-3, LOW-3, LOW-4 and NIT-1. The bound N1 soak runs the production idle
  path without the Part C S6 file. The head-level soak test uses production
  config shape, synthetic host probes and the actual runtime entry, journal,
  settling check and reference writer. Cadence-specific module names keep
  the imported sources outside Part C's import paths. Production legacy
  runs remain at pin A. The error prefix names the cadence runtime.
- MED-4 and LOW-6. The 530 s slot allows a capped cooldown and one idle
  admission retry. A proven child teardown allows the span to continue after
  a slot overrun. S0 captures phase wall times and bytes per run, and S1
  requires 25 GB free on the output volume.
- LOW-1, LOW-5 and NIT-3. The live target uses the clock map's last complete
  endpoint and a recent median record width. Fallback uses the span's first
  observed boundary and a seeded offset over the median width. Only the
  last 16 frames are fully decoded at handoff. Older frames supply compact
  clock-map inputs. The live grid fraction is separate from final realized
  support.
- LOW-2 and NIT-2. Synthetic tests cover the fence and device markers, the
  MLX version pin, the seeded roster, the cooldown cap and attribution, the
  512-token disposition, the phase fallback and the projected endpoint.
  Ledger row 4 calls for an independent measurement-code delta pass before
  merge. The magistrate's S0 smoke follows the merge.

## Round 3

GPT-6.2 Sol (OpenAI Codex) addressed the harness changes from the Mythos
5.2 final-head gate on #1008 at `d62040493`. Claude Opus 5.5, the harness
executing reviewer, also authored the N1 specification.

- H1. The real start scheduler waits at least 650 ms. The test replays 128
  seeded production rosters with ±4 ms width jitter and checks for at least
  16 cases with three whole quiet records per cell and arm. With the paired
  registration present it also exercises the frozen estimator on 32 of those
  collections. The recorder counts distinct whole support intervals per
  run. S0 requires both smoke runs in each cell and arm to pass, so a quiet
  shortage makes the existing `phase_wait` boolean fail in the registered
  gate without a change to its interface.
- M2 and the harness gate's LOW-1. The lead selected the text disposition
  on #1008 for the inapplicable clock-step flag. The registered schema and
  analysis pin retain their bytes.
- M3. The operator uses the registered executable smoke gate's exit status
  and refusal code. Request timings stay with the recorder. The runbook
  records the #1008-before-#1007 merge order and the bracket limitation.

## Round 4

The Opus 5.5 executing delta gate at `df6778ce3` returned
`ACCEPT_WITH_NITS`. Its report is
`/Volumes/JW-EXT/scratch/op-gate-pr1007r3-1204/REPORT.md`. Ledger row 4
combines that review with the lead's check of the narrow final-head delta.

- LOW-1. `QUIET_WAIT_S` pins 0.65 s. The synthetic scheduler test requires
  every wait to be at least 0.65 s and the shortest to be under 0.651 s.
  The test checks registration §3.2 when present.
  The gate's 0.55 s and 0.60 s substitutions (M11 and M12) both fail.
- NIT-1. Synthetic timing traces test two whole records and a quiet
  window whose first and last supports meet the stamped boundaries.
- NIT-2. The S0 checks file carries the slot total. Request, benchmark
  stage and slot phase durations stay in the recorder's timing sidecar.
- NIT-3. The paired estimator replay is a separate test with a visible
  skip until the paired registration analysis is present.

LOW-2 remains on #1008's text lane with the lead.
