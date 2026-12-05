"""Run the unchanged freeze against the controls builder under test discovery."""

from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from importlib import import_module
from importlib.util import find_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from joulewise.cadence_looks import controls_print as controls
from joulewise.cadence_looks import controls_manifest as manifest
from joulewise.cadence_looks import controls_release as release

from . import ctl_v2_adapter as adapter
from . import synthetic_acceptance as vectors
from .ctl_print_adapter import check_fixture
from .frozen_v3.test_ctl01_hand_vectors import frozen_kernel


class TestFrozenControlsPrint(vectors.Contract):
    def setUp(self):
        super().setUp()
        validator = patch.object(vectors, "VALIDATE", check_fixture)
        validator.start()
        self.addCleanup(validator.stop)


class TestControlsPrintProjection(unittest.TestCase):
    def test_pair_depth_from_fresh_calls(self):
        def episode(kind, counts):
            return controls.Episode(kind, (), controls.Delivery(counts, 0, 0, 0, 120),
                                    (2000,) * len(counts), 106, "a" * 64)

        self.assertEqual(controls.compare_pair(episode("split", (342, 341, 341)),
                                               episode("plain", (1024,))), (2342, 3024))

    def test_zero_pin_refuses_even_if_committed(self):
        committed, candidate = vectors.example()
        committed["plan"]["code_sha"] = candidate["plan"]["code_sha"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "binding"):
            check_fixture(committed, candidate)

    def test_public_projection_is_unchanged_by_private_values(self):
        committed, candidate = vectors.example()
        public = committed["public"]
        expected = (b'{"commit":"' + b"b" * 40 + b'","look_id":"lm-ctl-01","manifest_sha256":"'
                    + public["manifest_sha256"].encode() + b'","n_legs":12,"stage1_sha256":"'
                    + public["stage1_sha256"].encode() + b'"}')
        self.assertEqual(controls.encode_public_projection(candidate["public"], public), expected)

        variant = deepcopy(candidate)
        variant["private"]["phases"]["dc_in"][-1] = 98
        variant["private"]["qualifier"] = "no"
        check_fixture(committed, variant)
        self.assertEqual(controls.encode_public_projection(variant["public"], public), expected)

    def test_public_projection_refuses_a_word_even_if_committed(self):
        committed, candidate = vectors.example()
        committed["public"]["qualifier"] = candidate["public"]["qualifier"] = "yes"
        with self.assertRaisesRegex(ValueError, "public disclosure"):
            check_fixture(committed, candidate)


ROOT = Path(__file__).resolve().parents[3]


SHARED_MODULES = "5a8ac8ff6753caf76cac01bfc4d15d6f0385afc5"


def instrument_freeze_fixture(artifacts, mode, *, layout=None):
    """Bind the fixture artifacts and apply exactly one source or authority mutation."""
    commits, instrument_stage1 = adapter.instrument_commitments()
    schema_key = manifest.INSTRUMENT_SCHEMA_PATH
    if mode == "schema_draft":
        instrument = json.loads(artifacts["instrument_manifest"])
        instrument["status"] = "draft"
        artifacts["instrument_manifest"] = manifest.canonical(instrument)
    if mode == "schema_missing_blob":
        del commits[adapter.SCHEMA_COMMIT][schema_key]
    if mode == "schema_mismatch":
        commits[adapter.SCHEMA_COMMIT][schema_key] += b" "
    if mode == "instrument_stage1_draft":
        instrument_stage1["status"] = "draft"
    if mode == "instrument_stage1_missing_blob":
        del commits[adapter.STAGE1_COMMIT]["instrument_stage1"]
    if mode == "instrument_stage1_mismatch":
        commits[adapter.STAGE1_COMMIT]["instrument_stage1"] += b" "
    if mode == "hold_wrong_kit":
        artifacts["hold"] = adapter.synthetic_hold(2, kit="f2-inst-02")
    if mode == "hold_extra_window":
        hold = json.loads(artifacts["hold"])
        hold["f2-inst-01/L001"]["gpu_rail"]["sd90_w"] = 1
        artifacts["hold"] = manifest.canonical(hold)

    pins = {name: sha256(raw).hexdigest() for name, raw in artifacts.items()}
    instrument_stage1["manifest_sha256"] = pins["instrument_manifest"]
    document = json.loads(adapter.make_manifest(controls.LOOK_ID, "controls", pins, layout=layout))
    if mode == "schema_absent":
        del document["instrument_output_schema"]
    if mode == "schema_unpinned":
        document["instrument_output_schema"]["commit"] = "0" * 40
    if mode == "schema_path_mismatch":
        document["instrument_output_schema"]["path"] = "other.schema.json"
    if mode == "instrument_stage1_absent":
        del document["instrument_stage1"]
    if mode == "instrument_stage1_unpinned":
        document["instrument_stage1"]["stage1_sha256"] = "0" * 64
    if mode == "instrument_stage1_unregistered":
        instrument_stage1["revision"] = "a" * 40

    artifacts["manifest"] = manifest.canonical(document)
    digest = sha256(artifacts["manifest"]).hexdigest()
    revision = "b" * 40
    history = [instrument_stage1, dict(kind="design_pass", look_id=controls.LOOK_ID),
               dict(kind="byte_pass", look_id=controls.LOOK_ID, manifest_sha256=digest, hand_vectors_passed=True),
               dict(kind="receipt", look_id=controls.LOOK_ID, manifest_sha256=digest, revision=revision)]
    commits[revision] = artifacts
    working = dict(artifacts)
    if mode == "hold_mismatch":
        working["hold"] = adapter.synthetic_hold(2)
    return dict(current_revision=revision, committed=commits, working=working, history=history)


