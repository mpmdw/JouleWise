"""One T17 S0 local admission, under the enrolled service mutex (contract v2).

Import only. The trusted installation supplies authenticated, synchronous
observations. There is no host reader, setup, job or recovery command here.
"""

from __future__ import annotations

from dataclasses import asdict
from inspect import getattr_static
import json
import os
import re
from uuid import UUID

from scripts import quiet_interlock as q
from scripts import t17_census as census, t17_launch as launch, t17_owner as owner
from scripts import t17_release as grant, t17_terminal as terminal
from scripts.magistrate_watchdog import PRODUCTION_CUSTODY
from scripts.t17_terminal import integer, keys, require

SCHEMA = "joulewise.t17.s0.a1.admission.v2"
SOURCES = ("installation", "clock", "host", "operator", "stops", "census", "exclusion")
LIVE = ("at", "boot", "uid", "session", "actor", "control_id", "control_commit", "reviewed",
        "enrollment", "census_ctx", "census", "vetoes", "failures", "sources")
ENVELOPE = ("schema", "authority", "begin", "remote_sha256", "completed", "local")
ENROLLMENT = ("custody", "release_sha256", "opening_sha256", "prefix_sha256")
REMOTE = ("rc", "out", "err", "completed")
READERS = ("approved", "remote", "local", "seal")
NS = launch.NS


def _plain_keys(mapping, names):
    require(type(mapping) is dict and all(type(key) is str for key in mapping))
    keys(mapping, names)


def _exact(actual, expected):
    """Exact built-in type and value equality, including plain dict keys."""
    require(type(actual) is type(expected))
    if type(expected) is dict:
        _plain_keys(actual, expected)
        for key, value in expected.items():
            _exact(actual[key], value)
    elif type(expected) in (list, tuple):
        for left, right in zip(actual, expected, strict=True):
            _exact(left, right)
    else:
        require(actual == expected)


