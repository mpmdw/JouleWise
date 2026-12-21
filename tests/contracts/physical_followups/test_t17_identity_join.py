"""Synthetic release, reservation, path, mount and process identity joins."""

from __future__ import annotations

from copy import deepcopy
import json
import unittest

from scripts import (
    t17_census as census,
    t17_launch as launch,
    t17_release as release,
    t17_storage as storage,
    t17_structure as structural,
    t17_terminal as terminal,
)
from tests.contracts.physical_followups import (
    test_t17_acceptance_v2 as v2,
    test_t17_census as tc,
    test_t17_launch as tl,
    test_t17_release as tr,
    test_t17_storage as tst,
    test_t17_terminal as tt,
)

ZERO = "0" * 64
SAME = "a" * 64


def _transfer_for(ctx):
    tx = tl.transfer(ctx)
    label, path, plist, runner = launch._job(ctx, tx["token"])
    tx["plist"] = plist
    tx["runner"] = runner
    msg = json.loads(tx["result"]["out"])
    msg["plist"] = path
    tx["result"] = tl.result(tl.line(msg))
    return tx


def _prepared_for(ctx):
    ev = tl.prepared(ctx)
    return ev


class BindingDigestJoin(unittest.TestCase):
    def test_terminal_and_structure_refuse_zero_or_equal_bindings_before_read(self):
        v2.operational_v2().check(self, terminal.clean, True)
        v2.structure_v2().check(self, structural.clean, True, structure=True, invoked=True)
        for rel, res in ((ZERO, "2" * 64), ("1" * 64, ZERO), (ZERO, ZERO), (SAME, SAME)):
            with self.subTest(phase="terminal", rel=rel[:4], res=res[:4]):
                p = v2.operational_v2()
                p.ctx["release_sha256"] = p.ctx["witness"]["release_sha256"] = rel
                p.ctx["reservation_sha256"] = p.ctx["witness"]["reservation_sha256"] = res
                p.check(self, terminal.clean, False, before_read=True)
            with self.subTest(phase="structure", rel=rel[:4], res=res[:4]):
                p = v2.structure_v2()
                p.ctx["release_sha256"] = p.ctx["clearance"]["release_sha256"] = rel
                p.ctx["reservation_sha256"] = p.ctx["clearance"]["reservation_sha256"] = res
                p.check(self, structural.clean, False, structure=True, before_read=True)

    def test_storage_all_four_entries_refuse_zero_or_equal_bindings(self):
        ev = tst.evidence()
        self.assertIs(storage.available(ev["ctx"], ev["original"]), True)
        self.assertIs(storage.prepared(ev["ctx"], ev["original"], ev["pre"]), True)
        self.assertIsNotNone(storage.assessed(**ev))
        self.assertIs(storage.restored(ev["ctx"], tst.recovery()), True)

        for rel, res in ((ZERO, "2" * 64), ("1" * 64, ZERO), (ZERO, ZERO), (SAME, SAME)):
            with self.subTest(rel=rel[:4], res=res[:4]):
                bad = tst.evidence()
                for obj in (
                    bad["ctx"]["bound"],
                    bad["original"]["bound"],
                    bad["pre"]["bound"],
                    bad["post"]["bound"],
                    bad["post"]["close"]["bound"],
                    bad["feed"]["bound"],
                ):
                    obj["release_sha256"] = rel
                    obj["reservation_sha256"] = res
                self.assertIs(storage.available(bad["ctx"], bad["original"]), False)
                self.assertIs(storage.prepared(bad["ctx"], bad["original"], bad["pre"]), False)
                self.assertIsNone(storage.assessed(**bad))

                rec = tst.recovery()
                for obj in (rec["close"]["bound"], rec["observed"]["bound"]):
                    obj["release_sha256"] = rel
                    obj["reservation_sha256"] = res
                self.assertIs(storage.restored(bad["ctx"], rec), False)

    def test_census_boundaries_and_restore_refuse_zero_or_equal_bindings(self):
        # Admission requires reservation_sha256=None and nonzero release_sha256.
        ctx_adm, seen_adm = tc.boundary("admission")
        self.assertIs(census.clean(ctx_adm, seen_adm), True)
        ctx_adm["scope"]["release_sha256"] = seen_adm["scope"]["release_sha256"] = ZERO
        self.assertIs(census.clean(ctx_adm, seen_adm), False)

        for stage in ("dispatch", "close"):
            ctx_ok, seen_ok = tc.boundary(stage)
            self.assertIs(census.clean(ctx_ok, seen_ok), True)
            for rel, res in ((ZERO, "2" * 64), ("1" * 64, ZERO), (ZERO, ZERO), (SAME, SAME)):
                with self.subTest(stage=stage, rel=rel[:4], res=res[:4]):
                    c, s = tc.boundary(stage)
                    c["scope"]["release_sha256"] = s["scope"]["release_sha256"] = rel
                    c["scope"]["reservation_sha256"] = s["scope"]["reservation_sha256"] = res
                    self.assertIs(census.clean(c, s), False)

        ctx_r, seen_r = tc.recovery()
        self.assertIs(census.restored(ctx_r, seen_r), True)
        for rel, res in ((ZERO, "2" * 64), ("1" * 64, ZERO), (ZERO, ZERO), (SAME, SAME)):
            with self.subTest(stage="restore", rel=rel[:4], res=res[:4]):
                c, s = tc.recovery()
                c["scope"]["release_sha256"] = s["scope"]["release_sha256"] = rel
                c["scope"]["reservation_sha256"] = s["scope"]["reservation_sha256"] = res
                self.assertIs(census.restored(c, s), False)

    def test_launch_preserves_zero_and_equal_binding_refusal(self):
        base = tl.ctx()
        self.assertIsNotNone(launch.prepared(base, tl.prepared(base)))
        self.assertIs(launch.claimed(base, tl.transfer(base)), True)
        for rel, res in ((ZERO, "2" * 64), ("1" * 64, ZERO), (ZERO, ZERO), (SAME, SAME)):
            with self.subTest(rel=rel[:4], res=res[:4]):
                c = dict(base, release_sha256=rel, reservation_sha256=res)
                self.assertIsNone(launch.prepared(c, tl.prepared(c)))
                self.assertIs(launch.claimed(c, tl.transfer(c)), False)

    def test_string_subclass_rejected_without_calling_methods(self):
        class Opaque(str):
            def __eq__(self, other):
                raise AssertionError("comparison before type check")

            __hash__ = str.__hash__

        c, s = tc.boundary("dispatch")
        c["scope"]["release_sha256"] = Opaque("1" * 64)
        self.assertIs(census.clean(c, s), False)


