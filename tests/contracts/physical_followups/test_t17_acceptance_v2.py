"""Offline T17 S0 only. Synthetic sealed records, no host or reader access."""

import json
import math
import random
import unittest

from scripts import t17_structure as structural, t17_terminal as terminal
from tests.contracts.physical_followups import test_t17_launch as launch
from tests.contracts.physical_followups import test_t17_structure as s
from tests.contracts.physical_followups import test_t17_terminal as f

NS = 10**9
OTHER = f.sha(b"unreviewed fixture sampler")


def snapshot_fixture():
    """Replace the empty template with a possible passing collection."""
    c, files = f.operational()
    snap = files[f.ENV]["snapshot"]
    snap["display"].update(status="ok", probe="system_profiler_spdisplays", active_displays=1,
                           external_display_count=0, built_in_display_count=1,
                           asleep_evidence_count=1, asleep_display_count=1,
                           framebuffer_pipes_total=3, framebuffer_pipes_external_capable=2)
    snap["clock_sync"].update(status="limited_without_admin", timed_running=False)
    snap["memory"].update(page_size_bytes=16384, pages_free=10, pageins=4, pageouts=1,
                          pages_occupied_by_compressor=2, pages_stored_in_compressor=4,
                          compressor_bytes=32768, swap_usage=dict(total="1M", used="0M", free="1M"))
    return c, files, snap


def optional_errors():
    c, files, snap = snapshot_fixture()
    snap["power"].update(adapter_description="Câble", is_charging=None, adapter_watts=None)
    snap.update(battery_percent=None, battery_state=None, display_sleep_prevented=None,
                hid_idle_s=None, screensaver_delay_s=0, memory_free_percent=None,
                memory_pressure_percent=None, boot_time_s=None, uptime_s=None,
                load_average_1m=None, load_average_5m=None, load_average_15m=None)
    snap["memory"] = dict.fromkeys(snap["memory"])
    snap["display"].update(framebuffer_pipes_total=None, framebuffer_pipes_external_capable=None)
    snap["clock_sync"]["timed_probe_error"] = "returncode_2"
    snap["errors"].update(pgrep_timed="returncode_2", memory_pressure="timeout", vm_stat="parse",
                          sysctl_vm_swapusage="not_found", ioreg_framebuffer_pipes="failed",
                          ioreg_hid_idle="parse", sysctl_kern_boottime="timeout", uptime="parse")
    snap["python_packages"].update({"mlx-lm": dict(present=False, version=None),
                                    "transformers": dict(present=False, version=None, error="OSError: ñ")})
    return c, files, snap


def vm_fallback():
    c, files, snap = snapshot_fixture()
    # With no Graphics capability the pin requires active displays, not explicit asleep flags.
    snap["display"].update(asleep_evidence_count=0, asleep_display_count=0)
    snap["clock_sync"]["timed_running"] = True
    snap["errors"]["memory_pressure"] = "parse"
    snap["memory"]["pages_free"] = 786432
    return c, files, snap


def partial_errors():
    c, files, snap = snapshot_fixture()
    # _apply_command retains the fields set before a parser fails.
    snap.update(logical_cpu_count=None, cpu_brand=None, load_average_5m=None, load_average_15m=None)
    snap["errors"].update(sysctl_host="parse", uptime="parse")
    return c, files, snap


def resealed(c, files):
    """Refresh every dependency, including the different inner and outer encodings."""
    doc = files[f.ENV]
    snap, evaluation = doc["snapshot"], doc["evaluation"]
    for k in ("load_average_1m", "load_average_5m", "load_average_15m"):
        evaluation["load_average_evidence"][k] = snap[k]
    sd = f.sha(f.canonical(snap))
    evaluation["snapshot_sha256"] = doc["initial_snapshot_sha256"] = sd
    raw = json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    step = files[f.RECEIPT]["steps"][f.step_index(files, "environment_preflight")]
    step["result"].update(sha256=f.sha(raw), snapshot_sha256=sd)
    files[f.ENV] = raw
    return f.Probe(c, files)


