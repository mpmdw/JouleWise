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
