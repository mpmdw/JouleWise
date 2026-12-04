# Paper 1 Part 2 (BYTES) results presentation, ready for the fill (gap survey task 3): handoff

Writer: Opus 5.5, 2026-12-04, seat `op-p1-part2-1204`. Branch `writer/op-p1-part2-1204`, base `1e77a4f71` (main, unchanged
at push). Files: `docs/paper/paper1/paper1.md`, `docs/paper/paper1/fill_index.md` (regenerated), this report.
Review: assigned to a Sol 6.2 (high) seat; this PR claims none.

**Blind status.** No BYTES value was read, fit set or held-out. Sources were rulings (RLD), the registration
`bytes_pack_v1.md`, code at public commits (`f6304fcba` analysis pin, PR #994 renderer `086f2b3da`, PR #1000 figures
`e95da932e`), synthetic fixtures, PR metadata and public RUN_STATE text. My extract of the renderer tree left
`docs/bytes/stage1/` out unopened. No custody path, `stream.jsonl` or `events.jsonl` was opened, and no SSH was used.

## What changed

Line numbers are at the PR head. Base region: 1302-1389, 1435-1582 and 2107-2114.

| Where | Change |
| --- | --- |
| §7.3, 1366-1370 | H2 units (ε and ρ in J/GB, P₀ in W). States that H2 is fitted at stage 2 to every model with a point, fit set included, and is not a prediction. |
| §7.5, 1437-1465 | **How the results are read.** H1 is an interval-overlap test of committed predictions. H2 is an association across models. MoE models decide; dense held-out models test straightness (registration §1, and the registered dense sentence). Units, and where Figures 5-7 draw from. |
| Table 8 caption, 1471-1500 | Line meanings (pass mean, pass, selection, basis, without-assisted, the two §21 thermal lines) and the status vocabulary. Units and printed precision per registration §14. The dense sentence and the RL-201 §3.4 † note, verbatim. A rendering comment covers PR #994. |
| Committed lines, 1502-1507 | States what the P1-BY-LINES lines are (primary, gross, fit-set pass means), with intercept and slope units, precision and the corner-line range. |
| Table 9 caption and note, 1514-1534 | Caption with the † note. Branch **6.5.T9** holds RL-92's `missing` note verbatim and prints when any row carries `missing`. |
| Figures 5 and 6, 1536-1561 | Placeholders and visible captions for figure A (H1 measured vs predictions, log axis) and figure C (log ratios). Each caption describes exactly what `scripts/bytes_figures.py` draws. |
| After the words, 1586-1588 | The MoE models decide (one model at a time, then the answer); the registered dense sentence. |
| **What the answer says**, 1639-1655 | The registered meaning of `active`, `resident` and `mixed` (registration §8; `active_or_resident()` at `f6304fcba`). Covers the six of the 21 checks it reads, why it adds nothing to the family, and the case where both misses hold (`active` prints first). |
| Table 10 caption, 1675-1709 | Fits, deviations, LOO, n/p/df/k, HC3 and the OLS line, offset intervals and decisions, dβ/dδ. Also covers "resident adds nothing", VIF and r, and the refusal reasons, each glossed. Units and precision per §14. Registration §9's offset disclosure and the † note, verbatim. |
| **How H2 is read**, 1713-1722 | Association, not prediction. Sign decisions under both intervals. Negative ρ. Tier-deviation sign. |
| Figure 7, 1724-1734 | Placeholder and caption for figure B. Simple fit; the band is the HC3 fitted-mean band at the Bonferroni critical value, not a prediction interval. |
| Agreement, 1761-1776 | RL-235 §4.2's paper text after the P1-BY-TWIN counts, checked byte-equal up to whitespace. The comment says the counts come from the corrected comparer and the held counts stay in the release record (RL-235 §3.5). |
| Pipeline figure, 1839-1841 | **Outside the region:** "Figure 5" becomes **Figure 8**, because Part 2 now holds Figures 5-7. It has no in-text references, and no open PR touches those lines. |
| Appendix C, 2309-2335 | Adds the remaining registered Part 2 sentences (§11 ordering, §9 label offset, §6 minimum, §21 pass-2 thermal line). Adds a list of the ruling-fixed Part 2 sentences (RL-201 §3.4, RL-92, RL-201 §2.1-2.3, RL-235 §4.2); RL-235 says it was made blind to every BYTES value. |

