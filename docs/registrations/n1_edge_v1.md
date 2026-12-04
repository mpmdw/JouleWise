# N1 phase-edge check: registration (`n1-edge-v1`)

**Status.** Registration under RL-238 (Opus 5.5 lead, prereg owner, 2026-12-04;
`origin/audit/2026-11-10-fable` at `361c643f4`,
`docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md`, last section).
It is registered when it is merged on `main` with the analysis and schema hashes
in §13, before the smoke span (S0) arms. No byte of this file changes after S0 arms.
The lead records the N1 pin and kit hashes in the arm's RUN_STATE item and
the run record, using the separate freeze manifest (§10).
First written by Claude Opus 5.5 (`op-n1-reg-1204`) and revised by Sol 6.2 (`sol-n1-reg-r2-1204`) under the lead's decisions of 2026-12-04; the final-head gate is named in the PR record.
No N1 span, smoke or analysis output existed when this file was written.

The frozen analysis is `joulewise/n1_edge_analysis.py`; its input contract is
`docs/registrations/n1_edge_v1.schema.json`. Where this text and the code
differ, fix the defect before S0 arms or follow §12 for a separate dated
amendment or deviation.

## 1. Question and scope

Part 1 allocates a record that straddles the first-token edge by holding its
average power constant. N1 compares that allocation in native runs with the
quiet-adjusted estimate from runs with a device-synchronized 1 s gap (E1).
E3 describes fitted residual coverage relative to timing witnesses
when a span has an accepted pulse bracket.

The N1 phase-edge check was added on 4 December 2026, after Part 1's analysis was complete. Its thresholds are Part 1's own average first-kind timing bounds from Table S5, borrowed as a yardstick.
N1 was registered before any N1 run.

N1 measures the combined CPU, GPU and ANE rails on the Part 1 M3 Max MacBook
Pro, using its models, workloads and sampler. The observed-arm contrast tests
sensitivity to phase attribution on this setup. Part 1 keeps its registered
numbers and claims. Part 1's quantitative timing allowances are comparison
thresholds here.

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

Every arm takes a paired clock stamp after generation setup to start quiet.
At measured-sampler handoff the harness projects a grid once from the end of
the last complete record on the anchored map. The period is the median of
up to eight recent complete widths. If reading the tail raises, the harness
uses the available recent pre-idle widths. Unavailable tail or anchor with
usable widths takes the fallback. The fallback origin is the first successful
span sampler-readiness observation, and a seeded uniform fraction replaces
the commanded φ. Missing or nonpositive widths, or absent initial sampler
readiness, fail the run. The fallback flag is disclosed.

The target is the first projected grid point at the selected fraction at
least 0.65 s after quiet starts. The harness converts that target to a
monotonic deadline and waits in a short sleep loop. The paired clock stamp
at prefill start gives achieved start. Its projected fraction is a self-check.
The smoke uses achieved start within the final anchored support. E1 instead
computes realized phase at the distinct first-token edge (§6.6).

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
- The harness and analysis implement the same roster independently. Before
  arming, verify the ordered assignments for S0–S4. The freeze reader enforces
  this directly against the kit files and the analysis checks selected rows.
- **Collection close.** The first S4 Check closes collection, including a
  not-clean Check or a Check without usable rows. If no Check occurs by
  2026-12-10 23:59:59 PST (epoch 1796975999), collection closes at that inclusive
  deadline. A Check is a timestamped lead structural adjudication after the
  terminal receipt and fence exit. The lead records its terminal receipt
  time, clean/not-clean status, counted `completed` rows and exclusions.
  If usable rows were never produced, use the receipt's finished-leg count
  for re-arm eligibility only. Unchecked and late attempts contribute no
  rows. Every issued attempt, including a competing attempt, goes into §10.
- **Re-arm.** No individual run is rerun. The first non-S4 initial Check
  strictly before close with not-clean status and fewer than 36 completions
  earns the single re-arm slot (tie by span number). Re-arm that slot if a
  permitted band is available, with the identical kit and roster and a new
  attempt directory. The second attempt must arm after the qualifying Check.
  The last eligible checked attempt with usable rows wins for that slot.
  An unchecked, absent, late or rows-missing retry leaves the first attempt
  selected if it qualifies. S4 only contributes its first attempt.
- **Runner and bands:** runner kind `n1-edge-v1` on the cadence-legs envelope
  (RL-238 decision 3), N1 pin = the merge of the harness PR, planned with ARG
  02:00-02:35, the full fence test and the midday rule like pin A, reserved by a
  lead RUN_STATE item ahead of the filler ladder (RL-238 decision 10).
  RL-238 decision 5 allows Part 1's 59-pulse calibration captures at span
  boundaries. PR #1007's harness has no opening or closing bracket and writes
  `not_wired`. E2 and E3 are NOT ESTIMABLE throughout this campaign.
- **Schedule target (RL-238):** build and gate Fri Dec 4; smoke Sat Dec 5;
  spans Sat Dec 5 to Mon Dec 7; frozen analysis Tue Dec 8. A slip moves these
  dates within the registered close and publication deadlines.
