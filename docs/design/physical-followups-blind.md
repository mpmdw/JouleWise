# Blind decisions for a proposed 25G429 calibration

This Tier 2 v2 proposal specifies a pure function in the physical_followups
cluster. [The closed decision](physical-followups-25G429.md) and
[the custody refusal](physical-followups-calibration-custody.md) stand.
No registration, capture, replay permission, value access, deployment,
acceptance or release is granted here.

Reserve exactly three ordered Pacific dates with one session of twelve
assignments on each. Preserve all 36 positions, including failures. At least
19 usable members and 24 supporting recordings are necessary. Never close
early, replace a session, slip to a later date, retry, top up or compress
the plan. Even a refusal that spends no capture earns no automatic retry.

## Boundary

Use an import-only deterministic function
`joulewise.followup_blind.reduce_blind(seal, windows, *, pacific)`. No host or file
interface, measurement, writer, time read, raw decoder, replay, issuer,
logging or input mutation. Use the registration's pinned Pacific zone rules
(the caller verifies the zone database independently). Return only the
private labels and counts below. Recompute the complete prefix on each call.

Both this reducer and [timing](physical-followups-timing.md) require
the same preloaded exact ZoneInfo object keyed America/Los_Angeles.
An alias, subclass, keyless object or missing zone cannot validate a seal.
The importer authenticates the registered IANA release and zone file
digest before construction from the file bytes. It binds all three
scheduled instants to those rules. A key is just a label. Neither module
constructs a zone, including at import.

Before using this function the caller authenticates the seal, planned
slots and complete physical receipt prefix. Verify the fresh line, the
common 402-receipt prefix and [all five unchanged histories](physical-followups-lineage.md)
by verified reference, with no intervening writer, foreign observations
or unresolved membership. Verify every attempt, original primary, identity,
T1, code, launch, JW-EXT connected and unmounted under the approved policy,
clock and recovery evidence. A digest alone establishes none of these.
Reconcile unused slots and every reservation and terminal pin. Bind the
next day's release to the exact previous committed clean decision and
terminal pin. A pause needs a prospective written review while blind.
No automatic resumption. A prior void is irreversible.

The caller must supply a separate blind projection, including on invalid
rows. No importer is introduced here. Verify identity, phase, attempt,
timestamp order, age and battery independently. Use
[authenticate_harvest](../../joulewise/followup_calibration.py) at the
specific terminal prefix. Missing proof never passes. Protect the
projection before decoding any outcome. Never pass B, a screen bit, pulse
values, measurements of energy, residuals, raw evidence, free-form reasons,
paths, derived judgments or caller counts. No filtering based on values.
Bind the source and retention decisions before opening any value.

Preserve the existing immediate writer, custody, safety and time stops.
Evaluate the additional blind checks at the first daily close, before a
subsequent launch. Never inspect a live capture to do that. An ordinary
invalid capture can be followed by other assigned slots in that session.
Preserve all of them even if the blind review later voids the campaign.

## Exact projected inputs

Use closed records, exact built-in dictionaries with exact string keys,
tuples, integers, strings, booleans and explicit None where specified.
No defaults, coercion, subclasses or bool as int. IDs have 1–256 characters and cannot be all whitespace.
Use unsigned 64-bit integers throughout, with any stricter field rules
below. Limit a recording to 65,536 elapsed intervals and a replay to
64 fit flags. These are representation guards. An overflow holds the
entire input and preserves the full inventory. Never truncate a series,
drop a member, or infer a scientific failure from this refusal.
Before use the registration owner must check that the fixed writer and
importer fit these bounds, including failure paths.
Digests are lowercase hex SHA-256 strings. A pin is a pair of positive
sequence and digest. Never sort the input. Reject malformed types, shapes,
unsealed identities, duplicate content, bad links, extra assignments and
impossible order with only `ValueError("blind_input")` and no cause,
context or input text, even inside another exception handler.
The innermost traceback frame must be the public entry point. The importer
records only the code and never logs locals or traceback objects. A protocol violation in authentic history instead
gives `STOP-EVIDENCE` and preserves the inventory. Unknown evidence never
passes. See the precedence rule below.

* The seal has `registration, build, zone, base, roster`. Require a
  registration digest, build `25G429`, zone `America/Los_Angeles` and base
  pin at 402. Each of the three roster records has
  `session, date, scheduled, attempts`. Require unique sessions, canonical
  YYYY-MM-DD dates strictly increasing, and twelve globally unique attempts
  per session in d01 through d12 order. Validate the entire seal before W1.
