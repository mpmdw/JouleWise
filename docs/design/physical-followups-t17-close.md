# T17 S0 independent local resolution, contract v2

**PROVISIONAL.** Tier 2, physical_followups. Freeze with `test_t17_close.py`
and `test_t17_close_faults.py` before implementation. Item 814 remains a
closed hold. Apply items 810 and 813, the
[journal](physical-followups-t17-journal.md), build amendment, local owner,
handoff, census, storage and acceptance contracts. First uncounted S0 only.
No release, installation, host permission, structural check, retry or launch.
The Air lead owns integration and runs the complete cluster.

## Authority

Both functions in `scripts.t17_close` are import-only and return plain strings.
`recover_once(release, held, install, *, retained=None)` returns
**RECOVERY_RECORDED** only after
an independently witnessed stop and a verified sealed recovery return.
It cannot clear the reservation. `resolve(release, held, install, *, retained=None)` takes a
fresh lock, performs no host action and returns **RECOVERED** after durable
safe resolution of a refused, failed or quarantined attempt, **CLEAN** only
after durable safe resolution with all operational evidence. Both return
**HOLD** on uncertain safety, custody, clearance, cancellation or interruption.
No other output, raw errors, paths, tokens, service calls, polling, commands,
clocks or probes. Use only process identity, the
existing interlock, the reducers below and this independent local capability.
Never mutate inputs. Fail closed on missing fields, extra fields, timeouts,
wrong types and inconsistent records. Contain BaseException without leaking
private failures. Physical process death requires independent custody.

A separately reviewed local installation retains the authenticated admission
`t17_release.Release` and `quiet_interlock.Reservation`. It alone supplies
the capability. It authenticates provenance, signed consent and census,
actual console session, setup and verifier PID and birth, deployment, current
build, boot, sources and complete handoff history. It independently derives
policy from the approved bytes and compares installed identities. It verifies
each observation against its source, boot and both clocks, including sleep,
RAW clock, step and reset checks. The install owns stable private internal
single-link custody, size bounds, duplicate rejection, append and full sync,
readback, no alias or replacement, and an independent record of every failure
or interruption. Never deserialize an approval, trust an arbitrary host
flag, use a caller-selected root or expose the opening to setup. Presence,
absence, authority and authenticity cannot be proved by these projections.

The fixture defines the exact in-memory maps. Use literal booleans, integers
excluding bool, canonical UUIDs, nonzero lowercase 64-hex digests and exact
typed comparisons. Preserve original UUID spellings, compare parsed boot
identity across source conventions. `H(x)` is SHA-256 over finite sorted
compact UTF-8 JSON without ASCII escaping. Only closed JSON projections use
H. Raw transfer and operational bytes have independent authenticated hashes.
An `at` is a pair of positive signed-64-bit ns values, epoch then monotonic.
Order each coordinate independently. The installation attests real timing,
bounds and continuity. No clock reading can extend authority.

## Both transactions

Require independent [retained admission](physical-followups-t17-retention.md)
for both transactions, including a refusal or failed run. Replay before any
role lookup. Compare each stop to that original scope before further action.

1. Require the original typed admission objects, nonzero main revision,
   canonical release bytes matching its digest, approved absolute custody
   path, exact attempt, boot, nonzero admission envelope digest and immutable
   reserved end. Reuse release checks at original admission time. The full
   setup budget must fit through the last allowed T0. It imposes no minimum
   above actual required waits. Expiry cannot skip recovery. The reviewed
   installation pins custody independently and checks it before any opener.
   Reject the setup PID and any UID mismatch. Take one fresh
   `quiet_interlock.open_tx(root, expected_release=release.digest,
   expected_commitment=doc["opening_sha256"], expected_uid=doc["uid"])`.
   Require the exact actual reservation, eligible stage and current actor
   before the first callback. No effects or opening on contention, wrong
   commitment, changed custody, replay or mismatch.

   Use `tx.call` for each synchronous installation call including each read.
   Use `tx.snapshot` on mutable inputs and every mutable result before
   another callback, including originals, candidate and recorded recovery.
   Snapshot plain projections of typed values. Check exact schemas separately.
   Any gate or callback failure revokes this transaction. Stop immediately,
   including when a reducer catches a reader exception. Recheck the gate
   after reduction before any further callback. No retries or repairs.