- **Quiet host:** N1 spans follow `[QUIET-MAC]`: the magistrate arms as its
  last act and no agent session is alive during a span.

## 4. Rows contract

Each attempt writes `n1_rows.jsonl` per the shared #1007 schema. Rows carry
design fields, hashes and timing witnesses. A usable file has one matching
span header and all roster slots, with failed, over-cap and unstarted statuses
retained. The reader checks the closed schema, one span per file, and
cross-field contract: bracket bound iff accepted, S0 uncounted and S1–S4
counted, bundle iff completed, gap matching the arm, ordering null for native.
Integral JSON numbers are normalized. Unrepresentable stamps and absolute,
traversing or escaping paths are `rows_schema_invalid`. Duplicate sequence,
run IDs and resolved bundle directories refuse collection before any bundle
access. The committed manifest and observed identities bind resolved paths
and bundle run IDs to individual physical runs. A selected roster mismatch
refuses analysis and is recorded as a deviation. The row schema is unchanged.

## 5. Admission and exclusion

### 5.1 Run level

Admission uses structural predicates, with Part 1's anchor reconstruction
checking native power against interval energy for instrument integrity.
Estimated N1 energies never select the rows.

1. Non-completed status gives `status.<status>`.
2. The writer supplies its controller predicates, including cooldown cap or
   missing cooldown evidence, suspect or unknown idle window, cleanup
   failures, environment admission failure and the controller's failure reason.
   The record prefixes these codes with `part1.`. Request-window contention,
   whole-span physics membership and battery assist require separate evidence.
   Null battery or CPU fields are unavailable observations.
3. Missing required epoch stamps give `n1.stamp_missing` for native or
   `n1.sync_stamp_missing` for sync. Epoch order must be quiet ≤ start <
   prefill end ≤ decode start < decode end, with fence call between prefill
   start and fence return. A failure gives `n1.stamp_order`.
4. Sync runs require an ordering block, zero pre-fence decode submissions and
   nondecreasing monotonic call/return/submit stamps, in that order
   (`n1.ordering_unverified`, `n1.submission_before_fence`,
   `n1.ordering_violated`). A sync1000 gap outside 1000 ± 20 ms, inclusive,
   gives `n1.gap_realized_off`.
5. A token count other than 512 or absent token hash gives `n1.token_mismatch`.
6. Read bundle identity before anchoring. Its normalized bytes must match
   its pinned input config with only the expected run ID substituted, its
   metadata digest must match those bytes, its metadata run ID must
   match the row, and its source Git commit must match the frozen N1 pin. A mismatch gives `n1.run_identity_mismatch`. Bundle read
   and Part 1 anchor failures give `n1.bundle_unreadable` and
   `part1.anchor_not_bounded`.
7. The single prefill and decode windows must bind all four endpoints within
   1 µs. Also bind pre-start quiet and start to the prefill witness, and output
   count and hash to the decode-end witness (`n1.token_witness_mismatch`).
   For sync, bind call, return and submit to their unique timing events
   within 1 µs, bind rounded monotonic ns and submission count exactly, and
   require epoch/monotonic elapsed differences to agree within 1 ms on both
   call-to-return and return-to-submit. Refusals are `n1.stamp_bundle_mismatch`
   and `n1.clock_delta_mismatch`.
8. Check support of [quiet start − m, decode end + m], with support extending
   beyond its right endpoint. Check positive finite widths and continuity of
   the union to 1 µs. An interior hole gives `n1.record_coverage`. A width
   exceeding 1.8 times the run median or an adjacent discontinuity within two
   records of the edges gives `n1.record_gap`, which takes precedence over an
   interior hole there. The width gate is local. A long interior record and
   native capture's cumulative-width reconstruction limit what can be said
   about missed records.
9. Require two guarded records in the gap [fence return + m, decode submit − m]
   for sync1000 (`n1.gap_not_isolated`). Require a whole adjacent quiet
   neighbor at every straddling E1 quiet edge at point and ±m
   (`n1.quiet_side_unresolved`). Dwell and trailing-gap neighbor requirements
   at these placements apply to the respective E2/E6 inputs only (§7.4).
10. A false `quiet_cpu_ok` (outside CPU >0.05 CPU-s/s in a 10 s interval
    overlapping the pre-start quiet or the gap) stages `n1.quiet_cpu`. A
    null is counted and disclosed by arm. Request contention is unobserved.
11. After span exclusions and steps 1–10, eligible native 512-token rows vote
    by model/workload. A unique mode sets the token reference. No eligible
    votes or a tie leaves it unavailable. The ledger reports voters and
    counts. A missing reference or nonmatching hash gives
    `n1.token_mismatch`; a quiet-CPU exclusion can be re-admitted only with
    a matching reference and successful estimation. The reference uses
    measurement admission before V1 availability.
12. Compute per-run values. Numeric failures refuse affected runs or
    estimators. V1 unavailability follows §5.3. Battery assist and fallback
    are disclosed and do not exclude.

