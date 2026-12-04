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

## Round 2 (lead's brief, 2026-12-04 03:56 PST)

Commit `1f07ae113` on the same branch. The line numbers in the table below are at that commit.

**Updates from main.** A rebase of a pushed branch needs a force push, which the standing rules forbid. So main was
merged into the branch twice, following `docs/process/TRIM_REPORT.md` §9 ("merge main into the branch first and re-run
CI"). I read the standing rule's "no merge" as "do not merge a PR into main". Each time, the generated `fill_index.md`
conflicted, which marked the PR as conflicting and kept CI from running.
- `c5e051b69` merges `cf0691f54` (PR #991). Main's paper blob equals PR #991's head `e1cd50f5c`, which was already
  merge-checked.
- `98fed50f1` merges `0743e6c9d` (PRs #995, #996 and #1001). Main's `scripts/p1_explore.py` equals PR #1001's head
  `12ea4b11d`, the one the exploratory placeholders cite.
- `36cf0e01c` merges `81fe7bf35` (PRs #1003 and #986). It was clean, and the index regenerates unchanged. Hosted CI on
  `49aaf4c0c` had failed in shard 4: two `subprocess.TimeoutExpired` errors in
  `test_collector_analysis_manifest_id` while many seats' runs were queued. That shard had passed on `ccca7ff18`, and
  this PR changes no code. Rather than re-run that job on a stale merge ref, I merged so that CI, including PR #1003's
  new `paper1-render` workflow, runs against current main.
- On `d49b4d83c`, `ci` run 47369564128 passed all 20 jobs on its first attempt, and `paper1-render` run 47369564156
  passed: both layouts render this paper in draft mode.
- `5c649ee35` merges `96fe90c19` (PR #992, BYTES fill sources). The index conflicted again and is regenerated with
  main's builder, and `tests.test_paper1_fill_sources` passes on the merged tree. PR #992's builder already gives
  P1-BY-AR-MISSES the RL-239 source (`h1.json` checks). P1-BY-FITRANGE gets the generic release-record source;
  a narrower pointer (Table 7 for b and R, Table 8 for τ) belongs in the builder.
- In both merges `paper1.md` merged without conflict, and each merge commit only regenerates `fill_index.md`.
- `RUN_STATE.md` and `docs/process/CURRENT.json` arrive from main unchanged. The merged FILL id set is exactly main's ids
  plus P1-BY-AR-MISSES and P1-BY-FITRANGE.

**After PR #995 landed** (commit `65380f435`):
- The Multiplicity paragraph's `Table [P1-FAMILY-TABLE]` now reads "Table 15".
- Table 15 moves directly below that paragraph, beside registration §10's sentence, as RL-237 item 2 asks. Its lead-in
  drops the "no pack-wide claim" clause, which PR #995's paragraph already states.
- The RL-239 row is entered in `docs/bytes/DEVIATION-LOG.md`.
- The removed-endings check was re-run over the whole merged paper: none of the five removed endings appears anywhere,
  including main's new text.

At head `65380f435`, add these offsets to the table's line numbers:
- 11 for the Figure 4 caption and §7.3 H1-H2 (to 1407);
- 29 for 1497-1825;
- 31 for the exploratory placeholders;
- 36 for Appendix C.

Table 15 itself is now at 1432-1458.

**Blind status.** Unchanged: no BYTES value was read.
- Sources: RL-237 (`ddcece181`) and RL-239 (`f331fa3a5`); the lead's fix list; the three simulated reviews; the stale-text
  and gap reports; and code at `8a5496581` (`joulewise/bytes_analysis.py`, the same blob as `f6304fcba`).
- Also read: `scripts/p1_explore.py` at PR #1001 head `12ea4b11d`, and the PR #995 diff and its
  `docs/bytes/DEVIATION-LOG.md`.

| Item | Where | Change |
| --- | --- | --- |
| RL-239 item 3 | 1307-1312 | Envelope named once at first use, in the Figure 4 caption: "fit-cell endpoint envelope (registered term: prediction interval)". Later explanatory text says "envelope"; registered sentences keep "prediction interval". The caption's line 1306 stays untouched so that PR #995's edit of 1304-1305 still merges. |
| RL-239 item 1, P1 | 1362-1369 | §7.3: the precedence rule; what the envelope does not carry (departure from a line, model-to-model error, error in a measured τ); one residual df per line; the time line uses a measured τ. |
| P2 | 1383-1388, 1398-1407 | §7.3 H2: e = P₀τ + εb + ρR per decode pass; 1/τ² weighting; shared-τ error; ε as a fitted slope per format-derived GB on this roster; HC3 nominal and conditional on the mapped meter energies; the other refusal reasons. |
| P3 (RL-237) | 1451-1475 | **Table 15**, the error-control families, at the end of §7.3. Columns: unit and target, scope, level and divisor, refusal, coverage, and the assumptions under which the error claim holds. Rows: H1 checks; the answer (no family of its own); H2 primary intervals (realized k: 9/9/11 at full roster); labelled alternatives; sensitivity lines. A source comment says it fills `Table [P1-FAMILY-TABLE]` from PR #995. |
| P1 | 1497-1502, 1512-1514 | Reading guide: "envelope"; error control bounds wrong exclusions only; no word or answer identifies the physical traffic. |
| P1 | 1571-1574 | New fill `P1-BY-FITRANGE`: whether each held-out model lies inside or outside the fit set's range in b, R and τ. |
| P1 | 1654-1672 | **Literal readings** beside every word and answer, and the precedence note. |
| RL-239 item 2 | 1675-1699, 1740-1755 | W1, W2, W5, A1 and A2: first sentences kept; endings replaced by the ruling's texts verbatim. A1 and A2 carry `P1-BY-AR-MISSES`. A2's short-form marker carries A1's description, because the fill tools need the "id \| description" form. |
| RL-239 precedence | 1722-1738 | "What the answer says" uses the ruling's precedence sentence and reading, verbatim. |
| P2 | 1776-1778, 1807-1825 | Table 10: k is the realized divisor. "How H2 is read" adds: ε's label; ρ's signed interval; both clauses of "resident adds nothing"; no equivalence claim; realized k; refusal reasons. |
| P2, P4 | 1861-1903 | Exploratory placeholders `Table [P1-H2-SENS]` (X3: leave-one-model and leave-one-sub-pack refits, leverage, correlation, unweighted energy-scale fit) and `Table [P1-QUANT-PAIR]` (X4: Qwen3-8B 4-bit vs 8-bit, descriptive across sessions, no quality comparison). No numbers. |
| Appendix C | 2483-2506 | RL-239's sentences, listed separately with the ruling's disclosure (the ruler had read the outputs). The † note's scope covers every later table that names the model. |
| Structure | three figure comments | Image syntax inside the Figure 5-7 placeholder comments was a hard defect for `check_markdown.py`. Round 1 had introduced three; reworded, it now reports zero. |

Verification:
- **Fill tests:** the two working-paper fill tests pass.
- **Structure:** `check_markdown.py` reports 0 hard defects.
- **Wording lint:** `licence_check_b5.py` shows the same two Part 1 findings as base.
- **Diff:** `git diff --check` is clean.
- **Fill index:** regenerated. It lists 67 distinct ids over `paper1.md` and the variants; its "new" count (59) means
  ids outside the old placement registry, not ids added here. This PR adds only P1-BY-AR-MISSES (two occurrences) and
  P1-BY-FITRANGE; no id is removed or renamed.
- **RL-239 texts:** each quoted replacement is present, ignoring whitespace, and none of the five removed endings remains.
- **Merges:** `git merge-file` merges this paper cleanly with the heads of PRs #991, #995, #997, #998 and #999 one at a time. Applied in sequence, the only conflicts are among those PRs themselves (#991/#995, #995/#999, #998/#999); they appear without this PR too and none touches its lines.
- **Not run:** the HTML build, because `markdown_it` is not installed here.

### Deviation-log row for RL-239: entered after PR #995 landed

While `docs/bytes/DEVIATION-LOG.md` existed only in open PR #995, adding it here would have been an add/add conflict.
The row was therefore drafted here first. Once PR #995 landed, the row below was appended to that log (`65380f435`). It
follows the log's columns and quotes RL-239's disclosure:

```
| 2026-12-04, simulated systems, measurement and statistics reviews and the PR #1004 review, none of which had seen the stage-2 outputs | Branch texts 6.5.W1, W2, W5, A1 and A2, written before the outcome, ended with mechanism readings that the registered word and answer rules do not test: each rule tests one line's directional miss, and `active` is printed when both the resident and the bytes pattern hold. | The branches keep their first sentences and words; RL-239's literal directional readings and precedence note replace the endings, and the new fill P1-BY-AR-MISSES prints the bytes and time misses. No word, estimator, threshold, population or decision rule changes. The lead had read the released BYTES stage-2 outputs (RL-201 §4.4) before writing this ruling. The ruling is triggered by four reviews that did not see those outputs, all made between 01:27 and 02:56 PST on 2026-12-04. | [RL-239](https://github.com/mpmdw/JouleWise/blob/f331fa3a5/docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md#L29612-L29643) |
```

### Round-2 handoffs

- **After PR #995: done here.** The placeholder is resolved to Table 15, and the RL-239 log row is entered.
- **PR #994 (renderer):**
  - Render `P1-BY-AR-MISSES` (RL-239 item 4) for A1 and A2.
  - `P1-BY-FITRANGE` is a descriptive fill, from Table 7 (b, R) and Table 8 (τ).
- **PR #1001 (merged; lead run):** the two placeholders name the `h2-sens` and `quant-pair` outputs they expect.
- **Figure numbering vs PR #1003 (lead).** The build code's `BYTES_FIGURES` expects Figure 6 = `bytes-h1.pdf` and
  Figure 7 = `bytes-h2.pdf`, with the pipeline schematic kept as Figure 5. This PR, from round 1, numbers the BYTES
  figures in reading order: Figure 5 = H1 (`fig_p1_bytes_h1.svg`), Figure 6 = log ratios, Figure 7 = H2. The
  pipeline becomes Figure 8. Draft builds accept caption-only figures, so nothing fails now. A final build would
  refuse once images are authored. Either `BYTES_FIGURES` follows this numbering, or the figures are renumbered.
  Both are outside this brief.
- **PR #1004 (scaffold):** its item 5 places the envelope naming at §7.3. Here it sits at first use, in the Figure 4
  caption, and §7.3 uses "envelope" after it.
- **Research lead:** the round-1 branch-gloss question is answered by RL-239. The rest-boundary answer still has no
  print site.
