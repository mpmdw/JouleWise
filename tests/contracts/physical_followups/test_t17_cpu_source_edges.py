"""Additional synthetic edge tests for scripts.t17_cpu_source.snapshot.

Public-safe, pure in-memory tests only. No host probes, live processes,
OS reads, real identifiers, network, or filesystem writes.
"""

from __future__ import annotations

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
from importlib import import_module
import io
import unittest
from unittest.mock import patch

from scripts import t17_cpu
from tests.contracts.physical_followups import test_t17_cpu as cpu_fx
from tests.contracts.physical_followups import test_t17_cpu_source as src_fx

MODULE = "scripts.t17_cpu_source"
try:
    source = import_module(MODULE)
except ModuleNotFoundError as error:
    if error.name != MODULE:
        raise
    source = None


class _SubDict(dict):
    pass


class _SubList(list):
    pass


class _SubInt(int):
    pass


class _SubStr(str):
    pass


class _SubBytes(bytes):
    pass


class CpuSourceEdgeCases(unittest.TestCase):
    """Focused edge probes for extreme split values, fake types, bytes and DAGs."""

    def setUp(self):
        self.assertIsNotNone(source, "missing scripts.t17_cpu_source.snapshot")
        self.ctx, self.rec, self.want = src_fx.boundary()

    def call(self, ctx=None, rec=None, **changes):
        c = self.ctx if ctx is None else ctx
        if rec is None:
            r = dict(self.rec, **changes)
        else:
            self.assertFalse(changes)
            r = rec
        saved = deepcopy((c, r))
        buf = io.StringIO()
        with ExitStack() as stack, redirect_stdout(buf), redirect_stderr(buf):
            forbidden = cpu_fx.IMPURE + ("ctypes.CDLL", "time.clock_gettime_ns", "os.waitpid")
            guards = [stack.enter_context(patch(k, side_effect=AssertionError(k))) for k in forbidden]
            result = source.snapshot(c, r)
        for guard in guards:
            guard.assert_not_called()
        self.assertEqual((c, r), saved)
        self.assertEqual(buf.getvalue(), "")
        return result

    def test_extreme_split_values_canonical_decimals_and_controls(self):
        raw = self.rec["stdout"]
        # Leading zeros in canonical PID/PPID/UID and non-space controls refuse.
        for old, bad_vals in (
            (b" 301 ", (b" 0301 ", b" +301 ", b" -301 ")),
            (b" 1 ", (b" 01 ", b" 001 ")),
            (b" 901 ", (b" 0901 ", b" +901 ")),
            (b" 0 ", (b" 00 ", b" -0 ")),
        ):
            for bad in bad_vals:
                self.assertIsNone(self.call(stdout=raw.replace(old, bad, 1)))
        for bad_ws in (b"\t", b"\v", b"\f", b"\r", b"\x00", b"\xa0"):
            self.assertIsNone(self.call(stdout=bad_ws + raw))
            self.assertIsNone(self.call(stdout=raw[:-1] + bad_ws + b"\n"))
        # Blank spaces-only line refuses; outer ASCII spaces on valid rows pass.
        self.assertIsNone(self.call(stdout=raw + b"   \n"))
        padded = b"   " + raw.replace(b"\n", b"   \n   ")[:-3]
        self.assertIsNotNone(self.call(stdout=padded))

        # Exact 64-byte pcpu passes; 65-byte refuses.
        self.assertIsNotNone(self.call(stdout=raw.replace(b"4.1", b"1" * 62 + b".0")))
        self.assertIsNone(self.call(stdout=raw.replace(b"4.1", b"1" * 63 + b".0")))

        # TIME 0:00.00 passes; 10-digit minutes and 9-digit int64 overflow refuse.
        self.assertEqual(self.call(stdout=raw.replace(b"1:01.09", b"0:00.00"))["processes"][2]["cpu_ns"], 0)
        for bad_time in (b"1000000000:00.00", b"999999999:59.99"):
            self.assertIsNone(self.call(stdout=raw.replace(b"1:01.09", bad_time)))

        # Exact stdout size limit: 9,999,999 bytes passes; 10,000,000 bytes refuses.
        pad_ok = b" " * (9_999_999 - len(raw)) + raw
        self.assertEqual(len(pad_ok), 9_999_999)
        self.assertIsNotNone(self.call(stdout=pad_ok))
        self.assertIsNone(self.call(stdout=b" " + pad_ok))

        # Hostile line flood under 10 MB aborts immediately.
        self.assertIsNone(self.call(stdout=raw + src_fx.OWNER * 2000))

        # Max valid PID/UID (2147483647) accepted; 2147483648 rejected.
        born = self.want["processes"][2]["birth_us"]
        top_id = 2_147_483_647
        top_k = src_fx.kernel(top_id, 1, top_id, born)
        before_max = self.rec["before"] + top_k
        after_max = self.rec["after"] + top_k
        row_max = f"{top_id} 1 {top_id} 0:00.00 0.0\n".encode()
        res_max = self.call(before=before_max, after=after_max, stdout=raw + row_max)
        self.assertIsNotNone(res_max)
        self.assertEqual(res_max["processes"][-1]["pid"], top_id)
        self.assertEqual(res_max["processes"][-1]["uid"], top_id)
        self.assertIsNone(self.call(before=before_max, after=after_max,
                                    stdout=raw + b"2147483648 1 0 0:00.00 0.0\n"))

    def test_fake_tuples_subclasses_untrusted_bytes_and_status_loss(self):
        # Fake tuples and built-in subclasses rejected everywhere (no coercion).
        for stamp_key in ("started", "spawn_before", "spawn_after", "identified", "reaped", "finished"):
            self.assertIsNone(self.call(**{stamp_key: tuple(self.rec[stamp_key])}))
            self.assertIsNone(self.call(**{stamp_key: _SubList(self.rec[stamp_key])}))
            bad_int = list(self.rec[stamp_key])
            bad_int[0] = _SubInt(bad_int[0])
            self.assertIsNone(self.call(**{stamp_key: bad_int}))

        self.assertIsNone(self.call(rec=_SubDict(self.rec)))
        sub_key_rec = {(_SubStr(k) if k == "boot_before" else k): v for k, v in self.rec.items()}
        self.assertIsNone(self.call(rec=sub_key_rec))
        self.assertIsNone(self.call(ctx=_SubDict(self.ctx)))
        self.assertIsNone(self.call(argv=tuple(self.rec["argv"])))
        self.assertIsNone(self.call(argv=_SubList(self.rec["argv"])))
        self.assertIsNone(self.call(argv=[_SubStr(self.rec["argv"][0]), *self.rec["argv"][1:]]))
        self.assertIsNone(self.call(env=_SubDict(self.rec["env"])))
        self.assertIsNone(self.call(env={_SubStr("LC_ALL"): "C", "PATH": "/usr/bin:/bin"}))
        self.assertIsNone(self.call(env={"LC_ALL": _SubStr("C"), "PATH": "/usr/bin:/bin"}))
        self.assertIsNone(self.call(boot_before=_SubStr(self.rec["boot_before"])))
        self.assertIsNone(self.call(boot_after=_SubStr(self.rec["boot_after"])))
        self.assertIsNone(self.call(pid=_SubInt(self.rec["pid"])))
        self.assertIsNone(self.call(waited=tuple(self.rec["waited"])))
        self.assertIsNone(self.call(waited=[self.rec["pid"], False]))
        self.assertIsNone(self.call(waited=[self.rec["pid"], _SubInt(0)]))

        # Non-zero wait status (signal / shifted exit / stopped) never treated as clean.
        for bad_status in (1, 9, 15, 0x7F, 256, -1):
            self.assertIsNone(self.call(waited=[self.rec["pid"], bad_status]))

        # Untrusted byte-like containers (bytearray, memoryview, bytes subclass) refused.
        for key in ("before", "after", "child", "stdout", "stderr"):
            blob = self.rec[key]
            for wrapper in (bytearray, memoryview, _SubBytes):
                # Do not deepcopy memoryview inside call helper; test directly.
                rec = dict(self.rec, **{key: wrapper(blob)})
                self.assertIsNone(source.snapshot(self.ctx, rec))

    def test_dag_topology_and_spawn_before_birth_cutoff(self):
        born = self.want["processes"][1]["birth_us"]
        owner_b = self.ctx["owner"]["birth_us"]
        raw = self.rec["stdout"]

        # Valid 3-deep DAG under owner: 1 -> 301 -> 701 -> 702 -> 703.
        n1 = src_fx.kernel(701, 301, src_fx.UID, owner_b + 10)
        n2 = src_fx.kernel(702, 701, src_fx.UID, owner_b + 20)
        n3 = src_fx.kernel(703, 702, src_fx.UID, owner_b + 30)
        extra_out = (b" 701 301 901 0:00.00 0.0\n"
                     b" 702 701 901 0:00.00 0.0\n"
                     b" 703 702 901 0:00.00 0.0\n")
        res = self.call(before=self.rec["before"] + n1 + n2 + n3,
                        after=self.rec["after"] + n3 + n2 + n1,
                        stdout=raw + extra_out)
        self.assertIsNotNone(res)
        self.assertEqual([p["pid"] for p in res["processes"][-3:]], [701, 702, 703])

        # Disconnected cycle (701 <-> 702), self-loop (701 -> 701), orphan (ppid=999),
        # and child born before parent all refuse.
        cyc = src_fx.kernel(701, 702, 0, owner_b + 10) + src_fx.kernel(702, 701, 0, owner_b + 10)
        cyc_out = b" 701 702 0 0:00.00 0.0\n 702 701 0 0:00.00 0.0\n"
        self.assertIsNone(self.call(before=self.rec["before"] + cyc, after=self.rec["after"] + cyc,
                                    stdout=raw + cyc_out))

        self_loop = src_fx.kernel(701, 701, 0, owner_b + 10)
        self.assertIsNone(self.call(before=self.rec["before"] + self_loop, after=self.rec["after"] + self_loop,
                                    stdout=raw + b" 701 701 0 0:00.00 0.0\n"))

        orphan = src_fx.kernel(701, 999, 0, owner_b + 10)
        self.assertIsNone(self.call(before=self.rec["before"] + orphan, after=self.rec["after"] + orphan,
                                    stdout=raw + b" 701 999 0 0:00.00 0.0\n"))

        older_child = src_fx.kernel(701, 301, 0, owner_b + 20) + src_fx.kernel(702, 701, 0, owner_b + 19)
        oc_out = b" 701 301 0 0:00.00 0.0\n 702 701 0 0:00.00 0.0\n"
        self.assertIsNone(self.call(before=self.rec["before"] + older_child,
                                    after=self.rec["after"] + older_child, stdout=raw + oc_out))

        # Birth exactly at spawn_before // 1000 passes; +1 us (after spawn_before) refuses.
        edge_us = self.rec["spawn_before"][0] // 1000
        at_edge = src_fx.kernel(704, 1, 0, edge_us)
        after_edge = src_fx.kernel(704, 1, 0, edge_us + 1)
        out_704 = raw + b" 704 1 0 0:00.00 0.0\n"
        self.assertIsNotNone(self.call(before=self.rec["before"] + at_edge,
                                       after=self.rec["after"] + at_edge, stdout=out_704))
        self.assertIsNone(self.call(before=self.rec["before"] + after_edge,
                                    after=self.rec["after"] + after_edge, stdout=out_704))
        self.assertGreaterEqual(born, edge_us)

    def test_clock_ordering_cancelling_divergence_and_preflight_bounds(self):
        # Cancelling +60 ms at spawn_before and -60 ms at reaped (spread 120 ms > 100 ms) refuses!
        sb = list(self.rec["spawn_before"])
        rp = list(self.rec["reaped"])
        sb[2] += 60_000_000
        rp[2] -= 60_000_000
        self.assertIsNone(self.call(spawn_before=sb, reaped=rp))

        # Exact 100_000_000 ns spread passes.
        fn = list(self.rec["finished"])
        fn[2] += 100_000_000
        self.assertIsNotNone(self.call(finished=fn))

        # Reversing any adjacent pair of the 6 stamps refuses.
        names = ("started", "spawn_before", "spawn_after", "identified", "reaped", "finished")
        for idx in range(len(names) - 1):
            a, b = names[idx], names[idx + 1]
            swapped = {a: list(self.rec[b]), b: list(self.rec[a])}
            if self.rec[a] != self.rec[b]:
                self.assertIsNone(self.call(**swapped))

        # Preflight completion, 600 s OFF, storage tick, and 3600 s budget bounds.
        for axis in (0, 1):
            c1 = deepcopy(self.ctx)
            c1["preflight_done"][axis] = self.rec["started"][axis] + 1
            self.assertIsNone(self.call(ctx=c1))
            c2 = deepcopy(self.ctx)
            c2["network_off_ns"][axis] = self.rec["started"][axis] - 600 * cpu_fx.NS + 1
            self.assertIsNone(self.call(ctx=c2))
            c3 = deepcopy(self.ctx)
            c3["preflight_begin"][axis] = self.rec["finished"][axis] - 3600 * cpu_fx.NS - 1
            self.assertIsNone(self.call(ctx=c3))
        c4 = deepcopy(self.ctx)
        c4["storage_pre_tick_ns"] = self.rec["started"][1]
        self.assertIsNone(self.call(ctx=c4))

    def test_full_four_boundary_replay_with_sentinel_and_child_delta_cutoff(self):
        # 4 replayed boundaries with printed PID 0 sentinel pass unchanged t17_cpu.project,
        # and distinct fresh source_sha256 are produced for every boundary.
        snaps = []
        for i in range(4):
            ctx, rec, _ = src_fx.boundary(i)
            snap = source.snapshot(ctx, dict(rec, stdout=rec["stdout"] + src_fx.SENTINEL))
            self.assertIsNotNone(snap)
            snaps.append(snap)
        self.assertEqual(len({s["source_sha256"] for s in snaps}), 4)
        proj = t17_cpu.project(ctx, snaps)
        self.assertIsNotNone(proj)
        self.assertEqual(proj["qualifying_indices"], [0, 1, 2])
        # Direct ps child itself exceeding 18.00 s (17.99 s + 0.01 s quantum) fails projection!
        ctx3, rec3, _ = src_fx.boundary(3)
        hot_child = rec3["stdout"].replace(b"0:00.01 7.2", b"0:17.99 7.2")
        snaps[-1] = source.snapshot(ctx3, dict(rec3, stdout=hot_child + src_fx.SENTINEL))
        self.assertIsNotNone(snaps[-1])
        self.assertIsNone(t17_cpu.project(ctx3, snaps))


if __name__ == "__main__":
    unittest.main()
