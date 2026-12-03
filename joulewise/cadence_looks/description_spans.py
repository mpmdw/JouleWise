"""The span index of lm-inst-01 and its seven-row match (RL-230 section 1.3, extending RL-200a section 2; rows 6
and 7 as RL-232 sections 2.2 and 2.3 have them), the closed path each operational role may have, and the Check
item's labelled offload-manifest field.

No f2-inst receipt carries a ``span_id`` (every kit ran on pin A). The span ID of an f2-inst span is the attempt
ID the lead issued it under. There is ONE index (RL-233 section 1.6): the ``span_index`` member of the look's one
input record, which the manifest pins by sha256 (``inputs.record``) and PR #988's module writes and checks. This
module reads that member's rows and applies the match. It opens no file. Energy-blind.

A row of the index:

    {"attempt_id": "cq-f2-inst-02-l003-l004-a1", "kit_id": "f2-inst-02", "kit_sha256": <64 hex>,
     "kit_sha256_printed": [{"item": N, "text": <the digest as that item printed it>}],
     "frozen_pin": <40 hex>, "legs": ["L003", "L004"],
     "issue_item": {"number": N, "issued_epoch_s": T}, "check_item": {"number": M, "issued_epoch_s": U},
     "offload_manifest_sha256_printed": <as the Check item prints it>,
     "offload_manifest_files_printed": <the Check item's file count>,
     "batch_window_check_printed": "HH:MM-HH:MM"}
"""
from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
import json
import re

from .description_prints import Refusal, decode, require

RECORD_MEMBER = "span_index"
SOURCE_INDEX, SOURCE_RECEIPT = "issued_item", "receipt_span_id"
ROW_KEYS = frozenset(("attempt_id", "kit_id", "kit_sha256", "kit_sha256_printed", "frozen_pin", "legs", "issue_item",
                      "check_item", "offload_manifest_sha256_printed", "offload_manifest_files_printed",
                      "batch_window_check_printed"))
ITEM_KEYS = frozenset(("number", "issued_epoch_s"))
PRINTED_KEYS = frozenset(("item", "text"))
# The seven rows of RL-230 section 1.3's table, as a refusal names them.
MATCH_ROWS = {1: "attempt ID and receipt directory", 2: "kit", 3: "kit sha256", 4: "frozen pin",
              5: "leg IDs in order", 6: "time and batch window",
              7: "receipt sha256 through the offload manifest and its Check"}
_LEG = r"L(?:00[1-9]|01[0-2])"
_DIRECTORY = r"[A-Za-z0-9][A-Za-z0-9._-]*"
PIECE1 = "cq-f2-inst-p1"
ATTEMPT = re.compile(r"(cq-f2-inst-p1|cq-f2-inst-0[1-3](?:-l0[0-9]{2}){1,3})-a([1-9])")
WINDOW = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]")
# Row 1: the directory is the attempt ID, or the attempt ID, a hyphen and one UTC stamp of the launcher's form
# (``date -u +%Y%m%dT%H%M%SZ``, RUN_STATE 406's command).
_STAMP = re.compile(r"-[0-9]{8}T[0-9]{6}Z")
_SHA, _OID = re.compile(r"[0-9a-f]{64}"), re.compile(r"[0-9a-f]{40}")
_ABBREVIATED = re.compile(r"([0-9a-f]{4,63})(?:…|\.\.\.)([0-9a-f]{0,59})")
_PRINTED = r"[0-9a-f]{64}|[0-9a-f]{8,63}(?:…|\.\.\.)[0-9a-f]{0,55}"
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


def printed_form(text):
    """A digest as an item may print it: 64 hex, or a prefix of at least four hex, an ellipsis and a suffix."""
    if type(text) is not str:
        return False
    found = _ABBREVIATED.fullmatch(text)
    return _SHA.fullmatch(text) is not None or (found is not None and len(found[1]) + len(found[2]) < 64)


def printed_matches(printed, full):
    """RL-194a section 2: every hex character an item prints, prefix and suffix, is the full digest's."""
    if not printed_form(printed) or type(full) is not str or _SHA.fullmatch(full) is None:
        return False
    if _SHA.fullmatch(printed):
        return printed == full
    head, tail = _ABBREVIATED.fullmatch(printed).groups()
    return full.startswith(head) and full.endswith(tail)


def launcher_stem(kit_id, legs):
    """The attempt ID the launcher builds for a span of ``legs`` of ``kit_id``, less its ``-a<N>``."""
    if kit_id == "f2-inst-01" and list(legs) == ["L001", "L002", "L003"]:
        return PIECE1
    return f"cq-{kit_id}-" + "-".join(leg.lower() for leg in legs)


def attempt_number(attempt_id):
    """RL-233 section 1.3: a span's attempt is the ``-a<N>`` of its attempt ID. A pin-A receipt has none."""
    return int(ATTEMPT.fullmatch(attempt_id).group(2))


def directory_fits(directory, attempt_id):
    return directory == attempt_id or (directory.startswith(attempt_id)
                                       and _STAMP.fullmatch(directory[len(attempt_id):]) is not None)


def _whole(value, minimum=0):
    return type(value) is int and value >= minimum


