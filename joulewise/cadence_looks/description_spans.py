"""The typed span index of lm-inst-01 and its seven-row match (RL-230 section 1.3, extending RL-200a section 2),
the closed path each operational role may have, and the Check item's labelled offload-manifest field.

No f2-inst receipt carries a ``span_id`` (every kit ran on pin A). The span ID of an f2-inst span is the attempt
ID the lead issued it under, and it reaches the look through ONE committed index the lead writes, pinned by
sha256 in the manifest. This module parses that index and applies the match; it opens no file. Energy-blind.

The index file (``joulewise.cadence_description_span_index.v1``; schema
``docs/process/cadence/looks/lm-inst-01.span-index.schema.json``):

    {"schema": ..., "look_id": "lm-inst-01", "spans": [
      {"attempt_id": "cq-f2-inst-02-l003-l004-a1", "kit_id": "f2-inst-02", "kit_sha256": <64 hex>,
       "frozen_pin": <40 hex>, "leg_ids": ["L003", "L004"],
       "issue_item": {"number": N, "issued_epoch_s": T}, "check_item": {"number": M, "issued_epoch_s": U},
       "offload_manifest_digest": "<as the Check item prints it: 64 hex, or 8+ hex, an ellipsis, closing hex>"}]}
"""
from __future__ import annotations

from decimal import Decimal
import re

from .description_prints import Refusal, decode, require

INDEX_SCHEMA = "joulewise.cadence_description_span_index.v1"
SOURCE_INDEX, SOURCE_RECEIPT = "issued_item", "receipt_span_id"
ROW_KEYS = frozenset(("attempt_id", "kit_id", "kit_sha256", "frozen_pin", "leg_ids", "issue_item", "check_item",
                      "offload_manifest_digest"))
ITEM_KEYS = frozenset(("number", "issued_epoch_s"))
# The seven rows of RL-230 section 1.3's table, as a refusal names them.
MATCH_ROWS = {1: "attempt ID and receipt directory", 2: "kit", 3: "kit sha256", 4: "frozen pin",
              5: "leg IDs in order", 6: "time", 7: "receipt sha256 through the offload manifest and its Check"}
_LEG = r"L(?:00[1-9]|01[0-2])"
_DIRECTORY = r"[A-Za-z0-9][A-Za-z0-9._-]*"
ATTEMPT = re.compile(r"cq-[a-z0-9][a-z0-9-]{2,40}-a([1-9])")
# Row 1: the directory is the attempt ID, or the attempt ID, a hyphen and one UTC stamp of the launcher's form
# (``date -u +%Y%m%dT%H%M%SZ``, RUN_STATE 406's command).
_STAMP = re.compile(r"-[0-9]{8}T[0-9]{6}Z")
_SHA, _OID = re.compile(r"[0-9a-f]{64}"), re.compile(r"[0-9a-f]{40}")
_PRINTED = r"[0-9a-f]{64}|[0-9a-f]{8,63}(?:…|\.\.\.)[0-9a-f]{0,55}"
PRINTED = re.compile(_PRINTED)
# A Check item names its span's offload manifest in a labelled field, beside other digests of the same item
# (``enc sha256 `…`, manifest sha256 `…```). Only the labelled field binds a pin (RL-194 condition 2).
LABELLED = re.compile(rf"(?<![A-Za-z0-9_-])manifest(?: sha-?256| sha)?:? `?({_PRINTED})(?![0-9a-f])`?")
# What each stage-1 role may name. A scoring file's name fits none of them, so no role can open one.
ROLE_PATHS = {role: re.compile(pattern) for role, pattern in {
    "issue": rf"ops/{_DIRECTORY}/issue\.json",
    "receipt": rf"ops/{_DIRECTORY}/runner_receipt\.json",
    "leg_record": rf"ops/{_DIRECTORY}/legs/{_LEG}/leg_record\.json",
    "hand_table": rf"ops/{_DIRECTORY}/hand_table\.json",
    "q1": rf"ops/{_DIRECTORY}/q1\.json",
    "desk_final": rf"ops/{_DIRECTORY}/desk_final\.json",
    "drop": rf"drops/f2-inst-0[1-3]/{_LEG}\.json",
    "drop_receipt": rf"ops/{_DIRECTORY}/(?:runner_)?receipt\.json",
    "drop_queue": rf"ops/{_DIRECTORY}/(?:[a-z0-9]+-)*queue\.json",
}.items()}


