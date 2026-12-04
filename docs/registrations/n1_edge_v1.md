# N1 phase-edge validation: registration (`n1-edge-v1`)

**Status.** Registration under RL-238 (Opus 5.5 lead, prereg owner, 2026-12-04;
`origin/audit/2026-11-10-fable` at `361c643f4`,
`docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md`, last section).
It is registered when it is merged on `main` with the analysis and schema hashes
in §13, before the first counted span (S1) arms. The N1 pin and the kit hash are
added by the lead's freeze addendum (§13) before S1 arms. Written by Claude
Opus 5.5 (registration seat `op-n1-reg-1204`); reviewed cold by Sol 6.2 high
(RL-238 decision 8). Nothing in this file was chosen after any N1 measurement: no N1
span, smoke or analysis output existed when it was written.

The frozen analysis is `joulewise/n1_edge_analysis.py`; its input contract is
`docs/registrations/n1_edge_v1.schema.json`. Where this text and the code
differ, the difference is a defect to be fixed before S1 arms; after S1 arms it
is a deviation under §12 and the code as frozen is what ran.

## 1. Question and scope

Part 1's assigned phase energy has three parts. Records wholly inside a phase
are measured. The records that straddle the request start and decode end split
active work from quiet. The record that straddles the first-token edge splits
prefill power from decode power, and that split is assumed by the held-average
(overlap) allocation. N1 asks:

1. How large is the error of Part 1's held-average allocation at the
   first-token (prefill-to-decode) edge, on this machine, stack and sampler,
   for the four Part 1 target cells? Is it inside the timing allowance that
   Part 1's intervals already carry? (E1, primary.)
2. Does the pulse-derived timing bound cover real, independently stamped
   inference edges? (E3, primary.)

Scope: the Part 1 MacBook Pro (M3 Max, Mac15,9), MLX, `powermetrics` SoC rails
(CPU + GPU + ANE, gross), Part 1's two models and two workloads. N1 is a
diagnostic of Part 1's allocation. It changes no Part 1 number, word or claim
level. It answers the systems reviewer's concern 1 (phase validation validates
an allocation) and the measurement reviewer's concerns 1-2 (the phase split has
no identification interval; the pulse bracket does not validate the inference
edge) with new data on the same sampler. It does not provide an independent
instrument at the rail boundary (§8.1 scope sentence).

## 2. Identity

- **Models (Part 1's, by their existing pins):** Qwen3-1.7B-4bit (revision
  `3b1b1768f8f8…`, artifact `e1a4505d32a9…`) and Qwen3-8B-4bit (`545dc4251c05…`,
  `3e0fb77e7ce1…`), as pinned in `configs/campaigns/v5_claim_25g83/identity_pins.json`
  (sha256 in §13), with Part 1's chat template and tokenizer hashes. Row
  identifiers: `qwen3-1p7b`, `qwen3-8b`.
- **Stack:** mlx 0.31.2, mlx-lm 0.31.3, mlx-metal 0.31.2, numpy 2.5.1,
  safetensors 0.8.0, tokenizers 0.22.2, transformers 5.12.1, Python 3.13.1
  (`runtime_versions` of the same pins file; `env/mac-measurement-lock.txt`).
- **Workloads (Part 1's two registered workloads, prompt manifests and pins
  unchanged):** `D42`, the Part 1 decode workload: fixed 42-token prompt,
  thinking off, greedy, exactly 512 output tokens with EOS suppressed. `P2048`,
  the Part 1 prefill workload: fixed 2,048-token prompt, 512 output tokens, same
  policy. Every N1 estimate maps onto a printed Part 1 cell.
- **Run shape:** Part 1's B5 run configs for the two workloads, unchanged:
  `idle_seconds` 57.6 at `power_hz` 10 with idle admission, one 4-token warm-up
  and a 5 s settle, 1.0 s post-window dwell, cooldown-v2 with `cap_s` 300
  (RL-238 decision 4). One request per process.
- **Sampler:** `powermetrics -b 0 -i 100 --format plist`; realized record width
  about 130 ms.
- **OS build:** recorded at every span arm (`os_build` in the span row; §8.3).

## 3. Design

### 3.1 Factors and arms

Model (2) x workload (2) x arm (3) x commanded start phase (4) = 48 cells.

| Arm (row `arm`) | Generation path | Internal edge stamp t_e | Gap |
|---|---|---|---|
| `native` | Part 1's `stream_generate` path, unchanged (RL-238 decision 1) | Part 1 first-yield `phase_end prefill` marker t_f | none |
| `sync0` | mlx-lm 0.31.3 generation with a barrier after the first token: `mx.eval` on the live arrays, then `mx.synchronize()` | t_d, host stamp just after `mx.synchronize()` returns | 0 ms |
| `sync1000` | as `sync0`, then a 1,000 ms monotonic sleep with no GPU work, then the first decode-step submission at t_r | t_d | 1,000 ms commanded |

