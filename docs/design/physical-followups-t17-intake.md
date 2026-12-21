# T17 S0 local admission and preflight · contract v3

Tier 2, physical_followups. **PROVISIONAL.** Item 815 continues the hold in 814.
Preserve items 810 and 813, the immutable packet and all existing gates.
Only T17-S0-a1, L001–L012 uncounted, Mac15,9 26.7.4 build 25G429, Part 1
25G83. Queue expiry is December 24, 2026 at 11 am Pacific. This proposal
grants no release, installation, enrollment, reservation, setup, launch,
retry, counted work, energy access or activation.

## Revision 3 acceptance conditions

Review of v2 found that replacing a nested list with an equal copy could
leave a checked timestamp free to change, and that looking up a reader
could call its own code before admission. This revision preserves the v2
wire format and journal stages. The in-memory examples in
[`test_t17_intake_replay`](../../tests/contracts/physical_followups/test_t17_intake_replay.py)
use only the public intake calls and a simulated journal.

* Resolve all four readers once before opening custody. Inspect plain class
  namespaces throughout the inheritance chain and plain instance keys
  before lookups. Refuse non-string or string-subclass keys and custom
  metaclasses, including on the type of a reader attribute, without
  invoking their hooks. A property or other data descriptor still takes
  precedence over an instance value and must refuse. Preserve ordinary
  inherited methods, plain functions and bound methods, the supported
  built-ins, and exact static and class methods. No new callable forms.
  Invalid readers must never enter the lock. A valid set of readers that
  encounters a busy lock makes no call or spend. After admission the
  resolved callbacks are trusted synchronous dependencies. These checks
  cover the specified data and call sequence only.
* Retain each checked container and its original parent binding. Use
  checker-owned values for ordering, grant replay, the canonical envelope
  and the returned admission. At callback boundaries, before and after
  publication and after transaction exit, refuse value or type drift and
  replacement of nested containers, even with equal copies. This includes
  enrollment, approval, start, remote completion and every nested local
  observation. Stop before the next callback. After a spend, withhold the
  return and retain the exact journal for independent recovery. Never
  infer that a refused return undid a spend. Changes made and restored
  wholly inside one trusted callback are outside the observation boundary.
* Use the common release and reservation binding checks in replay. The
  provision and reservation digests must each identify their own record.
  Reject placeholders and reuse of a known digest for another role,
  including the control row, state, pointer, sampler, opening, protocol,
  reviews, local sources, admission and release. Repeating a value in the
  caller's scope cannot establish independence. The real journal, original
  evidence and exit proofs still require independent verification.

## One installed attempt

Only a separately reviewed installation may call the import-only
`scripts.t17_intake.reserve_once(release, source)`. Record the attempt
independently before entry, including busy or refused entry. Nothing here
permits retry. Use the [v2 journal](physical-followups-t17-journal.md)
for every local spend. It supersedes all v1 sidecars and transition APIs.

1. Before any custody open, compare the approved canonical custody path
   with the independently installed fixed production path. Only the latter
   can ever reach an opener. Before spending or calling out, require an
   exact `t17_release.Release`, plain fields, nonzero current main distinct
   from the controller, exact canonical private document and digest,
   opening commitment, positive UID, release scope, boot, reserved end
   and all static [grant](physical-followups-t17-local-owner.md) checks.
   Preserve the [handoff](physical-followups-t17-handoff.md) timing bounds,
   including the full setup budget, both planner bands, 180 seconds of
   coverage beyond last arm and the restoration horizon. Accept only
   nonzero hyphenated boot UUIDs in all-lower or all-upper spelling.
   Preserve the approved spelling. No time, identity or policy changes.
2. Use one `q.open_tx(PRODUCTION_CUSTODY, expected_release=release.digest,
   expected_commitment=doc["opening_sha256"], expected_uid=doc["uid"])`
   with the actual current PID and effective UID. Start only at provision.
   Save the original enrollment shown below using the SHA-256 of the
   single inspected provision line including LF. Spend `admit` for that PID
   before any source. Never create, migrate or tolerate a legacy marker.
