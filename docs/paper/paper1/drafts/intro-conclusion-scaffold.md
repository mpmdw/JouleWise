<!--
SCAFFOLD FOR ED. NOT MANUSCRIPT TEXT AND NOT A FILL SOURCE.
Written 2026-12-04 by an Opus 5.5 writer seat (Paper 1 gap survey, task 1); round 2 after the Sol 6.2 review of
PR #1004 and RL-239. Ed owns the final introduction and conclusion (RUN_STATE item 256b, E3). This file changes
nothing in paper1.md. build_fill_index.py scans only paper1.md and variants/tier*.md, so every {{FILL: ...}} below
names a manuscript id (or, for P1-BY-AR-MISSES, the id RL-239 adds) and adds no site.
-->

# Paper 1 introduction and conclusion: a scaffold for Ed

4 December 2026, round 2 · Opus 5.5 writer seat · manuscript `docs/paper/paper1/paper1.md` at main `1e77a4f71`
(Paper 1 unchanged since the gap survey's `e8ebbb1dd`, so its `P:` line numbers hold) · rulings
`audit/2026-11-10-fable` at `f331fa3a5`

**What this is.** It answers task 1 of the Paper 1 gap survey: "Give Ed a two-scale introduction and conclusion
scaffold." The sections are:

- two complete candidate introductions (sections 1 and 2);
- sentence proposals for the abstract and a footnote on denominators (section 3);
- one conclusion skeleton with reserved sentences (section 4);
- the look sentences, which may not go in the conclusion (section 5);
- the choices left to Ed (section 6), an adoption checklist (section 7) and the sources (section 8).

**Blind status of the writer.** Blind to every BYTES held-out value, fit-set energy and fitted line, and to every
output of the instrument and control looks. I read the following:

- Paper 1's public text, including Part 1's released results;
- the ruling log, including RL-237 to RL-239;
- the research lead's framing note behind PR #948, the gap survey and the PR #1004 review;
- section 5 of the three simulated reviews;
- commit and PR metadata.

RL-239's author had read the released BYTES outputs and says so. That ruling's texts are conditional, and so is every
Part 2 sentence here. I opened no file under `docs/bytes/stage1/` and no custody, energy, transcript, key or sealed
source.

**How to read the markers.**

- `[§4.1]`, `[App. C, Short prefill]` and `[RL-201 §3.1]` cite the source of the claim before them. On adoption,
  convert them to "(Section 4.1)" or delete them. `P:n` is a line of `paper1.md` at `1e77a4f71`. `RLD:n` is a line of
  the ruling log at `f331fa3a5`.
- `{{FILL: <id> | …}}` marks a manuscript slot, copied with its id and gloss unchanged. `P1-BY-AR-MISSES` is RL-239's
  new slot. PR #994 and the Part 2 writer add it, and it is not in `paper1.md` at this base.
- `⟨…⟩` marks a field or sentence rendered later from the record or ruling named beside it. It is not a FILL id.
- `‹KEEP …›` marks a sentence that stays verbatim in `paper1.md` because a fill checker pins it. It is cited here by
  line, not copied.
- `‹NEEDS RULING›` marks a draft that waits for the lead's ruling.

No result number appears in this file. Design facts (model names, token counts, dates) appear only where the paper
already states them.

## 0. The framing used

Ed's framing of 22 November, applied in PR #948, runs through the whole scaffold. Paper 1 tests what a laptop's own
power records, each roughly a tenth of a second long, can support about the structure of an LLM request. It takes one
case at each of two scales: assignment by time overlap for phases with enough record support, and across-model
prediction for structure finer than these records.

| | Part 1 (Sections 4 to 6) | Part 2, BYTES (Section 7) |
|---|---|---|
| Structure | the two phases of one request [§1.1] | which of three counts predicts energy per decode forward pass across models: format-derived bytes read, resident size or decode time [§7.1] |
| Against the power records | a reported phase has at least three records of support; a phase with less is refused [§4.1] | finer than these records: which weights one token reads [§7.1] |
| Method | assignment by time overlap under the held-average reconstruction, an allocation and not a measured physical split [§4.1] | prediction: frozen lines fitted on three dense models, compared with seven held-out models [§7.2; §7.3] |
| What is printed | an interval; an attribution floor; a detection floor, which is a registered session-specific decision threshold; dominance ratios, which are point diagnostics [§4.3 to §4.6] | for each held-out model with a point, at each boundary: a registered word with its literal directional reading. Over the MoE models: an active-or-resident answer with each model's misses. H2 fits [§7.3; RL-239] |
| Where the alternatives separate | 1.7B against 8B in each phase, interleaved in one contrast session [§4.8] | the three MoE models, whose format-derived bytes read per pass are far below their resident size [§7.1; Table 7] |
| Protection | estimators, exclusions and fixed sentences registered before the data, with dated departures disclosed; blinding to a recorded release; a registered replication; an independent recomputation of the core arithmetic from recorded inputs [§1.2; §5.4 to §5.7] | registration; secret factors; held-out rows withheld; lines fitted on the released fit set and committed before any held-out energy was unblinded, with one disclosed timing exposure; an independent twin under a registered comparison bar [§7.3; §8.3; RL-201 §3.1–§3.2] |

Limits on the framing:

1. **Motivation, not a contribution.** The framing is motivation, not a fifth contribution. No title may present
   "attributing energy to workload structure" as an achievement (research-lead design note of 22 November, §§1.1
   and 1.4, applied in PR #948).
2. **No mechanism.** A Part 2 word is a predictive comparison of frozen lines on this roster. It does not identify
   which physical traffic sets the energy, because the MoE models also differ from the dense fit set in kernels and
   architecture [RL-239 items 1, 2 and 4]. The scaffold therefore says "predicts", "overlaps" and "misses". It never
   says "sets", "drives", "follows the experts" or "costs".
3. **Assigned, not measured per phase.** Phase energy is assigned, not physically measured per phase [§4.1; App. C,
   Phase attribution].
4. **What was not tested.** The paper tested neither structure finer than these records inside one model nor
   routing [§1.4; §9, BYTES].
5. **No superlatives.** "First" and "cheapest" are not used (lead, round 2; review finding 8).

## 1. Introduction, candidate A: the measurement question first

About 900 words without the markers. Use it in place of the current §1.1 and §1.3.

- The §1.2 provenance paragraph (P:95–99) stays in its place (section 7, item 1).
- §1.2's four-quantity list is folded into A.4, and §1.4 into A.8.
- Footnote FN-1 (section 3) attaches to A.4 or A.8.

**A.1** A laptop's power sampler reports one average power for each record of roughly a tenth of a second [§3.1]. A
language-model request has structure on both sides of that scale. Its phases can last many records, while each decode
step reads particular weights from memory [§1.1; §7.1]. This paper asks what such records can support about that
structure, and within what limits. It uses one Apple M3 Max laptop with its own `powermetrics` sampler and an inline
USB-C meter [§3.1; §3.2]. It answers at two scales: by assigning energy to a request's phases, and by testing across
models which of three counts predicts energy per decode forward pass.

**A.2** A language model generates text one *token* at a time. In *prefill* it processes the prompt and computes the
first output token. In *decode* it produces each later token with one forward pass, which reads the weights it uses
and the stored keys and values of earlier tokens (the *KV cache*). For one request at a time, decode is commonly
described as limited by memory bandwidth [§1.1; §2.3].

**A.3** A phase with at least three records of support is assigned energy by time overlap: each record's energy goes
to the phase in proportion to their overlap. This is an allocation under a held-average reconstruction, not a measured
split, and it moves when the phase edge moves [§4.1]. A phase with less support is refused; the 42-token prefill of
the decode workload was registered as not resolvable [§4.1; App. C, Short prefill]. Which weights a token reads cannot
be assigned from these records. In this study it is tested by cross-model prediction [§7.1; §7.3].

**A.4** Part 1 takes the phases. Its estimand is gross processor-rail energy assigned to each runtime-stamped phase
interval under the registered reconstruction, on the sampler's reported scale [§3.1; §4.1; §4.3]. The instrument's
limits are reported as results: an interval with conditional statistical uncertainty and recorded timing and drift
allowances [§4.3]; an *attribution floor*, how far the registered phase-edge timing alone could move one request's
assigned energy [§4.4]; a *detection floor*, a registered session-specific decision threshold built from differences
between runs that do the same thing, not a bound on future errors [§4.5]; and *dominance ratios*, point diagnostics
comparing the timing-widened floor with the point floor [§4.6]. A pre-registered, blinded primary block measures these
for Qwen3-1.7B and Qwen3-8B with two model contrasts under a claims ladder, and a registered replication repeats them
later [§4.8; §5.3; §5.4]. An independent recomputation checks the core arithmetic from recorded inputs, with limited
coverage [§5.7].

**A.5** Part 2, BYTES, takes structure finer than these records. It asks which of three counts predicts decode energy
per forward pass across models: format-derived bytes read per pass, resident size in memory, or decode time [§7.1].
The three differ most on mixture-of-experts models, whose format-derived bytes per pass are far below their resident
size [§7.1; Table 7]. Three frozen lines fitted on three dense models predict seven held-out models, three of them
mixture-of-experts, each with a fit-cell endpoint envelope (registered term: prediction interval) [§7.3; RL-239 item
3]. The comparison is made at the processor rails, at the laptop's battery-adjusted DC input (inline meter plus
battery term), and on the rest, a derived residual of DC input minus rails [§3.2; §7.2]. Each held-out model with a
point receives a registered word saying which envelopes overlap its measured interval, printed with the direction of
each miss [§7.3; RL-239 item 2].

**A.6** Both parts fixed their estimators, exclusion rules and decision rules before the data they govern, and
disclose dated departures [§1.2; §5.5]. In BYTES, energies were hidden behind secret factors and held-out rows
withheld. The lines were fitted on the released fit set and committed before any held-out energy was unblinded, as
commit `569591e5` on a protected branch, pushed on 12 November 2026 [§7.3; RL-201 §3.1]. One exposure is disclosed:
during a thermal-hazard diagnosis, one held-out model's per-request decode durations were read before the commitment,
with no energy or power field. That read motivated a pass-2 thermal window, registered before any pass-2 session and
applied to every model [§8.3; RL-201 §3.2]. An independent twin, written from the registration alone, must match the
analysis under a registered comparison bar [§7.3].

**A.7** The paper makes four contributions.

1. **A phase-attribution method with explicit limits** for interval-average software power records: assignment by time
   overlap, with registered timing terms, floors and diagnostics (Sections 3 and 4; Appendix D).
2. **A pre-registered, blinded measurement with a registered replication**: assigned gross rail energies for two
   models and two contrasts under a claims ladder (Sections 5 and 6). The replication's results are reported beside
   the primary block's (Section 6.8).
3. **BYTES, a pre-registered test of which of three frozen lines predicts decode energy per forward pass** on seven
   held-out models (Section 7). ⟨R-3: one clause giving the registered outcome and its literal reading, under the C5
   rules of section 4. No mechanism.⟩
4. **An account of research run by AI agents** under human direction, with its controls and their failures (Section
   8).

**A.8** All results come from one laptop, one inference framework, one power sampler and one inline meter [§1.4; §3;
§9]. No independent instrument checked the phase assignment, and the timing calibration's transfer from GPU pulses to
inference edges was not tested [App. C, Phase attribution; §9]. Bytes per pass are counts from the model files, not
measured traffic; routing was not varied; and the BYTES words compare predictions rather than identify physical
traffic [§9, BYTES; RL-239 item 2]. No energy is attributed to an individual token, layer or expert [§1.4].

**A.9** Sections 2 to 5 give related work, the instrument, the method and the design. Sections 6 and 7 report Part 1
and BYTES, Sections 8 to 10 the automation, limitations and outlook, and Section 11 concludes.

**A.R (optional results preview, choice P; not in the word count).** In Part 1, every independent-corner dominance
ratio reached 2, but not every required shared-sign replay did. The registered statement that timing attribution
dominates the detection floor is therefore not made, and neither is its opposite [§4.6; §6.4]. In each phase, the 8B
model's gross processor-rail energy assigned to the phase exceeded the 1.7B model's, in one contrast session of
interleaved quads. Each contrast was *direction supported* at claim level L2 under the registered claim gate. Each
*replicated* under the registered definition: every replication contrast session gave the same outcome word and sign
[§4.8; §6.5; §6.8]. ⟨R-P2: one sentence on Part 2, written after the fill from the filled §7.5 and the abstract's
`P1-ABS-PART2`. It follows the C5 rules and is not a new FILL site.⟩

## 2. Introduction, candidate B: the sparse-model case first

About 900 words without the markers, counting the shared contributions list. It has the same scope, contributions
and footnote as candidate A, so it keeps the pinned strings of section 7, item 2. The difference is the order.
Candidate A opens with the measurement question. Candidate B opens with the models that make the question sharp.

**B.1** A mixture-of-experts model holds many blocks of expert weights in each layer and uses a few of them for each
token. By format-derived count it therefore reads far fewer bytes per token than it holds in memory [§2.3; §7.1]. On
such models, three predictions of decode energy part ways: from bytes read per pass, from resident size and from
decode time [§7.1]. A laptop's own power sampler gives one average for each record of roughly a tenth of a second, and
which weights a token reads is structure finer than these records [§3.1; §7.1]. Before asking which prediction holds,
a measurement has to say what such records can support at all. This paper does both, on one Apple M3 Max laptop with
its `powermetrics` sampler and an inline USB-C meter [§3.1; §3.2].

**B.2** A language model writes one *token* at a time. In *prefill* it processes the prompt and computes the first
output token. In *decode* it produces each later token with one forward pass, which reads from memory the weights it
uses and the stored keys and values of earlier tokens (the *KV cache*) [§1.1]. For one request at a time, decode is
commonly described as limited by memory bandwidth [§2.3].

**B.3** The answer depends on scale, and the paper tests one case at each. A phase with enough record support can be
assigned energy by time overlap. Each record's energy goes to the phase in proportion to its overlap. This is an
allocation under a held-average reconstruction that moves when the phase edge moves, not a measured split [§4.1].
Which weights a token reads cannot be assigned from these records. In this study it is tested by cross-model
prediction: lines fixed on some models are compared with energy measured on others [§7.1; §7.3].

**B.4** Part 1 measures the coarse case and, with it, the instrument's limits. Its estimand is gross processor-rail
energy assigned to each runtime-stamped phase interval under the registered reconstruction, on the sampler's reported
scale [§3.1; §4.1; §4.3]. Each phase energy is printed with an interval and an attribution floor, beside a detection
floor, which is a registered session-specific decision threshold, and dominance ratios, point diagnostics of how much
timing widening enlarges it [§4.3 to §4.6]. A pre-registered, blinded primary block compares Qwen3-1.7B and Qwen3-8B
in each phase, a registered replication repeats the comparison on later days, and an independent recomputation checks
the core arithmetic from recorded inputs [§4.8; §5.3; §5.4; §5.7]. Scale binds even here: the 42-token prefill of the
decode workload has too little record support and was registered as not resolvable [§4.1; App. C, Short prefill].

**B.5** Part 2, BYTES, asks which of three counts predicts decode energy per forward pass across models:
format-derived bytes read, resident size or decode time [§7.1]. Lines fitted on three dense models are compared with
seven held-out models through fit-cell endpoint envelopes (registered term: prediction interval) [§7.3; RL-239 item
3]. The comparison runs at the processor rails, at the battery-adjusted DC input and on the rest, a derived residual
of DC input minus rails [§3.2; §7.2]. The four dense held-out models test whether the lines extrapolate within the
dense family; the three mixture-of-experts models are where the bytes and resident lines predict furthest apart
[§7.1]. Each held-out model with a point receives a registered word with the direction of each miss. An
active-or-resident answer records one line's directional failure on all three mixture-of-experts models [§7.3; RL-239
item 1].

