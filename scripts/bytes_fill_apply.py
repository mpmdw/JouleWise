#!/usr/bin/env python3
"""Apply a checked BYTES bundle to a new Paper 1 manuscript and write an audit report."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from docs.paper.paper1 import build_fill_index as index
from scripts import bytes_fill as fill


BRANCH = re.compile(r"\*\*\[(END )?BRANCH ([\w.]+)(?: — [^\]]+)?\]\*\*")
INDEX_ROW = re.compile(r"^\| `([^`]+)` \| .* \| ([^|]+) \|$", re.M)
TWIN_PIN = "`⟨sha⟩…`"
SINGLE_PASS_ALTERNATIVE = ("⟨that pass was refused (⟨reason⟩) | the withheld rows of that pass were missing "
                           "(flag `bytes.withheld_missing`)⟩")
WORDS = dict(zip(("W1", "W2", "W3", "W4", "W5"), ("bytes", "resident", "time", "unresolved", "neither")))
ANSWERS = {"A1": "active", "A2": "resident", "A3": "mixed", "A4": "missing"}
# Section 6.5's Active or resident paragraph and the AWb boundary labels.
ANSWER_LABELS = {"rails": "At the rails", "DC input": "At the DC input", "rest": "For the rest"}
BOUNDARY_LABELS = {"rails": "Rails", "DC input": "DC input", "rest": "Rest"}
H1_WORDS_END = re.compile(r"(?<=Llama-3\.3-70B\.)(?=(?:\r\n|\n|\r){2}<!-- RL-201 §§2\.1, 2\.3, 3\.4\.)")
FIGURES = {
    "s1": ("fig-s1-h1-rest.pdf", "Figure S1. Held-out energy at the rest boundary."),
    "s2": ("fig-c-log-ratios.pdf", "Figure S2. H1 log ratios of the held-out models."),
}


class Refusal(ValueError):
    """A safe-to-print, result-free refusal."""


@dataclass
class Branch:
    name: str
    start: int
    body_start: int
    body_end: int = 0
    end: int = 0
    children: list[Branch] = field(default_factory=list)


@dataclass
class Selection:
    values: dict = field(default_factory=dict)
    prefix: str = ""
    both: bool = False


def parse_branches(text):
    root = Branch("", 0, 0, len(text), len(text))
    stack = [root]
    seen = set()
    for token in BRANCH.finditer(text):
        close, name = token.groups()
        if close:
            if stack[-1].name != name:
                raise Refusal(f"The manuscript has an unpaired end marker for branch {name}.")
            branch = stack.pop()
            branch.body_end, branch.end = token.span()
        else:
            if name in seen:
                raise Refusal(f"The manuscript repeats branch {name}.")
            seen.add(name)
            branch = Branch(name, *token.span())
            stack[-1].children.append(branch)
            stack.append(branch)
    if len(stack) != 1:
        raise Refusal(f"The manuscript has an unpaired start marker for branch {stack[-1].name}.")
    return root


def branch_inputs(analysis, table9, misses, notes):
    """Save the branch predicates and substitutions admitted by the renderer."""
    groups = {}
    for boundary in fill.BOUNDARIES:
        points = {fill.model_label(r["model"]): r for r in analysis["model_estimates"]
                  if fill.group(r) == (boundary, *fill.PRIMARY)}
        answer = next(r["answer"] for r in analysis["moe"] if fill.group(r) == (boundary, *fill.PRIMARY))
        moes = [name for name, p in points.items() if p["moe"]]
        groups[boundary] = {
            "answer": answer,
            "incomplete": boundary in fill.incomplete_h1(analysis),
            "both": len(moes) == 3 and all(
                (cell := misses.get((boundary, name), {}).get("bytes")) is not None and cell.value == "below"
                for name in moes),
            "missing_moe": sorted(f"{name} ({points[name]['reason']})" for name in moes
                                  if points[name]["status"] != "computed"),
            "missing_fit": [f"{name}: {p['reason']}" for name, p in points.items()
                            if p["role"] == "fit" and p["status"] != "computed"],
            "words": {name: row["word"].value for (b, name, line), row in sorted(table9.items())
                      if b == boundary and line == "pass mean" and "word" in row},
            "no_pass": {name: [{key: ppass[key] for key in
                                ("pass_id", "status", "reason", "withheld_row_count") if key in ppass}
                               for ppass in p["passes"]] for name, p in points.items()
                        if p["role"] == "heldout" and p["pass_status"] == "no_pass"},
        }
    suffixes = ("checks per boundary, is unchanged.", "applied to no real model.")
    return {"boundaries": groups, "any_missing": any(
                (cell := row.get("word")) is not None and cell.value == "missing" for row in table9.values()),
            "family_note": next((note for note in notes.split("\n\n") if note.endswith(suffixes)), "")}


def binding(out, index_bytes, context):
    artifacts = ("slots.json", "reader-check.json", "fill-index.md")
    (out / "fill-index.md").write_bytes(index_bytes)
    fill.write_json(out / "branch-inputs.json", context)
    fill.write_json(out / "apply-ready.json", {
        "schema": 1, "sha256": {name: fill.digest(out / name) for name in (*artifacts, "branch-inputs.json")},
    })


def bundle_inputs(bundle):
    try:
        reader = fill.load_json(bundle / "reader-check.json")
        if (any(type(reader[key]) is not int for key in ("compared", "equal", "differing"))
                or reader["compared"] <= 0 or reader["equal"] != reader["compared"] or reader["differing"] != 0
                or reader["differing_slot_ids"] != []):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise Refusal("The bundle lacks a passing reader check.") from None
    try:
        ready = fill.load_json(bundle / "apply-ready.json")
        names = ("slots.json", "reader-check.json", "fill-index.md", "branch-inputs.json")
        records = {name: fill.read_file(bundle / name) for name in names}
        if ready["schema"] != 1 or ready["sha256"] != {
            name: sha256(raw).hexdigest() for name, raw in records.items()
        }:
            raise ValueError
        return (json.loads(records["slots.json"]), records["fill-index.md"].decode(),
                json.loads(records["branch-inputs.json"]))
    except (OSError, ValueError, KeyError, TypeError):
        raise Refusal("The bundle's apply records do not match their digests.") from None


def regenerate(manuscript, text):
    root = manuscript.parent.resolve()
    names = index.input_names(p.relative_to(root).as_posix() for p in root.rglob("*.md"))
    documents = {"paper1.md": text}
    for name in names[1:]:
        path = root / name
        if path.resolve() != path:
            raise Refusal("A manuscript index input is a symbolic link.")
        documents[name] = fill.read_file(path).decode().replace("\r\n", "\n").replace("\r", "\n")
    registry = fill.read_file(root.parent / index.REGISTRY.name).decode()
    return index.render_index(documents, registry)[0]


def verify_index(manuscript, text, pinned, slots):
    matches = list(index.markers(text))
    rows = dict(INDEX_ROW.findall(pinned))
    counts = Counter(match[1].strip() for match in matches)
    if unknown := counts.keys() - rows.keys():
        raise Refusal(f"The manuscript has an unknown fill marker: {', '.join(sorted(unknown))}.")
    for name in slots.keys() | fill.LEAD_FILLED:
        if not counts[name]:
            raise Refusal(f"Bundle slot {name} has no manuscript marker.")
        where = rows.get(name, "")
        if counts[name] > len(re.findall(r":\d+(?=,| |$)", where)) + sum(
            int(n) for n in re.findall(r"\(\+(\d+)\)", where)
        ):
            raise Refusal(f"Bundle slot {name} exceeds its indexed marker count.")
    # The generator reads Markdown in universal-newline mode. Apply edits to
    # the original text so even a CRLF manuscript retains its untouched bytes.
    if regenerate(manuscript, text.replace("\r\n", "\n").replace("\r", "\n")) != pinned:
        raise Refusal("The bundle's fill index differs from the regenerated manuscript index.")
    return counts


def listing(value):
    if isinstance(value, dict):
        return "; ".join(f"{name}: {listing(item)}" for name, item in value.items())
    if isinstance(value, list):
        return "; ".join(map(listing, value))
    return str(value)


def missing_passes(point):
    where = point["where"]
    passes = {p["pass_id"]: p for p in point["passes"]}
    missing = [i for i, p in sorted(passes.items()) if p["status"] == "missing"]
    values = {"Model": point["model"], "boundary": where}
    if len(passes) == 1:
        issued, = passes.values()
        if issued["status"] in ("missing", "unavailable"):
            cause = ("the withheld rows of that pass were missing (flag `bytes.withheld_missing`)"
                     if issued["status"] == "missing" else f"that pass was refused ({issued['reason']})")
            return "W6d", Selection(values | {SINGLE_PASS_ALTERNATIVE: cause})
    if len(passes) != 2:
        raise Refusal(f"Unruled no-point pass history for {point['model']} at {where} (branch 6.5.W6).")
    if len(missing) == 2:
        a, b = missing
        return "W6a", Selection(values | {"n₁": str(passes[a]["withheld_row_count"]),
                                           "n₂": str(passes[b]["withheld_row_count"])})
    if not missing:
        reasons = [p.get("reason") or p["status"] for _, p in sorted(passes.items())]
        return "W6b", Selection(values | {"pass 1: ⟨reason⟩": "pass 1: " + reasons[0],
                                          "pass 2: ⟨reason⟩": "pass 2: " + reasons[1]})
    i = missing[0]
    j, = passes.keys() - {i}
    return "W6c", Selection(values | {"i": str(i), "j": str(j),
                                       "reason": passes[j].get("reason") or passes[j]["status"]})


def selections(slots, context):
    rules = {name: [] for name in ("T9", *WORDS, "W6a", "W6b", "W6c", "W6d", *ANSWERS,
                                    "A1b", "AWb", "F1", "H1", "H2", "H3", "H4", "P1", "P1b")}
    if context["any_missing"]:
        rules["T9"].append(Selection())
    for boundary in fill.BOUNDARIES:
        group = context["boundaries"][boundary]
        where = fill.no_answer_location(boundary).removeprefix("at ")
        if group["incomplete"]:
            if not group["missing_fit"]:
                raise Refusal(f"Cannot fill branch 6.5.F1 for {boundary}: unavailable.json records "
                              "'H1 requires complete fit cells', but model_estimates.json has no "
                              "non-computed primary fit-set point to supply the model and reason.")
            rules["F1"].append(Selection({"boundary": where,
                "fit-set model and the record's reason": fill.english_list(group["missing_fit"])}))
        else:
            for branch, answer in ANSWERS.items():
                if group["answer"] != answer:
                    continue
                if branch == "A4":
                    if not group["missing_moe"]:
                        raise Refusal(f"Cannot fill branch 6.5.A4 for {boundary}: moe.json says 'missing', "
                                      "but all three primary MoE models have a point.")
                    rules[branch].append(Selection({"boundary": where,
                        "each MoE model without a point, with its reason": fill.english_list(group["missing_moe"])}))
                else:
                    rules[branch].append(Selection({"P1-BY-AR-MISSES": slots["P1-BY-AR-MISSES"][boundary]},
                                                   f"**{ANSWER_LABELS[boundary]}.** ", group["both"]))
                    if branch == "A1" and group["both"]:
                        rules["AWb"].append(Selection({"Boundary": BOUNDARY_LABELS[boundary]}))
            for name, word in group["words"].items():
                for branch, label_word in WORDS.items():
                    if word == label_word:
                        values = ({"P1-BY-LOGR": slots["P1-BY-LOGR"][boundary][name]} if branch == "W5" else {})
                        rules[branch].append(Selection(values, f"**{name}, {fill.no_answer_location(boundary)}.** "))
            for name, passes in group["no_pass"].items():
                branch, selected = missing_passes({"model": name, "where": where, "passes": passes})
                rules[branch].append(selected)

        rho = slots["P1-BY-H2-RHO"].get(boundary)
        for branch, flag in (("H1", True), ("H2", False)):
            if rho and boundary in slots["P1-BY-H2-BOUNDARY"][fill.fit_words(flag)]:
                rules[branch].append(Selection({"P1-BY-H2-BOUNDARY": boundary, "P1-BY-H2-RHO": rho,
                    "P1-BY-H2-RHO-ALT": slots["P1-BY-H2-RHO-ALT"].get(boundary, "")}))
        regular = slots["P1-BY-H2-REG"].get(boundary)
        alternate = slots["P1-BY-H2-ALT"].get(boundary)
        if boundary != "rails" and rho and regular and alternate and regular != alternate and alternate != "unavailable":
            rules["H3"].append(Selection({"P1-BY-H2-REG": regular, "P1-BY-H2-ALT": alternate},
                                         f"**{BOUNDARY_LABELS[boundary]}.** "))
    # The nested clause inherits the boundary of its selected A1 copy.
    for record in slots["P1-BY-H2-REFUSED"]:
        fit = ", ".join(record[key] for key in ("fit", "boundary", "basis", "selection", "analysis"))
        rules["H4"].append(Selection({"P1-BY-H2-REFUSED": fit,
            "issued reason: fewer than two residual degrees of freedom, or the analysis error returned for the fit":
            record["reason"]}))
    if one := {b: rows for b, rows in slots["P1-BY-ONEPASS"].items() if rows}:
        values = {"P1-BY-ONEPASS": listing(one)}
        if sensitivity := slots["P1-BY-H2-TWOPASS"]:
            by_boundary = {b: [row for row in sensitivity if row["boundary"] == b] for b in fill.BOUNDARIES}
            if any(not by_boundary[b] for b in one):
                sensitivity = []
                for boundary, rows in by_boundary.items():
                    sensitivity.extend(rows)
                    if boundary in one and not rows:
                        sensitivity.append(f"{boundary}: no model has two computed passes, so there is no sensitivity line")
            rules["P1"].append(Selection(values | {"P1-BY-H2-TWOPASS": listing(sensitivity)}))
        else:
            rules["P1b"].append(Selection(values))
    return {"9.B": [Selection()], **{"6.5." + name: specs for name, specs in rules.items()}}


def checked_lead_inputs(args, groups):
    payloads = {}

    def checked(path, expected, marker):
        raw = fill.read_file(Path(path))
        if sha256(raw).hexdigest() != expected:
            raise Refusal(f"Lead input for {marker} does not match its supplied digest.")
        return raw

    if args.x5:
        record = json.loads(checked(*args.x5, "P1-BY-X5-AR-rails, P1-BY-X5-AR-dc, P1-BY-X5-AR-rest"))
        header = {"analysis": "x5-packwide", "selection": "primary", "basis": "gross primary",
                  "table": "Table [P1-PACKWIDE]"}
        for field, value in header.items():
            if record.get(field) != value:
                raise Refusal(f"The X5 input requires {field} to equal {value!r}.")
        rows = record["boundaries"]
        answers = {row["boundary"]: row["answer"] for row in rows}
        if len(rows) != len(answers) or answers.keys() != fill.BOUNDARIES.keys():
            raise Refusal("Lead slots P1-BY-X5-AR-rails, P1-BY-X5-AR-dc and P1-BY-X5-AR-rest require one answer per boundary.")
        for boundary, short in fill.BOUNDARIES.items():
            labels = answers[boundary]
            registered, answer = labels.get("registered"), labels["packwide"]
            if answer not in ("active", "resident", "mixed", "missing", "no answer"):
                raise Refusal(f"Lead slot P1-BY-X5-AR-{short} has an unknown answer label.")
            checked_answer = groups[boundary]["answer"]
            if registered != checked_answer:
                raise Refusal(f"The X5 registered answer at {boundary} is {registered!r}. "
                              f"The checked branch input says {checked_answer!r}.")
            # The pack-wide divisor only widens intervals; MoE point availability is unchanged.
            no_answer = answer in ("missing", "no answer")
            if (registered == "missing") != no_answer:
                raise Refusal(f"The X5 input at {boundary} changes answer availability "
                              f"(registered {registered!r}, pack-wide {answer!r}).")
            payloads[f"P1-BY-X5-AR-{short}"] = "no answer" if no_answer else f"`{answer}`"
    for key, (basename, alt) in FIGURES.items():
        supplied = getattr(args, f"figure_{key}")
        if not supplied:
            continue
        image, image_sha, caption_sha = supplied
        marker = f"P1-BY-FIG-{key.upper()}"
        path = Path(image)
        if path.name != basename:
            raise Refusal(f"Lead figure {marker} has the wrong registered filename.")
        if not checked(path, image_sha, marker) or not checked(path.with_suffix(".caption.md"), caption_sha, marker).decode().strip():
            raise Refusal(f"Lead figure {marker} or its caption is empty.")
        dest = os.path.relpath(path.resolve(), args.out_manuscript.resolve().parent)
        if any(ch in dest for ch in "\n\r<>"):
            raise Refusal(f"Lead figure {marker} has a path that cannot be rendered as Markdown.")
        payloads[marker] = f"![{alt}](<{dest}>)" if " " in dest else f"![{alt}]({dest})"
    return payloads


def splice(text, edits, start=0, end=None):
    """Build from source slices in the manuscript's original coordinates."""
    end = len(text) if end is None else end
    parts = []
    cursor = start
    for lo, hi, replacement in sorted(edits):
        if not cursor <= lo <= hi <= end:
            raise Refusal("The manuscript edits overlap.")
        parts.extend((text[cursor:lo], replacement))
        cursor = hi
    parts.append(text[cursor:end])
    return "".join(parts)


