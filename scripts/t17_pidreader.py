"""Provisional read-only Darwin process identity source for T17 S0.

Returns a plain tuple of plain ``(pid, birth_us, ppid, euid, parent_birth_us,
executable)`` tuples in first-table order, or ``None`` silently on any
uncertainty.  Carries no roles, approvals, image digests, or gate authority.
No work runs on import and no state is cached across calls.  See
``docs/design/physical-followups-t17-pidreader.md`` for the separate boot,
code-signing, and route proofs required before any integration use.
"""

from __future__ import annotations

import ctypes
import errno
import struct
import sys
from typing import Any, NamedTuple

from joulewise.quiet_guard_process import (
    KERNEL_TABLE_ACQUISITION_ATTEMPTS,
    KINFO_PROC_SIZE,
    ProcessObservationError,
    SysctlDarwinProcessReader,
)

__all__ = ("sample",)

_LIBSYSTEM_PATH = "/usr/lib/libSystem.B.dylib"
_CTL_KERN = SysctlDarwinProcessReader.CTL_KERN
_KERN_PROC = SysctlDarwinProcessReader.KERN_PROC
_KERN_PROC_ALL = SysctlDarwinProcessReader.KERN_PROC_ALL
_KERN_PROC_PID = SysctlDarwinProcessReader.KERN_PROC_PID
_MIB_ALL = (_CTL_KERN, _KERN_PROC, _KERN_PROC_ALL, 0)

_MAX_TABLE_BYTES = 64 * 1024 * 1024
_PATH_CAPACITY = 4096
_PATH_FILL = b"\xff" * _PATH_CAPACITY

_UID_MAX = 2_147_483_647
_UID_NOBODY = 4_294_967_294
_USEC_PER_SEC = 1_000_000

_SRUN = 2
_SSLEEP = 3
_VALID_STATES = (_SRUN, _SSLEEP)
_P_WEXIT = 0x2000
_P_EXEC = 0x4000

_SYSCTL_ARGTYPES = (
    ctypes.POINTER(ctypes.c_int),
    ctypes.c_uint,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_size_t),
    ctypes.c_void_p,
    ctypes.c_size_t,
)
_PIDPATH_ARGTYPES = (
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_uint32,
)

# 648-byte Darwin LP64 little-endian struct kinfo_proc offsets.
_START_STRUCT = struct.Struct("<qi")
_PROC_STRUCT = struct.Struct("<IB3xi")
_PCRED_STRUCT = struct.Struct("<II")
_UID_STRUCT = struct.Struct("<I")
_PPID_STRUCT = struct.Struct("<i")


class _Hold(Exception):
    """Internal fail-closed sentinel converted to ``None`` by ``sample()``."""


class _Row(NamedTuple):
    pid: int
    birth_us: int
    ppid: int
    euid: int
    ruid: int
    svuid: int
    exec_flag: bool


class _FreshErrno:
    """Reader-local view of the library: errno is cleared before every physical sysctl call."""

    def __init__(self, sysctl_fn: Any) -> None:
        self._sysctl = sysctl_fn

    def sysctl(self, *args: Any) -> Any:
        ctypes.set_errno(0)
        return self._sysctl(*args)


def _is_darwin_lp64_le() -> bool:
    return (
        sys.platform == "darwin"
        and sys.byteorder == "little"
        and KINFO_PROC_SIZE == 648
        and ctypes.sizeof(ctypes.c_void_p) == 8
        and ctypes.sizeof(ctypes.c_long) == 8
        and ctypes.sizeof(ctypes.c_size_t) == 8
        and ctypes.sizeof(ctypes.c_int) == 4
        and ctypes.sizeof(ctypes.c_uint) == 4
        and ctypes.sizeof(ctypes.c_uint32) == 4
    )


