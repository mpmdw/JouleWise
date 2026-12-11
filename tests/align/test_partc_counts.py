"""RL-247 §2: the three Part C notice counts for N1-3, N1-4 and N1-5 (scripts/align_v4_partc_counts.py).

The count functions are tested on synthetic rows here, including each boundary; the whole script runs on the
frozen v4 synthetic control in ``FrozenControlCountsTests`` (tests/align/partc_counts_checks.py), which skips
without the two pinned commits. Every byte is synthetic.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import align_r1_rehearsal as r1
from scripts import align_v4_partc_counts as counts

NS = 10**9
ROOT = Path(__file__).resolve().parents[2]
FLOAT = re.compile(r"\d\.\d|\d[eE][-+]?\d|\b(?:nan|inf(?:inity)?)\b", re.IGNORECASE)
HEADER = b"timestamp_s,power_w,source,rail,interval_start_s,interval_end_s\n"


def pm_row(end_s, clock=1000.0, elapsed_s=1):
    end = round(end_s * NS)
    return {"start_ns": end - round(elapsed_s * NS), "end_ns": end, "clock_mhz": clock}


def every_second(first_s, last_s, **kwargs):
    return [pm_row(t, **kwargs) for t in range(first_s, last_s + 1)]


class TenSecondStretchTests(unittest.TestCase):
    """N1-4. The decode runs 100 s to 350 s; a gap of g ns between consecutive points holds g // 10 s stretches."""

    FIRST, END = 100 * NS, 350 * NS

    def count(self, rows):
        return counts.stretches_without_clock_row(rows, self.FIRST, self.END)

    def test_rows_every_second_to_the_decode_end_count_zero(self):
        self.assertEqual(self.count(every_second(101, 350)), 0)

    def test_a_hole_one_nanosecond_under_ten_seconds_is_zero_and_ten_seconds_is_one(self):
        under = every_second(101, 200) + [{**pm_row(210), "end_ns": 210 * NS - 1}] + every_second(211, 350)
        self.assertEqual(self.count(under), 0)
        self.assertEqual(self.count(every_second(101, 200) + every_second(210, 350)), 1)

    def test_each_whole_ten_seconds_of_a_hole_is_one_stretch(self):
        self.assertEqual(self.count(every_second(101, 200) + every_second(225, 350)), 2)
        self.assertEqual(self.count(every_second(101, 200) + every_second(230, 350)), 3)

    def test_a_hole_that_straddles_a_ten_second_grid_line_is_counted(self):
        # On a fixed 10 s grid from the first token every bin keeps a row; the 18 s between them does not.
        rows = every_second(101, 201) + every_second(219, 350)
        self.assertEqual(self.count(rows), 1)

    def test_the_head_edge_before_the_first_row_counts(self):
        self.assertEqual(self.count(every_second(110, 350)), 1)
        self.assertEqual(self.count(every_second(109, 350)), 0)

    def test_the_tail_edge_after_the_last_row_counts(self):
        self.assertEqual(self.count(every_second(101, 340)), 1)
        self.assertEqual(self.count(every_second(101, 341)), 0)

    def test_a_row_without_a_clock_is_no_row(self):
        rows = every_second(101, 149) + every_second(150, 165, clock=None) + every_second(166, 350)
        self.assertEqual(self.count(rows), 1)

    def test_rows_are_t_declines_own_selection_read_at_their_end_stamps(self):
        # Ends at or before the first token, or starts at or after the decode end, are not decode rows.
        outside = every_second(50, 100) + [pm_row(351), pm_row(400)]
        self.assertEqual(self.count(outside), 25)
        # A row ending 0.5 s into the decode is a decode row, at its stamp.
        self.assertEqual(self.count(every_second(110, 350)), 1)
        self.assertEqual(self.count([pm_row(100.5)] + every_second(110, 350)), 0)
        # A row that starts before the decode end and ends after it is read at the decode end, so the ten
        # seconds after the last stamp inside the decode still count.
        self.assertEqual(self.count(every_second(101, 340) + [pm_row(355, elapsed_s=6)]), 1)

    def test_no_clock_row_at_all_counts_every_ten_seconds(self):
        self.assertEqual(self.count([]), 25)
        self.assertEqual(self.count(every_second(101, 350, clock=None)), 25)

    def test_unsorted_rows_are_read_in_stamp_order(self):
        self.assertEqual(self.count(list(reversed(every_second(101, 350)))), 0)

    def test_no_first_token_stamp_is_unreadable_never_a_pass(self):
        with self.assertRaises(counts.pc.EvidenceFailure):
            counts.stretches_without_clock_row(every_second(101, 350), None, self.END)
        with self.assertRaises(counts.pc.EvidenceFailure):
            counts.stretches_without_clock_row([], self.END + 1, self.END)


