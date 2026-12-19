"""Supplemental synthetic Darwin ABI edge tests for scripts.t17_pidreader.

All system library boundaries are strictly mocked. No host processes, files,
subprocesses, signals, sockets, or live OS probes are executed.
"""

from __future__ import annotations

import ast
import builtins
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import ctypes as ct
import ctypes.util
import errno
from importlib import import_module
import inspect
import io
import os
import struct
import sys
import unittest
from unittest.mock import Mock, patch

MODULE = "scripts.t17_pidreader"
LIB = "/usr/lib/libSystem.B.dylib"
ALL = (1, 14, 0, 0)
CAP = 64 * 1024 * 1024
SIZE, TABLE = "size", "table"
FULL, OVER = object(), object()


def _row(
    pid: int,
    ppid: int,
    uid: int,
    usec: int,
    *,
    sec: int = 1_800_000_000,
    state: int = 2,
    flags: int = 0x4004,
    real: int = 907,
    saved: int = 908,
) -> bytes:
    data = bytearray(648)
    struct.pack_into("<qiI", data, 0, sec, usec, 0xCAFE)
    struct.pack_into("<IB3xii", data, 32, flags, state, pid, 456)
    struct.pack_into("<II", data, 392, real, saved)
    struct.pack_into("<iI", data, 416, 17, uid)
    struct.pack_into("<ii", data, 560, ppid, 789)
    return bytes(data)


ROOT = _row(1, 0, 0, 0, real=0, saved=0)
ZERO = _row(0, 0, 0, 0, real=0, saved=0)
CHILD = _row(7, 1, 501, 5, real=501, saved=501)
T = 1_800_000_000_000_000


def _table(data: bytes, *, hint: int | None = None):
    return [(SIZE, max(len(data), 648) if hint is None else hint), (TABLE, data)]


def _single_root_steps(path: str = "/sbin/launchd", *, root: bytes = ROOT, sentinel: bytes | None = None):
    first = (sentinel or b"") + root
    last = root + (sentinel or b"")
    raw = path.encode("utf-8")
    read = [(("pid", 1), root), (("path", 1), (len(raw), raw + b"\0")), (("pid", 1), root)]
    return _table(first) + read + read + _table(last)


class _EdgeLibrary:
    """Strict synthetic C-boundary mock verifying buffers, nonzero fill, and calls."""

    def __init__(self, case: unittest.TestCase, script, *, check_nonzero_fill: bool = True):
        self.case = case
        self.script = script
        self.calls: list = []
        self.path_buf_ids: list[int] = []
        self.check_nonzero_fill = check_nonzero_fill
        self.hint = 0
        self.sysctl = Mock(side_effect=self._sysctl)
        self.proc_pidpath = Mock(side_effect=self._path)

    def _next(self, action):
        self.calls.append(action)
        expected, value = self.script[len(self.calls) - 1]
        self.case.assertEqual(action, expected)
        return value

    def _sysctl(self, name, count, buf, length, new, newlen):
        self.case.assertEqual((count, new, newlen), (4, None, 0))
        mib = tuple(name[i] for i in range(4))
        self.case.assertEqual(mib[:2], (1, 14))
        if mib == ALL:
            key = SIZE if buf is None else TABLE
        else:
            self.case.assertEqual(mib[2], 1)
            key = ("pid", mib[3])
        value = self._next(key)
        size = ct.cast(length, ct.POINTER(ct.c_size_t))
        if isinstance(value, OSError):
            ct.set_errno(value.errno)
            return -1
        if value == "NO_ERRNO_FAIL":
            return -1
        if buf is None:
            self.hint = value
            size[0] = value
            return 0
        limit = size[0]
        self.case.assertTrue(0 < limit <= CAP)
        if key == TABLE:
            self.case.assertGreater(limit, self.hint)
        else:
            self.case.assertEqual(limit, 648)
        self.case.assertGreaterEqual(ct.sizeof(buf), limit)
        if value is OVER or value is FULL:
            size[0] = limit + int(value is OVER)
        else:
            buf[: min(limit, len(value))] = value[:limit]
            size[0] = len(value)
        return 0

    def _path(self, pid, buf, capacity):
        value = self._next(("path", pid))
        self.case.assertEqual(capacity, 4096)
        self.case.assertEqual(ct.sizeof(buf), 4096)
        if self.check_nonzero_fill:
            self.case.assertNotIn(b"\0", buf.raw)
        self.path_buf_ids.append(ct.addressof(buf))
        if isinstance(value, OSError):
            raise value
        count, data = value
        buf[: min(capacity, len(data))] = data[:capacity]
        return count