**B.6** The lines, the rules that assign each word and the family sizes were registered before any held-out energy was
unblinded. Energies were hidden behind secret factors and held-out rows withheld while the lines were fitted on the
released fit set and committed as commit `569591e5` on a protected branch, pushed on 12 November 2026 [§7.3; RL-201
§3.1]. Before the commitment, the per-request decode durations of one held-out model, Llama-3.3-70B, were read during
a thermal-hazard diagnosis, with no energy or power field. The words are also stated without that model, and the read
motivated a pass-2 thermal window that applies to every model [§7.5; §8.3; RL-201 §3.2; RL-201 §3.5]. An independent
twin, written from the registration alone, must match the analysis under a registered comparison bar [§7.3].

**B.7** The paper makes four contributions. ‹Use the list of A.7 unchanged. Its item 2 holds two strings pinned by
`fill_check_b6.py`.›

**B.8** All results come from one laptop, one inference framework, one power sampler and one inline meter [§1.4; §3;
§9]. No independent instrument checked the phase assignment, and the timing calibration's transfer from GPU pulses to
inference edges was not tested [App. C, Phase attribution; §9]. Bytes per pass are counts from the model files, not
measured traffic; routing was not varied; and the BYTES words compare predictions rather than identify physical
traffic [§9, BYTES; RL-239 item 2]. No energy is attributed to an individual token, layer or expert [§1.4].

