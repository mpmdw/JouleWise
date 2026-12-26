#!/usr/bin/env python3
"""Fill the masked Paper 1 short manuscript from a checked BYTES renderer bundle."""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys


BOUNDARY_IDS = {"rails": "rails", "DC input": "dc", "rest": "rest"}
BOUNDARIES = tuple(BOUNDARY_IDS)
SIZE_COLUMNS = ("b (GB)", "R (GB)")
COLUMNS = ("model", "role", "routed experts", *SIZE_COLUMNS, *BOUNDARIES)
ANSWER_ROW = "Active or resident"
REST_KEY = f"CT[{ANSWER_ROW}][rest]"
FIT_REASON = "H1 requires complete fit cells"
FIT_ANSWER = f"no answer ({FIT_REASON})"
MISSING_ANSWERS = {f"no answer ({n} of the three MoE models had a point)" for n in range(3)}
ANSWER_CLASSES = {"active": "A", "resident": "R", "mixed": "M", "missing": "N"}
VERDICT_WORDS = {"bytes", "resident", "time", "unresolved", "neither", "missing"}
PACKWIDE_KEYS = {b: f"X5-AR-{short}" for b, short in BOUNDARY_IDS.items()}
PACKWIDE_HEADER = {"analysis": "x5-packwide", "selection": "primary", "basis": "gross primary",
                   "table": "Table [P1-PACKWIDE]"}
PACKWIDE_NO_ANSWER = ("missing", "no answer")
# Exact stdout from p1_explore.py x5-packwide on a refused registered replay.
PACKWIDE_REFUSAL = (b"Exact reproduction of the registered words, answers and primary intervals failed, "
                    b"so Table [P1-PACKWIDE] is unavailable.\n")
LEAD_KEYS = {"N1-FORM", "P1-AVAIL"}
TABLE_HEADER = "| Model | Role | Experts used per token |"
FIT_LABELS = {"Qwen3-1.7B, 4-bit": "Qwen3-1.7B", "Qwen3-4B, 4-bit": "Qwen3-4B",
              "Qwen3-8B, 4-bit": "Qwen3-8B"}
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
HELDOUT_MODELS = set(TABLE_LABELS.values()) - {ANSWER_ROW}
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


def read_apply_inputs(bundle):
    # These are the same checked branch predicates consumed by bytes_fill_apply.
    ready = json_record((bundle / "apply-ready.json").read_bytes())
    if type(ready["schema"]) is not int or ready["schema"] != 1:
        raise Refusal("The apply-ready record has an unknown schema.")
    records = {}
    for name in ("branch-inputs.json", "reader-check.json", "slots.json"):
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
    return records["branch-inputs.json"]["boundaries"], records["slots.json"]


def read_packwide(path, expected):
    # bytes_fill_apply.checked_lead_inputs reads the same file and checks
    # the digest, coverage of the three boundaries, and the answer labels.
    if path.is_symlink() or not path.is_file():
        raise Refusal("The X5 input must be a regular file.")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise Refusal("The X5 input differs from its supplied digest.")
    if raw == PACKWIDE_REFUSAL:
        return None
    record = json_record(raw)
    for field, value in PACKWIDE_HEADER.items():
        if record.get(field) != value:
            raise Refusal(f"The X5 input requires {field} to equal {value!r}.")
    rows = record["boundaries"]
    answers = {row["boundary"]: row["answer"] for row in rows}
    if len(rows) != len(answers) or answers.keys() != BOUNDARY_IDS.keys():
        raise Refusal("The X5 input requires exactly one answer per boundary.")
    if any(answer["packwide"] not in ("active", "resident", "mixed", *PACKWIDE_NO_ANSWER)
           for answer in answers.values()):
        raise Refusal("The X5 input has an unknown answer label.")
    return answers


