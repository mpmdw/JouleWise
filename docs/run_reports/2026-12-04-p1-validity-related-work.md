# Paper 1: validity and boundary table, related work by evidentiary question (gap survey tasks 5 and 7)

4 December 2026 · Opus 5.5 writer seat `op-p1-validity-1204` · base `origin/main` `e8ebbb1dd`, rebased on `5219e155`

Scope is the gap survey's task 5 (validity and boundary table) and task 7 (related work as a comparison of
evidentiary questions), with line references to `paper1.md` at `e8ebbb1dd`. Text only. No number, registered
sentence, estimator, threshold, population, print, branch or fill slot changed. Every `{{FILL: …}}` marker and
ID is intact; `fill_index.md` was regenerated because its locations moved, and only the `paper1.md:N` locations
in 50 rows differ.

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
3. Table 11 is numbered after the BYTES Tables 8–10 and is first mentioned in §9. If the venue numbers tables by
   first mention, it stays 11. Should a supplement or venue rendering move it?
4. §2 now carries no table. Does the lead want a compact comparison table in the supplement?

## Checks run

- `python3 -I docs/paper/paper1/build_fill_index.py`: `73 52 65 57`, the same census as base. A second run is
  byte-identical, and the only diff is `paper1.md:N` locations in 50 rows.
- FILL IDs extracted from base and head are identical (53 matched tokens, including the header's example).
- References cited in the body before and after: [1]–[27], all present.
- `docs/paper/build/build_paper.py docs/paper/paper1/paper1.md` (markdown-it-py 4.3.0 in a scratch venv) exits
  0 at head and at base. Rendered tables go from 22 to 23, figures stay at 6, `<h2>` at 18 and `<h3>` at 51.
  Table 11 renders as 7 rows × 4 columns.
- No test or code file changed. CI runs on the PR.

Blinding: I read the manuscript, rulings, code, audit reports and PR metadata only. I opened no custody,
energy, power, meter, transcript, withheld, key, sealed, restricted or registration-value data.
