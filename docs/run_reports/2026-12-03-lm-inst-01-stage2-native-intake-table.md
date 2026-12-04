# `lm-inst-01` stage 2: the native intake table RL-233 section 2.5 asks for

Builder: Claude Mythos 5.2, for PR #986. 2026-12-03.

This is the one table RL-233 section 2.5 orders before any stage-2 intake code. **No intake code is written.** Stage
2 on this branch is unchanged: it still opens `legs/<leg>/{support.json, power_trace.csv, dc_points.csv}`
(`description.py:55,1192`), which only the frozen fixtures write, so under pins every real leg refuses at the gates
(RL-233 section 2.1).

**Blind status.** Blind. Everything here is read from source code at public commits, the rulings log, committed
config JSON and the frozen synthetic fixtures. No custody, energy, power, meter, transcript, sealed, restricted or
registration-value file was opened, listed or hashed, and no real receipt, bundle, stream or offload manifest. No
repository code was run on any real file.

**Commits cited.**

| Tag | Commit | What |
|---|---|---|
| `@ pinA` | `2d347f721552fe03bdd19f113e7bad7a7c24908e` | The runner pin of every `f2-inst` span |
| `@ main` | `bc5da71d6` | `origin/main` when read. Main is now `9b55c0bfa`; only `RUN_STATE.md` and `docs/process/CURRENT.json` differ |
| `@ head` | `cd9ebb0f3` | This branch: the consumer (`description.py`, `description_prints.py`) |
| `@ 795` | `d2aa20bc4` | PR #795's commit, the interim look. Not on main. Cited because RL-181 section 2.4 rules this look's clock by reference to it |

`RLD:n` is line n of the rulings log at audit commit `9a6da13a3`. A research subagent collected the cites. I then
printed every line this document cites myself, code and rulings, and each one matched. Its notes hold further cites
that I did not print; none of those is carried here.

