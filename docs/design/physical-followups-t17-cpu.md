# T17 S0 3×60 s CPU admission projection · Tier 2 contract v2

PROVISIONAL for T17-S0-a1 uncounted only (items 810 and 813). Pure non-host
projection feeding unchanged `scripts.t17_launch.prepared`, `scripts.t17_owner`,
and `scripts.t17_storage.prepared`, interoperable with `scripts.t17_census.clean`
and `scripts.t17_pidreader.sample`. No changes to existing guards or frozen pin
`f5cc50b711504dab290e6336ba6ef36654a10c86`. Grants no observation, release,
installation, launch, retry, or outcome access.

## Pure interface

`scripts.t17_cpu.project(ctx, snapshots) -> dict | None` is an import-only,
standard-library reducer. No CLI, host probes, filesystem, network, clocks,
subprocesses, stdout/stderr, or input mutation. Return `None` silently on any
invalid type (including `bool` for `int`/`float`), missing or extra key,
non-finite float, malformed UUID/digest/decimal, clock anomaly, incomplete
table, or non-qualifying census.

The trusted local adapter owns acquisition, authentication, private raw-byte
retention, and live control. A passing projection proves only mathematical
consistency of the supplied snapshots; it never authenticates inputs or clears
`t17_census`, storage, D-186 clocks, or the frozen in-span dwell and soak.

## Closed inputs

`ctx` carries exact keys `scope`, `preflight_begin`, `preflight_done`,
`network_off_ns`, `storage_pre_tick_ns`, `allowed_t0`, and `owner`:
* `scope`: `attempt` (`"T17-S0-a1"`), nonzero canonical lowercase `boot` UUID,
  `uid` (`1 <= uid <= 2147483647`), nonzero 64-hex `release_sha256` and
  `reservation_sha256`.
* `preflight_begin`, `preflight_done`, `network_off_ns`: positive int64
  `[wall_ns, monotonic_ns]` pairs with `preflight_begin <= preflight_done`.
* `storage_pre_tick_ns`: positive int64; `allowed_t0`: ordered `[lo_s, hi_s]`.
* `owner`: `{"pid": 2..2**31-1, "birth_us": >0}` with `birth_us * 1000 <= preflight_begin[0]`.

`snapshots` is an ordered list of `>= 4` dicts (`m = len(snapshots) - 1 >= 3`
contiguous intervals). Each snapshot has exact keys `boot`, `started`,
`finished`, `processes`, `source_sha256`, and `diagnostics`:
* `boot == ctx["scope"]["boot"]`; `started <= finished` as positive int64
  `[wall_ns, monotonic_ns, monotonic_raw_ns]` triples; nonzero 64-hex
  `source_sha256`.
* `processes`: non-empty full cross-UID list. Each row has exact keys `pid`,
  `birth_us`, `ppid`, `uid`, `pcpu`, `cpu_ns` (no `comm`/`argv` field; name
  ignores and agent exemptions are structurally excluded).
  * `pid` distinct (`0..2**31-1`); exactly one PID 1 with `ppid == 0, uid == 0, birth_us > 0`;
    optional PID 0 with `ppid == 0, uid == 0, birth_us >= 0`; for `pid >= 1`,
    `(pid == 1) == (ppid == 0)`, acyclic parent chain to PID 1, `parent.birth_us <= child.birth_us`.
  * Unsigned Darwin `uid_t` (matching `t17_pidreader`): `0 <= uid <= 2147483647`
    or exactly `4294967294` (`0xFFFFFFFE`, kernel `nobody` `-2`). Never decode as
    signed `uid >= 0` rejecting `nobody`. No cross-UID exclusions.
  * `ctx["owner"]` must appear in every snapshot with `uid == ctx["scope"]["uid"]`
    and is **not exempted** (no exempt actors).
  * `pcpu`: nonnegative ASCII decimal string of at most 64 bytes (full match `[0-9]+(?:[.][0-9]+)?`);
    `cpu_ns`: exact `int >= 0` (`None` / `EPERM` refuses).
* `diagnostics`: `None` or a plain JSON dict of diagnostic figures, **strictly isolated from the hard
  gate** (never alters pass/fail; experimental host ticks or aggregate metrics
  stay diagnostic only pending `25G429` validation).

## Hard gate: two independent conjuncts (zero exemptions, no aggregate cap)

Every snapshot pair `(A, B)` must be non-overlapping (`B.started > A.finished`),
span at least 60 s on both wall and monotonic clocks (`B.started[k] - A.finished[k] >= 60 * NS`
for `k in (0, 1)`). Sleep divergence is one global bound: over **every supplied edge** (`started` and
`finished` of each of `S_0..S_m`, including boundaries outside the census),
`max(e[2] - e[1]) - min(e[2] - e[1]) <= 100_000_000` (`RUN_STATE.md` item 19). Any pair of edges
beyond that bound refuses the whole input. This is the only skew bound in the reducer (v2).

