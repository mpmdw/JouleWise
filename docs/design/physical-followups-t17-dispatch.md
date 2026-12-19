# T17 S0 single-use dispatch contract v1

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
  and eligibility at original admission, including the full setup budget.
  Return a fresh decoded document on agreement, otherwise None.
* `bound(release, held, ctx)` also binds the launch context to every approved
  scope, role path, clock, build and identity. Use the reservation wall and
  monotonic pair for the start. Project its immutable end onto both clocks.
  No extension or shortening. Return a literal bool. Never require the
  launch deadline still to be open at recovery.
* `dispatch_once(release, held, preflight_sha256, install)` accepts only the
  one trusted synchronous local adapter and a digest of the independently
  authenticated preflight bytes, already sealed through the quiet census.
  No opening, dynamic plugin, command text, external communication or
  arbitrary path. The adapter has exactly three roles, specified below.

## Transaction

Under the existing nonblocking service mutex, require the unresolved,
enrolled service and original opening commitment, current real owner PID
and effective UID and original reservation. Consume the one evaluation
with `t17-s0-a1.evaluate` before calling the adapter. Existing evidence
files, including partial or linked records, block further evaluation.
In the same owned directory use private 0600 no-follow exclusive records,
full write, file sync including Darwin full sync, directory sync, exact
byte readback and identity validation. Reject root, link, mode, identity
or record changes. Leave every attempted write in place, including on a
refusal, signal, short write, uncertain sync or crash. One reservation
has already consumed the release. No retry on any failure, including a
failure to enter this function. Protect all records separately from
coordinated rollback through independent custody.

1. `install.evaluate(held, preflight_sha256)` verifies sealed preflight
   and its live sources and obtains the exact two plans once. Bind the
   admission and preflight hashes, PID and birth, user, console, control
   UUID, all environment, input, veto and recovery checks, and exact
   approved deployment. Require no failures or vetoes. Require actual
   `t17_storage.prepared`, matching the control UUID, reservation, first
   preflight and final CPU census ticks. Require `t17_launch.prepared`.
   Complete the 600 s OFF wait on both clocks before sample one. Its
   preliminary dispatch clock is the preparation check. Derive the sole
   command internally. Record an exclusive `t17-s0-a1.intent` linking
   evaluation, full typed evidence and exact arguments before the final
   check. Bind signed records by their actual byte digest. The canonical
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
   either planner. No delayed dispatch or untrusted callback.
3. Only `install.send(held, argv, intent_sha256)` may invoke the pinned
   launcher, immediately, once. It enforces the last synchronous veto and
   clock checks, retains exact records and returns promptly to owner exit.
   A return value never proves success. Return ATTEMPTED once that boundary
   is reached, including throwing calls and lost replies. Otherwise return
   HOLD. Both results retain the interlock, exclusion and all recovery
   duties. Never release service, read outcomes, print or propagate private
   errors, dispatch twice, or start any other task.

## Independent replay

`dispatched(release, held, ctx, dispatch, evidence)` returns a literal bool
for the two authenticated original records and exact input projections.
Recompute both records, all reductions, original scope, approval, intent
and dispatch links. Treat the preflight/host evidence as authenticated
only through the separate trusted verifier. Never invoke the installation
during replay. Even a passing result only confirms intent and final gates.
Actual transfer, closure, recovery, reserved end, failure classification
and subsequent structural access each require their separate proofs.
The synthetic fixtures specify exact map shapes. Reject wrong types,
unbound or missing records, surplus fields and unknown status.
