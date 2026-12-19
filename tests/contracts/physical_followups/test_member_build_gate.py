"""Synthetic member gates. No ledger, issued corpus, archive or live estimator."""

from collections import UserDict, UserList, deque
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from joulewise.calibration_ledger import content_id_from_artifact_hashes
from scripts import issue_calibration_acceptance_generation as issuer
from scripts import reissue_calibration_acceptance as reissue, verify_p8_replay as p8
from tests import verify_calibration_acceptance_corpus as corpus


ROOT = Path("/synthetic-members")
INPUT = ROOT / "artifact.json"
EPOCH = dict(os_build="25G83", hardware_model="fixture", power_policy="fixture",
             sampling_interval_ms=100, estimator_revision="fixture", pulse_protocol_id="fixture")
RESTRICTED = {**EPOCH, "os_build": "25G429"}
VALUES = {"unit-a": "0.12500", "unit-b": "0.37500"}
# A private two-member bank. Never change an issued constant or registry row.
BANK = dict(n=2, minimum_member_id="unit-a", minimum_s=Decimal("0.125"),
            maximum_member_id="unit-b", maximum_s=Decimal("0.375"),
            range_s=Decimal("0.25"), mean_s=Decimal("0.25"),
            sample_sd_s=Decimal("0.176776695296636881"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


class BlindMember(dict):
    """A direct call must reject bad metadata before reading a supplied value."""

    def __getitem__(self, key):
        if key == "b_fiducial_s":
            raise AssertionError("member value read before identity refusal")
        return super().__getitem__(key)

    def get(self, key, default=None):
        if key == "b_fiducial_s":
            raise AssertionError("member value read before identity refusal")
        return super().get(key, default)


class MemberBuildGate(unittest.TestCase):
    def setUp(self):
        self.files, self.reads = {}, []
        self.output = io.StringIO()
        self.members, self.prior = [], []
        self.catalog = {"old": dict(EPOCH), "earlier": {**EPOCH, "os_build": "25G72"}}
        self.artifact = {
            "acceptance_id": "synthetic",
            "identity_epoch": dict(EPOCH),
            "derivation_corpus": {"members": self.members},
            "prior_observation_set": {"observations": self.prior, "epoch_catalog": self.catalog},
        }
        self.enterContext(patch.dict(corpus.EXPECTED_BY_ACCEPTANCE_ID, {
            "synthetic": dict(BANK, stored_lexeme_is_member_value=True),
            "rederived": dict(BANK, stored_lexeme_is_member_value=False),
        }))
        self.enterContext(patch.object(p8.bracket, "_current_estimator_code_sha256", return_value={}))
        self.enterContext(patch.object(p8.bracket, "_valid_acceptance_bound", return_value=True))
        self.enterContext(patch.object(p8, "load_primary", self.primary))
        self.replay = self.enterContext(patch.object(
            p8, "_rederive_under", side_effect=lambda raw, events, anchor, method: {
                "admissible": True, "b_fiducial_s": VALUES[anchor]}))
        self.enterContext(patch.object(Path, "resolve", lambda path, **kwargs: path))
        self.enterContext(patch.object(Path, "read_bytes", lambda path: self.read(path)))
        self.enterContext(patch.object(Path, "read_text", lambda path, **kw: self.read(path).decode()))
        self.enterContext(patch.object(sys, "argv", [
            "verify", "--artifact", str(INPUT), "--repo-root", str(ROOT)]))
        # A preceding ordinary-invalid observation can belong to a different epoch.
        self.prior.append(dict(attempt_id="unused", epoch_id="earlier",
                               disposition="ordinary-invalid", content_id=digest(b"unused")))
        for name, value in VALUES.items():
            source = f"runs/instrument_validation/{name}"
            self.members.append(dict(member_id=name, source_directory=source, b_fiducial_s=value))
            self.prior.append(dict(attempt_id=name, disposition="valid", epoch_id="old"))
            self.bind(self.members[-1], self.prior[-1], value)

    def bind(self, member, prior, stored):
        name = member["member_id"]
        directory = ROOT / member["source_directory"]
        manifest = json.dumps({"member": name}).encode()
        evidence = json.dumps({"clock_anchor": name, "b_fiducial_s": stored}).encode()
        self.files[directory / "manifest.json"] = manifest
        self.files[directory / "instrument_evidence.json"] = evidence
        member.update(manifest_sha256=digest(manifest), instrument_evidence_sha256=digest(evidence))
        prior["content_id"] = content_id_from_artifact_hashes({
            "manifest.json": digest(manifest), "instrument_evidence.json": digest(evidence)})

    def read(self, path):
        if path != INPUT:
            self.reads.append(path.name)
        return self.files[path]

    def primary(self, directory):
        evidence = self.read(directory / "instrument_evidence.json")
        return evidence, json.loads(evidence), b"events", b"raw", directory / "raw"

    def verify(self):
        return corpus.verify(ROOT, INPUT)

    def authenticate(self):
        return reissue.authenticate_derivation_corpus(self.artifact, corpus_root=ROOT)

    def check(self):
        return p8.check_members(ROOT, self.artifact)

    def refuse(self, *, raw=None):
        self.files[INPUT] = raw if raw is not None else json.dumps(self.artifact).encode()
        calls = [(corpus.main, (ValueError, SystemExit)),
                 (self.verify, ValueError)]
        if raw is None:
            self.members[:] = [BlindMember(row) for row in self.members]
            calls += [(self.authenticate, reissue.ReissueCandidateError), (self.check, ValueError)]
        for call, expected in calls:
            self.reads.clear()
            self.replay.reset_mock()
            stream = io.StringIO()
            with self.subTest(entry=call.__name__), redirect_stdout(stream), redirect_stderr(stream):
                with self.assertRaises(expected) as caught:
                    try:
                        call()
                    finally:
                        self.assertEqual(self.reads, [], "member read before identity refusal")
                        self.replay.assert_not_called()
                if isinstance(caught.exception, SystemExit):
                    self.assertNotIn(caught.exception.code, (0, None))
                for token in (*VALUES, *VALUES.values(), "sample_sd", "mean_s",
                              "PRIMARY_EVIDENCE_HASH_CROSSCHECK"):
                    self.assertNotIn(token, stream.getvalue() + str(caught.exception))

    def _issuer_verify(self, expected_ok):
        self.files[INPUT] = json.dumps(self.artifact).encode()
        stream = io.StringIO()
        with patch.object(issuer, "_verify_corpus_member", return_value=True) as verify, \
             redirect_stdout(stream):
            result = issuer.verify_members(SimpleNamespace(artifact=INPUT, corpus_root=ROOT))
        if expected_ok:
            self.assertEqual(result, 0)
            self.assertEqual(verify.call_count, 2)
            self.assertEqual(stream.getvalue().count("PASS"), 2)
        else:
            self.assertEqual(result, 3)
            verify.assert_not_called()
            for token in (*VALUES, "PASS", "FAIL"):
                self.assertNotIn(token, stream.getvalue())

    def test_verify_members_checks_complete_table_before_selecting(self):
        self._issuer_verify(True)
        for label, row, change in (
            ("inline", self.members[-1], {"os_build": "25G72"}),
            ("T1", self.members[-1], {"t1_bindings": dict(EPOCH, sampling_interval_ms=101)}),
            ("catalog", self.catalog, {"stale": {"os_build": "25G83"}}),
            ("earlier", self.prior[0], {"epoch_id": "absent"}),
            ("content", self.prior[-1], {"content_id": digest(b"unrelated")}),
            ("repeated", self.prior[0], {"content_id": self.prior[-1]["content_id"]}),
        ):
            with self.subTest(label=label), patch.dict(row, change):
                self._issuer_verify(False)

    def test_pairwise_t1_agreement_precedes_first_member(self):
        registration = self.artifact["registered_generation_row"] = {}
        for field, actual, reported in (
            ("powermetrics_sha256", "3" * 64, "4" * 64),
            ("mlx_version", "v1", "v2"),
            ("explicit_id", 1, True),
        ):
            for label, other in (("prior", self.prior[-1]), ("registration", registration)):
                with self.subTest(field=field, source=label), \
                     patch.dict(self.members[-1], t1_bindings={**EPOCH, field: actual}), \
                     patch.dict(other, t1_bindings={**EPOCH, field: reported}):
                    self._issuer_verify(False)
                    self.refuse()
                # refuse() installs blind accesses on the current members.
                self.members[:] = [dict(row) for row in self.members]
                self.members[-1].pop("t1_bindings", None)

    def test_agreement_is_per_member_and_allows_omissions(self):
        for i, member in enumerate(self.members, 1):
            member["t1_bindings"] = {**EPOCH, "powermetrics_sha256": str(i) * 64}
            self.prior[i]["t1_bindings"] = dict(member["t1_bindings"])
        self.prior[-1]["t1_bindings"].pop("powermetrics_sha256")
        self._issuer_verify(True)
        with redirect_stdout(self.output):
            self.assertEqual(self.authenticate().observed_b_fiducial_by_member, VALUES)
            self.assertEqual(self.check()["result"], "PASS")

    def test_unrecognized_metadata_containers_precede_interpretation(self):
        for value in (UserList([RESTRICTED]), deque([RESTRICTED]), {"extra"}):
            with self.subTest(kind=type(value).__name__), \
                 patch.dict(self.artifact, extra=value):
                self.reads.clear()
                self.replay.reset_mock()
                for call, refusal in ((self.check, ValueError),
                                      (self.authenticate, reissue.ReissueCandidateError)):
                    with self.subTest(entry=call.__name__), redirect_stdout(self.output):
                        with self.assertRaises(refusal):
                            call()
                        self.assertEqual(self.reads, [])
                        self.replay.assert_not_called()

    def test_extra_mapping_cannot_fetch_a_bound_ahead_of_last_member(self):
        class Guarded(UserDict):
            def __getitem__(self, key):
                if key == "b_fiducial_s":
                    raise AssertionError("early member lookup")
                return super().__getitem__(key)

        self.members[0] = Guarded(self.members[0])
        self.members[-1]["t1_bindings"] = dict(RESTRICTED)
        for call, refusal in ((self.check, ValueError),
                              (self.authenticate, reissue.ReissueCandidateError)):
            with self.subTest(entry=call.__name__), self.assertRaises(refusal):
                call()
        self.assertEqual(self.reads, [])

    def test_p8_does_not_publish_partial_or_mismatched_reconstruction(self):
        for mode in ("count", "evidence", "file", "issue"):
            with self.subTest(mode=mode):
                stream = io.StringIO()
                with (patch.dict(p8.EXPECTED_BY_ACCEPTANCE_ID["synthetic"],
                                 n=19 if mode == "count" else 2),
                      patch.object(p8.bracket, "_valid_acceptance_bound", return_value=mode != "issue"),
                      patch.dict(self.files),
                      patch.dict(self.members[-1]),
                      redirect_stdout(stream)):
                    if mode == "evidence":
                        self.members[-1]["b_fiducial_s"] = "0.25"
                    if mode == "file":
                        path = ROOT / self.members[-1]["source_directory"] / "manifest.json"
                        self.files[path] = b"damaged"
                    report = self.check()
                self.assertEqual(report["result"], "STOP")
                # Retain only the existing anonymous failure status if a
                # primary could not even be replayed.
                expected = [{"result": "NOT_EXECUTED"}] if mode == "file" else []
                self.assertEqual(report["members"], expected)
                self.assertNotIn("statistics", report)
                for token in (*VALUES, *VALUES.values(), "sample_sd_s", "stored_b_fiducial_s"):
                    self.assertNotIn(token, stream.getvalue() + str(report))

    def test_restricted_target_even_when_catalog_agrees(self):
        self.artifact["identity_epoch"] = self.catalog["old"] = RESTRICTED
        self.refuse()

    def test_malformed_target_even_when_catalog_agrees(self):
        for bad in ({"os_build": "25G83"}, {**EPOCH, "sampling_interval_ms": True},
                    {**EPOCH, "os_build": " "}):
            with self.subTest(target=bad):
                self.artifact["identity_epoch"] = self.catalog["old"] = bad
                self.refuse()

    def test_only_last_member_t1_restricted(self):
        self.members[-1]["t1_bindings"] = {**EPOCH, "os_build": " 25g429 "}
        self.refuse()

    def test_only_last_prior_restricted(self):
        self.prior[-1]["identity_epoch"] = RESTRICTED
        self.refuse()

    def test_excluded_prior_still_visible(self):
        self.prior[0]["notes"] = [{"t1_bindings": RESTRICTED}]
        self.refuse()

    def test_unused_catalog_entry_still_visible(self):
        self.catalog["unselected"] = RESTRICTED
        self.refuse()

    def test_nested_registration_still_visible(self):
        self.artifact["registered_generation_row"] = {"records": [{"identity_epoch": RESTRICTED}]}
        self.refuse()

    def test_explicit_malformed_or_conflicting_member_bindings(self):
        for bad in ({}, {"os_build": None}, {"os_build": " "}, {"os_build": "25G72"}):
            with self.subTest(binding=bad):
                self.members[-1]["t1_bindings"] = bad
                self.refuse()

    def test_no_target_or_no_catalog_is_not_a_legacy_identity(self):
        for record, key in ((self.artifact, "identity_epoch"),
                            (self.artifact["prior_observation_set"], "epoch_catalog")):
            with self.subTest(key=key):
                saved = record.pop(key)
                self.refuse()
                record[key] = saved

    def test_member_requires_matching_epoch_and_unique_valid_prior(self):
        original = self.prior.pop()
        cases = {
            "missing": [],
            "duplicate": [original, original],
            "same content, other attempt": [dict(original, attempt_id="alias"), original],
            "same attempt, other content": [dict(original, content_id=digest(b"alias")), original],
            "invalid": [dict(original, disposition="ordinary-invalid")],
            "earlier": [dict(original, epoch_id="earlier")],
            "dangling": [dict(original, epoch_id="unknown")],
            "wrong content": [dict(original, content_id=digest(b"wrong member"))],
        }
        for name, rows in cases.items():
            with self.subTest(case=name):
                self.prior[2:] = rows
                self.refuse()

    def test_duplicate_member_is_not_a_unique_identity(self):
        self.members.append(dict(self.members[-1]))
        self.refuse()

    def test_blank_or_absent_attempt_does_not_identify_a_member(self):
        for name in (" ", None):
            with self.subTest(name=name):
                if name is None:
                    del self.members[-1]["member_id"]
                    del self.prior[-1]["attempt_id"]
                else:
                    self.members[-1]["member_id"] = self.prior[-1]["attempt_id"] = name
                self.refuse()

    def test_duplicate_artifact_key_cannot_hide_the_restricted_build(self):
        clean = json.dumps(self.artifact)
        raw = clean.replace('"os_build": "25G83"', '"os_build": "25G429", "os_build": "25G83"', 1)
        self.assertNotEqual(raw, clean)
        self.refuse(raw=raw.encode())

    def test_banked_name_mismatch_does_not_emit_observed_statistics(self):
        self.artifact["acceptance_id"] = "d079_calibration_acceptance_v2_n19"
        self.files[INPUT] = json.dumps(self.artifact).encode()
        with (redirect_stdout(self.output), redirect_stderr(self.output),
              self.assertRaises(ValueError) as err):
            corpus.verify(ROOT, INPUT)
        for token in (*VALUES, *VALUES.values(), "0.250", "0.176776", "mean_s", "sample_sd"):
            self.assertNotIn(token, self.output.getvalue() + str(err.exception))

    def test_clean_copied_lexemes_and_reissue(self):
        self.members[-1]["t1_bindings"] = {"os_build": EPOCH["os_build"]}
        self.files[INPUT] = json.dumps(self.artifact).encode()
        with redirect_stdout(self.output):
            corpus.main()
        self.assertIn("PRIMARY_EVIDENCE_HASH_CROSSCHECK=OK", self.output.getvalue())
        self.assertEqual(self.authenticate().observed_b_fiducial_by_member, VALUES)

    def test_clean_superseded_scalars_and_replay(self):
        self.artifact["acceptance_id"] = "rederived"
        for member, prior in zip(self.members, self.prior[1:], strict=True):
            self.bind(member, prior, "0.5000")
        self.files[INPUT] = json.dumps(self.artifact).encode()
        with redirect_stdout(self.output):
            corpus.verify(ROOT, INPUT)
            report = self.check()
        self.assertEqual(report["result"], "PASS")
        self.assertTrue(report["statistics_equal"])
        self.assertEqual(self.replay.call_count, 2)
        self.assertIn("stored_lexeme_is_member_value=False", self.output.getvalue())

    def test_clean_identity_does_not_override_manifest_digest(self):
        self.files[INPUT] = json.dumps(self.artifact).encode()
        self.files[ROOT / self.members[-1]["source_directory"] / "manifest.json"] += b" "
        with self.assertRaisesRegex(ValueError, "manifest"):
            corpus.verify(ROOT, INPUT)
        self.assertEqual(self.authenticate().authenticated_count, 1)
        with redirect_stdout(self.output):
            report = self.check()
        self.assertEqual(report["result"], "STOP")
        self.assertEqual(report["members"][-1]["result"], "NOT_EXECUTED")
        self.assertEqual(self.replay.call_count, 1)
