# T17 S0 interlock journal, contract v2

**PROVISIONAL.** Proposed addition to the interlock contract after #1066 v3
at `966b2dd2e`. The journal replaces the three-stage format, unbound write APIs and v1 spend
sidecars. Keep v3 service behavior except for the explicit new state table.
Item 814 remains a closed hold. This contract grants no enrollment, launch,
measurement, release, retry, energy access or installation.

## Authority and transitions

One enrollment represents one independently authorized grant. The journal proves
the sequence of durable local intents and the consistency of their links.
The trusted installation verifies authentic authority, evidence, owner
identity and birth, deployment, clock and boot continuity, consent, live
vetoes and safe effects. Only that installation can invoke these import-only
writers. It pins the exact production custody root independently of caller,
document, cwd and HOME. Compare it to the approved path before any opener
or callback. Keep the independent external attempt record and failure
history. A missing record, lock refusal or lost reply grants no retry.

| Last fully published kind | Next spend on a *new* lock | Next spend *only on the transaction that wrote this kind* | Fresh service |
|---|---|---|---|
| provision | admit | none | permitted |
| admit | none | reserve | permitted |
| reserve | evaluate by owner, or recover by independent verifier | none | Occupied |
| evaluate | recover | dispatch | Occupied |
| dispatch | recover | none | Occupied |
| recover | resolve by independent authority | none | Occupied |
| resolve | none | none | permitted |

The first line must be provision. Replay validates the union of each row's
edges, forbids repeats, and accepts only a prefix of one legal path. Writers
use the indicated column exclusively. The transaction knows which lines it
appended itself. An equal PID, matching bytes or another acquisition of the
same file never carries this capability across a lock boundary.

Hold the original nonblocking exclusive service flock continuously until
context exit. Contention is Occupied, and all other uncertain custody is
Hold. Service in the table requires a **new** positive inspection and still
runs all existing gates. A spent admission at rest can never reserve. No
setup, isolation or arm evaluation may precede successful reservation
return. Admission readers are synchronous and leave
no work behind. No service can enter during the unbroken admit/reserve lock.
Keep `service(root)`, `ServicePermit`, fixed-origin validation, inherited
supervisor flock and all v3 effect checks. A failed permit stays revoked
throughout that activation, including error handling. A writer's same-PID
rule does not apply to the watchdog's inherited service permit.

### Service launch marker at the journal boundary

Item 815 keeps the hold in force. Preserve the service rule on the
transaction path. An earlier supervisor may have left a live child.
Under the permanent mutex, require `magistrate.lock` to be absent before
creating the peer, before each admission or owner dispatch callback,
after it, at each spend boundary and at successful handoff. Refuse
uncertainty and dangling links. Never alter the marker.

A marker before admission means no spend or reader. One arriving during
a reader stops the next call and leaves prior spends intact. Keep process
identity checks inside each write. If a marker first appears between
mirror writes, finish that publication while holding the lock, recheck
before returning, and withhold the result. Never repair a torn pair.
A published reservation without a successful return requires independent
recovery. A recorded owner cannot start evaluation or dispatch while a
marker remains. A later disappearance cannot supply the missing successful
return. The installation must never rebuild launch authority from bytes.
Keep fresh service adoption and separate authorized recovery possible
under their own existing rules. Neither path grants a retry.

## Bytes and checks

Use `joulewise.quiet_owner.t17_s0_a1.v2` for **every** log and proof line.
Use the existing `_line` encoding, sorted compact ASCII JSON with one LF,
exactly `schema,kind,previous,fields`. The previous digest is SHA-256 of
**all** preceding log bytes or of empty bytes for provision. A stage digest
is SHA-256 of that single complete log line including LF. The reservation
digest is SHA-256 of the three complete lines through reserve and remains
unchanged. The admission enrollment prefix digest is SHA-256 of provision
alone. Do not substitute a standalone payload hash for any of these.

Every fields map has exactly the keys below. Validate on spend before any
write, again on every replay, and compare the entire re-encoded line.
Accept only plain types, nonzero lowercase 64-hex content digests,
nonzero lowercase 40-hex main OIDs, positive signed-64-bit clock values
below 2^63, and integer PIDs strictly between 1 and 2^31. Reject bool,
floats and subclasses as integers. Accept nonzero hyphenated boot UUIDs
in all-lower or all-upper form and retain the original spelling.