### 5.2 Span level

Check commitments, the roster and the frozen N1 pin, kit digest and Part 1
OS-build identity before reading bundles. The lead's blind Check sets
`span_exclusion` from frozen-path/Condition-13 failure, identity verification
failure, a captured physical clock-step hazard, or OS build change. The
registered harness row directly observes failed frozen/Condition-13 steps
and a changed build. The lead records other predicates from blind provenance
and clock witnesses. Missing required identity or structural evidence fails
the Check's admission, with no measurements substituted. The manifest
may add an exclusion beyond the row header and may never clear a header
exclusion. The analysis also excludes later builds differing from the first
non-excluded span in S1–S4 order. Close status alone does not exclude an
otherwise selected span.

### 5.3 Kept minima per model and workload

E1 uses the same complete cases for base, V1 and both V3 shifts. A kept run
with V1 unavailable stays in counts and base-only descriptives and enters
none of the four E1 variants. Both native and sync1000 require 16 complete
cases each, at least two in each point bin, and at least two endpoint-matched
cases in each point bin, per arm. Each variant needs two complete cases per
bin per arm. Otherwise the cell is NOT ESTIMABLE, with a reason. E4 requires
at least 12 kept sync0 runs and two per bin for its constituent contrasts.

## 6. Phase allocation and estimators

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

### 6.3 T, the gapped prefill estimate

T applies Q at both edges of [t_s, t_d]. If one record holds both edges Q
subtracts the two quiet-side contributions from that record. A1 approximates
quiet-side power inside a straddling record using whole quiet records.
A2 uses Part 1's native supports and A3 uses the specified common-shift
placements. A0 (prefill identity) would additionally be needed for a
physical transport argument. Token parity checks output identity. The
P2048 prefix check can flag an arm change, and D42 has no such check.

**One-record post-fence tail.** Adjacent and late whole quiet records can
agree while a tail is entirely inside the straddling record. For a synthetic
125 ms record with the edge at its midpoint, 70 W before and 6 W after and
38 W on both halves produce the same 38 W average. At 6 W in all other
quiet records, both Q level rules give 4.375 J in each case. The true pre-edge
energies are 4.375 J and 2.375 J, a 2 J difference hidden by the record.
Common endpoint shifts do not resolve within-record tails, intermediate
clock placements or arm-specific alignment. The prefix guard can miss
effects localized to the final 390 ms.

### 6.4 A and O for native and sync0

A applies Q at start and the Part 1 held-average allocation at t_e. O uses
Part 1 held-average allocation at both edges. The contrast A − T is between
observed arms. O − A isolates the change in handling the outer edge. For
a single step from P_1 to P_2 at fraction f in a record of width w, the model
gives an earlier-phase allocation error of −f(1−f)·w·(P_1 − P_2).

### 6.5 Registered variants and A_id

- V1 uses the median of exactly the last three whole records of each required
  quiet side (nearest prefill start or decode submit). Fewer than three
  makes V1 unavailable. A boundary aligned exactly with record support
  requires no level at that edge.
- V3+ and V3− move every support by +m or −m and recompute the realized bin in
  both arms. V1 and base have the same placements.
- A_id is max |β_V − β_base| over V1, V3+ and V3−. It is the observed
  sensitivity to these variants, added to the statistical half-width by
  convention. It supplies no bound on true prefill energy. KM003C is
  exploratory and outside the registered calculation.

### 6.6 Common realized-phase standardization

In every arm, f is the fraction through the record holding the final prefill
stamp at that placement. The two preregistered bins are `center` for
¼ ≤ f < ¾ and `edge` otherwise. Each arm's bin carries weight ½, independent of
observed counts, and each bin uses its observed empirical mix. A run is
endpoint-matched when the −m and +m bins agree. Its point bin can differ.
The minima and restricted line group matched runs by their point bin.

β = ½ Σ_r (Ā_native,r − T̄_sync1000,r).
V = ¼ Σ_r (s²_native,r/n_native,r + s²_sync1000,r/n_sync1000,r).
Welch-Satterthwaite degrees of freedom are floored to an integer, minimum 1.
Realized phase is post-assignment. Differential retention, arm-dependent
durations and concentrations within a bin can shift the comparison. The
standardization describes this N1 phase mixture and supplies no uniform-phase
or causal transport. For example, equally weighted phases 0.24 and 0.49
give mean f(1−f) = 0.21615, versus 1/6 at uniform phase.

### 6.7 Target cells

Prefill cells (1.7B, 8B) use β(·, P2048). Decode cells use the registered orientation −β(·, D42).

## 7. Estimands, decision rules and words

### 7.1 E1 (primary), observed-arm contrast per target cell

h = t(1 − 0.05/8, ν)·√V (two-sided, Bonferroni over the 4 cells, at familywise
0.05 under a working assumption of independent runs). I_c = β̂_c ± (h + A_id). Threshold τ_c =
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

