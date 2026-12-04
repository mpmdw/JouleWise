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
- **B** shows labelled model points and the ordinary two-term fit over observed
  bandwidth. The band is the statistical fitted-mean interval formed with the
  stored HC3 covariance and critical value.
- **C** shows the reported log ratios on a shared horizontal scale with a zero
  reference line. Undefined log ratios appear outside the axes.

With the `analysis` extra installed, render a released held-out output directory
from the repository root with:

```sh
python3 scripts/bytes_figures.py /path/to/heldout-analysis --out /path/to/figures
```

Each figure uses the gross-basis primary pass means and produces PDF and PNG.
The script reads `h1.json`, `moe.json`, `h2.json` and `model_estimates.json`.

## Verification and handoff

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
