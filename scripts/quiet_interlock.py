"""T17 S0 service exclusion and mirrored spend journal (contract v2 / service v3).

Each durable prefix has a single meaning. Provisioning, admission, dispatch
and independent recovery/release are separate transactions on the permanent
mutex. This module performs no host action and has no command-line release
interface.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
import fcntl
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sys
from types import MappingProxyType
from typing import Any, TypeVar
import uuid

_LOCK = "watchdog.lock"
_PEER = "quiet-owner.log"
_LAUNCH_MARKER = "magistrate.lock"
_LIMIT = 16384
_STAGES = ("provision", "admit", "reserve", "evaluate", "dispatch", "recover", "resolve")
_LEGACY = ("t17-s0-a1.admit", "t17-s0-a1.evaluate", "t17-s0-a1.intent")
_SCHEMA = "joulewise.quiet_owner.t17_s0_a1.v2"

# Writers use the exact column matching whether this transaction wrote the last stage.
_FRESH_NEXT: dict[str, tuple[str, ...]] = {
    "provision": ("admit",),
    "admit": (),
    "reserve": ("evaluate", "recover"),
    "evaluate": ("recover",),
    "dispatch": ("recover",),
    "recover": ("resolve",),
    "resolve": (),
}
_SAME_TX_NEXT: dict[str, tuple[str, ...]] = {
    "provision": (),
    "admit": ("reserve",),
    "reserve": (),
    "evaluate": ("dispatch",),
    "dispatch": (),
    "recover": (),
    "resolve": (),
}
_SERVICE_ALLOWED = frozenset({"provision", "admit", "resolve"})

_T = TypeVar("_T")


class Hold(RuntimeError):
    """Absent, uncertain, busy or consumed custody. Never retry an arm."""


class Occupied(Hold):
    """Expected busy tick or durable quiet reservation. Leave it undisturbed."""


def _require(ok: bool, reason: str) -> None:
    if not ok:
        raise Hold(reason)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _digest(text: Any) -> str:
    _require(type(text) is str and re.fullmatch("[a-f0-9]{64}", text) is not None
             and int(text, 16) != 0, "invalid digest")
    return text


def _oid(text: Any) -> str:
    _require(type(text) is str and re.fullmatch("[a-f0-9]{40}", text) is not None
             and int(text, 16) != 0, "invalid revision")
    return text


def _positive(*values: Any) -> None:
    _require(all(type(n) is int and 0 < n < 2**63 for n in values), "invalid integer")


def _pid(value: Any) -> int:
    _require(type(value) is int and 1 < value < 2**31, "invalid pid")
    return value


def _uid(value: Any) -> int:
    _require(type(value) is int and 0 <= value < 2**32, "invalid uid")
    return value


def _boot(value: Any) -> str:
    _require(type(value) is str, "invalid boot")
    parsed = uuid.UUID(value)
    canonical = str(parsed)
    _require(parsed.int != 0 and value in (canonical, canonical.upper()), "invalid boot")
    return value


def _exact_keys(mapping: Any, names: tuple[str, ...]) -> dict[str, Any]:
    _require(type(mapping) is dict and all(type(key) is str for key in mapping)
             and mapping.keys() == set(names), "invalid field map")
    return mapping


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    _require(len(result) == len(pairs), "duplicate key")
    return result


def _snapshot_value(value: Any, active: set[int]) -> tuple[Any, ...]:
    """By-value type-preserving snapshot rejecting unsupported types and cycles."""
    if value is None:
        return ("none",)
    kind = type(value)
    if kind is bool:
        return ("bool", value)
    if kind is int:
        return ("int", value)
    if kind is float:
        _require(math.isfinite(value), "non-finite float")
        return ("float", struct.pack("!d", value))
    if kind is str:
        value.encode("utf-8")
        return ("str", value)
    if kind is bytes:
        return ("bytes", value)
    if kind in (list, tuple, dict):
        obj_id = id(value)
        _require(obj_id not in active, "cyclic snapshot value")
        active.add(obj_id)
        try:
            if kind is list:
                return ("list", tuple(_snapshot_value(item, active) for item in value))
            if kind is tuple:
                return ("tuple", tuple(_snapshot_value(item, active) for item in value))
            _require(all(type(key) is str for key in value), "non-string snapshot key")
            items = []
            for key in sorted(value):
                key.encode("utf-8")
                items.append((key, _snapshot_value(value[key], active)))
            return ("dict", tuple(items))
        finally:
            active.remove(obj_id)
    raise Hold("unsupported snapshot value")


@dataclass(frozen=True)
class Admission:
    boot: str
    evidence_sha256: str
    wall_ns: int
    monotonic_ns: int
    end_ns: int

    def check(self) -> None:
        _digest(self.evidence_sha256)
        _boot(self.boot)
        _positive(self.wall_ns, self.monotonic_ns, self.end_ns)
        _require(self.end_ns > self.wall_ns, "stale end")
        _positive(self.monotonic_ns + (self.end_ns - self.wall_ns))


@dataclass(frozen=True)
class Reservation:
    admission: Admission
    owner_pid: int
    digest: str


@dataclass(frozen=True)
class Clearance:
    reservation_sha256: str
    boot: str
    terminal_sha256: str
    recovery_sha256: str
    wall_ns: int
    monotonic_ns: int
    opening: bytes = field(repr=False)

    def check(self, held: Reservation, commitment: str) -> None:
        _require(type(held) is Reservation, "invalid reservation")
        admission = held.admission
        _require(type(self.reservation_sha256) is str and self.reservation_sha256 == held.digest
                 and type(self.boot) is str and self.boot == admission.boot,
                 "wrong reservation or boot")
        _digest(self.terminal_sha256)
        _digest(self.recovery_sha256)
        _positive(self.wall_ns, self.monotonic_ns)
        _require(self.wall_ns >= admission.end_ns and
                 self.monotonic_ns - admission.monotonic_ns >= admission.end_ns - admission.wall_ns,
                 "reserved interval incomplete")
        _require(type(self.opening) is bytes and len(self.opening) == 32 and
                 hmac.compare_digest(_sha(self.opening), commitment), "opening mismatch")


def _encode_close(clearance: Clearance) -> dict[str, Any]:
    return {**asdict(clearance), "opening": clearance.opening.hex()}


@dataclass(frozen=True)
class JournalState:
    """Validated immutable snapshot of the mirrored custody journal."""

    raw: bytes = field(repr=False)
    stages: tuple[str, ...]
    stage: str
    digests: Mapping[str, str]
    _payloads: dict[str, dict[str, Any]] = field(repr=False)
    release: str
    commitment: str
    held: Reservation | None = None
    resolved: bool = False

    @property
    def payloads(self) -> dict[str, dict[str, Any]]:
        return {stage: deepcopy(fields) for stage, fields in self._payloads.items()}


def _line(kind: str, previous: bytes, fields: dict[str, Any]) -> bytes:
    record = {"schema": _SCHEMA, "kind": kind, "previous": _sha(previous), "fields": fields}
    return json.dumps(record, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii") + b"\n"


def _sync_data(fd: int) -> None:
    os.fsync(fd)
    if sys.platform == "darwin":
        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)


def _open(scope: ExitStack, name: str, flags: int, parent: int | None = None) -> int:
    fd = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=parent)
    scope.callback(os.close, fd)
    return fd


def _absent(directory: int, name: str) -> None:
    try:
        os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise Hold("unexpected custody file")


def _directory(scope: ExitStack, root: Path) -> int:
    _require(isinstance(root, Path), "ambiguous root")
    _require(root.is_absolute() and root.anchor == "/" and ".." not in root.parts,
             "ambiguous root")
    _require(bool(root.name), "missing custody directory")
    search = getattr(os, "O_SEARCH", getattr(os, "O_PATH", os.O_RDONLY))
    current = _open(scope, "/", os.O_DIRECTORY | search)
    for part in root.parts[1:-1]:
        current = _open(scope, part, os.O_DIRECTORY | search, current)
    current = _open(scope, root.name, os.O_DIRECTORY | os.O_RDONLY, current)
    return current


def _regular(st: os.stat_result, device: int, mode: int = 0o600) -> None:
    _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.geteuid()
             and st.st_dev == device and stat.S_IMODE(st.st_mode) == mode
             and st.st_size <= _LIMIT, "unsafe custody file")


def _validate_stage(
    kind: str,
    fields: Any,
    *,
    identity: dict[str, Any] | None = None,
    stages: tuple[str, ...] = (),
    digests: Mapping[str, str] = MappingProxyType({}),
    payloads: Mapping[str, dict[str, Any]] = MappingProxyType({}),
    release: str | None = None,
    commitment: str | None = None,
    held: Reservation | None = None,
    actor_pid: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and canonicalize stage fields. Returns (clean_fields, extras)."""
    if kind == "provision":
        raw = _exact_keys(fields, ("root", "device", "directory", "files", "uid",
                                   "release", "opening_sha256"))
        rel = _digest(raw["release"])
        comm = _digest(raw["opening_sha256"])
        _require(identity is not None, "missing store identity")
        clean = {**identity, "release": rel, "opening_sha256": comm}
        _require(raw == clean, "invalid enrollment")
        return clean, {"release": rel, "commitment": comm}

    if kind == "admit":
        raw = _exact_keys(fields, ("owner_pid",))
        owner_pid = _pid(raw["owner_pid"])
        if actor_pid is not None:
            _require(owner_pid == actor_pid, "wrong admission actor")
        return {"owner_pid": owner_pid}, {}

    if kind == "reserve":
        raw = _exact_keys(fields, ("owner_pid", "admission"))
        owner_pid = _pid(raw["owner_pid"])
        _require(owner_pid == payloads["admit"]["owner_pid"], "wrong reservation owner")
        if actor_pid is not None:
            _require(owner_pid == actor_pid, "wrong reservation actor")
        adm_map = _exact_keys(raw["admission"],
                              ("boot", "evidence_sha256", "wall_ns", "monotonic_ns", "end_ns"))
        admission = Admission(adm_map["boot"], adm_map["evidence_sha256"],
                              adm_map["wall_ns"], adm_map["monotonic_ns"], adm_map["end_ns"])
        admission.check()
        return {"owner_pid": owner_pid, "admission": asdict(admission)}, {
            "admission": admission, "owner_pid": owner_pid,
        }

    _require(held is not None and release is not None and commitment is not None,
             "missing reservation")

    if kind == "evaluate":
        raw = _exact_keys(fields, ("main", "release_sha256", "admission_sha256",
                                   "reservation_sha256", "owner_pid", "preflight_sha256"))
        owner_pid = _pid(raw["owner_pid"])
        _require(owner_pid == held.owner_pid, "wrong evaluation owner")
        if actor_pid is not None:
            _require(actor_pid == held.owner_pid, "non-owner evaluation")
        clean = {
            "main": _oid(raw["main"]),
            "release_sha256": _digest(raw["release_sha256"]),
            "admission_sha256": _digest(raw["admission_sha256"]),
            "reservation_sha256": _digest(raw["reservation_sha256"]),
            "owner_pid": owner_pid,
            "preflight_sha256": _digest(raw["preflight_sha256"]),
        }
        _require(clean["release_sha256"] == release
                 and clean["admission_sha256"] == held.admission.evidence_sha256
                 and clean["reservation_sha256"] == held.digest,
                 "evaluation binding mismatch")
        return clean, {}

    if kind == "dispatch":
        raw = _exact_keys(fields, ("evaluation_sha256", "evidence_sha256", "argv_sha256"))
        if actor_pid is not None:
            _require(actor_pid == held.owner_pid, "non-owner dispatch")
        eval_sha = _digest(raw["evaluation_sha256"])
        _require("evaluate" in digests and eval_sha == digests["evaluate"],
                 "dispatch evaluation mismatch")
        clean = {
            "evaluation_sha256": eval_sha,
            "evidence_sha256": _digest(raw["evidence_sha256"]),
            "argv_sha256": _digest(raw["argv_sha256"]),
        }
        return clean, {}

    if kind == "recover":
        raw = _exact_keys(fields, ("verifier_pid", "terminal_sha256", "stop_kind"))
        verifier_pid = _pid(raw["verifier_pid"])
        _require(verifier_pid != held.owner_pid, "owner cannot recover")
        if actor_pid is not None:
            _require(verifier_pid == actor_pid, "wrong recovery verifier")
        stop_kind = raw["stop_kind"]
        _require(type(stop_kind) is str, "invalid stop kind")
        if "dispatch" in stages:
            _require(stop_kind in ("terminal", "undispatched"), "invalid stop kind")
        else:
            _require(stop_kind == "undispatched", "terminal stop without dispatch")
        clean = {
            "verifier_pid": verifier_pid,
            "terminal_sha256": _digest(raw["terminal_sha256"]),
            "stop_kind": stop_kind,
        }
        return clean, {}

    if kind == "resolve":
        raw = _exact_keys(fields, ("reservation_sha256", "boot", "terminal_sha256",
                                   "recovery_sha256", "wall_ns", "monotonic_ns", "opening"))
        if actor_pid is not None:
            _require(actor_pid != held.owner_pid, "owner cannot resolve")
        _require("recover" in payloads, "missing recover stage")
        opening_hex = raw["opening"]
        _require(type(opening_hex) is str
                 and re.fullmatch("[a-f0-9]{64}", opening_hex) is not None,
                 "invalid opening hex")
        opening = bytes.fromhex(opening_hex)
        clearance = Clearance(raw["reservation_sha256"], raw["boot"], raw["terminal_sha256"],
                              raw["recovery_sha256"], raw["wall_ns"], raw["monotonic_ns"],
                              opening)
        clearance.check(held, commitment)
        _require(clearance.terminal_sha256 == payloads["recover"]["terminal_sha256"],
                 "terminal digest mismatch")
        return _encode_close(clearance), {}

    raise Hold("unknown stage")


