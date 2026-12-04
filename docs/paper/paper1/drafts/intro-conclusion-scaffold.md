<!--
SCAFFOLD FOR ED. NOT MANUSCRIPT TEXT AND NOT A FILL SOURCE.
Written 2026-12-04 by an Opus 5.5 writer seat (Paper 1 gap survey, task 1); round 4 after three Sol 6.2 reviews of
PR #1004, RL-239 to RL-241, and the lead's round-4 instructions. Ed owns the final introduction and conclusion
(RUN_STATE item 256b, E3). This file changes nothing in paper1.md. build_fill_index.py scans only paper1.md and
variants/tier*.md, so every {{FILL: ...}} below names a manuscript id (or, for P1-BY-AR-MISSES, the id RL-239 adds)
and adds no site.
-->

# Paper 1 introduction and conclusion: a scaffold for Ed

4 December 2026, round 4 · Opus 5.5 writer seat · manuscript `docs/paper/paper1/paper1.md` at `1e77a4f71`
(unchanged since the gap survey's `e8ebbb1dd`, so its `P:` line numbers hold there) · rulings
`audit/2026-11-10-fable` at `a3146cc11`

**Main has moved.** PR #991 ("Paper 1: fill BYTES release and registration metadata") merged as `cf0691f54` after
this scaffold's base. The writer did not open `paper1.md` at that commit. Every `P:` locator below refers to
`1e77a4f71` and must be re-resolved before adoption (section 7, item 3).

**What this is.** It answers task 1 of the Paper 1 gap survey: "Give Ed a two-scale introduction and conclusion
scaffold." The sections are:

- two complete candidate introductions (sections 1 and 2; A is recommended);
- sentence proposals for the abstract and a footnote on denominators (section 3);
- one conclusion skeleton with reserved sentences (section 4);
- the look sentences, which may not go in the conclusion (section 5);
- the choices left to Ed (section 6), an adoption checklist (section 7) and the sources (section 8).

**Blind status of the writer.** Blind to every BYTES held-out value, fit-set energy and fitted line, and to every
output of the instrument and control looks. I read the following:

- Paper 1's public text at `1e77a4f71`, including Part 1's released results;
- the ruling log, including RL-237 to RL-241;
- the frozen BYTES evaluator's code (`joulewise/bytes_analysis.py` at `8a5496581`, the `evaluate` function);
- the research lead's framing note behind PR #948, the gap survey and both PR #1004 reviews;
- section 5 of the three simulated reviews;
- commit and PR metadata.

RL-239's author had read the released BYTES outputs and says so. That ruling's texts are conditional, and so is every
Part 2 sentence here. RL-240's author had read neither look. I opened no file under `docs/bytes/stage1/` and no
custody, energy, transcript, key or sealed source.

**How to read the markers.**

- `[§4.1]`, `[App. C, Short prefill]` and `[RL-201 §3.1]` cite the source of the claim before them. On adoption,
  convert them to "(Section 4.1)" or delete them. `P:n` is a line of `paper1.md` at `1e77a4f71`. `RLD:n` is a line of
  the ruling log at `a3146cc11`.
- `{{FILL: <id> | …}}` marks a manuscript slot, copied with its id and gloss unchanged. `P1-BY-AR-MISSES` is RL-239's
  new slot. PR #994 and the Part 2 writer add it, and it is not in `paper1.md` at this base.
- `⟨…⟩` marks a field or sentence rendered later from the record or ruling named beside it. It is not a FILL id.
- `‹KEEP …›` marks a sentence that stays verbatim in `paper1.md` because a fill checker pins it. It is cited here by
  line, not copied.


No result number appears in this file. Design facts (model names, token counts, dates) appear only where the paper
already states them.

## 0. The framing used

Ed's framing of 22 November, applied in PR #948, runs through the whole scaffold, narrowed by RL-239. Paper 1 asks
which inferences about LLM inference energy a laptop's own power records support. Each record is roughly a tenth of a
second long. The paper has two designs. Part 1 assigns energy by time overlap to phases with enough record support.
Part 2 compares, across models, energy predictions from three proxies, using model and runtime information beyond
the records.

| | Part 1 (Sections 4 to 6) | Part 2, BYTES (Section 7) |
|---|---|---|
| Question | how much energy the sampler's records assign to each phase of one request, and with what timing and repeatability diagnostics [§1.1; §4] | how well three proxies (format-derived byte count per decode pass, resident size, decode time) predict energy per decode forward pass on this roster [§7.1] |
| Use of the power records | a reported phase has at least three records of support; a phase with less is refused [§4.1] | decode energy divided by a count of forward passes; nothing inside a decode step is assigned [§7.2] |
| Method | assignment by time overlap under the held-average reconstruction, an allocation and not a measured physical split [§4.1] | prediction: one frozen line per proxy, fitted on three dense models, compared with seven held-out models [§7.2; §7.3] |
| What is printed | an interval; an attribution floor; a detection floor, which is a registered session-specific decision threshold; dominance ratios, which are point diagnostics [§4.3 to §4.6] | for each held-out model with a computed point at a boundary where the frozen fit lines exist: a registered word with its literal directional reading. Over the MoE models: an active-or-resident answer with each model's misses. H2 fits [§7.3; RL-239] |
| Where the comparison looks | 1.7B against 8B in each phase, interleaved in one contrast session [§4.8] | the three MoE models, whose format-derived byte counts per decode pass are far below their resident sizes. That gap is the reason to look there; whether the fitted predictions separate is shown only by the recorded comparisons [§7.1; Table 7] |
| Protection | estimators, exclusions and fixed sentences registered before the data, with dated departures disclosed; blinding to a recorded release; a registered replication; an independent recomputation of the core arithmetic from recorded inputs, with limited coverage [§1.2; §5.4 to §5.7] | registration; secret factors; held-out rows withheld; lines fitted on the released fit set and committed before any held-out energy was unblinded; public per-stage timestamps and two disclosed timing reads; an independent twin under a registered comparison bar [§7.3; §8.3; RL-201 §3.1–§3.2] |

Limits on the framing:

1. **Motivation, not a contribution.** The framing is motivation, not a fifth contribution. No title may present
   "attributing energy to workload structure" as an achievement (research-lead design note of 22 November, §§1.1
   and 1.4, applied in PR #948).
2. **Proxies, not traffic.** Part 2 compares the predictive use of three proxies on this roster. It does not test
   which weights a token reads, and its words do not identify which physical traffic sets the energy, because the
   MoE models also differ from the dense fit set in kernels and architecture [RL-239 items 1, 2 and 4]. An `active`
   answer can print when only the time line overlaps the MoE points (RL-239 item 1). The scaffold therefore says
   "predicts", "overlaps" and "misses". It never says "sets", "drives", "follows the experts" or "costs".
3. **Assigned, not measured per phase.** Phase energy is assigned, not physically measured per phase. Its timing
   allowances rest on a GPU-pulse calibration whose transfer to inference edges was not tested [§4.1; §9; App. C,
   Phase attribution].
4. **Separate designs.** Part 1's diagnostics describe its own phase assignment. They do not validate Part 2.
5. **What was not tested.** The paper tested neither structure inside a decode step nor routing [§1.4; §9, BYTES].
6. **No superlatives.** "First" and "cheapest" are not used (lead, round 2; round-1 review finding 8).

## 1. Introduction, candidate A (recommended): the question about inferences first

About 900 words without the markers. Use it in place of the current §1.1 and §1.3.

- The §1.2 provenance paragraph (P:95–99) stays in its place (section 7, item 1).
- §1.2's four-quantity list is folded into A.4, and §1.4 into A.8.
- Footnote FN-1 (section 3) attaches to A.4 or A.8.

**A.1** A laptop's power sampler reports one average power for each record of roughly a tenth of a second [§3.1]. This
paper asks which inferences about LLM inference energy such records support, and under what conditions. It uses one
Apple M3 Max laptop, its own `powermetrics` sampler and an inline USB-C meter [§3.1; §3.2]. Part 1 assigns energy to
the phases of a request, which can last many records. Part 2 adds model and runtime information to the records and
compares energy predictions from three proxies across models.

**A.2** A language model generates text one *token* at a time. In *prefill* it processes the prompt and computes the
first output token. In *decode* it produces each later token with one forward pass, which reads the weights it uses
and the stored keys and values of earlier tokens (the *KV cache*). For one request at a time, decode is commonly
described as limited by memory bandwidth [§1.1; §2.3].

**A.3** A phase with at least three records of support is assigned energy by time overlap: each record's energy goes
to the phase in proportion to their overlap. This is an allocation under a held-average reconstruction, not a measured
split, and it moves when the phase edge moves [§4.1]. A phase with less support is refused; the 42-token prefill of
the decode workload was registered as not resolvable [§4.1; App. C, Short prefill]. Nothing inside a decode step can
be assigned from these records, and Part 2 does not try: it divides decode energy by a count of forward passes [§7.2].

**A.4** Part 1's estimand is gross processor-rail energy assigned to each runtime-stamped phase interval under the
registered reconstruction, on the sampler's reported scale [§3.1; §4.1; §4.3]. It is reported with timing and
repeatability diagnostics for the reconstruction: an interval with conditional statistical uncertainty and recorded
timing and drift allowances [§4.3]; an *attribution floor*, how far the registered phase-edge allowance alone could
move one request's assigned energy [§4.4]; a *detection floor*, a registered session-specific decision threshold, not
a bound on future errors [§4.5]; and *dominance ratios*, point diagnostics comparing the timing-widened floor with the
point floor [§4.6]. The timing allowances rest on a GPU-pulse calibration whose transfer to inference edges was not
tested, and no instrument checked the split [§9; App. C, Phase attribution]. A pre-registered, blinded primary block
measures these for Qwen3-1.7B and Qwen3-8B with two model contrasts under a claims ladder, and a registered
replication repeats them later [§4.8; §5.3; §5.4]. An independent recomputation checks the core arithmetic from
recorded inputs, with limited coverage [§5.7].

**A.5** Part 2, BYTES, a predictive stress test, compares decode-energy predictions from three proxies on this roster:
a byte count per decode pass calculated from the model format, resident size in memory, and decode time [§7.1]. On
mixture-of-experts models that count is far below resident size, the reason to look there for separated predictions
[§7.1; Table 7]. Frozen lines fitted on three dense models predict seven held-out models, three of them
mixture-of-experts, each with a fit-cell endpoint envelope (registered term: prediction interval) that propagates
fit-point uncertainty only [§7.3; RL-239 item 3]. The comparison runs at the processor rails, the battery-adjusted DC
input (meter plus battery term) and the rest, a derived residual of DC input minus rails [§3.2; §7.2]. Where a
held-out model has a computed point and the frozen fit lines exist, it receives a registered word with the envelopes
it overlaps and the direction of each miss [§7.3; RL-239 item 2]. Overlaps and misses bear on each proxy's predictive
use on this roster, not on which physical traffic sets the energy [RL-239 item 2].

**A.6** Both parts fixed their estimators, exclusion rules and decision rules before the data they govern, and
disclose dated departures [§1.2; §5.5]. In BYTES, energies were hidden behind secret factors and held-out rows
withheld. The fit set's factors were released, the lines fitted on that set and committed on 12 November 2026, before
any held-out energy was unblinded, as commit `569591e5` on a protected branch [§7.3; RL-201 §3.1]. Before the
commitment, per-stage session timestamps were public, and a thermal-hazard diagnosis read one held-out model's thermal
timing, which motivated a pass-2 thermal window registered before any pass-2 session and applied to every model, then
its per-request decode durations. Neither read opened an energy or power field [§8.3; RL-201 §3.2]. An independent
twin, written from the registration alone, must match the analysis under a registered comparison bar [§7.3].

**A.7** The paper makes four contributions.

1. **A phase-attribution method with explicit limits** for interval-average software power records: assignment by time
   overlap, with registered timing terms, floors and diagnostics (Sections 3 and 4; Appendix D).
2. **A pre-registered, blinded measurement with a registered replication**: assigned gross rail energies for two
   models and two contrasts under a claims ladder (Sections 5 and 6). The replication's results are reported beside
   the primary block's (Section 6.8).
3. **BYTES, a pre-registered comparison of decode-energy predictions from three proxies** (format-derived byte count,
   resident size, decode time) on seven held-out models (Section 7). ⟨R-3: one clause giving the registered outcome and
   its literal reading, under the C5 rules of section 4. No mechanism.⟩
4. **An account of research run by AI agents** under human direction, with its controls and their failures (Section
   8).

**A.8** All results come from one laptop, one inference framework, one power sampler and one inline meter [§1.4; §3;
§9]. Bytes per pass are counts from the model files, not measured traffic, and routing was not varied [§9, BYTES]. No
energy is attributed to an individual token, layer or expert [§1.4].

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

## 2. Introduction, candidate B (kept available): the sparse-model case first

About 900 words without the markers, counting the shared contributions list. It has the same scope, contributions
and footnote as candidate A, so it keeps the pinned strings of section 7, item 2. Candidate A opens with the question
about inferences. Candidate B opens with the models on which two proxies' inputs differ most. Round 3 removed its framing
of Part 1 as a precondition for Part 2: the two designs stand separately (section 0, limit 4).

**B.1** A mixture-of-experts model holds many blocks of expert weights in each layer and uses a few of them for each
token. Its format-derived byte count per decode pass, calculated from the model files, is therefore far below its
resident size [§2.3; §7.1]. That gap is the reason to compare there lines predicting decode energy from the byte
count, from resident size and from decode time. Whether the fitted predictions separate is shown only by the recorded
comparisons [§7.1]. This paper compares those predictions on one Apple M3 Max laptop with its `powermetrics` sampler
and an inline USB-C meter [§3.1; §3.2]. The sampler gives one average for each record of roughly a tenth of a second
[§3.1]. In a separate design, the paper also reports what such records support for the phases of one request.

**B.2** A language model writes one *token* at a time. In *prefill* it processes the prompt and computes the first
output token. In *decode* it produces each later token with one forward pass, which reads from memory the weights it
uses and the stored keys and values of earlier tokens (the *KV cache*) [§1.1]. For one request at a time, decode is
commonly described as limited by memory bandwidth [§2.3].

**B.3** The two designs use the records differently. A phase with enough record support can be assigned energy by time
overlap. Each record's energy goes to the phase in proportion to its overlap. This is an allocation under a
held-average reconstruction that moves when the phase edge moves, not a measured split [§4.1]. Nothing inside a decode
step can be assigned from these records, and BYTES does not try: it divides decode energy by a count of forward passes
and compares models [§7.2].

**B.4** Part 1's estimand is gross processor-rail energy assigned to each runtime-stamped phase interval under the
registered reconstruction, on the sampler's reported scale [§3.1; §4.1; §4.3]. It is printed with timing and
repeatability diagnostics for the reconstruction: an interval, an attribution floor, a detection floor that is a
registered session-specific decision threshold, and dominance ratios, point diagnostics comparing the timing-widened
floor with the point floor [§4.3 to §4.6]. The timing allowances rest on a GPU-pulse calibration whose transfer to
inference edges was not tested, and no instrument checked the split [§9; App. C, Phase attribution]. These diagnostics
describe Part 1's assignment and do not validate BYTES. A pre-registered, blinded primary block compares Qwen3-1.7B
and Qwen3-8B in each phase, a registered replication repeats the comparison, and an independent recomputation checks
the core arithmetic from recorded inputs, with limited coverage [§4.8; §5.3; §5.4; §5.7].

**B.5** BYTES fits one line per proxy on three dense models and compares seven held-out models with the lines'
fit-cell endpoint envelopes (registered term: prediction interval), which propagate fit-point uncertainty only [§7.3;
RL-239 item 3]. The comparison runs at the processor rails, the battery-adjusted DC input and the rest, a derived
residual of DC input minus rails [§3.2; §7.2]. The four dense held-out models test whether the lines extrapolate
within the dense family [§7.1]. A held-out model with a computed point, at a boundary where the frozen fit lines
exist, receives a registered word with the direction of each miss. An overlap leaves a proxy compatible with that
model on this roster, and a directional miss counts against its predictive use there. Neither identifies which
physical traffic sets the energy [§7.3; RL-239 items 1 and 2]. An active-or-resident answer records one line's
directional failure on all three mixture-of-experts models, not the other line's success [RL-239 item 2].

**B.6** The estimator, the rules that assign each word and the family sizes were registered in advance [§7.3].
Energies were hidden behind secret factors and held-out rows withheld. The fit set's factors were released, the lines
fitted on that set and committed on 12 November 2026, before any held-out energy was unblinded, as commit `569591e5`
on a protected branch [§7.3; RL-201 §3.1]. Before the commitment, per-stage timestamps of every session were public. A
thermal-hazard diagnosis read one held-out model's records, Llama-3.3-70B's: first the thermal level's timing relative
to request ends, which motivated a pass-2 thermal window that applies to every model, then the per-request decode
durations. Neither read opened an energy or power field, and the words are also stated without that model [§7.5; §8.3;
RL-201 §3.2; RL-201 §3.5]. An independent twin, written from the registration alone, must match the analysis under a
registered comparison bar [§7.3].

**B.7** The paper makes four contributions. ‹Use the list of A.7 unchanged. Its item 2 holds two strings pinned by
`fill_check_b6.py`.›

**B.8** All results come from one laptop, one inference framework, one power sampler and one inline meter [§1.4; §3;
§9]. Bytes per pass are counts from the model files, not measured traffic, and routing was not varied [§9, BYTES]. No
energy is attributed to an individual token, layer or expert [§1.4].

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
| AB-1, P:30–33 (statistics review §5) | "We assign each record's energy … and we carry every source of timing uncertainty into the result: …" | "Under a held-average reconstruction we assign each record's energy to a phase in proportion to its time overlap with the phase, and we carry the registered timing terms into the result: a calibration with commanded GPU pulses before and after each measurement session, a fitted clock mapping, and a drift screen built from repeated reference requests. The result is gross processor-rail energy assigned to the runtime-stamped phase interval, on the sampler's reported scale; the calibration's transfer to inference edges was not tested." [M1; §4.1–§4.3; §4.7; §9] |
| AB-2, P:34–37 | "the *detection floor* (the largest difference the instrument produces when nothing differs), and the *dominance ratio* (how much timing uncertainty enlarges the detection floor)" | "the *detection floor* (a registered, session-specific decision threshold built from differences between runs that do the same thing), and the *dominance ratios* (point diagnostics comparing the timing-widened floor with the point floor)" [M4; §4.5; §4.6] |
| AB-3, P:42–45 | "… the registration requires three straight lines fixed on three dense models to be committed before seven held-out models … are unblinded." | "The second design, BYTES, compares predictions of decode energy per forward pass from three proxies on the same laptop: a format-derived byte count per decode pass, calculated from the model files, the model's resident size in memory, and its decode time. One line per proxy was fitted on three dense models after their factors were released, and the lines were committed on 12 November 2026, before any held-out energy was unblinded. Before the commitment, per-stage session timestamps were public, and a thermal-hazard diagnosis read one held-out model's thermal timing and then its per-request decode durations, opening no energy or power field. Seven held-out models, three of them mixture-of-experts, test the lines at the processor rails, the battery-adjusted DC input and the residual rest." [§7.1–§7.3; §8.3; RL-201 §3.1–§3.2] |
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

**C1, the question and the two designs (drafted).** We asked which inferences about LLM inference energy a laptop's
own power records, each roughly a tenth of a second long, support [§1.1]. The reported phases each have at least three
records of support. For them, energy can be assigned by time overlap under a held-average reconstruction, with timing
and repeatability diagnostics printed beside it [§4]. Nothing inside a decode step can be assigned from these records.
Across models, we compared energy predictions from three proxies (format-derived byte count, resident size and decode
time), with lines committed before any held-out energy was unblinded [§7.1; §7.3].

**C2, Part 1's method and replication (drafted around a kept clause).** This replaces the unpinned opening of
P:1967–1970 (systems review §5, quote 1):

> Under that reconstruction, the sampler's records assign gross processor-rail energy to the runtime-stamped prefill
> and decode intervals, on the sampler's own scale. The assignment is an allocation, not a measured physical split.
> Different power trajectories with the same record averages give the same assigned energies, and no independent
> instrument checked the split [§4.1; App. C, Phase attribution]. The measurement reports timing and repeatability
> diagnostics for the reconstruction: an attribution floor from the registered phase-edge allowance, a detection
> floor that serves as a registered session-specific decision threshold, and dominance ratios, point diagnostics that
> compare the timing-widened floor with the point floor [§4.4 to §4.6]. The timing allowances rest on a GPU-pulse
> calibration whose transfer to inference edges was not tested [§9]. We measured these quantities for two models on
> one Apple M3 Max laptop under pre-registration, blinding and an independent recomputation of the core arithmetic
> from recorded inputs; ‹KEEP the pinned replication clause verbatim, from "in the registered replication" to
> "(timing bounds not included)." (P:1971; `fill_check_b6.py` `S8_NEW`). It completes this sentence and appears
> exactly once.›

**C3, the dominance statement (kept).** ‹KEEP P:1978 verbatim, the branch 9.D sentence pinned by `fill_check_b5.py`
(`CONCLUSION_9D`).› P:1980 follows. It is the research lead's interpretive text of 12 November, not a registered
sentence, so Ed may reword it. Under M4 its "detection floors" are registered session-specific decision thresholds.
It should not be strengthened. Its authority is in the comment at P:1981 [§6.3; §6.4].

**C4, the contrasts (kept).** ‹KEEP P:1984 verbatim, the branch 9.C sentence pinned by `fill_check_b5.py`
(`CONCLUSION_9C`). It ends with the fixed sentence "Phase attribution is reported without a measured instrument
phase-accounting check."› The sentence stays as registered, and its checker is not edited. M1's clarification goes in
the next sentence: "Here, phase energy means energy assigned to each phase under the held-average reconstruction, an
allocation rather than a measured split (Section 4.1)." A change to the registered sentence itself would need a
wording ruling first.

**C5, Part 2's result (reserved).** The slot is copied from P:1987, with the id and gloss unchanged:

> {{FILL: P1-BY-CONCLUSION | one sentence: the H1 words for the MoE models and the active-or-resident answer at rails and DC input, and the primary ε, in the registered wording; with the dense-model sentence}}

These rules govern this slot and any Part 2 sentence that the abstract or introduction borrows (AB-4, R-3, R-P2).

1. **Registered words.** Use only `bytes`, `resident`, `time`, `unresolved` and `neither`, and only for a held-out
   model that has a computed point at a boundary where the frozen fit lines exist [§7.3; §7.5 branches 6.5.W1 to
   6.5.W5].
2. **A model with no point.** It prints "⟨model⟩: no word" with its record's reason, under branches 6.5.W6a to
   6.5.W6c, which cover only their ruled pass statuses (both passes withheld-missing, both refused, or one of each).
   Whenever any W6 branch is kept, print "The registered family size, 21 checks per boundary, is unchanged."
   (RLD:24799) [RL-201 §2.1]. This model-level status is separate from the boundary-level forms of rules 3 and 4.
3. **A boundary with no answer because an MoE model lacks a point** (6.5.A4). The slot says "no active-or-resident
   answer at ⟨boundary⟩". It does not report `mixed`, and it does not summarise the available MoE words as an answer
   [RL-201 §2.2, RLD:24809].
4. **A boundary whose frozen fit lines do not exist** (lead's ruling, round 4, 2026-12-04). If a fit cell is
   unavailable, the frozen evaluator prints no H1 word for any held-out model in that group, even one with a computed
   point, and records the answer as missing with the reason `H1 requires complete fit cells`
   (`joulewise/bytes_analysis.py` at `8a5496581`, `evaluate`). At that boundary, print no H1 word for any model, give
   the reason `H1 requires complete fit cells` verbatim, and report any computed held-out point only as its measured
   value and interval, with no word, answer, overlap reading, prediction, envelope or log ratio (the frozen evaluator
   emits none there). W6 and A4 do not apply. Whether this branch was reached is read from the release record: it was
   reached at a boundary if and only if the record's `unavailable` list has a row with that reason, and the renderer's
   reader check prints that count. The scaffold says nothing about the release until it does. [RL-243 (a)]
5. **The BY-LABEL-1 no-real-case clause stays in §7.5.** It prints once, at the end of §7.5's H1 words paragraph, only
   if no held-out model has pass status `no_pass` at any of the three boundaries in the stage-2 record on the first
   commitment [RL-201 §2.3]. It does not enter the abstract, the introduction or this slot.
6. **Literal directional readings, no mechanism** [RL-239 items 1, 2 and 4].
   - Beside every word, give which envelopes overlapped the measured interval and the sign of each miss.
   - Beside an answer, print RL-239's template for that answer after the branch's first sentence, which ends "beyond
     the registered uncertainty." Each template carries `P1-BY-AR-MISSES` once, in place. Nothing is appended after
     the template, and C7-R adds no second copy.
     - `active` (6.5.A1): "The registered answer is therefore `active`. The answer records the resident-size line's failure on all three MoE models. It does not by itself show that the bytes line succeeded: {{FILL: P1-BY-AR-MISSES | for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss}}. When the bytes line also underpredicts all three, the registered rule still prints `active` (it checks the resident pattern first). The paper then reads the result as: measured energy per pass lay below what resident size predicts and above what active bytes predict."
     - `resident` (6.5.A2): "The registered answer is therefore `resident`. The answer records the bytes line's underprediction. It does not by itself show that the resident line succeeded; {{FILL: P1-BY-AR-MISSES}}."
   - The precedence reading in the `active` template is conditional. It describes the result only when both
     directional failures hold: the resident envelope above and the bytes envelope below the measured interval for all
     three MoE models. No sentence outside the template states it as an outcome unless the record shows both.
   - An answer can print while the competing line also misses, and `active` can print when only the time line
     overlaps (RL-239 item 1). Never present an answer as the success of the line it names.
   - Never restate a removed ending of 6.5.W1, W2, W5, A1 or A2.
7. **Envelope.** At first use, the H1 interval is called "fit-cell endpoint envelope (registered term: prediction
   interval)". It propagates fit-point uncertainty only, with no term for model-to-model prediction error, so it
   carries no coverage claim [RL-239 item 3].
8. **The dense-model sentence is mandatory:** "Dense held-out models test linearity over the format-derived bytes
   range; their small rival splits do not identify the hypothesis." [App. C, BYTES dense models; §7.1]
9. **DC input and rest.** A zero or sign statement there is made under both the registered and the label-offset
   interval. If they disagree, both are reported and neither is chosen. It goes no further than that registered
   sensitivity [§7.3, Meter label-offset alternative; §7.5 branch 6.5.H3].
10. **The first commitment fills the conclusion.** RL-235 §3 confirms there is no second commitment [RL-201 §4.6 item
    4; RL-235 §3].
11. **Llama-3.3-70B.** If the sentence names this model, mark it † as §7.5's word lists do [RL-201 §3.4; P:1472].
12. **Units and boundary.** Energy per decode forward pass (FN-1). BYTES' DC input is battery-adjusted; keep it
    distinct from §6.8's whole-machine replication line (P:1212).
13. **Wrapper.** Strip the **[BRANCH 9.B]** wrapper after rendering (gap survey §1).

**C6, how the Part 2 comparison was protected (drafted, plus one reserved sentence).** The fit set's factors were
released and the three lines were fitted on that set. The lines were committed on 12 November 2026, before any
held-out energy was unblinded [§7.3; RL-201 §3.1]. The evidence for that order is the commit history and GitHub's push
log of a protected branch. Each guarded held-out step first appended a line naming the commitment to a journal on that
branch. That evidence has two limits. The journal records admissions made through the guarded commands; it cannot show
that a held-out file was never opened some other way, which is what custody is for. And the offline check replays
saved evidence, so the third party is GitHub's branch history and push log [RL-201 §3.1; §8.2]. Part 1's primary
energies for two of the fit-set models had been released four days before the commitment. The lines are computed from
the fit set by an estimator whose digest was registered in October, with no analysis choice left open [RL-201 §3.1].
Before the commitment, per-stage timestamps of every session were public, and a thermal-hazard diagnosis read one
held-out model's pass-1 records twice. It read first the thermal level's timing relative to request ends, which
motivated the pass-2 thermal window, registered before any pass-2 session, and then each request's decode duration.
Neither read opened an energy or power field [§8.3; RL-201 §3.2].
⟨C6-TWIN: one sentence, rendered only from the filled `P1-BY-TWIN`. It says whether the analysis and its independent
twin matched under the registered comparison bar, as judged by the corrected comparison program. It names the first
comparison's stop and its attribution to the comparison program and to neither implementation (deviation
BY-AGREE-2). Wording follows RL-235 §4 item 2 (RLD:29431) [§7.3; §7.5]. It gives no count that `P1-BY-TWIN` does not
print.⟩

**C7, the two designs together (drafted, plus one reserved sentence).** The two parts answer different questions. For
phases with enough record support, a laptop's records can assign energy, and the assignment comes with timing and
repeatability diagnostics that rest on an untested calibration transfer [§4.4 to §4.6; §9]. Inside a decode step they
assign nothing. With model and runtime information added, they can still support a predictive comparison: lines from
three proxies, committed before any held-out energy was unblinded, compared with held-out models that include three
mixture-of-experts models, on which the byte-count and resident-size proxies differ widely. Whether the predictions
separate there is shown by the recorded comparisons. The result is a statement about each proxy's predictive use on
this roster, not about which physical traffic sets the energy [§7.1; §7.3; RL-239 item 2].
⟨C7-R: for the rails and the DC input, the scope of C5's slot, the registered answer rendered with its C5 rule 6
template. `P1-BY-AR-MISSES` appears once, where the template places it; C7-R adds no second copy.
- `active` (6.5.A1): the resident-size envelope lay above the measured interval for all three MoE models. The answer
  records the resident line's failure, not the bytes line's success. The template's precedence reading describes the
  result only if the bytes envelope also lay below all three.
- `resident` (6.5.A2): the bytes envelope lay below the measured interval for all three MoE models. The answer records
  the bytes line's underprediction, not the resident line's success.
- `mixed` (6.5.A3): no general statement; each model's misses are printed.
- No answer: C5 rule 3, or C5 rule 4 when the fit lines do not exist.
If the rails and the DC input differ, say both. No mechanism.⟩

**C8, what remains open (drafted).** These are results for one laptop, one framework, one sampler and one inline
meter [§9]. No independent instrument checked the phase assignment. The transfer of its timing calibration from GPU
pulses to inference was not tested [§9; App. C, Phase attribution]. The bytes are counts from the model files, not
measured traffic. Routing within a model was not varied. The Part 2 words compare predictions and do not identify
physical traffic [§9, BYTES; RL-239 item 2].

**C9, the close (drafted).** This replaces P:1989–1990 (systems review §5, quote 3):

> Another software power counter could be treated the same way only if it supplies more than interval-average power
> records. It needs known record support, phase timestamps on a clock mapped to the records, a timing calibration
> that supports a conditional allowance for where an edge can sit within the records, and enough record support and
> repeats in each cell to form the registered floors [§4.1; §4.2; §4.4; §4.5]. Here the method was applied to one
> sampler. Its calibration's transfer from GPU pulses to inference edges was not tested, and no instrument checked
> the phase split [§9; App. C, Phase attribution].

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

**Which sentences, per look.** S-1 to S-8 are RL-230 §3.6–§3.7's fixed sentences (RLD:28733–28767), with one
override: RL-241 (RLD:29669–29675) replaces S-8's fourth sentence with "The check was designed for one planned test and
not as a thermal characterization." No other word of S-8 changes. They are named
here, not copied, except for the short absent and late forms and RL-240's form, which carry no measured value. Each
look's row is chosen by its own state. The other look keeps its own row.

| Look and state | §10 paragraph | §9 | Supplement | §5.6 and `P1-AVAIL` |
|---|---|---|---|---|
| Idle noise in | S-1, then S-3 | — | S-1, S-2, S-3; the nine pooled noise figures | its read event and date, and that these records are not in this release |
| Control in | S-4, S-5, then S-6 and S-8 | "The positive control of Supplement ‹n› used the same counters on another model and does not lift this limitation." | S-1, S-2, S-4 to S-6; all twelve control positions | its read event and date, and that these records are not in this release |
| Both out | S-7's "neither look is in" form, which replaces both | — | none | — |
| Control alone out | S-7's "control alone is out" form | — | — | — |
| Control collected and withheld (`ctl01_withheld`) | S-7's `ctl01_withheld` form | — | — | that the control was collected and not read |
| A read failed after it began | S-7's failed-read form, naming that look's read | — | — | that read's event, its date and its failure, and that the look's records are not in this release |
| Idle noise alone out, control in | RL-240's "idle noise alone out" form after S-1 and before S-4; S-3's design clauses without values; then the control row's sentences, with S-5 cut to the sentences that use no idle-noise value | the §9 sentence, since the control is in | the same form and S-3 clauses; the twelve control positions; no table or figure derived from idle noise | both read events and dates; idle noise "read, not in this release"; the control's records not in this release |

The rules for combining the per-look forms:

- The §10 paragraph runs S-1, then S-3, S-4 and S-5 as far as each is in, then S-6 and S-8 when the control is in.
  RL-9's pilot sentence with its limits (RLD:216–219) may stand beside it [RL-230 §3.3, RLD:28685].
- The §9 sentence prints if and only if the control is in, whatever the other look's state [RL-230 §3.3].
- A failed read changes only the affected look's row. The other look keeps its own row [RL-230 §3.4 item 6].
- S-8's last sentence is a statement about Paper 1. The lead checks it against §4.7 before it prints [RL-230 §3.7,
  RLD:28771].