def markdown_cell(value):
    # Same escaping as bytes_fill.markdown_row, checked against the emitted Markdown.
    return str(value).replace("|", "\\|").replace("\n", "<br>")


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
    sizes = {}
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
        if model != ANSWER_ROW:
            sizes[model] = tuple(str(row[column]["text"]) for column in SIZE_COLUMNS)
        if role == "heldout" or model == ANSWER_ROW:
            cells.update({cell_key(model, b): row[b]["text"] for b in BOUNDARIES})
        elif role != "fit":
            raise Refusal("The compact table has an unknown row role.")
    rendered = "".join("| " + " | ".join(map(markdown_cell, line)) + " |\n" for line in lines)
    if rendered.encode() != (bundle / "compact-table.md").read_bytes():
        raise Refusal("Compact-table JSON and Markdown differ.")
    return cells, sizes


def boundary_states(groups, cells, slots):
    if groups.keys() != set(BOUNDARIES):
        raise Refusal("The branch inputs have missing or extra boundaries.")
    states = {}
    for boundary, short in BOUNDARY_IDS.items():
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
        cell = cells[cell_key(ANSWER_ROW, boundary)]
        slot = slots[f"P1-BY-AR-{short}"].removeprefix("`").removesuffix("`")
        if cell != slot or cell not in possible:
            raise Refusal("The compact answer cell disagrees with the checked branch input.")
        words = group["words"]
        if words.keys() != (set() if incomplete else HELDOUT_MODELS):
            raise Refusal("The checked verdict words have missing or extra models.")
        for model in HELDOUT_MODELS:
            cell = cells[cell_key(model, boundary)]
            word = words.get(model)
            if incomplete:
                matches = cell == FIT_REASON
            elif word == "missing":
                matches = re.fullmatch(r"missing \(.+\)", cell, re.S) is not None
            else:
                matches = word in VERDICT_WORDS and cell == word
            if not matches:
                raise Refusal("A compact verdict cell disagrees with the checked branch input.")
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


def select_arm(arms, rules, expected, rule):
    selected = [arm for arm, alternative in zip(arms, rules, strict=True) if alternative == rule]
    if len(selected) != 1 or set(rules) != expected or len(rules) != len(expected):
        raise Refusal("A PICK block must select exactly one of its exclusive alternatives.")
    return selected[0].strip()


def pick_remainder(arms, state, value):
    answer_class, both = state
    rule = "no-answer cell" if answer_class == "N" else "both" if both else "answer word"
    rules = [remainder_rule(arm) for arm in arms]
    selected = select_arm(arms, rules, {"answer word", "both", "no-answer cell"}, rule)
    copy = f"`{value}`" if rule == "answer word" else value
    return COPY.sub(lambda _: copy, selected)


def packwide_rule(arm):
    if "{{" in COPY.sub("", arm):
        raise Refusal("A pack-wide alternative contains a malformed marker.")
    keys = [marker[1].strip() for marker in COPY.finditer(arm)]
    if not keys and arm.strip():
        return False
    if keys == list(PACKWIDE_KEYS.values()):
        return True
    raise Refusal("The computed pack-wide alternative must name each boundary once, in order.")


def pick_packwide(arms, answers, groups):
    rules = [packwide_rule(arm) for arm in arms]
    selected = select_arm(arms, rules, {True, False}, answers is not None)
    if answers is None:
        return selected
    values = {}
    for boundary, labels in answers.items():
        group = groups[boundary]
        registered, answer = labels.get("registered"), labels["packwide"]
        if registered != group["answer"]:
            raise Refusal(f"The X5 registered answer at {boundary} is {registered!r}. "
                          f"The checked branch input says {group['answer']!r}.")
        # p1_explore.packwide_points widens intervals without changing MoE point availability.
        no_answer = answer in PACKWIDE_NO_ANSWER
        if (registered == "missing") != no_answer:
            raise Refusal(f"The X5 input at {boundary} changes answer availability "
                          f"(registered {registered!r}, pack-wide {answer!r}).")
        if no_answer:
            if group["incomplete"]:
                value = FIT_ANSWER
            else:
                count = 3 - len(group["missing_moe"])
                value = f"no answer ({count} of the three MoE models had a point)"
                if value not in MISSING_ANSWERS:
                    raise Refusal("The X5 no-answer label lacks a checked availability reason.")
        else:
            value = f"`{answer}`"
        values[PACKWIDE_KEYS[boundary]] = value
    return COPY.sub(lambda marker: values[marker[1].strip()], selected)