def _problem(at, text):
    raise Refusal(f"span index {at}: {text}")


def _record_problem(at, text):
    raise Refusal(f"input record {at}: {text}")


def row7(raw, attempts, sample):
    """RL-234 section 7.2: the row-7 carrier is the input record's ``row7`` member. It holds one entry per index
    span, in index order, each with a Q1 record and a desk-final; a hand table on exactly the spans of ``sample``
    (the manifest's ``inputs.row7_sample``); and that list is the record's own sample. Each is a file reference the
    once-only review read (RLD:23307): nothing here opens one, and the verdicts are that review's."""
    record = decode(raw)
    member = record.get("row7") if type(record) is dict else None
    if type(member) is not dict or type(member.get("records")) is not list:
        _record_problem("row7", "the input record holds no row7 member with a records list (RL-234 section 7.2)")
    records = member["records"]
    if (any(type(entry) is not dict or type(entry.get("span_id")) is not str for entry in records)
            or [entry["span_id"] for entry in records] != list(attempts)):
        _record_problem("row7.records", "not one entry per index span, in index order")
    for entry in records:
        for role in ("q1", "desk_final"):
            if not _file_reference(entry.get(role)):
                _record_problem("row7.records", f"{entry['span_id']} has no {role} reference of a path and a sha256")
        if entry.get("hand_table") is not None and not _file_reference(entry["hand_table"]):
            _record_problem("row7.records", f"{entry['span_id']}: hand_table is not a reference of a path and a sha256")
    if {entry["span_id"] for entry in records if entry.get("hand_table") is not None} != set(sample):
        _record_problem("row7.records", "a hand_table is not on exactly the spans of inputs.row7_sample")
    if member.get("sample") != list(sample):
        _record_problem("row7.sample", "inputs.row7_sample is not the record's own sample")


def _file_reference(value):
    return (type(value) is dict and type(value.get("path")) is str and bool(value["path"])
            and type(value.get("sha256")) is str and _SHA.fullmatch(value["sha256"]) is not None)


class SpanIndex:
    """The rows of the input record's ``span_index`` member: one per issued span, each attempt ID, each Check
    item and each (kit, leg) at most once. The record's own structure is its writer's to check; the manifest
    binds the record's bytes, and ``canonical_sha256`` names these rows as that writer names them."""

    def __init__(self, raw):
        record = decode(raw)
        rows = record.get(RECORD_MEMBER) if type(record) is dict else None
        if type(rows) is not list or not rows:
            _problem("record", f"the input record holds no non-empty {RECORD_MEMBER} list (RL-233 section 1.6)")
        self.canonical_sha256 = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                                       .encode("utf-8")).hexdigest()
        self.rows, legs, checks, kits = {}, set(), set(), {}
        for number, row in enumerate(rows):
            at = f"{RECORD_MEMBER}[{number}]"
            if type(row) is not dict or row.keys() != ROW_KEYS:
                _problem(at, "exactly the members " + ", ".join(sorted(ROW_KEYS)))
            attempt, kit_id, ids = row["attempt_id"], row["kit_id"], row["legs"]
            if type(kit_id) is not str or re.fullmatch(r"f2-inst-0[1-3]", kit_id) is None:
                _problem(at, "kit_id is not an instrument kit")
            if type(row["kit_sha256"]) is not str or _SHA.fullmatch(row["kit_sha256"]) is None:
                _problem(at, "kit_sha256 is not 64 hex")
            if type(row["frozen_pin"]) is not str or _OID.fullmatch(row["frozen_pin"]) is None:
                _problem(at, "frozen_pin is not a full commit id")
            if (type(ids) is not list or not 1 <= len(ids) <= 3
                    or any(type(leg) is not str or re.fullmatch(_LEG, leg) is None for leg in ids)):
                _problem(at, "legs is not one to three leg IDs")
            places = [int(leg[1:]) for leg in ids]
            if places != list(range(places[0], places[0] + len(places))):
                _problem(at, "legs are not consecutive kit positions in kit order")
            found = ATTEMPT.fullmatch(attempt) if type(attempt) is str else None
            if found is None or found.group(1) != launcher_stem(kit_id, ids):
                _problem(at, "attempt_id is not the attempt ID the launcher builds for its kit and legs")
            if attempt in self.rows:
                raise Refusal(f"{attempt}: two span index rows carry this attempt ID (RL-230 section 1.3)")
            for leg in ids:
                if (kit_id, leg) in legs:
                    raise Refusal(f"{attempt}: {kit_id}/{leg} is in two span index rows")
                legs.add((kit_id, leg))
            for name in ("issue_item", "check_item"):
                item = row[name]
                if (type(item) is not dict or item.keys() != ITEM_KEYS or not _whole(item["number"], 1)
                        or not _whole(item["issued_epoch_s"], 1)):
                    _problem(at, f"{name} is not a RUN_STATE item number with its issued_epoch_s")
            issue, check = row["issue_item"], row["check_item"]
            if not (issue["number"] < check["number"] and issue["issued_epoch_s"] < check["issued_epoch_s"]):
                _problem(at, "the issue item does not precede its Check item, by number and by issued_epoch_s")
            if check["number"] in checks:
                raise Refusal(f"{attempt}: its Check item is named by two span index rows")
            checks.add(check["number"])
            printed = row["kit_sha256_printed"]
            if type(printed) is not list or not printed:
                _problem(at, "kit_sha256_printed is not a non-empty list")
            for entry in printed:
                if (type(entry) is not dict or entry.keys() != PRINTED_KEYS
                        or entry["item"] not in (issue["number"], check["number"])
                        or not printed_matches(entry["text"], row["kit_sha256"])):
                    _problem(at, "a printed kit digest is not its issue or Check item's, or differs from kit_sha256 "
                                 "in a printed character (row 3)")
            if not printed_form(row["offload_manifest_sha256_printed"]):
                _problem(at, "offload_manifest_sha256_printed is not a digest as a Check item prints one")
            if not _whole(row["offload_manifest_files_printed"], 1):
                _problem(at, "offload_manifest_files_printed is not a positive file count")
            window = row["batch_window_check_printed"]
            if type(window) is not str or WINDOW.fullmatch(window) is None:
                _problem(at, "batch_window_check_printed is not HH:MM-HH:MM")
            if kits.setdefault(kit_id, row["kit_sha256"]) != row["kit_sha256"]:
                raise Refusal(f"{attempt}: kit {kit_id} carries two digests in the span index")
            self.rows[attempt] = row
        require(len(set(kits.values())) == len(kits), "span index: one digest is named for two kits")
        self.legs = frozenset(legs)

    def for_directory(self, directory):
        """Row 1: the one index row whose attempt ID this receipt directory carries."""
        fits = [attempt for attempt in self.rows if directory_fits(directory, attempt)]
        if len(fits) != 1:
            raise Refusal(f"{directory}: span index match failed at row 1 ({MATCH_ROWS[1]}): "
                          f"{len(fits)} index rows fit this receipt directory")
        return self.rows[fits[0]]