**B.9** Sections 2 to 5 give related work, the instrument, the method and the design. Sections 6 and 7 report Part 1
and BYTES, Sections 8 to 10 the automation, limitations and outlook, and Section 11 concludes.

**B.R (optional results preview, choice P).** Same as A.R.

## 3. Abstract sentence proposals and the denominators footnote (A1)

These follow the reviewer-fix list A1 (`P1-REVIEW-FIXES.md`, items M1, M4 and P1). The abstract's pinned text stays
as it is:

- `fill_check_b5.py` `ABSTRACT_PART1` (P:41);
- the `fill_check_b6.py` replication sentences (P:40, and the clause at the end of P:41).

| Site | Now | Proposal |
|---|---|---|
| AB-1, P:30–33 (statistics review §5) | "We assign each record's energy … and we carry every source of timing uncertainty into the result: …" | "Under a held-average reconstruction we assign each record's energy to a phase in proportion to its time overlap with the phase, and we carry the registered timing terms into the result: a calibration with commanded GPU pulses before and after each measurement session, a fitted clock mapping, and a drift screen built from repeated reference requests. The result is gross processor-rail energy assigned to the runtime-stamped phase interval, on the sampler's reported scale." [M1; §4.1–§4.3; §4.7] |
| AB-2, P:34–37 | "the *detection floor* (the largest difference the instrument produces when nothing differs), and the *dominance ratio* (how much timing uncertainty enlarges the detection floor)" | "the *detection floor* (a registered, session-specific decision threshold built from differences between runs that do the same thing), and the *dominance ratios* (point diagnostics comparing the timing-widened floor with the point floor)" [M4; §4.5; §4.6] |
| AB-3, P:42–45 | "… the registration requires three straight lines fixed on three dense models to be committed before seven held-out models … are unblinded." | "The second case is structure finer than these records: in BYTES we test which of three counts (the format-derived bytes a model reads per decode forward pass, its resident size in memory, or its decode time) predicts decode energy per pass on the same laptop. Three straight lines fitted on three dense models were committed on 12 November 2026, before any held-out energy was unblinded; one held-out model's per-request decode durations had been read before the commitment, and no energy. Seven held-out models, three of them mixture-of-experts, test the lines at the processor rails, the battery-adjusted DC input and the residual rest." [§7.1–§7.3; §8.3; RL-201 §3.1–§3.2] |
| AB-4, `P1-ABS-PART2` (P:47–50) | the slot | Render by the C5 rules of section 4. Each registered word or answer carries its literal directional reading and no removed mechanism ending [RL-239 item 4]. |