def table_sites(text):
    """Locate Table 5's result and size cells by their printed row and column."""
    lines = iter(text.splitlines())
    for line in lines:
        if line.startswith(TABLE_HEADER):
            break
    else:
        raise Refusal("The manuscript has no Study 2 table.")
    cells = {}
    sizes = {}
    models = set()
    for line in lines:
        if not line.startswith("|"):
            break
        fields = re.split(r"(?<!\\)\|", line[1:-1])
        if len(fields) != len(COLUMNS) or not line.endswith("|"):
            raise Refusal("A row in Table 5 has the wrong number of cells.")
        label = fields[0].strip()
        model = TABLE_LABELS.get(label, FIT_LABELS.get(label))
        if model is None:
            continue
        if model in models:
            raise Refusal("Table 5 repeats a Study 2 row.")
        models.add(model)
        if model != ANSWER_ROW:
            sizes[model] = tuple(field.strip() for field in fields[3:5])
        if label in TABLE_LABELS:
            for boundary, field in zip(BOUNDARIES, fields[-3:], strict=True):
                cells[cell_key(model, boundary)] = field
    return cells, sizes


def check_sizes(authored, source):
    """Table 5's b and R must be the compact table's values rounded to the printed decimals.

    The compact table copies the registered manifest's decimal spelling (for
    example 1.23224384), and Table 5 prints three decimals (1.232). The test is
    exact decimal arithmetic with no tolerance: the source rounded to nearest at
    the printed number of decimals must equal the printed value. A source exactly
    halfway between two printed values refuses, since the printed digit would
    then depend on the tie rule, and so does a printed value with more decimals
    than its source has.
    """
    message = "Table 5 b (GB) or R (GB) cells differ from the checked compact table."
    if authored.keys() != source.keys():
        raise Refusal(message)
    plain = re.compile(r"\d+\.\d+")
    for model, printed_pair in authored.items():
        for printed, exact in zip(printed_pair, source[model], strict=True):
            if not plain.fullmatch(printed) or not plain.fullmatch(exact):
                raise Refusal(message)
            places = len(printed.partition(".")[2])
            if len(exact.partition(".")[2]) < places:
                raise Refusal(message)
            unit = Decimal(1).scaleb(-places)
            if (Decimal(exact).quantize(unit, ROUND_HALF_EVEN) != Decimal(printed)
                    or Decimal(exact).quantize(unit, ROUND_HALF_EVEN) != Decimal(exact).quantize(unit, ROUND_HALF_UP)):
                raise Refusal(message)


