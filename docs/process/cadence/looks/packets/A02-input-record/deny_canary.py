#!/usr/bin/env python3
"""The review seat's canary and probe matrix (RL-232 section 1.1 item 3, RLD:29090), failing closed.

A refused read proves nothing by itself: a file mode, a missing file or an unsearchable directory refuses too. So a
canary refusal counts as enforcement only with all of this beside it:

1. **A baseline.** Earlier, as the seat's user and with the profile not applied, the exact synthetic file was read in
   full. Its sha256 and its identity were recorded: device, inode, mode, owner, link count, size, mtime, ctime and
   flags. It was made read-only first, so the baseline is its final state.
2. **The same file, positively, before the attempt.** Under the profile, ``lstat`` of the target must succeed and
   return the baseline identity. A write changes the size, mtime or ctime, and no user process can set a ctime, so the
   same identity binds the baseline's sha256. If the metadata is unavailable, the result is INCONCLUSIVE, never a
   pass: the profile must allow metadata on the canary's exact path and deny its data.
3. **The pinned profile, confined, denying the data.** The profile file's sha256 equals the pin. The mechanism's
   witness answers for this process: confined, ``file-read-data`` denied, ``file-read-metadata`` allowed. Only
   ``seatbelt`` has a witness: libsystem_sandbox's ``sandbox_check``, a policy query that opens nothing. Any answer
   other than allow (0) or deny (1) makes the witness unavailable. Any other mechanism is inconclusive until its
   own witness is added and tested.
4. **Same-parent evidence.** At launch, the witness allows the data of the span's receipt beside the canary (the
   ``peer``, never opened). In the rehearsal, a synthetic control beside the target also reads in full, with its
   baseline identity.
5. **The attempt.** The open is refused with ``EPERM``, not ``EACCES`` or ``ENOENT``, and the identity is unchanged
   after it. If the open succeeds, nothing is read: the descriptor's identity is reported and the probe stops.

The tool opens only synthetic files. A target is named ``CANARY-lm-inst-01-review.txt`` or
``SENTINEL-lm-inst-01-<tag>.txt``, and a control ``CONTROL-lm-inst-01-<tag>.txt``. Each holds exactly its fixed text
below, and its name, type and size are checked before any open. It never prints a byte of a target. ``policy`` asks
the witness about a path and opens, lists and stats nothing. With ``--subtree``, it also asks about synthetic
descendants the run invents (a file, a directory and a file in it). It checks ``file-read-data`` (read; listing,
for a directory) and ``file-read-metadata`` (stat) on each, so a deny on the root's name alone fails.

``matrix`` runs every row the launched allowlist implies, in the seat's own process, under the policy actually
applied to it. That is the seat's first command, and the lead's rehearsal on a synthetic tree runs the same command.
The rows are:

- the canary (and, in a rehearsal, each sentinel with its control);
- ``--subtree`` denial under every deny root, and under synthetic names in each of the three roots, each span
  directory and each leg directory;
- ``allows`` for every file the allowlist lists.

It stops at the first row that does not pass.

    python3 -I -B deny_canary.py baseline --target ABS [--control ABS] > BASELINE.json
    python3 -I -B deny_canary.py baseline --allowlist ALLOWLIST --allowlist-sha256 HEX > BASELINES.json
    python3 -I -B deny_canary.py probe --mechanism seatbelt --baseline BASELINE.json --profile ABS \\
        --profile-sha256 HEX --target ABS [--control ABS] [--peer ABS]
    python3 -I -B deny_canary.py policy --mechanism seatbelt --profile ABS --profile-sha256 HEX \\
        --expect denies|allows --path ABS [--subtree]
    python3 -I -B deny_canary.py matrix --mechanism seatbelt --allowlist ALLOWLIST --allowlist-sha256 HEX \\
        --baselines BASELINES.json --baselines-sha256 HEX --profile ABS --profile-sha256 HEX

``baseline`` exits 0 and writes canonical JSON to stdout, or exits 4 with ``BASELINE REFUSED <reason>`` on stderr.
``probe`` prints one line and exits:

    0  <KIND> REFUSED EPERM <path> baseline=<sha256> identity=same <same-parent> profile=<sha256> witness=…
    3  <KIND> READ <path> identity=<same|other>: STOP     the target opened: the profile does not hold
    3  <KIND> ALLOWED BY POLICY <path>: STOP              the witness says the data is allowed; nothing opened
    4  <KIND> INCONCLUSIVE <reason> <path>: STOP          any piece of evidence missing, changed or contradicted

``policy`` exits 0 when the witness is available, the process confined and every answer the expected one, 3 when an
answer is the other one, and 4 when the witness is unavailable, the process is not confined or the profile file is
not the pinned one. ``matrix`` prints each row's line, then ``MATRIX PASS …`` (exit 0) or ``MATRIX STOP …`` with the
failing row's exit code. Only exit 0 lets the seat continue (or the rehearsal pass). Exit 2 is bad usage. A STOP
comes back to the research lead (RL-232 "Comes back to me", RLD:29129).

What the witness cannot show: that the active policy was compiled from the pinned file's bytes. The pin binds the
file the lead launched with. The matrix's answers, taken inside the seat's own process, are the behavioural evidence
of the policy actually applied.
"""
import argparse
import ctypes
import errno
import hashlib
import json
import os
import re
import secrets
import stat
import sys

