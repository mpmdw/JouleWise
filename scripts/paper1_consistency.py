#!/usr/bin/env python3
"""Check Paper 1's Markdown references, numbering and FILL index.

The JSON report is written to stdout with --json or to a file with --json-out.
The default human summary goes to stdout (stderr with --json). Cite findings by
file, line and column. Warnings are editorial leads: matching a printed token
does not establish that the quantities or claims mean the same thing.

Only manuscript sources, the index, registry metadata and the pinned ruling
text are read. Links, figure assets, registration files and result sources
are never opened. Historical variants participate in the FILL census only.
Supplement sources are supplement*.md beside paper1.md or Markdown under
supplements/. Editorial notes and the references section cannot support a
printed-number claim. Numerical warnings omit tokens by default.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from functools import cache, partial
import json
from pathlib import Path
import re
import subprocess
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from docs.paper.paper1 import build_fill_index

ROOT = Path(__file__).resolve().parents[1]
PAPER = build_fill_index.ROOT
MANUSCRIPT = "paper1.md"
INDEX = "fill_index.md"
RULINGS = "docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md"
RULINGS_REF = "refs/remotes/origin/audit/2026-11-10-fable"
PIN_FILE = Path("scripts/paper1_rulings_pin.txt")
GENERATOR = PAPER / "build_fill_index.py"

HEADING = re.compile(r"^[ ]{0,3}(#{1,6})\s+(.+)")
SECTION_ID = r"(?:[A-Z]\.?\d+|\d+)(?:\.\d+)*[a-z]?"
OBJECT_ID = r"[A-Z]?\d+[a-z]?"
TABLE_SLOT = r"\[P1-[A-Z0-9_-]+\]"
OBJECT = rf"(?:{SECTION_ID}|{OBJECT_ID}|{TABLE_SLOT})"
CAPTION = re.compile(
    rf"^\s*(?P<markup>!\[|\*{{1,2}}|_{{1,2}}|#{{1,6}}\s+)?"
    rf"(?P<kind>Table|Figure)\s+(?P<id>{OBJECT_ID})(?=[.:]|\s+[–—-]|\s*\])"
)
REFERENCE = re.compile(
    rf"(?<!\w)(?P<kind>Tables?|Figures?|Figs?\.|Sections?|§{{1,2}})\s*"
    rf"(?P<ids>{OBJECT}(?:(?:\s*(?:[,–—-]|,?\s+(?:and|or|to|through))\s*)"
    rf"{OBJECT})*)(?![\w.-]*\w)", re.I,
)
APPENDIX = re.compile(r"\bAppendix\s+([A-Z](?:\.\d+)*)\b")
EXTERNAL_SECTION = re.compile(
    r"(?:\bRL[-‑]\d+[a-z]?(?:\s*\([^)]+\))?|\b(?:registration|replication|analysis plan|"
    r"printed-quantity table|paper-audit|Block \d+)(?:['’]s(?:\s+other)?)?|\b(?!paper1\.md\b)[\w.-]+\.md)"
    rf"\s*[(,:]?\s*(?:§{{1,2}}\s*{SECTION_ID}(?:\s+(?:item|clause)\s+{SECTION_ID})?"
    r"\s*[,–—-]?\s*(?:and\s+)?)?$", re.I,
)
EXTERNAL_SECTION_SUFFIX = re.compile(
    r"\s+of\s+(?:the\s+(?!(?:paper|manuscript|draft|supplement|appendix)\b)|[A-Z])"
)
PROVISION = re.compile(r"\d+(?:\.\d+)*[-‑–—]R\d", re.I)
PROVISION_ENTRIES = re.compile(r"\s+entries\b", re.I)
RULED_ENTRIES = re.compile(r"\s+entries\s*\(RL[-‑]\d", re.I)
# Preserve comment citations for provenance, while omitting comments and FILL
# instructions from visible-prose checks.
COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
FENCE = re.compile(r"^[ ]{0,3}(?P<fence>\x60{3,}|~{3,}).*?\n.*?^[ ]{0,3}(?P=fence)[ \t]*$", re.M | re.S)
LINK_DEST = re.compile(r"(?<=\])\([^()\n]*\)|https?://[^\s<>)]+")
FILENAME = re.compile(r"(?<![\w/])[.\w/-]+\.(?:md|json|jsonl|py|svg|tsv|csv|txt|toml|yaml|yml)\b", re.I)
BRACKET_CITATION = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]")
RULING_ID = r"\d+[a-z]?"
RL = re.compile(rf"\bRL[-‑]({RULING_ID})(?!\w)", re.I)
RL_LIST = re.compile(rf"\bRLs\s+({RULING_ID}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+){RULING_ID})*)(?!\w)", re.I)
RULING_HEADING = re.compile(rf"^#{{1,6}}\s+(?:\*{{1,2}})?RL[-‑]({RULING_ID})\b", re.M | re.I)
RULING_LINE = re.compile(r"\bRLD:(\d+)(?:\s*[-–—]\s*L?(\d+))?", re.I)
RULING_LINK = re.compile(
    r"RESEARCH-LEAD-DECISIONS\.md#L(\d+)(?:-L(\d+))?", re.I,
)
HEX = r"[0-9a-f]{7,40}"
COMMIT_CITATION = re.compile(
    rf"(?:\b(?:commit(?:\s+(?:sha|hash))?|revision)\s*[\s:\x60]*|"
    rf"github\.com/mpmdw/JouleWise/(?:blob|tree|commit|pull/\d+/commits)/)(?P<explicit>{HEX})(?![0-9a-z])"
    rf"|(?<![\w./-])(?P<bare>{HEX})(?=[:\x60]|\s|[),.;]|$)", re.I,
)
DIGEST_CONTEXT = re.compile(r"(?:sha-?256|digest|hash|checksum|fingerprint)\b[^.;()]{0,25}$", re.I)
MODEL = re.compile(
    r"(?<![\w-])(?:(?:Qwen|Llama|Gemma|Mistral|Mixtral|DeepSeek|Nemotron|Phi|Granite|SmolLM|OLMo)"
    r"[.\w-]*?-?\d[.\w-]*|[A-Za-z][\w.-]*?-\d+(?:\.\d+)?B(?:-[\w-]+)*)", re.I,
)
MODEL_BITS = re.compile(r"^[†*\x60]*(?:\s*,\s*|\s+(?:at\s+)?)(\d+)\s*[- ]?bits?\b", re.I)
DASHES = str.maketrans({"−": "-", "–": "-", "—": "-", "‑": "-", "×": "x"})
OVERCLAIM = re.compile(
    r"\b(?:prove[sd]?|proving|demonstrates?\s+conclusively|conclusively\s+demonstrates?|"
    r"always|never fails?|guarantee[sd]?|without (?:exception|uncertainty)|"
    r"universally (?:valid|applicable)|definitive(?:ly)? proof)\b", re.I,
)
# A typed pending marker in visible prose, such as ⟨HOST: "…" | "…", per …⟩: a
# choice the lead still owes before print. Untyped ⟨date⟩-style slots are
# template placeholders and are not reported.
PENDING_MARKER = re.compile(r"⟨([A-Z][A-Z0-9_-]*):[^⟩\n]*⟩")

# Unit labels only. RL-52's Paper 1 print table (RLD:2463–2471) specifies
# joules per request, per-token energies, ratios, shares, p-values and counts.
# No registration values or measurement data enter this mapping.
UNIT = (
    r"(?:[μµunmk]?J|joules?)(?:\s*(?:/|per)\s*(?:tokens?|requests?|bytes?))?"
    r"|(?:[μµunmk]?(?:s|W)|seconds?|watts?)"
    r"|(?:[KMG]i?B|bytes?)(?:\s*(?:/|per)\s*tokens?)?"
    r"|(?:tokens?|requests?)(?:\s*(?:/|per)\s*(?:s|seconds?))?"
    r"|ppm|%|K|°C"
)
UNIT_SUFFIX = re.compile(rf"^\s*(?P<unit>{UNIT})(?![\w/-])", re.I)
UNIT_LABEL = re.compile(rf"^(?:{UNIT}|dimensionless|unitless)$", re.I)
UNIT_FIELD = re.compile(
    r"\b(?:(?:per token|token energy|energy per token)|"
    r"(?:energ(?:y|ies)|interval(?: ends?)?|floors?|bounds?|allowances?))\b", re.I,
)
UNITLESS_FIELD = re.compile(
    r"^(?:r_cm\b|r,\s*(?:absolute|comparative)\b|(?:magnitude |dominance )?ratio\b|(?:rail )?share\b|"
    r"(?:holm-adjusted p|p-value|counts?)(?:\b|$))", re.I,
)
UNIT_ALIASES = {
    "joule": "j", "joules": "j", "second": "s", "seconds": "s",
    "watt": "w", "watts": "w", "bytes": "byte", "tokens": "token", "requests": "request",
    "unitless": "dimensionless",
}
SUPERSCRIPTS = str.maketrans("⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹", "-+0123456789")
EXPONENT = r"(?:[eE][+-]?\d+|\s*x\s*10(?:\^[+-]?\d+|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))"
NUMBER = re.compile(
    rf"(?<![\w.])(?:\d{{4}}-\d{{2}}-\d{{2}}|[+-]?(?:"
    rf"(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d+)?|\.\d+){EXPONENT}?)"
    rf"(?:(?!\w|\.\d)|(?=(?i:{UNIT})(?![\w/-])))"
)
DATE = re.compile(
    r"\b(?:\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|"
    r"November|December)\s+\d{4})\b", re.I,
)
CARDINALS = {
    word: str(number) for number, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}
CARDINALS.update(dict(zip("thirty forty fifty sixty seventy eighty ninety".split(), map(str, range(30, 100, 10)))))
CARDINALS.update({
    f"{tens}-{ones}": str(int(value) + int(small))
    for tens, value in tuple(CARDINALS.items()) if int(value) >= 20
    for ones, small in tuple(CARDINALS.items()) if 1 <= int(small) <= 9
})
COUNT = rf"(?:\d+|{'|'.join(sorted(CARDINALS, key=len, reverse=True))})"
COUNT_WORD = re.compile(rf"(?<![\w-]){COUNT}(?![\w-])", re.I)
ROSTER_COUNT = re.compile(
    rf"\b({COUNT})\s+(?:(?:registered|original|dense|MoE|other)\s+)*"
    r"(fit[- ]set|held[- ]out)(?:\*{1,2})?(?:\s+checkpoints?|\s+models?)"
    r"|\b(?:fit[- ]set|held[- ]out)\*{0,2}\s+(?:is|of|contains|comprises)\s+"
    rf"({COUNT})\b", re.I,
)
BOUNDARY = {
    "rails": "rails", "processor rails": "rails", "soc rails": "rails",
    "dc input": "DC input", "dc-in": "DC input", "rest": "rest",
}
BOUNDARY_LIST = re.compile(
    r"\b(?:boundaries\s*(?:\(|are\s+)|three (?:measurement )?boundaries:\s*|"
    r"(?:by|per|each)\s+boundary\s*\(\s*|boundaries:\s*)"
    r"(?P<names>[^():;.\n]+?)(?=\)|[:.;]|\n|$)", re.I,
)


@dataclass(frozen=True)
class Finding:
    level: str
    code: str
    file: str
    line: int
    column: int
    message: str


def blank(text):
    """Mask text while preserving source offsets and line numbers."""
    return re.sub(r"[^\n]", " ", text)


SECTION_ANCHOR = re.compile(r"""<a\s+id\s*=\s*(["'])paper-section-(\d+(?:\.\d+)*)\1\s*>\s*</a>""")


def visible(text):
    for pattern in (COMMENT, FENCE, build_fill_index.PAT):
        text = pattern.sub(lambda match: blank(match[0]), text)
    return text


def headings(lines):
    for i, line in enumerate(lines):
        if match := HEADING.match(line):
            yield i, len(match[1]), match[2].strip("# ").strip()


def section_id(title):
    pattern = rf"^Appendix\s+({SECTION_ID}|[A-Z])" if title.startswith("Appendix ") else rf"^({SECTION_ID})"
    if match := re.match(pattern + r"(?:[.:]\s*|\s+|$)", title):
        return match[1].upper()
    return None


def sections(lines):
    entries = list(headings(lines))
    for i, (start, level, title) in enumerate(entries):
        stop = next((row for row, depth, _ in entries[i + 1:] if depth <= level), len(lines))
        yield start, stop, title


def object_id(token):
    return token.upper()


def table_row(line):
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def table_lines(lines, caption, assigned):
    """Find the table immediately before or after a caption."""
    for direction in (-1, 1):
        i = caption + direction
        while 0 <= i < len(lines) and lines[i].strip() and not lines[i].lstrip().startswith("|"):
            # Wrapped captions are italicized through their last line.
            if direction < 0 or HEADING.match(lines[i]) or lines[i - 1].rstrip().endswith("*"):
                break
            i += 1
        while 0 <= i < len(lines) and not lines[i].strip():
            i += direction
        start = i
        while 0 <= i < len(lines) and lines[i].lstrip().startswith("|"):
            i += direction
        if start != i:
            block = range(min(start, i - direction), max(start, i - direction) + 1)
            if block.start not in assigned:
                return block
    return range(0)


def references(line, include_external=False):
    """Yield (kind, target, column, start, end) for local manuscript citations."""
    for match in REFERENCE.finditer(line):
        label = match["kind"].lower()
        kind = "section" if label.startswith("§") else "figure" if label.startswith("fig") else label.rstrip("s")
        if kind == "section" and not include_external:
            if PROVISION.match(line, match.start("ids")):
                # Consume the entire provision citation and any range continuation.
                continue
            prefix, suffix = line[:match.start()], line[match.end():]
            if EXTERNAL_SECTION.search(prefix) or EXTERNAL_SECTION_SUFFIX.match(suffix):
                continue
            if label.startswith("§") and PROVISION_ENTRIES.match(suffix) and (
                    re.search(r"\bregistration\b", prefix, re.I) or RULED_ENTRIES.match(suffix)):
                # The chronology names registration entries using section shorthand.
                continue
        ids = list(re.finditer(OBJECT, match["ids"], re.I))
        for i, token in enumerate(ids):
            ident = token[0]
            if kind != "section" and not (re.fullmatch(OBJECT_ID, ident, re.I)
                                          or (kind == "table" and re.fullmatch(TABLE_SLOT, ident, re.I))):
                break
            column = match.start("ids") + token.start() + 1
            if i and not (label.rstrip(".").endswith("s") or label == "§§"):
                separator = match["ids"][ids[i - 1].end():token.start()].strip()
                if separator == "," and not ident[0].isdigit():
                    break
            yield kind, object_id(ident), column, match.start(), match.end()
            if i == 0:
                continue
            previous = ids[i - 1]
            separator = match["ids"][previous.end():token.start()].strip()
            if separator in {"-", "–", "—", "to", "through"}:
                first, last = (re.fullmatch(r"([A-Za-z]?(?:\d+\.)*)(\d+)", part)
                               for part in (previous[0], ident))
                if first and last and first[1].upper() == last[1].upper():
                    low, high = int(first[2]), int(last[2])
                    if 0 < high - low <= 100:
                        for number in range(low + 1, high):
                            yield kind, object_id(f"{first[1]}{number}"), column, match.start(), match.end()
    for match in APPENDIX.finditer(line):
        yield "section", match[1], match.start(1) + 1, match.start(), match.end()


def number_unit(text):
    parts = re.split(r"\s*(?:/|\bper\b)\s*", text.lower().replace("μ", "µ"))
    return "/".join(UNIT_ALIASES.get(part, part) for part in parts)


def declared_unit(cell):
    match = re.search(r"\(([^()]*)\)\s*$", cell)
    if match and UNIT_LABEL.fullmatch(match[1].strip()):
        return number_unit(match[1].strip())
    return ""


def numeric_rows(lines):
    """Associate numeric table cells with units supplied by their row or column labels."""
    columns = []
    for line in lines:
        if not line.lstrip().startswith("|"):
            columns = []
            yield list(numbers(line))
            continue
        cells = list(re.finditer(r"(?<=\|)(?:\\[|]|[^|])*", line.rstrip()))
        if cells and cells[-1].start() == len(line.rstrip()):
            cells.pop()
        labels = [cell[0].strip() for cell in cells]
        if not columns:
            columns = [declared_unit(label) for label in labels]
            yield []
            continue
        row_unit = declared_unit(labels[0]) if labels else ""
        values = []
        for j, cell in enumerate(cells):
            column_unit = columns[j] if j < len(columns) else ""
            for token, unit, column in numbers(cell[0]):
                values.append((token, unit or column_unit or row_unit, cell.start() + column))
        yield values


def commits(line):
    for match in COMMIT_CITATION.finditer(line):
        sha = match["explicit"] or match["bare"]
        prefix = line[:match.start()]
        if match["explicit"]:
            # Checkpoint revisions belong to upstream model repositories.
            if match[0].lower().startswith("revision") and MODEL.search(prefix):
                continue
        else:
            suffix = line[match.end():]
            code_span = prefix.endswith("\x60") and suffix.startswith("\x60")
            git_context = re.search(r"\b(?:at|from|head|parent|baseline)\s+[\x60(]*$", prefix, re.I)
            if (not (code_span or git_context or re.match(r":[\w./-]+/", suffix))
                    or not any(c.isdigit() for c in sha) or not any(c.isalpha() for c in sha)
                    or re.match(r"\.{3}|…", suffix) or DIGEST_CONTEXT.search(prefix.rstrip("\x60"))):
                continue
        yield sha, match.start(), match.end()


def numbers(line):
    # Mask citations, identifiers and destinations before looking for quantities.
    spans = {(start, end) for _, _, _, start, end in references(line, include_external=True)}
    for start, end in sorted(spans, reverse=True):
        line = line[:start] + blank(line[start:end]) + line[end:]
    for _, start, end in reversed(list(commits(line))):
        line = line[:start] + blank(line[start:end]) + line[end:]
    for pattern in (LINK_DEST, FILENAME, BRACKET_CITATION, MODEL, RL, RL_LIST, RULING_LINE):
        line = pattern.sub(lambda match: blank(match[0]), line)
    dates = list(DATE.finditer(line))
    line = DATE.sub(lambda match: blank(match[0]), line)
    line = re.sub(r"\b(?:Block|Part|stage|pass|Tier|Run State item|RUN_STATE(?:\.md)?[: ]+item)\s*[- ]?\d+\b",
                  lambda match: blank(match[0]), line, flags=re.I)
    line = re.sub(r"^\s*\d+[.)]\s+", lambda match: blank(match[0]), line)
    line = line.translate(DASHES)
    matches = sorted([*NUMBER.finditer(line), *(m for m in COUNT_WORD.finditer(line) if m[0].isalpha()
                                               or m[0].lower() in CARDINALS)], key=lambda match: match.start())
    unit = ""
    end = len(line)
    result = [(re.sub(r"\s+", " ", match[0].lower()), "", match.start() + 1) for match in dates]
    for match in reversed(matches):
        suffix = UNIT_SUFFIX.match(line[match.end():])
        between = line[match.end():end]
        if suffix:
            unit = number_unit(suffix["unit"])
        elif not re.fullmatch(r"\s*(?:[-,±/]|and|or|to|through)\s*", between):
            unit = ""
        token = CARDINALS.get(match[0].lower(), match[0].replace(",", "").lstrip("+").lower())
        token = re.sub(r"\s*x\s*10\^?", "e", token).translate(SUPERSCRIPTS).replace("e+", "e")
        if token.startswith("."):
            token = "0" + token
        elif token.startswith("-."):
            token = "-0" + token[1:]
        result.append((token, unit, match.start() + 1))
        end = match.start()
    return sorted(result, key=lambda item: item[2])


def index_findings(documents, checked, generated):
    rows = defaultdict(list)
    for i, line in enumerate(checked.splitlines(), 1):
        if match := re.match(r"^\|\s*\x60([^\x60]+)\x60\s*\|", line):
            rows[match[1]].append(i)
    actual = defaultdict(list)
    findings = []
    for name, text in documents.items():
        for match in build_fill_index.markers(text):
            actual[match[1].strip()].append((name, text.count("\n", 0, match.start()) + 1))
        masked = build_fill_index.PAT.sub(lambda match: blank(match[0]), text)
        for match in re.finditer(r"\{\{\s*FILL\s*:", masked, re.I):
            findings.append(Finding("error", "fill-malformed", name, masked.count("\n", 0, match.start()) + 1,
                                    match.start() - masked.rfind("\n", 0, match.start()),
                                    "Use the canonical {{FILL: id | description}} syntax"))
    for fid, locations in actual.items():
        if fid not in rows:
            name, line = locations[0]
            findings.append(Finding("error", "fill-missing", name, line, 1, f"{fid} is absent from {INDEX}"))
    for fid, lines in rows.items():
        if fid not in actual:
            findings.append(Finding("error", "fill-orphan", INDEX, lines[0], 1, f"{fid} has no manuscript marker"))
        for line in lines[1:]:
            findings.append(Finding("error", "fill-duplicate", INDEX, line, 1, f"{fid} has multiple index rows"))
    if generated is not None and checked != generated and not findings:
        differing = next((i for i, (left, right) in enumerate(
            zip(checked.splitlines(), generated.splitlines()), 1) if left != right),
            min(len(checked.splitlines()), len(generated.splitlines())) + 1)
        findings.append(Finding("error", "fill-stale", INDEX, differing, 1,
                                "Checked-in index differs from build_fill_index.py output"))
    return findings


def ruling_ids(line):
    for match in RL.finditer(line):
        yield match[1], match.start() + 1
    for group in RL_LIST.finditer(line):
        for match in re.finditer(RULING_ID, group[1], re.I):
            yield match[0], group.start(1) + match.start() + 1


def citation_findings(documents, ruling_text, is_commit, defining_commit=lambda _: None, prefetch=lambda _: None):
    """Check ruling and commit citations; prefetch receives every name is_commit will be asked about, once each."""
    rulings = {m[1].lower() for m in RULING_HEADING.finditer(ruling_text)}
    ruling_lines = len(ruling_text.splitlines())
    sources = {name: [(line, list(commits(line))) for line in FENCE.sub(lambda m: blank(m[0]), text).splitlines()]
               for name, text in documents.items()}
    prefetch(dict.fromkeys(sha.lower() for lines in sources.values() for _, cited in lines for sha, _, _ in cited))
    for name, lines in sources.items():
        for i, (line, cited) in enumerate(lines, 1):
            for ident, column in ruling_ids(line):
                if ident.lower() in rulings:
                    continue
                if later := defining_commit(ident.lower()):
                    yield Finding("error", "ruling-after-pin", name, i, column,
                                  f"RL-{ident} was added at {later} after the pinned rulings snapshot")
                else:
                    yield Finding("error", "ruling-id", name, i, column, f"Unknown RL-{ident}")
            for pattern in (RULING_LINE, RULING_LINK):
                for match in pattern.finditer(line):
                    lo = int(match[1])
                    hi = int(match[2] or lo)
                    if not 1 <= lo <= hi <= ruling_lines:
                        yield Finding("error", "ruling-line", name, i, match.start() + 1,
                                      f"Ruling line span {lo}–{hi} is outside the pinned text")
            for sha, start, _ in cited:
                if not is_commit(sha.lower()):
                    yield Finding("error", "commit-sha", name, i, start + 1,
                                  f"{sha} does not uniquely resolve to a repository commit")


def unit_findings(name, lines):
    for i, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            continue
        for cell in table_row(line):
            cell = cell.strip("*\x60")
            unit_match = re.search(r"\(([^()]*)\)\s*$", cell)
            unit = unit_match[1].strip() if unit_match else ""
            label = cell[:unit_match.start()].strip() if unit_match else cell
            if not unit or not re.fullmatch(r"[\wµμ%°]+(?:\s*(?:/|per)\s*[\wµμ%°]+)?", unit):
                continue
            actual = number_unit(unit)
            if UNITLESS_FIELD.search(label):
                expected = {"%", "dimensionless"} if "share" in label.lower() else {"dimensionless"}
            elif UNIT_FIELD.search(label) and ("per token" in label.lower() or "token energy" in label.lower()):
                expected = {"j/token"}
            elif UNIT_FIELD.search(label) and re.search(
                    r"\b(?:phase|mean|per request|energy|energies|floors?|allowances?|interval)\b", label, re.I):
                if re.search(r"\b(?:timing|time|clock|temperature|voltage|current|power|confidence|prediction|"
                             r"per (?!request\b))",
                             label, re.I):
                    continue
                expected = {"j", "j/request"}
            else:
                continue
            if actual not in expected:
                yield Finding("warning", "print-unit", name, i + 1, max(1, line.find(unit) + 1),
                              f"{label} uses {unit}; expected {' or '.join(sorted(expected))}")


def model_key(label):
    return re.sub(r"-instruct$", "", label.lower().translate(DASHES).rstrip(".,;"))


def roster_findings(name, lines):
    roster = defaultdict(set)
    roles = Counter()
    for i, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            continue
        cells = table_row(line)
        role = re.match(r"^(fit(?:[- ]set)?|held[- ]out)\b", cells[0], re.I)
        if len(cells) < 2 or not role:
            continue
        model = MODEL.search(cells[1])
        if model:
            key = model_key(model[0])
            bits = MODEL_BITS.match(cells[1][model.end():])
            label = (key, bits[1] if bits else "")
            family = "fit" if role[1].lower().startswith("fit") else "held-out"
            if label[1] in roster[key]:
                yield Finding("warning", "model-duplicate", name, i + 1, 1,
                              f"Roster repeats {cells[1]}")
            roster[key].add(label[1])
            roles[family] += 1
            for subtype in ("dense", "moe"):
                if re.search(rf"\b{subtype}\b", cells[0], re.I):
                    roles[family, subtype] += 1
    if not roles:
        return
    for i, line in enumerate(lines):
        for match in ROSTER_COUNT.finditer(line):
            role = match[2] or match[0].split()[0]
            family = "fit" if role.lower().startswith("fit") else "held-out"
            claim = match[1] or match[3]
            stated = int(CARDINALS.get(claim.lower(), claim))
            prefix = line[:match.start()]
            if (re.search(r"\bother\b", match[0], re.I)
                    or re.search(r"\b(?:other|remaining|of)\s+$", prefix, re.I)
                    or re.match(r"\s+(?:other than|except|remaining|of the)\b", line[match.end():], re.I)
                    or (stated == 1 and re.match(r"\s*[,‘’'\"]", line[match.end():]))):
                continue
            subtype = re.search(r"\b(dense|moe)\b", match[0], re.I)
            if subtype and (family, subtype[0].lower()) not in roles:
                continue
            expected = roles[family, subtype[0].lower()] if subtype else roles[family]
            if stated != expected:
                yield Finding("warning", "model-count", name, i + 1, match.start() + 1,
                              f"Stated {family} model count disagrees with the roster ({expected})")

        if re.search(r"\b(?:held[- ]out|fit[- ]set|roster)\b", line, re.I):
            for model in MODEL.finditer(line):
                key = model_key(model[0])
                bits = MODEL_BITS.match(line[model.end():])
                if key not in roster or (bits and "" not in roster[key] and bits[1] not in roster[key]):
                    yield Finding("warning", "model-name", name, i + 1, model.start() + 1,
                                  f"{model[0]} does not match a model configuration in the roster")


def boundary_findings(name, lines):
    for i, line in enumerate(lines):
        labels = []
        for match in BOUNDARY_LIST.finditer(line):
            names = re.split(r"\s*(?:/|,\s*(?:and\b)?|\band\b)\s*", match["names"], flags=re.I)
            if len(names) >= 2 and all(1 <= len(label.split()) <= 4 for label in names):
                labels.extend(names)
        if line.lstrip().startswith("|"):
            cells = table_row(line)
            if cells[0].lower() == "boundary" and len(cells) == 4:
                labels.extend(cells[1:])
            elif len(cells) == 4 and cells[0].lower() in {"quantity", "term", "metric"} and any(
                    cell.lower() in BOUNDARY for cell in cells[1:]):
                labels.extend(cells[1:])
        if labels:
            cleaned = [label.strip(" *\x60").lower() for label in labels if label.strip(" *\x60")]
            canonical = [BOUNDARY.get(label, label) for label in cleaned]
            if Counter(canonical) != Counter(("rails", "DC input", "rest")):
                yield Finding("warning", "boundary-labels", name, i + 1, 1,
                              "Expected one each of rails, DC input and rest in the boundary list")


def captions(lines):
    previous = None
    for i, line in enumerate(lines):
        match = CAPTION.match(line)
        if not match or (not match["markup"] and i and lines[i - 1].strip()):
            continue
        kind, ident = match["kind"].lower(), object_id(match["id"])
        image = match["markup"] == "!["
        paired = (kind == "figure" and previous and previous[1:3] == (kind, ident)
                  and previous[3] != image and not any(line.strip() for line in lines[previous[0] + 1:i]))
        if paired:
            previous = None
            continue
        yield i, kind, ident
        previous = (i, kind, ident, image)


def fill_tables(documents):
    tables = {}
    for text in documents.values():
        text = COMMENT.sub(lambda match: blank(match[0]), text)
        text = FENCE.sub(lambda match: blank(match[0]), text)
        for match in build_fill_index.markers(text):
            desc = re.match(rf"\s*[*_]*Table\s+({OBJECT_ID})\b", match[2], re.I)
            if desc:
                tables[object_id(desc[1])] = f"FILL marker {match[1].strip()}"
    return tables


def sequence(ident):
    """Return the numbering series, ordinal and label prefix for a target."""
    if match := re.fullmatch(r"((?:[A-Z]\.?)?(?:\d+\.)*)(\d+)([A-Z]?)", ident):
        prefix, digits, suffix = match.groups()
        if suffix:
            return (prefix + digits, True), ord(suffix) - ord("A") + 1
        return (prefix, False), int(digits)
    return ("", True), ord(ident) - ord("A") + 1


def numbering_findings(targets, pending):
    series = defaultdict(list)
    for (kind, ident), locations in targets.items():
        code = "section" if kind == "section" else "caption"
        first_name, first_line, _ = locations[0]
        for name, line, _ in locations[1:]:
            yield Finding("error", f"{code}-duplicate", name, line + 1, 1,
                          f"{kind.capitalize()} {ident} repeats the target at {first_name}:{first_line + 1}")
        key, ordinal = sequence(ident)
        series[kind, key].append((ordinal, ident, first_name, first_line))
    occupied = defaultdict(set)
    for ident in pending:
        key, ordinal = sequence(ident)
        occupied[key].add(ordinal)
    for (kind, key), entries in series.items():
        code = "section-order" if kind == "section" else "caption-order"
        previous = 0
        for ordinal, ident, name, line in entries:
            if ordinal == 0 or ordinal < previous:
                yield Finding("warning", code, name, line + 1, 1,
                              f"{kind.capitalize()} {ident} is out of sequence")
            previous = ordinal
        codes = {ordinal for ordinal, *_ in entries}
        expected = codes | occupied[key] if kind == "table" else codes
        high = max(codes)
        if len({ordinal for ordinal in expected if 1 <= ordinal <= high}) < high:
            # Find the first gap without expanding an unbounded numeric range.
            missing = next((i for i in range(1, len(expected) + 2) if i not in expected), None)
            prefix, letter = key
            label = prefix + (chr(ord("A") + missing - 1) if letter else str(missing))
            _, ident, name, line = next(entry for entry in entries if entry[0] > missing)
            yield Finding("warning", code, name, line + 1, 1,
                          f"{kind.capitalize()} numbering skips {label} before {ident}")


def prose_findings(documents, redact_numbers=True, pending_pr_tables=None):
    sources = {name: visible(text).splitlines() for name, text in documents.items()}
    targets = defaultdict(list)
    summaries = set()
    excluded = set()
    pending = {**(pending_pr_tables or {}), **fill_tables(documents)}
    for name, lines in sources.items():
        spans = list(sections(lines))
        for start, stop, title in spans:
            if name == MANUSCRIPT and re.match(
                    r"^(?:(?:\d+\.?\s+)?(?:abstract|introduction|conclusions?))(?:$|[ :–—])", title, re.I):
                summaries.update((name, i) for i in range(start + 1, stop))
            if re.match(r"^(?:references|bibliography)\b|^Appendix\b.*\bsynthetic examples\b", title, re.I):
                excluded.update((name, i) for i in range(start + 1, stop))
            if ident := section_id(title):
                targets["section", ident].append((name, start, range(start + 1, stop)))
        # An empty anchor the PDF builder links "Section N" to (docs/paper/build/paper_pdf.py, HTML_ANCHOR and
        # label("section", N)) is that section's target here too, inside the section that holds it. RL-246 §1.0 item
        # 3 moves #998's Section 6.9 into Appendix H and keeps E.0's dated clause naming it byte for byte; the anchor
        # keeps that clause's reference live, and a later heading with the same number is a duplicate, as in the build.
        for i, line in enumerate(lines):
            if match := SECTION_ANCHOR.fullmatch(line.strip()):
                start, stop = max(((a, b) for a, b, _ in spans if a < i < b), default=(i, i + 1))
                targets["section", match[2]].append((name, i, range(start + 1, stop)))
        assigned = set()
        for i, kind, ident in captions(lines):
            rows = table_lines(lines, i, assigned) if kind == "table" else range(0)
            if rows:
                assigned.add(rows.start)
            targets[kind, ident].append((name, i, rows))
    yield from numbering_findings(targets, pending)

    numeric = {}
    body = set()
    body_models = set()
    for name, lines in sources.items():
        for i, (line, quantities) in enumerate(zip(lines, numeric_rows(lines))):
            cleaned = LINK_DEST.sub(lambda m: blank(m[0]), line)
            for kind, ident, column, _, _ in references(cleaned):
                if (kind, ident) in targets:
                    continue
                if kind == "figure" and re.fullmatch(r"[A-Z]?\d+[A-Z]", ident) and (kind, ident[:-1]) in targets:
                    continue
                if kind == "table" and (reason := pending.get(ident) or ("a FILL placeholder" if ident.startswith("[") else "")):
                    yield Finding("warning", "pending-target", name, i + 1, column,
                                  f"Table {ident} is pending ({reason})")
                else:
                    yield Finding("error", "unresolved-reference", name, i + 1, column,
                                  f"{kind.capitalize()} {ident} has no manuscript target")
            for match in OVERCLAIM.finditer(cleaned):
                yield Finding("warning", "overclaim", name, i + 1, match.start() + 1,
                              f"Review the wording {match[0]!r}")
            for match in PENDING_MARKER.finditer(cleaned):
                yield Finding("warning", "pending-marker", name, i + 1, match.start() + 1,
                              f"Pending {match[1]} marker: resolve it before print")
            if (name, i) not in excluded and not HEADING.match(line):
                numeric[name, i] = quantities
                if (name, i) not in summaries:
                    body.update((token, unit) for token, unit, _ in quantities)
                    body_models.update(model_key(model[0]) for model in MODEL.finditer(cleaned))
        yield from unit_findings(name, lines)
        yield from boundary_findings(name, lines)

    if MANUSCRIPT in sources:
        yield from roster_findings(MANUSCRIPT, sources[MANUSCRIPT])
    for name, i in sorted(summaries):
        line = sources[name][i]
        for model in MODEL.finditer(LINK_DEST.sub(lambda m: blank(m[0]), line)):
            if model_key(model[0]) not in body_models:
                yield Finding("warning", "summary-model", name, i + 1, model.start() + 1,
                              f"{model[0]} has no matching model name in the body or supplement")
        # A reference scopes quantities in its sentence. Separate sentences
        # frequently summarize different sections on the same Markdown line.
        stops = [0, *(m.start() for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Z“\"])", line)), len(line)]
        for token, unit, column in numeric.get((name, i), ()):
            start, end = next((a, b) for a, b in zip(stops, stops[1:]) if a < column <= b)
            local = [location for kind, ident, *_ in references(line[start:end])
                     if kind in {"table", "section"} for location in targets.get((kind, ident), ())]
            scoped = any(rows for _, _, rows in local)
            evidence = ({
                (value, units) for file, _, rows in local for row in rows if (file, row) not in summaries
                for value, units, _ in numeric.get((file, row), ())
            } if scoped else body)
            if (token, unit) not in evidence:
                shown = "Printed number" if redact_numbers else f"{token}{' ' + unit if unit else ''}"
                source = "the cited table or section" if scoped else "the body or supplement"
                yield Finding("warning", "summary-number", name, i + 1, column,
                              f"{shown} has no same-precision match with the same units in {source}")


