"""Build the Paper 1 manuscript and check the resulting PDF structure."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote, unquote

from check_markdown import _table_defects

BUILD = Path(__file__).resolve().parent
PAPER = BUILD.parent / "paper1" / "paper1.md"
REPO = BUILD.parents[2]
READER = "markdown+tex_math_single_backslash-raw_tex-implicit_figures-simple_tables-multiline_tables-grid_tables"
COMMENT = re.compile(r"<!--.*?-->", re.S)
FILL = re.compile(r"\{\{FILL:\s*([\w-]+)\s*(?:\\?\|\s*(.*?))?\}\}", re.S)
FILL_START = re.compile(r"\{\{\s*FILL\b", re.I)
FILL_TOKEN = re.compile(r"JWPaperFill\d+End")
BRANCH_WRAPPER = re.compile(
    r"\[\s*(?:END\s+)?BRANCH\b|^\s*\*{1,2}BRANCH\b|\bEND\s+BRANCH\b",
    re.I | re.M,
)
BYTES_FIGURES = {"6": "bytes-h1.pdf", "7": "bytes-h2.pdf"}
PENDING_TABLES = {"P1-BY-TABLE": "8", "P1-BY-H1-TABLE": "9", "P1-BY-H2-TABLE": "10"}
IDENTIFIERS = {
    "table": r"[Ss]?\d+[a-z]?",
    "figure": r"[Bb]?\d+",
    "section": r"\d+(?:\.\d+)*",
    "appendix": r"[A-Z](?:\.\d+)*",
}
REFERENCE = re.compile(
    r"\b(?:" + "|".join(
        rf"(?P<{kind}>(?:{kind.title()}s?|Appendices)\s+(?P<{kind}_ids>{pattern}"
        rf"(?:(?:\s*(?:,|–|—|-)\s*|\s+and\s+){pattern})*))"
        if kind == "appendix" else
        rf"(?P<{kind}>{kind.title()}s?\s+(?P<{kind}_ids>{pattern}"
        rf"(?:(?:\s*(?:,|–|—|-)\s*|\s+and\s+){pattern})*))"
        for kind, pattern in IDENTIFIERS.items()
    ) + r")(?![\w]|\.\d)|(?P<citation>\[\d+(?:\s*[,–—-]\s*\d+)*\])"
)
SCRIPT_CHARACTERS = {
    "Superscript": str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ", "0123456789+−n"),
    "Subscript": str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋ᵢ", "0123456789+−i"),
}
SCRIPT_RUN = re.compile(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ]+|[₀₁₂₃₄₅₆₇₈₉₊₋ᵢ]+)")
TABLE_CAPTION = re.compile(r"^Table ([Ss]?\d+[a-z]?)\.")
FIGURE_CAPTION = re.compile(r"^Figure ([Bb]?\d+)\.")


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
                    "Superscript", "Subscript", "SmallCaps"}:
            return plain(content)
        if kind in {"Link", "Span", "Image", "Quoted"}:
            return plain(content[1])
        if kind in {"Code", "CodeBlock", "Math"}:
            return content[1]
    return ""


def words(string, *, in_table=False):
    def wrap_word(word):
        if not in_table:
            return [node("Str", word)]
        # Break long model names, IDs and reason codes at their punctuation.
        # Retain a decimal point with the digits it separates.
        chunks = re.split(r"(?<=[_/:,;])|(?<=[.-])(?=[A-Za-z])", word)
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


def anchor(name):
    return raw(r"\hypertarget{" + name + "}{}")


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


def prepare_table(table, index):
    columns = table[2]
    # Make all columns wrap, giving descriptive first/last columns more space.
    weights = [1.0] * len(columns)
    if len(columns) > 1:
        weights[0] = 1.35
        weights[-1] = 1.35
    total = sum(weights)
    for column, weight in zip(columns, weights):
        column[1] = node("ColWidth", weight / total)

    rows = list(row_inventory(table))
    for number, row in enumerate(rows, 1):
        blocks = row[1][0][4]
        marker = raw(rf"\PaperTableRow{{{index}}}{{{number}}}", inline=True)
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


def manuscript_image(source, target, number, figure_dir):
    figures = ((source.parent / "figures").resolve(), (source.parent.parent / "figures").resolve())
    path = (source.parent / unquote(target)).resolve()
    if source == PAPER and not any(path.is_relative_to(root) for root in figures):
        raise BuildError("manuscript image is outside the paper figure directories")
    if source != PAPER and not path.is_relative_to(source.parent):
        raise BuildError("fixture image is outside the source directory")
    if figure_dir is not None and BYTES_FIGURES.get(number) == path.name:
        path = figure_dir / path.name
    return path


def figure(name, image, caption_block=None):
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


def following_caption(blocks, i, number):
    match = caption(blocks[i + 1], FIGURE_CAPTION) if i + 1 < len(blocks) else None
    return match is not None and match[1] == number


def partition(document, source, work, figure_dir, final, env):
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
    table_rows = {}
    i = 1
    figures = 0
    missing_figures = set(BYTES_FIGURES) if source == PAPER else set()
    bytes_results = None

    def register(name, owner):
        if name in targets:
            raise BuildError(f"duplicate cross-reference target {name}")
        targets[name] = owner
        return anchor(name)

    def table_block(block, opening=(), closing=()):
        index = len(table_rows) + 1
        table_rows[index] = prepare_table(block["c"], index)
        return [raw(rf"\PaperBeginTable{{{index}}}"), *opening, block, *closing, raw(r"\PaperEndTable")]

    while i < len(blocks):
        block = blocks[i]
        kind, content = block["t"], block.get("c")
        if i in groups:
            end, name, supplemental = groups[i]
            owner = "supplement" if supplemental else part
            table_anchor = register(name, owner)
            # The kept-unit ledger and replication panels can span pages.
            wide = name in {"paper-table-1", "paper-table-6", "paper-table-6a"}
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
            section = re.match(r"^(\d+(?:\.\d+)*)[. ]", heading)
            if heading.startswith("Appendix "):
                part = "supplement"
            if heading == "References":
                if i + 1 == len(blocks) or blocks[i + 1]["t"] != "OrderedList":
                    raise BuildError("References must contain an ordered list")
                refs = blocks[i + 1]["c"][1]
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
            heading_id = content[1][0]
            if heading_id:
                parts[part].append(register(heading_id, part))
                content[1][0] = ""
        if kind == "Table":
            parts[part].extend(table_block(block))
        elif image_block(block):
            _, alt, (path, _) = content[0]["c"]
            match = FIGURE_CAPTION.match(plain(alt))
            if not match:
                raise BuildError("standalone figure alt text must start with Figure N.")
            number = match[1]
            name = label("figure", number)
            image = manuscript_image(source, path, number, figure_dir)
            if number in missing_figures and Path(unquote(path)).name != BYTES_FIGURES[number]:
                raise BuildError(f"Figure {number} must reference {BYTES_FIGURES[number]}")
            missing_figures.discard(number)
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
            parts[part].extend(figure(name, filename, caption_block))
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


def rewrite(tree, targets, owner, layout, placeholders, source, revision, expected_links):
    def link(name, text):
        if name not in targets:
            raise BuildError(f"unresolved cross-reference or citation {name}")
        expected_links[name] += 1
        if targets[name] == owner or layout == "arxiv":
            return [raw(rf"\hyperlink{{{name}}}{{", inline=True), *text, raw("}", inline=True)]
        pdf = "paper1" if targets[name] == "main" else "paper1-supplement"
        return [raw(rf"\href{{{pdf}.pdf\#{name}}}{{", inline=True), *text, raw("}", inline=True)]

    def prose(text, in_table):
        result = []
        pos = 0
        spans = re.compile(FILL_TOKEN.pattern + "|" + REFERENCE.pattern)
        for match in spans.finditer(text):
            result.extend(words(text[pos:match.start()], in_table=in_table))
            pos = match.end()
            if match[0] in placeholders:
                fill_id, description = placeholders[match[0]]
                result.extend([raw(r"\PaperFillSlot{", inline=True),
                               *words(f"[FILL: {fill_id}]"), raw("}", inline=True)])
                if description:
                    result.extend(words(" " + description, in_table=in_table))
                continue
            kind = next(key for key in IDENTIFIERS if match[key]) if not match["citation"] else "ref"
            value = match["citation"] if kind == "ref" else match[kind + "_ids"]
            names = [label(kind, number) for number in reference_ids(kind, value)]
            for name in names:
                if name not in targets:
                    raise BuildError(f"unresolved cross-reference or citation {name}")
            # Put each written endpoint (or citation number) on its own link.
            pattern = IDENTIFIERS.get(kind, r"\d+")
            head = match[0][:-len(value)]
            result.extend(words(head))
            cursor = 0
            for number in re.finditer(pattern, value):
                result.extend(words(value[cursor:number.start()]))
                result.extend(link(label(kind, number[0]), words(number[0])))
                cursor = number.end()
            result.extend(words(value[cursor:]))
        result.extend(words(text[pos:], in_table=in_table))
        return result

    def wrapped_code(text):
        chunks = re.findall(r"[^\s._/:+\-]{1,12}[._/:+\-]?|[._/:+\-]|\s+", text)
        output = [raw(r"\texttt{", inline=True)]
        for i, chunk in enumerate(chunks):
            if i:
                output.append(raw(r"\allowbreak{}", inline=True))
            output.extend(words(chunk))
        return [*output, raw("}", inline=True)]

    def walk(item, in_table=False):
        if isinstance(item, dict):
            kind, content = item["t"], item.get("c")
            if kind == "Link":
                target = content[2][0]
                if target.startswith("#"):
                    return link(unquote(target[1:]), content[1])
                if not re.match(r"^(?:https?://|mailto:)", target):
                    path = (source.parent / unquote(target.partition("#")[0])).resolve()
                    if not path.is_relative_to(REPO):
                        raise BuildError("relative link leaves the repository")
                    if revision is None:
                        raise BuildError("a repository-relative link needs a committed manuscript revision")
                    repo_path = quote(path.relative_to(REPO).as_posix())
                    url = f"https://github.com/mpmdw/JouleWise/blob/{revision}/{repo_path}"
                    if "#" in target:
                        url += "#" + target.partition("#")[2]
                    content[2][0] = url
                return item
            if kind in {"Header", "Code", "CodeBlock", "Math", "RawInline", "RawBlock"}:
                return item
            return node(kind, walk(content, in_table or kind == "Table")) if "c" in item else item
        if not isinstance(item, list):
            return item
        output = []
        i = 0
        while i < len(item):
            child = item[i]
            if isinstance(child, dict) and child["t"] in {"Str", "Space", "SoftBreak"}:
                end = i + 1
                while end < len(item) and isinstance(item[end], dict) and item[end]["t"] in {"Str", "Space", "SoftBreak"}:
                    end += 1
                output.extend(prose(plain(item[i:end]), in_table))
                i = end
            else:
                if isinstance(child, dict) and child["t"] == "Code":
                    output.extend(wrapped_code(child["c"][1]))
                    i += 1
                    continue
                rendered = walk(child, in_table)
                if isinstance(child, dict) and child["t"] == "Link" and isinstance(rendered, list):
                    output.extend(rendered)
                else:
                    output.append(rendered)
                i += 1
        return output

    return walk(tree)


def text_inventory(tree, placeholders):
    """Count authored text blocks after whitespace and script normalization."""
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
            elif kind == "RawBlock" and content == ["latex", r"\begin{thebibliography}{99}"]:
                yield "References"
            else:
                yield from leaf_text(content)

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
            match = FIGURE_CAPTION.match(plain(block))
            if match and following_caption(blocks, i, match[1]):
                # The visible paragraph supersedes the image's accessibility text.
                continue
        visible.append(block)
    return text_inventory(visible, placeholders)


TABLE_BLOCK = re.compile(r"\\PaperBeginTable\{(\d+)\}\s*(.*?)\\PaperEndTable", re.S)


def lay_out_tex(tex, two_columns, expected):
    seen = Counter()

    def replace(match):
        index, table = match.groups()
        seen[int(index)] += 1
        table = table.replace(r"\raggedright", r"\RaggedRight")
        wide = tex.rfind(r"\PaperWideStart", 0, match.start()) > tex.rfind(r"\PaperWideEnd", 0, match.start())
        if not two_columns or wide:
            return "\\begingroup\\small\n" + table + "\\endgroup"
        # Pandoc's repeated longtable head/foot cannot run in two columns.
        # The full-width float keeps all rows, the head and the booktabs rules.
        table, count = re.subn(r"\\begin\{longtable\}(?:\[[^\]]*\])?", r"\\begin{tabular}", table)
        if count != 1 or "\\end{longtable}" not in table:
            raise BuildError("unexpected Pandoc LaTeX table structure")
        table = re.sub(r"\\endhead\s*\\bottomrule\\noalign\{\}\s*\\endlastfoot", "", table)
        # Older Pandoc uses columnwidth for p columns, even in a table* float.
        table = table.replace(r"\columnwidth", r"\textwidth")
        table = table.replace("\\end{longtable}", "\\bottomrule\\end{tabular}")
        if re.search(r"\\end(?:firsthead|head|foot|lastfoot)", table):
            raise BuildError("unexpected Pandoc LaTeX repeated table head or foot")
        return "\\begin{table*}[!tp]\n\\centering\\footnotesize\n" + table + "\\end{table*}"

    result = TABLE_BLOCK.sub(replace, tex)
    if seen != Counter(expected):
        raise BuildError("LaTeX table inventory differs from the manuscript")
    result = re.sub(r"\\PaperWideEnd\s*\\PaperWideStart", "", result)
    result = result.replace(r"\PaperWideStart", r"\onecolumn" if two_columns else "").replace(
        r"\PaperWideEnd", r"\twocolumn" if two_columns else "",
    )
    opening = r"\begin{figure*}[!tp]" if two_columns else r"\begin{figure}[!htbp]"
    closing = r"\end{figure*}" if two_columns else r"\end{figure}"
    return result.replace(r"\PaperBeginFigure", opening + r"\centering").replace(
        r"\PaperEndFigure", closing,
    )


def compile_pdf(name, tex, work, engine, expected_rows, env):
    tex_path = work / f"{name}.tex"
    tex_path.write_text(tex, encoding="utf-8")
    if engine == "tectonic":
        command(engine, "-X", "compile", "--keep-logs", "--keep-intermediates",
                tex_path.name, cwd=work, env=env)
    else:
        for _ in range(2):
            command(engine, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape",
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


def check_pdfs(work, names, targets, expected_links):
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
        for page in reader.pages:
            annotations = page["/Annots"] if "/Annots" in page else ()
            for entry in annotations:
                annotation = entry.get_object()
                action = annotation["/A"] if "/A" in annotation else {}
                kind = action.get("/S")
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
    return {name: len(reader.pages) for name, reader in readers.items()}


def source_revision(source):
    if source.is_relative_to(REPO) and shutil.which("git"):
        result = subprocess.run(
            ["git", "log", "-1", "--format=%H %ct", "--", source.relative_to(REPO)],
            cwd=REPO, capture_output=True, text=True, check=False,
        )
        if not result.returncode and result.stdout.strip():
            return tuple(result.stdout.split())
    return None, "0"


def build(args):
    source = args.source.resolve()
    # Invalidate the previous edition before validation. These exact filenames
    # are reserved for the builder in its dedicated output directory.
    for filename in ("render-report.json", "paper1.pdf", "paper1-supplement.pdf"):
        (args.output_dir / filename).unlink(missing_ok=True)
    original = source.read_bytes()
    document, placeholders, refs, source_tables = read_source(original.decode("utf-8"), args.final)
    source_text = source_text_inventory(document["blocks"], placeholders)
    revision, default_epoch = source_revision(source)
    epoch = os.environ.get("SOURCE_DATE_EPOCH", default_epoch)
    if not re.fullmatch(r"[0-9]+", epoch):
        raise BuildError("SOURCE_DATE_EPOCH must be a nonnegative integer")
    env = {**os.environ, "SOURCE_DATE_EPOCH": epoch, "FORCE_SOURCE_DATE": "1"}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="paper1-") as tmp:
        work = Path(tmp)
        title, parts, targets, rows, figures = partition(
            document, source, work, args.figure_dir, args.final, env,
        )
        if source_tables != len(rows):
            raise BuildError("table inventory changed while splitting the manuscript")
        pending_tables(parts, targets, placeholders)
        if len([name for name in targets if name.startswith("paper-ref-")]) != refs:
            raise BuildError("bibliography entry inventory changed during conversion")

        two_columns = args.layout == "twocolumn"
        if two_columns:
            editions = {"main": "paper1", "supplement": "paper1-supplement"}
        else:
            editions = {"main": "paper1"}
            if parts["supplement"]:
                parts["main"].extend([raw(r"\clearpage"), *parts["supplement"]])
        expected_targets = {
            target: editions[owner if two_columns else "main"] + ".pdf"
            for target, owner in targets.items()
        }

        printed_fills = 0
        rendered_text = text_inventory(node("Plain", title), {})
        expected_links = {}
        for owner, name in editions.items():
            blocks = parts[owner]
            if not blocks:
                raise BuildError(f"{owner} has no content")
            links = Counter()
            expected_links[name + ".pdf"] = links
            prepared = rewrite(blocks, targets, owner, args.layout, placeholders, source, revision, links)
            rendered_text.update(text_inventory(prepared, {}))
            meta = {
                "title": node("MetaInlines", title),
                "author": node("MetaInlines", words(args.author)),
                "twocolumn": node("MetaBool", two_columns and owner == "main"),
                "draft-supplement": node("MetaBool", owner == "supplement" and not args.final),
                "draft": node("MetaBool", not args.final),
            }
            converted = {**document, "blocks": prepared, "meta": meta}
            tex = command("pandoc", "-f", "json", "-t", "latex", "--standalone", "--wrap=none",
                          "--template", str(BUILD / "paper1.tex"), data=json.dumps(converted), input_mode=True)
            printed_fills += tex.count(r"\PaperFillSlot{")
            table_indices = {int(match[1]) for block in blocks if block["t"] == "RawBlock"
                             if (match := re.fullmatch(r"\\PaperBeginTable\{(\d+)\}", block["c"][1]))}
            tex = lay_out_tex(tex, meta["twocolumn"]["c"], table_indices)
            expected_rows = {(index, row) for index in table_indices for row in range(1, rows[index] + 1)}
            compile_pdf(name, tex, work, args.engine, expected_rows, env)

        if printed_fills != len(placeholders):
            raise BuildError("a draft FILL marker was lost during conversion")
        if source_text != rendered_text:
            missing = sum((source_text - rendered_text).values())
            extra = sum((rendered_text - source_text).values())
            raise BuildError(f"manuscript text audit found {missing} missing and {extra} extra blocks")
        names = [name + ".pdf" for name in editions.values()]
        pages = check_pdfs(work, names, expected_targets, expected_links)
        report = {"layout": args.layout, "draft": not args.final, "pages": pages,
                  "tables": len(rows), "table_rows": sum(rows.values()), "figures": figures,
                  "bibliography_entries": refs, "cross_reference_targets": len(targets),
                  "cross_reference_links": sum(sum(links.values()) for links in expected_links.values()),
                  "text_blocks": sum(source_text.values()), "fills": len(placeholders),
                  "source_sha256": sha256(original).hexdigest(),
                  "source_revision": revision, "source_date_epoch": int(epoch),
                  "tool_versions": {
                      tool: command(tool, "--version").splitlines()[0]
                      for tool in ("pandoc", args.engine)
                  },
                  "pdf_sha256": {name: sha256((work / name).read_bytes()).hexdigest() for name in names}}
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
    parser.add_argument("--figure-dir", type=Path, help="directory with reviewed BYTES figure PDFs")
    parser.add_argument("--author", default="", help="optional author line for the title")
    parser.add_argument("--engine", choices=("xelatex", "tectonic"), default="xelatex")
    parser.add_argument("--final", action="store_true", help="refuse unfilled drafts")
    args = parser.parse_args(argv)
    if args.output_dir is None:
        args.output_dir = BUILD / "out" / args.layout
    try:
        build(args)
    except (BuildError, OSError) as exc:
        print(f"paper PDF error: {exc}", file=sys.stderr)
        return 1
    return 0