**P2048 prefix check.** d = Ō_native − Ō_sync1000 on [t_s, t_e − 0.39 s],
with a two-sided 95% Welch interval and a flag if the interval lies wholly
beyond ±1% of the absolute pooled mean prefix energy. Unavailable and flagged
checks are disclosed beside their respective cells. D42 has no prefix
check. The prefix check does not change the observed-arm decision words.

### 7.2 E3, descriptive fitted residual coverage

For each kept sync1000 run with an accepted span bracket, fit the decode
rise and, for P2048, the prefill fall. Use Part 1's rectangle fitter with
registered limits on combined rails, on supports overlapping
[t_s − 2 s, t_z + 1 s], with commanded windows [t_r, t_z] and (P2048)
[t_s, t_d]. Expand each residual interval by the run's m on both sides, following the
additive anchor rule used by pulse calibration. Compare each expanded interval with [−b_span, b_span]. Entirely inside (inclusive)
counts as within. Disjoint counts as outside. Intersecting but not contained
and undetected intervals are unresolved, with both counts shown separately.
The record gives counts for all attempted edges and by span, model, workload
and edge type. No attempts gives NOT ESTIMABLE. Shared runs and spans and
selective fit detection prevent a population rate claim. A fitted combined-rail
transition and a host stamp witness different events.
The pooled count sentence prints only with its by-span, by-edge-type table
beside it or cited.

### 7.3 E2, native total enclosure with gapped total context

For each kept native run with a native Q total and an accepted bracket, set
reach g = b_span + s + m and build the whole-request enclosure [L,U] from records
wholly inside [t_s + g, t_z − g] (L=0 if empty) and records meeting
[t_s − g, t_z + g]. Use Part 1's nonnegative-record enclosure helper.
Missing outer support or nonadmissible supports leave E2 unavailable.
Native Tot inside the inclusive enclosure is ENCLOSED, otherwise VIOLATED.
The pair word is VIOLATED if any evaluated native run violates, ENCLOSED if at
least one is evaluated and all are enclosed, and NOT ESTIMABLE otherwise.
For each evaluated run list the same-pair, same-commanded-phase gapped mean of
complete within-run D+T, its sample size and its difference from that native
Tot. This contextual comparison does not decide enclosure. A group mean
cannot be used as a prediction for one run. The record also reports the mean
of the run-level ratios L/Tot and (U−L)/Tot across positive native Tot, giving
their denominator. E2 neither adjudicates the timing domain nor vetoes E1.
The absence of an out-of-enclosure run is never cited as support for anything.

### 7.4 Descriptives

- E4 uses base-only native−sync0 and sync0−gapped contrasts with the common
  weights in §6.6 and the E4 minima in §5.3.
- E6 is the unstratified complete native-versus-gapped total comparison in
  the sign (D+T)_gapped − Tot_native, with a two-sided 95% Welch interval from
  within-run sums. Tot applies Q at prefill start and decode end. D applies
  Q at decode start and decode end. E2/E6 require whole quiet neighbors for
  those inputs at point and ±m where an edge straddles. Missing support
  drops only the applicable E2/E6 input. E6 lists missing counts by arm, and
  needs two complete inputs per arm.
- E7 is unstratified mean T in D42 with a two-sided 95% Student-t interval
  (two complete T values minimum), alongside the unstratified native mean O.
- Report mean, min and max of native O−A, and unstratified A−T by span.
- For each quarter-record bin report base mean A minus base mean T in that
  bin, null without both arms. The step comparator averages
  −f(1−f)·w·ΔP over that bin's native runs. ΔP is the mean of
  T/(prefill duration) − D/(decode duration) over complete gapped runs in
  that pair. This rectangular approximation is descriptive. The comparator
  is unavailable without native bin runs or a complete gapped observation.
- Report fallback, exclusions, the immutable input/run ledger, and battery
  yes/no/unknown and unobserved quiet CPU by arm.

### 7.5 Labelled sensitivity lines

Recompute E1 with the load-only exclusions re-admitted, excluding observed
battery assist (keeps unknowns), and restricting both E1 arms to
endpoint-matched runs. These lines decide nothing.
If the paper shows any labelled sensitivity line, it shows all three for
all four cells beside the primary results. It includes each NOT ESTIMABLE
entry and its reason.

## 8. Registered sentences

The record prints an E1 headline, four cell paragraphs in the order of §7.1,
then the scope, the Part 1 comparison or its limitation, the contention
limitation whenever there are kept runs, and E3. An E2 VIOLATED disclosure
appears beside the E1 headline without changing it. Joules print to two
decimals by default. Increase E1 contrast and interval precision together
until their display preserves the registered decision against the stated
threshold, which stays at two decimals. D42 cells with estimates carry the
D42 limitation. P2048 cells with estimates report the prefix check and its
interval when computed, and disclose its unavailability otherwise. Any
published use of N1 E1 also carries the scope, contention and its applicable
cell limitations. The paper consumer preserves the exact paragraph, OS
pairing, the limits on transfer and the cutoff rule.
The paper uses phase-edge check as the sole name and places the label beside every N1
mention. It uses the Table S5 mismatch sentence beside the N1 paragraph
when the printed table differs from the registered thresholds. Outside the
registered §8 sentences, no sentence says that N1 validates, confirms or
bounds a Part 1 number.

