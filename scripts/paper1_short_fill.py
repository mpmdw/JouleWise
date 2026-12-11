#!/usr/bin/env python3
"""Fill the masked Paper 1 short manuscript from a checked BYTES renderer bundle."""
from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys


BOUNDARIES = ("rails", "DC input", "rest")
COLUMNS = ("model", "role", "routed experts", "b (GB)", "R (GB)", *BOUNDARIES)
ANSWER_ROW = "Active or resident"
REST_KEY = f"CT[{ANSWER_ROW}][rest]"
FIT_ANSWER = "no answer (H1 requires complete fit cells)"
MISSING_ANSWERS = {f"no answer ({n} of the three MoE models had a point)" for n in range(3)}
ANSWER_CLASSES = {"active": "A", "resident": "R", "mixed": "M", "missing": "N"}
LEAD_KEYS = {"N1-FORM", "P1-AVAIL"}
TABLE_HEADER = "| Model | Role | Experts used per token |"
TABLE_LABELS = {
    "Qwen3-14B, 4-bit": "Qwen3-14B",
    "Qwen3-32B, 4-bit": "Qwen3-32B",
    "Llama-3.3-70B-Instruct†, 4-bit": "Llama-3.3-70B†",
    "Qwen3-8B, 8-bit": "Qwen3-8B-8bit",
    "Qwen3-30B-A3B, 4-bit": "Qwen3-30B-A3B",
    "Qwen3-Next-80B-A3B-Instruct, 4-bit": "Qwen3-Next-80B-A3B",
    "Qwen3.5-122B-A10B, 4-bit": "Qwen3.5-122B-A10B",
    "**MoE answer**": ANSWER_ROW,
}
TEMPLATES = Path(__file__).resolve().parents[1] / "docs/paper/paper1/short_fill_templates.tsv"
COPY = re.compile(r"\{\{COPY: ([^|{}\r\n]+?) *\\?\| ([^{}\r\n]+)\}\}")
PICK = re.compile(r"\{\{PICK: ([^{}\r\n]+)\}\}(.*?)\{\{END\}\}", re.S)


class Refusal(ValueError):
    """A result-free refusal suitable for stderr."""


def cell_key(model, boundary):
    return f"CT[{model}][{boundary}]"


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Refusal("A JSON input has a duplicate key.")
    return result


