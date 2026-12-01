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

* ``record_problems`` checks the committed record's own structure (typed fields only; anything nested deeper than
  MAX_DEPTH or holding a string that is not UTF-8 is refused first). A final record must carry every pin, chain entry
  with its second records' provenance and a disposition computed from the comparisons that actually ran (no
  agreement before both sides exist), row-7 record whose path names its span, the draw's attestation item and the
  sample the module's procedure draws from its seed (and no record is final until the research lead approves that
  procedure: DRAW_RULING), and the record of the ruled Sol seat: every file it opened, by root and sha256 (under the
  restore root only the span's operational files, its receipt and leg records, RL-194 condition 5, and each of
  those), F01-F05 as five observations, each the classes found from that predicate's own vocabulary, a writer line
  at the pin and the operational files it was read from, its own check of each row-7 file's span and role, and its
  comparison of each sampled hand table with the desk-final. A contradiction, a failed row or a disagreement is a
  hold: legal in a draft, never in a final record. ``validate --final`` also runs ``public_problems``, since the
  draw's attestation and any corrected Check are public items.
* ``public_problems`` checks every index field against RUN_STATE's text and its typed items as the repository's own
  parser reads them (scripts/run_state_items.py): printed kit digests by their label (a closed list, a named kit
  in any versioned form binding its digest), the issue lines' pin, the receipt line's pin and kit, the copy's file
  count by its manifest clause, every copy bullet naming the cloud copy (quoted or not) counted, the piece-1
  signature by RS473 and the kit-03 eligibility by RS465, a corrected Check only in the RS593 bullet form of an
  issued lead item, and the draw's attestation, read whole. Each assertion is read from the clause it describes: the
  issue clause (the ISSUED line and the lines under it) for the pin and a kit label naming no kit, the Check
  heading's CHECK clause and the bullet the receipt line sits under for the span checked. Authority (a corrected
  Check, the draw) is judged in force at a documented verification epoch (verification_epoch) with the parser's
  expiry rule. It is for the lead and the review seat; stage 1 parses no prose and never calls it, and it runs only
  from a repository checkout (the parser is not in the installed package).
* ``project`` applies the seven rows to receipt metadata: the receipt's bytes, its directory name and the span's
  offload manifest. It opens no file itself and no energy, power, meter or transcript data.

The command line's ``project`` reads one restore root and one inventory directory, by census before any read: every
entry of the root that fits an attempt ID is a candidate, so a second fitting directory cannot be left out of a
hand-made list, and any other entry that is a symlink or a directory holding a receipt refuses as unindexed. Every
entry is inspected first, and one the census cannot stat, open or list refuses the whole run by its ordinal, whether
or not its name fits an attempt: it is never taken for an absent receipt. Each candidate's receipt is
``<root>/<directory as the launcher named it>/runner_receipt.json`` and its inventory
``<sums>/<attempt ID>.SHA256SUMS``, each spelled exactly (a case-insensitive volume would open another spelling).
Both directories are opened component by component from ``/``, a ``.`` or ``..`` in either argument refuses before
any normalization, and every open refuses a symlink and never blocks on a FIFO, so a path checked is the path read.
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
# RL-190 section 3.3's piece-1 hand-read, fixed from RS473 (typed number and epoch) and RS411 (the record it signs).
# The deviation line is the record's verbatim, so it cannot be reversed. It keeps kit eligibility and span issue
# apart (RS473's own line runs them together): every f2-inst-01 queue-b span (first RS449) and every f2-inst-02 span
# (first RS456) was issued before the signature; f2-inst-03 was made eligible before it (RS465), and its first span
# was issued after it (RS474). The record check proves each of these from the index's typed issue items, and
# verify-public proves RS465's eligibility and epoch and RS473's signature of RS411's record.
PIECE1_HAND_READ = {
    "attempt_id": PIECE1, "check_item": 411, "signed_item": 473, "signed_issued_epoch_s": 1795146711,
    "issued_before": {"f2-inst-01": 449, "f2-inst-02": 456}, "eligible_before": {"f2-inst-03": 465},
    "first_issued_after": {"f2-inst-03": 474},
    "deviation": "Signed late (RL-190 section 3.3): every span of f2-inst-01 queue b (the first issued by RS449) and "
                 "every span of f2-inst-02 (the first issued by RS456) was issued before the signature (RS473). "
                 "f2-inst-03 was made eligible before it (RS465), and its first span was issued after it (RS474). An "
                 "operational gate's order was missed; no blinding rule was touched."}
SPAN_ID_SOURCE = "issued_item"
RECEIPT_ENTRY = "runner_receipt.json"
# RL-230 section 5.2 (the once-only input record: "a Sol seat, if a Claude-family seat built the executor") and
# section 6.3 item 1 ("One Sol seat checks it"): the seat is Sol 6.2, of a family other than the Mythos-built lean
# executor's. Any other model, of any family, is refused.
BUILDER_FAMILY = "anthropic"
SEAT_FAMILIES = {"gpt-6.2-sol": "openai", "gpt-6.1-sol": "openai", "gemini-4-neon": "google",
                 "claude-opus-5-5": "anthropic", "claude-mythos-5-2": "anthropic", "claude-fable-5-2": "anthropic"}
RULED_SEAT_MODELS = ("gpt-6.2-sol",)
# The leg record the pin-A runner writes for every leg it runs (``2d347f721:scripts/cadence_legs_runner.py:435``,
# ``legs/<leg_id>/leg_record.json``). RL-194 condition 5: the once-only review opens receipts and leg records.
LEG_RECORD = "legs/{leg}/leg_record.json"
ROWS = (1, 2, 3, 4, 5, 6, 7)

RECORD_KEYS = ("schema", "look_id", "status", "rulings", "sources", "span_index", "arg_named_spans", "chain", "pins",
               "row7", "lost_positions", "review_record", "todo")
ROW_KEYS = ("attempt_id", "kit_id", "kit_sha256", "kit_sha256_printed", "frozen_pin", "legs", "issue_item",
            "check_item", "offload_manifest_sha256_printed", "offload_manifest_files_printed",
            "batch_window_check_printed")
ITEM_KEYS = ("number", "issued_epoch_s")
PRINTED_KEYS = ("item", "text")
CHAIN_KEYS = ("attempt_id", "sums_sha256", "sums_line_count", "marker_sha256", "marker_manifest_sha256",
              "marker_enc_sha256", "outer_sha256_lines", "original_directory", "witnesses")
# Each contemporaneous second record (RL-194a section 2 term 2): where it came from, and how it compares. A
# contradiction is recorded, never dropped, and holds the record from being final (it returns to the research lead).
WITNESSES = ("marker", "outer_sha256", "original_directory")
WITNESS_KEYS = ("source", "disposition")
DISPOSITIONS = ("agrees", "contradicts", "unavailable")
ROW7_KEYS = ("rule", "required_spans", "seed", "sample", "draw", "records", "piece1_hand_read")
ROW7_RECORD_KEYS = ("span_id", "q1", "desk_final", "hand_table")
ROW7_ROLES = ("q1", "desk_final", "hand_table")
FILE_REF_KEYS = ("path", "sha256", "selector")
SELECTOR_KEYS = ("field", "equals")
# The sample's draw (RLD:17264: "drawn by its own seed, stratified by kit and G0 shape, and always taken on a span
# with a redo, an exclusion or a schema change"). DRAW_PROCEDURE is the replayable procedure ``draw_sample``
# implements: the spans with an exclusion, and in each kit (every leg's G0 shape is ``own``, so the strata are the
# kits) the one other span whose sha256 of ``<procedure>|<seed>|<attempt ID>`` is least. It is PROPOSED: the
# research lead has not approved it, so DRAW_RULING is None and no record is final until a ruling is cited here. The
# seed itself is pinned by a public attestation item, which verify-public reads.
DRAW_KEYS = ("kind", "item")
DRAW_KINDS = ("attestation",)
DRAW_PROCEDURE = "lm-inst-01.row7-draw.v1"
DRAW_RULING = None
SAMPLE_LINE = re.compile(r"\s*- \*\*Row-7 sample\*\* \(seed `([0-9]+)`, procedure `([^`\n]+)`\): (.+)")
SAMPLE_ENTRY = re.compile(r"`([^`\n]+)`")
PIECE1_KEYS = ("attempt_id", "check_item", "signed_item", "signed_issued_epoch_s", "issued_before",
               "eligible_before", "first_issued_after", "deviation")
MAX_DEPTH = 32          # the record nests about seven deep; anything far deeper is refused, never recursed into
# The pin-A runner's receipt (2d347f721:scripts/cadence_legs_runner.py:318-323 and :396-397, written at :561) nests at
# most about seven containers deep: receipt, legs[], a leg row, attempts[] or summary, cell, span_reference, a value;
# a step's kept result adds about two. Sixteen is ample for that writer, and a receipt deeper is refused at row 7.
RECEIPT_MAX_DEPTH = 16
LOST_KEYS = ("attempt_id", "kit_id", "leg_id", "reason", "runner_flag", "check_item", "cause_items", "cause",
             "flag_before_read", "cell", "remaining_in_cell")
CELL_KEYS = ("nominal_prefill_tokens", "legs", "layout")
REVIEW_KEYS = ("header", "spans", "receipts", "sources", "hand_tables", "evidence")
REVIEW_HEADER_KEYS = ("pin_list_sha256", "seat_model", "seat_family", "command", "files_opened", "date")
REVIEW_SPAN_KEYS = ("span_id", "runner_commit", "close_item", "check_item", "offload_manifest_sha256",
                    "receipt_directory", "receipt_sha256", "rows")
