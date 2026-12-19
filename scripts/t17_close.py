"""Independent local recovery and read-only release for the reserved T17 S0 attempt.

The reviewed installation authenticates the sources, custody and physical
facts, performs authorized recovery, and keeps the failure history. This
module has no launch, service, application or structural-check interface.
"""

from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import os
from pathlib import Path
from uuid import UUID

from scripts import quiet_interlock as interlock
from scripts import t17_census as census, t17_launch as launch, t17_owner as owner
from scripts import t17_storage as storage, t17_terminal as terminal
from scripts.t17_terminal import digest, exact, integer, keys, require


NS = launch.NS


def _snapshot(value, raw=False):
    """Copy only plain projection data. Transfer and intent also carry bytes."""
    if type(value) is dict:
        require(all(type(k) is str and k.encode("utf-8") for k in value))
        return {k: _snapshot(v, raw) for k, v in value.items()}
    if type(value) is list:
        return [_snapshot(v, raw) for v in value]
    if raw and type(value) is bytes:
        return value
    terminal._valid_tree(value)
    require(value != "0" * 64)
    return value


def _positive(value):
    require(0 < integer(value) < 2**63)
    return value


def _pid(value):
    require(1 < _positive(value) < 2**31)
    return value


def _hash(value):
    return owner._hash(value)


def _uuid(value):
    require(type(value) is str)
    parsed = UUID(value)
    require(parsed.int and value in (str(parsed), str(parsed).upper()))
    return parsed


def _after(at, previous):
    wall, tick = launch._pair(at)
    require(wall > previous[0] and tick > previous[1])


def _binding(scope):
    return {k: scope[k] for k in terminal.BINDINGS}


def _match(actual, expected):
    # Storage and census preserve different spellings of the boot UUID.
    require(_uuid(actual["boot"]) == _uuid(expected["boot"]))
    exact(actual, dict(expected, boot=actual["boot"]))


def _entry(release, held):
    doc = owner.admission(release, held)
    require(type(doc) is dict)
    pid = _pid(os.getpid())
    require(pid != held.owner_pid)
    admission = held.admission
    end = (admission.end_ns, admission.monotonic_ns + admission.end_ns - admission.wall_ns)
    _positive(end[1])
    root = Path(doc["paths"]["custody"])
    return doc, pid, end, root, owner._authority(release, held)


def _observe(tx, call, action, *args, raw=False):
    source = call(action, *args)
    tx.snapshot(source)
    return _snapshot(source, raw=raw)


def _stop(doc, release, held, verifier_pid, stop, *, dispatched):
    admission = held.admission
    scope = stop["scope"]
    _match(scope, dict(attempt=doc["attempt"], boot=admission.boot,
                       release_sha256=release.digest, reservation_sha256=held.digest,
                       admission_sha256=admission.evidence_sha256, uid=doc["uid"],
                       session=_positive(scope["session"]), control_id=scope["control_id"],
                       owner_pid=held.owner_pid, owner_birth_us=_positive(scope["owner_birth_us"]),
                       closer_pid=verifier_pid, closer_birth_us=_positive(scope["closer_birth_us"]),
                       verifier_sha256=doc["reviewed"]["verifier"]))
    require(_uuid(scope["control_id"]) != _uuid(admission.boot))
    require(scope["owner_birth_us"] * 1000 <= admission.wall_ns)
    _after(stop["at"], (admission.wall_ns, admission.monotonic_ns))
    require(scope["closer_birth_us"] * 1000 <= stop["at"][0])
    require(_hash(stop["source_sha256"]) != admission.evidence_sha256)
    kind, mode, wrapper = stop["kind"], stop["storage_mode"], stop["wrapper"]
    require(kind in ("terminal", "undispatched") and mode in ("unmounted", "untouched"))
    if not dispatched:
        require(kind == "undispatched")
    else:
        require(mode == "unmounted")
    if kind == "undispatched":
        require(wrapper is None and stop["runner_exit"] is None)
    else:
        require(mode == "unmounted" and wrapper is not None)
    if wrapper is not None:
        keys(wrapper, ("pid", "birth_us", "token", "exit_rc"))
        require(_pid(wrapper["pid"]) not in (verifier_pid, held.owner_pid))
        require(admission.wall_ns <= _positive(wrapper["birth_us"]) * 1000 <= stop["at"][0])
        token = UUID(wrapper["token"])
        require(token.version == 4 and token.hex == wrapper["token"])
        require(wrapper["exit_rc"] is None or type(wrapper["exit_rc"]) is int)
    for code in (stop["owner_exit"], stop["runner_exit"]):
        require(code is None or type(code) is int)
    exact(stop, dict(scope=scope, kind=kind, storage_mode=mode, at=stop["at"],
                     source_sha256=stop["source_sha256"], owner_exit=stop["owner_exit"],
                     runner_exit=stop["runner_exit"], wrapper=wrapper, active_groups=[],
                     pending_jobs=[], fences=[], survivors=[], unknown=[]))


