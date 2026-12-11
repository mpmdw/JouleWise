"""Synthetic coverage for Paper 1 BYTES application and compact table."""
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import re
import tempfile
import unittest

from docs.paper.paper1 import build_fill_index
from scripts import bytes_fill as fill
from scripts import bytes_fill_apply as apply
from scripts import bytes_fill_compact as compact


PAPER = Path(__file__).resolve().parents[1] / "docs/paper/paper1"


def passes(first, second):
    return [{"pass_id": i, "status": status, "reason": f"synthetic reason {i}", "withheld_row_count": i}
            for i, status in enumerate((first, second), 1)]


def fixture_slots():
    slots = {name: f"synthetic payload for {name}" for name, _ in fill.fill_index_rows(PAPER / "fill_index.md")
             if name not in fill.LEAD_FILLED}
    for slot in fill.TABLE_IDS:
        slots[slot] = "## Synthetic heading\n\nSynthetic caption\n\n| checked |\n| --- |\n| synthetic |"
    for slot in ("FITRANGE", "LINES", "COMMIT"):
        slots[f"P1-BY-{slot}"] = {"synthetic row": "synthetic value"}
    slots.update({
        "P1-BY-SESSIONS": fill.SESSIONS_HOLD,
        "P1-BY-TWIN": {"comparison attempts": {"synthetic": {"one": {
            "compared": 4, "under_bar": 1, "above_bar": 0}}}, "deviation": "synthetic attribution `12345678…`"},
        "P1-BY-LOGR": {"rails": {"Synthetic Neither": "synthetic logs"}},
        "P1-BY-AR-MISSES": {b: f"synthetic misses at {b}" for b in fill.BOUNDARIES},
        "P1-BY-H2-BOUNDARY": {fill.fit_words(True): ["rails"], fill.fit_words(False): ["DC input"]},
        "P1-BY-H2-RHO": {"rails": "synthetic interval A", "DC input": "synthetic interval B"},
        "P1-BY-H2-RHO-ALT": {"DC input": "synthetic alternate interval"},
        "P1-BY-H2-REG": {"DC input": fill.fit_words(False)},
        "P1-BY-H2-ALT": {"DC input": fill.fit_words(True)},
        "P1-BY-H2-REFUSED": [{"boundary": "rest", "basis": "synthetic basis", "selection": "synthetic selection",
                              "analysis": "synthetic analysis", "fit": "synthetic fit", "reason": "synthetic refusal"}],
        "P1-BY-ONEPASS": {"rails": {"Synthetic One": {"pass 1": "computed", "pass 2": "not collected"}}},
        "P1-BY-H2-TWOPASS": [{"line": "synthetic sensitivity"}],
    })
    return slots


def branch_context():
    first = {"answer": "active", "incomplete": False, "both": True, "missing_moe": [], "missing_fit": [],
             "words": {"Synthetic " + word.title(): word for word in apply.WORDS.values()},
             "no_pass": {"Synthetic Missing": passes("missing", "missing"),
                         "Synthetic Refused": passes("refused", "refused"),
                         "Synthetic Mixed": passes("missing", "refused")}}
    other = dict(first, answer="resident", both=False, words={}, no_pass={})
    last = dict(other, answer="mixed")
    return {"any_missing": True, "family_note": "Synthetic fixed family sentence.",
            "boundaries": {"rails": first, "DC input": other, "rest": last}}


class ApplyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.paper = self.root / "docs/paper/paper1/paper1.md"
        self.paper.parent.mkdir(parents=True)
        self.paper.parent.parent.joinpath("results-fill-registry.md").write_text("")
        self.out = self.root / "filled.md"
        self.slots = fixture_slots()
        self.context = branch_context()
        raw = (PAPER / "paper1.md").read_bytes()
        self.paper.write_bytes(raw)
        self.pinned = self.root / "index.md"
        self.pinned.write_text(apply.regenerate(self.paper, raw.decode()))
        fill.write_json(self.bundle / "slots.json", self.slots)
        fill.write_json(self.bundle / "reader-check.json", {
            "compared": 5, "equal": 5, "differing": 0, "differing_slot_ids": [],
        })
        apply.binding(self.bundle, self.pinned.read_bytes(), self.context)

    def invoke(self, *args, out=None):
        stderr = StringIO()
        with redirect_stderr(stderr):
            status = apply.main(["--bundle", str(self.bundle), "--manuscript", str(self.paper),
                                 "--out-manuscript", str(out or self.out), *map(str, args)])
        return status, stderr.getvalue().splitlines()

    def assert_refused(self, message):
        self.assertEqual(self.invoke(), (1, [message]))
        self.assertFalse(self.out.exists())
        self.assertFalse(self.out.with_suffix(".md.apply.json").exists())

    def test_full_apply_and_every_branch_family_in_the_manuscript(self):
        original = self.paper.read_bytes()
        self.assertEqual(self.invoke(), (0, []))
        self.assertEqual(original, self.paper.read_bytes())
        filled = self.out.read_text()
        audit = fill.load_json(self.out.with_suffix(".md.apply.json"))
        self.assertEqual(audit["slots_held"], ["P1-BY-SESSIONS"])
        self.assertEqual(audit["slots_lead_owned"], sorted(fill.LEAD_FILLED))
        self.assertEqual(audit["branch_blocks_resolved"], 22)
        self.assertEqual(apply.BRANCH.findall(filled), [])
        names = {name for close, name in apply.BRANCH.findall(original.decode()) if not close}
        expected = {"T9", "W1", "W2", "W3", "W4", "W5", "W6a", "W6b", "W6c",
                    "A1", "A1b", "A2", "A3", "A4", "F1", "AWb", "H1", "H2", "H3", "H4", "P1"}
        self.assertEqual(names, {"9.B", *(f"6.5.{n}" for n in expected)})
        selections = apply.selections(self.slots, self.context)
        self.assertEqual({key for key, value in selections.items() if value}, names - {"6.5.A4", "6.5.F1", "6.5.A1b"})
        self.assertIn("synthetic logs", filled)
        self.assertIn("pass 1: synthetic reason 1; pass 2: synthetic reason 2", filled)
        self.assertIn("Synthetic fixed family sentence.", filled)
        self.assertIn("synthetic alternate interval", filled)
        visible = re.sub(r"<!--.*?-->", "", filled, flags=re.S)
        variant = deepcopy(self.context)
        variant["boundaries"]["rails"].update(both=False)
        variant["boundaries"]["DC input"].update(answer="missing", missing_moe=["Synthetic MoE (synthetic refusal)"])
        variant["boundaries"]["rest"].update(incomplete=True, missing_fit=["Synthetic Fit: synthetic refusal"])
        variant_fill, _ = apply.render_manuscript(original.decode(), self.slots, {}, variant)
        self.assertIn("Synthetic MoE (synthetic refusal)", variant_fill)
        self.assertIn("Synthetic Fit: synthetic refusal", variant_fill)
        variant_visible = re.sub(r"<!--.*?-->", "", variant_fill, flags=re.S)
        clause = "At this boundary the bytes line also underpredicts"
        self.assertEqual(visible.count(clause) - variant_visible.count(clause), 2)

    def test_text_and_insertions_are_byte_identical_outside_wrappers(self):
        text = ("before\t\r\n\r\n"
                "**[BRANCH 9.B — BYTES]**   First  sentence.\r\nSecond {{FILL: P1-BY-CONCLUSION | value}}. "
                "**[END BRANCH 9.B]**\r\n\nafter  \t")
        result, _ = apply.render_manuscript(text, self.slots, {}, self.context)
        self.assertEqual(result.encode(), ("before\t\r\n\r\n  First  sentence.\r\nSecond "
            "synthetic payload for P1-BY-CONCLUSION.\r\n\nafter  \t").encode())

    def test_reader_check_absent_and_failed(self):
        reader = self.bundle / "reader-check.json"
        reader.unlink()
        self.assert_refused("The bundle lacks a passing reader check.")
        fill.write_json(reader, {"compared": 5, "equal": 4, "differing": 1, "differing_slot_ids": ["synthetic"]})
        self.assert_refused("The bundle lacks a passing reader check.")

    def test_changed_bundle_payload_is_refused(self):
        fill.write_json(self.bundle / "slots.json", {})
        self.assert_refused("The bundle's apply records do not match their digests.")

    def test_stale_regenerated_index_is_refused(self):
        self.paper.write_bytes(b"\n" + self.paper.read_bytes())
        self.assert_refused("The bundle's fill index differs from the regenerated manuscript index.")

    def test_missing_indexed_marker_is_refused(self):
        text = self.paper.read_text()
        self.paper.write_text(build_fill_index.PAT.sub(
            lambda m: "" if m[1].strip() == "P1-BY-TABLE" else m[0], text))
        self.assert_refused("A bundle slot has no manuscript marker.")

    def test_excess_indexed_marker_is_refused(self):
        with self.paper.open("a") as stream:
            stream.write("\n{{FILL: P1-BY-TABLE | another occurrence}}\n")
        self.assert_refused("A bundle slot exceeds its indexed marker count.")

    def test_unknown_marker_is_refused(self):
        with self.paper.open("a") as stream:
            stream.write("\n{{FILL: SYNTHETIC-UNKNOWN | unknown}}\n")
        self.assert_refused("The manuscript has an unknown fill marker.")

    def test_in_place_and_existing_output_are_refused(self):
        original = self.paper.read_bytes()
        expected = (1, ["The manuscript and apply report need new output paths."])
        self.assertEqual(self.invoke(out=self.paper), expected)
        self.assertEqual(self.paper.read_bytes(), original)
        self.out.write_bytes(b"existing")
        self.assertEqual(self.invoke(), expected)
        self.assertEqual(self.out.read_bytes(), b"existing")

    def test_lead_inputs_bind_all_three_files_and_two_sidecars(self):
        x5 = self.root / "x5.json"
        fill.write_json(x5, {"boundaries": [{"boundary": b, "answer": {"packwide": label}}
                                          for b, label in zip(fill.BOUNDARIES, ("active", "mixed", "missing"))]})
        args = ["--x5", x5, fill.digest(x5)]
        for key, (name, _) in apply.FIGURES.items():
            path = self.root / "figures" / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"synthetic PDF")
            caption = path.with_suffix(".caption.md")
            caption.write_text("Synthetic caption.\n")
            args += [f"--figure-{key}", path, fill.digest(path), fill.digest(caption)]
        before = list(args)
        for pos in (2, 5, 6, 9, 10):
            with self.subTest(digest=pos):
                bad = list(before)
                bad[pos] = "0" * 64
                self.assertEqual(self.invoke(*bad), (1, ["A lead input does not match its supplied digest."]))
                self.assertFalse(self.out.exists())
        self.assertEqual(self.invoke(*args), (0, []))
        self.assertIn("![Figure S1. Held-out energy at the rest boundary.](figures/fig-s1-h1-rest.pdf)", self.out.read_text())
        report = fill.load_json(self.out.with_suffix(".md.apply.json"))
        self.assertEqual(report["slots_lead_owned"], [])
        self.assertTrue(fill.LEAD_FILLED <= report["slots_applied"].keys())