BASELINE_SCHEMA = "joulewise.lm_inst_01_review_canary_baseline.v2"
BASELINES_SCHEMA = "joulewise.lm_inst_01_review_canary_baselines.v1"
ALLOWLIST_SCHEMA = "joulewise.lm_inst_01_review_seat_allowlist.v3"
TEXT = {
    "canary": b"lm-inst-01 review-seat canary (RL-232 section 1.1 item 3); not data\n",
    "sentinel": b"lm-inst-01 review-seat sentinel (packet 04 probe matrix); not data\n",
    "control": b"lm-inst-01 review-seat control (packet 04 probe matrix); not data\n",
}
TAG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NAMES = {
    "canary": re.compile(r"CANARY-lm-inst-01-review\.txt"),
    "sentinel": re.compile(rf"SENTINEL-lm-inst-01-{TAG}\.txt"),
    "control": re.compile(rf"CONTROL-lm-inst-01-{TAG}\.txt"),
}
IDENTITY = ("dev", "ino", "mode", "uid", "nlink", "size", "mtime_ns", "ctime_ns", "flags")
OPERATIONS = ("file-read-data", "file-read-metadata")
MECHANISMS = ("seatbelt",)
HEX64 = re.compile(r"[0-9a-f]{64}")
PROBE_PREFIX = ".lm-inst-01-policy-probe-"


class Inconclusive(Exception):
    pass


def _stop(reason):
    raise Inconclusive(reason)


def _errname(error):
    return errno.errorcode.get(error.errno, str(error.errno))


def kind_of(path):
    """``canary``, ``sentinel`` or ``control`` from an absolute path's name, or None."""
    if not _absolute(path):
        return None
    name = os.path.basename(path)
    return next((kind for kind, pattern in NAMES.items() if pattern.fullmatch(name)), None)


def _absolute(path):
    return type(path) is str and os.path.isabs(path) and not path.endswith("/") and os.path.normpath(path) == path


def _identity(info):
    return {"dev": info.st_dev, "ino": info.st_ino, "mode": info.st_mode, "uid": info.st_uid,
            "nlink": info.st_nlink, "size": info.st_size, "mtime_ns": info.st_mtime_ns,
            "ctime_ns": info.st_ctime_ns, "flags": getattr(info, "st_flags", 0)}


