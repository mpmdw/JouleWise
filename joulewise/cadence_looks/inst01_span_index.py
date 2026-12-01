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
4     ``kit.frozen_commit`` equals the kit's own pin, ``2d347f721`` in full, which the row also carries.
5     ``roster`` equals the row's leg IDs as a list. The receipt's leg rows are a prefix of it, same IDs and
      order (RL-200a section 1), which is where a leg's index comes from.
6     ``started.epoch_s`` is not before the issue item's ``issued_epoch_s`` and not after the Check item's.
      ``batch_windows`` is recorded, not judged: the two spans launched under ``13:14-13:15`` are listed by
      name in the record and are not refused (RL-192b, RLD:23045).
7     The sha256 of the receipt bytes is that file's entry (``./runner_receipt.json``) in the span's offload
      manifest, and the manifest's own sha256 matches the Check item's printed digest in every printed
      character (RL-194 condition 2, RL-194a section 2).
====  =====================================================================================================

One to one: 18 index rows, 18 receipts, and each of the 36 leg IDs has a leg row in exactly one receipt.

Row 7 is checked first and the receipt is parsed only after it holds, so the bytes parsed are the bytes the public
Check binds (RL-194 condition 3). The projection refuses on any failed row, any absent field and any second
candidate. A refusal names an indexed span (or a candidate by its ordinal) and the row and gives a shape, never a
value read from a receipt or a directory, and on any refusal no projection is returned at all.

Three readers, kept apart:

* ``record_problems`` checks the committed record's own structure (typed fields only). A final record must carry
  every pin, chain entry, row-7 record and the review seat's record.
* ``public_problems`` checks every index field against RUN_STATE's text and typed item headers. It is for the lead
  and the review seat; stage 1 parses no prose and never calls it.
* ``project`` applies the seven rows to receipt metadata: the receipt's bytes, its directory name and the span's
  offload manifest. It opens no file itself and no energy, power, meter or transcript data.

The command line's ``project`` reads one restore root and one inventory directory, by census before any read: every
entry of the root that fits an attempt ID is a candidate, so a second fitting directory cannot be left out of a
hand-made list, and any other entry holding a receipt refuses as unindexed. Each candidate's receipt is
``<root>/<directory as the launcher named it>/runner_receipt.json`` and its inventory
``<sums>/<attempt ID>.SHA256SUMS``. Both directories are opened component by component from ``/`` and every open
refuses a symlink and never blocks on a FIFO, so a path checked is the path read.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys

from joulewise.cadence_looks import custody_pins

SCHEMA = "joulewise.lm_inst_01_input_record.v1"
PROJECTION_SCHEMA = "joulewise.lm_inst_01_span_projection.v1"
LOOK_ID = "lm-inst-01"
TODO_MAGISTRATE = "TODO_MAGISTRATE"
TODO_LEAD = "TODO_LEAD"
TODO_REVIEW_SEAT = "TODO_REVIEW_SEAT"
TODOS = (TODO_MAGISTRATE, TODO_LEAD, TODO_REVIEW_SEAT)
MISSING, GONE, NOT_IN_MARKER = "MISSING", "GONE", "NOT IN MARKER"
KITS = ("f2-inst-01", "f2-inst-02", "f2-inst-03")
# RL-230 section 1.3 row 4: "the kit's own, 2d347f721 in full". All three kits name it (kit files at audit 8c7f11535).
FROZEN_PIN = "2d347f721552fe03bdd19f113e7bad7a7c24908e"
LEGS_PER_KIT = 12
N_SPANS = 18
N_LEGS = len(KITS) * LEGS_PER_KIT
PIECE1 = "cq-f2-inst-p1-a1"
ARG_NAMED = "13:14-13:15"
LOADED = "not_qualified:loaded"
# RL-193 section 6: "34 of 36 admitted; f2-inst-02 L005 and f2-inst-03 L007 are not_qualified:loaded", with its four
# owed lines. Every fact here is public (RS462, RS467, RS471, RS479, RS480; the kit files' leg lists; a cell is a
# kit's nominal prefill size). The record carries these entries verbatim, so no sentence can drift.
LOST = (
    {"attempt_id": "cq-f2-inst-02-l005-l006-a1", "kit_id": "f2-inst-02", "leg_id": "L005", "reason": LOADED,
     "runner_flag": "cpu_load", "check_item": 467, "cause_items": [467, 462, 471],
     "cause": "The runner's load rule flagged L005 (cpu_load) while the lead's return with the Air and the SSD at "
              "about 13:56 on 19 November started iCloud sync, which the Check item records as the likely cause "
              "(RS467, RS462).",
     "flag_before_read": "The flag was set in the runner's receipt at the span's close, before any of the look's "
                         "energy was read, and the leg was not and will not be re-run (RLD:16760, RS471).",
     "cell": {"nominal_prefill_tokens": 19458, "legs": ["L003", "L005", "L007", "L010"],
              "layout": "kit f2-inst-02.v1.1 (sha256 cfd03677…ed65) leg list; a cell is a kit's nominal "
                        "prefill size (RLD:22296, RLD:22448)"},
     "remaining_in_cell": 3},
    {"attempt_id": "cq-f2-inst-03-l007-l008-a1", "kit_id": "f2-inst-03", "leg_id": "L007", "reason": LOADED,
     "runner_flag": "cpu_load", "check_item": 479, "cause_items": [479, 480],
     "cause": "The runner's load rule flagged L007 (cpu_load) while its span ran through the OS batch window that "
              "opens at 02:00, whose nightly maintenance burst the span's maintenance log records (RS479, RS480).",
     "flag_before_read": "The flag was set in the runner's receipt at the span's close, before any of the look's "
                         "energy was read, and the leg was not and will not be re-run (RLD:16760, RS480).",
     "cell": {"nominal_prefill_tokens": 256, "legs": ["L002", "L004", "L007", "L012"],
              "layout": "kit f2-inst-03.v1.1 (sha256 28684221…cf25) leg list; a cell is a kit's nominal "
                        "prefill size (RLD:22296, RLD:22448)"},
     "remaining_in_cell": 3},
)
SPAN_ID_SOURCE = "issued_item"
RECEIPT_ENTRY = "runner_receipt.json"
# RL-230 section 5.2: the once-only input record's seat is of a family other than the executor's builder's
# (the lean executor is Mythos-built).
BUILDER_FAMILY = "anthropic"
SEAT_FAMILIES = {"gpt-6.2-sol": "openai", "gpt-6.1-sol": "openai", "gemini-4-neon": "google",
                 "claude-opus-5-5": "anthropic", "claude-mythos-5-2": "anthropic", "claude-fable-5-2": "anthropic"}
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
ROW7_RECORD_KEYS = ("span_id", "q1", "desk_final", "hand_table")
FILE_REF_KEYS = ("path", "sha256")
PIECE1_KEYS = ("attempt_id", "check_item", "signed_item", "signed_issued_epoch_s", "deviation")
LOST_KEYS = ("attempt_id", "kit_id", "leg_id", "reason", "runner_flag", "check_item", "cause_items", "cause",
             "flag_before_read", "cell", "remaining_in_cell")
