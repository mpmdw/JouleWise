"""One T17 S0 local admission, under the enrolled service mutex (contract v3).

Import only. The trusted installation supplies authenticated, synchronous
observations. There is no host reader, setup, job or recovery command here.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
import json
import os
import re
import types
from uuid import UUID

from scripts import quiet_interlock as q
from scripts import t17_census as census, t17_identity, t17_launch as launch, t17_owner as owner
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

_MISSING = object()
_PLAIN_CALLABLES = (
    types.FunctionType,
    types.MethodType,
    types.BuiltinFunctionType,  # Also BuiltinMethodType.
)
_DICT_DESCRIPTORS = (
    types.GetSetDescriptorType,
    types.MemberDescriptorType,
)
_ZERO64 = "0" * 64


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


def _no_zero_digest(value):
    """Reject all-zero 64-hex placeholder digests anywhere in a validated tree."""
    if type(value) is dict:
        for key, child in value.items():
            require(key != _ZERO64)
            _no_zero_digest(child)
    elif type(value) in (list, tuple):
        for child in value:
            _no_zero_digest(child)
    else:
        require(value != _ZERO64)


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


def _reservation_values(held):
    """Extract exact plain-typed Reservation and Admission scalars and reject extra attrs."""
    require(type(held) is q.Reservation)
    _plain_keys(vars(held), ("admission", "owner_pid", "digest"))
    adm = held.admission
    require(type(adm) is q.Admission)
    _plain_keys(vars(adm), ("boot", "evidence_sha256", "wall_ns", "monotonic_ns", "end_ns"))
    adm.check()
    owner._hash(held.digest)
    return (
        held.owner_pid,
        held.digest,
        adm.boot,
        adm.evidence_sha256,
        adm.wall_ns,
        adm.monotonic_ns,
        adm.end_ns,
    )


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
    require(doc["earliest_setup"] + doc["setup_s"] < doc["allowed_t0"][1])
    _boot(doc["boot"])
    _exact(end_ns, doc["reserved_end"] * NS)
    return doc, orig


def _enrollment(doc, release_digest, prefix):
    rel = owner._hash(release_digest)
    pref = owner._hash(prefix)
    require(len(set(pref)) > 1 and pref not in (
        terminal._sha(b""), terminal._sha(bytes(32)), rel, doc["opening_sha256"],
    ))
    return dict(custody=doc["paths"]["custody"], release_sha256=rel,
                opening_sha256=doc["opening_sha256"], prefix_sha256=pref)


def _positive_main(main):
    return main.encode("ascii") + b"\trefs/heads/main\n"


def _bound_digests(doc, orig_release, authority, enrolled):
    """Keep the independent provision distinct from every earlier input."""
    used = {
        terminal._sha(b""), terminal._sha(bytes(32)),
        terminal._sha(_positive_main(orig_release[0])), orig_release[1],
        authority["state_sha256"], authority["current_sha256"],
        doc["opening_sha256"], doc["sampler_sha256"],
        *doc["reviewed"].values(), *doc["protocol"].values(),
    }
    prefix = enrolled["prefix_sha256"]
    require(prefix not in used)
    return used | {prefix}


def _check_reservation(held, release_digest, used):
    t17_identity.binding_digests(release_digest, held.digest)
    require(len(set(held.digest)) > 1 and held.digest not in used
            and held.digest != held.admission.evidence_sha256)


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


def _local(doc, orig_release, enrolled, used, begin, completed, live):
    """Verify the local observation and extend the set of consumed evidence digests."""
    terminal._valid_tree(live)
    _no_zero_digest(live)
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
    seen = set(used)
    for value in live["sources"].values():
        owner._hash(value)
        require(len(set(value)) > 1 and value not in seen)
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
    return seen


def _namespaces(cls):
    """Validate keys before even looking up a descriptor or a reader name."""
    require(type(cls) is type)
    result = []
    for base in type.__dict__["__mro__"].__get__(cls):
        require(type(base) is type and base is not type)
        namespace = type.__dict__["__dict__"].__get__(base)
        require(all(type(key) is str for key in namespace))
        result.append(namespace)
    return result


def _lookup(namespaces, name):
    return next((ns[name] for ns in namespaces if name in ns), _MISSING)


def _bind_reader(source, namespaces, inst_dict, name):
    """Resolve supported bindings without running any reader-provided hook."""
    cls_raw = _lookup(namespaces, name)
    if cls_raw is not _MISSING:
        attr_type = _namespaces(type(cls_raw))
        require(_lookup(attr_type, "__set__") is _MISSING
                and _lookup(attr_type, "__delete__") is _MISSING)
    if type(inst_dict) is dict and name in inst_dict:
        raw = inst_dict[name]
        require(any(type(raw) is t for t in _PLAIN_CALLABLES))
        return raw
    require(cls_raw is not _MISSING)
    kind = type(cls_raw)
    if kind is types.FunctionType:
        return types.MethodType(cls_raw, source)
    if kind is staticmethod:
        fn = cls_raw.__func__
        require(any(type(fn) is t for t in _PLAIN_CALLABLES))
        return fn
    if kind is classmethod:
        fn = cls_raw.__func__
        require(type(fn) is types.FunctionType)
        return types.MethodType(fn, type(source))
    require(kind is types.MethodType or kind is types.BuiltinFunctionType)
    return cls_raw


def _callbacks(source):
    """Bind all four readers statically; refuse properties, custom descriptors and proxies."""
    return _methods(source, READERS)


def _methods(source, names):
    """Bind a fixed set of device roles without invoking any source-provided hook."""
    # isinstance would ask the reader for __class__ before admission.
    namespaces = _namespaces(type(source))
    descriptor = _lookup(namespaces, "__dict__")
    inst_dict = None
    if descriptor is not _MISSING:
        require(any(type(descriptor) is t for t in _DICT_DESCRIPTORS))
        require(descriptor.__name__ == "__dict__")
        inst_dict = descriptor.__get__(source, type(source))
        require(type(inst_dict) is dict and all(type(key) is str for key in inst_dict))
    return tuple(_bind_reader(source, namespaces, inst_dict, name) for name in names)


def _retain(value, checks, tx):
    """Consume a private copy. Keep both the original values and their bindings."""
    # The journal's typed snapshot first validates the complete plain tree,
    # including bytes, numeric types and cycles, before copying any input.
    snapshot = q._snapshot_value(value, set())
    bindings = []

    def visit(container):
        entries = container.items() if type(container) is dict else enumerate(container)
        for key, child in entries:
            if type(child) in (list, dict, tuple):
                bindings.append((container, key, child))
                visit(child)

    visit(value)
    owned = deepcopy(value)

    def unchanged():
        require(q._snapshot_value(value, set()) == snapshot)
        require(all(parent[key] is child for parent, key, child in bindings))

    checks.append(unchanged)
    if tx is not None:
        tx.snapshot(value)
    return owned


def _admit(release, source, enrollment, *, installed, tx=None, pid=None, uid=None,
           doc=None, orig_release=None, fns=None):
    if doc is None or orig_release is None:
        doc, orig_release = _static_grant(release)
    _plain_keys(enrollment, ENROLLMENT)
    _exact(enrollment, _enrollment(doc, orig_release[1], enrollment["prefix_sha256"]))
    checks = []
    # The installed path already registered enrollment before spending admit.
    enrollment = _retain(enrollment, checks, None)
    approved_fn, remote_fn, local_fn, seal_fn = _callbacks(source) if fns is None else fns
    _exact(_release_values(release), orig_release)

    def recheck(stage="admit"):
        _exact(_release_values(release), orig_release)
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
    a, state, current, document, begin, prefix = _retain(approved, checks, tx)
    b_wall, b_mono = launch._pair(begin)
    require(b_wall + doc["setup_s"] * NS < doc["allowed_t0"][1] * NS)
    launch._positive(b_mono + orig_release[3] - b_wall)
    checked = grant.verify(a, state, current, document, b_wall // NS)
    require(checked is not None)
    _no_zero_digest(a)
    _exact(_release_values(checked), orig_release)
    _exact(document, orig_release[2])
    expected = _enrollment(doc, orig_release[1], prefix)
    _exact(enrollment, expected)
    used = _bound_digests(doc, orig_release, a, expected)
    verified_seconds = {b_wall // NS}
    recheck()

    refs = _retain(call(remote_fn), checks, tx)
    main = _positive_main(orig_release[0])
    _plain_keys(refs, REMOTE)
    _exact(refs["rc"], 0)
    _exact(refs["out"], main)
    _exact(refs["err"], b"")
    completed = refs["completed"]
    _check_edge(doc, orig_release, a, state, current, document, begin, completed, verified_seconds)
    recheck()

    live = _retain(call(local_fn), checks, tx)
    used = _local(doc, orig_release, expected, used, begin, completed, live)
    _check_edge(doc, orig_release, a, state, current, document, begin, live["at"], verified_seconds)
    if installed:
        _exact(live["actor"][0], pid)
    envelope = dict(schema=SCHEMA, authority=a, begin=begin, remote_sha256=terminal._sha(main),
                    completed=completed, local=live)
    raw = _canonical(envelope)
    recheck()

    sealed = call(seal_fn, raw)
    _exact(sealed, raw)
    recheck()

    result = q.Admission(doc["boot"], terminal._sha(raw), *live["at"], orig_release[3])
    result.check()
    return result, recheck, used


def admit(release, source, enrollment):
    """Check one trusted observation stream. A result is never a reservation."""
    try:
        result, _, _ = _admit(release, source, enrollment, installed=False)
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
        # Static-only binding never executes properties, descriptors or __getattribute__.
        fns = _callbacks(source)
        _exact(_release_values(release), orig_release)
        held = None
        expected_held = None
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
            result, recheck, used = _admit(
                release, source, expected, installed=True, tx=tx,
                pid=pid, uid=uid, doc=doc, orig_release=orig_release, fns=fns,
            )
            recheck("admit")
            expected_adm = asdict(result)
            final_state = tx.spend("reserve", {"owner_pid": pid, "admission": expected_adm})
            recheck("reserve")
            tx.gate()
            require(type(final_state) is q.JournalState and final_state.stage == "reserve"
                    and final_state.stages == ("provision", "admit", "reserve")
                    and final_state.resolved is False)
            published_raw = final_state.raw
            require(type(published_raw) is bytes)
            _exact(tx.state.raw, published_raw)
            published_digest = q._sha(published_raw)
            published_lines = published_raw.splitlines(keepends=True)
            require(len(published_lines) == 3)
            published_rec = terminal._object(published_lines[-1].decode("ascii"))
            _exact(published_rec["kind"], "reserve")
            published_fields = published_rec["fields"]
            _exact(published_fields, {"owner_pid": pid, "admission": expected_adm})
            _exact(final_state.payloads["reserve"], published_fields)
            held = final_state.held
            expected_held = (
                pid, published_digest, result.boot, result.evidence_sha256,
                result.wall_ns, result.monotonic_ns, result.end_ns,
            )
            _exact(_reservation_values(held), expected_held)
            _check_reservation(held, orig_release[1], used)
            _exact(_reservation_values(tx.state.held), expected_held)
        recheck(None)
        _exact(_reservation_values(held), expected_held)
        return held
    except (Exception, SystemExit):
        return None


def _replay_scope(release, held, raw, *, enrollment, state, current):
    """Return only the original scope after verifying the entire admission."""
    require(enrollment is not None and state is not None and current is not None)
    require(type(raw) is bytes and type(state) is bytes and type(current) is bytes)
    doc, orig_release = _static_grant(release)
    checked_doc = owner.admission(release, held)
    require(checked_doc is not None)
    _exact(checked_doc, doc)
    _reservation_values(held)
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
    _no_zero_digest(a)
    _exact(_release_values(checked), orig_release)
    verified_seconds = {b_wall // NS}
    _exact(record["remote_sha256"], terminal._sha(_positive_main(orig_release[0])))
    _check_edge(doc, orig_release, a, state, current, orig_release[2],
                begin, completed, verified_seconds)
    used = _bound_digests(doc, orig_release, a, expected)
    used = _local(doc, orig_release, expected, used, begin, completed, live)
    _check_reservation(held, orig_release[1], used)
    _check_edge(doc, orig_release, a, state, current, orig_release[2],
                begin, live["at"], verified_seconds)
    _exact(live["at"], [adm.wall_ns, adm.monotonic_ns])
    _exact(live["actor"][0], held.owner_pid)
    return dict(attempt=doc["attempt"], uid=doc["uid"], boot=doc["boot"],
                owner_pid=held.owner_pid, owner_birth_us=live["actor"][1],
                release_sha256=orig_release[1], reservation_sha256=held.digest,
                admission_sha256=adm.evidence_sha256, session=live["session"],
                control_id=live["control_id"])


def matches(release, held, raw, scope, *, enrollment=None, state=None, current=None):
    """Reconstruct the required dispatch scope from sealed private admission."""
    try:
        expected = _replay_scope(release, held, raw, enrollment=enrollment, state=state, current=current)
        _exact(scope, expected)
        return True
    except (Exception, SystemExit):
        return False