class LongestOverLimitRunTests(unittest.TestCase):
    """N1-5. A run is consecutive samples over ``CPU_BUSY_CORES_LIMIT``; its length is last stamp - first stamp."""

    OVER = r1.CPU_BUSY_CORES_LIMIT + 4.5

    def test_slowed_sampling_under_load_is_counted_in_seconds_not_samples(self):
        # N1-5's case: 45 samples, 4 s apart, over the limit. The frozen rule counts 45 < 60 samples.
        times = [float(t) for t in range(1000)] + [1000.0 + 4 * i for i in range(45)]
        cores = [0.0] * 1000 + [self.OVER] * 45
        self.assertFalse(r1._sustained_busy(cores))
        self.assertEqual(counts.longest_over_limit_s(times, cores), 176.0)
        self.assertFalse(counts.findings({}, 0, 176.0)["N1-5"]["pass"])

    def test_a_sample_at_the_limit_is_not_over_it(self):
        times = [float(t) for t in range(200)]
        self.assertEqual(counts.longest_over_limit_s(times, [r1.CPU_BUSY_CORES_LIMIT] * 200), 0.0)
        just_over = [r1.CPU_BUSY_CORES_LIMIT + 1e-9] * 200
        self.assertEqual(counts.longest_over_limit_s(times, just_over), 199.0)

    def test_an_under_limit_sample_ends_a_run(self):
        times = [float(t) for t in range(100)]
        cores = [self.OVER] * 41 + [0.0] + [self.OVER] * 41 + [0.0] * 17
        self.assertEqual(counts.longest_over_limit_s(times, cores), 40.0)

    def test_a_single_over_limit_sample_is_a_zero_second_run(self):
        self.assertEqual(counts.longest_over_limit_s([0.0, 1.0, 2.0], [0.0, self.OVER, 0.0]), 0.0)

    def test_sixty_samples_one_second_apart_are_fifty_nine_seconds(self):
        # The run's own stamps: a 60-sample run at 1 Hz spans 59 s. The frozen sample rule still applies.
        times = [float(t) for t in range(60)]
        self.assertEqual(counts.longest_over_limit_s(times, [self.OVER] * 60), 59.0)
        self.assertTrue(r1._sustained_busy([self.OVER] * 60))

    def test_the_pass_is_strictly_under_the_sustained_limit(self):
        limit = r1.CPU_BUSY_SUSTAINED_S
        self.assertEqual(limit, 60)
        at = counts.findings({}, 0, float(limit))["N1-5"]
        self.assertEqual((at["longest_run_s"], at["pass"]), (60, False))
        under = counts.findings({}, 0, limit - 0.25)["N1-5"]
        self.assertEqual((under["longest_run_s"], under["pass"]), (59, True))

    def test_an_empty_or_unordered_journal_is_unreadable(self):
        for times, cores in (([], []), ([0.0, 2.0, 1.0], [0.0, 0.0, 0.0]), ([0.0, 1.0], [0.0])):
            with self.subTest(times=times), self.assertRaises(counts.pc.EvidenceFailure):
                counts.longest_over_limit_s(times, cores)

    def test_the_journal_is_read_as_the_evaluator_reads_it(self):
        census = [{"label": "start", "t_s": 1.0, "processes": [{"pid": 7, "ppid": 1, "pcpu": 0.0, "comm": "a"}]},
                  {"label": "end", "t_s": 9.0, "processes": [{"pid": 7, "ppid": 1, "pcpu": 0.0, "comm": "a"}]}]
        load = {"exclude_roots": [7], "errors": [], "cpu_busy_cores": [0.0, 1.0], "cpu_busy_t_s": [0.0, 1.0],
                "census": census}
        self.assertEqual(counts._load_samples(json.dumps(load).encode(), "step-d"), ([0.0, 1.0], [0.0, 1.0]))
        for field, value in (("cpu_busy_cores", [0.0, -1.0]), ("extra", 1), ("cpu_busy_t_s", [0.0, "1"])):
            with self.subTest(field=field), self.assertRaises(counts.pc.EvidenceFailure):
                counts._load_samples(json.dumps({**load, field: value}).encode(), "step-d")