**Path names.** `SPAN` is a span's output directory. `ATT` is `SPAN/legs/<leg>/runtime`, the accepted attempt.
`BUNDLE` is `ATT/runs/<run_id>`, the member bundle; the leg record names it in `result.bundle`
(`cadence_leg.py:199 @ pinA`). File paths: `cadence_legs_runner.py`, `km003c_monitor.py`, `run_align_r1_smoke.py`
and (at #795) `cadence_look_run.py` are under `scripts/`; `powermetrics.py` and `mlx_runtime.py` under
`joulewise/adapters/`; `controller.py`, `bundle.py`, `clock.py` and `uncertainty_evidence.py` under `joulewise/`;
`km003c_parse.py` and `km003c_usb.py` under `joulewise/external/`; `legs.py` is `joulewise/cadence/legs.py`;
`driver.py` is `joulewise/b5/driver.py`; `base.py` is `joulewise/hazards/base.py`; `records.py` is
`joulewise/align/records.py`; the `controls_*.py` files (main), the `description*.py` files (this branch) and
`time_fields.py` and `inclusion_34.py` (#795) are under `joulewise/cadence_looks/`; the rest (`cadence_leg.py`,
`endpoint.py`, `episode_bundle.py`, `km003c.py`, `r1_runtime.py`, `rl145_prints.py`, `sampler.py`, `thermal.py`,
`thermal_gates.py`, `workload.py`) are under `joulewise/align/apple/`.

---

## 0. What comes back for a ruling

1. **Pin A has four clocks, and two rulings point this look at different ones.** RL-181 section 2.4 (RLD:19415) gives
   "the mapping the interim look uses for its edges", and the interim look ran on wall epoch with DC-in joined by one
   header offset (RL-167 R-20, RLD:16053). RL-233 section 2.4 names `stamp_mapping` for rails and RL-202 section 1.2's
   direct route for DC-in, which both land on the episode's monotonic clock, and RL-202 section 1.2 rejects R-20's
   anchor for ctl (RLD:25216, 25218). The consumer as built is on the monotonic clock, because it takes stage 1's
   `quiet_spans_ns` as it is. Section 3 lists what each choice needs.
2. **Both ruled joins are written on the episode's extent, and this look's intervals start before it.** The hold is
   600 s that end before the episode's first clock stamp. Using either join there is an extrapolation no ruling
   addresses (section 3, gaps 1 and 2).
3. **Four stamps the prints need exist only on wall epoch, with no ruled join to the monotonic clock:** the last
   token, and RL-175 D.4's three (completion log, warm-up stage event, sampling start).
4. **Six members have no native source at all:** `rail_missing`, `meter_clean`, `meter_counts.decoded`, a stored
   per-sample DC-in stamp (`meter_times`), the `clock` anchor pair, and `sample_period_s.hold`. Each needs a
   derivation ruled or the member dropped. Neither value file exists where stage 2 opens it: `dc_points.csv` has no
   native file, and `power_trace.csv` is inside the bundle.
5. **Three members have more than one native candidate:** `first_token_s` (two), `last_token_s` (three), and which
   stamp of a sidecar row is the sample's (three conventions in pinned code).
6. **Which decoder bytes.** Both versions read the same stream record. Only main's can decode bytes the caller
   already holds, and only main's has a stamps-only path (section 4).
7. **There is no native ledger.** `n_interval_ledger_mismatch` is zero by construction unless a second record is
   named (section 6).
8. **DC-in watts is not a recorded literal.** The stream records two int32 values per sample, microvolts and
   microamps. Both decoders return a float product of two float quotients. RL-192 asks for exact rationals of the
   recorded literals; which of the two this look takes is not ruled (section 2.3, last row).

---

## 1. The clocks at pin A

| Tag | Clock | Read at |
|---|---|---|
| **E** | Wall epoch (`time.time()`, CLOCK_REALTIME) | `clock.py:60 @ pinA`: `epoch_s = time.time()` |
| **M** | Controller monotonic (`time.monotonic()`), the episode domain `joulewise.monotonic:<episode_id>` | `clock.py:59,61 @ pinA`; `workload.py:455 @ pinA` |
| **R** | CLOCK_MONOTONIC_RAW | `km003c_monitor.py:68-72 @ pinA`; `base.py:90 @ pinA` |
| **D** | The KM003C's own millisecond counter, 16 bit, in each sample | `km003c_parse.py:20-21,72 @ pinA` |

**P, the print clock.** The prints assume every stamp is on one clock. As built that clock is M in nanoseconds:
`description_prints.py:810 @ head` takes `op["quiet_spans_ns"]` as the hold's start with no conversion, and RL-233
section 1.3 copies that member from the leg record, where it is M (`r1_runtime.py:1712,1810,1813 @ pinA`). Every
other stamp reaches the prints through `support.json` in seconds (`description_prints.py:264-275 @ head`). The
fixtures hide the question because their trace clock and their quiet span share an origin.

---

## 2. The table: each `support` member the prints consume

Columns: the member and where the consumer reads it (`@ head`); the native file and key; the writer line (`@ pinA`);
the clock; the join to P = M and its cite; and which `km003c_parse` bytes decode it (only the meter members need a
decoder).

### 2.1 Rails

| Member (consumer) | Native file and key | Writer line | Clock | Join to M, and its cite | Decoder |
|---|---|---|---|---|---|
| `rail_manifest` (`description_prints.py:261`, ordered equality) | `BUNDLE/metadata.json`, `device.rail_manifest`, an ordered list | `powermetrics.py:57,1441`; `controller.py:3607`. Rows are emitted in the same order: `powermetrics.py:2014` | None; not a stamp | None. Main's ctl reader reads the same key as a set test (`controls_reader.py:522-523 @ main`) | None |
| `rail_intervals` (`:275`; compared with the recorded rows at `:345-346`) | `BUNDLE/power_trace.csv`, columns `interval_start_s`, `interval_end_s` (`timestamp_s` is the end), rows with `source` = `powermetrics`, three per record | `bundle.py:58-63,1029`; values `powermetrics.py:2012-2013`; `timestamp_s = anchor_s + cumulative_elapsed_s` at `powermetrics.py:1779` | E, seconds as binary64. Domain name `joulewise.controller.epoch_ns` (`sampler.py:23`) | E to M by `stamp_mapping` (`sampler.py:83-150 @ pinA`, same bytes on main, sha256 `988e335f…`). Named for this look by RL-233 section 2.4. Applied on main at `controls_reader.py:553-560 @ main` and `episode_bundle.py:29-30 @ main`. See gaps 1 and 3 in section 3 | None |
| `rail_missing` (`:279`) | **No native source.** The adapter requires all three rails in every frame (`powermetrics.py:1792`) and writes them with identical bounds, so one capture cannot leave one rail short on an interval | — | — | — | None |
| `power_trace.csv` (the value file; `:331`) | **Native, but inside the bundle:** `BUNDLE/power_trace.csv`, not `SPAN/legs/<leg>/power_trace.csv` where stage 2 opens it (`description.py:1170 @ head`). The six column names are the consumer's, in another order; the consumer takes them by name (`:322`) | `bundle.py:1029` | E | As `rail_intervals` | None |

### 2.2 Sidecar

| Member (consumer) | Native file and key | Writer line | Clock | Join to M, and its cite | Decoder |
|---|---|---|---|---|---|
| `sidecar_times` (`:272`) | `BUNDLE/outputs/align_thermal.jsonl`, rows with `module` = `temperature` and `kind` = `reading`: `started` and `finished`, each `{wall_ns, monotonic_ns, monotonic_raw_ns}`, and a running `seq` | `thermal.py:146-148,156`; row `thermal.py:119-121`; file `thermal.py:96`; the stamp `base.py:96-98` | E, M and R on every stamp. 1 Hz (`thermal.py:170`) | **None:** `monotonic_ns` is native. Pin A compares it with turn stamps directly (`thermal_gates.py:94`; `cadence_leg.py:71`). **Not ruled:** which stamp is the sample's. Pinned code has three: `started.monotonic_ns` (gates), the midpoint (`thermal.py:232`), `finished.wall_ns` (step 3 and #795: `cadence_look_run.py:410 @ 795`) | None |
| `sensors` (`:258-260,479`) | The same rows, `values.sensors` = `{key: number or null}`. Fans (`F?Ac`) and temperatures (`T???`) share one dict (`thermal.py:27,32,75`); the fixture's separate `fan_keys` object is not the native shape. Under pin A's committed runtime config the keys are `F0Ac`, `F1Ac`, `TV0h`, `TV1h`, `Tf08` (`configs/align/v4/r1_runtime.json:16 @ pinA`) | `thermal.py:75,147` | Not stamped itself; the row's stamps | The consumer's list has no stamps and is not filtered by interval (`:479`), so the hold's readings are selected at intake from the rows' stamps | None |
| `host_fan_keys` (`:837`) | The config's `sensors.fan_keys`: in the journal's `session_start` row (`thermal.py:139`), in `BUNDLE/outputs/align_episode.json` `hardware.thermal.policy.sensors` (`thermal_gates.py:676`; `workload.py:746`), and in `BUNDLE/config.json` | as left | None | None | None |

### 2.3 DC-in

One meter stream per span, not per leg: `SPAN/hazards/meter/stream-NNN.jsonl`, a new file only when the monitor
restarts (`cadence_legs_runner.py:303 @ pinA`; `run_align_r1_smoke.py:231 @ pinA`; `driver.py:766 @ pinA`). The
receipt lists each stream's sha256 in `feeds.meter.files` (`cadence_legs_runner.py:528-537 @ pinA`).

| Member (consumer) | Native file and key | Writer line | Clock | Join to M, and its cite | Decoder |
|---|---|---|---|---|---|
| `meter_times` (`:273`; compared with the recorded stamps at `:369-370`) | **No stored per-sample host stamp.** Stored: per poll `tx`, `rx`, `rt`, `n`; per sample the device counter, the first two bytes of each 20-byte record in the payload `p`. The decoder computes each sample's host time by a fit of host time on device time (`km003c_parse.py:248-249,352 @ pinA`) | `km003c_monitor.py:183,187-188,207-208`; header stamps `:172`; trailer `:246-247` | `tx`, `rx` on R; `rt` on E; samples on D; the fitted time on R | R to M by RL-202 section 1.2 (RLD:25216-25219): offset from the header's `start_raw_ns`, `start_mono_ns` and the trailer's `end_raw_ns`, `end_mono_ns` only. Code on main: `controls_reader.py:647-649,711,718-725,764 @ main`. Its register row scopes it to `lm-ctl-01` (RLD:25340); RL-233 section 2.4 names it for this look. See gap 2 in section 3 | Either reads the record. Main's ctl reader uses main's `1c909f80…` (`controls_manifest.py:48 @ main`, `controls_reader.py:20 @ main`). See section 4 |
| `meter_present` (`:296`) | Derivable: the header's `status` and at least one decoded sample (`km003c_parse.py:319-320 @ pinA`). A span-level projection is in the receipt's `meter.present` (`legs.py:498`; `cadence_legs_runner.py:552`) | `km003c_monitor.py:153-157`; `legs.py:498` | None | None | Either |
| `meter_clean` (`:296`) | **No native member.** Two derivations exist, neither ruled for this look: RL-166 Q7's for the interim look (RLD:15894: header and trailer present with a normal stop reason; in the leg's interval, coverage at least 99 % of the nominal rate and no gap over 2 s), and pin A's own per-member test (`km003c.py:143-148 @ pinA`) | — | — | — | Either |
| `meter_counts.bad`, `.usb_errors` (`:299-302`) | The stream trailer's `bad` and `usb_errors`. They are whole-stream counts, not per leg; the receipt sums them over the span's streams (`legs.py:491`). RL-166 Q7 refused deciding on them for the interim look (RLD:15895) | `km003c_monitor.py:159,246` | None | None | Main's lexer types both as opaque and returns 0 (`controls_time_fields.py:372,488 @ main`), so they do not come through it as it stands |
| `meter_counts.decoded` (`:301`) | **No native count.** Nearest: the sum of `n` over poll lines, or the decoder's kept-sample count (`km003c_parse.py:206 @ pinA`) | — | — | — | Either |
| `dc_points.csv` (the value file; `:364`) | **No native file.** The values are in the stream: per sample, bus voltage in microvolts and bus current in microamps, int32 each, bytes 4 to 11 of the 20-byte record (`km003c_parse.py:72 @ pinA`). The decoder forms watts as a float product of two float quotients (`km003c_parse.py:156,189-190 @ pinA`), so its `watts` is computed, not a recorded literal. The recorded literals are the two integers; their exact product is possible but is not what either decoder returns. The fixture's column name `epoch_s` implies clock E | `km003c_monitor.py:207-208` | D, then R by the fit | As `meter_times`. Slicing a span's stream to a leg is ruled for ctl only (RL-202 section 1.1, RLD:25214) | Section 4 |