The systems review's three §5 quotes are handled as follows:

- quote 1, P:1967, is replaced in C2;
- quote 3, P:1989, is replaced in C9;
- quote 2, the §7.1 sparse-model conditional at P:1223, is in the Part 2 writer's region, and no candidate restates
  it.

**FN-1, the denominators footnote.** Attach it where a per-token or per-pass value first appears:

> Part 1's decode per-token value is decode-phase energy per returned output token: the phase energy divided by the
> 512 output tokens the runtime returned, 511 of them generated in the decode phase. Its prefill value divides by the
> 2,048 prompt tokens [§4.3]. BYTES reports energy per decode forward pass: decode energy divided by 512 forward
> passes, one of which yields no returned token [§7.2; App. C, BYTES per-token label]. The denominators differ, and so
> do the workloads [§5.1; §7.2], so neither value substitutes for the other.

## 4. Conclusion skeleton

The paragraphs are in order. "Drafted" text is outcome-independent and can stand now. "Reserved" text waits for the
named fill or record. Under RL-230 §3.1 (RLD:28660) the conclusion names neither the instrument look nor the control.
Their sentences are in section 5.

**C1, the question and the two scales (drafted).** We asked what a laptop's own power records, each roughly a tenth
of a second long, can support about the structure of an LLM request. We tested one case at each of two scales [§1.1].
The reported phases each have at least three records of support. For them, energy can be assigned by time overlap
under a held-average reconstruction, within limits that the measurement reports [§4]. Structure finer than these
records, such as which weights a decode pass reads, cannot be assigned. In this study it was tested by cross-model
prediction, with lines committed before any held-out energy was unblinded [§7.1; §7.3].

**C2, Part 1's method and replication (drafted around a kept clause).** This replaces the unpinned opening of
P:1967–1970 (systems review §5, quote 1):

> Under that reconstruction, the sampler's records assign gross processor-rail energy to the runtime-stamped prefill
> and decode intervals, on the sampler's own scale. The assignment is an allocation, not a measured physical split.
> Different power trajectories with the same record averages give the same assigned energies, and no independent
> instrument checked the split [§4.1; App. C, Phase attribution]. The measurement reports how far the assignment can
> move and how repeatable it is. It gives an attribution floor from the registered phase-edge timing, a detection
> floor that serves as a registered session-specific decision threshold, and dominance ratios, point diagnostics
> that compare the timing-widened floor with the point floor [§4.4 to §4.6]. We measured these quantities for two
> models on one Apple M3 Max laptop under pre-registration, blinding and an independent recomputation of the core
> arithmetic from recorded inputs; ‹KEEP the pinned replication clause verbatim, from "in the registered
> replication" to "(timing bounds not included)." (P:1971; `fill_check_b6.py` `S8_NEW`). It completes this sentence
> and appears exactly once.›

