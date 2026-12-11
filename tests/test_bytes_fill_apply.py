"""Synthetic coverage for Paper 1 BYTES application and compact table."""
from collections import defaultdict
from contextlib import redirect_stderr
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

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
        "P1-BY-H2-TWOPASS": [{"boundary": "rails", "line": "synthetic sensitivity"}],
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

    def test_full_apply_resolves_the_registered_branch_blocks(self):
        original = self.paper.read_bytes()
        self.assertEqual(self.invoke(), (0, []))
        self.assertEqual(original, self.paper.read_bytes())
        filled = self.out.read_text()
        audit = fill.load_json(self.out.with_suffix(".md.apply.json"))
        self.assertEqual(audit["slots_held"], ["P1-BY-SESSIONS"])
        self.assertEqual(audit["slots_lead_owned"], sorted(fill.LEAD_FILLED))
        self.assertEqual(audit["branch_blocks_resolved"], 24)
        self.assertEqual(apply.BRANCH.findall(filled), [])
        names = {name for close, name in apply.BRANCH.findall(original.decode()) if not close}
        expected = {"T9", "W1", "W2", "W3", "W4", "W5", "W6a", "W6b", "W6c", "W6d",
                    "A1", "A1b", "A2", "A3", "A4", "F1", "AWb", "H1", "H2", "H3", "H4", "P1", "P1b"}
        self.assertEqual(names, {"9.B", *(f"6.5.{n}" for n in expected)})
        selections = apply.selections(self.slots, self.context)
        self.assertEqual({key for key, value in selections.items() if value}, names - {"6.5.A4", "6.5.F1", "6.5.A1b", "6.5.W6d", "6.5.P1b"})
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

    def test_preservation_check_uses_original_static_bytes(self):
        original = ("début\r\n{{FILL: P1-BY-H1-WORDS-dc | word}}\r\ninside\r\n"
                    "**[BRANCH 9.B — BYTES]** example **[END BRANCH 9.B]**\r\nclosing\r\n`⟨sha⟩…`fin")
        correct = "début\r\nwords\r\ninside\r\nreplacement\r\nclosing\r\n`12345678…`fin"
        apply.verify_preservation(original, correct)
        for output in ("extra " + correct, correct + " extra", correct.replace("inside", "insidE"),
                       correct.replace("closing", "inside").replace("inside", "closing", 1)):
            with self.subTest(output=output):
                with self.assertRaisesRegex(apply.Refusal, "byte-preservation check"):
                    apply.verify_preservation(original, output)

    def test_apply_refuses_when_root_splice_corrupts_a_static_byte(self):
        real_splice = apply.splice

        def corrupt_root(text, edits, start, end):
            rendered = real_splice(text, edits, start, end)
            return "!" + rendered[1:] if start == 0 and end == len(text) else rendered

        original = self.paper.read_bytes()
        with patch.object(apply, "splice", side_effect=corrupt_root):
            self.assert_refused("The manuscript failed the byte-preservation check.")
        self.assertEqual(self.paper.read_bytes(), original)

    def test_reader_check_absent(self):
        reader = self.bundle / "reader-check.json"
        reader.unlink()
        self.assert_refused("The bundle lacks a passing reader check.")

    def test_reader_check_refuses_each_failing_clause(self):
        reader = self.bundle / "reader-check.json"
        for invalid in ({"compared": 0, "equal": 0}, {"equal": 4}, {"differing": 1},
                        {"differing_slot_ids": ["synthetic"]}, {"compared": 5.0}, {"differing": False}):
            with self.subTest(invalid=invalid):
                fill.write_json(reader, {"compared": 5, "equal": 5, "differing": 0, "differing_slot_ids": []} | invalid)
                apply.binding(self.bundle, self.pinned.read_bytes(), self.context)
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
        self.assert_refused("Bundle slot P1-BY-TABLE has no manuscript marker.")

    def test_excess_indexed_marker_is_refused(self):
        with self.paper.open("a") as stream:
            stream.write("\n{{FILL: P1-BY-TABLE | another occurrence}}\n")
        self.assert_refused("Bundle slot P1-BY-TABLE exceeds its indexed marker count.")

    def test_unknown_marker_is_refused(self):
        with self.paper.open("a") as stream:
            stream.write("\n{{FILL: SYNTHETIC-UNKNOWN | unknown}}\n")
        self.assert_refused("The manuscript has an unknown fill marker: SYNTHETIC-UNKNOWN.")

    def test_selected_branch_with_misspelled_placeholder_is_refused(self):
        text = self.paper.read_text()
        start = text.index("**[BRANCH 6.5.A4")
        self.paper.write_text(text[:start] + text[start:].replace("⟨boundary⟩", "⟨boundry⟩", 1))
        self.context["boundaries"]["rails"].update(answer="missing", missing_moe=["Synthetic MoE (refused)"])
        apply.binding(self.bundle, self.pinned.read_bytes(), self.context)
        self.assert_refused("Branch 6.5.A4 has an unresolved placeholder.")

    def test_duplicate_branch_is_refused_even_if_unselected(self):
        text = self.paper.read_text()
        start = text.index("**[BRANCH 6.5.W6d")
        end = text.index("**[END BRANCH 6.5.W6d]**") + len("**[END BRANCH 6.5.W6d]**")
        self.paper.write_text(text + "\n" + text[start:end] + "\n")
        self.assert_refused("The manuscript repeats branch 6.5.W6d.")

    def test_no_answer_with_all_moe_points_is_refused(self):
        self.context["boundaries"]["rails"]["answer"] = "missing"
        apply.binding(self.bundle, self.pinned.read_bytes(), self.context)
        self.assert_refused("Cannot fill branch 6.5.A4 for rails: moe.json says 'missing', "
                            "but all three primary MoE models have a point.")

    def test_in_place_and_existing_output_are_refused(self):
        original = self.paper.read_bytes()
        expected = (1, ["The manuscript and apply report need new output paths."])
        self.assertEqual(self.invoke(out=self.paper), expected)
        self.assertEqual(self.paper.read_bytes(), original)
        self.out.write_bytes(b"existing")
        self.assertEqual(self.invoke(), expected)
        self.assertEqual(self.out.read_bytes(), b"existing")

    def test_lead_inputs_bind_all_three_files_and_two_sidecars(self):
        args = self.x5_arguments(self.x5_record())
        for key, (name, _) in apply.FIGURES.items():
            path = self.root / "figures" / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"synthetic PDF")
            caption = path.with_suffix(".caption.md")
            caption.write_text("Synthetic caption.\n")
            args += [f"--figure-{key}", path, fill.digest(path), fill.digest(caption)]
        before = list(args)
        x5_markers = "P1-BY-X5-AR-rails, P1-BY-X5-AR-dc, P1-BY-X5-AR-rest"
        for pos, marker in ((2, x5_markers), (5, "P1-BY-FIG-S1"), (6, "P1-BY-FIG-S1"),
                            (9, "P1-BY-FIG-S2"), (10, "P1-BY-FIG-S2")):
            with self.subTest(digest=pos):
                bad = list(before)
                bad[pos] = "0" * 64
                self.assertEqual(self.invoke(*bad), (1, [f"Lead input for {marker} does not match its supplied digest."]))
                self.assertFalse(self.out.exists())
        self.assertEqual(self.invoke(*args), (0, []))
        filled = self.out.read_text()
        self.assertIn("![Figure S1. Held-out energy at the rest boundary.](figures/fig-s1-h1-rest.pdf)", filled)
        packwide = "At a single pack-wide divisor, a post hoc sensitivity, the answers were "
        self.assertIn(packwide + "`active` at the rails and `resident` at the DC input (Section 7.5).", filled)
        self.assertIn(packwide + "`active` at the rails, `resident` at the DC input and no answer for the rest "
                      "(Section 7.5).", filled)
        report = fill.load_json(self.out.with_suffix(".md.apply.json"))
        self.assertEqual(report["slots_lead_owned"], [])
        self.assertTrue(fill.LEAD_FILLED <= report["slots_applied"].keys())

    def x5_record(self):
        self.context["boundaries"]["rest"].update(answer="missing", missing_moe=["Synthetic MoE (refused)"])
        apply.binding(self.bundle, self.pinned.read_bytes(), self.context)
        return {"analysis": "x5-packwide", "selection": "primary", "basis": "gross primary",
                "table": "Table [P1-PACKWIDE]", "boundaries": [
                    {"boundary": "rails", "answer": {"registered": "active", "packwide": "active"}},
                    {"boundary": "DC input", "answer": {"registered": "resident", "packwide": "resident"}},
                    {"boundary": "rest", "answer": {"registered": "missing", "packwide": "missing"}}]}

    def x5_arguments(self, record):
        path = self.root / "x5.json"
        fill.write_json(path, record)
        return ["--x5", path, fill.digest(path)]

    def test_x5_refuses_wrong_answers_and_boundary_census(self):
        baseline = self.x5_record()
        cases = (
            (0, "registered", "mixed", "The X5 registered answer at rails is 'mixed'. "
             "The checked branch input says 'active'."),
            (1, "registered", "active", "The X5 registered answer at DC input is 'active'. "
             "The checked branch input says 'resident'."),
            (2, "registered", "no answer", "The X5 registered answer at rest is 'no answer'. "
             "The checked branch input says 'missing'."),
            (2, "packwide", "mixed", "The X5 input at rest changes answer availability "
             "(registered 'missing', pack-wide 'mixed')."),
            (1, "packwide", "missing", "The X5 input at DC input changes answer availability "
             "(registered 'resident', pack-wide 'missing')."),
            (0, "packwide", "no answer", "The X5 input at rails changes answer availability "
             "(registered 'active', pack-wide 'no answer')."),
            (0, "packwide", "neither", "Lead slot P1-BY-X5-AR-rails has an unknown answer label."),
        )
        for position, field, label, message in cases:
            with self.subTest(position=position, field=field, label=label):
                record = deepcopy(baseline)
                record["boundaries"][position]["answer"][field] = label
                self.assertEqual(self.invoke(*self.x5_arguments(record)), (1, [message]))
                self.assertFalse(self.out.exists())
                self.assertFalse(self.out.with_suffix(".md.apply.json").exists())
        for rows in (baseline["boundaries"][:2], baseline["boundaries"] + baseline["boundaries"][:1]):
            with self.subTest(count=len(rows)):
                record = baseline | {"boundaries": rows}
                self.assertEqual(self.invoke(*self.x5_arguments(record)), (1, [
                    "Lead slots P1-BY-X5-AR-rails, P1-BY-X5-AR-dc and P1-BY-X5-AR-rest require one answer per boundary."]))

    def test_x5_checks_header_and_preserves_packwide_label_changes(self):
        record = self.x5_record()
        for field in ("analysis", "selection", "basis", "table"):
            with self.subTest(field=field):
                bad = record | {field: "synthetic wrong value"}
                self.assertEqual(self.invoke(*self.x5_arguments(bad)),
                                 (1, [f"The X5 input requires {field} to equal {record[field]!r}."]))
        for row, label in zip(record["boundaries"], ("mixed", "active", "no answer"), strict=True):
            row["answer"]["packwide"] = label
        self.assertEqual(self.invoke(*self.x5_arguments(record)), (0, []))
        self.assertIn("`mixed` at the rails, `active` at the DC input and no answer for the rest",
                      self.out.read_text())

    def test_unruled_no_point_pass_histories_name_model_and_boundary(self):
        for history in ([], passes("computed", "computed")[:1],
                        passes("missing", "unavailable") + [{"pass_id": 3, "status": "missing"}]):
            with self.subTest(history=history), self.assertRaises(apply.Refusal) as stopped:
                apply.missing_passes({"model": "Synthetic No Point", "where": "the rest boundary", "passes": history})
            self.assertEqual(str(stopped.exception), "Unruled no-point pass history for Synthetic No Point at "
                             "the rest boundary (branch 6.5.W6).")

    def test_p1b_keeps_the_one_pass_heading_inline(self):
        self.slots["P1-BY-H2-TWOPASS"] = []
        text, _ = apply.render_manuscript(self.paper.read_text(), self.slots, {}, self.context)
        paragraph = next(line for line in text.splitlines() if line.startswith("**One pass.**"))
        self.assertEqual(paragraph, "**One pass.** rails: Synthetic One: pass 1: computed; pass 2: not collected "
                         "carry the label *one pass*. At each boundary where that label applies, no model has two "
                         "computed passes, so the two-pass subset is empty and H2 has no sensitivity line there (Table 10).")
        self.assertIn(paragraph + "\n\n<!-- Lead cold-pass rulings for PR #1056", text)


