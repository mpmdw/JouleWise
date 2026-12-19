"""One T17 S0 local admission, under the enrolled service mutex.

Import only. The trusted installation supplies authenticated, synchronous
observations. There is no host reader, setup, job or recovery command here.
"""

from contextlib import ExitStack
import json
import os
from os import geteuid
from uuid import UUID

from scripts import quiet_interlock as q
from scripts import t17_census as census, t17_launch as launch, t17_owner as owner
from scripts import t17_release as grant, t17_terminal as terminal
from scripts.magistrate_watchdog import PRODUCTION_CUSTODY
from scripts.t17_terminal import exact, integer, keys, require

ATTEMPT = "t17-s0-a1.admit"
SCHEMA = "joulewise.t17.s0.a1.admission.v1"
SOURCES = ("installation", "clock", "host", "operator", "stops", "census", "exclusion")
LIVE = ("at", "boot", "uid", "session", "actor", "control_id", "control_commit", "reviewed",
        "enrollment", "census_ctx", "census", "vetoes", "failures", "sources")
NS = launch.NS


def _canonical(value):
    terminal._valid_tree(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def _enrollment(doc, release, prefix):
    return dict(custody=doc["paths"]["custody"], release_sha256=release.digest,
                opening_sha256=doc["opening_sha256"], prefix_sha256=owner._hash(prefix))


def _positive_main(main):
    return main.encode("ascii") + b"\trefs/heads/main\n"


def _local(doc, release, enrolled, begin, live):
    terminal._valid_tree(live)
    keys(live, LIVE)
    exact(live["enrollment"], enrolled)
    exact(live["reviewed"], doc["reviewed"])
    exact(live["control_commit"], doc["control_commit"])
    exact(live["boot"], doc["boot"])
    exact(live["uid"], doc["uid"])
    exact(live["vetoes"], [])
    exact(live["failures"], [])
    control = UUID(live["control_id"])
    require(control.int and str(control) == live["control_id"])
    keys(live["sources"], SOURCES)
    for value in live["sources"].values():
        owner._hash(value)

    at = live["at"]
    elapsed = launch._since(at, begin)
    require(min(elapsed) > 0)
    require(begin[0] + max(elapsed) + doc["setup_s"] * NS <= doc["allowed_t0"][1] * NS)
    grant._timing(doc, at[0] // NS)
    launch._positive(at[1] + release.reserved_end_ns - at[0])
    policy = live["census_ctx"]
    require(census.clean(policy, live["census"]) is True)
    exact(policy["scope"], dict(attempt=doc["attempt"], stage="admission",
                                boot=doc["boot"].lower(), uid=doc["uid"],
                                session=launch._positive(live["session"]),
                                release_sha256=release.digest, reservation_sha256=None))
    exact(policy["chain"][0], live["actor"])
    pid, birth = live["actor"]
    require(1 < integer(pid) < 2**31 and 0 < integer(birth) * 1000 <= begin[0])
    low, high = policy["bounds_ns"]
    require(begin[1] <= low < high <= at[1])


def _admit(release, source, enrollment, *, installed):
    require(type(release) is grant.Release)
    enrolled = _canonical(enrollment)
    approved = source.approved()
    require(type(approved) is tuple)
    a, state, current, document, begin, prefix = approved
    checked = grant.verify(a, state, current, document, launch._pair(begin)[0] // NS)
    require(checked is not None and checked == release)
    exact(release.reserved_end_ns, checked.reserved_end_ns)
    exact(release.document, document)
    doc = terminal._object(document.decode("utf-8"))
    expected = _enrollment(doc, release, prefix)
    exact(enrollment, expected)
    require(_canonical(expected) == enrolled)
    original = _canonical([a, begin])
    if installed:
        exact(geteuid(), doc["uid"])

    refs = source.remote()
    main = _positive_main(checked.main)

    def unchanged():
        exact(refs, dict(rc=0, out=main, err=b""))
        require(original == _canonical([a, begin]) and enrolled == _canonical(enrollment))
        require(release == checked)

    unchanged()
    live = source.local()
    unchanged()
    _local(doc, checked, expected, begin, live)
    if installed:
        exact(live["actor"][0], os.getpid())
    envelope = dict(schema=SCHEMA, authority=a, remote_sha256=terminal._sha(main),
                    begin=begin, local=live)
    raw = _canonical(envelope)
    exact(source.seal(raw), raw)
    unchanged()
    require(_canonical(envelope) == raw)
    if installed:
        exact(geteuid(), doc["uid"])
        exact(live["actor"][0], os.getpid())
    result = q.Admission(doc["boot"], terminal._sha(raw), *live["at"], checked.reserved_end_ns)
    result.check()
    return result


def admit(release, source, enrollment):
    """Check one trusted observation stream. A result is never a reservation."""
    try:
        return _admit(release, source, enrollment, installed=False)
    except (Exception, SystemExit):
        return None


def _absent(store, name):
    try:
        os.stat(name, dir_fd=store.directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise q.Hold("preexisting dispatch evidence")


def reserve_once(release, source):
    """Spend admission before reading sources. No automatic retry or cleanup."""
    try:
        require(type(release) is grant.Release)
        doc = terminal._object(release.document.decode("utf-8"))
        exact(doc["paths"]["custody"], str(PRODUCTION_CUSTODY))
        exact(terminal._sha(release.document), owner._hash(release.digest))
        with q._locked(PRODUCTION_CUSTODY, write=True) as store, ExitStack() as files:
            first = store.inspect()
            require(first.held is None and not first.resolved)
            exact(first.release, release.digest)
            exact(first.commitment, owner._hash(doc["opening_sha256"]))
            expected = _enrollment(doc, release, q._sha(first.raw))
            pid = os.getpid()
            intent = owner._record("admit", owner_pid=pid, enrollment=expected)
            for name in (owner.EVALUATION, owner.INTENT):
                _absent(store, name)
            fd = owner._publish(files, store, ATTEMPT, intent)

            def check():
                exact(pid, os.getpid())
                exact(store.inspect().raw, first.raw)
                owner._readback(store, fd, ATTEMPT, intent)
                for name in (owner.EVALUATION, owner.INTENT):
                    _absent(store, name)

            def observe():
                check()
                result = _admit(release, source, expected, installed=True)
                check()
                return result

            return q._reserve_locked(store, release.digest, observe)
    except (Exception, SystemExit):
        return None


def matches(release, held, raw, scope):
    """Reconstruct the required dispatch scope from sealed private admission."""
    try:
        doc = owner.admission(release, held)
        require(doc is not None and type(raw) is bytes)
        adm = held.admission
        exact(terminal._sha(raw), adm.evidence_sha256)
        record = terminal._object(raw.decode("utf-8"))
        keys(record, ("schema", "authority", "begin", "remote_sha256", "local"))
        require(_canonical(record) == raw and record["schema"] == SCHEMA)
        a, begin, live = record["authority"], record["begin"], record["local"]
        keys(a, grant.APPROVAL)
        for name in ("state_sha256", "current_sha256"):
            owner._hash(a[name])
        exact(a["main"], release.main)
        exact(a["controller"], doc["control_commit"])
        exact(a["release_sha256"], release.digest)
        grant._grant(a, release.document, launch._pair(begin)[0] // NS)
        exact(record["remote_sha256"], terminal._sha(_positive_main(release.main)))
        expected = _enrollment(doc, release, live["enrollment"]["prefix_sha256"])
        _local(doc, release, expected, begin, live)
        exact(live["at"], [adm.wall_ns, adm.monotonic_ns])
        exact(live["actor"][0], held.owner_pid)
        exact(scope, dict(attempt=doc["attempt"], uid=doc["uid"], boot=doc["boot"],
                          owner_pid=held.owner_pid, owner_birth_us=live["actor"][1],
                          release_sha256=release.digest, reservation_sha256=held.digest,
                          admission_sha256=adm.evidence_sha256, session=live["session"],
                          control_id=live["control_id"]))
        return True
    except (Exception, SystemExit):
        return False