def operational_v2():
    c, files, _ = snapshot_fixture()
    c["sampler_sha256"] = c["witness"]["sampler_sha256"] = launch.SAMPLER
    return resealed(c, files)


def at(seconds):
    return [seconds * NS, f.stamp(seconds)["monotonic_ns"]]


def structure_v2(extra=0, *, last_arm=f.T0 + 10):
    c, files = s.structure()
    end = last_arm + 600 + 10970 + 1200 + extra
    c.update(last_arm=last_arm, recovery_s=1200, reserved_end=end, checked_at=end)
    c["clearance"].update(reservation_begin=at(f.T0 - 1800), reservation_end=at(end), finished_at=at(end))
    return f.Probe(c, files)


def fallback(files, seq, epoch):
    # A plausible per-leg median period, independent of the span-wide origin.
    spec = f.schedule()["legs"][seq - 1]
    phase = random.Random(spec["seed"]).random()
    timing = files[s.sidecar(seq)]
    start = timing["stamps"]["prefill_start_s"]
    delta = start - .001 - epoch
    period = round(delta / (round(delta / .125 - phase) + phase) * 1e9) / 1e9
    origin = epoch + phase * period
    earliest = timing["stamps"]["quiet_start_s"] + .65
    target = origin + math.ceil((earliest - origin) / period) * period
    assert 0 < start - target < .005
    timing.update(phase_reference=dict(method="first_observed_record", epoch_s=epoch, period_s=period,
                                       lower_epoch_s=None, upper_epoch_s=None),
                  start_target_epoch_s=target, projected_start_fraction=((start - epoch) / period) % 1.)
    files[s.ROWS][seq]["phase_fallback"] = files[s.row_file(seq)]["phase_fallback"] = True


class TerminalV2(unittest.TestCase):
    def test_close_requires_the_reviewed_sampler_before_any_read(self):
        with self.subTest(matching=True):
            operational_v2().check(self, terminal.clean, True)
        for approved, observed in ((None, launch.SAMPLER), (launch.SAMPLER, None),
                                   (OTHER, launch.SAMPLER), (launch.SAMPLER, OTHER), (OTHER, OTHER),
                                   ("0" * 64, "0" * 64), (True, True)):
            with self.subTest(approved=approved, observed=observed):
                p = operational_v2()
                for view, value in ((p.ctx, approved), (p.ctx["witness"], observed)):
                    if value is None:
                        view.pop("sampler_sha256")
                    else:
                        view["sampler_sha256"] = value
                p.check(self, terminal.clean, False, before_read=True)

    def test_legacy_close_cannot_pass(self):
        c, files, _ = snapshot_fixture()
        for view in (c, c["witness"]):
            view.pop("sampler_sha256", None)
        resealed(c, files).check(self, terminal.clean, False, before_read=True)

    def test_optional_probe_errors_and_unicode(self):
        c, files, _ = optional_errors()
        resealed(c, files).check(self, terminal.clean, True)

    def test_partial_diagnostic_parse_errors_do_not_change_policy(self):
        c, files, _ = partial_errors()
        resealed(c, files).check(self, terminal.clean, True)

    def test_pin_allows_systemstate_without_graphics_and_vm_fallback(self):
        c, files, _ = vm_fallback()
        resealed(c, files).check(self, terminal.clean, True)

    def test_resealed_snapshot_types_and_producer_shapes(self):
        for dotted, value in (
            ("battery_percent", True), ("battery_state", 1), ("display_sleep_prevented", 0),
            ("screensaver_module", []), ("screensaver_delay_s", False), ("hid_idle_s", 3),
            ("thermal_probe_reason", "timeout"), ("logical_cpu_count", True), ("cpu_brand", 1),
            ("product_name", {}), ("boot_time_s", 1.), ("uptime_s", True), ("load_average_1m", False),
            ("load_average_5m", 1), ("load_average_15m", "1"), ("memory_free_percent", False),
            ("memory_pressure_percent", 26.), ("memory", None), ("memory.new", 1),
            ("memory.page_size_bytes", False), ("memory.compressor_bytes", 16384),
            ("memory.swap_usage", {}), ("memory.swap_usage.free", False),
            ("display", {}), ("display.reason", 0), ("display.status", "probe_unavailable"),
            ("display.probe", "other"), ("display.active_displays", True),
            ("display.external_display_count", 1), ("display.asleep_evidence_count", 0),
            ("display.asleep_display_count", True), ("display.framebuffer_pipes_total", None),
            ("display.framebuffer_pipes_external_capable", 4), ("power.is_charging", 0),
            ("power.fully_charged", 1), ("power.adapter_watts", True), ("power.adapter_description", []),
            ("python_packages", []), ("python_packages.unknown", {}), ("python_packages.mlx", {}),
            ("python_packages.mlx.present", 1), ("python_packages.mlx.version", False),
            ("python_packages.mlx.error", "OSError: failed"), ("python_packages.mlx-lm.present", False),
            ("python_packages.transformers", dict(present=False, version=None, error=1)),
            ("clock_sync", False), ("clock_sync.status", "unavailable"), ("clock_sync.timed_running", 1),
            ("clock_sync.timed_probe_error", "timeout"), ("clock_sync.extra", None),
            ("errors", "failed"), ("errors.uptime", []), ("errors.unregistered", "timeout"),
            ("errors.pgrep_timed", "timeout"), ("errors.pmset_therm", "timeout"),
        ):
            with self.subTest(field=dotted):
                c, files, snap = snapshot_fixture()
                f.amend(snap, dotted.split("."), value)
                resealed(c, files).check(self, terminal.clean, False)

    def test_even_complete_digests_cannot_replace_missing_fields(self):
        for key, child in (("display", "asleep_display_count"), ("display", "asleep_evidence_count"),
                           ("memory", "swap_usage"), ("python_packages", "mlx-lm"),
                           ("clock_sync", "timed_probe_error"), ("power", "fully_charged")):
            with self.subTest(key=key, child=child):
                c, files, snap = snapshot_fixture()
                del snap[key][child]
                resealed(c, files).check(self, terminal.clean, False)


