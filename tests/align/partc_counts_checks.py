"""RL-247 §2's three Part C notice counts (scripts/align_v4_partc_counts.py) on the frozen v4 synthetic control.

The frozen v4 suite builds its writer-produced control and imports the pinned R1 sources; the archived run is
copied once per case, the case changes only what it names, rebinds the changed segment's custody manifest the way
the runtime seals it, and the count script reads the copy. Every byte is synthetic.

The control as built: its step D decode is 250 s with three powermetrics rows, ending 1, 2 and 3 s after the
first token, so N1-4 counts 24 ten-second stretches with no clock-bearing row there (247 s after the third row).
``clean`` is that control with step D's powermetrics stream extended at the control's own one-second spacing to
the decode's end (raw plist, the producer's rich telemetry and the GPU power trace rows alike). Every other case
starts from ``clean``; each fault fails its own count only, and each boundary pair sits either side of its limit.
Step D's rewrites keep its receipt's decode energy the frozen ``decode_energy`` of the rewritten trace, so the
evaluator's archive replay passes the control, ``clean`` and every N1-4 case: the N1-4 holes are ones the
evaluator admits. The N1-3 and N1-5 cases leave the receipts as they were (the evaluator's verdict on those faults
is the N1 audit's, with reconciled receipts) and are not replayed.

    python3.13 -IB tests/align/partc_counts_checks.py [case ...]   (JW_PARTC_REPO selects the tree under test)

It prints one ``RESULT <case> exit=<n> [evaluator=<verdict>] :: <line> | <line> | <line>`` line per case and
exits 1 on any disagreement, or if any count line carries a decimal or exponent number. The pinned commits must
be in the local object database (see the suite's docstring).
"""
import hashlib
import importlib.util
import json
import math
import plistlib
import re
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

SUITE = Path(__file__).resolve().parents[2] / "tests/frozen/partc-v4/suite-v4/tests/align/test_partc_writer_v4.py"
N = 10**9
HEADER = "timestamp_s,power_w,source,rail,interval_start_s,interval_end_s\n"
FLOAT = re.compile(r"\d\.\d|\d[eE][-+]?\d|\b(?:nan|inf(?:inity)?)\b", re.IGNORECASE)


def n13(d_rows=6, d_flag="no", x_rows=4, x_flag="no"):
    ok = "yes" if d_rows and x_rows and d_flag == x_flag == "no" else "no"
    return (f"N1-3 d-bank-benign-s1 rows={d_rows} power_unavailable={d_flag} "
            f"x-g rows={x_rows} power_unavailable={x_flag} pass={ok}")


def n14(stretches=0):
    return f"N1-4 step-d decode ten_second_stretches_without_clock_row={stretches} pass={'no' if stretches else 'yes'}"


def n15(seconds=0):
    return f"N1-5 longest_over_limit_cpu_run_s={seconds} cpu_busy_sustained_s=60 pass={'yes' if seconds < 60 else 'no'}"


# case: (exit status, the three lines or the refusal, the evaluator's archive verdict where the case checks it)
EXPECTED = {
    "control-as-built": (1, [n13(), n14(24), n15()], "pass"),
    "clean": (0, [n13(), n14(), n15()], "pass"),
    "n1-3-d-bank-header-only-trace": (1, [n13(d_rows=0, d_flag="yes"), n14(), n15()], None),
    "n1-3-x-g-header-only-trace-and-flag": (1, [n13(x_rows=0, x_flag="yes"), n14(), n15()], None),
    "n1-3-x-g-flag-only": (1, [n13(x_flag="yes"), n14(), n15()], None),
    "n1-4-13-s-clock-hole": (1, [n13(), n14(1), n15()], "pass"),
    "n1-4-last-9-s-without-clock": (0, [n13(), n14(), n15()], "pass"),
    "n1-4-last-10-s-without-clock": (1, [n13(), n14(1), n15()], "pass"),
    "n1-4-one-clock-row-then-none": (1, [n13(), n14(24), n15()], "pass"),
    "n1-5-slowed-sampling-45-samples-176-s": (1, [n13(), n14(), n15(176)], None),
    "n1-5-step-d-59-s-run": (0, [n13(), n14(), n15(59)], None),
    "n1-5-idle-60-s-run": (1, [n13(), n14(), n15(60)], None),
    "missing-x-g-member": (2, ["UNREADABLE reason=evidence_unverifiable role=x-g source=runtime_custody.json "
                              "field=FileNotFoundError"], None),
    "unbound-trace-edit": (2, ["UNREADABLE reason=source_integrity role=d-bank-benign-s1 source=power_trace.csv "
                              "field=None"], None),
    "missing-runtime-config": (2, ["UNREADABLE reason=evidence_unverifiable role=attempt source=runtime_config "
                                  "field=FileNotFoundError"], None),
}