**C3, the dominance statement (kept).** ‹KEEP P:1978 verbatim, the branch 9.D sentence pinned by `fill_check_b5.py`
(`CONCLUSION_9D`).› P:1980 follows. It is the research lead's interpretive text of 12 November, not a registered
sentence, so Ed may reword it. Under M4 its "detection floors" are registered session-specific decision thresholds.
It should not be strengthened. Its authority is in the comment at P:1981 [§6.3; §6.4].

**C4, the contrasts (kept).** ‹KEEP P:1984 verbatim, the branch 9.C sentence pinned by `fill_check_b5.py`
(`CONCLUSION_9C`). It ends with the fixed sentence "Phase attribution is reported without a measured instrument
phase-accounting check."› If Ed wants M1's "assigned" inside that sentence, its checker template changes in the same
PR.

**C5, Part 2's result (reserved).** The slot is copied from P:1987, with the id and gloss unchanged:

> {{FILL: P1-BY-CONCLUSION | one sentence: the H1 words for the MoE models and the active-or-resident answer at rails and DC input, and the primary ε, in the registered wording; with the dense-model sentence}}

These rules govern this slot and any Part 2 sentence that the abstract or introduction borrows (AB-4, R-3, R-P2).

1. **Registered words, per model with a point.** Use only `bytes`, `resident`, `time`, `unresolved` and `neither`, and
   only for a held-out model that has a point at that boundary [§7.3; §7.5 branches 6.5.W1 to 6.5.W5].
2. **A model with no point.** It prints "⟨model⟩: no word" with its record's reason, under branches 6.5.W6a to
   6.5.W6c. Whenever any W6 branch is kept, print "The registered family size, 21 checks per boundary, is unchanged."
   (RLD:24799). If no held-out model lacks a point, print the BY-LABEL-1 no-real-case clause instead [RL-201 §2.1,
   §2.3]. This model-level status is separate from the boundary-level form of rule 3.
3. **A boundary with no answer.** Where the record prints no answer (6.5.A4), the slot says "no active-or-resident
   answer at ⟨boundary⟩". It does not report `mixed`, and it does not summarise the available MoE words as an answer
   [RL-201 §2.2, RLD:24809].
4. **Literal directional readings, no mechanism** [RL-239 items 1, 2 and 4]. - Beside every word, give which envelopes
   overlapped the measured interval and the sign of each miss. - Beside an answer, use RL-239's replacement sentences.
   `active` "records the resident-size line's failure on all three MoE models" and "does not by itself show that the
   bytes line succeeded". `resident` "records the bytes line's underprediction" and "does not by itself show that the
   resident line succeeded". - Each answer is followed by {{FILL: P1-BY-AR-MISSES | for each MoE model, whether the
   bytes and time envelopes overlapped the measured interval, and the sign of each miss}}. - State the precedence
   rule: `active` is checked first, so it prints when both patterns hold. In that case the reading is the one RL-239
   gives: "measured energy per pass lay below what resident size predicts and above what active bytes predict". -
   Never restate a removed ending of 6.5.W1, W2, W5, A1 or A2.
5. **Envelope.** At first use, the H1 interval is called "fit-cell endpoint envelope (registered term: prediction
   interval)" [RL-239 item 3].
6. **The dense-model sentence is mandatory:** "Dense held-out models test linearity over the format-derived bytes
   range; their small rival splits do not identify the hypothesis." [App. C, BYTES dense models; §7.1]
7. **DC input and rest.** A zero or sign statement there is made under both the registered and the label-offset
   interval. If they disagree, both are reported and neither is chosen. It goes no further than that registered
   sensitivity [§7.3, Meter label-offset alternative; §7.5 branch 6.5.H3].
8. **The first commitment fills the conclusion.** RL-235 §3 confirms there is no second commitment [RL-201 §4.6 item
   4; RL-235 §3].
9. **Llama-3.3-70B.** If the sentence names this model, mark it † as §7.5's word lists do [RL-201 §3.4; P:1472]. 10.
   **Units and boundary.** Energy per decode forward pass (FN-1). BYTES' DC input is battery-adjusted; keep it
   distinct from §6.8's whole-machine replication line (P:1212). 11. **Wrapper.** Strip the **[BRANCH 9.B]** wrapper
   after rendering (gap survey §1).

**C6, how the Part 2 comparison was protected (drafted, plus one reserved sentence).** The three lines were fitted on
the released fit set and committed on 12 November 2026, before any held-out energy was unblinded [§7.3; RL-201 §3.1].
The evidence for that order is the commit history and GitHub's push log of a protected branch. Each guarded held-out
step first appended a line naming the commitment to a journal on that branch. That evidence covers the guarded steps.
It cannot show that a held-out file was never opened some other way, which is what custody is for [RL-201 §3.1;
§8.2]. Part 1's primary energies for two of the fit-set models had been released four days before the commitment.
The lines are computed from the fit set by an estimator whose digest was registered in October, with no analysis
choice left open [RL-201 §3.1]. Before the commitment, one held-out model's per-request decode durations had been
read, with no energy or power field. That read motivated the pass-2 thermal window, registered before any pass-2
session [§8.3; RL-201 §3.2].
⟨C6-TWIN: one sentence, rendered only from the filled `P1-BY-TWIN`. It says whether the analysis and its independent
twin matched under the registered comparison bar, as judged by the corrected comparison program. It names the first
comparison's stop and its attribution to the comparison program and to neither implementation (deviation
BY-AGREE-2). Wording follows RL-235 §4 item 2 (RLD:29431) [§7.3; §7.5]. It gives no count that `P1-BY-TWIN` does not
print.⟩

