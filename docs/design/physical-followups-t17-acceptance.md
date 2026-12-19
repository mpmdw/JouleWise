# T17 S0 terminal and structural evidence, contract v1

Tier 2, physical_followups cluster. Freeze this contract and both tests before
implementation. Scope is the item 813 uncounted engineering attempt only. Keep
the original protocol, item 810, the build amendment and service interlock.
No release, host action, remote probe, new polling, instrument access, retry,
selection, inference, publication or automatic progression.

## Interfaces and trust

* `scripts.t17_terminal.clean(ctx, read) -> bool` checks operational records
  after a trusted local close witness. It has no recovery or unlock power.
* `scripts.t17_structure.clean(ctx, read, smoke) -> bool` checks S0 structure
  after independent clearance. Only the verified pinned smoke interface may
  run, once, after all independent checks. Its result still needs lead review.
* Importable Python only. No CLI, implicit filesystem, subprocess, host or
  remote access. Never mutate inputs. Return literal False silently on any
  defect, missing source, unexpected output, read error or timeout. Keep
  private evidence at its authoritative source. No values, logs, exceptions,
  paths, tokens, sample bytes or reader output may escape either interface.
* A separate trusted local verifier derives `ctx` from authenticated,
  immutable release, attempt, reservation, witness and custody records.
  Never deserialize approvals from the runner, user input or an unsigned
  file. The dictionaries in the fixtures specify the in-memory boundary.
  Every digest, identity and claimed fact requires verification by the adapter.
  A reducer alone cannot prove origin, elapsed time, absence or safe recovery.
* Before reading, require exact S0 attempt 1, execution pin, kit and schedule
  digests per the build amendment, current boot UUID, absolute canonical
  approved paths, release and reservation bindings, integer T0, arm within
  0–600 s, and `armed_at < receipt_mtime < checked_at` in integer epoch
  seconds. Mtime is supplementary. No receipt means no structural Check.
  The installer binds the actual output and production root. The tests use
  an invented filesystem. Never accept a test root as production authority.
* For each reducer require its exact logical key set in `ctx["sha256"]`.
  `read(key) -> bytes` returns only the authorized record for that key.
  Derive keys from the fixed roster. Check every digest before parsing.
  The adapter bounds sizes, opens private stable single-link files without
  following aliases, binds device and inode through the last access, and
  prevents replacement during the pinned read. Refuse missing or surplus
  records, invalid UTF-8, duplicate JSON keys, nonfinite numbers, malformed
  JSONL, and wrong types including bool for an integer. Compare nested
  values by schema and type. A zero exit alone never establishes acceptance.

## Operational decision

Before reading require the complete independent `witness` in the fixture.
Its wall instant `close_at_ns` is the positive signed 64-bit integer epoch
nanoseconds observed at stop, in the inclusive range from
`receipt_mtime * 10**9` through `checked_at * 10**9`. Reject the superseded
`close_at` spelling even if both are present. Never round, convert from a
floating-point witness or infer this observation from a receipt. Check the
existing runner's end separately after reading. Its serialized epoch
`Fraction(str(ended["epoch_s"])) * 10**9` must not exceed this instant.
Bind attempt, release, reservation, boot, verified handoff and actual close,
Mac15,9, macOS 26.7.4 build 25G429, clock and OFF policy, zero kernel word,
continuous process exclusion, observed clean wrapper and runner exits, no
service, fence, stopped Spotlight helper, surviving group or power debt, and
live Automatic 0. Require a verified fresh production idle soak, including
1,800 s idle, accepted load and settled 1,200 s tail. Validate the opaque
meter stream and log digests and expected argv independently. Reconnection
still requires verified storage recovery, both reserved-end clocks and the
separate local resolution. A safely recovered failure stays a failed attempt.