## Recovery only

2. `install.stop(held)` supplies positive independent stop proof or refuses.
   Match scope throughout to the original attempt, release, reservation,
   admission, boot, owner and birth before admission, UID, session, control
   UUID, separate current verifier PID and birth and reviewed verifier hash.
   Require a fresh source digest and stop strictly after admission. Require
   empty active groups, jobs, fences, survivors and unknowns, including
   launch service, descendants, samplers and pending transfers. Accept
   `undispatched` only with positive proof the irreversible edge never
   occurred and no wrapper or runner. A missing intent, death, reboot, rc,
   lost lease, absent label or silence never proves stop. A supervised
   `terminal` stop may have a failed exit or missing success evidence.
   Require the exact wrapper PID, birth and job token for a terminal stop.
   A signed integer exit or null is distinct from unknown liveness.
   Unknown work or changed boot requires supervision before any effect.
   Start only at reserve, evaluate or dispatch. The first two require
   undispatched. Dispatch requires unmounted storage and either terminal
   proof or independent positive no-launch proof with neither wrapper nor
   runner. The latter remains quarantined. Intent cannot prove actual send.
3. After a valid stop, spend `recover` with exactly `verifier_pid` (this
   non-owner), `terminal_sha256` (H(stop)) and `stop_kind`. Require successful
   publication immediately before the one gated `install.recover(held, H(stop))`.
   Never repeat the mutation, including after cancellation or lost reply.
   The authorized local procedure captures or records failure of post-close
   evidence before ordinary recovery. Retain the sealed result outside the
   journal. Match scope, stop digest, reviewed recovery plan, independent
   source, later clocks, Automatic 0, low power disabled, network time off,
   frequency word zero, no foreign marker, suspended helpers or debt. Require
   original storage binding including control and admission tick.
   For `unmounted` require real `t17_storage.restored(storage_ctx, storage)`,
   exact stop kind, H(stop) witness and tick, and observation by recovery.
   A proved `undispatched` refusal before touching storage may instead use
   `untouched` with a fresh post-stop mounted observation by recovery passing
   `t17_storage.available`. Never invent a remount. Uncertain safety holds.
   Never reopen user applications here. Return only after checking this
   proof and leaving the lock. No evidence, finish, opening or resolve here.

## Independent release only

Require a fresh transaction at recover. Re-read the authenticated historical
stop with `install.stop(held)`. Repeat all stop and prefix checks using the
original recovery verifier. Match kind, digest and verifier PID to recover.
Call read-only `install.recorded_recovery(held, stop)` with the checked stop
map. Repeat **all** step 3 proof checks against this separately retained
record, including the original verifier PID and birth. A journal intent
or a previous success string cannot substitute for it. Missing, mixed or
unauthenticated history requires supervised hold. Preserve any stronger
installation proof. A later independently authorized inspection may
re-enter an intact recover prefix after an early refusal.

4. Only a terminal stop with full zero exits, captured post record and timely
   recovery may seek clean evidence. Late recovery on either clock past the
   reserved end, refusal or failed exit remains quarantined. Pure defects
   confined to operational evidence force a RECOVERED candidate only while
   safety and the transaction remain verified. Never promote a failed or
   missing record, read structure or manufacture evidence.
5. Call `install.evidence(held)` once on that path. Require the authenticated
   private archive digest, real `t17_owner.bound(release, held, launch_ctx)`,
   `t17_launch.claimed(launch_ctx, transfer)` and literal True from
   `t17_owner.dispatched(release, held, launch_ctx, transfer["dispatch"],
   dispatch_evidence, state=tx.state)`. Replay the exact evaluate and dispatch
   lines including LF, every previous link, typed projections, actual
   confirmation and final `intent_sha256` equal to the dispatch line digest.
   A held digest alone is insufficient. Independently compare the dispatched
   scope with stop, including actor, boot, session, admission and control
   identity. Compare the full
   dispatched storage context, original and pre records with the ones used
   by the closer. Quarantine any mismatch before any operational read,
   even when each history passes its own verifier separately.
   Match observed transfer, owner birth, wrapper PID, birth and token
   to stop. Before any read match terminal context to launch bindings, T0,
   arm, output and pin. Match the grant, launch, transfer, terminal context
   and independent witness sampler digests to the reviewed 25G429 identity.
   Require exact integer equality between the independent witness field
   `close_at_ns` and the stop wall instant `at[0]`. Reject even a one-nanosecond
   discrepancy before any operational read. Match the exits and exact approved
   Python and repository meter invocation. Require stop by the
   T0 + 10,970 s fence on both clocks. Use the original terminal
   reducer for the full witness, clock, journal, soak and receipt requirements.
