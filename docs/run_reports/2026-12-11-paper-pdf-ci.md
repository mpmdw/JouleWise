# Paper 1 PDF CI

The advisory [paper-pdf workflow](../../.github/workflows/paper-pdf.yml) builds the full report on a GitHub-hosted Ubuntu runner and packages the PDFs for 14 days. It builds the short manuscript when present and uploads it with the full report. The local tests needed only Python 3.13 and Git.

## Decisions I made

- Use the established two-column full-report build, which creates `paper1.pdf` and `paper1-supplement.pdf`. The short artifact uses the established single-column layout and contains the printed appendix in `paper1-short.pdf`. Both supported short layouts render one file. The short profile uses the authored numbering, existing anchors and existing caption syntax.
- Allow the short manuscript's local SVG paths within its own directory. The synthetic dispatch accepts a Markdown file in `tests/fixtures/paper_pdf/` and uses the same short profile as the real manuscript.
- Count Markdown body words from the parsed document through the references or appendix boundary. The count includes the abstract, headings and captions, skips the title and table cells, and ignores math markup. It is a progress count, with no minimum imposed by CI.
- Keep the existing PDF verification and test matrix definitions. There is no workflow registry to update. The existing `tests/test_ci_docs_only.py`, `tests/test_ci_reusable.py` and workflow tests passed. The new test module is registered in `scripts/test_timings.json` at 0.067 s, the median of five synthetic runs.
- Install the distribution packages listed by the existing PDF renderer, enforce the documented Pandoc 3.1.3 minimum, and record package versions in the job log and summary.

## Exact trigger for the real short paper

Push a commit adding `docs/paper/paper1/paper1-short.md` to a branch that includes this workflow. The push runs `paper-pdf`. Opening or updating a pull request that changes that path also runs `paper-pdf`. Once the workflow is on the default branch, an existing manuscript branch can be rebuilt with:

~~~
gh workflow run paper-pdf.yml --repo mpmdw/JouleWise --ref <short-paper-branch>
~~~

Leave `short_fixture` empty for the real manuscript. Download `paper1-pdfs` from the run's Artifacts section. Keep `paper1.pdf` and `paper1-supplement.pdf` in the same directory for their PDF links.

## Hosted verification