@dataclass(frozen=True)
class _Store:
    root: Path
    directory: int
    primary: int
    peer: int

    def identity(self) -> dict[str, Any]:
        parent = os.fstat(self.directory)
        _require(parent.st_uid == os.geteuid() and not parent.st_mode & 0o022,
                 "unsafe custody directory")
        with ExitStack() as scope:
            current = _directory(scope, self.root)
            _require(os.path.samestat(parent, os.fstat(current)), "moved root")
        ids = []
        for name, fd in ((_LOCK, self.primary), (_PEER, self.peer)):
            item = os.fstat(fd)
            _regular(item, parent.st_dev)
            path = os.stat(name, dir_fd=self.directory, follow_symlinks=False)
            _require(os.path.samestat(item, path), "replaced file")
            ids.append(item.st_ino)
        _require(ids[0] != ids[1], "aliased mirror")
        return {"root": str(self.root), "device": parent.st_dev, "directory": parent.st_ino,
                "files": ids, "uid": parent.st_uid}

    def read(self) -> bytes:
        self.identity()
        a, b = (os.pread(fd, _LIMIT + 1, 0) for fd in (self.primary, self.peer))
        _require(a == b and len(a) <= _LIMIT and all(
            os.fstat(fd).st_size == len(a) for fd in (self.primary, self.peer)),
            "short read or divergent custody")
        self.identity()
        return a

    def _proof(self, stage: str, prefix: bytes, fd: int) -> bytes:
        return _line("commit", prefix, {"stage": stage, "inode": os.fstat(fd).st_ino})

    def _proofs(self, prefixes: dict[str, bytes], last_stage: str, pending: int | None) -> None:
        device = os.fstat(self.directory).st_dev
        for stage in _STAGES:
            name = f"quiet-{stage}.commit"
            if stage not in prefixes:
                _absent(self.directory, name)
                continue
            staged = pending is not None and stage == last_stage
            mode = 0o600 if staged else 0o400
            with ExitStack() as scope:
                info = os.stat(name, dir_fd=self.directory, follow_symlinks=False)
                _regular(info, device, mode)
                fd = _open(scope, name, os.O_RDONLY, self.directory)
                if staged:
                    _require(os.path.samestat(info, os.fstat(pending)), "moved transition")
                expected = self._proof(stage, prefixes[stage], fd)
                _require(os.pread(fd, _LIMIT + 1, 0) == expected, "bad completion proof")
                for item in (os.fstat(fd),
                             os.stat(name, dir_fd=self.directory, follow_symlinks=False)):
                    _regular(item, device, mode)
                    _require(os.path.samestat(info, item) and item.st_size == len(expected),
                             "changed completion proof")

    def append(
        self,
        previous: bytes,
        stage: str,
        line: bytes,
        *,
        check_actor: Callable[[], None] | None = None,
    ) -> JournalState:
        def verify_actor() -> None:
            if check_actor is not None:
                check_actor()

        _require(stage in _STAGES, "invalid stage")
        verify_actor()
        target = previous + line
        _require(self.read() == previous and len(target) <= _LIMIT, "custody changed")
        verify_actor()
        name = f"quiet-{stage}.commit"
        with ExitStack() as scope:
            proof = _open(scope, name, os.O_RDWR | os.O_CREAT | os.O_EXCL, self.directory)
            verify_actor()
            _regular(os.fstat(proof), os.fstat(self.directory).st_dev)
            os.fsync(self.directory)
            verify_actor()
            for fd in (self.primary, self.peer):
                verify_actor()
                _require(os.write(fd, line) == len(line), "short append")
                _sync_data(fd)
                verify_actor()
            data = self._proof(stage, target, proof)
            _require(os.write(proof, data) == len(data), "short proof")
            _sync_data(proof)
            verify_actor()
            staged = self.inspect(pending=proof)
            verify_actor()
            _require(staged.raw == target and staged.stage == stage and self.read() == target,
                     "lost append")
            # A readable pair is never enough. Publish last, sync the 0400 mode,
            # then re-inspect fully with no pending exception before returning.
            verify_actor()
            os.fchmod(proof, 0o400)
            _sync_data(proof)
            verify_actor()
            published = self.inspect()
            verify_actor()
            _require(published.raw == target and published.stage == stage, "lost publication")
            return published

    def inspect(self, *, pending: int | None = None) -> JournalState:
        for legacy in _LEGACY:
            _absent(self.directory, legacy)
        raw = self.read()
        lines = raw.splitlines(keepends=True)
        _require(1 <= len(lines) <= len(_STAGES) and b"".join(lines) == raw, "bad record count")
        identity = self.identity()

        stages: list[str] = []
        digests: dict[str, str] = {}
        payloads: dict[str, dict[str, Any]] = {}
        prefixes: dict[str, bytes] = {}
        prefix = b""
        release: str | None = None
        commitment: str | None = None
        held: Reservation | None = None

        for idx, raw_line in enumerate(lines):
            _require(raw_line.endswith(b"\n"), "truncated line")
            rec = json.loads(raw_line.decode("ascii"), object_pairs_hook=_unique)
            _exact_keys(rec, ("schema", "kind", "previous", "fields"))
            _require(rec["schema"] == _SCHEMA, "unsupported schema")
            kind = rec["kind"]
            _require(type(kind) is str and kind in _STAGES and kind not in digests,
                     "invalid or duplicate stage")
            if idx == 0:
                _require(kind == "provision", "missing provision")
            else:
                prev_kind = stages[-1]
                legal = _FRESH_NEXT[prev_kind] + _SAME_TX_NEXT[prev_kind]
                _require(kind in legal, "illegal transition")
            clean, extra = _validate_stage(
                kind, rec["fields"], identity=identity, stages=tuple(stages),
                digests=digests, payloads=payloads, release=release,
                commitment=commitment, held=held,
            )
            _require(raw_line == _line(kind, prefix, clean), "non-canonical or broken link")
            prefix += raw_line
            stages.append(kind)
            digests[kind] = _sha(raw_line)
            payloads[kind] = clean
            prefixes[kind] = prefix
            if kind == "provision":
                release = extra["release"]
                commitment = extra["commitment"]
            elif kind == "reserve":
                held = Reservation(extra["admission"], extra["owner_pid"], _sha(prefix))

        self._proofs(prefixes, stages[-1], pending)
        _require(release is not None and commitment is not None, "missing enrollment")
        return JournalState(
            raw=raw,
            stages=tuple(stages),
            stage=stages[-1],
            digests=MappingProxyType(digests),
            _payloads=payloads,
            release=release,
            commitment=commitment,
            held=held,
            resolved=(stages[-1] == "resolve"),
        )