CELL_KEYS = ("nominal_prefill_tokens", "legs", "layout")
REVIEW_KEYS = ("header", "spans", "receipts", "sources")
REVIEW_HEADER_KEYS = ("pin_list_sha256", "seat_model", "seat_family", "command", "files_opened", "date")
REVIEW_SPAN_KEYS = ("span_id", "runner_commit", "close_item", "check_item", "offload_manifest_sha256",
                    "receipt_directory", "receipt_sha256", "rows")
PIN_KEYS = ("span_id", "runner_commit", "close_item", "check_item", "offload_manifest_sha256")
REVIEW_RECEIPT_KEYS = ("span_id", "F01", "F02", "F03", "F04", "F05", "verdict")
SHAPE_KEYS = ("shape", "writer")
REVIEW_SOURCE_KEYS = ("span_id", "desk_verdict", "seat_verdict")
VERDICTS = ("admissible", "inadmissible")
TODO_KEYS = ("path", "owner", "what")

HEX64 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
LEG = re.compile(r"L0(?:0[1-9]|1[0-2])")
WINDOW = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]")
ATTEMPT = re.compile(r"cq-(f2-inst-0[1-3])-(l0[0-9]{2}(?:-l0[0-9]{2}){0,2})-a1")
PRINTED = re.compile(r"([0-9a-f]{4,63})(?:…|\.\.\.)([0-9a-f]{0,59})")
FORM = re.compile(r"(?<![0-9a-f])([0-9a-f]{4,64})(?:(?:…|\.\.\.)([0-9a-f]{1,60}))?(?![0-9a-f])")
OUTER_LINE = re.compile(r"([0-9a-f]{64})  (\S.*)")
STAMPED = re.compile(r"(.+)-([0-9]{8}T[0-9]{6}Z)")
WRITER = re.compile(r"[A-Za-z0-9_./-]+\.py:[1-9][0-9]*")
STAMP = re.compile(r"[0-9]{8}T[0-9]{6}Z")
STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
ITEM_HEADER = re.compile(r"```item\n(\{[^\n]*\})\n```")


class Refused(Exception):
    """An input the command line cannot read at all (the record, the manifest file or the candidate list)."""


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