The barrier sits after the first-token computation and before the first
post-first-token model step is submitted, so no decode lookahead can cross it;
the harness records the count of decode submissions made before the fence
returned (§5.1, Sol's ordering check). Device completion is stamped by the host
after the fence returns; the stamp just before the fence call is also recorded.

### 3.2 Start-phase sweep

Every arm runs the same pre-start procedure after tokenize and generation
setup, starting with a quiet that begins at `quiet_start_s`. At the
measured-window handoff the harness projects a record grid once, from the
observed record times. The grid's anchor is the end of the last complete
record, from the reducer's anchor deriver. Its period P̂ is the median of the
last 8 record widths. The harness then sleeps once, to the first grid point
at fraction φ ∈ {0, ¼, ½, ¾} (the commanded start phase) that is at least
400 ms after `quiet_start_s`. Prefill then starts (t_s). If no record width
can be estimated, the fallback period is the median record width. The
harness uses a seeded uniform offset within one such period and sets
`phase_fallback` (disclosed, not excluded). The commanded phase is a design
stratum, and the realized fraction is computed as registered (§6.6), from the
records' own supports. The analysis uses the **measured** edge fraction (§6.6) because
prefill-duration jitter decouples the first-token edge from the start phase.

### 3.3 Spans, roster and randomization (seeded; seed committed here)

- **Counted spans:** S1-S4, 72 runs each, 288 in total (6 planned runs per cell).
  **Smoke:** S0, 12 runs, uncounted, never analysed for energy.
- **Master seed:** `n1-edge-v1/2026-12-04`.
- **Blocks:** each counted span has 4 blocks of 18 runs, one per (model,
  workload). With a = 1.7B-P2048, b = 8B-P2048, c = 1.7B-D42, d = 8B-D42 the
  block orders form a Latin square: S1 a b c d; S2 b d a c; S3 c a d b;
  S4 d c b a.
- **Phase balance:** in span index i (S1 = 0 … S4 = 3) each arm in a block gets
  2 runs at phase index k if k ≡ i or i + 1 (mod 4), else 1 run. Over S1-S4 every
  (model, workload, arm, phase) cell has exactly 6 runs.
- **Order:** a block's 18 runs, listed by (arm in the order native, sync0,
  sync1000; phase ascending; replicate), are shuffled with Python
  `random.Random(seed).shuffle`, where `seed` is the first 8 bytes (big-endian)
  of SHA-256 of the UTF-8 string `<master seed>/<span_id>/<block index>`. `seq`
  runs 1..72 through the blocks in order.
- **Smoke S0:** block 0 = 1.7B-P2048 x 3 arms x phases {0, ½}; block 1 = 8B-D42 x
  3 arms x phases {¼, ¾}; same shuffle rule with span id `S0`.
- The rule is implemented once, in `registered_roster` of the frozen analysis;
  the harness kit generator must produce the same roster. The analysis compares
  every span's rows with it and prints any departure in `roster_deviations`
  (§12); a departure never refuses the analysis.
- **No replacement:** `redo_quota` 0; a lost run is not rerun. At most one span
  in the collection may be re-armed, with its identical roster, and only if its
  close was not clean and fewer than 36 of its 72 runs completed. The decision
  is made from structure (status counts) by a lead item before any N1 analysis.
  The analysis then reads the re-armed attempt's rows file; the failed
  attempt's rows are retained and listed as a deviation (§12). (Rule confirmed
  by the lead, 2026-12-04.)
- **Runner and bands:** runner kind `n1-edge-v1` on the cadence-legs envelope
  (RL-238 decision 3), N1 pin = the merge of the harness PR, planned with ARG
  02:00-02:35, the full fence test and the midday rule like pin A, reserved by a
  lead RUN_STATE item ahead of the filler ladder (RL-238 decision 10). Bracket legs: the
  first and last leg of each span are the Part 1 59-pulse calibration capture.
  If they are not wired by the smoke, N1 runs without them and E3 and E2 are
  NOT ESTIMABLE; E1 is unaffected (RL-238 decision 5).
- **Schedule target (RL-238):** build and gate Fri Dec 4; smoke Sat Dec 5;
  spans Sat Dec 5 to Mon Dec 7; frozen analysis Tue Dec 8. A slip moves these
  dates, never the inclusion rule (§11). Collection closes at S4's Check or at
  2026-12-10 23:59:59 PST, whichever is first; spans not run by then are
  absent and the kept minima decide. (Close rule confirmed by the lead,
  2026-12-04.)
- **Quiet host:** N1 spans follow `[QUIET-MAC]`: the magistrate arms as its
  last act and no agent session is alive during a span.

## 4. Rows contract

Each span writes `n1_rows.jsonl`: one span row and one run row per rostered run
in roster order, including runs that failed, hit the cap or never started. The
schema file is authoritative; the analysis validates every row against it
(closed keys, enums, patterns) plus these cross-field rules: a span's bracket
bound is set iff its status is `accepted`; S0 is uncounted and S1-S4 counted; a
run's bundle is set iff its status is `completed`; `gap_ms_cmd` is 1000 for
`sync1000` and 0 otherwise; native rows carry no ordering block. One invalid
row refuses the whole analysis with `rows_schema_invalid`, before any energy is
read. Rows carry no energy, power or meter value. Stamps are epoch seconds on
the bundle's event clock; ordering stamps are one monotonic clock in ns.