| Event | Artifact | Full report | Full supplement | Short PDF | Short main text |
| --- | --- | ---: | ---: | ---: | ---: |
| [Draft PR](https://github.com/mpmdw/JouleWise/actions/runs/48732700058) | [`paper1-pdfs`](https://github.com/mpmdw/JouleWise/actions/runs/48732700058/artifacts/16495955683) | 28 pages | 150 pages | Absent | — |
| [Branch push](https://github.com/mpmdw/JouleWise/actions/runs/48732692769) | [`paper1-pdfs`](https://github.com/mpmdw/JouleWise/actions/runs/48732692769/artifacts/16495800996) | 28 pages | 150 pages | Absent | — |
| [Manual dispatch](https://github.com/mpmdw/JouleWise/actions/runs/48732746888) | [`paper1-pdfs-fixture`](https://github.com/mpmdw/JouleWise/actions/runs/48732746888/artifacts/16495353574) | 28 pages | 150 pages | 2 pages | 41 words |

The three `paper-pdf` runs passed on implementation head `318ff73af17f58c580a33b6d7d1ca63724febeed` in [draft PR #1059](https://github.com/mpmdw/JouleWise/pull/1059). The dispatch used `short_fixture=tests/fixtures/paper_pdf/short-fixture.md`. Its render report found one table and one figure. Both downloads contained the expected PDFs, with hashes matching their render reports. The two full-report files matched byte for byte between the draft PR and dispatch artifacts.

The legacy `paper1-render` run used its existing Ubuntu 24.04 toolchain. All PDF hashes matched the pre-change baseline with the same manuscript hash, source revision, source epoch and tool versions. The two-column and supplement PDFs had 28 and 150 pages, and the combined layout had 180 pages. The new `ubuntu-latest` job used Ubuntu 26.04 with newer Pandoc, XeLaTeX, fonts and librsvg packages. PDF bytes depend on the toolchain. [Pre-change legacy run](https://github.com/mpmdw/JouleWise/actions/runs/47542969953), [PR legacy run](https://github.com/mpmdw/JouleWise/actions/runs/48732700004).

GitHub's branch-protection check list leaves `build-paper-pdfs` advisory. No branch ruleset adds a required check.

## Verification and handoff

- The focused builder and workflow command passed 165 tests. Five separate runs of the six synthetic builder tests took 0.067, 0.067, 0.066, 0.065 and 0.067 s. The shard registry admitted the new module.
- `git diff --check` passed. The PR changes the builder, artifact workflow, synthetic fixtures, timing map and this report. The manuscript directory, existing renderer workflow and main CI definition have an empty diff.
- The project matrix runs remotely. The seat did not run the local full suite, install a PDF toolchain, build the forthcoming real short manuscript, run a final publication render, execute a hardware gate or conduct an independent review. The draft PR gate ledger records outstanding gates.

## Round 1 review dispositions

The independent review exercised the renderer and refused the short profile
on full-report cross-references. It also found that a full-report pointer
could link to a local table, section or appendix with the same label.
The short profile now uses one rule for checking and linking references.
Runs introduced by “full report” print as plain text. Local references
still require and link to their own destinations. The reference regression
checks both missing external destinations and overlapping numbers.

The expanded fixture includes an escaped pipe inside a COPY cell, a PICK
block, a typeset math subscript, a source-relative vector figure, three
kinds of full-report pointer and a printed appendix. Long bracketed keys
can wrap at brackets and hyphens in short-paper table cells. A regression
checks that the words and decimal points survive wrapping.
[Hosted fixture dispatch](https://github.com/mpmdw/JouleWise/actions/runs/48740840496).

The workflow uses Ubuntu 24.04 and `actions/upload-artifact@v5`.
It builds the full and short editions in independent steps so it can upload
either edition after a failure in the other. The first manuscript merge
still had an appendix outline. Its short build caught a missing local
appendix destination while the full report and supplement uploaded
successfully. The image boundary message now names the manuscript, the
stray blank line is removed, and the Pandoc version check names its
dependency on the renderer's LaTeX table structure.
[Failure-isolation run](https://github.com/mpmdw/JouleWise/actions/runs/48740322211).

The summary explains the main-text count and prints a separate abstract
count. The main text starts at the first numbered section heading and
ends before References. It excludes table rows, figure captions and the
appendix, counts masked markers as zero and decimal numbers as one, and
has no enforced limit. The fixture verifies 41 main-text words and 5 abstract
words by hand and through the parser.

Nine tests passed with a scratch-local Pandoc. The focused bare-Python run
had 167 passes plus the Pandoc-dependent skip. The new workflow's downloaded
full-report PDFs matched the pre-change baseline. The existing renderer
also built both layouts and produced the same three SHA-256 hashes as the
baseline run.
[Baseline](https://github.com/mpmdw/JouleWise/actions/runs/47542969953),
[round 1 byte comparison](https://github.com/mpmdw/JouleWise/actions/runs/48740831946).

### Printed-appendix manuscript

The CI-only branch `ci/2026-12-11-short-pdf` also merges paper revision
`7719845a7`, which adds printed Appendices A–E. The builder accepts its
colon-delimited figure alt labels, numbered headings for appendix tables
and external registration locator. It preserves quotation text in
Appendix B table cells without adding links. The renderer reports the
word counts once parsing succeeds so the author can see them when later
checks refuse the PDF.

The revised draft counts 6,728 main-text words and 269 abstract words.
A local Pandoc pass found 12 tables with 182 rows, five figure assets
and 20 bibliography entries. Four external table destinations remain
unqualified in the paper at lines 529, 539, 549 and 559. The manuscript
author will qualify those references for the next hosted render.

## Round 2 short-paper PDF

The hosted build at merge commit `c3cce43924d6549bf930bb81790477bf6dccae51`
renders the same short manuscript as the baseline at paper revision
`9db9868aab9fb40a2914b9a099402f4378dd0212`. It has 36 pages, down from 44,
with five figures, 6,735 main-text words and a 269-word abstract.
[Baseline PDF run](https://github.com/mpmdw/JouleWise/actions/runs/48748367230),
[verified run](https://github.com/mpmdw/JouleWise/actions/runs/48750683712),
[downloaded artifact](https://github.com/mpmdw/JouleWise/actions/runs/48750683712/artifacts/16502544720).

### Decisions I made

- The short renderer puts deferred row-audit writes on the first line
  and top-aligns Pandoc's header cells. It keeps the existing repeated
  longtable headings. Table 5 repeats its header on pages 14–15 and Table E1
  repeats its header on pages 31–36.
- Column allocation uses typical and longest cell text, the width of
  breakable tokens and a minimum for authored identifiers. Compact columns
  retain space for their labels and long prose takes a larger share of
  available width. One calculation covers every short-paper table.
- Short figures fit the full text width at their original aspect ratio.
  The height cap is the text height minus the measured caption and two
  body baselines for the caption gap and float spacing. A tall figure
  may use a full page while keeping its entire caption with it.
- The workflow supplies the built commit through `--source-revision`.
  The current manuscript has no override. The author can add
  `Source revision: SHA` with a full 40-hex commit in the front matter
  or Appendix D. The builder validates relative link targets against Git
  objects at both the built commit and the effective pin, including
  files outside the sparse checkout. Failure names the link and source
  line. Image references still use their authored paths.

### Verification

| Observation | Baseline PDF | Verified PDF |
| --- | --- | --- |
| Table 1 first-cell baseline, p. 4 | “Instrument” is 9.20 pt below the next cell. | Both start at y = 422.66 pt. “Reference calibration” and all three “No” cells start at y = 533.85 pt. |
| Table 3 first-cell baseline, p. 11 | “Qwen3-1.7B” is 9.21 pt below “decode”. | Both start at y = 376.88 pt. |
| Figure 2, p. 6 | 279.21 pt wide. | 489.62 pt wide, approximately the full 489.6 pt text width. All three panels and the caption fit on p. 6. |
| Table 5, pp. 14–15 | The model column is approximately 67 pt. The longest Qwen name spans three lines. | The model column is approximately 105 pt. Seven model labels fit on one line and three use two lines each. |
| Table E1 | The recorded-change column is approximately 80 pt. | At approximately 161 pt it is the widest column. The first data row starts at y = 708.28 pt across all five columns on p. 31. |

The PDF contains 130 distinct GitHub source destinations for 131 authored
relative hyperlinks, 124 of them with line anchors. The old PDF already
contained GitHub URL annotations at the manuscript's last commit. The new
annotations all use the explicitly selected build commit. Ten extracted
links returned HTTP 200 and their line numbers were present in the
corresponding Git blobs. The sample covered the full report, decision log,
Block 5 analysis and deviation log, seal and rulings records, run state
and registration amendment.

The hosted fixture contains a one-line first cell next to multiline cells,
a dominant prose column, a three-panel figure constrained by height, and
an existing repository link. The fixture's cell baselines agree at
y = 389.63 pt. The figure and caption share page 2. The separate negative
fixture refused with exit 1 and
`missing-link.md:5: link 'missing-source.md#L9' does not name a file`.
The first fixture dispatch hit HTTP 403 in the runner's unrelated
Microsoft APT source. The retry succeeded.
[Hosted fixture](https://github.com/mpmdw/JouleWise/actions/runs/48750156465).

The focused Python run passed 80 tests, including 13 PDF profile tests
with local Pandoc 3.9. Hosted Pandoc 3.1.3 and XeLaTeX passed all 15
legacy renderer tests after restoring the full renderer's existing call
signature. The legacy job also rebuilt both full-report layouts twice
and compared their reports. Its three PDF hashes matched the pre-change
baseline, including both downloaded full-report files from the short
paper run.
[Legacy build and tests](https://github.com/mpmdw/JouleWise/actions/runs/48750646303),
[baseline build](https://github.com/mpmdw/JouleWise/actions/runs/47542969953).

| Full-report edition | Verified SHA-256 |
| --- | --- |
| Two-column report | `90892c0c6538a8ba9e2b02adeff5903c8996c6d6ef5c6b1b1b7c7465d4ffe77a` |
| Two-column supplement | `8984a4b5ce11c79776c93ed58e75cccdf66db838609e00774ea712ecaf959ecd` |
| Combined arXiv report | `4ea01eb174487c835072b5ba50bc63f196dd5bf71540e258ccd893ccda9972b5` |

Five bare Python timing runs for `tests.test_paper_pdf` took 0.066,
0.065, 0.064, 0.066 and 0.064 s, giving the timing-map median of 0.065 s.
Five runs with Pandoc took 0.865, 0.838, 0.841, 0.835 and 0.811 s,
giving a median of 0.838 s. The branch diff leaves both manuscripts and
their figures intact. The desk verification used focused local tests
and hosted builds. Independent review of the round 2 changes remains
for the lead.
