#!/usr/bin/env python3
"""Derive the exact GNU SHA-256 copy manifest and bind the typed A02 account (RL-242)."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import sys

# In the guest, stage this file and the individually admitted imports at their
# repository-relative locations under source/. This needs no checkout.
REPO = Path(__file__).resolve().parents[6]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from joulewise.cadence_looks import inst01_span_index as si  # noqa: E402

HEX64 = r"[0-9a-f]{64}"
PATH = r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*"
LINE = re.compile(rf"({HEX64})  ({PATH})")
UNREVIEWED = ("status", "review_record", "todo")
SETTLES_AFTER_REVIEW = "original_directory"


class Refused(Exception):
    pass


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate_paths(paths):
    """Enforce a single spelling and no file/directory collisions on either filesystem."""
    spellings = {}
    for path in paths:
        if not re.fullmatch(PATH, path) or any(part in (".", "..") for part in path.split("/")):
            raise Refused("manifest path must use ordinary guest-relative components")
        parts = path.split("/")
        for end in range(1, len(parts) + 1):
            name = "/".join(parts[:end])
            if spellings.setdefault(name.lower(), name) != name:
                raise Refused("case-insensitive manifest collision")
            if end < len(parts) and name in paths:
                raise Refused("a manifest file is also a directory")


def load_manifest(raw):
    entries = {}
    for line in raw.splitlines():
        match = LINE.fullmatch(line.decode("ascii"))
        if match is None:
            raise Refused("manifest requires GNU SHA-256 lines")
        sha, path = match.groups()
        if path in entries:
            raise Refused("manifest repeats a path")
        entries[path] = sha
    if not entries or manifest_bytes(entries) != raw:
        raise Refused("manifest must be nonempty, sorted by path and newline terminated")
    validate_paths(entries)
    return entries


def manifest_bytes(entries):
    return "".join(f"{entries[path]}  {path}\n" for path in sorted(entries)).encode("ascii")


def launch_inputs(record_raw, dirs_raw):
    record = si.load_record(record_raw)
    if record["status"] != "draft" or record["review_record"] != si.TODO_REVIEW_SEAT:
        raise Refused("expected the draft as launched, before the review")
    rows = record["span_index"]
    dirs = si.strict_json(dirs_raw)
    if not isinstance(dirs, dict) or set(dirs) != {row["attempt_id"] for row in rows}:
        raise Refused("span-dirs must name exactly one directory per index span")
    for attempt, name in dirs.items():
        if not si.directory_fits(name, attempt):
            raise Refused(f"{attempt}: invalid exact span directory")
    row7 = record["row7"]
    if row7["seed"] != si.DRAW_SEED or row7["sample"] != list(si.DRAW_SAMPLE) or not isinstance(row7["records"], list):
        raise Refused("launch requires row 7 records and the fixed seed-230 sample")
    pins = record["pins"]
    if not isinstance(pins, dict) or {p["span_id"] for p in pins["spans"]} != set(dirs):
        raise Refused("launch requires pins for all index spans")
    return record, dirs


def primary_files(record, dirs):
    primary = {}
    by_span = {span["span_id"]: span for span in record["pins"]["spans"]}
    for row in record["span_index"]:
        attempt = row["attempt_id"]
        span = by_span[attempt]
        primary[f"sums/{attempt}.SHA256SUMS"] = span["offload_manifest_sha256"]
        pins = {entry["path"]: entry["sha256"] for entry in span["files"]}
        needed = [si.RECEIPT_ENTRY, *(f"legs/{leg}/leg_record.json" for leg in row["legs"])]
        for name in needed:
            if name not in pins:
                raise Refused(f"{attempt}: no inventory pin for {name}")
            primary[f"restore/{dirs[attempt]}/{name}"] = pins[name]
    for span in record["row7"]["records"]:
        for role in si.ROW7_ROLES:
            ref = span[role]
            if ref is not None:
                primary["evidence/" + ref["path"]] = ref["sha256"]
    return primary


def staging_manifest(role, record_raw, dirs_raw, support_raw):
    if role not in ("executing", "reader"):
        raise Refused("unknown copy-in role")
    record, dirs = launch_inputs(record_raw, dirs_raw)
    support = load_manifest(support_raw)
    if any(not path.startswith(("meta/", "source/")) for path in support):
        raise Refused("approved support paths belong under meta/ or source/")
    if support.get("meta/launch-record.json") != digest(record_raw):
        raise Refused("support must bind the exact launch record")
    if support.get("meta/span-dirs.json") != digest(dirs_raw):
        raise Refused("support must bind the exact span-directory map")
    if "meta/absent-roots.txt" not in support:
        raise Refused("support must name the guest absence-check list")
    if role == "executing":
        support.update(primary_files(record, dirs))
    validate_paths(support)
    return record, dirs, manifest_bytes(support)


def _chain_same(launch, final):
    for before, after in zip(launch, final):
        if any(before[key] != after[key] for key in si.CHAIN_KEYS if key != "witnesses"):
            return False
        witnesses = before["witnesses"]
        if witnesses != si.TODO_MAGISTRATE and any(
                witnesses[name] != after["witnesses"][name]
                for name in si.WITNESSES if name != SETTLES_AFTER_REVIEW):
            return False
    return True


def check_account(record_raw, dirs_raw, support_raw, allow_raw, manifest_sha, final_raw):
    launch, dirs, expected = staging_manifest("executing", record_raw, dirs_raw, support_raw)
    if allow_raw != expected or digest(allow_raw) != manifest_sha:
        raise Refused("executing manifest differs from the derived set or the launch receipt pin")
    final = si.load_record(final_raw, final=True)
    for key in si.RECORD_KEYS:
        if key in UNREVIEWED:
            continue
        if key == "chain":
            same = _chain_same(launch[key], final[key])
        else:
            same = si.canonical_sha256(launch[key]) == si.canonical_sha256(final[key])
        if not same:
            raise Refused(f"final member {key} differs from the launch-time record")
    review = final["review_record"]
    for span in review["spans"]:
        if dirs[span["span_id"]] != span["receipt_directory"]:
            raise Refused(f"{span['span_id']}: receipt_directory is not the launched one")
    entries = load_manifest(allow_raw)
    opened = review["header"]["files_opened"]
    for entry in opened:
        path = f"{entry['root']}/{entry['path']}"
        if entries.get(path) != entry["sha256"]:
            raise Refused(f"files_opened path or digest is off the manifest: {path}")
    return len(opened)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", allow_abbrev=False)
    build.add_argument("--role", required=True, choices=("executing", "reader"))
    check = sub.add_parser("check", allow_abbrev=False)
    check.add_argument("--allowlist", required=True, type=Path)
    check.add_argument("--manifest-sha256", required=True, help="executing manifest pin from the verified VM receipt")
    check.add_argument("--files-opened", required=True, type=Path, metavar="FINAL_RECORD")
    for command in (build, check):
        command.add_argument("--launch-record", required=True, type=Path)
        command.add_argument("--span-dirs", required=True, type=Path)
        command.add_argument("--support", required=True, type=Path, help="independently approved support checksums")
    args = parser.parse_args(argv)
    try:
        inputs = (args.launch_record.read_bytes(), args.span_dirs.read_bytes(), args.support.read_bytes())
        if args.command == "build":
            _, _, payload = staging_manifest(args.role, *inputs)
            sys.stdout.buffer.write(payload)
            print(f"manifest sha256 {digest(payload)}", file=sys.stderr)
        else:
            count = check_account(*inputs, args.allowlist.read_bytes(), args.manifest_sha256,
                                  args.files_opened.read_bytes())
            print(f"OK {count} files_opened path(s) and digest(s) match")
    except (Refused, si.Refused, ValueError, OSError) as error:
        print(f"REFUSED {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
