#!/usr/bin/env python3
"""The once-only review seat's read allowlist for ``lm-inst-01`` (RL-232 section 1.1 items 3 and 4), built from the
public input record.

RL-232 section 1.1 item 3 (RLD:29090): "The profile allows only these under any custody root: directory names, each
span's ``runner_receipt.json``, each rostered leg's leg record, the 18 inventories and row 7's files. The lead adds
one canary file beside the receipts, off the list." Item 4 (RLD:29091) has the fresh Mythos reader check "the
profile against item 3" and "``files_opened`` against the profile".

This tool reads one file: the input record, which is public and committed. It opens, lists and stats nothing under
any root it is given; a root is a string here. It prints no value from any receipt, inventory or stream.

    python3 -I -B seat_allowlist.py build --record RECORD --restore-root DIR --sums-root DIR --evidence-root DIR \
        --canary RELPATH [--deny-root DIR ...] [--draft]
    python3 -I -B seat_allowlist.py check --allowlist ALLOWLIST PATH ...
    python3 -I -B seat_allowlist.py check --allowlist ALLOWLIST --files-opened RECORD

``build`` writes the canonical allowlist (sorted keys, no spaces, UTF-8, one newline) to stdout and its sha256 to
stderr. The allowlist is a specification: whatever mechanism the lead uses to enforce it on the seat is the
"sandbox profile as launched" whose sha256 the record's header carries (RL-232 section 1.1 item 1), and the canary
is the test that it holds. ``--draft`` builds without row 7's files while the record's ``row7.records`` is still
``TODO_LEAD``; a draft allowlist is never the one launched.

``check`` classifies each path: ``ALLOWED <rule>``, ``OUTSIDE`` (under no root: the profile does not restrict it),
or ``NOT ALLOWED <why>``. It exits 0 when no path is NOT ALLOWED, 1 otherwise, and 2 on bad input. With
``--files-opened`` the paths are the record's ``review_record.header.files_opened`` entries, each joined to the
root it names (``restore``, ``sums`` or ``evidence``). Paths are compared as spelled: absolute, no ``.`` or ``..``
component, no trailing slash, never normalized.

Exit codes: 0 done, 1 a path is not allowed (``check``), 2 refused input (nothing written to stdout).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

SCHEMA = "joulewise.lm_inst_01_review_seat_allowlist.v1"
LOOK_ID = "lm-inst-01"
RULING = "RL-232 section 1.1 item 3 (RLD:29090)"
RECORD_SCHEMA = "joulewise.lm_inst_01_input_record.v1"
TODO = ("TODO_MAGISTRATE", "TODO_LEAD", "TODO_REVIEW_SEAT")
N_SPANS, N_LEGS = 18, 36
ATTEMPT = re.compile(r"cq-f2-inst-(?:p1|0[1-3]-l0[0-9]{2}(?:-l0[0-9]{2}){0,2})-a1")
LEG = re.compile(r"L0(?:0[1-9]|1[0-2])")
# RL-230 section 1.3 row 1 (RLD:28597): the directory is the attempt ID, or the attempt ID, "-" and one UTC stamp
# of the launcher's form (RS406's command; inst01_span_index.directory_fits).
STAMP = r"(?:-[0-9]{8}T[0-9]{6}Z)?"
ROW7_ROLES = ("q1", "desk_final", "hand_table")
ROOT_NAMES = ("restore", "sums", "evidence")


class Refused(Exception):
    pass


def _refuse(message):
    raise Refused(message)


def _strict(raw):
    """One JSON document: duplicate keys, NaN and Infinity refuse."""
    def pairs(items):
        doc = {}
        for key, value in items:
            if key in doc:
                _refuse("a JSON object repeats a key")
            doc[key] = value
        return doc

    def constant(name):
        _refuse(f"a JSON document holds {name}")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeDecodeError, json.JSONDecodeError):
        _refuse("not one strict UTF-8 JSON document")


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def _absolute(path, what):
    """An absolute POSIX path as spelled: no empty, '.' or '..' component and no trailing slash."""
    if type(path) is not str or not path.startswith("/") or path == "/" or path.endswith("/"):
        _refuse(f"{what}: an absolute path with no trailing slash")
    if any(part in ("", ".", "..") for part in path[1:].split("/")):
        _refuse(f"{what}: no empty, '.' or '..' component")
    return path


def _relative(path, what):
    if type(path) is not str or not path or path.startswith("/") or path.endswith("/"):
        _refuse(f"{what}: a relative path with no trailing slash")
    if any(part in ("", ".", "..") for part in path.split("/")):
        _refuse(f"{what}: no empty, '.' or '..' component")
    return path


def _under(path, root):
    return path.startswith(root + "/")


def _index(record):
    """The 18 rows as (attempt ID, legs), checked for shape only. ``inst01_span_index validate`` is the record's
    own reader and closes the index by hash; the lead runs it first (01-index-assembly.md step 1)."""
    if type(record) is not dict or record.get("schema") != RECORD_SCHEMA or record.get("look_id") != LOOK_ID:
        _refuse(f"the record is not {RECORD_SCHEMA} for {LOOK_ID}")
    rows = record.get("span_index")
    if type(rows) is not list or len(rows) != N_SPANS:
        _refuse(f"span_index: exactly {N_SPANS} rows")
    spans, seen_legs = [], set()
    for at, row in enumerate(rows):
        attempt, legs = (row.get("attempt_id"), row.get("legs")) if type(row) is dict else (None, None)
        if type(attempt) is not str or not ATTEMPT.fullmatch(attempt):
            _refuse(f"span_index[{at}].attempt_id: an f2-inst attempt ID")
        kit = row.get("kit_id")
        if type(kit) is not str or not re.fullmatch(r"f2-inst-0[1-3]", kit):
            _refuse(f"span_index[{at}].kit_id: an f2-inst kit ID")
        if type(legs) is not list or not legs or not all(type(leg) is str and LEG.fullmatch(leg) for leg in legs):
            _refuse(f"span_index[{at}].legs: a list of leg IDs")
        keys = {f"{kit}/{leg}" for leg in legs}
        if len(keys) != len(legs) or keys & seen_legs:
            _refuse(f"span_index[{at}].legs: each kit position in exactly one row")
        seen_legs |= keys
        spans.append((attempt, list(legs)))
    if len({attempt for attempt, _ in spans}) != N_SPANS or len(seen_legs) != N_LEGS:
        _refuse(f"span_index: {N_SPANS} distinct attempt IDs and {N_LEGS} distinct kit positions")
    return spans


def _row7_files(record, attempts):
    """Each row-7 file reference of ``row7.records`` as (span ID, role, relative path)."""
    records = record.get("row7", {}).get("records") if type(record.get("row7")) is dict else None
    if records in TODO or type(records) is not list:
        return None
    files = []
    for at, entry in enumerate(records):
        if type(entry) is not dict or entry.get("span_id") not in attempts:
            _refuse(f"row7.records[{at}]: a record for an index span")
        for role in ROW7_ROLES:
            reference = entry.get(role)
            if reference is None and role == "hand_table":
                continue
            if type(reference) is not dict:
                _refuse(f"row7.records[{at}].{role}: a file reference")
            files.append((entry["span_id"], role, _relative(reference.get("path"), f"row7.records[{at}].{role}.path")))
    return files


def build(record_raw, *, restore, sums, evidence, canary, deny_roots, draft):
    record = _strict(record_raw)
    roots = {"restore": _absolute(restore, "--restore-root"), "sums": _absolute(sums, "--sums-root"),
             "evidence": _absolute(evidence, "--evidence-root")}
    denied = [_absolute(path, "--deny-root") for path in deny_roots]
    every = list(roots.values()) + denied
    for i, a in enumerate(every):
        for b in every[i + 1:]:
            if a == b or _under(a, b) or _under(b, a):
                _refuse("the roots and deny roots must be distinct and not nested")
    spans = _index(record)
    attempts = {attempt for attempt, _ in spans}
    restore_re = re.escape(roots["restore"])
    rules = []
    for attempt, legs in spans:
        span_dir = f"{restore_re}/{re.escape(attempt)}{STAMP}"
        rules.append({"rule": "receipt", "span_id": attempt, "pattern": f"^{span_dir}/runner_receipt\\.json$"})
        for leg in legs:
            rules.append({"rule": "leg_record", "span_id": attempt, "leg_id": leg,
                          "pattern": f"^{span_dir}/legs/{leg}/leg_record\\.json$"})
        rules.append({"rule": "inventory", "span_id": attempt,
                      "pattern": f"^{re.escape(roots['sums'])}/{re.escape(attempt)}\\.SHA256SUMS$"})
    row7 = _row7_files(record, attempts)
    if row7 is None and not draft:
        _refuse("row7.records is not filled: build a launched allowlist only from a record whose row 7 is written "
                "(or pass --draft)")
    for span_id, role, path in row7 or ():
        rules.append({"rule": f"row7.{role}", "span_id": span_id,
                      "pattern": f"^{re.escape(roots['evidence'] + '/' + path)}$"})
    canary_path = roots["restore"] + "/" + _relative(canary, "--canary")
    if any(re.fullmatch(rule["pattern"], canary_path) for rule in rules):
        _refuse("the canary path is on the allowlist: put it off the list, beside the receipts")
    allowlist = {
        "schema": SCHEMA, "look_id": LOOK_ID, "ruling": RULING, "draft": bool(row7 is None),
        "input_record_sha256": hashlib.sha256(record_raw).hexdigest(),
        "roots": roots, "deny_roots": denied, "canary": canary_path,
        "directories": "the names of directories under the three roots may be listed; no file content",
        "files": rules,
    }
    return canonical(allowlist)


def _load_allowlist(raw):
    doc = _strict(raw)
    if type(doc) is not dict or doc.get("schema") != SCHEMA or type(doc.get("files")) is not list:
        _refuse(f"not a {SCHEMA} document")
    return doc


def classify(allowlist, path):
    """``ALLOWED <rule>``, ``OUTSIDE`` or ``NOT ALLOWED <why>`` for one absolute path, as spelled."""
    try:
        _absolute(path, "path")
    except Refused as error:
        return f"NOT ALLOWED {error}"
    for root in allowlist["deny_roots"]:
        if path == root or _under(path, root):
            return "NOT ALLOWED under a denied custody root"
    if path == allowlist["canary"]:
        return "NOT ALLOWED the canary"
    for rule in allowlist["files"]:
        if re.fullmatch(rule["pattern"], path):
            return f"ALLOWED {rule['rule']} {rule['span_id']}" + (f" {rule['leg_id']}" if "leg_id" in rule else "")
    if any(path == root or _under(path, root) for root in allowlist["roots"].values()):
        return "NOT ALLOWED no rule of RL-232 section 1.1 item 3 lists it"
    return "OUTSIDE"


def files_opened(allowlist, record_raw):
    """The record's ``files_opened`` as absolute paths, each joined to the root it names."""
    record = _strict(record_raw)
    review = record.get("review_record") if type(record) is dict else None
    header = review.get("header") if type(review) is dict else None
    opened = header.get("files_opened") if type(header) is dict else None
    if type(opened) is not list:
        _refuse("the record carries no review_record.header.files_opened list")
    paths = []
    for at, entry in enumerate(opened):
        if type(entry) is not dict or entry.get("root") not in ROOT_NAMES:
            _refuse(f"files_opened[{at}]: a root of {', '.join(ROOT_NAMES)}")
        paths.append(allowlist["roots"][entry["root"]] + "/" + _relative(entry.get("path"), f"files_opened[{at}].path"))
    return paths