The stream holds other measured values on every poll: the SMC keys `B0AC`, `B0AV`, `PDTR`, `PSTR`, `PPBR`
(`joulewise/hazards/smc.py:52 @ pinA`). RL-167 R-20 (RLD:16053): "DC-in is the meter's Vbus × Ibus and nothing else."

### 2.4 Sample periods

Pin A has no cadence change at the turn. One `powermetrics` process covers the whole measured window
(`controller.py:2487-2488,2565 @ pinA`), so each channel has one nominal period for the whole leg.

| Member (consumer) | Native file and key | Writer line | Value under pin A's committed configs |
|---|---|---|---|
| `sample_period_s.dc_edge` (`:264,411`) | Stream header `rate_idx`, `sps`, `poll_s` | `km003c_monitor.py:125,155` | Rate index 2: 50 samples per second, 20 ms (`km003c_parse.py:71 @ pinA`; `km003c_usb.py:54 @ pinA`) |
| `sample_period_s.rail_edge` (`:264,414,440`) | `BUNDLE/config.json`, `sampling.power_hz`: the one rail period, before and during the turn | `powermetrics.py:1462` passes it to `powermetrics -i` once per capture | 10 Hz, 0.1 s (`configs/campaigns/align_v4/stages/episodes-a/align-v4-episodes-a-e05.json:50 @ pinA`) |
| `sample_period_s.hold` (`:264,405,417,439`) | **No native member means "hold period".** The consumer uses `hold` as the sidecar's period everywhere and as the rails' and DC-in's period before the turn. Natively those are three numbers: 1 s (a code constant, echoed in the journal's `session_end` row: `thermal.py:193,271`), 0.1 s and 0.02 s | — | — |