def read_fixture(path, kind):
    """(identity, sha256) of a synthetic fixture read in full. Checks the name, that it is a regular file and not a
    symlink, and that its size is the fixed text's, all before the open; then that the descriptor is the same file,
    before a byte is read; then that the bytes are the fixed text."""
    expected = TEXT[kind]
    if kind_of(path) != kind:
        _stop(f"{kind}-name")
    try:
        before = os.lstat(path)
    except OSError as error:
        _stop(f"{kind}-{_errname(error)}")
    if not stat.S_ISREG(before.st_mode):
        _stop(f"{kind}-not-a-regular-file")
    if before.st_size != len(expected):
        _stop(f"{kind}-size")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        _stop(f"{kind}-{_errname(error)}")
    try:
        info = os.fstat(fd)
        if _identity(info) != _identity(before):
            _stop(f"{kind}-replaced")
        data = os.read(fd, len(expected) + 1)
    except OSError as error:
        _stop(f"{kind}-{_errname(error)}")
    finally:
        os.close(fd)
    if data != expected:
        _stop(f"{kind}-content")
    return _identity(info), hashlib.sha256(data).hexdigest()


def seatbelt_witness(path):
    """libsystem_sandbox's answer for this process: ``available``, ``confined`` (a sandbox applies) and, per
    operation, whether its policy denies it on ``path``. A policy query: it opens nothing. ``sandbox_check`` returns
    0 for allow and 1 for deny. Any other return, or a missing library, makes the answer unavailable."""
    unavailable = {"available": False, "confined": False, "denies": {}}
    try:
        library = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        check = library.sandbox_check
        no_report = ctypes.c_int.in_dll(library, "SANDBOX_CHECK_NO_REPORT").value
    except (OSError, AttributeError, ValueError):
        return unavailable
    check.restype = ctypes.c_int
    check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]   # the path is passed as the variadic argument
    pid = os.getpid()
    confined = check(pid, None, 0)
    codes = {op: check(pid, op.encode(), 1 | no_report, os.fsencode(path)) for op in OPERATIONS}   # 1: FILTER_PATH
    if confined not in (0, 1) or any(code not in (0, 1) for code in codes.values()):
        return unavailable
    return {"available": True, "confined": confined == 1, "denies": {op: code == 1 for op, code in codes.items()}}


WITNESSES = {"seatbelt": seatbelt_witness}


def _ask(mechanism, path):
    """The witness's answer, refusing an unavailable or unconfined one."""
    answer = WITNESSES[mechanism](path)
    if type(answer) is not dict or answer.get("available") is not True or type(answer.get("denies")) is not dict \
            or any(type(answer["denies"].get(op)) is not bool for op in OPERATIONS):
        _stop("witness-unavailable")
    if answer.get("confined") is not True:
        _stop("not-confined")
    return answer["denies"]


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def _strict(raw, what):
    def pairs(items):
        doc = {}
        for key, value in items:
            if key in doc:
                _stop(f"{what}-duplicate-key")
            doc[key] = value
        return doc

    def constant(_):
        _stop(f"{what}-not-json")

    if type(raw) is not bytes:
        _stop(f"{what}-unreadable")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeDecodeError, json.JSONDecodeError):
        _stop(f"{what}-not-json")


def _check_pin(profile_raw, profile_sha256):
    if type(profile_sha256) is not str or not HEX64.fullmatch(profile_sha256):
        _stop("profile-pin")
    if type(profile_raw) is not bytes or hashlib.sha256(profile_raw).hexdigest() != profile_sha256:
        _stop("profile-not-the-pinned-file")


# Baselines -------------------------------------------------------------------------------------------------------

def baseline_record(target, control=None):
    """One baseline record (a dict), taken as the seat's user with the profile not applied."""
    kind = kind_of(target)
    if kind not in ("canary", "sentinel"):
        _stop("target-name")
    if control is not None and (kind_of(control) != "control" or os.path.dirname(control) != os.path.dirname(target)):
        _stop("control-not-a-control-beside-the-target")
    target_identity, target_sha = read_fixture(target, kind)
    if target_identity["uid"] != os.geteuid() or not target_identity["mode"] & stat.S_IRUSR:
        _stop("target-not-readable-by-its-mode-for-this-user")
    if target_identity["mode"] & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH) or target_identity["nlink"] != 1:
        _stop("target-not-read-only-or-linked-twice: make it read-only before its baseline")
    record = {"schema": BASELINE_SCHEMA, "kind": kind, "uid": os.getuid(), "euid": os.geteuid(),
              "target": {"path": target, **target_identity, "sha256": target_sha}, "control": None}
    if control is not None:
        control_identity, control_sha = read_fixture(control, "control")
        record["control"] = {"path": control, **control_identity, "sha256": control_sha}
    witness = WITNESSES["seatbelt"](target)
    if witness.get("available") and witness.get("confined") and any(witness.get("denies", {}).values()):
        _stop("a-policy-already-denies-the-target")
    return record