@contextmanager
def _custody_errors() -> Iterator[None]:
    try:
        yield
    except Hold:
        raise
    except (OSError, ValueError, KeyError, OverflowError, AttributeError, IndexError,
            TypeError, RecursionError):
        raise Hold("custody unavailable or invalid") from None


@contextmanager
def _locked(root: Path, *, provision: bool = False, write: bool = False) -> Iterator[_Store]:
    with ExitStack() as scope:
        with _custody_errors():
            directory = _directory(scope, root)
            parent = os.fstat(directory)
            _require(parent.st_uid == os.geteuid() and not parent.st_mode & 0o022,
                     "unsafe custody directory")
            flags = os.O_RDWR | os.O_APPEND if write else os.O_RDONLY
            _regular(os.stat(_LOCK, dir_fd=directory, follow_symlinks=False), parent.st_dev)
            primary = _open(scope, _LOCK, flags, directory)
            try:
                fcntl.flock(primary, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Occupied("busy service") from None
            if provision:
                _require(os.fstat(primary).st_size == 0, "already enrolled")
                for name in (*_LEGACY, _LAUNCH_MARKER):
                    _absent(directory, name)
                for stage in _STAGES:
                    _absent(directory, f"quiet-{stage}.commit")
                flags |= os.O_CREAT | os.O_EXCL
            else:
                _regular(os.stat(_PEER, dir_fd=directory, follow_symlinks=False), parent.st_dev)
            peer = _open(scope, _PEER, flags, directory)
            store = _Store(root, directory, primary, peer)
            store.identity()
        yield store


class JournalTx:
    """One-way exclusive write transaction on the custody journal."""

    def __init__(self, store: _Store, state: JournalState, pid: int, uid: int,
                 release: str, commitment: str) -> None:
        self._store = store
        self._state = state
        self._prefix = state.raw
        self._pid = pid
        self._uid = uid
        self._release = release
        self._commitment = commitment
        # Bind this to the entry role for the entire transaction. A later
        # independent verifier must still be able to inspect and recover.
        self._launch_guard = state.stage in ("provision", "admit") or (
            state.stage == "reserve" and state.held.owner_pid == pid
        )
        self._written: set[str] = set()
        self._snapshots: list[tuple[Any, tuple[Any, ...]]] = []
        self._open = True

    def _check_actor(self) -> None:
        _require(self._open, "revoked transaction")
        _require(os.getpid() == self._pid and os.geteuid() == self._uid,
                 "actor identity changed")

    def _check_launch(self) -> None:
        if self._launch_guard:
            _absent(self._store.directory, _LAUNCH_MARKER)

    @property
    def state(self) -> JournalState:
        # The writer alone owns internal records. Return a freshly detached view
        # across digests, payloads, Reservation and nested Admission on every read.
        held = self._state.held
        if held is not None:
            held = replace(held, admission=replace(held.admission))
        return replace(
            self._state,
            digests=MappingProxyType(dict(self._state.digests)),
            _payloads=self._state.payloads,
            held=held,
        )

    def revoke(self) -> None:
        self._open = False

    def gate(self) -> None:
        if not self._open:
            raise Hold("revoked transaction")
        try:
            with _custody_errors():
                self._check_actor()
                current = self._store.inspect()
                _require(current.raw == self._prefix
                         and current.release == self._release
                         and current.commitment == self._commitment,
                         "custody changed")
                for obj, snap in self._snapshots:
                    _require(_snapshot_value(obj, set()) == snap, "registered input mutated")
                self._check_launch()
                self._check_actor()
        except BaseException:
            self.revoke()
            raise

    def snapshot(self, obj: Any) -> None:
        if not self._open:
            raise Hold("revoked transaction")
        try:
            with _custody_errors():
                self._check_actor()
                snap = _snapshot_value(obj, set())
                self._check_actor()
                self._snapshots.append((obj, snap))
        except BaseException:
            self.revoke()
            raise

    def call(self, fn: Callable[..., _T], *args: Any, **kwargs: Any) -> _T:
        self.gate()
        try:
            value = fn(*args, **kwargs)
        except BaseException:
            self.revoke()
            raise
        self.gate()
        return value

    def spend(self, kind: str, fields: dict[str, Any]) -> JournalState:
        self.gate()
        try:
            with _custody_errors():
                _require(type(kind) is str and kind in _STAGES, "invalid stage")
                cur = self._state.stage
                allowed = _SAME_TX_NEXT[cur] if cur in self._written else _FRESH_NEXT[cur]
                _require(kind in allowed, "disallowed transition")
                clean, _ = _validate_stage(
                    kind, fields, stages=self._state.stages,
                    digests=self._state.digests, payloads=self._state._payloads,
                    release=self._release, commitment=self._commitment,
                    held=self._state.held, actor_pid=self._pid,
                )
                wire = _line(kind, self._prefix, clean)
                # Keep checking actor identity between writes. Check the
                # marker on either side of publication so its arrival alone
                # cannot split the mirrors. The post-spend gate withholds
                # the return even when both records have become durable.
                self._check_launch()
                published = self._store.append(
                    self._prefix, kind, wire, check_actor=self._check_actor
                )
                self._prefix = published.raw
                self._state = published
                self._written.add(kind)
        except BaseException:
            self.revoke()
            raise
        self.gate()
        return self.state


@contextmanager
def open_tx(
    root: Path,
    *,
    expected_release: str,
    expected_commitment: str,
    expected_uid: int,
) -> Iterator[JournalTx]:
    with _custody_errors():
        _require(isinstance(root, Path), "ambiguous root")
        release = _digest(expected_release)
        commitment = _digest(expected_commitment)
        uid = _uid(expected_uid)
        pid = _pid(os.getpid())
        _require(os.geteuid() == uid, "uid mismatch")
    with _locked(root, write=True) as store:
        with _custody_errors():
            _require(_pid(os.getpid()) == pid and os.geteuid() == uid,
                     "actor identity changed")
            state = store.inspect()
            _require(_pid(os.getpid()) == pid and os.geteuid() == uid,
                     "actor identity changed")
            _require(state.release == release and state.commitment == commitment,
                     "enrollment mismatch")
        tx = JournalTx(store, state, pid, uid, release, commitment)
        try:
            tx.gate()
            yield tx
            if tx._open and tx._launch_guard:
                tx.gate()
        finally:
            tx.revoke()


def provision(root: Path, release: str, opening_sha256: str) -> None:
    with _custody_errors():
        _digest(release)
        _digest(opening_sha256)
        with _locked(root, provision=True, write=True) as store:
            fields = {**store.identity(), "release": release, "opening_sha256": opening_sha256}
            store.append(b"", "provision", _line("provision", b"", fields))


def reserve(
    root: Path,
    release: str,
    admit: Callable[[], Admission],
    *,
    expected_commitment: str,
    expected_uid: int,
) -> Reservation:
    with _custody_errors():
        _require(callable(admit), "invalid admission reader")
    with open_tx(
        root,
        expected_release=release,
        expected_commitment=expected_commitment,
        expected_uid=expected_uid,
    ) as tx:
        if tx.state.stage != "provision":
            tx.revoke()
            raise Hold("wrong or consumed release")
        owner = tx._pid
        tx.spend("admit", {"owner_pid": owner})
        try:
            admission = tx.call(admit)
        except Hold:
            raise
        except Exception:
            raise Hold("admission failed") from None
        if type(admission) is not Admission:
            tx.revoke()
            raise Hold("admission missing")
        try:
            with _custody_errors():
                admission.check()
        except BaseException:
            tx.revoke()
            raise
        state = tx.spend("reserve", {"owner_pid": owner, "admission": asdict(admission)})
        if state.held is None:
            tx.revoke()
            raise Hold("lost reservation")
        return state.held


def resolve(root: Path, release: str, verify: Callable[[Reservation], Clearance]) -> None:
    """Legacy v1 resolution is disabled; callers must use recover + release via open_tx."""
    raise Hold("legacy resolve disabled; use open_tx")


@dataclass
class ServicePermit:
    """Valid only within service(), including a fork inheriting its descriptors."""

    _store: _Store
    _prefix: bytes = field(repr=False)
    _open: bool = field(default=True, init=False)

    def revoke(self) -> None:
        self._open = False

    def valid(self, root: Path | None = None) -> bool:
        # No transition back to True, even if an I/O failure was transient.
        # A supervisor and its probe thread share this activation.
        if not self._open:
            return False
        try:
            with _custody_errors():
                if root is not None and self._store.root != root:
                    raise Hold("wrong service origin")
                if self._store.inspect().raw != self._prefix:
                    raise Hold("service custody changed")
        except Hold:
            self.revoke()
        except BaseException:
            self.revoke()
            raise
        return self._open


@contextmanager
def service(root: Path) -> Iterator[ServicePermit]:
    with _locked(root) as store:
        with _custody_errors():
            state = store.inspect()
            if state.stage not in _SERVICE_ALLOWED:
                raise Occupied("quiet reservation active")
            permit = ServicePermit(store, state.raw)
        try:
            yield permit
        finally:
            # After fork, each copy owns this flag and its inherited flock.
            # The old permit must not revive on descriptor number reuse.
            permit.revoke()
