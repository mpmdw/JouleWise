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


def boundaries(intervals=3, *, child_pids=None, gap_ns=60 * fx.NS):
    ctx, snaps = fx.make_sequence([0] * intervals, gap_ns=gap_ns)
    pids = child_pids or [600 + i for i in range(intervals + 1)]
    records = []
    for i, snap in enumerate(snaps):
        init, owner, foreign = snap["processes"]
        a, b, c = (p["birth_us"] for p in (init, owner, foreign))
        root, zero = kernel(1, 0, 0, a), kernel(0, 0, 0, a)
        worker = kernel(410, 1, NOBODY, c)
        pid = pids[i]
        start = snap["started"]

        def stamp(ns, base=start):
            return [n + ns for n in base]

        born = start[0] // 1000 + 1501
        records.append(dict(
            boot_before=fx.BOOT, boot_after=fx.BOOT, started=start,
            spawn_before=stamp(1_000_987), spawn_after=stamp(2_000_123),
            identified=stamp(3_000_000), reaped=stamp(19_000_000), finished=snap["finished"],
            before=worker + root + kernel(301, 1, UID, b) + zero,
            after=zero + kernel(301, 1, UID, b, state=3) + root + worker,
            argv=["/bin/ps", "-Ao", "pid=,ppid=,uid=,time=,pcpu="],
            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, pid=pid,
            child=kernel(pid, 301, 0, born, real=UID), waited=[pid, 0],
            stdout=OWNER + f" {pid} 301 0 0:00.01 7.2\n".encode() + FOREIGN + INIT, stderr=b"",
        ))
    return ctx, records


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