def verify_preservation(original, result, h1_note=""):
    """Recover protected spans from the original without using the splice edits."""
    branches = [(branch.start, branch.end) for branch in parse_branches(original).children]
    markers = (match.span() for pattern in (index.PAT, re.compile(re.escape(TWIN_PIN)))
               for match in pattern.finditer(original))
    cuts = branches + [(lo, hi) for lo, hi in markers if not any(a <= lo < b for a, b in branches)]

    # The manuscript explicitly appends this checked clause to otherwise static prose.
    # Require it at the authored seam as part of the same protected segment.
    note_at = h1_words_end(original) if h1_note else None
    segments = []
    cursor = 0
    for lo, hi in [*sorted(cuts), (len(original), len(original))]:
        static = original[cursor:lo]
        if note_at is not None and cursor <= note_at <= lo:
            offset = note_at - cursor
            static = static[:offset] + " " + h1_note + static[offset:]
        segments.append(static.encode())
        cursor = hi
    output = result.encode()
    error = "The manuscript failed the byte-preservation check."
    if not cuts:
        if output != segments[0]:
            raise Refusal(error)
        return
    first, *middle, last = segments
    end = len(output) - len(last)
    cursor = len(first)
    if not output.startswith(first) or not output.endswith(last) or cursor > end:
        raise Refusal(error)
    for static in middle:
        pos = output.find(static, cursor, end)
        if pos == -1:
            raise Refusal(error)
        cursor = pos + len(static)