def _recovered(doc, admission, stop, proof, recovery):
    ctx, store = recovery["storage_ctx"], recovery["storage"]
    _match(recovery["scope"], stop["scope"])
    _after(recovery["at"], stop["at"])
    require(_hash(recovery["source_sha256"]) not in (stop["source_sha256"], admission.evidence_sha256))
    exact(recovery, dict(scope=recovery["scope"], terminal_sha256=proof, at=recovery["at"],
                         source_sha256=recovery["source_sha256"], plan_sha256=doc["reviewed"]["recovery"],
                         storage_ctx=ctx, storage=store, ac_powermode=0, low_power_mode=False,
                         network_time="off", frequency_word=0, marker=None, suspended=[], debts=[]))
    _match(ctx["bound"], dict(_binding(stop["scope"]), control_id=stop["scope"]["control_id"]))
    exact(ctx["reserved_ns"], admission.monotonic_ns)
    if stop["storage_mode"] == "untouched":
        require(storage.available(ctx, store) is True)
        observed = store["tick"]
    else:
        require(storage.restored(ctx, store) is True)
        close = store["close"]
        require(close["witness_sha256"] == proof and close["kind"] == stop["kind"])
        exact(close["stopped_ns"], stop["at"][1])
        _hash(store["post_record"]["record_sha256"])
        observed = store["observed"]["tick"]
    require(stop["at"][1] < observed <= recovery["at"][1])


def _eligible(stop, recovery, end):
    wrapper = stop["wrapper"]
    return (stop["kind"] == "terminal" and wrapper is not None and wrapper["exit_rc"] == 0
            and stop["owner_exit"] == stop["runner_exit"] == 0
            and recovery["storage"]["post_record"]["status"] == "captured"
            and recovery["at"][0] <= end[0] and recovery["at"][1] <= end[1])


def _handoff(doc, release, held, state, stop, e):
    keys(e, ("archive_sha256", "launch_ctx", "transfer", "dispatch_evidence",
             "terminal_ctx", "original", "pre", "post"))
    _hash(e["archive_sha256"])
    ctx, transfer = e["launch_ctx"], e["transfer"]
    require(owner.bound(release, held, ctx) is True)
    require(launch.claimed(ctx, transfer) is True)
    intent = e["dispatch_evidence"]
    require(type(intent) is dict and intent)
    require(owner.dispatched(release, held, ctx, transfer["dispatch"], intent, state=state) is True)
    exact(ctx["owner_birth_us"], stop["scope"]["owner_birth_us"])
    exact(stop["wrapper"], dict(pid=transfer["wrapper_pid"], birth_us=transfer["wrapper_birth_us"],
                                token=transfer["token"], exit_rc=0))
    require(max(launch._span(ctx, stop["at"])) <= (ctx["t0"] + 10970) * NS)
    _after(stop["at"], transfer["owner_exit"])
    term = e["terminal_ctx"]
    names = (*terminal.BINDINGS, "t0", "armed_at", "output", "pin")
    _match({k: term[k] for k in names}, {k: ctx[k] for k in names})
    witness = term["witness"]
    sampler = doc["sampler_sha256"]
    exact(sampler, launch.SAMPLER)
    exact(ctx["sampler_sha256"], sampler)
    exact(transfer["scope"]["sampler_sha256"], sampler)
    exact(term["sampler_sha256"], sampler)
    exact(witness["sampler_sha256"], sampler)
    exact(_positive(witness["close_at_ns"]), stop["at"][0])
    exact(witness["wrapper_exit"], stop["wrapper"]["exit_rc"])
    exact(witness["runner_exit"], stop["runner_exit"])
    exact(witness["meter_argv"], [ctx["python"], "-B", ctx["repo"] + "/scripts/km003c_monitor.py",
                                  "--out", ctx["output"] + "/" + terminal.STREAM])


