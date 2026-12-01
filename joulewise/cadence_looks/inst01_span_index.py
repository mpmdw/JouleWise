"""``lm-inst-01``'s one input record (RL-230 section 6.3 item 1) and its typed span index (RL-230 section 1.3).

The 18 ``f2-inst`` receipts were written on pin A, whose runner writes no ``span_id``. RL-230 section 1.3 rules that
each span's ID is the attempt ID the lead issued it under (``cq-f2-inst-p1-a1`` for piece 1, the form
``cq-f2-inst-02-l003-l004-a1`` for the other seventeen), carried by one typed index the lead commits, and matched
once, on the closed roster, by seven rows:

====  =====================================================================================================
Row   Test
====  =====================================================================================================
1     The receipt's directory name is the attempt ID, or the attempt ID, ``-`` and one UTC stamp of the
      launcher's form (``%Y%m%dT%H%M%SZ``, RS406's command). Exactly one directory fits.
2     ``kit.campaign_id`` equals the row's kit ID.
3     ``kit.sha256`` equals the manifest's digest for that kit, which equals the row's; every digest form the
      items printed matches it in every printed character (RLD:22454, RLD:23356).
4     ``kit.frozen_commit`` equals the row's pin, in full.
5     ``roster`` equals the row's leg IDs as a list. The receipt's leg rows are a prefix of it, same IDs and
      order (RL-200a section 1), which is where a leg's index comes from.
6     ``started.epoch_s`` is not before the issue item's ``issued_epoch_s`` and not after the Check item's.
      ``batch_windows`` is recorded, not judged: the two spans launched under ``13:14-13:15`` are listed by
      name in the record and are not refused (RL-192b, RLD:23045).
7     The sha256 of the receipt bytes parsed is that file's entry in the span's offload manifest, and the
      manifest's own sha256 matches the Check item's printed digest in every printed character (RL-194
      condition 2, RL-194a section 2).
====  =====================================================================================================

One to one: 18 index rows, 18 receipts, and each of the 36 leg IDs has a leg row in exactly one receipt.

The projection refuses on any failed row, any absent field and any second candidate. A refusal names the span and
the row and gives a shape, never a value read from a receipt, and no leg of a refused span gets an index: on any
refusal no projection is returned at all.

Three readers, kept apart:

* ``record_problems`` checks the committed record's own structure (typed fields only).
* ``public_problems`` checks every index field against RUN_STATE's text and typed item headers. It is for the lead
  and the review seat; stage 1 parses no prose and never calls it.
* ``project`` applies the seven rows to receipt metadata: the receipt's bytes, its directory name and the span's
  offload manifest. It opens no energy, power, meter or transcript data.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import sys

from joulewise.cadence_looks import custody_pins

SCHEMA = "joulewise.lm_inst_01_input_record.v1"
CANDIDATES_SCHEMA = "joulewise.lm_inst_01_receipt_candidates.v1"
PROJECTION_SCHEMA = "joulewise.lm_inst_01_span_projection.v1"
LOOK_ID = "lm-inst-01"
TODO_MAGISTRATE = "TODO_MAGISTRATE"
TODO_LEAD = "TODO_LEAD"
TODO_REVIEW_SEAT = "TODO_REVIEW_SEAT"
TODOS = (TODO_MAGISTRATE, TODO_LEAD, TODO_REVIEW_SEAT)
MISSING, GONE, NOT_IN_MARKER = "MISSING", "GONE", "NOT IN MARKER"
KITS = ("f2-inst-01", "f2-inst-02", "f2-inst-03")
LEGS_PER_KIT = 12
N_SPANS = 18
N_LEGS = len(KITS) * LEGS_PER_KIT
PIECE1 = "cq-f2-inst-p1-a1"
ARG_NAMED = "13:14-13:15"
LOADED = "not_qualified:loaded"
SPAN_ID_SOURCE = "issued_item"
RECEIPT_ENTRY = "runner_receipt.json"
ROWS = (1, 2, 3, 4, 5, 6, 7)

RECORD_KEYS = ("schema", "look_id", "status", "rulings", "sources", "span_index", "arg_named_spans", "chain", "pins",
               "row7", "lost_positions", "review_record", "todo")
ROW_KEYS = ("attempt_id", "kit_id", "kit_sha256", "kit_sha256_printed", "frozen_pin", "legs", "issue_item",
            "check_item", "offload_manifest_sha256_printed", "offload_manifest_files_printed",
            "batch_window_check_printed")
ITEM_KEYS = ("number", "issued_epoch_s")
PRINTED_KEYS = ("item", "text")
CHAIN_KEYS = ("attempt_id", "sums_sha256", "sums_line_count", "marker_sha256", "marker_manifest_sha256",
              "marker_enc_sha256", "outer_sha256_lines", "original_directory")
ROW7_KEYS = ("rule", "required_spans", "seed", "sample", "records", "piece1_hand_read")
PIECE1_KEYS = ("attempt_id", "check_item", "signed_item", "signed_issued_epoch_s", "deviation")
LOST_KEYS = ("attempt_id", "kit_id", "leg_id", "reason", "runner_flag", "check_item", "cause_items", "cause",
             "flag_before_read", "cell", "remaining_in_cell")
CELL_KEYS = ("nominal_prefill_tokens", "legs", "layout")
TODO_KEYS = ("path", "owner", "what")

HEX64 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
LEG = re.compile(r"L0(?:0[1-9]|1[0-2])")
WINDOW = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]")
ATTEMPT = re.compile(r"cq-(f2-inst-0[1-3])-(l0[0-9]{2}(?:-l0[0-9]{2}){0,2})-a1")
PRINTED = re.compile(r"([0-9a-f]{4,63})(?:…|\.\.\.)([0-9a-f]{0,59})")
STAMP = re.compile(r"[0-9]{8}T[0-9]{6}Z")
STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
ITEM_HEADER = re.compile(r"```item\n(\{[^\n]*\})\n```")


class Refused(Exception):
    """The record, the manifest or the candidate set cannot be read at all (the projection's own inputs)."""


# --------------------------------------------------------------------------------------------- small helpers
def printed_matches(printed, full):
    """Whether a digest as an item printed it (in full, or ``<prefix>…<suffix>`` with at least four leading hex
    digits) matches the full digest in every printed character, prefix and suffix (RL-194a section 2 term 1)."""
    if not isinstance(printed, str) or not isinstance(full, str) or not HEX64.fullmatch(full):
        return False
    if HEX64.fullmatch(printed):
        return printed == full
    match = PRINTED.fullmatch(printed)
    return (match is not None and len(match.group(1)) + len(match.group(2)) < 64
            and full.startswith(match.group(1)) and full.endswith(match.group(2)))


def printed_form(text):
    """Whether ``text`` is a digest form an item may print: 64 hex, or ``<prefix>…<suffix>``."""
    return isinstance(text, str) and (HEX64.fullmatch(text) is not None or (
        (match := PRINTED.fullmatch(text)) is not None and len(match.group(1)) + len(match.group(2)) < 64))


def directory_fits(name, attempt_id):
    """Row 1: the directory is the attempt ID, or the attempt ID, ``-`` and one launcher UTC stamp."""
    if not isinstance(name, str) or not isinstance(attempt_id, str):
        return False
    if name == attempt_id:
        return True
    if not name.startswith(attempt_id + "-"):
        return False
    stamp = name[len(attempt_id) + 1:]
    if not STAMP.fullmatch(stamp):
        return False
    try:
        datetime.strptime(stamp, STAMP_FORMAT)
    except ValueError:
        return False
    return True


def expected_attempt_id(kit_id, legs):
    """The attempt ID the launcher builds for a span of ``legs`` of ``kit_id`` (piece 1 has its own name)."""
    if kit_id == KITS[0] and list(legs) == ["L001", "L002", "L003"]:
        return PIECE1
    return f"cq-{kit_id}-" + "-".join(leg.lower() for leg in legs) + "-a1"


def strict_json(raw):
    """One JSON document from bytes: UTF-8, no duplicate member, no NaN or infinity. Raises ValueError."""
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError("duplicate member")
            out[key] = value
        return out

    def constant(value):
        raise ValueError(f"non-finite number {value}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("not UTF-8") from None
    return json.loads(text, object_pairs_hook=unique, parse_constant=constant)


def _int(value, minimum=0):
    return type(value) is int and value >= minimum


def _number(value):
    return (type(value) is int or (type(value) is float and math.isfinite(value)))


def _todo_paths(value, path="$"):
    """JSON paths, with list indices as ``[*]``, of every TODO token in ``value``."""
    if isinstance(value, str):
        return {path} if value in TODOS else set()
    if isinstance(value, list):
        return set().union(*(_todo_paths(entry, path + "[*]") for entry in value)) if value else set()
    if isinstance(value, dict):
        return set().union(*(_todo_paths(entry, f"{path}.{key}") for key, entry in value.items())) if value else set()
    return set()


def _todo_owner(value, path="$"):
    """(path, token) pairs for every TODO token, so the todo list's owner can be checked against the token."""
    if isinstance(value, str):
        return {(path, value)} if value in TODOS else set()
    if isinstance(value, list):
        return set().union(*(_todo_owner(entry, path + "[*]") for entry in value)) if value else set()
    if isinstance(value, dict):
        return set().union(*(_todo_owner(entry, f"{path}.{key}") for key, entry in value.items())) if value else set()
    return set()


# --------------------------------------------------------------------------------------------- the record
def _row_problems(row, at):
    problems = []
    if not isinstance(row, dict) or list(row) != list(ROW_KEYS):
        return [f"{at}: exactly the members {', '.join(ROW_KEYS)}, in that order"]
    attempt, kit_id, legs = row["attempt_id"], row["kit_id"], row["legs"]
    if kit_id not in KITS:
        problems.append(f"{at}.kit_id: one of {', '.join(KITS)}")
    if not isinstance(row["kit_sha256"], str) or not HEX64.fullmatch(row["kit_sha256"]):
        problems.append(f"{at}.kit_sha256: 64 lowercase hex")
    if not isinstance(row["frozen_pin"], str) or not COMMIT.fullmatch(row["frozen_pin"]):
        problems.append(f"{at}.frozen_pin: a full 40-hex commit")
    if (not isinstance(legs, list) or not 1 <= len(legs) <= 3 or not all(isinstance(leg, str) and LEG.fullmatch(leg)
                                                                          for leg in legs)):
        problems.append(f"{at}.legs: one to three leg IDs L001-L012")
    elif any(int(b[1:]) != int(a[1:]) + 1 for a, b in zip(legs, legs[1:])):
        problems.append(f"{at}.legs: consecutive kit positions in kit order (RLD:22436)")
    elif kit_id in KITS and attempt != expected_attempt_id(kit_id, legs):
        problems.append(f"{at}.attempt_id: not the attempt ID the launcher builds for its kit and legs")
    if not isinstance(attempt, str) or not (attempt == PIECE1 or ATTEMPT.fullmatch(attempt)):
        problems.append(f"{at}.attempt_id: {PIECE1} or the form cq-f2-inst-0N-lXXX[-lYYY]-a1")
    for key in ("issue_item", "check_item"):
        item = row[key]
        if not isinstance(item, dict) or list(item) != list(ITEM_KEYS) or not _int(item["number"], 1) \
                or not _int(item["issued_epoch_s"], 1):
            problems.append(f"{at}.{key}: exactly number and issued_epoch_s, positive integers")
    if not problems and not (row["issue_item"]["number"] < row["check_item"]["number"]
                             and row["issue_item"]["issued_epoch_s"] < row["check_item"]["issued_epoch_s"]):
        problems.append(f"{at}: the issue item precedes its Check item, by number and by issued_epoch_s")
    printed = row["kit_sha256_printed"]
    if not isinstance(printed, list) or not printed:
        problems.append(f"{at}.kit_sha256_printed: a non-empty list")
    else:
        for index, entry in enumerate(printed):
            where = f"{at}.kit_sha256_printed[{index}]"
            if not isinstance(entry, dict) or list(entry) != list(PRINTED_KEYS) or not _int(entry["item"], 1) \
                    or not printed_form(entry["text"]):
                problems.append(f"{where}: exactly item and text, a digest form")
            elif not printed_matches(entry["text"], row["kit_sha256"]):
                problems.append(f"{where}: does not match kit_sha256 in every printed character (row 3)")
            elif isinstance(row["issue_item"], dict) and isinstance(row["check_item"], dict) and \
                    entry["item"] not in (row["issue_item"].get("number"), row["check_item"].get("number")):
                problems.append(f"{where}.item: the row's issue or Check item")
        if len({(e.get("item"), e.get("text")) for e in printed if isinstance(e, dict)}) != len(printed):
            problems.append(f"{at}.kit_sha256_printed: an entry twice")
    if not printed_form(row["offload_manifest_sha256_printed"]) or HEX64.fullmatch(
            row["offload_manifest_sha256_printed"] or ""):
        problems.append(f"{at}.offload_manifest_sha256_printed: the abbreviated form the Check printed")
    if not _int(row["offload_manifest_files_printed"], 1):
        problems.append(f"{at}.offload_manifest_files_printed: a positive file count")
    if not isinstance(row["batch_window_check_printed"], str) or not WINDOW.fullmatch(row["batch_window_check_printed"]):
        problems.append(f"{at}.batch_window_check_printed: HH:MM-HH:MM")
    return problems


def index_problems(rows):
    """Problems of the span index alone: 18 well-formed rows, one per attempt, the 36 positions each once."""
    if not isinstance(rows, list):
        return ["span_index: a list"]
    problems = []
    for index, row in enumerate(rows):
        problems += _row_problems(row, f"span_index[{index}]")
    if problems:
        return problems
    if len(rows) != N_SPANS:
        problems.append(f"span_index: {N_SPANS} rows, one per f2-inst span (RL-230 section 1.3)")
    attempts = [row["attempt_id"] for row in rows]
    if len(set(attempts)) != len(attempts):
        problems.append("span_index: an attempt ID in two rows")
    checks = [row["check_item"]["number"] for row in rows]
    if len(set(checks)) != len(checks):
        problems.append("span_index: a Check item named by two rows")
    for kit_id in KITS:
        mine = [row for row in rows if row["kit_id"] == kit_id]
        digests = {row["kit_sha256"] for row in mine}
        if len(digests) > 1:
            problems.append(f"span_index: kit {kit_id} carries two digests")
        positions = [leg for row in mine for leg in row["legs"]]
        if sorted(positions) != [f"L{n:03d}" for n in range(1, LEGS_PER_KIT + 1)]:
            problems.append(f"span_index: kit {kit_id}'s rows do not hold L001-L012 once each")
    digests = [row["kit_sha256"] for row in rows]
    if len({(row["kit_id"], row["kit_sha256"]) for row in rows}) != len(set(digests)):
        problems.append("span_index: one digest named for two kits")
    return problems


def _chain_problems(doc, rows):
    chain = doc["chain"]
    if not isinstance(chain, list) or len(chain) != len(rows):
        return ["chain: one entry per index row, in index order"]
    problems = []
    for index, (entry, row) in enumerate(zip(chain, rows)):
        at = f"chain[{index}]"
        if not isinstance(entry, dict) or list(entry) != list(CHAIN_KEYS):
            problems.append(f"{at}: exactly the members {', '.join(CHAIN_KEYS)}, in that order")
            continue
        if entry["attempt_id"] != row["attempt_id"]:
            problems.append(f"{at}.attempt_id: the index row's, in the same order")
        sums = entry["sums_sha256"]
        if sums != TODO_MAGISTRATE:
            if not isinstance(sums, str) or not HEX64.fullmatch(sums):
                problems.append(f"{at}.sums_sha256: 64 hex or {TODO_MAGISTRATE}")
            elif not printed_matches(row["offload_manifest_sha256_printed"], sums):
                problems.append(f"{at}.sums_sha256: differs from the Check's printed digest in a printed character; "
                                "the span is held for the research lead (RL-194a section 2 term 1)")
        count = entry["sums_line_count"]
        if count != TODO_MAGISTRATE and (not _int(count, 1) or count != row["offload_manifest_files_printed"]):
            problems.append(f"{at}.sums_line_count: equal to the file count the Check printed")
        for key, allowed in (("marker_sha256", (MISSING,)), ("marker_manifest_sha256", (MISSING,)),
                             ("marker_enc_sha256", (MISSING, NOT_IN_MARKER))):
            value = entry[key]
            if value != TODO_MAGISTRATE and value not in allowed and not (isinstance(value, str) and HEX64.fullmatch(value)):
                problems.append(f"{at}.{key}: 64 hex, {', '.join(allowed)} or {TODO_MAGISTRATE}")
        marker = entry["marker_manifest_sha256"]
        if isinstance(marker, str) and HEX64.fullmatch(marker) and isinstance(sums, str) and HEX64.fullmatch(sums) \
                and marker != sums:
            problems.append(f"{at}.marker_manifest_sha256: a second record that differs from the inventory's digest")
        outer = entry["outer_sha256_lines"]
        if outer not in (TODO_MAGISTRATE, MISSING) and not (
                isinstance(outer, list) and len(outer) == 2 and all(isinstance(line, str) and line for line in outer)):
            problems.append(f"{at}.outer_sha256_lines: the two lines, {MISSING} or {TODO_MAGISTRATE}")
        original = entry["original_directory"]
        if original not in (TODO_MAGISTRATE, GONE, MISSING) and not directory_fits(original, row["attempt_id"]):
            problems.append(f"{at}.original_directory: a directory name row 1 admits, {GONE}, {MISSING} or "
                            f"{TODO_MAGISTRATE}")
    return problems


def _pins_problems(doc, rows, final):
    pins = doc["pins"]
    if pins == TODO_LEAD and not final:
        return []
    problems = custody_pins.pin_list_problems(pins, complete=final)
    if problems:
        return [f"pins: {problem}" for problem in problems]
    spans = pins["spans"]
    by_attempt = {row["attempt_id"]: (index, row) for index, row in enumerate(rows)}
    if final and [span["span_id"] for span in spans] != [row["attempt_id"] for row in rows]:
        problems.append("pins: one span per index row, in index order")
    for number, span in enumerate(spans):
        hit = by_attempt.get(span["span_id"])
        if hit is None:
            problems.append(f"pins.spans[{number}].span_id: not an index row's attempt ID")
            continue
        index, row = hit
        if span["runner_commit"] != row["frozen_pin"] or span["check_item"] != row["check_item"]["number"]:
            problems.append(f"pins.spans[{number}]: runner_commit and check_item are the index row's")
        sums = doc["chain"][index]["sums_sha256"] if isinstance(doc["chain"], list) and index < len(doc["chain"]) \
            and isinstance(doc["chain"][index], dict) else None
        if span["offload_manifest_sha256"] != sums:
            problems.append(f"pins.spans[{number}].offload_manifest_sha256: the chain entry's sums_sha256")
        if not printed_matches(row["offload_manifest_sha256_printed"], span["offload_manifest_sha256"]):
            problems.append(f"pins.spans[{number}]: its offload manifest does not match the Check's printed digest")
        if len(span["files"]) != row["offload_manifest_files_printed"]:
            problems.append(f"pins.spans[{number}].files: as many pins as the Check printed files")
    return problems


def _row7_problems(doc, rows):
    row7 = doc["row7"]
    if not isinstance(row7, dict) or list(row7) != list(ROW7_KEYS):
        return [f"row7: exactly the members {', '.join(ROW7_KEYS)}, in that order"]
    problems = []
    attempts = [row["attempt_id"] for row in rows]
    lost = [entry.get("attempt_id") for entry in doc["lost_positions"] if isinstance(entry, dict)] \
        if isinstance(doc["lost_positions"], list) else []
    if not isinstance(row7["rule"], str) or not row7["rule"]:
        problems.append("row7.rule: the rule's text and cite")
    if row7["required_spans"] != [attempt for attempt in attempts if attempt in set(lost)]:
        problems.append("row7.required_spans: the spans with an exclusion, in index order (RL-230 section 6.3 item 1)")
    if row7["seed"] != TODO_LEAD and not _int(row7["seed"]):
        problems.append(f"row7.seed: an integer or {TODO_LEAD}")
    sample = row7["sample"]
    if sample != TODO_LEAD and not (isinstance(sample, list) and set(row7["required_spans"]) <= set(sample) <= set(attempts)
                                    and len(set(sample)) == len(sample)):
        problems.append(f"row7.sample: index attempt IDs including every required span, or {TODO_LEAD}")
    if row7["records"] != TODO_LEAD and not isinstance(row7["records"], list):
        problems.append(f"row7.records: a list or {TODO_LEAD}")
    piece = row7["piece1_hand_read"]
    if not isinstance(piece, dict) or list(piece) != list(PIECE1_KEYS):
        problems.append(f"row7.piece1_hand_read: exactly the members {', '.join(PIECE1_KEYS)}, in that order")
    else:
        first = next((row for row in rows if row["attempt_id"] == PIECE1), None)
        if piece["attempt_id"] != PIECE1 or first is None or piece["check_item"] != first["check_item"]["number"]:
            problems.append("row7.piece1_hand_read: piece 1's attempt ID and its Check item")
        if not _int(piece["signed_item"], 1) or not _int(piece["signed_issued_epoch_s"], 1) or \
                not isinstance(piece["deviation"], str) or not piece["deviation"]:
            problems.append("row7.piece1_hand_read: the signing item, its issued_epoch_s and the deviation line")
    return problems


def _lost_problems(doc, rows):
    lost = doc["lost_positions"]
    if not isinstance(lost, list):
        return ["lost_positions: a list"]
    problems = []
    by_attempt = {row["attempt_id"]: row for row in rows}
    seen = set()
    for index, entry in enumerate(lost):
        at = f"lost_positions[{index}]"
        if not isinstance(entry, dict) or list(entry) != list(LOST_KEYS):
            problems.append(f"{at}: exactly the members {', '.join(LOST_KEYS)}, in that order")
            continue
        row = by_attempt.get(entry["attempt_id"])
        if row is None or entry["kit_id"] != row["kit_id"] or entry["leg_id"] not in row["legs"] \
                or entry["check_item"] != row["check_item"]["number"]:
            problems.append(f"{at}: a leg of an index row, with that row's kit and Check item")
        if (entry["kit_id"], entry["leg_id"]) in seen:
            problems.append(f"{at}: a position twice")
        seen.add((entry["kit_id"], entry["leg_id"]))
        if entry["reason"] != LOADED or not isinstance(entry["runner_flag"], str) or not entry["runner_flag"]:
            problems.append(f"{at}: reason {LOADED} with the runner's flag (RL-193 section 6)")
        if not isinstance(entry["cause_items"], list) or not entry["cause_items"] or \
                not all(_int(item, 1) for item in entry["cause_items"]):
            problems.append(f"{at}.cause_items: the RUN_STATE items that record the cause")
        for key in ("cause", "flag_before_read"):
            if not isinstance(entry[key], str) or not entry[key]:
                problems.append(f"{at}.{key}: one sentence")
        cell = entry["cell"]
        if not isinstance(cell, dict) or list(cell) != list(CELL_KEYS) or not _int(cell["nominal_prefill_tokens"], 1) \
                or not isinstance(cell["legs"], list) or entry["leg_id"] not in cell["legs"] \
                or not isinstance(cell["layout"], str) or not cell["layout"]:
            problems.append(f"{at}.cell: the kit's nominal-size cell, its legs and the layout source")
        elif entry["remaining_in_cell"] != len(cell["legs"]) - sum(
                1 for other in lost if isinstance(other, dict) and other.get("kit_id") == entry["kit_id"]
                and other.get("leg_id") in cell["legs"]):
            problems.append(f"{at}.remaining_in_cell: the cell's legs less its lost positions")
        elif entry["remaining_in_cell"] < 1:
            problems.append(f"{at}.remaining_in_cell: a cell left empty returns to the research lead (RLD:23200)")
    return problems


def record_problems(doc, *, final=False):
    """Structural problems of the input record. A draft may carry TODO tokens outside the span index; a final record
    carries none and has every pin, chain entry and row-7 record filled."""
    if not isinstance(doc, dict) or list(doc) != list(RECORD_KEYS):
        return [f"record: exactly the members {', '.join(RECORD_KEYS)}, in that order"]
    problems = []
    if doc["schema"] != SCHEMA or doc["look_id"] != LOOK_ID:
        problems.append(f"record: schema {SCHEMA} and look_id {LOOK_ID}")
    if doc["status"] not in ("draft", "final") or (final and doc["status"] != "final"):
        problems.append("record.status: draft, or final when read as final")
    final = final or doc["status"] == "final"
    if not isinstance(doc["rulings"], list) or not doc["rulings"] or not all(isinstance(r, str) and r for r in doc["rulings"]):
        problems.append("record.rulings: a non-empty list of cites")
    if not isinstance(doc["sources"], dict) or not doc["sources"]:
        problems.append("record.sources: an object naming each public source by commit and path")
    rows = doc["span_index"]
    index = index_problems(rows)
    if index:
        return problems + index
    if _todo_paths(rows):
        problems.append("span_index: a TODO token; every index field comes from public text")
    named = [row["attempt_id"] for row in rows if row["batch_window_check_printed"] == ARG_NAMED]
    if doc["arg_named_spans"] != named:
        problems.append(f"arg_named_spans: the spans whose Check printed {ARG_NAMED}, by name, in index order")
    problems += _chain_problems(doc, rows)
    problems += _lost_problems(doc, rows)
    problems += _row7_problems(doc, rows)
    problems += _pins_problems(doc, rows, final)
    review = doc["review_record"]
    if review != TODO_REVIEW_SEAT and not isinstance(review, dict):
        problems.append(f"review_record: the once-only review seat's record, an object, or {TODO_REVIEW_SEAT}")
    tokens = _todo_owner({key: doc[key] for key in RECORD_KEYS if key != "todo"})
    todo = doc["todo"]
    if not isinstance(todo, list) or not all(isinstance(e, dict) and list(e) == list(TODO_KEYS)
                                             and isinstance(e["path"], str) and e["owner"] in TODOS
                                             and isinstance(e["what"], str) and e["what"] for e in todo):
        problems.append("todo: a list of {path, owner, what}, owner a TODO token")
    else:
        listed = {(entry["path"], entry["owner"]) for entry in todo}
        if len(listed) != len(todo):
            problems.append("todo: a path twice")
        if listed != tokens:
            for path, owner in sorted(tokens - listed)[:4]:
                problems.append(f"todo: {path} holds {owner} and is not listed")
            for path, owner in sorted(listed - tokens)[:4]:
                problems.append(f"todo: {path} is listed for {owner} and holds no such token")
    if final and tokens:
        problems.append(f"record: a final record carries no TODO token ({len(tokens)} remain)")
    return problems


def load_record(raw, *, final=False):
    try:
        doc = strict_json(raw)
    except ValueError as error:
        raise Refused(f"record: not one strict JSON document ({error})") from None
    problems = record_problems(doc, final=final)
    if problems:
        raise Refused("; ".join(problems[:6]))
    return doc


def index_by_leg(doc):
    """{(kit ID, leg ID): (span ID, 1-based index in the span)} for stage 1, which refuses a roster leg absent here.
    The span ID's source is always ``issued_item`` (RL-230 section 1.3)."""
    out = {}
    for row in doc["span_index"]:
        for number, leg in enumerate(row["legs"], start=1):
            out[(row["kit_id"], leg)] = (row["attempt_id"], number)
    return out


# --------------------------------------------------------------------------------------------- public text
def run_state_items(run_state):
    """{number: item text} for every ``N. **`` head of RUN_STATE; a number with two heads maps to None."""
    heads = [(int(match.group(1)), match.start()) for match in custody_pins._ITEM_HEAD.finditer(run_state)]
    out = {}
    for index, (number, start) in enumerate(heads):
        end = heads[index + 1][1] if index + 1 < len(heads) else len(run_state)
        out[number] = None if number in out else run_state[start:end]
    return out


def _item_header(text):
    match = ITEM_HEADER.search(text or "")
    if match is None:
        return None
    try:
        return json.loads(match.group(1))
    except ValueError:
        return None


def _issue_lines(text, row):
    """Lines of an item that ISSUE the span: its label (``f2-inst-02-l005-l006``) or its kit and leg range
    (``f2-inst-02 two-leg L005-L006``) followed by ``ISSUED``, or, as piece 1's item has it, ``ISSUED`` and then
    ``span `f2-inst-p1```. A Check item that names the span and issues another does not match."""
    label = re.escape(row["attempt_id"][len("cq-"):-len("-a1")])
    legs = row["legs"]
    span_range = re.escape(legs[0] if len(legs) == 1 else f"{legs[0]}-{legs[-1]}")
    kit = re.escape(row["kit_id"])
    tail = r"`?(?:\s*\([^()\n]*\))?\s+ISSUED\b"
    patterns = (rf"(?<![0-9a-z-]){label}{tail}",
                rf"(?<![0-9a-z-]){kit}(?:\s+[a-z0-9-]+){{0,2}}\s+{span_range}{tail}",
                rf"\bISSUED\b.*\bspan `{label}`")
    return [line for line in (text or "").split("\n") if "ISSUED" in line
            and any(re.search(pattern, line) for pattern in patterns)]


def public_problems(doc, run_state):
    """Every index field against RUN_STATE: each item exists once, its typed header carries the number and
    ``issued_epoch_s`` the row names, exactly one item ISSUES the span and exactly one Check prints its copy, and
    every printed digest, count and window the row holds is in that item's text, verbatim."""
    problems = []
    items = run_state_items(run_state)
    for index, row in enumerate(doc["span_index"]):
        at = f"span_index[{index}] {row['attempt_id']}"
        texts = {}
        for key in ("issue_item", "check_item"):
            number = row[key]["number"]
            text = items.get(number)
            header = _item_header(text)
            if text is None or header is None:
                problems.append(f"{at}: RUN_STATE has no single typed item {number}")
                continue
            if header.get("number") != number or header.get("issued_epoch_s") != row[key]["issued_epoch_s"]:
                problems.append(f"{at}.{key}: item {number}'s typed header carries another number or issued_epoch_s")
            texts[key] = text
        if len(texts) != 2:
            continue
        issuers = [n for n in sorted(items) if _issue_lines(items[n], row)]
        if issuers != [row["issue_item"]["number"]]:
            problems.append(f"{at}.issue_item: the items with an ISSUED line naming the span are {issuers}")
        offload = f"JouleWise-offload/{row['attempt_id']}`"
        copies = [n for n in sorted(items) if offload in (items[n] or "")]
        if copies != [row["check_item"]["number"]]:
            problems.append(f"{at}.check_item: the items that print the span's cloud copy are {copies}")
        check = texts["check_item"]
        if f"manifest sha256 `{row['offload_manifest_sha256_printed']}`" not in check:
            problems.append(f"{at}: the Check item does not print this offload-manifest digest verbatim")
        if not re.search(rf"(?<![0-9]){row['offload_manifest_files_printed']} files", check):
            problems.append(f"{at}: the Check item does not print this file count")
        if f"batch window `{row['batch_window_check_printed']}`" not in check:
            problems.append(f"{at}: the Check item's receipt line does not print this batch window")
        for number, entry in enumerate(row["kit_sha256_printed"]):
            key = "issue_item" if entry["item"] == row["issue_item"]["number"] else "check_item"
            if entry["text"] not in texts[key]:
                problems.append(f"{at}.kit_sha256_printed[{number}]: not in item {entry['item']} verbatim")
    for index, entry in enumerate(doc["lost_positions"]):
        for number in entry["cause_items"]:
            text = items.get(number)
            if text is None or entry["leg_id"] not in text:
                problems.append(f"lost_positions[{index}]: item {number} does not name {entry['leg_id']}")
    piece = doc["row7"]["piece1_hand_read"]
    text = items.get(piece["signed_item"]) or ""
    header = _item_header(text)
    if header is None or header.get("issued_epoch_s") != piece["signed_issued_epoch_s"] or \
            "hand-read, SIGNED" not in text or f"Item {piece['check_item']}'s record" not in text:
        problems.append("row7.piece1_hand_read: the signing item does not carry the signature of the Check's record")
    return problems


def manifest_kits(manifest):
    """{kit ID: sha256} from a look manifest's ``kits`` list, or Refused."""
    kits = manifest.get("kits") if isinstance(manifest, dict) else None
    if not isinstance(kits, list) or not all(isinstance(k, dict) and set(k) == {"kit_id", "sha256"} for k in kits):
        raise Refused("manifest: no kits list of {kit_id, sha256}")
    out = {k["kit_id"]: k["sha256"] for k in kits}
    if len(out) != len(kits) or sorted(out) != sorted(KITS) or not all(
            isinstance(v, str) and HEX64.fullmatch(v) for v in out.values()):
        raise Refused(f"manifest: the kits are not {', '.join(KITS)} once each with a digest")
    return out


def manifest_problems(doc, manifest):
    """Row 3's first half against a look manifest: the manifest's digest for each kit is the index's."""
    try:
        kits = manifest_kits(manifest)
    except Refused as error:
        return [str(error)]
    return [f"span_index: kit {row['kit_id']}'s digest is not the manifest's" for row in doc["span_index"]
            if kits.get(row["kit_id"]) != row["kit_sha256"]][:3]


def kit_file_problems(doc, kit_files):
    """Each named kit file (its bytes) hashes to the index's digest and names that kit and the index's pin."""
    problems = []
    for kit_id, raw in kit_files.items():
        rows = [row for row in doc["span_index"] if row["kit_id"] == kit_id]
        if not rows:
            problems.append(f"kit {kit_id}: not an index kit")
            continue
        if hashlib.sha256(raw).hexdigest() != rows[0]["kit_sha256"]:
            problems.append(f"kit {kit_id}: the file's sha256 is not the index's")
            continue
        try:
            kit = strict_json(raw)
        except ValueError:
            problems.append(f"kit {kit_id}: not one strict JSON document")
            continue
        commit = (kit.get("frozen") or {}).get("commit") if isinstance(kit, dict) else None
        if kit.get("campaign_id") != kit_id or any(row["frozen_pin"] != commit for row in rows):
            problems.append(f"kit {kit_id}: its campaign_id or frozen commit is not the index's")
    return problems


# --------------------------------------------------------------------------------------------- the match
@dataclass(frozen=True)
class Candidate:
    """One receipt as found: its directory's name, the receipt's bytes and the span's offload manifest's bytes."""
    directory: str
    receipt_bytes: bytes
    offload_manifest_bytes: bytes
    receipt_entry: str = RECEIPT_ENTRY


def _refusal(span, row, shape):
    return {"span": span, "row": row, "shape": shape}


def _receipt_fields(receipt):
    """(fields, [(row, shape)]) for the receipt members the seven rows read; an absent or ill-typed member refuses
    on the row it serves."""
    gaps = []
    kit = receipt.get("kit")
    kit = kit if isinstance(kit, dict) else {}
    for row, key in ((2, "campaign_id"), (3, "sha256"), (4, "frozen_commit")):
        if not isinstance(kit.get(key), str):
            gaps.append((row, f"absent field: kit.{key}"))
    roster = receipt.get("roster")
    if not isinstance(roster, list) or not all(isinstance(leg, str) for leg in roster):
        gaps.append((5, "absent field: roster (a list of leg IDs)"))
    legs = receipt.get("legs")
    if not isinstance(legs, list) or not all(isinstance(leg, dict) and isinstance(leg.get("leg_id"), str) for leg in legs):
        gaps.append((5, "absent field: legs (rows with leg_id)"))
    started = receipt.get("started")
    if not isinstance(started, dict) or not _number(started.get("epoch_s")):
        gaps.append((6, "absent field: started.epoch_s"))
    windows = receipt.get("batch_windows")
    if not isinstance(windows, list) or not all(isinstance(w, str) for w in windows):
        gaps.append((6, "absent field: batch_windows"))
    return gaps


def _match_one(row, kits, candidate, chain_entry):
    """[(row, shape)] for one index row and its one candidate; empty when all seven rows hold."""
    failed = []
    try:
        receipt = strict_json(candidate.receipt_bytes)
    except ValueError:
        return [(7, "the receipt bytes are not one strict JSON document")], None
    if not isinstance(receipt, dict):
        return [(7, "the receipt is not a JSON object")], None
    gaps = _receipt_fields(receipt)
    if gaps:
        return gaps, None
    kit = receipt["kit"]
    if kit["campaign_id"] != row["kit_id"]:
        failed.append((2, "kit.campaign_id is not the row's kit"))
    if kits.get(row["kit_id"]) != row["kit_sha256"]:
        failed.append((3, "the manifest's digest for this kit is not the row's"))
    if kit["sha256"] != kits.get(row["kit_id"]):
        failed.append((3, "kit.sha256 is not the manifest's digest for this kit"))
    if not all(printed_matches(entry["text"], kit["sha256"]) for entry in row["kit_sha256_printed"]):
        failed.append((3, "kit.sha256 differs from a printed digest in a printed character"))
    if kit["frozen_commit"] != row["frozen_pin"]:
        failed.append((4, "kit.frozen_commit is not the row's pin in full"))
    roster, legs = receipt["roster"], [leg["leg_id"] for leg in receipt["legs"]]
    if roster != row["legs"]:
        same = sorted(roster) == sorted(row["legs"])
        failed.append((5, "the roster holds the row's legs in another order" if same
                       else "the roster differs from the row's legs in a leg"))
    if legs != roster[:len(legs)]:
        failed.append((5, "the receipt's leg rows are not a prefix of its roster (RL-200a section 1)"))
    started = receipt["started"]["epoch_s"]
    if started < row["issue_item"]["issued_epoch_s"]:
        failed.append((6, "started is before the issue item's issued_epoch_s"))
    if started > row["check_item"]["issued_epoch_s"]:
        failed.append((6, "started is after the Check item's issued_epoch_s"))
    receipt_sha = hashlib.sha256(candidate.receipt_bytes).hexdigest()
    manifest_sha = hashlib.sha256(candidate.offload_manifest_bytes).hexdigest()
    try:
        entries = dict(custody_pins.parse_offload_manifest(candidate.offload_manifest_bytes))
    except custody_pins.PinRefusal:
        failed.append((7, "the offload manifest is not '<sha256>  ./<path>' lines"))
        entries = None
    if entries is not None:
        if candidate.receipt_entry not in entries:
            failed.append((7, "the receipt is not an entry of the span's offload manifest"))
        elif entries[candidate.receipt_entry] != receipt_sha:
            failed.append((7, "the receipt bytes are not the offload manifest's entry for them"))
        if len(entries) != row["offload_manifest_files_printed"]:
            failed.append((7, "the offload manifest's line count is not the file count the Check printed"))
    if not printed_matches(row["offload_manifest_sha256_printed"], manifest_sha):
        failed.append((7, "the offload manifest's sha256 differs from the Check's printed digest"))
    sums = chain_entry.get("sums_sha256") if isinstance(chain_entry, dict) else None
    if isinstance(sums, str) and HEX64.fullmatch(sums) and sums != manifest_sha:
        failed.append((7, "the offload manifest's sha256 is not the record's sums_sha256"))
    detail = {"receipt_sha256": receipt_sha, "offload_manifest_sha256": manifest_sha, "started_epoch_s": started,
              "batch_windows": list(receipt["batch_windows"]), "leg_rows": legs, "roster": roster}
    return failed, detail


def project(doc, manifest, candidates):
    """(projection, []) when all 18 spans pass all seven rows and the legs are one to one; else (None, refusals).

    ``doc`` is a loaded input record, ``manifest`` the look manifest (its ``kits`` list) and ``candidates`` every
    receipt directory found, as ``Candidate`` objects. A refusal is ``{span, row, shape}``."""
    kits = manifest_kits(manifest)
    rows = doc["span_index"]
    refusals = []
    fits = {row["attempt_id"]: [] for row in rows}
    for number, candidate in enumerate(candidates):
        if not isinstance(candidate, Candidate) or not isinstance(candidate.receipt_bytes, bytes) \
                or not isinstance(candidate.offload_manifest_bytes, bytes):
            raise Refused(f"candidate {number}: not a Candidate with receipt and offload-manifest bytes")
        hits = [row["attempt_id"] for row in rows if directory_fits(candidate.directory, row["attempt_id"])]
        if not hits:
            refusals.append(_refusal(f"directory {candidate.directory!r}", 1, "a receipt directory no index row fits"))
        for attempt in hits:
            fits[attempt].append(candidate)
    details, leg_owners = {}, {}
    for index, row in enumerate(rows):
        attempt, found = row["attempt_id"], fits[row["attempt_id"]]
        if not found:
            refusals.append(_refusal(attempt, 1, "no receipt directory fits the attempt ID"))
            continue
        if len(found) > 1:
            refusals.append(_refusal(attempt, 1, f"a second candidate: {len(found)} receipt directories fit"))
            continue
        chain = doc["chain"][index] if isinstance(doc.get("chain"), list) else None
        failed, detail = _match_one(row, kits, found[0], chain)
        refusals += [_refusal(attempt, number, shape) for number, shape in failed]
        if detail is not None:
            details[attempt] = (found[0].directory, detail)
            for leg in detail["leg_rows"]:
                leg_owners.setdefault((row["kit_id"], leg), []).append(attempt)
    for row in rows:
        for leg in row["legs"]:
            owners = leg_owners.get((row["kit_id"], leg), [])
            if row["attempt_id"] in details and len(owners) != 1:
                refusals.append(_refusal(row["attempt_id"], "one-to-one",
                                         f"leg {leg} has a leg row in {len(owners)} receipts"))
    for (kit_id, leg), owners in sorted(leg_owners.items()):
        if not any(row["kit_id"] == kit_id and leg in row["legs"] for row in rows):
            refusals += [_refusal(owner, "one-to-one", f"a leg row for {leg}, which no index row holds")
                         for owner in owners]
    if refusals:
        return None, refusals
    spans = []
    for row in rows:
        directory, detail = details[row["attempt_id"]]
        spans.append({
            "span_id": row["attempt_id"], "span_id_source": SPAN_ID_SOURCE,
            "issued_item": dict(row["issue_item"]), "check_item": dict(row["check_item"]),
            "kit_id": row["kit_id"], "kit_sha256": row["kit_sha256"], "frozen_pin": row["frozen_pin"],
            "receipt_directory": directory, "receipt_sha256": detail["receipt_sha256"],
            "offload_manifest_sha256": detail["offload_manifest_sha256"],
            "offload_manifest_sha256_printed": row["offload_manifest_sha256_printed"],
            "started_epoch_s": detail["started_epoch_s"], "batch_windows": detail["batch_windows"],
            "arg_named": row["attempt_id"] in doc["arg_named_spans"],
            "legs": [{"leg_id": leg, "index_1based": number} for number, leg in enumerate(row["legs"], start=1)],
            "rows": {str(number): "pass" for number in ROWS}})
    return {"schema": PROJECTION_SCHEMA, "look_id": LOOK_ID, "spans": spans,
            "counts": {"spans": len(spans), "legs": sum(len(s["legs"]) for s in spans)}}, []


# --------------------------------------------------------------------------------------------- command line
def _read(path):
    return Path(path).read_bytes()


def _candidates(path):
    raw = _read(path)
    try:
        doc = strict_json(raw)
    except ValueError as error:
        raise Refused(f"candidates: not one strict JSON document ({error})") from None
    if not isinstance(doc, dict) or set(doc) != {"schema", "receipts"} or doc["schema"] != CANDIDATES_SCHEMA \
            or not isinstance(doc["receipts"], list):
        raise Refused(f"candidates: an object with exactly schema {CANDIDATES_SCHEMA!r} and receipts")
    base = Path(path).parent
    out = []
    for number, entry in enumerate(doc["receipts"]):
        if not isinstance(entry, dict) or not {"directory", "receipt", "offload_manifest"} <= set(entry) <= \
                {"directory", "receipt", "offload_manifest", "receipt_entry"} or not all(
                    isinstance(v, str) and v for v in entry.values()):
            raise Refused(f"candidates.receipts[{number}]: directory, receipt, offload_manifest [, receipt_entry]")
        out.append(Candidate(entry["directory"], _read(base / entry["receipt"]),
                             _read(base / entry["offload_manifest"]), entry.get("receipt_entry", RECEIPT_ENTRY)))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("validate", help="the record's own structure")
    one.add_argument("record")
    one.add_argument("--final", action="store_true", help="refuse any TODO token and any unfilled section")
    two = sub.add_parser("verify-public", help="every index field against RUN_STATE (lead and review seat only)")
    two.add_argument("record")
    two.add_argument("--run-state", required=True)
    two.add_argument("--manifest", help="a look manifest whose kits list must carry the index's digests")
    two.add_argument("--kit", action="append", default=[], metavar="KIT_ID=PATH", help="a kit file to hash")
    three = sub.add_parser("project", help="apply the seven rows to receipt metadata; write nothing on a refusal")
    three.add_argument("record")
    three.add_argument("--manifest", required=True)
    three.add_argument("--candidates", required=True)
    three.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        raw = _read(args.record)
        doc = load_record(raw, final=getattr(args, "final", False))
        if args.command == "validate":
            print(f"OK {args.record} sha256 {hashlib.sha256(raw).hexdigest()} status {doc['status']} "
                  f"todo entries {len(doc['todo'])}")
            return 0
        if args.command == "verify-public":
            problems = public_problems(doc, _read(args.run_state).decode("utf-8"))
            if args.manifest:
                problems += manifest_problems(doc, strict_json(_read(args.manifest)))
            kit_files = {}
            for spec in args.kit:
                kit_id, _, path = spec.partition("=")
                kit_files[kit_id] = _read(path)
            problems += kit_file_problems(doc, kit_files)
            for problem in problems:
                print(f"PROBLEM {problem}")
            print(f"{'OK' if not problems else 'FAIL'} {len(doc['span_index'])} rows against {args.run_state}"
                  f"{' and ' + args.manifest if args.manifest else ''}; {len(kit_files)} kit file(s); "
                  f"{len(problems)} problem(s)")
            return 0 if not problems else 1
        projection, refusals = project(doc, strict_json(_read(args.manifest)), _candidates(args.candidates))
    except Refused as error:
        print(f"REFUSED {error}")
        return 2
    except (OSError, ValueError) as error:
        print(f"REFUSED an input file cannot be read as one strict document: {type(error).__name__}")
        return 2
    if refusals:
        spans = sorted({str(r["span"]) for r in refusals})
        print(f"REFUSED {len(refusals)} refusal(s) over {len(spans)} span(s); no projection written")
        for refusal in refusals:
            print(f"  {refusal['span']} row {refusal['row']}: {refusal['shape']}")
        return 2
    projection["input_record_sha256"] = hashlib.sha256(raw).hexdigest()
    out = Path(args.out)
    out.write_text(json.dumps(projection, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"OK {projection['counts']['spans']} spans, {projection['counts']['legs']} legs -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
