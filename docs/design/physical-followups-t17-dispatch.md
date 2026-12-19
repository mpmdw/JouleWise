# T17 S0 single-use dispatch contract v2

Tier 2 in physical_followups. This specifies the dispatch part of the
[local owner](physical-followups-t17-local-owner.md) and the matching
[close check](physical-followups-t17-close.md). Freeze with synthetic
tests before implementation. No entry point, activation, host bridge,
enrollment, new measurement permission or authority to interpret results.
One separately reviewed local non-model installation is the trust boundary.
The implementation is an import-only transaction coordinator.

## Inputs

The separate admission path authenticates current authorization under the
service lock before isolation. The operator and independent verifier retain
the genuine `t17_release.Release` and `quiet_interlock.Reservation`. They
verify the installation, fixed custody, boot, identities, press-of-stop
handling, limits, permission to do each effect, operator consent and the
underlying sealed evidence, including session, PID and birth, main revision,
storage control UUID and deployment. A reconstructed object alone provides
no authentication. The independent recovery opening is unavailable to setup.
Keep all raw evidence and approved identifiers private.

* `admission(release, held)` rechecks immutable bytes, types, self-consistency
  and eligibility at original admission, including the full setup budget
  through the last possible T0. Compare boot identity across independently
  validated canonical upper or lower UUID spellings. Preserve each original.
  Return a fresh decoded document on agreement, otherwise None.
* `bound(release, held, ctx)` also binds the launch context to every approved
  scope, role path, clock, build and identity. Use the reservation wall and
  monotonic pair for the start. Project its immutable end onto both clocks.
  No extension or shortening. Return a literal bool. Never require the
  launch deadline still to be open at recovery. The actual T0 may precede
  admission plus the budget. Enforce the actual wait and launch limits
  in the v2 handoff contract, including the 780 s minimum to the last
  sample, and bind the entire allowed interval and grant boot spelling.
* `dispatch_once(release, held, preflight_sha256, install, *, retained=None)`
  requires [retained admission](physical-followups-t17-retention.md), the
  one trusted synchronous local adapter and a digest of the independently
  authenticated preflight bytes, already sealed through the quiet census.
  No opening, dynamic plugin, command text, external communication or
  arbitrary path. The adapter has exactly three roles, specified below.

## Transaction

Replay retained admission before binding the three callable roles or
committing the first spend. Compare the actual evaluation scope to the
replayed admission before dispatch intent. Use one
exclusive [journal transaction](physical-followups-t17-journal.md) opened
with the enrolled release and independent commitment and uid. The
installation checks the production path against its independent origin
before invoking this code. Bind the authentic reservation, original PID,
effective uid, custody and full boot identity. Check the immutable release
and grant projection, including exact field types. Require the reserve
stage and publish evaluate before calling any reader. Pass the exact
approved main, release, admission, reservation, owner and preflight
bindings to the journal. The previous digest commits the whole reserved
prefix. Do not use detached sidecars or the old record format.

Gate each synchronous callback on both sides with tx.call. Keep every
mutable result registered with tx.snapshot before any later callback.
Require distinct digests for the admission envelope, the evaluated host
record and the later confirmation record. They attest to different stages.
The installation authenticates each source and its freshness. Refuse
an all-zero 64-digit placeholder in either projection, including nested
census evidence, before any send and on replay, as at close.
Recheck all earlier signed inputs including the typed release and
reservation at each edge. The actor and every live gate must still hold.
Leave any partial spend intact, including on refusal, interruption,
uncertain sync or crash. No retry even on failure before a spend.
External custody independently preserves every attempt and failure.
Never let operational evidence or a private traceback escape.

1. `install.evaluate(held, preflight_sha256)` verifies sealed preflight
   and its live sources and obtains the exact two plans once. Bind the
   admission and preflight hashes, PID and birth, user, console, control
   UUID, all environment, input, veto and recovery checks, and exact
   approved deployment. Require no failures or vetoes. Require actual
   `t17_storage.prepared`, matching the control UUID, reservation, first
   preflight and final CPU census ticks. Require `t17_launch.prepared`.
   Complete the 600 s OFF wait on both clocks before sample one. Its
   preliminary dispatch clock is the preparation check. Derive the sole
   command internally. In the same transaction spend dispatch, binding
   the complete evaluate line digest, typed evidence and argv digest
   before the final check. Preserve original storage and scope boot
   spellings after comparing their UUIDs with the launch identity.
   The census projection uses only the canonical lower-case boot. Bind signed records by their actual byte digest. The canonical
   projection domain-separates bytes, lists and mappings. No raw command,
   output or secrets in these two records.
2. `install.confirm(held, intent_sha256)` synchronously revalidates the
   current actor, host, boot, all inputs, clocks, custody, local stops,
   vetoes and recovery status after intent. Require a new complete
   `t17_census.clean` dispatch comparison within the final interval.
   Match actor chain, process birth, UID, session and reservation. Check
   launch eligibility again at the final observed dispatch stamp. Recheck
   the service store, identity, both immutable records and the original
   preflight evidence. Require the same exact command, without rerunning
   either planner. The intent digest for both calls is the digest of the
   exact dispatch line including LF. Enforce all deadlines again and
   reserve the whole 180 s on both clocks. No delayed dispatch or
   untrusted callback.
3. Only `install.send(held, argv, intent_sha256)` may invoke the pinned
   launcher, immediately, once. It enforces the last synchronous veto and
   clock checks, retains exact records and returns promptly to owner exit.
   A return value never proves success. Return ATTEMPTED once that boundary
   is reached, including cancellation, exceptions, lost replies and
   post-send revocation. Mark entry inside the gated call immediately
   before crossing into the single bound send. No post-send spend.
   Contain BaseException without propagating private text. Otherwise return
   HOLD. Both results retain the interlock, exclusion and all recovery
   duties. Never release service, read outcomes, print or propagate private
   errors, dispatch twice, or start any other task.

## Independent replay

`dispatched(release, held, ctx, dispatch, evidence, *, state)` returns a literal bool
for the two authenticated original records and exact input projections.
Require the freshly inspected JournalState at dispatch or recover, the
matching release, commitment, reservation and ordered stage set. Rebind
the complete prior prefix and line digests to the exact payloads. Require
the evidence fields evaluation and intent to contain the actual evaluate
and dispatch journal lines in bytes, with their links and final LF.
A matching reservation digest alone cannot reconstruct either line.
Recompute both records, all reductions, original scope, approval, intent
and dispatch links. Treat the preflight/host evidence as authenticated
only through the separate trusted verifier. Never invoke the installation
during replay. Even a passing result only confirms intent and final gates.
Actual transfer, closure, recovery, reserved end, failure classification
and subsequent structural access each require their separate proofs.
The synthetic fixtures specify exact map shapes. Reject wrong types,
unbound or missing records, surplus fields and unknown status.