def render(text, groups, slots, cells, lead, templates, packwide, *, sizes):
    if lead.keys() != LEAD_KEYS or any(not isinstance(value, str) or not value.strip() for value in lead.values()):
        raise Refusal("Supply nonempty text for exactly N1-FORM and P1-AVAIL.")
    values = cells | lead | {"S7-HEADLINE": ""}
    markers = [match[1].strip() for match in COPY.finditer(text)]
    expected_keys = values.keys() | set(PACKWIDE_KEYS.values())
    if set(markers) - expected_keys:
        raise Refusal("A manuscript COPY key has no input.")
    if values.keys() - set(markers):
        raise Refusal("An input key has no manuscript COPY marker.")
    if markers.count("S7-HEADLINE") != 3:
        raise Refusal("The manuscript must contain three Study 2 headline markers.")
    for match in COPY.finditer(text):
        if match[1].strip() == "S7-HEADLINE" and (not text[:match.start()].endswith(". ")
                or text[match.end():match.end() + 1] not in ("", " ", "\r", "\n")):
            raise Refusal("A Study 2 headline marker is outside its sentence site.")

    sites, authored_sizes = table_sites(text)
    expected_sites = {cell_key(model, b) for model in TABLE_LABELS.values() for b in BOUNDARIES}
    if sites.keys() != expected_sites:
        raise Refusal("Table 5 has missing or extra Study 2 sites.")
    for key, field in sites.items():
        marker = COPY.fullmatch(field.strip())
        if not marker or marker[1].strip() != key:
            raise Refusal("A Table 5 COPY key is in the wrong cell.")

    check_sizes(authored_sizes, sizes)
    states = boundary_states(groups, cells, slots)
    values.update({key: markdown_cell(value) for key, value in cells.items()})
    values["S7-HEADLINE"] = headline(states, templates)
    outside_picks = PICK.sub("", text)
    if "{{" in COPY.sub("", outside_picks):
        raise Refusal("The manuscript has a missing, malformed, or extra marker block.")
    if any(match[1].strip() in PACKWIDE_KEYS.values() for match in COPY.finditer(outside_picks)):
        raise Refusal("A pack-wide COPY key is outside its PICK block.")
    choices = {}

    def choose(block):
        key, body = block.groups()
        arms = body.split("{{OR}}")
        if key == "S7-REMAINDER":
            selected = pick_remainder(arms, states["rest"], cells[REST_KEY])
        elif key == "S7-PACKWIDE":
            selected = pick_packwide(arms, packwide, groups)
        else:
            raise Refusal("The manuscript has an unknown PICK block.")
        if choices.setdefault(key, selected) != selected:
            raise Refusal("Repeated PICK sites select different text.")
        return selected

    chosen = PICK.sub(choose, text)
    if choices.keys() != {"S7-REMAINDER", "S7-PACKWIDE"}:
        raise Refusal("The manuscript is missing a required PICK block.")
    filled = COPY.sub(lambda match: values[match[1].strip()], chosen)
    if "{{" in filled:
        raise Refusal("A marker remains after filling the manuscript.")
    filled_sites, _ = table_sites(filled)
    if filled_sites != {key: f" {values[key]} " for key in sites}:
        raise Refusal("Filled Table 5 differs from the checked compact table.")
    return filled


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Fill day: run the full report's apply step first. After it exits 0, run this "
               "script with the same bundle. Pass the same pinned X5 JSON on success or "
               "the pinned X5 stdout refusal line. The refusal arm accepts only the tool's "
               "exact line, and the lead must have confirmed that the tool's inputs were readable.",
    )
    parser.add_argument("--manuscript", type=Path, required=True, help="masked short manuscript")
    parser.add_argument("--bundle", type=Path, required=True, help="checked bytes_fill.py output with --manifest")
    parser.add_argument("--lead-text", type=Path, required=True, help="JSON with N1-FORM and P1-AVAIL text")
    parser.add_argument("--x5", nargs=2, required=True, metavar=("STDOUT", "SHA256"),
                        help="digest-pinned x5-packwide stdout (computed JSON or the tool's refusal line)")
    parser.add_argument("--templates", type=Path, default=TEMPLATES, help="authored short-fill TSV")
    parser.add_argument("--out", type=Path, required=True, help="new Markdown path")
    args = parser.parse_args(argv)
    try:
        groups, slots = read_apply_inputs(args.bundle)
        packwide = read_packwide(Path(args.x5[0]), args.x5[1])
        cells, sizes = read_compact(args.bundle)
        filled = render(args.manuscript.read_bytes().decode(), groups, slots, cells,
                        json_record(args.lead_text.read_bytes()), read_templates(args.templates), packwide,
                        sizes=sizes)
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
