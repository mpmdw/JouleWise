"""Synthetic S0-only structural evidence. No physical reader, output or host required."""

from __future__ import annotations

from copy import deepcopy
import random
import unittest

if __package__:
    from . import test_t17_terminal as fx
else:
    import test_t17_terminal as fx

ROWS = "n1_rows.jsonl"
CHECKS = "n1-smoke-checks.json"
FLAGS = ("soak_pass", "sync1000_gap_pass", "quiet_records_pass", "phase_wait_pass")
SCHEMA = "n1-edge-v1/rows/1"
CONFIG = {
    "P2048": "0b17d19f63b6f431df5c3954772d3ad75db8b58fda005724e15cade5fcb95161",
    "D42": "c9179def7d8a490bc80a68df2dbaa42db6926a9be8a04bdede70ff661edbc314",
}


def runtime(seq):
    return f"legs/L{seq:03d}/runtime"


def sidecar(seq):
    return runtime(seq) + "/n1-timing.json"


def row_file(seq):
    return runtime(seq) + "/n1-row.json"


def clock_key(seq):
    # Logical restricted view of a bundle's metadata, never a file written by the pin.
    return f"clock/L{seq:03d}.json"


def request(spec, attempt, *, gap_ns, overshoot, fraction, fallback):
    seq = int(spec["leg_id"][1:])
    run = f"{fx.CAMPAIGN}-l{seq:03d}"
    arm = spec["arm"]
    synced = arm != "native"
    pause = arm == "sync1000"
    origin = attempt["started_epoch_s"] - fx.T0 + 60_000
    first = origin + 82.0
    finish = first + 1.0
    submit = finish + (gap_ns / 1e9 if pause else 0.001)
    end = submit + 29.0

    def wall(mono):
        return fx.T0 + (mono - 60_000)

    def point(mono):
        return dict(epoch_s=wall(mono), monotonic_before_s=mono - 1e-7,
                    monotonic_after_s=mono, wall_resolution_s=1e-6, monotonic_resolution_s=1e-9)

    stamps = dict(quiet_start_s=wall(first - 0.7), prefill_start_s=wall(first), prefill_end_s=wall(finish),
                  decode_start_s=wall(submit), decode_end_s=wall(end),
                  fence_call_s=wall(finish - 0.001) if synced else None)
    points = dict(prefill_start=point(first), host_first_token=point(submit + 0.002),
                  decode_end=point(end + 0.001))
    if overshoot == 0.0:
        # sleep_until cannot finish before its deadline. A zero overshoot
        # puts both reads of this synthetic start stamp at the deadline.
        points["prefill_start"]["monotonic_before_s"] = first
    ordering = gap = preparation = submit_call = None
    if synced:
        points.update(prefill_submit=point(finish - 0.5), prefill_fence_enter=point(finish - 0.001),
                      prefill_complete=point(finish), gap_idle_end=point(finish + (0.98 if pause else 0.0001)),
                      decode_submit=point(submit), decode_submitted=point(submit + 0.0001))
        ordering = dict(fence_call_mono_ns=round((finish - 0.001) * 1e9),
                        fence_return_mono_ns=round(finish * 1e9), decode_submit_mono_ns=round(submit * 1e9),
                        decode_submissions_before_fence=0)
        gap = (ordering["decode_submit_mono_ns"] - ordering["fence_return_mono_ns"]) / 1e6
        submit_call = (points["decode_submitted"]["monotonic_after_s"] - submit) * 1000
        if pause:
            points["decode_ready"] = point(finish + 0.99)
            preparation = (finish + 1.0 - points["decode_ready"]["monotonic_after_s"]) * 1000
    phase = spec["phase_cmd"]
    tokens = fx.sha(("fixture/" + spec["workload"]).encode())
    row = dict(schema=SCHEMA, kind="run", span_id="S0", seq=seq, run_id=run, model=spec["model"],
               workload=spec["workload"], arm=arm, phase_cmd=phase, gap_ms_cmd=spec["gap_ms"],
               status="completed", bundle=runtime(seq) + "/" + run, part1_exclusions=[],
               battery_assist=None, quiet_cpu_ok=None, phase_fallback=fallback, output_tokens=512,
               output_token_ids_sha256=tokens, stamps=stamps, ordering=ordering)
    target = wall(first) - overshoot / 1000
    grid = random.Random(spec["seed"]).random() if fallback else phase
    epoch = target - 1.0 - 0.125 * grid
    reference = dict(epoch_s=epoch, period_s=0.125,
                     method="first_observed_record" if fallback else "projected_sampler_map",
                     lower_epoch_s=None if fallback else epoch - 0.0001,
                     upper_epoch_s=None if fallback else epoch + 0.0001)
    left = wall(first) - 0.125 * fraction
    support = dict(fraction=fraction, same_support_lower_fraction=fraction - 0.001,
                   same_support_upper_fraction=fraction + 0.001,
                   support_start_epoch_s=left, support_end_epoch_s=left + 0.125)
    cooldown = "first_run_exempt" if seq == 1 else "recovered"
    timing = dict(timing=points, stamps=deepcopy(stamps), ordering=deepcopy(ordering),
                  realized_gap_ms=gap, decode_prep_remaining_ms=preparation, submit_call_ms=submit_call,
                  phase_wait_overshoot_ms=overshoot, stage_wall_s=dict(prepare=2.0, cleanup=1.0, reduce=0.5),
                  request_phase_wall_s=dict(prefill=wall(finish) - wall(first), decode=wall(end) - wall(submit)),
                  phase_reference=reference, start_target_epoch_s=target,
                  projected_start_fraction=((wall(first) - epoch) / 0.125) % 1.0,
                  realized_start_support=support, whole_quiet_records=4,
                  output_tokens=512, token_ids_sha256=tokens, config_sha256=CONFIG[spec["workload"]],
                  cooldown=cooldown, slot_phase_wall_s=dict(setup=0.25, cooldown=0.001 if seq == 1 else 5.1,
                                                            benchmark=134.25, export=0.25))
    check = dict(leg_id=spec["leg_id"], arm=arm, status="completed", disk_bytes=12_000_000,
                 slot_wall_s=attempt["wall_s"], preceding_cooldown=cooldown, realized_gap_ms=gap,
                 decode_prep_remaining_ms=preparation, submit_call_ms=submit_call,
                 sync1000_gap_pass=(abs(gap - 1000) <= 5) if pause else None,
                 phase_wait_overshoot_ms=overshoot, phase_wait_pass=0 <= overshoot <= 5,
                 quiet_records_pass=True, ordering=deepcopy(ordering))
    return row, timing, check