* Windows are a tuple of zero through three records in assigned order. Each
  has `registration, session, prior, opening, terminal, state, abort_reason,
  claimed, scheduled, actual, battery, clocks, rows`. Match the seal,
  including the scheduled instant. Prior equals the preceding terminal pin
  or base. Never reuse a terminal digest, including the base's.
* Count [intent and target receipts](../contracts/calibration_ledger_append.md).
  Opening is a sequence at prior plus two. Every claim adds two and every
  finalization adds two more. A clean full window adds 50 receipts. For
  `finalized`, require twelve finalizations. Normally the last final is the terminal pin.
  For `aborted`, require a nonempty abort_reason and the abort pin two
  after the last operation. For `open`, terminal is None. Non-aborted
  windows have abort_reason None. A dangling claim adds two and identifies
  the first pending slot by name in claimed. Otherwise claimed is None.
  A receipt before its minimum position is impossible and refuses. Any
  positive surplus adds STOP-EVIDENCE and preserves all positions, counts
  and independent stops. This includes an odd surplus from one abandon-tail
  control and a terminal pin after the final receipt. Link the next day's
  prior to that actual terminal pin. Never infer permission from a repair. A foreign abort, open session, missing d01,
  zero finals or dangling claim pauses. Keep any attempted but unfinished
  position pending. The only clean early end is an authenticated
  `aborted` with `window_exhausted`, one to eleven contiguous finals,
  no dangling claim and an explicit unused suffix. Open suffixes stay
  pending. An abort with a claim leaves that slot pending and the remaining
  unattempted suffix unused. An open session has no terminal pin. A
  successor cannot link and refuses, subject to the void rule below.
  A successor linked to a closed stopped session adds STOP-EVIDENCE.
  No subsequent window can cure a pause or void.
  The clean early end rule also applies to date three. It still requires
  all floors, a captured d01 and all other checks. Authenticate the
  pinned chain's own exhaustion against the sealed start and end. An
  operator or recovery abort cannot substitute for it. Start at the
  registered instant, with no discretionary delay, and report all 36
  assignments including the entire unused suffix. No top-ups.
* Scheduled is the earliest allowed d01 instant fixed in the seal. Actual
  is d01 sampling start, including on an invalid recording, or None. Use
  canonical offset-bearing local ISO timestamps with seconds. Validate
  time and offset by UTC round-trip to Pacific, accepting either real fall
  fold. Reject imaginary or ambiguous offset-free input. The planned
  date must match. Refuse an off-date start before capture. A recorded
  off-date, missing or early actual start pauses. Compare instants in UTC.
  Later midnight crossings do not add a date. The producer must check
  `capture_wall_time_s` against authenticated evidence and events and
  floor exact epoch seconds before civil-time conversion.
* Clocks are start and end pairs of nonnegative integers
  `(awake_ns, continuous_ns)` from one authenticated boot, both strictly
  advancing, or None. Verify the actual clock definitions independently.
  Battery is `pass`, `battery_float_confounded`,
  `battery_float_evidence_missing` or None. Missing clock or verdict pauses.
* Rows are a tuple of twelve records in order with `slot, attempt,
  disposition` matching the roster. Only `unused` and `pending` suffix
  records stop there. Final rows add `sequence, content, recording,
  elapsed_ns, anchor, capture, replay`. Require a positive finalization
  sequence and a distinct content digest for every final. Preserve
  `valid`, `ordinary-invalid`, `systematic-invalid` and `abandoned`.
  The last two pause, even though the expected writer only emits the first
  two. Unsupported or missing primary identity blocks the projection.
