# Daily calibration timing for 25G429

Tier 2 v2 proposal for physical_followups. Freeze before implementation. This component grants no authority to collect, inspect values, issue, or advance a day. Items 813, 814 and [the custody contract](physical-followups-calibration-custody.md) stand.

## One job

`joulewise.followup_timing.project_timing(seal, days, *, pacific)` projects already authenticated timing facts for the blind reducer. Return a tuple in the input order, one plain dict per supplied day with exactly `scheduled`, `actual` and `clocks`. The caller attaches each dict to that same window. No decisions, thresholds for sleep, count changes, control path or retry here. Never mutate inputs, log, format evidence in an exception, read files or clocks, run commands, or accept raw artifacts, bounds, screen bits, power values, pulse data or outcomes.

The importer authenticates the registered bytes, exact launch and terminal provenance, complete ledger history and custody before extracting these fields. A plausible dict or equal sequence alone proves none of that. It must preserve every attempt and independently record every proved stop even if timing is unknown or this function refuses. Finish the blind decision at day close before any subsequent release. Existing immediate safety stops and writer refusals stand. This adds no inspection between slots.

## Interface

Use exact built-in types, closed dicts, tuples in physical order and every key below. IDs have 1–256 characters and cannot be all whitespace. Digests are lowercase SHA-256 hex. Pins are `(positive_int_sequence, digest)` at actual receipt targets, including the intervening controls in the sequence count. A bool is never an integer. Reject foreign keys, wrong containers, malformed seal, schedule or day identity, and order or linkage errors with only `ValueError("timing_input")`. Preserve missing physical evidence as specified below. Never sort, substitute or pick the most favorable duplicate.

* Use the blind seal `registration, build, zone, base, roster`. Require a registration digest, build `25G429`, zone `America/Los_Angeles`, a pin at 402 and three roster entries with `session, date, attempts, scheduled`. Require unique sessions, increasing distinct canonical Gregorian YYYY-MM-DD dates, and twelve globally unique attempt IDs per session in d01 through d12 order. Validate the entire seal even with zero days. The importer checks the frozen plan and reservation against the exact chain arguments for every slot, including unused ones.
* `pacific` is the caller's preloaded `zoneinfo.ZoneInfo` with that key. Reject subclasses, aliases and keyless objects. The importer supplies the identical authenticated object to both timing and blind decision checks. Neither module constructs a zone. Authenticate the zone file and retain its release and digest outside this function. A key alone cannot verify those bytes.
* `days` is a tuple of zero through three elapsed assignments in roster order. An explicit `None` marks a missed session and returns its sealed schedule and two unknowns. Do not pad future assignments. Otherwise require `registration, session, scheduled, attempts, plan, prior, opening, terminal, boot, d01, edges`. Match the first four exactly to the seal and position. `plan` is the authenticated plan digest. `prior` is the base or preceding terminal pin, `opening` the later opening pin, `terminal` the still later final or abort pin or `None` for an open session. A missing session leaves the prior pin unchanged. No successor can link through an open one. The importer verifies actual chain membership, kind, state, all slot coordinates, abort reason and any dangling claim. Do not infer a terminal from row count.
* `scheduled` is the sealed d01 instant, to whole seconds in the exact form `YYYY-MM-DDTHH:MM:SS±HH:MM`. Require its civil date to match its assignment and its full string to round-trip via UTC to Pacific. Both fall offsets are valid at a repeated hour. Reject gaps, wrong offsets, missing seconds, fractional seconds and alternate spellings. Return the sealed string even for a missed session.

Use unsigned 64-bit integers and at most 16 clock edges. Oversize input
holds the full inventory without truncation. Verify commissioning coverage
of these representation bounds before registration. On refusal report
only the fixed code, with no chained cause, context or private text, even
inside an active exception handler. Keep the public entry as the innermost
traceback frame. Never log traceback locals.

## Actual d01