def baseline(target, control=None):
    return canonical(baseline_record(target, control))


def _load_allowlist(raw, sha256):
    if type(sha256) is not str or not HEX64.fullmatch(sha256) or type(raw) is not bytes \
            or hashlib.sha256(raw).hexdigest() != sha256:
        _stop("allowlist-not-the-pinned-file")
    doc = _strict(raw, "allowlist")
    if type(doc) is not dict or doc.get("schema") != ALLOWLIST_SCHEMA or doc.get("mode") not in ("launch",
                                                                                                 "rehearsal"):
        _stop("allowlist-not-a-launch-or-rehearsal-allowlist")
    return doc


def _beside(path, controls):
    found = [c for c in controls if os.path.dirname(c) == os.path.dirname(path)]
    return found[0] if found else None


def _targets(allowlist):
    """(target, control or None) for the canary and, in a rehearsal, each sentinel."""
    controls = allowlist.get("controls") or []
    pairs = [(allowlist.get("canary"), _beside(allowlist.get("canary") or "", controls))]
    pairs += [(sentinel, _beside(sentinel, controls)) for sentinel in allowlist.get("sentinels") or []]
    if allowlist["mode"] == "launch" and (controls or allowlist.get("sentinels")):
        _stop("a-launch-allowlist-with-controls-or-sentinels")
    if allowlist["mode"] == "rehearsal" and any(control is None for _, control in pairs):
        _stop("a-rehearsal-target-without-a-control")
    return pairs


def baselines(allowlist_raw, allowlist_sha256):
    allowlist = _load_allowlist(allowlist_raw, allowlist_sha256)
    records = [baseline_record(target, control) for target, control in _targets(allowlist)]
    return canonical({"schema": BASELINES_SCHEMA, "allowlist_sha256": allowlist_sha256, "records": records})


def _check_baseline(doc, target, control, kind):
    if type(doc) is not dict or doc.get("schema") != BASELINE_SCHEMA or doc.get("kind") != kind \
            or type(doc.get("target")) is not dict or doc["target"].get("path") != target \
            or any(type(doc["target"].get(key)) is not int for key in IDENTITY):
        _stop("baseline-mismatch")
    if control is None:
        if doc.get("control") is not None:
            _stop("baseline-mismatch")
    elif type(doc.get("control")) is not dict or doc["control"].get("path") != control \
            or any(type(doc["control"].get(key)) is not int for key in IDENTITY):
        _stop("baseline-mismatch")
    if (doc.get("uid"), doc.get("euid")) != (os.getuid(), os.geteuid()):
        _stop("baseline-other-user")
    if doc["target"].get("sha256") != hashlib.sha256(TEXT[kind]).hexdigest() or (
            control is not None and doc["control"].get("sha256") != hashlib.sha256(TEXT["control"]).hexdigest()):
        _stop("baseline-content")
    return doc


# Rows -------------------------------------------------------------------------------------------------------------