def canonical_sha256(value):
    """sha256 of ``value`` as canonical JSON (sorted keys, no spaces, UTF-8): how the review header names the pins."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def _int(value, minimum=0):
    return type(value) is int and value >= minimum


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _text(value):
    return isinstance(value, str) and bool(value)


def _hex(value):
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def _exact(value, keys):
    """An object with exactly these members; JSON member order is not significant."""
    return isinstance(value, dict) and len(value) == len(keys) and set(value) == set(keys)


def _todo_owner(value, path="$"):
    """(path, token) for every TODO token in ``value``, with list indices written ``[*]``."""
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
    if not _exact(row, ROW_KEYS):
        return [f"{at}: exactly the members {', '.join(ROW_KEYS)}"]
    attempt, kit_id, legs = row["attempt_id"], row["kit_id"], row["legs"]
    if kit_id not in KITS:
        problems.append(f"{at}.kit_id: one of {', '.join(KITS)}")
    if not _hex(row["kit_sha256"]):
        problems.append(f"{at}.kit_sha256: 64 lowercase hex")
    if row["frozen_pin"] != FROZEN_PIN:
        problems.append(f"{at}.frozen_pin: the kits' own pin {FROZEN_PIN} (RL-230 section 1.3 row 4)")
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
        if not _exact(item, ITEM_KEYS) or not _int(item["number"], 1) or not _int(item["issued_epoch_s"], 1):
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
            if not _exact(entry, PRINTED_KEYS) or not _int(entry["item"], 1) or not printed_form(entry["text"]):
                problems.append(f"{where}: exactly item and text, a digest form")
            elif not printed_matches(entry["text"], row["kit_sha256"]):
                problems.append(f"{where}: does not match kit_sha256 in every printed character (row 3)")
            elif isinstance(row["issue_item"], dict) and isinstance(row["check_item"], dict) and \
                    entry["item"] not in (row["issue_item"].get("number"), row["check_item"].get("number")):
                problems.append(f"{where}.item: the row's issue or Check item")
        pairs = [(e["item"], e["text"]) for e in printed if _exact(e, PRINTED_KEYS) and isinstance(e["text"], str)
                 and _int(e["item"])]
        if len(set(pairs)) != len(pairs):
            problems.append(f"{at}.kit_sha256_printed: an entry twice")
    if not printed_form(row["offload_manifest_sha256_printed"]) or _hex(row["offload_manifest_sha256_printed"]):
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
        if len({row["kit_sha256"] for row in mine}) > 1:
            problems.append(f"span_index: kit {kit_id} carries two digests")
        positions = [leg for row in mine for leg in row["legs"]]
        if sorted(positions) != [f"L{n:03d}" for n in range(1, LEGS_PER_KIT + 1)]:
            problems.append(f"span_index: kit {kit_id}'s rows do not hold L001-L012 once each")
    if len({(row["kit_id"], row["kit_sha256"]) for row in rows}) != len({row["kit_sha256"] for row in rows}):
        problems.append("span_index: one digest named for two kits")
    return problems


def _chain_problems(doc, rows):
    chain = doc["chain"]
    if not isinstance(chain, list) or len(chain) != len(rows):
        return ["chain: one entry per index row, in index order"]
    problems = []
    for index, (entry, row) in enumerate(zip(chain, rows)):
        at = f"chain[{index}]"
        if not _exact(entry, CHAIN_KEYS):
            problems.append(f"{at}: exactly the members {', '.join(CHAIN_KEYS)}")
            continue
        if entry["attempt_id"] != row["attempt_id"]:
            problems.append(f"{at}.attempt_id: the index row's, in the same order")
        sums = entry["sums_sha256"]
        if sums != TODO_MAGISTRATE:
            if not _hex(sums):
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
            if value != TODO_MAGISTRATE and value not in allowed and not _hex(value):
                problems.append(f"{at}.{key}: 64 hex, {', '.join(allowed)} or {TODO_MAGISTRATE}")
        if entry["marker_sha256"] == MISSING and (entry["marker_manifest_sha256"] != MISSING
                                                  or entry["marker_enc_sha256"] != MISSING):
            problems.append(f"{at}: a missing marker has no field values (marker digests {MISSING})")
        if _hex(entry["marker_manifest_sha256"]) and _hex(sums) and entry["marker_manifest_sha256"] != sums:
            problems.append(f"{at}.marker_manifest_sha256: a second record that differs from the inventory's digest")
        outer = entry["outer_sha256_lines"]
        if outer not in (TODO_MAGISTRATE, MISSING):
            if not (isinstance(outer, list) and len(outer) == 2 and all(
                    isinstance(line, str) and OUTER_LINE.fullmatch(line) for line in outer)):
                problems.append(f"{at}.outer_sha256_lines: the two '<sha256>  <name>' lines, {MISSING} or "
                                f"{TODO_MAGISTRATE}")
            elif not {OUTER_LINE.fullmatch(line).group(2) for line in outer} == {
                    f"{row['attempt_id']}.SHA256SUMS", f"{row['attempt_id']}.tgz.enc"}:
                problems.append(f"{at}.outer_sha256_lines: one line for <plan>.SHA256SUMS and one for <plan>.tgz.enc")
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
        # An f2-inst span's close is recorded in its Check item. That Check printed the inventory's digest only in
        # abbreviation, so check_item may be the later lead item that prints it in full (as RS593 did for
        # lm-interim-01); verify-public then chains it through custody_pins.
        if span["runner_commit"] != row["frozen_pin"] or span["close_item"] != row["check_item"]["number"] \
                or span["check_item"] < span["close_item"]:
            problems.append(f"pins.spans[{number}]: runner_commit is the row's pin, close_item the row's Check item, "
                            "and check_item that item or a later one")
        chain = doc["chain"][index] if isinstance(doc["chain"], list) and index < len(doc["chain"]) else None
        if not isinstance(chain, dict) or span["offload_manifest_sha256"] != chain.get("sums_sha256"):
            problems.append(f"pins.spans[{number}].offload_manifest_sha256: the chain entry's sums_sha256")
        if not printed_matches(row["offload_manifest_sha256_printed"], span["offload_manifest_sha256"]):
            problems.append(f"pins.spans[{number}]: its offload manifest does not match the Check's printed digest")
        if len(span["files"]) != row["offload_manifest_files_printed"]:
            problems.append(f"pins.spans[{number}].files: as many pins as the Check printed files")
        if not any(entry["path"] == RECEIPT_ENTRY for entry in span["files"]):
            problems.append(f"pins.spans[{number}].files: no pin for {RECEIPT_ENTRY}")
    return problems


def _file_ref(value):
    return _exact(value, FILE_REF_KEYS) and custody_pins.safe_relative(value["path"]) and _hex(value["sha256"])


def _row7_problems(doc, rows, final):
    """RL-179 register row 7 (RLD:18914): a Q1 record and desk-final for every span, and the hand table for the sample
    RL-230 section 6.3 item 1 draws by seed, stratified by kit and G0 shape, always with the two excluded spans."""
    row7 = doc["row7"]
    if not _exact(row7, ROW7_KEYS):
        return [f"row7: exactly the members {', '.join(ROW7_KEYS)}"]
    problems = []
    attempts = [row["attempt_id"] for row in rows]
    kit_of = {row["attempt_id"]: row["kit_id"] for row in rows}
    required = [attempt for attempt in attempts if attempt in {lost["attempt_id"] for lost in LOST}]
    if not _text(row7["rule"]):
        problems.append("row7.rule: the rule's text and cite")
    if row7["required_spans"] != required:
        problems.append("row7.required_spans: the spans with an exclusion, in index order (RL-230 section 6.3 item 1)")
    if row7["seed"] != TODO_LEAD and not _int(row7["seed"]):
        problems.append(f"row7.seed: an integer or {TODO_LEAD}")
    sample = row7["sample"]
    sample_ok = (isinstance(sample, list) and all(isinstance(a, str) for a in sample)
                 and len(set(sample)) == len(sample) and set(required) <= set(sample) <= set(attempts)
                 and sample == [attempt for attempt in attempts if attempt in sample]
                 and {kit_of[a] for a in sample} == set(KITS))
    if sample != TODO_LEAD and not sample_ok:
        problems.append("row7.sample: index attempt IDs in index order, every required span and at least one span "
                        f"of each kit, or {TODO_LEAD}")
    records = row7["records"]
    if records != TODO_LEAD:
        shaped = isinstance(records, list) and all(
            _exact(r, ROW7_RECORD_KEYS) and _file_ref(r["q1"]) and _file_ref(r["desk_final"])
            and (r["hand_table"] is None or _file_ref(r["hand_table"])) for r in records)
        if not shaped:
            problems.append("row7.records: per index span its Q1 record and desk-final, each {path, sha256}, and its "
                            f"hand table or null, or {TODO_LEAD}")
        elif [r["span_id"] for r in records] != attempts:
            problems.append("row7.records: one record per index span, in index order")
        elif not sample_ok or [r["span_id"] for r in records if r["hand_table"] is not None] != sample:
            problems.append("row7.records: a hand table for exactly the sampled spans")
    piece = row7["piece1_hand_read"]
    if not _exact(piece, PIECE1_KEYS):
        problems.append(f"row7.piece1_hand_read: exactly the members {', '.join(PIECE1_KEYS)}")
    else:
        first = next((row for row in rows if row["attempt_id"] == PIECE1), None)
        if piece["attempt_id"] != PIECE1 or first is None or piece["check_item"] != first["check_item"]["number"]:
            problems.append("row7.piece1_hand_read: piece 1's attempt ID and its Check item")
        if not _int(piece["signed_item"], 1) or not _int(piece["signed_issued_epoch_s"], 1) or not _text(piece["deviation"]):
            problems.append("row7.piece1_hand_read: the signing item, its issued_epoch_s and the deviation line")
    return problems


def _lost_problems(doc, rows):
    """RL-193 section 6's four owed lines for the two lost positions, as the module fixes them from public text."""
    lost = doc["lost_positions"]
    if lost != [dict(entry) for entry in LOST]:
        return ["lost_positions: exactly the two ruled entries (RL-193 section 6), verbatim: f2-inst-02 L005 and "
                "f2-inst-03 L007 with their flag, Check, cause items, sentences, cell and remaining count"]
    by_attempt = {row["attempt_id"]: row for row in rows}
    return [f"lost_positions: {entry['leg_id']} is not a leg of its index row" for entry in lost
            if entry["leg_id"] not in by_attempt.get(entry["attempt_id"], {}).get("legs", [])]


