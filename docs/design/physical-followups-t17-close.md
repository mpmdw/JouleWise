# T17 S0 independent local resolution, contract v1

Tier 2, physical_followups. Freeze this contract and
`tests/contracts/physical_followups/test_t17_close.py` before implementation.
Apply items 810 and 813, the build amendment and the interlock, local owner,
handoff, census, storage and acceptance contracts. First uncounted S0 only.
No release, installation, host permission, structural Check, retry or launch.
The Air lead owns integration and runs the complete cluster.

## Authority

`scripts.t17_close.resolve(release, held, install) -> str` is import-only.
Return **HOLD** on unresolved or uncertain safety, custody or clearance.
Return **RECOVERED** after durable safe resolution of a refused, failed or
quarantined attempt, **CLEAN** only after durable safe resolution with all
operational evidence. No other output, raw errors, paths, tokens, service
calls, polling, commands, clocks or probes. Use only process identity, the
existing interlock, the reducers below and this independent local capability.
Never mutate inputs. Fail closed on missing fields, extra fields, timeouts,
exceptions including SystemExit, wrong types and inconsistent records.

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

## One transaction

1. Require the original typed admission objects, nonzero main revision,
   canonical release bytes matching its digest, approved absolute custody
   path, exact attempt, boot, nonzero admission envelope digest and immutable
   reserved end. Reuse release checks at original admission time. The launch
   expiry is no excuse to skip recovery. Reject setup as closer. Call
   `quiet_interlock.resolve(Path(doc["paths"]["custody"]), release.digest, verify)`
   exactly once. Inside its mutex first match the entire actual reservation.
   Run all callbacks below synchronously inside that verification. No effects
   or opening on contention, wrong owner, changed custody, replay or mismatch.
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
   Exit facts are signed integers or unknown nulls. Wrapper identity when
   present includes PID, birth, job token and exit. Unknown work or changed
   boot requires separate supervision, no recovery effect through this API.
3. After valid stop **always** call `install.recover(held, H(stop))` before
   testing dispatch, receipts or eligibility. The authorized local procedure
   captures or records failure of post-close evidence before ordinary
   recovery. It executes once or replays its sealed history without a second
   host action. Match scope, stop digest, reviewed recovery plan, independent
   source, later clocks, Automatic 0, low power disabled, network time off,
   frequency word zero, no foreign marker, suspended helpers or debt. Require
   original storage binding including control and admission tick.
   For `unmounted` require real `t17_storage.restored(storage_ctx, storage)`,
   exact stop kind, H(stop) witness and tick, and observation by recovery.
   A proved `undispatched` refusal before touching storage may instead use
   `untouched` with a fresh post-stop mounted observation by recovery passing
   `t17_storage.available`. Never invent a remount. Uncertain safety holds.
   Never reopen user applications here.
4. Only a terminal stop with full zero exits, captured post record and timely
   recovery may seek clean evidence. Late recovery on either clock past the
   reserved end, refusal or failed exit remains quarantined. All defects
   confined to the following operational checks, including reader exceptions,
   force a RECOVERED candidate. Continue to independent clearance. Never
   promote a failed or missing record, read structure or manufacture evidence.
5. Call `install.evidence(held)` once on that path. Require the authenticated
   private archive digest, real `t17_owner.bound(release, held, launch_ctx)`,
   `t17_launch.claimed(launch_ctx, transfer)` and literal True from
   `t17_owner.dispatched(release, held, launch_ctx, transfer["dispatch"], dispatch_evidence)`.
   The install provides the actual durable evaluation, intent and evidence
   hashes. Independently compare the dispatched scope with stop, including
   actor, boot, session, admission and control identity. Compare the full
   dispatched storage context, original and pre records with the ones used
   by the closer. Quarantine any mismatch before any operational read,
   even when each history passes its own verifier separately.
   Match observed transfer, owner birth, wrapper PID, birth and token
   to stop. Before any read match terminal context to launch bindings, T0,
   arm, output and pin, and witness to stop time (wall ns divided by 1e9),
   exits and exact approved Python and repository meter invocation. Require
   stop by the T0 + 10,970 s fence on both clocks. Use the original terminal
   reducer for the full witness, clock, journal, soak and receipt requirements.
6. Call `t17_terminal.clean(terminal_ctx, read)` with a cache around
   `install.read(key)`. Only its seven logical names may be read, once each.
   Require actual owner exit by receipt start on both clocks and receipt end
   by stop. Compare serialized epoch floats at their original precision.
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
   close scoped to the same session and process chain headed by the closer,
   after recovery and within finish. Both final clocks must reach the
   immutable reserved end measured from admission. No opening before this.
   Prior quarantine digests force final RECOVERED even after a CLEAN
   candidate. An interrupted check cannot clear the durable failure history.
8. Compute `seal = H({"candidate": candidate, "finish": finish, "status": status})`.
   Only now may `install.opening(held, seal)` confirm durable private custody
   and supply the independently committed 32 bytes. Return
   `quiet_interlock.Clearance(held.digest, held.admission.boot, H(stop), seal, *finish["at"], opening)`
   to the interlock. Report final status only after its durable mirrored
   resolution succeeds. Otherwise HOLD with evidence preserved, no repair
   or automatic retry. Any uncertain write needs independent inspection.

A result string grants no access. Structural verification separately requires
a trusted replay of this exact CLEAN seal, resolved custody, original accepted
archive and every structural prerequisite. Preserve quarantines independently.
Ordinary service, approved app recovery and its separate census reconciliation
remain subject to their own controls after resolution. The synthetic test
doubles only process identities, fixture constants and the dispatch comparison.
Before acceptance require integrated tests with actual owner evaluation and
intent records and the independent installation. Independent observation of
handoff, true exit and no surviving work remains a deployment prerequisite.