def check_item_digest(item_text):
    """The one offload-manifest digest a Check item prints in its labelled field, as printed."""
    found = {match.group(1) for match in LABELLED.finditer(item_text or "")}
    require(len(found) == 1, f"the Check item prints {len(found)} labelled offload-manifest digests, not one")
    return found.pop()


def match_span(row, *, directory, receipt, kit_sha256, kit_pin, receipt_sha256, pinned):
    """All seven rows of RL-230 section 1.3 for one receipt, or a refusal naming the span and the failed row.

    ``receipt`` is the typed receipt stage 1 holds (a pin-A receipt after ``description_pin_a.receipt``) and
    ``receipt_sha256`` the digest of the bytes it was parsed from. ``pinned`` joins the span's RL-194 pin entry
    to its Check: (the pinned digest of the receipt file, the offload manifest's full sha256, the Check item
    number, the digest that item prints, the number of lines of the offload manifest), or None when the manifest
    pins no inputs (then row 7 cannot hold).

    Row 6 passes only when ``batch_windows`` is one window equal to the Check's printed one (RL-232 section 2.2).
    Row 7 needs both digest links and a line count equal to the Check's printed file count (section 2.3).
    """
    span = row["attempt_id"]

    def fail(number, why):
        raise Refusal(f"{span}: span index match failed at row {number} ({MATCH_ROWS[number]}): {why}")
    if not directory_fits(directory, span):
        fail(1, f"the receipt directory is {directory}")
    if receipt.get("kit_id") != row["kit_id"]:
        fail(2, "the receipt names another kit")
    if not (receipt.get("kit_sha256") == row["kit_sha256"] == kit_sha256):
        fail(3, "receipt, index and manifest do not carry one kit digest")
    if not (receipt.get("runner_pin") == row["frozen_pin"] == kit_pin):
        fail(4, "receipt, index and kit do not carry one frozen pin")
    if receipt.get("legs") != row["legs"]:
        fail(5, "the receipt's roster is not the issued leg list, in order")
    started, windows = receipt.get("started_epoch_s"), receipt.get("batch_windows")
    if (type(started) not in (int, Decimal)
            or not row["issue_item"]["issued_epoch_s"] <= started <= row["check_item"]["issued_epoch_s"]):
        fail(6, "started is absent, before the item that carried the issue, or after the Check item")
    if windows != [row["batch_window_check_printed"]]:
        fail(6, "batch_windows is not the one window the Check item printed")
    if pinned is None:
        fail(7, "the manifest pins no inputs, so the receipt chains to no Check")
    pinned_receipt, offload, check_number, check_printed, lines = pinned
    if receipt_sha256 != pinned_receipt:
        fail(7, "the parsed receipt is not the file its offload manifest lists")
    if check_number != row["check_item"]["number"]:
        fail(7, "the pin list and the index name different Check items")
    if check_printed != row["offload_manifest_sha256_printed"] or not printed_matches(check_printed, offload):
        fail(7, "the Check item's printed offload-manifest digest differs in a printed character")
    if lines != row["offload_manifest_files_printed"]:
        fail(7, "the offload manifest's line count is not the file count the Check item printed")
    return span, attempt_number(span)
