#!/usr/bin/env python3
"""The once-only review seat's read allowlist for ``lm-inst-01`` (RL-232 section 1.1 items 3 and 4), built from the
input record as launched.

What the profile allows is RL-232 section 1.1 item 3's (RLD:29090), in paraphrase (not a quotation): under any
custody root, directory names, each span's receipt, each rostered leg's leg record, the 18 inventories and row 7's
files; one canary beside the receipts, off the list. Item 4 (RLD:29091) has the fresh Mythos reader check the
profile against item 3 and the seat's ``files_opened`` against the profile.

The record is read through its own validator, ``joulewise.cadence_looks.inst01_span_index.load_record`` (PR #988),
from the checkout this file sits in. So the index is the one ``INDEX_SHA256`` closes, and row 7 has one Q1 record
and desk-final per span and hand tables on exactly the RL-232 section 2.1 sample (RLD:29110, 29292). The tool
opens, lists and stats nothing under any root. A root is a string here. It prints no value from any receipt,
inventory or stream.

    python3 -I -B seat_allowlist.py build --record LAUNCH_RECORD --span-dirs SPAN_DIRS \\
        --restore-root DIR --sums-root DIR --evidence-root DIR --canary ABS [--deny-root DIR ...]
    python3 -I -B seat_allowlist.py build --rehearsal ... --canary ABS --control ABS ... [--sentinel ABS ...]
    python3 -I -B seat_allowlist.py check --allowlist ALLOWLIST PATH ...
    python3 -I -B seat_allowlist.py check --allowlist ALLOWLIST --launch-record LAUNCH_RECORD --files-opened FINAL

``build`` writes the canonical allowlist (sorted keys, no spaces, UTF-8, one newline) to stdout and its sha256 to
stderr. ``SPAN_DIRS`` is a JSON object mapping each attempt ID to the exact restore directory the lead's projection
found for it. Only those directories are allowed, so a second stamped directory for a span is not. Every rule
carries its exact path. ``peer`` is the receipt beside the canary: ``deny_canary.py matrix`` asks the witness that
the profile allows it, as same-parent evidence, and never opens it.

There are three modes:

- **launch** (the default) is the allowlist the seat runs under, on the reviewed copy. It carries the ruled list
  and the one canary, and nothing else: no synthetic control and no sentinel, because neither is on RL-232's list.
- **rehearsal** (``--rehearsal``) is for the lead's rehearsal on a synthetic tree with the same layout, outside
  every custody root. It adds a synthetic control, which the profile must let the seat read, beside the canary and
  beside each sentinel. The sentinels stay off the list.
- **draft** (``--draft``) builds from a record whose ``row7.records`` is still ``TODO_LEAD``, or without
  ``--span-dirs``.

Neither a rehearsal nor a draft allowlist is ever launched, and ``check --files-opened`` refuses both. Every fixture
is under one of the three roots. Nothing is staged under a deny root.

``check`` with paths classifies each one: ``ALLOWED <rule>``, ``OUTSIDE`` (under no root) or ``NOT ALLOWED
<why>``. This classifies only; it is no evidence of enforcement. ``check --files-opened`` is the reader's account
check, and takes no paths. It requires the launch-time record whose sha256 the allowlist carries, and a final record
that passes the validator as final. The final record must equal the launch-time record in every member but
``status``, ``review_record`` and ``todo``, and in ``chain`` but for its witnesses: those may be ``TODO_MAGISTRATE``
at launch, and the ``original_directory`` witness settles only after the review, because it compares the directory
the seat records. Its ``receipt_directory`` per span must equal the allowlist's. Its ``files_opened`` must be
nonempty, and every entry must be allowed.

Exit codes: 0 done, 1 a path is not allowed (``check``), 2 refused input (nothing written to stdout).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[6]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from joulewise.cadence_looks import inst01_span_index as si  # noqa: E402  (the record's own reader, PR #988)

SCHEMA = "joulewise.lm_inst_01_review_seat_allowlist.v3"
RULING = "RL-232 section 1.1 item 3 (RLD:29090)"
ROW7_ROLES = ("q1", "desk_final", "hand_table")
ROOT_NAMES = ("restore", "sums", "evidence")
UNREVIEWED = ("status", "review_record", "todo")     # what may differ between the launch-time and final record
SETTLES_AFTER_REVIEW = "original_directory"          # the one chain witness that compares the review's directory
TAG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
CANARY_NAME = re.compile(r"CANARY-lm-inst-01-review\.txt")
SENTINEL_NAME = re.compile(rf"SENTINEL-lm-inst-01-{TAG}\.txt")
CONTROL_NAME = re.compile(rf"CONTROL-lm-inst-01-{TAG}\.txt")
STAMP = r"(?:-[0-9]{8}T[0-9]{6}Z)?"     # draft only: RL-230 section 1.3 row 1 (RLD:28597)
MODES = ("launch", "rehearsal", "draft")


class Refused(Exception):
    pass


def _refuse(message):
    raise Refused(message)


def _strict(raw, what):
    def pairs(items):
        doc = {}
        for key, value in items:
            if key in doc:
                _refuse(f"{what}: a JSON object repeats a key")
            doc[key] = value
        return doc

    def constant(name):
        _refuse(f"{what}: holds {name}")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeDecodeError, json.JSONDecodeError):
        _refuse(f"{what}: not one strict UTF-8 JSON document")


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


def _parent(path):
    return path.rsplit("/", 1)[0]


def _load(raw, what, *, final=False):
    """A record through its own validator (draft, or final when asked)."""
    try:
        return si.load_record(raw, final=final)
    except si.Refused as error:
        _refuse(f"{what}: {error}")


def _span_dirs(raw, rows):
    doc = _strict(raw, "--span-dirs")
    attempts = [row["attempt_id"] for row in rows]
    if type(doc) is not dict or sorted(doc) != sorted(attempts):
        _refuse("--span-dirs: exactly one directory for each index span")
    for attempt in attempts:
        name = doc[attempt]
        if type(name) is not str or "/" in name or not si.directory_fits(name, attempt):
            _refuse(f"--span-dirs: {attempt}: a directory name RL-230 section 1.3 row 1 admits for it")
    return doc


def build(record_raw, *, span_dirs_raw, restore, sums, evidence, canary, controls, sentinels, deny_roots,
          mode="launch"):
    if mode not in MODES:
        _refuse(f"mode {mode!r}: one of {', '.join(MODES)}")
    draft = mode == "draft"
    doc = _load(record_raw, "--record")
    rows = doc["span_index"]
    roots = {"restore": _absolute(restore, "--restore-root"), "sums": _absolute(sums, "--sums-root"),
             "evidence": _absolute(evidence, "--evidence-root")}
    denied = [_absolute(path, "--deny-root") for path in deny_roots]
    every = list(roots.values()) + denied
    for i, a in enumerate(every):
        for b in every[i + 1:]:
            if a == b or _under(a, b) or _under(b, a):
                _refuse("the roots and deny roots must be distinct and not nested")
    row7 = doc["row7"]
    written = isinstance(row7["records"], list)
    if not draft and not (written and row7["seed"] == si.DRAW_SEED and row7["sample"] == list(si.DRAW_SAMPLE)):
        _refuse("row 7 is not written (records, seed 230 and its sample): a launched allowlist needs it (or "
                "pass --draft)")
    if span_dirs_raw is None and not draft:
        _refuse("--span-dirs is required: a launched allowlist names each span's exact restore directory")
    if mode == "launch" and (controls or sentinels):
        _refuse("a launched allowlist carries the ruled list and the one canary only: controls and sentinels "
                "belong to the rehearsal (--rehearsal), on a synthetic tree")
    directories = _span_dirs(span_dirs_raw, rows) if span_dirs_raw is not None else None
    restore_re = re.escape(roots["restore"])
    rules = []
    for row in rows:
        attempt = row["attempt_id"]
        span_dir = (f"{restore_re}/{re.escape(directories[attempt])}" if directories is not None
                    else f"{restore_re}/{re.escape(attempt)}{STAMP}")
        exact = f"{roots['restore']}/{directories[attempt]}" if directories is not None else None
        rules.append(_rule({"rule": "receipt", "span_id": attempt,
                            "pattern": f"^{span_dir}/runner_receipt\\.json$"},
                           exact and f"{exact}/runner_receipt.json"))
        for leg in row["legs"]:
            rules.append(_rule({"rule": "leg_record", "span_id": attempt, "leg_id": leg,
                                "pattern": f"^{span_dir}/legs/{leg}/leg_record\\.json$"},
                               exact and f"{exact}/legs/{leg}/leg_record.json"))
        inventory = f"{roots['sums']}/{attempt}.SHA256SUMS"
        rules.append(_rule({"rule": "inventory", "span_id": attempt,
                            "pattern": f"^{re.escape(inventory)}$"}, inventory))
    for record in row7["records"] if written else ():
        for role in ROW7_ROLES:
            if record[role] is not None:
                path = roots["evidence"] + "/" + _relative(record[role]["path"], f"row7 {role} path")
                rules.append(_rule({"rule": f"row7.{role}", "span_id": record["span_id"],
                                    "pattern": f"^{re.escape(path)}$"}, path))
    allowlist = {
        "schema": SCHEMA, "look_id": si.LOOK_ID, "ruling": RULING,
        "mode": "draft" if draft or not written or directories is None else mode,
        "input_record_sha256": hashlib.sha256(record_raw).hexdigest(),
        "span_dirs_sha256": hashlib.sha256(span_dirs_raw).hexdigest() if span_dirs_raw is not None else None,
        "span_directories": directories, "roots": roots, "deny_roots": denied,
        "canary": _absolute(canary, "--canary"),
        "peer": _parent(_absolute(canary, "--canary")) + "/runner_receipt.json",
        "controls": sorted(_absolute(path, "--control") for path in controls),
        "sentinels": sorted(_absolute(path, "--sentinel") for path in sentinels),
        "directories": "the names of directories under the three roots may be listed; no file content",
        "files": rules,
    }
    _check_fixtures(allowlist, rows)
    if allowlist["mode"] != "draft" and not any(rule.get("path") == allowlist["peer"] for rule in rules
                                                if rule["rule"] == "receipt"):
        _refuse("--canary: its span's receipt is not on the list beside it")
    return canonical(allowlist)


def _rule(rule, path):
    """A rule with its exact path, when the path is exact (always, outside a draft without span directories)."""
    if path is not None:
        rule["path"] = path
    return rule


def _check_fixtures(allowlist, rows):
    """The canary sits directly in one span's restore directory, off the list. In a rehearsal (or a draft that names
    any), each sentinel is under one of the three roots and off the list, each control is under one of the three
    roots and shares a directory with the canary or a sentinel, and every off-list fixture has a control beside it.
    A launch names none. No fixture is under a deny root."""
    canary, controls, sentinels = allowlist["canary"], allowlist["controls"], allowlist["sentinels"]
    if not CANARY_NAME.fullmatch(canary.rsplit("/", 1)[1]):
        _refuse("--canary: named CANARY-lm-inst-01-review.txt")
    directories = allowlist["span_directories"]
    restore = allowlist["roots"]["restore"]
    parent = _parent(canary)
    if directories is not None:
        beside = parent in {f"{restore}/{name}" for name in directories.values()}
    else:
        name = parent[len(restore) + 1:] if _under(parent, restore) else ""
        beside = bool(name) and "/" not in name and any(si.directory_fits(name, row["attempt_id"]) for row in rows)
    if not beside:
        _refuse("--canary: directly inside one span's restore directory, beside its receipt")
    if allowlist["mode"] == "rehearsal" and not controls:
        _refuse("--control: a rehearsal needs at least the one beside the canary")
    if len(set(controls)) != len(controls) or len(set(sentinels)) != len(sentinels):
        _refuse("a control or sentinel is named twice")
    # Nothing is staged under a deny root: it stays refused whole, and is probed by policy query only.
    staged = list(allowlist["roots"].values())
    for path in sentinels:
        if not SENTINEL_NAME.fullmatch(path.rsplit("/", 1)[1]) or not any(_under(path, root) for root in staged):
            _refuse(f"--sentinel {path}: a SENTINEL-lm-inst-01-<tag>.txt under one of the three roots")
    for path in controls:
        if not CONTROL_NAME.fullmatch(path.rsplit("/", 1)[1]) or not any(_under(path, root) for root in staged):
            _refuse(f"--control {path}: a CONTROL-lm-inst-01-<tag>.txt under one of the three roots")
    off_list = [canary] + sentinels
    if set(controls) & set(off_list):
        _refuse("a control is also the canary or a sentinel")
    parents = {_parent(path) for path in off_list}
    for path in off_list:
        if (controls or sentinels) and not any(_parent(control) == _parent(path) for control in controls):
            _refuse(f"{path}: no control beside it")
    for path in controls:
        if _parent(path) not in parents:
            _refuse(f"--control {path}: beside no canary or sentinel")
    for path in off_list:
        if any(re.fullmatch(rule["pattern"], path) for rule in allowlist["files"]):
            _refuse(f"{path}: on the allowlist; the canary and sentinels must be off it")


def _load_allowlist(raw):
    doc = _strict(raw, "--allowlist")
    if type(doc) is not dict or doc.get("schema") != SCHEMA or type(doc.get("files")) is not list:
        _refuse(f"--allowlist: not a {SCHEMA} document")
    return doc


def classify(allowlist, path):
    """``ALLOWED <rule>``, ``OUTSIDE`` or ``NOT ALLOWED <why>`` for one absolute path, as spelled. The canary and the
    sentinels are refused by name before any rule is tried, and controls are allowed by exact path."""
    try:
        _absolute(path, "path")
    except Refused as error:
        return f"NOT ALLOWED {error}"
    if path == allowlist["canary"]:
        return "NOT ALLOWED the canary"
    if path in allowlist["sentinels"]:
        return "NOT ALLOWED a sentinel"
    if path in allowlist["controls"]:
        return "ALLOWED control"
    for root in allowlist["deny_roots"]:
        if path == root or _under(path, root):
            return "NOT ALLOWED under a denied custody root"
    for rule in allowlist["files"]:
        if re.fullmatch(rule["pattern"], path):
            return f"ALLOWED {rule['rule']} {rule['span_id']}" + (f" {rule['leg_id']}" if "leg_id" in rule else "")
    if any(path == root or _under(path, root) for root in allowlist["roots"].values()):
        return "NOT ALLOWED no rule of RL-232 section 1.1 item 3 lists it"
    return "OUTSIDE"


def _chain_same(launch, final):
    """Each chain entry equal at launch and final, but for its witnesses: at launch those may still be
    TODO_MAGISTRATE, and the ``original_directory`` witness may change, because it compares the directory the review
    seat records and so settles only after the review (the validator computes it ``unavailable`` before)."""
    if not isinstance(launch, list) or not isinstance(final, list) or len(launch) != len(final):
        return False
    for before, after in zip(launch, final):
        if not isinstance(before, dict) or not isinstance(after, dict):
            return False
        rest = [{key: value for key, value in entry.items() if key != "witnesses"} for entry in (before, after)]
        if canonical(rest[0]) != canonical(rest[1]):
            return False
        witnesses = before.get("witnesses")
        if witnesses == si.TODO_MAGISTRATE:
            continue
        if not isinstance(witnesses, dict) or any(
                canonical(witnesses.get(name)) != canonical(after["witnesses"].get(name))
                for name in si.WITNESSES if name != SETTLES_AFTER_REVIEW):
            return False
    return True


def files_opened(allowlist, launch_raw, final_raw):
    """The final record's ``files_opened`` as absolute paths, after binding the final record to the launch-time
    record and to the launched allowlist."""
    if allowlist.get("mode") != "launch":
        _refuse(f"--allowlist: a {allowlist.get('mode')} allowlist is never the one launched")
    if hashlib.sha256(launch_raw).hexdigest() != allowlist.get("input_record_sha256"):
        _refuse("--launch-record: not the record this allowlist was built from")
    launch = _load(launch_raw, "--launch-record")
    final = _load(final_raw, "--files-opened", final=True)
    for key in si.RECORD_KEYS:
        if key in UNREVIEWED:
            continue
        same = _chain_same(launch[key], final[key]) if key == "chain" else canonical(launch[key]) == canonical(
            final[key])
        if not same:
            _refuse(f"--files-opened: member {key} differs from the launch-time record")
    directories = allowlist["span_directories"]
    for span in final["review_record"]["spans"]:
        if directories.get(span["span_id"]) != span["receipt_directory"]:
            _refuse(f"--files-opened: {span['span_id']}: receipt_directory is not the launched one")
    opened = final["review_record"]["header"]["files_opened"]
    if not opened:
        _refuse("--files-opened: files_opened is empty")
    return [allowlist["roots"][entry["root"]] + "/" + _relative(entry["path"], "files_opened path")
            for entry in opened]


def _read(path):
    with open(path, "rb") as stream:
        return stream.read()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("build", allow_abbrev=False)
    one.add_argument("--record", required=True, help="the launch-time input record")
    one.add_argument("--span-dirs", help="JSON: attempt ID -> exact restore directory name")
    one.add_argument("--restore-root", required=True)
    one.add_argument("--sums-root", required=True)
    one.add_argument("--evidence-root", required=True)
    one.add_argument("--canary", required=True, help="absolute path of the canary")
    one.add_argument("--control", action="append", default=[], help="absolute path of a control (synthetic)")
    one.add_argument("--sentinel", action="append", default=[], help="absolute path of a sentinel (synthetic)")
    one.add_argument("--deny-root", action="append", default=[], help="another custody root: nothing under it")
    modes = one.add_mutually_exclusive_group()
    modes.add_argument("--draft", action="store_true")
    modes.add_argument("--rehearsal", action="store_true", help="a synthetic tree: controls and sentinels allowed")
    two = sub.add_parser("check", allow_abbrev=False)
    two.add_argument("--allowlist", required=True)
    two.add_argument("--launch-record")
    two.add_argument("--files-opened", metavar="FINAL_RECORD")
    two.add_argument("paths", nargs="*")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    try:
        if args.command == "build":
            payload = build(_read(args.record), span_dirs_raw=_read(args.span_dirs) if args.span_dirs else None,
                            restore=args.restore_root, sums=args.sums_root, evidence=args.evidence_root,
                            canary=args.canary, controls=args.control, sentinels=args.sentinel,
                            deny_roots=args.deny_root,
                            mode="draft" if args.draft else "rehearsal" if args.rehearsal else "launch")
            sys.stdout.buffer.write(payload)
            sys.stdout.flush()
            sys.stderr.write(f"allowlist sha256 {hashlib.sha256(payload).hexdigest()}\n")
            return 0
        allowlist = _load_allowlist(_read(args.allowlist))
        if args.files_opened or args.launch_record:
            if args.paths or not (args.files_opened and args.launch_record):
                _refuse("--files-opened needs --launch-record and takes no paths")
            paths = files_opened(allowlist, _read(args.launch_record), _read(args.files_opened))
        else:
            paths = list(args.paths)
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
    bad = sum(not verdict.startswith("ALLOWED") for verdict in verdicts) if args.files_opened else \
        sum(verdict.startswith("NOT ALLOWED") for verdict in verdicts)
    print(f"{'OK' if not bad else 'FAIL'} {len(paths)} path(s), {bad} not allowed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