def _bind_library() -> tuple[SysctlDarwinProcessReader, Any]:
    if not _is_darwin_lp64_le():
        raise _Hold
    try:
        lib = ctypes.CDLL(_LIBSYSTEM_PATH, use_errno=True)
    except OSError as exc:
        raise _Hold from exc
    try:
        sysctl_fn = lib.sysctl
        pidpath_fn = lib.proc_pidpath
        if not callable(sysctl_fn) or not callable(pidpath_fn):
            raise _Hold
        sysctl_fn.argtypes = _SYSCTL_ARGTYPES
        sysctl_fn.restype = ctypes.c_int
        pidpath_fn.argtypes = _PIDPATH_ARGTYPES
        pidpath_fn.restype = ctypes.c_int
    except (AttributeError, TypeError) as exc:
        raise _Hold from exc
    return SysctlDarwinProcessReader(platform_name="darwin", libc=_FreshErrno(sysctl_fn)), pidpath_fn


def _read_all(reader: SysctlDarwinProcessReader, *, allow_resize: bool) -> bytes:
    attempts = KERNEL_TABLE_ACQUISITION_ATTEMPTS if allow_resize else 1
    for _ in range(attempts):
        ctypes.set_errno(0)
        try:
            hint = reader._sysctl_size(_MIB_ALL)
        except ProcessObservationError as exc:
            raise _Hold from exc
        if type(hint) is not int or hint <= 0 or hint >= _MAX_TABLE_BYTES:
            raise _Hold
        capacity = min(
            _MAX_TABLE_BYTES,
            hint + max(KINFO_PROC_SIZE * 4, hint // 8),
        )
        if capacity <= hint or capacity > _MAX_TABLE_BYTES:
            raise _Hold
        ctypes.set_errno(0)
        try:
            payload = reader._sysctl_capacity(_MIB_ALL, capacity)
        except ProcessObservationError as exc:
            if allow_resize and exc.error_number == errno.ENOMEM:
                continue
            raise _Hold from exc
        if not payload or len(payload) >= capacity or len(payload) % KINFO_PROC_SIZE:
            raise _Hold
        return payload
    raise _Hold


def _decode_row(payload: bytes, offset: int) -> _Row:
    if offset < 0 or len(payload) - offset < KINFO_PROC_SIZE:
        raise _Hold
    sec, usec = _START_STRUCT.unpack_from(payload, offset)
    if sec <= 0 or not 0 <= usec < _USEC_PER_SEC:
        raise _Hold
    flags, state, pid = _PROC_STRUCT.unpack_from(payload, offset + 32)
    if state not in _VALID_STATES or (flags & _P_WEXIT) or pid < 0:
        raise _Hold
    ruid, svuid = _PCRED_STRUCT.unpack_from(payload, offset + 392)
    (euid,) = _UID_STRUCT.unpack_from(payload, offset + 420)
    if not (
        (euid <= _UID_MAX and ruid <= _UID_MAX and svuid <= _UID_MAX)
        or (euid == _UID_NOBODY and ruid == _UID_NOBODY and svuid == _UID_NOBODY)
    ):
        raise _Hold
    (ppid,) = _PPID_STRUCT.unpack_from(payload, offset + 560)
    if ppid < 0:
        raise _Hold
    return _Row(
        pid=pid,
        birth_us=sec * _USEC_PER_SEC + usec,
        ppid=ppid,
        euid=euid,
        ruid=ruid,
        svuid=svuid,
        exec_flag=bool(flags & _P_EXEC),
    )


def _parse_table(payload: bytes) -> tuple[tuple[_Row, ...], dict[int, _Row]]:
    if not payload or len(payload) % KINFO_PROC_SIZE:
        raise _Hold
    by_pid: dict[int, _Row] = {}
    user_rows: list[_Row] = []
    for offset in range(0, len(payload), KINFO_PROC_SIZE):
        row = _decode_row(payload, offset)
        if row.pid in by_pid:
            raise _Hold
        by_pid[row.pid] = row
        if row.pid != 0:
            user_rows.append(row)

    sentinel = by_pid.get(0)
    if sentinel is not None and (sentinel.ppid, sentinel.euid, sentinel.ruid, sentinel.svuid) != (0, 0, 0, 0):
        raise _Hold

    root = by_pid.get(1)
    if root is None or (root.ppid, root.euid, root.ruid, root.svuid) != (0, 0, 0, 0):
        raise _Hold

    children: dict[int, list[int]] = {}
    for row in user_rows:
        if row.pid == 1:
            continue
        if row.ppid <= 0 or row.ppid == row.pid:
            raise _Hold
        parent = by_pid.get(row.ppid)
        if parent is None or parent.birth_us > row.birth_us:
            raise _Hold
        children.setdefault(row.ppid, []).append(row.pid)

    visited = {1}
    stack = [1]
    while stack:
        current = stack.pop()
        for child_pid in children.get(current, ()):
            if child_pid in visited:
                raise _Hold
            visited.add(child_pid)
            stack.append(child_pid)
    if len(visited) != len(user_rows):
        raise _Hold

    return tuple(user_rows), by_pid


def _read_pid(reader: SysctlDarwinProcessReader, expected: _Row) -> None:
    mib = (_CTL_KERN, _KERN_PROC, _KERN_PROC_PID, expected.pid)
    ctypes.set_errno(0)
    try:
        payload = reader._sysctl_capacity(mib, KINFO_PROC_SIZE)
    except ProcessObservationError as exc:
        raise _Hold from exc
    if len(payload) != KINFO_PROC_SIZE:
        raise _Hold
    if _decode_row(payload, 0) != expected:
        raise _Hold


def _read_path(pidpath_fn: Any, pid: int) -> tuple[bytes, str]:
    buf = ctypes.create_string_buffer(_PATH_FILL, _PATH_CAPACITY)
    try:
        count = pidpath_fn(pid, buf, _PATH_CAPACITY)
    except OSError as exc:
        raise _Hold from exc
    if type(count) is not int or not 0 < count < _PATH_CAPACITY - 1:
        raise _Hold
    raw = buf.raw[: count + 1]
    if raw.find(b"\0") != count:
        raise _Hold
    path_bytes = raw[:count]
    try:
        path = path_bytes.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        raise _Hold from exc
    if not path.startswith("/") or not path.isprintable():
        raise _Hold
    if any(part in ("", ".", "..") for part in path.split("/")[1:]):
        raise _Hold
    return path_bytes, path


def sample() -> tuple[tuple[int, int, int, int, int, str], ...] | None:
    """Read one double-checked Darwin process-identity snapshot, or ``None``."""
    try:
        reader, pidpath_fn = _bind_library()
        first_payload = _read_all(reader, allow_resize=True)
        user_rows, first_by_pid = _parse_table(first_payload)

        first_bytes: dict[int, bytes] = {}
        paths: dict[int, str] = {}
        for row in user_rows:
            _read_pid(reader, row)
            path_bytes, path = _read_path(pidpath_fn, row.pid)
            _read_pid(reader, row)
            first_bytes[row.pid] = path_bytes
            paths[row.pid] = path

        for row in user_rows:
            _read_pid(reader, row)
            path_bytes, _ = _read_path(pidpath_fn, row.pid)
            if path_bytes != first_bytes[row.pid]:
                raise _Hold
            _read_pid(reader, row)

        last_payload = _read_all(reader, allow_resize=False)
        _, last_by_pid = _parse_table(last_payload)
        if last_by_pid != first_by_pid:
            raise _Hold

        return tuple(
            (
                row.pid,
                row.birth_us,
                row.ppid,
                row.euid,
                0 if row.pid == 1 else first_by_pid[row.ppid].birth_us,
                paths[row.pid],
            )
            for row in user_rows
        )
    except Exception:
        return None
