"""Exercise the desk and stage-1 readers with records from the pinned ctl writer."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tarfile
from unittest import TestCase
from unittest.mock import patch

from joulewise.cadence_looks import controls_dc_certificates as desk
from joulewise.cadence_looks import controls_layout, controls_reader, controls_run, custody_pins
from joulewise.cadence_looks.controls_book import ORIGIN
from joulewise.cadence_looks.controls_inputs import apply_disposition, make_inputs
from joulewise.cadence_looks.controls_time_fields import TimeFieldError, project_json
from tests.contracts.cadence_looks import look_path_driver as registrar
from tests.git_fixture import init_git_fixture


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).with_name("ctl_writer_fixture") / "inputs.tar.xz"
SCHEMAS = ROOT / "docs/process/cadence/looks"
RUNNER = "f45e22e4efa6b48dd05f099f39eb62246e324177"
SPANS = (("cq-ctl-01-s01-a1", "563", "565"), ("cq-ctl-01-s02-a1", "568", "570"))
LEG = "L001"
RUN_ID = "cadence-cl-ctl-01-l001"


def digest(raw):
    return sha256(raw).hexdigest()


def write(path, fields):
    raw = (json.dumps(fields, indent=2, sort_keys=True) + "\n").encode()
    path.write_bytes(raw)
    return digest(raw)


class WriterWorld:
    def __init__(self, base):
        self.base = base
        with tarfile.open(FIXTURE) as fixture:
            fixture.extractall(base, filter="data")
        self.source = base / "spans"
        self.private = base / "private"
        self.private.mkdir(mode=0o700)
        self.kit = base / "cl-ctl-01.issued.json"
        self.book = base / "book"
        self.book.mkdir()
        init_git_fixture(self.book, "--quiet")
        registrar.git(self.book, "remote", "add", "origin", ORIGIN)
        self.leg = self.source / SPANS[0][0] / "legs" / LEG
        self.runtime = self.leg / "runtime"

    def pin(self):
        text = []
        span_args = []
        for span, close, check in SPANS:
            directory = self.source / span
            manifest = self.base / (span + ".SHA256SUMS")
            raw = "".join(f"{digest(path.read_bytes())}  ./{path.relative_to(directory).as_posix()}\n"
                          for path in sorted(directory.rglob("*")) if path.is_file()).encode()
            manifest.write_bytes(raw)
            text.extend((f"{close}. **Synthetic close {span}**",
                         f"{check}. **Synthetic Check {span} {digest(raw)}**"))
            span_args.extend(("--span", span, close, check, str(manifest)))
        self.history = "\n\n".join(text) + "\n"
        (self.book / "RUN_STATE.md").write_text(self.history)
        revision = registrar.commit(self.book, "Synthetic Checks")
        self.common = ["--source", str(self.source), "--book", str(self.book), "--checks-commit", revision,
                       "--runner-commit", RUNNER, "--out", str(self.private)]
        return desk.run(["pins", *self.common, *span_args])

    def certify_args(self):
        pins = self.private / desk.PINS
        return ["certify", *self.common, "--kit", str(self.kit), "--kit-sha256", digest(self.kit.read_bytes()),
                "--pins", str(pins), "--pins-sha256", digest(pins.read_bytes())]

    def update_runtime_member(self, member, fields):
        updated_sha = write(self.runtime / member, fields)
        terminal_path = self.runtime / "runtime_custody.json"
        terminal = json.loads(terminal_path.read_bytes())
        terminal["files"][member] = updated_sha
        write(terminal_path, terminal)

    def change_bundle(self, bundle):
        record_path = self.leg / "leg_record.json"
        record = json.loads(record_path.read_bytes())
        record["result"]["bundle"] = bundle
        write(record_path, record)
        result = json.loads((self.runtime / "runtime_result.json").read_bytes())
        result["bundle"] = bundle
        self.update_runtime_member("runtime_result.json", result)


class CtlWriterContractTests(TestCase):
    def setUp(self):
        # A test gets one temporary filesystem. Keep the path, ownership,
        # mode and ACL checks and waive just the production device distinction.
        volumes = patch.object(desk, "_volumes", lambda *_: None)
        volumes.start()
        self.addCleanup(volumes.stop)

    def world(self):
        scratch = TemporaryDirectory(prefix="ctl-writer-contract-")
        self.addCleanup(scratch.cleanup)
        return WriterWorld(Path(scratch.name).resolve())

    def test_writer_spans_certify_and_build_stage1(self):
        world = self.world()
        self.assertRegex(world.pin(), r"^INPUT PINS spans=2 input_pins_sha256=[0-9a-f]{64}\n$")
        summary = desk.run(world.certify_args())
        self.assertIn("code.ok=12", summary)
        self.assertIn("rail_anchor.bounded=12 rail_anchor.unknown=0", summary)
        self.assertIn(" dc_in_quorum=yes routes=none ", summary)

        pins = custody_pins.load_pin_list((world.private / desk.PINS).read_bytes())
        inputs = make_inputs(world.source, world.private, world.kit.read_bytes(), pins["spans"], RUNNER)
        # RL-248 §1.5: the writer's twelve legs are admitted, and stage 1's disposition passes.
        self.assertEqual([admission.disposition for admission in inputs.admissions.values()], ["admitted"] * 12)
        apply_disposition(inputs, None)
        sources = inputs.sources
        self.assertEqual(len(sources.certificates), 12)
        for leg, raw in sources.certificates.items():
            self.assertEqual((world.private / desk.CERTIFICATES / f"{leg}.json").read_bytes(), raw)

        snapshot = {role: (SCHEMAS / f"lm-ctl-01.{name}.schema.json").read_bytes()
                    for role, name in (("stage1_schema", "stage1"), ("inventory_schema", "inputs"))}
        fd, _ = controls_layout.open_directory(world.private)
        try:
            controls_run._build_stage(fd, sources, {"current_revision": "test", "committed": {"test": snapshot}})
        finally:
            os.close(fd)
        stage = json.loads((world.private / "stage1.json").read_bytes())
        inventory_raw = (world.private / "inputs.v1.json").read_bytes()
        inventory = json.loads(inventory_raw)
        self.assertEqual(stage["input_inventory_sha256"], digest(inventory_raw))
        self.assertEqual(len(stage["legs"]), 12)
        for leg_id, row in stage["legs"].items():
            expected = f"cadence-cl-ctl-01-{leg_id.lower()}"
            self.assertEqual(row["identity"][4], leg_id)
            self.assertEqual(row["episode_id"], expected)
            self.assertEqual(inventory["positions"][leg_id]["run_id"], expected)

    def test_writer_fixture_carries_issued_template_and_capture_device_fields(self):
        # Attempt 4 refused INPUT_CHANNELS on these writer fields. The archive must keep them, so the certify
        # test above runs the reader's schemas over the issued template's keys and the adapter's capture header.
        world = self.world()
        metadata = sorted(world.source.glob("cq-ctl-01-s*/legs/L*/runtime/runs/*/metadata.json"))
        self.assertEqual(len(metadata), 12)
        for path in metadata:
            with self.subTest(leg=path.parents[3].name):
                record = json.loads(path.read_bytes())
                policy = record["workload_provenance"]["sampler"]["execution_policy"]
                self.assertEqual(policy["chat_template_kwargs"], {"reasoning_effort": "medium"})
                spec = json.loads(json.loads((path.parent / "config.json").read_bytes())
                                  ["workload_profile"]["prompt_text"])
                self.assertEqual(spec["chat_template_kwargs"], {"reasoning_effort": "medium"})
                device = record["device"]
                self.assertEqual({key: type(device[key]) for key in (
                    "hw_model", "kern_osversion", "kern_bootargs", "kern_boottime", "parse_diagnostics")},
                    {"hw_model": str, "kern_osversion": str, "kern_bootargs": str, "kern_boottime": int,
                     "parse_diagnostics": list})
                self.assertEqual([sorted(entry) for entry in device["parse_diagnostics"]], [[
                    "action", "adapter", "artifact", "byte_count", "capture", "error", "frame_index", "sha256"]])

    def test_native_metadata_accepts_degraded_writer_device_records(self):
        # The generator builds these with the pinned reaping powermetrics adapter and bundle quarantine pass.
        world = self.world()
        records = json.loads((world.base / "degraded-device-records.json").read_bytes())
        self.assertEqual(sorted(records["device"]), [
            "capability_precheck_failed", "capture_reap_absent", "capture_reap_unproven", "rich_telemetry_errors"])
        metadata = json.loads(next(world.runtime.glob("runs/*/metadata.json")).read_bytes())

        def project(**members):
            raw = json.dumps({**metadata, **members}, sort_keys=True)
            return project_json(raw, controls_reader.PRODUCER_METADATA_FIELDS, strict=True)

        for name, device in records["device"].items():
            with self.subTest(device=name):
                project(device=device, serialization_quarantine=records["serialization_quarantine"])
        self.assertEqual(sorted(row["reason"] for row in records["serialization_quarantine"]),
                         ["cycle", "non_finite_number", "non_string_key", "unsupported_type"])
        errors = records["device"]["rich_telemetry_errors"]
        # Deliberate refusals: idle attempt 3 needs a hazard runs root, which a ctl leg never has, and no
        # other undeclared device member is admitted.
        for key in ("rich_telemetry_idle_attempt_3_error", "undeclared"):
            with self.subTest(key=key), self.assertRaises(TimeFieldError):
                project(device={**errors, key: "OSError: synthetic"})

    def test_pins_refuse_wrong_origin_on_writer_world(self):
        world = self.world()
        registrar.git(world.book, "remote", "set-url", "origin", ORIGIN.removesuffix(".git"))
        with self.assertRaisesRegex(controls_layout.GateRefusal, "INPUT_BINDING"):
            world.pin()
        self.assertFalse((world.private / desk.PINS).exists())

    def test_certify_still_binds_budgeted_plan_to_runtime_spec(self):
        world = self.world()
        path = world.leg / "leg_record.json"
        record = json.loads(path.read_bytes())
        self.assertGreater(record["spec"]["budget_s"], 0)
        record["spec"]["quiet_s"] += 1
        write(path, record)
        world.pin()
        with self.assertRaisesRegex(controls_layout.GateRefusal, "INPUT_BINDING"):
            desk.run(world.certify_args())

    def test_certify_refuses_bound_malformed_bundle_names(self):
        for run_id in (
            "cadence-cl-ctl-01-L001",
            "cadence-cl-ctl-01-l002",
            "cadence-cl-ctl-01-l000",
            "cadence-cl-ctl-01-l013",
            "cadence-CL-ctl-01-l001",
            "cadence-cl-ctl-01-l001-extra",
        ):
            with self.subTest(run_id=run_id):
                world = self.world()
                world.change_bundle("runs/" + run_id)
                world.pin()
                with self.assertRaisesRegex(controls_layout.GateRefusal, "ROSTER_IDENTIFIER"):
                    desk.run(world.certify_args())

    def test_certify_refuses_episode_case_alias_of_bound_bundle(self):
        world = self.world()
        member = f"runs/{RUN_ID}/outputs/align_episode.json"
        episode = json.loads((world.runtime / member).read_bytes())
        alias = "cadence-cl-ctl-01-L001"
        episode.update(episode_id=alias, clock_domain=f"joulewise.monotonic:{alias}")
        world.update_runtime_member(member, episode)
        world.pin()
        with self.assertRaisesRegex(controls_layout.GateRefusal, "ROSTER_IDENTIFIER"):
            desk.run(world.certify_args())
