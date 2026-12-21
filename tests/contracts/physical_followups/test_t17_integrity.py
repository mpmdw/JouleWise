"""Coordinated mutations of synthetic, sealed S0 records and callback failures."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import unittest

if __package__:
    from . import test_t17_terminal as f, test_t17_structure as s
else:
    import test_t17_terminal as f
    import test_t17_structure as s

from scripts import t17_terminal, t17_structure


def reseal(files, feed, key):
    files[f.RECEIPT]["feeds"][feed]["files"][0]["sha256"] = f.sha(f.encode(key, files[key]))


def rebind_receipt(ctx, files):
    ctx["clearance"]["receipt_sha256"] = f.sha(f.encode(f.RECEIPT, files[f.RECEIPT]))


class Integrity(unittest.TestCase):
    def test_missing_or_surplus_binding_before_access(self):
        for structural in (False, True):
            for change in ("missing", "surplus", "malformed", "alias", "null_boot", "future_arm"):
                with self.subTest(structural=structural, change=change):
                    p = f.Probe(*(s.structure() if structural else f.operational()))
                    if change == "missing":
                        del p.ctx["sha256"][f.RECEIPT]
                    elif change == "surplus":
                        p.ctx["sha256"]["forbidden"] = "0" * 64
                    elif change == "malformed":
                        p.ctx["sha256"][f.RECEIPT] = "z" * 64
                    elif change == "alias":
                        p.ctx["output"] = "/fixture/./t17-edge-exploratory-v1/T17-S0-a1"
                    elif change == "null_boot":
                        p.ctx["boot"] = "00000000-0000-0000-0000-000000000000"
                    else:
                        p.ctx["armed_at"] = f.T0 + 601
                    fn = t17_structure.clean if structural else t17_terminal.clean
                    p.check(self, fn, False, before_read=True, structure=structural)

    def test_private_diagnostics_and_callback_failure(self):
        for structural in (False, True):
            for problem in (ValueError, OSError, RuntimeError, TimeoutError, SystemExit):
                with self.subTest(structural=structural, kind=problem.__name__):
                    def refuse(_key):
                        raise problem(f.SENTINEL)
                    p = f.Probe(*(s.structure() if structural else f.operational()))
                    out, err = io.StringIO(), io.StringIO()
                    with redirect_stdout(out), redirect_stderr(err):
                        result = (t17_structure.clean(p.ctx, refuse, p.smoke) if structural
                                  else t17_terminal.clean(p.ctx, refuse))
                    self.assertIs(result, False)
                    self.assertEqual((p.called, out.getvalue(), err.getvalue()), ([], "", ""))

    def test_adapter_cannot_replace_root_during_access(self):
        p = f.Probe(*s.structure())
        def read(key):
            p.ctx["production_root"] = "/fixture/changed"
            return p.read(key)
        self.assertIs(t17_structure.clean(p.ctx, read, p.smoke), False)
        self.assertEqual(p.called, [])

    def test_malformed_json_and_jsonl(self):
        for raw in (b"{}\n\n", b"\xef\xbb\xbf{}\n", b'{"extra":1e9999}\n',
                    b'{"rc":0,"rc":0}\n', b'{"nested":{"a":0,"a":1}}\n',
                    b'{"nonfinite":NaN}\n', b'{"text":"\\ud800"}\n'):
            with self.subTest(case=raw[:8]):
                c, files = f.operational()
                files[f.AGENTS] = raw
                reseal(files, "agents", f.AGENTS)
                f.Probe(c, files).check(self, t17_terminal.clean, False)
        c, files = s.structure()
        files[s.ROWS] = f.encode(s.ROWS, files[s.ROWS]).rstrip(b"\n")
        f.Probe(c, files).check(self, t17_structure.clean, False, structure=True)

    def test_pinned_filtered_process_note_and_pseudo_mount(self):
        c, files = f.operational()
        files[f.AGENTS][3]["stderr"] = (
            "pgrep exit 0; agent census: 1 listed process(es) ignored by executable "
            "identity or own tree: pid 258 non-agent executable=/fixture/tool")
        reseal(files, "agents", f.AGENTS)
        for sample in files[f.VOLUMES]:
            sample["mounts"].append({"device": "devfs", "mount_point": "/dev",
                                     "fs_type": "devfs", "class": "pseudo"})
        reseal(files, "volumes", f.VOLUMES)
        f.Probe(c, files).check(self, t17_terminal.clean, True)

    def test_resealed_monitor_and_volume_defects(self):
        for key, route, value in (
            (f.METER, (0, "start_time"), "Sun Dec 20 11:00:34 2026"),
            (f.METER, (0, "at", "monotonic_raw_ns"), None),
            (f.METER, (1, "at", "monotonic_ns"), 1),
            (f.METER, (0, "event"), "restart"),
            (f.VOLUMES, (3, "mounts"), []),
            (f.VOLUMES, (3, "mounts", 0, "device"), "network"),
            (f.VOLUMES, (3, "mounts", 0, "class"), "pseudo"),
            (f.AGENTS, (0, "exit_code"), True),
            (f.AGENTS, (3, "stderr"), f.SENTINEL),
        ):
            with self.subTest(key=key, route=route):
                c, files = f.operational()
                f.amend(files[key], route, value)
                reseal(files, {f.METER: "meter", f.VOLUMES: "volumes", f.AGENTS: "agents"}[key], key)
                f.Probe(c, files).check(self, t17_terminal.clean, False)

    def test_coordinated_false_success_despite_matching_digests(self):
        for edit in ("meter", "display", "soak", "status", "duration"):
            with self.subTest(edit=edit):
                c, files = s.structure()
                r = files[f.RECEIPT]
                steps = {row["name"]: row for row in r["steps"]}
                if edit == "meter":
                    stop = r["feeds"]["meter"]["stop"]
                    stop["group"]["group_census"] = ["residual"]
                    steps["stop-meter"]["result"] = deepcopy(stop)
                elif edit == "display":
                    steps["display"]["result"]["exit_code"] = 1
                elif edit == "soak":
                    steps["soak"]["ended"]["monotonic_ns"] = steps["soak"]["started"]["monotonic_ns"] + 1
                elif edit == "status":
                    r["span_result"]["fault"] = 0
                else:
                    r["legs"][0]["attempts"][0]["wall_s"] = 149.0
                    r["legs"][0]["summary"]["wall_s"] = 149.0
                    files[s.CHECKS]["runs"][0]["slot_wall_s"] = 149.0
                rebind_receipt(c, files)
                f.Probe(c, files).check(self, t17_structure.clean, False, structure=True)

    def test_coordinated_clock_and_timing_defects(self):
        for edit in ("alarm", "extra", "reversed", "prep", "projection", "anchor", "support", "duplicate"):
            with self.subTest(edit=edit):
                c, files = s.structure()
                timing = files[s.sidecar(2)]
                if edit == "alarm":
                    files[s.clock_key(2)]["clock_step_suspect"] = 0
                elif edit == "extra":
                    files[s.clock_key(2)]["forbidden"] = f.SENTINEL
                elif edit == "reversed":
                    timing["timing"]["decode_ready"]["monotonic_before_s"] = 0.0
                elif edit == "prep":
                    point = timing["timing"]["gap_idle_end"]
                    for k in ("epoch_s", "monotonic_before_s", "monotonic_after_s"):
                        point[k] -= 0.02
                elif edit == "projection":
                    timing["start_target_epoch_s"] += 0.125
                elif edit == "anchor":
                    timing["phase_reference"]["lower_epoch_s"] += 1.0
                elif edit == "support":
                    timing["realized_start_support"]["support_start_epoch_s"] += 0.001
                else:
                    files[s.ROWS][2]["stamps"]["decode_end_s"] += 1.0
                    files[s.row_file(2)] = deepcopy(files[s.ROWS][2])
                    timing["stamps"] = deepcopy(files[s.ROWS][2]["stamps"])
                f.Probe(c, files).check(self, t17_structure.clean, False, structure=True)

    def test_corrupt_callback_status(self):
        for value in ([0, b"", b""], (0, "", ""), (0.0, b"", b""), (0, b"", b"", None)):
            with self.subTest(value=value):
                p = f.Probe(*s.structure())
                p.response = value
                p.check(self, t17_structure.clean, False, structure=True, invoked=True)



class Eligibility(unittest.TestCase):
    def test_amended_dates_precede_old_item_809_smoke_date(self):
        # Item 810 replaces Dec 19 with Dec 17. Only the date gate
        # is exercised here, without manufacturing a second attempt.
        for days in (-2, -1, 0):
            ctx = f.context()
            t = f.T0 + days * 86400
            ctx.update(t0=t, armed_at=t + 1, receipt_mtime=t + 9000, checked_at=t + 13000, sha256={})
            t17_terminal.context(ctx, (), ())
        for days in (-3, 6):
            t = f.T0 + days * 86400
            ctx.update(t0=t, armed_at=t + 1, receipt_mtime=t + 9000, checked_at=t + 13000)
            with self.assertRaises(ValueError):
                t17_terminal.context(ctx, (), ())
