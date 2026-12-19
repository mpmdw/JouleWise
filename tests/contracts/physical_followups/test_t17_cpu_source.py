"""Prospective T17 CPU source. Synthetic bytes only. Never acquire evidence."""

from contextlib import ExitStack, redirect_stdout, redirect_stderr
from copy import deepcopy
import hashlib
from importlib import import_module
import io
import json
import unittest
from unittest.mock import patch

from scripts import t17_cpu
from tests.contracts.physical_followups import test_t17_cpu as fx
from tests.contracts.physical_followups.test_t17_pidreader import row

MODULE = "scripts.t17_cpu_source"
try:
    source = import_module(MODULE)
except ModuleNotFoundError as error:
    if error.name != MODULE:
        raise
    source = None

UID, NOBODY = fx.UID, fx.NOBODY_UID
SENTINEL = b" 0 0 0 123:45.67 3.4\n"
FOREIGN = b" 410  1 -2  1:01.09 4.1\n"
OWNER = b" 301 1 901 0:00.10 0.5\n"
INIT = b" 1 0 0 0:00.50 0.0\n"


def kernel(pid, parent, uid, birth, **kw):
    sec, usec = divmod(birth, 1_000_000)
    return row(pid, parent, uid, usec, sec=sec, **{"real": uid, "saved": uid, **kw})


def boundary(i=0):
    ctx, snaps = fx.make_sequence([0, 0, 0])
    snap = snaps[i]
    init, owner, foreign = snap["processes"]
    a, b, c = (p["birth_us"] for p in (init, owner, foreign))
    root, zero = kernel(1, 0, 0, a), kernel(0, 0, 0, a)
    worker = kernel(410, 1, NOBODY, c)
    pid = 600 + i
    start = snap["started"]

    def stamp(ns):
        return [n + ns for n in start]

    born = start[0] // 1000 + 1501
    rec = dict(boot_before=fx.BOOT, boot_after=fx.BOOT, started=start,
               spawn_before=stamp(1_000_987), spawn_after=stamp(2_000_123),
               identified=stamp(3_000_000), reaped=stamp(19_000_000), finished=snap["finished"],
               before=worker + root + kernel(301, 1, UID, b) + zero,
               after=zero + kernel(301, 1, UID, b, state=3) + root + worker,
               argv=["/bin/ps", "-Ao", "pid=,ppid=,uid=,time=,pcpu="],
               env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, pid=pid,
               child=kernel(pid, 301, 0, born, real=UID), waited=[pid, 0],
               stdout=OWNER + f" {pid} 301 0 0:00.01 7.2\n".encode() + FOREIGN + INIT, stderr=b"")
    expected = [dict(owner, pcpu="0.5", cpu_ns=100_000_000),
                dict(pid=pid, ppid=301, uid=0, birth_us=born, pcpu="7.2", cpu_ns=10_000_000),
                dict(foreign, uid=NOBODY, pcpu="4.1", cpu_ns=61_090_000_000),
                dict(init, pcpu="0.0", cpu_ns=500_000_000)]
    return ctx, rec, dict(snap, processes=expected)


