# Paper 1: validity and boundary table, related work by evidentiary question (gap survey tasks 5 and 7)

4 December 2026 · Opus 5.5 writer seat `op-p1-validity-1204` · base `origin/main` `e8ebbb1dd`, rebased on `5219e155`

Scope is the gap survey's task 5 (validity and boundary table) and task 7 (related work as a comparison of
evidentiary questions), with line references to `paper1.md` at `e8ebbb1dd`. Text only. No number, registered
sentence, estimator, threshold, population, print, branch or fill slot changed. Every `{{FILL: …}}` marker and
ID is intact; `fill_index.md` was regenerated because its locations moved, and only the `paper1.md:N` locations
in 50 rows differ.

Round 2 (same day, same PR) adds the reviewer fixes V1 to V4 of the lead's list; see the next section. Table 11 of
round 1 is now Table V2.

## Round 2: reviewer fixes V1 to V4

Line references are to `paper1.md` at the round-1 head `bf44d0e89` (before) and the round-2 commit `cf0f90ac4`
(after). Merging `origin/main` afterwards (PR #991, BYTES release metadata; then PRs #995 and #1001) moved them
by +3 in §§2–3 and by +34 in §9.

| Item | Before | After | Change |
| --- | --- | --- | --- |
| V3 | none | 140–152 | §2 lead: the nearest baselines named from the existing bibliography (TokenPowerBench [6], Ma et al. [13], Hähnel et al. [19], ML.ENERGY [7] and Intelligence per Watt [14]) and what this paper adds against them: the floor gate (§§4.5, 4.8) and the frozen dense-to-MoE prediction test at two measured boundaries (§7). An HTML comment marks the two references that are not in the bibliography (below). |
| V1, V4 | 153–156 | 166–170 | §2.1: the DC input glossed as the USB-C input at the adapter's output plus net battery discharge; the meter's gain was not compared with a calibrated reference. |
| stale finding | 198–199 | 212–215 | §2.3: the staged blinding scope. One held-out model's decode durations were read before the commitment; no energy was read; the estimator and manifest predate the reads (§8.3). |
| V4 | 246–248 | 262–265 | §3.1: the DC input is "the USB-C input plus net battery discharge", measured at the adapter's USB-C output before the MagSafe cable. |
| V1, V4 | 250–276 | 267–324 | §3.2 retitled "The DC-input boundary: USB-C input and battery". It states the meter's position (RUN_STATE item 210), names the meter-only DC input the USB-C input, defines the rest as a difference of two measurements and not memory energy, says what "whole-machine" means in the fixed labels, adds that plausibility bounds neither gain and that a baseline-subtracted rest can be negative with exact instruments, and adds **Table V1** (5 rows × 5 columns): each quantity's sense point, cadence and timing, stated and verified accuracy, and the uncertainty terms carried and not characterized. |
| V1 | 1943 (rail gain), 1946 (label offset) | 1995, 1998 | Table V2 rows point to Table V1: the meter's own gain was not compared with a calibrated reference; the clock fit does not identify the label offset. |
| V2 | 1935–1939, 1948, 1950–1952 | 1984–1991, 2000, 2002–2004 | §9 lead names Tables V2 and V3; Table 11 renamed Table V2; the portability row points to Table V3. |
| V2 | none | 2006–2017 | **Table V3** (6 rows × 5 columns), the instrumentation contract: interval semantics, clock mapping, marker semantics, calibration stimulus, rail scope and gain, refusal conditions. For each, what the method needs, how this study met it, measured or assumed here, and what another counter or stack must re-establish. |
| V1, V4 | 1976–1977 | 2041–2043 | Counter gain: "The whole-machine meter" becomes "The USB-C meter"; it adds that the meter's own gain was not compared with a calibrated reference. |

### Sources for the round-2 statements

- **Meter position.** RUN_STATE item 210 (7 November 2026). Ed, verbatim: "the usb c power meter is between the
  magsafe cord and the wallbrick, so it does catch all power going from wall to machine through magsafe". The
  same quote is in §8.3's FACT S9-03 comment. That the MagSafe cable's loss is inside the reading follows from
  this position.
- **Meter facts in Table V1** (`joulewise/external/km003c_parse.py`). 20 ms per sample at the default rate index
  (line 70). Drop limit 0.5% (78). PDTR gain band, disclose only (92 and 504–516). VBUS band 26.6–29.4 V, the "28 V
  EPR contract +/- 5 %" (95). Flag codes (99–100). Clock fit under earliest-arrival polls, estimating rate and
  minimum latency (29–38). Window energy is the mean of the samples in [t0, t1) times the duration (423–437).
  Battery power is −B0AC × B0AV / 1e6 W, with the SMC reporting about once a second (6–18). Part 1 adds the
  battery term where reads exist (452–480).
- **Stream header** (`scripts/km003c_monitor.py:15-30`, 124). The header records the hardware and firmware
  versions read from the meter and the poll period. The SMC keys are read after each poll. The default poll is
  200 ms.
- **Battery timing** (reads about once a second, averaging the prior second; τ_b = 2 s plus the largest poll
  interval late) and the edge terms u and v come from §7.3. The replication line's definition and its edge-shift
  sensitivity come from §6.8 (RL-147 §3).
- **Table V3 cells** restate §§3.1, 4.1, 4.2, 4.3, 4.7 and §9. "Assumed" marks what the paper itself calls
  untested: pulse-to-inference transfer, calibration coverage, gain, and the streamed-token marker.
- **"No stated accuracy" and "no calibrated-reference comparison is reported".** A search of the repository's
  documentation outside `docs/bytes/stage1/` found no KM003C accuracy or calibration statement. The
  2026-10-25 KB-SEAT-SOL note bounds the decoder's digital resolution and says it is "not meter accuracy".
- **[6] [7] [13] [14] [19]** are characterised only as §§2.1 to 2.3 already characterise them.

### Left deliberately in round 2

- **§3.4 heading "Whole-machine cross-check" and the Table S1 caption.** The heading is the registered analysis
  name (`configs/campaigns/v5_claim_25g83/analysis_plan_block5.md` §8.2). The caption is the
  `fill_check_b5.py:549` template, which the fill checker renders and compares. §3.2 now explains what
  "whole-machine" means in these labels, and in the Appendix C fixed sentence and the RL-147 §3 replication label.
- **Other writers' text.**
  - Introduction P:59 ("Most open models that run on a laptop today are sparse") and P:65–67 (V4 "scope the
    MoE-on-laptops sentence"): Ed's, drafted in PR #1004.
  - "Whole-machine" at P:107 and P:125 (introduction and §1.4): Ed's.
  - P:798, P:1090, P:1097, P:1128 and the Table 6 labels: other writers' text or fill-check templates.
  - The conclusion's "These methods need only interval-average power records" (systems review, hostile quote 3):
    Ed's. Table V3 lists the further prerequisites the conclusion should acknowledge.
- **Visible citation placeholders.** The References list has no placeholder convention, and the body cites [1]–[27]
  only. The two unverified references are marked by an HTML comment in the §2 lead and listed below.
- **Measurement review #3, the edge term u.** The review's synthetic counterexample asks whether u covers changes
  in the sample membership and denominator of the meter's window mean. Moving [1, 91) ms to [11, 101) ms on a
  20 ms grid moves the estimate from 0.45 to 0.36 J. That is a BYTES estimator question for the Part 2 writer
  and the lead. Table V1 states the integrator and lists u as carried, without claiming that it covers this case.

### Citations for the lead to verify and add (not added)

Exactly as given in the systems review (`sol-p1-reviewer-systems-1204/REPORT.md`, concern 5). Titles, full author
lists and years are not given there and were not verified; web access was unavailable to this seat.

1. Alfarizy et al., arXiv:2606.21428, <https://arxiv.org/abs/2606.21428>. Consumer/edge MoE versus dense
   inference.
2. Vellaisamy et al., arXiv:2608.28044, <https://arxiv.org/abs/2608.28044>. Request versus token energy
   accounting.

The review's other four baselines are already cited: TokenPowerBench [6] (arXiv:2512.03024), Ma et al. [13]
(arXiv:2605.11999), Hähnel et al. [19] (DOI 10.1145/2425248.2425252) and Intelligence per Watt [14]
(arXiv:2511.07885).

## What changed

| Section | Base lines (`e8ebbb1dd`) | Head lines | Change |
| --- | --- | --- | --- |
| §2 lead | none | 132–138 | Names the four evidentiary questions: boundary, time granularity, phase-edge validation and between-model prediction. |
| §2.1 | 132–140 | 140–156 | Retitled to the boundary question. The gain sentences are verbatim. The power-capping study's cross-check is placed here as a two-readout check at one boundary, the GPU. A paragraph says no reference instrument sits at the rail boundary. |
| §2.2 | 142–161 | 158–179 | Retitled. **Time granularity** keeps the Hähnel and Dauner sentences verbatim and contrasts them with the sampler record. **Phase-edge validation** keeps the TokenPowerBench, Ruf–Detyniecki and power-capping sentences and adds what follows from the Ruf–Detyniecki method. |
| §2.3 | 163–170 | 181–200 | Retitled to between-model prediction. The RL-50-admitted [23] [24] sentence is verbatim. "That picture predicts that decode energy per token should follow the bytes read per token" is replaced by the scope of what [23] and [24] support (time, not energy; dense PaLM on TPU v4). The ML.ENERGY, IPW and Benazir–Lin sentences moved here from §2.2 and are contrasted with the BYTES commitment. |
| §2.4, §2.5, References | 172–196, 1998–2026 | 202–226, 2059–2087 | Unchanged. The RL-50 sentences in §2.4 are byte-identical. All 27 references are still cited in the body. |
| §3.1, last sentence | 216–218 | 246–248 | The second boundary is the battery-adjusted DC input. |
| §3.2 | 220–235 | 250–276 | Defines the **meter-only DC input**, the battery-adjusted **DC input** and the **rest** once. Reconciles the two older printed labels with these names, and states the replication per-phase line's boundary and why its rails' share is not ρ. |
| §9 lead and Table 11 | none (insert after 1892) | 1935–1953 | Six rows: rail gain, within-record phase allocation, pulse-to-inference transfer, meter label offset, temporal dependence and portability. Each row gives the boundaries affected, what the design assumes, what a control or sensitivity can test and what it cannot. |
| §9 Drift transfer | 1934–1936 | 1994–1996 | Points to Appendix D.6 (definition) and Section 6.8 (replication values) directly, per the survey's low-severity item. |
| §9 BYTES | 1948–1949 | 2008–2010 | "DC-input and rest statements" is narrowed to H2's zero and sign statements, matching §7.3 (base P:1383–1385). |

## Sources for each factual statement added

- **Cited-work characterisations.** Each sentence about [4] [5] [6] [7] [10] [12] [13] [14] [15] [19] repeats
  wording already in `paper1.md` at `e8ebbb1dd`, lines 134–161. The new Ruf–Detyniecki clause ("a difference
  between runs of different output lengths") rests on the round-7 primary-PDF check: prefill from a generation
  length of exactly one token, and E_out = (E_total − E_prefill)/λ with λ = 128
  (`docs/paper/round7/bibliography-verification.md:40-51`).
- **[23] and [24].** The scope statement follows the seat-14 audit (`docs/run_reports/2026-11-11-p1-seat14.md:68-101`).
  Roofline supplies the operational-intensity framing and says nothing about decode. Pope et al. report that
  weight-loading time dominates at small batch for dense PaLM-family models on TPU v4. "Single request" and the
  MoE clause are the manuscript's extrapolations. RL-50 admitted the existing sentence (RLD:2298–2300), so it is
  kept verbatim. The Roofline text was never read (RLD:2304–2308), so the added sentence uses only the model's
  standard definition.
- **Boundary definitions.** In Part 1, ΔE_machine is the meter's energy plus the SMC battery term where battery
  readings exist (`joulewise/external/km003c_parse.py:6-18,452-480`; `joulewise/b5/harvest.py:6881-6884`).
  The replication per-phase line is gross, with the battery term not added (RL-147 §3, RLD:10829–10846, and
  base P:1212). The Part 2 DC input is the meter's energy plus the battery term (base P:1244–1249 and 1325–1327,
  Appendix A at base P:2035). The registered Part 1 boundary sentence is in Appendix C (base P:2103).
- **Table 11 cells.** Each cell restates manuscript text at the section it cites: §§3.1, 3.2, 3.4, 4.1, 4.2, 4.3,
  4.4, 4.7, 6.8, 7.2, 7.3, 9, Appendix C and Appendix D.6. "A quad's A, B, B, A order cancels a drift that is
  linear across its four runs" is arithmetic on the definition d = (B₁ + B₂ − A₁ − A₂)/2 (base P:420).

## Left deliberately

- **Introduction (Ed's).** P:59, "Most open models that run on a laptop today are sparse", is uncited and
  broader than anything in the bibliography. P:65–66 states the compute/memory split without a citation. The
  brief limits this seat to P:59–77 only where it is related work, and it is not. Suggested replacements for Ed:
  P:59, "Several open models that run on a laptop are mixture-of-experts models, which hold far more weights
  than they use for each token (Table 7 lists three)". P:65–66, "prefill processes many prompt tokens at once,
  decode one token at a time, and decode at small batch sizes is commonly described as memory-bandwidth-bound
  (Section 2.3)".
- **The §1.2 chronology clause.** RL-47 A-1's standing rule (RLD:2066–2069) asks every manuscript-changing
  seat to add its own clause to §1.2. §1.2 is in Ed's introduction, and the survey assigns the P:95–100
  chronology to task 8, so this seat did not edit it. Proposed clause: "On 4 December 2026, Section 2 was
  reorganised by evidentiary question and its decode-memory sentence scoped to its sources, Section 3.2's
  boundary names were made consistent, and a validity table (Table 11) was added to Section 9; no result,
  registered sentence or fill slot changed." After round 2, use this instead: "On 4 December 2026, Section 2 was
  reorganised by evidentiary question, Section 3.2 gained a boundary and uncertainty table (Table V1), and
  Section 9 gained a validity table (Table V2) and an instrumentation-contract table (Table V3); no result,
  registered sentence or fill slot changed."
- **Ranges owned by other writers.** §4.1/§4.2 (P:325–333, 368–370) belong to the task-2 methods narrative.
  §7.2/§7.3 (P:1244–1249, 1380–1385) belong to the task-3 BYTES presentation. P:1166, the Table 6 caption,
  belongs to task 4. Table 11 points to all of them, and they already agree with the §3.2 names. The survey's
  P:1166 finding stands: the caption calls the whole table "SoC rails" although it includes the meter-only
  whole-machine rows.
- **Ruling-fixed text.** The labels and definition at P:1212 (RL-147 §3), the Appendix C fixed sentence and
  the RL-50 sentences in §2.4 are unchanged. §3.2 reconciles the older labels instead of rewording them.
- **§3.4, P:291–293** ("the DC input at the laptop's USB-C port plus the battery term") is outside this seat's
  ranges. Under the §3.2 reading it is consistent as written.
- **§7.1, P:1223** ("The structure that matters most for sparse models") is a mild generalisation in another
  writer's section.

## Citations that may be missing (flagged, not added)

1. Burtscher, Zecena and Zong 2014, on the K20 built-in sensor's lag. The round-7 check marked it RECOMMEND for
   the counter-time axis (`docs/paper/round7/bibliography-verification.md:202-217`).
2. Marzullo and Owicki 1983, and Milanese and Vicino 1991, as lineage for the clock-anchor interval and the
   set-membership pulse bound. Both were RECOMMEND (same file, lines 120–135 and 185–200).
3. A primary source for mixture-of-experts routing. §2.3 and §7.1 define MoE without one.
4. A source for macOS `powermetrics`, at least Apple's manual page. §3.1 has none.
5. Optional: Raffin and Trystram 2025, on RAPL measurement mechanics (round-7: OPTIONAL). Panigrahy and Tyagi
   2026, on process-level attribution limits, and Cao et al. 2020, on NLP energy measurement, were removed from
   draft-v1 as uncited (`docs/paper/bibliography-audit-2026-08-27.md`). They bear on the boundary question.

## Open questions for the research lead

1. Who adds the RL-47 A-1 clause for this change (text above): the task-8 timeline writer, Ed, or a follow-up?
2. Table 6's Primary column prints the per-phase whole-machine energy from Block 5's disclosures (RL-142,
   RLD:9976–9996). Is it the same meter-only quantity, with no battery term, as the replication line? This seat
   did not open Block 5 output. If it is not, the Table 6 rows need distinct labels.
3. Round 2 numbers the new tables V1 to V3, following PR #998's Table M1 and PR #999's Tables E1 to E4, so that
   no existing table number moves. Does the lead want a different scheme for the venue rendering?
4. §2 now carries no table. Does the lead want a compact comparison table in the supplement?
5. Round 2: should the §3.4 heading drop "Whole-machine"? It is the registered analysis name, and the Table S1
   caption is a fill-check template, so this seat left both and explained the label in §3.2.
6. Round 2: should the meter's poll period and firmware, which each stream header records, be printed in a
   supplement? This seat did not open any stream.

## Checks run

- `python3 -I docs/paper/paper1/build_fill_index.py`: `73 52 65 57`, the same census as base. A second run is
  byte-identical, and the only diff is `paper1.md:N` locations in 50 rows.
- FILL IDs extracted from base and head are identical (53 matched tokens, including the header's example).
- References cited in the body before and after: [1]–[27], all present.
- `docs/paper/build/build_paper.py docs/paper/paper1/paper1.md` (markdown-it-py 4.3.0 in a scratch venv) exits
  0 at head and at base. Rendered tables go from 22 to 23, figures stay at 6, `<h2>` at 18 and `<h3>` at 51.
  Table 11 renders as 7 rows × 4 columns.
- No test or code file changed. CI runs on the PR.

Round 2 checks, at the round-2 head:

- `build_fill_index.py` prints `73 52 65 57` again. A second run is byte-identical. Only `paper1.md:N` locations
  changed. After merging `origin/main` (`cf0691f5`, PR #991, and then `559a40bc`, PRs #995 and #1001), it prints `67 48 60 52`, main's own census. The
  index then differs from main's only in `paper1.md:N` locations, and the FILL tokens are identical to main's
  (45 lines).
- The full `{{FILL: …}}` tokens are identical before and after (53 IDs), and the body cites [1]–[27], all present.
  The HTML comments cite no new reference number.
- `build_paper.py` exits 0. Tables go from 23 to 25, figures stay at 6, `<h2>` at 18 and `<h3>` at 51. Table V1
  renders as 6 rows × 5 columns, Table V2 as 7 × 4 and Table V3 as 7 × 5, header rows included. No HTML comment
  text appears in the rendered output.
- `check_markdown.py` exits 0 with 0 hard defects. Its one advisory, the abstract asterisk count at line 24, is
  present at base too.
- `git diff --check` is clean. `git merge-tree` against `origin/main` and against the heads of the open Paper 1
  PRs is reported in the PR body.

Blinding: I read the manuscript, rulings, code, audit reports and PR metadata only. I opened no custody,
energy, power, meter, transcript, withheld, key, sealed, restricted or registration-value data.