1. Read only the seven named records from `operational()`. Match the complete
   `runner_receipt.json` shape, real v1 N1 runner, campaign, twelve ordered
   legs, zero redos, no brackets, E3 not estimable, exact clean span result
   and rc 0. Errors can occur after the span result was formed. The CLI
   serializes deadline as float `T0 + 10970`, work reserve as int 370,
   stamps as float epoch seconds plus integer monotonic ns. Require ordered
   clocks through close. The actual runner's `span_plan.json` starts from
   its own receipt start. Match the exact schedule, both budgets, all caps,
   blackout and fit. Its work deadline is that start plus 9,510 s.
2. Require the 44 ordered steps and 88 paired `chain-stages.jsonl` entries
   in the fixture. Require adjacent start and end with same start, kind and
   cap. Receipt start precedes journal start, then receipt end, journal end
   and next receipt start, allowing equal timestamps from clock resolution.
   Every step rc and journal end rc is integer zero. Journal start rc and
   end time are null. No unexplained waits, omissions, duplicates or overlap.
   Check both frozen passes, night agents, AC, Automatic, display sleep
   success despite the nonfatal path, full 300 s dwell and subsequent
   admitted, enforced, override-free B5 environment before soak. Authenticate
   the compact no-newline preflight, six findings, snapshot and policy.
   Match the absolute fresh soak reference. The soak stage cap is 1,950.0 s.
3. Each ordered leg has one complete attempt in its own runtime directory,
   no contamination or redo, positive consistent slot at most 530 s and
   matching admitted summary. The N1 step result contains only leg_status.
   Require the exact successful Automatic restore command, exit and readback
   with null marker, no foreign marker and no skipped power read.
4. Match all feed files and stop records against the steps. Require 15
   timestamp-bound PASS entries in `volume_censuses.jsonl`, each r1-smoke,
   at start, before soak, before each leg and after stop at close. Require
   classified internal or pseudo mounts only and no reasons. Require an
   ordered `censuses.jsonl` with the pinned pgrep, no-match exit 1, blank
   stdout and null refusal. Its cooperative polling cannot establish full
   process exclusion. Match `meter_supervision.jsonl` to one healthy start
   and stop, no unexplained gap, crash or restart, reaping and empty group
   evidence. Require positive integer polls, positive finite elapsed time,
   zero bad polls and USB errors, and literal present and proven stopped.
   No raw stream, power samples, sensor series or private log reads.

## Structural decision

Before any read require the authentic `clearance` binding the same receipt
digest, attempt, release, reservation, boot, output, kit path and production
root. Require terminal success, complete custody, storage acceptance,
restoration, reserved end and local clearance. Require current free bytes
on that root of at least 25,000,000,000. A failed or missing gate permits
zero reads and zero calls to the pinned reader.

1. Read exactly the sealed receipt, `n1_rows.jsonl`, `n1-smoke-checks.json`,
   twelve runtime row copies, twelve timing sidecars and twelve restricted
   clock views. The logical `clock/Lnnn.json` view is derived privately
   from that canonical bundle's sealed metadata. Expose only anchor status
   and optional clock_step_suspect. The latter is normally absent. Require
   bounded status and no suspect clock. Never open other bundle members.
2. Validate the header first, both distinct builds, clean uncounted S0,
   null exclusion and unwired null bracket. Require twelve exact scheduled
   rows in order, matching runtime copies and canonical relative paths,
   unique IDs, position, model, workload, arm, phase, gap and configuration.
   Require completion, 512 tokens and identical token hashes per cell.
   No Part 1 exclusions. Preserve null quiet_cpu_ok and battery_assist as
   unobserved. Preserve and cross-check phase fallback with its method.
3. Require four literal true aggregate flags. Match all twelve ordered
   summaries to their rows, sidecars and receipt slots before indexing.
   Recheck positive slots, first cooldown exemption and later recovery,
   at least three whole quiet records, 0–5 ms phase lateness, valid start
   support and two realized fractions per cell and arm with circular
   distance at least 0.25. Require native null ordering. For synchronized
   arms recompute ordered host stamps from monotonic_after_s rounded to
   ns, no early decode, and for sync1000 a gap of 995–1,005 ms inclusive.
   Preserve the final 20 ms preparation allowance. Device start is unknown.
