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
        # Strictly advancing inner stamps with 0 endpoint (started/finished) raw-mono spread:
        # +50 ms at spawn_before and -50 ms (-extra) at identified -> 100 ms passes, 100 ms + 1 ns refuses.
        # Kills endpoint-only spread mutants without reversing any clock axis.
        for extra_ns, should_pass in ((0, True), (1, False)):
            r_in = deepcopy(self.rec)
            r_in["spawn_before"][2] += 50_000_000
            r_in["spawn_after"][1] += 50_000_000
            r_in["spawn_after"][2] += 50_000_000
            r_in["identified"][1] += 100_000_000 + extra_ns
            r_in["identified"][2] += 50_000_000
            for key in ("reaped", "finished"):
                r_in[key][1] += 100_000_000 + extra_ns
                r_in[key][2] += 100_000_000 + extra_ns
            self.assertEqual(self.call(rec=r_in) is not None, should_pass, f"extra_ns={extra_ns}")

        # Exact 100_000_000 ns endpoint spread passes.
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
            # Keep ctx valid (owner_birth <= preflight_begin) and move finished to exact 3600 s vs +1 ns.
            for over_ns, should_pass in ((0, True), (1, False)):
                fn_lim = list(self.rec["finished"])
                target = self.ctx["preflight_begin"][axis] + 3600 * cpu_fx.NS + over_ns
                delta = target - fn_lim[axis]
                fn_lim[axis] = target
                if axis == 1:
                    fn_lim[2] += delta  # Preserve raw - monotonic == 0.
                self.assertEqual(self.call(finished=fn_lim) is not None, should_pass,
                                 f"axis={axis} over_ns={over_ns}")
        c4 = deepcopy(self.ctx)
        c4["storage_pre_tick_ns"] = self.rec["started"][1]
        self.assertIsNone(self.call(ctx=c4))

    def test_discriminating_single_boundary_guards_and_1073_ownership(self):
        """Exercise identity and clock rules while retaining a consistent join."""
        born = self.want["processes"][1]["birth_us"]
        owner_b = self.ctx["owner"]["birth_us"]
        raw = self.rec["stdout"]

        # observer PID present as an older live row in BOTH before and after
        # (so before == after holds), keeping one observer line in stdout -> refuses.
        live_same_pid = src_fx.kernel(600, 1, src_fx.UID, owner_b)
        self.assertIsNone(self.call(
            before=self.rec["before"] + live_same_pid,
            after=self.rec["after"] + live_same_pid,
        ))

        # observer euid != 0 consistently mirrored in stdout -> refuses.
        self.assertIsNone(self.call(
            child=src_fx.kernel(600, 301, src_fx.UID, born, real=src_fx.UID, saved=0),
            stdout=raw.replace(b" 600 301 0 ", f" 600 301 {src_fx.UID} ".encode()),
        ))

        # observer ppid != owner_pid consistently mirrored in stdout -> refuses.
        self.assertIsNone(self.call(
            child=src_fx.kernel(600, 1, 0, born, real=src_fx.UID),
            stdout=raw.replace(b" 600 301 0 ", b" 600 1 0 "),
        ))

        # single-axis monotonic step-back (wall and raw still advance) -> refuses.
        id_mono_back = list(self.rec["identified"])
        id_mono_back[1] = self.rec["spawn_after"][1] - 1
        self.assertIsNone(self.call(identified=id_mono_back))

        # single-axis raw step-back (wall and monotonic still advance) -> refuses.
        id_raw_back = list(self.rec["identified"])
        id_raw_back[2] = self.rec["spawn_after"][2] - 1
        self.assertIsNone(self.call(identified=id_raw_back))

        # mutate argv[1] and argv[2] with exact len == 3 and argv[0] == "/bin/ps" -> refuse.
        self.assertIsNone(self.call(argv=["/bin/ps", "-eo", "pid=,ppid=,uid=,time=,pcpu="]))
        self.assertIsNone(self.call(argv=["/bin/ps", "-ao", "pid=,ppid=,uid=,time=,pcpu="]))
        self.assertIsNone(self.call(argv=["/bin/ps", "-Ao", "pid=,ppid=,uid=,pcpu=,time="]))
        self.assertIsNone(self.call(argv=["/bin/ps", "-Ao", "pid,ppid,uid,time,pcpu"]))

        # owner euid != scope_uid in BOTH tables AND mirrored in stdout -> refuses.
        bad_owner = src_fx.kernel(301, 1, 0, owner_b, real=src_fx.UID, saved=src_fx.UID)
        before, after = self.rec["before"], self.rec["after"]
        self.assertIsNone(self.call(
            before=before[:1296] + bad_owner + before[-648:],
            after=after[:648] + bad_owner + after[1296:],
            stdout=raw.replace(b" 301 1 901 ", b" 301 1 0 "),
        ))

        # PID 0 with sec=0 fails closed.
        zero_sec0 = src_fx.row(0, 0, 0, 0, sec=0, real=0, saved=0)
        self.assertIsNone(self.call(
            before=before[:-648] + zero_sec0,
            after=zero_sec0 + after[648:],
        ))

        # Non-observer setuid-root row (ruid=502, euid=0, svuid=0): printed euid 0 passes, ruid 502 refuses;
        # mixed nobody (euid=NOBODY, ruid=0, svuid=0) refuses per #1073.
        suid_row = src_fx.kernel(412, 1, 0, owner_b, real=502, saved=0)
        self.assertIsNotNone(self.call(
            before=before + suid_row, after=after + suid_row,
            stdout=raw + b" 412 1 0 0:00.00 0.0\n",
        ))
        self.assertIsNone(self.call(
            before=before + suid_row, after=after + suid_row,
            stdout=raw + b" 412 1 502 0:00.00 0.0\n",
        ))
        mix_nobody = src_fx.kernel(414, 1, src_fx.NOBODY, owner_b, real=0, saved=0)
        self.assertIsNone(self.call(
            before=before + mix_nobody, after=after + mix_nobody,
            stdout=raw + b" 414 1 -2 0:00.00 0.0\n",
        ))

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