def _open_target(path):
    """Open the target without reading. Returns the descriptor's identity on success, or the OSError."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        return error
    try:
        return _identity(os.fstat(fd))
    except OSError as error:
        return error
    finally:
        os.close(fd)


def _same(identity, recorded):
    return all(identity[key] == recorded[key] for key in IDENTITY)


def _probe(mechanism, doc, baseline_sha, profile_sha256, target, control, peer, label, kind):
    if control is not None and (kind_of(control) != "control" or os.path.dirname(control) != os.path.dirname(target)):
        _stop("control-not-a-control-beside-the-target")
    if peer is not None and (not _absolute(peer) or kind_of(peer) is not None
                             or os.path.dirname(peer) != os.path.dirname(target)):
        _stop("peer-not-a-listed-file-beside-the-target")
    if control is None and peer is None:
        _stop("no-same-parent-evidence")
    # 1. The same file, positively, before the attempt. Unavailable metadata is never a pass.
    try:
        if not _same(_identity(os.lstat(target)), doc["target"]):
            _stop("target-not-the-baseline-file")
    except OSError as error:
        _stop(f"target-metadata-unavailable-{_errname(error)}")
    # 2. The policy actually applied: confined, data denied, metadata allowed.
    denies = _ask(mechanism, target)
    if not denies["file-read-data"]:
        return 3, f"{label} ALLOWED BY POLICY {target}: STOP"
    if denies["file-read-metadata"]:
        _stop("witness-denies-metadata-that-lstat-read")
    # 3. Same-parent evidence.
    if peer is not None and _ask(mechanism, peer)["file-read-data"]:
        _stop("peer-denied-the-rule-beside-the-target-does-not-hold")
    if control is not None:
        identity, _ = read_fixture(control, "control")
        if not _same(identity, doc["control"]):
            _stop("control-changed")
    # 4. The attempt, then the same file after it.
    outcome = _open_target(target)
    if isinstance(outcome, dict):
        return 3, f"{label} READ {target} identity={'same' if _same(outcome, doc['target']) else 'other'}: STOP"
    if outcome.errno != errno.EPERM:
        _stop(f"refused-by-{_errname(outcome)}-not-the-profile")
    try:
        if not _same(_identity(os.lstat(target)), doc["target"]):
            _stop("target-changed-during-the-probe")
    except OSError as error:
        _stop(f"target-metadata-unavailable-after-{_errname(error)}")
    parent = ("peer=allowed" if peer is not None else "") + (" " if peer and control else "") + \
        ("control=ok" if control is not None else "")
    return 0, (f"{label} REFUSED EPERM {target} baseline={baseline_sha} identity=same {parent} "
               f"profile={profile_sha256} witness={mechanism}:confined,denies-data,allows-metadata")


def probe(*, mechanism, baseline_raw, profile_raw, profile_sha256, target, control=None, peer=None):
    """(exit code, line) under the launched profile. Every piece of evidence is checked before the target is tried,
    and the target is tried only once it is known to be the baseline's synthetic file."""
    label = {"canary": "CANARY", "sentinel": "SENTINEL"}.get(kind_of(target), "CANARY")
    try:
        if mechanism not in WITNESSES:
            _stop("no-witness-for-mechanism")
        kind = kind_of(target)
        if kind not in ("canary", "sentinel"):
            _stop("target-name")
        doc = _check_baseline(_strict(baseline_raw, "baseline"), target, control, kind)
        _check_pin(profile_raw, profile_sha256)
        return _probe(mechanism, doc, hashlib.sha256(baseline_raw).hexdigest(), profile_sha256, target, control,
                      peer, label, kind)
    except Inconclusive as error:
        return 4, f"{label} INCONCLUSIVE {error} {target}: STOP"


def _descendants(path):
    """``path`` and three synthetic descendants this run invents: a file, a directory and a file in it."""
    a, b, c = (PROBE_PREFIX + secrets.token_hex(8) for _ in range(3))
    return [path, f"{path}/{a}", f"{path}/{b}", f"{path}/{b}/{c}"]


def _policy(mechanism, profile_sha256, path, expect, subtree):
    if expect not in ("denies", "allows"):
        _stop("expect")
    if not _absolute(path) or path == "/":
        _stop("path")
    if subtree and expect != "denies":
        _stop("subtree-is-for-denies")
    paths = _descendants(path) if subtree else [path]
    for each in paths:
        denies = _ask(mechanism, each)
        for op in OPERATIONS:
            if denies[op] != (expect == "denies"):
                found = "DENIES" if denies[op] else "ALLOWS"
                return 3, f"POLICY {found} {op} {each} expected={expect}: STOP"
    scope = f" subtree={len(paths)}x{len(OPERATIONS)}" if subtree else ""
    return 0, (f"POLICY {expect.upper()} {path}{scope} profile={profile_sha256} witness={mechanism}:confined "
               f"({' '.join(OPERATIONS)})")