class ProcessSourceEdges(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.addCleanup(ct.set_errno, ct.get_errno())
        self.stream = io.StringIO()
        stack.enter_context(redirect_stdout(self.stream))
        stack.enter_context(redirect_stderr(self.stream))
        self.blocked = [
            stack.enter_context(patch(name, side_effect=AssertionError(name)))
            for name in (
                "ctypes._dlopen",
                "ctypes.util.find_library",
                "subprocess.Popen",
                "os.system",
                "os.kill",
                "os.popen",
                "socket.socket",
            )
        ]
        self.reader = import_module(MODULE)

    def tearDown(self):
        self.assertEqual(self.stream.getvalue(), "")
        for guard in self.blocked:
            guard.assert_not_called()

    def _run(self, script, expected=None, *, block_open: bool = True):
        lib = _EdgeLibrary(self, script)
        with ExitStack() as stack:
            stack.enter_context(patch.object(sys, "platform", "darwin"))
            stack.enter_context(patch.object(sys, "byteorder", "little"))
            load = stack.enter_context(patch("ctypes.CDLL", return_value=lib))
            if block_open:
                stack.enter_context(
                    patch.object(builtins, "open", side_effect=AssertionError("open"))
                )
            result = self.reader.sample()
        load.assert_called_once_with(LIB, use_errno=True)
        self.assertEqual(lib.calls, [op for op, _ in script])
        if expected is None:
            self.assertIsNone(result)
        else:
            self.assertIs(type(result), tuple)
            self.assertEqual(result, expected)
            for record in result:
                self.assertIs(type(record), tuple)
                self.assertEqual(tuple(map(type, record)), (int,) * 5 + (str,))
        return lib

    def test_module_surface_has_no_cli_or_procargs2_or_import_effects(self):
        self.assertEqual(getattr(self.reader, "__all__", None), ("sample",))
        self.assertEqual(tuple(inspect.signature(self.reader.sample).parameters), ())
        source = inspect.getsource(self.reader)
        tree = ast.parse(source)
        self.assertNotIn("KERN_PROCARGS2", source)
        self.assertNotIn("__main__", source)
        top_funcs = {
            node.name for node in tree.body if isinstance(node, ast.FunctionDef)
        }
        self.assertNotIn("main", top_funcs)
        self.assertIn("sample", top_funcs)

    def test_abi_lp64_and_symbol_guards(self):
        real_sizeof = ct.sizeof
        for target_type, bad_size in (
            (ct.c_void_p, 4),
            (ct.c_long, 4),
            (ct.c_size_t, 4),
            (ct.c_int, 8),
            (ct.c_uint, 8),
            (ct.c_uint32, 8),
        ):
            with self.subTest(target_type=target_type.__name__):
                def _fake_sizeof(obj, _t=target_type, _s=bad_size):
                    return _s if obj is _t else real_sizeof(obj)

                with (
                    patch.object(sys, "platform", "darwin"),
                    patch.object(sys, "byteorder", "little"),
                    patch.object(ct, "sizeof", side_effect=_fake_sizeof),
                    patch("ctypes.CDLL", side_effect=AssertionError("CDLL")) as load,
                ):
                    self.assertIsNone(self.reader.sample())
                    load.assert_not_called()

        class _OnlySysctl:
            sysctl = Mock()

        class _OnlyPath:
            proc_pidpath = Mock()

        class _NonCallable:
            sysctl = 123
            proc_pidpath = 456

        for bad_lib in (_OnlySysctl(), _OnlyPath(), _NonCallable()):
            with self.subTest(bad_lib=type(bad_lib).__name__):
                with (
                    patch.object(sys, "platform", "darwin"),
                    patch.object(sys, "byteorder", "little"),
                    patch("ctypes.CDLL", return_value=bad_lib),
                ):
                    self.assertIsNone(self.reader.sample())

    def test_minimal_root_only_and_hint_near_cap(self):
        self._run(_single_root_steps(), ((1, T, 0, 0, 0, "/sbin/launchd"),))
        for hint in (CAP - 1, CAP - 648):
            with self.subTest(hint=hint):
                script = _single_root_steps()
                script[0] = (SIZE, hint)
                self._run(script, ((1, T, 0, 0, 0, "/sbin/launchd"),))

    def test_abi_and_resource_exceptions_are_silent_refusals(self):
        for exc in (MemoryError(), OSError(errno.EPERM, "do not emit"), ct.ArgumentError()):
            with self.subTest(kind=type(exc).__name__):
                # No library load or host calls, even on a Darwin test host.
                with patch.object(self.reader, "_bind_library", side_effect=exc) as bind:
                    self.assertIsNone(self.reader.sample())
                bind.assert_called_once_with()

    def test_size_enomem_and_pid_enomem_never_retry(self):
        self._run([(SIZE, OSError(errno.ENOMEM, "size enomem"))])
        script = _single_root_steps()
        self._run(script[:2] + [(("pid", 1), OSError(errno.ENOMEM, "pid enomem"))])

    def test_stale_eintr_errno_does_not_spuriously_retry(self):
        ct.set_errno(errno.EINTR)
        self._run([(SIZE, "NO_ERRNO_FAIL")])

    def test_nested_eintr_within_resize_attempts(self):
        eintr_size = [(SIZE, OSError(errno.EINTR, "intr"))]
        eintr_table = [(TABLE, OSError(errno.EINTR, "intr"))]
        attempt1 = eintr_size * 2 + [(SIZE, 648)] + eintr_table * 2 + [
            (TABLE, OSError(errno.ENOMEM, "grow"))
        ]
        self._run(
            attempt1 + _single_root_steps(),
            ((1, T, 0, 0, 0, "/sbin/launchd"),),
        )

    def test_last_all_size_eintr_bounded_and_malformed_never_retries(self):
        base = _single_root_steps()
        size_idx = len(base) - 2
        eintr = [(SIZE, OSError(errno.EINTR, "intr"))]
        self._run(
            base[:size_idx] + eintr * 2 + base[size_idx:],
            ((1, T, 0, 0, 0, "/sbin/launchd"),),
        )
        self._run(base[:size_idx] + eintr * 3)
        for bad_last in (FULL, OVER, b"", ROOT[:-1]):
            with self.subTest(bad_last=type(bad_last)):
                self._run(base[:-1] + [(TABLE, bad_last)])

    def test_sentinel_presence_and_identity_in_final_table(self):
        # Present in first, present in last -> passes
        self._run(
            _single_root_steps(sentinel=ZERO),
            ((1, T, 0, 0, 0, "/sbin/launchd"),),
        )
        # Absent in first, present in last -> rejected
        base = _single_root_steps()
        self._run(base[:-2] + _table(ZERO + ROOT))
        # Present in first, absent in last -> rejected
        with_zero = _single_root_steps(sentinel=ZERO)
        self._run(with_zero[:-2] + _table(ROOT))
        # Present in both, changed birth/ruid/svuid/exec on PID 0 -> rejected
        for mutated_zero in (
            _row(0, 0, 0, 1, real=0, saved=0),
            _row(0, 0, 0, 0, real=1, saved=0),
            _row(0, 0, 0, 0, real=0, saved=1),
            _row(0, 0, 0, 0, real=0, saved=0, flags=4),
        ):
            with self.subTest(mutated_zero=mutated_zero[:12]):
                self._run(with_zero[:-2] + _table(mutated_zero + ROOT))

    def test_sentinel_and_root_reject_nobody_and_bad_lifecycle(self):
        nobody = 0xFFFFFFFE
        for bad in (
            _row(1, 0, nobody, 0, real=nobody, saved=nobody),
            ROOT + _row(0, 0, nobody, 0, real=nobody, saved=nobody),
            ROOT + _row(0, 0, 0, 0, real=0, saved=0, flags=0x6004),
            ROOT + _row(0, 0, 0, 0, real=0, saved=0, state=5),
            ROOT + _row(0, 0, 0, 0, real=0, saved=0, sec=0),
        ):
            with self.subTest(size=len(bad)):
                self._run(_table(bad))

    def test_p_exec_zero_to_one_transition_detected(self):
        forked = _row(7, 1, 501, 5, real=501, saved=501, flags=4)
        execed = _row(7, 1, 501, 5, real=501, saved=501, flags=0x4004)
        path_r = b"/sbin/launchd"
        path_c = b"/usr/bin/tool"
        pass_reads = [
            (("pid", 1), ROOT),
            (("path", 1), (len(path_r), path_r + b"\0")),
            (("pid", 1), ROOT),
            (("pid", 7), forked),
            (("path", 7), (len(path_c), path_c + b"\0")),
            (("pid", 7), forked),
        ]
        good = _table(ROOT + forked) + pass_reads + pass_reads + _table(forked + ROOT)
        self._run(
            good,
            (
                (1, T, 0, 0, 0, "/sbin/launchd"),
                (7, T + 5, 1, 501, T, "/usr/bin/tool"),
            ),
        )
        # Transition 0 -> 1 at each bracket and in final table must hold
        for idx in (5, 7, 11, 13):
            with self.subTest(idx=idx):
                self._run(good[:idx] + [(("pid", 7), execed)])
        self._run(good[:-2] + _table(execed + ROOT))

    def test_path_boundaries_dots_unicode_and_pass2_short_circuit(self):
        # Shortest valid path "/a" and longest valid path 4094 bytes
        for valid_path in ("/a", "/.hidden", "/a/..b", "/a/b..", "/a/.b.", "/" + "a" * 4093):
            with self.subTest(valid_len=len(valid_path)):
                self._run(
                    _single_root_steps(valid_path),
                    ((1, T, 0, 0, 0, valid_path),),
                )

        # Invalid paths in Pass 1 (after pid 1 before-read)
        base = _single_root_steps()
        bad_paths = [
            (True, b"/a\0"),
            (None, b"/a\0"),
            (10000, b"/a\0"),
            OSError(errno.EPERM, "denied"),
            *(
                (len(raw), raw + b"\0")
                for raw in (
                    b"/.",
                    b"/..",
                    b"/a/.",
                    b"/a/..",
                    b"/a\tb",
                    b"/a\rb",
                    b"/a\x01b",
                    "/a\u202eb".encode("utf-8"),
                    "/a\u0085b".encode("utf-8"),
                    "/a\u2028b".encode("utf-8"),
                )
            ),
        ]
        for idx, bad in enumerate(bad_paths):
            with self.subTest(bad_idx=idx):
                self._run(base[:3] + [(("path", 1), bad)])

        # Pass 2 case change or missing NUL must fail before trailing pid read
        for bad_p2 in (
            (len(b"/sbin/Launchd"), b"/sbin/Launchd\0"),
            (len(b"/sbin/launchd"), b"/sbin/launchd"),
        ):
            with self.subTest(bad_p2=bad_p2):
                self._run(base[:6] + [(("path", 1), bad_p2)])

    def test_deep_chain_iterative_traversal_and_extreme_valid_values(self):
        # Depth 1200 exceeds default recursion limit 1000; verifies iterative walk.
        depth = 1200
        rows = [ROOT]
        for pid in range(2, depth + 2):
            rows.append(_row(pid, pid - 1, 501, pid, real=501, saved=501))
        first = b"".join(rows)
        last = b"".join(reversed(rows))
        pass_reads = []
        expected = []
        for idx, pid in enumerate(range(1, depth + 2)):
            r = rows[idx]
            path = "/sbin/launchd" if pid == 1 else f"/bin/p{pid}"
            raw = path.encode("utf-8")
            pass_reads.extend(
                [
                    (("pid", pid), r),
                    (("path", pid), (len(raw), raw + b"\0")),
                    (("pid", pid), r),
                ]
            )
            parent_birth = 0 if pid == 1 else (T if pid == 2 else T + (pid - 1))
            expected.append(
                (pid, T if pid == 1 else T + pid, 0 if pid == 1 else pid - 1, 0 if pid == 1 else 501, parent_birth, path)
            )
        script = _table(first) + pass_reads + pass_reads + _table(last)
        self._run(script, tuple(expected))

        # Large 64-bit signed sec, INT32_MAX pid, and UID_MAX euid
        big_sec = (1 << 60)
        max_pid = 2_147_483_647
        root_min = _row(1, 0, 0, 0, sec=1, real=0, saved=0)
        edge_child = _row(
            max_pid, 1, 2_147_483_647, 999_999, sec=big_sec, real=0, saved=2_147_483_647
        )
        p1, p2 = b"/sbin/launchd", b"/usr/bin/edge"
        reads = [
            (("pid", 1), root_min),
            (("path", 1), (len(p1), p1 + b"\0")),
            (("pid", 1), root_min),
            (("pid", max_pid), edge_child),
            (("path", max_pid), (len(p2), p2 + b"\0")),
            (("pid", max_pid), edge_child),
        ]
        self._run(
            _table(root_min + edge_child) + reads + reads + _table(edge_child + root_min),
            (
                (1, 1_000_000, 0, 0, 0, "/sbin/launchd"),
                (max_pid, big_sec * 1_000_000 + 999_999, 1, 2_147_483_647, 1_000_000, "/usr/bin/edge"),
            ),
        )

    def test_three_node_cycle_and_mixed_uid_edges(self):
        cycle3 = (
            ROOT
            + _row(10, 12, 1, 1)
            + _row(11, 10, 1, 1)
            + _row(12, 11, 1, 1)
        )
        self._run(_table(cycle3))
        nobody = 0xFFFFFFFE
        for euid, real, saved in (
            (0, nobody, 0),
            (0, 0, nobody),
            (nobody, nobody, 0x7FFFFFFF),
            (0x7FFFFFFF, nobody, nobody),
        ):
            with self.subTest(uids=(euid, real, saved)):
                self._run(_table(ROOT + _row(7, 1, euid, 1, real=real, saved=saved)))


if __name__ == "__main__":
    unittest.main()