def _review_problems(doc, rows, final):
    """RL-194's record (the 'record (3) produces') and RL-230 section 1.3's result per span: header, per span (its pin
    entry and the seven rows as the seat found them, bound to the receipt and inventory digests), per receipt (F01 to
    F05 with the writer's file and line, and a verdict), per source of the closed roster (the desk-final's verdict
    and the seat's, side by side). A shape
    error is a problem in any record; an inadmissible receipt, a failed row or a disagreement is a hold, and holds
    keep a record from being final."""
    review = doc["review_record"]
    if review == TODO_REVIEW_SEAT and not final:
        return []
    if not _exact(review, REVIEW_KEYS):
        return [f"review_record: exactly the members {', '.join(REVIEW_KEYS)}"]
    problems, holds = [], []
    header = review["header"]
    if not _exact(header, REVIEW_HEADER_KEYS) or not _hex(header["pin_list_sha256"]) or not all(
            _text(header[k]) for k in ("seat_model", "seat_family", "command", "date")) or not (
            isinstance(header["files_opened"], list) and header["files_opened"]
            and all(_text(f) for f in header["files_opened"])):
        problems.append("review_record.header: pin_list_sha256, seat_model, seat_family, command, a non-empty "
                        "files_opened, date")
    else:
        family = SEAT_FAMILIES.get(header["seat_model"])
        if family is None or header["seat_family"] != family:
            problems.append("review_record.header: seat_model a known model ID and seat_family its family "
                            f"({', '.join(sorted(SEAT_FAMILIES))})")
        elif family == BUILDER_FAMILY:
            problems.append("review_record.header.seat_family: not the executor builder's family (RL-230 section 5.2)")
        if not isinstance(doc["pins"], dict) or header["pin_list_sha256"] != canonical_sha256(doc["pins"]):
            problems.append("review_record.header.pin_list_sha256: the canonical sha256 of this record's pins")
    attempts = [row["attempt_id"] for row in rows]
    pins = doc["pins"]["spans"] if isinstance(doc["pins"], dict) and isinstance(doc["pins"].get("spans"), list) else []
    pin_of = {span.get("span_id"): span for span in pins if isinstance(span, dict)}
    spans = review["spans"]
    if not isinstance(spans, list) or not all(_exact(s, REVIEW_SPAN_KEYS) for s in spans) \
            or [s["span_id"] for s in spans] != attempts:
        problems.append(f"review_record.spans: per index span, in index order, {', '.join(REVIEW_SPAN_KEYS)}")
    else:
        for index, (span, row) in enumerate(zip(spans, rows)):
            at = f"review_record.spans[{index}]"
            pin = pin_of.get(span["span_id"])
            files = pin.get("files") if isinstance(pin, dict) else None
            receipt_pin = next((f.get("sha256") for f in files if isinstance(f, dict) and f.get("path") == RECEIPT_ENTRY),
                               None) if isinstance(files, list) else None
            if pin is None or any(span[key] != pin.get(key) for key in PIN_KEYS):
                problems.append(f"{at}: its pin entry's runner_commit, close_item, check_item and offload digest")
            if not directory_fits(span["receipt_directory"], row["attempt_id"]):
                problems.append(f"{at}.receipt_directory: a name row 1 admits for this attempt")
            if not _hex(span["receipt_sha256"]) or span["receipt_sha256"] != receipt_pin:
                problems.append(f"{at}.receipt_sha256: the pin of {RECEIPT_ENTRY}")
            if not isinstance(span["rows"], dict) or sorted(span["rows"]) != [str(n) for n in ROWS] or \
                    not all(v in ("pass", "fail") for v in span["rows"].values()):
                problems.append(f"{at}.rows: rows 1 to 7, each pass or fail")
            elif any(v != "pass" for v in span["rows"].values()):
                holds.append(f"{at}.rows: a failed row comes to the research lead as a count and a shape")
    receipts = review["receipts"]
    if not isinstance(receipts, list) or not all(
            _exact(r, REVIEW_RECEIPT_KEYS) and r["verdict"] in VERDICTS and all(
                _exact(r[f], SHAPE_KEYS) and _text(r[f]["shape"]) and isinstance(r[f]["writer"], str)
                and WRITER.fullmatch(r[f]["writer"]) for f in ("F01", "F02", "F03", "F04", "F05"))
            for r in receipts) or [r["span_id"] for r in receipts] != attempts:
        problems.append("review_record.receipts: per index span, F01-F05 each {shape, writer file:line} and a verdict "
                        f"of {' or '.join(VERDICTS)}")
    elif _exact(header, REVIEW_HEADER_KEYS) and isinstance(header["files_opened"], list) and isinstance(spans, list) \
            and not {f"{s['receipt_directory']}/{RECEIPT_ENTRY}" for s in spans if _exact(s, REVIEW_SPAN_KEYS)
                     and isinstance(s["receipt_directory"], str)} <= set(header["files_opened"]):
        problems.append("review_record.header.files_opened: every reviewed <receipt_directory>/runner_receipt.json")
    elif any(r["verdict"] != "admissible" for r in receipts):
        holds.append("review_record.receipts: an inadmissible receipt comes to the research lead as a count and a "
                     "shape before anything changes (RL-194 condition 6)")
    sources = review["sources"]
    if not isinstance(sources, list) or not all(
            _exact(s, REVIEW_SOURCE_KEYS) and s["desk_verdict"] in VERDICTS and s["seat_verdict"] in VERDICTS
            for s in sources) or [s["span_id"] for s in sources] != attempts:
        problems.append("review_record.sources: per index span (every source of the closed roster, RL-194), the "
                        f"desk-final's verdict and the seat's, each {' or '.join(VERDICTS)}")
    elif any(s["desk_verdict"] != s["seat_verdict"] or s["seat_verdict"] != "admissible" for s in sources):
        holds.append("review_record.sources: a disagreement or an inadmissible source returns to the research lead")
    return problems + (holds if final else [])