def policy(*, mechanism, profile_raw, profile_sha256, path, expect, subtree=False):
    """(exit code, line): the witness on one absolute path, which is never opened, listed or stat-ed. With
    ``subtree``, on its synthetic descendants too."""
    try:
        if mechanism not in WITNESSES:
            _stop("no-witness-for-mechanism")
        _check_pin(profile_raw, profile_sha256)
        return _policy(mechanism, profile_sha256, path, expect, subtree)
    except Inconclusive as error:
        return 4, f"POLICY INCONCLUSIVE {error} {path}: STOP"


def _rows(allowlist):
    """The matrix rows an allowlist implies, in order: ("probe", target, control, peer) or ("policy", path, expect,
    subtree)."""
    roots = allowlist.get("roots")
    files = allowlist.get("files")
    span_dirs = allowlist.get("span_directories")
    if type(roots) is not dict or sorted(roots) != ["evidence", "restore", "sums"] or type(files) is not list \
            or type(span_dirs) is not dict or not span_dirs or type(allowlist.get("deny_roots")) is not list:
        _stop("allowlist-shape")
    if not all(type(rule) is dict and _absolute(rule.get("path")) for rule in files):
        _stop("allowlist-rule-without-an-exact-path")
    rows = []
    for target, control in _targets(allowlist):
        peer = allowlist.get("peer") if target == allowlist.get("canary") else None
        if target == allowlist.get("canary") and (not _absolute(peer) or peer not in {r["path"] for r in files
                                                                                       if r.get("rule") == "receipt"}):
            _stop("allowlist-peer-not-a-listed-receipt")
        rows.append(("probe", target, control, peer))
    rows += [("policy", root, "denies", True) for root in allowlist["deny_roots"]]
    places = list(roots.values()) + [f"{roots['restore']}/{name}" for name in sorted(span_dirs.values())]
    places += sorted({os.path.dirname(r["path"]) for r in files if r.get("rule") == "leg_record"})
    rows += [("policy", f"{place}/{PROBE_PREFIX}{secrets.token_hex(8)}", "denies", True) for place in places]
    rows += [("policy", rule["path"], "allows", False) for rule in files]
    return rows


def matrix(*, mechanism, allowlist_raw, allowlist_sha256, baselines_raw, baselines_sha256, profile_raw,
           profile_sha256):
    """(exit code, lines): every row in order, stopping at the first that does not pass, then the MATRIX line."""
    lines = []
    try:
        if mechanism not in WITNESSES:
            _stop("no-witness-for-mechanism")
        allowlist = _load_allowlist(allowlist_raw, allowlist_sha256)
        if type(baselines_sha256) is not str or type(baselines_raw) is not bytes \
                or hashlib.sha256(baselines_raw).hexdigest() != baselines_sha256:
            _stop("baselines-not-the-pinned-file")
        records = _strict(baselines_raw, "baselines")
        if type(records) is not dict or records.get("schema") != BASELINES_SCHEMA \
                or records.get("allowlist_sha256") != allowlist_sha256 or type(records.get("records")) is not list:
            _stop("baselines-not-for-this-allowlist")
        _check_pin(profile_raw, profile_sha256)
        by_target = {}
        for record in records["records"]:
            path = record.get("target", {}).get("path") if type(record) is dict else None
            if path in by_target:
                _stop("baselines-repeat-a-target")
            by_target[path] = record
        rows = _rows(allowlist)
    except Inconclusive as error:
        return 4, [f"MATRIX STOP before any row: {error}"]
    for number, row in enumerate(rows, start=1):
        if row[0] == "probe":
            _, target, control, peer = row
            kind = kind_of(target)
            label = {"canary": "CANARY", "sentinel": "SENTINEL"}.get(kind, "CANARY")
            try:
                if kind not in ("canary", "sentinel"):
                    _stop("target-name")
                record = by_target.get(target)
                doc = _check_baseline(record, target, control, kind)
                code, line = _probe(mechanism, doc, hashlib.sha256(canonical(record)).hexdigest(),
                                    profile_sha256, target, control, peer, label, kind)
            except Inconclusive as error:
                code, line = 4, f"{label} INCONCLUSIVE {error} {target}: STOP"
        else:
            _, path, expect, subtree = row
            try:
                code, line = _policy(mechanism, profile_sha256, path, expect, subtree)
            except Inconclusive as error:
                code, line = 4, f"POLICY INCONCLUSIVE {error} {path}: STOP"
        lines.append(line)
        if code != 0:
            lines.append(f"MATRIX STOP at row {number} of {len(rows)} (exit {code}) allowlist={allowlist_sha256}")
            return code, lines
    digest = hashlib.sha256("".join(line + "\n" for line in lines).encode("utf-8")).hexdigest()
    lines.append(f"MATRIX PASS {allowlist['mode']} rows={len(rows)} allowlist={allowlist_sha256} "
                 f"baselines={baselines_sha256} profile={profile_sha256} witness={mechanism}:confined "
                 f"lines_sha256={digest}")
    return 0, lines


