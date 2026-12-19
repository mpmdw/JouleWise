# T17 S0 local admission and preflight · contract v1

Tier 2, physical_followups. PROVISIONAL. Item 813 is closed, item 810 remains in force and the v2 packet grants no permission. No release, reservation, installation, observation, setup, launch, retry, counted work, energy access or activation here. Scope covers T17-S0-a1, L001–L012 uncounted, Mac15,9 26.7.4 build 25G429, Part 1 still 25G83, only. Expiry is December 24, 2026 at 11 am Pacific. A deadline never confers authority.

## Small contract for the uncovered admission check

The import-only checker is `scripts.t17_intake.admit(release, source, enrollment) -> quiet_interlock.Admission | None`. The installation calls it synchronously under the fixed service mutex. Only the [installed path](#locked-path) can create a reservation. Trusted installation fixes custody, controller and one enrolled release before entry. No CLI, plugins, caller-selected roots, direct I/O, output, host effects, nested lock, retry or second authority. Contract tests use only mocks. The exact closed projections are in `test_t17_intake.Sources`. Fail silently on unknowns, surplus fields, bad types including numeric aliases, mutation, timeouts, exceptions including SystemExit or readback errors. Never return an opening. Snapshot inputs by value at each boundary.

1. `source.approved()` supplies independently authenticated authority, exact RUN_STATE, CURRENT and private release bytes plus the current [epoch ns, monotonic ns] start and the independently retained original enrollment prefix digest. Require real typed `t17_release.verify` at the start second and exact equality, including integer reserved end, to the installed Release. Verify externally the issuer and current origin, reviewed code history, prior items and stop card, pending transitions, signed notice and consent, installed identities and permit to enter admission. No public digest manufactures approval.
2. Only then, once, `source.remote()` supplies the final authenticated raw observation of current main and all ops/stop* refs at the approved origin, within the mutex **before isolation**. Require exact integer rc 0, empty byte stderr and stdout equal to the approved main OID followed by tab, refs/heads/main and LF. No second row, warning, stale cache, absent positive control or STOP. A positive main of the wrong revision refuses. The approved reader separately covers the owner veto, notices and competing authority and proves all network activity has ended. No contact after this boundary. A deployment that cannot meet the live-veto obligation without later network traffic holds.
3. `source.local()` supplies independent live observations. Compare installed controller and all sixteen review bindings to the approved bytes. Require matching release, commitment and exact custody from the authenticated **unused** service enrollment. Match its nonzero prefix digest to that independent original. Compare the whole observed enrollment to the independently verified projection from the locked store before accepting the local evidence. Check the approved prefix against that projection before any remote operation. Never infer it from the release, reacquire the mutex, accept matching mirrors alone, or read the secret. Validate independent authenticated source coverage for the seven roles in the fixture, positive current PID and birth, control UUID, console, boot, uid, build, clock continuity, no known debt, empty vetoes and failures. Derive census policy from reviewed profiles and the preserved app inventory. Invoke `t17_census.clean` for admission, bind the exact actor at chain head, release, normalized boot, uid and session, null reservation and both ends of its monotonic bracket within admission. Recheck eligibility at the final pair, including wall ns plus the whole approved setup budget at or before the last T0. Keep separate elapsed time proof. After remote and through dispatch the dedicated local veto/stop path must remain current.
4. `source.seal(raw)` is a private exclusive durable append with exact byte readback. Use the canonical UTF-8 envelope in `Sources.envelope` without LF. Bind source digests to the retained original bytes. The reader verifies physical freshness, evidence custody, fixed internal location, limits, sync, readback and stability, including during sealing. Return the actual boot, SHA-256 of those bytes, final observed pair and exact authorized end in Admission. A delayed or uncertain seal holds. A successful callback grants no action by itself. Require durable return, readback and continuing eligibility before any setup.

This is the minimal join between authenticated sources. The installation owns provenance, real-time checks, complete acquisition, source authentication, local custody and race control. The hash and a synthetic object establish none of them. The outer installation records refused or interrupted admission separately. It never treats this as an arm evaluation. No automatic second attempt. After reservation any uncertain effect retains exclusion and goes to independent recovery.

## Locked path

A separate reviewed installation alone may use `reserve_once(release, source)`.
Use the fixed watchdog production custody root, the existing nonblocking flock
and the same verified store from initial inspection to durable reservation.
No alternate root, path from a command or callback, enrollment, restoration or
setup here. Compare the unused authenticated enrollment, independently fixed
release and exact opening commitment before contacting any source. Derive
the original prefix digest from that store. Require the current uid and PID
to match the verified operator and local actor. Never expose the recovery
opening. Keep the existing interlock's low-level reserve contract for its
other tests. Share the actual transition implementation.

Before observing a source, create, sync and read back an exclusive private
`t17-s0-a1.admit` intent in that same directory. Bind the release, process
and enrollment. A missing reply, exception or refusal spends this admission.
Never replace an existing intent, including a partial one or one indicating
an interrupted callback. Do not reuse leftover evaluation or dispatch records.
Revalidate the intent, complete enrollment and owner before publishing the
reservation. On error return None and preserve all evidence. A valid return
is the actual durable Reservation. Only after this return, revalidation and
continuing explicit eligibility may the trusted installation start setup.
A failure with a reservation retains the service hold until safe resolution.

The independent preflight and dispatch verifier must validate the admission
envelope bytes against the reserved evidence hash and compare the actor PID,
birth, boot, uid, console, control UUID, authority and scope to their original
admission. `matches(release, held, raw, scope)` checks this correspondence
without I/O. It confers no authority. Reverify underlying provenance at each
live boundary and the end of the seal, including time bounds. Any change in
observed inputs during callbacks refuses.

Keep the [process census](physical-followups-t17-census.md),
[dispatch](physical-followups-t17-dispatch.md) and
[close verifier](physical-followups-t17-close.md) as separate obligations.
Do not deploy these functions without live readers, independent verification
of source authenticity and effect authority, clock and CPU qualification,
a complete safe recovery path and all existing gate decisions.