**C7, the two scales together (drafted, plus one reserved sentence).** Together the two parts locate the limit the
title asks about. For phases with enough record support, a laptop's records can assign energy, and the price of the
assignment is a set of floors and diagnostics printed with it [§4.4 to §4.6]. For structure finer than these records
they cannot assign energy at all. They can still test whether lines committed before any held-out energy was
unblinded predict energy on held-out models chosen to separate the lines. The result is a statement about prediction
on this roster, not about which physical traffic sets the energy [§7.1; §7.3; RL-239 item 2].
⟨C7-R: per boundary, the registered answer with its literal reading under C5 rule 4.
- `active`: the resident-size envelope lay above the measured interval for all three MoE models. Add the bytes and
  time overlaps and miss signs from `P1-BY-AR-MISSES`, and the precedence reading when the bytes line also
  underpredicts all three.
- `resident`: the bytes envelope lay below the measured interval for all three. Add the resident and time overlaps.
- `mixed`: no general statement; each model's misses are printed (6.5.A3).
- No answer: C5 rule 3.
If the rails and the DC input differ, say both. No mechanism.⟩

**C8, what remains open (drafted).** These are results for one laptop, one framework, one sampler and one inline
meter [§9]. No independent instrument checked the phase assignment. The transfer of its timing bound from GPU pulses
to inference was not tested [§9; App. C, Phase attribution]. The bytes are counts from the model files, not measured
traffic. Routing within a model was not varied. The Part 2 words compare predictions and do not identify physical
traffic [§9, BYTES; RL-239 item 2].

**C9, the close (drafted).** This replaces P:1989–1990 (systems review §5, quote 3):

> Another software power counter could be treated the same way only if it supplies more than interval-average power
> records. It needs known record support, phase timestamps on a clock mapped to the records, a timing calibration that
> bounds where an edge can sit within the records, and enough record support and repeats in each cell to form the
> registered floors [§4.1; §4.2; §4.4; §4.5]. Here the method was applied to one sampler. Its calibration's transfer
> from GPU pulses to inference edges was not tested [§9].

‹KEEP or reword P:1990–1991, the automation sentence.› ⟨Optional: "Section 10 discusses a further use of the same
instrument." It names no look, prints no number and uses none of RL-230 §3.8's excluded words (RL-230 §3.1).⟩

## 5. Look sentences: not in the conclusion

**Why they are here.** RL-230 §3.1 (RLD:28660): the instrument look's idle-noise figures and the control's prints "do
not go in section 3 or section 6, and the title, the abstract, the contributions of section 1 and the conclusion do not
name them." The lead agreed in round 2. They are reserved here for the places RL-230 §3.3 assigns (RLD:28680–28689):

- one paragraph in §10, which belongs to the Outlook writer;
- one sentence in §9;
- the read events, in §5.6 and `P1-AVAIL`;
- a new supplement section.

Ed may put the §10 prose at the end of §6 instead. The heading must then carry "second configuration; separately
registered; description", and the heading goes to the research lead for review (RL-230 §3.3, RLD:28689).

**The date test** [RL-230 §3.4, RLD:28691–28700]:

- **Cutoff:** 2026-12-14 23:59:59 PST (2026-12-15T07:59:59Z), Ed's time, recorded as RUN_STATE item 713.
- **Test:** a look is in if and only if its `PUBLIC.json` is on main at the cutoff, as GitHub's activity log shows.
  Nothing about its numbers enters the test.
- **Two looks, judged separately:** `lm-inst-01` (idle noise) and `lm-ctl-01` (positive control with scripted
  unlogged work). The lower-dose control `lm-ctl-02` is deferred past the first print [RL-231].
- **A look that is in prints, whatever it shows.** The paper waits for the ruling that names its numbers.
- **Moving the cutoff:** only by Ed's words in RUN_STATE, and only for a look whose reservation has not been made.

**Which sentences, per look.** S-1 to S-8 are RL-230 §3.6–§3.7's fixed sentences (RLD:28733–28767). They are named
here, not copied, except for the short absent and late forms, which carry no measured value. Each look's row is
chosen by its own state. The other look keeps its own row.

| Look and state | §10 paragraph | §9 | Supplement | §5.6 and `P1-AVAIL` |
|---|---|---|---|---|
| Idle noise in | S-1, then S-3 | — | S-1, S-2, S-3; the nine pooled noise figures | its read event and date, and that these records are not in this release |
| Control in | S-4, S-5, then S-6 and S-8 | "The positive control of Supplement ‹n› used the same counters on another model and does not lift this limitation." | S-1, S-2, S-4 to S-6; all twelve control positions | its read event and date, and that these records are not in this release |
| Both out | S-7's "neither look is in" form, which replaces both | — | none | — |
| Control alone out | S-7's "control alone is out" form | — | — | — |
| Control collected and withheld (`ctl01_withheld`) | S-7's `ctl01_withheld` form | — | — | that the control was collected and not read |
| A read failed after it began | S-7's failed-read form, naming that look's read | — | — | that read's event and its failure |
| Control in, idle noise out | **‹NEEDS RULING›**, below | the §9 sentence, since the control is in | — | — |

The rules for combining the per-look forms:

- The §10 paragraph runs S-1, then S-3, S-4 and S-5 as far as each is in, then S-6 and S-8 when the control is in.
  RL-9's pilot sentence with its limits (RLD:216–219) may stand beside it [RL-230 §3.3, RLD:28685].
- The §9 sentence prints if and only if the control is in, whatever the other look's state [RL-230 §3.3].
- S-8's last sentence is a statement about Paper 1. The lead checks it against §4.7 before it prints [RL-230 §3.7,
  RLD:28771].

**The two short fixed forms, verbatim from RL-230 (check them against the log before printing):**