# Table S10 (RL-246 §1.5): arithmetic on printed values. One recipe per row, keyed by its Quantity cell; each reads
# the operands from the tables the row names, as printed, and the row's Values must equal the result at the precision
# each value prints. The cells run 1.7B decode, 1.7B prefill, 8B decode, 8B prefill.
S10_CELLS = (("Qwen3-1.7B", "decode"), ("Qwen3-1.7B", "prefill (2,048)"),
             ("Qwen3-8B", "decode"), ("Qwen3-8B", "prefill (2,048)"))
SUBTABLE = re.compile(r"^\*\*[A-Z]+ \((?P<label>[^()]*)\)\.\*\*\s*$")
DECIMAL = re.compile(r"[-+−]?\d+(?:\.\d+)?")


def caption_tables(lines, ident):
    """Rows above the caption of Table ident, as header-keyed dicts, with the label of any bold sub-table head."""
    caption = next((i for i, kind, found in captions(lines) if kind == "table" and found == ident), None)
    if caption is None:
        return None
    start = caption
    while start > 0 and (not lines[start - 1].strip() or lines[start - 1].lstrip().startswith("|")
                         or SUBTABLE.match(lines[start - 1])):
        start -= 1
    found, label, block = [], "", []
    for line in [*lines[start:caption], ""]:
        if line.lstrip().startswith("|"):
            block.append(table_row(line))
            continue
        if block:
            header, *body = block
            found.extend((label, dict(zip(header, cells))) for cells in body
                         if not set("".join(cells)) <= set("-: "))
            block = []
        if match := SUBTABLE.match(line):
            label = match["label"]
    return found, caption