For each interval `(A, B)`, both independent conjuncts must hold over **every**
process across all UIDs, including the observer:
1. **Historical endpoint `ps pcpu` conjunct:** Exact decimal `Decimal(p["pcpu"]) < 30`
   for every row in `B["processes"]` (no `int()` truncation; `30.0` fails).
2. **Fixed-60 s `TIME`-delta conjunct:** Identify processes by `(pid, birth_us)`.
   * Surviving `(pid, birth_us)`: if `B.cpu_ns < A.cpu_ns` (zombie regression),
     refuse the projection. Never skip the counter. Otherwise
     `delta_ns = B.cpu_ns - A.cpu_ns`.
   * New `(pid, birth_us)`: reject PID 0 as new; reject pre-existing process
     missed by `A` (`birth_us * 1000 + 1000 <= A.started[0]` → `None`); else
     `delta_ns = B.cpu_ns`. Same-PID reuse requires `b_after > b_before` and is
     split into departed + new (never subtracted).
   * Carry-forward departed offender: if `(pid, birth_us)` was `>= 30%` in the
     immediately preceding interval and departed before `B`, interval fails
     (`qualifies = False`).
   * First-boundary seed (v2): `S_0` is an offender baseline for interval 0. A row of `S_0`
     whose `pcpu` is exactly `>= 30`, or whose directed ceiling is `>= 30.0`, and whose
     `(pid, birth_us)` is absent from `S_1` (including same-PID reuse) fails interval 0. `S_0`
     has no delta, so only its endpoint figure seeds. The seed is never carried past interval 0
     and never changes `top_foreign_pct`. A seeded row still present in `S_1` is judged only by
     the two conjuncts at `S_1` (surviving endpoint semantics are unchanged).
   * Charge `(delta_ns + 10_000_000)` (`+0.01 s` Darwin `ps TIME` hundredths
     quantum) over the **fixed 60 s nominal denominator** (`Fraction(100 * (delta_ns + 10_000_000), 60 * NS)`).
     Charging all CPU over any longer interval to 60 s prevents stretching and
     midpoint dilution without an arbitrary upper-duration cap.

Set `top_foreign_pct = ceil_float(max(endpoint_top_pcpu, interval_top_delta_pct))`
using directed IEEE-754 ceiling (`Fraction(f) >= exact`, never rounding a fail
to a pass). Interval `qualifies` iff no regression, no carried-over departure
(for interval 0, no departed first-boundary offender), exact max `< 30`, and
`0.0 <= top_foreign_pct < 30.0`. A non-qualifying early interval, including a vetoed
interval 0, does not refuse the input: a genuine later final triple may still qualify.

## Sequence projection and guard interoperability

Require `preflight_done <= S_0.started[:2]`, `network_off_ns + 600 * NS <= S_0.started[:2]`,
and `storage_pre_tick_ns < S_0.started[1]`. Earlier non-qualifying busy intervals
remain in `"intervals"` outside `"census"`. Return a dict iff the **final three**
intervals `(m-3, m-2, m-1)` all qualify, `t0 = S_m.finished[0] // NS` satisfies
`preflight_begin[0] // NS < t0`, `max(S_m.finished[k] - preflight_begin[k]) <= 3600 * NS`,
`allowed_t0[0] <= t0 <= allowed_t0[1]`, legal PST band (`t17_terminal._legal_plan(t0)`
and `FIRST <= t0 < EXPIRES`), and `census_begin_ns - preflight_begin[1] <= 3420 * NS`.

Project `census[i] = {"start": A.finished[:2], "end": B.finished[:2], "top_foreign_pct": f}`
for `i = 0, 1, 2`, `census_begin_ns = census[0]["start"][1]`, and `t0`. These
plug directly into unchanged `t17_launch.prepared`, `t17_owner`, and
`t17_storage.prepared` with zero resident helper processes at `t17_census.clean`.

## Limits, science difference, and minimal source design

* **No promise of absolute CPU coverage:** Unprivileged endpoint sampling on
  Darwin cannot prove zero work by unobserved short-lived processes or unlisted
  PID 0 (`kernel_task`). Quantized 100 Hz `host_processor_info` ticks are
  periodic statistical samples (sub-tick bursts can alias to 0 ticks, and
  asynchronous post-host surviving CPU can cancel departed CPU in
  `host - sum(ps)` — proved in `test_t17_cpu.py`). Host ticks and aggregate
  totals belong in `diagnostics`, not in uncalibrated hard gates.