def role_path(role, name):
    """``name`` is a path this role may have, decided from the string alone: nothing is opened to find out."""
    require(type(name) is str and ROLE_PATHS[role].fullmatch(name) is not None,
            f"{role}: {name!r} is not a path this operational role may name")
    return name


def _whole(value, minimum=0):
    return type(value) is int and value >= minimum


def _problem(at, text):
    raise Refusal(f"span index {at}: {text}")


class SpanIndex:
    """The lead's typed index: one row per issued span, each attempt ID and each (kit, leg) at most once."""

    def __init__(self, raw):
        document = decode(raw)
        if type(document) is not dict or document.keys() != {"schema", "look_id", "spans"}:
            _problem("document", "exactly the members schema, look_id and spans")
        if (document["schema"], document["look_id"]) != (INDEX_SCHEMA, "lm-inst-01"):
            _problem("document", "wrong schema or look")
        rows = document["spans"]
        if type(rows) is not list or not rows:
            _problem("spans", "a non-empty list")
        self.rows, legs = {}, set()
        for number, row in enumerate(rows):
            at = f"spans[{number}]"
            if type(row) is not dict or row.keys() != ROW_KEYS:
                _problem(at, "exactly the members " + ", ".join(sorted(ROW_KEYS)))
            attempt = row["attempt_id"]
            if type(attempt) is not str or ATTEMPT.fullmatch(attempt) is None:
                _problem(at, "attempt_id is not an issued attempt ID")
            if attempt in self.rows:
                raise Refusal(f"{attempt}: two span index rows carry this attempt ID (RL-230 section 1.3)")
            if type(row["kit_id"]) is not str or re.fullmatch(r"f2-inst-0[1-3]", row["kit_id"]) is None:
                _problem(at, "kit_id is not an instrument kit")
            if type(row["kit_sha256"]) is not str or _SHA.fullmatch(row["kit_sha256"]) is None:
                _problem(at, "kit_sha256 is not 64 hex")
            if type(row["frozen_pin"]) is not str or _OID.fullmatch(row["frozen_pin"]) is None:
                _problem(at, "frozen_pin is not a full commit id")
            ids = row["leg_ids"]
            if (type(ids) is not list or not 1 <= len(ids) <= 3
                    or any(type(leg) is not str or re.fullmatch(_LEG, leg) is None for leg in ids)):
                _problem(at, "leg_ids is not one to three leg IDs")
            places = [int(leg[1:]) for leg in ids]
            if places != list(range(places[0], places[0] + len(places))):
                _problem(at, "leg_ids are not consecutive kit positions in kit order")
            for leg in ids:
                if (row["kit_id"], leg) in legs:
                    raise Refusal(f"{attempt}: {row['kit_id']}/{leg} is in two span index rows")
                legs.add((row["kit_id"], leg))
            for name in ("issue_item", "check_item"):
                item = row[name]
                if (type(item) is not dict or item.keys() != ITEM_KEYS or not _whole(item["number"], 1)
                        or not _whole(item["issued_epoch_s"])):
                    _problem(at, f"{name} is not a RUN_STATE item number with its issued_epoch_s")
            if row["issue_item"]["issued_epoch_s"] > row["check_item"]["issued_epoch_s"]:
                _problem(at, "the Check item precedes the item that carried the issue")
            if type(row["offload_manifest_digest"]) is not str or PRINTED.fullmatch(row["offload_manifest_digest"]) is None:
                _problem(at, "offload_manifest_digest is not a digest as a Check item prints one")
            self.rows[attempt] = row
        self.legs = frozenset(legs)

    def for_directory(self, directory):
        """Row 1: the one index row whose attempt ID this receipt directory carries."""
        fits = [attempt for attempt in self.rows
                if directory == attempt or (directory.startswith(attempt) and _STAMP.fullmatch(directory[len(attempt):]))]
        if len(fits) != 1:
            raise Refusal(f"{directory}: span index match failed at row 1 ({MATCH_ROWS[1]}): "
                          f"{len(fits)} index rows fit this receipt directory")
        return self.rows[fits[0]]


