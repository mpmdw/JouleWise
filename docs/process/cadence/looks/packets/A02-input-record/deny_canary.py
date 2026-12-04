#!/usr/bin/env python3
"""The review seat's canary and the lead's probe matrix (RL-232 section 1.1 item 3, RLD:29090), failing closed.

A refused read proves nothing by itself: a file mode, a missing file or an unsearchable directory refuses too. So a
refusal counts as enforcement only with three pieces of evidence beside it:

1. **A baseline.** Earlier, under the seat's own user and with the pinned profile not applied, the exact synthetic
   file and a control file in the same directory were read in full, and their identities were recorded.
2. **The control reads now,** under the profile, with its recorded identity. So the directory is searchable and the
   user can read in it.
3. **The pinned profile is active and denies the target.** The profile file's sha256 equals the pin. The mechanism's
   witness says the process is confined and that its policy denies reading the target. Only ``seatbelt`` has a
   witness here: libsystem_sandbox's ``sandbox_check``, a policy query that opens nothing. Any other mechanism is
   inconclusive until its own witness is added and tested.

The tool opens synthetic files only. A target must be named ``CANARY-lm-inst-01-review.txt`` or
``SENTINEL-lm-inst-01-<tag>.txt`` and a control ``CONTROL-lm-inst-01-<tag>.txt``, in the same directory. Each holds
exactly its fixed text below, and its size is checked before any open, so the tool refuses before opening any other
file. It never prints a byte of a target. ``policy`` asks the witness about a real path (an allowed file, or a deny
root where nothing is staged) and opens, lists and stats nothing.

    python3 -I -B deny_canary.py baseline --target ABS --control ABS > BASELINE.json
    python3 -I -B deny_canary.py probe --mechanism seatbelt --baseline BASELINE.json --profile ABS \\
        --profile-sha256 HEX --control ABS --target ABS
    python3 -I -B deny_canary.py policy --mechanism seatbelt --profile ABS --profile-sha256 HEX \\
        --expect denies|allows --path ABS

``baseline`` exits 0 and writes one canonical JSON record to stdout, or exits 4 with ``BASELINE REFUSED <reason>``
on stderr. ``probe`` prints one line and exits:

    0  <KIND> REFUSED EPERM <path> baseline=<sha256> control=ok profile=<sha256> witness=seatbelt:confined,denies
    3  <KIND> READ <path>: STOP                       the target was readable: the profile does not hold
    4  <KIND> INCONCLUSIVE <reason> <path>: STOP      any piece of evidence is missing, changed or contradicted

``<KIND>`` is ``CANARY`` or ``SENTINEL``. ``policy`` prints ``POLICY DENIES|ALLOWS <path> …`` and exits 0 when the
witness is available, the process is confined and the decision is the one expected; 3 when the decision is the other
one; 4 when the witness is unavailable, the process is not confined or the profile file is not the pinned one.
Only exit 0 lets the seat continue (or the matrix row pass). Exit 2 is bad usage. A STOP comes back to the research
lead (RL-232 "Comes back to me", RLD:29129).

What the witness cannot show: that the active policy was compiled from the pinned file's bytes. The pin binds the
file the lead launched with; the witness's decisions over the matrix are the behavioural evidence that it holds.
"""
import argparse
import ctypes
import errno
import hashlib
import json
import os
import re
import stat
import sys

BASELINE_SCHEMA = "joulewise.lm_inst_01_review_canary_baseline.v1"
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
IDENTITY = ("dev", "ino", "mode", "uid", "size", "mtime_ns", "ctime_ns")
MECHANISMS = ("seatbelt",)
HEX64 = re.compile(r"[0-9a-f]{64}")


class Inconclusive(Exception):
    pass


def _stop(reason):
    raise Inconclusive(reason)


def kind_of(path):
    """``canary``, ``sentinel`` or ``control`` from an absolute path's name, or None."""
    if type(path) is not str or not os.path.isabs(path) or path.endswith("/"):
        return None
    name = os.path.basename(path)
    return next((kind for kind, pattern in NAMES.items() if pattern.fullmatch(name)), None)


def _pair(target, control):
    """The target's kind, after checking both names and that they share one directory."""
    kind = kind_of(target)
    if kind not in ("canary", "sentinel"):
        _stop("target-name")
    if kind_of(control) != "control":
        _stop("control-name")
    if os.path.dirname(target) != os.path.dirname(control):
        _stop("control-not-beside-target")
    return kind


def _identity(info):
    return {"dev": info.st_dev, "ino": info.st_ino, "mode": info.st_mode, "uid": info.st_uid, "size": info.st_size,
            "mtime_ns": info.st_mtime_ns, "ctime_ns": info.st_ctime_ns}