class Sequence(unittest.TestCase):
    """Frozen v2 sequence contract for scripts.t17_cpu_source.sequence."""

    SCHEMA = "joulewise.t17.s0.a1.cpu_source_sequence.v1"

    def setUp(self):
        self.assertIsNotNone(source, "missing scripts.t17_cpu_source")
        self.seq = getattr(source, "sequence", None)
        self.assertIsNotNone(self.seq, "missing scripts.t17_cpu_source.sequence")

    def call(self, ctx, records):
        saved = deepcopy((ctx, records))
        buf = io.StringIO()
        with ExitStack() as stack, redirect_stdout(buf), redirect_stderr(buf):
            forbidden = fx.IMPURE + ("ctypes.CDLL", "time.clock_gettime_ns", "os.waitpid")
            guards = [stack.enter_context(patch(k, side_effect=AssertionError(k))) for k in forbidden]
            result = self.seq(ctx, records)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual((ctx, records), saved)
        self.assertEqual(buf.getvalue(), "")
        return result

    def test_sequence_success_provenance_isolation_and_bounds(self):
        ctx, recs = boundaries(3)
        snaps = [source.snapshot(ctx, r) for r in recs]
        want_proj = t17_cpu.project(ctx, snaps)
        want_sources = [s["source_sha256"] for s in snaps]
        wire = json.dumps([self.SCHEMA, ctx, want_sources], sort_keys=True,
                          separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
        want_sha = hashlib.sha256(wire).hexdigest()

        result = self.call(ctx, recs)
        self.assertEqual(result, dict(
            schema=self.SCHEMA,
            projection=want_proj,
            sources=want_sources,
            sequence_sha256=want_sha,
        ))
        # Mutating returned values never mutates inputs.
        result["sources"].clear()
        result["projection"]["census"][0]["start"][0] = 0
        self.assertEqual(len(recs), 4)
        self.assertGreater(recs[0]["finished"][0], 0)

        # Any byte difference in raw evidence changes sources[i] and sequence_sha256.
        alt = deepcopy(recs)
        alt[1]["stdout"] = b" " + alt[1]["stdout"]
        alt_res = self.call(ctx, alt)
        self.assertIsNotNone(alt_res)
        self.assertNotEqual(alt_res["sources"][1], want_sources[1])
        self.assertNotEqual(alt_res["sequence_sha256"], want_sha)

        # Require exact list of >= 4 valid records; no tuples, subclasses, duplicates or dropped boundaries.
        class _SubList(list):
            pass

        for bad in (None, [], recs[:3], tuple(recs), _SubList(recs), recs + [deepcopy(recs[-1])]):
            self.assertIsNone(self.call(ctx, bad))
        bad_member = deepcopy(recs)
        bad_member[2]["stderr"] = b"err"
        self.assertIsNone(self.call(ctx, bad_member))

    def test_global_inner_stamp_raw_minus_monotonic_cap_and_clocks(self):
        # Strictly advancing clocks across 4 records; endpoints have 0 offset while S0 inner
        # spawn_before is +50 ms and S1 inner identified is -50 ms (global range 100 ms passes, +1 ns refuses).
        for extra_ns, should_pass in ((0, True), (1, False)):
            ctx, recs = boundaries(3, gap_ns=61 * fx.NS)
            # S0: spawn_before raw += 50 ms (+50 ms offset); spawn_after..finished mono,raw += 50 ms (0 offset).
            recs[0]["spawn_before"][2] += 50_000_000
            for key in ("spawn_after", "identified", "reaped", "finished"):
                recs[0][key][1] += 50_000_000
                recs[0][key][2] += 50_000_000
            # S1: identified mono += 50 ms + extra (-50 ms - extra offset); reaped,finished raw += 50 ms + extra (0 offset).
            shift = 50_000_000 + extra_ns
            for key in ("identified", "reaped", "finished"):
                recs[1][key][1] += shift
            for key in ("reaped", "finished"):
                recs[1][key][2] += shift
            # Confirm every single boundary alone still passes snapshot() and unchanged t17_cpu.project().
            snaps = [source.snapshot(ctx, r) for r in recs]
            self.assertTrue(all(s is not None for s in snaps))
            self.assertIsNotNone(t17_cpu.project(ctx, snaps))
            self.assertEqual(self.call(ctx, recs) is not None, should_pass, f"extra_ns={extra_ns}")

        # A boot mismatch refuses even if every time interval is sound.
        ctx, recs = boundaries(3)
        bad_boot = deepcopy(recs)
        bad_boot[2]["boot_after"] = "00000000-0000-4000-a000-000000000001"
        self.assertIsNone(self.call(ctx, bad_boot))

    def test_minimum_window_on_each_clock_in_nanoseconds(self):
        for k in (0, 1):
            for delta in (-1, 0):
                with self.subTest(clock=k, delta=delta):
                    ctx, records = boundaries(3)
                    records[1]["started"][k] += delta
                    gap = records[1]["started"][k] - records[0]["finished"][k]
                    self.assertEqual(gap, 60_000_000_000 + delta)
                    self.assertTrue(all(source.snapshot(ctx, r) is not None for r in records))
                    self.assertEqual(self.call(ctx, records) is not None, delta == 0)
        ctx, records = boundaries(3)
        records[1]["started"][2] = records[0]["finished"][2] - 1
        self.assertIsNone(self.call(ctx, records))

    def test_consecutive_live_pid_replacement_checks_the_prior_reap_time(self):
        for delta_us in (-1, 0, 1):
            with self.subTest(delta_us=delta_us):
                ctx, records = boundaries(3)
                old = records[0]["started"][0] // 1000 - 10_000
                new = records[0]["reaped"][0] // 1000 + delta_us
                self.assertGreater(new, old)
                for i, rec in enumerate(records):
                    extra = kernel(920, 1, UID, new if i else old)
                    rec["before"] += extra
                    rec["after"] += extra
                    rec["stdout"] += b" 920 1 901 0:00.00 0.0\n"
                snaps = [source.snapshot(ctx, rec) for rec in records]
                self.assertTrue(all(s is not None for s in snaps))
                self.assertIsNotNone(t17_cpu.project(ctx, snaps))
                self.assertEqual(self.call(ctx, records) is not None, delta_us >= 0)

    def test_fewer_boundaries_change_the_authenticated_sequence(self):
        # A long gap alone does not tell the adapter an interior record is missing.
        ctx, records = boundaries(5)
        full = self.call(ctx, records)
        short = self.call(ctx, records[:2] + records[3:])
        self.assertIsNotNone(full)
        self.assertIsNotNone(short)
        self.assertEqual(short["sources"], full["sources"][:2] + full["sources"][3:])
        self.assertNotEqual(full["sequence_sha256"], short["sequence_sha256"])

    def test_reaped_observer_never_reappears_and_strict_pid_reuse(self):
        # S1's observer PID 921 prints 30.0%, is reaped and absent from S1.after.
        # Repeating exact (921, birth_1) as a quiet live row in S2 fools t17_cpu.project alone,
        # but sequence() must refuse it.
        ctx, recs = boundaries(4, child_pids=[600, 921, 602, 603, 604])
        recs[1]["stdout"] = recs[1]["stdout"].replace(b" 921 301 0 0:00.01 7.2\n", b" 921 301 0 0:00.01 30.0\n")
        birth_921 = recs[1]["started"][0] // 1000 + 1501
        zombie_clone = kernel(921, 301, 0, birth_921, real=UID, saved=0)
        forged = deepcopy(recs)
        forged[2]["before"] += zombie_clone
        forged[2]["after"] += zombie_clone
        forged[2]["stdout"] += b" 921 301 0 0:00.01 0.0\n"
        snaps_forged = [source.snapshot(ctx, r) for r in forged]
        self.assertTrue(all(s is not None for s in snaps_forged))
        # Unchanged reducer alone sees survival and admits [1, 2, 3]; sequence() must reject!
        self.assertIsNotNone(t17_cpu.project(ctx, snaps_forged))
        self.assertIsNone(self.call(ctx, forged))

        # Also test same-microsecond reap (spawn_before == spawn_after == identified == reaped ->
        # birth_921 == reaped1_us), isolating the reaped-identity / strict b > dead_max_birth check
        # from the b >= reaped_us floor.
        same_us = deepcopy(recs)
        t_us = list(same_us[1]["spawn_before"])
        for k in ("spawn_after", "identified", "reaped"):
            same_us[1][k] = list(t_us)
        b_eq = t_us[0] // 1000
        same_us[1]["child"] = kernel(921, 301, 0, b_eq, real=UID, saved=0)
        clone_eq = kernel(921, 301, 0, b_eq, real=UID, saved=0)
        same_us[2]["before"] += clone_eq
        same_us[2]["after"] += clone_eq
        same_us[2]["stdout"] += b" 921 301 0 0:00.01 0.0\n"
        self.assertIsNotNone(t17_cpu.project(ctx, [source.snapshot(ctx, r) for r in same_us]))
        self.assertIsNone(self.call(ctx, same_us))

        # Delayed reappearance of a quiet reaped observer (S0 observer reappearing live in S2) also refuses.
        ctx4, recs4 = boundaries(3)
        birth_600 = recs4[0]["started"][0] // 1000 + 1501
        reappear = deepcopy(recs4)
        clone_600 = kernel(600, 301, 0, birth_600, real=UID, saved=0)
        reappear[2]["before"] += clone_600
        reappear[2]["after"] += clone_600
        reappear[2]["stdout"] += b" 600 301 0 0:00.01 0.0\n"
        self.assertIsNone(self.call(ctx4, reappear))

        # Reusing prior observer PID with birth_us <= prior birth or < prior reaped_us refuses.
        reaped0_us = recs4[0]["reaped"][0] // 1000
        for bad_birth in (birth_600 - 1, birth_600, birth_600 + 1, reaped0_us - 1):
            bad_reuse = deepcopy(recs4)
            row_bad = kernel(600, 1, UID, bad_birth)
            bad_reuse[1]["before"] += row_bad
            bad_reuse[1]["after"] += row_bad
            bad_reuse[1]["stdout"] += b" 600 1 901 0:00.00 0.0\n"
            self.assertIsNone(self.call(ctx4, bad_reuse), f"bad_birth={bad_birth}")

        # Genuine PID reuse of prior observer PID at birth_us == reaped0_us (> birth_600) passes!
        good_reuse = deepcopy(recs4)
        row_ok = kernel(600, 1, UID, reaped0_us)
        for i in (1, 2, 3):
            good_reuse[i]["before"] += row_ok
            good_reuse[i]["after"] += row_ok
            good_reuse[i]["stdout"] += b" 600 1 901 0:00.00 0.0\n"
        self.assertIsNotNone(self.call(ctx4, good_reuse))

        # Reusing the same observer PID across all 4 boundaries (strictly later births) passes when quiet,
        # and still enforces carry-over departure veto when an earlier observer offended.
        ctx_same, recs_same = boundaries(3, child_pids=[600, 600, 600, 600])
        self.assertIsNotNone(self.call(ctx_same, recs_same))

        ctx_hot5, recs_hot5 = boundaries(4, child_pids=[600, 600, 600, 600, 600])
        recs_hot5[1]["stdout"] = recs_hot5[1]["stdout"].replace(b" 600 301 0 0:00.01 7.2\n", b" 600 301 0 0:17.99 7.2\n")
        self.assertIsNone(self.call(ctx_hot5, recs_hot5))

        ctx_hot6, recs_hot6 = boundaries(5, child_pids=[600, 600, 600, 600, 600, 600])
        recs_hot6[1]["stdout"] = recs_hot6[1]["stdout"].replace(b" 600 301 0 0:00.01 7.2\n", b" 600 301 0 0:17.99 7.2\n")
        res_hot6 = self.call(ctx_hot6, recs_hot6)
        self.assertIsNotNone(res_hot6)
        self.assertEqual(res_hot6["projection"]["qualifying_indices"], [2, 3, 4])

    def test_history_collisions_observer_vs_prior_live_and_raw_pid0(self):
        # Prior live process (920, b_live) departs before S1; S1's observer legitimately reuses PID 920
        # with strictly later birth -> passes when quiet; refuses carry-over if (920, b_live) offended!
        ctx, recs = boundaries(3, child_pids=[600, 920, 602, 603])
        live_b = recs[0]["started"][0] // 1000 - 10_000
        k920 = kernel(920, 1, UID, live_b)
        recs[0]["before"] += k920
        recs[0]["after"] += k920
        recs[0]["stdout"] += b" 920 1 901 0:00.05 1.0\n"
        self.assertIsNotNone(self.call(ctx, recs))

        # Offending live (920, b_live) in S1 departs before S2 where S2's observer reuses PID 920 quietly ->
        # interval 1 fails carry-over departure, so 5-record sequence refuses!
        ctx5, recs5 = boundaries(4, child_pids=[600, 601, 920, 603, 604])
        for i in (0, 1):
            recs5[i]["before"] += k920
            recs5[i]["after"] += k920
            pcpu = b"30.0" if i == 1 else b"0.0"
            recs5[i]["stdout"] += b" 920 1 901 0:00.05 " + pcpu + b"\n"
        self.assertIsNone(self.call(ctx5, recs5))

        # New live process absent from S0.after cannot predate S0.reaped (reaped0_us - 1 refuses, reaped0_us passes).
        ctx_n, recs_n = boundaries(3)
        reaped0_us = recs_n[0]["reaped"][0] // 1000
        for b_us, should_pass in ((reaped0_us - 1, False), (reaped0_us, True)):
            cand = deepcopy(recs_n)
            k_new = kernel(777, 1, UID, b_us)
            for i in (1, 2, 3):
                cand[i]["before"] += k_new
                cand[i]["after"] += k_new
                cand[i]["stdout"] += b" 777 1 901 0:00.00 0.0\n"
            self.assertEqual(self.call(ctx_n, cand) is not None, should_pass, f"b_us={b_us}")

        # Raw kernel PID 0 sentinel continuity even when omitted from stdout across all boundaries.
        ctx_z, recs_z = boundaries(3)
        self.assertIsNotNone(self.call(ctx_z, recs_z))
        # Drop PID 0 permanently from raw before/after in S1..S3 (omitted from stdout -> invisible to t17_cpu.project).
        drop_z = deepcopy(recs_z)
        for i in (1, 2, 3):
            drop_z[i]["before"] = drop_z[i]["before"][:-648]
            drop_z[i]["after"] = drop_z[i]["after"][648:]
        self.assertIsNotNone(t17_cpu.project(ctx_z, [source.snapshot(ctx_z, r) for r in drop_z]))
        self.assertIsNone(self.call(ctx_z, drop_z))
        # Mutate raw PID 0 birth_us in S1 (still omitted from stdout).
        drift_z = deepcopy(recs_z)
        alt_zero = kernel(0, 0, 0, recs_z[0]["started"][0] // 1000 - 500)
        drift_z[1]["before"] = drift_z[1]["before"][:-648] + alt_zero
        drift_z[1]["after"] = alt_zero + drift_z[1]["after"][648:]
        self.assertIsNone(self.call(ctx_z, drift_z))
