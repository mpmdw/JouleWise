# N1 cadence kits

RL-238 authorizes the N1 design. The lead issues the run item and names the
harness merge commit, inputs digest, schedule seed and reserved dates. The
magistrate executes the quiet smoke and starts production after the Opus smoke
gate. The harness remains PROVISIONAL until then.

## Kit and queue

The kit schema is `joulewise.cadence_campaign_kit.n1.v1`, with runner kind
`n1-edge-v1`. The existing `joulewise.cadence_queue.v1` lists five spans, one
kit per span. Each queue row binds the kit filename, SHA-256 and complete
ordered leg IDs. The kit binds its adjacent `schedule-<sha256>.json` and a
separate inputs manifest by digest. Validation regenerates the roster and
requires exact schedule bytes. Each row names the model, workload, arm,
commanded phase, gap, block, replicate and seed. The 12-row smoke uses
1.7B/P2048 at phases 0 and 0.5 and 8B/D42 at phases 0.25 and 0.75, with
all arms in each block. Each production span has 72 requests. Each of the
48 arm/phase/cell combinations occurs six times across production spans.

The lead supplies a closed `joulewise.n1_edge_inputs.v1` JSON manifest with
`schema`, `configs`, `policy`, `soak_config` and `part1_os_build`. The four `configs` keys are
`qwen3-1p7b/D42`, `qwen3-1p7b/P2048`, `qwen3-8b/D42`, and
`qwen3-8b/P2048`. Each config, policy and soak config entry contains a
`path` relative to the manifest and a lowercase `sha256` of that file's bytes.
Use the approved fixed-prompt Part 1 configs, the Part 1 admission and
cooldown policy with a 300 s cap, and pin A's production R1 soak config.
Set `part1_os_build` to the build identified by the registration owner.
The manifest and its input files are passed to the magistrate separately.
The kit generator reads the manifest shape and digest.

Each full span budgets 1,950 s for soak, 1,200 s fixed overhead and 435 s
per slot. The 435 s cap reserves the full 300 s cooldown plus 135 s for
admission, warm-up, request and finalization. The plan is 34,470 s plus the
1,460 s fence tail. The smoke plan is 8,370 s plus the fence tail. Zero
automatic redos. The pin-A batch is 02:00–02:35 Pacific, and the full fence
ends by 01:50. The midday launch rule disallows 10:50:01 through 13:14:59.
Run caps and smoke parity need live confirmation.

## Per-run rows

The runner writes `n1_rows.jsonl` in the span root before the terminal
receipt. It contains the span row and one run row per roster position,
including failed, over-cap and unstarted rows. Its registration-owned
schema is `docs/registrations/n1_edge_v1.schema.json`. Completed rows bind
their bundle path relative to the span root. Each completed child also
writes `legs/Lnnn/runtime/n1-timing.json` with the projected and final
realized start phase evidence. The desk bundle carries operational fields.
The canonical rows report bracket status `not_wired`, and the kit and
receipt mark E3 as not estimable.

N1 projects a start grid from complete records using the existing
rate-aware sampler clock map and the median duration of the last eight
complete records when available. It waits through the 400 ms quiet period
and then toward the assigned phase on that grid. A span-level sidecar
records the first observed complete record's host timestamp for the
fallback grid. The fallback uses a uniform fractional offset derived from
that run's schedule seed. The supplemental timing record distinguishes
live projected phase from the realized fraction in
the final sampler support. The final analysis should use the full clock
envelope and its registered matching rules.

The pinned mlx-lm 0.31.3 generator invokes the sampler callback for the
first lazy token before it enqueues decode lookahead. The synchronized
arms evaluate the token and log probabilities, synchronize that generation
stream and stamp the return. `sync1000` sleeps for 1,000 ms from that stamp.
The next sampler callback stamps the host boundary just before mlx-lm
enqueues decode. The fence return bounds completion, and the pre-enqueue
timestamp bounds submission. Native uses the stock generator and its
original phase markers. All arms carry a separate host first-yield witness.
Only the N1 child selects these adapters through the controller registry.

## Magistrate commands

Use the issued, quiet-state magnitudes and checks for the pin-A route. Set
`REPO` to the clean checkout at the approved merge commit, `PY` to the
pinned measurement interpreter, `N1_INPUTS` to the delivered manifest,
`N1_KITS` to a staging directory. The seed is fixed by the registration.
For the RL-238 target dates, stage the files once.

```sh
cd "$REPO"
"$PY" -B scripts/n1_edge_kit.py --commit "$(git rev-parse HEAD)" \
  --inputs "$N1_INPUTS" --seed n1-edge-v1/2026-12-04 --output "$N1_KITS" \
  --dates 2026-12-05 2026-12-05 2026-12-06 2026-12-06 2026-12-07 \
  --expires-at 2026-12-08T03:00:00-08:00 > "$N1_KITS.index.json"
```

For each issued span, set `SPAN` to `n1-edge-smoke` or `n1-edge-s1` through
`n1-edge-s4`. Set `OUT` to its new output directory, `FENCE_ROOT` to the
standard desk root, `MAGISTRATE_PID` to the magistrate session PID and
`T0` to its current epoch at the qualifying start. The commands below read
the filenames from the index, validate the full queue and save the dry plan.

```sh
QUEUE="$N1_KITS/$(jq -er '.queue.path' "$N1_KITS.index.json")"
KIT="$N1_KITS/$(jq -er --arg span "$SPAN" '.kits[$span].path' "$N1_KITS.index.json")"
"$PY" -B scripts/cadence_queue.py validate-queue "$QUEUE" --kits-root "$N1_KITS"
"$PY" -B scripts/cadence_legs_runner.py plan --kit "$KIT" \
  --batch-window 02:00-02:35 --t0 "$T0" > "$OUT.plan.json"
DEADLINE="$(jq -er '.fence_end_epoch_s' "$OUT.plan.json")"
"$PY" -B scripts/launch_cadence_span.py launch --repo "$REPO" --python-bin "$PY" \
  --kit "$KIT" --queue "$QUEUE" --n1-inputs "$N1_INPUTS" --batch-window 02:00-02:35 \
  --output "$OUT" --disk-path "$REPO" --custody-root "$FENCE_ROOT" \
  --magistrate-pid "$MAGISTRATE_PID" --deadline "$DEADLINE"
```

Use the epoch at the qualifying census for `T0`, then launch promptly.
The launcher rechecks the actual band and bounds the deadline to the
full permitted fence. Exit after the launcher reports the
fence. Check only after the fence PID is gone and the receipt exists.
Smoke needs a structure-only review of timestamp order, gap, phase spread,
greedy token hash parity, feed health, cooldown, slot wall time and close.
The lead may reschedule any production span with a new prospective queue
if the smoke slips.