Not stamps; no join. Actual interval widths are per record (`elapsed_ns`).

### 2.5 Turn stamps

Nothing at pin A is named `turn_start_s`, `first_token_s` or `last_token_s`. The names come from the interim look's
stage 1, where all three are E (`cadence_look_run.py:460,490-491 @ 795`).

| Member (consumer) | Native file and key | Writer line | Clock | Join to M, and its cite |
|---|---|---|---|---|
| `turn_start_s` (`:266-269,808`) | `SPAN/legs/<leg>/leg_record.json`, `result.turn_start_ns`. On E: `BUNDLE/outputs/align_turns.jsonl` `start_stamp.epoch_s`, a transcript-class file (it holds token ids: `endpoint.py:731,736`) | `endpoint.py:538-539`; `cadence_leg.py:224`; kept by `cadence_legs_runner.py:507` | M: the midpoint of the monotonic bracket around one wall read (`sampler.py:77-80`) | None |
| `first_token_s`, candidate A | Leg record `result.first_token_ns` | `endpoint.py:755-756,792-794`: the prefill `phase_end` event's E stamp plus the per-turn mapping's offset | M, derived | None. But RL-160 D1 (RLD:15017): "`Turn.first_token_ns` is not a token" |
| `first_token_s`, candidate B | `BUNDLE/events.jsonl`, `event_type` = `token`, `metadata.index` = 0 | `mlx_runtime.py:909,921-925` | E | **No ruled join.** RL-160 D1 (RLD:15015) calls this "the first stamped decode token"; the interim look and step 3 use it |
| `last_token_s`, candidate A | `BUNDLE/events.jsonl`, the `token` event of highest `metadata.index` | `mlx_runtime.py:909,921-925`; to disk `bundle.py:1003-1011` | E | **No ruled join.** The interim look and step 3 use it |
| `last_token_s`, candidate B | `BUNDLE/events.jsonl`, `phase_end` / `decode`, with `metadata.emitted_tokens` | `mlx_runtime.py:969,974-981` | E | **No ruled join.** It is after the stream ends, not a token |
| `last_token_s`, candidate C | Leg record `result.turn_end_ns` | `endpoint.py:787-788`; `cadence_leg.py:224` | M | None. It is the model call's end, after bookkeeping, not a token. Pin A's own print treats it as the last token (`rl145_prints.py:243 @ pinA`) |

There is no last-token stamp on M. The only pinned precedent for taking an event's E stamp to M is the per-turn
mapping at `endpoint.py:789-794 @ pinA`, built from the turn's own two stamps with no anchor evidence and written as
`clock_mapping` in `align_turns.jsonl` (`endpoint.py:813 @ pinA`).

### 2.6 RL-175 D.4's stamps and the anchor