def _operational(doc, release, held, state, stop, recovery, e, reader):
    _handoff(doc, release, held, state, stop, e)
    setup = e["dispatch_evidence"]["data"]
    roles = (*terminal.BINDINGS, "uid", "session", "control_id", "owner_pid",
             "owner_birth_us", "admission_sha256")
    _match(setup["scope"], {k: stop["scope"][k] for k in roles})
    exact(setup["storage_ctx"], recovery["storage_ctx"])
    exact(setup["original"], e["original"])
    exact(setup["pre"], e["pre"])
    term, transfer = e["terminal_ctx"], e["transfer"]
    post, store = e["post"], recovery["storage"]
    record = store["post_record"]
    terminal._valid_tree(post)
    require(terminal._canonical(post) == record["record_sha256"])
    exact(post["close"], store["close"])
    require(_positive(post["sample"]["tick"]) <= record["ended_ns"])
    require(_positive(e["pre"]["census_begin_ns"]) < transfer["dispatch"][1])
    cache = {}

    def read(key):
        require(key in terminal.FILES and key not in cache)
        cache[key] = reader(key)
        return cache[key]

    require(terminal.clean(term, read) is True)
    keys(cache, terminal.FILES)
    receipt = terminal._object(cache[terminal.RECEIPT].decode("utf-8"))
    start, finish = receipt["started"], receipt["ended"]
    exit_wall, exit_tick = transfer["owner_exit"]
    start_ns = Fraction(str(terminal.real(start["epoch_s"]))) * NS
    finish_ns = Fraction(str(terminal.real(finish["epoch_s"]))) * NS
    require(exit_wall <= start_ns and exit_tick <= start["monotonic_ns"])
    require(finish_ns <= stop["at"][0] and finish["monotonic_ns"] < stop["at"][1])
    ctx = recovery["storage_ctx"]
    feed = dict(bound=ctx["bound"], records={k: cache[k] for k in storage.FILES},
                sha256={k: term["sha256"][k] for k in storage.FILES})
    assessment = storage.assessed(ctx, e["original"], e["pre"], post, feed)
    require(type(assessment) is dict)
    exact(assessment, post["comparison"])
    return e["archive_sha256"], term["sha256"][terminal.RECEIPT]


def _known_pair(mapping, pid_key, birth_key):
    """A typed PID stays known when its birth is not. None stands for an unknown birth."""
    if type(mapping) is not dict:
        return None
    pid, birth = mapping.get(pid_key), mapping.get(birth_key)
    if type(pid) is not int or not 1 < pid < 2**31:
        return None
    return (pid, birth if type(birth) is int and 0 < birth < 2**63 else None)


def _child(mapping, key):
    return mapping.get(key) if type(mapping) is dict else None


def _durable_sources(state):
    """Commitments and explicit digests available even without a clean handoff."""
    seen = {state.release, state.commitment, state.held.digest, state.held.admission.evidence_sha256,
            *state.digests.values()}
    if "evaluate" in state.stages:
        seen.add(state.payloads["evaluate"]["preflight_sha256"])
    return seen


def _setup_sources(evidence):
    # Quarantined evidence can still reveal a reused safety record.
    proof = _child(evidence, "dispatch_evidence")
    data, final = _child(proof, "data"), _child(proof, "final")
    return {value for value in (_child(data, "source_sha256"), _child(final, "source_sha256"),
                                 _child(data, "preflight_sha256")) if type(value) is str}