## 5. Admission and exclusion

Every admission decision is made from design fields, stamps, ordering counts,
record supports and hashes. None reads a power value or an energy.

### 5.1 Run level, in this order (the first failing check is the run's code)

1. `status` is not `completed`: code `status.<status>`.
2. Any Part 1 run-level exclusion recorded for the run (member validity,
   physics-in-span, `contention.request_overlap`, span unknown, anchor not
   bounded): `part1.<code>`. `part1_exclusions` carries the bundle's own
   `measurement_quality` exclusion codes. `battery.assist` is disclosed and never excludes.
3. A required stamp is missing: `n1.sync_stamp_missing` (sync arms) or
   `n1.stamp_missing`.
4. Stamps out of order (quiet start ≤ t_s < t_e ≤ t_r < t_z, and the fence-call
   stamp ≤ t_e on sync arms): `n1.stamp_order`.
5. **Completion and submission ordering (sync arms; Sol's check).** No
   ordering block: `n1.ordering_unverified`. Any decode-step submission
   (including the pipelined lookahead) before the fence returned:
   `n1.submission_before_fence`. Monotonic stamps not ordered fence call ≤
   fence return ≤ decode submit: `n1.ordering_violated`. A gap is treated as idle
   only after these pass.
6. `sync1000` realized gap (decode submit minus fence return, monotonic) off
   1,000 ms by more than 20 ms: `n1.gap_realized_off`.
7. Output not exactly 512 tokens, or its token-id hash not the reference (the
   modal native hash for that model and workload; a tie leaves no reference):
   `n1.token_mismatch`.
8. The bundle cannot be read, or Part 1's own anchor derivation
   (`_derive_anchor_context`) does not resolve: `n1.bundle_unreadable` or
   `part1.anchor_not_bounded`.
9. The bundle does not pair to exactly one prefill and one decode window whose
   prefill start and decode end equal the row's t_s and t_z within 1 µs:
   `n1.stamp_bundle_mismatch`.
10. Records do not cover [quiet start − m, t_z + m]: `n1.record_coverage`. A
    record wider than 1.8 times the run's median width, or a support
    discontinuity, within 2 records of t_s, t_e, t_r or t_z: `n1.record_gap`.
11. `sync1000`: fewer than 2 records wholly inside [t_d + m, t_r − m]:
    `n1.gap_not_isolated`.
12. A quiet-side neighbour required by the quiet-level rule (§6.2) is not
    wholly inside its quiet interval at point placement or at either ±m shift:
    `n1.quiet_side_unresolved`.
13. `quiet_cpu_ok` is false (an outside process above 0.05 CPU-s/s in any 10 s
    interval overlapping the pre-start quiet or the gap): `n1.quiet_cpu`. This
    exclusion is load-correlated, so a labelled line re-admits these runs
    (§7.5). `quiet_cpu_ok` null means not observed. It does not exclude a run.
    The record counts the kept runs with null per arm
    (`quiet_cpu_unobserved_kept_by_arm`). Contention during the request is not
    observed in N1, so the analysis prints the unobserved-contention sentence
    (§8.1) as a limitation whenever any run is kept.

`phase_fallback` and `battery_assist` are disclosed only.

### 5.2 Span level

Only: frozen-path mismatch, identity mismatch, clock step (Part 1 physical
hazard), or OS build change, recorded as `span_exclusion` from structure before
analysis. In addition the analysis takes the OS build of the first non-excluded
counted span (in S1-S4 order) as the N1 build and excludes any later span whose
build differs (`os_build_change`). Close status is recorded and disclosed, not
an exclusion.

### 5.3 Kept minima (per model and workload, for E1)

`native` and `sync1000` each at least 16 of 24 kept; at least 2 kept `native`
runs in each measured-edge stratum (§6.6) and at least 2 of them
envelope-matched; at least 2 kept `sync1000` runs at each commanded phase; every
registered variant (§6.5) computable with at least 2 runs per stratum.
Otherwise the target cell that pair feeds (§6.7) is NOT ESTIMABLE, with the
reason printed. `sync0` (descriptive) needs at least 12.

## 6. Truth construction and estimators

### 6.1 Records

For each admitted run, records k with support [a_k, b_k), combined CPU + GPU +
ANE power p_k and energy E_k = p_k(b_k − a_k) are Part 1's anchored records from
`joulewise/reduce.py:1735` (`_derive_anchor_context`), the same derivation the
reducer uses. m is the bundle's effective clock-anchor bound and s its
wall-minus-monotonic span, both from that derivation. Every held-average overlap
is Part 1's `_integrate` (`joulewise/reduce.py:167`), unchanged.

### 6.2 Quiet-level edge rule (Q)

A quiet side is the pre-start quiet [quiet start, t_s], the gap [t_d, t_r], or
the post-request dwell [t_z, t_z + 1.0 s]. For a record k that straddles a window
edge next to a quiet side, the part of k outside the window is assigned
q̂·(its outside time), where q̂ is the power of the whole record adjacent to k on
the quiet side (it must lie wholly inside the quiet interval). The remainder of
E_k is spread held-average over the part of k's support not so removed. So the
window's energy is Part 1's held-average overlap plus, for each straddling
record at a quiet edge,

(E_k − Σ q̂·outside time)·(overlap with the window)/(width − Σ outside time) − p_k·(overlap with the window).

At an edge with no quiet side the Part 1 held-average split is unchanged. No
value is clipped.

### 6.3 T: gap-identified prefill energy (`sync1000`)

T = the energy over [t_s, t_d] with the Q-rule at both edges. A record holding
both edges gets E_k − q̂_pre(t_s − a_k) − q̂_gap(b_k − t_d).

**What T identifies, and the A_id assumption.** T is the gross rail energy of
the gapped run over [t_s, t_d], up to the quiet-level assumption A1: the power
outside the phase inside a straddling record equals the adjacent whole quiet
record's power. A1's error scales with quiet-power variation within one record
(a few W), not with the prefill-to-decode step (tens of W), and an edge-time
error δ moves T by about q̂·δ. Also assumed: A2, records and supports are as
Part 1 assumes; A3, the clock map is within Part 1's domain (±m). The
identification allowance A_id (§6.5) is the registered measure of A1 and A3:
the analysis assumes that the error of T as a measure of the prefill energy is
no larger than A_id. A0 (prefill identity): the work before t_d is the same in
every arm (same prompt, cache, kernels, pre-start history, randomized position),
so E[T] is the native prefill energy; A0 is checked in data for P2048 (§7.1).

### 6.4 A and O: Part 1's allocation (`native`, `sync0`)

A = the energy over [t_s, t_e] with the Q-rule at t_s and Part 1's held-average
at the internal edge t_e (t_f for native, t_d for sync0), so β = A − T isolates
the first-token edge. O = Part 1's held-average over [t_s, t_e], unchanged; O − A
(the outer-edge treatment) is printed separately (§7.4). Planning model only:
for a step from P_1 to P_2 at fraction f of a record of width w, the held-average
error of the earlier phase is −f(1−f)·w·(P_1 − P_2).

### 6.5 Registered variants and A_id

- **V1 (late level):** q̂ = the median power of the last three whole records of
  the quiet side (the pre-start quiet: those nearest t_s; the gap: those nearest
  t_r). A post-completion tail raises the adjacent gap record above the late
  level, so V1 carries it.
- **V3+ and V3− (common trace shift):** every record support moved by +m and by
  −m relative to the stamps, in both arms, with each native run's measured-edge
  stratum recomputed under the shift.

A_id(model, workload) = max over V1, V3+, V3− of |β̂_V − β̂|. It enters every
decision as a deterministic term. The KM003C meter is not used in A_id or in any
registered output (§14).

### 6.6 Measured-edge strata and the clock envelope

For each kept native (and sync0) run, f = (t_e − a_k)/(b_k − a_k) for the record
holding t_e at point placement. Its **stratum** is `center` if ¼ ≤ f < ¾ and
`edge` otherwise. The step error depends on f through f(1−f), so these two
strata carry its first-order dependence, and equal weights reproduce Part 1's
uniform edge phase. A run is **envelope-matched** if its stratum is the same at
trace shifts −m and +m (Sol's matching on the measured edge fraction under an
explicit clock envelope). The envelope enters the interval through V3± (which
re-stratifies), the kept minimum (§5.3), and a labelled line restricted to
envelope-matched native runs (§7.5).

β(model, workload) = ½ Σ_{r ∈ {edge, center}} Ā_native,r − ¼ Σ_φ T̄_sync1000,φ.

V = ¼ Σ_r s²_r/n_r + (1/16) Σ_φ s²_φ/n_φ (sample variances), with
Welch-Satterthwaite ν floored to an integer (at least 1); the floor only enlarges
the t multiplier.

### 6.7 Target cells

Prefill cells (1.7B, 8B) use β(·, P2048). Decode cells use −β(·, D42): over a
request the internal edge only moves energy between the two phases.

## 7. Estimands, decision rules and words

### 7.1 E1 (primary): first-token allocation error, per target cell

h = t(1 − 0.05/8, ν)·√V (two-sided, Bonferroni over the 4 cells: familywise
0.05 under the run-independence model). I_c = β̂_c ± (h + A_id). Threshold τ_c =
Part 1's published average first-kind timing bound (paper1.md Table S5,
"First-kind timing bound" column, main @ 2d5093213; RL-238 decision 2). The
lead checked the four values against that table on 2026-12-04:

| Cell | Source | τ_c |
|---|---|---|
| Qwen3-1.7B decode | −β(1.7B, D42) | 1.69 J |
| Qwen3-1.7B prefill | β(1.7B, P2048) | 2.31 J |
| Qwen3-8B decode | −β(8B, D42) | 2.39 J |
| Qwen3-8B prefill | β(8B, P2048) | 2.41 J |

Words, in order of precedence:
1. **NOT ESTIMABLE**: a kept minimum (§5.3) unmet, or a required estimator
   refused.
2. **WITHIN**: I_c ⊂ (−τ_c, τ_c).
3. **OUTSIDE**: I_c ∩ [−τ_c, τ_c] = ∅.
4. **INDETERMINATE**: otherwise.

**A0 guard (P2048 cells).** d = Ō_native − Ō_sync1000 over the prefix
[t_s, t_e − 0.39 s] (Part 1 held-average), with a two-sided 95% Welch interval.
If the interval lies entirely beyond ±1% of the mean prefix energy, the cell's
sentence carries the A0 flag (§8.1). The word is unchanged. D42 has no prefix;
A0 rests on the design argument there, which is disclosed.

### 7.2 E3 (primary): transfer of the pulse bound to inference edges

- **Edges:** from each kept `sync1000` run in a span whose bracket was
  accepted: the decode rising edge at t_r (both workloads) and the prefill
  falling edge at t_d (P2048 only).