def decimals(text):
    return [(float(token.replace("−", "-")), len(token.partition(".")[2])) for token in DECIMAL.findall(text)]


def agrees(value, printed, places):
    return abs(value - printed) <= 0.5 * 10 ** -places + 1e-9


def table_s10_findings(name, text):
    find_table = cache(partial(caption_tables, visible(text).splitlines()))
    s10 = find_table("S10")
    if s10 is None:
        return
    rows, caption = s10

    def fail(message):
        return Finding("error", "table-s10", name, caption + 1, 1, message)

    def by_cell(ident, *columns):
        table = find_table(ident)
        if table is None:
            raise LookupError(f"Table {ident} is missing")
        found = {(row.get("Model"), row.get("Phase")): row for _, row in table[0]}
        values = []
        for cell in S10_CELLS:
            row = found.get(cell)
            if row is None:
                raise LookupError(f"Table {ident} has no row for {' '.join(cell)}")
            values.append(tuple(row[column] for column in columns))
        return values

    def table6(sub, quantity, column):
        table = find_table("6")
        if table is None:
            raise LookupError("Table 6 is missing")
        for label, row in table[0]:
            if label.startswith(sub) and row.get("Quantity") == quantity:
                key = next((k for k in row if k.startswith(column)), None)
                if key:
                    return row[key]
        raise LookupError(f"Table 6 has no {quantity} row under {sub}")

    def summary(sub, quantity):
        mean, sd = decimals(table6(sub, quantity, "Between-session summary").partition(":")[2])[:2]
        return mean[0], sd[0]

    def number(text):
        return decimals(text)[0][0]

    def interval_over_mean():
        return [(number(hi_lo.split(",")[1]) - number(hi_lo.split(",")[0])) / 2 / number(m) * 100
                for m, hi_lo in by_cell("2", "Mean energy (J)", "Interval (J)")]

    def bounds_over_h():
        return [number(b) / number(h) for h, b in by_cell("S5", "h (J)", "B (J)")]

    def floor_over_mean():
        gates = by_cell("3", "Floor gate (J)")
        means = by_cell("2", "Mean energy (J)")
        return [number(g) / number(m) * 100 for (g,), (m,) in zip(gates, means)]

    def contrast_sd_over_mean():
        return [sd / mean * 100 for mean, sd in (summary("contrast", f"d̄, {phase} (J)")
                                                  for phase in ("decode", "prefill (2,048)"))]

    def phase_sd_over_mean():
        return [sd / mean * 100 for mean, sd in (summary(model, f"Mean energy, {phase} (J)")
                                                  for model, phase in S10_CELLS)]

    def contrast_over_gate():
        table = find_table("5")
        if table is None:
            raise LookupError("Table 5 is missing")
        contrasts = {row.get("Contrast (8B − 1.7B)"): number(row["d̄ (J)"]) for _, row in table[0]}
        gates = dict(zip(S10_CELLS, (number(g) for (g,) in by_cell("3", "Floor gate (J)"))))
        return [contrasts[phase] / max(gates["Qwen3-1.7B", phase], gates["Qwen3-8B", phase])
                for phase in ("decode", "prefill (2,048)")]

    def rails_over_dc():
        means = [number(m) for (m,) in by_cell("2", "Mean energy (J)")]
        whole = [number(table6(model, f"Whole-machine energy per phase, {phase} (J)", "Primary"))
                 for model, phase in S10_CELLS]
        return [m / w for m, w in zip(means, whole)]

    recipes = {
        "Interval half-width over the mean": interval_over_mean,
        "Recorded bounds over statistical half-width": bounds_over_h,
        "Detection floor over the mean": floor_over_mean,
        "Between-session standard deviation of a contrast over its mean": contrast_sd_over_mean,
        "Between-session standard deviation of a phase energy over its mean": phase_sd_over_mean,
        "Contrast over its floor gate": contrast_over_gate,
        "Rails over DC input, gross, per phase, primary block": rails_over_dc,
    }
    if not rows:
        yield fail("Table S10 has no rows")
    for _, row in rows:
        quantity = row.get("Quantity", "")
        recipe = recipes.get(quantity)
        if recipe is None:
            yield fail(f"Table S10 row {quantity!r} has no recompute recipe")
            continue
        try:
            computed = recipe()
        except (LookupError, ValueError, IndexError, ZeroDivisionError) as exc:
            yield fail(f"Table S10 row {quantity!r} cannot read its operands: {exc}")
            continue
        printed = decimals(re.sub(r"\([^()]*\)", " ", row.get("Values", "")))
        if len(printed) != len(computed) or not all(
                agrees(value, shown, places) for value, (shown, places) in zip(computed, printed)):
            yield fail(f"Table S10 row {quantity!r}: Values do not equal the arithmetic on the operands it names")
            continue
        if quantity.startswith("Between-session standard deviation of a contrast"):
            pairs = re.findall(r"(\d+(?:\.\d+)?)\s*÷\s*(\d+(?:\.\d+)?)", row.get("Formula and operands", ""))
            named = [(f"{sd:g}", f"{mean:g}") for mean, sd in (summary("contrast", f"d̄, {phase} (J)")
                                                               for phase in ("decode", "prefill (2,048)"))]
            if [(f"{float(a):g}", f"{float(b):g}") for a, b in pairs] != named:
                yield fail(f"Table S10 row {quantity!r}: the operands it prints are not Table 6's")
        quoted = row.get("Quoted as", "")
        shown = decimals(quoted)
        values = [value for value, _ in printed]
        if " to " in quoted and len(shown) == 2:
            ends = (min(values), max(values))
            if not all(agrees(end, value, places) for end, (value, places) in zip(ends, shown)):
                yield fail(f"Table S10 row {quantity!r}: the quoted range is not the range of its Values")
        elif " and " in quoted and len(shown) == len(values):
            if not all(agrees(value, quote, places) for value, (quote, places) in zip(values, shown)):
                yield fail(f"Table S10 row {quantity!r}: the quoted values are not its Values")
        elif "under" in quoted and len(shown) == 1:
            if not max(values) < shown[0][0]:
                yield fail(f"Table S10 row {quantity!r}: a Value is not under the quoted bound")
        if quantity.startswith("Rails over DC input"):
            try:
                shares = [share for (share,) in by_cell("18", "Rails' share")]
            except LookupError as exc:
                yield fail(f"Table S10 row {quantity!r}: {exc}")
            else:
                if [number(share) for share in shares] != values:
                    yield fail(f"Table S10 row {quantity!r}: Table 18's rails' shares are not its Values")