3. Keep the same transaction and lock continuously. Pass its gate to the
   shared checker. Require the admit stage and owner and call each source
   separately through `tx.call` in the order below. Register mutable inputs
   and results with `tx.snapshot` before any next call or spend. Include
   enrollment, approved authority and start, references including the
   nested completion pair, and local evidence.
   Recompare the installed Release fields to their original typed values
   across callbacks and through publication, even though Release is frozen.
   A changed object, custody, proof, PID or effective UID ends the sequence
   before any next callback. Never re-read to repair an observation.
4. Spend `reserve` with the same PID and exact checked Admission in that
   transaction. Require the journal's post-publication verification and
   a final check of retained inputs. Return its actual Reservation only
   after a successful context exit. No second lock, direct append, helper
   that nests a lock, or reservation from an earlier admission.

A static or busy refusal writes no journal stage and reaches no source.
Return None silently on ordinary failures, including SystemExit. Revoke
on every interruption. Other cancellation propagates after revocation.
Any refusal, interruption or lost reply leaves the external attempt spent.
Preserve all evidence. A missing return cannot distinguish a partial
append from a complete reservation. Only a fresh locked inspection may
classify it. A spent admission at rest can never reserve. Any outstanding
reservation retains exclusion and goes to independent recovery on failure.
Only a successful return followed by reinspection and continuing explicit
eligibility could precede setup.

## Synchronous checker

Keep `admit(release, source, enrollment) -> quiet_interlock.Admission | None`
for pure checks. It has no direct I/O and cannot reserve. Both paths use
one checker with the same validation, ordering and by-value comparisons.
Honor exact built-in types recursively, including plain string keys,
integer and boolean distinctions, bytes and list versus tuple. Reject
unknown or surplus fields, numeric aliases, unsupported values, mutation,
timeouts and ambiguous results. The fixture in `test_t17_intake.Sources`
defines the exact closed projections. Each reader completes synchronously
and leaves no work outstanding.

1. `source.approved()` returns the existing six-tuple of independently
   authenticated approval, exact RUN_STATE bytes, CURRENT bytes, private
   document bytes, start pair and retained original provision digest.
   Verify `grant.verify(a, state, current, document, begin[0] // NS)`
   against the complete installed Release. Compare enrollment exactly to
   `{custody, release_sha256, opening_sha256, prefix_sha256}` from the
   approved document, verified release and independent original prefix.
   Require a positive signed-64-bit wall and monotonic start pair in ns.
   Require strictly positive remaining reader time before discovery,
   `begin[0] + setup_s * NS < allowed_t0[1] * NS`.
2. `source.remote()` returns exactly `{rc, out, err, completed}` for the
   one final authenticated pre-isolation discovery. Require integer rc 0,
   empty stderr bytes and stdout bytes equal to approved main, tab,
   refs/heads/main and LF. Require one positive row, no warning or STOP,
   full visibility of ops/stop*, and the approved origin. No further
   network contact. Require the trusted control reader's final
   `_edge(before)` observation after discovery and readback as `completed`,
   a plain list of two positive signed-64-bit integer ns values on the
   same boot. Never infer it from the raw transport, begin, local pair,
   or an absent field. Require `begin <= completed` on **each** clock.
   Before local, replay the full grant at the completion wall second
   and its latest projected second as defined below. Reserve the full
   setup budget at that latest instant. Keep the reader's stricter
   discovery deadline. Snapshot the whole response including the pair,
   rechecking it across local, seal and reservation publication.