def _canonical(value):
    terminal._valid_tree(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def _oid(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{40}", value) and int(value, 16))
    return value


def _boot(value):
    require(type(value) is str)
    parsed = UUID(value)
    canonical = str(parsed)
    require(parsed.int != 0 and value in (canonical, canonical.upper()))
    return parsed


def _release_values(release):
    require(type(release) is grant.Release)
    main = _oid(release.main)
    dig = owner._hash(release.digest)
    document = release.document
    require(type(document) is bytes and terminal._sha(document) == dig)
    end_ns = launch._positive(release.reserved_end_ns)
    return (main, dig, document, end_ns)


def _static_grant(release):
    """Validate Release and static grant invariants before any custody open or read."""
    orig = _release_values(release)
    main, dig, document, end_ns = orig
    doc = terminal._object(document.decode("utf-8"))
    control = _oid(doc["control_commit"])
    require(main != control and integer(doc["release_item"]) > 813)
    authority = dict(controller=control, release_sha256=dig, reviewed=doc["reviewed"],
                     release_item=doc["release_item"], opening_sha256=doc["opening_sha256"])
    grant._grant(authority, document, integer(doc["earliest_setup"]))
    _boot(doc["boot"])
    _exact(end_ns, doc["reserved_end"] * NS)
    return doc, orig


def _enrollment(doc, release_digest, prefix):
    return dict(custody=doc["paths"]["custody"], release_sha256=owner._hash(release_digest),
                opening_sha256=doc["opening_sha256"], prefix_sha256=owner._hash(prefix))


def _positive_main(main):
    return main.encode("ascii") + b"\trefs/heads/main\n"


def _check_edge(doc, orig_release, a, state, current, document, begin, stamp, verified_seconds):
    """Check one post-begin observation against setup budget, monotonic end and full grant."""
    wall, mono = launch._pair(stamp)
    deltas = launch._since(stamp, begin)
    latest = launch._positive(begin[0] + max(deltas))
    require(latest + doc["setup_s"] * NS <= doc["allowed_t0"][1] * NS)
    launch._positive(mono + orig_release[3] - wall)
    for sec in (wall // NS, latest // NS):
        if sec not in verified_seconds:
            checked = grant.verify(a, state, current, document, sec)
            require(checked is not None)
            _exact(_release_values(checked), orig_release)
            verified_seconds.add(sec)
    return deltas, latest


def _local(doc, orig_release, enrolled, a, begin, completed, live):
    terminal._valid_tree(live)
    _plain_keys(live, LIVE)
    _exact(live["enrollment"], enrolled)
    _exact(live["reviewed"], doc["reviewed"])
    _exact(live["control_commit"], doc["control_commit"])
    _exact(live["boot"], doc["boot"])
    _exact(live["uid"], doc["uid"])
    _exact(live["vetoes"], [])
    _exact(live["failures"], [])
    control_id = live["control_id"]
    require(type(control_id) is str)
    control = UUID(control_id)
    require(control.int != 0 and str(control) == control_id and control != _boot(doc["boot"]))

    _plain_keys(live["sources"], SOURCES)
    forbidden = {
        terminal._sha(b""),
        terminal._sha(bytes(32)),
        orig_release[1],
        a["state_sha256"],
        a["current_sha256"],
        enrolled["prefix_sha256"],
        doc["opening_sha256"],
        doc["sampler_sha256"],
        *doc["reviewed"].values(),
        *doc["protocol"].values(),
    }
    seen = set()
    for value in live["sources"].values():
        owner._hash(value)
        require(len(set(value)) > 1 and value not in forbidden and value not in seen)
        seen.add(value)

    at = live["at"]
    launch._since(at, completed)
    elapsed = launch._since(at, begin)
    require(min(elapsed) > 0)

    policy = live["census_ctx"]
    require(census.clean(policy, live["census"]) is True)
    _exact(policy["scope"], dict(attempt=doc["attempt"], stage="admission",
                                 boot=doc["boot"].lower(), uid=doc["uid"],
                                 session=launch._positive(live["session"]),
                                 release_sha256=orig_release[1], reservation_sha256=None))
    require(type(live["actor"]) is list and len(live["actor"]) == 2)
    _exact(policy["chain"][0], live["actor"])
    pid, birth = live["actor"]
    require(1 < integer(pid) < 2**31 and 0 < integer(birth) * 1000 <= begin[0])
    low, high = launch._pair(policy["bounds_ns"])
    require(completed[1] <= low < high <= at[1])


def _callbacks(source):
    fns = tuple(getattr(source, name, None) for name in READERS)
    require(all(map(callable, fns)))
    return fns


def _admit(release, source, enrollment, *, installed, tx=None, pid=None, uid=None,
           doc=None, orig_release=None):
    if doc is None or orig_release is None:
        doc, orig_release = _static_grant(release)
    enrolled = _canonical(enrollment)
    _plain_keys(enrollment, ENROLLMENT)
    _exact(enrollment, _enrollment(doc, orig_release[1], enrollment["prefix_sha256"]))
    approved_fn, remote_fn, local_fn, seal_fn = _callbacks(source)
    _exact(_release_values(release), orig_release)

    checks = []

    def recheck(stage="admit"):
        _exact(_release_values(release), orig_release)
        require(_canonical(enrollment) == enrolled)
        if installed:
            _exact(os.getpid(), pid)
            _exact(os.geteuid(), uid)
            if tx is not None and stage is not None:
                st = tx.state
                _exact(st.stage, stage)
                _exact(st.payloads["admit"], {"owner_pid": pid})
        for check in checks:
            check()

    def call(fn, *args):
        if tx is None:
            recheck()
            value = fn(*args)
            recheck()
            return value

        def guarded():
            recheck()
            value = fn(*args)
            recheck()
            return value

        return tx.call(guarded)

    approved = call(approved_fn)
    require(type(approved) is tuple and len(approved) == 6)
    a, state, current, document, begin, prefix = approved
    b_wall, b_mono = launch._pair(begin)
    require(b_wall + doc["setup_s"] * NS < doc["allowed_t0"][1] * NS)
    launch._positive(b_mono + orig_release[3] - b_wall)
    checked = grant.verify(a, state, current, document, b_wall // NS)
    require(checked is not None)
    _exact(_release_values(checked), orig_release)
    _exact(document, orig_release[2])
    expected = _enrollment(doc, orig_release[1], prefix)
    _exact(enrollment, expected)
    require(_canonical(expected) == enrolled)
    orig_approved = _canonical([a, begin])
    if tx is not None:
        tx.snapshot(a)
        tx.snapshot(begin)
    checks.append(lambda: require(_canonical([a, begin]) == orig_approved))
    verified_seconds = {b_wall // NS}
    recheck()

    refs = call(remote_fn)
    main = _positive_main(orig_release[0])
    _plain_keys(refs, REMOTE)
    _exact(refs["rc"], 0)
    _exact(refs["out"], main)
    _exact(refs["err"], b"")
    completed = refs["completed"]
    _check_edge(doc, orig_release, a, state, current, document, begin, completed, verified_seconds)
    orig_completed = tuple(completed)
    expected_refs = dict(rc=0, out=main, err=b"", completed=list(orig_completed))
    if tx is not None:
        tx.snapshot(refs)
    checks.append(lambda: _exact(refs, expected_refs))
    recheck()

    live = call(local_fn)
    _local(doc, orig_release, expected, a, begin, completed, live)
    _check_edge(doc, orig_release, a, state, current, document, begin, live["at"], verified_seconds)
    if installed:
        _exact(live["actor"][0], pid)
    envelope = dict(schema=SCHEMA, authority=a, begin=begin, remote_sha256=terminal._sha(main),
                    completed=completed, local=live)
    raw = _canonical(envelope)
    if tx is not None:
        tx.snapshot(live)
    checks.append(lambda: require(_canonical(envelope) == raw))
    recheck()

    sealed = call(seal_fn, raw)
    _exact(sealed, raw)
    recheck()

    result = q.Admission(doc["boot"], terminal._sha(raw), *live["at"], orig_release[3])
    result.check()
    return result, recheck


def admit(release, source, enrollment):
    """Check one trusted observation stream. A result is never a reservation."""
    try:
        result, _ = _admit(release, source, enrollment, installed=False)
        return result
    except (Exception, SystemExit):
        return None


def reserve_once(release, source):
    """Spend admission before reading sources. No automatic retry or cleanup."""
    try:
        doc, orig_release = _static_grant(release)
        _exact(doc["paths"]["custody"], str(PRODUCTION_CUSTODY))
        pid = os.getpid()
        uid = os.geteuid()
        require(1 < integer(pid) < 2**31 and integer(uid) == doc["uid"])
        # Static lookup never evaluates a property on a busy or unadmitted path.
        require(all(callable(getattr_static(source, name, None)) for name in READERS))
        _exact(_release_values(release), orig_release)
        held = None
        with q.open_tx(
            PRODUCTION_CUSTODY,
            expected_release=orig_release[1],
            expected_commitment=doc["opening_sha256"],
            expected_uid=doc["uid"],
        ) as tx:
            _exact(_release_values(release), orig_release)
            state = tx.state
            require(state.stage == "provision" and state.stages == ("provision",)
                    and state.held is None and not state.resolved)
            expected = _enrollment(doc, orig_release[1], q._sha(state.raw))
            tx.snapshot(expected)
            tx.spend("admit", {"owner_pid": pid})
            result, recheck = _admit(
                release, source, expected, installed=True, tx=tx,
                pid=pid, uid=uid, doc=doc, orig_release=orig_release,
            )
            recheck("admit")
            final_state = tx.spend("reserve", {"owner_pid": pid, "admission": asdict(result)})
            recheck("reserve")
            tx.gate()
            require(type(final_state) is q.JournalState and type(final_state.held) is q.Reservation)
            require(type(final_state.held.admission) is q.Admission)
            final_state.held.admission.check()
            _exact(final_state.held.owner_pid, pid)
            _exact(final_state.held.digest, q._sha(final_state.raw))
            _exact(asdict(final_state.held.admission), asdict(result))
            _exact(final_state.payloads["reserve"],
                   {"owner_pid": pid, "admission": asdict(result)})
            held = final_state.held
        recheck(None)
        return held
    except (Exception, SystemExit):
        return None


def matches(release, held, raw, scope, *, enrollment=None, state=None, current=None):
    """Reconstruct the required dispatch scope from sealed private admission."""
    try:
        require(enrollment is not None and state is not None and current is not None)
        require(type(raw) is bytes and type(state) is bytes and type(current) is bytes)
        doc, orig_release = _static_grant(release)
        checked_doc = owner.admission(release, held)
        require(checked_doc is not None)
        _exact(checked_doc, doc)
        adm = held.admission
        _exact(adm.boot, doc["boot"])
        _exact(adm.end_ns, orig_release[3])
        _exact(terminal._sha(raw), adm.evidence_sha256)
        record = terminal._object(raw.decode("utf-8"))
        _plain_keys(record, ENVELOPE)
        require(_canonical(record) == raw)
        _exact(record["schema"], SCHEMA)
        a, begin, completed, live = (record["authority"], record["begin"],
                                     record["completed"], record["local"])
        _plain_keys(enrollment, ENROLLMENT)
        expected = _enrollment(doc, orig_release[1], enrollment["prefix_sha256"])
        _exact(enrollment, expected)
        b_wall, b_mono = launch._pair(begin)
        require(b_wall + doc["setup_s"] * NS < doc["allowed_t0"][1] * NS)
        launch._positive(b_mono + orig_release[3] - b_wall)
        checked = grant.verify(a, state, current, orig_release[2], b_wall // NS)
        require(checked is not None)
        _exact(_release_values(checked), orig_release)
        verified_seconds = {b_wall // NS}
        _exact(record["remote_sha256"], terminal._sha(_positive_main(orig_release[0])))
        _check_edge(doc, orig_release, a, state, current, orig_release[2],
                    begin, completed, verified_seconds)
        _local(doc, orig_release, expected, a, begin, completed, live)
        _check_edge(doc, orig_release, a, state, current, orig_release[2],
                    begin, live["at"], verified_seconds)
        _exact(live["at"], [adm.wall_ns, adm.monotonic_ns])
        _exact(live["actor"][0], held.owner_pid)
        _exact(scope, dict(attempt=doc["attempt"], uid=doc["uid"], boot=doc["boot"],
                           owner_pid=held.owner_pid, owner_birth_us=live["actor"][1],
                           release_sha256=orig_release[1], reservation_sha256=held.digest,
                           admission_sha256=adm.evidence_sha256, session=live["session"],
                           control_id=live["control_id"]))
        return True
    except (Exception, SystemExit):
        return False