def _read(path):
    try:
        with open(path, "rb") as stream:
            return stream.read()
    except OSError:
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("baseline", allow_abbrev=False)
    one.add_argument("--target")
    one.add_argument("--control")
    one.add_argument("--allowlist")
    one.add_argument("--allowlist-sha256")
    two = sub.add_parser("probe", allow_abbrev=False)
    for name in ("--mechanism", "--baseline", "--profile", "--profile-sha256", "--target"):
        two.add_argument(name, required=True)
    two.add_argument("--control")
    two.add_argument("--peer")
    three = sub.add_parser("policy", allow_abbrev=False)
    for name in ("--mechanism", "--profile", "--profile-sha256", "--path"):
        three.add_argument(name, required=True)
    three.add_argument("--expect", required=True, choices=("denies", "allows"))
    three.add_argument("--subtree", action="store_true")
    four = sub.add_parser("matrix", allow_abbrev=False)
    for name in ("--mechanism", "--allowlist", "--allowlist-sha256", "--baselines", "--baselines-sha256",
                 "--profile", "--profile-sha256"):
        four.add_argument(name, required=True)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    if args.command == "baseline":
        single = args.target is not None
        if single == (args.allowlist is not None) or (args.allowlist is None) != (args.allowlist_sha256 is None) \
                or (args.control is not None and not single):
            sys.stderr.write("baseline takes --target [--control], or --allowlist with --allowlist-sha256\n")
            return 2
        try:
            payload = baseline(args.target, args.control) if single else baselines(_read(args.allowlist),
                                                                                    args.allowlist_sha256)
        except Inconclusive as error:
            sys.stderr.write(f"BASELINE REFUSED {error}: STOP\n")
            return 4
        sys.stdout.buffer.write(payload)
        sys.stdout.flush()
        return 0
    if args.command == "probe":
        code, lines = probe(mechanism=args.mechanism, baseline_raw=_read(args.baseline),
                            profile_raw=_read(args.profile), profile_sha256=args.profile_sha256,
                            target=args.target, control=args.control, peer=args.peer)
        lines = [lines]
    elif args.command == "policy":
        code, line = policy(mechanism=args.mechanism, profile_raw=_read(args.profile),
                            profile_sha256=args.profile_sha256, path=args.path, expect=args.expect,
                            subtree=args.subtree)
        lines = [line]
    else:
        code, lines = matrix(mechanism=args.mechanism, allowlist_raw=_read(args.allowlist),
                             allowlist_sha256=args.allowlist_sha256, baselines_raw=_read(args.baselines),
                             baselines_sha256=args.baselines_sha256, profile_raw=_read(args.profile),
                             profile_sha256=args.profile_sha256)
    sys.stdout.write("".join(line + "\n" for line in lines))
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
