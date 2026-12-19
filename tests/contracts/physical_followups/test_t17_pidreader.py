"""Synthetic Darwin ABI contracts. No host observations or live opt-in."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import ctypes as ct
import errno
from importlib import import_module
import inspect
import io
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
SYSCTL = (ct.POINTER(ct.c_int), ct.c_uint, ct.c_void_p, ct.POINTER(ct.c_size_t),
          ct.c_void_p, ct.c_size_t)
PIDPATH = (ct.c_int, ct.c_void_p, ct.c_uint32)


def row(pid, ppid, uid, usec, *, sec=1_800_000_000, state=2, flags=0x4004,
        real=907, saved=908):
    data = bytearray(648)
    # Padding, original parent, reference count and process group are decoys.
    struct.pack_into("<qiI", data, 0, sec, usec, 0xFEED)
    struct.pack_into("<IB3xii", data, 32, flags, state, pid, 123)
    struct.pack_into("<II", data, 392, real, saved)
    struct.pack_into("<iI", data, 416, 71, uid)
    struct.pack_into("<ii", data, 560, ppid, 222)
    return bytes(data)


ROOT = row(1, 0, 0, 0, real=0, saved=0)
ZERO = row(0, 0, 0, 0, real=0, saved=0)
SERVICE = row(82, 1, 320, 1)
CHILD = row(7, 82, 901, 999999)
FIRST = CHILD + ZERO + ROOT + SERVICE
LAST = SERVICE + ROOT + ZERO + CHILD
PATHS = [(7, "/Fixture/Case space/βTool"), (1, "/sbin/launchd"), (82, "/Fixture/python3.13")]
T = 1_800_000_000_000_000
EXPECTED = ((7, T + 999999, 82, 901, T + 1, "/Fixture/Case space/βTool"),
            (1, T, 0, 0, 0, "/sbin/launchd"),
            (82, T + 1, 1, 320, T, "/Fixture/python3.13"))


def table(data):
    return [(SIZE, max(len(data), 648)), (TABLE, data)]


def steps():
    reads = []
    for pid, path in PATHS:
        exact = {7: CHILD, 1: ROOT, 82: SERVICE}[pid]
        data = path.encode()
        reads.extend([(("pid", pid), exact), (("path", pid), (len(data), data + b"\0")),
                      (("pid", pid), exact)])
    return table(FIRST) + reads + reads + table(LAST)


class Library:
    """Script both calls at the real C buffer boundary, never by decoded row."""

    def __init__(self, case, script):
        self.case, self.script, self.calls = case, script, []
        self.failed = []
        self.sysctl = Mock(side_effect=self._latched(self._sysctl))
        self.proc_pidpath = Mock(side_effect=self._latched(self._path))

    def _latched(self, call):
        # sample() turns ordinary exceptions into None (contract v2), so a failed fixture
        # assertion is latched here; otherwise it would read as a correct refusal.
        def run(*args):
            try:
                return call(*args)
            except AssertionError as exc:
                self.failed.append(exc)
                raise
        return run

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
            buf[:min(limit, len(value))] = value[:limit]
            size[0] = len(value)
        return 0

    def _path(self, pid, buf, capacity):
        count, data = self._next(("path", pid))
        self.case.assertEqual(capacity, 4096)
        self.case.assertGreaterEqual(ct.sizeof(buf), capacity)
        buf[:min(capacity, len(data))] = data[:capacity]
        return count


class ProcessSource(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.addCleanup(ct.set_errno, ct.get_errno())
        self.stream = io.StringIO()
        stack.enter_context(redirect_stdout(self.stream))
        stack.enter_context(redirect_stderr(self.stream))
        self.blocked = [stack.enter_context(patch(name, side_effect=AssertionError(name)))
                        for name in ("ctypes._dlopen", "subprocess.Popen", "os.system", "os.kill",
                                     "socket.socket")]
        try:
            self.reader = import_module(MODULE)
        except ModuleNotFoundError as exc:
            if exc.name != MODULE:
                raise
            self.fail("missing scripts.t17_pidreader.sample")
        self.assertTrue(callable(getattr(self.reader, "sample", None)))
        self.assertEqual(tuple(inspect.signature(self.reader.sample).parameters), ())

    def tearDown(self):
        self.assertEqual(self.stream.getvalue(), "")
        for guard in self.blocked:
            guard.assert_not_called()

    def check(self, script, expected=None):
        lib = Library(self, script)
        with patch.object(sys, "platform", "darwin"), patch("ctypes.CDLL", return_value=lib) as load:
            result = self.reader.sample()
        load.assert_called_once_with(LIB, use_errno=True)
        self.assertEqual(lib.failed, [])
        self.assertEqual(lib.calls, [op for op, _ in script])
        if expected is None:
            self.assertIsNone(result)
            return
        for function, types in [(lib.sysctl, SYSCTL), (lib.proc_pidpath, PIDPATH)]:
            self.assertEqual(tuple(function.argtypes), types)
            self.assertIs(function.restype, ct.c_int)
        self.assertIs(type(result), tuple)
        self.assertEqual(result, expected)
        for record in result:
            self.assertIs(type(record), tuple)
            self.assertEqual(tuple(map(type, record)), (int,) * 5 + (str,))

    def test_unsorted_complete_cross_uid_root_and_child(self):
        self.check(steps(), EXPECTED)
        # No implicit sentinel requirement. No caching across calls.
        script = steps()
        script[:2] = table(CHILD + ROOT + SERVICE)
        script[-2:] = table(ROOT + SERVICE + CHILD)
        self.check(script, EXPECTED)

    def test_distinct_equal_births_and_duplicate_paths_are_preserved(self):
        shared = row(7, 82, 2147483647, 1)
        path = PATHS[2][1].encode()
        script = steps()
        script[:2] = table(shared + ZERO + ROOT + SERVICE)
        script[-2:] = table(SERVICE + ZERO + ROOT + shared)
        for index in (2, 4, 11, 13):
            script[index] = (("pid", 7), shared)
        for index in (3, 12):
            script[index] = (("path", 7), (len(path), path + b"\0"))
        self.check(script, ((7, T + 1, 82, 2147483647, T + 1, PATHS[2][1]), *EXPECTED[1:]))

    def test_builtin_nobody_is_one_distinct_unsigned_identity(self):
        nobody = 0xFFFFFFFE
        task = row(7, 82, nobody, 999999, real=nobody, saved=nobody)
        script = steps()
        script[:2] = table(task + ZERO + ROOT + SERVICE)
        script[-2:] = table(SERVICE + ZERO + ROOT + task)
        for index in (2, 4, 11, 13):
            script[index] = (("pid", 7), task)
        self.check(script, ((7, T + 999999, 82, nobody, T + 1, PATHS[0][1]), *EXPECTED[1:]))
        for euid, real, saved in ((nobody, 901, nobody), (nobody, nobody, 901),
                                  (901, nobody, nobody), (901, 901, 0xFFFFFFFF),
                                  (0xFFFFFFFF,)*3, (0xFFFFFFFD,)*3, (0x80000000,)*3):
            self.check(table(ROOT + row(7, 1, euid, 1, real=real, saved=saved)))
        self.check(script[:13] + [(("pid", 7), CHILD)])

    def test_platform_and_missing_library_hold(self):
        with patch("ctypes.CDLL", side_effect=OSError("fixture")) as load:
            with patch.object(sys, "platform", "linux"):
                self.assertIsNone(self.reader.sample())
            with patch.object(sys, "platform", "darwin"), patch.object(sys, "byteorder", "big"):
                self.assertIsNone(self.reader.sample())
            load.assert_not_called()
            with patch.object(sys, "platform", "darwin"):
                self.assertIsNone(self.reader.sample())
            load.assert_called_once_with(LIB, use_errno=True)
        with patch.object(sys, "platform", "darwin"), patch("ctypes.CDLL", return_value=object()):
            self.assertIsNone(self.reader.sample())

    def test_early_growth_and_interruptions_bounded(self):
        growth = [(SIZE, 648), (TABLE, OSError(errno.ENOMEM, "growth"))]
        intr = [(SIZE, OSError(errno.EINTR, "interrupted"))]
        self.check(growth * 2 + steps(), EXPECTED)
        self.check(intr * 2 + steps(), EXPECTED)
        for index in (1, 2, 13, 21):
            repeat = [(steps()[index][0], OSError(errno.EINTR, "interrupted"))]
            self.check(steps()[:index] + repeat * 2 + steps()[index:], EXPECTED)
            self.check(steps()[:index] + repeat * 3)
        self.check(growth * 3)
        self.check(intr * 3)
        self.check([(SIZE, OSError(errno.EACCES, "denied"))])
        for hint in (0, CAP, CAP + 1):
            with self.subTest(size=hint):
                self.check([(SIZE, hint)])
        for value in (FULL, OVER, b"", FIRST[:-1], FIRST + b"x", OSError(errno.EPERM, "denied")):
            with self.subTest(value=type(value)):
                self.check([(SIZE, len(FIRST)), (TABLE, value)])

    def test_invalid_first_table_stops_before_paths(self):
        for idx, data in enumerate((
            ZERO, SERVICE, FIRST + ROOT, FIRST + ZERO, FIRST + CHILD,
            ROOT + row(0, 1, 0, 1), ROOT + row(0, 0, 9, 1),
            row(1, 0, 1, 0), row(1, 1, 0, 0), ROOT + row(8, 0, 0, 1),
            ROOT + row(-2, 1, 0, 1), ROOT + row(2, -1, 0, 1),
            ROOT + row(8, 9, 1, 2), ROOT + row(8, 8, 0, 1),
            ROOT + row(8, 9, 1, 1) + row(9, 8, 1, 1),
            ROOT + SERVICE + row(7, 82, 901, 0), ROOT + row(7, 1, 0xFFFFFFFF, 9),
            ROOT + row(7, 1, 2147483648, 1), ROOT + row(7, 1, 901, -1), ROOT + row(7, 1, 901, 1000000),
            ROOT + row(7, 1, 901, 1, sec=0), ROOT + row(7, 1, 901, 1, sec=-1),
            ROOT + row(7, 1, 901, 1, flags=0x6004),
            *(ROOT + row(7, 1, 901, 1, state=s) for s in (0, 1, 4, 5, 6, 255)),
        )):
            with self.subTest(example=idx):
                self.check(table(data))

    def test_every_exact_read_including_pid_one(self):
        for index, (op, data) in enumerate(steps()):
            if op[0] != "pid":
                continue
            for value in (b"", data[:-1], data + data, OVER, OSError(errno.ESRCH, "gone"),
                          OSError(errno.EPERM, "unreadable")):
                with self.subTest(index=index, failure=type(value)):
                    self.check(steps()[:index] + [(op, value)])

    def test_lifecycle_and_identity_at_each_side_of_path(self):
        for index in (5, 7, 14, 16):
            self.check(steps()[:index] + [(("pid", 1), row(1, 0, 0, 1, real=0, saved=0))])
        for index in (2, 4, 11, 13):
            for idx, changed in enumerate((
                row(9, 82, 901, 999999), row(7, 1, 901, 999999),
                row(7, 82, 900, 999999), row(7, 82, 901, 999998),
                row(7, 82, 901, 999999, real=906), row(7, 82, 901, 999999, saved=906),
                row(7, 82, 901, 999999, state=5), row(7, 82, 901, 999999, flags=0x6004),
                row(7, 82, 901, 999999, flags=4),
            )):
                with self.subTest(index=index, change=idx):
                    self.check(steps()[:index] + [(("pid", 7), changed)])
        ordinary = steps()
        ordinary[4] = (("pid", 7), row(7, 82, 901, 999999, state=3, flags=0x4044))
        self.check(ordinary, EXPECTED)

    def test_paths_are_mandatory_for_every_pid_and_every_pass(self):
        for index, (op, value) in enumerate(steps()):
            if op[0] != "path":
                continue
            with self.subTest(index=index):
                self.check(steps()[:index] + [(op, (0, b""))])
            if index >= 11:
                self.check(steps()[:index] + [(op, (6, b"/other\0"))])

    def test_unusable_bytes_or_count(self):
        invalid = [(-1, b""), (3, b"/ok"), (3, b"/ok!\0"), (4, b"/ok\0"), (2, b"/ok\0"),
                   (4095, b"/" + b"x" * 4094 + b"\0"), (4096, b"x" * 4096)]
        for raw in (b"/", b"x/y", b"//x", b"/x//y", b"/./x", b"/x/../y", b"/x/",
                    b"/ab\0cd", b"/\xff", b"/x\n", b"/x\x7f"):
            invalid.append((len(raw), raw + b"\0"))
        for idx, value in enumerate(invalid):
            with self.subTest(example=idx):
                self.check(steps()[:3] + [(("path", 7), value)])

    def test_last_table_can_only_veto(self):
        for idx, last in enumerate((
            LAST + row(91, 1, 0, 2), ROOT + ZERO + SERVICE, ROOT + CHILD + SERVICE,
            LAST + ROOT, LAST[:-1], ZERO + ROOT + CHILD + row(82, 1, 320, 2),
            ZERO + ROOT + SERVICE + row(7, 1, 901, 999999),
            ZERO + ROOT + CHILD + row(82, 1, 321, 1),
            ZERO + ROOT + CHILD + row(82, 1, 320, 1, state=5),
            ZERO + ROOT + CHILD + row(82, 1, 320, 1, real=909),
            ZERO + ROOT + CHILD + row(82, 1, 320, 1, saved=909),
            ZERO + ROOT + CHILD + row(82, 1, 320, 1, flags=4),
        )):
            with self.subTest(example=idx):
                self.check(steps()[:-2] + table(last))
        self.check(steps()[:-1] + [(TABLE, OSError(errno.ENOMEM, "late growth"))])
        self.check(steps()[:-2] + [(SIZE, OSError(errno.EPERM, "unavailable"))])
