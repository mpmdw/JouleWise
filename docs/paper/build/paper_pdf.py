"""Build the Paper 1 manuscript and check the resulting PDF structure."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote, unquote, urlsplit

from check_markdown import _table_defects

BUILD = Path(__file__).resolve().parent
PAPER = BUILD.parent / "paper1" / "paper1.md"
SHORT_PAPER = PAPER.with_stem(f"{PAPER.stem}-short")
# ascii_identifiers: a heading with a Greek letter or a Unicode subscript (Appendix L) gets an ASCII id, so its PDF
# destination name is plain ASCII and the destination check finds it.
READER = ("markdown+tex_math_single_backslash+ascii_identifiers-raw_tex-implicit_figures-simple_tables"
          "-multiline_tables-grid_tables")
COMMENT = re.compile(r"<!--.*?-->", re.S)
FILL = re.compile(r"\{\{FILL:\s*([\w-]+)\s*(?:\\?\|\s*(.*?))?\}\}", re.S)
FILL_START = re.compile(r"\{\{\s*FILL\b", re.I)
FILL_TOKEN = re.compile(r"JWPaperFill\d+End")
BRANCH_WRAPPER = re.compile(
    r"(?:\[|\*{1,2})\s*(?:END\s+)?BRANCH\s+[A-Z0-9][A-Za-z0-9_.-]*(?=[\s\]*])",
)
BYTES_FIGURES = {"6": "bytes-h1.pdf", "7": "bytes-h2.pdf"}
BYTES_COMPANION = "bytes-h1-dc.pdf"
BYTES_COMPANION_STEM = Path(BYTES_COMPANION).stem
BYTES_CAPTION_STEMS = {*(Path(name).stem for name in BYTES_FIGURES.values()), BYTES_COMPANION_STEM,
                       "fig-c-log-ratios", "fig-s1-h1-rest"}
PENDING_TABLES = {"P1-BY-TABLE": "8", "P1-BY-H1-TABLE": "9", "P1-BY-H2-TABLE": "10"}
NUMBERED_LABEL = r"[A-Z]?\d+[a-z]?"
IDENTIFIERS = {
    "table": NUMBERED_LABEL,
    "figure": NUMBERED_LABEL,
    "section": r"\d+(?:\.\d+)*",
    "appendix": r"[A-Z](?:\.\d+)*",
}


def numbered_reference_pattern(kind, identifier):
    plural = f"{kind}_plural"
    noun = (rf"(?:Appendix|(?P<{plural}>Appendices))" if kind == "appendix"
            else rf"{kind.title()}(?P<{plural}>s)?")
    # A singular caption commonly continues with a comma and a hardware name.
    # Only the plural form introduces a comma-separated list of references.
    range_tail = rf"(?:\s*[–—-]\s*{identifier})?"
    list_tail = rf"(?:(?:\s*[,–—-]\s*|\s+and\s+){identifier})*"
    return rf"(?P<{kind}>{noun}\s+(?P<{kind}_ids>{identifier}(?({plural}){list_tail}|{range_tail})))"


REFERENCE = re.compile(
    r"\b(?:" + "|".join(numbered_reference_pattern(kind, pattern) for kind, pattern in IDENTIFIERS.items())
    + r")(?![\w]|\.\d)|(?P<citation>\[\d+(?:\s*[,–—-]\s*\d+)*\])"
)
PROSE_SPAN = re.compile(FILL_TOKEN.pattern + "|" + REFERENCE.pattern)
EXTERNAL_REFERENCE_PREFIX = re.compile(r"\b(?:full report(?:['’]s)?(?:\s*,\s*|\s+)|registration,\s*)$", re.I)
REFERENCE_JOIN = re.compile(r"\s*,\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+")
SECTION_HEADING = re.compile(r"^(\d+(?:\.\d+)*)[. ]")
MASKED_MARKER = re.compile(r"\{\{\s*(?:(?:COPY|PICK):[^{}]*|OR|END)\s*\}\}")
REVISION_SHA = re.compile(r"[0-9a-fA-F]{40}")
TABLE_WORD_BREAK = r"(?<=[_/:,;\[\]-])|(?<=\.)(?=[A-Za-z])"
WORD = re.compile(r"[0-9]+(?:\.[0-9]+)+|[^\W_]+(?:[’'-][^\W_]+)*")
SCRIPT_CHARACTERS = {
    "Superscript": str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ", "0123456789+−n"),
    "Subscript": str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋ᵢ", "0123456789+−i"),
}
SCRIPT_RUN = re.compile(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ]+|[₀₁₂₃₄₅₆₇₈₉₊₋ᵢ]+)")
TABLE_CAPTION = re.compile(rf"^Table ({NUMBERED_LABEL})\.")
FIGURE_CAPTION = re.compile(rf"^Figure ({NUMBERED_LABEL})\.")
FIGURE_ALT = re.compile(rf"^Figure ({NUMBERED_LABEL})[.:]")
LITERAL_TABLE_QUOTES = "paper-literal-table-quotes"
HTML_ANCHOR = re.compile(r"""<a\s+id\s*=\s*(?P<quote>["'])(?P<name>[A-Za-z0-9_.:-]+)(?P=quote)\s*>""")
HTML_LINK = re.compile(r"""<a\s+href\s*=\s*(?P<quote>["'])(?P<target>#[A-Za-z0-9_.:-]+)(?P=quote)\s*>""")
HTML_SCRIPT = {"<sup>": "Superscript", "<sub>": "Subscript"}


class BuildError(RuntimeError):
    """A manuscript, dependency or output check failed."""


def command(*args, data=None, cwd=None, input_mode=False, env=None):
    result = subprocess.run(
        args, input=data, capture_output=True, text=True, encoding="utf-8",
        cwd=cwd, check=False, env=env,
    )
    if result.returncode or (input_mode and result.stderr.strip()):
        # The tool diagnostics can quote manuscript content. Keep CI output structural.
        diagnostic = result.stdout + "\n" + result.stderr
        location = re.search(r"(?m)^l\.\s*(\d+)", diagnostic)
        reason = re.search(
            r"(?m)^! (Package [\w-]+ Error|LaTeX Error: File [`'][\w.-]+' not found"
            r"|Undefined control sequence|Emergency stop)", diagnostic,
        )
        font = re.search(r'The font "([\w .-]+)" cannot be found', diagnostic)
        detail = f" near line {location[1]}" if location else ""
        if reason:
            detail += f" ({reason[1]})"
        if font:
            detail += f" (missing font {font[1]})"
        raise BuildError(f"{args[0]} failed{detail}")
    return result.stdout


def node(kind, content):
    return {"t": kind, "c": content}


def raw(tex, *, inline=False):
    return node("RawInline" if inline else "RawBlock", ["latex", tex])


def normalize_html(tree):
    """Convert the manuscript's supported HTML to explicit Pandoc nodes."""
    def html_anchor(name):
        return node("Span", [[name, ["paper-html-anchor"], []], []])

    if isinstance(tree, dict):
        kind, content = tree["t"], tree.get("c")
        if kind == "RawBlock" and content[0] == "html":
            match = HTML_ANCHOR.match(content[1].strip())
            if match and content[1].strip()[match.end():].strip() == "</a>":
                return node("Plain", [html_anchor(match["name"])])
            raise BuildError("unsupported raw HTML block in manuscript")
        return node(kind, normalize_html(content)) if "c" in tree else tree
    if not isinstance(tree, list):
        return tree

    frames = [(None, [])]
    i = 0
    while i < len(tree):
        child = tree[i]
        if not (isinstance(child, dict) and child["t"] == "RawInline" and child["c"][0] == "html"):
            frames[-1][1].append(normalize_html(child))
        else:
            tag = child["c"][1].strip()
            match = HTML_ANCHOR.match(tag)
            if match:
                rest = tag[match.end():].strip()
                if not rest and i + 1 < len(tree) and tree[i + 1] == node("RawInline", ["html", "</a>"]):
                    i += 1
                elif rest != "</a>":
                    raise BuildError("HTML anchors must be empty")
                frames[-1][1].append(html_anchor(match["name"]))
            elif tag in HTML_SCRIPT or HTML_LINK.fullmatch(tag):
                frames.append((tag, []))
            elif tag in {"</sup>", "</sub>"}:
                if frames[-1][0] != "<" + tag[2:]:
                    raise BuildError("unmatched HTML superscript or subscript")
                opening, inlines = frames.pop()
                frames[-1][1].append(node(HTML_SCRIPT[opening], inlines))
            elif tag == "</a>":
                link = HTML_LINK.fullmatch(frames[-1][0] or "")
                if not link:
                    raise BuildError("unmatched HTML fragment link")
                _, inlines = frames.pop()
                frames[-1][1].append(node("Link", [["", [], []], inlines, [link["target"], ""]]))
            elif re.fullmatch(r"<br\s*/?>", tag):
                frames[-1][1].append({"t": "LineBreak"})
            else:
                raise BuildError("unsupported raw HTML inline in manuscript")
        i += 1
    if len(frames) != 1:
        raise BuildError("unclosed inline HTML in manuscript")
    return frames[0][1]


def elements(tree, kind):
    if isinstance(tree, dict):
        if tree["t"] == kind:
            yield tree["c"]
        yield from elements(tree.get("c"), kind)
    elif isinstance(tree, list):
        for child in tree:
            yield from elements(child, kind)


def plain(tree):
    if isinstance(tree, list):
        return "".join(map(plain, tree))
    if isinstance(tree, dict):
        kind, content = tree["t"], tree.get("c")
        if kind == "Str":
            return content
        if kind in {"Space", "SoftBreak", "LineBreak"}:
            return " "
        if kind in {"Emph", "Strong", "Plain", "Para", "Underline", "Strikeout",
                    "Superscript", "Subscript", "SmallCaps", "Note"}:
            return plain(content)
        if kind in {"Link", "Span", "Image", "Quoted"}:
            return plain(content[1])
        if kind in {"Code", "CodeBlock", "Math"}:
            return content[1]
    return ""


def words(string, *, in_table=False, short=False):
    def wrap_word(word):
        if not in_table:
            return [node("Str", word)]
        # Break long model names, IDs and reason codes at their punctuation.
        # Retain a decimal point with the digits it separates.
        if short:
            # Short-paper masked keys contain bracketed fields and hyphenated model names.
            breaks = TABLE_WORD_BREAK
        else:
            breaks = r"(?<=[_/:,;])|(?<=[.-])(?=[A-Za-z])"
        chunks = re.split(breaks, word)
        output = []
        for chunk in filter(None, chunks):
            if output:
                output.append(raw(r"\allowbreak{}", inline=True))
            output.append(node("Str", chunk))
        return output

    output = []
    for i, chunk in enumerate(SCRIPT_RUN.split(string)):
        if i % 2:
            kind = next(kind for kind, mapping in SCRIPT_CHARACTERS.items() if ord(chunk[0]) in mapping)
            output.append(node(kind, [node("Str", chunk.translate(SCRIPT_CHARACTERS[kind]))]))
        else:
            for word in re.findall(r"\s+|\S+", chunk):
                output.extend([node("Space", None)] if word.isspace() else wrap_word(word))
    return output


def label(kind, value):
    return f"paper-{kind}-{value.lower()}"


def anchor(name, *, inline=False):
    return raw(r"\hypertarget{" + name + "}{}", inline=inline)


def caption(block, pattern):
    if block["t"] not in {"Para", "Plain"} or not block["c"]:
        return None
    first = block["c"][0]
    if first["t"] == "Emph":
        return pattern.match(plain(first["c"]))
    return pattern.match(plain(block))


def row_inventory(table):
    _, _, _, head, bodies, foot = table
    yield from head[1]
    for body in bodies:
        yield from body[2]
        yield from body[3]
    yield from foot[1]


def short_table_widths(rows, count, *, line_inches=6.8):
    """Allocate the line to compact labels, then to text with room to wrap."""
    def text_width(text):
        # Approximate the Termes advance in ems. Narrow punctuation and digit
        # runs should not cost the same as wide letters in model names.
        return sum(0.28 if char in " ilI.,:;'!|[]()" else
                   0.80 if char in "MWmw@%" else 0.52 for char in text)

    columns = [[] for _ in range(count)]
    for _, cells in rows:
        column = 0
        for _, _, _, span, blocks in cells:
            text = " ".join(plain(blocks).split())
            preferred = text_width(text) / span
            token = max((text_width(part) for word in text.split()
                         for part in re.split(TABLE_WORD_BREAK, word)), default=0) / span
            authored = MASKED_MARKER.sub("", text)
            intact = max((text_width(word) for word in authored.split()), default=0) / span
            for samples in columns[column:column + span]:
                samples.append((preferred, token, intact))
            column += span

    # Estimate for 10 pt text over the available line, less 8 pt per
    # interior gutter. Use a little headroom for font/heading variation.
    available = (line_inches * 72.27 - 8 * (count - 1)) / 10
    minima, preferred, demand = [], [], []
    for samples in columns:
        lengths = sorted(width for width, _, _ in samples)
        peak = max(lengths, default=0)
        typical = lengths[3 * (len(lengths) - 1) // 4] if lengths else 0
        token = max((width for _, width, _ in samples), default=0)
        intact = max((width for _, _, width in samples), default=0)
        minimum = max(1.8, min(token + 0.6, 0.36 * available / count + 3.5))
        # Give long authored identifiers room before spending more width on
        # prose or the deliberately breakable draft masks.
        minimum = max(minimum, min(intact + 0.6, 0.24 * available))
        if peak <= 8:
            minimum = max(minimum, peak + 0.65)
        minima.append(minimum)
        preferred.append(max(minimum, min(peak + 0.65, 0.50 * typical + 0.50 * peak + 0.65)))
        demand.append(max(0, peak + 0.65 - minimum))
    if sum(minima) >= available:
        widths = minima
    elif sum(preferred) > available:
        share = (available - sum(minima)) / (sum(preferred) - sum(minima))
        widths = [low + share * (want - low) for low, want in zip(minima, preferred)]
    elif sum(demand):
        spare = available - sum(preferred)
        widths = [want + spare * weight / sum(demand) for want, weight in zip(preferred, demand)]
    else:
        widths = preferred
    return [width / sum(widths) for width in widths]


def prepare_table(table, index, *, short=False, column=False):
    columns = table[2]
    rows = list(row_inventory(table))
    # Keep the established full-report widths.
    weights = [1.0] * len(columns)
    if len(columns) > 1:
        weights[0] = 1.35
        weights[-1] = 1.35
    fractions = (short_table_widths(rows, len(columns), line_inches=3.4 if column else 6.8)
                 if short else [weight / sum(weights) for weight in weights])
    for column, fraction in zip(columns, fractions):
        column[1] = node("ColWidth", fraction)

    for number, row in enumerate(rows, 1):
        blocks = row[1][0][4]
        # A write in vertical mode becomes the first node of the top-aligned
        # cell box instead of its text baseline. Put it on the first line.
        start = r"\leavevmode" if short else ""
        marker = raw(start + rf"\PaperTableRow{{{index}}}{{{number}}}", inline=True)
        if blocks and blocks[0]["t"] in {"Plain", "Para"}:
            blocks[0]["c"].insert(0, marker)
        else:
            blocks.insert(0, node("Plain", [marker]))
    return len(rows)


def group_tables(blocks):
    """Pair each pipe table with its trailing caption, including Table 6's panels."""
    groups = {}
    for i, block in enumerate(blocks[:-1]):
        if block["t"] != "Table" or not (match := caption(blocks[i + 1], TABLE_CAPTION)):
            continue
        number = match[1]
        start = i
        if number == "6":
            while start >= 2 and blocks[start - 2]["t"] == "Table":
                panel = plain(blocks[start - 1])
                if not re.match(r"^(?:ALPHA|BETA|GAMMA)\b", panel):
                    break
                start -= 2
        groups[start] = (i + 2, label("table", number), number.upper().startswith("S"))
    return groups


def read_source(original, final):
    fills = list(FILL.finditer(original))
    if FILL_START.search(FILL.sub("", COMMENT.sub("", original))):
        raise BuildError("malformed FILL marker")
    if final and fills:
        raise BuildError(f"final build refused: {len(fills)} FILL marker(s) remain")

    source = COMMENT.sub("", original)
    if final and BRANCH_WRAPPER.search(source):
        raise BuildError("final build refused: editorial branch wrappers remain")
    if FILL_TOKEN.search(source):
        raise BuildError("reserved FILL token already in source")

    placeholders = {}
    def replace(match):
        token = f"JWPaperFill{len(placeholders)}End"
        placeholders[token] = (match[1], " ".join((match[2] or "").split()))
        return token

    source = FILL.sub(replace, source)
    bib = re.search(r"(?m)^## References\s*\n(.*?)(?=^## |\Z)", source, re.S)
    if not bib:
        raise BuildError("missing References section")
    numbers = [int(number) for number in re.findall(r"(?m)^([0-9]+)\.\s+", bib[1])]
    if not numbers or numbers != list(range(1, len(numbers) + 1)):
        raise BuildError("bibliography entries must be numbered consecutively from 1")

    document = json.loads(command("pandoc", "-f", READER, "-t", "json", data=source, input_mode=True))
    document["blocks"] = normalize_html(document["blocks"])
    tables = len(list(elements(document["blocks"], "Table")))
    source_tables, defects = _table_defects(source.splitlines())
    if defects:
        raise BuildError(f"Markdown has {len(defects)} inconsistent table row(s)")
    if tables != source_tables:
        raise BuildError("Markdown table count differs from parsed table count")
    return document, placeholders, len(numbers), tables


def stage_image(source, destination, work, env):
    if source.suffix.lower() == ".svg":
        command("rsvg-convert", "--format=pdf", "--output", destination, source, cwd=work, env=env)
    elif source.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg"}:
        shutil.copyfile(source, destination)
    else:
        raise BuildError("unsupported figure format")


def manuscript_image(source, target, number, figure_dir, paper1):
    figures = ((source.parent / "figures").resolve(), (source.parent.parent / "figures").resolve())
    path = (source.parent / unquote(target)).resolve()
    if paper1 and not any(path.is_relative_to(root) for root in figures):
        raise BuildError("manuscript image is outside the paper figure directories")
    if not paper1 and not path.is_relative_to(source.parent.resolve()):
        raise BuildError("manuscript image is outside the source directory")
    if figure_dir is not None and (BYTES_FIGURES.get(number) == path.name
                                   or (paper1 and path.stem in BYTES_CAPTION_STEMS)):
        path = figure_dir / path.name
    return path


def figure(name, image, caption_block=None, *, short=False, column=False):
    if image and short and caption_block is not None:
        return [
            raw(r"\PaperBeginColumnFigure" if column else r"\PaperBeginFigure"),
            raw(r"\begin{lrbox}{\PaperFigureCaption}\begin{minipage}{\linewidth}\small\RaggedRight"),
            caption_block,
            raw(r"\end{minipage}\end{lrbox}"),
            anchor(name),
            raw(r"\includegraphics[width=\linewidth,height=\dimexpr\textheight-"
                r"\ht\PaperFigureCaption-\dp\PaperFigureCaption-2\baselineskip\relax,"
                rf"keepaspectratio]{{{image}}}"),
            raw(r"\par\smallskip\usebox{\PaperFigureCaption}"),
            raw(r"\PaperEndColumnFigure" if column else r"\PaperEndFigure"),
        ]
    if image:
        contents = raw(rf"\includegraphics[width=.97\linewidth,height=.48\textheight,keepaspectratio]{{{image}}}")
    else:
        contents = raw(rf"\PaperMissingFigure{{Figure {name.rsplit('-', 1)[1].upper()} pending}}")
    blocks = [raw(r"\PaperBeginFigure"), anchor(name), contents]
    if caption_block is not None:
        blocks.extend([raw(r"\par\smallskip\small\RaggedRight"), caption_block])
    return [*blocks, raw(r"\PaperEndFigure")]


def image_block(block):
    return block["t"] == "Para" and len(block["c"]) == 1 and block["c"][0]["t"] == "Image"


def column_figure(attributes):
    _, classes, values = attributes
    # The default preserves full-width figures. A Pandoc image attribute
    # can request a column explicitly or describe it as half the text width.
    percent = re.fullmatch(r"(\d+(?:\.\d+)?)%", dict(values).get("width", ""))
    return "column" in classes or (percent is not None and 0 < float(percent[1]) <= 50)


def following_caption(blocks, i, number):
    match = caption(blocks[i + 1], FIGURE_CAPTION) if i + 1 < len(blocks) else None
    return match is not None and match[1] == number


def include_bytes_captions(document, source, figure_dir, paper1, *, final=False):
    """Place caption sidecars and the DC companion before the text audit."""
    if not paper1:
        return
    blocks = document["blocks"]
    has_dc = any(Path(unquote(block["c"][0]["c"][2][0])).stem == BYTES_COMPANION_STEM
                 for block in blocks if image_block(block))

    def add_caption(block, image):
        sidecar = image.with_suffix(".caption.md")
        content = sidecar.read_text(encoding="utf-8").strip() if sidecar.is_file() else ""
        if final and image.is_file() and not content:
            raise BuildError(f"final build refused: missing or empty caption sidecar {sidecar.name}")
        if content:
            block["c"].extend([node("Space", None), *words(content)])
        return block

    def number_rails(inlines, offset=len("Figure ")):
        # Insert the panel letter after the digit, preserving inline formatting.
        for inline in inlines:
            width = len(plain(inline))
            if offset >= width:
                offset -= width
                continue
            kind, text = inline["t"], inline["c"]
            if kind == "Str":
                inline["c"] = text[:offset + 1] + "a" + text[offset + 1:]
            elif kind in {"Code", "Math"}:
                text[1] = text[1][:offset + 1] + "a" + text[1][offset + 1:]
            else:
                number_rails(text[1] if kind in {"Link", "Span", "Quoted"} else text, offset)
            return

    output = []
    i = 0
    while i < len(blocks):
        block = blocks[i]
        i += 1
        output.append(block)
        if not image_block(block):
            continue
        _, alt, (target, _) = block["c"][0]["c"]
        match = FIGURE_CAPTION.match(plain(alt))
        path = Path(unquote(target))
        if not match or path.stem not in BYTES_CAPTION_STEMS:
            continue
        number = match[1]
        image = manuscript_image(source, target, number, figure_dir, paper1)
        if following_caption(blocks, i - 1, number):
            authored = blocks[i]
            i += 1
        else:
            authored = node("Para", [node("Emph", alt)])
        dc = None
        if image.is_file() and number in {"6", "6a"} and path.name == BYTES_FIGURES["6"]:
            companion = quote(str(path.with_name(BYTES_COMPANION)))
            if not has_dc:
                candidate = manuscript_image(source, companion, "6b", figure_dir, paper1)
                if candidate.is_file():
                    dc = candidate
            if number == "6" and (dc is not None or has_dc):
                number_rails(alt)
                # An implicit caption shares its inlines with the alt text.
                inlines = authored["c"]
                if inlines[0]["t"] == "Emph":
                    inlines = inlines[0]["c"]
                if inlines is not alt:
                    number_rails(inlines)
        output.append(add_caption(authored, image))
        if dc is not None:
            alt = words("Figure 6b. Held-out energy at the DC input boundary.")
            output.extend([
                node("Para", [node("Image", [["", [], []], alt, [companion, ""]])]),
                add_caption(node("Para", [node("Emph", alt)]), dc),
            ])
    document["blocks"] = output


def partition(document, source, work, figure_dir, final, env, paper1, *, short=False, short_twocolumn=False):
    blocks = document["blocks"]
    groups = group_tables(blocks)
    if not blocks or blocks[0]["t"] != "Header" or blocks[0]["c"][0] != 1:
        raise BuildError("manuscript must begin with its title")
    title = blocks[0]["c"][2]
    for block in blocks[1:]:
        if block["t"] == "Header":
            block["c"][0] -= 1

    parts = {"main": [], "supplement": []}
    targets = {}
    part = "main"
    appendix_letter = None
    table_rows = {}
    i = 1
    figures = 0
    missing_figures = set(BYTES_FIGURES) if paper1 else set()
    bytes_results = None

    def register(name, owner, *, inline=False):
        if name in targets:
            raise BuildError(f"duplicate cross-reference target {name}")
        targets[name] = owner
        return anchor(name, inline=inline)

    def materialize_anchors(tree, owner):
        if isinstance(tree, list):
            return [materialize_anchors(child, owner) for child in tree]
        if isinstance(tree, dict) and "c" in tree:
            kind, content = tree["t"], tree["c"]
            if kind == "Span" and content[0][1] == ["paper-html-anchor"] and not content[1]:
                return register(content[0][0], owner, inline=True)
            return node(kind, materialize_anchors(content, owner))
        return tree

    def page_breaking(items):
        # Larger ledgers get full-width pages with repeatable table heads.
        return not short_twocolumn and any(
            item["t"] == "Table" and len(list(row_inventory(item["c"]))) >= 8 for item in items
        )

    def table_block(block, opening=(), closing=()):
        index = len(table_rows) + 1
        if short and appendix_letter == "B":
            block["c"][0][1].append(LITERAL_TABLE_QUOTES)
        # The brief's data and control ledgers have four or more fields.
        # Compact tables can use a column regardless of their row count.
        column = short_twocolumn and len(block["c"][2]) <= 3
        table_rows[index] = prepare_table(block["c"], index, short=short, column=column)
        marker = "PaperBeginColumnTable" if column else "PaperBeginTable"
        return [raw(rf"\{marker}{{{index}}}"), *opening, block, *closing, raw(r"\PaperEndTable")]

    while i < len(blocks):
        block = blocks[i]
        kind, content = block["t"], block.get("c")
        if i in groups:
            end, name, supplemental = groups[i]
            owner = "supplement" if supplemental else part
            table_anchor = register(name, owner)
            wide = page_breaking(blocks[i:end])
            if wide:
                parts[owner].append(raw(r"\PaperWideStart"))
            for j in range(i, end - 1):
                item = blocks[j]
                if item["t"] == "Table":
                    opening = [table_anchor] if j == i else []
                    closing = [blocks[end - 1]] if j == end - 2 else []
                    parts[owner].extend(table_block(item, opening, closing))
                else:
                    parts[owner].append(item)
            if wide:
                parts[owner].append(raw(r"\PaperWideEnd"))
            i = end
            continue
        if kind == "Header":
            heading = plain(content[2])
            appendix = re.match(r"^(?:Appendix )?([A-Z](?:\.\d+)*)[. ]", heading)
            section = SECTION_HEADING.match(heading)
            if heading.startswith("Appendix "):
                part = "supplement"
                appendix_letter = appendix[1][0] if appendix else None
            if heading == "References":
                if i + 1 == len(blocks) or blocks[i + 1]["t"] != "OrderedList":
                    raise BuildError("References must contain an ordered list")
                refs = blocks[i + 1]["c"][1]
                if short_twocolumn:
                    # Ship the label with the final reference line, even when
                    # the bibliography crosses a column or page boundary.
                    last_entry = refs[-1][-1]
                    if last_entry["t"] in {"Para", "Plain"}:
                        last_entry["c"].append(raw(r"\label{paper-brief-references-end}", inline=True))
                    else:
                        refs[-1].append(raw(r"\label{paper-brief-references-end}"))
                parts[part].append(raw(r"\begin{thebibliography}{99}"))
                for number, entry in enumerate(refs, 1):
                    parts[part].append(raw(rf"\bibitem{{ref-{number}}}"))
                    parts[part].append(register(label("ref", str(number)), part))
                    parts[part].extend(entry)
                parts[part].append(raw(r"\end{thebibliography}"))
                i += 2
                continue
            if appendix and part == "supplement":
                parts[part].append(register(label("appendix", appendix[1]), part))
            elif section:
                parts[part].append(register(label("section", section[1]), part))
            # An appendix table can be introduced by its heading instead of a trailing caption.
            if (short and i + 1 < len(blocks) and blocks[i + 1]["t"] == "Table"
                    and i + 1 not in groups and (table := TABLE_CAPTION.match(heading))):
                parts[part].append(register(label("table", table[1]), part))
            heading_id = content[1][0]
            if heading_id:
                parts[part].append(register(heading_id, part))
                content[1][0] = ""
        if kind == "Table":
            wide = page_breaking([block])
            opening = [raw(r"\PaperWideStart")] if wide else []
            closing = [raw(r"\PaperWideEnd")] if wide else []
            parts[part].extend([*opening, *table_block(block), *closing])
        elif image_block(block):
            attributes, alt, (path, _) = content[0]["c"]
            match = FIGURE_ALT.match(plain(alt))
            if not match:
                raise BuildError("standalone figure alt text must start with Figure N. or Figure N:")
            number = match[1]
            name = label("figure", number)
            image = manuscript_image(source, path, number, figure_dir, paper1)
            required = "6" if paper1 and number == "6a" else number
            if required in missing_figures and Path(unquote(path)).name != BYTES_FIGURES[required]:
                raise BuildError(f"Figure {number} must reference {BYTES_FIGURES[required]}")
            missing_figures.discard(required)
            if image.is_file():
                filename = name + (".pdf" if image.suffix.lower() == ".svg" else image.suffix.lower())
                stage_image(image, work / filename, work, env)
            elif not final and number in BYTES_FIGURES:
                filename = None
            else:
                raise BuildError(f"manuscript Figure {number} asset is missing")
            register(name, part)
            figures += 1
            if following_caption(blocks, i, number):
                i += 1
                caption_block = blocks[i]
            else:
                caption_block = node("Para", [node("Emph", alt)])
            blocks_for_figure = figure(
                name, filename, caption_block, short=short,
                column=short_twocolumn and column_figure(attributes),
            )
            if paper1 and number == "6a" and Path(unquote(path)).name == BYTES_FIGURES["6"]:
                blocks_for_figure.insert(2, register(label("figure", "6"), part))
            parts[part].extend(blocks_for_figure)
        elif match := caption(block, FIGURE_CAPTION):
            number = match[1]
            if final:
                raise BuildError(f"final build refused: Figure {number} caption needs an image block")
            missing_figures.discard(number)
            name = label("figure", number)
            register(name, part)
            parts[part].extend(figure(name, None, block))
            figures += 1
        else:
            parts[part].append(block)
        if kind == "Header" and plain(content[2]).startswith("7.5 "):
            bytes_results = part, len(parts[part])
        i += 1
    if missing_figures and final:
        missing = ", ".join(sorted(missing_figures))
        raise BuildError(f"final build refused: manuscript needs authored figure blocks for {missing}")
    if missing_figures and bytes_results is not None:
        owner, position = bytes_results
        for number in sorted(missing_figures, reverse=True):
            name = label("figure", number)
            register(name, owner)
            parts[owner][position:position] = figure(name, None)
            figures += 1
    title = materialize_anchors(title, "main")
    parts = {owner: materialize_anchors(blocks, owner) for owner, blocks in parts.items()}
    return title, parts, targets, table_rows, figures


def pending_tables(parts, targets, placeholders):
    for owner, blocks in parts.items():
        for i in reversed(range(len(blocks))):
            # The slot can be wrapped in emphasis or nested inside a paragraph.
            tokens = {token for text in elements(blocks[i], "Str")
                      for token in FILL_TOKEN.findall(text)}
            for token in sorted(tokens & placeholders.keys()):
                fill_id, _ = placeholders[token]
                if fill_id not in PENDING_TABLES:
                    continue
                name = label("table", PENDING_TABLES[fill_id])
                if name not in targets:
                    targets[name] = owner
                    blocks.insert(i, anchor(name))


def expand_range(first, last):
    def endpoint(value):
        prefix, suffix = re.fullmatch(r"(.*?)(\d+|[a-z])", value.lower()).groups()
        return prefix, suffix

    prefix, start = endpoint(first)
    end_prefix, stop = endpoint(last)
    if prefix != end_prefix or start.isdigit() != stop.isdigit():
        raise BuildError("ambiguous cross-reference range; list its members explicitly")
    numeric = start.isdigit()
    low, high = (int(start), int(stop)) if numeric else (ord(start), ord(stop))
    if high <= low or high - low > 100:
        raise BuildError("invalid cross-reference range")
    return (prefix + (str(value) if numeric else chr(value)) for value in range(low, high + 1))


def reference_ids(kind, value):
    pattern = IDENTIFIERS.get(kind, r"\d+")
    for match in re.finditer(rf"({pattern})(?:\s*[–—-]\s*({pattern}))?", value):
        first, end = match.groups()
        if end:
            yield from expand_range(first, end)
        else:
            yield first


REFERENCE_OPAQUE = {"Header", "Code", "CodeBlock", "Math", "RawInline", "RawBlock"}


def inline_runs(items):
    def is_text(item):
        return isinstance(item, dict) and item["t"] in {"Str", "Space", "SoftBreak"}

    i = 0
    while i < len(items):
        if is_text(items[i]):
            end = i + 1
            while end < len(items) and is_text(items[end]):
                end += 1
            yield True, plain(items[i:end])
            i = end
        else:
            yield False, items[i]
            i += 1


def reference_match(match):
    if match["citation"]:
        return "ref", match["citation"]
    kind = next(key for key in IDENTIFIERS if match[key])
    return kind, match[kind + "_ids"]


def reference_target(kind, number, targets):
    name = label(kind, number)
    if kind == "figure" and name not in targets and number[-1].islower():
        parent = label(kind, number[:-1])
        if parent in targets:
            return parent
    return name


def reference_spans(text, pattern, short):
    """Yield local reference matches and, for the rewrite, FILL tokens."""
    end = 0
    external = False
    for match in pattern.finditer(text):
        if short:
            gap = text[end:match.start()]
            external = not FILL_TOKEN.fullmatch(match[0]) and (
                EXTERNAL_REFERENCE_PREFIX.search(gap) or (external and REFERENCE_JOIN.fullmatch(gap))
            )
        end = match.end()
        if not external:
            yield match


def literal_table_quotes(kind, content):
    return kind == "Table" and LITERAL_TABLE_QUOTES in content[0][1]


def expected_reference_links(tree, targets, *, short=False):
    counts = Counter()

    def require(name):
        if name not in targets:
            raise BuildError(f"unresolved cross-reference or citation {name}")
        return name

    def walk(item, literal_quotes=False):
        if isinstance(item, dict):
            kind, content = item["t"], item.get("c")
            if kind == "Link":
                target = content[2][0]
                if target.startswith("#"):
                    counts[require(unquote(target[1:]))] += 1
            elif kind not in REFERENCE_OPAQUE and not (literal_quotes and kind == "Quoted"):
                walk(content, literal_quotes or literal_table_quotes(kind, content))
        elif isinstance(item, list):
            for is_text, child in inline_runs(item):
                if not is_text:
                    walk(child, literal_quotes)
                    continue
                for match in reference_spans(child, REFERENCE, short):
                    kind, value = reference_match(match)
                    for number in reference_ids(kind, value):
                        require(reference_target(kind, number, targets))
                    counts.update(reference_target(kind, number, targets) for number in re.findall(
                        IDENTIFIERS.get(kind, r"\d+"), value,
                    ))

    walk(tree)
    return counts


def rewrite(tree, targets, owner, single_pdf, placeholders, source, repo, revision, no_repo_links, *, short=False):
    def link(name, text):
        if targets[name] == owner or single_pdf:
            return [raw(rf"\hyperlink{{{name}}}{{", inline=True), *text, raw("}", inline=True)]
        pdf = "paper1" if targets[name] == "main" else "paper1-supplement"
        return [raw(rf"\href{{{pdf}.pdf\#{name}}}{{", inline=True), *text, raw("}", inline=True)]

    def prose(text, in_table, literal=False):
        result = []
        pos = 0
        spans = FILL_TOKEN if literal else PROSE_SPAN
        for match in reference_spans(text, spans, short):
            result.extend(words(text[pos:match.start()], in_table=in_table, short=short))
            pos = match.end()
            if match[0] in placeholders:
                fill_id, description = placeholders[match[0]]
                result.extend([raw(r"\PaperFillSlot{", inline=True),
                               *words(f"[FILL: {fill_id}]"), raw("}", inline=True)])
                if description:
                    result.extend(words(" " + description, in_table=in_table, short=short))
                continue
            kind, value = reference_match(match)
            # Put each written endpoint (or citation number) on its own link.
            pattern = IDENTIFIERS.get(kind, r"\d+")
            head = match[0][:-len(value)]
            result.extend(words(head))
            cursor = 0
            for number in re.finditer(pattern, value):
                result.extend(words(value[cursor:number.start()]))
                result.extend(link(reference_target(kind, number[0], targets), words(number[0])))
                cursor = number.end()
            result.extend(words(value[cursor:]))
        result.extend(words(text[pos:], in_table=in_table, short=short))
        return result

    def wrapped_code(text):
        chunks = re.findall(r"[^\s._/:+\-]{1,12}[._/:+\-]?|[._/:+\-]|\s+", text)
        output = [raw(r"\texttt{", inline=True)]
        for i, chunk in enumerate(chunks):
            if i:
                output.append(raw(r"\allowbreak{}", inline=True))
            output.extend(words(chunk))
        return [*output, raw("}", inline=True)]

    def heading_scripts(inlines):
        output = []
        for item in inlines:
            if item["t"] == "Str" and SCRIPT_RUN.search(item["c"]):
                for i, chunk in enumerate(SCRIPT_RUN.split(item["c"])):
                    if i % 2:
                        kind = next(kind for kind, mapping in SCRIPT_CHARACTERS.items() if ord(chunk[0]) in mapping)
                        output.append(node(kind, [node("Str", chunk.translate(SCRIPT_CHARACTERS[kind]))]))
                    elif chunk:
                        output.append(node("Str", chunk))
            elif item["t"] in {"Emph", "Strong"}:
                output.append(node(item["t"], heading_scripts(item["c"])))
            else:
                output.append(item)
        return output

    def walk(item, in_table=False, literal_quotes=False, literal=False):
        if isinstance(item, dict):
            kind, content = item["t"], item.get("c")
            if kind == "Link":
                if literal:
                    return walk(content[1], in_table, literal_quotes, literal)
                target = content[2][0]
                if target.startswith("#"):
                    return link(unquote(target[1:]), content[1])
                if short and relative_target(target):
                    if no_repo_links:
                        return content[1]
                elif not short and not re.match(r"^(?:https?://|mailto:)", target):
                    if no_repo_links:
                        return content[1]
                    path = (source.parent / unquote(target.partition("#")[0])).resolve()
                    if repo is None or revision is None:
                        raise BuildError("a repository-relative link needs a committed manuscript revision")
                    if not path.is_relative_to(repo):
                        raise BuildError("relative link leaves the repository")
                    repo_path = quote(path.relative_to(repo).as_posix())
                    url = f"https://github.com/mpmdw/JouleWise/blob/{revision}/{repo_path}"
                    if "#" in target:
                        url += "#" + target.partition("#")[2]
                    content[2][0] = url
                return item
            if kind == "Header":
                # Headings are not linked, but their Unicode sub- and superscripts are typeset as in
                # running text: the bold heading font has no glyphs for them (Appendix L's "E₁" headings).
                return node(kind, [*content[:2], heading_scripts(content[2])])
            if kind in REFERENCE_OPAQUE:
                return item
            if "c" in item:
                return node(kind, walk(content, in_table or kind == "Table",
                                       literal_quotes or literal_table_quotes(kind, content),
                                       literal or (literal_quotes and kind == "Quoted")))
            return item
        if not isinstance(item, list):
            return item
        output = []
        for is_text, child in inline_runs(item):
            if is_text:
                output.extend(prose(child, in_table, literal))
            else:
                if isinstance(child, dict) and child["t"] == "Code":
                    output.extend(wrapped_code(child["c"][1]))
                    continue
                rendered = walk(child, in_table, literal_quotes, literal)
                if isinstance(child, dict) and child["t"] == "Link" and isinstance(rendered, list):
                    output.extend(rendered)
                else:
                    output.append(rendered)
        return output

    return walk(tree)


def leaf_text(item):
    if isinstance(item, list):
        for child in item:
            yield from leaf_text(child)
    elif isinstance(item, dict):
        kind, content = item["t"], item.get("c")
        if kind in {"Para", "Plain", "CodeBlock"}:
            yield plain(item)
        elif kind == "Header":
            yield plain(content[2])
        elif kind == "DefinitionList":
            for term, definitions in content:
                yield plain(term)
                yield from leaf_text(definitions)
        elif kind == "RawBlock" and content == ["latex", r"\begin{thebibliography}{99}"]:
            yield "References"
        else:
            yield from leaf_text(content)


def text_inventory(tree, placeholders):
    """Count authored text blocks after whitespace and script normalization."""
    def fill_text(match):
        fill_id, description = placeholders[match[0]]
        return f"[FILL: {fill_id}] {description}"

    result = Counter()
    for string in leaf_text(tree):
        string = FILL_TOKEN.sub(fill_text, string) if placeholders else string
        for mapping in SCRIPT_CHARACTERS.values():
            string = string.translate(mapping)
        normalized = re.sub(r"\s+", "", string)
        if normalized:
            result[normalized] += 1
    return result


def source_text_inventory(blocks, placeholders):
    visible = []
    for i, block in enumerate(blocks):
        if image_block(block):
            match = FIGURE_ALT.match(plain(block))
            if match and following_caption(blocks, i, match[1]):
                # The visible paragraph supersedes the image's accessibility text.
                continue
        visible.append(block)
    return text_inventory(visible, placeholders)


def short_word_counts(blocks):
    """Count the abstract and numbered main text before the bibliography."""
    counts = {"main_text_words": 0, "abstract_words": 0}
    part = None
    for block in blocks[1:]:
        if block["t"] == "Header":
            heading = plain(block["c"][2])
            if heading == "References" or heading.startswith("Appendix "):
                break
            if heading == "Abstract" and part != "main_text_words":
                part = "abstract_words"
                continue
            if SECTION_HEADING.match(heading):
                part = "main_text_words"
            elif part == "abstract_words":
                part = None
        if part is None or block["t"] == "Table" or image_block(block) or caption(block, FIGURE_CAPTION):
            continue
        for string in leaf_text(block):
            visible = MASKED_MARKER.sub(" ", FILL_TOKEN.sub(" ", string))
            # Typesetting commands such as \mathrm are not printed words.
            visible = re.sub(r"\\[A-Za-z]+", " ", visible)
            counts[part] += len(WORD.findall(visible))
    return counts


MAIN_TEXT_DEFINITION = (
    "From the first numbered section heading through the line before References. "
    "Excludes the abstract, table rows, figure captions and appendix. "
    "Masked markers count as zero words and decimal numbers count as one word."
)


def mark_text_blocks(blocks):
    """Put a deferred shipout marker in each visible paragraph and table cell."""
    count = 0
    for kind in ("Para", "Plain"):
        for inlines in elements(blocks, kind):
            if plain(inlines).strip():
                count += 1
                inlines.append(raw(rf"\PaperTextBlock{{{count}}}", inline=True))
    return set(range(1, count + 1))


TABLE_START = r"\\PaperBegin(Column)?Table\{(\d+)\}"
TABLE_BLOCK = re.compile(TABLE_START + r"\s*(.*?)\\PaperEndTable", re.S)


def lay_out_tex(tex, two_columns, expected, *, short=False):
    seen = Counter()

    def replace(match):
        column, index, table = match.groups()
        seen[int(index)] += 1
        table = table.replace(r"\raggedright", r"\RaggedRight")
        if short:
            table = table.replace(r"\begin{minipage}[b]{\linewidth}", r"\begin{minipage}[t]{\linewidth}")
        wide = tex.rfind(r"\PaperWideStart", 0, match.start()) > tex.rfind(r"\PaperWideEnd", 0, match.start())
        if not two_columns or wide:
            return "\\begingroup\\small\n" + table + "\\endgroup"
        # Pandoc's repeated longtable head/foot cannot run in two columns.
        # A tabular float keeps all rows, the head and the booktabs rules.
        table, count = re.subn(r"\\begin\{longtable\}(?:\[[^\]]*\])?", r"\\begin{tabular}", table)
        if count != 1 or "\\end{longtable}" not in table:
            raise BuildError("unexpected Pandoc LaTeX table structure")
        table = re.sub(r"\\endhead\s*\\bottomrule\\noalign\{\}\s*\\endlastfoot", "", table)
        # Older Pandoc uses columnwidth for p columns, even in a table* float.
        if not column:
            table = table.replace(r"\columnwidth", r"\textwidth")
        table = table.replace("\\end{longtable}", "\\bottomrule\\end{tabular}")
        if re.search(r"\\end(?:firsthead|head|foot|lastfoot)", table):
            raise BuildError("unexpected Pandoc LaTeX repeated table head or foot")
        name, placement = ("table", "!htbp") if column else ("table*", "!tp")
        return f"\\begin{{{name}}}[{placement}]\n\\centering\\footnotesize\n{table}\\end{{{name}}}"

    result = TABLE_BLOCK.sub(replace, tex)
    if seen != Counter(expected):
        raise BuildError("LaTeX table inventory differs from the manuscript")
    result = re.sub(r"\\PaperWideEnd\s*\\PaperWideStart", "", result)
    result = result.replace(r"\PaperWideStart", r"\onecolumn" if two_columns else "").replace(
        r"\PaperWideEnd", r"\twocolumn" if two_columns else "",
    )
    opening = r"\begin{figure*}[!tp]" if two_columns else r"\begin{figure}[!htbp]"
    closing = r"\end{figure*}" if two_columns else r"\end{figure}"
    return (result.replace(r"\PaperBeginFigure", opening + r"\centering")
            .replace(r"\PaperEndFigure", closing)
            .replace(r"\PaperBeginColumnFigure", r"\begin{figure}[!htbp]\centering")
            .replace(r"\PaperEndColumnFigure", r"\end{figure}"))


def compile_pdf(name, tex, work, expected_rows, expected_blocks, env):
    tex_path = work / f"{name}.tex"
    tex_path.write_text(tex, encoding="utf-8")
    for _ in range(2):
        command("xelatex", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape",
                tex_path.name, cwd=work, env=env)
    log = (work / f"{name}.log").read_text(encoding="utf-8", errors="replace")
    errors = re.findall(
        r"(?im)^.*?(undefined (?:references|citations)|(?:reference|citation).*?undefined"
        r"|Missing character:|Float too large|destination with the same identifier"
        r"|has been referenced but does not exist|Overfull \\vbox)", log,
    )
    if errors:
        counts = Counter("undefined reference or citation" if "undefined" in error.lower()
                         else error for error in errors)
        raise BuildError(f"{name} TeX checks failed: {dict(counts)}")
    aux = (work / f"{name}.aux").read_text(encoding="utf-8")
    rendered = {(int(table), int(row))
                for table, row in re.findall(r"\\PaperRenderedRow\{(\d+)\}\{(\d+)\}", aux)}
    if rendered != expected_rows:
        raise BuildError(f"{name} PDF table row mismatch: {len(expected_rows - rendered)} missing,"
                         f" {len(rendered - expected_rows)} extra")
    rendered_blocks = {int(block) for block in re.findall(r"\\PaperRenderedBlock\{(\d+)\}", aux)}
    if rendered_blocks != expected_blocks:
        raise BuildError(f"{name} PDF text block mismatch: {len(expected_blocks - rendered_blocks)} missing,"
                         f" {len(rendered_blocks - expected_blocks)} extra")
    return aux


def brief_page_counts(aux, total_pages, has_appendix):
    def label_page(name):
        matches = re.findall(rf"(?m)^\\newlabel\{{paper-brief-{name}\}}\{{\{{[^{{}}]*\}}\{{(\d+)\}}", aux)
        if len(matches) != 1:
            raise BuildError(f"expected one PDF page label for {name}")
        return int(matches[0])

    references_end = label_page("references-end")
    appendix_start = label_page("appendix-start") if has_appendix else None
    # The appendix starts after a clearpage. Count every flushed body
    # float, including any float-only pages after the last reference.
    body_pages = appendix_start - 1 if has_appendix else total_pages
    if not 1 <= references_end <= body_pages <= total_pages or (
        has_appendix and appendix_start > total_pages
    ):
        raise BuildError("inconsistent brief PDF page labels")
    return {"body_pages": body_pages, "references_end_page": references_end,
            "appendix_start_page": appendix_start}


def check_pdfs(work, names, targets, expected_links, *, repository_urls=()):
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise BuildError("pypdf is required to check PDF pages and destinations") from exc
    readers = {name: PdfReader(work / name) for name in names}
    destinations = {name: reader.named_destinations for name, reader in readers.items()}
    for target, name in targets.items():
        if target not in destinations[name]:
            raise BuildError(f"{name} is missing PDF destination {target}")
    for name, reader in readers.items():
        if not len(reader.pages):
            raise BuildError(f"{name} has no pages")
        rendered_links = Counter()
        rendered_urls = set()
        for page in reader.pages:
            annotations = page["/Annots"] if "/Annots" in page else ()
            for entry in annotations:
                annotation = entry.get_object()
                action = annotation["/A"] if "/A" in annotation else {}
                kind = action.get("/S")
                if kind == "/URI":
                    rendered_urls.add(action.get("/URI"))
                    continue
                if kind == "/GoTo":
                    dest, target_pdf = action.get("/D"), name
                elif kind == "/GoToR":
                    dest, target_pdf = action.get("/D"), action.get("/F")
                else:
                    dest, target_pdf = annotation.get("/Dest"), name
                if isinstance(dest, str):
                    if dest not in destinations.get(target_pdf, {}):
                        raise BuildError(f"{name} has an unresolved PDF link to {target_pdf} destination {dest}")
                    if targets.get(dest) == target_pdf:
                        rendered_links[dest] += 1
        missing = expected_links[name] - rendered_links
        if missing:
            raise BuildError(f"{name} lost {sum(missing.values())} cross-reference or citation link(s)")
        missing_urls = set(repository_urls) - rendered_urls
        if missing_urls:
            raise BuildError(f"{name} lost {len(missing_urls)} repository link destination(s)")
    return {name: len(reader.pages) for name, reader in readers.items()}


def source_revision(source, original):
    def git(cwd, *args, data=None):
        result = subprocess.run(
            ["git", *args], cwd=cwd, input=data, capture_output=True, check=False,
        )
        return result.stdout.decode("utf-8").strip() if not result.returncode else ""

    root = git(source.parent, "rev-parse", "--show-toplevel") if shutil.which("git") else ""
    if not root:
        return None, None, "0", None
    repo = Path(root).resolve()
    relative = source.relative_to(repo).as_posix()
    revision_line = git(repo, "log", "-1", "--format=%H %ct", "--", relative)
    if not revision_line:
        return repo, None, "0", True
    revision, epoch = revision_line.split()
    committed = git(repo, "rev-parse", "--verify", f"{revision}:{relative}")
    dirty = committed != git(repo, "hash-object", "--stdin", data=original)
    return repo, revision, epoch, dirty


def relative_target(target):
    return target and not target.startswith("#") and not urlsplit(target).scheme and not target.startswith("//")


def declared_revision(document, original):
    """Read an optional source pin from front matter or Appendix D."""
    declarations = []
    front_matter = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|$)", original, re.S)
    if front_matter and "Source revision" in document["meta"]:
        # Read the scalar as written so a digit-only Git ID is never treated as a number by YAML.
        declarations.extend(value.strip().strip("'\"") for value in
                            re.findall(r"(?m)^Source revision:[ \t]*(.*)$", front_matter[1]))
    in_scope = True
    for block in document["blocks"]:
        kind, content = block["t"], block.get("c")
        if kind == "Header" and content[0] <= 2:
            in_scope = content[0] == 1 or bool(re.match(r"Appendix D(?:[. ]|$)", plain(content[2])))
        if in_scope and kind in {"Para", "Plain"}:
            text = "".join("\n" if inline["t"] in {"SoftBreak", "LineBreak"} else plain(inline)
                           for inline in content)
            declarations.extend(re.findall(r"(?m)^Source revision:[ \t]*(.*)$", text))
    if len(declarations) > 1:
        raise BuildError("declare Source revision once, in front matter or Appendix D")
    if declarations and not REVISION_SHA.fullmatch(declarations[0]):
        raise BuildError("Source revision must be a 40-hex commit SHA")
    return declarations[0].lower() if declarations else None


def link_error(original, source, target, reason):
    # Use source positions only for diagnostics. The regular Markdown reader
    # remains authoritative for the text, table and figure inventories.
    positioned = json.loads(command("pandoc", "-f", "commonmark_x+sourcepos", "-t", "json",
                                    data=original, input_mode=True))
    for attrs, _, (url, _) in elements(positioned["blocks"], "Link"):
        pos = dict(attrs[2]).get("data-pos")
        if pos and unquote(url) == unquote(target):
            return BuildError(f"{source}:{pos.partition(':')[0]}: link {target!r} {reason}")
    # The readers differ on some extensions, including some pipe-table cells.
    line = next((i for i, text in enumerate(original.splitlines(), 1)
                 if unquote(target) in unquote(text)), "unknown line")
    return BuildError(f"{source}:{line}: link {target!r} {reason}")


def pin_short_links(document, original, source, repo, requested):
    declared = declared_revision(document, original)
    links = [link[2] for link in elements(document["blocks"], "Link") if relative_target(link[2][0])]
    if not links and requested is None and declared is None:
        return None, set()
    if repo is None:
        raise BuildError("repository links and source revision need a Git checkout")
    built = command("git", "rev-parse", "--verify", "HEAD^{commit}", cwd=repo).strip()
    revision = declared or requested or built
    if command("git", "cat-file", "-t", revision, cwd=repo).strip() != "commit":
        raise BuildError("Source revision must identify a commit")

    paths = {}
    for target, _ in links:
        parts = urlsplit(target)
        relative = unquote(parts.path)
        path = posixpath.normpath(posixpath.join(source.parent.relative_to(repo).as_posix(), relative))
        if path == ".." or path.startswith(("../", "/")) or any(c in path for c in "\r\n\0"):
            raise link_error(original, source, target, "is outside the repository or has an invalid path")
        paths[target] = path
    for commit in dict.fromkeys((built, revision)):
        if not paths:
            break
        unique = list(dict.fromkeys(paths.values()))
        objects = command("git", "cat-file", "--batch-check=%(objecttype)", cwd=repo,
                          data="".join(f"{commit}:{path}\n" for path in unique)).splitlines()
        tracked = {path for path, kind in zip(unique, objects) if kind == "blob"}
        for target, path in paths.items():
            if path not in tracked:
                raise link_error(original, source, target, f"does not name a file at {commit}")

    urls = set()
    for link in links:
        parts = urlsplit(link[0])
        path = quote(paths[link[0]])
        url = parts._replace(scheme="https", netloc="github.com",
                             path=f"/mpmdw/JouleWise/blob/{revision}/{path}").geturl()
        link[0] = url
        urls.add(url)
    return revision, urls


def build(args):
    source = args.source.resolve()
    paper1 = args.paper1 or source.name == PAPER.name
    short = args.short_paper or source.name == SHORT_PAPER.name
    if paper1 and short:
        raise BuildError("the full and short Paper 1 profiles are mutually exclusive")
    if short and args.figure_dir is not None:
        raise BuildError("--figure-dir is for the full Paper 1 BYTES assets")
    if not short and args.source_revision is not None:
        raise BuildError("--source-revision is for the short Paper 1 profile")
    name = SHORT_PAPER.stem if short else PAPER.stem
    two_columns = args.layout == "twocolumn"
    split = two_columns and not short
    short_twocolumn = short and two_columns
    # Invalidate the previous edition before validation. These exact filenames
    # are reserved for the builder in its dedicated output directory.
    for filename in ("render-report.json", f"{name}.pdf", f"{name}-supplement.pdf"):
        (args.output_dir / filename).unlink(missing_ok=True)
    original = source.read_bytes()
    manuscript = original.decode("utf-8")
    document, placeholders, refs, source_tables = read_source(manuscript, args.final)
    include_bytes_captions(document, source, args.figure_dir, paper1, final=args.final)
    word_counts = short_word_counts(document["blocks"]) if short else {}
    if short:
        print(f"Short paper main text: {word_counts['main_text_words']} words. {MAIN_TEXT_DEFINITION}",
              file=sys.stderr)
        print(f"Short paper abstract: {word_counts['abstract_words']} words", file=sys.stderr)
    source_text = source_text_inventory(document["blocks"], placeholders)
    repo, revision, default_epoch, dirty = source_revision(source, original)
    link_revision, repository_urls = None, set()
    if short and not args.no_repo_links:
        link_revision, repository_urls = pin_short_links(document, manuscript, source, repo, args.source_revision)
    epoch = os.environ.get("SOURCE_DATE_EPOCH", default_epoch)
    if not re.fullmatch(r"[0-9]+", epoch):
        raise BuildError("SOURCE_DATE_EPOCH must be a nonnegative integer")
    env = {**os.environ, "SOURCE_DATE_EPOCH": epoch, "FORCE_SOURCE_DATE": "1"}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="paper1-") as tmp:
        work = Path(tmp)
        title, parts, targets, rows, figures = partition(
            document, source, work, args.figure_dir, args.final, env, paper1,
            short=short, short_twocolumn=short_twocolumn,
        )
        if source_tables != len(rows):
            raise BuildError("table inventory changed while splitting the manuscript")
        pending_tables(parts, targets, placeholders)
        if len([name for name in targets if name.startswith("paper-ref-")]) != refs:
            raise BuildError("bibliography entry inventory changed during conversion")

        editions = {"main": name}
        has_appendix = bool(parts["supplement"])
        if split:
            editions["supplement"] = f"{name}-supplement"
        elif has_appendix:
            parts["main"].append(raw(r"\clearpage"))
            if short_twocolumn:
                parts["main"].append(raw(r"\label{paper-brief-appendix-start}"))
            parts["main"].extend(parts["supplement"])
        expected_targets = {
            target: editions[owner if split else "main"] + ".pdf"
            for target, owner in targets.items()
        }

        printed_fills = 0
        rendered_text = text_inventory(node("Plain", title), {})
        expected_links = {}
        shipped_text_blocks = 0
        table_layout = {"short": True} if short else {}
        for owner, name in editions.items():
            blocks = parts[owner]
            if not blocks:
                raise BuildError(f"{owner} has no content")
            expected_links[name + ".pdf"] = expected_reference_links(blocks, targets, short=short)
            prepared = rewrite(
                blocks, targets, owner, not split, placeholders,
                source, repo, revision, args.no_repo_links, short=short,
            )
            rendered_text.update(text_inventory(prepared, {}))
            text_markers = mark_text_blocks(prepared)
            shipped_text_blocks += len(text_markers)
            subtitle = args.supplement_title or ("Supplement" if not args.final else "")
            meta = {
                "title": node("MetaInlines", title),
                "author": node("MetaInlines", words(args.author)),
                "twocolumn": node("MetaBool", two_columns and owner == "main"),
                "short-paper": node("MetaBool", short),
                "supplement-title": node("MetaInlines", words(subtitle if owner == "supplement" else "")),
                "draft": node("MetaBool", not args.final),
            }
            converted = {**document, "blocks": prepared, "meta": meta}
            tex = command("pandoc", "-f", "json", "-t", "latex", "--standalone", "--wrap=none",
                          "--template", str(BUILD / "paper1.tex"), data=json.dumps(converted), input_mode=True)
            printed_fills += tex.count(r"\PaperFillSlot{")
            table_indices = {int(match[2]) for block in blocks if block["t"] == "RawBlock"
                             if (match := re.fullmatch(TABLE_START, block["c"][1]))}
            tex = lay_out_tex(tex, meta["twocolumn"]["c"], table_indices, **table_layout)
            expected_rows = {(index, row) for index in table_indices for row in range(1, rows[index] + 1)}
            aux = compile_pdf(name, tex, work, expected_rows, text_markers, env)

        if printed_fills != len(placeholders):
            raise BuildError("a draft FILL marker was lost during conversion")
        if source_text != rendered_text:
            missing = sum((source_text - rendered_text).values())
            extra = sum((rendered_text - source_text).values())
            raise BuildError(f"manuscript text audit found {missing} missing and {extra} extra blocks")
        names = [name + ".pdf" for name in editions.values()]
        pages = check_pdfs(work, names, expected_targets, expected_links, repository_urls=repository_urls)
        report = {"layout": args.layout, "draft": not args.final, "pages": pages,
                  "tables": len(rows), "table_rows": sum(rows.values()), "figures": figures,
                  "bibliography_entries": refs, "cross_reference_targets": len(targets),
                  "cross_reference_links": sum(sum(links.values()) for links in expected_links.values()),
                  "text_blocks": sum(source_text.values()), "shipped_text_blocks": shipped_text_blocks,
                  "fills": len(placeholders),
                  "source_sha256": sha256(original).hexdigest(),
                  "source_revision": revision, "source_dirty": dirty, "source_date_epoch": int(epoch),
                  "tool_versions": {
                      tool: command(tool, "--version").splitlines()[0]
                      for tool in ("pandoc", "xelatex")
                  },
                  "pdf_sha256": {name: sha256((work / name).read_bytes()).hexdigest() for name in names}}
        if short:
            report.update(word_counts, main_text_definition=MAIN_TEXT_DEFINITION,
                          repository_link_revision=link_revision,
                          repository_link_destinations=len(repository_urls))
        if short_twocolumn:
            report.update(brief_page_counts(aux, pages[names[0]], has_appendix))
        for name in names:
            shutil.copyfile(work / name, args.output_dir / name)
        report_file = args.output_dir / "render-report.json"
        report_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=PAPER)
    parser.add_argument("--layout", choices=("twocolumn", "arxiv"), required=True)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--figure-dir", type=Path, help="directory with reviewed BYTES figure PDFs and .caption.md sidecars")
    parser.add_argument("--author", default="", help="optional author line for the title")
    parser.add_argument("--supplement-title", default="", help="approved subtitle for the standalone supplement")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--paper1", action="store_true", help="apply the Paper 1 figure requirements to a renamed copy")
    profile.add_argument("--short-paper", action="store_true", help="build a renamed short manuscript as one PDF")
    parser.add_argument("--source-revision", help="40-hex commit for short-paper repository links (default: built HEAD)")
    parser.add_argument("--no-repo-links", action="store_true", help="print repository-relative link text without URLs")
    parser.add_argument("--final", action="store_true", help="refuse unfilled drafts")
    args = parser.parse_args(argv)
    if args.source_revision is not None:
        if not REVISION_SHA.fullmatch(args.source_revision):
            parser.error("--source-revision must be a 40-hex commit SHA")
        args.source_revision = args.source_revision.lower()
    if args.output_dir is None:
        args.output_dir = BUILD / "out" / args.layout
        if args.short_paper or args.source.resolve().name == SHORT_PAPER.name:
            args.output_dir /= "short"
    try:
        build(args)
    except (BuildError, OSError) as exc:
        print(f"paper PDF error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