def json_record(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def read_branch_inputs(bundle):
    # These are the same checked branch predicates consumed by bytes_fill_apply.
    ready = json_record((bundle / "apply-ready.json").read_bytes())
    if type(ready["schema"]) is not int or ready["schema"] != 1:
        raise Refusal("The apply-ready record has an unknown schema.")
    records = {}
    for name in ("branch-inputs.json", "reader-check.json"):
        raw = (bundle / name).read_bytes()
        if ready["sha256"][name] != sha256(raw).hexdigest():
            raise Refusal("A checked apply record differs from its bundle digest.")
        records[name] = json_record(raw)
    reader = records["reader-check.json"]
    if (any(type(reader[key]) is not int for key in ("compared", "equal", "differing"))
            or reader["compared"] == 0 or reader["compared"] != abs(reader["compared"])
            or reader["compared"] != reader["equal"] or reader["differing"] != 0
            or reader["differing_slot_ids"] != []):
        raise Refusal("The bundle lacks a passing reader check.")
    return records["branch-inputs.json"]["boundaries"]


def markdown_cell(value):
    # Same escaping as bytes_fill.markdown_row, checked against the emitted Markdown.
    return value.replace("|", "\\|").replace("\n", "<br>")


def read_compact(bundle):
    trace = json_record((bundle / "compact-table.json").read_bytes())
    check = json_record((bundle / "compact-reader-check.json").read_bytes())
    if trace["columns"] != list(COLUMNS):
        raise Refusal("The compact table columns differ from the checked schema.")
    rows = trace["rows"]
    if (type(check["compared"]) is not int or check["compared"] != len(rows) * len(COLUMNS)
            or type(check["differing"]) is not int or check["differing"] != 0
            or check["differing_cells"] != []):
        raise Refusal("The bundle lacks a passing compact-table reader check.")
    lines = [COLUMNS, ("---",) * len(COLUMNS)]
    cells = {}
    models = set()
    for row in rows:
        if row.keys() != set(COLUMNS):
            raise Refusal("A compact-table row has missing or extra columns.")
        values = tuple(row[column]["text"] for column in COLUMNS)
        model, role = values[:2]
        if model in models:
            raise Refusal("The compact table repeats a model or answer row.")
        models.add(model)
        lines.append(values)
        if role == "heldout" or model == ANSWER_ROW:
            cells.update({cell_key(model, b): row[b]["text"] for b in BOUNDARIES})
        elif role != "fit":
            raise Refusal("The compact table has an unknown row role.")
    rendered = "".join("| " + " | ".join(map(markdown_cell, line)) + " |\n" for line in lines)
    if rendered.encode() != (bundle / "compact-table.md").read_bytes():
        raise Refusal("Compact-table JSON and Markdown differ.")
    return cells


def boundary_states(groups, cells):
    if groups.keys() != set(BOUNDARIES):
        raise Refusal("The branch inputs have missing or extra boundaries.")
    states = {}
    for boundary in BOUNDARIES:
        group = groups[boundary]
        answer, both, incomplete = (group[k] for k in ("answer", "both", "incomplete"))
        if answer not in ANSWER_CLASSES or type(both) is not bool or type(incomplete) is not bool:
            raise Refusal("A branch input has an unsupported answer or condition.")
        if incomplete and not group["missing_fit"]:
            raise Refusal("An incomplete-fit branch lacks the full report's fit-cell reason.")
        # F1 supersedes the answer branch, and A1b is nested inside A1.
        answer_class = "N" if incomplete else ANSWER_CLASSES[answer]
        a1b = answer_class == "A" and both
        possible = {FIT_ANSWER} if incomplete else MISSING_ANSWERS if answer == "missing" else {answer}
        if cells[cell_key(ANSWER_ROW, boundary)] not in possible:
            raise Refusal("The compact answer cell disagrees with the checked branch input.")
        states[boundary] = (answer_class, a1b)
    return states


def read_templates(path):
    lines = path.read_bytes().decode().splitlines()
    if not lines or lines[0] != "kind\tkey\ttext":
        raise Refusal("The sentence template header is invalid.")
    templates = {}
    for line in lines[1:]:
        kind, key, sentence = line.split("\t")
        pair = kind, key
        if pair in templates or not sentence or sentence != sentence.strip() or sentence.endswith("."):
            raise Refusal("A sentence template is duplicated, blank, or has invalid punctuation.")
        templates[pair] = sentence

    expected = ({("headline", "".join(pair)) for pair in product(ANSWER_CLASSES.values(), repeat=2)}
                | {("suffix", key) for key in ("rails", "DC input", "rails,DC input")})
    if expected - templates.keys():
        raise Refusal("A reachable headline or suffix has no template row.")
    if templates.keys() - expected:
        raise Refusal("A template row is unreachable.")
    return templates


def headline(states, templates):
    pair = "".join(states[boundary][0] for boundary in BOUNDARIES[:2])
    suffix = ",".join(boundary for boundary in BOUNDARIES[:2] if states[boundary][1])
    base = templates["headline", pair]
    return base + (templates["suffix", suffix] if suffix else "") + "."


def remainder_rule(arm):
    if "{{" in COPY.sub("", arm):
        raise Refusal("A remainder alternative contains a malformed marker.")
    markers = list(COPY.finditer(arm))
    if not markers and arm.strip():
        return "both"
    if len(markers) == 1 and markers[0][1].strip() == REST_KEY:
        hint = markers[0][2].strip()
        if hint in ("answer word", "no-answer cell"):
            return hint
    raise Refusal("A remainder alternative has an unknown selector.")


def pick_remainder(block, state, value):
    if block[1] != "S7-REMAINDER":
        raise Refusal("The manuscript has an unknown PICK block.")
    answer_class, both = state
    rule = "no-answer cell" if answer_class == "N" else "both" if both else "answer word"
    arms = block[2].split("{{OR}}")
    rules = [remainder_rule(arm) for arm in arms]
    selected = [arm for arm, alternative in zip(arms, rules, strict=True) if alternative == rule]
    if len(selected) != 1 or set(rules) != {"answer word", "both", "no-answer cell"} or len(rules) != 3:
        raise Refusal("The remainder PICK must select exactly one of three exclusive alternatives.")
    copy = f"`{value}`" if rule == "answer word" else value
    return COPY.sub(lambda _: copy, selected[0].strip())


def table_sites(text):
    """Locate Table 5's physical result cells by their printed row and column."""
    lines = iter(text.splitlines())
    for line in lines:
        if line.startswith(TABLE_HEADER):
            break
    else:
        raise Refusal("The manuscript has no Study 2 table.")
    cells = {}
    for line in lines:
        if not line.startswith("|"):
            break
        fields = re.split(r"(?<!\\)\|", line[1:-1])
        if len(fields) != len(COLUMNS) or not line.endswith("|"):
            raise Refusal("A row in Table 5 has the wrong number of cells.")
        model = TABLE_LABELS.get(fields[0].strip())
        if model is not None:
            for boundary, field in zip(BOUNDARIES, fields[-3:], strict=True):
                key = cell_key(model, boundary)
                if key in cells:
                    raise Refusal("Table 5 repeats a Study 2 row.")
                cells[key] = field
    return cells


def render(text, groups, cells, lead, templates):
    if lead.keys() != LEAD_KEYS or any(not isinstance(value, str) or not value.strip() for value in lead.values()):
        raise Refusal("Supply nonempty text for exactly N1-FORM and P1-AVAIL.")
    values = cells | lead | {"S7-HEADLINE": ""}
    markers = [match[1].strip() for match in COPY.finditer(text)]
    if set(markers) - values.keys():
        raise Refusal("A manuscript COPY key has no input.")
    if values.keys() - set(markers):
        raise Refusal("An input key has no manuscript COPY marker.")
    if markers.count("S7-HEADLINE") != 3:
        raise Refusal("The manuscript must contain three Study 2 headline markers.")
    for match in COPY.finditer(text):
        if match[1].strip() == "S7-HEADLINE" and (not text[:match.start()].endswith(". ")
                or text[match.end():match.end() + 1] not in ("", " ", "\r", "\n")):
            raise Refusal("A Study 2 headline marker is outside its sentence site.")

    sites = table_sites(text)
    expected_sites = {cell_key(model, b) for model in TABLE_LABELS.values() for b in BOUNDARIES}
    if sites.keys() != expected_sites:
        raise Refusal("Table 5 has missing or extra Study 2 sites.")
    for key, field in sites.items():
        marker = COPY.fullmatch(field.strip())
        if not marker or marker[1].strip() != key:
            raise Refusal("A Table 5 COPY key is in the wrong cell.")

    states = boundary_states(groups, cells)
    values.update({key: markdown_cell(value) for key, value in cells.items()})
    values["S7-HEADLINE"] = headline(states, templates)
    blocks = list(PICK.finditer(text))
    if len(blocks) != 1 or "{{" in COPY.sub("", PICK.sub("", text)):
        raise Refusal("The manuscript has a missing, malformed, or extra marker block.")
    chosen = PICK.sub(lambda block: pick_remainder(block, states["rest"], cells[REST_KEY]), text)
    filled = COPY.sub(lambda match: values[match[1].strip()], chosen)
    if "{{" in filled:
        raise Refusal("A marker remains after filling the manuscript.")
    if table_sites(filled) != {key: f" {values[key]} " for key in sites}:
        raise Refusal("Filled Table 5 differs from the checked compact table.")
    return filled


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manuscript", type=Path, required=True, help="masked short manuscript")
    parser.add_argument("--bundle", type=Path, required=True, help="checked bytes_fill.py output with --manifest")
    parser.add_argument("--lead-text", type=Path, required=True, help="JSON with N1-FORM and P1-AVAIL text")
    parser.add_argument("--templates", type=Path, default=TEMPLATES, help="authored short-fill TSV")
    parser.add_argument("--out", type=Path, required=True, help="new Markdown path")
    args = parser.parse_args(argv)
    try:
        filled = render(args.manuscript.read_bytes().decode(), read_branch_inputs(args.bundle),
                        read_compact(args.bundle), json_record(args.lead_text.read_bytes()),
                        read_templates(args.templates))
        # Exclusive creation preserves the source and any pre-existing destination.
        payload = filled.encode()
        stream = args.out.open("xb")
        try:
            with stream:
                stream.write(payload)
        except OSError:
            args.out.unlink()
            raise
    except Refusal as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("The short manuscript or its checked inputs could not be filled.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