In the fixture, `raw` means "not yet on the trace clock" (RLD:17866: "mapped to the trace clock as the look maps its
edges"). None of the three native stamps is on CLOCK_MONOTONIC_RAW.

| Member (consumer) | Native file and key | Writer line | Clock | Join to M, and its cite |
|---|---|---|---|---|
| `completion_log_raw_s` (`:748`) | `BUNDLE/logs/runtime.log`, the line `<stamp> completed <N> warmup run(s)`; the stamp is the first field, six decimals | `controller.py:2468,3877,3966` | E | **No ruled join.** That this line is D.4's "completion-log time stamp" is my inference: it is the only stamped record of the warm-up's end before the settle |
| `warmup_stage_raw_s` (`:746`) | `BUNDLE/events.jsonl`, `event_type` = `stage_completed`, `phase` = `warmup`, `metadata` = `{warmup_runs, warmup_seconds}` | `controller.py:2475-2479,3848,3867` | E | **No ruled join.** D.4's "5 s later by construction" is the `warmup_seconds` sleep (`controller.py:2475`; 5.0 in the committed template, line 51) |
| `sampling_started_raw_s` (`:750`) | `BUNDLE/events.jsonl`, `event_type` = `sampling_started`. Also a paired E and M stamp in `BUNDLE/metadata.json`, `uncertainty_evidence.clock_anchor.clock_stamps.sampling_started` (`powermetrics.py:534`; `uncertainty_evidence.py:507`) | `controller.py:2510,2514-2515` | E (and M in the paired stamp) | From the paired stamp, none. From the event, **no ruled join** |
| `clock` {`trace_anchor_s`, `raw_anchor_s`} (`:270-271`) | **No native member of that shape.** The three stamps above are already on the rail rows' clock (E), so on E the shift is zero by construction, and on M they need the rails' E to M offset. Paired E and M stamps exist in six places: the episode's two (`workload.py:735`), the G0 row's entry and exit (`thermal_gates.py:638`), `metadata.json` `uncertainty_evidence.clock_anchor.clock_stamps`, `metadata.json` `clock`, `align_turns.jsonl` `start_stamp` and `end_stamp`, and every sidecar row and stream header | — | — | RL-202 section 1.2 accepts none of the six as a DC-in anchor (RLD:25218) |

### 2.7 Stage 1's quiet span

| Member (consumer) | Native file and key | Writer line | Clock | Join |
|---|---|---|---|---|
| `quiet_spans_ns` (`:810`; RL-233 section 1.3) | `SPAN/legs/<leg>/leg_record.json`, `result.quiet_spans_ns` | `r1_runtime.py:1810,1813`; `cadence_leg.py:206` | M (`r1_runtime.py:1712`) | To M: none. To E: an M to E join no ruling names; the interim look never used the quiet span |

---

## 3. The joins, and what each print clock needs

| Join | Ruled for | Pinned code | What is written on disk |
|---|---|---|---|
| Rails, E to M: `stamp_mapping` | ctl (RL-202 section 1.1, RLD:25214: "not touched"); this look (RL-233 section 2.4) | `sampler.py:83-150 @ pinA`; `controls_reader.py:553-560 @ main` | **The mapping is not stored.** It is a function of two written inputs: `BUNDLE/outputs/align_episode.json` `hardware.paired_clock_stamps_ns` (`workload.py:735 @ pinA`) and `BUNDLE/metadata.json` `uncertainty_evidence.clock_anchor` (`controller.py:3654 @ pinA`). The episode on disk carries no mapping (`records.py:198 @ pinA`), and main's lexer requires that list empty (`controls_reader.py:142 @ main`) |
| DC-in, R to M: RL-202 section 1.2 | ctl only (RLD:25340); named for this look by RL-233 section 2.4 | `controls_reader.py:647-649,711,718-732,764 @ main` | Header `start_raw_ns`, `start_mono_ns`; trailer `end_raw_ns`, `end_mono_ns` |
| DC-in, R to E: one header offset | The interim look (RL-167 R-20, RLD:16053). Rejected for ctl (RLD:25218) | `time_fields.py:357-358 @ 795` | Header `start_real_ns`, `start_raw_ns` |
| An event's E stamp to M | Not ruled for any look | `endpoint.py:789-794 @ pinA`, per turn | `align_turns.jsonl` `clock_mapping` |

**Gaps when the two ruled joins are carried to this look.**

1. **The hold lies outside the stamps the rail mapping is built from.** The episode's first stamp is taken after the
   G0 wait and the quiet (`workload.py:435` precedes `workload.py:453 @ pinA`). Main's check covers the episode only
   (`controls_reader.py:601-602 @ main`: "native rail trace does not cover episode extent"). Using the mapping 600 s
   before its first stamp is an extrapolation. The G0 row's `entry_stamp` and `exit_stamp` and the episode's pair
   bracket the hold between them (`thermal_gates.py:638 @ pinA`), but no ruling names them.
2. **RL-202 section 1.4's same-boot and bracket tests are written on the episode's start and end** (RLD:25235-25236).
   This look's intervals begin earlier: the hold, and the recovery search from sampling start. Pin A's stream header
   has no `boot_id` (`km003c_monitor.py:153-157 @ pinA`; main's lexer lists one at `controls_time_fields.py:13`), so
   the same-boot test rests on its wall-clock identity check alone. Pin A's own user of the offset passes the option
   RL-202 forbids (`km003c.py:134 @ pinA`: `allow_unclosed=True`).
3. **Two stamp conversions exist.** The pinned join rounds a float (`sampler.py:42 @ pinA`:
   `round(seconds * NS_PER_SECOND)`; main's reader converts each stamp with `float(value)` first,
   `controls_reader.py:572 @ main`). The consumer takes the exact decimal of the literal
   (`description_prints.py:336 @ head`). The two can differ on the same literal, because binary64 resolves about
   240 ns at epoch scale, and RL-192 allows no tolerance.

**What each print clock needs.**

| | P = M (as built) | P = E (the interim look's convention) |
|---|---|---|
| Quiet span | none | M to E: not ruled |
| `turn_start` | none | native `epoch_s`, in a transcript-class file; or M to E, not ruled |
| Rails | `stamp_mapping`, with gaps 1 and 3 | none |
| Sidecar | none | none (`wall_ns` is native) |
| DC-in | RL-202 section 1.2, with gap 2 | R-20's header offset, which RL-202 rejects for ctl |
| Token events, D.4's three | E to M: not ruled | none |

---

## 4. Which `km003c_parse` bytes decode

sha256 of `joulewise/external/km003c_parse.py`, by `shasum -a 256` on `git show`, each recomputed by me:

| Commit | sha256 |
|---|---|
| pin A `2d347f721` | `6b2e4f57776f03ba39ea644e395d4649d4e7a4ded27dd1e008eda77601fa6e0e` |
| main `bc5da71d6`, and this branch | `1c909f80a1ff14e76bd15f36251cf4302ee3198d727edb70d0a881851b5f6fc9` |
| #795 `d2aa20bc4` | `6b2e4f57…`, pin A's bytes |

RL-233's two prefixes are confirmed. Both versions decode the same 20-byte record: `SAMPLE = struct.Struct("<HHiiHHHH")`
and `STEP_MS` are the same at both (`km003c_parse.py:71-72 @ pinA`, `:70-71 @ main`). That they give identical
samples and times for a pin-A stream is read from the source, not run.

| | Pin A's `6b2e4f57…` | Main's `1c909f80…` |
|---|---|---|
| Input | A path only (`km003c_parse.py:120 @ pinA`) | A path, or bytes the caller holds: `load(path, *, payload=None)` at `:107`, `parse_bytes(payload)` at `:364` |
| Stamps-only decode | None: `samples()` unpacks voltage and current for every sample (`:172,189-190`) | `sample_times(header, batches)` at `:167`, fed counter lists by main's lexer |
| Offset without a decoded stream | None | `raw_anchor_offset_ns(header, trailer, *, allow_unclosed=False)` at `:402` |

Facts that bear on the choice:

1. RL-233 section 2.3 wants each pin "checked on the bytes parsed". Only main's bytes decode caller-held bytes; pin
   A's open the path themselves.
2. A stamps-only pass exists as functions only in main's bytes. On pin A's bytes #795 got times by handing the
   parser counter-only payloads (`time_fields.py:340-344 @ 795`).
3. This branch carries main's bytes. Pin A's are not on it.
4. Main's ctl reader uses main's bytes, and the interim look ran pin A's.
5. The stream writer is newer at pin A than on main: it stops after five consecutive USB errors and writes cleanup
   error lines (`km003c_monitor.py:196-198 @ pinA`), so one span can hold several stream files. Main's lexer is a
   closed record that refuses an unlisted member (`controls_time_fields.py:586-587 @ main`). That it accepts every
   line pin A's monitor writes is read from the two sources, not run.

---

## 5. Per source: can its stamps be read without converting a value member (RLD:23408)?

| Source | Answer | Basis |
|---|---|---|
| `SPAN/legs/<leg>/leg_record.json` | **Yes.** Stage 1 already decodes it whole under RL-233 section 1. Pin A's own comment on its members: "operational; never energy" | `cadence_legs_runner.py:504-508 @ pinA`; `description_pin_a.py @ head` |
| `BUNDLE/power_trace.csv` | **Yes.** The three stamps, `source` and `rail` are separate columns from `power_w`. The consumer already indexes it this way (`description_prints.py:335-336 @ head`) | Main: `controls_time_fields.py:613 @ main` ("without interpreting its measurement field"). #795: `time_fields.py:17-19 @ 795` |
| `SPAN/hazards/meter/stream-NNN.jsonl` | **Yes, with one caveat.** Poll stamps, `n`, and the header and trailer clock pairs are separate JSON members from `p` and `smc`. The caveat: the per-sample counter is the first two bytes of each 20-byte record inside the same hex string as the voltage and current. It can be read alone | `controls_time_fields.py:338-346 @ main`: "the other 18 bytes of each sample are not looked at". Ruled as permitted before the read for ctl (RL-202 section 1.6, RLD:25254) and for the interim look (RL-166 Q7, RLD:15896) |
| `BUNDLE/events.jsonl` | **Yes.** Each line has five keys and the stamp is separate from `metadata` (`bundle.py:1003-1009 @ pinA`). `metadata` can hold measured members: the idle baseline's mean power (RL-195, RLD:23399: "an operational file with one energy-class member") and the G0 row's temperatures. A token, stage or `sampling_started` line needs only `timestamp_s`, `event_type`, `phase` and `metadata.index` | RL-195 conditions 1.1 to 1.3 (RLD:23408-23410) govern |
| `BUNDLE/logs/runtime.log` | **Yes.** Plain text, `<stamp> <message>`, with operational messages. A different file, `logs/telemetry.log`, prints the idle baseline's mean power (`controller.py:2042 @ pinA`) and is not needed | `controller.py:2468,3877 @ pinA` |
| `BUNDLE/outputs/align_thermal.jsonl` | **Yes in structure; no pinned stamps-only reader.** `started` and `finished` are separate members from `values`. Every pinned reader decodes the whole row (#795: `inclusion_34.py:350 @ 795`). The values are temperatures and fan speeds, not power; main's ctl reader does not open the file | `thermal.py:119-121 @ pinA` |
| `BUNDLE/metadata.json` | **Mixed file.** Beside `device.rail_manifest` and the clock evidence it holds measured members. Main reads it through an allow-list projection that types those as opaque | `controls_reader.py:207,340,519 @ main` |
| `BUNDLE/outputs/align_episode.json` | **Yes by main's lexer,** for the paired clock stamps; not opened by this branch | `controls_reader.py:142 @ main` |
| `BUNDLE/config.json` | **Yes.** It is the run's configuration, written before the run; it holds no measured value | `bundle.py:964-967 @ pinA` |
| `BUNDLE/outputs/align_turns.jsonl` | **Not needed.** Transcript-class (token ids). The leg record gives the M stamps without opening it | `endpoint.py:731,736 @ pinA` |

So a stamps-only pass after the hash verifier and before the reservation is possible for every source the table
names except that the sidecar journal has no pinned reader for it and the stream needs main's lexer or #795's
method. Whether each of these files is a line of every span's offload manifest I did not check; that is the lead's
path-column check (RL-233 section 2.6). From code, pin A itself hashes every file below `ATT` into
`ATT/runtime_custody.json` (`r1_runtime.py:1366-1395 @ pinA`) and every stream into the receipt
(`cadence_legs_runner.py:528-537 @ pinA`).

---

## 6. What `n_interval_ledger_mismatch` means with no ledger file

**As built.** A leg counts when a recorded rail interval is not in `support.rail_intervals`
(`description_prints.py:345-346 @ head`) or a recorded DC-in stamp is not in `support.meter_times` (`:369-370`). All
four of the leg's tables are then null with that reason (`:804-806`), the leg stays in `n_legs`, and the count is
taken over the hold table (`description.py:1201-1202 @ head`). A manifest with `inputs` must name the count, and the
public record carries it.

**With native intake there is no ledger.** Pin A writes no list of expected intervals or sample stamps apart from the
samples themselves. RL-194b's premise (RLD:23381: "The ledger is a pinned file under RL-194, derived once") has no
file behind it. The "ledger" and the "recording" would be the same bytes, so RL-194b's case (i) cannot arise and the
count is zero by construction. Case (ii), a slot with no recording, is still the coverage null and needs no ledger:
the nominal grid comes from the periods of section 2.4.

**The three meanings open to the lead.**

1. **A constant zero.** The member stays, because the manifest and the public schema name it, and says nothing.
2. **A second native record named as the ledger.** Each candidate is another record of the same capture, none
   independent of it:

   | Channel | Candidate | Kind |
   |---|---|---|
   | Rails | `BUNDLE/rich_telemetry.jsonl`: `index`, `timestamp_s`, `elapsed_ns` per record (`powermetrics.py:1915-1917 @ pinA`) | The same intervals a second time, from the same parse and anchor |
   | Rails | `BUNDLE/raw/powermetrics.plist` (`powermetrics.py:574 @ pinA`) | The source frames; `plistlib` converts the whole frame |
   | Rails | `metadata.json` `uncertainty_evidence.clock_anchor.records_checked` (`uncertainty_evidence.py:508 @ pinA`) | A count |
   | DC-in | Each poll's `n` beside its payload (`km003c_monitor.py:207 @ pinA`) | A count per poll |
   | DC-in | Device counter continuity (`km003c_parse.py:199-206 @ pinA`) | The expected 20 ms grid; gaps are drops |
   | DC-in | Trailer `polls`, `empties`, `bad`, `usb_errors` | Whole-stream counts |
   | Sidecar | Each row's `seq`; the `session_end` row's `values.coverage` (`thermal.py:118-120,193,267-270 @ pinA`) | A running number; a summary of the same readings |

   A disagreement between two such records would show a writer fault or damage to one file, not a capture fault.
3. **The stamps-only pass as the ledger.** If RL-233 section 2.5's pass is ordered, its stamps are a ledger
   "derived once" from pinned bytes before the reservation, and stage 2's decoded stamps must equal them. For ctl,
   RL-202 section 1.6 makes that difference "an integrity failure after start, never a null" (RLD:25258;
   `controls_reader.py:770-771 @ main`). RL-194b makes it a null for the leg while the look goes on. The two rulings
   differ in consequence, and the same bytes read twice by deterministic code can differ only through a code defect.

**My reading, for the lead to accept or not.** What RL-194b's ledger protected against was a derived file that was
edited or mis-derived after values were seen. With native intake under Check-time pins that protection is the pins
themselves. So meaning 1 loses nothing, and meaning 3 adds a check on the intake code and nothing on the data.

---

## 7. RL-233's five "no native source yet" items

| Item | Finding |
|---|---|
| `last_token_s` | **Corrected.** A native source exists: the last `token` event in `BUNDLE/events.jsonl`, on E. `turn_end_ns` is on M but is the model call's end, not a token. No ruling picks one for this look, and the E stamp has no ruled join to M |
| RL-175 D.4's RAW stamps | **Corrected.** All three exist, all on E: the completion line in `logs/runtime.log`, and the stage and `sampling_started` events in `events.jsonl`. None is on CLOCK_MONOTONIC_RAW |
| The anchor (`clock.raw_anchor_s`, `trace_anchor_s`) | **Confirmed.** No member of that shape. Paired E and M stamps exist in six places instead |
| The `hold` and `rail_edge` periods | **Confirmed** as distinct periods. Pin A has one rail period, one DC period and one sidecar period, each constant for the whole leg. `rail_edge` has a native value (the one rail period); no native number is `hold` |
| The sensor list | **Corrected.** A native source exists: the `reading` rows of `BUNDLE/outputs/align_thermal.jsonl`, `values.sensors`, with fans and temperatures in one dict |

Also with no native source: `rail_missing`, `meter_clean`, `meter_counts.decoded`, a stored per-sample DC-in stamp,
`dc_points.csv`, `support.json`, and a `power_trace.csv` at `legs/<leg>/` (it exists only inside the bundle).

---

## 8. Where each native file sits (names only, from pin A's code)

| Level | Files the table names |
|---|---|
| `SPAN/` | `runner_receipt.json`; `hazards/meter/stream-NNN.jsonl`; `legs/<leg>/` |
| `SPAN/legs/<leg>/` | `leg_record.json`; `runtime/` (the accepted attempt), `runtime.rejected<N>/` |
| `ATT` = `…/runtime/` | `runtime_result.json`; `runtime_custody.json`; `runs/<run_id>/` |
| `BUNDLE` = `…/runs/<run_id>/` | `config.json`; `events.jsonl`; `metadata.json`; `power_trace.csv`; `rich_telemetry.jsonl`; `raw/powermetrics.plist`; `logs/runtime.log`; `outputs/align_episode.json`; `outputs/align_thermal.jsonl`; `outputs/align_turns.jsonl` |

The run id is `cadence-<campaign_id>-<leg_id>` (`cadence_leg.py:185 @ pinA`).

---

## 9. Not checked

1. **No real file.** Whether any real bundle, stream, receipt or log has the shape the code writes was not checked,
   by rule. Nor whether any of these files is a line of a span's offload manifest.
2. **The `f2-inst` kits themselves.** That their frozen paths include `configs/align/v4/r1_runtime.json` and the
   `e05` template (so 10 Hz rails, a 5 s settle, and the five sensor keys) is inferred from pin A's committed configs
   and another kit at pin A, not read from the kits.
3. **Nothing was run.** That the two parser versions give the same output on a pin-A stream, and that main's lexer
   accepts every line pin A's monitor writes, are read from source.
4. **macOS clock behaviour.** That M and R differ by a constant except across a sleep is the code's docstring, not a
   test.
5. **RL-202's ctl runner `043b972f9`** is not in the clone; its stream writer and parser bytes were not read.
6. **Search coverage at pin A** was `joulewise/` and `scripts/` only (a whole-tree search stops on an object missing
   from the partial clone).
7. **What the cited lines do not show.** I printed each cited line, not each function around it. Statements about a
   whole function (for example that `stamp_mapping` takes no other input, or that main's lexer converts only the
   keys it lists) rest on the subagent's reading of the function and on mine of the lines shown.
8. **How RL-167 R-20's condition was disposed of** for the interim look was not read. From pin A's code: the trailer
   has R and M stamps and no wall stamp, and each poll has `rx` and `rt`.