def compact_world(answer, absent=False, incomplete=False):
    models, points, h1 = [], [], []
    twin = {"roster": {}, "manifest": {}, "h1": {}}
    checked = {}
    unavailable = []
    for i in range(10):
        name = f"Synthetic Model {10 - i}"
        model = {"model": name, "role": "fit" if i < 3 else "heldout", "moe": i >= 7,
                 "experts_per_tok": 2, "num_experts": 12, "b_GB": f"{i + 1}.20", "R_GB": f"{i + 1}.50"}
        models.append(model)
        twin["roster"][name.lower()] = {"kind": "fit" if i < 3 else "moe" if i >= 7 else "dense"}
        twin["manifest"][name.lower()] = {k: model[k] for k in ("model", "b_GB", "R_GB")}
    answers, slots = [], {}
    for boundary, key in fill.TWIN_BOUNDARIES.items():
        reason = fill.FIT_INCOMPLETE if incomplete else "synthetic withheld reason"
        for model in models:
            status = "missing" if absent and model is models[-1] else "computed"
            point = {k: model[k] for k in ("model", "role", "moe")}
            points.append(dict(point, boundary=boundary, status=status, basis=fill.PRIMARY[0], selection=fill.PRIMARY[1]))
        twin_mean = {"status": "refused_fit_set_incomplete" if incomplete else "ok", "models": {},
                     "active_or_resident": {"answer": answer, "moe_models": models[7:9] if absent else models[7:]}}
        twin["h1"][key] = {"passes_mean": twin_mean}
        if incomplete:
            unavailable.append(dict(boundary=boundary, basis=fill.PRIMARY[0], selection=fill.PRIMARY[1], reason=reason))
        for model in models[3:]:
            name = model["model"]
            missing = absent and model is models[-1]
            word = "missing" if missing else {"active": "bytes", "resident": "resident",
                                              "mixed": "neither", "missing": "unresolved"}[answer]
            if incomplete:
                checked[boundary, name, "pass mean"] = {"reason": fill.Cell(reason)}
                continue
            row = {"status": "missing" if missing else "computed", "word": word, "reason": reason if missing else None}
            h1.append(dict(row, model=name, boundary=boundary, pass_id="mean", role="heldout",
                           basis=fill.PRIMARY[0], selection=fill.PRIMARY[1]))
            twin_mean["models"][name.lower()] = row
            checked[boundary, name, "pass mean"] = {"word": fill.Cell(word)}
            if missing:
                checked[boundary, name, "pass mean"]["reason"] = fill.Cell(reason)
        result = dict(boundary=boundary, basis=fill.PRIMARY[0], selection=fill.PRIMARY[1],
                      answer=answer, reason=reason if incomplete else "synthetic MoE coverage")
        answers.append(result)
        slots[f"P1-BY-AR-{fill.BOUNDARIES[boundary]}"] = fill.active_resident_text(
            result, {p["model"]: p for p in points if p["boundary"] == boundary})
    analysis = {"h1": h1, "moe": answers, "model_estimates": points, "unavailable": unavailable}
    return models, analysis, checked, slots, twin