def h1_words_end(text):
    ends = list(H1_WORDS_END.finditer(text))
    if len(ends) != 1:
        raise Refusal("The manuscript lacks a unique end to the H1 words paragraph for the checked BY-LABEL-1 clause.")
    return ends[0].start()


def manuscript_payloads(slots, legacy_pin):
    plain = {}
    for name, value in slots.items():
        if name in fill.TABLE_IDS:
            # The manuscript already supplies the ruled captions. The checked
            # payload here is the verbatim row-and-header suffix of the slot.
            plain[name] = "\n\n" + value[value.index("\n| ") + 1:]
        elif name == "P1-BY-TWIN":
            counts = [f"{phase}, {stage}: {r['compared']} fields compared, {r['under_bar']} differences under "
                      f"the bar and {r['above_bar']} above the bar."
                      for phase, stages in value["comparison attempts"].items() for stage, r in stages.items()]
            plain[name] = " ".join(counts) + ("" if legacy_pin else "\n\n" + value["deviation"])
        elif name in ("P1-BY-FITRANGE", "P1-BY-LINES", "P1-BY-COMMIT"):
            plain[name] = "\n\n" + "\n".join(f"- **{key}.** {listing(row)}" for key, row in value.items()) + "\n"
        elif isinstance(value, str) and not value.startswith("HOLD "):
            plain[name] = value
    return plain


