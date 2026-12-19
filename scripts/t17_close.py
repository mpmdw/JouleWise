"""Independent local resolution for the one reserved T17 S0 attempt.

The reviewed installation authenticates the sources, custody and physical
facts, performs authorized recovery, and keeps the failure history. This
module has no launch, service, application or structural-check interface.
"""

from __future__ import annotations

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
    require(int(digest(value), 16))
    return value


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


def _stop(doc, release, held, pid, stop):
    admission = held.admission
    scope = stop["scope"]
    _match(scope, dict(attempt=doc["attempt"], boot=admission.boot,
                       release_sha256=release.digest, reservation_sha256=held.digest,
                       admission_sha256=admission.evidence_sha256, uid=doc["uid"],
                       session=_positive(scope["session"]), control_id=scope["control_id"],
                       owner_pid=held.owner_pid, owner_birth_us=_positive(scope["owner_birth_us"]),
                       closer_pid=pid, closer_birth_us=_positive(scope["closer_birth_us"]),
                       verifier_sha256=doc["reviewed"]["verifier"]))
    require(_uuid(scope["control_id"]) != _uuid(admission.boot))
    require(scope["owner_birth_us"] * 1000 <= admission.wall_ns)
    _after(stop["at"], (admission.wall_ns, admission.monotonic_ns))
    require(_hash(stop["source_sha256"]) != admission.evidence_sha256)
    kind, mode, wrapper = stop["kind"], stop["storage_mode"], stop["wrapper"]
    require(kind in ("terminal", "undispatched") and mode in ("unmounted", "untouched"))
    if kind == "undispatched":
        require(wrapper is None and stop["runner_exit"] is None)
    else:
        require(mode == "unmounted")
    if wrapper is not None:
        keys(wrapper, ("pid", "birth_us", "token", "exit_rc"))
        require(_pid(wrapper["pid"]) not in (pid, held.owner_pid))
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


def _handoff(release, held, stop, e):
    keys(e, ("archive_sha256", "launch_ctx", "transfer", "dispatch_evidence",
             "terminal_ctx", "original", "pre", "post"))
    _hash(e["archive_sha256"])
    ctx, transfer = e["launch_ctx"], e["transfer"]
    require(owner.bound(release, held, ctx) is True)
    require(launch.claimed(ctx, transfer) is True)
    intent = e["dispatch_evidence"]
    require(type(intent) is dict and intent)
    require(owner.dispatched(release, held, ctx, transfer["dispatch"], intent) is True)
    exact(ctx["owner_birth_us"], stop["scope"]["owner_birth_us"])
    exact(stop["wrapper"], dict(pid=transfer["wrapper_pid"], birth_us=transfer["wrapper_birth_us"],
                                token=transfer["token"], exit_rc=0))
    require(max(launch._span(ctx, stop["at"])) <= (ctx["t0"] + 10970) * NS)
    _after(stop["at"], transfer["owner_exit"])
    term = e["terminal_ctx"]
    names = (*terminal.BINDINGS, "t0", "armed_at", "output", "pin")
    _match({k: term[k] for k in names}, {k: ctx[k] for k in names})
    witness = term["witness"]
    exact(witness["close_at"], stop["at"][0] / NS)
    exact(witness["wrapper_exit"], stop["wrapper"]["exit_rc"])
    exact(witness["runner_exit"], stop["runner_exit"])
    exact(witness["meter_argv"], [ctx["python"], "-B", ctx["repo"] + "/scripts/km003c_monitor.py",
                                  "--out", ctx["output"] + "/" + terminal.STREAM])


def _operational(release, held, stop, recovery, e, reader):
    _handoff(release, held, stop, e)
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
    require(exit_wall / NS <= start["epoch_s"] and exit_tick <= start["monotonic_ns"])
    require(finish["epoch_s"] <= stop["at"][0] / NS and finish["monotonic_ns"] <= stop["at"][1])
    ctx = recovery["storage_ctx"]
    feed = dict(bound=ctx["bound"], records={k: cache[k] for k in storage.FILES},
                sha256={k: term["sha256"][k] for k in storage.FILES})
    assessment = storage.assessed(ctx, e["original"], e["pre"], post, feed)
    require(type(assessment) is dict)
    exact(assessment, post["comparison"])
    return e["archive_sha256"], term["sha256"][terminal.RECEIPT]