def _collect_identities(stop, release_pid, release_birth, evidence=None):
    """Every earlier incarnation named by stop, launch, transfer, setup or confirmation."""
    excluded = set()
    scope = stop["scope"]
    excluded.add((scope["owner_pid"], scope["owner_birth_us"]))
    if stop["wrapper"] is not None:
        excluded.add((stop["wrapper"]["pid"], stop["wrapper"]["birth_us"]))
    if (scope["closer_pid"], scope["closer_birth_us"]) != (release_pid, release_birth):
        excluded.add((scope["closer_pid"], scope["closer_birth_us"]))
    # The evidence may be the unprojected source. Read only plain shapes and never raise.
    transfer = _child(evidence, "transfer")
    proof = _child(evidence, "dispatch_evidence")
    data, final = _child(proof, "data"), _child(proof, "final")
    chain = _child(_child(final, "census_ctx"), "chain")
    head = chain[0] if type(chain) in (list, tuple) and chain else None
    if type(head) in (list, tuple):
        head = dict(enumerate(head[:2]))
    pairs = [_known_pair(transfer, "wrapper_pid", "wrapper_birth_us"), _known_pair(head, 0, 1)]
    for record in (_child(evidence, "launch_ctx"), _child(transfer, "scope"), _child(data, "scope"),
                   _child(data, "ctx"), _child(_child(data, "preparation"), "scope"),
                   _child(final, "scope")):
        pairs.append(_known_pair(record, "owner_pid", "owner_birth_us"))
    excluded.update(pair for pair in pairs if pair is not None)
    return excluded


def _finish(stop, recovery, candidate, finish, end, release_pid, excluded):
    scope = stop["scope"]
    policy, seen = finish["census_ctx"], finish["census"]
    release_birth = _positive(finish["scope"]["closer_birth_us"])
    expected_scope = dict(scope, closer_pid=release_pid, closer_birth_us=release_birth)
    _match(finish["scope"], expected_scope)
    _after(finish["at"], recovery["at"])
    wall, tick = finish["at"]
    require(wall >= end[0] and tick >= end[1] and release_birth * 1000 <= wall)
    require(_hash(finish["source_sha256"]) not in
            (scope["admission_sha256"], stop["source_sha256"], recovery["source_sha256"]))
    prior = finish["quarantine"]
    require(type(prior) is list)
    for item in prior:
        _hash(item)
    exact(finish, dict(scope=finish["scope"], candidate_sha256=terminal._canonical(candidate),
                       at=finish["at"], source_sha256=finish["source_sha256"], census_ctx=policy,
                       census=seen, debts=[], faults=[], quarantine=prior))
    _match(policy["scope"], dict(_binding(expected_scope), uid=expected_scope["uid"],
                                 session=expected_scope["session"], stage="close"))
    exact(policy["chain"][0], [release_pid, release_birth])
    require(census.clean(policy, seen) is True)
    # A later process may reuse a PID. Only a strictly later birth proves a different
    # process. An earlier, equal or missing birth leaves liveness uncertain.
    for row in seen["table"]:
        for pid, birth in excluded:
            if row[0] == pid:
                require(birth is not None and row[1] > birth)
    require(recovery["at"][1] < policy["bounds_ns"][0] <= policy["bounds_ns"][1] <= tick)
    return "RECOVERED" if prior else candidate["status"]


def recover_once(release, held, install, *, retained=None) -> str:
    """Validate stop, commit recover intent, and execute recovery at most once."""
    try:
        entry = owner._retained_input(retained)
        doc, pid, _, root, original = _entry(release, held)
        with interlock.open_tx(root, expected_release=release.digest,
                               expected_commitment=doc["opening_sha256"],
                               expected_uid=doc["uid"]) as tx:
            state = tx.state
            owner._enrollment(state, doc, release, held)
            call = owner._bound_call(tx, release, held, original, pid)
            used = _durable_sources(state)
            require(state.stage in ("reserve", "evaluate", "dispatch"))
            dispatched = "dispatch" in state.stages
            scope = owner._original_scope(tx, release, held, doc, retained, entry)
            stop_fn, recover_fn = owner._roles(call, install, "stop", "recover")
            stop = _observe(tx, call, stop_fn, held)
            _stop(doc, release, held, pid, stop, dispatched=dispatched)
            _match({k: stop["scope"][k] for k in scope}, scope)
            used.add(owner._source(stop["source_sha256"], *used))
            proof = terminal._canonical(stop)
            tx.spend("recover", dict(verifier_pid=pid, terminal_sha256=proof, stop_kind=stop["kind"]))
            recovery = _observe(tx, call, recover_fn, held, proof)
            owner._source(recovery["source_sha256"], *used)
            _recovered(doc, held.admission, stop, proof, recovery)
            tx.gate()
        return "RECOVERY_RECORDED"
    except BaseException:
        return "HOLD"