N1_LABEL_END = "N1 was registered before any N1 run."
N1_SECTION9 = "**Pulse-to-inference transfer is untested.**"
N1_TABLE14 = "| **Pulse-to-inference transfer**"


def n1_passage(text):
    """From the start of the first sentence that names N1 through the end of the label's last sentence."""
    named = re.search(r"\bN1\b", text)
    if named is None:
        return None
    end = text.find(N1_LABEL_END, named.start())
    if end < 0:
        return None
    start = text.rfind(". ", 0, named.start())
    return text[start + 2 if start >= 0 else 0:end + len(N1_LABEL_END)]


def n1_form_findings(name, text):
    """Section 9's pulse-to-inference paragraph and Table 14's pulse-to-inference cell print the same N1 sentences.

    Neither place is a BRANCH set or a FILL slot: the N1 form that is true is chosen at print (RL-246 §4.3 (k); the
    lead's exception extending it to Table 14, round 4 on PR #1030), so this check keeps the two from disagreeing.
    """
    lines = visible(text).splitlines()
    para = next((i for i, line in enumerate(lines) if line.startswith(N1_SECTION9)), None)
    row = next((i for i, line in enumerate(lines) if line.startswith(N1_TABLE14)), None)
    if para is None or row is None:
        return
    end = para
    while end < len(lines) and lines[end].strip():
        end += 1
    section9 = n1_passage(" ".join(" ".join(lines[para:end]).split()))
    cell = n1_passage(" ".join(table_row(lines[row])[-1].split()))
    if section9 != cell:
        yield Finding("error", "n1-form", name, row + 1, 1,
                      "Table 14's pulse-to-inference cell and Section 9's pulse-to-inference paragraph print different "
                      f"N1 sentences: {cell!r} against {section9!r}")


