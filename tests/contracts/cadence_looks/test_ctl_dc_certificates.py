"""Synthetic acceptance for the pre-claim DC-in certificates (RL-202 sections 1.5, 1.6 and 2.2; RL-202a section 2).

Every world here is the frozen look-path bundle fixture, or one of freezes 2 and 3's own variants of it. No custody
file is read.
"""

from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from joulewise.cadence_looks import controls_dc_certificates as certify
from joulewise.cadence_looks import controls_reader as reader
from joulewise.cadence_looks.controls_layout import GateRefusal
from tests.contracts.cadence_looks import look_path_driver as registrar


HERE = Path(__file__).resolve().parent
FROZEN = runpy.run_path(str(HERE / "look_path/suite/run_suite.py"))
VARIANTS = runpy.run_path(str(HERE / "look_path/suite-v2/fixtures.py"))
FREEZE3 = runpy.run_path(str(HERE / "look_path/suite-v3/bundle_cases.py"))
ROOT = Path(__file__).resolve().parents[3]
SPANS = ("ctl-01-s01", "ctl-01-s02")
REFERRED = {"boot_mismatch", "ambiguous_overlap"}
HIDDEN = {"L002", "L005", "L008", "L009", "L011", "L012"}
CLI = ("import sys\n"
       "from joulewise.cadence_looks.controls_dc_certificates import main\n"
       "raise SystemExit(main(sys.argv[1:], synthetic=True))\n")


def digest(raw):
    return sha256(raw).hexdigest()


class World:
    """One synthetic tree: both span copies, their offload manifests outside the copies, and the two Check items."""

    def __init__(self, base, pristine, build=None):
        self.base = base
        self.root = base / "source"
        shutil.copytree(pristine, self.root)
        if build is not None:
            build(self.root)
        self.spans = self.root / "spans"
        self.private = base / "private"
        self.private.mkdir(mode=0o700)
        self.kit = self.root / "authority/kit.json"
        self.offload = base / "offload"
        self.offload.mkdir()
        self.run_state = base / "RUN_STATE.md"
        self.write_checks()

    def manifest(self, span):
        return self.offload / (span + ".SHA256SUMS")

    def write_checks(self, *, check_digest=None):
        lines = []
        for index, span in enumerate(SPANS, 1):
            copy = self.spans / span
            rows = "".join(f"{digest(path.read_bytes())}  ./{path.relative_to(copy).as_posix()}\n"
                           for path in sorted(copy.rglob("*")) if path.is_file())
            self.manifest(span).write_text(rows)
            named = check_digest or digest(rows.encode())
            lines += [f"{2 * index - 1}. **Synthetic close {span}**",
                      f"{2 * index}. **Synthetic Check {span} {named}**"]
        self.run_state.write_text("\n\n".join(lines) + "\n")

    def common(self):
        return ["--source", str(self.spans), "--run-state", str(self.run_state),
                "--runner-commit", registrar.RUNNER, "--out", str(self.private)]

    def pins_argv(self):
        argv = ["pins", *self.common()]
        for index, span in enumerate(SPANS, 1):
            argv += ["--span", span, str(2 * index - 1), str(2 * index), str(self.manifest(span))]
        return argv

    def certify_argv(self):
        return ["certify", *self.common(), "--kit", str(self.kit), "--pins", str(self.private / "input-pins.json")]

    def run(self):
        """Both operations in process; the summary line of ``certify``."""
        certify.run(self.pins_argv())
        return certify.run(self.certify_argv(), synthetic=True)

    def cli(self, argv):
        result = subprocess.run([sys.executable, "-B", "-c", CLI, *argv], capture_output=True, check=False,
                                cwd=ROOT)
        return result.returncode, result.stdout, result.stderr

    def routing(self):
        return json.loads((self.private / certify.ROUTING).read_bytes())

    def certificates(self, directory=None):
        directory = (directory or self.private) / certify.CERTIFICATES
        return {path.name: path.read_bytes() for path in sorted(directory.iterdir())}

    def stage1(self, disposition=None):
        """The look's own stage 1, through the frozen registrar, on a copy of this world."""
        source, bench = self.base / "stage-source", self.base / "bench"
        shutil.copytree(self.root, source)
        for parent in ("private", "public"):
            (bench / parent / registrar.LOOK).mkdir(parents=True, mode=0o700)
        operations = ["install-v2"]
        if disposition is not None:
            (source / "authority/disposition.json").write_bytes(disposition)
            operations.append("attest-disposition")
        for operation in operations:
            result = subprocess.run([sys.executable, "-B", registrar.__file__, operation, str(source), str(bench),
                                     "none"], capture_output=True, check=False)
            assert (result.returncode, result.stdout, result.stderr) == (0, b"", b""), result
        result = subprocess.run([sys.executable, "-B", registrar.__file__, "stage1", str(source), str(bench), "none"],
                                capture_output=True, check=False)
        return result.returncode, result.stderr, bench / "private" / registrar.LOOK


class DcCertificateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory(prefix="ctl01-dc-certificates-")
        cls.addClassCleanup(temporary.cleanup)
        cls.base = Path(temporary.name).resolve()
        cls.pristine = cls.base / "pristine"
        FROZEN["unpack"](cls.pristine)

    def world(self, name, build=None):
        directory = self.base / name
        directory.mkdir()
        return World(directory, self.pristine, build)

    @staticmethod
    def freeze2(profile):
        return lambda root: VARIANTS["make"](root, profile)

    @staticmethod
    def freeze3(profile):
        return lambda root: FREEZE3["materialize"](root, profile, FREEZE3["catalog"]()["profiles"][profile])

    def test_certificates_are_stage1_certificates_byte_for_byte(self):
        world = self.world("same-bytes")
        line = world.run()
        self.assertTrue(line.startswith("DC-IN CERTIFICATES ok=12 disposition=0 referral=0 not_dispatched=0 "
                                        "code.ok=12 dc_in_quorum=yes routes=none routing_sha256="), line)
        status, stderr, private = world.stage1()
        self.assertEqual((status, stderr), (0, b""))
        self.assertEqual((world.private / "input-pins.json").read_bytes(), (private / "input-pins.json").read_bytes())
        ours = world.certificates()
        self.assertEqual(sorted(ours), [f"L{index:03}.json" for index in range(1, 13)])
        self.assertEqual(ours, world.certificates(private))
        routing = world.routing()
        self.assertEqual((routing["routes"], routing["requests"], routing["referrals"]), ([], [], []))
        self.assertEqual({row["class"] for row in routing["legs"]}, {"ok"})
        self.assertEqual([row["certificate_sha256"] for row in routing["legs"]],
                         [digest(raw) for raw in ours.values()])
        # A rerun on the same inputs is a no-op, and its summary is the same line.
        before = {path: path.stat().st_mtime_ns for path in world.private.rglob("*")}
        self.assertEqual(world.run(), line)
        self.assertEqual({path: path.stat().st_mtime_ns for path in world.private.rglob("*")}, before)

    def test_each_code_names_what_the_leg_needs(self):
        # Freeze 2's variants for six codes on L002. Its meter_absent variant leaves other legs' streams sampled,
        # which RL-202a section 2 item 4 calls not_bracketed (one of the four superseded assertions), so the
        # genuine meter_absent is freeze 3's span with no streaming sample: all three pilot legs.
        cases = {code: (self.freeze2(code), ("L002",)) for code in VARIANTS["CODES"] - {"meter_absent"}}
        cases["meter_absent"] = (self.freeze3("absent_span"), ("L001", "L002", "L003"))
        for code, (build, affected) in sorted(cases.items()):
            with self.subTest(code=code):
                world = self.world("code-" + code, build)
                world.run()
                routing = world.routing()
                rows = {row["leg_id"]: row for row in routing["legs"]}
                certificates = world.certificates()
                entries = []
                for leg in affected:
                    raw = certificates[leg + ".json"]
                    self.assertEqual(json.loads(raw)["dc_code"], code)
                    entries.append(dict(leg_id=leg, code=code, certificate_sha256=digest(raw)))
                    row = rows.pop(leg)
                    self.assertEqual((row["dc_code"], row["certificate_sha256"]), (code, digest(raw)))
                    self.assertEqual(row["class"], "referral" if code in REFERRED else "disposition")
                self.assertEqual({other["class"] for other in rows.values()}, {"ok"})
                if code in REFERRED:
                    self.assertEqual((routing["referrals"], routing["requests"]), (entries, []))
                    self.assertEqual(routing["routes"], ["research_lead_referral"])
                else:
                    self.assertEqual((routing["requests"], routing["referrals"]), (entries, []))
                    self.assertEqual(routing["routes"], ["research_lead_disposition"])
                # Five hidden legs over three levels keep DC-in without L002.
                self.assertEqual(routing["quorum"], dict.fromkeys(("gpu_rail", "cpu_rail", "rail_sum", "dc_in"),
                                                                  True))

    def test_dc_in_left_under_four_hidden_legs_over_three_levels_goes_to_ed(self):
        for profile in ("three_left", "two_levels"):
            with self.subTest(profile=profile):
                world = self.world("quorum-" + profile, self.freeze2(profile))
                line = world.run()
                routing = world.routing()
                affected = set(VARIANTS["missing"](profile))
                self.assertEqual({row["leg_id"] for row in routing["requests"]}, affected)
                self.assertEqual(routing["routes"], ["research_lead_disposition", "ed"])
                self.assertEqual(routing["quorum"], dict(gpu_rail=True, cpu_rail=True, rail_sum=True, dc_in=False))
                self.assertIn(" dc_in_quorum=no routes=research_lead_disposition,ed ", line)

    def test_a_disposition_against_these_certificates_is_the_one_stage1_accepts(self):
        world = self.world("disposition", self.freeze2("stream_unclosed"))
        world.run()
        requests = world.routing()["requests"]
        self.assertEqual([row["leg_id"] for row in requests], ["L002"])
        status, stderr, _ = world.stage1()
        self.assertEqual((status, stderr), (2, b"REFUSE PREFLIGHT INPUT_CHANNELS\n"))
        disposition = json.dumps({"schema": "joulewise.cadence_ctl_dc_disposition.v1", "legs": requests},
                                 sort_keys=True, separators=(",", ":")).encode()
        shutil.rmtree(world.base / "stage-source")
        shutil.rmtree(world.base / "bench")
        status, stderr, private = world.stage1(disposition)
        self.assertEqual((status, stderr), (0, b""))
        self.assertEqual(world.certificates(), world.certificates(private))

    def test_no_reading_is_decoded_and_readings_do_not_move_a_code(self):
        refuse = AssertionError("a measurement decoder was called")
        world = self.world("blind")
        with patch.object(reader.meter, "samples", side_effect=refuse), \
                patch.object(reader.meter, "parse_bytes", side_effect=refuse), \
                patch.object(reader.meter, "parse", side_effect=refuse), \
                patch.object(reader.meter, "load", side_effect=refuse), \
                patch.object(reader.meter, "integrate", side_effect=refuse), \
                patch.object(reader, "decoded_stream", side_effect=refuse), \
                patch.object(reader, "_attach_dc", side_effect=refuse), \
                patch.object(reader, "_join_native_rails", side_effect=refuse):
            world.run()
        before = {name: json.loads(raw) for name, raw in world.certificates().items()}

        changed = self.world("blind-readings")
        span = changed.spans / "ctl-01-s01"
        FROZEN["mutate"](changed.root, None, "tamper_dc_value")
        FROZEN["reanchor"](changed.root, span)
        changed.write_checks()
        changed.run()
        after = {name: json.loads(raw) for name, raw in changed.certificates().items()}
        timing = ("dc_code", "H_ns", "candidates", "stream", "dc_times_sha256", "offset_ns", "method")
        for name in before:
            self.assertEqual({key: before[name].get(key) for key in timing},
                             {key: after[name].get(key) for key in timing}, name)
        self.assertNotEqual(before["L001.json"]["stream_sha256"], after["L001.json"]["stream_sha256"])

    def test_command_prints_counts_only_and_refuses_with_one_token(self):
        world = self.world("cli")
        status, stdout, stderr = world.cli(world.pins_argv())
        self.assertEqual((status, stderr), (0, b""))
        self.assertRegex(stdout, rb"^INPUT PINS spans=2 input_pins_sha256=[0-9a-f]{64}\n$")
        status, stdout, stderr = world.cli(world.certify_argv())
        self.assertEqual((status, stderr), (0, b""))
        self.assertRegex(stdout, rb"^DC-IN CERTIFICATES ok=12 [^\n]* routing_sha256=[0-9a-f]{64}\n$")
        self.assertNotIn(b"L0", stdout)
        self.assertEqual(stat.S_IMODE((world.private / certify.CERTIFICATES).stat().st_mode), 0o700)
        for path in (world.private / certify.CERTIFICATES).iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

        # A certificate that differs from what the inputs give refuses, and nothing is rewritten.
        target = world.private / certify.CERTIFICATES / "L004.json"
        target.write_bytes(target.read_bytes() + b" ")
        self.assertEqual(world.cli(world.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertTrue(target.read_bytes().endswith(b" "))

    def test_refusals_before_any_certificate(self):
        unchained = self.world("unchained")
        certify.run(unchained.pins_argv())
        unchained.write_checks(check_digest="0" * 64)
        self.assertEqual(unchained.cli(unchained.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertFalse((unchained.private / certify.CERTIFICATES).exists())

        # A copy that lacks a file its offload manifest lists cannot be pinned.
        short = self.world("short-copy")
        (short.spans / "ctl-01-s02/hazards/meter/stream-001.jsonl").unlink()
        self.assertEqual(short.cli(short.pins_argv()), (2, b"", b"REFUSE DC-CERT INPUT_BINDING\n"))
        self.assertFalse((short.private / "input-pins.json").exists())

        # A receipt-listed stream absent from the copy and its pins is always fresh (RL-202 2.3), never a code.
        missing = self.world("missing-stream")
        (missing.spans / "ctl-01-s02/hazards/meter/stream-001.jsonl").unlink()
        missing.write_checks()
        certify.run(missing.pins_argv())
        self.assertEqual(missing.cli(missing.certify_argv()), (2, b"", b"REFUSE DC-CERT INPUT_CHANNELS\n"))
        self.assertFalse((missing.private / certify.CERTIFICATES).exists())

        open_out = self.world("open-out")
        open_out.private.chmod(0o755)
        self.assertEqual(open_out.cli(open_out.pins_argv()), (2, b"", b"REFUSE DC-CERT LAYOUT\n"))
        self.assertEqual(list(open_out.private.iterdir()), [])

    def test_pins_leave_out_an_inner_manifest_and_refuse_a_link(self):
        world = self.world("pins")
        certify.run(world.pins_argv())
        expected = (world.private / "input-pins.json").read_bytes()
        inner = self.world("inner-manifest")
        for span in SPANS:
            shutil.move(inner.manifest(span), inner.spans / span / "SHA256SUMS")
        argv = ["pins", *inner.common()]
        for index, span in enumerate(SPANS, 1):
            argv += ["--span", span, str(2 * index - 1), str(2 * index), str(inner.spans / span / "SHA256SUMS")]
        certify.run(argv)
        self.assertEqual((inner.private / "input-pins.json").read_bytes(), expected)

        linked = self.world("linked")
        os.symlink("runner_receipt.json", linked.spans / "ctl-01-s01/extra.json")
        with self.assertRaises(GateRefusal) as caught:
            certify.run(linked.pins_argv())
        self.assertEqual(caught.exception.notice, "REFUSE PREFLIGHT INPUT_BINDING\n")
        self.assertFalse((linked.private / "input-pins.json").exists())