| Kind | Fields and binding |
|---|---|
| provision | Existing identity `root,device,directory,files,uid` plus `release,opening_sha256`. Require the complete current identity on every inspection. |
| admit | `owner_pid` equals the transaction PID. The previous link binds the entire enrollment. |
| reserve | `owner_pid,admission`. Require the same admit owner and current PID. Admission is the exact five-field map of a checked `Admission`. Require a later immutable end and no overflow in its monotonic projection. |
| evaluate | `main,release_sha256,admission_sha256,reservation_sha256,owner_pid,preflight_sha256`. Match enrolled release, admission evidence digest, held digest and owner. Only that owner may append. |
| dispatch | `evaluation_sha256,evidence_sha256,argv_sha256`. Match the exact evaluate **line** digest. Require the same owner. Evidence and argv use the owner's type-preserving projection digests. |
| recover | `verifier_pid,terminal_sha256,stop_kind`. PID equals the current independent verifier and differs from the setup owner. Bind the authenticated canonical stop digest and its exact kind. With no dispatch accept only `undispatched`. With dispatch accept `terminal` or a separately proved `undispatched` under the rules below. |
| resolve | Existing `_encode_close(Clearance)` map `reservation_sha256,boot,terminal_sha256,recovery_sha256,wall_ns,monotonic_ns,opening`. Require a current non-owner, matching held digest, exact boot, recover terminal digest, both reserved clocks reached and the correct committed 32-byte opening in canonical lowercase hex. Here `recovery_sha256` is the final clearance seal covering candidate, finish and status. |

No raw host evidence, argv or command text enters the log. Preserve the
existing rule that only the independent final resolution discloses the
opening in private custody. Suppress raw bytes and payloads in diagnostics.

## Proofs and publication

Keep the permanent private 0600 `watchdog.lock` and `quiet-owner.log`,
16,384-byte bound, no-follow component walk, single-link regular file,
directory, owner, device, stable identities, exact-size readback and
non-alias checks. Refuse any v1 or mixed schema and **any** directory entry
at `t17-s0-a1.admit`, `t17-s0-a1.evaluate` or `t17-s0-a1.intent`, including
a dangling symlink. Do this before offline enrollment creates its peer,
at transaction entry and on every inspection including service. No reader
creates, repairs, deletes, migrates or truncates a record. Offline enrollment
requires an existing empty mutex and absence of the peer and all proofs.

For each of the seven kinds, `quiet-<kind>.commit` must exist exactly when
the kind is present. Look up by kind, never by a line's ordinal. Its bytes
are `_line("commit", prefix_through_kind, {"stage": kind, "inode": inode})`
using the actual proof inode. Require exact identity and 0400 mode. Only
the writer's private prepublication inspection can accept a 0600 proof,
and only for the exact open pending descriptor of the last stage. Refuse
any absent, duplicate, out-of-order, unsafe, changed or unexpected proof.

Each append, including provision, follows this order under the same lock.

1. Recheck the previous prefix and expected identities. Validate the target
   graph, field types, links and bounds. Exclusively create the new stage
   proof at 0600 and sync the directory.
2. Append the complete new line to each mirror, checking full write length
   and calling `_sync_data` on each. Write and fully sync the exact proof
   bytes. Reinspect all records and names with that pending descriptor and
   require the exact target. Keep Darwin full sync for data.
3. Publish with `fchmod(proof, 0o400)`. Call `_sync_data(proof)` **again**.
   Before returning from append perform a fresh full `inspect()` with no
   pending exception. Require the exact target bytes, stage and full proof
   set. Never return the prepublication object.
4. On any failed write, sync, read, identity check, cancellation or lost
   result give the caller no successful return and no further callback.
   Retain every byte and revoke the handle. Never roll back or retry.

Publishing makes previously synchronized evidence visible. A failure after
chmod can leave a visible complete proof despite the caller's failure.
A separately locked reader cannot infer the fate of that call from 0400.
Apply the table only after full inspection. Loss of the mode bit, either
mirror or any proof holds the store. A visible reservation with no returned
handle goes only to independent recovery. Neither a positive prefix nor a
clock expiry reconstructs authority for physical setup. Multiple coordinated
rollbacks remain outside the local trust model and require the independent
attempt record.

## One writer API in scripts.quiet_interlock

* `provision(root, release, opening_sha256) -> None` is offline only.
* `open_tx(root, *, expected_release, expected_commitment, expected_uid)`
  yields one `JournalTx`. Check exact static arguments, PID, effective UID,
  grant bindings and full custody before yielding. Compare independently
  supplied expectations to the enrollment. Never derive expectations from
  the store being checked. Pin PID, UID and prefix for the handle lifetime.
* `tx.state` is a frozen `JournalState` with `raw, stages, stage, digests,
  payloads, release, commitment, held, resolved`. Stages are an ordered
  tuple. Maps are indexed by kind. Held is None until reserve and then the
  original `Reservation`. Resolved is true only at resolve. Return immutable
  or detached views. Derive authority from validated bytes and private
  transaction state, never a caller-editable map.