def git(root, *args, binary=False, stdin=None):
    return subprocess.run(["git", "--no-replace-objects", *args], cwd=root, text=not binary, input=stdin,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)


def resolve_commit(root, revision):
    result = git(root, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}")
    if result.returncode:
        raise ValueError(f"Cannot resolve Git commit {revision}")
    return result.stdout.strip()


def read_blob(root, revision, path, *, binary=False):
    result = git(root, "cat-file", "blob", f"{revision}:{path}", binary=binary)
    if result.returncode:
        raise ValueError(f"Cannot read {path} at {revision}")
    return result.stdout


def commit_lookups(root, names):
    """Say which hex names are commits with one Git process, or return {} if it does not answer for every name."""
    if not names:
        return {}
    result = git(root, "cat-file", "--batch-check=%(objecttype)", stdin="".join(f"{name}\n" for name in names))
    # A missing or ambiguous name gets the line "<name> missing" or "<name> ambiguous" and does not stop the batch.
    answers = result.stdout.splitlines()
    if result.returncode or len(answers) != len(names):
        return {}
    return {name: answer == "commit" for name, answer in zip(names, answers)}


def worktree_input(root, path):
    file = root / path
    if file.resolve() != file:
        raise ValueError(f"Refusing symbolic-link input {path}")
    return file