* Recording is True if the receipt binds a sampler digest, even if
  unreadable. False requires verified absence and all four measurement
  fields None. It earns neither support nor usable credit. A valid row
  without a sampler pauses. Unknown recording is None and pauses.
  Elapsed_ns is the original tuple of positive native integer intervals or
  None. Project exactly [the cadence source](../../scripts/calibration_cadence_report.py#L26)
  before conversion to milliseconds. Every nonblank NUL-separated part
  must parse. A malformed or truncated record makes the entire series
  unavailable. No salvage of a readable subset.
* Anchor is a tuple `(method, status, resolved, reason, detail)`. Resolved
  requires `(powermetrics_native_second_rate_aware_set_membership_v1, bounded,
  True, None, None)` with the v3 checks intact. Unresolved uses the same
  method, `unknown, False, clock_anchor_unresolved` and the original detail.
  Preserve contradictory facts. A missing anchor is None.
* Capture is `no_projection` only on authenticated, complete evidence that
  proves no trigger was serialized. This proves no successful fit or count.
  Otherwise project a pair of original trigger and nonnegative cell count.
  Replay is the independent detector result with `trigger, cells, failed,
  all_detected, fits` containing the trigger or None, nonnegative count,
  two booleans and a tuple of individual detection booleans. The only
  search triggers are `wall_deadline` and `evaluated_cell_budget`.
  On an unresolved anchor use `(invalid_anchor_bypass, 0)` at capture and
  `clock_anchor_unresolved` at replay. Missing capture or replay is None.
  Never substitute the other search. Replay once at most.

## Daily decision

Collect all applicable stops, including on invalid rows and adverse days.
A proved void dominates any pause. Keep testing for independent stops
when recording status is unknown. In particular, preserve a provable
cadence or clock failure, give no credit and mark that slot unresolved.
A ledger-valid attempt without consistent converged replay adds STOP-EVIDENCE.

### Preserving an independently proved void

When normal validation fails, refuse unless the following bounded scan
proves a void. Verify the zone and entire seal first. Require an exact
windows tuple of 1–16 entries for the scan. Refuse a larger or differently
typed outer container without scanning. Visit every eligible element.
Oversize or malformed neighbors cannot erase a witness.

1. Take only plain window dictionaries with at most 64 keys, a matching
   registration and a sealed session, and an exact tuple of at most 64
   rows. Keep the roster date index for each such window. For each row
   require a plain dictionary with at most 64 keys and the exact slot,
   sealed attempt and lowercase content digest. Ignore a witness when
   recording is explicitly False. Extract bindings by iterating items
   and retaining only exact string keys. Never hash, compare, convert or
   inspect a foreign key or read its value. Record foreign keys separately
   as a blinding incident at the importer.
2. A capture witness is an exact pair of a search trigger and a count.
   The only search triggers are wall_deadline and evaluated_cell_budget.
   A replay witness is an exact dictionary with only a subset of the five
   registered string keys, including trigger and cells. Its trigger may
   also be None. Both counts are exact unsigned 64-bit integers. Preserve
   these witnesses regardless of missing or damaged sibling fields. A
   foreign replay key disqualifies that replay alone. Do not salvage
   bypass, unknown trigger, list, missing count or bool as count.
3. Collect only the three irreversible stops in rule 1 below. A replay
   wall deadline alone is insufficient. If any void is proved, add
   STOP-EVIDENCE, return VOID, set all four counts to None and preserve
   exactly 36 labels. Starting at date one mark unresolved through both
   the number of windows supplied (capped at three) and the latest
   eligible roster date, including dates without a witness row. Mark
   only later dates pending. Do not replace committed inventory.
4. The importer independently records void evidence even beyond scan
   limits. Confirm attempt and content against it. Disagreement holds
   for a written blind ruling. No automatic resumption follows either
   a refusal or a void.

### Stops and floors

1. Either search with `evaluated_cell_budget` gives `STOP-R9-CELL`.
   A count above 855,000 on either gives `STOP-R9-RATIO`, even on a partial
   search whose count already proves a breach. Equality at half of
   1,710,000 passes. In either phase a cell trigger requires exactly
   1,710,000, a wall deadline requires fewer, and any larger count is
   inconsistent. A search may finish at the limit without another cell.
   On replay the cell trigger must have failed=False and a wall deadline
   must have failed=True. Contradictory trigger evidence or disagreement
   about an anchor bypass adds STOP-EVIDENCE even on invalid rows.
   Keep all independently established stops. The original 120 s wall timeout gives `STOP-WALL-CAPTURE`.
   **All three void the campaign.** Only affirmative exclusion of an original
   timeout permits a replay timeout to give `STOP-WALL-REPLAY`, a pause.
   A consistent original cell-budget stop excludes an original wall
   trigger just as `no_projection` does. It does not prove an elapsed
   time below 120 seconds. The detector checks cells first.
   No failed evidence counts. Never retry. See [detector](../../joulewise/powermetrics_fiducial.py#L527)
   and [replay](../../scripts/cap_replay_harness.py#L191).
2. A verified battery non-pass gives `STOP-BATTERY-FAIL`, excludes the
   entire day from usable and support counts and preserves raw validity.
   For every recording, validate all records including record zero, then
   take the exact median of `records[1:]`. Require at least two original
   records. An unavailable median gives `STOP-R9-FRAME`. Use exact
   rational arithmetic. For each passing day, the median of recording
   medians, including invalid recordings, above 150 ms gives
   `STOP-CADENCE`. Never compute it on a subset. Two individually proved
   above 150 ms give `STOP-CADENCE-CLUSTER` even if another is missing.
   A candidate outside inclusive 100–150 ms gives `STOP-CANDIDATE-FRAME`.
   Preserve its position.
3. A change in continuous minus awake above 100,000,000 ns in absolute
   magnitude gives `STOP-CLOCK-SLEEP`. Three or more unresolved anchors
   in a day give `STOP-CLOCK-CLUSTER`. Count an exact unresolved method,
   status, flag and reason even when the detail is missing. A missing
   detail still means extreme clock error and unknown support. The six
   cluster-only details are
   `affine_clock_fit_empty`, `rate_aware_native_set_empty`,
   `affine_clock_residual_exceeded`, `admissible_interval_empty`,
   `first_parse_lag_exceeded` and `effective_clock_anchor_bound_exceeded`.
   Every other unresolved detail, unknown code, wrapper refusal, wrong
   method or missing or inconsistent anchor on a recording gives
   `STOP-CLOCK-EXTREME`. See [anchor outcomes](../../joulewise/uncertainty_evidence.py#L960).
4. Count ledger-valid rows separately. Support requires a passing day,
   covered cadence, resolved stored and replayed anchors, trigger-free
   capture and successful replay with 1–855,000 cells, exactly 59 fits,
   every fit detected and the overall flag true. An ordinary-invalid row
   can provide support. An incomplete search never does. A trigger-free
   partial set of fits or zero fits with zero work can be real non-support
   on an invalid row. Positive work with no detected fit on a complete
   trigger-free replay is contradictory. Keep the registered range for
   complete detection. Independently match the full serialized result
   against the detector when importing. Contradictory flags, failed evidence, disagreement
   between stored and replayed anchor status, or a valid member without
   consistent replay evidence pauses. No disagreement earns credit.
   Usable counts supported valid candidates. **No valid-row exclusion**
   is permitted on this build. The [writer](../../scripts/validate_powermetrics_fiducial.py#L2971)
   finalizes *every* unresolved anchor as ordinary-invalid, including affine.
   A valid unresolved row instead signals a contradiction and pauses.
5. Apply floors only while every supplied day so far is a verified
   battery pass. Keep all earlier stops and report cumulative counts
   even after a non-pass. With known counts in passing windows,
   W1 usable below 6 or cumulative W2
   usable below 7 gives `STOP-FUTILITY`. Cumulative W2 support below 12 or
   W3 support below 24 gives `STOP-SUPPORT`. W3 usable below 19 gives
   `STOP-MEMBERS`. W1 and W2 with 6 and 1 usable and 6 support each can
   still meet both floors with 12 more. Even 24 of 24 never closes at W2.

Return a closed dict of `decision, stops, slots, raw_valid, usable, supported,
retained`. Decisions are `VOID`, `PAUSE` or, after zero through three clean
windows, `BEFORE_W1`, `AFTER_W1`, `AFTER_W2`, `BLIND_CLOSE`. Stops are
sorted, distinct strings in a tuple. Every non-void stop pauses.
Slots is a tuple of 36 labels from `pending, unused, ordinary-invalid,
systematic-invalid, abandoned, unresolved, candidate, retained`. A valid
contradictory anchor is unresolved. When recording is unknown, an
explicit series of fewer than two records or a proved out-of-range
median also makes a valid position unresolved. Missing measurements
alone do not prove a cadence fault. Preserve invalid dispositions and
keep all other valid candidates visible.
Use cumulative integer counts. Unknown contribution makes its total None.
Never infer a shortfall from unknowns. Preserve each independently
proved stop. A contradictory trigger, count or flag cannot by itself
establish non-support. A valid row with a recorded capture trigger
is contradictory. A separately established exclusion, including a
battery non-pass, still contributes zero. An invalid disposition can
never contribute a usable valid member. Future positions stay pending.
Retained stays None until blind close, when all candidates are retained.

Commit the blind inventory and decision before any further step. Separate
value-access authority and independent issuance review remain mandatory.
Preserve strict S < C and refusal on any retained B above 0.25 s.
These tests never run here.