BOUNDARIES = ("rails", "DC input", "rest")
LOCATIONS = ("at the rails", "at the DC input", "at the rest boundary")
ANSWER_HEADINGS = ("At the rails", "At the DC input", "For the rest")
BOUNDARY_NAMES = ("Rails", "DC input", "Rest")
FIT_REASON = "H1 requires complete fit cells"
NO_REAL_MODEL = ("Every held-out model had at least one computed pass at every boundary, so the labelling rule of "
                 "deviation BY-LABEL-1 applied to no real model.")
BRANCH_TOKEN = re.compile(r"\*\*\[(?P<end>END )?BRANCH (?P<id>6\.5\.\w+|9\.B)(?: — [^\]]*)?\]\*\*")
SLOT_TOKEN = re.compile(r"\{\{FILL: ([^|]+?)\s*\|[^}]+\}\}")


def synthetic_records(answers, *, no_pass=(), incomplete=(), fit_computed=False, one_pass=None,
                      flags=(True, False, True), offsets=(True, False), refused=None, missing_moes=1,
                      fit_missing=1, missing_moe_in_fit=False, include_other_groups=False):
    """Build the six summary records with a registered-size, invented roster."""
    records = {"analysis_record": {"stage": "heldout", "synthetic": True, "H1_checks": 21},
               "h1": [], "h2": [], "moe": [], "model_estimates": [], "unavailable": []}
    histories = dict(no_pass)
    for col, (boundary, answer) in enumerate(zip(BOUNDARIES, answers, strict=True)):
        group = dict(boundary=boundary, basis="gross primary", selection="primary")
        if boundary in incomplete:
            records["unavailable"].append(dict(group, reason=FIT_REASON))
        comparison = dict(group, answer=("active" if answer == "both" else answer), misses=[])
        records["moe"].append(comparison)
        if boundary in incomplete:
            comparison.update(answer="missing", reason=FIT_REASON)
        elif answer == "missing":
            comparison["reason"] = "active or resident requires all three MoE points"
        for i in range(10):
            model = f"Synthetic Branch Model {i}"
            point = dict(group, model=model, role="fit" if i < 3 else "heldout", moe=i >= 7,
                         status="computed", pass_status="two_pass", passes=passes("computed", "computed"),
                         e=10, lower=9, upper=11, time=i+1, power=10, power_half_w=1, BW=i+1,
                         bytes=i+2, resident=i+3)
            for row in point["passes"]:
                row["reason"] = None
            records["model_estimates"].append(point)
            if i < fit_missing and boundary in incomplete and not fit_computed:
                point.update(status="refused_no_pass_computed", pass_status="no_pass",
                             reason="synthetic fit-cell refusal" + (f" {i}" if i else ""),
                             passes=passes("refused", "refused"))
            missing_moe = 7 <= i < 7 + missing_moes and (
                missing_moe_in_fit if boundary in incomplete else answer == "missing")
            if (i == 3 and boundary in histories) or missing_moe:
                history = histories.get(boundary, ("missing", "refused"))
                point.update(status="missing" if history == ("missing", "missing") else "refused_no_pass_computed",
                             pass_status="no_pass", reason=f"synthetic no-point reason {i}", passes=passes(*history))
            if i == 4 and boundary == one_pass:
                point.update(pass_status="one_pass", passes=point["passes"][:1])
            if i < 3:
                continue
            if boundary in incomplete:
                # A complete fit for one pass can still yield a description-only row.
                if point["status"] == "computed":
                    records["h1"].append(dict(group, model=model, role="heldout", pass_id=1, word="unresolved"))
                continue
            word_row = dict(group, model=model, role="heldout", pass_id="mean")
            records["h1"].append(word_row)
            if point["pass_status"] == "no_pass":
                word_row.update(status="missing", word="missing", reason=point["reason"])
                continue
            # Word rows and answer rows describe the same synthetic envelopes.
            directions = (("overlap", "above", "above"), ("above", "overlap", "above"),
                          ("above", "above", "overlap"), ("overlap", "overlap", "above"))
            relations = directions[i - 3] if i < 7 else {
                "both": ("below", "above", "above"),
                "active": ("below" if i < 9 else "overlap", "above", "above"),
                "resident": ("below", "overlap", "above"), "mixed": directions[(i - 7) % 4],
                "missing": directions[(i - 7) % 4],
            }[answer]
            names = ("bytes", "resident", "time")
            overlapping = [name for name, direction in zip(names, relations) if direction == "overlap"]
            word_row.update(status="computed", checks=[], word=(overlapping[0] if len(overlapping) == 1
                            else "unresolved" if overlapping else "neither"))
            for name, direction in zip(names, relations):
                lo, hi = {"overlap": (9, 11), "above": (12, 14), "below": (6, 8)}[direction]
                word_row["checks"].append(dict(hypothesis=name, measured_lower=9, measured_upper=11,
                    prediction_lower=lo, prediction_upper=hi, consistent=(direction == "overlap"),
                    log_ratio=0 if direction == "overlap" else -.2 if direction == "above" else .3, log_status="defined"))
            if point["moe"]:
                comparison["misses"].append(dict(model=model, bytes_below=relations[0] == "below",
                                                 resident_above=relations[1] == "above"))

        flag = flags[col]
        fit_row = dict(status="computed", n=10, p=3, df=7, coefficients=[1, 2, 2],
                       intervals=[[0, 2], [1, 3], [0, 4] if flag else [1, 3]],
                       standard_errors=[1, 1, 1], ols_standard_errors=[1, 1, 1])
        fit_row["ols_intervals"] = fit_row["intervals"]
        h2 = dict(group, analysis="primary", resident_adds_nothing=flag, resident_extended=fit_row,
                  two_term=None, tier=None, rest=None, tier_deviations=[], loo_description=[],
                  n=10, k=2, primary_intervals=[{"term": "epsilon"}, {"term": "rho"}])
        if flag is None:
            h2["resident_extended"] = dict(status="refused", reason="singular H2 design", n=10, p=3, df=7)
        elif boundary == refused:
            h2["tier"] = dict(status="refused", reason="n - p < 2", n=4, p=3, df=1)
        if col:
            offset = offsets[col - 1]
            h2["resident_adds_nothing_offset"] = offset
            if offset is None:
                fit_row["systematics_flag"] = "synthetic missing response bounds"
            else:
                fit_row.update(offset_intervals=[[0, 2], [1, 3], [0, 4] if offset else [1, 3]],
                               coefficient_decisions=["contains zero", "positive", "contains zero" if flag else "positive"],
                               offset_decisions=["contains zero", "positive", "contains zero" if offset else "positive"])
        records["h2"].append(h2)
        if boundary == one_pass:
            records["h2"].append(dict(h2, analysis="two_pass_sensitivity", n=9, tier=None,
                                      sensitivity_intervals=[{"term": "epsilon"}, {"term": "rho"}]))
    if not include_other_groups:
        return records

    other_groups = (("gross primary", "flagged-inclusive", "one_pass"),
                    ("idle-subtracted secondary", "primary", "no_pass"),
                    ("idle-subtracted secondary", "flagged-inclusive", "two_pass"))
    primary_points, primary_answers = records["model_estimates"][:], records["moe"][:]
    for basis, selection, status in other_groups:
        for point in primary_points:
            if point["model"] != "Synthetic Branch Model 3":
                continue
            other = dict(point, basis=basis, selection=selection, pass_status=status)
            if status == "no_pass":
                other.update(status="unavailable", reason="synthetic secondary refusal",
                             passes=passes("unavailable", "unavailable"))
            elif status == "one_pass":
                other.update(status="computed", passes=passes("computed", "unavailable"))
            else:
                other.update(status="computed", passes=passes("computed", "computed"))
            records["model_estimates"].append(other)
        records["moe"].extend(dict(row, basis=basis, selection=selection, answer="resident", misses=deepcopy(row["misses"]))
                              for row in primary_answers)
    return records