### 8.1 Fixed templates

- `N1's phase-standardized native-minus-gapped contrast, with the registered sign for the {cell} cell, was {beta} J [{lo}, {hi}]`
- `, inside the Part 1 comparison threshold of {tau} J.`
- `, outside the Part 1 comparison threshold of {tau} J.`
- `, unresolved against the Part 1 comparison threshold of {tau} J.`
- `N1 could not estimate the observed-arm contrast for the {cell} cell ({reason}).`
- `N1 used the same sampler and the contrast describes the observed N1 arms under the registered sensitivities. A post-fence tail inside one record can change true prefill energy with no change in the contrast.`
- `The P2048 prefix comparison was flagged at {d} J [{lo}, {hi}].`
- `The P2048 prefix comparison was unflagged at {d} J [{lo}, {hi}].`
- `The P2048 prefix comparison was unavailable.`
- `D42 had no prefill-identity check.`
- `For the attempted combined-rail fits, {within} of {attempted} residual intervals lay wholly inside the pulse-derived bound, {outside} were disjoint and {unresolved} were unresolved, including {undetected} undetected fits. Fits share runs and spans.`
- `N1 had no fitted-edge description ({reason}).`
- `The native total estimate was outside its own record enclosure in {k} runs. This is a diagnostic of the estimator and enclosure.`
- `N1 ran on macOS build {n1}. Part 1's sessions ran on build {p1}.`
- `Outside-process CPU load during the request was unobserved in N1. During pre-start quiet and the gap it was unobserved for {n} of the {kept} kept runs (native {native}, sync0 {sync0}, sync1000 {sync1000}).`
- `All four observed-arm contrasts lay within their Part 1 comparison thresholds.`
- `The observed-arm contrast lay outside the Part 1 comparison threshold for {cells}.`
- `The observed-arm comparison was unresolved or unavailable for {cells}.`
- `N1 could not estimate the observed-arm contrasts.`
- `On this stack and sampler, N1 compares Part 1's assignment of energy at the first-token edge with a gap-isolated estimate. It gives no effect size, direction or correction for any Part 1 number.`
- `The E1 intervals were computed under a working assumption of independent runs.`
- `The N1 phase-edge check was added on 4 December 2026, after Part 1's analysis was complete. Its thresholds are Part 1's own average first-kind timing bounds from Table S5, borrowed as a yardstick.`
- `N1 was registered before any N1 run.`
- `The timing bounds in the printed Table S5 differ from the thresholds registered for N1.`
- `The frozen N1 analysis refused ({code}), and this paper reports no number from it.`

### 8.2 Part 1 interpretation

Use both Part 1 comparison sentences when all four E1 cells are estimable,
the roster matches and both P2048 prefix checks are available and unflagged.
Whenever at least one cell is estimable, print the second sentence
regardless of those conditions.

Every E1 word, WITHIN, OUTSIDE or INDETERMINATE, describes the N1 arm comparison, and each is read for Part 1 in the same way. A WITHIN word is not cited as confirming a Part 1 number. Where any cell's word is OUTSIDE, the paper prints beside it, and in Part 1's limitations: "N1 does not separate an error in Part 1's assignment at the first-token edge from an effect of the pause itself, so Part 1's phase split for {cells} carries this as an unresolved limitation."

Part 1 keeps “assigns” for its overlap allocation.

### 8.3 OS-build disclosure

When builds differ, append the OS-build sentence in the same paragraph as
every N1 use. The output does this for each printable paragraph. The paper
consumer repeats the pairing for excerpts, captions and tables.

### 8.4 Absent forms

If the output record is absent from `main` at the cutoff (§11), the paper
prints the one form that is true at print time. The parenthesis is
`(N1: a device-synchronized 1 s pause and a sampling-phase sweep on the same laptop and stack)`.

- (a) Registration not on main. “A phase-edge check (N1: …) was designed but not run for this print.”
- (b) Registered, no counted span closed. “A phase-edge check (N1: …) was registered on ⟨date⟩ and had not been run when this paper was printed.”
- (c) Spans collected, no analysis output. “A phase-edge check (N1: …) was registered on ⟨date⟩ and its runs were collected. Their energy had not been analysed when this paper was printed, and this paper reports no number from it.”
- (d) Analysis output exists, record not on main at the cutoff. “A phase-edge check (N1: …) was registered on ⟨date⟩, run, and analysed on ⟨date⟩, but its public record was not on the project's main branch at this paper's cutoff of 14 December 2026, so this paper reports no result from it.”

Forms (c) and (d) end: “That it is absent was decided by date, by a rule fixed before any N1 run.”
Form (a) uses the design and threshold label without a claim of registration.

## 9. Planning arithmetic and synthetic checks

