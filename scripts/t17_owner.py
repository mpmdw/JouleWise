"""Single-use T17 S0 dispatch and replay, with no command-line interface.

The verified installation alone may collect current evidence and invoke the
launcher. All three callbacks are synchronous and trusted. Neither a receipt
nor this module provides an independent authority for physical action.
"""

from __future__ import annotations

from dataclasses import asdict
from fractions import Fraction
import os
from pathlib import Path
import re

from scripts import quiet_interlock as q
from scripts import t17_census as census, t17_launch as launch, t17_release as grant
from scripts import t17_storage as storage, t17_terminal as terminal
from scripts.t17_terminal import digest, exact, integer, keys, require

NS = launch.NS
_ORDER = ("provision", "admit", "reserve", "evaluate", "dispatch", "recover")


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
        require(storage._uuid(adm.boot) == storage._uuid(doc["boot"]) and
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
    require(value != "0" * 64)
    return ["scalar", value]


def _source(value, *other):
    """Reject placeholders and visible role collisions before the next effect."""
    require(len(set(digest(value))) > 1)
    require(value not in (terminal._sha(b""), terminal._sha(bytes(32)), *other))
    return value


def _evaluation(release, held, preflight):
    _source(preflight, release.digest, held.digest, held.admission.evidence_sha256)
    return dict(main=release.main, release_sha256=release.digest,
                admission_sha256=held.admission.evidence_sha256, reservation_sha256=held.digest,
                owner_pid=held.owner_pid, preflight_sha256=_hash(preflight))


def _binding(actual, expected):
    # Preserve the spelling in each signed projection.
    require(storage._uuid(actual["boot"]) == storage._uuid(expected["boot"]))
    exact(actual, dict(expected, boot=actual["boot"]))


def _empty(record):
    exact(record["vetoes"], [])
    exact(record["failures"], [])
    _hash(record["source_sha256"])


def _prepare(release, held, preflight, data, evaluation_sha256):
    projection = terminal._canonical(_typed(data))
    keys(data, ("scope", "preflight_sha256", "source_sha256", "ctx", "preparation",
                "storage_ctx", "original", "pre", "vetoes", "failures"))
    _empty(data)
    _source(data["source_sha256"], held.admission.evidence_sha256,
            release.digest, held.digest, preflight, evaluation_sha256)
    exact(data["preflight_sha256"], preflight)
    ctx, prep, disk, pre = data["ctx"], data["preparation"], data["storage_ctx"], data["pre"]
    require(bound(release, held, ctx))
    argv = launch.prepared(ctx, prep)
    require(argv is not None and storage.prepared(disk, data["original"], pre) is True)
    scope = data["scope"]
    binding = {k: ctx[k] for k in terminal.BINDINGS}
    _binding(scope, dict(binding, owner_pid=held.owner_pid, owner_birth_us=ctx["owner_birth_us"],
                         uid=ctx["uid"], session=launch._positive(scope["session"]),
                         control_id=disk["bound"]["control_id"],
                         admission_sha256=held.admission.evidence_sha256))
    _binding(disk["bound"], dict(binding, control_id=scope["control_id"]))
    exact(disk["reserved_ns"], held.admission.monotonic_ns)
    start = prep["census"][0]["start"]
    exact(pre["preflight_begin_ns"], prep["begin"][1])
    exact(pre["census_begin_ns"], start[1])
    for key, first in zip(("epoch_s", "monotonic_s"), start, strict=True):
        require(Fraction(str(prep["network_off"][key])) * NS + 600 * NS <= first)
    intent = dict(evaluation_sha256=evaluation_sha256, evidence_sha256=projection,
                  argv_sha256=terminal._canonical(_typed(list(argv))))
    return intent, argv


def _confirm(data, final, intent_sha256, argv):
    _typed(final)
    keys(final, ("scope", "at", "source_sha256", "census_ctx", "census",
                 "intent_sha256", "failures", "vetoes"))
    _empty(final)
    scope = data["scope"]
    _source(final["source_sha256"], data["source_sha256"], data["preflight_sha256"],
            scope["admission_sha256"], scope["release_sha256"], scope["reservation_sha256"],
            intent_sha256)
    exact(final["scope"], scope)
    exact(final["intent_sha256"], intent_sha256)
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


def _enrollment(state, doc, release, held):
    require(type(state) is q.JournalState and state.resolved is False)
    exact(state.release, release.digest)
    exact(state.commitment, doc["opening_sha256"])
    require(type(state.held) is q.Reservation and type(state.held.admission) is q.Admission)
    exact(asdict(state.held), asdict(held))
    if "evaluate" in state.stages:
        # The release digest alone does not pin the evaluated revision.
        evaluation = state.payloads["evaluate"]
        exact(evaluation, _evaluation(release, held, evaluation["preflight_sha256"]))


def _lines(state, doc, release, held):
    """Rebind the externally inspected journal, including the complete previous prefixes."""
    _enrollment(state, doc, release, held)
    require(type(state.stage) is str and state.stage in ("dispatch", "recover"))
    order = _ORDER if state.stage == "recover" else _ORDER[:-1]
    exact(state.stages, order)
    payloads = state.payloads
    keys(payloads, order)
    keys(payloads["provision"], ("root", "device", "directory", "files", "uid",
                                 "release", "opening_sha256"))
    exact(payloads["provision"]["release"], release.digest)
    exact(payloads["provision"]["opening_sha256"], state.commitment)
    exact(payloads["provision"]["root"], doc["paths"]["custody"])
    exact(payloads["provision"]["uid"], doc["uid"])
    exact(payloads["admit"], dict(owner_pid=held.owner_pid))
    exact(payloads["reserve"], dict(owner_pid=held.owner_pid, admission=asdict(held.admission)))
    prefix, lines, digests = b"", {}, {}
    for kind in order:
        line = q._line(kind, prefix, payloads[kind])
        lines[kind] = line
        digests[kind] = terminal._sha(line)
        prefix += line
        if kind == "reserve":
            exact(terminal._sha(prefix), held.digest)
    exact(prefix, state.raw)
    exact(digests, dict(state.digests))
    if state.stage == "recover":
        q._validate_stage("recover", payloads["recover"], stages=order[:-1],
                          digests=digests, payloads=payloads, release=release.digest,
                          commitment=state.commitment, held=held)
    return lines, payloads


def dispatched(release, held, ctx, dispatch, evidence, *, state):
    """Check the exact two lines and confirmation against independent custody, without I/O."""
    try:
        doc = admission(release, held)
        require(doc is not None)
        lines, payloads = _lines(state, doc, release, held)
        keys(evidence, ("evaluation", "intent", "data", "final"))
        data, final = evidence["data"], evidence["final"]
        exact(data["ctx"], ctx)
        exact(final["at"], dispatch)
        exact(evidence["evaluation"], lines["evaluate"])
        exact(evidence["intent"], lines["dispatch"])
        preflight = data["preflight_sha256"]
        exact(payloads["evaluate"], _evaluation(release, held, preflight))
        intent, argv = _prepare(release, held, preflight, data, state.digests["evaluate"])
        exact(payloads["dispatch"], intent)
        _confirm(data, final, state.digests["dispatch"], argv)
        return True
    except Exception:
        return False


def _authority(release, held):
    """Capture scalar authority before acquiring any lock or reading adapter roles."""
    require(type(release) is grant.Release and type(held) is q.Reservation)
    adm = held.admission
    require(type(adm) is q.Admission)
    keys(vars(held), ("admission", "owner_pid", "digest"))
    keys(vars(adm), ("boot", "evidence_sha256", "wall_ns", "monotonic_ns", "end_ns"))
    return (release.main, release.digest, release.document, release.reserved_end_ns,
            held.digest, held.owner_pid, adm.boot, adm.evidence_sha256,
            adm.wall_ns, adm.monotonic_ns, adm.end_ns)


def _bound_call(tx, release, held, original, pid):
    """Check the entry actor and authority inside each transaction gate."""
    def unchanged():
        exact(os.getpid(), pid)
        exact(_authority(release, held), original)

    unchanged()
    tx.snapshot(original)

    def call(action, *args):
        def checked():
            unchanged()
            result = action(*args)
            unchanged()
            return result

        result = tx.call(checked)
        unchanged()
        return result

    return call


def _roles(call, install, *names):
    """Resolve each required role under its own gate, before using any of them."""
    roles = []
    for name in names:
        role = call(getattr, install, name)
        require(callable(role))
        roles.append(role)
    return roles


def _retained_input(retained):
    """Bind plain original data before lock acquisition, including nested fields."""
    require(type(retained) is dict)
    return q._snapshot_value(retained, set())


def _original_scope(tx, release, held, doc, retained, original):
    # Intake itself uses the owner grant checks. Defer this import until both
    # modules are initialized. No live admission or discovery is repeated.
    from scripts import t17_intake as intake

    tx.snapshot(retained)
    require(_retained_input(retained) == original)
    keys(retained, ("admission", "state", "current", "enrollment"))
    state = tx.state
    provision = state.payloads["provision"]
    exact(provision["uid"], doc["uid"])
    expected = dict(custody=provision["root"], release_sha256=provision["release"],
                    opening_sha256=provision["opening_sha256"], prefix_sha256=state.digests["provision"])
    exact(retained["enrollment"], expected)
    scope = intake._replay_scope(release, held, retained["admission"], enrollment=expected,
                                 state=retained["state"], current=retained["current"])
    tx.gate()
    return scope


def dispatch_once(release, held, preflight_sha256, install, *, retained=None):
    """One evaluation, then at most one send. Neither result authorizes retry."""
    result = "HOLD"
    try:
        entry = _retained_input(retained)
        doc = admission(release, held)
        require(doc is not None)
        evaluation = _evaluation(release, held, preflight_sha256)
        original = _authority(release, held)
        root = Path(doc["paths"]["custody"])
        with q.open_tx(root, expected_release=release.digest,
                       expected_commitment=doc["opening_sha256"], expected_uid=doc["uid"]) as tx:
            state = tx.state
            _enrollment(state, doc, release, held)
            require(state.stage == "reserve" and os.getpid() == held.owner_pid)
            call = _bound_call(tx, release, held, original, held.owner_pid)
            scope = _original_scope(tx, release, held, doc, retained, entry)
            evaluate, confirm, send = _roles(call, install, "evaluate", "confirm", "send")

            def unchanged():
                exact(_authority(release, held), original)
                require(admission(release, held) == doc)

            unchanged()
            state = tx.spend("evaluate", evaluation)
            data = call(evaluate, held, preflight_sha256)
            tx.snapshot(data)
            unchanged()
            intent, argv = _prepare(release, held, preflight_sha256, data, state.digests["evaluate"])
            _binding(data["scope"], scope)
            unchanged()
            state = tx.spend("dispatch", intent)
            digest = state.digests["dispatch"]
            final = call(confirm, held, digest)
            tx.snapshot(final)
            unchanged()
            _confirm(data, final, digest, argv)

            def cross():
                nonlocal result
                result = "ATTEMPTED"
                send(held, argv, digest)

            call(cross)
    except BaseException:
        # A failed post-send gate or a lost reply cannot unspend intent.
        pass
    return result