- **Fit:** Part 1's pulse rectangle fit, `detect_pulses`
  (`joulewise/powermetrics_fiducial.py:912`) with its unmodified loss,
  tolerance and limits, on the run's own records within [t_s − 2 s, t_z + 1 s],
  with commanded intervals [t_s, t_d] (P2048) and [t_r, t_z], on the combined
  CPU + GPU + ANE power (the N1 boundary; Part 1's capture fitted the GPU rail).
- **Exceedance:** an edge exceeds the bound iff max(|lower|, |upper|) of its
  fitted residual interval is greater than b_span, the span's accepted bound.
  An edge whose fit is not detected is excluded from N and counted.
- **Words:** NOT ESTIMABLE if no counted span has an accepted bracket, or
  N < 60, or more than 10% of attempted edge fits were not detected. Otherwise,
  with k exceedances among N: **WITHIN PULSE BOUND** if the one-sided 95%
  Clopper-Pearson upper bound on k/N is ≤ 0.05; **OUTSIDE PULSE BOUND** if the
  one-sided 95% lower bound is > 0.05; **INDETERMINATE** otherwise. Edges within a
  run or span are not independent; this is disclosed and not modelled.

### 7.3 E2 (secondary): fixed-edge enclosure

For each kept native and sync0 run in a span with an accepted bracket, with
reach g = b_span + s + m: L = the energy of records wholly inside
[t_s + g, t_e − g] (0 if empty) and U = the energy of records meeting
[t_s − g, t_e + g], both from Part 1's `enclose_phase`
(`scripts/paper/partial_record_enclosure.py:98`). I_T = T̄ at the run's
commanded phase ± (t(1 − 0.05/8, n − 1)·s/√n + A_id), which needs that pair's
E1 A_id and at least 2 kept sync1000 runs at the phase. A run is VIOLATED if I_T
lies entirely outside [L, U], ENCLOSED if inside, PARTIAL otherwise. Per model
and workload: **VIOLATED** if any run is, **ENCLOSED** if all are, else
**PARTIAL**; NOT ESTIMABLE if no run could be evaluated. Printed with the mean
identified share L/O, the assumed share (U − L)/O, λ_T = (T̄ − L̄)/(Ū − L̄) and
λ_O = (Ō − L̄)/(Ū − L̄). A VIOLATED word anywhere withholds the all-WITHIN
headline (§8.2).

### 7.4 Descriptives (registered; they decide nothing)

- E4: β_marker = Ā_native − Ā_sync0 and β_held = Ā_sync0 − T̄, stratified as in
  §6.6.
- E6: decode perturbation: D_sync1000 (Q-rule over [t_r, t_z], gap and dwell
  sides) against Tot_native − T̄ (Tot: Q-rule over [t_s, t_z]), with a 95% Welch
  interval.
- E7: T(D42), the identified 42-token prefill energy, with its 95% interval,
  beside Part 1's held-average Ō_native that Part 1's three-record rule refused.
- Outer-edge sensitivity O − A over native runs (mean, minimum, maximum).
- β by measured-edge quadrant (four quarter-record bins), against the
  step model in §6.4.
- Unstratified β per span.
- Counts: rostered, kept by pair and arm, kept by arm, every exclusion code,
  fallback count, kept battery-assisted runs, kept runs with unobserved
  contention (`quiet_cpu_ok` null) by arm, per-stratum and envelope-matched
  counts.

### 7.5 Labelled lines (E1 recomputed; they decide nothing)

(a) with the load-correlated `n1.quiet_cpu` exclusions re-admitted; (b) without
battery-assisted runs; (c) native runs restricted to envelope-matched ones.

## 8. Registered sentences

The analysis renders these templates verbatim; the paper uses the rendered
text. Numbers print with two decimals in joules.

### 8.1 Per-cell and component sentences

E1 lead (every estimable cell), followed by the tail for its word:

```
In a separate registered experiment on the same laptop and stack (N1), a device-synchronized 1 s pause placed prefill and decode in separate sampler records. Against the prefill energy identified that way, up to a measured idle-level allowance, the overlap allocation at the first-token edge differed by {beta} J [{lo}, {hi}] for the {cell} cell
```

- WITHIN tail: `, inside the timing allowance of {tau} J carried in its interval.`
- OUTSIDE tail: `, more than the timing allowance of {tau} J carried in its interval; the reported value is an allocation with a measured edge error of this size.`
- INDETERMINATE tail: `; this does not settle whether the timing allowance of {tau} J covers the edge error.`
- A0 flag, inserted before the final full stop when flagged: ` (prefill identity flagged: synchronization changed prefill energy by {d} J [{lo}, {hi}])`
- NOT ESTIMABLE: `Phase attribution for the {cell} cell is reported without a measured phase-edge check; N1 could not estimate it ({reason}).`
- Scope (printed whenever any cell is estimable): `N1 used the same sampler; it identifies the phase split by design, not by an independent instrument at the rail boundary.`
- Unobserved contention (a limitation; printed whenever any run is kept, because contention during the request is not observed in N1; {kept} is all kept runs, and {n} and the arm counts are kept runs with `quiet_cpu_ok` null): `Outside-process CPU load during the request was not observed in N1, and during the pre-start quiet and the gap it was not observed for {n} of the {kept} kept runs (native {native}, sync0 {sync0}, sync1000 {sync1000}); the contention exclusion could not be applied where load was not observed.`
- E3 (WITHIN PULSE BOUND, OUTSIDE PULSE BOUND or INDETERMINATE): `Fitted device-synchronized inference edges fell within the session's pulse-derived timing bound in {within} of {n} cases ({word}).`
- E3 NOT ESTIMABLE: `N1 did not test whether the pulse-derived timing bound covers inference edges ({reason}).`
- E2 VIOLATED: `In {k} runs the identified phase energy fell outside the fixed-edge enclosure; the timing domain did not contain these edges.`
- OS build (§8.3): `N1 ran on macOS build {n1}; Part 1's sessions ran on build {p1}.`

### 8.2 Headline: every E1 outcome x every E3 branch

The headline is one E1-family fragment followed by one E3 fragment. Cells are
named "the Qwen3-1.7B decode cell" or, for several, "the Qwen3-1.7B decode and
Qwen3-8B prefill cells". If E2 is VIOLATED anywhere, WITHIN cells are treated as
unsettled for the headline.

E1-family fragment:
- All four WITHIN: `N1 found the first-token allocation error inside the timing allowance carried by each of the four Part 1 target cells.`
- Any OUTSIDE (names the OUTSIDE cells): `N1 found a first-token allocation error larger than the carried timing allowance for {cells}; those values are allocations with a measured edge error of that size.`
- No OUTSIDE, not all WITHIN, not all NOT ESTIMABLE (names the cells that are not WITHIN): `N1 did not settle whether the carried timing allowance covers the first-token allocation error for {cells}.`
- All four NOT ESTIMABLE: `N1 ran but could not estimate the first-token allocation error; phase attribution is reported without a measured phase-edge check.`

E3 fragment:
- WITHIN PULSE BOUND: `Device-synchronized inference edges fell within the pulse-derived timing bound ({within} of {n}).`
- OUTSIDE PULSE BOUND: `The pulse-derived timing bound did not cover {k} of {n} device-synchronized inference edges; the pulse-to-inference transfer assumption failed for these edges.`
- INDETERMINATE: `Whether the pulse-derived timing bound covers inference edges was not settled ({within} of {n} within).`
- NOT ESTIMABLE: `Pulse-to-inference transfer remains untested.`

So the sixteen registered headlines are the products of the four E1-family
fragments (WITHIN, OUTSIDE, INDETERMINATE/mixed, NOT ESTIMABLE) and the four E3
fragments. The per-cell sentences (§8.1) follow the headline in cell order:
1.7B decode, 1.7B prefill, 8B decode, 8B prefill. Then come the scope
sentence, the unobserved-contention sentence, the E3 sentence, the E2
VIOLATED sentence and the OS-build sentence, each only when its condition
holds. The unobserved-contention sentence prints wherever N1 E1 sentences
print.

What each outcome may not be read as (any outcome): a general physical split of
phase energy; that the held-average is right inside a record; that the timing
bound was designed to cover this term; anything about other prompts, lengths,
models, stacks or machines; a correction of Part 1's registered numbers; a
change to Part 1's outcome words or claim levels. An OUTSIDE word does not
re-word Part 1 outcomes; the paper prints the contrast consequence (each
contrast interval shifted by β_8B − β_1.7B) as a computed sensitivity. Under
every outcome the reviewers' wording edits stand ("assigns", not "divides").

### 8.3 OS-build disclosure rule

If the N1 build (§5.2) differs from Part 1's sessions' build, N1 still stands on
the current build (RL-238 decision 6) and the OS-build sentence is printed in the same
paragraph as every N1 sentence, wherever an N1 sentence appears.

### 8.4 Design-only sentences

If N1's output record is not on `main` by the cutoff (§11), the paper prints,
in place of every N1 sentence:

`A preregistered phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on the same laptop and stack) was designed, but its result was not available for this print.`

If this registration itself is not on `main` by the cutoff, the paper prints:

`A phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on the same laptop and stack) was designed but not run for this print.`

## 9. Sizing and the synthetic power-model check

Planning variability comes from public Part 1 disclosures only: the repeat SD is
at most floor/(t·√(1 + 1/n)), about 0.25-0.39 J; planning σ = 0.40 J per run for
P2048. With 24 kept per arm (12 per native stratum, 6 per sync1000 phase),
√V ≈ 0.115 J, ν = 41 and h ≈ 0.30 J before A_id; at the kept minimum of 16 per
arm, √V ≈ 0.141 J and h ≈ 0.38 J.

The synthetic check (`tests/test_n1_edge_analysis.py`, simulator in the same
file) averages a piecewise-constant rail waveform (quiet 6 W, prefill, decode)
over jittered 130 ± 4 ms records with known truth, runs 24 native and 24
sync1000 runs per design through the frozen per-run code and `beta_for_pair`,
and compares I with the Monte-Carlo value of the estimand. Run at registration
with 1,000 designs per point (P2048: per-run prefill SD 0.40 J; D42: 0.05 J;
native marker 4 ms after device completion):

| Cell | ΔP (W) | β* (J) | Coverage of I | Median half-width (J) | WITHIN | INDETERMINATE | OUTSIDE |
|---|---|---|---|---|---|---|---|
| 1.7B prefill (τ 2.31) | 15 | −0.20 | 0.997 | 0.37 | 1.000 | 0 | 0 |
| 1.7B prefill | 80 | −1.47 | 1.000 | 0.53 | 0.981 | 0.019 | 0 |
| 1.7B prefill | 122 | −2.30 | 1.000 | 0.69 | 0 | 1.000 | 0 |
| 1.7B prefill | 200 | −3.82 | 1.000 | 1.01 | 0 | 0.051 | 0.949 |
| 1.7B prefill | 300 | −5.79 | 1.000 | 1.46 | 0 | 0.001 | 0.999 |
| 8B prefill (τ 2.41) | 15 | −0.18 | 0.999 | 0.37 | 1.000 | 0 | 0 |
| 8B prefill | 122 | −2.29 | 1.000 | 0.67 | 0.006 | 0.994 | 0 |
| 8B prefill | 200 | −3.83 | 1.000 | 0.96 | 0 | 0.078 | 0.922 |
| 1.7B decode (τ 1.69) | 40 | 0.52 | 1.000 | 0.14 | 1.000 | 0 | 0 |
| 1.7B decode | 122 | 1.80 | 1.000 | 0.37 | 0 | 1.000 | 0 |
| 1.7B decode | 200 | 3.01 | 1.000 | 0.59 | 0 | 0 | 1.000 |
| 8B decode (τ 2.39) | 80 | 1.43 | 1.000 | 0.31 | 1.000 | 0 | 0 |
| 8B decode | 200 | 3.76 | 1.000 | 0.70 | 0 | 0 | 1.000 |

Coverage was at least 0.995 at every one of the 28 points run (four cells x ΔP
5, 15, 40, 80, 122, 200, 300 W), above the 0.9875 per-cell Bonferroni level;
the words follow the true β as registered. CI runs the same check at 200
designs (coverage ≥ 0.95 asserted) plus full-pipeline WITHIN, OUTSIDE,
INDETERMINATE and NOT ESTIMABLE collections. These are planning scales: the
simulation gives no variance for gap transport, coherent map error, day effects
or refusal rates.

## 10. Blinding and the single run

- Before S1 arms, this registration with the hashes of §13 is on `main`, and the
  lead's freeze addendum records the N1 pin and kit hash.
- No person or agent reads an N1 energy, power, phase duration, residual,
  meter sample or word until the frozen analysis runs once on the closed
  collection. Smoke and span Checks are structure-only (receipt, statuses,
  counts, realized-gap check outcomes, ordering-check outcomes, roster
  deviations). Smoke bundles are never analysed for energy; a dry run of the
  frozen analysis on S0 rows may expose only its refusal code or exit status.
- The magistrate runs the analysis once on the MBP (RL-238 decision 9):
  `python3 -m joulewise.n1_edge_analysis <S1..S4 n1_rows.jsonl> --out <record>`.
  The output is one JSON record (`n1-edge-v1/analysis-record/1`) plus the printed
  words and sentences; it comes to the lead over iCloud; raw data stay on the
  MBP and in the encrypted offload. Any later analysis is labelled exploratory.
- Disclosed: τ_c and the planning σ are released Part 1 values. The design was
  written knowing Part 1's results and before any N1 data existed.

## 11. Inclusion rule (RL-238 decision 7)

N1 prints in Paper 1 if and only if its output record is on `main` by
2026-12-14 23:59:59 PST, whatever its numbers, judged by GitHub activity.
Otherwise the design-only sentence (§8.4) prints. This mirrors RL-230 §3.4. A
slip moves the schedule, never this rule.

## 12. Deviations policy

Any departure from §§3-8 after this registration is recorded in a dated
deviation row (date, reason, whether any N1 data existed, who decided) beside
this file before the analysis runs, or in the paper's deviation log if found
after. The registered output stays primary; an alternative computation is
printed as a labelled sensitivity. Roster departures are printed by the
analysis (`roster_deviations`) and listed. No admission rule, threshold,
variant, word or sentence is changed after any N1 span has run, except to fix
a defect that makes the frozen code fail to compute what this text registers;
such a fix is a deviation row, ruled by the lead before the analysis runs, and
its effect is printed.

## 13. Freeze record

| Item | Path | sha256 |
|---|---|---|
| Frozen analysis | `joulewise/n1_edge_analysis.py` | `6aaf6ea8791e4bb7bf34f89318cfa818de6aff9386b69653a01bfc613b9fc4de` |
| Rows schema | `docs/registrations/n1_edge_v1.schema.json` | `62d8ce4a41d6250b58a3c1b424b99989f5111c27549f5f54262066c6ad28a0f3` |
| Reused enclosure | `scripts/paper/partial_record_enclosure.py` | `0fe7e2dc3c94f03f635e30d925d0f37cf26518341aadc34f95100f3f31d13aee` |
| Reused reducer | `joulewise/reduce.py` | `7b9c0d28869040229e113ea2d40ecc69966075fd34052fbb51cfaffbd9ff9fcc` |
| Reused bundle reader | `joulewise/bundle_read.py` | `8eeae4f575d59447d372ac7184362365cce3b118125791465069ae1a14218403` |
| Reused pulse fit | `joulewise/powermetrics_fiducial.py` | `bcdfeec06a03525cc6f6c700f2e2e6d10341af1323e4f9355b68ee47eb5bd30c` |
| Reused distributions | `joulewise/analysis_engine/distributions.py` | `0a33e588722fc26e5c63e2afc120c99983f8be58e8560ce52d418302f8f4d35d` |
| Model and stack pins | `configs/campaigns/v5_claim_25g83/identity_pins.json` | `513d7d4a98f464c7236b34c53f51cd523a9f45b4d9f05f2282a4a22424b4841d` |
| Stack lock | `env/mac-measurement-lock.txt` | `ced3df78d1a87231636b8e83ab5cc42c8cf4755385baed3e3e81ea4378e51062` |

To be added by the lead's freeze addendum before S1 arms: the N1 pin (merge of
the harness PR), the kit sha256 for S0-S4 and the run-config paths with their
sha256. The analysis prints its own sha256 and the schema's in its record.

