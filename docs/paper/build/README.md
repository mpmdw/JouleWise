# Paper builds

## Paper 1 PDFs

Run from the repository root with Python 3, Pandoc 3.1.3 or newer, XeLaTeX
(with TeX Gyre Termes text and math fonts), `rsvg-convert`, and Python
`pypdf`. The GitHub job uses Ubuntu 24.04 with `pandoc`, `texlive-xetex`,
`texlive-latex-extra`, `texlive-fonts-recommended`, `lmodern`, the TeX Gyre
font packages, `librsvg2-bin`, and `python3-pypdf`. The CI summary records
the installed package versions. The renderer uses XeLaTeX. The
`paper1-render` check is advisory.

```sh
python3 -B docs/paper/build/build_paper.py pdf --layout twocolumn
python3 -B docs/paper/build/build_paper.py pdf --layout arxiv
```

- `twocolumn` writes `paper1.pdf` and `paper1-supplement.pdf` under
  `out/twocolumn/`. Keep the two files together so their named PDF links
  can resolve. Figures span both columns. Tables with eight or more rows,
  including the header, use full-width pages that can break.
- `arxiv` writes a single `paper1.pdf` under `out/arxiv/`. The supplement
  follows the bibliography. Tables S1–S9 and the manuscript's appendices
  go in the supplement in both layouts.
- Both write `render-report.json` alongside the PDFs. The build checks
  citations and cross-reference destinations, validates the source table
  shapes, checks manuscript text during conversion, and checks which
  paragraphs, table rows and links reached PDF pages. It reports counts,
  tool versions, source and PDF hashes, and whether the source differs
  from its committed revision. `--output-dir` chooses a dedicated directory.
  Each invocation removes the previous generated PDFs and report there
  before validating the input.

PDF metadata uses `SOURCE_DATE_EPOCH`. When unset, the build uses the
manuscript's Git commit timestamp, or zero for an untracked fixture.
Repeat builds are byte-identical with the same inputs, epoch and toolchain.

The short manuscript, `docs/paper/paper1/paper1-short.md`, builds as
`paper1-short.pdf` with its appendix after the bibliography. The
`--short-paper` flag selects the same profile for a renamed source.
Numbered pointers introduced by “full report” print as plain text.
References to the short paper itself link within its PDF.
References introduced by “registration,” and quotations in Appendix B table
cells also print as plain text. An appendix table can take its number from
the heading immediately before it.

For the short PDF, the workflow passes the built commit as
`--source-revision SHA`. Local builds default to the checked-out HEAD.
A manuscript can override that pin with a single line of the form
`Source revision: SHA` (replace `SHA` with the full 40-hex commit ID) in
its YAML front matter, below its title before the first section, or in
Appendix D. The builder checks that each relative hyperlink names a
tracked file at both the built commit and the selected pin. Relative
image paths still select local figure assets.

Short-paper figures use the text width when their aspect ratio permits.
The height limit is the text height minus the measured caption and two
body baselines, which leave room for the caption gap and float spacing.
Multipage tables repeat their headers.

The build reports the abstract and main-text word counts separately.
Main text runs from the first numbered section heading through the line
before References. It excludes the abstract, table rows, figure captions
and appendix. Masked markers count as zero words and decimal numbers count
as one word. The build imposes no word limit.

The profiles are generic venue layouts. Supply the approved author line with
`--author` and the approved subtitle of the standalone supplement with
`--supplement-title` when available. The default draft makes every manuscript FILL slot
visible. `--final` refuses while any FILL slot, visible editorial branch wrapper
or missing authored BYTES figure block or asset remains. Every BYTES asset
included in a final build also requires a nonempty `.caption.md` sidecar.
The renderer links forms such as
`Table S1`, `Table V2`, `Section 4.2`, `Appendix D.3`, and `[27]`. A panel
reference such as `Figure 1b` links to its parent figure when there is
no separate panel destination. External section
locators written as `§` retain their source wording. Full-report relative
links use the manuscript's committed Git revision. Use `--no-repo-links`
to print those link labels without repository URLs.

Raw HTML supports empty anchors such as `<a id="note-id"></a>`,
fragment-only links, superscripts, subscripts, and line breaks. A note can
use `<sup>[1](#note-id)</sup>` or an HTML link to the same anchor. The
renderer rejects other raw HTML.

Use the existing trailing standalone caption syntax
`*Table 8. Approved caption.*` for numbered pipe tables. The draft anchors
Tables 8–10 at their FILL slots until the tables and captions appear.
Use `![Figure N. Caption.](figures/name.svg)` for standalone figures.
Add authored Figure 6 and Figure 7 blocks referring to `figures/bytes-h1.pdf`
and `figures/bytes-h2.pdf` at the approved locations. Figure 6 shows rails.
If `bytes-h1-dc.pdf` is included, rails prints as Figure 6a and DC input as
Figure 6b. The build inserts the DC panel after rails if the manuscript has
no DC block. References to Figure 6 still link to rails. A following
standalone caption paragraph takes precedence over the image's alt text.
The build appends the adjacent `.caption.md` sidecar for each included BYTES
asset, including the rest and log-ratio figures. Pass `--figure-dir` to use
reviewed PDFs and sidecars in a different directory. Until
those blocks are authored, drafts show numbered boxes with any authored
captions. Caption-only figures require image blocks for final output.
The Paper 1 checks apply to `paper1.md` by default. Pass `--paper1` for a
renamed manuscript copy.

Run the synthetic regression checks with
`python3 -B docs/paper/build/test_paper_pdf.py`.

## Legacy HTML build

From the repository root, use the project virtual environment:

```sh
/Users/edr/code/JouleWise/.venv/bin/python docs/paper/build/check_markdown.py
/Users/edr/code/JouleWise/.venv/bin/python docs/paper/build/build_paper.py
```

The checker accepts an optional Markdown path. It reports structural Markdown,
inventories inline and display TeX spans, expected `[PENDING]`-family markers,
and non-ASCII quotes/dashes. Missing local images, inconsistent table rows, and
unterminated math spans make it return nonzero.

The builder also accepts an optional Markdown path and writes
`docs/paper/build/out/draft-v1.html` by default. It requires Python plus
`markdown_it` (`markdown-it-py`; version 4.2.0 is installed in the project
environment). The stock table rule is enabled. TeX inside `\( ... \)`,
`\[ ... \]`, or `$$ ... $$` is protected from Markdown emphasis parsing.
Stock `markdown_it` 4.2.0 has
no footnote rule, so the build neither installs nor requires
`mdit-py-plugins`. The stylesheet and all three SVG figures are embedded in
the HTML. By default, the page optionally loads MathJax 3's `tex-chtml` bundle
from its CDN: online it typesets the protected TeX, while offline the TeX stays
visible verbatim and the rest of the page remains usable. Pass `--no-mathjax`
to omit the CDN script entirely.

This build does not create a PDF. On a machine with Pandoc, a separate PDF can
be made with:

```sh
pandoc docs/paper/draft-v1.md -o draft-v1.pdf
```

The LaTeX-free alternative is to open
`docs/paper/build/out/draft-v1.html` in a browser and choose **Print → Save as
PDF**.

## Known limitation (2026-08-28 review)

Math spans are extracted before Markdown code-span parsing, so a literal
`\[ ... \]` or `\( ... \)` written inside backticks would be treated as math
rather than as code. The frozen draft contains no such span (verified by the
review seat with a probe input), so the build is correct for the current
draft; fix the ordering before relying on the builder for a draft that quotes
math delimiters inside code.
