#!/usr/bin/env python3
"""Trace the numbers in the Paper 1 short manuscript.

Use --sources once per TSV. Blank context marks a source-only copy operand.
A derived row uses "expression; N dp MODE", where MODE is nearest, up or
down. Expressions have binary + - * /, unary + -, parentheses, copy/count
row IDs, powers of ten, abs(x), min(x, y, ...) and max(x, y, ...).
For a count enumerated in the manuscript, use "enumerated: ITEM; ITEM; ..."
with blank source fields. SVG sources use locator "text" and a whole label.

Use the bare COPY or PICK key in the marker ledger, one row per key.
List PICK alternatives in paper order in possible values (separated by |)
and in rule (as "1 if CONDITION; 2 if CONDITION; ..."). Source and rule
may reference other marker keys as auxiliary inputs.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from html import unescape
import json
from pathlib import Path
import re
import stat
import subprocess
import unicodedata
from xml.etree import ElementTree
from typing import Iterator


PAPER_DIR = Path("docs/paper/paper1")
SOURCE_COLUMNS = (
    "id", "printed", "context", "kind", "source_file", "source_locator",
    "source_excerpt", "derivation",
)
MARKER_COLUMNS = (
    "marker", "what", "source",
    "possible values", "rule",
)
ROW_ID = r"[A-Za-z][A-Za-z0-9]*-[0-9]{3}"  # Section 6 IDs use three digits after the seat.
UNSOURCED = {"name", "structural"}
# Amendment 1 §8 supplies the cardinal and fractional word inventory.
WORDS = {
    word: n for n, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve "
        "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}
WORDS.update(zip("thirty forty fifty sixty seventy eighty ninety".split(), range(30, 100, 10)))
WORDS.update(hundred=100, thousand=1000, half=Fraction(1, 2), third=Fraction(1, 3),
             quarter=Fraction(1, 4), twice=2, thrice=3, double=2, triple=3, dozen=12)
WORD_FORMS = {
    **WORDS, "halves": WORDS["half"], "thirds": WORDS["third"],
    "quarters": WORDS["quarter"], "doubles": 2, "triples": 3, "dozens": 12,
}
# Thousands grouping has a short leading group and then groups of three.
INTEGER = r"(?:[0-9]{1,3}(?:[,\u00a0\u202f\u2009][0-9]{3})+|[0-9]+)"
DECIMAL = rf"(?:{INTEGER}(?:\.[0-9]+)?|\.[0-9]+)"
SUPERSCRIPT = r"[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+"
EXPONENT = r"[+\-−]?[0-9]+"
CARET_EXPONENT = rf"\^(?:{EXPONENT}|\{{{EXPONENT}\}})"
POWER = rf"[ \t]*(?:×|\\times)[ \t]*10(?:{SUPERSCRIPT}|{CARET_EXPONENT})"
TEN_POWER = rf"10(?:{SUPERSCRIPT}|{CARET_EXPONENT})"
UNSIGNED = (rf"(?:{DECIMAL}{POWER}|{TEN_POWER}|{INTEGER}{SUPERSCRIPT}|"
            rf"(?:{INTEGER}(?:\.[0-9]+)*|\.[0-9]+)(?:[eE]{EXPONENT})?)")
SIGN = r"(?:(?<![\w.])[+\-]|−)?"
WORD_PATTERN = "|".join(word for word in WORD_FORMS if word != "one")
FOLD = r"[^\W\d_]+[-‑]?fold"
NUMBER = re.compile(
    rf"\b(?:[A-Z]\.?[0-9]+(?:\.[0-9]+)*|[0-9]+[A-Z]+[0-9]+)\b|{SIGN}{UNSIGNED}"
    rf"|{SUPERSCRIPT}|[₊₋]?[₀₁₂₃₄₅₆₇₈₉]+"
    rf"|(?<![^\W_])(?i:{FOLD}|{WORD_PATTERN})(?![^\W_])"
)
OPTIONAL_ONE = re.compile(r"(?<![^\W_])(?i:one)(?![^\W_])")
ORDINAL = re.compile(
    r"\b(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|"
    r"eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|"
    r"eighteenth|nineteenth|twentieth|thirtieth|fortieth|fiftieth|sixtieth|"
    r"seventieth|eightieth|ninetieth|hundredth|thousandth)\b", re.IGNORECASE,
)
ORDINAL_SUFFIX = re.compile(r"(?:st|nd|rd|th)\b")
AMBIGUOUS_MINUS = re.compile(r"(?<![^\s(\[=<>$])[‐‑‒–—―﹣－](?=\d|\.\d)")
# Section 6 uses 20 characters to give a source excerpt identifying context.
MIN_EXCERPT_LENGTH = 20
# The meter model ends in C, which would otherwise be read as a unit.
NAME_UNIT_EXCEPTIONS = {"KM003C"}
PREFIXES = "Y Z E P T G M k h da d c m µ μ u n p f a z y R Q r q Ki Mi Gi Ti".split()
BASE_UNITS = "J W s Hz V A C K F H Pa N Ω S Wb T lm lx eV g m b B".split()
UNIT_SYMBOLS = set(BASE_UNITS)
UNIT_SYMBOLS.update(prefix + unit for prefix in PREFIXES for unit in BASE_UNITS)
UNIT_SYMBOLS.update(("Wh", "mWh", "kWh", "Ah", "mAh", "min", "hr", "rpm", "dB", "bps", "°C", "°F"))
UNIT_WORDS = re.compile(
    r"(?:bytes?|bits?|watts?|joules?|(?:nano|micro|milli)?seconds?|minutes?|"
    r"hours?|(?:kilo|mega|giga|tera)?hertz|amperes?|amps?|volts?|percentage[ \t]+points?|"
    r"percent(?:age)?|degrees?|"
    r"tokens?|times|per[ \t]+cent)", re.IGNORECASE,
)
UNIT_WORD = re.compile(r"°?[a-zA-ZµμΩ]+")
UNIT_ALIASES = {
    "second": "s", "seconds": "s", "millisecond": "ms", "milliseconds": "ms",
    "microsecond": "µs", "microseconds": "µs", "μs": "µs", "us": "µs",
    "nanosecond": "ns", "nanoseconds": "ns",
    "joule": "J", "joules": "J", "watt": "W", "watts": "W",
    "percent": "%", "percentage": "%", "per cent": "%",
    "percentage point": "pp", "percentage points": "pp",
    "token": "token", "tokens": "token", "tok": "token",
    "byte": "B", "bytes": "B", "bit": "b", "bits": "b",
    "x": "×", "times": "×",
}
UNIT_TAIL = re.compile(r"(?:[ \t\u00a0\u202f\u2009*_~`$}{]|\\(?:[),;! ]|mathrm\{|text\{))*")
TIMES = re.compile(r"(?:×|\\times\b)")
INFIX_OPERAND = re.compile(r"[ \t]*(?:\(|[+\-−]?\d|\.\d)")
RANGE_UNIT_TAIL = re.compile(r"[ \t\u00a0\u202f\u2009*_~`]*\][ \t]*")
# The named entities for numerals/fractions are handled by html.unescape below.
ENTITY = re.compile(r"&(?:\#[0-9]+|\#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
PIPE = re.compile(r"(?<!\\)\|")
TABLE_DIVIDER = re.compile(r"[ \t]*:?-+:?[ \t]*")
TABLE_UNIT = re.compile(r"\(([^()]+)\)[ \t*_]*$")
NUMERIC_CELL_TAIL = re.compile(r"[ \t\0*_~`.,;:\[\]()<>≤≥=±−–—+/%-]*")
RANGE = re.compile(r"[ \t*_~\x60]*(?:\bto\b|[–—−-]|±|\+/-)[ \t*_~\x60]*")
# CommonMark allows three spaces before a fence of at least three marks.
FENCE = r"^ {0,3}(?:>[ \t]*|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+)*(\x60{3,}|~{3,})[^\r\n]*"
BLOCK_OR_CODE = re.compile(rf"{FENCE}|<!--|(?<!\x60)\x60+(?!\x60)", re.MULTILINE)
BLOCK_BOUNDARY = re.compile(rf"{FENCE}|^[ \t]*\r?$", re.MULTILINE)
FILL = re.compile(r"\{\{[ \t]*FILL\b(?:(?!\{\{|\}\})[\s\S])*(?:\}\}|(?=\{\{|$))")
URL_OR_IMAGE_PATH = re.compile(
    r"""(?:[a-z][a-z0-9+.-]*://|mailto:|www\.)[^\s<>{}\x60\]]+"""
    r"""|(?<![\w./])(?:[\w.\-]+/)*[\w.\-]+\.(?:svg|png|jpe?g|gif|webp|pdf)\b""",
    re.IGNORECASE,
)
LINK_DESTINATION = re.compile(
    r"""[ \t]*(?:<[^<>\r\n]*>|(?:\\.|[^ \t\r\n])*)"""
    r"""(?:[ \t]+(?:"[^"]*"|'[^']*'|\([^()]*\)))?[ \t]*"""
)
MARKER = re.compile(r"\{\{[ \t]*(COPY|PICK|OR|END)\b([^\r\n]*?)(?:\}\}|(?=\r?$))", re.MULTILINE)
COPY_BODY = re.compile(r":[ \t]*([^|}]+?)[ \t]*\\?\|[ \t]*(\S.*)")
PICK_BODY = re.compile(r":[ \t]*([^|}]+)")
PICK_CONDITION = re.compile(r"(?:^|;)[ \t]*([0-9]+)[ \t]+if[ \t]+")
# CommonMark headings have up to three leading spaces and six ATX levels.
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
CAPTION = re.compile(r"^(?:[*_:]+[ \t]*)?Table[ \t]+[A-Za-z]*[0-9]+(?=[.:*_:–—]|[ \t]+[–—-])")
NAME_PART = r"[^\W_]+(?:[-.,‑][^\W_]+)*[†‡]?"
NAME = re.compile(rf"{NAME_PART}(?:[ \t]+{NAME_PART})*")
SECTION_LABEL = r"(?:[A-Z]\.?)?[0-9]+(?:\.[0-9]+)*[a-z]?"
REFERENCE_PREFIX = re.compile(
    rf"(?:\b(?:Sections?|Secs?\.?|Figures?|Figs?\.?|Tables?|Tabs?\.?|"
    rf"Appendix|Appendices|Appx?\.?|Equations?|Eqs?\.?|Study|Studies|Replications?|steps?)\b\.?[ \t]+|§+[ \t]*)"
    rf"(?:{SECTION_LABEL}(?:[ \t]*(?:,|[–—-])[ \t]*|[ \t]+(?:and|or|to)[ \t]+"
    rf"|,[ \t]+(?:and|or)[ \t]+))*[*_\x60]*(?:[A-Z](?=$))?$", re.IGNORECASE,
)
FIGURE_PREFIX = re.compile(r"\b(?:Figure|Fig\.?)\s+[*_`]*$")
BRACKET_CITATION = re.compile(r"\[[ \t]*[0-9]+(?:[ \t]*[,;–—-][ \t]*[0-9]+)*[ \t]*\]")
FOOTNOTE = re.compile(r"\[\^[A-Za-z0-9_.-]+\]")
# Amendment 1 specifies a four-digit year, with no historical date interval.
YEAR = r"[0-9]{4}"
CITATION_YEAR = re.compile(
    rf"(?:[\[(][ \t]*|,[ \t]+following[ \t]+)"
    rf"[A-Z][^\W\d_]*(?:[-’'][^\W\d_]+)*"
    rf"(?:(?:[ \t]+(?:and[ \t]+)?|[ \t]*[,&][ \t]*)[A-Z][^\W\d_]+"
    rf"|[ \t]+et al\.)*,?[ \t]+(?P<year>{YEAR})[a-z]?(?=[,; \t]*[\])])"
)
# CommonMark ordered-list markers have one to nine digits and at most three leading spaces.
LIST_MARKER = re.compile(r"^ {0,3}(?:>[ \t]*)*([0-9]{1,9})[.)](?=[ \t]|$)")
INLINE_LIST = re.compile(r"(?:^[ \t]*|[:;][ \t]*(?:and[ \t]+)?)\(([0-9]+)\)(?=[ \t]+[^\W\d_])")
INLINE_INDEX = re.compile(r"(?:^|[ \t])\(([0-9]+)\)(?=[ \t]+[^\W\d_])")
LETTER_LABEL = re.compile(r"\b[A-Z]\b")
MEASURED_COUNT = re.compile(r"\b(?:sessions?|runs?|models?|tokens?|records?)\b", re.IGNORECASE)
ENUMERATED = "enumerated:"
SVG_NS = "{http://www.w3.org/2000/svg}"
HEADING_NUMBER = re.compile(rf"^[ \t]*(?:#+[ \t]+)?\**({SECTION_LABEL})(?=[ \t.:)]|$)")
DECIMAL_PRINT = re.compile(rf"[+\-−]?{DECIMAL}(?:(?:[eE]{EXPONENT})|{POWER})?")
LITERAL = r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
EXPR_TOKEN = re.compile(rf"{ROW_ID}\b|abs\b|min\b|max\b|{LITERAL}|[()+*/, \t-]")
ROUNDING = re.compile(r"(.+?)(?:[ \t]*[;,][ \t]*|[ \t]+)([0-9]+)[ \t]*dp[ \t]+(nearest|up|down)")
SIGN_NORMALIZATION = str.maketrans("−", "-")
DECIMAL_NORMALIZATION = str.maketrans("−", "-", ",\u00a0\u202f\u2009")
SUPERSCRIPT_NORMALIZATION = str.maketrans("⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "+-0123456789")


@dataclass(frozen=True)
class Location:
    file: str
    line: int
    column: int = 1


@dataclass(frozen=True)
class Issue:
    code: str
    location: Location
    message: str


@dataclass(frozen=True)
class Numeral:
    printed: str
    start: int
    end: int
    unit: str | None
    immediate_unit: str | None = None


@dataclass(frozen=True)
class SourceRow:
    location: Location
    id: str
    printed: str
    context: str
    kind: str
    source_file: str
    source_locator: str
    source_excerpt: str
    derivation: str


@dataclass(frozen=True)
class MarkerRow:
    location: Location
    marker: str
    what: str
    source: str
    possible_values: str
    rule: str


@dataclass
class Report:
    revision: str | None = None
    failures: list[Issue] = field(default_factory=list)
    flags: list[Issue] = field(default_factory=list)
    numerals: list[dict] = field(default_factory=list)
    census: list[dict] = field(default_factory=list)
    derivations: list[dict] = field(default_factory=list)
    copy_review: list[dict] = field(default_factory=list)
    enumerations: list[dict] = field(default_factory=list)

    def fail(self, code: str, location: Location, message: str) -> None:
        self.failures.append(Issue(code, location, message))


class Manuscript:
    def __init__(self, path: Path, text: str):
        self.path = str(path)
        self.text = text
        self.line_starts = [0] + [match.end() for match in re.finditer("\n", text)]

    def location(self, offset: int) -> Location:
        line = bisect_right(self.line_starts, offset)
        return Location(self.path, line, offset - self.line_starts[line - 1] + 1)


def read_text(path: Path) -> str:
    # Preserve the exact text, including line endings, for ledger comparisons.
    return path.read_bytes().decode("utf-8")


def occurrences(text: str, fragment: str) -> Iterator[int]:
    start = text.find(fragment)
    while start != -1:
        yield start
        start = text.find(fragment, start + 1)


def blank(text: str) -> str:
    # NUL prevents lexing across a masked span and preserves every offset.
    return re.sub(r"[^\r\n]", "\0", text)


def mask_blocks(text: str, paper: Manuscript | None = None, report: Report | None = None) -> str:
    parts = []
    offset = 0
    while match := BLOCK_OR_CODE.search(text, offset):
        start = match.start()
        parts.append(text[offset:start])
        if fence := match[1]:
            close = re.compile(
                rf"^ {{0,3}}(?:>[ \t]*)*{fence[0]}{{{len(fence)},}}[ \t]*\r?$",
                re.MULTILINE,
            ).search(text, match.end())
            offset = close.end() if close else len(text)
            if paper:
                report.fail("fenced_code", paper.location(start), "Fenced code is forbidden")
        elif match[0] == "<!--":
            # An escaped '<' renders literally. Count backslashes for Markdown escape parity.
            before = text[:start]
            if (len(before) - len(before.rstrip("\\"))) % 2:
                offset = match.end()
                parts.append(match[0])
                continue
            if text.startswith(("<!-->", "<!--->"), start):
                offset = start + (len("<!--->") if text.startswith("<!--->", start) else len("<!-->"))
                parts.append(blank(text[start:offset]))
                continue
            close = text.find("-->", match.end())
            if close == -1 and paper:
                report.fail("comment_unclosed", paper.location(start), "Unclosed HTML comment")
                offset = match.end()
                parts.append(match[0])
                continue
            offset = close + 3 if close != -1 else len(text)
        else:
            boundary = BLOCK_BOUNDARY.search(text, match.end())
            end = boundary.start() if boundary else len(text)
            closing_run = re.compile(rf"(?<!\x60){match[0]}(?!\x60)")
            close = closing_run.search(text, match.end(), end)
            offset = close.end() if close else match.end()
            parts.append(text[start:offset])
            continue
        parts.append(blank(text[start:offset]))
    parts.append(text[offset:])
    return "".join(parts)


def mask_destinations(text: str) -> str:
    # Caption/label text stays visible. Parentheses in destination paths balance.
    parts = []
    offset = 0
    while (start := text.find("](", offset)) != -1:
        start += 2
        parts.append(text[offset:start])
        depth = 1
        end = start
        while end < len(text) and text[end] not in "\r\n\0":
            char = text[end]
            if char == "\\" and end + 1 < len(text):
                end += 2
                continue
            if char == "(":
                depth += 1
            if char == ")":
                depth -= 1
                if depth == 0:
                    break
            end += 1
        destination = text[start:end]
        valid = depth == 0 and LINK_DESTINATION.fullmatch(destination)
        parts.append(blank(destination) if valid else destination)
        offset = end
    parts.append(text[offset:])
    return URL_OR_IMAGE_PATH.sub(lambda match: blank(match[0]), "".join(parts))


def unit_after(text: str, end: int) -> str | None:
    lead = UNIT_TAIL.match(text, end)
    tail = text[lead.end():]
    separated = any(char.isspace() for char in lead[0])
    if tail.startswith(("°C", "°F")):
        return tail[:2]
    if tail.startswith(("%", "‰", "°")):
        return tail[0]
    if (times := TIMES.match(tail)) and not INFIX_OPERAND.match(tail, times.end()):
        return "×"
    word_tail = tail if separated else tail.lstrip("-‐‑")
    symbol = UNIT_WORD.match(word_tail)
    if symbol and (symbol[0] in UNIT_SYMBOLS or symbol[0] in {"x", "pp", "tok"}):
        if symbol[0] != "B" or separated:
            # Keep common slash rates distinct from their numerator units.
            rate = re.match(r"/([A-Za-zµμΩ]+)", word_tail[symbol.end():])
            if rate and rate[1] in UNIT_SYMBOLS:
                return f"{symbol[0]}/{rate[1]}"
            return symbol[0]
    word = UNIT_WORDS.match(word_tail)
    if word and (word.end() == len(word_tail) or not word_tail[word.end()].isalnum()):
        if word[0].lower() not in {"bit", "bits"} or word_tail == tail:
            return word[0]
    return None


def comparable_unit(unit: str) -> str:
    # SI symbols are case-sensitive. Only the listed word spellings fold.
    spelling = " ".join(unit.lower().split())
    return UNIT_ALIASES.get(unit, UNIT_ALIASES.get(spelling, unit))


def copy_token(printed: str) -> str:
    printed = printed.translate(SIGN_NORMALIZATION)
    if re.fullmatch(rf"[+-]?{DECIMAL}{POWER}", printed):
        base, exponent = re.split(r"[ \t]*(?:×|\\times)[ \t]*10", printed, maxsplit=1)
        return f"{base}×10^{exponent.translate(SUPERSCRIPT_NORMALIZATION).strip('^{}')}"
    if power := re.fullmatch(rf"([+-]?10)({SUPERSCRIPT}|{CARET_EXPONENT})", printed):
        exponent = power[2].translate(SUPERSCRIPT_NORMALIZATION).strip("^{}")
        return f"{power[1]}^{exponent}"
    if re.fullmatch(rf"(?:{FOLD}|{'|'.join(WORD_FORMS)})", printed, re.IGNORECASE):
        return printed.lower()
    return printed


def pipe_cells(line: str) -> list[tuple[int, int]]:
    pipes = list(PIPE.finditer(line))
    if not pipes:
        return []
    starts = [0] + [pipe.end() for pipe in pipes]
    ends = [pipe.start() for pipe in pipes] + [len(line)]
    spans = list(zip(starts, ends))
    if not line[:ends[0]].strip():
        spans.pop(0)
    if spans and not line[starts[-1]:].strip():
        spans.pop()
    return spans


def table_cell_units(text: str) -> Iterator[tuple[int, int, str]]:
    """Find numeric cells whose column header supplies an explicit unit."""
    header = []
    units = []
    offset = 0
    for line in text.splitlines(keepends=True):
        line_text = line.rstrip("\r\n")
        spans = pipe_cells(line_text)
        cells = [line_text[start:end] for start, end in spans]
        if not spans:
            units = []
        elif header and len(cells) == len(header) and all(TABLE_DIVIDER.fullmatch(cell) for cell in cells):
            units = []
            for cell in header:
                match = TABLE_UNIT.search(cell)
                units.append(unit_after(match[1], 0) if match else None)
        elif len(cells) == len(units):
            for (start, end), cell, unit in zip(spans, cells, units):
                if unit and NUMERIC_CELL_TAIL.fullmatch(NUMBER.sub("", cell)):
                    yield offset + start, offset + end, unit
        else:
            units = []
        header = cells
        offset += len(line)


def find_numerals(text: str, *, units: bool = False) -> list[Numeral]:
    numerals = []
    for match in NUMBER.finditer(text):
        immediate = unit_after(text, match.end()) if units else None
        unit = immediate
        if units and unit is None:
            if TIMES.match(text, UNIT_TAIL.match(text, match.end()).end()):
                unit = "×"
            elif bracket := RANGE_UNIT_TAIL.match(text, match.end()):
                unit = unit_after(text, bracket.end())
        numerals.append(Numeral(match[0], match.start(), match.end(), unit, immediate))
    if units:
        numerals_in_table = iter(table_cell_units(text))
        cell = next(numerals_in_table, None)
        for i, number in enumerate(numerals):
            while cell and number.start >= cell[1]:
                cell = next(numerals_in_table, None)
            if cell and cell[0] <= number.start and number.unit is None:
                numerals[i] = replace(number, unit=cell[2])
        for i in range(len(numerals) - 2, -1, -1):
            left, right = numerals[i:i + 2]
            if left.unit is None and right.unit and RANGE.fullmatch(text[left.end:right.start]):
                numerals[i] = replace(left, unit=right.unit)
            # A comma only joins endpoints inside a bracketed interval.
            if (left.unit is None and right.unit and re.fullmatch(r",[ \t]+", text[left.end:right.start])
                    and text[:left.start].rstrip().endswith("[")
                    and RANGE_UNIT_TAIL.match(text, right.end)):
                numerals[i] = replace(left, unit=right.unit)
    return numerals


def load_rows(path: Path, columns: tuple[str, ...], row_type, report: Report) -> list:
    rows = []
    location = Location(str(path), 1)
    try:
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
            if tuple(next(reader, ())) != columns:
                report.fail("ledger_header", location, "Unexpected TSV header")
                return rows
            while True:
                location = Location(str(path), reader.line_num + 1)
                fields = next(reader, None)
                if fields is None:
                    break
                if len(fields) != len(columns):
                    report.fail("ledger_fields", location, f"Expected {len(columns)} TSV fields")
                else:
                    rows.append(row_type(location, *fields))
    except (OSError, UnicodeError, csv.Error) as exc:
        report.fail("ledger_read", location, str(exc))
    return rows


def marker_entries(paths: list[Path], report: Report) -> dict[str, MarkerRow]:
    entries = {}
    for path in paths:
        for row in load_rows(path, MARKER_COLUMNS, MarkerRow, report):
            key = row.marker.strip()
            if not key or any(char in key for char in "|}") or not all(
                value.strip() for value in (row.what, row.source, row.possible_values)
            ):
                report.fail("marker_entry", row.location, "Marker key, description, source and possible values required")
            elif key in entries:
                report.fail("marker_entry", row.location, f"Duplicate marker key {key}")
            else:
                entries[key] = row
    return entries


@dataclass
class Pick:
    key: str
    location: Location
    alternatives: int = 1


def pick_conditions(rule: str, alternatives: int) -> list[str]:
    matches = list(PICK_CONDITION.finditer(rule))
    if [match[1] for match in matches] != [str(i) for i in range(1, alternatives + 1)]:
        return []
    ends = [match.start() for match in matches[1:]] + [len(rule)]
    conditions = [rule[match.end():end].strip() for match, end in zip(matches, ends)]
    conditions[-1] = re.split(r";[ \t]*exactly one\b", conditions[-1], maxsplit=1)[0].strip()
    return conditions


def marker_dependencies(entries: dict[str, MarkerRow], used: set[str]) -> set[str]:
    unused = entries.keys() - used
    pending = list(used & entries.keys())
    while pending:
        row = entries[pending.pop()]
        inputs = row.source + "\n" + row.rule
        for key in sorted(unused):
            if re.search(rf"(?<![\w-]){re.escape(key)}(?![\w\[-])", inputs):
                pending.append(key)
                unused.remove(key)
    return unused


def check_markers(text: str, paper: Manuscript, mode: str, paths: list[Path], report: Report) -> str:
    if mode == "final":
        for match in re.finditer(r"\{\{?[ \t]*(COPY|PICK|OR|END)\b", text, re.IGNORECASE):
            report.fail("marker_in_final", paper.location(match.start()), f"{match[1]} marker remains")
        return MARKER.sub(lambda match: blank(match[0]), text)

    entries = marker_entries(paths, report)
    stack: list[Pick] = []
    copies = set()
    picks = set()
    for match in MARKER.finditer(text):
        location = paper.location(match.start())
        tag, body = match.groups()
        body = body.strip()
        pattern = {"COPY": COPY_BODY, "PICK": PICK_BODY}.get(tag)
        parsed = pattern.fullmatch(body) if pattern else None
        valid_body = bool(parsed and parsed[1].strip()) if pattern else not body
        if not match[0].endswith("}}") or not valid_body:
            report.fail("marker_syntax", location, f"Malformed {tag} marker")
            continue
        if tag == "COPY":
            key = parsed[1].strip()
            if key not in copies and key not in entries:
                report.fail("marker_entry", location, f"COPY {key} needs one marker entry")
            copies.add(key)
        elif tag == "PICK":
            key = parsed[1].strip()
            picks.add(key)
            stack.append(Pick(key, location))
        elif not stack:
            report.fail("marker_syntax", location, f"{tag} outside PICK")
        elif tag == "OR":
            stack[-1].alternatives += 1
        else:
            pick = stack.pop()
            row = entries.get(pick.key)
            if pick.alternatives < 2:
                report.fail("marker_syntax", pick.location, f"PICK {pick.key} needs an OR")
            elif not row:
                report.fail("marker_entry", pick.location, f"PICK {pick.key} needs one marker entry")
            else:
                values = row.possible_values.split("|")
                rules = pick_conditions(row.rule, pick.alternatives)
                if (len(values) != pick.alternatives or not all(value.strip() for value in values)
                        or len(rules) != pick.alternatives or not all(rules) or len(set(rules)) != len(rules)):
                    report.fail("marker_entry", pick.location,
                                f"PICK {pick.key} needs one value and one distinct condition per alternative")
    for pick in stack:
        report.fail("marker_syntax", pick.location, f"PICK {pick.key} needs END")
    for key in sorted(copies & picks):
        report.fail("marker_entry", entries[key].location if key in entries else paper.location(0),
                    f"{key} is both a COPY and a PICK key")
    for key in sorted(marker_dependencies(entries, copies | picks)):
        report.fail("marker_unused", entries[key].location, f"Marker {key} is absent from the paper and its rules")
    return MARKER.sub(lambda match: blank(match[0]), text)


def load_sources(paths: list[Path], report: Report) -> dict[str, SourceRow]:
    rows = {}
    for path in paths:
        for row in load_rows(path, SOURCE_COLUMNS, SourceRow, report):
            if not re.fullmatch(ROW_ID, row.id):
                report.fail("row_id", row.location, f"Invalid row ID {row.id!r}")
            elif row.id in rows:
                report.fail("duplicate_id", row.location, f"Duplicate row ID {row.id}")
            else:
                rows[row.id] = row
    return rows


@dataclass(frozen=True)
class Claim:
    start: int
    numbers: tuple[Numeral, ...]


def structural_offsets(text: str, numerals: list[Numeral]) -> dict[int, str]:
    labels = {}
    line_start = 0
    in_references = False
    previous_ordered = False
    number_iter = iter(numerals)
    number = next(number_iter, None)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        ranges = [match.span() for pattern in (BRACKET_CITATION, FOOTNOTE)
                  for match in pattern.finditer(line)]
        ranges.extend(match.span("year") for match in CITATION_YEAR.finditer(line))
        ranges.extend(match.span(1) for match in INLINE_LIST.finditer(line))
        indices = list(INLINE_INDEX.finditer(line))
        # A sequence starting (1), (2), ... is an inline list even without a colon.
        if len(indices) > 1 and all(match[1] == str(n) for n, match in enumerate(indices, 1)):
            ranges.extend(match.span(1) for match in indices)
        marker = LIST_MARKER.match(line)
        # A non-1 marker cannot interrupt a paragraph in CommonMark.
        ordered = bool(marker and (marker[1] == "1" or i == 0 or not lines[i - 1].strip()
                                   or previous_ordered or HEADING.fullmatch(lines[i - 1])))
        if ordered:
            ranges.append(marker.span(1))
        previous_ordered = ordered
        heading = HEADING.fullmatch(line)
        setext = i + 1 < len(lines) and SETEXT.fullmatch(lines[i + 1]) and line.strip()
        if heading or setext:
            title = heading[2] if heading else line.strip()
            in_references = title.casefold() in {"references", "bibliography"}
            if heading_number := HEADING_NUMBER.match(line):
                ranges.append(heading_number.span(1))
        if in_references and re.match(r"^\s*(?:\[[0-9]+\]|[-*]|[0-9]+[.)])\s", line):
            ranges.extend(match.span() for match in re.finditer(rf"\b{YEAR}\b", line))
        end = line_start + len(line)
        while number and number.start < end:
            start, stop = number.start - line_start, number.end - line_start
            label = re.match(rf"(?:{SECTION_LABEL}|[A-Z])(?!\w|\.[0-9])", line[start:])
            if (label and label.end() >= stop - start and REFERENCE_PREFIX.search(line[:start])
                    and re.fullmatch(rf"(?:{SECTION_LABEL}|[A-Z])", label[0])):
                labels[number.start] = label[0]
            elif any(first <= start and stop <= last for first, last in ranges):
                labels[number.start] = number.printed
            elif (number.printed.isascii() and number.printed.isdecimal()
                  and (suffix := ORDINAL_SUFFIX.match(line, stop))):
                labels[number.start] = number.printed + suffix[0]
            number = next(number_iter, None)
        line_start = end + 1
    return labels


def ordinal_words(text: str) -> Iterator[Numeral]:
    for match in ORDINAL.finditer(text):
        if match[0].lower() == "third":
            before = text[:match.start()].rstrip(" \t")
            after = text[match.end():]
            # "a third", "one-third" and "third of" carry a fractional value.
            if (re.search(r"(?:\b(?:a|one|two)|[-‐‑])$", before, re.IGNORECASE)
                    or re.match(r"[ \t]+of\b", after)):
                continue
        yield Numeral(match[0], match.start(), match.end(), None)


def check_unsupported(text: str, numerals: list[Numeral], paper: Manuscript, report: Report) -> None:
    numbers = iter(numerals)
    number = next(numbers, None)
    for offset, char in enumerate(text):
        if char.isascii() or unicodedata.numeric(char, None) is None:
            continue
        while number and number.end <= offset:
            number = next(numbers, None)
        if not number or number.start > offset:
            report.fail("unsupported_numeral", paper.location(offset), f"Unsupported numeral {char!r}")
    for match in ENTITY.finditer(text):
        if any(unicodedata.numeric(char, None) is not None for char in unescape(match[0])):
            report.fail("unsupported_numeral", paper.location(match.start()),
                        f"Unsupported numeral entity {match[0]!r}")
    for match in AMBIGUOUS_MINUS.finditer(text):
        report.flags.append(Issue("ambiguous_minus", paper.location(match.start()),
                                  f"Review {match[0]!r} before a numeral as a possible minus sign"))


def name_claims(printed: str, visible: str, numerals: list[Numeral]) -> Iterator[Claim]:
    if not NAME.fullmatch(printed) or not any(char.isalpha() for char in printed):
        return
    for part in printed.split():
        # A hyphen can join identifier components (SHA-256, 4-bit). A dot alone
        # between a word and a decimal does not attach the decimal to a name.
        joined = re.sub(r"[-‑]", "", part)
        if (any(char.isdecimal() for char in part)
                and not any((a.isalpha() and b.isdecimal()) or (a.isdecimal() and b.isalpha())
                            for a, b in zip(joined, joined[1:]))
                or any(not any(char.isdecimal() for char in number.printed) for number in find_numerals(part))
                or OPTIONAL_ONE.fullmatch(part)):
            return
    word = r"[^\W_]"
    pattern = re.compile(rf"(?<!{word})(?<!{word}[-.‑])(?<!\d,){re.escape(printed)}(?!{word}|[-.‑]{word}|,\d)")
    starts = [number.start for number in numerals]
    for match in pattern.finditer(visible):
        first = bisect_left(starts, match.start())
        end = bisect_left(starts, match.end(), first)
        if ((first == 0 or numerals[first - 1].end <= match.start())
                and (first == end or numerals[end - 1].end <= match.end())):
            yield Claim(match.start(), tuple(numerals[first:end]))


def cover(paper: Manuscript, visible: str, rows: dict[str, SourceRow], report: Report) -> dict[str, Claim]:
    numerals = find_numerals(visible, units=True)
    check_unsupported(visible, numerals, paper, report)
    ordinal = {number.start: number for number in ordinal_words(visible)}
    optional_ones = []
    for match in OPTIONAL_ONE.finditer(visible):
        unit = unit_after(visible, match.end())
        optional_ones.append(Numeral(match[0], match.start(), match.end(), unit, unit))
    letters = [
        Numeral(m[0], m.start(), m.end(), unit_after(visible, m.end()))
        for m in LETTER_LABEL.finditer(visible)
        if REFERENCE_PREFIX.search(visible[visible.rfind("\n", 0, m.start()) + 1:m.start()])
    ]
    primary = {number.start: number for number in numerals}
    structural = structural_offsets(visible, sorted([*numerals, *letters], key=lambda n: n.start))
    structural.update({start: n.printed for start, n in ordinal.items()})
    optional = {number.start: number for number in [*optional_ones, *letters, *ordinal.values()]
                if number.start not in primary}
    by_printed = defaultdict(list)
    structural_printed = defaultdict(list)
    for number in sorted([*primary.values(), *optional.values()], key=lambda n: n.start):
        by_printed[copy_token(number.printed)].append(number)
        if number.start in structural:
            structural_printed[structural[number.start]].append(number)
            if structural[number.start] != number.printed:
                structural_printed[number.printed].append(number)
    groups = defaultdict(list)
    for row in rows.values():
        if row.context:
            if row.kind in UNSOURCED:
                key = row.printed
            else:
                key = copy_token(row.printed)
            groups[row.context, key, row.kind if row.kind in UNSOURCED | {"count"} else "traced"].append(row)
        elif row.kind != "copy":
            report.fail("row_covers_nothing", row.location, f"{row.id} needs a context")
    pending = []
    accounted = set()
    coverage = {}
    names = {}
    for (context, printed, kind), group in groups.items():
        starts = list(occurrences(paper.text, context))
        if not starts:
            for row in group:
                report.fail("context_missing", row.location, f"{row.id} context not found")
            continue
        if kind == "name":
            if printed not in names:
                names[printed] = list(name_claims(printed, visible, numerals))
            claims = names[printed]
        else:
            numbers = structural_printed[printed] if kind == "structural" else by_printed[printed]
            claims = []
            for number in numbers:
                if kind == "structural":
                    # In an explicit figure reference, glued b is a panel suffix.
                    if (number.immediate_unit == "b" and structural[number.start] == number.printed + "b"
                            and FIGURE_PREFIX.search(visible[visible.rfind("\n", 0, number.start) + 1:number.start])):
                        number = replace(number, unit=None, immediate_unit=None)
                elif number.start not in primary and not OPTIONAL_ONE.fullmatch(number.printed):
                    continue
                claims.append(Claim(number.start, (number,)))
        candidates = []
        for claim in claims:
            end = claim.start + len(printed) if kind == "name" or not claim.numbers else claim.numbers[-1].end
            if kind == "structural" and printed == structural[claim.start]:
                end = max(end, claim.start + len(printed))
            if any(start <= claim.start and end <= start + len(context) for start in starts):
                candidates.append(claim)
        if kind == "structural" and not candidates:
            for row in group:
                report.fail("structural_position", row.location, f"{row.id} is outside a structural position")
            continue
        if not candidates:
            for row in group:
                report.fail("row_covers_nothing", row.location, f"{row.id} covers no {printed!r}")
            continue
        pending.append((group, candidates))
        accounted.update(number.start for claim in candidates for number in claim.numbers)

    # Resolve contextual overlaps before assigning repeated identical occurrences.
    claimed = set()
    while pending:
        deferred = []
        for group, candidates in pending:
            remaining = [claim for claim in candidates
                         if claim.start not in claimed and all(n.start not in claimed for n in claim.numbers)]
            if len(remaining) < len(group):
                report.fail("duplicate_coverage", group[0].location,
                            f"{group[0].id} and another row claim the same occurrence of {group[0].printed!r}")
            elif len(remaining) > len(group):
                deferred.append((group, candidates))
            else:
                for row, claim in zip(group, remaining):
                    coverage[row.id] = claim
                    claimed.add(claim.start)
                    claimed.update(number.start for number in claim.numbers)
        if len(deferred) == len(pending):
            for group, candidates in deferred:
                report.fail("context_ambiguous", group[0].location,
                            f"{group[0].id} matches multiple occurrences of {group[0].printed!r}")
            break
        pending = deferred

    by_offset = {number.start: row_id for row_id, claim in coverage.items() for number in claim.numbers}
    required = [number for number in numerals if number.start not in ordinal or number.start in accounted]
    for number in sorted(required + [n for n in optional.values() if n.start in accounted], key=lambda n: n.start):
        location = paper.location(number.start)
        report.numerals.append({
            "printed": number.printed, **asdict(location), "row": by_offset.get(number.start),
        })
        if number.start not in accounted:
            report.fail("uncovered", location, f"Uncovered numeral {number.printed!r}")
    return coverage


def caption_start(line: str) -> str:
    return line.lstrip(" \t:*_")


def source_regions(lines: list[str], locator: str, markdown: bool) -> list[tuple[int, int]]:
    """Return the candidate heading sections or caption/table blocks."""
    # The full report can place an HTML comment between a table and its caption.
    lines = [line.replace("\0", " ") for line in lines]
    headings = {}
    captions = {}
    for i, line in enumerate(lines):
        if heading := HEADING.fullmatch(line):
            headings[i] = (len(heading[1]), heading[2])
        elif line.strip() and i + 1 < len(lines) and (underline := SETEXT.fullmatch(lines[i + 1])):
            if i == 0 or not lines[i - 1].strip():
                headings[i] = (1 if underline[1][0] == "=" else 2, line.strip())
        if CAPTION.match(line.lstrip()):
            captions[i] = caption_start(line)

    regions = []
    for i, (level, heading) in headings.items():
        if locator in {lines[i].strip(), heading}:
            end = next((j for j, (rank, _) in headings.items() if j > i and rank <= level), len(lines))
            regions.append((i, end))
    for i, caption in captions.items():
        prefix = caption_start(locator)
        if not prefix or not caption.startswith(prefix):
            continue
        if len(caption) > len(prefix) and prefix[-1].isalnum() and caption[len(prefix)].isalnum():
            continue
        start = i
        while start and not lines[start - 1].strip():
            start -= 1
        table_end = start
        while start and lines[start - 1].lstrip().startswith("|"):
            start -= 1
        end = i + 1
        while end < len(lines) and lines[end].strip() and end not in headings and end not in captions:
            end += 1
        # Also handle a caption immediately above a pipe table.
        after = end
        while after < len(lines) and not lines[after].strip():
            after += 1
        while start == table_end and after < len(lines) and lines[after].lstrip().startswith("|"):
            after += 1
            end = after
        regions.append((start, end))
    if not markdown and not regions:
        # A tracked JSON/TSV may have a property or header instead of a heading.
        starts = [i for i, line in enumerate(lines) if line.lstrip().startswith(locator)]
        regions.extend((i, len(lines)) for i in starts)
    return regions


def source_table_headers(lines: list[str]) -> dict[int, list[str]]:
    headers = {}
    previous = []
    active = []
    for i, line in enumerate(lines):
        cells = [line[start:end].strip() for start, end in pipe_cells(line)]
        if cells and len(cells) == len(previous) and all(TABLE_DIVIDER.fullmatch(cell) for cell in cells):
            active = previous
        elif cells and active:
            headers[i] = active
        else:
            active = []
        previous = cells
    return headers


def svg_labels(text: str) -> Iterator[str]:
    """Yield label text from displayed SVG text elements, never attributes or comments."""
    root = ElementTree.fromstring(text)
    if root.tag not in {f"{SVG_NS}svg", "svg"}:
        raise ValueError("expected an SVG document")

    def displayed(element):
        tag = element.tag.removeprefix(SVG_NS)
        style = {key.strip(): value.strip() for item in element.get("style", "").split(";")
                 if ":" in item for key, value in [item.split(":", 1)]}
        return (tag not in {"defs", "symbol", "clipPath", "mask", "pattern", "marker", "metadata", "title",
                            "desc", "style", "script"}
                and style.get("display", element.get("display")) != "none"
                and style.get("visibility", element.get("visibility")) not in {"hidden", "collapse"})

    def label_parts(element):
        yield element.text or ""
        for child in element:
            if displayed(child):
                yield from label_parts(child)
            yield child.tail or ""

    def labels(element):
        if not displayed(element):
            return
        if element.tag in {f"{SVG_NS}text", "text"}:
            yield " ".join("".join(label_parts(element)).split())
        else:
            for child in element:
                yield from labels(child)

    yield from labels(root)


@dataclass(frozen=True)
class SourceFile:
    lines: list[str]
    headers: dict[int, list[str]]
    markdown: bool
    svg: bool
    dirty: bool


class SourceCheck:
    def __init__(self, root: Path, excluded: set[Path], report: Report):
        self.root = root.resolve()
        self.excluded = {path.resolve() for path in excluded}
        self.report = report
        self.files: dict[Path, SourceFile] = {}
        self.revision = None
        self.dirty_paths = set()
        self.regions: dict[tuple[Path, str], list[tuple[int, int]]] = {}

    def git(self, *args: str) -> bytes:
        result = subprocess.run(
            ["git", "--no-replace-objects", "--literal-pathspecs", "-C", str(self.root), *args],
            capture_output=True, check=False,
        )
        if result.returncode:
            raise OSError(result.stderr.decode("utf-8", errors="replace").strip())
        return result.stdout

    def pin_revision(self) -> None:
        if self.revision is None:
            if Path(self.git("rev-parse", "--show-toplevel").decode().rstrip("\n")).resolve() != self.root:
                raise OSError("source root must be the Git checkout root")
            self.revision = self.git("rev-parse", "--verify", "HEAD").decode().strip()
            self.report.revision = self.revision

    def read(self, path: Path) -> SourceFile:
        if path in self.files:
            return self.files[path]
        self.pin_revision()
        entry = self.git("ls-tree", "-z", self.revision, "--", path.as_posix()).removesuffix(b"\0")
        fields = entry.partition(b"\t")[0].split()
        if not fields or fields[0] not in {b"100644", b"100755"}:
            raise OSError(f"{path} is not a regular tracked file at {self.revision}")
        blob = self.git("cat-file", "blob", fields[2].decode())
        text = blob.decode("utf-8")
        working_path = self.root / path
        try:
            mode = working_path.lstat().st_mode
            # Compare the actual bytes as well as the index, even for an assume-unchanged entry.
            dirty = (working_path.resolve() != working_path or not stat.S_ISREG(mode)
                     or bool(mode & stat.S_IXUSR) != (fields[0] == b"100755")
                     or working_path.read_bytes() != blob)
        except OSError:
            dirty = True
        dirty = dirty or bool(self.git("diff", "--cached", "--name-only", "--no-ext-diff",
                                       self.revision, "--", path.as_posix()))
        markdown = path.suffix.lower() in {".md", ".markdown"}
        svg = path.suffix.lower() == ".svg"
        if svg:
            lines = list(svg_labels(text))
        else:
            if markdown:
                text = mask_blocks(text)
            text = FILL.sub(lambda match: blank(match[0]), text)
            lines = (mask_destinations(text) if markdown else text).splitlines()
        source = SourceFile(lines, source_table_headers(lines) if markdown else {}, markdown, svg, dirty)
        self.files[path] = source
        return source

    def check(self, row: SourceRow, paper_unit: str | None) -> bool:
        def fail(code: str, message: str) -> bool:
            self.report.fail(code, row.location, f"{row.id} {message}")
            return False

        path = Path(row.source_file)
        if not row.source_file or path.is_absolute() or ".." in path.parts:
            return fail("source_path", "needs a repository-relative source path")
        if (path.name == "paper1-short.md" or "short_sources" in path.parts
                or re.fullmatch(r"(?:SOURCES|MARKERS)(?:-.*)?\.tsv", path.name, re.IGNORECASE)
                or path in {PAPER_DIR / name for name in (
                    "short_markers.tsv", "short_fill_templates.tsv", "short_derivations.txt",
                )}
                or any(path.is_relative_to(PAPER_DIR / name) for name in ("drafts", "variants"))
                or any(re.fullmatch(r"w[1-4](?:-.*)?|private", part, re.IGNORECASE) for part in path.parts[:-1])):
            return fail("source_path", "cannot cite a short paper, ledger, draft, variant or seat file")
        if path.suffix.lower() == ".svg" and not path.is_relative_to(PAPER_DIR / "figures"):
            return fail("source_path", "an SVG source must be under the tracked paper figures directory")
        try:
            resolved = (self.root / path).resolve()
            if not resolved.is_relative_to(self.root) or resolved in self.excluded:
                return fail("source_path", "cannot cite a short paper, ledger or path outside the repository")
            source = self.read(path)
        except (OSError, UnicodeError, ValueError, RuntimeError, ElementTree.ParseError) as exc:
            return fail("source_read", f"cannot read {row.source_file!r}: {exc}")
        if source.dirty and path not in self.dirty_paths:
            self.dirty_paths.add(path)
            fail("source_dirty", f"cited source {path} differs from {self.revision}")
        if not row.source_locator.strip():
            return fail("locator_missing", "needs a source locator")
        region_key = (path, row.source_locator)
        if region_key not in self.regions:
            if source.svg:
                self.regions[region_key] = [(0, len(source.lines))] if row.source_locator == "text" else []
            else:
                self.regions[region_key] = source_regions(source.lines, row.source_locator, source.markdown)
        regions = self.regions[region_key]
        if len(regions) != 1:
            return fail("locator_missing" if not regions else "locator_ambiguous",
                        f"locator {row.source_locator!r} matches {len(regions)} regions")
        if source.svg:
            matches = [(i, 0) for i, label in enumerate(source.lines) if label and label == row.source_excerpt]
        else:
            if len(row.source_excerpt) < MIN_EXCERPT_LENGTH or len(row.source_excerpt.splitlines()) != 1:
                return fail("excerpt_format",
                            f"needs a source excerpt of at least {MIN_EXCERPT_LENGTH} characters on one line")
            start, end = regions[0]
            matches = [(i, offset) for i in range(start, end)
                       for offset in occurrences(source.lines[i], row.source_excerpt)]
        if len(matches) != 1:
            return fail("excerpt_missing" if not matches else "excerpt_ambiguous",
                        f"source excerpt occurs {len(matches)} times under {row.source_locator!r}")
        i, offset = matches[0]
        line = source.lines[i]
        numerals = find_numerals(line, units=True)
        for match in OPTIONAL_ONE.finditer(line):
            unit = unit_after(line, match.end())
            numerals.append(Numeral(match[0], match.start(), match.end(), unit, unit))
        contained = [number for number in numerals
                     if offset <= number.start and number.end <= offset + len(row.source_excerpt)]
        matched = [number for number in contained if copy_token(number.printed) == copy_token(row.printed)]
        if not matched:
            return fail("source_token", f"source excerpt lacks whole numeral {row.printed!r}")
        possible_signs = {match.end(): match[0] for match in AMBIGUOUS_MINUS.finditer(line)}
        for number in matched:
            if sign := possible_signs.get(number.start):
                self.report.flags.append(Issue("ambiguous_minus", row.location,
                                               f"{row.id}: review {sign!r} before the source numeral"))

        def unit_agrees(number):
            return (not paper_unit or not number.immediate_unit
                    or comparable_unit(paper_unit) == comparable_unit(number.immediate_unit))

        if len(contained) > 1 or any(bool(paper_unit) != bool(number.immediate_unit) for number in matched):
            reviewed = []
            excerpt = row.source_excerpt
            columns = list(zip(pipe_cells(line), source.headers.get(i, ())))
            for number in matched:
                header = next((label for (left, right), label in columns
                               if left <= number.start and number.end <= right), None)
                left, right = number.start - offset, number.end - offset
                reviewed.append({"excerpt": f"{excerpt[:left]}⟦{excerpt[left:right]}⟧{excerpt[right:]}",
                                 "column": header, "source_unit": number.immediate_unit})
            self.report.copy_review.append({
                "id": row.id, "kind": row.kind, "context": row.context, "source_file": row.source_file,
                "source_locator": row.source_locator, "source_line": None if source.svg else i + 1,
                "source_label": i + 1 if source.svg else None, "paper_unit": paper_unit, "matches": reviewed,
            })
        if row.kind == "copy" and not any(unit_agrees(number) for number in matched):
            units = ", ".join(sorted({number.immediate_unit for number in matched}))
            return fail("source_unit", f"paper unit {paper_unit!r} differs from source unit(s) {units!r}")
        return not source.dirty


def operand_value(printed: str) -> tuple[Fraction, int, int]:
    word = printed.lower().replace("‑", "-")
    if word in WORD_FORMS:
        value = Fraction(WORD_FORMS[word])
        return value, {2: 1, 4: 2}.get(value.denominator, 0), 0
    if word.endswith("fold"):
        stem = word.removesuffix("fold").removesuffix("-")
        if stem in WORDS:
            return Fraction(WORDS[stem]), 0, 0
    printed = copy_token(printed)
    if power := re.fullmatch(rf"({INTEGER})({SUPERSCRIPT})", printed):
        base = int(power[1].translate(DECIMAL_NORMALIZATION))
        exponent = int(power[2].translate(SUPERSCRIPT_NORMALIZATION))
        return Fraction(base) ** exponent, 0, 0
    if re.fullmatch(rf"[+-]?10{CARET_EXPONENT}", printed):
        base, exponent = printed.split("^")
        return Fraction(10) ** int(exponent) * (-1 if base.startswith("-") else 1), 0, int(exponent)
    if not DECIMAL_PRINT.fullmatch(printed):
        raise ValueError(f"{printed!r} is not a decimal operand")
    mantissa, *exponent = re.split(r"[ \t]*×[ \t]*10|[eE]", printed.translate(DECIMAL_NORMALIZATION))
    scale = int(exponent[0].translate(SUPERSCRIPT_NORMALIZATION).strip("^{}")) if exponent else 0
    value = Decimal(mantissa)
    return Fraction(value) * Fraction(10) ** scale, -value.as_tuple().exponent, scale


def power_of_ten(token: str) -> Quotient:
    value = Decimal(token)
    digits = value.as_tuple().digits
    if digits[0] != 1 or any(digits[1:]):
        raise ValueError(f"literal {token!r} must be a power of ten")
    return Quotient.from_decimal(value)


@dataclass(frozen=True)
class Quotient:
    """A ratio of Decimal integers. Keep division exact until final rounding."""

    numerator: Decimal
    denominator: Decimal

    @classmethod
    def from_decimal(cls, value: Decimal | Fraction) -> Quotient:
        numerator, denominator = value.as_integer_ratio()
        return cls(Decimal(numerator), Decimal(denominator))

    def __neg__(self) -> Quotient:
        return Quotient(self.numerator.copy_negate(), self.denominator)

    def __abs__(self) -> Quotient:
        return Quotient(self.numerator.copy_abs(), self.denominator)

    def __lt__(self, other: Quotient) -> bool:
        return self.combine("-", other).numerator < 0

    def combine(self, op: str, other: Quotient) -> Quotient:
        a, b = self.numerator, self.denominator
        c, d = other.numerator, other.denominator
        with localcontext() as context:
            # A product needs at most the sum of its factors' digits; a sum can carry once.
            context.prec = sum(len(value.as_tuple().digits) for value in (a, b, c, d)) + 1
            if op == "+":
                return Quotient(a * d + c * b, b * d)
            if op == "-":
                return Quotient(a * d - c * b, b * d)
            if op == "*":
                return Quotient(a * c, b * d)
            if c == 0:
                raise ValueError("division by zero")
            if c < 0:
                return Quotient(-a * d, -c * b)
            return Quotient(a * d, c * b)

    def round(self, places: int, mode: str) -> tuple[Decimal, tuple[Decimal, Decimal] | None]:
        a, b = self.numerator, self.denominator
        with localcontext() as context:
            # Scaling appends digits; floor correction and the upper neighbor have room to carry.
            context.prec = len(a.as_tuple().digits) + max(places, 0) + 2
            lower, remainder = divmod(a.scaleb(places), b)
            if remainder < 0:
                lower -= 1
                # Computing this complement needs room for the denominator.
                context.prec = max(context.prec, len(b.as_tuple().digits) + 1)
                remainder += b
            context.prec = max(context.prec, len(b.as_tuple().digits) + 1)
            twice = remainder * 2
            upper = lower + 1
            if mode == "up":
                return (upper if remainder else lower).scaleb(-places), None
            if mode == "down":
                return lower.scaleb(-places), None
            nearest = upper if twice > b or (twice == b and lower % 2) else lower
            tie = (lower.scaleb(-places), upper.scaleb(-places)) if twice == b else None
            return nearest.scaleb(-places), tie


class Expression:
    def __init__(self, expression: str, operand):
        self.tokens = iter(self.tokenize(expression.translate(str.maketrans("×÷−", "*/-"))))
        self.current = next(self.tokens)
        self.operand = operand

    @staticmethod
    def tokenize(expression: str) -> Iterator[str]:
        offset = 0
        while offset < len(expression):
            match = EXPR_TOKEN.match(expression, offset)
            if not match:
                raise ValueError(f"invalid expression near {expression[offset:]!r}")
            if not match[0].isspace():
                yield match[0]
            offset = match.end()
        yield ""

    def take(self) -> str:
        token = self.current
        self.current = next(self.tokens, "")
        return token

    def expect(self, token: str) -> None:
        if self.take() != token:
            raise ValueError(f"expected {token!r}")

    def parse(self) -> Quotient:
        result = self.sum()
        if self.current:
            raise ValueError(f"unexpected token {self.current!r}")
        return result

    def sum(self) -> Quotient:
        result = self.product()
        while self.current in {"+", "-"}:
            op = self.take()
            result = result.combine(op, self.product())
        return result

    def product(self) -> Quotient:
        result = self.atom()
        while self.current in {"*", "/"}:
            op = self.take()
            result = result.combine(op, self.atom())
        return result

    def atom(self) -> Quotient:
        token = self.take()
        if token == "+":
            return self.atom()
        if token == "-":
            return -self.atom()
        if token == "(":
            value = self.sum()
            self.expect(")")
            return value
        if token in {"abs", "min", "max"}:
            self.expect("(")
            values = [self.sum()]
            while self.current == ",":
                self.take()
                values.append(self.sum())
            self.expect(")")
            if token == "abs" and len(values) == 1:
                return abs(values[0])
            if token in {"min", "max"} and len(values) >= 2:
                return (min if token == "min" else max)(values)
            raise ValueError(f"wrong argument count for {token}")
        if re.fullmatch(ROW_ID, token):
            return self.operand(token)
        if re.fullmatch(LITERAL, token):
            return power_of_ten(token)
        raise ValueError(f"expected an operand, function or group, got {token!r}")


def check_rows(rows: dict[str, SourceRow], coverage: dict[str, Claim], paper: Manuscript,
               root: Path, excluded: set[Path], report: Report) -> None:
    source_check = SourceCheck(root, excluded, report)
    if (root / ".git").exists():
        try:
            source_check.pin_revision()
        except OSError:
            # A row that cites a file will report the Git error at the row.
            pass
    valid = {}
    source_operands = set()

    def validate(row: SourceRow) -> bool:
        if row.id not in valid:
            valid[row.id] = check(row)
        return valid[row.id]

    def operand(row_id: str, operands: dict[str, str]) -> Quotient:
        other = rows.get(row_id)
        if other is not None and other.kind not in {"copy", "count"}:
            raise ValueError(f"operand {row_id} must be a copy or count row")
        if other is None or (row_id not in coverage and other.context):
            raise ValueError(f"operand {row_id} has no covered or source-only row")
        if not other.context and other.kind == "copy":
            source_operands.add(row_id)
        if not validate(other):
            raise ValueError(f"operand {row_id} failed verification")
        operands[row_id] = other.printed
        return Quotient.from_decimal(operand_value(other.printed)[0])

    def check_enumeration(row: SourceRow, claim: Claim | None) -> bool:
        items = [item.strip() for item in row.derivation.removeprefix(ENUMERATED).split(";")]
        report.enumerations.append({"id": row.id, "printed": row.printed, "context": row.context, "items": items})
        problem = None
        if any((row.source_file, row.source_locator, row.source_excerpt)):
            problem = "enumerated counts need empty source fields"
        elif claim is None:
            problem = "enumerated counts need a covered paper numeral"
        else:
            number = claim.numbers[0]
            # Use the paper after the number, so a clipped context cannot hide its noun.
            phrase = re.split(r"[;:.!?\n]", paper.text[number.end:], maxsplit=1)[0]
            before = re.split(r"[;:.!?\n]", paper.text[:number.start])[-1]
            # Also catch an earlier noun when the numeral ends the count phrase.
            preceding_noun = not re.search(r"\w", phrase) and MEASURED_COUNT.search(before)
            if number.unit or preceding_noun or MEASURED_COUNT.search(phrase):
                problem = "a count of measured things needs a tracked source"
            else:
                if re.fullmatch(INTEGER, row.printed):
                    count = int(row.printed.translate(DECIMAL_NORMALIZATION))
                else:
                    count = WORDS.get(row.printed.lower())
                if not all(items) or len(items) != count:
                    problem = f"expected {row.printed!r} nonempty items, found {sum(bool(item) for item in items)}"
        if problem:
            report.fail("enumeration", row.location, f"{row.id} {problem}")
            return False
        return True

    def check(row: SourceRow) -> bool:
        claim = coverage.get(row.id)
        location = paper.location(claim.start) if claim else row.location
        if row.kind not in {"copy", "count", "derived"} | UNSOURCED:
            report.fail("row_kind", row.location, f"{row.id} has unknown kind {row.kind!r}")
        elif row.kind == "count" and row.derivation.startswith(ENUMERATED):
            return check_enumeration(row, claim)
        elif row.kind != "derived" and row.derivation:
            report.fail("derivation", row.location, f"{row.id} has a derivation outside a derived or enumerated count row")
        elif row.kind in UNSOURCED:
            if claim:
                exempt = row.kind == "name" and row.printed in NAME_UNIT_EXCEPTIONS
                if not exempt and any(number.unit for number in claim.numbers):
                    report.fail("unit_without_source", location, f"{row.id} covers a numeral with a unit or multiplier")
                    return False
                report.census.append({"kind": row.kind, "id": row.id, "printed": row.printed,
                                      "context": row.context, **asdict(location)})
                return True
        elif row.kind in {"copy", "count"}:
            return source_check.check(row, claim.numbers[0].immediate_unit if claim else None)
        else:
            operands = {}
            entry = {"id": row.id, "printed": row.printed, "context": row.context,
                     "expression": row.derivation, "operands": operands,
                     "result": None, "error": None}
            report.derivations.append(entry)
            try:
                value, places, scale = operand_value(row.printed)
                rounding = ROUNDING.fullmatch(row.derivation.strip())
                if not rounding or int(rounding[2]) != places:
                    raise ValueError(f"expected a rounding clause of {places} dp with nearest, up or down")
                result = Expression(rounding[1].strip(), lambda row_id: operand(row_id, operands)).parse()
                if not operands:
                    raise ValueError("a derivation needs at least one copy or count operand")
                rounded, tie = result.round(places - scale, rounding[3])
            except (ValueError, ArithmeticError, RecursionError) as exc:
                entry["error"] = str(exc)
                report.fail("derivation", row.location, f"{row.id} {exc}")
                return False
            entry["result"] = f"{rounded:f}"
            if tie:
                report.flags.append(Issue("rounding_tie", location, f"{row.id} tie between {tie[0]:f} and {tie[1]:f}"))
            if Fraction(rounded) != value:
                entry["error"] = f"printed {row.printed!r} differs from the result"
                report.fail("derived_value", location, f"{row.id} prints {row.printed!r}, recomputes to {rounded:f}")
                return False
            return True
        return False

    for row in rows.values():
        validate(row)
    for row in rows.values():
        if not row.context and row.kind == "copy" and row.id not in source_operands:
            report.fail("row_covers_nothing", row.location, f"{row.id} is an unused source-only operand")


def check_paper(short: Path, sources: list[Path], root: Path, mode: str,
                markers: list[Path]) -> Report:
    report = Report()
    try:
        paper = Manuscript(short, read_text(short))
    except (OSError, UnicodeError) as exc:
        report.fail("paper_read", Location(str(short), 1), str(exc))
        return report
    visible = mask_blocks(paper.text, paper, report)
    visible = mask_destinations(check_markers(visible, paper, mode, markers, report))
    if not sources:
        report.fail("sources_missing", Location(str(short), 1), "No source ledgers found")
    rows = load_sources(sources, report)
    coverage = cover(paper, visible, rows, report)
    check_rows(rows, coverage, paper, root, {short, *sources, *markers}, report)
    return report


def show(report: Report) -> None:
    print(f"Source revision: {report.revision or '(unavailable)'}")
    for heading, issues in (("FAIL", report.failures), ("FLAG", report.flags)):
        for issue in issues:
            loc = issue.location
            print(f"{loc.file}:{loc.line}:{loc.column}: {heading} {issue.code}: {issue.message}")
    for entry in report.census:
        print(f"{entry['file']}:{entry['line']}:{entry['column']}: "
              f"{entry['kind']} {entry['id']} {entry['printed']!r} in {entry['context']!r}")
    for entry in report.derivations:
        operands = ", ".join(f"{key}={value}" for key, value in entry["operands"].items())
        result = entry["result"] if entry["result"] is not None else "(unavailable)"
        print(f"DERIVATION {entry['id']} {entry['expression']!r} [{operands}] -> {result}")
    for entry in report.enumerations:
        print(f"ENUMERATION {entry['id']} {entry['printed']!r} in {entry['context']!r}: "
              + "; ".join(entry["items"]))
    for entry in report.copy_review:
        source_position = entry["source_line"] or f"text #{entry['source_label']}"
        print(f"COPY REVIEW {entry['id']} ({entry['kind']}) {entry['context']!r} "
              f"from {entry['source_file']}:{source_position} [paper unit: {entry['paper_unit'] or '–'}]")
        for match in entry["matches"]:
            print(f"  {match['excerpt']} [column: {match['column'] or '–'}; "
                  f"source unit: {match['source_unit'] or '–'}]")
    print(f"{len(report.failures)} failure(s), {len(report.flags)} flag(s), {len(report.numerals)} numeral(s)")
    print("Census: " + ", ".join(f"{sum(entry['kind'] == kind for entry in report.census)} {kind}"
                                 for kind in ("name", "structural")))
    for number in report.numerals:
        print(f"{number['file']}:{number['line']}:{number['column']}: "
              f"{number['printed']!r} {number['row'] or '(unassigned)'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--short", type=Path, help="default: docs/paper/paper1/paper1-short.md")
    parser.add_argument("--sources", type=Path, action="append", help="repeatable, defaults to short_sources/*.tsv")
    parser.add_argument("--markers", type=Path, action="append", default=[], help="masked marker ledger (repeatable)")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--mode", choices=("masked", "final"), default="final")
    parser.add_argument("--json", action="store_true", help="emit diagnostics and review listings as JSON")
    args = parser.parse_args(argv)
    paper_dir = args.repo_root / PAPER_DIR
    short = args.short or paper_dir / "paper1-short.md"
    sources = args.sources
    if sources is None:
        sources = sorted((paper_dir / "short_sources").glob("*.tsv"))
    report = check_paper(short, sources, args.repo_root, args.mode, args.markers)
    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    else:
        show(report)
    return int(bool(report.failures))


if __name__ == "__main__":
    raise SystemExit(main())
