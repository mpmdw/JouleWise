"""Producer-guaranteed auxiliary-digest refusal and preservation for T17 census/storage.

Synthetic fixtures only; no host, mount, network, process, or filesystem reads.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import unittest

from scripts import t17_census as census, t17_storage as storage
from tests.contracts.physical_followups import (
    test_t17_census as tc,
    test_t17_storage as tst,
)


ZERO = "0" * 64
EMPTY = hashlib.sha256(b"").hexdigest()


class CensusAuxiliaryDigests(unittest.TestCase):
    def _bad_values(self, scope):
        values = [("zero", ZERO), ("empty", EMPTY), ("release", scope["release_sha256"])]
        if scope["reservation_sha256"] is not None:
            values.append(("reservation", scope["reservation_sha256"]))
        return values

    def test_clean_refuses_placeholder_empty_and_recycled_grant_in_routes(self):
        for stage in ("admission", "dispatch", "close"):
            base_ctx, base_seen = tc.boundary(stage)
            self.assertIs(census.clean(base_ctx, base_seen), True)
            for route in tc.ROUTES:
                for label, bad in self._bad_values(base_ctx["scope"]):
                    with self.subTest(stage=stage, route=route, bad=label):
                        ctx, seen = deepcopy((base_ctx, base_seen))
                        ctx["routes"][route] = seen["routes"][route] = bad
                        self.assertIs(census.clean(ctx, seen), False)

    def test_clean_refuses_placeholder_empty_and_recycled_grant_in_code_argv_quits_and_deny(self):
        base_ctx, base_seen = tc.boundary("dispatch")
        self.assertIs(census.clean(base_ctx, base_seen), True)
        for label, bad in self._bad_values(base_ctx["scope"]):
            with self.subTest(field="image_code", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["profiles"][0]["image"]["code_sha256"] = bad
                seen["details"][0]["image"]["code_sha256"] = bad
                self.assertIs(census.clean(ctx, seen), False)

            with self.subTest(field="program_code", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["profiles"][3]["image"]["program"]["code_sha256"] = bad
                seen["details"][3]["image"]["program"]["code_sha256"] = bad
                self.assertIs(census.clean(ctx, seen), False)

            with self.subTest(field="program_argv", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["profiles"][3]["image"]["program"]["argv_sha256"] = bad
                seen["details"][3]["image"]["program"]["argv_sha256"] = bad
                self.assertIs(census.clean(ctx, seen), False)

            with self.subTest(field="app_code", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["apps"][0]["code_sha256"] = bad
                self.assertIs(census.clean(ctx, seen), False)

            with self.subTest(field="quit_receipt", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["apps"][0]["quit_sha256"] = bad
                seen["quits"][0]["quit_sha256"] = bad
                self.assertIs(census.clean(ctx, seen), False)

            with self.subTest(field="deny_codes", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["deny"]["codes"][0] = bad
                self.assertIs(census.clean(ctx, seen), False)

    def test_clean_refuses_empty_grant_digests(self):
        ctx, seen = tc.boundary("admission")
        ctx["scope"]["release_sha256"] = seen["scope"]["release_sha256"] = EMPTY
        self.assertIs(census.clean(ctx, seen), False)

        for field in ("release_sha256", "reservation_sha256"):
            with self.subTest(field=field):
                ctx, seen = tc.boundary("dispatch")
                ctx["scope"][field] = seen["scope"][field] = EMPTY
                self.assertIs(census.clean(ctx, seen), False)

    def test_restored_refuses_placeholder_empty_and_recycled_grant_digests(self):
        base_ctx, base_seen = tc.recovery()
        self.assertIs(census.restored(base_ctx, base_seen), True)
        for label, bad in self._bad_values(base_ctx["scope"]):
            with self.subTest(field="resolution_sha256", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["resolution_sha256"] = seen["resolution_sha256"] = bad
                self.assertIs(census.restored(ctx, seen), False)

            with self.subTest(field="event_record_sha256", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                seen["events"][0]["record_sha256"] = bad
                self.assertIs(census.restored(ctx, seen), False)

            with self.subTest(field="app_quit_sha256", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["apps"][0]["quit_sha256"] = bad
                self.assertIs(census.restored(ctx, seen), False)

            with self.subTest(field="app_code_sha256", bad=label):
                ctx, seen = deepcopy((base_ctx, base_seen))
                ctx["apps"][0]["code_sha256"] = seen["events"][0]["code_sha256"] = bad
                self.assertIs(census.restored(ctx, seen), False)

        for field in ("release_sha256", "reservation_sha256"):
            with self.subTest(field=field):
                ctx, seen = tc.recovery()
                ctx["scope"][field] = seen["scope"][field] = EMPTY
                self.assertIs(census.restored(ctx, seen), False)

    def test_clean_and_restored_preserve_legitimate_identical_routes_code_and_argv(self):
        # Identical route control document across all five routes is allowed.
        ctx, seen = tc.boundary("dispatch")
        shared_route = tc.digest("shared-route-controls")
        for route in tc.ROUTES:
            ctx["routes"][route] = seen["routes"][route] = shared_route

        # Identical interpreter binary, script code, and command argv across two tool processes.
        tool_image = deepcopy(ctx["profiles"][4]["image"])
        seen["table"].append([53, 1053, 41, tc.UID])
        seen["details"].append(dict(row=[53, 1053, 41, tc.UID], parent_birth_us=1041,
                                    image=deepcopy(tool_image)))

        # Two distinct managed apps may legitimately share a wrapper executable digest.
        shared_app_code = tc.digest("shared-app-wrapper")
        ctx["apps"][0]["code_sha256"] = ctx["apps"][1]["code_sha256"] = shared_app_code
        self.assertIs(census.clean(ctx, seen), True)

        r_ctx, r_seen = tc.recovery()
        for idx in (0, 1):
            r_ctx["apps"][idx]["code_sha256"] = shared_app_code
            r_seen["events"][idx]["code_sha256"] = shared_app_code
        self.assertIs(census.restored(r_ctx, r_seen), True)


class StorageAuxiliaryDigests(unittest.TestCase):
    def test_assessed_refuses_placeholder_empty_and_recycled_witness(self):
        base = tst.evidence()
        self.assertIsNotNone(storage.assessed(**base))
        bound = base["ctx"]["bound"]
        forbidden = (
            ("zero", ZERO),
            ("empty", EMPTY),
            ("release", bound["release_sha256"]),
            ("reservation", bound["reservation_sha256"]),
            ("spec", storage.SPEC),
            ("tools", storage.TOOLS),
            ("receipt", base["feed"]["sha256"][tst.f.RECEIPT]),
            ("volumes", base["feed"]["sha256"][tst.f.VOLUMES]),
        )
        for label, bad in forbidden:
            with self.subTest(bad=label):
                ev = deepcopy(base)
                ev["post"]["close"]["witness_sha256"] = bad
                self.assertIsNone(storage.assessed(**ev))

    def test_restored_refuses_placeholder_empty_and_recycled_witness_or_post_record(self):
        ctx = tst.context()
        bound = ctx["bound"]
        for kind in ("terminal", "undispatched"):
            for failed in (False, True):
                base_rec = tst.recovery(kind=kind, failed=failed)
                self.assertIs(storage.restored(ctx, base_rec), True)

                for label, bad in (
                    ("zero", ZERO),
                    ("empty", EMPTY),
                    ("release", bound["release_sha256"]),
                    ("reservation", bound["reservation_sha256"]),
                    ("spec", storage.SPEC),
                    ("tools", storage.TOOLS),
                ):
                    with self.subTest(kind=kind, failed=failed, field="witness", bad=label):
                        rec = deepcopy(base_rec)
                        rec["close"]["witness_sha256"] = bad
                        self.assertIs(storage.restored(ctx, rec), False)

                    with self.subTest(kind=kind, failed=failed, field="record", bad=label):
                        rec = deepcopy(base_rec)
                        rec["post_record"]["record_sha256"] = bad
                        self.assertIs(storage.restored(ctx, rec), False)

                with self.subTest(kind=kind, failed=failed, field="witness_equals_record"):
                    rec = deepcopy(base_rec)
                    rec["post_record"]["record_sha256"] = rec["close"]["witness_sha256"]
                    self.assertIs(storage.restored(ctx, rec), False)

    def test_storage_refuses_empty_or_pinned_grant_digests(self):
        for label, bad in (("empty", EMPTY), ("spec", storage.SPEC), ("tools", storage.TOOLS)):
            for field in ("release_sha256", "reservation_sha256"):
                with self.subTest(field=field, bad=label):
                    ev = tst.evidence()
                    for obj in (
                        ev["ctx"]["bound"],
                        ev["original"]["bound"],
                        ev["pre"]["bound"],
                        ev["post"]["bound"],
                        ev["post"]["close"]["bound"],
                        ev["feed"]["bound"],
                    ):
                        obj[field] = bad
                    self.assertIs(storage.available(ev["ctx"], ev["original"]), False)
                    self.assertIs(storage.prepared(ev["ctx"], ev["original"], ev["pre"]), False)
                    self.assertIsNone(storage.assessed(**ev))
                    rec = tst.recovery()
                    for obj in (rec["close"]["bound"], rec["observed"]["bound"]):
                        obj[field] = bad
                    self.assertIs(storage.restored(ev["ctx"], rec), False)

    def test_storage_preserves_distinct_synthetic_uniform_nonzero_digests(self):
        # Distinct non-zero uniform hex digests used by existing synthetic fixtures stay valid.
        ev = tst.evidence()
        self.assertEqual(ev["post"]["close"]["witness_sha256"], "3" * 64)
        self.assertIsNotNone(storage.assessed(**ev))
        rec = tst.recovery()
        self.assertEqual(rec["close"]["witness_sha256"], "3" * 64)
        self.assertEqual(rec["post_record"]["record_sha256"], "4" * 64)
        self.assertIs(storage.restored(ev["ctx"], rec), True)

    def test_string_subclass_rejected_without_calling_dunder_eq(self):
        class Opaque(str):
            def __eq__(self, other):
                raise AssertionError("comparison before type check")

            __hash__ = str.__hash__

        ctx, seen = tc.boundary("dispatch")
        ctx["routes"]["login"] = Opaque(ctx["routes"]["login"])
        self.assertIs(census.clean(ctx, seen), False)

        rec = tst.recovery()
        rec["post_record"]["record_sha256"] = Opaque("4" * 64)
        self.assertIs(storage.restored(tst.context(), rec), False)


if __name__ == "__main__":
    unittest.main()