class PowerTraceAndFlagTests(unittest.TestCase):
    """N1-3: the trace's data rows and the record's ``power_unavailable`` flag."""

    def test_the_header_is_not_a_row(self):
        self.assertEqual(counts.trace_rows(HEADER), 0)
        self.assertEqual(counts.trace_rows(b""), 0)
        rows = HEADER + b"4659.0,0.002,powermetrics,gpu_power,4658.0,4659.0\n" * 2
        self.assertEqual(counts.trace_rows(rows), 2)
        self.assertEqual(counts.trace_rows(rows + b"\n"), 2)

    def test_the_flag_is_read_from_the_receipt_and_from_the_rebuilt_episode(self):
        clean = SimpleNamespace(flags=("power_trace_join_in_run_bundle",))
        rebuilt = SimpleNamespace(flags=("power_unavailable:no_bundle_trace",))
        self.assertFalse(counts.carries_power_unavailable({"episode_flags": ["trace.ok"]}, clean))
        self.assertTrue(counts.carries_power_unavailable(
            {"episode_flags": ["power_unavailable:no_bundle_trace"]}, clean))
        self.assertTrue(counts.carries_power_unavailable({"episode_flags": []}, rebuilt))

    def test_a_receipt_without_its_flag_list_is_unreadable(self):
        for receipt in ({}, {"episode_flags": None}, {"episode_flags": [1]}):
            with self.subTest(receipt=receipt), self.assertRaises(counts.pc.EvidenceFailure):
                counts.carries_power_unavailable(receipt, SimpleNamespace(flags=()), "x-g")

    def test_both_members_need_rows_and_no_flag(self):
        good = {"rows": 4, "power_unavailable": False}
        for other, expected in (({"rows": 6, "power_unavailable": False}, True),
                                ({"rows": 0, "power_unavailable": False}, False),
                                ({"rows": 6, "power_unavailable": True}, False)):
            with self.subTest(other=other):
                found = counts.findings({"d-bank-benign-s1": other, "x-g": good}, 0, 0.0)
                self.assertIs(found["N1-3"]["pass"], expected)