class RolePathOverlapJoin(unittest.TestCase):
    def test_release_refuses_case_and_nfd_overlapping_role_paths(self):
        for label, updates, expect_valid in (
            ("exact_nested", {"custody": "/fixture/pilots-1217-v2/magistrate"}, False),
            ("case_nested", {"packet": "/Fixture/pilots-1217-v2",
                             "custody": "/fixture/pilots-1217-v2/magistrate"}, False),
            ("case_upper_nested", {"custody": "/fixture/PILOTS-1217-v2/magistrate"}, False),
            ("nfd_nested", {"packet": "/fixture/Café/pilots-1217-v2",
                            "custody": "/fixture/Cafe\u0301/pilots-1217-v2/magistrate"}, False),
            ("nfd_case_venv_in_repo", {"repo": "/fixture/Café/t17-edge-f5cc50b7",
                                       "python": "/fixture/CAFE\u0301/t17-edge-f5cc50b7/.venv/bin/python"}, False),
            ("sibling_prefix_ok", {"packet": "/fixture/pilots-1217-v2",
                                   "custody": "/fixture/pilots-1217-v2-extra/magistrate"}, True),
            ("nfd_distinct_sibling_ok", {"packet": "/fixture/Café/pilots-1217-v2",
                                         "custody": "/fixture/Cafe\u0301-other/magistrate"}, True),
        ):
            with self.subTest(case=label):
                doc = tr.private()
                doc["paths"].update(updates)
                got = release.verify(*tr.inputs(doc))
                self.assertIs(got is not None, expect_valid)

    def test_launch_refuses_exact_case_and_nfd_overlapping_role_paths(self):
        for label, updates, expect_valid in (
            ("exact_nested_custody", {"custody": "/fixture/pilots-1217-v2/magistrate"}, False),
            ("exact_venv_in_repo", {"python": "/fixture/code/t17-edge-f5cc50b7/.venv/bin/python"}, False),
            ("case_nested_custody", {"packet": "/Fixture/pilots-1217-v2",
                                     "custody": "/fixture/pilots-1217-v2/magistrate"}, False),
            ("nfd_nested_custody", {"packet": "/fixture/Café/pilots-1217-v2",
                                    "custody": "/fixture/Cafe\u0301/pilots-1217-v2/magistrate"}, False),
            ("nfd_case_output_in_packet", {"packet": "/fixture/Café/pilots-1217-v2",
                                           "output": "/fixture/CAFE\u0301/pilots-1217-v2/t17-edge-exploratory-v1/T17-S0-a1"}, False),
            ("sibling_prefix_ok", {"packet": "/fixture/pilots-1217-v2",
                                   "custody": "/fixture/pilots-1217-v2-extra/magistrate"}, True),
            ("nfd_distinct_sibling_ok", {"packet": "/fixture/Café/pilots-1217-v2",
                                         "custody": "/fixture/Cafe\u0301-other/magistrate"}, True),
        ):
            with self.subTest(case=label):
                c = dict(tl.ctx(), **updates)
                self.assertIs(launch.prepared(c, _prepared_for(c)) is not None, expect_valid)
                self.assertIs(launch.claimed(c, _transfer_for(c)), expect_valid)