def resolve(release, held, install, *, retained=None) -> str:
    """Read-only release from an already-committed recover stage."""
    try:
        entry = owner._retained_input(retained)
        doc, pid, end, root, original = _entry(release, held)
        status = "HOLD"
        with interlock.open_tx(root, expected_release=release.digest,
                               expected_commitment=doc["opening_sha256"],
                               expected_uid=doc["uid"]) as tx:
            state = tx.state
            owner._enrollment(state, doc, release, held)
            call = owner._bound_call(tx, release, held, original, pid)
            used = _durable_sources(state)
            require(state.stage == "recover")
            rec = state.payloads["recover"]
            verifier_pid = _pid(rec["verifier_pid"])
            require(verifier_pid != held.owner_pid)
            dispatched = "dispatch" in state.stages
            scope = owner._original_scope(tx, release, held, doc, retained, entry)
            stop_fn, record_fn, finish_fn, opening_fn = owner._roles(
                call, install, "stop", "recorded_recovery", "finish", "opening")
            stop = _observe(tx, call, stop_fn, held)
            _stop(doc, release, held, verifier_pid, stop, dispatched=dispatched)
            _match({k: stop["scope"][k] for k in scope}, scope)
            used.add(owner._source(stop["source_sha256"], *used))
            proof = terminal._canonical(stop)
            require(proof == rec["terminal_sha256"] and stop["kind"] == rec["stop_kind"])
            stop_arg = deepcopy(stop)
            tx.snapshot(stop_arg)
            recovery = _observe(tx, call, record_fn, held, stop_arg)
            used.add(owner._source(recovery["source_sha256"], *used))
            _recovered(doc, held.admission, stop, proof, recovery)

            # A proved stop and recorded restoration survive pure operational defects.
            # Any revoked transaction or callback failure still holds immediately.
            archive = receipt = checked_at = None
            raw_evidence = evidence = None
            if dispatched and _eligible(stop, recovery, end):
                evidence_fn, read_fn = owner._roles(call, install, "evidence", "read")
                raw_evidence = call(evidence_fn, held)
                tx.snapshot(raw_evidence)
                setup_sources = _setup_sources(raw_evidence)
                require(setup_sources.isdisjoint((stop["source_sha256"], recovery["source_sha256"])))
                used.update(setup_sources)
                try:
                    evidence = _snapshot(raw_evidence, raw=True)
                    used.add(owner._source(evidence["archive_sha256"], *used))

                    def read(name):
                        raw = call(read_fn, name)
                        require(type(raw) is bytes)
                        return raw

                    archive, receipt = _operational(
                        doc, release, held, tx.state, stop, recovery, evidence, read,
                    )
                    checked_at = evidence["terminal_ctx"]["checked_at"]
                except interlock.Hold:
                    raise
                except Exception:
                    archive = receipt = checked_at = None
                tx.gate()

            candidate = dict(status="RECOVERED" if archive is None else "CLEAN",
                             terminal_sha256=proof, recovery_sha256=terminal._canonical(recovery),
                             archive_sha256=archive, receipt_sha256=receipt)
            sent = candidate.copy()
            tx.snapshot(sent)
            finish = _observe(tx, call, finish_fn, held, sent)
            owner._source(finish["source_sha256"], *used)
            release_birth = _positive(finish["scope"]["closer_birth_us"])
            excluded = _collect_identities(
                stop, pid, release_birth, evidence if evidence is not None else raw_evidence,
            )
            status = _finish(stop, recovery, candidate, finish, end, pid, excluded)
            if archive is not None:
                require(checked_at * NS <= finish["at"][0])
            seal = terminal._canonical(dict(candidate=candidate, finish=finish, status=status))
            opening = call(opening_fn, held, seal)
            require(type(opening) is bytes and len(opening) == 32)
            require(terminal._sha(opening) == doc["opening_sha256"])
            clearance = interlock.Clearance(
                held.digest, held.admission.boot, proof, seal, *finish["at"], opening,
            )
            final_state = tx.spend("resolve", interlock._encode_close(clearance))
            require(final_state.resolved)
        return status
    except BaseException:
        return "HOLD"