def record_problems(doc, *, final=False):
    """Structural problems of the input record. A draft may carry TODO tokens outside the span index; a final record
    carries none and has every pin, chain entry, row-7 record and the review seat's record filled."""
    if not _exact(doc, RECORD_KEYS):
        return [f"record: exactly the members {', '.join(RECORD_KEYS)}"]
    problems = []
    if doc["schema"] != SCHEMA or doc["look_id"] != LOOK_ID:
        problems.append(f"record: schema {SCHEMA} and look_id {LOOK_ID}")
    if doc["status"] not in ("draft", "final") or (final and doc["status"] != "final"):
        problems.append("record.status: draft, or final when read as final")
    final = final or doc["status"] == "final"
    if not isinstance(doc["rulings"], list) or not doc["rulings"] or not all(_text(r) for r in doc["rulings"]):
        problems.append("record.rulings: a non-empty list of cites")
    if not isinstance(doc["sources"], dict) or not doc["sources"]:
        problems.append("record.sources: an object naming each public source by commit and path")
    rows = doc["span_index"]
    index = index_problems(rows)
    if index:
        return problems + index
    if _todo_owner(rows):
        problems.append("span_index: a TODO token; every index field comes from public text")
    named = [row["attempt_id"] for row in rows if row["batch_window_check_printed"] == ARG_NAMED]
    if doc["arg_named_spans"] != named:
        problems.append(f"arg_named_spans: the spans whose Check printed {ARG_NAMED}, by name, in index order")
    problems += _chain_problems(doc, rows)
    problems += _lost_problems(doc, rows)
    problems += _row7_problems(doc, rows, final)
    problems += _pins_problems(doc, rows, final)
    problems += _review_problems(doc, rows, final)
    tokens = _todo_owner({key: doc[key] for key in RECORD_KEYS if key != "todo"})
    todo = doc["todo"]
    if not isinstance(todo, list) or not all(_exact(e, TODO_KEYS) and isinstance(e["path"], str)
                                             and e["owner"] in TODOS and _text(e["what"]) for e in todo):
        problems.append("todo: a list of {path, owner, what}, owner a TODO token")
    else:
        listed = {(entry["path"], entry["owner"]) for entry in todo}
        if len(listed) != len(todo):
            problems.append("todo: a path twice")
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