class MountPathFoldJoin(unittest.TestCase):
    def test_storage_refuses_case_nfd_duplicate_and_target_mount_aliases(self):
        for label, mount_ctx, extra_rows, expect_valid in (
            ("case_target", tst.MOUNT,
             [{"device": "/dev/disk711s3", "mount_point": tst.MOUNT.lower(), "fs_type": "apfs", "class": "internal"}],
             False),
            ("nfd_target", "/fixture/Café Volume",
             [{"device": "/dev/disk711s3", "mount_point": "/fixture/CAFE\u0301 Volume", "fs_type": "apfs", "class": "internal"}],
             False),
            ("nested_under_target", tst.MOUNT,
             [{"device": "/dev/disk711s3", "mount_point": tst.MOUNT.lower() + "/sub", "fs_type": "apfs", "class": "internal"}],
             False),
            ("case_dup_dev", tst.MOUNT,
             [{"device": "/dev/disk711s3", "mount_point": "/DEV", "fs_type": "apfs", "class": "internal"}],
             False),
            ("case_dup_internal", tst.MOUNT,
             [{"device": "/dev/disk711s3", "mount_point": "/System/Volumes/Data", "fs_type": "apfs", "class": "internal"},
              {"device": "/dev/disk711s4", "mount_point": "/system/volumes/data", "fs_type": "apfs", "class": "internal"}],
             False),
            ("nfd_dup_internal", tst.MOUNT,
             [{"device": "/dev/disk711s3", "mount_point": "/Volumes/Café", "fs_type": "apfs", "class": "internal"},
              {"device": "/dev/disk711s4", "mount_point": "/volumes/Cafe\u0301", "fs_type": "apfs", "class": "internal"}],
             False),
            ("sibling_target_ok", tst.MOUNT,
             [{"device": "/dev/disk711s3", "mount_point": tst.MOUNT + " 2", "fs_type": "apfs", "class": "internal"}],
             True),
        ):
            with self.subTest(surface="endpoint", case=label):
                ctx = dict(tst.context(), mount=mount_ctx)
                orig = tst.original()
                orig["inventory"]["mount"] = mount_ctx
                pre = tst.before()
                pre["census"]["mounts"].extend(deepcopy(extra_rows))
                self.assertIs(storage.prepared(ctx, orig, pre), expect_valid)

            with self.subTest(surface="feed", case=label):
                _, files = tt.operational()
                if label == "case_dup_dev":
                    files[tt.VOLUMES][4]["mounts"].append(
                        {"device": "devfs", "mount_point": "/dev", "fs_type": "devfs", "class": "pseudo"}
                    )
                files[tt.VOLUMES][4]["mounts"].extend(deepcopy(extra_rows))
                ev = tst.evidence(files)
                ev["ctx"]["mount"] = mount_ctx
                ev["original"]["inventory"]["mount"] = mount_ctx
                got = storage.assessed(**ev)
                self.assertIs(got is not None, expect_valid)

    def test_terminal_volumes_refuse_case_and_nfd_duplicate_mount_points(self):
        for label, extra_rows, expect_valid in (
            ("case_dup_dev",
             [{"device": "devfs", "mount_point": "/dev", "fs_type": "devfs", "class": "pseudo"},
              {"device": "/dev/disk711s3", "mount_point": "/DEV", "fs_type": "apfs", "class": "internal"}],
             False),
            ("nfd_dup",
             [{"device": "/dev/disk711s3", "mount_point": "/Volumes/Café", "fs_type": "apfs", "class": "internal"},
              {"device": "/dev/disk711s4", "mount_point": "/volumes/CAFE\u0301", "fs_type": "apfs", "class": "internal"}],
             False),
            ("distinct_ok",
             [{"device": "devfs", "mount_point": "/dev", "fs_type": "devfs", "class": "pseudo"},
              {"device": "/dev/disk711s3", "mount_point": "/Volumes/Café", "fs_type": "apfs", "class": "internal"}],
             True),
        ):
            with self.subTest(case=label):
                c, files, _ = v2.snapshot_fixture()
                c["sampler_sha256"] = c["witness"]["sampler_sha256"] = tl.SAMPLER
                files[tt.VOLUMES][3]["mounts"].extend(deepcopy(extra_rows))
                raw = tt.encode(tt.VOLUMES, files[tt.VOLUMES])
                files[tt.RECEIPT]["feeds"]["volumes"]["files"][0]["sha256"] = tt.sha(raw)
                v2.resealed(c, files).check(self, terminal.clean, expect_valid)