## 14. Provenance and changes from the design drafts

Base: the Opus design (`n1-design-opus-1204`). From the Sol design
(`n1-design-sol-1204`), per RL-238: device completion and submission ordering
verified before any gap is treated as idle (§5.1 items 5-6, the `ordering`
block); matching on the measured edge fraction under an explicit clock
envelope (§6.6); prespecified wording for agreement, departure and unresolved
(WITHIN, OUTSIDE, INDETERMINATE in §8). RL-238 rulings applied: native arm kept;
τ_c from Table S5 with Bonferroni over 4 cells; runner kind `n1-edge-v1`;
cooldown 300 s with 4 spans of 72; brackets optional (E3 NOT ESTIMABLE without);
OS build disclosed; inclusion by 2026-12-14; magistrate runs the analysis.

Changes made at registration, before any data, with reasons:
1. Native strata are two measured-edge strata (record centre and ends), not four
   quadrants: in simulation four quadrants left a quadrant under 2 runs in up to
   2.7% of designs (6% for envelope-matched), which would refuse E1 for a reason
   unrelated to the question; the step error depends on f only through f(1−f),
   which the two strata carry. Quadrant means are printed (§7.4).
2. The KM003C meter is not part of the registered analysis (the draft's meter
   variant of A_id and descriptive E5): aligning the meter stream is new
   estimator code that could not be reviewed in time. The meter feed still runs
   and is retained; any meter analysis is exploratory and labelled. V1 carries a
   post-completion tail into A_id (shown in the synthetic check).