def load_suite():
    spec = importlib.util.spec_from_file_location("partc_v4_counts", SUITE)
    suite = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = suite
    spec.loader.exec_module(suite)
    return suite


def load_counts(s):
    path = s.repo() / "scripts/align_v4_partc_counts.py"
    spec = importlib.util.spec_from_file_location("align_v4_partc_counts", path)
    counts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(counts)
    return counts


class Run:
    """One copy of the archived synthetic run. Each edit rebinds the segment it changed."""

    def __init__(self, s, root):
        self.s, self.root, self.part_c = s, root, root / "part-c"

    def segment(self, kind):
        return self.root / "soak/idle_soak" if kind == "idle" else self.part_c / self.s.pc.KINDS[kind]

    def bundle(self, kind):
        return self.segment(kind) / self.s.read(self.segment(kind) / "runtime_result.json")["bundle"]

    def rebind(self, kind):
        """Rewrite the custody manifest's file digests, as the runtime seals them at return."""
        path = self.segment(kind) / "runtime_custody.json"
        manifest = self.s.read(path)
        for relative in manifest["files"]:
            manifest["files"][relative] = hashlib.sha256((self.segment(kind) / relative).read_bytes()).hexdigest()
        self.s.write(path, manifest)

    def step_pm(self):
        bundle = self.bundle("step-d")
        turn, = self.s.read(bundle / "outputs/align_episode.json")["turns"]
        parts = (bundle / "raw/powermetrics.plist").read_bytes().split(b"\0")
        rich = self.s.rows(bundle / "rich_telemetry.jsonl")
        return bundle, turn, [plistlib.loads(part) for part in parts], rich[0]["timestamp_s"]

    def write_step_pm(self, records, anchor):
        """The producer's own reduction of the raw stream, and one GPU power row per record."""
        from joulewise.adapters.powermetrics import rich_telemetry_jsonl

        bundle = self.bundle("step-d")
        raw = b"\0".join(plistlib.dumps(record) for record in records)
        (bundle / "raw/powermetrics.plist").write_bytes(raw)
        rich = rich_telemetry_jsonl(raw, first_record_endpoint_s=anchor)
        (bundle / "rich_telemetry.jsonl").write_text(rich)
        times = [json.loads(line)["timestamp_s"] for line in rich.splitlines()]
        (bundle / "power_trace.csv").write_text(
            HEADER + "".join(f"{t},0.002,powermetrics,gpu_power,{t - 1},{t}\n" for t in times))
        # The receipt's decode energy is the frozen ``decode_energy`` of the trace, as the runtime writes it.
        data = {name: (bundle / name).read_bytes()
                for name in ("outputs/align_episode.json", "metadata.json", "config.json", "power_trace.csv")}
        joules, tokens, flags = self.s.rt.decode_energy(self.s.pc._episode_from_bound_trace(data))
        path = self.segment("step-d") / "runtime_result.json"
        receipt = self.s.read(path)
        receipt.update(decode_energy_j=joules, e_D_j_per_token=joules / tokens, energy_flags=list(flags))
        self.s.write(path, receipt)
        self.rebind("step-d")

    def densify_step_pm(self):
        bundle, turn, records, anchor = self.step_pm()
        # The synthetic clock maps the trace onto the episode with no offset: the first row ends 1 s after the
        # first token and each record lasts its elapsed_ns, 1 s.
        assert anchor * N == turn["first_token_ns"] + N and all(r["elapsed_ns"] == N for r in records)
        count = (turn["end_ns"] - turn["first_token_ns"]) // N
        records += [records[-1]] * (count - len(records))
        self.write_step_pm(records, anchor)

    def drop_clock(self, keep):
        """Empty the GPU DVFM states (no clock) of every record whose end, in s after the first token, fails keep."""
        _, turn, records, anchor = self.step_pm()
        first_s = turn["first_token_ns"] / N
        for index, record in enumerate(records):
            if not keep(round(anchor + index - first_s)):
                record["gpu"] = {**record["gpu"], "dvfm_states": []}
        self.write_step_pm(records, anchor)

    def edit_load(self, kind, times, cores):
        path = self.segment(kind) / "load_journal.json"
        journal = self.s.read(path)
        assert len(times) == len(cores) == len(journal["cpu_busy_t_s"])
        journal.update(cpu_busy_t_s=times, cpu_busy_cores=cores)
        self.s.write(path, journal)
        self.rebind(kind)

    def load_times(self, kind):
        return self.s.read(self.segment(kind) / "load_journal.json")["cpu_busy_t_s"]


def burst(times, samples, spacing, cores=5.0):
    """The journal's span with ``samples`` over-limit samples ``spacing`` s apart at its end, quiet before."""
    last = float(math.floor(times[-1]))
    start = last - spacing * (samples - 1)
    quiet = len(times) - samples
    step = (start - 1 - times[0]) / quiet
    return ([times[0] + step * i for i in range(quiet)] + [start + spacing * i for i in range(samples)],
            [0.0] * quiet + [cores] * samples)