class CensusDenyNameFoldJoin(unittest.TestCase):
    def test_census_deny_names_and_bundles_use_nfd_casefold(self):
        # Executable basename NFC deny vs NFD path and reverse.
        for deny_name, exe_path in (
            ("café", tc.BIN + "cafe\u0301"),
            ("cafe\u0301", tc.BIN + "Café"),
            ("café", "/Fixture/CAFE\u0301.app/Contents/MacOS/Tool"),
            ("café", "/Fixture/Cafe\u0301.appex/Contents/MacOS/Tool"),
            ("café", "/Fixture/Cafe\u0301.xpc/Contents/MacOS/Tool"),
        ):
            with self.subTest(deny=deny_name, exe=exe_path):
                case = tc.boundary()
                case[0]["deny"]["names"].append(deny_name)
                bundles = ("org.example.fixture",) if ".app" in exe_path or ".xpc" in exe_path else ()
                tc.add(case, 88, 1, tc.image(exe_path, *bundles), "base")
                self.assertIs(census.clean(*case), False)

        # Interpreted tool entry path NFC vs NFD.
        for entry_path in (tc.BIN + "cafe\u0301", "/Fixture/CAFE\u0301.app/Contents/Resources/run.py"):
            with self.subTest(entry=entry_path):
                case = tc.boundary()
                case[0]["deny"]["names"].append("café")
                tc.add(case, 89, 41, tc.image(tc.PYTHON, entry=entry_path), "tool")
                self.assertIs(census.clean(*case), False)

        # Bundle ID NFC vs NFD denial.
        case_b = tc.boundary()
        case_b[0]["deny"]["bundles"].append("org.example.café")
        tc.add(case_b, 90, 1, tc.image(tc.BIN + "ordinary", "org.example.CAFE\u0301"), "base")
        self.assertIs(census.clean(*case_b), False)

        # Duplicate NFC/NFD deny entries refused.
        for field in ("names", "bundles"):
            with self.subTest(dup=field):
                case_d = tc.boundary()
                case_d[0]["deny"][field].extend(["café", "CAFE\u0301"])
                self.assertIs(census.clean(*case_d), False)

        # Positive control: non-matching Unicode name and bundle stay clean.
        case_ok = tc.boundary()
        case_ok[0]["deny"]["names"].append("café")
        tc.add(case_ok, 91, 1, tc.image("/Fixture/Thé.app/Contents/MacOS/Tool", "org.example.the\u0301"), "base")
        self.assertIs(census.clean(*case_ok), True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
