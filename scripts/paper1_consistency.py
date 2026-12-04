#!/usr/bin/env python3
"""Check Paper 1's Markdown, bibliography-independent references and FILL index.

The JSON report is written to stdout with --json or to a file with --json-out.
The default human summary goes to stdout (stderr with --json). Cite findings by
file, line and column. Warnings are editorial leads: matching a printed token
does not establish that the quantities or claims mean the same thing.

Only manuscript sources, the index, registry metadata and the pinned ruling
text are read. Links, figure assets, registration files and result sources
are never opened. Historical variants participate in the FILL census only.
Supplement sources are supplement*.md beside paper1.md or Markdown under
supplements/. Editorial notes and the references section cannot support a
printed-number claim.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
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
# The editorial survey's immutable line-number source on the audit branch.
RULINGS_PIN = "492c636b37b1effdae48ef7d8e7419be06fa3a6a"

HEADING = re.compile(r"^[ ]{0,3}(#{1,6})\s+(.+)")
SECTION_ID = r"(?:[A-Z]\.?\d+|\d+)(?:\.\d+)*[a-z]?"
OBJECT_ID = r"[A-Z]?\d+[a-z]?"
OBJECT = rf"(?:{SECTION_ID}|{OBJECT_ID})"
CAPTION = re.compile(
    rf"^\s*(?:!\[|\*{{1,2}}|_{{1,2}}|#{{1,6}}\s+)?"
    rf"(Table|Figure)\s+({OBJECT_ID})(?=[.:]|\s+[–—-]|\s*\])"
)
REFERENCE = re.compile(
    rf"(?<!\w)(?P<kind>Tables?|Figures?|Sections?|§{{1,2}})\s*"
    rf"(?P<ids>{OBJECT}(?:(?:\s*(?:[,–—-]|,?\s+(?:and|or|to|through))\s*)"
    rf"{OBJECT})*)(?![\w.-]*\w)", re.I,
)
APPENDIX = re.compile(r"\bAppendix\s+([A-Z](?:\.\d+)*)\b")
EXTERNAL_SECTION = re.compile(
    r"(?:\bRL-\d+[a-z]?(?:\s*\([^)]+\))?|\b(?:registration|replication|analysis plan|"
    r"printed-quantity table|paper-audit|Block \d+)(?:['’]s)?|\b(?!paper1\.md\b)[\w.-]+\.md)"
    rf"\s*[(,:]?\s*(?:§{{1,2}}\s*{SECTION_ID}\s*[,–—-]?\s*(?:and\s+)?)?$", re.I,
)
# Preserve comment citations for provenance, while omitting comments and FILL
# instructions from visible-prose checks.
COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
FENCE = re.compile(r"^[ ]{0,3}(?P<fence>\x60{3,}|~{3,}).*?\n.*?^[ ]{0,3}(?P=fence)[ \t]*$", re.M | re.S)
LINK_DEST = re.compile(r"(?<=\])\([^()\n]*\)|https?://[^\s<>)]+")
FILENAME = re.compile(r"(?<![\w/])[.\w/-]+\.(?:md|json|jsonl|py|svg|tsv|csv|txt|toml|yaml|yml)\b", re.I)
BRACKET_CITATION = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]")
CITATION = re.compile(r"\bRL-(\d+[a-z]?)(?!\w)|\bRLD:(\d+)(?:\s*[-–—]\s*(?:L)?(\d+))?", re.I)
RULING_HEADING = re.compile(r"^#{1,6}\s+(?:\*{1,2})?RL-(\d+[a-z]?)\b", re.M | re.I)
RULING_LINK = re.compile(
    r"RESEARCH-LEAD-DECISIONS\.md#L(\d+)(?:-L(\d+))?", re.I,
)
HEX = r"[0-9a-f]{7,40}"
COMMIT_CITATION = re.compile(
    rf"(?:\b(?:commit(?:\s+sha)?|revision)\s*[\s:\x60]*|"
    rf"github\.com/mpmdw/JouleWise/(?:blob|tree|commit)/)(?P<explicit>{HEX})(?![0-9a-z])"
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


def visible(text):
    for pattern in (COMMENT, FENCE, build_fill_index.PAT):
        text = pattern.sub(lambda match: blank(match[0]), text)
    return text


def headings(lines):
    for i, line in enumerate(lines):
        if match := HEADING.match(line):
            yield i, len(match[1]), match[2].strip("# ").strip()


def section_id(title):
    if match := re.match(rf"(?:Appendix\s+)?({SECTION_ID}|[A-Z])(?:[.:]\s*|\s+|$)", title):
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
        kind = "section" if match["kind"].startswith("§") else match["kind"].lower().rstrip("s")
        if not include_external and kind == "section" and EXTERNAL_SECTION.search(line[:match.start()]):
            continue
        tail = line[match.end():]
        if not include_external and kind == "section" and re.match(r"\s+of\s+(?:the (?!paper\b)|[A-Z])", tail):
            continue
        ids = list(re.finditer(OBJECT, match["ids"], re.I))
        for i, token in enumerate(ids):
            ident = token[0]
            if kind != "section" and not re.fullmatch(OBJECT_ID, ident, re.I):
                break
            column = match.start("ids") + token.start() + 1
            if i and not (match["kind"].lower().endswith("s") or match["kind"] == "§§"):
                separator = match["ids"][ids[i - 1].end():token.start()].strip()
                if separator == ",":
                    break
            if kind == "section" and re.match(r"[-–—][A-Z]\d", line[column + len(ident) - 1:]):
                # Registration provision identifiers such as §17-R3.
                continue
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
    for pattern in (LINK_DEST, FILENAME, BRACKET_CITATION, MODEL, CITATION):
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
        for match in re.finditer(r"\{\{FILL:", masked):
            findings.append(Finding("error", "fill-malformed", name, masked.count("\n", 0, match.start()) + 1,
                                    match.start() - masked.rfind("\n", 0, match.start()),
                                    "FILL marker requires an id, a separator, and a closing brace pair"))
    for fid, locations in actual.items():
        if fid not in rows:
            name, line = locations[0]
            findings.append(Finding("error", "fill-missing", name, line, 1, f"{fid} is absent from {INDEX}"))
    for fid, lines in rows.items():
        if fid not in actual:
            findings.append(Finding("error", "fill-orphan", INDEX, lines[0], 1, f"{fid} has no manuscript marker"))
        for line in lines[1:]:
            findings.append(Finding("error", "fill-duplicate", INDEX, line, 1, f"{fid} has multiple index rows"))
    if checked != generated and not findings:
        differing = next((i for i, (left, right) in enumerate(
            zip(checked.splitlines(), generated.splitlines()), 1) if left != right),
            min(len(checked.splitlines()), len(generated.splitlines())) + 1)
        findings.append(Finding("error", "fill-stale", INDEX, differing, 1,
                                "Checked-in index differs from build_fill_index.py output"))
    return findings


def citation_findings(documents, ruling_text, is_commit):
    rulings = {m[1].lower() for m in RULING_HEADING.finditer(ruling_text)}
    ruling_lines = len(ruling_text.splitlines())
    for name, text in documents.items():
        for i, line in enumerate(FENCE.sub(lambda m: blank(m[0]), text).splitlines(), 1):
            for match in CITATION.finditer(line):
                if match[1] and match[1].lower() not in rulings:
                    yield Finding("error", "ruling-id", name, i, match.start() + 1, f"Unknown RL-{match[1]}")
            for pattern, groups in ((CITATION, (2, 3)), (RULING_LINK, (1, 2))):
                for match in pattern.finditer(line):
                    if match[groups[0]]:
                        lo = int(match[groups[0]])
                        hi = int(match[groups[1]] or lo)
                        if not 1 <= lo <= hi <= ruling_lines:
                            yield Finding("error", "ruling-line", name, i, match.start() + 1,
                                          f"Ruling line span {lo}–{hi} is outside the pinned text")
            for sha, start, _ in commits(line):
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


def prose_findings(documents, redact_numbers=False):
    sources = {name: visible(text).splitlines() for name, text in documents.items()}
    targets = defaultdict(list)
    summaries = set()
    excluded = set()
    for name, lines in sources.items():
        for start, stop, title in sections(lines):
            if name == MANUSCRIPT and re.match(
                    r"^(?:(?:\d+\.?\s+)?(?:abstract|introduction|conclusions?))(?:$|[ :–—])", title, re.I):
                summaries.update((name, i) for i in range(start + 1, stop))
            if re.match(r"^(?:references|bibliography)\b|^Appendix\b.*\bsynthetic examples\b", title, re.I):
                excluded.update((name, i) for i in range(start + 1, stop))
            if ident := section_id(title):
                targets["section", ident].append((name, start, range(start + 1, stop)))
        assigned = set()
        for i, line in enumerate(lines):
            if match := CAPTION.match(line):
                kind, ident = match[1].lower(), object_id(match[2])
                rows = table_lines(lines, i, assigned) if kind == "table" else range(0)
                if rows:
                    assigned.add(rows.start)
                targets[kind, ident].append((name, i, rows))

    numeric = {}
    body = set()
    body_models = set()
    for name, lines in sources.items():
        for i, (line, quantities) in enumerate(zip(lines, numeric_rows(lines))):
            cleaned = LINK_DEST.sub(lambda m: blank(m[0]), line)
            if (name, i) not in excluded:
                for kind, ident, column, start, _ in references(cleaned):
                    if kind == "section" and APPENDIX.match(cleaned, start) and HEADING.match(line):
                        continue
                    if (kind, ident) not in targets:
                        yield Finding("error", "unresolved-reference", name, i + 1, column,
                                      f"{kind.capitalize()} {ident} has no manuscript target")
                for match in OVERCLAIM.finditer(cleaned):
                    yield Finding("warning", "overclaim", name, i + 1, match.start() + 1,
                                  f"Review the wording {match[0]!r}")
                if not HEADING.match(line):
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
                     if kind in {"table", "section"} for location in targets[kind, ident]]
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


def git(root, *args):
    return subprocess.run(["git", "--no-replace-objects", *args], cwd=root, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)


def resolve_commit(root, revision):
    result = git(root, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}")
    if result.returncode:
        raise ValueError(f"Cannot resolve Git commit {revision}")
    return result.stdout.strip()


def collect(root, revision, redact_numbers):
    if revision:
        listing = git(root, "ls-tree", "-r", "--name-only", "-z", revision, "--", PAPER.as_posix())
        if listing.returncode:
            raise ValueError(f"Cannot enumerate Paper 1 at {revision}")
        names = [Path(path).relative_to(PAPER).as_posix() for path in listing.stdout.split("\0") if path]
    else:
        names = [(path.relative_to(root / PAPER)).as_posix() for path in (root / PAPER).rglob("*.md")]

    def read(path):
        if revision:
            result = git(root, "cat-file", "blob", f"{revision}:{path.as_posix()}")
            if result.returncode:
                raise ValueError(f"Cannot read {path} at {revision}")
            return result.stdout
        file = root / path
        if file.resolve() != root / path:
            raise ValueError(f"Refusing symbolic-link input {path}")
        return file.read_text(encoding="utf-8")

    documents = {name: read(PAPER / name) for name in build_fill_index.input_names(names)}
    manuscript = {name: value for name, value in documents.items()
                  if name == MANUSCRIPT or build_fill_index.is_supplement(name)}
    checked = read(PAPER / INDEX)
    generated, _ = build_fill_index.render_index(documents, read(build_fill_index.REGISTRY))
    ruling = git(root, "cat-file", "blob", f"{RULINGS_PIN}:{RULINGS}")
    if ruling.returncode:
        raise ValueError(f"Cannot read the pinned rulings at {RULINGS_PIN}; fetch origin/audit/2026-11-10-fable")

    cache = {}

    def is_commit(sha):
        if sha not in cache:
            cache[sha] = git(root, "cat-file", "-t", sha).stdout.strip() == "commit"
        return cache[sha]

    return [
        *index_findings(documents, checked, generated),
        *citation_findings({**manuscript, INDEX: checked}, ruling.stdout, is_commit),
        *prose_findings(manuscript, redact_numbers),
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root (default: this checkout)")
    parser.add_argument("--revision", help="Read committed manuscript files at this ref instead of the worktree")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="JSON to stdout and human summary to stderr")
    output.add_argument("--json-out", type=Path, help="Write JSON to this file and the summary to stdout")
    parser.add_argument("--redact-numbers", action="store_true", help="Omit the matched token from numerical warnings")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    revision = None
    try:
        if args.revision:
            revision = resolve_commit(root, args.revision)
        findings = collect(root, revision, args.redact_numbers)
    except (OSError, ValueError) as exc:
        findings = [Finding("error", "input", ".", 1, 1, str(exc))]
    findings.sort(key=lambda f: (f.level != "error", f.file, f.line, f.column, f.code))
    counts = Counter(f.level for f in findings)
    report = {"schema": "paper1-consistency/v1", "revision": revision, "rulings_pin": RULINGS_PIN,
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