* `tx.gate() -> None` requires a live handle, original PID, expected euid,
  full new inspection equal to the pinned prefix, matching release and
  commitment and unchanged registered values. `tx.snapshot(obj) -> None`
  registers an object and its by-value type-preserving snapshot. Retain
  distinctions between bool, int, finite float, str, bytes, null, list,
  tuple and plain string-keyed dict, including nested values. Reject
  unsupported types and cycles. Validate role-specific records separately.
* `tx.call(fn, *args, **kwargs)` runs gate, one synchronous call, then gate
  before returning the value. Register mutable inputs before use and each
  mutable result before any next call. The caller also checks the allowed
  stage and role for each callback. A successful gate grants no effect.
* `tx.spend(kind, fields) -> JournalState` gates, enforces the transition,
  actor and bytes, appends and checks publication, updates the pinned prefix
  and transaction-local history, gates again and returns the current state.
* `tx.revoke() -> None` is irreversible. Revoke on context exit or any
  failure in gate, snapshot, call or spend, including BaseException. Turn
  invalid custody into Hold. Propagate cancellation after revocation to the
  outer controller for containment. Catching a failure inside the context
  cannot revive the handle. Never repeat a callback to establish its result.
* `reserve(root, release, admit, *, expected_commitment, expected_uid)`
  is a thin helper over **one** such transaction, only from provision.
  Spend admit, call the no-argument reader through the gate, check its exact
  Admission, spend reserve and return the durable Reservation after unlock.
  Refusal after admit spends admission forever. No unbound overload or
  assumption that a reader's return alone certifies approval.
  Remove or refuse the old `resolve(root, release, verify)` before verify.
  No general-purpose writer may bypass recover or accept a legacy store.

## Upper boundaries and interruption

1. The installation records a single attempt independently, including busy
   and static entry refusals. These failures cannot write a journal spend
   or reach a source. Before admission require the exact typed release,
   pinned path, UID, digest, opening commitment, boot and static time bounds.
   Save the provision prefix. In one transaction spend admit, then gate
   each of approved, remote, local and seal separately, then spend reserve.
   A pure checker accepts the gate as an argument. No fresh reserve from
   spent admit. Require successful return, new inspection and continuing
   eligibility before any setup.
2. For dispatch, the authenticated original owner starts from reserve and
   spends evaluate before evaluation. Spend dispatch **before** confirm in
   that same transaction. Pass the exact dispatch line digest to confirm and
   send. Recheck all prior evidence, actor, guards and timing at each edge.
   Cross send at most once, mark ATTEMPTED immediately on that boundary
   and keep ATTEMPTED on throw, cancellation or failure of the post-send
   gate. No post-send append. Intent without confirmed send is indeterminate,
   never retryable. No time or launch guard is relaxed.
3. A separate verifier can start at reserve, evaluate or dispatch after
   interruption. Validate a gated read-only independent stop **before**
   spending recover and before any recovery mutation. No dispatch requires
   positive undispatched proof. Dispatch requires proved unmounted storage
   and either terminal proof or independent positive no-launch proof with
   no wrapper or runner. The latter can yield at most RECOVERED. Absence,
   silence and an rc never prove stop. Spend recover immediately before the
   single recovery effect. A failed or interrupted recovery cannot rerun.
   Missing authenticated recovery evidence requires supervision.
4. Independently authorized release uses a **fresh** transaction at recover,
   no host effects, and gated read-only evidence. Rebind stop kind, digest
   and verifier PID to recover. Verify the recorded recovery, actual exits,
   current actor, clean live census and both reserved clocks. Use the live
   releasing PID and birth for the census head. Require absence of the
   original owner and possible wrapper and of any distinct recovery actor,
   comparing PID and birth. Wrong commitment blocks recovery and release
   before even a stop or opening reader. A later separately authorized
   release inspection may use the still-intact recover prefix after an
   early refusal. Preserve prior failures. No mutation is repeated.
5. CLEAN additionally requires authenticated exact evaluate and dispatch
   lines and their complete prefix links, actual confirmation, transfer,
   exit, storage, terminal and all existing operational evidence. A held
   digest alone cannot reconstruct the dispatch previous digest. Match
   replay to the fully inspected journal. Only verified safe recovery can
   support a quarantined RECOVERED outcome. Ask for opening last after all
   safety checks. Spend resolve only on complete verified clearance. The journal never
   determines CLEAN, validates physical facts or grants structural access.
   A result is reportable only after durable resolution returns successfully.
