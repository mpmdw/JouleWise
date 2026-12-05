# N1 cadence kits

RL-238 authorizes the N1 design. The lead issues the run item and names the
harness merge commit, inputs digest, schedule seed and reserved dates. The
magistrate executes the quiet smoke. Production requires a passing smoke
gate and lead authorization. Merge the registration PR #1008 before the
harness PR #1007. The harness remains PROVISIONAL through S0.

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

Each full span budgets 1,950 s for soak, 1,200 s fixed overhead and 530 s
per slot. The cap allows 300 s for the preceding cooldown, 15 s for its
last probe and teardown, 210 s for the benchmark including one idle
admission retry, and 5 s for dispatch and export. Full spans reserve 41,310 s
and smoke reserves 9,510 s, each with a further 1,460 s fence tail. A capped
slot is `over_cap`. After the runner proves its process group stopped, it
continues with the next slot. Zero automatic redos. The pin-A batch is
02:00–02:35 Pacific, and the full fence ends by 01:50. The midday launch
rule disallows 10:50:01 through 13:14:59.

Use pin A for production `cadence-legs-v1`, `cadence-legs-v1.1`, R1 smoke
parts and Part C. The N1 pin supports legacy kit validation, plans and
mock spans. N1 uses the hash-bound production R1 sensor config for its idle
soak. That sensor-only route uses no Part C gate or model template.

## Per-run rows

The runner writes `n1_rows.jsonl` in the span root before the terminal
receipt. It contains the span row and one run row per roster position,
including failed, over-cap and unstarted rows. Its registration-owned
schema is `docs/registrations/n1_edge_v1.schema.json`. Completed rows bind
their bundle path relative to the span root. Each completed child also
writes `legs/Lnnn/runtime/n1-timing.json` with the projected and final
realized start phase evidence. The desk bundle carries operational fields.
The canonical rows report bracket status `not_wired`. E2 and E3 are not
estimable for these spans.

The first request after the soak carries `first_run_exempt`. Before each
later slot, the Part 1 cooldown gate uses the preceding eligible baseline
or the first frozen clean anchor. The `n1-cooldown/after-NNN.json` sidecar
binds that gate to both slots. A cap hit enters the following row's
`part1_exclusions` and bundle metadata. Unavailable cooldown evidence fails
closed with `campaign_cooldown_evidence_missing` and follows the policy's
flag or abort action for that request. The harness also copies Part 1
bundle quality exclusions into each row. Request-window contention remains
unobserved.

N1 projects a start grid from complete records using the existing
rate-aware sampler clock map. The handoff decodes the last 16 complete
plists and extracts only the map's scalar inputs from older frames. The
projection uses the last complete record's endpoint and the median of up
to eight recent record widths. It targets the first assigned phase after
a 650 ms quiet interval. If the map cannot bound the endpoint, fallback
uses a seeded uniform fraction of the same median width from the span's
first observed record timestamp. If the tail is unreadable, it takes the
median from the recent idle records. The projected grid fraction checks
the wait itself. Final realized support fractions use the full reduced
clock map and its anchor envelope.

The pinned mlx-lm 0.31.3 generator invokes the sampler callback for the
first lazy token before it enqueues decode lookahead. The synchronized
arms evaluate the token and log probabilities, synchronize that generation
stream and stamp the return. `sync1000` sleeps toward a monotonic deadline
1,000 ms from that stamp, with short blocking polls near the deadline.
The next sampler callback stamps the host boundary just before mlx-lm
enqueues decode. The fence return bounds completion, and the pre-enqueue
timestamp bounds submission. N1 counts unexpected pre-fence calls to the
generator's `mx.eval` and `mx.async_eval`. Native uses the stock generator and its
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
For S0, set `PRODUCTION_ROOT` to an existing directory on the counted-span
output volume. Run the registered boolean gate from the approved checkout.

```sh
"$PY" -B -m joulewise.n1_edge_analysis --smoke "$OUT/n1_rows.jsonl" \
  --smoke-kit "$KIT" --production-root "$PRODUCTION_ROOT"
```

Use its exit status and any refusal code. The `phase_wait` boolean includes
the 0–5 ms overshoot check and three whole quiet records for both S0 runs
in every smoke cell and arm. The recorder retains the timing sidecars.
The `slots_and_disk` boolean includes the 25 GB S1 disk check.
The lead may reschedule any production span with a new prospective queue
if the smoke slips.