def branch_site(name, edge):
    return f"<!-- synthetic test {edge} {name} -->"


def marked_manuscript(original):
    """Fence each real top-level branch with comments so exact copies can be compared."""
    def surround(token):
        if token["id"] == "6.5.A1b":
            return token[0]
        if token["end"]:
            return token[0] + branch_site(token["id"], "end")
        return branch_site(token["id"], "start") + token[0]

    return BRANCH_TOKEN.sub(surround, original)


def expected_copies(original, records, slots):
    """Read the branch predicates from the manuscript and the raw issued records."""
    copies = defaultdict(list)

    def authored(short):
        name = "6.5." + short if short != "9.B" else short
        opened, closed = [m for m in BRANCH_TOKEN.finditer(original) if m["id"] == name]
        return re.sub(r"\A[ \n]|[ \n]\Z", "", original[opened.end():closed.start()])

    def append(short, *, prefix="", values=None, fields=None, nested=False):
        body = authored(short)
        if short == "A1":
            body = re.sub(r"\*\*\[BRANCH 6\.5\.A1b[^\]]*\]\*\*.*?\*\*\[END BRANCH 6\.5\.A1b\]\*\*",
                          authored("A1b") if nested else "", body, flags=re.S)
        for field, value in (fields or {}).items():
            body = re.sub(r"\s+".join(map(re.escape, field.split())), lambda _: value, body)
        copies[short].append(prefix + SLOT_TOKEN.sub(lambda m: (values or {})[m[1].strip()], body))

    def joined(items):
        return " and ".join([", ".join(items[:-1]), items[-1]]) if len(items) > 1 else items[0]

    def flattened(value):
        if isinstance(value, dict):
            return "; ".join(f"{key}: {flattened(item)}" for key, item in value.items())
        if isinstance(value, list):
            return "; ".join(flattened(item) for item in value)
        return str(value)

    table = slots["P1-BY-H1-TABLE"].splitlines()
    word_rows = [line.split(" | ") for line in table if line.startswith("| ")]
    if any(row[3] == "missing" for row in word_rows if len(row) > 4):
        append("T9")
    incomplete = {row["boundary"] for row in records["unavailable"] if row["reason"] == FIT_REASON}
    any_w6 = False
    one_pass = set()
    for col, boundary in enumerate(BOUNDARIES):
        where = LOCATIONS[col].removeprefix("at ")
        points = [p for p in records["model_estimates"]
                  if (p["boundary"], p["basis"], p["selection"]) == (boundary, "gross primary", "primary")]
        if any(p["pass_status"] == "one_pass" for p in points):
            one_pass.add(boundary)
        if boundary in incomplete:
            fit_causes = [f"{p['model']}: {p['reason']}" for p in points
                          if p["role"] == "fit" and p["status"] != "computed"]
            append("F1", fields={"⟨boundary⟩": where, "⟨fit-set model and the record's reason⟩": joined(fit_causes)})
        else:
            issued = next(row for row in records["moe"] if row["boundary"] == boundary)
            answer = issued["answer"]
            if answer == "missing":
                causes = [f"{p['model']} ({p['reason']})" for p in points if p["moe"] and p["status"] != "computed"]
                append("A4", fields={"⟨boundary⟩": where,
                                     "⟨each MoE model without a point, with its reason⟩": joined(sorted(causes))})
            else:
                below = sum(row["bytes_below"] for row in issued["misses"])
                both = answer == "active" and below == 3
                append({"active": "A1", "resident": "A2", "mixed": "A3"}[answer],
                       prefix=f"**{ANSWER_HEADINGS[col]}.** ", nested=both,
                       values={"P1-BY-AR-MISSES": slots["P1-BY-AR-MISSES"][boundary]})
                if both:
                    append("AWb", fields={"⟨Boundary⟩": BOUNDARY_NAMES[col]})
            word_ids = {"bytes": "W1", "resident": "W2", "time": "W3", "unresolved": "W4", "neither": "W5"}
            for row in sorted(records["h1"], key=lambda row: row["model"]):
                if row["boundary"] == boundary and row["pass_id"] == "mean" and row["word"] in word_ids:
                    name, word = row["model"], row["word"]
                    values = {"P1-BY-LOGR": slots["P1-BY-LOGR"][boundary][name]} if word == "neither" else {}
                    append(word_ids[word], prefix=f"**{name}, {LOCATIONS[col]}.** ", values=values)
            for p in points:
                if p["role"] != "heldout" or p["pass_status"] != "no_pass":
                    continue
                any_w6 = True
                fields = {"⟨Model⟩": p["model"], "⟨boundary⟩": where}
                if len(p["passes"]) == 1:
                    issued, = p["passes"]
                    cause = ("the withheld rows of that pass were missing (flag `bytes.withheld_missing`)"
                             if issued["status"] == "missing" else f"that pass was refused ({issued['reason']})")
                    alternative = ("⟨that pass was refused (⟨reason⟩) | the withheld rows of that pass were missing "
                                   "(flag `bytes.withheld_missing`)⟩")
                    append("W6d", fields=fields | {alternative: cause})
                    continue
                first, second = p["passes"]
                withheld = [row for row in (first, second) if row["status"] == "missing"]
                if len(withheld) == 2:
                    append("W6a", fields=fields | {"⟨n₁⟩": str(first["withheld_row_count"]),
                                                    "⟨n₂⟩": str(second["withheld_row_count"])})
                elif withheld:
                    i = withheld[0]["pass_id"]
                    other = second if i == 1 else first
                    append("W6c", fields=fields | {"⟨i⟩": str(i), "⟨j⟩": str(other["pass_id"]),
                                                    "⟨reason⟩": other["reason"]})
                else:
                    append("W6b", fields=fields | {"pass 1: ⟨reason⟩": f"pass 1: {first['reason']}",
                                                    "pass 2: ⟨reason⟩": f"pass 2: {second['reason']}"})

        row = next(r for r in records["h2"] if r["boundary"] == boundary and r["analysis"] == "primary")
        decision = row["resident_adds_nothing"]
        alternative = row.get("resident_adds_nothing_offset")
        if row["resident_extended"]["status"] == "computed":
            append("H1" if decision else "H2", values={"P1-BY-H2-BOUNDARY": boundary,
                   "P1-BY-H2-RHO": slots["P1-BY-H2-RHO"][boundary],
                   "P1-BY-H2-RHO-ALT": slots["P1-BY-H2-RHO-ALT"].get(boundary, "")})
            if boundary != "rails" and alternative is not None and alternative != decision:
                wording = {True: "resident adds nothing", False: "the fitted ρ interval lies wholly above zero"}
                append("H3", prefix=f"**{BOUNDARY_NAMES[col]}.** ", values={"P1-BY-H2-REG": wording[decision],
                                                                           "P1-BY-H2-ALT": wording[alternative]})
    if any_w6:
        copies["W6d"].append(f"The registered family size, {records['analysis_record']['H1_checks']} checks per boundary, is unchanged.")
    for row in sorted(records["h2"], key=lambda r: (r["boundary"], r["basis"], r["selection"], r["analysis"])):
        for fit in ("resident_extended", "rest", "tier", "two_term"):
            if row[fit] and row[fit]["status"] == "refused":
                label = ", ".join([fit, row["boundary"], row["basis"], row["selection"], row["analysis"]])
                append("H4", values={"P1-BY-H2-REFUSED": label}, fields={
                    "⟨issued reason: fewer than two residual degrees of freedom, or the analysis error returned for the fit⟩":
                        row[fit]["reason"]})
    if one_pass:
        values = {"P1-BY-ONEPASS": flattened({b: models for b, models in slots["P1-BY-ONEPASS"].items() if models})}
        sensitivity = slots["P1-BY-H2-TWOPASS"]
        if sensitivity:
            absent = one_pass.difference(row["boundary"] for row in sensitivity)
            if absent:
                sensitivity = sorted(sensitivity + [
                    {"boundary": b, "text": f"{b}: no model has two computed passes, so there is no sensitivity line"}
                    for b in absent], key=lambda row: BOUNDARIES.index(row["boundary"]))
                sensitivity = [row.get("text", row) for row in sensitivity]
            append("P1", values=values | {"P1-BY-H2-TWOPASS": flattened(sensitivity)})
        else:
            append("P1b", values=values)
    append("9.B", values={"P1-BY-CONCLUSION": slots["P1-BY-CONCLUSION"]})
    return copies


class RendererBranchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        cls.paper = cls.root / "paper1/paper1.md"
        cls.paper.parent.mkdir()
        (cls.root / "results-fill-registry.md").write_text("")
        cls.original = (PAPER / "paper1.md").read_text()
        marked = marked_manuscript(cls.original)
        cls.paper.write_text(marked)
        cls.index = cls.root / "index.md"
        cls.index.write_text(apply.regenerate(cls.paper, marked))

    def render(self, world, records):
        directory = self.root / world
        directory.mkdir()
        inventory = directory / "analysis-output.sha256"
        entries = []
        for name, record in sorted(records.items()):
            data = json.dumps(record, ensure_ascii=False).encode()
            (directory / f"{name}.json").write_bytes(data)
            entries.append(f"{sha256(data).hexdigest()}  {name}.json\n")
        inventory.write_text("".join(entries))
        bundle, rendered = directory / "bundle", directory / "filled.md"
        stub = fixture_slots()
        release_slots = {name: stub[name] for name in ("P1-BY-LINES", "P1-BY-COMMIT", "P1-BY-TWIN")}
        # Counterfactuals isolate branch selection after admission. The lineage suite exercises
        # the release and independent numerical reader on its pinned synthetic campaigns.
        with (patch.object(fill, "load_bound_release", return_value=({}, {}, {}, b'{"stage":"2"}')),
              patch.object(fill, "release_slots", return_value=release_slots),
              patch.object(fill, "reader_check", return_value={"compared": 1, "equal": 1,
                                                              "differing": 0, "differing_slot_ids": []})):
            status = fill.main(["--fill-index", str(self.index), "--analysis", str(directory),
                                "--expect-analysis-sha256", sha256(inventory.read_bytes()).hexdigest(),
                                "--twin", "unused", "--release-record", "unused",
                                "--expect-release-sha256", "unused", "--predictions", "unused", "--out", str(bundle)])
        self.assertEqual(status, 0)
        stderr = StringIO()
        with redirect_stderr(stderr):
            status = apply.main(["--bundle", str(bundle), "--manuscript", str(self.paper),
                                 "--out-manuscript", str(rendered)])
        return status, stderr.getvalue().strip(), bundle, rendered

    def assert_world(self, world, records):
        status, error, bundle, rendered = self.render(world, records)
        self.assertEqual((status, error), (0, ""))
        filled = rendered.read_text()
        slots = json.loads((bundle / "slots.json").read_text())
        expected = expected_copies(self.original, records, slots)
        for marker in BRANCH_TOKEN.finditer(self.original):
            if marker["end"] or marker["id"] == "6.5.A1b":
                continue
            name = marker["id"]
            with self.subTest(branch=name):
                _, begin, rest = filled.partition(branch_site(name, "start"))
                actual, end, _ = rest.partition(branch_site(name, "end"))
                self.assertTrue(begin and end)
                self.assertEqual(actual, "\n\n".join(expected[name.removeprefix("6.5.")]))
        any_no_pass = any(p["role"] == "heldout" and p["pass_status"] == "no_pass"
                          for p in records["model_estimates"])
        paragraph_end = "Llama-3.3-70B." + ("" if any_no_pass else f" {NO_REAL_MODEL}")
        self.assertIn(paragraph_end + "\n\n<!-- RL-201 §§2.1, 2.3, 3.4.", filled)
        body = re.sub(r"<!--.*?-->", "", filled, flags=re.S)
        self.assertEqual(body.count(NO_REAL_MODEL), 0 if any_no_pass else 1)

    def test_boundary_labels_and_branches_from_renderer_bundle(self):
        # Five answer alternatives rotate across every column, with different neighbors.
        answers = ("active", "both", "resident", "mixed", "missing")
        for i in range(len(answers)):
            with self.subTest(world=i):
                self.assert_world(f"answer-{i}", synthetic_records(
                    tuple(answers[(i + j) % len(answers)] for j in range(3))))
        histories = (("missing", "missing"), ("refused", "refused"), ("missing", "refused"), ("refused", "missing"))
        for i, history in enumerate(histories):
            with self.subTest(history=history):
                self.assert_world(f"passes-{i}", synthetic_records(("missing",) * 3,
                    no_pass=tuple((b, history) for b in BOUNDARIES), missing_moes=1 + i % 3))
        for i, boundary in enumerate(BOUNDARIES):
            with self.subTest(boundary=boundary):
                self.assert_world(f"fit-{i}", synthetic_records(("both", "mixed", "resident"),
                    incomplete=(boundary,), one_pass=boundary, refused=boundary, missing_moe_in_fit=True,
                    flags=(False, True, False), offsets=(False, True)))
        self.assert_world("incomplete-all", synthetic_records(("both",) * 3, incomplete=BOUNDARIES,
            offsets=(False, None)))
        # Two fit-set models without a point at one boundary: F1 must name both, in roster order.
        # Fails if the cause list is truncated to its first entry (delta review N1).
        for boundary in ("rails", "rest"):
            with self.subTest(two_missing_fit=boundary):
                self.assert_world(f"fit-two-{boundary}", synthetic_records(("both", "mixed", "resident"),
                    incomplete=(boundary,), fit_missing=2))
        self.assert_world("both-all-h2-refused", synthetic_records(("both",) * 3, flags=(None,) * 3,
            offsets=(None, None)))
        self.assert_world("incomplete-and-no-pass", synthetic_records(("active",) * 3, incomplete=("rest",),
            no_pass=(("rest", ("refused", "missing")),), offsets=(None, True)))

    def test_nonprimary_pass_histories_do_not_supply_primary_branch_copy(self):
        self.assert_world("nonprimary-disagreement", synthetic_records(
            ("active", "resident", "mixed"), no_pass=(("DC input", ("missing", "refused")),),
            include_other_groups=True))
        self.assert_world("nonprimary-only-no-point", synthetic_records(
            ("active", "resident", "mixed"), include_other_groups=True))

    def test_one_pass_without_a_two_pass_subset(self):
        records = synthetic_records(("active", "resident", "mixed"))
        for point in records["model_estimates"]:
            if fill.group(point) == ("rails", *fill.PRIMARY):
                point.update(pass_status="one_pass", passes=point["passes"][:1])
        self.assert_world("no-two-pass-subset", records)

    def test_p1_mixed_subsets_list_every_boundary_in_order(self):
        records = synthetic_records(("active", "resident", "mixed"), one_pass="DC input")
        for point in records["model_estimates"]:
            if point["boundary"] in ("rails", "rest"):
                point.update(pass_status="one_pass", passes=point["passes"][:1])
        self.assert_world("one-pass-mixed-subsets", records)

    def test_no_point_with_one_collected_pass(self):
        for pass_id, status in ((1, "unavailable"), (1, "missing"), (2, "unavailable")):
            with self.subTest(pass_id=pass_id, status=status):
                records = synthetic_records(("active", "resident", "mixed"),
                                            no_pass=(("rest", ("unavailable", "unavailable")),))
                point = next(p for p in records["model_estimates"] if p["model"] == "Synthetic Branch Model 3"
                             and fill.group(p) == ("rest", *fill.PRIMARY))
                issued = point["passes"][pass_id - 1]
                point["passes"] = [dict(issued, status=status)]
                self.assert_world(f"one-pass-{pass_id}-{status}", records)

    def test_incomplete_fit_requires_model_and_reason_from_checked_records(self):
        for world, boundaries in (("incomplete-rest-fitcomputed", ("rest",)),
                                  ("incomplete-all-fitcomputed", BOUNDARIES)):
            with self.subTest(world=world):
                status, error, _, rendered = self.render(world, synthetic_records(
                    ("active",) * 3, incomplete=boundaries, fit_computed=True))
                self.assertEqual(status, 1)
                self.assertEqual(error, f"Cannot fill branch 6.5.F1 for {boundaries[0]}: unavailable.json records "
                    "'H1 requires complete fit cells', but model_estimates.json has no "
                    "non-computed primary fit-set point to supply the model and reason.")
                self.assertFalse(rendered.exists())
                self.assertFalse(rendered.with_suffix(".md.apply.json").exists())