4. `smoke(argv)` receives the exact tuple of three flag and path pairs
   in `Probe.check`. The trusted adapter runs the unchanged pinned
   `joulewise.n1_edge_analysis` smoke mode in the approved venv against
   the same immutable input, verified kit and actual internal production
   root. Require full pinned row preflight and all nine predicates through
   that entry. Only the tuple `(0, b"", b"")` with integer rc succeeds.
   Never use synthetic checks, collection or publication modes.

Run `python3 -B -m unittest discover -s tests/contracts/physical_followups`
for these contracts. Add independent adapter and cold review
before any release. The fixture models supplied evidence. It cannot qualify
the host, launch handoff, exclusion, clock, physical storage or recovery.

## S0 acceptance amendment v2

All requirements above remain in force. This amendment applies only to
the first twelve uncounted engineering requests. The registered Part 1 build,
execution pin, file lists, access order, clock checks and hold rules stay fixed.

### Operational close

Before reading any file, match both the authenticated release projection
`sampler_sha256` and the independent close witness field of the same name
to the 25G429 system sampler digest
`60552886b843f3b4483a4f859b06a2a1a4e904d112ea0113d1db10beac116116`.
The installation must verify provenance, stability and close observation
independently. The close join must include the handoff sampler. Missing or
changed identity precludes CLEAN. This confers no right to perform recovery.

Require a snapshot the pinned environment collector could have produced.
Retain the six literal checks. Preserve exact nested schemas and JSON types,
including booleans distinct from numbers. Preserve nullable fields, finite
load diagnostics, free and pressure complement, compressor arithmetic, swap
strings, nominal thermal state and screensaver derivation. Check display
counts, asleep evidence, framebuffer counts and their consistency. The
successful profile can have zero explicit asleep flags on a system without
the Graphics capability. Require a limited clock probe, matching timed error,
package presence and version pairs, and the collector's short error forms.
Partial optional probes and vm_stat fallback remain possible. Keep the
pinned ASCII-escaped outer bytes and unescaped UTF-8 inner hashes separate.
These diagnostics neither establish network time OFF nor add a load cutoff.

Require every subsequent cooperative poll to belong to dwell, soak or
an actual leg attempt. No polling occurs in environment preflight. Preserve
the initial sample, stage coverage, order, separation and independent proof
of continuous exclusion. The producer waits 30 seconds after completing a
poll. That sets no maximum gap. A sparse journal alone cannot prove exclusion.

### Structural access

Require the original elapsed and clearance predicates plus the authenticated
`last_arm`, `recovery_s`, `reserved_end` from the grant in whole seconds.
Bind clearance to independent `reservation_begin`, `reservation_end` and
`finished_at` pairs from the original reservation and successful resolution
on the same boot, release, attempt, receipt and seal. Each pair contains
positive signed-64-bit wall and monotonic nanoseconds in that order.

For N = 1,000,000,000, beginning [w,m] and e = reserved_end × N, require

* armed_at ≤ last_arm and positive recovery_s.
* reserved_end ≥ last_arm + 600 + 10970 + recovery_s.
* w < T0 × N and reservation_end exactly [e, m + e − w].
* Each finish coordinate meets its own end and finish wall ≤ checked_at × N.

A later approved end governs. Refuse before the first of 39 logical reads
on any mismatch. The operational check can run earlier. Independent custody,
grant and source authentication remain mandatory.

For all legs using the fallback phase reference, require exactly one common
first observed epoch over the whole span. Keep per-leg period, seeded phase
and recomputed target checks. A projected map need not have that epoch.
The first-record source is shared by the pinned runner.

### Coherence cases for the v2 review

