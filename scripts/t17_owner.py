"""Single-use T17 S0 dispatch and replay, with no command-line interface.

The verified installation alone may collect current evidence and invoke the
launcher. All three callbacks are synchronous and trusted. Neither a receipt
nor this module provides an independent authority for physical action.
"""

from __future__ import annotations

from contextlib import ExitStack
from fractions import Fraction
import json
import os
from os import geteuid
from pathlib import Path
import re

from scripts import quiet_interlock as q
from scripts import t17_census as census, t17_launch as launch, t17_release as grant
from scripts import t17_storage as storage, t17_terminal as terminal
from scripts.t17_terminal import digest, exact, integer, keys, require

NS = launch.NS
EVALUATION, INTENT = "t17-s0-a1.evaluate", "t17-s0-a1.intent"


def _hash(value):
    require(int(digest(value), 16))
    return value


def admission(release, held):
    """Replay immutable admission constraints, even at a later close."""
    try:
        require(type(release) is grant.Release and type(held) is q.Reservation)
        adm = held.admission
        require(type(adm) is q.Admission and 1 < integer(held.owner_pid) < 2**31)
        adm.check()
        _hash(adm.evidence_sha256)
        _hash(held.digest)
        raw = release.document
        require(type(raw) is bytes and terminal._sha(raw) == _hash(release.digest))
        doc = terminal._object(raw.decode("utf-8"))
        control = doc["control_commit"]
        for revision in (release.main, control):
            require(type(revision) is str and re.fullmatch("[0-9a-f]{40}", revision) and int(revision, 16))
        require(release.main != control and integer(doc["release_item"]) > 813)
        keys(doc["reviewed"], grant.REVIEWED)
        for value in doc["reviewed"].values():
            _hash(value)
        require(_hash(doc["opening_sha256"]) not in
                (*doc["reviewed"].values(), terminal._sha(b""), terminal._sha(bytes(32))))
        a = dict(controller=control, release_sha256=release.digest, reviewed=doc["reviewed"],
                 release_item=doc["release_item"], opening_sha256=doc["opening_sha256"])
        grant._grant(a, raw, adm.wall_ns // NS)
        require(adm.boot == doc["boot"] and
                integer(release.reserved_end_ns) == adm.end_ns == doc["reserved_end"] * NS)
        require(adm.wall_ns + doc["setup_s"] * NS <= doc["allowed_t0"][1] * NS)
        launch._positive(adm.monotonic_ns + adm.end_ns - adm.wall_ns)
        return doc
    except Exception:
        return None


def bound(release, held, ctx):
    """Compare every launch field to the authenticated grant or its permitted range."""
    try:
        doc = admission(release, held)
        require(doc is not None)
        adm = held.admission
        shared = {k: doc[k] for k in launch.CONTEXT if k in doc}
        begin = [adm.wall_ns, adm.monotonic_ns]
        end = [adm.end_ns, adm.monotonic_ns + adm.end_ns - adm.wall_ns]
        exact(ctx, dict(shared, **doc["paths"], reservation_begin=begin, reservation_end=end,
                        release_sha256=release.digest, reservation_sha256=held.digest,
                        owner_pid=held.owner_pid, owner_birth_us=ctx["owner_birth_us"],
                        t0=ctx["t0"], armed_at=ctx["armed_at"]))
        require(integer(ctx["t0"]) * NS >= adm.wall_ns + doc["setup_s"] * NS)
        # Reuse the launch range checks at the earliest possible dispatch.
        wall = integer(ctx["armed_at"]) * NS
        launch._scope(ctx, dict(scope={k: ctx[k] for k in launch.SCOPE},
                                dispatch=[wall, adm.monotonic_ns + wall - adm.wall_ns]))
        return True
    except Exception:
        return False


def _typed(value):
    """Injective type tags, including binary planner receipts, before canonical hashing."""
    if type(value) is bytes:
        return ["bytes", len(value), terminal._sha(value)]
    if type(value) is dict:
        require(all(type(key) is str and key.encode("utf-8") for key in value))
        return ["object", [[k, _typed(value[k])] for k in sorted(value)]]
    if type(value) is list:
        return ["array", [_typed(v) for v in value]]
    terminal._valid_tree(value)
    return ["scalar", value]


def _record(kind, **fields):
    data = dict(schema="joulewise.t17.s0.a1." + kind + ".v1", **fields)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"


def _evaluation(release, held, preflight):
    return _record("evaluate", main=release.main, release_sha256=release.digest,
                   admission_sha256=held.admission.evidence_sha256, reservation_sha256=held.digest,
                   owner_pid=held.owner_pid, preflight_sha256=_hash(preflight))


def _empty(record):
    exact(record["vetoes"], [])
    exact(record["failures"], [])
    _hash(record["source_sha256"])


def _prepare(release, held, preflight, data):
    projection = terminal._canonical(_typed(data))
    keys(data, ("scope", "preflight_sha256", "source_sha256", "ctx", "preparation",
                "storage_ctx", "original", "pre", "vetoes", "failures"))
    _empty(data)
    exact(data["preflight_sha256"], preflight)
    ctx, prep, disk, pre = data["ctx"], data["preparation"], data["storage_ctx"], data["pre"]
    require(bound(release, held, ctx))
    argv = launch.prepared(ctx, prep)
    require(argv is not None and storage.prepared(disk, data["original"], pre) is True)
    scope = data["scope"]
    binding = {k: ctx[k] for k in terminal.BINDINGS}
    exact(scope, dict(binding, owner_pid=held.owner_pid, owner_birth_us=ctx["owner_birth_us"],
                      uid=ctx["uid"], session=launch._positive(scope["session"]),
                      control_id=disk["bound"]["control_id"],
                      admission_sha256=held.admission.evidence_sha256))
    exact(disk["bound"], dict(binding, control_id=scope["control_id"]))
    exact(disk["reserved_ns"], held.admission.monotonic_ns)
    start = prep["census"][0]["start"]
    exact(pre["preflight_begin_ns"], prep["begin"][1])
    exact(pre["census_begin_ns"], start[1])
    for key, first in zip(("epoch_s", "monotonic_s"), start, strict=True):
        require(Fraction(str(prep["network_off"][key])) * NS + 600 * NS <= first)
    ev = _evaluation(release, held, preflight)
    intent = _record("intent", evaluation_sha256=terminal._sha(ev), evidence_sha256=projection,
                     argv_sha256=terminal._canonical(_typed(list(argv))))
    return ev, intent, argv


def _confirm(data, final, intent, argv):
    _typed(final)
    keys(final, ("scope", "at", "source_sha256", "census_ctx", "census",
                 "intent_sha256", "failures", "vetoes"))
    _empty(final)
    scope = data["scope"]
    exact(final["scope"], scope)
    exact(final["intent_sha256"], terminal._sha(intent))
    ctx, prep, stamp = data["ctx"], data["preparation"], final["at"]
    require(min(launch._since(stamp, prep["dispatch"])) > 0)
    policy = final["census_ctx"]
    require(census.clean(policy, final["census"]) is True)
    identity = {k: scope[k] for k in (*terminal.BINDINGS, "uid", "session")}
    identity.update(stage="dispatch", boot=scope["boot"].lower())
    exact(policy["scope"], identity)
    exact(policy["chain"][0], [ctx["owner_pid"], ctx["owner_birth_us"]])
    low, high = policy["bounds_ns"]
    require(prep["dispatch"][1] <= low < high <= stamp[1])
    exact(launch.prepared(ctx, dict(prep, dispatch=stamp)), argv)


def dispatched(release, held, ctx, dispatch, evidence):
    """Reconstruct the two records and verify the final handoff gates without I/O."""
    try:
        keys(evidence, ("evaluation", "intent", "data", "final"))
        data, final = evidence["data"], evidence["final"]
        exact(data["ctx"], ctx)
        exact(final["at"], dispatch)
        ev, intent, argv = _prepare(release, held, data["preflight_sha256"], data)
        exact(evidence["evaluation"], ev)
        exact(evidence["intent"], intent)
        _confirm(data, final, intent, argv)
        return True
    except Exception:
        return False


def _enrolled(store, doc, release, held):
    require(geteuid() == doc["uid"] and os.getpid() == held.owner_pid)
    state = store.inspect()
    require(state.release == release.digest and state.commitment == doc["opening_sha256"]
            and not state.resolved and state.held == held)


def _readback(store, fd, name, raw):
    disk = os.fstat(store.directory).st_dev
    for _ in range(2):
        info = os.fstat(fd)
        q._regular(info, disk)
        require(info.st_size == len(raw))
        path = os.stat(name, dir_fd=store.directory, follow_symlinks=False)
        require(os.path.samestat(info, path))
        require(os.pread(fd, len(raw) + 1, 0) == raw)


def _publish(files, store, name, raw):
    fd = q._open(files, name, os.O_RDWR | os.O_CREAT | os.O_EXCL, store.directory)
    q._regular(os.fstat(fd), os.fstat(store.directory).st_dev)
    require(os.write(fd, raw) == len(raw))
    os.fsync(store.directory)
    q._sync_data(fd)
    _readback(store, fd, name, raw)
    return fd


def dispatch_once(release, held, preflight_sha256, install):
    """One transaction. No return value authorizes retry or reopening the service."""
    result = "HOLD"
    try:
        doc = admission(release, held)
        require(doc is not None)
        ev = _evaluation(release, held, preflight_sha256)
        root = Path(doc["paths"]["custody"])
        with q._locked(root, write=True) as store, ExitStack() as files:
            _enrolled(store, doc, release, held)
            try:
                os.stat(INTENT, dir_fd=store.directory, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                return result
            first = _publish(files, store, EVALUATION, ev)
            _enrolled(store, doc, release, held)
            data = install.evaluate(held, preflight_sha256)
            original = _prepare(release, held, preflight_sha256, data)
            saved, intent, argv = original
            exact(saved, ev)
            _enrolled(store, doc, release, held)
            _readback(store, first, EVALUATION, ev)
            second = _publish(files, store, INTENT, intent)
            sha = terminal._sha(intent)
            final = install.confirm(held, sha)
            exact(_prepare(release, held, preflight_sha256, data), original)
            _confirm(data, final, intent, argv)
            _readback(store, first, EVALUATION, ev)
            _readback(store, second, INTENT, intent)
            _enrolled(store, doc, release, held)
            send = install.send
            result = "ATTEMPTED"
            send(held, argv, sha)
    except (Exception, SystemExit):
        pass
    return result
