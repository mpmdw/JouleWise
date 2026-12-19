"""T17 S0 service exclusion. Only the trusted local controller writes here.

Each durable prefix has a single meaning. Provisioning, admission and
independent recovery are separate transactions on the permanent mutex. This
module performs no host action and has no command-line release interface.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass, field
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Callable, Iterator
import uuid

_LOCK = "watchdog.lock"
_PEER = "quiet-owner.log"
_LIMIT = 16384
_SCHEMA = "joulewise.quiet_owner.t17_s0_a1.v1"


class Hold(RuntimeError):
    """Absent, uncertain, busy or consumed custody. Never retry an arm."""


class Occupied(Hold):
    """Expected busy tick or durable quiet reservation. Leave it undisturbed."""


def _require(ok: bool, reason: str) -> None:
    if not ok:
        raise Hold(reason)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _digest(text: str) -> str:
    _require(type(text) is str and re.fullmatch("[a-f0-9]{64}", text) is not None,
             "invalid digest")
    return text


def _positive(*values: int) -> None:
    _require(all(type(n) is int and 0 < n < 2**63 for n in values), "invalid integer")


@dataclass(frozen=True)
class Admission:
    boot: str
    evidence_sha256: str
    wall_ns: int
    monotonic_ns: int
    end_ns: int

    def check(self) -> None:
        _digest(self.evidence_sha256)
        _require(type(self.boot) is str and str(uuid.UUID(self.boot)) == self.boot.lower()
                 and uuid.UUID(self.boot).int != 0, "invalid boot")
        _positive(self.wall_ns, self.monotonic_ns, self.end_ns)
        _require(self.end_ns > self.wall_ns, "stale end")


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
        admission = held.admission
        _require(self.reservation_sha256 == held.digest and self.boot == admission.boot,
                 "wrong reservation or boot")
        _digest(self.terminal_sha256)
        _digest(self.recovery_sha256)
        _positive(self.wall_ns, self.monotonic_ns)
        _require(self.wall_ns >= admission.end_ns and
                 self.monotonic_ns - admission.monotonic_ns >= admission.end_ns - admission.wall_ns,
                 "reserved interval incomplete")
        _require(type(self.opening) is bytes and len(self.opening) == 32 and
                 hmac.compare_digest(_sha(self.opening), commitment), "opening mismatch")


def _line(kind: str, previous: bytes, fields: dict) -> bytes:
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


def _directory(scope: ExitStack, root: Path) -> int:
    _require(root.is_absolute() and root.anchor == "/" and ".." not in root.parts,
             "ambiguous root")
    current = _open(scope, "/", os.O_DIRECTORY | os.O_RDONLY)
    for part in root.parts[1:]:
        current = _open(scope, part, os.O_DIRECTORY | os.O_RDONLY, current)
    return current


def _regular(st: os.stat_result, device: int) -> None:
    _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.geteuid()
             and st.st_dev == device and stat.S_IMODE(st.st_mode) == 0o600
             and st.st_size <= _LIMIT, "unsafe custody file")


@dataclass(frozen=True)
class _Store:
    root: Path
    directory: int
    primary: int
    peer: int

    def identity(self) -> dict:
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

    def append(self, previous: bytes, line: bytes) -> None:
        _require(self.read() == previous and len(previous) + len(line) <= _LIMIT,
                 "custody changed")
        for fd in (self.primary, self.peer):
            _require(os.write(fd, line) == len(line), "short append")
            _sync_data(fd)
        _require(self.read() == previous + line, "lost append")

    def inspect(self) -> _State:
        raw = self.read()
        lines = raw.splitlines(keepends=True)
        _require(1 <= len(lines) <= 3, "bad record count")
        gen = json.loads(lines[0])["fields"]
        release = _digest(gen["release"])
        commitment = _digest(gen["opening_sha256"])
        header = {**self.identity(), "release": release, "opening_sha256": commitment}
        _require(lines[0] == _line("provision", b"", header), "invalid enrollment")
        if len(lines) == 1:
            return _State(raw, release, commitment)
        intent = json.loads(lines[1])["fields"]
        admission = Admission(**intent["admission"])
        admission.check()
        owner_pid = intent["owner_pid"]
        _positive(owner_pid)
        fields = {"admission": asdict(admission), "owner_pid": owner_pid}
        _require(lines[1] == _line("reserve", lines[0], fields), "invalid intent")
        prefix = lines[0] + lines[1]
        held = Reservation(admission, owner_pid, _sha(prefix))
        if len(lines) == 2:
            return _State(raw, release, commitment, held)
        record = json.loads(lines[2])["fields"]
        opening = bytes.fromhex(record.pop("opening"))
        close = Clearance(**record, opening=opening)
        close.check(held, commitment)
        _require(lines[2] == _line("resolve", prefix, _encode_close(close)), "invalid resolution")
        return _State(raw, release, commitment, held, resolved=True)


def _encode_close(clearance: Clearance) -> dict:
    return {**asdict(clearance), "opening": clearance.opening.hex()}


@dataclass(frozen=True)
class _State:
    raw: bytes = field(repr=False)
    release: str
    commitment: str
    held: Reservation | None = None
    resolved: bool = False


@contextmanager
def _custody_errors() -> Iterator[None]:
    try:
        yield
    except (OSError, ValueError, KeyError, OverflowError, AttributeError, IndexError,
            TypeError, RecursionError) as exc:
        raise Hold("custody unavailable or invalid") from exc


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
            except BlockingIOError as exc:
                raise Occupied("busy service") from exc
            if provision:
                _require(os.fstat(primary).st_size == 0, "already enrolled")
                flags |= os.O_CREAT | os.O_EXCL
            else:
                _regular(os.stat(_PEER, dir_fd=directory, follow_symlinks=False), parent.st_dev)
            peer = _open(scope, _PEER, flags, directory)
            store = _Store(root, directory, primary, peer)
            store.identity()
        yield store


def provision(root: Path, release: str, opening_sha256: str) -> None:
    with _custody_errors():
        _digest(release)
        _digest(opening_sha256)
        with _locked(root, provision=True, write=True) as store:
            fields = {**store.identity(), "release": release, "opening_sha256": opening_sha256}
            os.fsync(store.directory)
            store.append(b"", _line("provision", b"", fields))
            store.inspect()


def reserve(root: Path, release: str, admit: Callable[[], Admission]) -> Reservation:
    with _custody_errors(), _locked(root, write=True) as store:
        previous = store.inspect()
        _require(previous.release == _digest(release) and previous.held is None,
                 "wrong or consumed release")
        owner = os.getpid()
        admission = admit()
        _require(type(admission) is Admission and os.getpid() == owner, "admission missing")
        admission.check()
        fields = {"admission": asdict(admission), "owner_pid": owner}
        store.append(previous.raw, _line("reserve", previous.raw, fields))
        held = store.inspect().held
        if held is None:
            raise Hold("lost reservation")
        return held


def resolve(root: Path, release: str, verify: Callable[[Reservation], Clearance]) -> None:
    with _custody_errors(), _locked(root, write=True) as store:
        previous = store.inspect()
        held = previous.held
        if previous.release != _digest(release) or held is None or previous.resolved:
            raise Hold("no matching open reservation")
        verifier = os.getpid()
        clearance = verify(held)
        _require(type(clearance) is Clearance and os.getpid() == verifier, "clearance missing")
        clearance.check(held, previous.commitment)
        store.append(previous.raw, _line("resolve", previous.raw, _encode_close(clearance)))
        _require(store.inspect().resolved, "lost resolution")


@dataclass
class ServicePermit:
    """Valid only within service(), including a fork inheriting its descriptors."""

    _store: _Store
    _prefix: bytes = field(repr=False)
    _open: bool = field(default=True, init=False)

    def valid(self) -> bool:
        if not self._open:
            return False
        try:
            with _custody_errors():
                return self._store.read() == self._prefix
        except Hold:
            return False


@contextmanager
def service(root: Path) -> Iterator[ServicePermit]:
    with _locked(root) as store:
        with _custody_errors():
            state = store.inspect()
            if state.held is not None and not state.resolved:
                raise Occupied("quiet reservation active")
            permit = ServicePermit(store, state.raw)
        try:
            yield permit
        finally:
            # After fork, each copy owns this flag and its inherited flock.
            # The old permit must not revive on descriptor number reuse.
            permit._open = False
