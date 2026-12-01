"""Builder regressions for the Neon N4 findings on the description reader.

Each case is synthetic and reads no custody. N4-5 per-leg time budget, N4-6
span ID source, N4-7 RL-184 host token, N4-10 path spelling and physical
disjointness, the loud N4-3 and HP refusals, and the freeze-2 seam.
"""

import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from joulewise.cadence_looks import description as reader
from joulewise.cadence_looks import description_worker
from tests import test_desc_looks_acceptance as fixture

INVENTED_UUID = "00112233-4455-4677-89ab-cdef01234567"


def _ioreg(*uuids):
    return "".join(f'    | "IOPlatformUUID" = "{value}"\n' for value in uuids).encode()


def _probe(stdout):
    def run(argv, **kwargs):
        if argv[0] != "/usr/sbin/ioreg":
            raise AssertionError(f"unexpected command {argv!r}")
        return subprocess.CompletedProcess(argv, 0, stdout, b"")
    return run


class TimeBudgetTests(unittest.TestCase):
    KIT = {"span_template": {"leg_budget_s": 1660}}

    def test_per_leg_planner_budget_under_the_kit_ceiling(self):
        # Neon N4-5: the planner writes 1361, 1378 or 1553 s per leg; 1660 s is
        # the kit-wide ceiling. A 19,458-token leg at 1568 s is over its budget.
        for budget, wall, over in ((1361, 1250, False), (1378, 1378, False), (1553, 1568, True),
                                   (1660, 1661, True)):
            with self.subTest(budget=budget, wall=wall):
                record = {"wall_s": wall, "leg_budget_s": budget, "over_time_budget": over}
                self.assertEqual(reader._time_budget(record, self.KIT), {"over_time_budget": over})
                flipped = dict(record, over_time_budget=not over)
                with self.assertRaisesRegex(reader.Refusal, "over-time flag"):
                    reader._time_budget(flipped, self.KIT)

    def test_leg_budget_above_the_ceiling_or_not_an_integer_refuses(self):
        for budget in (1661, 0, True, 1361.0):
            with self.subTest(budget=budget), self.assertRaisesRegex(reader.Refusal, "leg budget"):
                reader._time_budget({"wall_s": 1, "leg_budget_s": budget, "over_time_budget": False},
                                    self.KIT)


class SpanIdentityTests(unittest.TestCase):
    def test_receipt_span_id_is_used_when_present(self):
        path = "ops/cq-f2-inst-01-l001-a1/runner_receipt.json"
        self.assertEqual(reader._receipt_span_id(path, {"span_id": "cq-f2-inst-01-l001-a1"}),
                         "cq-f2-inst-01-l001-a1")
        for value in ("", None, 7):
            with self.subTest(value=value), self.assertRaisesRegex(reader.Refusal, "invalid span_id"):
                reader._receipt_span_id(path, {"span_id": value})

    def test_pin_a_receipt_without_span_id_refuses_by_name(self):
        # Neon N4-6: a KeyError before. RL-200a §2 requires a typed refusal
        # that names the span when the issued-item match cannot be completed.
        path = "ops/cq-f2-inst-02-l004-a1/runner_receipt.json"
        with self.assertRaisesRegex(reader.Refusal, r"cq-f2-inst-02-l004-a1.*RL-200a"):
            reader._receipt_span_id(path, {"closed": True, "kit_id": "f2-inst-02"})


class _Source:
    instrument = False
    look = reader.IDS[1]

    def __init__(self, documents):
        self.documents = documents

    def source(self, name, **_options):
        return self.documents[name]


class MultiLegStabilityTests(unittest.TestCase):
    def test_stability_span_with_three_legs_refuses_by_name(self):
        # Neon N4-3 is deferred. A multi-leg stability span must not be read
        # as cold-only by accident, so it refuses before any disposition.
        prefix = "ops/cq-f2-stab-15-l001-a1"
        references = {"key": "f2-stab-15/L001", "issue": f"{prefix}/issue.json",
                      "receipt": f"{prefix}/runner_receipt.json",
                      "leg_record": f"{prefix}/legs/L001/leg_record.json",
                      **{role: f"{prefix}/{role}.json" for role in reader.DESK_RECORDS}}
        receipt = {"span_id": "cq-f2-stab-15-l001-a1", "attempt": 1, "legs": ["L001", "L002", "L003"]}
        snapshot = _Source({references["issue"]: {}, references["receipt"]: receipt,
                            references["leg_record"]: {}})
        with self.assertRaisesRegex(reader.Refusal, "multi-leg stability span"):
            reader._token_row(snapshot, references, {}, "0" * 64, {}, {})