def pinned_rulings(root):
    pin = worktree_input(root, PIN_FILE).read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", pin):
        raise ValueError(f"{PIN_FILE} must contain one full commit SHA")
    return pin, read_blob(root, pin, RULINGS, binary=True)


def checked_ruling_update(root, pin, old, tip):
    if git(root, "merge-base", "--is-ancestor", pin, tip).returncode:
        raise ValueError(f"Ruling update {tip} does not descend from {pin}")
    new = read_blob(root, tip, RULINGS, binary=True)
    if not new.startswith(old):
        raise ValueError(f"Ruling update {tip} rewrites text at the pin {pin}")
    return new


def later_ruling_lookup(root, pin, old):
    """Locate later rulings without letting them satisfy citations at the pin."""
    latest = git(root, "rev-parse", "--verify", "--quiet", RULINGS_REF + "^{commit}")
    tip = latest.stdout.strip()
    if latest.returncode or tip == pin:
        return lambda _: None
    try:
        text = checked_ruling_update(root, pin, old, tip).decode("utf-8")
    except ValueError:
        return lambda _: None
    lines = {match[1].lower(): text.count("\n", 0, match.start()) + 1
             for match in RULING_HEADING.finditer(text)}

    def find(ident):
        if line := lines.get(ident):
            result = git(root, "blame", "--line-porcelain", "-L", f"{line},{line}", tip, "--", RULINGS)
            return result.stdout.split(maxsplit=1)[0] if not result.returncode else tip
        return None

    return find