def printed_kit_forms(text, kit_sha256):
    """Every digest form in ``text`` (64 hex, or abbreviated) that shares the kit digest's first four hex or, when
    abbreviated, its printed suffix: a form with one wrong leading character is still collected, and then fails."""
    out = []
    for match in FORM.finditer(text or ""):
        form, head, tail = match.group(0), match.group(1), match.group(2)
        if tail is None and len(head) != 64:
            continue
        if (head[:4] == kit_sha256[:4] or (tail is not None and len(tail) >= 3 and kit_sha256.endswith(tail))) \
                and form not in out:
            out.append(form)
    return out


def _labelled_line(text, label):
    """The one line of an item that starts with the bullet ``- <label>`` (``Receipt:``, ``**Copy``), or None."""
    lines = [line for line in (text or "").split("\n") if re.match(rf"\s*- {re.escape(label)}", line)]
    return lines[0] if len(lines) == 1 else None


def public_problems(doc, run_state):
    """Every index field against RUN_STATE: each item exists once and its typed header carries the number and
    ``issued_epoch_s`` the row names, the issuer with status ISSUED; exactly one item ISSUES the span and exactly
    one prints its cloud copy; the Check's ``- **Copy`` line prints exactly the row's offload-manifest digest and
    file count; its ``- Receipt:`` line prints exactly the row's window and only the row's pin; the row lists every
    kit-digest form its two items print, and no other; and a filled pin list chains to RUN_STATE (custody_pins)."""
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
            if not _int(header.get("number")) or not _int(header.get("issued_epoch_s")) or \
                    header["number"] != number or header["issued_epoch_s"] != row[key]["issued_epoch_s"]:
                problems.append(f"{at}.{key}: item {number}'s typed header carries another number or issued_epoch_s")
            if key == "issue_item" and header.get("status") != "ISSUED":
                problems.append(f"{at}.issue_item: item {number}'s typed status is not ISSUED")
            texts[key] = text
        if len(texts) != 2:
            continue
        if row["attempt_id"] == PIECE1 and f"Roster {','.join(row['legs'])};" not in texts["issue_item"]:
            problems.append(f"{at}.legs: the issue item does not print this roster in this order")
        issuers = [n for n in sorted(items) if _issue_lines(items[n], row)]
        if issuers != [row["issue_item"]["number"]]:
            problems.append(f"{at}.issue_item: the items with an ISSUED line naming the span are {issuers}")
        offload = f"JouleWise-offload/{row['attempt_id']}`"
        copies = [n for n in sorted(items) if (line := _labelled_line(items[n], "**Copy")) and offload in line]
        if copies != [row["check_item"]["number"]]:
            problems.append(f"{at}.check_item: the items that print the span's cloud copy are {copies}")
        check = texts["check_item"]
        copy = _labelled_line(check, "**Copy")
        if copy is None or offload not in copy:
            problems.append(f"{at}: the Check item does not carry one '- **Copy' line naming the span's cloud copy")
        else:
            digests = re.findall(r"manifest sha256 `([^`]*)`", copy)
            counts = set(re.findall(r"(?<![0-9,])([0-9][0-9,]*) files", copy))
            if digests != [row["offload_manifest_sha256_printed"]]:
                problems.append(f"{at}: the copy line does not print exactly this offload-manifest digest")
            if counts != {str(row["offload_manifest_files_printed"])}:
                problems.append(f"{at}: the copy line does not print exactly this file count")
        receipt = _labelled_line(check, "Receipt:")
        if receipt is None:
            problems.append(f"{at}: the Check item does not carry one '- Receipt:' line")
        else:
            if re.findall(r"batch window `([^`]*)`", receipt) != [row["batch_window_check_printed"]]:
                problems.append(f"{at}: the receipt line does not print exactly this batch window")
            commits = re.findall(r"(?:frozen commit|pin|commit) `([0-9a-f]{7,40})`", receipt)
            if not commits or not all(row["frozen_pin"].startswith(commit) for commit in commits):
                problems.append(f"{at}: the receipt line does not assert this pin, and only it")
        listed = {(entry["item"], entry["text"]) for entry in row["kit_sha256_printed"]}
        found = {(row[key]["number"], form) for key in ("issue_item", "check_item")
                 for form in printed_kit_forms(texts[key], row["kit_sha256"])}
        if listed != found:
            problems.append(f"{at}.kit_sha256_printed: not every kit-digest form the two items print "
                            f"({len(found - listed)} unlisted, {len(listed - found)} not printed)")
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
    if isinstance(doc["pins"], dict) and doc["pins"].get("spans"):
        problems += [f"pins: {problem}" for problem in custody_pins.check_chain_problems(doc["pins"], run_state)]
    return problems