def render_manuscript(text, slots, lead, context):
    rules = selections(slots, context)
    root = parse_branches(text)
    legacy_pin = list(re.finditer(re.escape(TWIN_PIN), text))
    if len(legacy_pin) > 1:
        raise Refusal("The manuscript repeats the corrected comparer marker for P1-BY-TWIN.")
    payloads = manuscript_payloads(slots, bool(legacy_pin)) | lead
    applied = Counter()
    family_note = context["family_note"]
    h1_note = family_note if family_note.endswith("applied to no real model.") else ""

    def resolve(branch, parent=None):
        if branch.name == "6.5.A1b":
            if parent is None:
                raise Refusal("Branch 6.5.A1b lacks its parent 6.5.A1.")
            specs = [Selection()] if parent.both else []
        elif branch.name in rules:
            specs = rules[branch.name]
        else:
            raise Refusal(f"The manuscript has an unknown branch marker: {branch.name}.")
        copies = []
        for selected in specs:
            copies.append(selected.prefix + within(branch, selected))
        if branch.name == "6.5.W6d" and family_note and not h1_note:
            copies.append(family_note)
        return "\n\n".join(copies)

    def within(branch, selected=None):
        # Work in the original coordinates at each tree level. A parent edit
        # cannot consume text outside its own delimiters.
        children = branch.children
        start, end = branch.body_start, branch.body_end
        if selected is not None:
            # A single space or line ending separates each wrapper from its
            # body. All additional whitespace belongs to the selected text.
            for separator in ("\r\n", " ", "\n", "\t", "\r"):
                if text.startswith(separator, start, end):
                    start += len(separator)
                    break
            for separator in ("\r\n", " ", "\n", "\t", "\r"):
                if text.endswith(separator, start, end):
                    end -= len(separator)
                    break
        edits = [(child.start, child.end, resolve(child, selected)) for child in children]
        spans = [(child.start, child.end) for child in children]
        fragments = [(a, b) for a, b in zip(
            [start, *(hi for _, hi in spans)], [*(lo for lo, _ in spans), end]) if a < b]
        values = selected.values if selected else {}
        for fragment_start, fragment_end in fragments:
            for match in index.PAT.finditer(text, fragment_start, fragment_end):
                name = match[1].strip()
                if name in slots or name in lead:
                    if name in values or name in payloads:
                        edits.append((*match.span(), values.get(name, payloads.get(name))))
                        applied[name] += 1
                    elif not (isinstance(slots[name], str) and slots[name].startswith("HOLD ")):
                        raise Refusal(f"Structured fill marker {name} is outside its branch context.")
            for key, value in values.items():
                if key.startswith("P1-"):
                    continue
                token = key if "⟨" in key else f"⟨{key}⟩"
                pattern = re.compile(r"\s+".join(map(re.escape, token.split())))
                edits.extend((*match.span(), value) for match in pattern.finditer(text, fragment_start, fragment_end))
        if branch is root and legacy_pin:
            digest, = re.findall(r"`([0-9a-f]{8}…)`", slots["P1-BY-TWIN"]["deviation"])
            edits.append((*legacy_pin[0].span(), f"`{digest}`"))
        if branch is root and h1_note:
            at = h1_words_end(text)
            edits.append((at, at, " " + h1_note))
        rendered = splice(text, edits, start, end)
        if selected is not None and "⟨" in rendered:
            raise Refusal(f"Branch {branch.name} has an unresolved placeholder.")
        return rendered

    # Census the input tree separately. Repeated selected copies do not change
    # the structural count, and a nested branch counts even when its parent drops.
    def count(branch):
        total = 0
        for child in branch.children:
            if child.name == "6.5.A1b":
                if branch.name != "6.5.A1":
                    raise Refusal("Branch 6.5.A1b lacks its parent 6.5.A1.")
            elif child.name not in rules:
                raise Refusal(f"The manuscript has an unknown branch marker: {child.name}.")
            total += 1 + count(child)
        return total

    branch_count = count(root)
    result = within(root)
    verify_preservation(text, result, h1_note)
    if marker := BRANCH.search(result):
        raise Refusal(f"A marker for branch {marker[2]} survived manuscript application.")
    pending = Counter(m[1].strip() for m in index.markers(result))
    surviving = (pending.keys() & (slots.keys() | lead.keys())) - {
        name for name, value in slots.items() if isinstance(value, str) and value.startswith("HOLD ")
    }
    if surviving:
        raise Refusal(f"Checked fill markers survived manuscript application: {', '.join(sorted(surviving))}.")
    report = {
        "slots_applied": dict(sorted(applied.items())),
        "slots_held": sorted(name for name in pending if name in slots),
        "slots_lead_owned": sorted(pending.keys() & fill.LEAD_FILLED),
        "slots_in_unselected_branches": sorted(slots.keys() - applied.keys() - pending.keys()),
        "branch_blocks_resolved": branch_count,
    }
    return result, report