def structure(*, gap_ns=10**9, overshoot=1.0, spread=0.5, fallback=False):
    ctx, operational = fx.operational()
    del ctx["witness"], ctx["sampler_sha256"]
    receipt = operational[fx.RECEIPT]
    header = dict(schema=SCHEMA, kind="span", span_id="S0", counted=False, kit_sha256=fx.KIT,
                  n1_pin=fx.PIN, master_seed=fx.SEED, os_build="25G429", part1_os_build="25G83",
                  span_exclusion=None, close_status="clean", bracket=dict(status="not_wired", b_s=None))
    checks = dict.fromkeys(FLAGS, True)
    checks["runs"] = []
    docs = {fx.RECEIPT: receipt, ROWS: [header], CHECKS: checks}
    for seq, spec in enumerate(fx.schedule()["legs"], 1):
        fraction = 0.125 + (spread if spec["phase_cmd"] >= 0.5 else 0.0)
        attempt = receipt["legs"][seq - 1]["attempts"][0]
        row, timing, check = request(spec, attempt, gap_ns=gap_ns, overshoot=overshoot,
                                     fraction=fraction, fallback=fallback and seq == 1)
        docs[ROWS].append(row)
        docs[sidecar(seq)] = timing
        docs[row_file(seq)] = deepcopy(row)
        docs[clock_key(seq)] = dict(uncertainty_evidence=dict(clock_anchor=dict(status="bounded")))
        checks["runs"].append(check)
    checks["phase_wait_pass"] = all(x["phase_wait_pass"] for x in checks["runs"])
    checks["sync1000_gap_pass"] = all(x["sync1000_gap_pass"] is not False for x in checks["runs"])
    ctx.update(kit_path="/fixture/kits/n1-edge-smoke-" + fx.KIT + ".json",
               production_root=fx.ROOT, free_bytes=25_000_000_000)
    def pair(sec):
        return [sec * 10**9, fx.stamp(sec)["monotonic_ns"]]

    end = fx.T0 + 10 + 600 + 10970 + 1200
    ctx.update(last_arm=fx.T0 + 10, recovery_s=1200, reserved_end=end)
    ctx["clearance"] = dict(reservation_begin=pair(fx.T0 - 1800), reservation_end=pair(end),
                            finished_at=pair(end),
                            attempt=ctx["attempt"], boot=ctx["boot"], release_sha256=ctx["release_sha256"],
                            reservation_sha256=ctx["reservation_sha256"],
                            receipt_sha256=fx.sha(fx.encode(fx.RECEIPT, receipt)),
                            terminal_clean=True, custody_accepted=True, storage_accepted=True,
                            restoration_complete=True, reserved_end_elapsed=True, locally_cleared=True,
                            production_root=fx.ROOT, output=fx.OUTPUT, kit_path=ctx["kit_path"])
    return ctx, docs