- Control alone out (S-7, RLD:28754): S-4's first sentence with "collected" for "ran", then "Its energy had not been
  read when this paper was printed. That it is absent was decided by date, before any of its energy was read."
- A later version that adds an out look (RL-230 §3.4 item 4, RLD:28698): "The ‹idle-noise read / positive control› was
  read on ⟨date⟩, after this paper's print of ⟨date⟩; that the first print reported no number from it was decided by
  date, before any of its energy was read."

**‹NEEDS RULING›: the control is in and idle noise is out.** S-7 has no form for this state. The control's read is
gated on the idle-noise read (S-7's `ctl01_withheld` form), so in this state the idle noise was read but its
`PUBLIC.json` was not on main at the cutoff. Draft for §10 and the supplement, after S-1 and before S-4:

> "Idle noise was also measured on this configuration and read on ⟨date⟩, but its public record was not on the
> project's main branch at this paper's cutoff of 14 December 2026, so this paper reports no idle-noise figure. That
> it is absent was decided by date, by a rule fixed before any of its energy was read."

Questions for the ruling:

- (a) S-5's "times idle noise" sentence and C3's noise figure and multiple are derived from idle noise. The draft
  omits them and puts nothing in their place.
- (b) Whether S-3's design clauses print without values.
- (c) Whether §5.6 and `P1-AVAIL` name the idle-noise read event as read but not in this release.

**Words Paper 1 does not use about these looks** [RL-230 §3.8, RLD:28774–28784]:

- any K, S or Q word, statistic or threshold;
- "tripwire", "sabotage" or "an energy signature";
- "detects", "detected", "catches" or a detection rate, for the control or anything else;
- "detection limit" for this configuration;
- "pre-registered" or "blinded" without "under a separate registration";
- idle noise beside Table 3's detection floors, as if it were the same quantity;
- any claim that the control validates phase attribution, counter gain or any Part 1 number.

## 6. Choices for Ed

**T. Title.** The wording is Ed's. It must meet these constraints:

- it names only parts that have a release event in the 5 December scope record [RL-8; RL-201 §5.5];
- it names no look [RL-230 §3.1];
- it has no "attribution-limited" subtitle [RL-8];
- it uses no tripwire or sabotage phrase [RL-9; RL-230 §3.8];
- it does not present attribution to workload structure as an achievement (design note §1.1).

| | Title | Note |
|---|---|---|
| T1 | What a Laptop's Power Counters Can Resolve: A Pre-registered, Blinded Measurement of LLM Inference Energy on Apple Silicon | The current title. It names no part and stands in either tier [RL-201 §5.5]. **Recommended.** |
| T2 | What a Laptop's Power Counters Can Resolve: A Pre-registered, Blinded Study of LLM Inference Energy by Phase and by Bytes Read, on Apple Silicon | Option B of the design note. It names both parts, so BYTES must be in the 5 December scope record with its event B. |
| T3 | Can a Laptop's Power Counters See the Structure of an LLM Request? A Pre-registered, Blinded Test on Apple Silicon | Ed's framing, posed as a question. It names no part. |
| T4 | Phases and Bytes: Assigning and Predicting LLM Inference Energy from a Laptop's Tenth-of-a-Second Power Records | It names both parts, as T2 does. "Assigning" and "Predicting" keep the two methods' scope (review finding 2). |

**I. Which introduction.** I recommend **A**. Its force does not depend on the Part 2 outcome, so it reads the same
under `active`, `resident`, `mixed` and no answer. **B** opens with the models that separate the lines. Its opening
still makes no claim about the outcome, but it puts the reader's attention on a comparison whose answer may be
`mixed` or absent at a boundary. If Ed picks between them after reading the Part 2 result, the §1.2 clause of section
7, item 1 records that he did so.

**F. The "first" claim. Decided: dropped** (lead, round 2; review finding 8). The candidates lead with their specific
contribution. A priority claim would need a targeted comparison with Hähnel et al. [19] (§2.1), the phase-aware LLM
work of §2.2 and the related-work rewrite (gap survey task 7). "Cheapest" is dropped for the same reason.

**O. The ordering sentence. Decided:** RL-201 §3.1's "before any held-out energy was unblinded", with the timing
exception beside it (lead, round 2; review finding 3).

- **The ruled text:** the lines were fitted on the released fit set and committed before any held-out energy was
  unblinded.
- **The timing exception:** before that, one held-out model's per-request decode durations were read and published,
  with no energy or power field, and per-stage timestamps of every session were public. That read motivated the pass-2
  thermal window [§8.3; RL-201 §3.2].

The framing's "before held-out data were read" is not used.

**P. A results preview in the introduction.** A.R and B.R state Part 1's released words and reserve one Part 2
sentence. Without them, the introduction ends at the roadmap. A preview must not repeat a pinned sentence verbatim,
because the checkers count exactly one copy (section 7, item 2).

**E. Emphasis.**

- *Part 1 as "instrument validation" or as "the instrument's limits, measured".* §6's heading says validation. But
  §1.4 and §9 say that no independent instrument checked the phase split, and reviewer-fix M1 proposes renaming §6.
  Both candidates avoid "validation".
- *The weight of the automation account.* It can stay a contribution, as now, or move to the roadmap only. Either way,
  the AI-use statement names the model families (RUN_STATE 256b, E3).
- *H2 (power against bandwidth) in the introduction.* Both candidates leave it to §7. If it is added, it needs P2's
  scope: ε is a fitted slope on this roster, and "resident adds nothing" means that the registered criterion was
  unmet, not that the effect is zero.
- *"Structure of a request" or "workload structure".* The abstract uses the first, and the candidates follow it.
- *The §10 pointer in C9.* Include it or not. It may not name a look.

## 7. Adoption checklist

1. **Chronology clause.** RL-47 A-1's standing rule (RLD:2056–2069): §1.2's chronology paragraph (P:95–99) survives in
   substance. Every change to the manuscript adds its own dated clause, including Ed's introduction and conclusion.
   The clause says what the writer could know, for example whether BYTES held-out results had been read.
2. **Strings the fill checkers pin.** Each of these must appear exactly once in `paper1.md`. Rewording one means
   changing its checker in the same PR.
   - §1.3 item 2: "**A pre-registered, blinded measurement with a registered replication**" (P:109) and "The
     replication's results are reported beside the primary block's (Section 6.8)." (P:112). Both are in
     `fill_check_b6.py` `S8_NEW`.
   - The abstract: `ABSTRACT_PART1` (P:41, `fill_check_b5.py`) and the replication sentences at P:40 and P:41
     (`fill_check_b6.py`).
   - §11: the replication clause at P:1971 (`fill_check_b6.py` `S8_NEW`), the branch 9.D sentence at P:1978
     (`fill_check_b5.py` `CONCLUSION_9D`) and the branch 9.C sentence at P:1984 (`CONCLUSION_9C`).
   - These must stay absent (`fill_check_b6.py` `S8_GONE`): "remains blinded", "The replication results remain
     sealed", "with a collected, blinded replication", "no replication result is asserted".
3. **Work against the actual adoption base.** The BYTES fill, the Outlook and other writers' regions are moving.
   - Resolve every `P:` locator, pinned clause, placeholder and branch wrapper against the manuscript Ed adopts into,
     not this file's offsets.
   - Then regenerate `fill_index.md` with `build_fill_index.py` and run the prose checks there.
   - `P1-BY-AR-MISSES` must exist in `paper1.md` (PR #994 and the Part 2 writer, RL-239 item 4) before C5 rule 4 is
     used.
4. **The looks.** Neither look is named in the title, abstract, contributions or conclusion [RL-230 §3.1]. The words
   listed at the end of section 5 are kept out [RL-230 §3.8]. If the §10 prose moves to §6, its heading goes to the
   research lead for review (section 5).
5. **The title and abstract** name only parts with a release event in the 5 December scope record [RL-8; RL-201
   §5.5].
6. **Part 2 wording.**
   - The no-answer form follows C5 rule 3 [RL-201 §2.2].
   - The no-word form follows C5 rule 2 [RL-201 §2.1].
   - Literal readings and no mechanism, everywhere [RL-239 item 4].
      - RL-239 narrowed five branch texts after its author had read the stage-2 outputs. It changes no word, estimator,
     threshold, population or decision rule, and a public deviation-log row discloses it. So an adopted sentence may
     say the BYTES decision rules were fixed before unblinding, but not that every printed branch text was.
   - If any adopted sentence mentions BYTES multiplicity, RL-237 applies. The registered §10 sentence stays, and the
     per-boundary implementation is stated beside it. No pack-wide familywise guarantee is claimed.
7. **Keep these out, and check each adopted sentence against the list.** Sources: the gap survey §5, the three
   simulated reviews §5, and the PR #1004 review.
   - "can divide inference energy between prefill and decode" (P:1967) and any physical-split reading of the phase
     assignment;
   - "every source of timing uncertainty" (P:31);
   - the detection floor as "the largest difference the instrument produces" (P:35–36);
   - "most open models on a laptop are sparse", which has no citation (P:59);
   - "reports no energy per token", although per-token aggregates are printed (P:128);
   - "phases that each span many records", which the 42-token prefill does not (P:1223);
   - the §7.1 sparse-model conditional (P:1223) and any MoE mechanism inference;
   - lines "drawn through" the fit points, which ordinary least squares need not interpolate (P:1251, 1304, 1348);
   - a predictive overlap or miss read as a cause (P:1485–1541; RL-239);
   - "these methods need only interval-average power records" (P:1989);
   - "first", "cheapest" and other unsupported superlatives.
8. **Concurrent edits.** Other writers are editing these regions:
   - P:59–77 (validity and related work);
   - P:95–100 and P:1963–1995 (timeline, §8 and Outlook);
   - P:295–529 and P:910–1204 (methods and the Part 1 interpretation);
   - §7.5 (Part 2, applying RL-239 item 2).

   Rebase before adopting. The §10 paragraph is the Outlook writer's.
9. **The tier of the adoption PR.** It changes published sentences, so Impact (vi) is Yes and the PR is full tier.

## 8. Sources

- `paper1.md` at `1e77a4f71`: header, abstract, §1, §2, §3.1–§3.3, §4.1, §4.3–§4.6, §5.7, §6.4, §7 whole, §9, §11,
  Appendix C.
- Ruling log at `f331fa3a5`: RL-7 (e)–(g), RL-8, RL-9, RL-47 A-1, RL-201 §§0–5, RL-230 §3, the RL-231 heading,
  RL-235, RL-237 and RL-239.
- RUN_STATE items 256b (Ed's decisions E1–E6), 710–711 (event B and the tier call) and 713 (the cutoff).
- `docs/bytes/TIER-CALL.md` (full registered report).
- Commit `569591e5` metadata: authored 2026-11-12T19:59:19Z. RL-201 §3.1 gives the push as 20:00:59 UTC.
- PR #948 metadata and the research-lead design note it applied (22 November 2026).
- Gap survey, 4 December 2026 (Sol 6.2), §§1, 2, 4 and 5.
- The PR #1004 review (Sol 6.2, CHANGES_REQUIRED), all ten findings.
- `P1-REVIEW-FIXES.md` items A1, M1, M4 and P1.
- The systems, measurement and statistics reviews, §5 only.
- `fill_check_b5.py` and `fill_check_b6.py`, the pinned-string lists only. Neither checker was run.