PIN_KEYS = ("span_id", "runner_commit", "close_item", "check_item", "offload_manifest_sha256")
REVIEW_RECEIPT_KEYS = ("span_id", "F01", "F02", "F03", "F04", "F05", "verdict")
SHAPE_KEYS = ("classes", "shape", "writer", "files")
F_KEYS = ("F01", "F02", "F03", "F04", "F05")
# Each of F01-F05 is recorded as the classes of shape the seat found for that predicate, from the predicate's own
# closed vocabulary (RL-184 section 3.3, RLD:21131-21135, as RL-194 condition 5 and its record carry it: "bundle
# spelling class, soak_attempts state, attempt keys, history coherence, kind values"), (admissible, inadmissible).
# A class of another predicate is refused, so five placeholder sentences cannot stand for five observations, and the
# verdict is admissible exactly when every class found is an admissible one.
F_CLASSES = {
    "F01": (("relative_posix_path", "null_unrun_leg"), ("other_spelling",)),
    "F02": (("absent", "empty_no_soak_step", "populated"), ("empty_with_soak_step", "null", "other_state")),
    "F03": (("no_attempts", "exact_keys", "soak_rc_missing_not_accepted"),
            ("refused_missing", "other_keys", "soak_refusals_null")),
    "F04": (("no_history", "coherent"), ("incoherent", "over_retry_limit")),
    "F05": (("slope", "load", "not_recorded"), ("other_kind",)),
}
# The writers at the f2-inst spans' pin (FROZEN_PIN, every span's runner_commit) that produce receipt and leg-record
# members, each with its line count at that pin: a writer location is ``<path>:<line>`` in one of these files, at a
# line the file has at the pin. The runner writes the receipt and leg records; legs.py the leg summary and span
# result; r1_runtime.py the leg result whose members the leg record keeps (_RESULT_KEEP).
PINNED_WRITERS = {"scripts/cadence_legs_runner.py": 871, "joulewise/cadence/legs.py": 528,
                  "joulewise/align/apple/r1_runtime.py": 2527, "scripts/launch_cadence_span.py": 241}
# The seat's comparison of each sampled hand table with the automatic result it checks (the desk-final), by both
# files' sha256 (RLD:13104 "the lead's hand table and the desk agree"); a disagreement holds (RLD:17264).
HAND_TABLE_KEYS = ("span_id", "hand_table_sha256", "desk_final_sha256", "agreement")
AGREEMENTS = ("agrees", "disagrees")
# files_opened: every file the seat opened, by the root it was opened under (the restore root as ``project --root``
# reads it, the inventories as ``--sums`` does, and the row-7 evidence tree), its path there and its sha256.
OPENED_KEYS = ("root", "path", "sha256")
ROOTS = ("restore", "sums", "evidence")
# The seat's own check of one row-7 file: what it found inside the file, named by field. span_field is where the file
# names its span (for a shared file, the selector's field in the selected row); role_field the marker that makes it
# a Q1 record, a desk-final or a hand table. One role has one marker, and two roles never share one.
EVIDENCE_KEYS = ("span_id", "role", "path", "sha256", "span_field", "role_field")
FIELD_KEYS = ("field", "value")
REVIEW_SOURCE_KEYS = ("span_id", "desk_final_sha256", "desk_verdict", "seat_verdict")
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
WRITER = re.compile(r"(?P<path>[A-Za-z0-9_./-]+\.py):(?P<line>[1-9][0-9]*)")
STAMP = re.compile(r"[0-9]{8}T[0-9]{6}Z")
STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
# The closed list of labels under which RS406-RS482 print a kit digest, each matched against the text that ends
# where the digest form starts, on its line. A label that names a kit (group ``kit``, or group ``named`` in its
# versioned form ``f2-inst-01.v1.1``) binds the form to that kit; a named kit outside the index binds it to no index
# kit. A form that shares a kit digest's head or tail under any other label (``queue sha``) is a misattributed print.
KIT_LABELS = tuple(re.compile(pattern + r"$") for pattern in (
    r"\b[Kk]it `(?P<named>[^`\n]+)` \(sha256 `",                            # RS406 "kit `f2-inst-01.v1.1` (sha256 `"
    r"\b[Kk]it `(?P<named>[^`\n]+)` sha256 `",                              # RS449, RS453, RS465
    r"\b[Kk]it sha256 `",
    r"\b[Kk]it sha256 ",                                                    # RS472, unquoted
    r"\b[Kk]it sha `",
    r"\b[Kk]it sha \(`",
    r"\b[Kk]it sha ",                                                       # the check.sh template lines
    r"; kit `",                                                             # RS454, RS455 after the queue's sha
    r"\b[Kk]it and queue sha re-asserted \(`",
    r"\bSame kit and queue files as item [0-9]+ \(sha256 `",
    r'"\$KIT" \| cut -c1-64\)" = ',                                         # RS406's shasum line
    r"r\['kit'\]\['sha256'\] == '",                                         # RS406's receipt assertion
    r"\bLeaf diff against (?P<kit>f2-inst-0[1-3]) \(`",
    r"\bthe kit assertions changed to (?P<kit>f2-inst-0[1-3]): sha ",
    r"\bKit bytes from `[^`\n]+` \(`[0-9a-f]+`\) = the `[0-9a-f]+` working copy, sha `",
    r"/(?P<kit>f2-inst-0[1-3])\.v1\.1\.json`\), sha256 `",                   # RS474's kit path
))
NAMED_KIT = re.compile(r"(f2-inst-0[1-3])(?:\.v[0-9]+(?:\.[0-9]+)*)?(?:\.json)?")
KIT_TOKEN = re.compile(r"(?<![0-9a-z-])(f2-inst-0[1-3])(?![0-9])")
# A pin the issue clause asserts (RS406's heading: "detached pin `2d347f72...`"), quoted or not, each a prefix of the
# kits' own; the receipt line's commit the same way.
PIN_ASSERTION = re.compile(r"\b(?:pin A|pin|frozen commit|detached at|runner) `?([0-9a-f]{7,40})(?![0-9A-Za-z_])")
RECEIPT_COMMIT = re.compile(r"\b(?:frozen commit|pin|commit) `?([0-9a-f]{7,40})(?![0-9A-Za-z_])")
# A campaign or kit the receipt line names, captured whole (``f2-inst-04``, ``f2-stab-15``), and the token after the
# word ``campaign``, whatever its form: each must be the row's kit.
CAMPAIGN_TOKEN = re.compile(r"(?<![0-9A-Za-z-])(f2-[a-z]+-[0-9]+)(?![0-9])")
CAMPAIGN_WORD = re.compile(r"\bcampaign(?:_id)?\s+`?([^\s`,;()]+)")
# A Check heading's clause for its span: ``f2-inst-02-l005-l006 CHECK`` (piece 1: ``(item 406) CHECK``).
CHECK_CLAUSE = re.compile(r"(?<![0-9a-z-])(f2-inst-0[1-3]-l0[0-9]{2}(?:-l0[0-9]{2}){0,2})(?: \(item [0-9]+\))? CHECK\b")
# The Check's copy bullet states the manifest's file count in one clause (RS411 "of the span, 124 files", the rest
# "manifest 90 files"); a count under another noun ("archive 90 files") is not the manifest's.
COPY_COUNT = re.compile(r"\bencrypted cloud offload(?: of the span)?, (?:manifest )?([0-9][0-9,]*) files\b")
COPY_LINE = re.compile(r"\s*- \*\*Copy\b")
# The item states its typed status; an item owned by the lead whose replayed state is one of these is in force.
IN_FORCE = ("ISSUED", "ARMED", "CLOSED")
# A corrected Check (RL-195 section 2.1): the later lead item prints the span's inventory digest in full on one
# bullet that names the span, its attempt, its close and its file count, under the label "offload manifest" (the
# RS593 form). Nothing else is accepted as a corrected check_item.
ADDENDUM_LINE = re.compile(r"\s*- \*\*(?P<label>[^*\n]+)\*\* \(attempt `(?P<attempt>[^`\n]+)`, close RS(?P<close>[0-9]+), "
                           r"(?P<files>[0-9][0-9,]*) files\): offload manifest `(?P<digest>[0-9a-f]{64})`")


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


_JSON_STRING = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"', re.S)
_JSON_BRACKET = re.compile(r"[\[\]{}]")


def _bracket_depth_exceeds(text, limit):
    """Whether ``text`` opens more than ``limit`` arrays and objects inside one another, counted outside strings
    before any decoding, so the limit holds whatever the interpreter's decoder would accept."""
    depth = 0
    for match in _JSON_BRACKET.finditer(_JSON_STRING.sub('""', text)):
        if match.group(0) in "[{":
            depth += 1
            if depth > limit:
                return True
        else:
            depth -= 1
    return False


def _unencodable(value):
    """Whether any string in ``value`` (member name or value) is not encodable as UTF-8 (a lone surrogate from a
    ``\\ud800`` escape). Iterative, so it cannot recurse."""
    stack = [value]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            stack.extend(node)
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, str):
            try:
                node.encode("utf-8")
            except UnicodeEncodeError:
                return True
    return False