Missing sessions are a desk refusal. Commit the missed assignment and
preserve all later evidence independently. No fabricated opening or
substitute day may be passed to the [blind reducer](physical-followups-blind.md).
The mere absence of a failure in a reduced shorter prefix does not
authorize a launch. Require a nonzero boot UUID. Match every scalar and
pin with its exact type, including in cross-record comparisons. A repeated
opening or terminal digest, even with a different sequence, is a linkage
error. A d01 pin with a digest reused from prior, opening or terminal
evidence cannot establish the actual start. Invalid scalar witnesses
return the corresponding unknown. Reject malformed record shapes.

Use only the d01 finalization target, irrespective of disposition, including an ordinary-invalid capture, a later abort or an open suffix. The importer checks its exact sequence and digest against the authenticated physical prefix, slot, attempt, epoch, T1 and original committed evidence. For an open session consult the session's finalized slots because the terminal observation list omits them. No d02, launch, first parse, log, filesystem, finalization or recovery time may stand in.

`d01` is `None` when no unique authenticated final exists. Otherwise it has `session, slot, attempt, pin, artifacts, capture_wall_time_s, proof`. Match the day, literal `d01`, first reserved attempt and a pin strictly after opening and before any terminal. The terminal in a twelve-slot session is a later finalization or a separate abort. `artifacts` is the receipt's ordered digest triple for manifest, instrument evidence and events. `proof` is `None` or a dict with `validation_id, artifacts, capture_wall_time_s, sampling_started_epoch_s, events_min_s`. Require the validation ID to match the attempt and the independently computed digest triple to match the receipt.