**The short fixed forms, verbatim from the rulings (check them against the log before printing):**

- Control alone out (S-7, RLD:28754): S-4's first sentence with "collected" for "ran", then "Its energy had not been
  read when this paper was printed. That it is absent was decided by date, before any of its energy was read."
- A later version that adds an out look (RL-230 §3.4 item 4, RLD:28698): "The ‹idle-noise read / positive control› was
  read on ⟨date⟩, after this paper's print of ⟨date⟩; that the first print reported no number from it was decided by
  date, before any of its energy was read."
- Idle noise alone out, control in (RL-240 item 1, RLD:29661), after S-1 and before S-4 in §10 and the supplement:
  "Idle noise was also measured on this configuration and read on ⟨date⟩, but its public record was not on the
  project's main branch at this paper's cutoff of 14 December 2026, so this paper reports no idle-noise figure. That
  it is absent was decided by date, by a rule fixed before any of its energy was read."

**RL-240: control in, idle noise out** (RLD:29657–29667). The scaffold's draft is adopted as the "idle noise alone
out" form above. With it:

- **(a) No figure derived from an out look prints.** That covers S-5's "times idle noise" multiple, the noise figure
  and multiple of RL-230's control table C3, and any ratio to idle noise. S-5 prints only its sentences that use no
  idle-noise value. If none remain, S-5 is omitted, and nothing takes its place.