def document_names(root, revision):
    if revision:
        listing = git(root, "ls-tree", "-r", "--name-only", "-z", revision, "--", PAPER.as_posix())
        if listing.returncode:
            raise ValueError(f"Cannot enumerate Paper 1 at {revision}")
        return [Path(path).relative_to(PAPER).as_posix() for path in listing.stdout.split("\0") if path]
    base = worktree_input(root, PAPER)
    candidates = list(base.glob("*.md"))
    for folder, pattern in (("variants", "tier*.md"), ("supplements", "**/*.md")):
        candidates.extend(worktree_input(root, PAPER / folder).glob(pattern))
    return [path.relative_to(base).as_posix() for path in candidates]


def table_ids_at(root, revision):
    tables = set()
    for name in document_names(root, revision):
        if name == MANUSCRIPT or build_fill_index.is_supplement(name):
            lines = visible(read_blob(root, revision, PAPER / name)).splitlines()
            tables.update(ident for _, kind, ident in captions(lines) if kind == "table")
    return tables


def upcoming_tables(root, pr_numbers):
    pending = {}
    for number in pr_numbers:
        ref = resolve_commit(root, f"refs/pull/{number}/head")
        base = git(root, "merge-base", ref, "refs/remotes/origin/main")
        if base.returncode:
            raise ValueError(f"Cannot find PR #{number}'s merge base with fetched origin/main")
        for ident in table_ids_at(root, ref) - table_ids_at(root, base.stdout.strip()):
            pending.setdefault(ident, f"PR #{number}")
    return pending