def header_only(run, kind, flag=False):
    (run.bundle(kind) / "power_trace.csv").write_text(HEADER)
    if flag:
        path = run.segment(kind) / "runtime_result.json"
        receipt = run.s.read(path)
        receipt["episode_flags"].append("power_unavailable:no_bundle_trace")
        run.s.write(path, receipt)
    run.rebind(kind)


def flag_only(run, kind):
    path = run.segment(kind) / "runtime_result.json"
    receipt = run.s.read(path)
    receipt["episode_flags"].append("power_unavailable:no_bundle_trace")
    run.s.write(path, receipt)
    run.rebind(kind)


CASES = {
    "control-as-built": None,
    "clean": lambda run: None,
    "n1-3-d-bank-header-only-trace": lambda run: header_only(run, "d-bank-benign-s1"),
    "n1-3-x-g-header-only-trace-and-flag": lambda run: header_only(run, "x-g", flag=True),
    "n1-3-x-g-flag-only": lambda run: flag_only(run, "x-g"),
    "n1-4-13-s-clock-hole": lambda run: run.drop_clock(lambda end_s: not 100 < end_s <= 112),
    "n1-4-last-9-s-without-clock": lambda run: run.drop_clock(lambda end_s: end_s <= 241),
    "n1-4-last-10-s-without-clock": lambda run: run.drop_clock(lambda end_s: end_s <= 240),
    "n1-4-one-clock-row-then-none": lambda run: run.drop_clock(lambda end_s: end_s <= 1),
    "n1-5-slowed-sampling-45-samples-176-s": lambda run: run.edit_load(
        "capture-predecessor-30b", *burst(run.load_times("capture-predecessor-30b"), 45, 4.0)),
    "n1-5-step-d-59-s-run": lambda run: run.edit_load("step-d", *burst(run.load_times("step-d"), 60, 1.0)),
    "n1-5-idle-60-s-run": lambda run: run.edit_load("idle", *burst(run.load_times("idle"), 61, 1.0)),
    "missing-x-g-member": lambda run: shutil.rmtree(run.segment("x-g")),
    "unbound-trace-edit": lambda run: (run.bundle("d-bank-benign-s1") / "power_trace.csv").write_text(HEADER),
    "missing-runtime-config": lambda run: None,
}


def main(selected):
    s = load_suite()
    disagreements = 0
    with tempfile.TemporaryDirectory(prefix="jw-v4-counts-") as tmp:
        root = Path(tmp)
        with s.v4_context(root):
            base = root / "base"
            assert s.control(base) == [], "clean control failed"
            probe = s.Probe(base)
            assert probe.candidate(None), "clean native control must pass"
            native = probe.tree / "native" / "synthetic-run"
            config = s.rt.ROOT / s.r1.DEFAULT_RUNTIME_CONFIG
            counts = load_counts(s)
            clean = root / "densified" / "synthetic-run"
            shutil.copytree(native, clean)
            Run(s, clean).densify_step_pm()
            for name in selected:
                source = native if CASES[name] is None else clean
                run = Run(s, root / name / "synthetic-run")
                shutil.copytree(source, run.root)
                if CASES[name] is not None:
                    CASES[name](run)
                argv = ["--output", str(run.part_c), "--runtime-config",
                        str(root / "absent.json" if name == "missing-runtime-config" else config)]
                out = StringIO()
                with redirect_stdout(out):
                    code = counts.main(argv)
                lines = out.getvalue().splitlines()
                if name == "clean":
                    js = StringIO()
                    with redirect_stdout(js):
                        json_code = counts.main([*argv, "--json"])
                    parsed = json.loads(js.getvalue())
                    if json_code != code or counts.render(parsed) != lines:
                        print(f"DISAGREE {name} --json gives {json_code} {parsed}")
                        disagreements += 1
                verdict = None
                if EXPECTED[name][2] is not None:
                    verdict = s.pc.replay_archived(run.part_c, config)["verdict"]
                print(f"RESULT {name} exit={code}" + (f" evaluator={verdict}" if verdict else "") + " :: "
                      + " | ".join(lines))
                if (code, lines, verdict) != EXPECTED[name] or FLOAT.search(out.getvalue()):
                    print(f"DISAGREE {name} expected exit={EXPECTED[name][0]} evaluator={EXPECTED[name][2]} :: "
                          + " | ".join(EXPECTED[name][1]))
                    disagreements += 1
    return 1 if disagreements else 0


if __name__ == "__main__":
    names = sys.argv[1:] or list(CASES)
    unknown = [name for name in names if name not in CASES]
    if unknown:
        raise SystemExit(f"unknown case: {unknown}")
    raise SystemExit(main(names))