class CensusV2(unittest.TestCase):
    def test_cooperative_polls_only_in_reachable_stages(self):
        for defect in ("single_gap", "host", "too_soon", "empty_soak", "missing_exclusion"):
            with self.subTest(defect=defect):
                c, files = f.operational()
                rows = files[f.AGENTS]
                steps = {r["name"]: r for r in files[f.RECEIPT]["steps"]}
                if defect == "host":
                    forbidden = steps["environment_preflight"]["started"]["monotonic_ns"] + NS // 4
                    keep = [r for r in rows if abs(r["monotonic_ns"] - forbidden) >= 30 * NS]
                    rows[:] = sorted(keep + [dict(rows[-1], monotonic_ns=forbidden)],
                                     key=lambda r: r["monotonic_ns"])
                elif defect == "too_soon":
                    rows[3]["monotonic_ns"] = rows[2]["monotonic_ns"] + 30 * NS - 1
                elif defect == "empty_soak":
                    soak = steps["soak"]
                    rows[:] = [r for r in rows if not (soak["started"]["monotonic_ns"]
                               <= r["monotonic_ns"] <= soak["ended"]["monotonic_ns"])]
                else:
                    # There is no specified maximum poll latency. Exclusion needs its own proof.
                    del rows[23:27]
                    if defect == "missing_exclusion":
                        c["witness"]["full_process_exclusion"] = False
                files[f.RECEIPT]["feeds"]["agents"]["files"][0]["sha256"] = f.sha(f.encode(f.AGENTS, rows))
                f.Probe(c, files).check(self, terminal.clean, defect == "single_gap",
                                        before_read=defect == "missing_exclusion")