class ProjectionControl(unittest.TestCase):
    def test_expected_observer_rows_fit_unchanged_reducer(self):
        ctx, _, _ = boundary()
        projected = t17_cpu.project(ctx, [boundary(i)[2] for i in range(4)])
        self.assertEqual(projected["qualifying_indices"], [0, 1, 2])
        self.assertEqual([v["top_foreign_pct"] for v in projected["census"]], [7.2] * 3)


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(source, "missing scripts.t17_cpu_source.snapshot")
        self.ctx, self.rec, self.want = boundary()

    def call(self, **changes):
        record = dict(self.rec, **changes)
        saved = deepcopy((self.ctx, record))
        buf = io.StringIO()
        with ExitStack() as stack, redirect_stdout(buf), redirect_stderr(buf):
            forbidden = fx.IMPURE + ("ctypes.CDLL", "time.clock_gettime_ns", "os.waitpid")
            guards = [stack.enter_context(patch(k, side_effect=AssertionError(k))) for k in forbidden]
            result = source.snapshot(self.ctx, record)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual((self.ctx, record), saved)
        self.assertEqual(buf.getvalue(), "")
        return result

    def reject(self, key, *values):
        for i, value in enumerate(values):
            with self.subTest(key=key, variant=i):
                self.assertIsNone(self.call(**{key: value}))

    def test_exact_snapshot_source_binding_and_isolation(self):
        raw = self.rec
        encoded = dict(raw)
        for key in ("before", "after", "child", "stdout", "stderr"):
            encoded[key] = hashlib.sha256(raw[key]).hexdigest()
        parts = ["joulewise.t17.s0.a1.cpu_source.v1", self.ctx, encoded]
        wire = json.dumps(parts, sort_keys=True, separators=(",", ":")).encode("ascii")
        self.want["source_sha256"] = hashlib.sha256(wire).hexdigest()
        result = self.call()
        self.assertEqual(result, self.want)
        self.assertNotEqual(self.call(stdout=b" " + raw["stdout"])["source_sha256"], result["source_sha256"])
        result["started"][0] = 0
        self.assertGreater(raw["started"][0], 0)

    def test_only_real_kernel_cpu_and_optional_unprinted_sentinel(self):
        self.assertEqual(len(self.call()["processes"]), 4)
        data = self.rec["stdout"] + SENTINEL
        init = self.want["processes"][-1]
        self.assertEqual(self.call(stdout=data)["processes"][-1],
                         dict(init, pid=0, pcpu="3.4", cpu_ns=7_425_670_000_000))
        self.rec["before"] = self.rec["before"][:-648]
        self.assertIsNone(self.call())
        self.rec["after"] = self.rec["after"][648:]
        self.assertEqual(len(self.call()["processes"]), 4)
        self.assertIsNone(self.call(stdout=data))

    def test_no_exemption_real_projection(self):
        for who in (b"7.2", b"0.5", b"4.1", b"0.0", b"3.4"):
            with self.subTest(who=who):
                snaps = []
                for i in range(4):
                    self.ctx, self.rec, _ = boundary(i)
                    data = self.rec["stdout"] + SENTINEL
                    if i == 3:
                        field = b" " + who + b"\n"
                        self.assertEqual(data.count(field), 1)
                        data = data.replace(field, b" 30.0\n")
                    snap = self.call(stdout=data)
                    self.assertIsNotNone(snap)
                    snaps.append(snap)
                self.assertIsNone(t17_cpu.project(self.ctx, snaps))

    def test_actual_time_quantum_at_cutoff(self):
        seq = []
        for i in range(4):
            self.ctx, self.rec, _ = boundary(i)
            seq.append(self.call())
        self.assertIsNotNone(t17_cpu.project(self.ctx, seq))
        for time, passes in ((b"1:19.07", True), (b"1:19.08", False)):
            seq[-1] = self.call(stdout=self.rec["stdout"].replace(b"1:01.09", time))
            self.assertIsNotNone(seq[-1])
            self.assertEqual(t17_cpu.project(self.ctx, seq) is not None, passes)

    def test_observer_identity_is_positive_exact_and_live(self):
        born = self.want["processes"][1]["birth_us"]
        child = self.rec["child"]
        self.reject("child", None, child[:-1], child + child,
                    kernel(601, 301, 0, born, real=UID), kernel(600, 1, 0, born, real=UID),
                    kernel(600, 301, UID, born), kernel(600, 301, 0, born),
                    kernel(600, 301, UID, born, real=UID, saved=0),
                    kernel(600, 301, 0, born, real=UID, saved=UID))
        for updates in (dict(state=5, flags=0x6000), dict(state=4), dict(flags=0), dict(flags=0x6000)):
            self.reject("child", kernel(600, 301, 0, born, real=UID, **updates))
        for key, offset in (("spawn_before", -1), ("spawn_after", 1)):
            edge = self.rec[key][0] // 1000
            self.assertIsNotNone(self.call(child=kernel(600, 301, 0, edge, real=UID)))
            self.reject("child", kernel(600, 301, 0, edge + offset, real=UID))
        self.reject("pid", 0, 301, 601, True)
        self.reject("waited", [601, 0], [600, 1], [600, False], None)
        self.reject("stderr", b"warning", "", None)

    def test_bijection_and_every_uid(self):
        data = self.rec["stdout"]
        self.reject("stdout", data + OWNER, data + b" 602 301 0 0:00.00 0.0\n",
                    data.replace(FOREIGN, b""), data.replace(INIT, b""), data.replace(OWNER, b""),
                    OWNER + FOREIGN + INIT, data.replace(b"600 301 0", b"600 301 901"),
                    data.replace(b"600 301", b"600 1"), data.replace(b"410  1", b"410  301"),
                    data.replace(b"-2", b"0"))
        for key in ("before", "after"):
            self.reject(key, self.rec[key] + self.rec["child"], self.rec[key] + self.rec[key])

    def test_no_churn_or_lifecycle_substitution(self):
        before, after = self.rec["before"], self.rec["after"]
        born = self.want["processes"][2]["birth_us"]
        self.reject("before", before[648:], before[:-1], before + kernel(900, 1, UID, born))
        self.reject("after", after[:-648], after + b"\x00", after + kernel(900, 1, UID, born))
        for replacement in (kernel(410, 1, NOBODY, born + 1), kernel(410, 301, NOBODY, born),
                            kernel(410, 1, UID, born), kernel(410, 1, NOBODY, born, flags=0),
                            kernel(410, 1, NOBODY, born, state=5), kernel(410, 1, NOBODY, born, real=UID)):
            self.reject("after", after[:-648] + replacement)
        owner_birth = self.ctx["owner"]["birth_us"]
        for extra in (dict(real=0), dict(saved=0), dict(state=5), dict(flags=0x6000)):
            owner = kernel(301, 1, UID, owner_birth, **extra)
            self.assertIsNone(self.call(before=before[:1296] + owner + before[-648:],
                                        after=after[:648] + owner + after[1296:]))
        self.ctx["owner"]["birth_us"] += 1
        self.assertIsNone(self.call())

    def test_ascii_grammar_precision_and_bounds(self):
        raw = self.rec["stdout"]
        self.reject("stdout", b"", raw[:-1], raw + b"\n", b"PID\n" + raw, raw + b"\r\n",
                    raw.replace(FOREIGN, FOREIGN[:-1] + b" tool\n"), bytearray(raw),
                    b" " * 10_000_000 + raw, raw.replace(b"  ", b"\t"))
        for field, bad in ((b"-2", (b"-1", b"-02", b"4294967294", b"4294967296", b"+0")),
                           (b"1:01.09", (b"-", b"1:01", b"1:01.9", b"1:60.00", b"1:01:00.00",
                                          b"1:01.090", b"153722867:16.86")),
                           (b"4.1", (b"N/A", b"4", b"-0.0", b"4.10", b"4e1", b"4,1", b"4.\xff",
                                     b"1" * 63 + b".0"))):
            self.reject("stdout", *(raw.replace(field, x) for x in bad))
        result = self.call(stdout=raw.replace(b"1:01.09", b"153722867:16.85"))
        self.assertEqual(result["processes"][2]["cpu_ns"], 9_223_372_036_850_000_000)

    def test_scope_clocks_and_exact_invocation(self):
        self.reject("argv", tuple(self.rec["argv"]), self.rec["argv"] + ["args="],
                    ["ps", *self.rec["argv"][1:]])
        self.reject("env", {"LC_ALL": "C"}, dict(self.rec["env"], LC_ALL="en_US.UTF-8"))
        self.reject("boot_before", "00000000-0000-4000-a000-000000000001")
        self.reject("boot_after", "00000000-0000-4000-a000-000000000001")
        self.reject("identified", self.rec["started"], self.rec["finished"], [True, 1, 1])
        end = self.rec["finished"].copy()
        end[2] += 100_000_001
        self.reject("finished", end)
        self.reject("clear", True)
        self.reject("started", tuple(self.rec["started"]), [0, 1, 1])
        self.reject("before", None, bytearray(self.rec["before"]))
        for key in list(self.rec):
            value = self.rec.pop(key)
            with self.subTest(missing=key):
                self.assertIsNone(self.call())
            self.rec[key] = value
        self.ctx["network_off_ns"] = self.rec["started"][:2]
        self.assertIsNone(self.call())