def strict_json(raw, *, max_depth=MAX_DEPTH):
    """One JSON document from bytes, under explicit limits: UTF-8; at most ``max_depth`` arrays and objects inside
    one another (counted before decoding); no duplicate member; no NaN, infinity or number that overflows a float
    (``1e1000``); an integer of at most the interpreter's digit limit; no string that is not UTF-8 encodable (a lone
    surrogate). Raises ValueError. Records are read under MAX_DEPTH, receipts under RECEIPT_MAX_DEPTH."""
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError("duplicate member")
            out[key] = value
        return out

    def constant(value):
        raise ValueError(f"non-finite number {value}")

    def finite(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError("a number that overflows a float")
        return value
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("not UTF-8") from None
    if _bracket_depth_exceeds(text, max_depth):
        raise ValueError(f"nested deeper than {max_depth}")
    try:
        doc = json.loads(text, object_pairs_hook=unique, parse_constant=constant, parse_float=finite)
    except RecursionError:
        raise ValueError("nested too deeply") from None
    if _unencodable(doc):
        raise ValueError("a string that is not encodable as UTF-8")
    return doc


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


def _same(a, b):
    """Equality of two JSON values with their types: 1.0 is not 1, and True is not 1."""
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def _shape_problem(value):
    """A problem if ``value`` nests deeper than MAX_DEPTH or holds a string (member name or value) that is not
    encodable as UTF-8 (a lone surrogate from a ``\\ud800`` escape), else None. Iterative, so it cannot recurse."""
    stack = [(value, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > MAX_DEPTH:
            return f"record: nested deeper than {MAX_DEPTH}"
        if isinstance(node, dict):
            keys = list(node)
            stack.extend((key, depth + 1) for key in keys)
            stack.extend((node[key], depth + 1) for key in keys)
        elif isinstance(node, list):
            stack.extend((entry, depth + 1) for entry in node)
        elif isinstance(node, str):
            try:
                node.encode("utf-8")
            except UnicodeEncodeError:
                return "record: a string that is not encodable as UTF-8"
    return None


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


def _chain_problems(doc, rows, holds):
    chain = doc["chain"]
    if not isinstance(chain, list) or len(chain) != len(rows):
        return ["chain: one entry per index row, in index order"]
    problems = []
    review = doc["review_record"]
    review_spans = review.get("spans") if isinstance(review, dict) else None
    review_directories = {span["span_id"]: span.get("receipt_directory") for span in review_spans
                          if isinstance(span, dict) and isinstance(span.get("span_id"), str)} \
        if isinstance(review_spans, list) else {}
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
        outer, outer_digests = entry["outer_sha256_lines"], None
        if outer not in (TODO_MAGISTRATE, MISSING):
            if not (isinstance(outer, list) and len(outer) == 2 and all(
                    isinstance(line, str) and OUTER_LINE.fullmatch(line) for line in outer)):
                problems.append(f"{at}.outer_sha256_lines: the two '<sha256>  <name>' lines, {MISSING} or "
                                f"{TODO_MAGISTRATE}")
            elif not {OUTER_LINE.fullmatch(line).group(2) for line in outer} == {
                    f"{row['attempt_id']}.SHA256SUMS", f"{row['attempt_id']}.tgz.enc"}:
                problems.append(f"{at}.outer_sha256_lines: one line for <plan>.SHA256SUMS and one for <plan>.tgz.enc")
            else:
                outer_digests = {OUTER_LINE.fullmatch(line).group(2)[len(row["attempt_id"]):]:
                                 OUTER_LINE.fullmatch(line).group(1) for line in outer}
        original = entry["original_directory"]
        if original not in (TODO_MAGISTRATE, GONE, MISSING) and not directory_fits(original, row["attempt_id"]):
            problems.append(f"{at}.original_directory: a directory name row 1 admits, {GONE}, {MISSING} or "
                            f"{TODO_MAGISTRATE}")
        if _disagree(entry["marker_manifest_sha256"], sums) or (
                outer_digests is not None and _disagree(outer_digests.get(".SHA256SUMS"), sums)):
            holds.append(f"{at}: a second record differs from the inventory's digest; the span returns to the "
                         "research lead (RL-194a section 2)")
        problems += _witness_problems(entry, at, outer_digests, review_directories.get(row["attempt_id"]), holds)
    return problems


def _disagree(a, b):
    """Two second-record digests contradict only when both are 64 hex and differ."""
    return _hex(a) and _hex(b) and a != b


def _witness_problems(entry, at, outer_digests, review_directory, holds):
    """Each second record's provenance and disposition (RL-194a section 2 term 2; RL-195 section 2.2 for
    ``outer.sha256``, a citation only). The disposition is computed from the comparisons the record's own values let
    run: ``contradicts`` if any that ran differs, ``agrees`` only if the witness's primary comparison ran (the
    marker's manifest digest, or the outer file's SHA256SUMS line, against sums_sha256; the original directory
    against the reviewed one), else ``unavailable``, which needs its cited source like any other. So neither a
    contradiction nor a comparison that never ran can be recorded as agreement; a contradiction is a hold."""
    witnesses = entry["witnesses"]
    if witnesses == TODO_MAGISTRATE:
        return []
    if not _exact(witnesses, WITNESSES) or not all(
            _exact(w, WITNESS_KEYS) and _text(w["source"]) and w["disposition"] in DISPOSITIONS
            for w in witnesses.values()):
        return [f"{at}.witnesses: exactly {', '.join(WITNESSES)}, each {{source, disposition}} with a source cite and "
                f"a disposition of {', '.join(DISPOSITIONS)}, or {TODO_MAGISTRATE}"]
    sums, enc = entry["sums_sha256"], entry["marker_enc_sha256"]
    outer_sums, outer_enc = (outer_digests or {}).get(".SHA256SUMS"), (outer_digests or {}).get(".tgz.enc")

    def compared(primary, *others):
        ran = [(a, b) for a, b in (primary, *others) if _hex(a) and _hex(b)]
        if any(a != b for a, b in ran):
            return "contradicts"
        return "agrees" if _hex(primary[0]) and _hex(primary[1]) else "unavailable"
    computed = {}
    if entry["marker_sha256"] == MISSING:
        computed["marker"] = "unavailable"
    elif entry["marker_sha256"] != TODO_MAGISTRATE:
        computed["marker"] = compared((entry["marker_manifest_sha256"], sums), (enc, outer_enc))
    if entry["outer_sha256_lines"] == MISSING:
        computed["outer_sha256"] = "unavailable"
    elif outer_digests is not None:
        computed["outer_sha256"] = compared((outer_sums, sums), (outer_enc, enc))
    original = entry["original_directory"]
    if original in (GONE, MISSING):
        computed["original_directory"] = "unavailable"
    elif original != TODO_MAGISTRATE and isinstance(original, str):
        # Agreement needs both names: until the review seat records the directory it read, nothing was compared.
        computed["original_directory"] = ("unavailable" if not isinstance(review_directory, str)
                                          else "contradicts" if review_directory != original else "agrees")
    problems = []
    for name in WITNESSES:
        recorded = witnesses[name]["disposition"]
        if name in computed and recorded != computed[name]:
            problems.append(f"{at}.witnesses.{name}: recorded {recorded}, but the record's values make it "
                            f"{computed[name]}")
        if recorded == "contradicts" or computed.get(name) == "contradicts":
            holds.append(f"{at}.witnesses.{name}: a second record contradicts the binding record; the span returns "
                         "to the research lead (RL-194a section 2)")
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


def _file_ref(value, span_id):
    """A row-7 evidence reference: {path, sha256, selector}. ``selector`` is null for a file that is this span's
    alone, or {field, equals} naming the row of a shared file whose ``field`` equals this span's ID."""
    if not _exact(value, FILE_REF_KEYS) or not custody_pins.safe_relative(value["path"]) or not _hex(value["sha256"]):
        return False
    selector = value["selector"]
    return selector is None or (_exact(selector, SELECTOR_KEYS) and _text(selector["field"])
                                and selector["equals"] == span_id)


def named_attempts(path, attempts):
    """The index attempt IDs a path names, each as a whole token (``desk-<attempt>/RESULT.json``,
    ``q1/<attempt>.json``): an attempt ID bounded by a character that is not a lowercase letter or digit."""
    return {attempt for attempt in attempts
            if re.search(rf"(?<![0-9a-z]){re.escape(attempt)}(?![0-9a-z])", path) is not None}


def _evidence_problems(records, attempts):
    """Each reference is bound to its span and role: one path is one file (one sha256) and one file is one path
    (equal bytes under two paths are refused); a file serves one role only (a Q1 record is not a desk-final); a file
    of one span names that span's attempt ID in its path, as the desk and Q1 records do
    (``desk-<attempt>/RESULT.json``, ``q1/<attempt>.json``), and names no other; a file that serves more than one
    span names none and selects each span's row by a selector, and no two references select the same row. The seat's
    record of what each file holds (review_record.evidence) is checked against these references in
    _review_problems."""
    problems, by_path, by_sha = [], {}, {}
    for record in records:
        for role in ROW7_ROLES:
            ref = record[role]
            if ref is not None:
                by_path.setdefault(ref["path"], []).append((role, record["span_id"], ref))
                by_sha.setdefault(ref["sha256"], set()).add(ref["path"])
                named = named_attempts(ref["path"], attempts)
                if ref["selector"] is None and named != {record["span_id"]}:
                    problems.append("row7.records: a file of one span whose path does not name that span's attempt "
                                    "ID, and no other")
                elif ref["selector"] is not None and not named <= {record["span_id"]}:
                    problems.append("row7.records: a selected file whose path names another span's attempt ID")
    if any(len(paths) > 1 for paths in by_sha.values()):
        problems.append("row7.records: one sha256 named under two paths (one file is one path)")
    for path, uses in sorted(by_path.items()):
        if len({ref["sha256"] for _, _, ref in uses}) > 1:
            problems.append("row7.records: one path named with two sha256 values")
        if len({role for role, _, _ in uses}) > 1:
            problems.append("row7.records: one file named for two roles (Q1, desk-final, hand table)")
        if len(uses) > 1 and any(ref["selector"] is None for _, _, ref in uses):
            problems.append("row7.records: a file shared by two spans without a row selector on each reference")
        if len(uses) > 1 and len({span for _, span, _ in uses}) > 1 and named_attempts(path, attempts):
            problems.append("row7.records: a file shared by two spans whose path names an attempt ID")
        keys = [(ref["selector"]["field"], ref["selector"]["equals"]) for _, _, ref in uses if ref["selector"]]
        if len(set(keys)) != len(keys):
            problems.append("row7.records: two references select the same row of one file")
    return sorted(set(problems))


def draw_sample(seed, rows):
    """DRAW_PROCEDURE, replayable from the seed and the index alone: every span with an exclusion (LOST), and in each
    kit the one span without one whose sha256 of ``<DRAW_PROCEDURE>|<seed>|<attempt ID>`` (UTF-8, hex) is least;
    returned in index order. PROPOSED until DRAW_RULING cites the research lead's approval."""
    required = {lost["attempt_id"] for lost in LOST}
    chosen = set(required)
    for kit_id in KITS:
        pool = [row["attempt_id"] for row in rows if row["kit_id"] == kit_id and row["attempt_id"] not in required]
        if pool:
            chosen.add(min(pool, key=lambda attempt: hashlib.sha256(
                f"{DRAW_PROCEDURE}|{seed}|{attempt}".encode("utf-8")).hexdigest()))
    return [row["attempt_id"] for row in rows if row["attempt_id"] in chosen]


def _piece1_record_problems(piece, rows):
    """The piece-1 deviation's cited events, from the index's typed issue items: every span of each kit named in
    ``issued_before`` (for f2-inst-01, queue b: its spans after piece 1) was issued before the signature, the first by
    the item named; the kit named in ``first_issued_after`` had its first span issued after it, by the item named."""
    problems = []
    signed, epoch = piece["signed_item"], piece["signed_issued_epoch_s"]
    for kit_id, first in piece["issued_before"].items():
        mine = [row["issue_item"] for row in rows if row["kit_id"] == kit_id and row["attempt_id"] != PIECE1]
        if not mine or min(item["number"] for item in mine) != first or not all(
                item["number"] < signed and item["issued_epoch_s"] < epoch for item in mine):
            problems.append(f"row7.piece1_hand_read: not every {kit_id} span was issued before the signature, the "
                            f"first by RS{first}")
    for kit_id, first in piece["first_issued_after"].items():
        mine = [row["issue_item"] for row in rows if row["kit_id"] == kit_id]
        if not mine or min(item["number"] for item in mine) != first or not all(
                item["number"] > signed and item["issued_epoch_s"] > epoch for item in mine):
            problems.append(f"row7.piece1_hand_read: {kit_id}'s first span was not issued after the signature, by "
                            f"RS{first}")
    return problems


def _row7_problems(doc, rows, final):
    """RL-179 register row 7 (RLD:18914): a Q1 record and desk-final for every span, and the hand table for the sample
    RL-230 section 6.3 item 1 draws by seed, stratified by kit and G0 shape, always with the two excluded spans.
    Every leg of the three kits has G0 shape ``own`` (the kit files), so the strata are the kits. The draw itself is
    pinned by a public attestation item (``draw``), which verify-public reads; a final record carries it."""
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
    elif sample != TODO_LEAD and _int(row7["seed"]) and sample != draw_sample(row7["seed"], rows):
        problems.append(f"row7.sample: not the sample {DRAW_PROCEDURE} draws from this seed (draw_sample)")
    if final and DRAW_RULING is None:
        problems.append(f"row7.draw: the draw procedure {DRAW_PROCEDURE} awaits the research lead's approval "
                        "(RLD:17264); no record is final before DRAW_RULING cites it")
    draw = row7["draw"]
    if draw != TODO_LEAD and not (_exact(draw, DRAW_KEYS) and draw["kind"] in DRAW_KINDS
                                  and _exact(draw["item"], ITEM_KEYS) and _int(draw["item"]["number"], 1)
                                  and _int(draw["item"]["issued_epoch_s"], 1)):
        problems.append("row7.draw: {kind: attestation, item: {number, issued_epoch_s}}, the public item that prints "
                        f"the seed and the drawn sample, or {TODO_LEAD}")
    elif draw != TODO_LEAD and (row7["seed"] == TODO_LEAD or sample == TODO_LEAD):
        problems.append("row7.draw: an attestation pins a seed and a sample, so neither is left open")
    records = row7["records"]
    if records != TODO_LEAD:
        shaped = isinstance(records, list) and all(
            _exact(r, ROW7_RECORD_KEYS) and isinstance(r["span_id"], str) and _file_ref(r["q1"], r["span_id"])
            and _file_ref(r["desk_final"], r["span_id"])
            and (r["hand_table"] is None or _file_ref(r["hand_table"], r["span_id"])) for r in records)
        if not shaped:
            problems.append("row7.records: per index span its Q1 record and desk-final, each {path, sha256, selector} "
                            "with selector null or {field, equals: the span ID}, and its hand table or null, or "
                            f"{TODO_LEAD}")
        elif [r["span_id"] for r in records] != attempts:
            problems.append("row7.records: one record per index span, in index order")
        elif not sample_ok or [r["span_id"] for r in records if r["hand_table"] is not None] != sample:
            problems.append("row7.records: a hand table for exactly the sampled spans")
        else:
            problems += _evidence_problems(records, attempts)
    piece = row7["piece1_hand_read"]
    if not _same(piece, PIECE1_HAND_READ):
        problems.append("row7.piece1_hand_read: exactly the module's entry, verbatim and with its types (RS473 signs "
                        "RS411's record, late; RL-190 section 3.3)")
    elif not any(row["attempt_id"] == PIECE1 and row["check_item"]["number"] == piece["check_item"] for row in rows):
        problems.append("row7.piece1_hand_read: piece 1's Check item is not the index's")
    else:
        problems += _piece1_record_problems(piece, rows)
    return problems


def _lost_problems(doc, rows):
    """RL-193 section 6's four owed lines for the two lost positions, as the module fixes them from public text."""
    lost = doc["lost_positions"]
    if not _same(lost, [dict(entry) for entry in LOST]):
        return ["lost_positions: exactly the two ruled entries (RL-193 section 6), verbatim: f2-inst-02 L005 and "
                "f2-inst-03 L007 with their flag, Check, cause items, sentences, cell and remaining count"]
    by_attempt = {row["attempt_id"]: row for row in rows}
    return [f"lost_positions: {entry['leg_id']} is not a leg of its index row" for entry in lost
            if entry["leg_id"] not in by_attempt.get(entry["attempt_id"], {}).get("legs", [])]


def operational_files(row):
    """The files of a span the once-only review may open under the restore root (RL-194 condition 5: "operational
    files only (receipts, leg records, path strings). Streams are bound by hash and are not opened by the seat"): the
    pin-A runner's receipt and the leg record it writes for each of the span's legs. Pin membership is not enough:
    the pin inventory also covers the streams."""
    return {RECEIPT_ENTRY} | {LEG_RECORD.format(leg=leg) for leg in row["legs"]}


def _opened_problems(header, review, doc, rows, spans_ok, evidence):
    """files_opened against what the seat had to open (RL-194 conditions 1 and 5): each entry is {root, path, sha256}.
    Under ``restore`` a path is ``<receipt_directory>/<pinned path>``, its sha256 that pin's, and the pinned path one
    of the span's operational files (operational_files), so the seat opened no stream; under ``sums`` it is
    ``<attempt>.SHA256SUMS`` with the span's offload digest; under ``evidence`` a row-7 reference with its sha256.
    Every span's receipt, inventory and the leg record of each of its legs must be listed, and every row-7 file.
    Returns (problems, {span ID: set of restore paths opened}); only operational files are in that map, so F01-F05
    can cite nothing else."""
    opened = header["files_opened"]
    if not all(_exact(f, OPENED_KEYS) and f["root"] in ROOTS and custody_pins.safe_relative(f["path"])
               and _hex(f["sha256"]) for f in opened):
        return [f"review_record.header.files_opened: each {{root, path, sha256}}, root one of {', '.join(ROOTS)}"], {}
    if len({(f["root"], f["path"]) for f in opened}) != len(opened):
        return ["review_record.header.files_opened: a file twice"], {}
    problems, by_span = [], {}
    pins = doc["pins"]["spans"] if isinstance(doc["pins"], dict) and isinstance(doc["pins"].get("spans"), list) else []
    pin_files = {span["span_id"]: {f["path"]: f.get("sha256") for f in span["files"]} for span in pins}
    pin_digest = {span["span_id"]: span.get("offload_manifest_sha256") for span in pins}
    directories = {span["receipt_directory"]: span["span_id"] for span in review["spans"]} if spans_ok else {}
    refs = {(ref["path"], ref["sha256"]) for r in (evidence or {}).values() for ref in (r[role] for role in ROW7_ROLES)
            if isinstance(ref, dict)}
    row_of = {row["attempt_id"]: row for row in rows}
    unpinned = streams = 0
    for entry in opened:
        root, path, sha = entry["root"], entry["path"], entry["sha256"]
        if root == "restore":
            directory, _, inner = path.partition("/")
            span_id = directories.get(directory)
            if span_id is None or pin_files.get(span_id, {}).get(inner) != sha:
                unpinned += 1
            elif inner not in operational_files(row_of[span_id]):
                streams += 1
            else:
                by_span.setdefault(span_id, set()).add(path)
        elif root == "sums":
            span_id = path[:-len(".SHA256SUMS")] if path.endswith(".SHA256SUMS") else None
            if span_id not in pin_digest or pin_digest[span_id] != sha:
                unpinned += 1
        elif (path, sha) not in refs:
            unpinned += 1
    if unpinned:
        problems.append(f"review_record.header.files_opened: {unpinned} file(s) that are not a pinned file of a "
                        "reviewed span, its inventory or a row-7 reference, with that sha256 (RL-194 condition 1)")
    if streams:
        problems.append(f"review_record.header.files_opened: {streams} pinned file(s) that are not operational (the "
                        f"receipt or a leg's {LEG_RECORD}); streams are bound by hash and not opened by the seat "
                        "(RL-194 condition 5)")
    if spans_ok:
        sums_opened = {f["path"] for f in opened if f["root"] == "sums"}
        short = 0
        for span, row in zip(review["spans"], rows):
            need = {f"{span['receipt_directory']}/{RECEIPT_ENTRY}"} | {
                f"{span['receipt_directory']}/{LEG_RECORD.format(leg=leg)}" for leg in row["legs"]}
            if not need <= by_span.get(span["span_id"], set()) or f"{span['span_id']}.SHA256SUMS" not in sums_opened:
                short += 1
        if short:
            problems.append(f"review_record.header.files_opened: {short} span(s) without the receipt, its inventory "
                            f"and the leg record ({LEG_RECORD}) of each leg (RL-194 condition 5)")
    if evidence is not None and not {path for path, _ in refs} <= {f["path"] for f in opened if f["root"] == "evidence"}:
        problems.append("review_record.header.files_opened: every row-7 Q1 record, desk-final and hand table the seat "
                        "compared, under root evidence")
    return problems, by_span


def _seat_evidence_problems(review, evidence):
    """The seat's own check of each row-7 file (review_record.evidence): one entry per reference, in record order
    (span, then q1, desk_final, hand_table), with the reference's path and sha256, the field where the file names its
    span (value the span ID; for a selected row, the selector's field) and the field that marks its role. Each role
    has one marker and no two roles share one, so a desk-final named as another span's or as a Q1 record is refused."""
    entries = review["evidence"]
    refs = [(span_id, role, record[role]) for span_id, record in evidence.items() for role in ROW7_ROLES
            if record[role] is not None]
    if not isinstance(entries, list) or not all(
            _exact(e, EVIDENCE_KEYS) and e["role"] in ROW7_ROLES and all(
                _exact(e[k], FIELD_KEYS) and _text(e[k]["field"]) and _text(e[k]["value"])
                for k in ("span_field", "role_field")) for e in entries):
        return ["review_record.evidence: per row-7 reference {span_id, role, path, sha256, span_field, role_field}, "
                "each field {field, value}"]
    if [(e["span_id"], e["role"]) for e in entries] != [(span_id, role) for span_id, role, _ in refs]:
        return ["review_record.evidence: one entry per row-7 reference, in record order"]
    problems = []
    unbound = 0
    for entry, (span_id, role, ref) in zip(entries, refs):
        if entry["path"] != ref["path"] or entry["sha256"] != ref["sha256"] or entry["span_field"]["value"] != span_id \
                or (ref["selector"] is not None and entry["span_field"]["field"] != ref["selector"]["field"]):
            unbound += 1
    if unbound:
        problems.append(f"review_record.evidence: {unbound} reference(s) whose file the seat did not find to be that "
                        "span's (path, sha256, the span its field names)")
    markers = {}
    for entry in entries:
        markers.setdefault(entry["role"], set()).add((entry["role_field"]["field"], entry["role_field"]["value"]))
    if any(len(found) != 1 for found in markers.values()) or len(set().union(*markers.values())) != len(markers):
        problems.append("review_record.evidence: each role has one marker the seat read, and no two roles share one")
    return problems


def _hand_table_problems(review, evidence, holds):
    """The seat's comparison of each sampled hand table with the automatic result (review_record.hand_tables): one
    entry per row-7 record that has a hand table, in record order, naming by sha256 the two files it compared, row 7's
    hand table and desk-final for that span, and whether they agree. A disagreement holds (RLD:17264); an entry that
    compares other files, or a sampled table with no comparison, is refused."""
    entries = review["hand_tables"]
    expected = [(span_id, r["hand_table"]["sha256"], r["desk_final"]["sha256"]) for span_id, r in evidence.items()
                if r["hand_table"] is not None]
    if not isinstance(entries, list) or not all(
            _exact(e, HAND_TABLE_KEYS) and isinstance(e["span_id"], str) and e["agreement"] in AGREEMENTS
            for e in entries):
        return ["review_record.hand_tables: per sampled span {span_id, hand_table_sha256, desk_final_sha256, "
                f"agreement: {' or '.join(AGREEMENTS)}}}"]
    if [e["span_id"] for e in entries] != [span_id for span_id, _, _ in expected]:
        return ["review_record.hand_tables: one comparison per sampled hand table, in record order"]
    problems = []
    unbound = sum(1 for e, (_, hand, desk) in zip(entries, expected)
                  if e["hand_table_sha256"] != hand or e["desk_final_sha256"] != desk)
    if unbound:
        problems.append(f"review_record.hand_tables: {unbound} comparison(s) not of that span's row-7 hand table and "
                        "desk-final")
    if any(e["agreement"] != "agrees" for e in entries):
        holds.append("review_record.hand_tables: a hand table disagrees with the automatic result; it holds and comes "
                     "to the research lead (RLD:17264, RLD:18696)")
    return problems


def _review_problems(doc, rows, final, holds):
    """RL-194's record (the 'record (3) produces') and RL-230 section 1.3's result per span: header, per span (its pin
    entry and the seven rows as the seat found them, bound to the receipt and inventory digests), per receipt (F01 to
    F05 each with the classes and shape found, the writer's file and line at the pin and the operational files it was
    read from, and the verdict those classes make), the comparison of each sampled hand table with the desk-final,
    per source of the closed roster (the desk-final the seat compared, by its sha256, with the desk-final's verdict and
    the seat's side by side), and the seat's check of each row-7 file. The seat is the ruled Sol seat (RL-230 sections
    5.2 and 6.3), and files_opened lists every file it opened (_opened_problems). A shape error is a problem in any
    record; an inadmissible receipt, a failed row or a disagreement is a hold, and holds keep a record from final."""
    review = doc["review_record"]
    if review == TODO_REVIEW_SEAT and not final:
        return []
    if not _exact(review, REVIEW_KEYS):
        return [f"review_record: exactly the members {', '.join(REVIEW_KEYS)}"]
    problems = []
    header = review["header"]
    header_ok = (_exact(header, REVIEW_HEADER_KEYS) and _hex(header["pin_list_sha256"])
                 and all(_text(header[k]) for k in ("seat_model", "seat_family", "command", "date"))
                 and isinstance(header["files_opened"], list) and bool(header["files_opened"]))
    if not header_ok:
        problems.append("review_record.header: pin_list_sha256, seat_model, seat_family, command, a non-empty "
                        "files_opened, date")
    else:
        family = SEAT_FAMILIES.get(header["seat_model"])
        if family is None or header["seat_family"] != family:
            problems.append("review_record.header: seat_model a known model ID and seat_family its family "
                            f"({', '.join(sorted(SEAT_FAMILIES))})")
        elif family == BUILDER_FAMILY:
            problems.append("review_record.header.seat_family: not the executor builder's family (RL-230 section 5.2)")
        elif header["seat_model"] not in RULED_SEAT_MODELS:
            problems.append(f"review_record.header.seat_model: the ruled seat, {' or '.join(RULED_SEAT_MODELS)} "
                            "(RL-230 sections 5.2 and 6.3 item 1)")
        if not isinstance(doc["pins"], dict) or header["pin_list_sha256"] != canonical_sha256(doc["pins"]):
            problems.append("review_record.header.pin_list_sha256: the canonical sha256 of this record's pins")
    attempts = [row["attempt_id"] for row in rows]
    pins = doc["pins"]["spans"] if isinstance(doc["pins"], dict) and isinstance(doc["pins"].get("spans"), list) else []
    pin_of = {span["span_id"]: span for span in pins if isinstance(span, dict) and isinstance(span.get("span_id"), str)}
    spans = review["spans"]
    spans_ok = (isinstance(spans, list) and all(_exact(s, REVIEW_SPAN_KEYS) for s in spans)
                and [s["span_id"] for s in spans] == attempts)
    if not spans_ok:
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
    pins_ok = all(isinstance(span, dict) and isinstance(span.get("span_id"), str) and isinstance(span.get("files"), list)
                  and all(isinstance(f, dict) and isinstance(f.get("path"), str) for f in span["files"])
                  for span in pins)
    records = doc["row7"].get("records") if isinstance(doc["row7"], dict) else None
    evidence = {r["span_id"]: r for r in records if _exact(r, ROW7_RECORD_KEYS) and isinstance(r["span_id"], str)
                and all(r[role] is None or _file_ref(r[role], r["span_id"]) for role in ROW7_ROLES)} \
        if isinstance(records, list) else None
    by_span = {}
    if header_ok:
        if not pins_ok or not spans_ok or not all(isinstance(s["receipt_directory"], str) for s in spans):
            problems.append("review_record.header.files_opened: not checked, the pins or spans are malformed")
        else:
            found, by_span = _opened_problems(header, review, doc, rows, spans_ok, evidence)
            problems += found
    receipts = review["receipts"]
    receipts_ok = isinstance(receipts, list) and all(
        _exact(r, REVIEW_RECEIPT_KEYS) and r["verdict"] in VERDICTS and all(
            _exact(r[f], SHAPE_KEYS) and _text(r[f]["shape"]) and isinstance(r[f]["writer"], str)
            and WRITER.fullmatch(r[f]["writer"]) and isinstance(r[f]["classes"], list) and r[f]["classes"]
            and all(isinstance(c, str) for c in r[f]["classes"]) and isinstance(r[f]["files"], list) and r[f]["files"]
            and all(_text(path) for path in r[f]["files"]) for f in F_KEYS)
        for r in receipts) and [r["span_id"] for r in receipts] == attempts
    if not receipts_ok:
        problems.append("review_record.receipts: per index span, F01-F05 each {classes, shape, writer file:line, files "
                        f"read}} and a verdict of {' or '.join(VERDICTS)}")
    else:
        if any(len({r[f]["shape"] for f in F_KEYS}) != len(F_KEYS) for r in receipts):
            problems.append("review_record.receipts: a receipt whose F01-F05 shapes are not five observations (one "
                            "sentence for two predicates)")
        foreign = sum(1 for r in receipts for f in F_KEYS
                      if len(set(r[f]["classes"])) != len(r[f]["classes"])
                      or not set(r[f]["classes"]) <= set(F_CLASSES[f][0]) | set(F_CLASSES[f][1]))
        if foreign:
            problems.append(f"review_record.receipts: {foreign} observation(s) whose classes are not distinct classes "
                            "of that predicate's own vocabulary (F_CLASSES, RL-184 section 3.3)")
        else:
            contradicted = sum(1 for r in receipts if (r["verdict"] == "admissible") != all(
                set(r[f]["classes"]) <= set(F_CLASSES[f][0]) for f in F_KEYS))
            if contradicted:
                problems.append(f"review_record.receipts: {contradicted} verdict(s) that are not what the classes "
                                "found make them (admissible exactly when every class is an admissible one)")
        unpinned_writers = 0
        for r in receipts:
            for f in F_KEYS:
                match = WRITER.fullmatch(r[f]["writer"])
                if not int(match.group("line")) <= PINNED_WRITERS.get(match.group("path"), 0):
                    unpinned_writers += 1
        if unpinned_writers:
            problems.append(f"review_record.receipts: {unpinned_writers} writer location(s) that are not a line of a "
                            f"writer at the spans' pin {FROZEN_PIN[:9]} ({', '.join(sorted(PINNED_WRITERS))})")
        if header_ok and not all(set(r[f]["files"]) <= by_span.get(r["span_id"], set()) for r in receipts
                                 for f in F_KEYS):
            problems.append("review_record.receipts: an F01-F05 observation read from a file its span's files_opened "
                            "does not list under root restore")
        if any(r["verdict"] != "admissible" for r in receipts):
            holds.append("review_record.receipts: an inadmissible receipt comes to the research lead as a count and a "
                         "shape before anything changes (RL-194 condition 6)")
    if evidence is not None and isinstance(records, list) and len(evidence) == len(records):
        problems += _seat_evidence_problems(review, evidence)
        problems += _hand_table_problems(review, evidence, holds)
    elif final:
        problems.append("review_record.evidence: not checked, row 7's records are not filled and well formed")
    sources = review["sources"]
    if not isinstance(sources, list) or not all(
            _exact(s, REVIEW_SOURCE_KEYS) and _hex(s["desk_final_sha256"]) and s["desk_verdict"] in VERDICTS
            and s["seat_verdict"] in VERDICTS for s in sources) or [s["span_id"] for s in sources] != attempts:
        problems.append("review_record.sources: per index span (every source of the closed roster, RL-194), the "
                        "desk-final's sha256 and the desk-final's verdict and the seat's, each "
                        f"{' or '.join(VERDICTS)}")
    else:
        if evidence is not None or final:
            unbound = [s["span_id"] for s in sources if not isinstance((evidence or {}).get(s["span_id"]), dict)
                       or not isinstance(evidence[s["span_id"]]["desk_final"], dict)
                       or evidence[s["span_id"]]["desk_final"].get("sha256") != s["desk_final_sha256"]]
            if unbound:
                problems.append(f"review_record.sources: {len(unbound)} span(s) whose compared desk-final is not "
                                "row 7's desk-final for that span")
        if any(s["desk_verdict"] != s["seat_verdict"] or s["seat_verdict"] != "admissible" for s in sources):
            holds.append("review_record.sources: a disagreement or an inadmissible source returns to the research "
                         "lead")
    return problems


def record_problems(doc, *, final=False):
    """Structural problems of the input record. A draft may carry TODO tokens outside the span index; a final record
    carries none and has every pin, chain entry, row-7 record and the review seat's record filled."""
    shape = _shape_problem(doc)
    if shape is not None:
        return [shape]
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
    holds = []
    problems += _chain_problems(doc, rows, holds)
    problems += _lost_problems(doc, rows)
    problems += _row7_problems(doc, rows, final)
    problems += _pins_problems(doc, rows, final)
    problems += _review_problems(doc, rows, final, holds)
    if final:
        problems += list(dict.fromkeys(holds))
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


def _typed_items():
    """The repository's typed-item parser, ``scripts/run_state_items.py``. It is not part of the installed package,
    so it is imported only when RUN_STATE is read: ``validate`` and ``project`` run from an installed copy, while
    ``verify-public`` (and ``validate --final``, which includes it) run only from a repository checkout."""
    try:
        from scripts import run_state_items
    except ImportError:
        raise Refused("verify-public reads RUN_STATE with the repository's scripts/run_state_items.py and runs only "
                      "from a repository checkout") from None
    return run_state_items


@dataclass(frozen=True)
class Typed:
    """RUN_STATE's typed items as the repository's own parser reads them (``scripts/run_state_items.py``): each
    number's header (None for a number parsed twice), each item's replayed status, the parser's errors and its parse
    (for ``at``)."""
    headers: dict
    states: dict
    errors: tuple
    parsed: object = None

    def at(self, epoch_s):
        """Each item's status at ``epoch_s`` as the parser derives it (``derive``: the replayed transitions, then an
        ISSUED or DRAFT item whose ``expires_epoch_s`` is at or before ``epoch_s`` is EXPIRED); {} if it errs."""
        if self.errors or self.parsed is None:
            return {}
        return _typed_items().derive(self.parsed, epoch_s)


def typed_state(run_state):
    typed_items = _typed_items()
    parsed = typed_items.parse(run_state)
    errors = tuple(typed_items.validate(parsed))
    headers = {}
    for item in parsed.items:
        headers[item.number] = None if item.number in headers else item.header
    return Typed(headers, typed_items.replay(parsed) if not errors else {}, errors, parsed)


def verification_epoch(doc, typed):
    """The epoch public authority is judged at, when none is given: the newest ``issued_epoch_s`` among the items the
    record cites (every row's issue and Check items, each pin's check_item, the draw's attestation). A corrected Check
    or a draw attestation must be in force then, as the parser derives it, so an item that had expired by the time
    the last item the record relies on was issued is not in force. ``verify-public --as-of`` judges at a later epoch
    (for example the time the check is run)."""
    numbers = {row[key]["number"] for row in doc["span_index"] for key in ("issue_item", "check_item")}
    pins = doc["pins"].get("spans") if isinstance(doc["pins"], dict) else None
    numbers |= {span.get("check_item") for span in (pins if isinstance(pins, list) else []) if isinstance(span, dict)}
    draw = doc["row7"].get("draw") if isinstance(doc["row7"], dict) else None
    if isinstance(draw, dict) and isinstance(draw.get("item"), dict):
        numbers.add(draw["item"].get("number"))
    epochs = [header["issued_epoch_s"] for number in numbers if isinstance(number, int)
              and isinstance(header := typed.headers.get(number), dict) and _int(header.get("issued_epoch_s"))]
    return max(epochs, default=0)


def _item_header(typed, items, number):
    """The typed header of item ``number`` when RUN_STATE holds it once, under one head and one item block."""
    if not isinstance(number, int) or items.get(number) is None:
        return None
    header = typed.headers.get(number)
    return header if isinstance(header, dict) and header.get("number") == number else None


def _in_force(states, header, owner):
    """An item of ``owner`` that was issued (not a DRAFT) and whose status derived at the verification epoch
    (``states``, Typed.at) is ISSUED, ARMED or CLOSED: not expired, superseded or withdrawn."""
    return (isinstance(header, dict) and header.get("owner") == owner and header.get("status") in IN_FORCE
            and states.get(header.get("number")) in IN_FORCE)


def _issue_patterns(row):
    label = row["attempt_id"][len("cq-"):-len("-a1")]
    legs = row["legs"]
    span_range = re.escape(legs[0] if len(legs) == 1 else f"{legs[0]}-{legs[-1]}")
    tail = r"`?(?:\s*\([^()\n]*\))?\s+ISSUED\b"
    return (label, row["kit_id"], tuple(re.compile(pattern) for pattern in (
        rf"(?<![0-9a-z-]){re.escape(label)}{tail}",
        rf"(?<![0-9a-z-]){re.escape(row['kit_id'])}(?:\s+[a-z0-9-]+){{0,2}}\s+{span_range}{tail}",
        rf"\bISSUED\b.*\bspan `{re.escape(label)}`")))


def _issue_lines(text, row, patterns=None):
    """Lines of an item that ISSUE the span: its label (``f2-inst-02-l005-l006``) or its kit and leg range
    (``f2-inst-02 two-leg L005-L006``) followed by ``ISSUED``, or, as piece 1's item has it, ``ISSUED`` and then
    ``span `f2-inst-p1```. A Check item that names the span and issues another does not match. ``text`` is an
    item's text or its lines."""
    label, kit, compiled = patterns or _issue_patterns(row)
    lines = text if isinstance(text, list) else (text or "").split("\n")
    return [line for line in lines if "ISSUED" in line and (label in line or kit in line)
            and any(pattern.search(line) for pattern in compiled)]


def _digest_occurrences(text):
    """(start, form) for every digest form in ``text``: 64 hex, or an abbreviation with an ellipsis."""
    return [(match.start(), match.group(0)) for match in FORM.finditer(text or "")
            if match.group(2) is not None or len(match.group(1)) == 64]


OTHER_KIT = "\0another kit"


def _kit_label(text, start):
    """The kit a label just before ``start`` (on its line) asserts: an index kit ID when the label names one (in any
    versioned or file form), OTHER_KIT when it names another kit (``f2-stab-01.v1``) or two, ``""`` for a kit label
    that names none, or None when the form is not under a kit label (KIT_LABELS)."""
    before = text[text.rfind("\n", 0, start) + 1:start]
    for label in KIT_LABELS:
        match = label.search(before)
        if match is None:
            continue
        groups = match.groupdict()
        if groups.get("kit"):
            return groups["kit"]
        named = groups.get("named")
        if named is None:
            return ""
        kits = set(KIT_TOKEN.findall(named))
        if len(kits) == 1:
            return kits.pop()
        return OTHER_KIT if kits or re.search(r"\bf2-[a-z]+-[0-9]+", named) else ""
    return None


def _kit_like(form, kit_sha256):
    """Whether a printed form shares a kit digest's first four hex or, abbreviated, its printed tail: such a form is
    collected for that kit even with a wrong character, and then fails."""
    match = FORM.fullmatch(form)
    head, tail = match.group(1), match.group(2)
    return head[:4] == kit_sha256[:4] or (tail is not None and len(tail) >= 3 and kit_sha256.endswith(tail))


def printed_kit_forms(text, kit_sha256, kits):
    """(forms, problems) for one item and one kit. ``forms`` lists the distinct digest forms printed under a kit
    label that match this kit in every printed character. ``problems`` names a kit-like form printed under another
    label (a misattribution), a kit-labelled form that is not the digest of the index kit its label names (``kits``:
    {kit ID: sha256}), and an index kit's digest under a label that names another kit. A label that names no kit may
    print another campaign's kit (the f2-stab and filler kits share these items); the Check's receipt line, which
    names this span's receipt, is held to this kit in public_problems."""
    forms, problems = [], []
    for start, form in _digest_occurrences(text):
        label = _kit_label(text, start)
        if label is None:
            if _kit_like(form, kit_sha256):
                problems.append("a form of this kit's digest is printed under a label that is not a kit label")
            continue
        if label == OTHER_KIT:
            if any(printed_matches(form, digest) for digest in kits.values()):
                problems.append("an index kit's digest is printed under a label that names another kit")
            continue
        if label and not printed_matches(form, kits.get(label)):
            problems.append("a kit-labelled form does not match the kit its label names")
        if printed_matches(form, kit_sha256) and (not label or kits.get(label) == kit_sha256) and form not in forms:
            forms.append(form)
    return forms, problems


def _labelled_line(text, label):
    """The one line of an item that starts with the bullet ``- <label>`` (``Receipt:``, ``**Copy``), or None."""
    lines = [line for line in (text or "").split("\n") if re.match(rf"\s*- {re.escape(label)}", line)]
    return lines[0] if len(lines) == 1 else None


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _clause(lines, index):
    """Line ``index`` and the lines under it: those after it, up to the first blank line or line indented no deeper
    (an item heading's clause is the heading alone)."""
    out = [lines[index]]
    if not lines[index].lstrip().startswith("- "):
        return out
    for line in lines[index + 1:]:
        if not line.strip() or _indent(line) <= _indent(lines[index]):
            break
        out.append(line)
    return out


def _parent_bullet(lines, index):
    """The bullet that line ``index`` sits under: the nearest earlier ``- `` line indented less, or None."""
    for line in reversed(lines[:index]):
        if line.lstrip().startswith("- ") and _indent(line) < _indent(lines[index]):
            return line
        if not line.strip():
            return None
    return None


def _check_subject_problems(at, row, check):
    """The Check item is this span's Check: its heading's CHECK clause names this span (piece 1: its issue item) and
    no other f2-inst span, and the ``- Receipt:`` line sits under the bullet that names this span's Check (``**<plan>
    (item <issue>) Check``; piece 1: ``**Check (item <issue>'s block``), so the receipt the line describes is the
    span whose copy bullet the item carries."""
    problems = []
    lines = (check or "").split("\n")
    heading, issue = lines[0], row["issue_item"]["number"]
    label = row["attempt_id"][len("cq-"):-len("-a1")]
    named = CHECK_CLAUSE.findall(heading)
    if row["attempt_id"] == PIECE1:
        subject_ok = not named and f"(item {issue}) CHECK" in heading
        parent_mark = f"**Check (item {issue}'s block"
    else:
        subject_ok = named == [label]
        parent_mark = f"**{label} (item {issue}) Check"
    if not subject_ok:
        problems.append(f"{at}: the Check item's heading does not check this span, and only it")
    receipts = [n for n, line in enumerate(lines) if re.match(r"\s*- Receipt:", line)]
    parent = _parent_bullet(lines, receipts[0]) if len(receipts) == 1 else None
    if parent is None or parent_mark not in parent:
        problems.append(f"{at}: the Check item's receipt line is not under the bullet that checks this span")
    return problems


def cloud_copy(attempt_id):
    """The span's cloud copy as any line names it, quoted in backticks or not: ``JouleWise-offload/<attempt>``."""
    return re.compile(rf"JouleWise-offload/{re.escape(attempt_id)}(?![0-9A-Za-z_.-])")


def _corrected_check_problems(span, row, items, typed, states):
    """A pin's check_item other than the span's Check must be a later typed lead item, issued and in force, with one
    RS593-form bullet for this span: its plan label, attempt, close item and file count, and the inventory's digest in
    full under the label ``offload manifest``, the bullet's one digest and one such label (RL-195 section 2.1).
    Anything else is refused, not guessed at."""
    at = f"pins {span['span_id']}"
    number, close = span["check_item"], span["close_item"]
    if number == close:
        return []
    text = items.get(number)
    header = _item_header(typed, items, number)
    if header is None or not _int(header.get("issued_epoch_s")) or not _in_force(states, header, "lead"):
        return [f"pins {span['span_id']}: corrected check_item {number} is not a single typed RUN_STATE item of the "
                "lead's, issued and in force at the verification epoch"]
    problems = []
    if not header["issued_epoch_s"] > row["check_item"]["issued_epoch_s"]:
        problems.append(f"{at}: corrected check_item {number} is not issued after the span's Check")
    mention = f"attempt `{span['span_id']}`"
    lines = [line for line in text.split("\n") if mention in line]
    if len(lines) != 1:
        return problems + [f"{at}: corrected check_item {number} has {len(lines)} bullets naming the attempt, not one"]
    match = ADDENDUM_LINE.match(lines[0])
    if match is None:
        return problems + [f"{at}: corrected check_item {number}'s bullet is not '- **<plan>** (attempt `<id>`, close "
                           "RS<n>, <N> files): offload manifest `<64 hex>`'"]
    if len(_digest_occurrences(lines[0])) != 1 or lines[0].count("offload manifest") != 1:
        problems.append(f"{at}: corrected check_item {number}'s bullet asserts more than one manifest digest")
    if match.group("label") != span["span_id"][len("cq-"):-len("-a1")] or match.group("attempt") != span["span_id"]:
        problems.append(f"{at}: corrected check_item {number}'s bullet does not name this span by plan and attempt")
    if int(match.group("close")) != close:
        problems.append(f"{at}: corrected check_item {number}'s bullet names another close item")
    if int(match.group("files").replace(",", "")) != row["offload_manifest_files_printed"]:
        problems.append(f"{at}: corrected check_item {number}'s bullet names another file count")
    if match.group("digest") != span["offload_manifest_sha256"]:
        problems.append(f"{at}: corrected check_item {number}'s offload manifest digest is not the pin's")
    return problems


def _draw_problems(row7, rows, items, typed, states):
    """The row-7 draw's attestation: one typed lead item, issued and in force, with one
    ``- **Row-7 sample** (seed `<n>`, procedure `<DRAW_PROCEDURE>`): `<id>`, ...`` bullet, whose whole list is read
    (an entry that is not an index attempt, or is named twice, is refused) and must be the record's sample in index
    order, under the record's seed."""
    draw = row7.get("draw") if isinstance(row7, dict) else None
    if not isinstance(draw, dict) or not isinstance(draw.get("item"), dict):
        return []
    number = draw["item"].get("number")
    header = _item_header(typed, items, number)
    if header is None or header.get("issued_epoch_s") != draw["item"].get("issued_epoch_s") or \
            not _in_force(states, header, "lead"):
        return [f"row7.draw: item {number} is not a single typed RUN_STATE item of the lead's, in force at the "
                "verification epoch, with this issued_epoch_s"]
    text = items[number]
    lines = [SAMPLE_LINE.fullmatch(line) for line in text.split("\n") if "**Row-7 sample**" in line]
    if len(lines) != 1 or lines[0] is None:
        return [f"row7.draw: item {number} does not carry one '- **Row-7 sample** (seed `<n>`, procedure `<id>`): "
                "...' bullet"]
    seed, procedure, tail = lines[0].groups()
    problems = []
    if procedure != DRAW_PROCEDURE:
        problems.append(f"row7.draw: item {number} names another procedure than {DRAW_PROCEDURE}")
    if int(seed) != row7.get("seed"):
        problems.append(f"row7.draw: item {number} prints another seed")
    tail = tail.strip()
    entries = [SAMPLE_ENTRY.fullmatch(part) for part in (tail[:-1] if tail.endswith(".") else tail).split(", ")]
    if not all(entries):
        return problems + [f"row7.draw: item {number}'s sample is not a list of backticked attempt IDs"]
    printed = [entry.group(1) for entry in entries]
    attempts = {row["attempt_id"] for row in rows}
    if not set(printed) <= attempts:
        problems.append(f"row7.draw: item {number} prints {len(set(printed) - attempts)} entry(s) that are not index "
                        "attempt IDs")
    if len(set(printed)) != len(printed):
        problems.append(f"row7.draw: item {number} prints an attempt twice")
    if printed != row7.get("sample"):
        problems.append(f"row7.draw: item {number} prints another sample")
    return problems


def public_problems(doc, run_state, *, as_of_epoch_s=None):
    """Every index field against RUN_STATE: its typed items validate under the repository's parser; each item exists
    once and its typed header carries the number and ``issued_epoch_s`` the row names, the issuer with status
    ISSUED; exactly one item ISSUES the span, and its issue lines assert only the kits' pin; exactly one
    ``- **Copy`` bullet in all of RUN_STATE names its cloud copy (quoted or not), in its Check; that bullet prints
    exactly the row's offload-manifest digest under ``manifest sha256`` and the file count in its manifest clause; its
    ``- Receipt:`` line prints exactly the row's window, only the row's pin and only the row's kit; the row lists every
    kit-labelled digest form its two items print, and no other, and no kit-like form is printed under another label;
    the piece-1 signature is RS473's and RS465 made f2-inst-03 eligible before it; and a filled pin list chains to
    RUN_STATE (custody_pins), with any corrected Check in the RS593 form and the row-7 draw's attestation read from
    its item."""
    problems = []
    items = run_state_items(run_state)
    typed = typed_state(run_state)
    if typed.errors:
        problems.append(f"RUN_STATE: its typed items do not validate ({len(typed.errors)} error(s), the first "
                        f"{typed.errors[0].code} at line {typed.errors[0].line})")
    kits = {row["kit_id"]: row["kit_sha256"] for row in doc["span_index"]}
    issued = {n: [line for line in text.split("\n") if "ISSUED" in line] for n, text in items.items() if text}
    copy_bullets = {n: [line for line in text.split("\n") if COPY_LINE.match(line)] for n, text in items.items()
                    if text}
    for index, row in enumerate(doc["span_index"]):
        at = f"span_index[{index}] {row['attempt_id']}"
        texts = {}
        for key in ("issue_item", "check_item"):
            number = row[key]["number"]
            header = _item_header(typed, items, number)
            if header is None:
                problems.append(f"{at}: RUN_STATE has no single typed item {number}")
                continue
            if header.get("issued_epoch_s") != row[key]["issued_epoch_s"] or not _int(header.get("issued_epoch_s")):
                problems.append(f"{at}.{key}: item {number}'s typed header carries another number or issued_epoch_s")
            if key == "issue_item" and header.get("status") != "ISSUED":
                problems.append(f"{at}.issue_item: item {number}'s typed status is not ISSUED")
            texts[key] = items[number]
        if len(texts) != 2:
            continue
        if row["attempt_id"] == PIECE1 and f"Roster {','.join(row['legs'])};" not in texts["issue_item"]:
            problems.append(f"{at}.legs: the issue item does not print this roster in this order")
        patterns = _issue_patterns(row)
        issuers = [n for n in sorted(issued) if _issue_lines(issued[n], row, patterns)]
        if issuers != [row["issue_item"]["number"]]:
            problems.append(f"{at}.issue_item: the items with an ISSUED line naming the span are {issuers}")
        issue_lines = texts["issue_item"].split("\n")
        matched = set(_issue_lines(issue_lines, row, patterns))
        clause = [part for index, line in enumerate(issue_lines) if line in matched
                  for part in _clause(issue_lines, index)]
        pins = [pin for line in clause for pin in PIN_ASSERTION.findall(line)]
        if not all(row["frozen_pin"].startswith(pin) for pin in pins):
            problems.append(f"{at}.issue_item: the issue clause asserts a pin that is not this row's")
        clause_forms = [form for line in clause for start, form in _digest_occurrences(line)
                        if _kit_label(line, start) in ("", row["kit_id"])]
        if not all(printed_matches(form, row["kit_sha256"]) for form in clause_forms):
            problems.append(f"{at}.issue_item: the issue clause prints a kit digest that is not this row's kit's")
        offload = cloud_copy(row["attempt_id"])
        # every - **Copy bullet that names this cloud copy, quoted or not, each counted (two in one item are two)
        copies = [n for n in sorted(copy_bullets) for line in copy_bullets[n] if offload.search(line)]
        if copies != [row["check_item"]["number"]]:
            problems.append(f"{at}.check_item: the copy bullets naming the span's cloud copy are in items {copies}")
        check = texts["check_item"]
        problems += _check_subject_problems(at, row, check)
        copy = _labelled_line(check, "**Copy")
        if copy is None or not offload.search(copy):
            problems.append(f"{at}: the Check item does not carry one '- **Copy' line naming the span's cloud copy")
        else:
            digests = re.findall(r"manifest sha256 `([^`]*)`", copy)
            counts = COPY_COUNT.findall(copy)
            if digests != [row["offload_manifest_sha256_printed"]]:
                problems.append(f"{at}: the copy line does not print exactly this offload-manifest digest")
            if counts != [str(row["offload_manifest_files_printed"])]:
                problems.append(f"{at}: the copy line's manifest clause does not print exactly this file count")
        receipt = _labelled_line(check, "Receipt:")
        if receipt is None:
            problems.append(f"{at}: the Check item does not carry one '- Receipt:' line")
        else:
            if re.findall(r"batch window `([^`]*)`", receipt) != [row["batch_window_check_printed"]]:
                problems.append(f"{at}: the receipt line does not print exactly this batch window")
            commits = RECEIPT_COMMIT.findall(receipt)
            if not commits or not all(row["frozen_pin"].startswith(commit) for commit in commits):
                problems.append(f"{at}: the receipt line does not assert this pin, and only it")
            if any(kit != row["kit_id"] for kit in CAMPAIGN_TOKEN.findall(receipt) + CAMPAIGN_WORD.findall(receipt)):
                problems.append(f"{at}: the receipt line names a kit or campaign that is not this row's")
            on_line = [form for start, form in _digest_occurrences(receipt) if _kit_label(receipt, start) is not None]
            if not all(printed_matches(form, row["kit_sha256"]) for form in on_line):     # RS411 prints none
                problems.append(f"{at}: the receipt line prints a kit-labelled digest that is not this kit's")
        listed = {(entry["item"], entry["text"]) for entry in row["kit_sha256_printed"]}
        found = set()
        for key in ("issue_item", "check_item"):
            forms, misprints = printed_kit_forms(texts[key], row["kit_sha256"], kits)
            found |= {(row[key]["number"], form) for form in forms}
            problems += [f"{at}.kit_sha256_printed: item {row[key]['number']}: {problem}"
                         for problem in dict.fromkeys(misprints)]
        if listed != found:
            problems.append(f"{at}.kit_sha256_printed: not every kit-labelled digest form the two items print "
                            f"({len(found - listed)} unlisted, {len(listed - found)} not printed)")
    for index, entry in enumerate(doc["lost_positions"]):
        for number in entry["cause_items"]:
            text = items.get(number)
            if text is None or entry["leg_id"] not in text:
                problems.append(f"lost_positions[{index}]: item {number} does not name {entry['leg_id']}")
    problems += _piece1_problems(doc, items, typed)
    epoch = as_of_epoch_s if as_of_epoch_s is not None else verification_epoch(doc, typed)
    states = typed.at(epoch)
    problems += _draw_problems(doc["row7"], doc["span_index"], items, typed, states)
    if isinstance(doc["pins"], dict) and doc["pins"].get("spans"):
        problems += [f"pins: {problem}" for problem in custody_pins.check_chain_problems(doc["pins"], run_state)]
        by_attempt = {row["attempt_id"]: row for row in doc["span_index"]}
        for span in doc["pins"]["spans"]:
            if span["span_id"] in by_attempt:
                problems += _corrected_check_problems(span, by_attempt[span["span_id"]], items, typed, states)
    return problems


def _piece1_problems(doc, items, typed):
    """RS473 is a typed item of the recorded number and epoch that signs RS411's piece-1 record and records the late
    signature. Each item cited as making a kit eligible (RS465 for f2-inst-03) is typed, precedes the signature by
    number and epoch, and says so in its heading. The spans issued before and after it are the record check's, from
    the index's typed issue items (_piece1_record_problems)."""
    piece = doc["row7"]["piece1_hand_read"]
    text = items.get(piece["signed_item"]) or ""
    header = _item_header(typed, items, piece["signed_item"])
    problems = []
    if header is None or header.get("issued_epoch_s") != piece["signed_issued_epoch_s"] or \
            "hand-read, SIGNED" not in text or f"Item {piece['check_item']}'s record" not in text:
        problems.append("row7.piece1_hand_read: the signing item does not carry the signature of the Check's record")
    if "the piece-1 signature is late" not in text:
        problems.append("row7.piece1_hand_read: the signing item does not record the signature as late")
    for kit_id, number in piece["eligible_before"].items():
        eligible = _item_header(typed, items, number)
        heading = (items.get(number) or "").split("\n", 1)[0]
        if eligible is None or not number < piece["signed_item"] or \
                not eligible.get("issued_epoch_s", math.inf) < piece["signed_issued_epoch_s"] or \
                kit_id not in heading or "eligible" not in heading:
            problems.append(f"row7.piece1_hand_read: item {number} does not make {kit_id} eligible before the "
                            "signature")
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
        receipt = strict_json(candidate.receipt_bytes, max_depth=RECEIPT_MAX_DEPTH)
    except ValueError:
        return failed + [(7, "the receipt bytes are not one strict JSON document within the receipt limits "
                             f"(UTF-8, depth {RECEIPT_MAX_DEPTH}, finite numbers, encodable strings)")], None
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
    anywhere on the path (pass a resolved path; on macOS ``/tmp`` and ``/var`` are themselves symlinks). A ``.`` or
    ``..`` component is refused before any normalization, so a symlink or a missing name in front of ``..`` cannot
    be erased by it: the path opened is the path given."""
    if not isinstance(path, str) or not path or "\0" in path or any(
            part in (".", "..") for part in path.split("/")):
        raise ValueError("a path with a '.' or '..' component")
    absolute = path if path.startswith("/") else os.path.join(os.getcwd(), path)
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


def _spelled(dir_fd, name):
    """Whether ``name`` is spelled exactly as the one entry of ``dir_fd`` it names. On a case-insensitive volume
    ``RUNNER_RECEIPT.JSON`` opens as ``runner_receipt.json``; this refuses it (as controls_layout._entry does)."""
    try:
        matches = [entry for entry in os.listdir(dir_fd) if entry.casefold() == name.casefold()]
    except OSError:
        return False
    return matches == [name]


def _read_at(dir_fd, name):
    """The bytes of regular file ``name`` in ``dir_fd``, spelled exactly, opened without following a symlink and
    without blocking on a FIFO, or None for anything that is not such a file."""
    if not _spelled(dir_fd, name):
        return None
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


def _census_entry(dir_fd, name, ordinal, total):
    """What root entry ``name`` is, decided without reading any content: ``"link"`` for a symlink (the census does not
    follow it), ``"receipt-dir"`` for a real directory with an entry spelled like ``runner_receipt.json`` in any
    case, ``"dir"`` for one without, ``"other"`` for a regular file, a FIFO, a socket or a device. Every entry, whether
    or not its name fits an attempt, is inspected here: one that cannot be stat'ed, opened or listed refuses the whole
    census (Refused, by ordinal), so an unread entry is never taken for an absent receipt. Row 7 is left the failures
    inside an inspected directory (the receipt or inventory file itself)."""
    def refuse(error):
        return Refused(f"census: root entry {ordinal + 1} of {total} cannot be inspected ({type(error).__name__}); "
                       "no projection without a complete census")
    try:
        mode = os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode
    except OSError as error:
        raise refuse(error) from None
    if stat.S_ISLNK(mode):
        return "link"
    if not stat.S_ISDIR(mode):
        return "other"
    try:
        inner = _directory(name, dir_fd=dir_fd)
    except OSError as error:
        raise refuse(error) from None
    try:
        listed = os.listdir(inner)
    except OSError as error:
        raise refuse(error) from None
    finally:
        os.close(inner)
    return "receipt-dir" if any(entry.casefold() == RECEIPT_ENTRY.casefold() for entry in listed) else "dir"


def scan_root(doc, root, sums):
    """The candidates under a restore root, by census before any read. Every entry is first inspected
    (_census_entry). Each entry whose name fits an index row's attempt ID (row 1) is a candidate, whatever it is: its
    ``runner_receipt.json`` and ``<sums>/<attempt>.SHA256SUMS`` are read, each spelled exactly (None when missing,
    misspelled, a symlink or not a regular file, which row 7 refuses). Any other entry that is a symlink, or a
    directory holding a ``runner_receipt.json``, is an unindexed receipt, a candidate that fits no row, and nothing in
    it is read. Every other entry (a file, a records directory) is ignored unread. Both directories are opened
    component by component with ``O_NOFOLLOW``, and a ``.`` or ``..`` component in either argument refuses."""
    attempts = [row["attempt_id"] for row in doc["span_index"]]
    try:
        root_fd = _anchored_directory(root)
    except (OSError, ValueError):
        raise Refused("root: not a real directory on a path without symlinks, '.' or '..'") from None
    sums_fd = None
    try:
        try:
            sums_fd = _anchored_directory(sums)
        except (OSError, ValueError):
            raise Refused("sums: not a real directory on a path without symlinks, '.' or '..'") from None
        try:
            with os.scandir(root_fd) as entries:
                names = sorted(entry.name for entry in entries)
        except OSError as error:
            raise Refused(f"census: the root cannot be listed ({type(error).__name__})") from None
        kinds = [_census_entry(root_fd, name, ordinal, len(names)) for ordinal, name in enumerate(names)]
        candidates = []
        for ordinal, (name, kind) in enumerate(zip(names, kinds)):
            fitting = [attempt for attempt in attempts if directory_fits(name, attempt)]
            if not fitting:
                if kind in ("link", "receipt-dir"):
                    candidates.append(Candidate(name, None, None))
                continue
            inventory = _read_at(sums_fd, f"{fitting[0]}.SHA256SUMS")
            if kind not in ("dir", "receipt-dir"):
                candidates.append(Candidate(name, None, inventory))
                continue
            try:
                span_fd = _directory(name, dir_fd=root_fd)
            except OSError as error:
                raise Refused(f"census: root entry {ordinal + 1} of {len(names)} cannot be opened after its census "
                              f"({type(error).__name__}); no projection without a complete census") from None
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
    one.add_argument("--final", action="store_true", help="refuse any TODO token and any unfilled section; needs "
                     "--run-state, since a final record's attestations are public items")
    one.add_argument("--run-state", help="with --final: also run verify-public's checks against this RUN_STATE")
    two = sub.add_parser("verify-public", help="every index field against RUN_STATE (lead and review seat only)")
    two.add_argument("record")
    two.add_argument("--run-state", required=True)
    two.add_argument("--as-of", type=int, metavar="EPOCH_S", help="judge authority items at this epoch (default: the "
                     "newest issued_epoch_s among the items the record cites)")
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
            if args.final:
                # Structure alone cannot see that an attestation item exists or is in force: a final record is
                # validated together with its public items.
                if not args.run_state:
                    raise Refused("validate --final needs --run-state: a final record's draw attestation and any "
                                  "corrected Check are public items, read by verify-public")
                problems = public_problems(doc, _read(args.run_state).decode("utf-8"))
                for problem in problems:
                    print(f"PROBLEM {problem}")
                if problems:
                    print(f"FAIL {args.record}: final structure holds; {len(problems)} public problem(s)")
                    return 1
            print(f"OK {args.record} sha256 {hashlib.sha256(raw).hexdigest()} status {doc['status']} "
                  f"todo entries {len(doc['todo'])}{' and its public items' if args.final else ''}")
            return 0
        if args.command == "verify-public":
            problems = public_problems(doc, _read(args.run_state).decode("utf-8"), as_of_epoch_s=args.as_of)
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