def apply_bundle(bundle, args):
    manuscript = args.manuscript
    destination = args.out_manuscript
    report_path = destination.with_suffix(destination.suffix + ".apply.json")
    if destination.resolve() == manuscript.resolve() or os.path.lexists(destination) or os.path.lexists(report_path):
        raise Refusal("The manuscript and apply report need new output paths.")
    slots, pinned, context = bundle_inputs(bundle)
    original = fill.read_file(manuscript).decode()
    verify_index(manuscript, original, pinned, slots)
    filled, report = render_manuscript(original, slots, checked_lead_inputs(args, context["boundaries"]), context)
    # Exclusive creates also guard against an output appearing after validation.
    created = []
    try:
        with destination.open("xb") as stream:
            created.append(destination)
            stream.write(filled.encode())
        with report_path.open("x", encoding="utf-8") as stream:
            created.append(report_path)
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write("\n")
    except OSError:
        for path in created:
            path.unlink()
        raise


def manuscript_arguments(parser, *, required=False):
    parser.add_argument("--manuscript", type=Path, required=required, help="input paper beside its supplements and variants")
    parser.add_argument("--out-manuscript", type=Path, required=required, help="new filled Markdown path")
    parser.add_argument("--x5", nargs=2, metavar=("JSON", "SHA256"), help="digest-pinned x5-packwide JSON")
    for key in FIGURES:
        parser.add_argument(f"--figure-{key}", nargs=3, metavar=("IMAGE", "IMAGE_SHA256", "CAPTION_SHA256"),
                            help="digest-pinned PDF and its sibling .caption.md")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True, help="renderer output directory")
    manuscript_arguments(parser, required=True)
    args = parser.parse_args(argv)
    try:
        apply_bundle(args.bundle, args)
    except Refusal as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("The manuscript or its checked inputs could not be applied.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