class CompactTableTests(unittest.TestCase):
    def test_registered_worlds_source_trace_and_roster_order(self):
        for answer in ("active", "resident", "mixed", "missing"):
            with self.subTest(answer=answer):
                models, analysis, checked, slots, twin = compact_world(answer, absent=answer == "missing")
                markdown, trace, report = compact.render(models, analysis, checked, slots, json.dumps(twin))
                self.assertEqual(report["differing"], 0)
                self.assertEqual(report["compared"], 88)
                self.assertEqual([r["model"]["text"] for r in trace["rows"][:-1]], [m["model"] for m in models])
                self.assertIn("| Synthetic Model 10 | fit |  | 1.20 | 1.50 |  |  |  |", markdown)
                self.assertIn("2 of 12", markdown)
                self.assertEqual(trace["rows"][0]["b (GB)"]["sources"],
                                 ({"file": "registered-manifest.json", "field": "/models/0/b_GB"},))
                self.assertTrue(all(trace["rows"][4]["rest"]["sources"]))
                if answer == "missing":
                    self.assertIn("missing (synthetic withheld reason)", markdown)
                    self.assertIn("no answer (2 of the three MoE models had a point)", markdown)
                else:
                    self.assertIn(f"| {answer} | {answer} | {answer} |", markdown)

    def test_incomplete_fit_and_exact_twin_string_comparison(self):
        models, analysis, checked, slots, twin = compact_world("missing", incomplete=True)
        name = models[0]["model"].lower()
        twin["manifest"][name]["b_GB"] = "1.2"
        twin["manifest"][name]["R_GB"] = "1.5"
        markdown, _, report = compact.render(models, analysis, checked, slots, json.dumps(twin))
        self.assertIn("H1 requires complete fit cells", markdown)
        self.assertEqual(report["differing_cells"], [(0, "b (GB)"), (0, "R (GB)")])


if __name__ == "__main__":
    unittest.main()
