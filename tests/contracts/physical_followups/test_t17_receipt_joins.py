"""Cross-check synthetic S0 projections without opening files or contacting a host."""

import math
import unicodedata
import unittest

from scripts import t17_census, t17_identity, t17_launch, t17_release, t17_storage, t17_structure, t17_terminal
from tests.contracts.physical_followups import test_t17_acceptance_v2 as approved
from tests.contracts.physical_followups import test_t17_census as census
from tests.contracts.physical_followups import test_t17_launch as launch
from tests.contracts.physical_followups import test_t17_release as release
from tests.contracts.physical_followups import test_t17_storage as storage
from tests.contracts.physical_followups import test_t17_structure as runs
from tests.contracts.physical_followups import test_t17_terminal as fx


# U+0345 folds into a starter. Its relative order must be settled before folding.
A = "\u03b1\u0345\u0300"
B = unicodedata.normalize("NFD", A)


class Joins(unittest.TestCase):
    def test_normalize_before_and_after_folding(self):
        self.assertNotEqual(A, B)
        key = t17_identity.fold_text(A)
        self.assertEqual(key, t17_identity.fold_text(B))
        self.assertEqual(key, t17_identity.fold_text(key))
        self.assertEqual(key, unicodedata.normalize("NFD", B.casefold()))
        self.assertNotEqual(key, t17_identity.fold_text("a"))

    def test_same_overlap_refused_by_both_role_checks(self):
        doc = release.private()
        doc["paths"].update(packet=f"/fixture/{A}/pilots-1217-v2",
                            custody=f"/fixture/{B}/pilots-1217-v2/magistrate")
        ctx = launch.ctx()
        ctx.update(doc["paths"])
        self.assertIsNone(t17_release.verify(*release.inputs(doc)))
        self.assertIsNone(t17_launch.prepared(ctx, launch.prepared(ctx)))

    def test_denied_name_and_duplicate_app_do_not_depend_on_mark_order(self):
        ctx, seen = census.boundary()
        ctx["deny"]["names"].append(A)
        census.add((ctx, seen), 88, 1, census.image(census.BIN + B), "base")
        self.assertFalse(t17_census.clean(ctx, seen))
        ctx, seen = census.recovery()
        for i, name in enumerate((A, B)):
            ctx["apps"][i]["path"] = seen["events"][i]["path"] = f"/Fixture/{name}.app"
        self.assertFalse(t17_census.restored(ctx, seen))

    def test_disjoint_kit_in_both_directions_before_reads(self):
        for kind in ("ancestor", "descendant", "folded", "marks"):
            with self.subTest(kind=kind):
                ctx, docs = runs.structure()
                output, kit = ctx["output"], ctx["kit_path"]
                if kind == "ancestor":
                    output = kit + "/t17-edge-exploratory-v1/T17-S0-a1"
                elif kind == "marks":
                    output = "/" + A + output
                    kit = "/" + B + ctx["output"] + kit
                else:
                    kit = (output.lower() if kind == "folded" else output) + kit
                for target in (ctx, ctx["clearance"]):
                    target.update(kit_path=kit, output=output, production_root=output.rsplit("/", 1)[0])
                fx.Probe(ctx, docs).check(self, t17_structure.clean, False, structure=True, before_read=True)

    def test_consistent_mount_grammar_without_target_assumptions(self):
        disk = "/dev/disk440s1"
        for fs, device, paths, ok in (
                ("apfs", disk, ["/./"], False), ("apfs", disk, ["//"], False),
                ("apfs", disk, [f"/a/{A}", f"/a/{B}"], False),
                ("apfs", "/dev/diskX", ["/other"], False), ("smbfs", disk, ["/other"], False),
                ("devfs", disk, ["/dev"], False), ("devfs", "devfs", ["/dev"], True),
                ("apfs", disk, ["/Other", "/different"], True)):
            with self.subTest(fs=fs, device=device, paths=paths):
                ctx, docs = fx.operational()
                mounts = docs[fx.VOLUMES][0]["mounts"]
                for i, path in enumerate(paths):
                    mounts.append(dict(device=device if not i else "/dev/disk441s1",
                                       mount_point=path, fs_type=fs) |
                                  {"class": "pseudo" if fs == "devfs" else "internal"})
                self.assertIs(t17_storage.assessed(**storage.evidence(docs)) is not None, ok)
                fx.Probe(ctx, docs).check(self, t17_terminal.clean, ok)

    def test_latest_possible_arm_cannot_exceed_grant_width(self):
        for delta, ok in ((600, True), (601, False), (10 * 86400, False)):
            with self.subTest(delta=delta):
                p = approved.structure_v2(last_arm=fx.T0 + delta)
                p.check(self, t17_structure.clean, ok, structure=True, before_read=not ok, invoked=ok)

    def test_nonempty_stream_required_on_both_paths_but_logs_can_be_empty(self):
        for structural in (False, True):
            for empty in (False, True):
                with self.subTest(structural=structural, empty=empty):
                    ctx, docs = (runs.structure if structural else fx.operational)()
                    receipt = docs[fx.RECEIPT]
                    entries = {item["path"]: item for item in receipt["feeds"]["meter"]["files"]}
                    self.assertGreater(receipt["meter"]["polls"], 0)
                    for log in ("meter.stdout.log", "meter.stderr.log"):
                        self.assertEqual(entries[log]["sha256"], fx.sha(b""))
                    if empty:
                        entries[fx.STREAM]["sha256"] = fx.sha(b"")
                    if structural:
                        ctx["clearance"]["receipt_sha256"] = fx.sha(fx.encode(fx.RECEIPT, receipt))
                    else:
                        ctx["witness"]["feed_digests"][fx.STREAM] = entries[fx.STREAM]["sha256"]
                    check = t17_structure.clean if structural else t17_terminal.clean
                    fx.Probe(ctx, docs).check(self, check, not empty, structure=structural,
                                              invoked=structural and not empty)

    def test_all_token_copies_agree_but_a_cell_claims_an_empty_list(self):
        ctx, docs = runs.structure()
        for seq in range(1, 7):
            for row in (docs[runs.ROWS][seq], docs[runs.row_file(seq)]):
                self.assertEqual(row["output_tokens"], 512)
                row["output_token_ids_sha256"] = fx.sha(b"[]")
            docs[runs.sidecar(seq)]["token_ids_sha256"] = fx.sha(b"[]")
        fx.Probe(ctx, docs).check(self, t17_structure.clean, False, structure=True)

    def test_minimum_support_bounds_preserve_producer_rounding(self):
        for where in ("exact", "lower", "upper", "point", "wider"):
            with self.subTest(where=where):
                ctx, docs = runs.structure()
                t = docs[runs.sidecar(2)]
                p, s = t["timing"]["prefill_start"], t["realized_start_support"]
                start = s["support_start_epoch_s"]
                width = s["support_end_epoch_s"] - start
                half = p["wall_resolution_s"] + (p["monotonic_after_s"] - p["monotonic_before_s"]) / 2
                offset = p["epoch_s"] - start
                lo, hi = (offset - half) / width, (offset + half) / width
                self.assertLess(lo, s["fraction"])
                self.assertLess(s["fraction"], hi)
                if where == "lower":
                    lo = math.nextafter(lo, math.inf)
                elif where == "upper":
                    hi = math.nextafter(hi, -math.inf)
                elif where == "point":
                    lo = hi = s["fraction"]
                elif where == "wider":
                    lo, hi = -0.01, 1.01
                s.update(same_support_lower_fraction=lo, same_support_upper_fraction=hi)
                ok = where in ("exact", "wider")
                fx.Probe(ctx, docs).check(self, t17_structure.clean, ok, structure=True, invoked=ok)