Under an illustrative independent-run SD of 0.40 J and balanced common bins,
24 per arm gives √V ≈ 0.115 J, ν = 44 and h ≈ 0.30 J before A_id. At a
balanced 16 per arm these give √V ≈ 0.141 J, ν = 28 and h ≈ 0.38 J. At
counts [2,14] in each arm, ν = 2 and the interval can be much wider. These
are arithmetic examples. The working independence model does not supply
a guarantee against day effects or coherent arm differences.

The earlier draft's 28-point power and four-quadrant percentages are
withdrawn because the original drivers were unavailable and the estimand
has changed. The named N1 tests provide the reproducible seeds, waveform
and scenarios. They check numerical behavior under simplified flat and
varying quiet, projected-grid boundaries, a tail hidden inside one record,
phase-dependent retention, span exclusions and all four E1 words. The
jittered fixture's start scheduling is a convenient design fixture.
The registered pre-start quiet minimum is 0.65 s. The separate projected-grid
shortage example uses a deliberately shorter wait to exercise V1 unavailability. These checks establish neither operating power on hardware nor
real coverage, precision or attrition rates.

## 10. Blinding and the single run

Before S0, fix the registration, harness pin and structural smoke criteria.
Before S1, require a passing smoke and commit the lead freeze to the trusted
registration history. Only structural summaries may be exposed before
analysis. No inspection of energy, power, phase duration, residual, meter
samples or result words is allowed. The smoke compiler produces the exact
boolean fields below for S0. Raw sidecars with request-phase durations stay
with the recorder. The magistrate uses structure-only receipt and status
facts and the booleans.

| S0 boolean | Required predicate |
|---|---|
| `soak` | N1 soak on the frozen pin succeeded with a reference. |
| `phase_wait` | All waits overshot their targets by 0–5 ms inclusive, and both S0 runs of every smoke cell and arm have at least three whole quiet records before prefill start (§3.2). |
| `realized_start_spread` | Both anchored start fractions exist for each of six pair/arm groups. Their circular distance is at least ¼ record. |
| `clock_support` | Each anchor is bounded, and handoff and realized support are available. |
| `token_parity` | The two smoke pairs each have one common 512-token hash across their six rows. |
| `cooldown` | Each slot is first-run exempt or recovered under the pinned cooldown policy with verified predecessor or frozen reference. |
| `feed_health` | Required feeds started and stopped, and the receipt reports a stopped KM003C feed with polls, zero bad polls or USB errors, and no feed fault. |
| `power_restored` | Restore step succeeded and the terminal receipt is clean. |
| `slots_and_disk` | Every slot completed within its kit cap and the S1 volume satisfies the launcher’s 25 GB floor. |

The executable gate is
`--smoke S0/n1_rows.jsonl --smoke-kit S0-KIT --production-root OUTPUT-VOLUME`.
It computes the predicates from the harness witnesses without exposing their
values. The boolean JSON option is for synthetic preflight only.
It also requires 12 completed rostered runs, no exclusion, valid sync order
and gap within 1000 ± 5 ms. A smoke-only invocation emits at most a refusal
code and writes no record. Any failure is NO-GO. One fresh S0 retry is allowed
after a dated lead disposition of an operational fault, using the same pin,
kit and gates. A second failure or a needed change goes back to the lead for
a prospective amendment before counted data. Staged artifacts must be
available for an independent blind review of the smoke decision.
A change the smoke forces is a separate dated amendment that names what
the smoke showed.

### Committed inputs

The lead commits `docs/registrations/n1_edge_v1.freeze.json` after the
registered analysis commit and before counted arms. Exact fields:

- `schema` = `n1-edge-v1/freeze/1`, `analysis_commit` and `n1_pin` are full
  commit SHAs, `part1_os_build` is the Part 1 build.
- `kits` maps S0–S4 to each actual kit's `{path, sha256}`.
  `configs` maps the four `model/workload` keys to each run config's
  `{path, sha256}`. These paths are relative to the collection root.

The lead records the pin and kit hashes in RUN_STATE before the arms. The
freeze manifest binds those hashes to the analysis run record.

After close and before unblinding, the lead commits
`docs/registrations/n1_edge_v1.close.json` descended from the freeze.
Exact fields:

- `schema` = `n1-edge-v1/close/1`, `freeze_commit` is the full freeze SHA,
  `closed_at` is the controlling epoch second, and `slots` maps S1–S4
  to lists of attempts in arm order. An empty list binds an absent slot.
- Each attempt has `id` (unique attempt directory basename), `armed_at`,
  `receipt_at`, `checked_at` (integral epoch UTC seconds),
  `close_status` (`clean` or `not_clean`), `completed` (0–72),
  `span_exclusion` (row code or null) and `rows` (`{path, sha256}`, path ending
  in `<id>/n1_rows.jsonl`, or null). Missing receipt and Check times are null.
  Without Check, adjudication fields are null. Exclusions and missing rows
  require an outcome-blind lead Check note with reasons. A nonmissing rows
  descriptor attests structurally usable rows. A failed digest or invariance
  check refuses collection rather than switching attempts.

