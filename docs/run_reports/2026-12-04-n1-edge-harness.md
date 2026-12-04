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
