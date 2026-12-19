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
_STAGES = ("provision", "reserve", "resolve")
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

    def _proof(self, stage: str, prefix: bytes, fd: int) -> bytes:
        return _line("commit", prefix, {"stage": stage, "inode": os.fstat(fd).st_ino})

    def _proofs(self, lines: list[bytes], pending: int | None) -> None:
        device = os.fstat(self.directory).st_dev
        for i, stage in enumerate(_STAGES):
            name = f"quiet-{stage}.commit"
            if i >= len(lines):
                try:
                    os.stat(name, dir_fd=self.directory, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise Hold("partial transition or missing prefix")
            staged = pending is not None and i == len(lines) - 1
            mode = 0o600 if staged else 0o400
            with ExitStack() as scope:
                info = os.stat(name, dir_fd=self.directory, follow_symlinks=False)
                _regular(info, device, mode)
                fd = _open(scope, name, os.O_RDONLY, self.directory)
                if staged:
                    _require(os.path.samestat(info, os.fstat(pending)), "moved transition")
                expected = self._proof(stage, b"".join(lines[:i + 1]), fd)
                _require(os.pread(fd, _LIMIT + 1, 0) == expected, "bad completion proof")
                for item in (os.fstat(fd), os.stat(name, dir_fd=self.directory, follow_symlinks=False)):
                    _regular(item, device, mode)
                    _require(os.path.samestat(info, item) and item.st_size == len(expected),
                             "changed completion proof")

    def append(self, previous: bytes, line: bytes) -> _State:
        target = previous + line
        _require(self.read() == previous and len(target) <= _LIMIT, "custody changed")
        stage = _STAGES[len(previous.splitlines())]
        name = f"quiet-{stage}.commit"
        with ExitStack() as scope:
            proof = _open(scope, name, os.O_RDWR | os.O_CREAT | os.O_EXCL, self.directory)
            _regular(os.fstat(proof), os.fstat(self.directory).st_dev)
            os.fsync(self.directory)
            for fd in (self.primary, self.peer):
                _require(os.write(fd, line) == len(line), "short append")
                _sync_data(fd)
            data = self._proof(stage, target, proof)
            _require(os.write(proof, data) == len(data), "short proof")
            _sync_data(proof)
            state = self.inspect(pending=proof)
            _require(state.raw == target and self.read() == target, "lost append")
            # A readable pair is never enough. Publish last, only after all syncs
            # and readback. Loss of this permission change leaves an invalid proof.
            os.fchmod(proof, 0o400)
            return state

    def inspect(self, *, pending: int | None = None) -> _State:
        raw = self.read()
        lines = raw.splitlines(keepends=True)
        _require(1 <= len(lines) <= 3, "bad record count")
        self._proofs(lines, pending)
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


def _require_no_launch(directory: int) -> None:
    # A lost supervisor does not establish the status of its child. A
    # dangling link or partial publication also requires reconciliation.
    try:
        os.stat("magistrate.lock", dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise Hold("service launch marker present")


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
                _require_no_launch(directory)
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
            store.append(b"", _line("provision", b"", fields))


def reserve(root: Path, release: str, admit: Callable[[], Admission]) -> Reservation:
    with _custody_errors(), _locked(root, write=True) as store:
        previous = store.inspect()
        _require(previous.release == _digest(release) and previous.held is None,
                 "wrong or consumed release")
        _require_no_launch(store.directory)
        owner = os.getpid()
        admission = admit()
        _require(type(admission) is Admission and os.getpid() == owner, "admission missing")
        admission.check()
        _require_no_launch(store.directory)
        fields = {"admission": asdict(admission), "owner_pid": owner}
        held = store.append(previous.raw, _line("reserve", previous.raw, fields)).held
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
        closed = store.append(previous.raw, _line("resolve", previous.raw, _encode_close(clearance)))
        _require(closed.resolved, "lost resolution")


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
            if state.held is not None and not state.resolved:
                raise Occupied("quiet reservation active")
            permit = ServicePermit(store, state.raw)
        try:
            yield permit
        finally:
            # After fork, each copy owns this flag and its inherited flock.
            # The old permit must not revive on descriptor number reuse.
            permit.revoke()
