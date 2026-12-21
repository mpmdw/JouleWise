# T17 S0 local session, contract v1

**PROVISIONAL.** Tier 2 in physical_followups. The first twelve uncounted
engineering requests only. Item 815 keeps this path closed. This is an
import-only controller for a separately reviewed installation. It supplies
no installation, CLI, authority, job, host commands or new journal format.
Keep the [original gate](physical-followups-25G429.md), the reviewed
[service interlock](physical-followups-t17-journal.md) and
[admission v3](physical-followups-t17-intake.md).

## One entry for the original owner

`scripts.t17_session.run_once(release, install)` accepts the authenticated
original grant and one trusted, preinstalled local interface. Never accept a
reservation, replayed file, command, replacement preflight digest, path,
success switch or closer capability. Return only `HOLD` or `ATTEMPTED`
without logging private errors, including on cancellation. The latter means
the one send boundary was crossed, even if its reply was lost. Neither
status proves handoff, successful execution, ownership transfer or safe
release. Neither status permits a retry. The independent lead preserves
attempts and failures even before the first spend.

1. Run the real `reserve_once` exactly once. Bind inert local methods.
   No installation lookup or reader construction before the durable
   admission spend. Construct [Control](physical-followups-t17-control.md)
   inside the approved reader, use it for the single discovery and discard
   it. Inside that reader first bind the five control methods, local
   observation and seal by the same inert lookup as admission v3. Reject
   properties without running their getters. Delegate the local observation
   and raw seal once. Preserve the exact
   approved state and pointer bytes, enrolled prefix and original sealed
   envelope supplied during this invocation. No further remote access.
   On any admission uncertainty stop. Never reopen a journal for setup if
   reservation did not return its authenticated handle, even if both copies
   were completely published.
2. With that same handle take a fresh exclusive transaction at reserve on
   the approved custody. Bind the original owner, uid, release, provision,
   exact held record and original admission as at dispatch. Require full
   [retained replay](physical-followups-t17-retention.md) before setup.
   Gate every installation lookup and call on both sides. Require separate
   local `owner_copy(held)` and `verifier_copy(held)` readbacks, in that
   order. Each must be a plain retained record, byte-for-byte identical to
   the in-call originals and replayed against the locked enrollment. Reject
   shared mutable containers even under different top-level dictionaries.
   Snapshot each before the next lookup. A changed record or uncertain
   journal blocks the next effect. Keep the original bytes for dispatch.
3. Under this lock call `setup(held)` once only after both verifications.
   This synchronous installation method owns current identity and veto
   checks before any effect, all approved storage, power, timing and quiet
   steps, and independent sealing through the final CPU census. Require
   the actual nonempty immutable preflight bytes. Compute their digest
   locally. Recheck custody and authority through transaction exit. On
   failure leave the prefix intact and all recovery duties outstanding.
4. Give the very same reservation, computed digest, installation roles and
   admission originals to [dispatch_once](physical-followups-t17-dispatch.md).
   Require its fresh lock and complete evaluation, confirmation and single
   send. Keep a local record of the actual send call even across interrupted
   dispatch return. Resolve and bind each original callable under its
   dispatch gate before evaluation. A missing send must fail before the
   evaluate spend. Never duplicate a spend or infer a send from intent. The owner
   must exit promptly. No polling, further effects, outcomes, terminal reads,
   automatic recovery or service release on this path.

## Trust boundary and acceptance

The installation independently proves the two physical stores, readback
provenance, distinct custody and failure history. The verifier readback is
only a local observation of already retained bytes. No verifier callback,
opening, live contact with another machine or access to the verifier's
authority belongs in the owner. Separate objects cannot establish physical
independence. The host must rule out reentry, preserve every cancellation,
retain current eligibility continuously and enforce control of all routes
through [independent close](physical-followups-t17-close.md). The original
exit witness, installer review and separate release remain mandatory.

Use `test_t17_session.py` for a positive full journal replay, cancellation
and one-shot failures on either side of publication, retention, setup,
intent and send. All capabilities, identities, clocks, storage observations
and exit facts in these tests are synthetic. Only the journal and reducers
are exercised. A clean fixture does not qualify any host or lift the hold.