3. `source.local()` supplies actual local state. Compare enrollment again,
   controller, all sixteen review bindings, boot and UID. Require empty
   vetoes and failures. The control UUID must be nonzero, canonical lower
   case and distinct from the boot as a UUID. Require the current owner
   PID, positive birth no later than begin, and positive console session.
   Run [census](physical-followups-t17-census.md) clean at admission.
   Match chain head, attempt, lower-case boot, UID, session, release and
   null reservation. Require `completed <= local.at` on **each** clock.
   Require `completed[1] <= bounds_ns[0] < bounds_ns[1] <= local.at[1]`.
   The entire authorized census bracket must follow discovery even if
   the acquired span starts later. Require acquisition within that bracket
   and independent freshness. The seven installation, clock, host,
   operator, stops, census and exclusion digests identify role-specific authenticated records.
   Require distinct nonzero lowercase SHA-256 values. Reject uniform hex,
   SHA-256 of empty bytes or 32 zero bytes, or reuse of release, state,
   pointer, original provision, opening, reviewed, sampler or protocol
   digests. One authenticated acquisition may support several role records.
   Digest separation proves neither authenticity nor independence.

   Both final clock deltas must be strictly positive. For each of
   `completed` and `local.at`, take deltas from the original begin pair
   with exact integer ns. Let
   `latest = begin[0] + max(delta_wall, delta_monotonic)`. Require
   `latest + setup_s * NS <= allowed_t0[1] * NS` and a positive representable
   monotonic projection of the immutable end. Before sealing repeat the
   **full** grant verification on the original inputs at the final wall
   second and at `latest // NS`. Equal seconds may share a check. Require
   the same exact Release at every instant. Never substitute static grant
   validation for replay of typed state and CURRENT.
4. `source.seal(raw)` privately and exclusively appends and durably reads
   back the exact canonical UTF-8 envelope in `Sources.envelope` with no LF.
   Use schema `joulewise.t17.s0.a1.admission.v2` with exactly
   `schema, authority, begin, remote_sha256, completed, local`. The remote
   hash still covers the exact positive row. Seal the exact completion
   pair at top level. No v1 envelope or inferred completion is accepted.
   Require byte-for-byte readback. Refuse a delayed or uncertain seal.
   Return a checked Admission with original boot spelling, SHA-256 of raw, observed final wall and
   monotonic pair and exact authorized end. No opening is read or returned.

## Independent replay and deployment

[Retain the original inputs](physical-followups-t17-retention.md) in
independent custody before any setup effect. Replay them against the actual
journal at dispatch, recovery and resolution.

`matches(release, held, raw, scope, *, enrollment=None, state=None, current=None)`
is pure and returns a strict bool. Missing inputs, including a four-argument
call, return False. The installation supplies the independently retained
original provision projection and exact authenticated historical state and
pointer bytes. Compare them to the current fully inspected journal, release
and original approval outside this helper. Never derive an expected prefix
or opening commitment from the envelope being checked. Require the original
reservation from that journal. A standalone Reservation cannot prove the
history of its prefix.

Recheck `t17_owner.admission`, the exact sealed bytes and evidence digest,
canonical v2 envelope, approval and remote row digest, exact completion
pair and ordering, grant replay at begin and the observed and projected
seconds at both later edges, local checks, final pair and original actor.
Match the entire dispatch scope in `dispatch_scope`, including session, owner birth, control UUID
and all release, reservation and admission bindings. Never contact a source
or repeat a seal. Historical consistency proves no present authority.

The installation authenticates issuer, exact current origin and history,
reviewed controller and deployment, actual loaded closure, prior items,
stop card, pending transitions, notice, consent, ownership and original
enrollment. It verifies identity and birth, current boot and build,
complete source bytes, independent census policy, application inventory,
no outstanding debt, cancellation, clock continuity, sleep and steps,
reviewed elapsed, skew and freshness limits through seal and publication,
and stable private custody with bounded sync and readback. Preserve the
control reader's own absolute discovery deadline and cancellation checks.
No universal census lifetime or new numeric skew allowance is inferred.
Keep the local veto path current through dispatch. Hold if this would
require further network contact. Require verified transport teardown,
clock and CPU qualification, all existing [dispatch](physical-followups-t17-dispatch.md)
and [close](physical-followups-t17-close.md) checks and safe recovery.
No fixture or passing helper supplies any of these live assurances.