All 51 FILL ids are unchanged, with the same marker counts. Every existing branch text (W1-W6c, A1-A4, H1-H4, P1), the RL-201
words and other-six paragraph, and the lines PR #995 and PR #991 edit are unchanged.

## Verification

- `python3 -m unittest` on `Round5DeltaTests.test_coverage_checks_the_filled_working_paper_against_the_map` and
  `test_default_fill_checks_merged_working_paper` (tests/b5_analysis/test_hand_check_phase2.py): 2 OK. Hosted CI runs the rest.
- `licence_check_b5.py` gives the same two findings on base and head (L739, L991; Part 1, pre-existing). My edit adds none.
- `build_fill_index.py`: the diff changes only `paper1.md:N` locations.
- † placement: the PR #994 renderer, run on two synthetic campaigns from the repository's own fixtures.
  - `fill-fixture`: one pass, battery assist, `active`.
  - `no_point_labels`: W6b/W6c, A4, `missing`, "no answer (2 of the three MoE models had a point)".
  - Every Llama row carried †. The caption and branch texts read correctly against both renders.
- Merge simulation (`git merge-tree`) against PRs #991, #995, #997, #998 and #999: `paper1.md` auto-merges with each.
  `fill_index.md` conflicts with each except #995. It is generated: whichever lands second reruns
  `python3 docs/paper/paper1/build_fill_index.py`.

## Gaps for other seats (not fixed here)

Renderer, PR #994 at `086f2b3da`:

1. Table 10 omits P₀ (simple, resident-extended) and c (rest). Registration §10 prints them, uncounted.
2. The P1-BY-TWIN `deviation` string paraphrases RL-235 and names Llama-3.3-70B. RL-235 §4.2's paper text names neither.
   The paper prints §4.2 and takes only the counts from the slot.
3. Each table comes with its own "## Table N" heading, caption and note. The paper's captions replace them (rendering comments).
4. Models are named by roster id (e.g. Qwen3-14B-4bit), not by Table 7's names.
5. The two §21 thermal lines are not rendered. Their labels are in `scripts/bytes_thermal_lines.py` at `f6304fcba`, not on main.
6. The H1 words lists sort alphabetically, so dense and MoE models are mixed. MoE-first, or a separate MoE list, would match
   the text and Figure 5.
7. P1-ABS-PART2 renders long for an abstract sentence.

Figures, PR #1000 at `e95da932e`:

8. It writes PDF and PNG, but the paper build (`docs/paper/build/build_paper.py`) inlines SVG only, so the image lines stay
   commented until SVG lands. Target names: `figures/fig_p1_bytes_h1.svg` (fig-a-h1), `fig_p1_bytes_logratio.svg`
   (fig-c-log-ratios), `fig_p1_bytes_h2.svg` (fig-b-h2).
9. Llama-3.3-70B's figure labels lack the RL-201 §3.4 † that the tables and the Figure 5 caption carry.

Paper, outside this region or without a slot:

10. The rest-boundary active-or-resident answer has no print site. The Part 2 slots print it at the rails and DC input only.
11. Lead to confirm the pipeline renumbering (Figure 5 to Figure 8) above.

## For the research lead

- **Branch glosses.** W1, W2, W5 and A1 are pre-outcome template texts, not registered. Each adds a mechanism to its word.
  W1 has energy "follows the weights a token uses". W2 names "holding unused experts". W5 suggests a model-specific
  cause. A1 has "decode energy ... follows the experts a token activates".
  - The registered `active` reads only the resident line's miss. When the bytes line also misses below, the program
    still prints `active`.
  - I left all four unchanged and bounded them with outcome-independent reading text ("What the answer says"). Any edit
    before the fill needs your ruling.
- **Rest answer.** Gap 10: should the rest-boundary answer print, and where?

## Not done

No FILL was filled and no value was read. Figures are placeholders until PR #1000's SVG output exists.
RUN_STATE.md and TASK_QUEUE.md are untouched.