def printed_matches(printed, full):
    """RL-194a section 2: every hex character the Check prints, prefix and suffix, is the full digest's."""
    if _SHA.fullmatch(printed):
        return printed == full
    head, tail = re.split(r"…|\.\.\.", printed)
    return full.startswith(head) and full.endswith(tail)


def check_item_digest(item_text):
    """The one offload-manifest digest a Check item prints in its labelled field, as printed."""
    found = {match.group(1) for match in LABELLED.finditer(item_text or "")}
    require(len(found) == 1, f"the Check item prints {len(found)} labelled offload-manifest digests, not one")
    return found.pop()


def match_span(row, *, directory, receipt, kit_sha256, kit_pin, receipt_sha256, pinned):
    """All seven rows of RL-230 section 1.3 for one receipt, or a refusal naming the span and the failed row.

    ``receipt`` is the operational record stage 1 parsed and ``receipt_sha256`` the digest of those bytes.
    ``pinned`` is the span's RL-194 pin entry joined to its Check: (the pinned digest of the receipt file, the
    offload manifest's full sha256, the Check item number, the digest that item prints), or None when the
    manifest pins no inputs (then row 7 cannot hold, and the production route refuses before this is reached).
    """
    span = row["attempt_id"]

    def fail(number, why):
        raise Refusal(f"{span}: span index match failed at row {number} ({MATCH_ROWS[number]}): {why}")
    if not (directory == span or (directory.startswith(span) and _STAMP.fullmatch(directory[len(span):]))):
        fail(1, f"the receipt directory is {directory}")
    if receipt.get("kit_id") != row["kit_id"]:
        fail(2, "the receipt names another kit")
    if not (receipt.get("kit_sha256") == row["kit_sha256"] == kit_sha256):
        fail(3, "receipt, index and manifest do not carry one kit digest")
    if not (receipt.get("runner_pin") == row["frozen_pin"] == kit_pin):
        fail(4, "receipt, index and kit do not carry one frozen pin")
    if receipt.get("legs") != row["leg_ids"]:
        fail(5, "the receipt's roster is not the issued leg list, in order")
    started, windows = receipt.get("started_epoch_s"), receipt.get("batch_windows")
    if (type(started) not in (int, Decimal)
            or not row["issue_item"]["issued_epoch_s"] <= started <= row["check_item"]["issued_epoch_s"]):
        fail(6, "started is absent, before the item that carried the issue, or after the Check item")
    if type(windows) is not list or any(type(window) is not str for window in windows):
        fail(6, "batch_windows is not recorded")
    if pinned is None:
        fail(7, "the manifest pins no inputs, so the receipt chains to no Check")
    pinned_receipt, offload, check_number, check_printed = pinned
    if receipt_sha256 != pinned_receipt:
        fail(7, "the parsed receipt is not the file its offload manifest lists")
    if check_number != row["check_item"]["number"]:
        fail(7, "the pin list and the index name different Check items")
    if check_printed != row["offload_manifest_digest"] or not printed_matches(check_printed, offload):
        fail(7, "the Check item's printed offload-manifest digest differs in a printed character")
    return span, int(ATTEMPT.fullmatch(span).group(1))