def _read(path):
    with open(path, "rb") as stream:
        return stream.read()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("build", allow_abbrev=False)
    one.add_argument("--record", required=True)
    one.add_argument("--restore-root", required=True)
    one.add_argument("--sums-root", required=True)
    one.add_argument("--evidence-root", required=True)
    one.add_argument("--canary", required=True, help="the canary's path relative to the restore root")
    one.add_argument("--deny-root", action="append", default=[], help="another custody root: nothing under it")
    one.add_argument("--draft", action="store_true")
    two = sub.add_parser("check", allow_abbrev=False)
    two.add_argument("--allowlist", required=True)
    two.add_argument("--files-opened", metavar="RECORD")
    two.add_argument("paths", nargs="*")
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            payload = build(_read(args.record), restore=args.restore_root, sums=args.sums_root,
                            evidence=args.evidence_root, canary=args.canary, deny_roots=args.deny_root,
                            draft=args.draft)
            sys.stdout.buffer.write(payload)
            sys.stdout.flush()
            sys.stderr.write(f"allowlist sha256 {hashlib.sha256(payload).hexdigest()}\n")
            return 0
        allowlist = _load_allowlist(_read(args.allowlist))
        paths = list(args.paths)
        if args.files_opened:
            paths += files_opened(allowlist, _read(args.files_opened))
        if not paths:
            _refuse("no path to check")
        verdicts = [classify(allowlist, path) for path in paths]
    except Refused as error:
        sys.stderr.write(f"REFUSED {error}\n")
        return 2
    except OSError as error:
        sys.stderr.write(f"REFUSED an input file cannot be read: {type(error).__name__}\n")
        return 2
    for path, verdict in zip(paths, verdicts):
        print(f"{verdict}\t{path}")
    bad = sum(verdict.startswith("NOT ALLOWED") for verdict in verdicts)
    print(f"{'OK' if not bad else 'FAIL'} {len(paths)} path(s), {bad} not allowed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