class StructureV2(unittest.TestCase):
    def test_boolean_or_launcher_deadline_is_insufficient(self):
        for offset in (10970, 11571, 13000):
            with self.subTest(offset=offset):
                c, files = s.structure()
                for key in ("last_arm", "recovery_s", "reserved_end"):
                    c.pop(key, None)
                for key in ("reservation_begin", "reservation_end", "finished_at"):
                    c["clearance"].pop(key, None)
                c["checked_at"] = f.T0 + offset
                f.Probe(c, files).check(self, structural.clean, False, structure=True, before_read=True)

    def test_exact_or_later_approved_end_on_both_clocks(self):
        for extra in (0, 271):
            with self.subTest(extra=extra):
                p = structure_v2(extra)
                p.check(self, structural.clean, True, structure=True, invoked=True)
                self.assertEqual(len(p.reads), 39)

    def test_later_asymmetric_finish_is_also_allowed(self):
        p = structure_v2()
        p.ctx["checked_at"] += 5
        p.ctx["clearance"]["finished_at"][0] += 4 * NS
        p.ctx["clearance"]["finished_at"][1] += 4 * NS + 1000
        p.check(self, structural.clean, True, structure=True, invoked=True)

    def test_no_partial_horizon_evidence(self):
        for key in ("last_arm", "recovery_s", "reserved_end", "reservation_begin", "reservation_end", "finished_at"):
            with self.subTest(key=key):
                p = structure_v2()
                del (p.ctx if key in p.ctx else p.ctx["clearance"])[key]
                p.check(self, structural.clean, False, structure=True, before_read=True)

    def test_refuse_before_any_structural_access(self):
        for key, value in (("checked_at", f.T0 + 10970), ("checked_at", f.T0 + 12780),
                           ("last_arm", f.T0), ("last_arm", True), ("recovery_s", True),
                           ("recovery_s", 0), ("recovery_s", 1500), ("reserved_end", f.T0 + 12780),
                           ("reserved_end", True), ("reserved_end", 2**63)):
            with self.subTest(key=key, value=value):
                p = structure_v2(200)
                p.ctx[key] = value
                p.check(self, structural.clean, False, structure=True, before_read=True)
        for pair in ("reservation_begin", "reservation_end", "finished_at"):
            for axis in (0, 1):
                for bad in (True, 0, 2**63, "short"):
                    with self.subTest(pair=pair, axis=axis, bad=bad):
                        p = structure_v2()
                        v = p.ctx["clearance"][pair]
                        v[axis] = v[axis] - 1 if bad == "short" else bad
                        p.check(self, structural.clean, False, structure=True, before_read=True)

    def test_later_grant_and_late_finish_override_the_minimum(self):
        for defect in ("check", "wall", "tick", "finish"):
            with self.subTest(defect=defect):
                p = structure_v2(200)
                c, q = p.ctx, p.ctx["clearance"]
                if defect == "check":
                    c["checked_at"] -= 1
                elif defect == "finish":
                    q["finished_at"][0] += NS
                else:
                    q["finished_at"][int(defect == "tick")] -= 1
                p.check(self, structural.clean, False, structure=True, before_read=True)

    def test_short_mutually_consistent_horizon_refuses_even_if_read_late(self):
        for short in (1, 9, 1200):
            with self.subTest(short=short):
                p = structure_v2()
                end = p.ctx["reserved_end"] - short
                p.ctx.update(reserved_end=end, checked_at=f.T0 + 15000)
                p.ctx["clearance"].update(reservation_end=at(end), finished_at=at(end))
                p.check(self, structural.clean, False, structure=True, before_read=True)

    def test_fallback_origin_across_the_whole_span(self):
        epoch = float(f.T0 + 2200)
        for seqs in ((1, 12), (2, 4, 9, 11), tuple(range(1, 13))):
            for changed in (False, True):
                with self.subTest(seqs=seqs, changed=changed):
                    c, files = s.structure()
                    for seq in seqs:
                        origin = math.nextafter(epoch, math.inf) if changed and seq == seqs[-1] else epoch
                        fallback(files, seq, origin)
                    self.assertNotEqual(files[s.sidecar(seqs[0])]["phase_reference"]["period_s"],
                                        files[s.sidecar(seqs[-1])]["phase_reference"]["period_s"])
                    f.Probe(c, files).check(self, structural.clean, not changed,
                                           structure=True, invoked=not changed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