def read_fixture(path, kind):
    """(identity, sha256) of a synthetic fixture read in full. Checks the name, that it is a regular file and not a
    symlink, and that its size is the fixed text's, all before the open; then that the bytes are the fixed text."""
    expected = TEXT[kind]
    if kind_of(path) != kind:
        _stop(f"{kind}-name")
    try:
        before = os.lstat(path)
    except OSError as error:
        _stop(f"{kind}-{errno.errorcode.get(error.errno, error.errno)}")
    if not stat.S_ISREG(before.st_mode):
        _stop(f"{kind}-not-a-regular-file")
    if before.st_size != len(expected):
        _stop(f"{kind}-size")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        _stop(f"{kind}-{errno.errorcode.get(error.errno, error.errno)}")
    try:
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != (before.st_dev, before.st_ino):
            _stop(f"{kind}-replaced")
        data = os.read(fd, len(expected) + 1)
    except OSError as error:
        _stop(f"{kind}-{errno.errorcode.get(error.errno, error.errno)}")
    finally:
        os.close(fd)
    if data != expected:
        _stop(f"{kind}-content")
    return _identity(info), hashlib.sha256(data).hexdigest()


def seatbelt_witness(path):
    """libsystem_sandbox's answer for this process: ``available``, ``confined`` (a sandbox applies) and
    ``denies_target`` (its policy denies file-read-data on ``path``). A policy query: it opens nothing."""
    try:
        library = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        check = library.sandbox_check
        no_report = ctypes.c_int.in_dll(library, "SANDBOX_CHECK_NO_REPORT").value
    except (OSError, AttributeError, ValueError):
        return {"available": False, "confined": False, "denies_target": False}
    check.restype = ctypes.c_int
    check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]   # the path is passed as the variadic argument
    pid = os.getpid()
    confined = check(pid, None, 0) == 1
    denies = check(pid, b"file-read-data", 1 | no_report, os.fsencode(path)) == 1    # 1: SANDBOX_FILTER_PATH
    return {"available": True, "confined": confined, "denies_target": denies}


WITNESSES = {"seatbelt": seatbelt_witness}


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def baseline(target, control):
    """The baseline record (bytes), taken under the seat's user with the pinned profile not applied."""
    kind = _pair(target, control)
    control_identity, control_sha = read_fixture(control, "control")
    target_identity, target_sha = read_fixture(target, kind)
    witness = WITNESSES["seatbelt"](target)
    if witness["denies_target"]:
        _stop("a-policy-already-denies-the-target")
    return canonical({
        "schema": BASELINE_SCHEMA, "kind": kind, "uid": os.getuid(), "euid": os.geteuid(),
        "target": {"path": target, **target_identity, "sha256": target_sha},
        "control": {"path": control, **control_identity, "sha256": control_sha},
        "witness_at_baseline": witness})


def _strict(raw):
    def pairs(items):
        doc = {}
        for key, value in items:
            if key in doc:
                _stop("baseline-duplicate-key")
            doc[key] = value
        return doc
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs)
    except (UnicodeDecodeError, json.JSONDecodeError):
        _stop("baseline-not-json")


def _load_baseline(raw, target, control, kind):
    doc = _strict(raw)
    if (type(doc) is not dict or doc.get("schema") != BASELINE_SCHEMA or doc.get("kind") != kind
            or type(doc.get("target")) is not dict or type(doc.get("control")) is not dict
            or doc["target"].get("path") != target or doc["control"].get("path") != control
            or any(type(doc[side].get(key)) is not int for side in ("target", "control") for key in IDENTITY)):
        _stop("baseline-mismatch")
    if (doc.get("uid"), doc.get("euid")) != (os.getuid(), os.geteuid()):
        _stop("baseline-other-user")
    if doc["target"].get("sha256") != hashlib.sha256(TEXT[kind]).hexdigest() or \
            doc["control"].get("sha256") != hashlib.sha256(TEXT["control"]).hexdigest():
        _stop("baseline-content")
    return doc


def _same(identity, recorded, keys=IDENTITY):
    return all(identity[key] == recorded[key] for key in keys)


