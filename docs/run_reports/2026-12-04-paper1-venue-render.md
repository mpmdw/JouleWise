# Paper 1 venue render preparation

2026-12-04 · Sol 6.2 · gap-survey task 10 · agent lane

Build Paper 1 from its existing Markdown with the `pdf` command of
`docs/paper/build/build_paper.py`. The two-column profile produces a main PDF
and a one-column supplement. The single-column profile includes the supplement
after the references. The division moves Tables S1–S9 and Appendices A onward
into the supplement. Tables 1, 6 and 6a use full-width pages in the two-column edition. Figures span both columns to keep diagram labels readable. The draft displays the existing FILL slots and two
placeholders for the separately produced BYTES plots.

The render check validates Markdown table structure, records every table row
that ships to a PDF page, verifies the bibliography and reference targets, and
reports all page counts. Its sparse CI checkout is limited to the renderer,
the manuscript and its figure inputs. Synthetic cases cover the split,
visible FILL slots, final-mode refusal and success, and unresolved references.
The rendered PDFs and compiler logs stay in the runner's temporary directory.

The existing HTML entry point is preserved. This change edits no manuscript
prose or markup. The lead can use the existing numbered-caption convention
when adding Tables 8–10 and pass reviewed BYTES plot PDFs using the interface
recorded in the build README. The layouts are generic venue previews pending
an exact venue and author line. A reader pass of the filled submission remains
with the lead.

Verification uses the focused renderer checks and GitHub CI. The local full
research suite is outside this blinded tooling run. No hardware, release
outputs, or measurement fixtures enter the renderer checks.

The focused checks passed with seat-local Pandoc 3.1.3, Tectonic 0.17.0,
pypdf and a PyMuPDF SVG conversion shim. No system-wide packages were
installed. The checker counted 22 source tables, and both layouts verified
279 table rows, 27 bibliography entries and 189 PDF destinations. The local
page counts were 40 main plus 14 supplement, and 64 for the combined
single-column PDF. Three synthetic regression cases passed. The local TeX
logs retained some horizontal overflow advisories, with no missing glyphs or
oversize floats. The venue class and final page budget are lead choices.

## Round 2

The independent Opus review requested changes on the first draft. Final
figures now require authored Figure 6 and Figure 7 blocks and reviewed
assets, and each final caption comes from the manuscript. Drafts show
numbered boxes for missing figures. The final guard rejects both opening
and closing bracketed branch wrappers, including mid-line labels. The PR
includes no manuscript markup edits.

The render job remains advisory. Its paths and sparse checkout include
both paper figure directories. The build records the tool versions,
source and PDF hashes and the chosen `SOURCE_DATE_EPOCH`. CI records the
installed package versions and compares hashes from repeat builds.
The optional Tectonic engine and its downloaded bundle are unpinned.
Citation and cross-reference ranges validate interior members. The
renderer compares the authored text blocks through document conversion
and checks that the expected link annotations reach the PDFs.
Repository-relative links are revision-pinned. Each build clears the
prior generated edition files before validation. The canonical map
points to the PDF command.

The local checks use synthetic fixtures and the existing manuscript with
seat-local tools. The shard 1 rerun uses the existing repository suite.
The seat report and draft PR record CI outcomes and remaining gates.

## Round 3

PR #991 introduced an HTML-anchored note in Paper 1. The rebased
round-2 renderer rejected its target in both layouts. The round-3
renderer registers empty HTML anchors in their owning edition. It
normalizes fragment links and sup/sub and line-break markup before
cross-reference resolution and rejects unsupported raw HTML.

The checks count expected links independently of link emission and
verify that marked text blocks ship with the table rows. The final
guard recognizes editorial branch labels and preserves ordinary branch
prose. Paper 1 figure requirements follow the manuscript name, and
the explicit Paper 1 option covers renamed copies. The report flags
uncommitted source bytes, and CI uses complete Git history to resolve
the manuscript revision. A venue can suppress repository-relative URLs
and provide an approved supplement subtitle. The supported build
command uses XeLaTeX.

Both current manuscript layouts and the two drafts at each of the five
requested detached writer heads compiled with the seat-local TeX
adapter. The compatibility checks covered prefixed tables in PR #997
and PR #999, HTML fragment links, panel references and long tables in
PR #998, and caption-only draft figures in PR #1005. The seat report
records the detached head IDs, page counts and remaining final-mode
requirements. This branch changes the renderer and its verification
files.
