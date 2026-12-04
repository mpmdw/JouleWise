# Paper builds

## Paper 1 PDFs

Run from the repository root with Python 3, Pandoc 3.1.3 or newer, XeLaTeX
(with TeX Gyre Termes text and math fonts), `rsvg-convert`, and Python
`pypdf`. The GitHub job uses Ubuntu 24.04 with `pandoc`, `texlive-xetex`,
`texlive-latex-extra`, `texlive-fonts-recommended`, `lmodern`, the TeX Gyre
font packages, `librsvg2-bin`, and `python3-pypdf`. A portable
Tectonic 0.17 executable can also compile the PDFs using `--engine tectonic`.

```sh
python3 -B docs/paper/build/build_paper.py pdf --layout twocolumn
python3 -B docs/paper/build/build_paper.py pdf --layout arxiv
```

- `twocolumn` writes `paper1.pdf` and `paper1-supplement.pdf` under
  `out/twocolumn/`. Keep the two files together so their named PDF links
  can resolve. Figures span both columns. Tables 1, 6 and 6a use full-width pages
  for their longer ledgers.
- `arxiv` writes a single `paper1.pdf` under `out/arxiv/`. The supplement
  follows the bibliography. Tables S1–S9 and the manuscript's appendices
  go in the supplement in both layouts.
- Both write `render-report.json` alongside the PDFs. The build checks
  citations and cross-reference destinations, validates the source table
  shapes, and checks which table rows reached PDF pages. It reports totals
  and page counts. `--output-dir` chooses a different directory.

The profiles are generic venue layouts. Supply the approved author line with
`--author` when available. The default draft makes every manuscript FILL slot
visible. `--final` refuses while any FILL slot, visible editorial branch wrapper
or missing BYTES plot remains. Neither mode edits the manuscript. The renderer
preserves the authored reference numbers and labels. It links forms such as
`Table S1`, `Section 4.2`, `Appendix D.3`, and `[27]`. External section
locators written as `§` retain their source wording.

Use the existing trailing standalone caption syntax
`*Table 8. Approved caption.*` for numbered pipe tables. The draft anchors
Tables 8–10 at their FILL slots until the tables and captions appear.
Use `![Figure N. Caption.](figures/name.svg)` for standalone figures.
For the two BYTES figure slots, pass `--figure-dir` with the reviewed
`bytes-h1.pdf` and `bytes-h2.pdf` files. The renderer reads those files as
image inputs. It does not invoke the figure producer.

Run the synthetic regression checks with
`python3 -B docs/paper/build/test_paper_pdf.py`. Set
`PAPER_TEST_ENGINE=tectonic` when using the portable engine.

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
