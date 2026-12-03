"""Freeze-2 provider route checks against generated Git histories."""
import contextlib
import io
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

from joulewise.cadence_looks import interim_release as C, manifest as M
from scripts import cadence_look_manifest as CLI
from tests.cadence import look_minirepo as MR
from tests.cadence.test_interim_release import HOST_TOKEN, LOOK, digest, report


class ReportRoute(unittest.TestCase):
    def stage1(self, *, public_root="public"):
        mini = MR.mini_repo(self)
        MR.commit(mini, stage1_sha256="c" * 64)
        ledger = M.load_json(mini / M.LOOK_LEDGER_PATH)
        row = M._look_row(ledger, LOOK)
        row.update(public_root=public_root, custody_root=str(mini.parent / "synthetic-only"),
                   execution_host=HOST_TOKEN)
        self.commit_ledger(mini, ledger, "commit generated execution row")
        return mini, ledger, row

    @staticmethod
    def commit_ledger(mini, ledger, message):
        (mini / M.LOOK_LEDGER_PATH).write_bytes(C.dump(ledger))
        MR.git_commit(mini, message)

    def authorize(self, mini, row):
        return MR.py(mini, "scripts/cadence_look_manifest.py", "authorize-freeze2", "--repo", mini, "--look-id", LOOK,
                     "--expected-coefficients-sha256", row["coefficients_sha256"])

    def assert_refuses_before_report_read(self, mini, reason, route):
        run = subprocess.run
        root = route.removesuffix(f"/{LOOK}/PUBLIC.json")

        def observe(argv, **kwargs):
            paths = (str(arg).split(":", 1)[-1] for arg in argv)
            if any(path == root or path.startswith(f"{root}/") or path.endswith("/PUBLIC.json") for path in paths):
                self.fail(f"attempted Git report read: {argv}")
            return run(argv, **kwargs)

        with mock.patch.object(M.subprocess, "run", side_effect=observe):
            with self.assertRaisesRegex(M.ManifestError, f"{reason}.*{re.escape(route)}"):
                M.freeze2_authority(mini)

    def test_reserved_and_unlisted_routes_refuse_before_git_reads_report(self):
        for root, reason in (("invented/restricted", "reserved"), ("public/Sealed", "reserved"),
                             ("public/custody", "reserved"), ("public/PUBLIC.json", "reserved"),
                             ("invented/public", "allowed public root")):
            with self.subTest(root=root):
                mini, ledger, row = self.stage1(public_root=root)
                row.update(status="run", output_sha256="d" * 64, coefficients_sha256="e" * 64)
                self.commit_ledger(mini, ledger, "publish generated report commitments")
                route = f"{root}/{LOOK}/PUBLIC.json"
                self.assert_refuses_before_report_read(mini, reason, route)
                if root == "invented/restricted":
                    result = self.authorize(mini, row)
                    self.assertEqual((result.returncode, result.stdout), (1, ""))
                    self.assertRegex(result.stderr, f"^REFUSE freeze 2 public authority: .*{reason}.*{re.escape(route)}")

    def test_provider_requires_execution_host_and_custody_root(self):
        for field in ("execution_host", "custody_root"):
            with self.subTest(field=field):
                mini, ledger, row = self.stage1()
                row.pop(field)
                self.commit_ledger(mini, ledger, "record incomplete execution row")
                row.update(status="run", output_sha256="d" * 64, coefficients_sha256="e" * 64)
                self.commit_ledger(mini, ledger, "publish incomplete execution row")
                reason = f"execution row lacks {field}"
                self.assert_refuses_before_report_read(mini, reason, f"public/{LOOK}/PUBLIC.json")
                result = self.authorize(mini, row)
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertRegex(result.stderr, f"^REFUSE freeze 2 public authority: .*{reason}")

    def assert_recording_refuses_without_open_or_write(self, mini, reason):
        ledger_path = mini / M.LOOK_LEDGER_PATH
        before = ledger_path.read_bytes()
        open_path = Path.open

        def observe(path, *args, **kwargs):
            if path.name.casefold() == "public.json":
                self.fail(f"attempted to open report {path}")
            return open_path(path, *args, **kwargs)

        args = ["row", "--manifest", str(mini / MR.MANIFEST), "--repo", str(mini), "--output", "--write"]
        with mock.patch.object(Path, "open", observe), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(CLI.main(args), 1)
        self.assertRegex(output.getvalue(), "^REFUSE .*" + reason)
        self.assertEqual(ledger_path.read_bytes(), before)

    def test_recorder_rejects_unlisted_and_reserved_routes_before_open_or_write(self):
        for root in ("docs/public", "invented/restricted"):
            with self.subTest(root=root):
                mini, _, _ = self.stage1(public_root=root)
                self.assert_recording_refuses_without_open_or_write(mini, re.escape(f"{root}/{LOOK}/PUBLIC.json"))

    def test_recorder_requires_a_committed_execution_row_before_open_or_write(self):
        mini, ledger, row = self.stage1()
        row["execution_host"] = "generated-uncommitted-host"
        (mini / M.LOOK_LEDGER_PATH).write_bytes(C.dump(ledger))
        self.assert_recording_refuses_without_open_or_write(mini, "does not authenticate the execution row")

    def test_cli_does_not_echo_report_content_on_refusal(self):
        mini, ledger, row = self.stage1()
        public = mini / "public" / LOOK / "PUBLIC.json"
        public.parent.mkdir(parents=True)
        raw = C.dump({"unrecognized_field": "synthetic-report-sentinel"})
        public.write_bytes(raw)
        row.update(status="run", output_sha256=digest(raw), coefficients_sha256="e" * 64)
        self.commit_ledger(mini, ledger, "publish malformed generated report")
        result = self.authorize(mini, row)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "", "REFUSE freeze 2 public authority\n"))

    def test_allowed_route_requires_a_matching_execution_row_before_report_read(self):
        mini, ledger, row = self.stage1()
        row.update(status="run", execution_host="generated-other-host",
                   output_sha256="d" * 64, coefficients_sha256="e" * 64)
        self.commit_ledger(mini, ledger, "publish generated report commitments for a different host")
        self.assert_refuses_before_report_read(mini, "authenticate the execution row", f"public/{LOOK}/PUBLIC.json")

    def test_report_commit_can_inherit_the_authenticated_execution_row(self):
        mini, ledger, row = self.stage1()
        MR.git_commit(mini, "generated commit retaining the execution row")
        execution = MR.git(mini, "rev-parse", "HEAD").stdout.strip()
        record = dict(report(), commit=execution, manifest_sha256=row["sha256"])
        public = mini / "public" / LOOK / "PUBLIC.json"
        public.parent.mkdir(parents=True)
        raw = C.dump(record)
        public.write_bytes(raw)
        result = MR.py(mini, "scripts/cadence_look_manifest.py", "row", "--manifest", mini / MR.MANIFEST,
                       "--repo", mini, "--output", "--write")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        ledger = M.load_json(mini / M.LOOK_LEDGER_PATH)
        row = M._look_row(ledger, LOOK)
        self.assertEqual((row["status"], row["output_sha256"]), ("run", digest(raw)))
        MR.git_commit(mini, "publish generated report")
        self.assertEqual(M.freeze2_authority(mini)[1]["decision_source"], "yes")

        # An earlier matching row cannot authorize the report's own claim to a different execution.
        wrong_commit = MR.git(mini, "rev-parse", "HEAD").stdout.strip()
        raw = C.dump(dict(record, commit=wrong_commit))
        public.write_bytes(raw)
        row["output_sha256"] = digest(raw)
        self.commit_ledger(mini, ledger, "publish generated report naming the wrong execution commit")
        with self.assertRaisesRegex(M.ManifestError, "execution commit does not authenticate"):
            M.freeze2_authority(mini)

    def test_freeze2_requires_one_unambiguous_interim_row_on_current_main(self):
        mini, ledger, row = self.stage1()
        execution = MR.git(mini, "rev-parse", "HEAD").stdout.strip()
        record = dict(report(), commit=execution, manifest_sha256=row["sha256"])
        public = mini / "public" / LOOK / "PUBLIC.json"
        public.parent.mkdir(parents=True)
        raw = C.dump(record)
        public.write_bytes(raw)
        row.update(status="frozen", output_sha256=digest(raw), coefficients_sha256=record["coefficients_sha256"])
        ledger["looks"].append({"look_id": "lm-ctl-01", "status": "registered", "sha256": "0" * 64,
                                "manifest_path": "docs/process/cadence/looks/lm-ctl-01.json"})
        ledger["events"] = [{"look_id": "lm-ctl-01", "kind": "stage1"}]
        self.commit_ledger(mini, ledger, "publish generated freeze on mixed ledger")
        evidence = {
            "look_id": LOOK,
            "main_commit": MR.git(mini, "rev-parse", "HEAD").stdout.strip(),
            "public_sha256": digest(raw),
            "coefficients_sha256": record["coefficients_sha256"],
            "decision_source": "yes",
        }
        self.assertEqual(M.freeze2_authority(mini), (row, evidence))

        with self.subTest(case="instrument stage-1 row alongside ctl events"):
            instrument_manifest = (
                "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.manifest.json"
            )
            instrument_sha256 = "1" * 64
            instrument = {
                "look_id": "lm-inst-01",
                "status": "stage1_committed",
                "manifest_path": instrument_manifest,
                "sha256": instrument_sha256,
                "registration_commit": "2" * 40,
                "input_hashes": {instrument_manifest: instrument_sha256},
                "stage1_sha256": "3" * 64,
                "stage1_commit": "4" * 40,
                "stage1_evidence_sha256": "5" * 64,
                "execution_host": HOST_TOKEN,
            }
            event = {
                "look_id": instrument["look_id"],
                "kind": "stage1",
                "stage1_sha256": instrument["stage1_sha256"],
                "manifest_sha256": instrument_sha256,
                "n_legs": 1,
            }
            mixed = dict(ledger, looks=[*ledger["looks"], instrument], events=[*ledger["events"], event])
            self.commit_ledger(mini, mixed, "add generated instrument stage-1 row and event")
            main = MR.git(mini, "rev-parse", "HEAD").stdout.strip()
            self.assertEqual(M.freeze2_authority(mini), (row, dict(evidence, main_commit=main)))

        with self.subTest(case="duplicate events key"):
            ledger_bytes = C.dump(dict(ledger, events=[{"look_id": LOOK}])).rstrip()
            (mini / M.LOOK_LEDGER_PATH).write_bytes(ledger_bytes[:-1] + b',"events":[]}\n')
            MR.git_commit(mini, "publish generated ledger with duplicate events keys")
            with self.assertRaisesRegex(M.ManifestError, "writer JSON has duplicate keys"):
                M.freeze2_authority(mini)

        for updates, reason in (
                ({"events": [{"look_id": LOOK}]}, "another public ledger list"),
                ({"other": [LOOK]}, "another public ledger list"),
                ({"looks": [row, row]}, "exactly one interim row"),
                ({"looks": [dict(row, unexpected_field=True)]}, r"looks\[0\]: unknown key 'unexpected_field'"),
                ({"looks": [dict(row, status="superseded")]}, "public report is not committed"),
                ({"looks": []}, "exactly one interim row"),
                ({"looks": [row, None]}, "looks list of objects"),
                ({"schema": "unknown"}, "expected a v1 public look ledger")):
            with self.subTest(updates=updates):
                self.commit_ledger(mini, dict(ledger, **updates), "change generated ledger on main")
                with self.assertRaisesRegex(M.ManifestError, reason):
                    M.freeze2_authority(mini)


class ExecutionPin(unittest.TestCase):
    def test_execution_reader_pin_passes_at_base_and_refuses_successor(self):
        execution = "471142a7bf4e7c4634cdb4a88653f48a75f227e3"
        source = "joulewise/cadence_looks/manifest.py"
        repo = Path(M.__file__).resolve().parents[2]
        frozen_bytes = subprocess.check_output(["git", "show", f"{execution}:{source}"], cwd=repo)
        pin = {"status": "committed", "fit": {"dependencies": [{"path": source, "sha256": digest(frozen_bytes)}]}}
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            frozen_reader = base / source
            frozen_reader.parent.mkdir(parents=True)
            frozen_reader.write_bytes(frozen_bytes)
            evidence = base / "evidence.txt"
            evidence.write_bytes(b"Generated pin-check evidence\n")
            with mock.patch.multiple(M, EVIDENCE={}, Q11_EVIDENCE={"path": str(evidence),
                                                                 "sha256": digest(evidence.read_bytes())}):
                self.assertEqual(M.check_repo(pin, base), [])
                with self.assertRaises(M.ManifestError) as refused:
                    M.check_repo(pin, repo)
        self.assertEqual(refused.exception.problems, [f"fit.dependencies[0]: {source} sha256 differs from the pin"])