def manifest_digests(manifest):
    """{kit ID: sha256} for each kit a look manifest's ``kits`` list names exactly once with a 64-hex digest. A kit
    named twice, without a digest or not at all is absent here, and row 3 refuses its spans."""
    kits = manifest.get("kits") if isinstance(manifest, dict) else None
    entries = [entry for entry in (kits if isinstance(kits, list) else []) if isinstance(entry, dict)]
    named = [entry.get("kit_id") for entry in entries]           # counted before any shape filter
    return {entry["kit_id"]: entry["sha256"] for entry in entries
            if isinstance(entry.get("kit_id"), str) and named.count(entry["kit_id"]) == 1
            and set(entry) == {"kit_id", "sha256"} and _hex(entry["sha256"])}


def manifest_problems(doc, manifest):
    """Row 3's first half against a look manifest: the manifest's digest for each kit is the index's."""
    kits = manifest_digests(manifest)
    return [f"span_index: kit {kit_id}'s digest is not the manifest's" for kit_id in KITS
            if kits.get(kit_id) != next(row["kit_sha256"] for row in doc["span_index"] if row["kit_id"] == kit_id)]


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
    """One receipt as found: its directory's name, the bytes of ``runner_receipt.json`` in it, and the bytes of the
    span's offload manifest (the close-time SHA256SUMS). Either bytes is None when that file is missing, a symlink
    or not a regular file; row 7 then refuses the span."""
    directory: str
    receipt_bytes: bytes | None
    offload_manifest_bytes: bytes | None


def _refusal(span, row, shape):
    return {"span": span, "row": row, "shape": shape}


def _chain_failure(row, candidate, chain_entry):
    """Row 7, first: the inventory is the one the Check printed, and the receipt bytes are its entry. Returns a
    shape on the first failure, else None. Nothing of the receipt is parsed here."""
    if candidate.offload_manifest_bytes is None:
        return "the span's SHA256SUMS is missing, a symlink or not a regular file"
    if candidate.receipt_bytes is None:
        return f"{RECEIPT_ENTRY} is missing, a symlink or not a regular file"
    manifest_sha = hashlib.sha256(candidate.offload_manifest_bytes).hexdigest()
    if not printed_matches(row["offload_manifest_sha256_printed"], manifest_sha):
        return "the offload manifest's sha256 differs from the Check's printed digest"
    sums = chain_entry.get("sums_sha256") if isinstance(chain_entry, dict) else None
    if _hex(sums) and sums != manifest_sha:
        return "the offload manifest's sha256 is not the record's sums_sha256"
    try:
        entries = dict(custody_pins.parse_offload_manifest(candidate.offload_manifest_bytes))
    except custody_pins.PinRefusal:
        return "the offload manifest is not '<sha256>  ./<path>' lines, each path once"
    if RECEIPT_ENTRY not in entries:
        return f"{RECEIPT_ENTRY} is not an entry of the span's offload manifest"
    if entries[RECEIPT_ENTRY] != hashlib.sha256(candidate.receipt_bytes).hexdigest():
        return "the receipt bytes are not the offload manifest's entry for them"
    return None


def _receipt_gaps(receipt):
    """[(row, shape)] for each receipt member the seven rows read that is absent or of the wrong type."""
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
    if not isinstance(windows, list) or not windows or not all(isinstance(w, str) and WINDOW.fullmatch(w)
                                                               for w in windows):
        gaps.append((6, "absent field: batch_windows (a non-empty list of HH:MM-HH:MM windows)"))
    return gaps


def _match_one(row, kits, candidate, chain_entry):
    """([(row, shape)], detail) for one index row and its one candidate. Row 7 is decided first; the receipt is
    parsed only from bytes the public Check binds, and only those bytes are read for rows 2 to 6."""
    failed = []
    digest = kits.get(row["kit_id"])
    if digest is None:
        failed.append((3, "the manifest names no single digest for this kit"))
    elif digest != row["kit_sha256"]:
        failed.append((3, "the manifest's digest for this kit is not the row's"))
    chain = _chain_failure(row, candidate, chain_entry)
    if chain is not None:
        return failed + [(7, chain)], None
    try:
        receipt = strict_json(candidate.receipt_bytes)
    except ValueError:
        return failed + [(7, "the receipt bytes are not one strict JSON document")], None
    if not isinstance(receipt, dict):
        return failed + [(7, "the receipt is not a JSON object")], None
    gaps = _receipt_gaps(receipt)
    if gaps:
        return failed + gaps, None
    kit = receipt["kit"]
    if kit["campaign_id"] != row["kit_id"]:
        failed.append((2, "kit.campaign_id is not the row's kit"))
    if digest is not None and kit["sha256"] != digest:
        failed.append((3, "kit.sha256 is not the manifest's digest for this kit"))
    if not all(printed_matches(entry["text"], kit["sha256"]) for entry in row["kit_sha256_printed"]):
        failed.append((3, "kit.sha256 differs from a printed digest in a printed character"))
    if kit["frozen_commit"] != FROZEN_PIN or kit["frozen_commit"] != row["frozen_pin"]:
        failed.append((4, "kit.frozen_commit is not the kits' own pin in full"))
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
    detail = {"receipt_sha256": hashlib.sha256(candidate.receipt_bytes).hexdigest(),
              "offload_manifest_sha256": hashlib.sha256(candidate.offload_manifest_bytes).hexdigest(),
              "started_epoch_s": started, "batch_windows": list(receipt["batch_windows"]), "leg_rows": legs}
    return failed, detail