def collect(root, revision, redact_numbers, pin, ruling_text, pr_numbers=()):
    def read(path):
        if revision:
            return read_blob(root, revision, path)
        return worktree_input(root, path).read_text(encoding="utf-8")

    documents = {name: read(PAPER / name)
                 for name in build_fill_index.input_names(document_names(root, revision))}
    manuscript = {name: value for name, value in documents.items()
                  if name == MANUSCRIPT or build_fill_index.is_supplement(name)}
    checked = read(PAPER / INDEX)
    findings = []
    generated = None
    if revision and read_blob(root, revision, GENERATOR, binary=True) != Path(build_fill_index.__file__).read_bytes():
        findings.append(Finding("warning", "fill-generator-revision", INDEX, 1, 1,
                                "Generator differs at the audited revision; checked marker/index IDs and skipped "
                                "the generated-byte comparison"))
    else:
        generated, _ = build_fill_index.render_index(documents, read(build_fill_index.REGISTRY))

    known = {}

    def is_commit(sha):
        if sha not in known:
            known[sha] = git(root, "cat-file", "-t", sha).stdout.strip() == "commit"
        return known[sha]

    return [
        *findings,
        *index_findings(documents, checked, generated),
        *citation_findings({**manuscript, INDEX: checked}, ruling_text.decode("utf-8"), is_commit,
                           later_ruling_lookup(root, pin, ruling_text),
                           prefetch=lambda names: known.update(commit_lookups(root, names))),
        *prose_findings(manuscript, redact_numbers, upcoming_tables(root, pr_numbers)),
        *(table_s10_findings(MANUSCRIPT, documents[MANUSCRIPT]) if MANUSCRIPT in documents else ()),
        *(n1_form_findings(MANUSCRIPT, documents[MANUSCRIPT]) if MANUSCRIPT in documents else ()),
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root (default: this checkout)")
    parser.add_argument("--revision", help="Read committed manuscript files at this ref instead of the worktree")
    parser.add_argument("--refresh-rulings-pin", action="store_true",
                        help="Advance the tracked pin to the fetched audit tip after verifying append-only history")
    parser.add_argument("--pending-table-pr", metavar="NUMBER", action="append", default=[], type=int,
                        help="Recognize table captions at a verified open PR's fetched refs/pull/NUMBER/head")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="JSON to stdout and human summary to stderr")
    output.add_argument("--json-out", type=Path, help="Write JSON to this file and the summary to stdout")
    numbers_mode = parser.add_mutually_exclusive_group()
    numbers_mode.add_argument("--show-numbers", action="store_true", help="Include printed tokens in numeric warnings")
    numbers_mode.add_argument("--redact-numbers", dest="show_numbers", action="store_false",
                              help="Omit printed tokens from numeric warnings (default)")
    parser.set_defaults(show_numbers=False)
    args = parser.parse_args(argv)
    if any(number < 1 for number in args.pending_table_pr):
        parser.error("--pending-table-pr requires positive integers")
    root = args.root.resolve()
    revision = None
    pin = None
    try:
        pin, ruling_text = pinned_rulings(root)
        if args.refresh_rulings_pin:
            tip = resolve_commit(root, RULINGS_REF)
            checked_ruling_update(root, pin, ruling_text, tip)
            worktree_input(root, PIN_FILE).write_text(tip + "\n", encoding="utf-8")
            print(f"Paper 1 ruling pin: {pin} -> {tip}")
            return 0
        if args.revision:
            revision = resolve_commit(root, args.revision)
        findings = collect(root, revision, not args.show_numbers, pin, ruling_text, args.pending_table_pr)
    except (OSError, ValueError) as exc:
        findings = [Finding("error", "input", ".", 1, 1, str(exc))]
    findings.sort(key=lambda f: (f.level != "error", f.file, f.line, f.column, f.code))
    counts = Counter(f.level for f in findings)
    report = {"schema": "paper1-consistency/v1", "revision": revision, "rulings_pin": pin,
              "errors": counts["error"], "warnings": counts["warning"],
              "findings": [asdict(finding) for finding in findings]}
    if args.json or args.json_out:
        result = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.json_out:
            args.json_out.write_text(result, encoding="utf-8")
        else:
            print(result, end="")
    summary = sys.stderr if args.json else sys.stdout
    for finding in findings:
        path = PAPER / finding.file if finding.file != "." else "."
        print(f"{path}:{finding.line}:{finding.column}: {finding.level} [{finding.code}] {finding.message}",
              file=summary)
    print(f"Paper 1 consistency: {counts['error']} error(s), {counts['warning']} warning(s)", file=summary)
    return int(counts["error"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
