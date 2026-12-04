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

## Round 3 (lead's brief, 2026-12-04 10:10 PST)

The lead's brief responds to the Sol review of PR #1005 (`/Volumes/JW-EXT/scratch/sol-review-pr1005-1204/REPORT.md`,
CHANGES_REQUIRED at `250b354c7`) and gives a decision for each finding. Main `1727763b0` (PRs #1000, #993 and #1004) was
merged into the branch first, at `c8f22a4ca`, a clean merge that only regenerates the index. The round-3 changes are in
commit `383f55a04`, and the line numbers below are at that commit.

**Blind status.** No BYTES value was read. Sources:
- the review;
- RL-239 (`f331fa3a5`; the same text at `origin/audit/2026-11-10-fable` `2df78df25`, lines 29612-29643);
- the merged scaffold (`docs/paper/paper1/drafts/intro-conclusion-scaffold.md`, §0 item 2 and C5 rules 4 and 6);
- code at `8a5496581`: `joulewise/bytes_analysis.py`, the same blob as `f6304fcba`;
- on main: `scripts/bytes_figures.py`, `figures/templates/*.caption.md` and `docs/paper/build/paper_pdf.py`.

The scaffold's C5 rule 4 says that the fit-line branch "was not reached" in the released analysis. I drafted branch
6.5.F1 knowing that, because the lead asked for it.

| Finding | Where (`383f55a04`) | Change |
| --- | --- | --- |
| 1 HIGH (lead: proxies, not traffic) | 1228, 1232, 1234-1251, 1257-1265 | The §7 title says "predicts" rather than "drives". §7.1 now says that Part 2 compares three predictors and nothing more. It does not test which weights a token reads or what memory traffic occurs, and it attributes no energy to the processor or the memory chips. "Bytes read per pass" becomes "format-derived bytes per pass", and dense and MoE models are described through b against R rather than through reads. §7.2 defines the rest as an arithmetic residual boundary, not a measured component, and BYTES attributes no energy at any boundary to memory. Line 1232 carries PR #998's "assigned energy to". |
| 2 HIGH (lead: gate the reading) | 1769-1803, Appendix C 2605-2622 | RL-239's precedence sentence and directional reading move into the inline sub-branch **6.5.A1b**. It is kept only when all three MoE rows of the record's `misses` have `resident_above` and `bytes_below` true. This is the same test the figure pipeline's `_moe_summary()` uses for its caption sentence. Otherwise A1 ends at the `P1-BY-AR-MISSES` fill. "What the answer says" describes the condition without printing the reading. Appendix C quotes A1 up to the fill and states A1b's condition. |
| 3 HIGH (lead: merged numbering) | 1552, 1606-1609, 1643-1657, 1916-1925, 2091-2093, 2711-2734 | The figures follow the merged numbering. Figure 5 is the pipeline again, identical to main. Figure 6 is a live image line, `figures/bytes-h1.pdf` (rails). Figure 6b, the DC input, is placed by the build. Figure 7 is `figures/bytes-h2.pdf`. The rest panel becomes S1 and the log ratios S2, in an unlettered "## Supplementary figures" section after Appendix D. The build places that section in the supplement. The authored captions are short and leave the marker key, arrows, counts and word meanings to the `.caption.md` sidecars. Each S1/S2 image line is a FILL (`P1-BY-FIG-S1`, `P1-BY-FIG-S2`), because a draft build refuses a missing asset other than Figures 6 and 7. |
| 4 MED (lead: narrow coverage) | 1444-1445, 1536-1539 | Table 15's H1 row now covers false exclusions only: at one boundary, under a null that the line is exact at the models' fixed predictor values. A wrong line can overlap and turn a word into `unresolved` while every cell covers, so no guarantee attaches to a word. The answer row has no separate guarantee. The reading guide says the same. |
| 5 MED (lead: refusal case and rest slot) | 1622, 1682-1686, 1757-1767, 1822-1836 | New branch **6.5.F1** handles the record reason `H1 requires complete fit cells` and mirrors scaffold C5 rule 4: no H1 word for any model, no answer, the reason verbatim, and computed points as description only. W6 and A4 do not apply there. A new fill **`P1-BY-AR-rest`** prints the rest answer here only, since the abstract and conclusion keep RL-201's rails and DC input scope. The AR comment gives each refusal's fill text. The BY-LABEL-1 comment now separates the pass-status clause from fit availability, and Table 9's caption names F1. |
| 6 MED (lead: H2 wording) | 1540-1546, 1894-1906, 1927-1950 | At the result sites ε is "a fitted association in J per format-derived GB on this roster, not a measured energy per byte". 6.5.H1 drops "add nothing measurable" and prints the signed ρ interval and the registered positive-slope criterion beside the issued flag. 6.5.H2 reads a positive ρ as an association, not an effect of residence. Both add a new fill, **`P1-BY-H2-RHO-ALT`**: ρ's label-offset interval and decision, or the record's unavailability flag. "How H2 is read" says that a coefficient is not a causal effect. |
| 7 MED (lead: divisor, refusal, availability) | 1448, 1838-1883, 1961-1964 | Table 10 now covers each of these points: <ul><li>The two-pass line runs whenever a model has no point *or* used the fallback, and repeats the primary fits when no model used it. It reuses the primary line's k rather than counting its own intervals, and both are printed.</li><li>`singular H2 design` also covers collinear regressors.</li><li>P₀ and c print with HC3 and OLS intervals, plus dβ/dδ in W per ms, and are not counted.</li><li>The OLS interval is at the same critical value.</li><li>Where meter response bounds are missing, the label-offset interval and its decision are unavailable, with the record's flag.</li><li>Tier deviations are described separately from coefficients, with their own half-width construction.</li></ul> Table 15's sensitivity row and branch 6.5.P1 say the same. |
| 8 LOW | 1611-1615; `build_fill_index.py` | `P1-BY-FITRANGE` names its exact source in the generator: `model_estimates.json` rows, primary / `gross primary`, with the full-precision `bytes`, `resident` and `time`. The range is the minimum to maximum of the three fit rows, as `bytes_figures.py` computes it, and the fill prints explicit `unavailable` states. New cases cover `P1-BY-FIG-S1` and `-S2`. |
| 9 LOW | 1695-1696, 1704-1707, 1731-1735, 1622 | `neither` reads miss directions from the interval endpoints, and a log ratio is "undefined" when either energy is not positive. W5 keeps the ruled text and adds one availability sentence after it. "What the answer says" no longer claims that a single word shows whether a line overlaps; per-line overlap is in Table 9's consistency columns. A model without a point has no literal reading. |
| 10 LOW | 1329, Appendix C 2597; `drafts/rl239-branch-template.md` | A new template keeps RL-239's five texts byte-identical, copied by script from the ruling lines. It documents the wrap, W5 `(…)` and A2 short-marker substitutions, the A1/A1b split, the W5 addition and how to check them. Appendix C refers to Figure 4 instead of repeating the envelope term. W3 is unchanged. The adjacent literal reading for `time` notes that an affine time line's overlap does not show constant power. |
| 11 LOW | `DEVIATION-LOG.md` row 2; 1576-1579 | Row 2 now says that each *answer predicate* tests one line's directional miss, while the word rule counts which envelopes overlap. Table 8 carries the issued pass-1 label "request-end OS-window sensitivity (post hoc; not a registered result)". |
| 12 LOW | process | The index is regenerated, and the merges are reported below. Ledger rows 1, 4 and 5 are left for the lead. |
| Found here | 1408, 1419, 1844, 1860 | In `P̄_rest` and `P̄_rails` the combining macron makes `_` open emphasis. That broke the Table 10 caption's italics, so a final build could not pair the caption with its table (`unresolved cross-reference paper-table-10`). The underscores are now escaped as `P̄\_`. Round 1 introduced this; draft builds never showed it, because Table 10 is still a FILL. |

**Deviation-log row 3.** Branch texts written before the outcome changed after the release: the A1b condition, the H1
and H2 rewording, the W5 sentence and the new F1. Row 3 records this, together with RL-239's disclosure that the deciding lead
had read the outputs. Its authority column reads "Lead's round-3 decisions on PR #1005 (ruling id pending)". Appendix
C carries a matching sentence. **The lead should confirm the disclosure and assign an RL id.**

**Verification at `383f55a04`.**
- **Fill tests:** the two working-paper fill tests and `tests.test_paper1_fill_sources` pass (10 tests).
- **Index:** regenerated, with output "76 57 66 58". The new ids are P1-BY-AR-rest, P1-BY-H2-RHO-ALT, P1-BY-FIG-S1 and P1-BY-FIG-S2. No id is removed or renamed.
- **Wording lint:** `licence_check_b5.py` still shows the same two Part 1 findings (L748, L1000).
- **Diff:** `git diff --check` is clean.
- **`check_markdown.py`: 2 hard defects.** Both are the missing assets of the live Figure 6 and 7 image lines
  (`figures/bytes-h1.pdf` and `bytes-h2.pdf`), which the lead's decision requires. The merged build tolerates them in
  draft, CI does not run this check on `paper1.md`, and they clear when the released figures are placed. Before this
  round the count was 0.
- **RL-239 check:** a seat script applies the template's §4. A1+A1b, A2, W1, W2 and W5 equal the ruled texts. The
  directional reading occurs nowhere outside A1b, and the envelope term is spelled out once in printed text.
- **Structure against the merged build** (seat driver, structure steps only, no LaTeX, pandoc 3.1.3):
  - Draft (the real paper, as CI builds it) passes: 57 FILLs, 23 tables, figures 1-7 in the main part and B1, S1 and S2 in the supplement.
  - `--final` passes on a synthetic copy. Every FILL is replaced by synthetic text: S1 and S2 by image lines, and Tables 8-10 by one-row tables. Branch wrappers and comments are removed, and the figure directory holds dummy PDFs with sidecars built from the templates.
  - Steps run: `read_source`, `include_bytes_captions`, `partition`, the table inventory, `pending_tables`, the bibliography count and `expected_reference_links`.
  - Result: Figures 5, 6, 6b and 7 in the main part; B1, S1 and S2 in the supplement; 284 reference links resolved. Nothing outside this region failed.

**Merges with the open Paper 1 PRs** (`git merge-tree`, at `383f55a04`). All three now conflict in `paper1.md` as well as
in the generated index. Each conflict comes from this round's required edits:
- **PR #997, head `79e8b45ad`** (new since the review): its head now also rewrites the §7.2 Boundaries paragraph. It adds an
  "allocation by boundary" sentence and keeps "the energy of reading memory is split". Resolve by taking this PR's paragraph,
  which follows the lead's decision. PR #997's §3.3 sentence is unaffected.
- **PR #998, head `f303c58a0`:** it adds §6.9 just before §7 and edits line 1232. Resolve by keeping PR #998's §6.9, then this
  PR's §7 heading and paragraph, which already carry "assigned energy to".
- **PR #999, head `08735a9b8`:** both PRs append at the end of the file. Keep both, with Appendix E before "Supplementary figures".
- In every case, regenerate `fill_index.md` after resolving.

**For the lead or the ruling owner.**
- **§3.3 opening (RL-201 §1.3, ruled):** it still says that "the energy of reading memory is split between the rails and
  the rest (Section 7.2)". That now contradicts §7.2, and it needs a ruling to change. The introduction's line 116 ("a
  pre-registered test of what drives decode energy per token") also uses "drives". Both are outside this region; left
  unchanged.
- **Figure sidecars:** `figures/templates/bytes-h1.caption.md` spells out "fit-cell endpoint envelope (registered term:
  prediction interval)". A final build therefore prints the term in Figures 6, 6b and S1 as well as Figure 4. One
  placement needs either a template edit (PR #1000's lane) or a ruling that sidecars may repeat it.
- **Lead's wording vs accuracy:** the brief says "three format-derived predictors", but τ is a measured duration. §7.1 says
  "two predictors are counted from the model files and the third is a measured duration".
- **Renderer (PR #994):** it needs slots for:
  - `P1-BY-FITRANGE`, `P1-BY-AR-rest` and `P1-BY-H2-RHO-ALT`;
  - P₀ and c rows, with intercept offset sensitivities in W per ms;
  - the OLS interval beside every coefficient;
  - the A1b condition.

**Disclosures.**
- While reading RL-201 §1.3 in the rulings file (around lines 24755-24775), I saw the known-bytes stream test's values,
  and paper lines 1222-1224 hold Part 1 replication numbers. Neither was used.
- The `git merge-tree` check printed PR #998's §6.9, which repeats Part 1 decision intervals already in the paper. Not
  used.
- The structure driver ran a pandoc 3.1.3 binary that an earlier round copied from another seat's scratch into this
  seat's `tmp/tools`. It reads no data.
- No custody, stage-1, release, stream or events file was opened, and no SSH was used. `RUN_STATE.md` and `TASK_QUEUE.md`
  equal main's.

## Round 4 (lead's brief, 2026-12-04, RL-243)

The lead's brief applies RL-243 (Mythos 5.2, research lead; `origin/audit/2026-11-10-fable` at `3c04907f3`,
`RESEARCH-LEAD-DECISIONS.md` from line 29694) in the regions this PR owns. Main was merged twice:
- `462f97b88` (PRs #1011, #1002 and #1009) at `505731391`. The Multiplicity paragraph and the deviation log conflicted, and both were resolved to main's text plus this PR's rows.
- `dc3783fd1` (PRs #997, #1013 and #1006) at `9ff96b383`, after the round-4 commit `725958a64`. One conflict, described below.

Line numbers below are at `9ff96b383`.

**Blind status.** No BYTES value was read. Sources:
- RL-243 and RL-239 (ruling text);
- paper draft `037582d69` (27 October 2026), for the six withdrawn endings;
- PR #994's renderer at `d2cff53ce` (`scripts/bytes_fill.py`, code only);
- PR #1012's tool at `081d5df59` (`scripts/p1_explore.py`, names and the refusal sentence only);
- main's `scripts/bytes_figures.py`.

| RL-243 item | Where | Change |
| --- | --- | --- |
| RL-239 amendment: A1 | 1960-1975 | A1's text after "beyond the registered uncertainty." is RL-243's replacement, verbatim. It ends with the precedence sentence, "The registered rule checks the resident pattern first, so it prints `active` whether or not the bytes line also misses." |
| RL-239 amendment: conditional sentence | 1964-1968 (A1b), 1942-1945 (AWb), comments at 54-61 and 2701-2707 | Sub-branch **6.5.A1b** now holds RL-243's sentence ("At this boundary the bytes line also underpredicts all three MoE models: …"). It is kept only where all three MoE rows of the record's `misses` have `bytes_below` true. "What the answer says" prints the precedence sentence and a new per-boundary branch, **6.5.AWb**, with the same sentence and the same condition. The abstract and conclusion comments say to print it with an `active` answer they quote, under the same condition. PR #994 at `d2cff53ce` already prints this text (`BOTH_PATTERNS`), and so does main's figure caption (PR #1013). |
| RL-239 amendment: W1/W2 caveat and W3 | 1870-1884 | W1, W2 and W3 each keep their first sentence, followed by RL-243's two caveat sentences. W3's constant-power ending is withdrawn. |
| RL-239 amendment: item 1's wording | `DEVIATION-LOG.md` row 3 | The Departure cell begins "The branch endings, written before the outcome (paper draft `037582d69`, 27 October 2026; the registration fixes only the question, the words and the rules), …" and quotes the six withdrawn endings (W1, W2, W3, W5, A1 and A2) verbatim from `037582d69`. A script checked each quote against that commit. The Effect cell describes the amended texts. The Authority cell cites RL-239 and RL-243. |
| RL-239 amendment: the "decide" sentence | 1840-1846 | "The registered comparison is read on the three MoE models: … It is a comparison of predictions, not a test of mechanism." The introduction's change (:62) came from PR #1011 and is not duplicated. |
| RL-239 amendment: withdrawal sentence | 2011-2017 | Printed once, after F1, before **H2.** |
| Paper-bound decision 3: rest answer | 1918-1931, 1778-1780, 2700-2707 | The rest answer prints beside the rails and DC-input answers, with the same templates and fills. Table 9's caption names the answer rows that PR #994 appends to the slot: one per boundary, all three. The conclusion slot's gloss asks for one sentence that states all three answers. The abstract keeps the rails and DC input, which it names. |
| (d) X4 | 2149-2160, 2184-2191 | The X4 entry gets the two added sentences after "…not a paired contrast." and the replacement last sentence. The block opens with the two ruled head sentences, which name all five analyses. |
| (d) X4: pack-wide divisor | 2201-2221 | A new entry, *One divisor across the pack*, and a placeholder caption for Table [P1-PACKWIDE]. The divisor is the sum of the recorded family sizes (92 at full roster). The table gives words, answers and primary H2 intervals at both divisors, with the reproduction-or-refusal rule. It is computed once with `scripts/p1_explore.py x5-packwide` (PR #1012). |
| Decision 4: exploratory home | 2149 | The block's label is "Exploratory analyses (added in response to review)". One added sentence says that the enclosure and drift analyses are printed with Part 1's results. The block stays where it was in §7.5. |

**Also aligned with RL-243 (not listed in the brief; please confirm).**
- **F1 (1995-2009).** It now reports a computed held-out point only as its measured value and interval, with no prediction, envelope or log ratio. It is kept if and only if the record's `unavailable` list has the reason. This is RL-243 (a)'s amendment of scaffold C5 rule 4, which F1 mirrors.
- **Table 15's caption (1602-1605).** It now says "the divisors that registration §10 fixes and the frozen analysis applies". The old wording, "as implemented", is the phrasing RL-243's RL-237 amendment says reads like drift.
- **Appendix C (2874-2918), the template file and deviation-log row 4.** Appendix C and `drafts/rl239-branch-template.md` carry the amended texts. Row 4 drops its A1b part, which RL-243 now governs, and cites RL-243 (a) for F1.

**Merge of `dc3783fd1`: §7.2 "Boundaries" (1397-1411).** Two edits were made at about the same time without sight of each other:
- this PR's round-3 text (the lead's decision on finding 1: the rest is a residual boundary, and no energy is attributed to memory);
- PR #997's MED-3 (10:25 PST), which kept "the energy of reading memory is split …" and qualified it as "an allocation by boundary, not a measured split".

The merge keeps this PR's text, as round 3 recommended, and adds #997's "(Sections 3.2 and 3.3)". A comment records both. **The lead should confirm.**

**Verification at `9ff96b383`.**
- **Fill and consistency tests:** the two working-paper fill tests, `tests.test_paper1_fill_sources` and `tests.test_paper1_consistency` pass (26 tests).
- **Index:** regenerated, with output "76 57 66 58". No id is added, removed or renamed. The `P1-BY-CONCLUSION` gloss changed.
- **Ruled-text check:** a seat script (`tmp/r4/check_rl243.py`) applies the template's §4.
  - A1, A1b, AWb (with "At ⟨boundary⟩"), A2, W1, W2, W3 and W5 equal the ruled texts.
  - The comparison, withdrawal, block-head and X4 sentences each occur once in §7.5. The withdrawal sentence sits between F1 and **H2.**
  - The six withdrawn texts and RL-239's old caveat occur nowhere in printed text.
  - Outside the branches, the conditional sentence occurs only in Appendix C's quote.
- **`check_markdown.py`:** the same 2 expected missing assets (`bytes-h1.pdf` and `bytes-h2.pdf`).
- **`licence_check_b5.py`:** the same two Part 1 findings (L748, L1000). They are also present on main `dc3783fd1`.
- **Diff:** `git diff --check` is clean.
- **Structure against the merged build** (seat driver, pandoc 3.1.3):
  - Draft passes: 57 FILLs, 26 tables, 10 figures.
  - `--final` on the synthetic copy passes: 29 tables, and Figures 1-7 and 6b in the main part with B1, S1 and S2 in the supplement.

**Merges with the open PRs** (`git merge-tree` at `9ff96b383`):
- **PR #1012 (`081d5df59`):** clean.
- **PR #998 (`8423f00bb`):** conflicts in `paper1.md`. It adds §6.9 just before §7 and edits the §7 heading and §7.1 opening line. Keep #998's §6.9, then this PR's §7 heading and §7.1, which already carry "assigned energy to".
- **PR #999 (`84b467962`):** both append after D.7. Keep both, with Appendix E before "Supplementary figures".
- **PR #994 (`d2cff53ce`):** conflicts only in its own non-paper files, because its base is behind main.
- **Every case:** regenerate `fill_index.md` after resolving.

**For the lead.**
- **AWb's substitution.** In "What the answer says", RL-243's sentence begins "At ⟨boundary⟩" instead of "At this boundary", because that paragraph covers all three boundaries. The template records this as a placeholder substitution. A1b keeps the ruled text exactly.
- **Reading guide (1701).** "The mixture-of-experts models decide the test." is unruled prose that RL-243 did not address. It sits uneasily with "a comparison of predictions, not a test of mechanism". It is left unchanged for a ruling. One possibility: "The registered comparison is decided on the mixture-of-experts models."
- **The scaffold** (`drafts/intro-conclusion-scaffold.md`, lines 319 and 400; C7-R) still quotes the old conclusion gloss and limits the answer to the rails and DC input. RL-243's decision 3 supersedes this, and the scaffold lies outside this PR.
- **Deviation-log row 4** (H1/H2 wording, W5 qualifier, F1, and the round-3 T9 and `P1-BY-FITRANGE`) still has no ruling id. RL-243 lists it as an open batch, "the lead's unnumbered paper edits".
- **Merge order.** RL-243 decision 7 requires the RL-239 row to be on main before PR #994's fill merges, and only this PR carries it.
- **§3.3 opening (RL-201 §1.3, ruled):** still says that the energy of reading memory is split between the rails and the rest. See the §7.2 resolution above.

**Disclosures.**
- The merge-tree output again printed PR #998's §6.9, which repeats Part 1 decision intervals already in the paper, and the merge diff of `dc3783fd1` listed PR #997's validity tables. Neither was used.
- No custody, stage-1, release, stream or events file was opened, and no SSH was used. `RUN_STATE.md` and `TASK_QUEUE.md` equal main's.

## Round 5 (lead's brief, 2026-12-04 14:30 PST; review sol-review-pr1005r2-1204)

The lead's brief is the last writer round, granted as a round-cap exception. It applies the second Sol review
(`/Volumes/JW-EXT/scratch/sol-review-pr1005r2-1204/REPORT.md`, CHANGES_REQUIRED at `f02870350`) and uses its
replacement text. Commits:
- `46dedd0c8`: the round-5 edits.
- `3a29322aa`: merge of main `c48502ded` (PRs #999, #1012 and #1010). PR #999 merged before this PR, so this PR
  resolves the conflicts with it, as the brief directs ("whichever merges later resolves them").
- The commit that adds this section: one stale comment in §7.2, the H1 sidecar's predictor names, and the
  regenerated index.

Line numbers below are at the commit that adds this section.

**Blind status.** No BYTES value was read. Sources:
- the review;
- the research lead's cold read (`/Volumes/JW-EXT/scratch/mythos-p1-coldread-1204/REPORT.md`), for its line references;
- the frozen evaluator's no-answer reasons (`joulewise/bytes_analysis.py` at `f6304fcba`, code only);
- registration §1's known-bytes sentence at `d7098081d` (line 45), which the paper already quoted in Appendix C;
- PR #999's Appendix E as merged on main.

**Dispositions of the review's ten findings.**

| Finding | Disposition | Where |
| --- | --- | --- |
| R1 HIGH: physical-read and component claims | **Fixed in the regions this PR edits**, with the review's text. The known-bytes sentences replace registered text (registration §1; RL-201 §1.3), so they are recorded as deviation row 5, ruling id pending. **Not changed**, because this PR does not edit those regions: the introduction (:67), contribution (:131), scope (:146) and background (:219) sites, and the cold read's L62, L126 and L141. W1's "bytes read per pass" is unchanged too: RL-239 keeps W1's first sentence, and the review says that change needs the ruling owner. | Abstract 42; §3.3 383 and 390; §7.1 1474-1477 (the registered question follows as an attributed quotation, as R1 allows); §9 2825; Appendix C 3105; `DEVIATION-LOG.md` row 5 (line 13); H1 sidecar ("format-derived bytes per pass, resident weight storage and decode time"; "the bytes line") |
| R2 MED: "decide the test" | **Fixed**, verbatim. The registered dense-model sentence follows unchanged. | 1815 |
| R3 MED: #994's causal H2 label | **Deferred to PR #994's lane** (the brief). | — |
| R4 MED: no-answer paths | **Figure part fixed.** The sidecar prints the evaluator's reason in the review's two sentences, an unavailable word prints as "no H1 word", and an unknown reason raises. A new test covers both reasons, the word status and the unknown reason, on the panel and through a loaded fixture. **Deferred:** #994's conclusion paths to its lane; the scaffold (:319, :400-404) to its owner. | `scripts/bytes_figures.py` 42-49, 272, 277-285; `tests/test_bytes_figures.py` 184 |
| R5 MED: Table 10 and FITRANGE fill outputs | **Deferred to PR #994's lane** (the brief's "#994 fill findings"). The review says the draft placeholders can remain in #1005 as acceptance conditions for the fill. Its first two bullets would replace two sentences of Table 10's caption, which this PR owns. They are not applied; see "For the lead". | — |
| R6 LOW: quotation bytes and envelope | **Fixed.** Each ruled text is one line, byte-equal to the template, at every print site in §7.5 and Appendix C. AWb is "⟨Boundary⟩." followed by the unchanged sentence. A2 keeps its long FILL marker and W5 its LOGR fill, which the review allows at fill time; the template records both. The sidecar names the envelope once. S2's caption has the review's two sentences. | AWb 2045; sidecar line 1; S2 3515; `drafts/rl239-branch-template.md` |
| R7 LOW: exploratory heading and place | **Fixed.** The heading is `### Exploratory analyses (added in response to review)`, the same line as PR #998's Part 1 heading. The review proposed `####`, but the brief requires exactly Part 1's heading. The block follows §7.5's agreement paragraph and points once to Part 1's block, which arrives with PR #998. | 2262-2263 |
| R8 MED: #998 and #999 conflicts | **#999: resolved in `3a29322aa`**, as R8 specifies (below). **#998: not pre-resolved**, as the brief directs; whichever merges later resolves it. | 3255, 3503 |
| R9 MED: ledger rows 1, 4 and 5 | **Evidenced by this report** (below). Rows 2 and 3 carry the final head. | — |
| R10 NIT: deviation row 3 | **Fixed**, verbatim. | `DEVIATION-LOG.md` line 11 |

**Merge of `c48502ded` at `3a29322aa`.**
- **Conflict.** Both sides appended a section after D.7. Appendix E comes first (3255) and "Supplementary figures"
  after it (3503), as R8 specifies. The build puts both in the supplement, because an "Appendix" heading moves
  everything after it there.
- **Table E2 (3325-3326).** PR #999's comment set two rows (RL-239 and RL-243) to print once PR #1005 carried the
  branch texts and the RL-239 deviation row. Both are now on this branch, so the rows print after the RL-237 row,
  with the cells exactly as that comment set them. FACT T04 now numbers the group row (33), and the comment records
  the merge in place of the pending condition. **The lead should confirm.**
- **§7.2 comment (1507-1509).** It said the §3.3 opening "still says" that memory energy is split. It now says that
  round 5 replaced that opening.
- **Other checks.** `fill_index.md` was regenerated ("76 57 66 58"). `RUN_STATE.md` and `TASK_QUEUE.md` equal
  main's bytes.

**Gate-ledger evidence for rows 1, 4 and 5**, as the brief assigns it.
- **Row 1, independent review by a non-author with a lens that executes the code.** Two Sol reviews (gpt-6.1-sol),
  neither by this PR's author:
  - `sol-review-pr1005-1204` (`/Volumes/JW-EXT/scratch/sol-review-pr1005-1204/REPORT.md`): 12 findings,
    CHANGES_REQUIRED at `250b354c7`. It ran `scripts/check_gate_ledger.py` against the PR body and head. It also
    executed synthetic probes of the frozen H1 functions (precedence, overlap, missing fit lines, rest answers, null
    ratios), an H2 collinearity probe and a PDF-partition probe on synthetic Pandoc nodes.
  - `sol-review-pr1005r2-1204`: 10 findings, CHANGES_REQUIRED at `f02870350`. It ran 66 focused fill-source,
    consistency and gate-ledger tests. It also executed synthetic probes of the frozen H1 functions, the evaluator's
    routing, the figure caption producer and the Pandoc partition.
- **Row 4, cold final pass on claims.** The two reviews above read the claims cold; neither had seen the stage-2
  outputs. The lead adds a delta check of the round-5 head before merging, and records that check; this report
  cannot record it in advance. No Fable pass was run for this row.
- **Row 5, findings dispositioned.**
  - The first review's 12 findings: the Round 3 table above. The second review's "Disposition of the prior review's
    12 findings" marks 2, 3, 4, 9 and 11 fixed and the rest partial. It routes each remainder to its own finding
    R1 to R10.
  - The second review's ten findings: the table above.

**Verification at the commit that adds this section.**
- **Tests:** 57 targeted tests pass, 11 skipped. They are the two working-paper fill tests,
  `tests.test_paper1_fill_sources`, `tests.test_paper1_consistency`, `tests.test_bytes_figures` and
  `tests.test_p1_explore`. The skipped tests need Matplotlib, which this shell lacks.
- **Ruled-text check:** the seat script `tmp/r4/check_rl243_r5.py` passes every check.
  - Each ruled text appears byte for byte, with no whitespace normalization, at its expected count.
  - AWb is "⟨Boundary⟩. " followed by the conditional sentence.
  - The exploratory heading line is exact.
  - The envelope term appears once.
- **Index:** `build_fill_index.py --stdout` equals the committed index.
- **`check_markdown.py`:** the same 2 expected missing assets (`bytes-h1.pdf` and `bytes-h2.pdf`).
- **`licence_check_b5.py`:** two Part 1 findings (L935 and L1237). The same two are on main `c48502ded` (L932 and L1234).
- **Diff:** `git diff --check` is clean.
- **Structure against the merged build** (seat driver, pandoc 3.1.3):
  - Draft passes: 57 FILLs, 31 tables, 10 figures.
  - `--final` on the synthetic copy passes: 34 tables, with S1 and S2 in the supplement.
  - Appendix E's five tables account for the rise from 26 and 29.

**For the lead.**
- **Ledger rows 1, 4 and 5** point to this report. Row 4 rests on the two Sol reviews and your delta check, not on a Fable pass. Please record the delta check when you make it.
- **Ruling ids.** Deviation rows 4 and 5 have none yet. Row 5 replaces registered text, the known-bytes sentence of registration §1 / RL-201 §1.3, under your round-5 decision. The deciding lead had read the outputs, and the row says so.
- **Table E2's two new rows** come from PR #999's own instruction. They are the only edit in #999's region beyond the conflict resolution.
- **R5's Table 10 sentences** ("The primary fit uses every model with a point. …" and "A printed two-pass sensitivity line gives the number of intervals it emits …") are manuscript text in this PR's region. Per the brief, they went to #994's lane unapplied. Whoever lands the fill needs them in `paper1.md`.
- **R1 sites left unchanged:**
  - W1's "bytes read per pass" (1981), which needs the ruling owner;
  - :67, :131, :146 and :219, and the cold read's L62, L126 and L141;
  - abstract line 25, "the weights each token reads", which R1 did not name.
- **Untested here:** the S2 plot label change in `scripts/bytes_figures.py`. Matplotlib is missing locally, and hosted CI also skips those tests.
- **Carried from round 4:** the §7.2 merge choice, and the scaffold (C7-R; also R4's scaffold bullet).
- **Merge order:** PR #998 still conflicts with this branch. RL-243 decision 7 still needs this PR on main before PR #994's fill merges.

**Disclosures.**
- The cold read was read for its line references to manuscript prose.
- No custody, stage-1, release, stream or events file was opened, and no SSH was used. `RUN_STATE.md` and `TASK_QUEUE.md` equal main's.