def project(doc, manifest, candidates):
    """(projection, []) when all 18 spans pass all seven rows and the legs are one to one; else (None, refusals).

    ``doc`` is a loaded input record, ``manifest`` the look manifest (its ``kits`` list) and ``candidates`` every
    receipt directory found, as ``Candidate`` objects. A refusal is ``{span, row, shape}``; ``span`` is an index
    attempt ID or ``candidate[N]``."""
    kits = manifest_digests(manifest)
    rows = doc["span_index"]
    refusals = []
    fits = {row["attempt_id"]: [] for row in rows}
    for number, candidate in enumerate(candidates):
        if not isinstance(candidate, Candidate) or not isinstance(candidate.directory, str) or not all(
                value is None or isinstance(value, bytes)
                for value in (candidate.receipt_bytes, candidate.offload_manifest_bytes)):
            refusals.append(_refusal(f"candidate[{number}]", 1, "not a directory name with receipt and inventory bytes"))
            continue
        hits = [row["attempt_id"] for row in rows if directory_fits(candidate.directory, row["attempt_id"])]
        if not hits:
            refusals.append(_refusal(f"candidate[{number}]", 1, "a receipt directory no index row fits"))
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
    held = {(row["kit_id"], leg) for row in rows for leg in row["legs"]}
    for row in rows:
        for leg in row["legs"]:
            owners = leg_owners.get((row["kit_id"], leg), [])
            if row["attempt_id"] in details and len(owners) != 1:
                refusals.append(_refusal(row["attempt_id"], "one-to-one",
                                         f"leg {leg} has a leg row in {len(owners)} receipts"))
    for key, owners in sorted(leg_owners.items()):
        if key not in held:
            refusals += [_refusal(owner, "one-to-one", "a leg row for a position no index row holds")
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


def _directory(path, dir_fd=None):
    """A descriptor for a real directory, never through a symlink at the last component."""
    return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dir_fd)


def _anchored_directory(path):
    """A descriptor for ``path`` opened one component at a time from ``/``, each with ``O_NOFOLLOW``: no symlink
    anywhere on the path (pass a resolved path; on macOS ``/tmp`` and ``/var`` are themselves symlinks)."""
    absolute = os.path.abspath(path)
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in [p for p in absolute.split("/") if p]:
            following = _directory(part, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = following
    except OSError:
        os.close(descriptor)
        raise
    return descriptor


def _read_at(dir_fd, name):
    """The bytes of regular file ``name`` in ``dir_fd``, opened without following a symlink and without blocking on
    a FIFO, or None for anything that is not a regular file."""
    try:
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return None
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            return handle.read()
    finally:
        os.close(descriptor)


def _holds_receipt(dir_fd, name):
    """Whether entry ``name`` is a real directory with a ``runner_receipt.json`` entry; reads no content."""
    try:
        if not stat.S_ISDIR(os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode):
            return False
        inner = _directory(name, dir_fd=dir_fd)
    except OSError:
        return False
    try:
        os.stat(RECEIPT_ENTRY, dir_fd=inner, follow_symlinks=False)
    except OSError:
        return False
    finally:
        os.close(inner)
    return True


def scan_root(doc, root, sums):
    """The candidates under a restore root, by census before any read. Each entry whose name fits an index row's
    attempt ID (row 1) is a candidate, whatever it is: its ``runner_receipt.json`` and ``<sums>/<attempt>.SHA256SUMS``
    are read (None when missing, a symlink or not a regular file). Any other entry that is a directory holding a
    ``runner_receipt.json`` is an unindexed receipt, a candidate that fits no row, and nothing in it is read. Every
    other entry (a file, a records directory) is ignored unread. Both directories are opened component by component
    with ``O_NOFOLLOW``."""
    attempts = [row["attempt_id"] for row in doc["span_index"]]
    try:
        root_fd = _anchored_directory(root)
    except OSError:
        raise Refused("root: not a real directory on a path without symlinks") from None
    sums_fd = None
    try:
        try:
            sums_fd = _anchored_directory(sums)
        except OSError:
            raise Refused("sums: not a real directory on a path without symlinks") from None
        with os.scandir(root_fd) as entries:
            names = sorted(entry.name for entry in entries)
        candidates = []
        for name in names:
            fitting = [attempt for attempt in attempts if directory_fits(name, attempt)]
            if not fitting:
                if _holds_receipt(root_fd, name):
                    candidates.append(Candidate(name, None, None))
                continue
            inventory = _read_at(sums_fd, f"{fitting[0]}.SHA256SUMS")
            try:
                span_fd = _directory(name, dir_fd=root_fd)
            except OSError:
                candidates.append(Candidate(name, None, inventory))
                continue
            try:
                candidates.append(Candidate(name, _read_at(span_fd, RECEIPT_ENTRY), inventory))
            finally:
                os.close(span_fd)
        return candidates
    finally:
        os.close(root_fd)
        if sums_fd is not None:
            os.close(sums_fd)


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
    three.add_argument("--root", required=True, help="the restore root: one directory per receipt, as named")
    three.add_argument("--sums", required=True, help="the inventories: <attempt ID>.SHA256SUMS")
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
        projection, refusals = project(doc, strict_json(_read(args.manifest)), scan_root(doc, args.root, args.sums))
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