* **Minimal historical-conformant source:** Outside this reducer, the local
  adapter captures four boundary snapshots (`>= 60 s` apart) joining unprivileged
  `KERN_PROC_ALL` (`birth_us`, unsigned `uid_t`, `ppid`) with OS-provided
  `/bin/ps -Ao pid,ppid,uid,time,pcpu` (`LC_ALL=C`), failing closed on join
  mismatch or unreadable rows, with optional non-gating `host_processor_info` in
  `diagnostics`. Zero new privileges, zero resident pollers.
* **Science difference vs. historical N1 S0:** Pre-arm `< 30%` remains an
  operational pre-arm screen (uncounted S0 only; scientific quietness is guarded
  by the frozen in-span 300 s dwell and 1,950 s soak). Removing name/agent/observer
  exemptions, enforcing exact decimal `< 30`, and adding the fixed-60 s `TIME`-delta
  conjunct strictly narrows admitted pre-arm states before `T0` without changing
  any scientific estimator or relaxing any guard.

## Exact decisions for the projection

Use exact built-in types for closed dictionaries and lists throughout,
and lower-case hexadecimal for digests. Require a fresh source digest at
each boundary. Keep epoch, elapsed and PID birth comparisons componentwise.
No process birth later than the finish of its observation. Never accept
a UID change for a surviving PID and birth. Refuse inconsistent reuse
across the entire history, including a return after apparent departure.
Use signed 64-bit nonnegative CPU nanoseconds. Require all three clocks
to advance between snapshots, and bound sleep divergence once, globally,
over all supplied edges. No clock adjustment or calibration is inferred
here. All separate D-186 checks still apply.

Return only `schema` set to `joulewise.t17.s0.a1.cpu_census.v1`, a copy of
`scope`, `t0`, `census_begin_ns`, the three-row `census`, zero-based
`qualifying_indices` for that trailing triple, and `intervals` in order.
Interval entries have `start`, `end`, `top_foreign_pct` and Boolean
`qualifies`. Preserve the observed maximum even for a carry-over veto.
Treat a counter regression as loss of identity proof and refuse the
entire input. Do not replace, rescan or discard malformed boundaries.
Keep diagnostics separate. Their finite numeric values never influence
the gate. A malformed envelope still refuses. Bound diagnostic inputs
to 4,096 value nodes including the root at depth zero, maximum depth
16, UTF-8 keys at most 256 bytes, strings at most 4,096 bytes and
integers from signed 64-bit minimum to unsigned 64-bit maximum. Reject
cycles. These limits apply only to optional diagnostics.

Require all acquisition and launch identities to match before use.
Qualify the time source, quantization bound, joins, observer process and
the exact decimal grammar on the actual build before use. The reader
must include its own cost. Unexplained churn, dropped rows, incomplete
coverage, a late sample, or an unobserved wall step cannot be excused by
a clean projection. No automatic restart after a refusal.

## v2 delta, remaining blind spots and separate live obligations

v2 changes two things and nothing else. (1) The first-boundary seed above. (2) The sleep bound
is stated as one global spread over all supplied edges. Thresholds, the fixed 60 s
denominator, the directed ceiling, the `+0.01 s` quantum, surviving-row semantics, the output
shape and every other gate are unchanged. v2 grants no observation, release or launch.

Still not covered by a clean projection, by design of endpoint sampling:
* CPU burned by any row that departs between two boundaries, when it was below 30 at the
  earlier boundary (for `S_0`) or was not an offender in the preceding interval.
* Processes born and gone between two boundaries, and work after a row was sampled.
* A row hot at `S_0` that survives quietly into `S_1`. Its earlier load predates the census.

Obligations of the trusted local adapter and of real D-186. This reducer does not check them
and a returned dict never satisfies them:
* **Wall continuity.** No wall-to-monotonic threshold exists here. A wall step between or
  inside snapshots can still project and moves `t0`. Real D-186 clock evidence must refuse it.
* **Snapshot duration and freshness.** `started <= finished` is the only bound on one
  snapshot. The adapter must bound acquisition time and refuse a late or stale sample.
* **Inner stamps.** Only `started` and `finished` reach the reducer. Any other stamp taken
  during acquisition must be held to the same 100 ms spread by the adapter.
* **Build 25G429 qualification before any use:** units, quantum and monotonicity of `ps` `TIME`
  on this hardware, the exact `pcpu` grammar, the `ps` and `KERN_PROC_ALL` join, cross-UID
  visibility and observer cost. The quantum allowance and the delta conjunct depend on these.
* **PID 0 birth.** The reducer's `birth_us >= 0` for PID 0 is not a waiver. Rows joined from
  `t17_pidreader` need a strictly positive start time, and that reader refuses otherwise.
