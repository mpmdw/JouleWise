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