Use the lead's designated single collection root, with read-only staged input
bytes. From a checkout at the freeze manifest's `analysis_commit`, run
`python3 -m joulewise.n1_edge_analysis --collection ROOT --freeze SHA --close SHA`.
Fetch the freeze and close commits into that repository before invoking the
command. Rehearse this path on synthetic inputs before the first production
run. The CLI verifies the committed blobs and
chronology, checks §13 pins, derives attempt selection and verifies rows.
It reserves `ROOT/n1-analysis-record.json` exclusively. The record includes
the commitment digests, verified N1 pin and kit hashes, selected attempts
and reasons. The lead commits the
close manifest before the magistrate receives authority to execute that
command. Git ancestry and timestamps corroborate the event order. The lead
attests actual publication, blind decision making and physical custody.

## 11. Inclusion rule

N1 prints if and only if its output record is on main by 2026-12-14 23:59:59
PST, whatever its numbers or words, a structured refusal included.
Before S0, the lead names the publisher in RUN_STATE and records that the
first complete output will be committed to main at
`docs/registrations/n1_edge_v1.record.json` on receipt, including a refusal.
The production CLI gives a receipt notice and exit status. It writes words,
sentences and values to the record for the publisher to transfer unopened.
The magistrate records output and handoff times. The publisher verifies the
push in GitHub activity before anyone opens the record. If the record
misses the deadline, the lead publishes it when available and logs the
handoff and the reason for the delay. The paper consumer applies the
cutoff to every use. An included structured refusal uses §8.1's fixed
sentence with its structural code. Late or alternate calculations are
exploratory.

The lead takes the two main SHAs at cutoff and print from GitHub activity.
Run `python3 -m joulewise.n1_edge_analysis --publication --cutoff-main SHA --print-main SHA`.
Publication checks for the record blob at the cutoff. A commit dated after
the cutoff is invalid as the cutoff snapshot. Contradictory registration
and publication evidence refuses.

For a registered absent case, pass `--registered-at EPOCH` for the first
entry on main from GitHub activity, even for a fast-forward, and
`--printed-at EPOCH` for actual print time. Both use integral UTC seconds.
Pass `--magistrate-receipt PATH`, whose exact structural keys are:

- `schema` = `n1-edge-v1/publication-receipt/2`.
- `counted_span_closed` and `counted_run_collected` are booleans. The latter
  requires at least one completed counted run.
- `analysis_output_at` is the UTC epoch second when the first complete
  output existed, including a structured refusal, or null. A reserved
  empty file is incomplete.
- `close_commit` and `record_commit` are the full SHAs when committed,
  including commits off main, or null.

The selector also finds close and record commitments on print-time main.
Optional `--close SHA` and `--record-commit SHA` corroborate the receipt.
The selector checks the close manifest and chronology. An output after a
counted close selects (d). Otherwise evidence of a completed counted run
selects (c), and no counted close selects (b). A counted close with zero
completed runs and no analysis output provides no truthful absent form.
The selector refuses in that state.

Dates print in Pacific time. The command returns the form, exact sentence
and companion label. `--table-s5-differs` adds the mismatch sentence when
the paper consumer finds a discrepancy. Inclusion and form selection use
only Git metadata and structural evidence. The record blob stays unopened.

## 12. Deviations policy

Log any departure with date, reason, who ruled and whether data existed.
Preserve failed attempts, rows and the first analysis record. A frozen
refusal stays primary. If the reserved output is empty after interruption,
report a frozen execution failure, and preserve the empty path and receipt.
The registration file stays frozen from S0. A later bug fix or rerun can
produce a labelled exploratory record under a separate ruling. The
publication cutoff is independent of the result.

## 13. Freeze record

| Item | Path | sha256 |
|---|---|---|
| Frozen analysis | `joulewise/n1_edge_analysis.py` | `dd37a80e7998d3e22592f5f4d1dcb21cec45cdf40cf56b910c95b828f282547c` |
| Rows schema | `docs/registrations/n1_edge_v1.schema.json` | `62d8ce4a41d6250b58a3c1b424b99989f5111c27549f5f54262066c6ad28a0f3` |
| Reused enclosure | `scripts/paper/partial_record_enclosure.py` | `0fe7e2dc3c94f03f635e30d925d0f37cf26518341aadc34f95100f3f31d13aee` |
| Reused reducer | `joulewise/reduce.py` | `7b9c0d28869040229e113ea2d40ecc69966075fd34052fbb51cfaffbd9ff9fcc` |
| Reused bundle reader | `joulewise/bundle_read.py` | `8eeae4f575d59447d372ac7184362365cce3b118125791465069ae1a14218403` |
| Reused pulse fit | `joulewise/powermetrics_fiducial.py` | `bcdfeec06a03525cc6f6c700f2e2e6d10341af1323e4f9355b68ee47eb5bd30c` |
| Reused distributions | `joulewise/analysis_engine/distributions.py` | `0a33e588722fc26e5c63e2afc120c99983f8be58e8560ce52d418302f8f4d35d` |
| Reused anchor reconstruction | `joulewise/uncertainty_evidence.py` | `b583f35affb33394532424295ac70261b895e1b6f2faa6ec87ee89c79cd94ae8` |
| Reused raw sampler parser | `joulewise/adapters/powermetrics.py` | `70f47086b2445e88d0cb25ed2d47751dfd99843d0cf1e149f2fe630c5116e5e4` |
| Reused config schema | `joulewise/schemas.py` | `f47fbf68c2c4a931854995d1258425b476c4bc8a686dfccf011d9caef092cc3b` |
| Reused authentication reader | `joulewise/authentication_io.py` | `5a959cfe09b932bb043945b95e939cac56b23febf519cc9f08dce780f336c492` |
| Model and stack pins | `configs/campaigns/v5_claim_25g83/identity_pins.json` | `513d7d4a98f464c7236b34c53f51cd523a9f45b4d9f05f2282a4a22424b4841d` |
| Stack lock | `env/mac-measurement-lock.txt` | `ced3df78d1a87231636b8e83ab5cc42c8cf4755385baed3e3e81ea4378e51062` |

