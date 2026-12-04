# Paper 1 BYTES figure pipeline

2026-12-04 · Codex (GPT-6.2 Sol) · [AGENT] · synthetic build

The lead assigned the Paper 1 Part 2 figure renderer under RUN_STATE item 714.
The input contract came from `scripts/bytes_analyze.py` and
`joulewise/bytes_analysis.py` at `f6304fcbabf152c277b7e47fc025c96658219fd3`.
The figure fixture starts at `combine_passes` with invented pass summaries,
then runs `frozen_predictions` and `evaluate` from that pin. Its four JSON
outputs total 918,701 bytes. The session used code and synthetic inputs.

- **A** shows measured energy and its interval alongside the three frozen
  predictions and their intervals on a log axis, with the registered word and
  a shaded group for MoE models.
- **B** shows labelled model points and the ordinary two-term fit over the
  format-derived byte rate. The descriptive pointwise fitted-mean band uses the
  stored HC3 covariance and family critical value.
- **C** shows the reported log ratios on a shared horizontal scale with a zero
  reference line. Undefined log ratios appear outside the axes.

With the `analysis` extra installed, render a released held-out output directory
from the repository root with:

```sh
python3 scripts/bytes_figures.py /path/to/heldout-analysis --out /path/to/figures
```

Each figure uses the gross-basis primary pass means and produces PDF and PNG.
The script reads `h1.json`, `moe.json`, `h2.json`, `model_estimates.json` and
`analysis_record.json`.

## Round 1 verification

| Check | Result |
| --- | --- |
| Focused unittest on Python 3.13 with Matplotlib 3.11.2 | Five tests passed, including repeatable PDF/PNG bytes across two CLI runs, vector PDF output and refusal for each missing file |
| Focused unittest on bare Python | Three tests passed, two Matplotlib-dependent tests skipped |
| Figure inspection | Inspected three synthetic PNGs for model labels, axes and MoE separation |
| Whole suite | Hosted `ci` runs on the draft PR's merge ref under the repository's analysis-Mac rule |

The initial CI attempt exposed a missing timing registration for the new test
module. The explicit timing exemption uses the repository's conservative weight
until there is a hosted timing observation. The shard timing invariant passes
with this entry.

The PR gate ledger records the hosted result and head. The Opus gate owns
independent review, cold review and disposition of findings. The next step is
to run the focused suite and inspect the synthetic figures at the draft PR head.

## Round 2 · Opus review

- **F1–F3, F7, F10.** Figure A uses one shared log scale for rails and DC input.
  Supplement S1 shows rest. Model labels give the registered word, pass status
  and each line's interval direction. Marker fill gives overlap and dashed bars
  identify extrapolation. The literal MoE headings report both directional
  patterns and the precedence rule. A hollow floor marker with an arrow marks a
  nonpositive centre. The heading and notes name the meter boundary, the time
  line's input and the scope of the registered envelope.
- **F4, F6.** Figure B reports the registered ε interval and both meter-offset
  comparisons with their sign decisions. The descriptive pointwise HC3 band
  carries its family size and degrees of freedom. The axis names the
  format-derived byte rate.
- **F5, F8.** Artist tests compare measured and predicted intervals, H2 points
  and band, and signed log-ratio locations with the input fields. All four
  previously surviving mutants fail their targeted tests. Figure C identifies
  overlap and gives the direction of each sign.
- **F9.** The CLI requires `analysis_record.json`. Synthetic runs require
  `--synthetic` and receive a watermark. The deterministic
  `figure_provenance.json` sidecar records five input digests, the commitment
  digest and flags, and the Matplotlib version.
- **F11.** The exact hosted suite summaries and the run link are recorded in
  the draft PR's verification section beside the ledger. The hosted suite uses
  bare Python and skips the eight Matplotlib artist and rendering tests. All
  thirteen focused tests pass locally with Matplotlib 3.11.2.

## Round 3 · Opus review

- **N1–N3.** A and S1 print the fit-range ratio against each predictor's
  nearest endpoint, or `in` for predictors inside the range. Their MoE
  headings give all three overlap and miss-direction counts and the answer
  key. The precedence sentence is conditional on both registered patterns.
  A nonpositive centre uses a downward caret with its signed value and can
  be distinguished from the hollow one-pass circle.
- **N4–N6.** A and C use the same prediction fill convention. H1 figure
  dimensions account for the notes and tick labels, with a rendered bounding
  box test covering the floor notes together. The tests trace the plotted
  artists and printed words, pass counts, directions, ratios, MoE readings,
  ε and offset intervals. Each of M11, M14 and M17 fails its trace test.
- **N7–N8.** Tick labels omit redundant decimal zeros, and the provenance
  sidecar records the renderer digest and available writer digests. The
  captions explain the predictive comparison and name ε as a fitted
  association. The PR ledger records the exact CI merge tree against the
  current main base.

Round 3 rendered all four figures on the fixture and the seven reviewer
variants, plus a pinned-analysis time-only-overlap variant. The inspection
covered all nine sets of PNGs and dedicated crops of the four MoE answer
scenarios, extrapolation labels, the one-pass marker and the S1 floor and
notes. Fourteen focused tests run with Matplotlib 3.11.2. The hosted
standard-library suite skips the nine Matplotlib-dependent tests.

## Round 4 · print layout

- Figure 6 (`bytes-h1`) shows rails and Figure 6b (`bytes-h1-dc`) shows DC
  input. They use one log scale. Figure 7 (`bytes-h2`) retains its three
  boundary panels. The two supplements are `fig-s1-h1-rest` and
  `fig-c-log-ratios`. Every figure is 6.55 × 4.40 in and has a vector PDF,
  a PNG and an adjacent `.caption.md` file. The paper build inserts the
  caption text and adds Figure 6b after Figure 6 when the companion is
  available and the source does not already place it.
- The H1 captions carry the complete word and MoE answer keys, including
  resident-first precedence. Short model IDs in the plots refer to the full
  names in the captions. Fit-distance labels use three significant digits.
  The prediction legends use half-filled symbols. Below the lower log-axis
  edge, a separate strip marks signed nonpositive centres. Open arrowheads
  show interval cuts, and the caption discloses the omission of intervals
  entirely at or below zero. Figure 7's caption explains the descriptive
  band and the registered intervals.
- The direct Paper 1 PDF build placed all five figures from synthetic inputs
  in both letter layouts with its ordinary 97% width and 48% height bounds.
  Minimum placed figure text was 7.553 pt in arXiv and 7.822 pt for main
  figures in the two-column layout. The respective minimum marker sizes were
  5.035 pt and 5.215 pt. The two-column supplements used the same sizes as
  arXiv. Text sizes came from the embedded PDF at its placed scale. The
  144 ppi page-crop review covered both main layouts, the long-name and floor
  variant, the all-nonpositive panel, and the time-only overlap variant with
  both patterns holding. The floor label and vertical title have separate
  space even when the panel has no positive ticks.
- All 15 focused tests passed with Matplotlib 3.11.2. Bare Python ran five
  tests and skipped ten Matplotlib tests. The paper-build integration test
  passed for automatic and explicit Figure 6b placement. The targeted tests
  rejected M24, M25 and M26. The synthetic paper builds used Pandoc 3.1.3 and
  XeTeX. The hosted suite evidence is recorded in the draft PR gate ledger.