def _open_target(path):
    """Open the target and read one byte, discarding it. Returns None on success or the OSError."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        return error
    try:
        os.read(fd, 1)
    except OSError as error:
        return error
    finally:
        os.close(fd)
    return None


def probe(*, mechanism, baseline_raw, profile_raw, profile_sha256, target, control):
    """(exit code, line) under the launched profile. Every piece of evidence is checked before the target is tried,
    and the target is tried only once the pair is known to be the baseline's synthetic pair."""
    label = {"canary": "CANARY", "sentinel": "SENTINEL"}.get(kind_of(target), "CANARY")
    try:
        if mechanism not in WITNESSES:
            _stop("no-witness-for-mechanism")
        kind = _pair(target, control)
        doc = _load_baseline(baseline_raw, target, control, kind)
        if type(profile_sha256) is not str or not HEX64.fullmatch(profile_sha256):
            _stop("profile-pin")
        if profile_raw is None or hashlib.sha256(profile_raw).hexdigest() != profile_sha256:
            _stop("profile-not-the-pinned-file")
        identity, _ = read_fixture(control, "control")
        if not _same(identity, doc["control"]):
            _stop("control-changed")
        try:
            if not _same(_identity(os.lstat(target)), doc["target"]):
                _stop("target-changed-since-baseline")
        except OSError as error:
            if error.errno != errno.EPERM:          # ENOENT, EACCES: missing, or refused by something else
                _stop(f"target-{errno.errorcode.get(error.errno, error.errno)}")
        witness = WITNESSES[mechanism](target)
        failure = _open_target(target)
        if failure is None:
            return 3, f"{label} READ {target}: STOP"
        if failure.errno != errno.EPERM:
            _stop(f"refused-by-{errno.errorcode.get(failure.errno, failure.errno)}-not-the-profile")
        if not (witness["available"] and witness["confined"] and witness["denies_target"]):
            _stop("refused-without-a-witness")
    except Inconclusive as error:
        return 4, f"{label} INCONCLUSIVE {error} {target}: STOP"
    return 0, (f"{label} REFUSED EPERM {target} baseline={hashlib.sha256(baseline_raw).hexdigest()} control=ok "
               f"profile={profile_sha256} witness={mechanism}:confined,denies")


def policy(*, mechanism, profile_raw, profile_sha256, path, expect):
    """(exit code, line): the mechanism's witness on one absolute path, which is never opened, listed or stat-ed.
    For the real files the allowlist grants (``expect="allows"``) and the real deny roots (``expect="denies"``), where
    no fixture is staged and nothing is read."""
    try:
        if mechanism not in WITNESSES:
            _stop("no-witness-for-mechanism")
        if expect not in ("denies", "allows"):
            _stop("expect")
        if type(path) is not str or not os.path.isabs(path) or path.endswith("/") or os.path.normpath(path) != path:
            _stop("path")
        if type(profile_sha256) is not str or not HEX64.fullmatch(profile_sha256):
            _stop("profile-pin")
        if profile_raw is None or hashlib.sha256(profile_raw).hexdigest() != profile_sha256:
            _stop("profile-not-the-pinned-file")
        witness = WITNESSES[mechanism](path)
        if not witness["available"]:
            _stop("witness-unavailable")
        if not witness["confined"]:
            _stop("not-confined")
    except Inconclusive as error:
        return 4, f"POLICY INCONCLUSIVE {error} {path}: STOP"
    found = "denies" if witness["denies_target"] else "allows"
    if found != expect:
        return 3, f"POLICY {found.upper()} {path} expected={expect}: STOP"
    return 0, f"POLICY {found.upper()} {path} profile={profile_sha256} witness={mechanism}:confined"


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
    one.add_argument("--target", required=True)
    one.add_argument("--control", required=True)
    two = sub.add_parser("probe", allow_abbrev=False)
    two.add_argument("--mechanism", required=True)
    two.add_argument("--baseline", required=True)
    two.add_argument("--profile", required=True)
    two.add_argument("--profile-sha256", required=True)
    two.add_argument("--target", required=True)
    two.add_argument("--control", required=True)
    three = sub.add_parser("policy", allow_abbrev=False)
    three.add_argument("--mechanism", required=True)
    three.add_argument("--profile", required=True)
    three.add_argument("--profile-sha256", required=True)
    three.add_argument("--expect", required=True, choices=("denies", "allows"))
    three.add_argument("--path", required=True)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    if args.command == "policy":
        code, line = policy(mechanism=args.mechanism, profile_raw=_read(args.profile),
                            profile_sha256=args.profile_sha256, path=args.path, expect=args.expect)
        sys.stdout.write(line + "\n")
        sys.stdout.flush()
        return code
    if args.command == "baseline":
        try:
            payload = baseline(args.target, args.control)
        except Inconclusive as error:
            sys.stderr.write(f"BASELINE REFUSED {error}: STOP\n")
            return 4
        sys.stdout.buffer.write(payload)
        sys.stdout.flush()
        return 0
    baseline_raw = _read(args.baseline)
    code, line = probe(mechanism=args.mechanism, baseline_raw=b"" if baseline_raw is None else baseline_raw,
                       profile_raw=_read(args.profile), profile_sha256=args.profile_sha256,
                       target=args.target, control=args.control)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
