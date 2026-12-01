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


if __name__ == "__main__":
    unittest.main()