class HostTokenTests(unittest.TestCase):
    def test_rl184_token_from_one_uuid(self):
        expected = "hw1:" + hashlib.sha256(
            ("joulewise.execution_host.v1:" + INVENTED_UUID.upper()).encode()).hexdigest()
        self.assertEqual(expected, fixture.FIXTURE_BOARD)
        for value in (INVENTED_UUID, INVENTED_UUID.upper()):
            with self.subTest(uuid=value), patch.object(reader.subprocess, "run", _probe(_ioreg(value))):
                self.assertEqual(reader.execution_host(), expected)

    def test_zero_two_or_malformed_uuids_refuse(self):
        for stdout in (b"", _ioreg(INVENTED_UUID, INVENTED_UUID), _ioreg("not-a-uuid"),
                       _ioreg(INVENTED_UUID[:-1])):
            with self.subTest(stdout=stdout), patch.object(reader.subprocess, "run", _probe(stdout)):
                with self.assertRaisesRegex(reader.Refusal, "host-id"):
                    reader.execution_host()

    def test_probe_failure_refuses(self):
        def broken(argv, **kwargs):
            raise subprocess.CalledProcessError(1, argv)
        with patch.object(reader.subprocess, "run", broken), \
                self.assertRaisesRegex(reader.Refusal, "could not read IOPlatformUUID"):
            reader.execution_host()

    def test_the_reader_never_reads_the_hostname(self):
        source = Path(reader.__file__).read_text(encoding="utf-8")
        self.assertNotIn("gethostname", source)
        self.assertNotIn("import socket", source)


def _case_insensitive(directory):
    probe = directory / "CaseProbe"
    probe.mkdir()
    try:
        return (directory / "caseprobe").exists()
    finally:
        probe.rmdir()


class PathSpellingTests(unittest.TestCase):
    def test_exact_path_refuses_a_respelled_component(self):
        # Neon N4-10. A case variant either names nothing (case-sensitive
        # volume) or opens the same entry (APFS); both refuse.
        with TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            (base / "Repo" / "span-01").mkdir(parents=True)
            (base / "Repo" / "span-01" / "runner_receipt.json").write_bytes(b"{}\n")
            self.assertEqual(reader.exact_path(base / "Repo" / "span-01" / "runner_receipt.json"),
                             base / "Repo" / "span-01" / "runner_receipt.json")
            for variant in (base / "repo" / "span-01" / "runner_receipt.json",
                            base / "Repo" / "SPAN-01" / "runner_receipt.json",
                            base / "Repo" / "span-01" / "RUNNER_RECEIPT.JSON"):
                with self.subTest(variant=variant), self.assertRaisesRegex(reader.Refusal, "spelling"):
                    reader.exact_path(variant)
            with self.assertRaisesRegex(reader.Refusal, "spelling"):
                reader.exact_path(base / "repo", directory=True)

    def test_disjoint_compares_physical_identity(self):
        with TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            repo, copy = base / "MyRepo", base / "copy"
            (repo / "Custody").mkdir(parents=True)
            copy.mkdir()
            self.assertTrue(reader._disjoint(repo, copy))
            self.assertFalse(reader._disjoint(repo, repo / "Custody"))
            if not _case_insensitive(base):
                self.skipTest("the case-variant alias needs a case-insensitive volume")
            variant = base / "myrepo" / "Custody"
            # Lexically disjoint, physically inside the repository.
            self.assertFalse(variant.is_relative_to(repo) or repo.is_relative_to(variant))
            self.assertFalse(reader._disjoint(repo, copy, variant))

    def test_worker_candidate_refuses_a_case_variant_of_the_copy_root(self):
        with TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            if not _case_insensitive(base):
                self.skipTest("the case-variant alias needs a case-insensitive volume")
            copy = base / "Copy"
            (base / "custody" / "lm-inst-01" / "RESTRICTED").mkdir(parents=True)
            copy.mkdir()
            candidate = copy / "candidate.json"
            candidate.write_bytes(b"{}\n")

            class Snapshot:
                copy_root = copy
                restricted = base / "custody" / "lm-inst-01" / "RESTRICTED"

            with self.assertRaisesRegex(reader.Refusal, "overlaps"):
                description_worker._candidate(Snapshot, base / "copy" / "candidate.json")


class InstrumentKitTests(unittest.TestCase):
    def test_an_hp_kit_has_no_instrument_route(self):
        legs = [{"leg_id": f"L{i:03}", "prefill_tokens": 256, "decode_tokens": 512,
                 "start_band": "q600", "g0_shape": "own"} for i in range(1, 13)]
        kit = {"campaign_id": "f2-hp-01", "frozen": {"commit": "a" * 40}, "legs": legs,
               "inclusion_rules": [{"id": "block_power_mode", "text": "Automatic (pmset powermode 0)"}]}

        class Snapshot:
            native = False
            hashes = {"kits/f2-hp-01.json": "b" * 64}

            @staticmethod
            def source(name):
                return kit

        with self.assertRaisesRegex(reader.Refusal, "no lm-hp-01 route"):
            reader._kit(Snapshot, "f2-hp-01", "b" * 64)


class FreezeSeamTests(unittest.TestCase):
    def test_gates_consult_the_freeze2_authority_seam(self):
        class Snapshot:
            look = reader.IDS[0]
            row = {"sha256": "c" * 64}

            @staticmethod
            def doc(name):
                if name == reader.AUTHORITY["cold"]:
                    return {"look_id": reader.IDS[0], "manifest_sha256": "c" * 64, "passed": True}
                raise AssertionError(f"read {name} after the freeze gate")

        def pending(snapshot):
            raise reader.Refusal("freeze 2 binding pending")

        self.assertIs(reader.FREEZE2_AUTHORITY, reader.freeze2_from_authority_record)
        with patch.object(reader, "FREEZE2_AUTHORITY", pending), \
                self.assertRaisesRegex(reader.Refusal, "freeze 2 binding pending"):
            reader.verify_gates(Snapshot, {})


if __name__ == "__main__":
    unittest.main()