def _finish(stop, recovery, candidate, finish, end):
    scope, policy, seen = stop["scope"], finish["census_ctx"], finish["census"]
    _match(finish["scope"], scope)
    _after(finish["at"], recovery["at"])
    wall, tick = finish["at"]
    require(wall >= end[0] and tick >= end[1] and scope["closer_birth_us"] * 1000 <= wall)
    require(_hash(finish["source_sha256"]) not in
            (scope["admission_sha256"], stop["source_sha256"], recovery["source_sha256"]))
    prior = finish["quarantine"]
    require(type(prior) is list)
    for item in prior:
        _hash(item)
    exact(finish, dict(scope=finish["scope"], candidate_sha256=terminal._canonical(candidate),
                       at=finish["at"], source_sha256=finish["source_sha256"], census_ctx=policy,
                       census=seen, debts=[], faults=[], quarantine=prior))
    _match(policy["scope"], dict(_binding(scope), uid=scope["uid"], session=scope["session"], stage="close"))
    exact(policy["chain"][0], [scope["closer_pid"], scope["closer_birth_us"]])
    require(census.clean(policy, seen) is True)
    # A later process may reuse a PID. The original actors must be gone.
    live = {(row[0], row[1]) for row in seen["table"]}
    require((scope["owner_pid"], scope["owner_birth_us"]) not in live)
    wrapper = stop["wrapper"]
    if wrapper is not None:
        require((wrapper["pid"], wrapper["birth_us"]) not in live)
    require(recovery["at"][1] < policy["bounds_ns"][0] <= policy["bounds_ns"][1] <= tick)
    return "RECOVERED" if prior else candidate["status"]


def resolve(release, held, install) -> str:
    """Resolve under the permanent mutex. A status alone grants no access."""
    status = "HOLD"
    try:
        doc = owner.admission(release, held)
        require(type(doc) is dict)
        pid = _pid(os.getpid())
        require(pid != held.owner_pid)
        admission = held.admission
        end = (admission.end_ns, admission.monotonic_ns + admission.end_ns - admission.wall_ns)
        _positive(end[1])
        root = Path(doc["paths"]["custody"])

        def verify(actual):
            nonlocal status
            require(actual == held and os.getpid() == pid)
            projections = []

            def stable():
                require(os.getpid() == pid)
                for source, initial in projections:
                    exact(source, initial)

            def call(action, *args):
                stable()
                value = action(*args)
                stable()
                return value

            def observe(action, *args):
                source = call(action, actual, *args)
                initial = _snapshot(source)
                projections.append((source, initial))
                return initial

            stop = observe(install.stop)
            _stop(doc, release, actual, pid, stop)
            proof = terminal._canonical(stop)
            recovery = observe(install.recover, proof)
            _recovered(doc, admission, stop, proof, recovery)

            # A proved stop and physical restoration survive a failed evidence
            # check. Only the independent clearance below can release isolation.
            archive = receipt = None
            if _eligible(stop, recovery, end):
                try:
                    source = call(install.evidence, actual)
                    evidence = _snapshot(source, raw=True)

                    def read(name):
                        raw = call(install.read, name)
                        exact(source, evidence)
                        return raw

                    result = _operational(release, actual, stop, recovery, evidence, read)
                    exact(source, evidence)
                    projections.append((source, evidence))
                    archive, receipt = result
                except (Exception, SystemExit):
                    archive = receipt = None
            candidate = dict(status="RECOVERED" if archive is None else "CLEAN",
                             terminal_sha256=proof, recovery_sha256=terminal._canonical(recovery),
                             archive_sha256=archive, receipt_sha256=receipt)
            sent = candidate.copy()
            finish = observe(install.finish, sent)
            exact(sent, candidate)
            projections.append((sent, candidate))
            status = _finish(stop, recovery, candidate, finish, end)
            if archive is not None:
                require(evidence["terminal_ctx"]["checked_at"] * NS <= finish["at"][0])
            seal = terminal._canonical(dict(candidate=candidate, finish=finish, status=status))
            opening = call(install.opening, actual, seal)
            require(type(opening) is bytes and len(opening) == 32)
            require(terminal._sha(opening) == doc["opening_sha256"])
            return interlock.Clearance(actual.digest, admission.boot, proof, seal, *finish["at"], opening)

        interlock.resolve(root, release.digest, verify)
        return status
    except (Exception, SystemExit):
        return "HOLD"