def worker_fixture(directory, mode, synthetic_path=False, *, close_positions=None, registered_root=None):
    """Drive the real worker in a child with invented commitments and records."""
    import joulewise.cadence_looks as looks

    with ExitStack() as scope:
        scope.enter_context(patch.object(tempfile, "tempdir", str(directory)))
        scope.enter_context(frozen_kernel())
        if find_spec("joulewise.cadence_looks.transfer_release") is None:
            source = directory / "shared-source"
            source.mkdir(exist_ok=True)
            for name in ("manifest_dispatch.py", "transfer_release.py"):
                git_path = f"{SHARED_MODULES}:joulewise/cadence_looks/{name}"
                (source / name).write_bytes(subprocess.check_output(["git", "show", git_path], cwd=ROOT))
            looks.__path__.append(str(source))
        v2 = import_module("tests.contracts.cadence_looks.frozen_v3.test_ctl01_print_v2")
        _run_worker_fixture(directory, mode, synthetic_path, v2, scope, close_positions, registered_root or directory)


def _run_worker_fixture(directory, mode, synthetic_path, v2, scope, close_positions, registered_root):
    if synthetic_path:
        # The local host denies even an invented RESTRICTED directory.
        scope.enter_context(patch.object(release, "PRIVATE_NAME", "synthetic-output"))

    positions = v2.complete()
    if close_positions is not None:
        positions = tuple(close_positions(positions))
    count = sum(leg.admitted for leg in positions)
    roster = {"n_legs": count, "legs": vectors.example()[0]["legs"]}
    episode_payloads = [None if leg.episode is None else v2.rec.to_json(leg.episode).encode() for leg in positions]
    for leg, episode_bytes in zip(positions, episode_payloads, strict=True):
        roster["legs"][leg.leg_id].update(
            script_sha=leg.work_sha256, kind=leg.kind, admitted=leg.admitted, g0_released=leg.g0_released,
            episode_id=None if leg.episode is None else leg.episode.episode_id,
            episode_sha256=None if episode_bytes is None else sha256(episode_bytes).hexdigest(),
        )
    committed_stage1 = manifest.canonical(roster)
    selected = deepcopy(roster)
    if mode in ("stale_bytes_only", "prior_kit_self_digest"):
        for row in selected["legs"].values():
            row["identity"][1] = sha256(b"prior synthetic kit revision").hexdigest()
    if mode in ("diagnostic_3w", "diagnostic_4w"):
        selected["synthetic_mean_w"] = int(mode[-2])
    if mode == "committed_nested_extra":
        selected["legs"]["L002"]["synthetic_mean_w"] = 4

    stage1_bytes = manifest.canonical(selected)
    if mode == "committed_nested_extra":
        committed_stage1 = stage1_bytes

    freeze_inputs = instrument_freeze_fixture(dict(adapter.freeze_artifacts()), mode,
                                              layout=adapter.release_layout(registered_root))
    digest = sha256(freeze_inputs["working"]["manifest"]).hexdigest()
    stage1_sha = sha256(committed_stage1).hexdigest()
    stage1_revision = "c" * 40
    freeze_inputs["committed"][stage1_revision] = {"stage1": committed_stage1}
    history = freeze_inputs["history"]
    if mode != "unregistered_stage1":
        history.append(dict(kind="stage1", look_id=controls.LOOK_ID, manifest_sha256=digest,
                            revision=stage1_revision, stage1_sha256=stage1_sha, n_legs=count))
    if mode == "withheld":
        history.append({"kind": "ctl01_withheld", "reason": "no_dc_in_floor"})

    class SyntheticFailure(Exception):
        pass

    def first_read(bound_legs):
        (directory / "first-read").touch(exist_ok=False)
        for bound, leg in zip(bound_legs, positions, strict=True):
            assert bound.binding.leg_id == leg.leg_id and bound.script_sha256 == leg.work_sha256
        print("invented reader output", flush=True)
        subprocess.run([sys.executable, "-B", "-c", "import os; os.write(2, b'invented child output\\n')"], check=True)
        if mode == "builtin":
            raise ValueError("invented diagnostic")
        if mode == "custom":
            raise SyntheticFailure("invented diagnostic")
        return tuple(release.LegRead(bound.binding, leg.kind, leg.admitted, leg.g0_released,
                                     episode_bytes, leg.work_bytes)
                     for bound, leg, episode_bytes in zip(bound_legs, positions, episode_payloads, strict=True))

    args = dict(
        freeze_inputs=freeze_inputs, stage1_bytes=stage1_bytes,
        blind=dict(look_id=controls.LOOK_ID,
                   manifest_sha256=sha256(b"wrong manifest").hexdigest() if mode == "wrong_manifest" else digest,
                   commit=stage1_revision, n_legs=count,
                   stage1_sha256=stage1_sha if mode == "stale_bytes_only" else sha256(stage1_bytes).hexdigest()),
        execution_host="invented-host", local_host="wrong-host" if mode == "host" else "invented-host",
        first_read=first_read,
    )
    if mode == "other_integrator":
        def constant_level(trace, start, end, *, mapping):
            return v2.EnergyEstimate(trace.values[0] * ((end - start) / v2.NS), 0, "constant", ())

        alternate = replace(v2.KERNEL, trace_energy=constant_level)
        hidden = v2.pri(positions, kernel=alternate)["legs"][1]["channels"]["gpu_rail"]["hidden"]
        assert hidden["call_j"] == 0.0
        try:
            release.run_controls_worker(**args, kernel=alternate)
        except TypeError as error:
            if "unexpected keyword argument 'kernel'" not in str(error):
                raise
            return
        raise AssertionError("worker accepted a caller-selected integrator")
    if mode == "foreign_integrator_source":
        foreign = directory / "other_integrator.py"
        foreign.write_bytes(b"def _integrate(*args, **kwargs): return 0\n")
        scope.enter_context(patch.object(release, "find_spec", side_effect=lambda name:
            spec_from_file_location(name, foreign) if name == "joulewise.reduce" else find_spec(name)))
    release.run_controls_worker(**args)