3. E3 fits the combined rails (the N1 boundary), and an undetected fit is
   excluded from N and counted, with NOT ESTIMABLE above 10% undetected.
4. Roster, block Latin square, phase rotation and seed are fixed here (§3.3) and
   checked by the analysis.
5. A roster or span departure is disclosed, never a refusal; only invalid rows
   refuse.
6. Unobserved contention (lead ruling, 2026-12-04 06:42 PST). The harness
   emits `quiet_cpu_ok` null where the Part 1 runner does not observe outside
   CPU load, so `n1.quiet_cpu` may never fire. The record counts kept runs with
   null per arm, and a registered sentence names it as a limitation (§5.1 item
   13, §7.4, §8.1). Extended after the harness gate (MED-5, lead
   2026-12-04 07:50 PST): contention during the request is not observed either.
   The sentence says so and prints whenever any run is kept, and
   `part1_exclusions` carries the bundle's `measurement_quality` codes (§5.1
   item 2).
7. Start-phase mechanism aligned with the harness (harness gate LOW-1, lead
   2026-12-04 07:50 PST). The offset is realized on a record grid projected once
   at the measured-window handoff from observed record times. The fallback
   period is the median record width, not a fixed [0, 130 ms) range (§3.2).
   The realized edge fraction that the analysis uses is unchanged (§6.6).
