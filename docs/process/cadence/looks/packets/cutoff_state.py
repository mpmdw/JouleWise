#!/usr/bin/env python3
"""Verify exact bytes immediately after publication on main (A14/B22, RL-242)."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys

LOOK_PATHS = {look: f"public/{look}/PUBLIC.json" for look in ("lm-inst-01", "lm-ctl-01")}
OID = re.compile(r"[0-9a-f]{40}")
MAIN_REF = "refs/remotes/origin/main"


class Unverified(Exception):
    pass


def git(repo, *args):
    result = subprocess.run(["git", "--no-replace-objects", "-C", repo, *args], capture_output=True)
    if result.returncode != 0:
        raise Unverified(f"git {args[0]} failed (exit {result.returncode})")
    return result.stdout


def tree_blob(repo, commit, path):
    # Walk immediate entries so a non-tree component cannot masquerade as absence.
    tree = git(repo, "rev-parse", "--verify", f"{commit}^{{tree}}").strip().decode("ascii")
    parts = path.split("/")
    for index, part in enumerate(parts):
        raw = git(repo, "ls-tree", "-z", tree, "--", part)
        if not raw:
            return None
        match = re.fullmatch(rb"(\d{6}) (tree|blob|commit) ([0-9a-f]{40})\t([^\0]+)\0", raw)
        if match is None or match[4] != part.encode("ascii"):
            raise Unverified(f"unexpected tree entry for {part}")
        mode, kind, oid, _ = match.groups()
        if index < len(parts) - 1:
            if (mode, kind) != (b"040000", b"tree"):
                raise Unverified(f"{part} is not a tree")
            tree = oid.decode("ascii")
        elif kind == b"blob" and mode in (b"100644", b"100755"):
            return oid.decode("ascii")
        else:
            raise Unverified(f"{path} is not a regular blob")


def on_main(*, look, sha256, tip, repo, published_in, artifact):
    path = LOOK_PATHS[look]
    head = f"{look} · {path}"
    try:
        resolved = git(repo, "rev-parse", "--verify", f"{MAIN_REF}^{{commit}}").strip().decode("ascii")
        if resolved != tip:
            raise Unverified(f"{MAIN_REF} is {resolved}, not ls-remote's tip {tip}: fetch again")
        actual = tree_blob(repo, tip, path)
        if actual is None:
            return 1, f"NOT ON MAIN {head} · absent at main {tip} · confirm the publication commit"
        raw = artifact.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha256:
            raise Unverified("approved artifact does not match the PUBLISHED notice digest")
        expected = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
        if actual != expected:
            raise Unverified(f"{path} at main {tip} has other bytes")
        git(repo, "merge-base", "--is-ancestor", published_in, tip)
        if tree_blob(repo, published_in, path) != expected:
            raise Unverified("publication commit does not hold the exact artifact")
    except (Unverified, OSError, UnicodeError) as error:
        return 4, f"NO DECISION {head} · {error} · to the chair"
    return 0, (f"ON MAIN {head} sha256 {sha256} at main {tip} (= ls-remote) · "
               f"blob {actual} · publication commit {published_in} · publication only; not a cutoff decision")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("on-main", allow_abbrev=False)
    one.add_argument("--look", required=True, choices=sorted(LOOK_PATHS))
    one.add_argument("--sha256", required=True, help="SHA-256 from the PUBLISHED notice")
    one.add_argument("--tip", required=True, help="main's tip from git ls-remote")
    one.add_argument("--repo", required=True)
    one.add_argument("--published-in", required=True, help="publication commit from the PUBLISHED notice")
    one.add_argument("--artifact", required=True, type=Path, help="one approved local publication artifact")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9a-f]{64}", args.sha256) or not all(OID.fullmatch(oid) for oid in
                                                                (args.tip, args.published_in)):
        parser.error("--sha256 is 64 lower-case hex; --tip and --published-in are 40 lower-case hex")
    code, line = on_main(look=args.look, sha256=args.sha256, tip=args.tip, repo=args.repo,
                         published_in=args.published_in, artifact=args.artifact)
    print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
