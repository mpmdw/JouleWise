#!/usr/bin/env python3
"""Preview a PR gate ledger from head-bound verdict records.

Usage: python3 scripts/render_gate_ledger.py PR VERDICT.json [VERDICT.json ...]
       [--repo-root PATH]

Supply one UTF-8 JSON object per seat and round, for example:
    {"pr": 123, "seat": "Opus", "round": 1,
     "head_sha": "0123456789012345678901234567890123456789",
     "verdict": "ACCEPT_WITH_NITS", "evidence": {"1": "docs/review.md"}}

Evidence maps row numbers to bare commit SHAs, repository-relative file paths,
or the checker's exact N/A text. Provide records for all rows, including CI,
findings disposition and any N/A. Accepted verdicts are ACCEPT,
ACCEPT_WITH_NITS, PASS and PASS_WITH_DISCLOSURES. The PR supplies Tier and
Impact. The checkout must be clean and at the PR head. On success, stdout is
the replacement ledger heading and table. Stderr carries the checker's result.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

if __package__:
    from . import check_gate_ledger as checker
else:
    import check_gate_ledger as checker


ROW_LABELS = (
    "Independent review by a non-author, with a lens that executes the code",
    "Whole suite on the merged tree",
    "CI green on the final head",
    "Cold final pass on merge code that touches measurement, calibration or claims",
    "Findings dispositioned",
)
ACCEPTED = frozenset(("ACCEPT", "ACCEPT_WITH_NITS", "PASS", "PASS_WITH_DISCLOSURES"))
NA_TEXTS = {text for tier in checker.ALLOWED_NA.values() for text in tier.values()}
ROW_NUMBERS = {str(key) for key in checker.KEYS}
RECORD_FIELDS = {"pr", "seat", "round", "head_sha", "verdict", "evidence"}
FULL_SHA = re.compile(r"[0-9a-f]{40}", re.IGNORECASE)
TABLE_ROW = re.compile(r"^[ \t]*(?:\||(?:#|[1-5]|:?-{3,}:?)[ \t]*\|)")


class Refusal(ValueError):
    pass


def command(root: Path, *argv: str) -> str:
    result = subprocess.run(argv, cwd=root, capture_output=True, text=True)
    if result.returncode:
        raise Refusal(f"{' '.join(argv[:3])} failed: {result.stderr.strip()}")
    return result.stdout


def read_pr(root: Path, number: int) -> tuple[str, str]:
    metadata = json.loads(command(root, "gh", "pr", "view", str(number),
                                  "--json", "headRefOid,body"))
    if not isinstance(metadata, dict):
        raise Refusal(f"PR #{number} did not return metadata")
    head = metadata.get("headRefOid")
    body = metadata.get("body")
    if not isinstance(head, str) or not FULL_SHA.fullmatch(head) or not isinstance(body, str):
        raise Refusal(f"PR #{number} did not return a full head SHA and body")
    return head.lower(), body


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        duplicates = sorted(key for key in result if sum(k == key for k, _ in pairs) > 1)
        heads = [value for key, value in pairs if key == "head_sha"]
        raise Refusal(f"{result.get('seat', 'record')} round {result.get('round', '?')}: "
                      f"duplicate fields {', '.join(duplicates)}; recorded heads {heads!r}")
    return result


def read_evidence(root: Path, number: int, head: str, files: list[Path]) -> dict[int, str]:
    rows: dict[int, str] = {}
    sources: dict[int, str] = {}
    seen: dict[tuple[str, int], str] = {}
    defects: list[str] = []
    for file in files:
        try:
            record = json.loads(file.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        except (OSError, ValueError) as exc:
            defects.append(f"{file}: {exc}; expected head {head}")
            continue
        if not isinstance(record, dict):
            defects.append(f"{file}: expected a JSON object")
            continue
        seat, round_number = record.get("seat"), record.get("round")
        source = f"{seat} round {round_number} ({file})"
        recorded = record.get("head_sha")
        if not isinstance(recorded, str) or not checker.SHA_RE.fullmatch(recorded):
            defects.append(f"{source}: missing or invalid reviewed head {recorded!r}; expected {head}")
            continue
        recorded = recorded.lower()
        if not head.startswith(recorded):
            defects.append(f"{source}: stale verdict at {recorded}; expected {head}")
            continue
        if recorded != head:
            matches = command(root, "git", "rev-parse", f"--disambiguate={recorded}").splitlines()
            if matches != [head]:
                defects.append(f"{source}: reviewed head {recorded} does not uniquely resolve to {head}")
                continue
        if (record.keys() != RECORD_FIELDS or type(record["pr"]) is not int or record["pr"] != number
                or not isinstance(seat, str) or not seat.strip() or not seat.isprintable()
                or type(round_number) is not int or round_number < 1):
            defects.append(f"{source}: expected the verdict fields for PR #{number} "
                           f"at {head}, a named seat and a positive round")
            continue
        identity = seat, round_number
        if identity in seen:
            defects.append(f"{source}: duplicate seat and round at {recorded}; "
                           f"also recorded in {seen[identity]}; expected {head}")
            continue
        seen[identity] = str(file)
        verdict = record["verdict"]
        if not isinstance(verdict, str) or verdict not in ACCEPTED:
            defects.append(f"{source}: {verdict!r} does not record acceptance at {head}")
            continue
        evidence = record["evidence"]
        if not isinstance(evidence, dict) or not evidence:
            defects.append(f"{source}: evidence must map row numbers to recorded references")
            continue
        for row, reference in evidence.items():
            if row not in ROW_NUMBERS:
                defects.append(f"{source}: unknown ledger row {row!r}")
                continue
            key = int(row)
            if (not isinstance(reference, str) or not reference.isprintable()
                    or reference != reference.strip()):
                defects.append(f"{source}: row {row} needs a plain, single-line reference")
                continue
            if key in rows and reference != rows[key]:
                defects.append(f"{source}: conflicting evidence for row {row} from {sources[key]}")
                continue
            rows[key] = reference
            sources[key] = source
    if defects:
        raise Refusal("\n".join(defects))
    missing = [str(key) for key in checker.KEYS if key not in rows]
    if missing:
        raise Refusal(f"no recorded verdict evidence for row(s) {', '.join(missing)} at {head}")
    return rows


def render(root: Path, head: str, rows: dict[int, str]) -> str:
    lines = [checker.LEDGER_HEADING, "", "| # | Gate | Evidence |", "| --- | --- | --- |"]
    for key, label in zip(checker.KEYS, ROW_LABELS, strict=True):
        reference = rows[key]
        if reference in NA_TEXTS:
            evidence = reference
        else:
            if not checker._is_commit(reference, root):
                path = PurePosixPath(reference)
                if (path.is_absolute() or reference.startswith("~") or ".." in path.parts
                        or any(char in reference for char in (":", "#", "`"))):
                    raise Refusal(f"row {key}: invalid evidence path {reference!r}")
                resolved = (root / path).resolve()
                if not resolved.is_relative_to(root):
                    raise Refusal(f"row {key}: evidence path leaves the checkout: {reference}")
                for name in {path.as_posix(), resolved.relative_to(root).as_posix()}:
                    kind = subprocess.run(["git", "cat-file", "-t", f"{head}:{name}"], cwd=root,
                                          capture_output=True, text=True).stdout.strip()
                    if kind != "blob":
                        raise Refusal(f"row {key}: evidence file is absent at {head}: {reference}")
            evidence = "RUN " + reference.replace("|", r"\|")
        lines.append(f"| {key} | {label} | {evidence} |")
    return "\n".join(lines) + "\n"


def preview_body(body: str, ledger: str) -> str:
    lines = body.splitlines(keepends=True)
    starts = [index for index, line in enumerate(lines) if line.strip() == checker.LEDGER_HEADING]
    if len(starts) > 1:
        raise Refusal("PR body has more than one Gate ledger heading")
    if not starts:
        return body.rstrip() + "\n\n" + ledger
    start = starts[0]
    end = next((index for index in range(start + 1, len(lines))
                if lines[index].lstrip().startswith("## ")), len(lines))
    table_start = next((index for index in range(start + 1, end) if TABLE_ROW.match(lines[index])), end)
    table_end = next((index for index in range(table_start, end) if not TABLE_ROW.match(lines[index])), end)
    # Preserve the rest of the PR body, including answers below the old table.
    return ("".join(lines[:start]) + ledger + "\n"
            + "".join(lines[start + 1:table_start] + lines[table_end:]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pr", type=int, help="pull request number for the checkout's GitHub repository")
    parser.add_argument("verdict_files", nargs="+", type=Path, metavar="VERDICT.json")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd(), help="clean PR head checkout")
    args = parser.parse_args()
    if args.pr < 1:
        parser.error("pr must be positive")
    try:
        root = Path(command(args.repo_root.resolve(), "git", "rev-parse", "--show-toplevel").strip()).resolve()
        head, body = read_pr(root, args.pr)
        rows = read_evidence(root, args.pr, head, args.verdict_files)
        checkout = command(root, "git", "rev-parse", "HEAD").strip()
        if checkout != head:
            raise Refusal(f"checkout is at {checkout}; PR #{args.pr} is at {head}")
        if command(root, "git", "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"):
            raise Refusal(f"tracked files differ from PR head {head}")
        ledger = render(root, head, rows)
        preview = preview_body(body, ledger)
        check = subprocess.run(
            [sys.executable, "-B", "scripts/check_gate_ledger.py", "--head-sha", head, "--repo-root", str(root)],
            cwd=root, input=preview, text=True, capture_output=True,
        )
        if check.stdout:
            print(check.stdout, file=sys.stderr, end="")
        if check.stderr:
            print(check.stderr, file=sys.stderr, end="")
        if check.returncode:
            return 1
        current_head, current_body = read_pr(root, args.pr)
        if current_head != head:
            raise Refusal(f"PR #{args.pr} moved from {head} to {current_head} during preview")
        if current_body != body:
            raise Refusal(f"PR #{args.pr} body changed during preview at {head}")
    except (OSError, ValueError) as exc:
        print(f"render-gate-ledger: {exc}", file=sys.stderr)
        return 1
    print(ledger, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