The lead's freeze commit binds the final analysis checkout and physical-run
identity artifacts in §10. The analysis verifies every listed pin and compares tracked JouleWise code
and the enclosure helper with the frozen Git revision. This covers the
executed code closure including anchor reconstruction, parser, configuration
and bundle authentication. The lead freezes environment and installed revisions as
part of the kit.

## 14. Provenance and choices made at registration

Base: Opus design (`n1-design-opus-1204`). Sol contributed synchronization
ordering, explicit clock-envelope matching and wording for the observed-arm
comparison.
RL-238 keeps the native arm, Table S5 targets and four-cell Bonferroni,
cadence-legs runner, 300 s cooldown, 4×72 roster, optional brackets, OS-build
disclosure, December 14 publication cutoff and magistrate analysis. The
acting research lead narrowed the claims before any N1 hardware data.

1. Seeded Latin block order, rotated commanded phases and ordered smoke
   roster. Roster implementations are independently checked. Projected-grid
   target, bounded fallback and realized start evidence follow the harness.
2. First S4 Check or inclusive deadline closes collection. Single priority
   re-arm for qualifying non-S4 slots. Commit the pre-arm identities and
   outcome-blind close manifest. Keep all attempts and bind one input roster.
3. Enforce distinct run IDs, canonical paths, exact config bytes, stamp
   witnesses and epoch/monotonic agreement. Form the modal token reference
   only from eligible native 512-token witnesses after blind span exclusions.
   Unknown contention and assistance stay observed as unknown.
4. A and T compare observed arms under common equal weights on two realized
   bins, with ±m reassignment and endpoint matching. No uniform-phase,
   true-energy or causal transport. V1 uses exactly three whole records
   where a level is needed. Use complete-case E1 and keep base-only
   descriptives. A_id is observed sensitivity, including neither a hidden
   one-record tail bound nor meter information.
5. Keep the registered signed cells, thresholds and strict interval
   words. P2048 prefix flag and D42 design limitation are disclosed. Only
   the qualitative, gated Part 1 sentence transfers. Numeric model-contrast
   corrections were dropped because the comparison cannot identify them.
6. E3 describes fitted intervals by span/model/workload/edge with missing
   and overlapping fits counted. Use the run's trace-anchor bound. Drop the
   iid rate, 5% certificate and sixteen-product headline.
7. E2 compares totals and evaluates native Tot in its own enclosure. Gapped
   totals provide same-command context. Aggregate positive-total ratios at
   run level. E2 no longer vetoes E1. E6 uses the within-run gapped total,
   complete inputs and their missingness. Dwell and trailing gap gate
   E2/E6 inputs only. Specify E4/E7 weighting and the step comparator.
8. Retain only model-conditional synthetic checks. Use balanced Welch
   arithmetic for sizing, register smoke booleans, and give refusal,
   publication and amendment handling. Pair OS builds with each output use.
9. KM003C and alternate analysis, including any meter-alignment variant, are
   exploratory. The harness retains the feed separately.
10. RL-243 amends the publication and review record before S0. The cutoff
    still uses the record's presence on main. Structural evidence selects
    four distinct absent forms. Part 1 uses the after-analysis label, the
    Table S5 mismatch disclosure and the same interpretation for every E1
    word. An OUTSIDE cell carries the registered limitation. E3 pooled
    wording travels with its table, and E2's absence of failure supplies
    no support. The PR record names each builder and the fresh final-head
    review seat.
11. The Mythos gate and lead's pre-S0 revision set a 0.65 s quiet wait and
    put the identity commitments outside this file. The unreachable
    `part1.clock_step_suspect` claims were removed and the current harness
    bracket status was disclosed. Whenever any E1 cell is estimable the
    record prints the Part 1 limitation. It reports all computed prefix
    checks and preserves the E1 decision in displayed precision. Any
    published sensitivity display includes all three checks. The publisher
    receives the unopened record, and the selector checks the cutoff
    snapshot and structural evidence before assigning an absent form.