The importer verifies the manifest's evidence and event hashes, the evidence's event hash, the original content identity, and matching validation IDs. Use selective parsing with duplicate detection. The timing fields are the original numeric tokens of `instrument_evidence.json` at `capture_wall_time_s` and `clock_anchor.clock_stamps.sampling_started.epoch_s`. Do not decode unrelated values for timing. For the complete authenticated event stream use [capture_wall_time_from_events](../../joulewise/powermetrics_fiducial.py#L185) once. Pass its finite nonnegative float minimum as `events_min_s`. A missing, repeated or unidentifiable start event, incomplete stream or helper failure leaves this fact unknown. The event is a separate read just after the stamp. Require the existing [absolute difference of at most one second](../../joulewise/calibration_bracketing.py#L1810) between that minimum and the receipt converted to binary64. Never choose the day from this corroborating read.

The [writer](../../scripts/validate_powermetrics_fiducial.py#L2708) takes one `sampling_started` stamp after rollover. It serializes the same epoch into the [receipt and evidence](../../scripts/validate_powermetrics_fiducial.py#L2952) and passes the stamp to the [anchor](../../joulewise/uncertainty_evidence.py#L964), including unresolved anchors. Compare these three strings as exact finite nonnegative decimals in ASCII JSON number syntax. Use the original receipt string and two number tokens, never a numeric string from JSON. Floor the agreed epoch to an integer UTC second **before** calendar conversion. Convert that UTC integer to Pacific and emit `isoformat(timespec="seconds")`. Do not let microsecond or float rounding carry a stamp over midnight. Keep an authenticated early or off-date actual unchanged for reduction. Later slots may cross midnight.

Missing, conflicting, out-of-range or malformed d01 evidence yields `actual=None`, independently of the clock pair. This includes absent scalar values, mismatched identities, coordinates or hashes, and disagreement between the stamps or with events. Do not repair an unknown by re-reading a subset.

## Whole-session clocks

A prospective pinned launch owner records one pair immediately **before** starting the derivation chain, ahead of reservation and settle, and one **after** the chain has terminated and the session has finalized or aborted. Include all waits and the entire suffix. Preserve the original pairs and independently authenticated boot identity at both boundaries. Bind them to the same registered launch and the prior and terminal pins in immutable custody. Link the start to the prior pin at launch. Link the end to the observed terminal target and confirm that exact pin at desk commit. A later desk repair, reaper timestamp or reconstructed duration cannot supply a missing boundary. Keep a missing boundary unknown.

`edges` is a tuple of records with `phase, registration, session, plan, pin, boot, source, monotonic_ns, monotonic_raw_ns`. Require exactly one `start` followed by one `end`, matching the day's registration, session, plan and respective prior and terminal pins. Both canonical lowercase boot UUIDs must equal the independently authenticated day `boot`. Boots may differ across sessions. The source tuple must equal `("CLOCK_UPTIME_RAW", "CLOCK_MONOTONIC_RAW")` on Darwin. Use consecutive integer nanosecond reads in that order, with no intervening I/O. Both series must be nonnegative and strictly advance. Return the exact pairs `((start_mono_ns, start_raw_ns), (end_mono_ns, end_raw_ns))`. Missing or repeated boundaries, unproved terminal closure, boot changes, identity or source disagreement, invalid readings, and reversed or repeated readings yield `clocks=None`, independently of d01. Missing boot or scalar evidence is `None`. Do not replace a missing clock with the other.

Darwin's `clock_gettime(3)` describes `CLOCK_UPTIME_RAW` as awake time equivalent to converted Mach absolute time. `CLOCK_MONOTONIC_RAW` includes sleep and avoids frequency corrections. Darwin `CLOCK_MONOTONIC` also advances during sleep. Do not substitute it, an approximate clock, a wall clock, or a same-named clock from another platform. Compare only the two elapsed intervals in the reducer. Their difference can reflect sleep or staggered reads and scheduling delay. It does not establish cause, validate wall time or replace the registered drift and boot checks. Preserve either sign and every nanosecond. Qualify the exact Darwin APIs and pinned runtime before relying on this interpretation.

The current [driver](../../scripts/run_night.py#L1053) starts the child before filling `chain.started`. Its [exit marker](../../scripts/run_night.py#L481) also lacks the pair. Neither existing marker certifies this contract. A separately reviewed boundary writer, authenticated importer and frozen zone rules remain necessary. No historical backfill.

## Representation limits and ambiguous evidence

A malformed outer container, including a non-tuple pin, source or artifact
list, refuses the projection. A tuple with unusable witness data leaves
only its corresponding fact unknown. A missed entry after an open session
has two unknown facts. No further real session can link through that open
session. Check all receipt digests across the complete supplied prefix.
A repeated opening or terminal refuses. A d01 pin whose digest also occurs
on a receipt boundary or another d01 supplies no date to any claimant.
A d01 pin must be an exact pair. Reject other shapes. Either element
that is a well-formed digest claims it, even in a damaged or swapped
pair. The original order is mandatory for a usable date.
Recompute the full prefix, preserve earlier decisions and hold any conflict.
Attach all three timing fields by index in one pass. The verifier must
independently recompute and compare the whole ordered projection before
committing it. Across sessions on the same boot, require both start clocks
to be strictly later than the preceding end pair. Compare every pair
of known intervals in roster order, even across a missed day or a
different boot. On either equality or reversal, both sessions have
unknown clocks. Keep all known inputs until every conflict is marked.
Do not alter the independently projected dates. The importer must
separately examine a boot ID that reappears after a change, preserve
the raw timestamps and every adverse fact and hold unresolved cases.
The writer must prove
that its first clock tracks awake time and its second tracks continuous
time on the pinned runtime. Qualify with a deliberate sleep that changes
their difference by more than 100,000,000 ns before relying on this gate.

Use nonnegative JSON decimal tokens of at most 64 characters with no
leading sign. Signed exponents are allowed. Compare exact decimal values
and floor to a UTC second in 0 through 253402300799 inclusive. Apply the
existing event tolerance separately to the writer's float representation,
including signed zero as zero. The two elapsed clocks use unsigned 64-bit
nanoseconds. These are representation bounds. No timing tolerance changes.
Unexpected projection failure yields the same opaque input error.