- **(b) S-3's design clauses print without values:** what was measured, on which configuration and under which
  registration.
- **(c) §5.6 and `P1-AVAIL`** name the idle-noise read event and its date and say that the look is "read, not in this
  release".
- The ALIGN packets (PR #1006) carry the same branch.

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
- it does not present attribution to workload structure as an achievement (design note §1.1);
- it does not say or imply that the study measured which bytes or weights a model reads (round-2 review, finding 1).

| | Title | Note |
|---|---|---|
| T1 | What a Laptop's Power Counters Can Resolve: A Pre-registered, Blinded Measurement of LLM Inference Energy on Apple Silicon | The current title. It names no part and stands in either tier [RL-201 §5.5]. **Recommended.** |
| T2 | What a Laptop's Power Counters Can Resolve: A Pre-registered, Blinded Study of LLM Inference Energy by Phase and Across Models, on Apple Silicon | Option B of the design note, with "by Bytes Read" replaced so that the title does not imply measured bytes. It names both parts, so BYTES must be in the 5 December scope record with its event B. |
| T3 | Which Inferences Can a Laptop's Power Counters Support? A Pre-registered, Blinded Study of LLM Inference Energy on Apple Silicon | Ed's framing, posed as the question both designs answer. It names no part. |
| T4 | Assigning by Phase, Predicting Across Models: LLM Inference Energy from a Laptop's Tenth-of-a-Second Power Records | It names both parts, as T2 does. "Assigning" and "Predicting" keep the two methods' scope. |

**I. Which introduction. Candidate A is recommended** (writer, and the round-2 reviewer's venue read). Its force does
not depend on the Part 2 outcome, so it reads the same under `active`, `resident`, `mixed` and no answer. It states an
estimand and a refusal rule early, and it frames both designs around which inferences survive. **Candidate B stays
available.** It has the stronger hook. Round 3 removed its framing of Part 1 as a precondition for Part 2, so the two
designs now stand separately in B too. B still puts the reader's attention on a comparison whose answer may be `mixed`
or absent at a boundary. If Ed picks between them after reading the Part 2 result, the §1.2 clause of section 7, item
1 records that he did so.

**F. The "first" claim. Decided: dropped** (lead, round 2; round-1 review finding 8). The candidates lead with their
specific contribution. A priority claim would need a targeted comparison with Hähnel et al. [19] (§2.1), the
phase-aware LLM work of §2.2 and the related-work rewrite (gap survey task 7). "Cheapest" is dropped for the same
reason.

**O. The ordering sentence. Decided:** RL-201 §3.1's "before any held-out energy was unblinded", with the timing
exception beside it (lead, round 2; round-1 review finding 3).

- **The ruled sequence:** the fit set's factors were released, the lines were fitted on that set, and the lines were
  committed before any held-out energy was unblinded. The estimator, not the realized lines, was registered in
  advance.
- **The timing exception:** before the commitment, per-stage timestamps of every session were public, and a thermal-hazard
  diagnosis read one held-out model's pass-1 records in two steps. First came the thermal level's timing relative to
  request ends, which motivated the pass-2 thermal window. Then came each request's decode duration, which was
  published. Neither read opened an energy or power field [§8.3; RL-201 §3.2].

The framing's "before held-out data were read" is not used.

**P. A results preview in the introduction.** A.R and B.R state Part 1's released words and reserve one Part 2
sentence. Without them, the introduction ends at the roadmap. A preview must not repeat a pinned sentence verbatim,
because the checkers count exactly one copy (section 7, item 2).

**E. Emphasis.**

- *How to name Part 1.* §6's heading says "instrument validation". But §1.4 and §9 say that no independent instrument
  checked the phase split and that the calibration's transfer was not tested, and reviewer-fix M1 proposes renaming
  §6. Both candidates avoid "validation" and "the instrument's limits", and say "timing and repeatability diagnostics
  for the reconstruction".
- *The weight of the automation account.* It can stay a contribution, as now, or move to the roadmap only. Either way,
  the AI-use statement names the model families (RUN_STATE 256b, E3).
- *H2 (power against bandwidth) in the introduction.* Both candidates leave it to §7. If it is added, it needs P2's
  scope: ε is a fitted slope on this roster, and "resident adds nothing" means that the registered criterion was
  unmet, not that the effect is zero.
- *"Structure of a request" or "inferences about inference energy".* Round 3 frames the shared question as the
  second; the abstract still uses the first. Either way, Part 2's object is the proxies' predictive use.
- *The §10 pointer in C9.* Include it or not. It may not name a look.

## 7. Adoption checklist

1. **Chronology clause.** RL-47 A-1's standing rule (RLD:2056–2069): §1.2's chronology paragraph (P:95–99) survives in
   substance. Every change to the manuscript adds its own dated clause, including Ed's introduction and conclusion.
   The clause says what the writer could know, for example whether BYTES held-out results had been read.
2. **Strings the fill checkers pin.** Each of these must appear exactly once in `paper1.md`, verbatim. Rewording one
   needs a wording ruling first, and only then does its checker change, in the same PR. A clarification goes in an
   adjacent sentence instead (C4).
   - §1.3 item 2: "**A pre-registered, blinded measurement with a registered replication**" (P:109) and "The
     replication's results are reported beside the primary block's (Section 6.8)." (P:112). Both are in
     `fill_check_b6.py` `S8_NEW`.
   - The abstract: `ABSTRACT_PART1` (P:41, `fill_check_b5.py`) and the replication sentences at P:40 and P:41
     (`fill_check_b6.py`).
   - §11: the replication clause at P:1971 (`fill_check_b6.py` `S8_NEW`), the branch 9.D sentence at P:1978
     (`fill_check_b5.py` `CONCLUSION_9D`) and the branch 9.C sentence at P:1984 (`CONCLUSION_9C`).
   - These must stay absent (`fill_check_b6.py` `S8_GONE`): "remains blinded", "The replication results remain
     sealed", "with a collected, blinded replication", "no replication result is asserted".
3. **Work against the actual adoption base.** Main has already moved past this scaffold's base (PR #991, `cf0691f54`),
   and the BYTES fill, the Outlook and other writers' regions are still moving.
   - Resolve every `P:` locator, pinned clause, placeholder and branch wrapper against the manuscript Ed adopts into,
     not this file's offsets.
   - Then regenerate `fill_index.md` with `build_fill_index.py` and run the prose checks there.
   - `P1-BY-AR-MISSES` must exist in `paper1.md` (PR #994 and the Part 2 writer, RL-239 item 4) before C5 rule 6 is
     used.
4. **The looks.** Neither look is named in the title, abstract, contributions or conclusion [RL-230 §3.1]. The words
   listed at the end of section 5 are kept out [RL-230 §3.8]. If the §10 prose moves to §6, its heading goes to the
   research lead for review (section 5). RL-240 governs the "idle noise alone out" state.
5. **The title and abstract** name only parts with a release event in the 5 December scope record [RL-8; RL-201
   §5.5].
6. **Part 2 wording.**
   - Words only where a computed point and the frozen fit lines both exist (C5 rule 1). The no-word form follows C5
     rule 2, the no-answer form C5 rule 3, and the missing-fit-lines state C5 rule 4, as the lead ruled in round 4 (an
     unreached branch).
   - The BY-LABEL-1 no-real-case clause stays at the end of §7.5's H1 words paragraph (C5 rule 5).
   - Literal readings and no mechanism, everywhere [RL-239 item 4].
   - RL-239 narrowed five branch texts after its author had read the stage-2 outputs. It changes no word, estimator,
     threshold, population or decision rule, and a public deviation-log row discloses it. So an adopted sentence may
     say the BYTES decision rules were fixed before unblinding, but not that every printed branch text was.
   - If any adopted sentence mentions BYTES multiplicity, RL-237 applies. The registered §10 sentence stays, and the
     per-boundary implementation is stated beside it. No pack-wide familywise guarantee is claimed.
7. **Keep these out, and check each adopted sentence against the list.** Sources: the gap survey §5, the three
   simulated reviews §5, and both PR #1004 reviews.
   - "can divide inference energy between prefill and decode" (P:1967) and any physical-split reading of the phase
     assignment;
   - "every source of timing uncertainty" (P:31);
   - the detection floor as "the largest difference the instrument produces" (P:35–36);
   - Part 1's diagnostics as validated limits on edge accuracy, or as validation of Part 2;
   - "most open models on a laptop are sparse", which has no citation (P:59);
   - "reports no energy per token", although per-token aggregates are printed (P:128);
   - "phases that each span many records", which the 42-token prefill does not (P:1223);
   - the §7.1 sparse-model conditional (P:1223) and any MoE mechanism inference;
   - any sentence in which prediction tests which weights or bytes a token reads;
   - lines "drawn through" the fit points, which ordinary least squares need not interpolate (P:1251, 1304, 1348);
   - a predictive overlap or miss read as a cause, or an answer read as the named line's success (P:1485–1541;
     RL-239);
   - a coverage reading of the fit-cell endpoint envelope;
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
- Ruling log at `a3146cc11`: RL-7 (e)–(g), RL-8, RL-9, RL-47 A-1, RL-201 §§0–5, RL-230 §3, the RL-231 heading,
  RL-235, RL-237 and RL-239 to RL-241.
- `joulewise/bytes_analysis.py` at `8a5496581`, function `evaluate` (code only; no record or output).
- RUN_STATE items 256b (Ed's decisions E1–E6), 710–711 (event B and the tier call) and 713 (the cutoff).
- `docs/bytes/TIER-CALL.md` (full registered report).
- Commit `569591e5` metadata: authored 2026-11-12T19:59:19Z. RL-201 §3.1 gives the push as 20:00:59 UTC.
- PR #948 and PR #991 metadata, and the research-lead design note PR #948 applied (22 November 2026).
- Gap survey, 4 December 2026 (Sol 6.2), §§1, 2, 4 and 5.
- The three PR #1004 reviews (Sol 6.2, all CHANGES_REQUIRED): ten findings in round 1, six in round 2 and six in round 3.
- The lead's round-4 instructions (2026-12-04 06:57 PST), including the ruling on C5 rule 4.
- `P1-REVIEW-FIXES.md` items A1, M1, M4 and P1.
- The systems, measurement and statistics reviews, §5 only.
- `fill_check_b5.py` and `fill_check_b6.py`, the pinned-string lists only. Neither checker was run.