class OutputTests(unittest.TestCase):
    GATED = {"d-bank-benign-s1": {"rows": 6, "power_unavailable": False},
             "x-g": {"rows": 4, "power_unavailable": False}}

    def run_main(self, found=None, error=None, *extra):
        with patch.object(counts, "measure", side_effect=error, return_value=found), redirect_stdout(StringIO()) as out:
            code = counts.main(["--output", "part-c", "--runtime-config", "r1.json", *extra])
        return code, out.getvalue()

    def test_three_lines_of_counts_and_words_and_the_exit_status(self):
        code, out = self.run_main(counts.findings(self.GATED, 0, 59.75))
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "N1-3 d-bank-benign-s1 rows=6 power_unavailable=no x-g rows=4 power_unavailable=no pass=yes",
            "N1-4 step-d decode ten_second_stretches_without_clock_row=0 pass=yes",
            "N1-5 longest_over_limit_cpu_run_s=59 cpu_busy_sustained_s=60 pass=yes"])
        self.assertIsNone(FLOAT.search(out))
        for gated, stretches, longest in ((self.GATED, 1, 0.0), (self.GATED, 0, 60.0),
                                          ({**self.GATED, "x-g": {"rows": 0, "power_unavailable": True}}, 0, 0.0)):
            with self.subTest(stretches=stretches, longest=longest):
                code, out = self.run_main(counts.findings(gated, stretches, longest))
                self.assertEqual((code, len(out.splitlines())), (1, 3))
                self.assertIsNone(FLOAT.search(out))

    def test_json_carries_the_same_fields(self):
        found = counts.findings(self.GATED, 2, 176.5)
        code, out = self.run_main(found, None, "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), found)
        self.assertEqual(found["N1-5"]["longest_run_s"], 176)
        self.assertIsNone(FLOAT.search(out))

    def test_an_unreadable_input_exits_two_and_names_no_value(self):
        failure = counts.pc.EvidenceFailure("source_integrity", "x-g", "power_trace.csv")
        code, out = self.run_main(None, failure)
        self.assertEqual((code, out), (2, "UNREADABLE reason=source_integrity role=x-g source=power_trace.csv "
                                          "field=None\n"))
        code, out = self.run_main(None, ValueError("bad 0.125"), "--json")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out), {"unreadable": {"reason": "unreadable", "role": None, "source": None,
                                                          "field": "ValueError"}})

    def test_missing_paths_exit_two_from_the_command_line(self):
        with TemporaryDirectory() as tmp:
            proc = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/align_v4_partc_counts.py"),
                                   "--output", str(Path(tmp) / "part-c"),
                                   "--runtime-config", str(Path(tmp) / "absent.json")],
                                  cwd=tmp, capture_output=True, text=True,
                                  env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(proc.returncode, 2, proc.stderr[-2000:])
        self.assertEqual(proc.stdout, "UNREADABLE reason=evidence_unverifiable role=attempt source=runtime_config "
                                      "field=FileNotFoundError\n")
        self.assertEqual(proc.stderr, "")


class FrozenControlCountsTests(unittest.TestCase):
    """The script on the frozen v4 synthetic control: the clean case passes all three, each fault fails its own
    count only, missing or unbound input exits 2, and no line carries a decimal number."""

    RUNNER = ROOT / "tests/align/partc_counts_checks.py"
    SUITE = ROOT / "tests/frozen/partc-v4/suite-v4/tests/align/test_partc_writer_v4.py"
    PINS = ("b2e01464d6d4fbf2901ff4d4154df9455104a12a", "2d02a6f0e42b7ac7a51ea5d5830867eea9ff2911")

    def test_the_counts_on_the_frozen_control_and_its_faults(self):
        if not self.SUITE.is_file() or any(
                subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", pin + "^{commit}"],
                               capture_output=True).returncode for pin in self.PINS):
            self.skipTest("the pinned R1 commits are not in this object database")
        with TemporaryDirectory() as tmp:
            proc = subprocess.run([sys.executable, "-IB", str(self.RUNNER)], cwd=tmp, capture_output=True, text=True,
                                  env={**os.environ, "JW_PARTC_REPO": str(ROOT), "TMPDIR": tmp,
                                       "PYTHONDONTWRITEBYTECODE": "1"})
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, output[-4000:])
        results = [line for line in proc.stdout.splitlines() if line.startswith("RESULT ")]
        self.assertEqual(len(results), 15, output[-4000:])
        self.assertNotIn("DISAGREE", output)
        self.assertIn("RESULT clean exit=0 evaluator=pass :: ", proc.stdout)
        self.assertIsNone(FLOAT.search("\n".join(line.partition(" :: ")[2] for line in results)))


if __name__ == "__main__":
    unittest.main()