class OfflineFixture(unittest.TestCase):
    def test_shapes_and_boundaries(self):
        for gap in (994_999_999, 995_000_000, 1_005_000_000, 1_005_000_001):
            ctx, docs = structure(gap_ns=gap)
            self.assertEqual(len(docs), 39)
            self.assertEqual(len(docs[ROWS]), 13)
            self.assertEqual(len(docs[CHECKS]["runs"]), 12)
            self.assertEqual(ctx["clearance"]["receipt_sha256"], fx.Probe(ctx, docs).ctx["sha256"][fx.RECEIPT])
            for seq, row in enumerate(docs[ROWS][1:], 1):
                self.assertEqual(row, docs[row_file(seq)])
                self.assertEqual(row["ordering"], docs[sidecar(seq)]["ordering"])
                if row["arm"] == "sync1000":
                    order = row["ordering"]
                    self.assertEqual(order["decode_submit_mono_ns"] - order["fence_return_mono_ns"], gap)
            for raw in fx.Probe(ctx, docs).data.values():
                self.assertNotIn(b"power_trace", raw)


class StructureContract(unittest.TestCase):
    def setUp(self):
        self.clean = fx.reducer("t17_structure")
        self.assertIsNotNone(self.clean, "implement scripts.t17_structure.clean")

    def check(self, p, accepted=False, **kwargs):
        p.check(self, self.clean, accepted, structure=True, **kwargs)

    def test_exact_boundaries_and_retained_fallback(self):
        for kwargs in ({}, {"gap_ns": 995_000_000}, {"gap_ns": 1_005_000_000}, {"overshoot": 0.0},
                       {"overshoot": 5.0}, {"spread": 0.25}, {"spread": 0.75}, {"fallback": True}):
            with self.subTest(**kwargs):
                self.check(fx.Probe(*structure(**kwargs)), True, invoked=True)
        c, files = structure()
        files[sidecar(1)]["whole_quiet_records"] = 3
        self.check(fx.Probe(c, files), True, invoked=True)
        c, files = structure()
        files[clock_key(1)]["clock_step_suspect"] = False
        self.check(fx.Probe(c, files), True, invoked=True)

    def test_clearance_before_any_read(self):
        c, _ = structure()
        for name, old in c["clearance"].items():
            with self.subTest(name=name):
                p = fx.Probe(*structure())
                p.ctx["clearance"][name] = 1 if old is True else "9" * 64
                self.check(p, before_read=True)
        for field, value in (("free_bytes", 24_999_999_999), ("free_bytes", True),
                             ("production_root", "/fixture/other"), ("kit_path", "/fixture/other"),
                             ("attempt", "T17-S0-a2"), ("pin", "b" * 40),
                             ("receipt_mtime", c["checked_at"]), ("output", fx.OUTPUT + "/../other")):
            with self.subTest(field=field):
                p = fx.Probe(*structure())
                p.ctx[field] = value
                self.check(p, before_read=True)

    def test_crossed_boundaries_with_consistent_duplicates(self):
        for kwargs in ({"gap_ns": 994_999_999}, {"gap_ns": 1_005_000_001}, {"overshoot": -0.00001},
                       {"overshoot": 5.00001}, {"spread": 0.24999}, {"spread": 0.75001}):
            with self.subTest(**kwargs):
                self.check(fx.Probe(*structure(**kwargs)))

    def mutations(self, edits):
        for path, value in edits:
            with self.subTest(path=path):
                c, files = structure()
                fx.amend(files, path, value)
                self.check(fx.Probe(c, files))

    def test_header_roster_and_bundle(self):
        self.mutations([((ROWS, 0, name), value) for name, value in (
            ("span_id", "S1"), ("counted", 0), ("os_build", "25G83"), ("part1_os_build", "25G429"),
            ("kit_sha256", "b" * 64), ("n1_pin", "b" * 40), ("master_seed", "other"),
            ("span_exclusion", "clock_step"), ("close_status", "not_clean"),
            ("bracket", {"status": "missing", "b_s": None}), ("bracket", {"status": "not_wired", "b_s": 0}),
        )] + [
            ((ROWS, 2, "seq"), True), ((ROWS, 2, "run_id"), "other"),
            ((ROWS, 2, "phase_cmd"), 0.0), ((ROWS, 2, "status"), "over_cap"),
            ((ROWS, 2, "part1_exclusions"), ["idle_window_suspect"]),
            ((ROWS, 2, "bundle"), "../foreign"), ((ROWS, 2, "bundle"), "/fixture/foreign"),
            ((ROWS, 2, "bundle"), runtime(2) + "/./n1-edge-smoke-l002"),
            ((ROWS, 2, "output_tokens"), 511), ((ROWS, 1, "quiet_cpu_ok"), True),
            ((ROWS, 2, "battery_assist"), False), ((ROWS, 2, "phase_fallback"), True),
            ((ROWS, 1, "stamps", "fence_call_s"), None), ((ROWS, 1, "ordering"), None),
            ((ROWS, 3, "ordering"), {}), ((row_file(1), "output_token_ids_sha256"), "0" * 64),
        ])

    def test_foreign_fields_duplicate_rows_and_reordering(self):
        for action in ("extra", "duplicate_key", "missing", "extra_check", "reverse", "bad_header", "repeat",
                       "repeat_check", "swap_check", "short_checks", "forged_receipt"):
            with self.subTest(action=action):
                c, files = structure()
                rows, checks = files[ROWS], files[CHECKS]["runs"]
                if action == "extra":
                    rows[1]["forbidden"] = fx.SENTINEL
                elif action == "duplicate_key":
                    files[ROWS] = b'{"counted":false,' + fx.encode(ROWS, rows)[1:]
                elif action == "missing":
                    rows.pop()
                elif action == "extra_check":
                    checks.append(deepcopy(checks[0]))
                elif action == "reverse":
                    rows[1], rows[2] = rows[2], rows[1]
                elif action == "bad_header":
                    rows[0], rows[1] = rows[1], rows[0]
                elif action == "repeat":
                    rows[2] = rows[1]
                elif action == "repeat_check":
                    checks[1] = checks[0]
                elif action == "swap_check":
                    checks[1], checks[0] = checks[0], checks[1]
                elif action == "short_checks":
                    checks.pop()
                else:
                    files[fx.RECEIPT]["rc"] = 2
                self.check(fx.Probe(c, files))

    def test_summary_and_timing(self):
        self.mutations([((CHECKS, name), value) for name in FLAGS for value in (False, 1)] + [
            ((CHECKS, "runs", 1, field), value) for field, value in (
                ("status", "missing"), ("arm", "native"), ("phase_wait_pass", 1),
                ("quiet_records_pass", False), ("sync1000_gap_pass", None), ("ordering", None),
                ("preceding_cooldown", "cap_hit"), ("disk_bytes", 0), ("slot_wall_s", 529.0),
                ("slot_wall_s", 530.1), ("realized_gap_ms", 999), ("phase_wait_overshoot_ms", 2.0))
        ] + [
            ((sidecar(1), "whole_quiet_records"), 2), ((sidecar(1), "whole_quiet_records"), 3.0),
            ((sidecar(1), "cooldown"), "recovered"), ((sidecar(2), "cooldown"), "first_run_exempt"),
            ((sidecar(2), "phase_wait_overshoot_ms"), float("nan")), ((sidecar(2), "output_tokens"), 511),
            ((sidecar(2), "realized_gap_ms"), 1001.0), ((sidecar(2), "config_sha256"), CONFIG["D42"]),
            ((sidecar(2), "phase_reference"), {}), ((sidecar(2), "phase_reference", "method"), "unknown"),
            ((sidecar(2), "realized_start_support", "fraction"), 1.0),
            ((sidecar(2), "realized_start_support", "fraction"), True),
            ((sidecar(2), "timing", "decode_submit", "monotonic_after_s"), 0.0),
            ((sidecar(2), "stamps", "prefill_end_s"), None),
            ((clock_key(1), "clock_step_suspect"), True),
            ((clock_key(1), "uncertainty_evidence", "clock_anchor", "status"), "unbounded"),
        ])

    def test_matching_bad_sources_before_pinned_reader(self):
        for fault in ("parity", "early", "bool", "reversed", "cooldown", "changed_id", "native", "phase"):
            with self.subTest(fault=fault):
                c, docs = structure()
                row, timing, check = docs[ROWS][1], docs[sidecar(1)], docs[CHECKS]["runs"][0]
                if fault == "parity":
                    row["output_token_ids_sha256"] = timing["token_ids_sha256"] = "1" * 64
                elif fault == "cooldown":
                    timing["cooldown"] = check["preceding_cooldown"] = "recovered"
                elif fault == "changed_id":
                    row["run_id"] = "unregistered"
                elif fault == "native":
                    row["arm"] = check["arm"] = "native"
                elif fault == "phase":
                    row["phase_cmd"] = 0.5
                else:
                    order = row["ordering"]
                    if fault == "reversed":
                        order["fence_call_mono_ns"] = order["fence_return_mono_ns"] + 1
                    else:
                        order["decode_submissions_before_fence"] = False if fault == "bool" else 1
                    timing["ordering"] = check["ordering"] = deepcopy(order)
                docs[row_file(1)] = deepcopy(row)
                self.check(fx.Probe(c, docs))

    def test_digest_and_reader_errors(self):
        for key in (ROWS, CHECKS, sidecar(1), row_file(2), clock_key(12), fx.RECEIPT):
            with self.subTest(key=key):
                p = fx.Probe(*structure())
                p.data[key] += b" "
                self.check(p)
        for response in ((1, b"smoke_no_go\n", b""), (2, b"", b""), (False, b"", b""),
                         (0, fx.SENTINEL.encode(), b""), (0, b"", fx.SENTINEL.encode()),
                         TimeoutError(fx.SENTINEL), OSError(fx.SENTINEL)):
            with self.subTest(kind=type(response).__name__):
                p = fx.Probe(*structure())
                p.response = response
                self.check(p, invoked=True)


if __name__ == "__main__":
    unittest.main()