def compact_world(answer, absent=False, incomplete=False):
    models, points, h1 = [], [], []
    twin = {"roster": {}, "manifest": {}, "h1": {}}
    checked = {}
    unavailable = []
    for i in range(10):
        name = f"Synthetic Model {10 - i}"
        model = {"model": name, "role": "fit" if i < 3 else "heldout", "moe": i >= 7,
                 "experts_per_tok": 2, "num_experts": 12,
                 "b_GB": f"{i + 1}.23224384", "R_GB": f"{i + 1}.501234560"}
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
    def test_each_compact_word_uses_its_boundary(self):
        models, analysis, checked, slots, twin = compact_world("mixed")
        name = models[3]["model"]
        for boundary, twin_key, word in (("rails", "rails", "time"), ("DC input", "dc_input", "unresolved"),
                                         ("rest", "rest", "neither")):
            checked[boundary, name, "pass mean"]["word"] = fill.Cell(word)
            twin["h1"][twin_key]["passes_mean"]["models"][name.lower()]["word"] = word
        _, trace, report = compact.render(models, analysis, checked, slots, json.dumps(twin))
        row = trace["rows"][3]
        self.assertEqual([row[b]["text"] for b in BOUNDARIES], ["time", "unresolved", "neither"])
        self.assertEqual(report["differing_cells"], [])

    def test_registered_worlds_source_trace_and_roster_order(self):
        for answer in ("active", "resident", "mixed", "missing"):
            with self.subTest(answer=answer):
                models, analysis, checked, slots, twin = compact_world(answer, absent=answer == "missing")
                markdown, trace, report = compact.render(models, analysis, checked, slots, json.dumps(twin))
                self.assertEqual(report["differing"], 0)
                self.assertEqual(report["compared"], 88)
                self.assertEqual([r["model"]["text"] for r in trace["rows"][:-1]], [m["model"] for m in models])
                self.assertIn("| Synthetic Model 10 | fit |  | 1.23224384 | 1.501234560 |  |  |  |", markdown)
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
        twin["manifest"][name]["b_GB"] = "1.232243840"
        twin["manifest"][name]["R_GB"] = "1.50123456"
        markdown, _, report = compact.render(models, analysis, checked, slots, json.dumps(twin))
        self.assertIn("H1 requires complete fit cells", markdown)
        self.assertEqual(report["differing_cells"], [(0, "b (GB)"), (0, "R (GB)")])


if __name__ == "__main__":
    unittest.main()