6. Call `t17_terminal.clean(terminal_ctx, read)` with a cache around
   `install.read(key)`. Only its seven logical names may be read, once each.
   Require actual owner exit by receipt start on both clocks and receipt end
   no later than the wall stop and strictly before the monotonic stop,
   matching storage. Reject a monotonic tie before consulting the storage
   assessment. Compare serialized epochs exactly in nanoseconds using
   `Fraction(str(epoch_s)) * 10**9`. Never round an integer nanosecond
   through float division for these ordering decisions.
   Supply `t17_storage.assessed` the same authenticated receipt and volume
   bytes, their hashes, recovery storage context and bound, original, pre
   and post records. Require agreement, exact post close, H(post) matching
   the captured record, and post tick by record end before remount. Retain a
   changed power index and the endpoints-only qualification in custody.
7. Form the fixture candidate with status, terminal_sha256 H(stop),
   recovery_sha256 H(recovery), and archive and receipt digests only for a
   CLEAN candidate, otherwise null. `install.finish(held, candidate)`
   independently verifies and durably binds the candidate hash, all source
   and failure records, recovery, current safety and final clock evidence.
   Match scope and H(candidate). Require a fresh source digest, empty debts
   and unresolved faults, a real `t17_census.clean(census_ctx, census)` at
   close after recovery and within finish. In finish scope only, bind
   `closer_pid` and `closer_birth_us` to the current authorized releasing
   process and require it at the census chain head in that session.
   Check absence by PID **and** birth of the setup owner, any possible
   wrapper and any distinct recovery actor. Keep the union of known
   identities from stop, launch, transfer and setup, including on a failed
   operational join. A proven survivor or uncertain liveness means HOLD
   even after successful recovery. The installation always checks the
   complete history, including paths without an operational evidence read.
   Both final clocks must reach the immutable reserved end measured from
   admission. No opening before this.
   Prior quarantine digests force final RECOVERED even after a CLEAN
   candidate. An interrupted check cannot clear the durable failure history.
8. Compute `seal = H({"candidate": candidate, "finish": finish, "status": status})`.
   Only now may `install.opening(held, seal)` confirm durable private custody
   and supply the independently committed 32 bytes. Build
   `quiet_interlock.Clearance(held.digest, held.admission.boot, H(stop), seal, *finish["at"], opening)`.
   Spend `resolve` with its exact `_encode_close` fields. Report final
   status only after durable mirrored publication, reinspection and context
   exit. Otherwise HOLD with evidence preserved, no repair or automatic
   retry. Any uncertain write needs independent inspection.

A result string grants no access. Structural verification separately requires
a trusted replay of this exact CLEAN seal, resolved custody, original accepted
archive and every structural prerequisite. Derive `last_arm, recovery_s,
reserved_end` from the authenticated grant, `reservation_begin` from admission,
`reservation_end` from the immutable end projected onto both admission
clocks and `finished_at` from the matching sealed finish and resolve line.
Keep the exact [acceptance v2](physical-followups-t17-acceptance.md) clearance
fields and receipt binding outside this journal. Preserve quarantines independently.
Ordinary service, approved app recovery and its separate census reconciliation
remain subject to their own controls after resolution. Synthetic custody,
identity, sync and dispatch doubles cannot establish host behavior.
Before acceptance require integrated tests with actual owner evaluation and
intent records and the independent installation. Independent observation of
handoff, true exit and no surviving work remains a deployment prerequisite.
Keep owner, wrapper and runner integer-zero exit facts for CLEAN, continuous
exclusion, independent empty-group proof and the fresh complete census.
Any reviewed parent-wait relay still needs authenticated status provenance
and independent confirmation against the pinned receipt. No added runner PID
requirement, helper latch, in-fence wake, polling or host permission here.