Check the same producer at every entry. The nonzero release and reservation
digests must differ wherever both exist. Admission has no reservation yet.
Require a consistent canonical upper or lower boot UUID spelling for each
source, preserving the census requirement for lowercase. Item 810 must
remain issued through the reserved end. Reject overlapping role paths and
mount aliases under conservative NFD and case folding. This is only an
early refusal. It cannot establish physical filesystem identity.

Use ordinary physical domains for the collector fields when present.
A share or battery percentage is in [0, 100]. A page size or logical CPU
count is positive. A fallback share must be reproducible from the recorded
free pages and page size and some positive unsigned 64-bit memory size by
the collector's exact floating-point expression. A direct share comes from
a different call. Do not infer it from the page counts. Check uptime against
the collector's clamped difference over its own preflight step. None of
these checks imposes a new performance threshold.

After receipt authentication and before the smoke predicate, require its
monotonic start strictly after the reservation began and end no later than
the verified finish. Each benchmark duration must contain the interval
from just before the prefill start stamp through just after the decode end
stamp on the same monotonic clock. The shared fallback origin, even if
only a late leg uses it, must fall in the first leg between its start and
prefill. The first successful parse is stored even when the projected map
is available. Use no additional raw stream or outcome access.

The long-step cooperative-poll check is conservative. A step includes
startup and teardown, both outside the child's polling loop. A missing
required poll refuses, even when this could be explained by overhead.
Retain independent exclusion evidence. Do not insert new polls.

### Cross-checks at the boundary of two projections

When the release has not expired at arm time, its latest possible arm can
still be at most 600 seconds after the chosen T0. The complete 180-second
exit allowance must fit before queue expiry. Check the plan at that latest
arm plus 600 seconds before any structural read. Continue to authenticate
the full original grant separately.

Check kit and output paths for equality or ancestry in either direction.
For comparison only, normalize to NFD before Unicode case folding and once
more afterwards. Retain the supplied spelling in every receipt. Apply one
mount grammar to both the operational and storage views, including the
root, canonical absolute paths, unique mounts, filesystem and device class.
Only the authenticated storage view can exclude the enrolled target.

Reject an empty stream digest alongside healthy polls or the compact
empty list digest alongside 512 tokens. Empty stdout and stderr are legal.
These checks use the supplied commitments alone. They do not authorize
stream or token reads and cannot prove source integrity.

The same-support interval must contain at least the uncertainty of the
prefill stamp. At the pinned first-sample point the lower anchor offset
is nonpositive and the upper offset is nonnegative. Set both to zero
only to compute the narrowest possible reported interval using the same
operations as the producer. Allow a wider interval, even when it extends
beyond the support. Do not infer an unobserved anchor or a narrower error.

For the same attempt, keep slot, phase wait and paired stamps on their
monotonic clock. Enforce the existing outer duration cap too. Check
setup and cooldown before prefill, the actual wait and overshoot before
the prefill stamp closes, and export after decode. Allow only the rounding
of the producer's operations and the conversion of the step to integer
nanoseconds. Compare stage and request wall intervals on their own clock.
Sequential stages must fit the step and the measured stage, if supplied,
must contain the request. A missing optional duration supplies no time.

Reproduce the pinned parser's available string groups, nonnegative signs,
integer nanosecond idle observation and possible error categories. Apply
the unsigned 64-bit size bound to inferred free bytes even when rounding
would display exactly 100 percent. No new assumed CPU count or clock
precision. Retain the step bounds on uptime. An observer must establish
event order independently of the displayed capture timestamp.

Every digest used as affirmative evidence of a nonempty process, route
control, application, stop or storage record must differ from an all-zero
placeholder, the empty digest and the release or reservation. Distinct
roles with different mandatory record types cannot reuse one record.
Identical commands, application images or a shared route-control document
can legitimately have the same digest. Keep optional absences explicit.
No syntactic digest test replaces custody or authentication.