class TestControlsRelease(unittest.TestCase):
    def test_instrument_inputs_require_registered_commitments(self):
        cases = (
            (controls.Refusal.INSTRUMENT_SCHEMA_BINDING,
             ("schema_absent", "schema_unpinned", "schema_draft", "schema_missing_blob",
              "schema_mismatch", "schema_path_mismatch")),
            (controls.Refusal.INSTRUMENT_STAGE1_BINDING,
             ("instrument_stage1_absent", "instrument_stage1_unpinned", "instrument_stage1_draft",
              "instrument_stage1_missing_blob", "instrument_stage1_mismatch", "instrument_stage1_unregistered")),
            (controls.Refusal.INSTRUMENT_HOLD_BINDING, ("hold_mismatch", "hold_wrong_kit", "hold_extra_window")),
        )
        artifacts = dict.fromkeys(manifest.CODE_PATHS, b"synthetic code fixture")
        artifacts["restricted_schema"] = b"different synthetic schema fixture"
        artifacts.update(adapter.instrument_artifacts())
        freeze = manifest.verify_freeze(**instrument_freeze_fixture(dict(artifacts), "ok"))
        self.assertEqual(freeze.instrument_pool["gpu_rail", 10], (0.5, ()))
        for reason, modes in cases:
            for mode in modes:
                with self.subTest(mode=mode), self.assertRaises(controls.ControlsRefusal) as caught:
                    manifest.verify_freeze(**instrument_freeze_fixture(dict(artifacts), mode))
                self.assertIs(caught.exception.reason, reason)

    def test_pinned_hold_controls_floor_units(self):
        from .ctl_print_release_acceptance import TestControlsReleaseFreeze

        TestControlsReleaseFreeze("test_stage2_floor_units_depend_on_pinned_hold").debug()

    def test_v3_and_v31_have_independent_verified_inventories(self):
        path = Path(__file__).resolve().parent
        inventories = (
            ("frozen_v3", "SUITE-v3.sha256",
             "71e9f515023092b5313c9fa1facc5c7d9b2a7977b0dbaf860cee121dbdd48c74"),
            ("frozen_v3_1", "SUITE-v3.1.sha256",
             "98ee283dd85b5da44dca7f730cef8e4bbfb4fdcdb5bf688a2420e791548a31c2"),
            ("frozen_v3_2", "SUITE-v3.2.sha256",
             "18cbb50ba312b7dcdc14d99c6ed3da7dfc7a339fecf935b5f5148f3514c6f36e"),
        )
        for folder, inventory, inventory_digest in inventories:
            root = path / folder
            raw = (root / inventory).read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), inventory_digest)
            for line in raw.decode("ascii").splitlines():
                digest, name = line.split("  ", 1)
                with self.subTest(freeze=folder, artifact=name):
                    self.assertEqual(sha256((root / name).read_bytes()).hexdigest(), digest)
        relative = "test_ctl01_print_v2.py"
        historical = (path / "frozen_v3" / relative).read_bytes()
        active = (path / "frozen_v3_1" / relative).read_bytes()
        old = b'(None, "incomplete_recovery"))'
        self.assertEqual(historical.count(old), 1)
        self.assertEqual(active, historical.replace(old, b'(None, "recovery_incomplete"))', 1))
        # RL-248 §1.3: v3.2 is v3.1 with the 24 H_<leg>_<mode>_positive and the two
        # P_turn_<mode>_hidden_tokens expectations replaced, and every other file unchanged.
        replacements = (
            (b'''            tc.assertEqual(row["envelope"]["hidden_tokens"], 0)
    else:
        reject_leg(tc, leg, "envelope_counts")
''', b'''            tc.assertEqual(row["envelope"]["hidden_tokens"], 0)
    elif type(value) is int and value > 0:
        # RL-248: a logged reasoning count is admitted and the row equals the zero row.
        zero = make_leg(key)
        if mode == "native":
            event = packed(zero.episode)
            event["turns"][0]["hidden_tokens"] = 0
            zero = replace(zero, episode=rec.from_json(rec.Episode, blob(event)))
        else:
            zero = marked_turn(zero, fixture.Turn, hidden_tokens=0)
        row = one(leg)
        tc.assertEqual(row["disposition"], "admitted")
        tc.assertEqual(blob(row), blob(one(zero)))
    else:
        reject_leg(tc, leg, "envelope_counts")
'''),
            (b'"decode_tokens", "hidden_tokens"):', b'"decode_tokens"):'),
        )
        expected = active
        for old, new in replacements:
            self.assertEqual(expected.count(old), 1)
            expected = expected.replace(old, new, 1)
        self.assertEqual((path / "frozen_v3_2" / relative).read_bytes(), expected)
        prior = (path / "frozen_v3_1" / "SUITE-v3.1.sha256").read_bytes()
        prior_digest = sha256(active).hexdigest().encode()
        self.assertEqual(prior.count(prior_digest), 1)
        self.assertEqual((path / "frozen_v3_2" / "SUITE-v3.2.sha256").read_bytes(),
                         prior.replace(prior_digest, sha256(expected).hexdigest().encode(), 1)
                         + sha256(prior).hexdigest().encode() + b"  SUITE-v3.1.sha256\n")

    def run_worker(self, directory, mode, *, synthetic_path=False):
        for destination in ("private", "public"):
            (directory / destination / controls.LOOK_ID).mkdir(parents=True, exist_ok=True)
        launcher = ("import sys; from pathlib import Path; "
                    "from tests.contracts.cadence_looks.test_ctl_print import worker_fixture; "
                    "worker_fixture(Path(sys.argv[1]), sys.argv[2], sys.argv[3] == '1')")
        command = [sys.executable, "-B", "-c", launcher, str(directory), mode, str(int(synthetic_path))]
        return subprocess.run(command, cwd=ROOT, capture_output=True)

    def test_withheld_precedence_and_closed_rows(self):
        for dc, sizes, reason in (([], [], "no_dc_in_floor"), ([800], [], "no_prefill_size"),
                                  ([800], [2000], "dose_under_floor_at_k2")):
            recorded = []
            self.assertFalse(manifest.select_reservation(observations=dict(gpu_token_floors=[900],
                dc_token_floors=dc, qualified_prefills=sizes), append=recorded.append))
            self.assertEqual(recorded, [{"kind": "ctl01_withheld", "reason": reason}])
            with self.assertRaisesRegex(ValueError, "ctl01_withheld"):
                manifest.append_withheld({**recorded[0], "value": None}, self.fail)

    def test_worker_publishes_once_and_confines_failure_diagnostics(self):
        if find_spec("joulewise.cadence_looks.transfer_release") is None:
            self.skipTest("shared instrument failure vocabulary awaits the combined checkout")
        for mode, status, stderr in (
            ("ok", 0, b""), ("builtin", 1, b"stage2_error\nValueError\n"),
            ("custom", 1, b"stage2_error\nOtherError\n"),
            ("withheld", 2, b"REFUSE controls look before read\n"),
            ("host", 2, b"REFUSE controls look before read\n"),
        ):
            with self.subTest(mode=mode), TemporaryDirectory() as directory:
                base = Path(directory)
                restricted = base / "private" / controls.LOOK_ID / "RESTRICTED"
                public = base / "public" / controls.LOOK_ID / release.PUBLIC_NAME
                result = self.run_worker(base, mode)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (status, b"", stderr))
                self.assertIs(public.exists(), status == 0)
                self.assertIs(restricted.exists(), status < 2)
                if status < 2:
                    self.assertIn(b"invented reader output", (restricted / "stdout").read_bytes())
                    self.assertIn(b"invented child output", (restricted / "stderr").read_bytes())
                    original = public.read_bytes() if status == 0 else None
                    self.assertEqual({file.name for file in restricted.iterdir()},
                                     release.PRIVATE_NAMES if status == 0 else {"stdout", "stderr"})
                    retry = self.run_worker(base, mode)
                    self.assertEqual((retry.returncode, retry.stdout, retry.stderr),
                                     (2, b"", b"REFUSE controls look before read\n"))
                    if original is not None:
                        self.assertEqual(public.read_bytes(), original)
                        self.assertEqual(set(json.loads(original)),
                                         {"look_id", "manifest_sha256", "commit", "stage1_sha256", "n_legs"})

    def test_worker_refuses_uncommitted_or_nonblind_stage1_before_reservation(self):
        for mode in ("wrong_manifest", "stale_bytes_only", "prior_kit_self_digest",
                     "diagnostic_3w", "diagnostic_4w", "committed_nested_extra", "unregistered_stage1",
                     "schema_unpinned", "instrument_stage1_draft", "hold_wrong_kit"):
            with self.subTest(mode=mode), TemporaryDirectory() as directory:
                base = Path(directory)
                result = self.run_worker(base, mode, synthetic_path=True)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, b"", b"REFUSE controls look before read\n"))
                self.assertFalse((base / "first-read").exists())
                self.assertFalse((base / "private" / controls.LOOK_ID / "synthetic-output").exists())
                self.assertFalse((base / "public" / controls.LOOK_ID / release.PUBLIC_NAME).exists())

    def test_worker_uses_exact_pinned_integrator_and_committed_stage1(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            result = self.run_worker(base, "ok", synthetic_path=True)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
            self.assertTrue((base / "first-read").exists())
            restricted = base / "private" / controls.LOOK_ID / "synthetic-output"
            public = base / "public" / controls.LOOK_ID / release.PUBLIC_NAME
            report = json.loads((restricted / "controls.json").read_bytes())
            hidden = report["legs"][1]["channels"]["gpu_rail"]["hidden"]
            self.assertEqual(hidden["call_j"], 14.0)
            self.assertEqual(json.loads(public.read_bytes())["commit"], "c" * 40)
        for mode, expected in (
            ("other_integrator", (0, b"", b"")),
            ("foreign_integrator_source", (2, b"", b"REFUSE controls look before read\n")),
        ):
            with self.subTest(mode=mode), TemporaryDirectory() as directory:
                base = Path(directory)
                result = self.run_worker(base, mode, synthetic_path=True)
                self.assertEqual((result.returncode, result.stdout, result.stderr), expected)
                self.assertFalse((base / "first-read").exists())
                self.assertFalse((base / "private" / controls.LOOK_ID / "synthetic-output").exists())
                self.assertFalse((base / "public" / controls.LOOK_ID / release.PUBLIC_NAME).exists())
