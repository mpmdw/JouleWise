<!--
PAPER 1 — FULL DRAFT (first written 2026-10-27, before any block-5, block-6 or BYTES
result was released or seen by the author; provenance at e99bdff52).

How to read this file:
- The primary and replication results are printed (RL-52, RL-55, RL-147; Section 6). Remaining
  placeholders use {{FILL: <id> | <what it is>}}. The index lists their source artifacts and fields.
- Part 2 uses the full registered report (RUN_STATE item 710; docs/bytes/TIER-CALL.md).
- Outcome-dependent text uses labelled branches:
  **[BRANCH <id>.<n> — <condition>]** ... **[END BRANCH <id>]**. Apply the branch rule for each
  model, fit or boundary as specified, using the issued fields in fill_index.md (RL-201 §2). Never choose a branch by reading a number.
  Multiple H2 conditions may apply to different fits or boundaries (Section 7.5).
  Branch ids are stable keys from the 27 October numbering and are not section numbers (`OUTLINE-MAP-2026-11-11.md`).
- Synthetic worked examples are labelled "synthetic" and are not results.
- Historical contingency templates for tiers B-E are in variants/.
- This text changes no registered analysis. If wording here and a registration differ, the
  registration governs and this text is corrected.
-->

# What a Laptop's Power Counters Can Resolve: Pre-registered, Blinded Measurements of LLM Inference Energy on One Apple M3 Max Laptop
<!-- RL-246 §6 and §4.3 (g): the title; it read "What a Laptop's Power Counters Can Resolve: A Pre-registered, Blinded
Measurement of LLM Inference Energy on Apple Silicon". The final wording is Ed's (RL-8). -->

## Abstract

A laptop's built-in power sensors report an average about every tenth of a second, so the boundary between two phases of a language-model request falls inside a record. We ask what such sensors can attribute to a request, in two pre-registered, blinded studies on one Apple M3 Max laptop.

The first assigns processor-rail energy, as the `powermetrics` sampler reports it, to the *prefill* and *decode* phases of a request by each record's time overlap with the phase, for Qwen3-1.7B and Qwen3-8B at 4 bits. On M3 Max / MLX / powermetrics SoC rails, from one session per model, the four reported gross phase energies were 26.25 to 198.36 J per request, with intervals of ±1.6% to ±11%. The registered detection floors, below which a contrast is not reported as a direction, were 5.77 to 10.18 J (5% to 31% of the phase energy), each set by the clock-anchor timing bound (the largest change in a run's assigned energy when each phase edge and the whole record trace are moved within their recorded timing bounds) and not by run-to-run repeatability (repeatability-only floors: 0.591 to 0.945 J). Timing movement did not at least double every detection floor, so the registered statement that timing attribution dominates the detection floor is not made. In a registered descriptive cross-check, the rails held a median 0.36 to 0.38 of the energy a request added at the laptop's DC input plus the battery term; the adapter's AC-to-DC loss is not included. The decode and 2,048-token prefill contrasts, 8B minus 1.7B, were both *direction supported* in one session, at 146.63 J (decision interval [141.35, 151.91] J; 6 of 10 planned quads kept) and 101.81 J ([95.80, 107.82] J; 5 of 10), 14.4 and 11.5 times their floors. Both contrasts replicated under the registered definition: each of the three replication contrast sessions gave the primary session's outcome word and sign. Over the four sessions the between-session standard deviations of the two contrasts were 0.364 J and 0.165 J, 0.25% and 0.16% of their means. Phase attribution is reported without a measured instrument phase-accounting check.
<!-- RL-246 §2.1 (research lead, 2026-12-04), installed verbatim by the condensation writer (Appendix E.0). Its
Part 1 fragments are b5's six sites A1-A6 (RL-246 §1.4), which replace the former ABSTRACT_PART1 site; the
replication sentence is b6's pin, kept verbatim. Sources: Table 2 (energies, intervals), Table 3 and the paragraph
under it (floors, repeatability-only floors), Table S1 (the four medians of the two measured models), Table 5
(contrasts) and Table 6 (the contrasts' between-session summary, "computed and compared"); the four derived figures
are rows of Table S10. If a venue's limit forces the abstract down, whole sentences go, in this order, and no
result sentence is reworded: the last sentence (the agents), the cross-check sentence, the opening sentence
(RL-246 §2.0). -->

The second study, BYTES, compares three predictors of decode energy per forward pass across models: a byte count per pass calculated from the model files, the model's resident size in memory, and its decode time. One line per predictor was fitted on three dense models and committed before the energy of any of seven held-out models, three of them mixture-of-experts, from the registered sessions was unblinded; two earlier check sessions had measured the models without blinding (Section 8.3), and one held-out model's decode durations, and no energy, had been read from a registered session before the commitment. {{FILL: P1-ABS-PART2 | one sentence: the H1 verdict
words for the held-out models at the processor-rail and DC-input boundaries (P1-BY-H1-WORDS-*), the
active-or-resident answer (P1-BY-AR-*), and the primary energy-per-bandwidth coefficient with its interval
(P1-BY-H2-*), in the registered wording only}} At a single pack-wide divisor, a post hoc sensitivity, the answers were {{FILL: P1-BY-X5-AR-rails | the pack-wide answer at the rails, read from Table [P1-PACKWIDE]'s pack-wide column: `active`, `resident`, `mixed` or "no answer"}} at the rails and {{FILL: P1-BY-X5-AR-dc | the pack-wide answer at the DC input, read from Table [P1-PACKWIDE]'s pack-wide column: `active`, `resident`, `mixed` or "no answer"}} at the DC input (Section 7.5).
<!-- RL-246 §2.1, the Part 2 paragraph, verbatim; then X5-ABS, which prints in every outcome. The X5 slots are new
ids, filled by the lead from the output of `scripts/p1_explore.py x5-packwide`, not by scripts/bytes_fill.py. If the X5 tool
refuses, as its own first step allows, X5-ABS does not print here and the conclusion prints the refusal form.
Ed may strike X5-ABS from the abstract in every outcome, by his words in RUN_STATE, only while Table
[P1-PACKWIDE] is still unfilled on main (RL-246 §2.1). ⟨OOS-ABS⟩: RL-245's sentence (RLD:30410) follows X5-ABS
here when the out-of-sample test is in. The comments that stood in the abstract before the condensation follow,
verbatim. FACT H01: RL-5; R2P P3; LEAN-COVERAGE-AUDIT.md §§2-4; paper-audit C-11; RL-147 §8; RUN_STATE item 312.
FACT H02: RL-5 item 5; paper-audit §4.2. The three sentences after the first are the replacement of review
sol-review-pr1005r2-1204 R1, verbatim (lead, round 5 on PR #1005, 2026-12-04 14:30): BYTES compares predictions
and claims no bytes read. The commitment before held-out unblinding is the registered ordering (registration §11;
Section 7.5, Commitment record, P1-BY-COMMIT). -->
<!-- RL-201 §2.2: if the record gives no active-or-resident answer at a boundary, the
abstract says "no active-or-resident answer at ⟨boundary⟩". Do not substitute `mixed`
or summarize the available MoE words as an answer. RL-243 (3c04907f3), paper-bound decision 3: the
abstract may name fewer boundaries than the three answers only if it names them, as it does here (rails and
DC input; the rest answer is in Section 7.5 and the conclusion). RL-243, RL-239 amendment: where the abstract
quotes an `active` answer at a boundary whose record shows `bytes_below` on all three MoE models, it also
prints that boundary's conditional sentence ("At this boundary the bytes line also underpredicts all three MoE
models: …", branch 6.5.A1b), and otherwise does not. -->

The work was done by AI agents under human direction; we report the controls that constrained them and where those controls failed.

## 1. Introduction

### 1.1 The question

A language-model request has two phases: in *prefill* the model reads the prompt and computes the first output token, and in *decode* it writes each later token. The laptop's own sensors are already there and need no added hardware, and they are coarse: a power record that straddles the two phases reports one average for both, so any split of it is an allocation. In a mixture-of-experts model, a byte count per decode pass calculated from the model files is far below the model's resident size (Table 7), so the two make different predictions about energy. We ask how much gross processor-rail energy a registered overlap rule assigns to each phase and how far that moves with the phase edges, and, across ten models, which of three predictors decode energy per pass follows (Appendix F.1).
<!-- RL-246 §3, Section 1: the question in one paragraph. The two sentences that RL-246 §4.3 (a) cuts ("Most open
models that run on a laptop today are sparse"; "The laptop's own sensors are the cheapest way to see that energy")
do not return; the motivation keeps the ruling's two replacement sentences, verbatim. The rest of former Section 1.1
moved to Appendix F.1 byte for byte. -->

For the two phases of a request, the answer on this laptop has three parts and one caution. First, between sessions the result moved little. Over the primary session and three replication sessions the two model contrasts came to 146.63 to 147.38 J in decode and 101.67 to 102.05 J in prefill, a standard deviation of 0.25% and 0.16% of the mean, and each of the four phase energies had a between-session standard deviation under 0.2% of its mean (single-source in the replication block; Table 6). Second, the interval we report is much wider than that: ±1.6% to ±11% of a phase energy, because it carries recorded bounds on where a phase edge may lie within a power record and on drift, and those bounds are 19 to 29 times the statistical half-width (Tables 2 and S5). A difference between two models is reported as a direction only above a registered detection floor, which was 5% to 31% of the phase energy in the primary sessions. Each published floor was set by the clock-anchor timing bound and not by run-to-run repeatability; the repeatability-only floors were 0.591 to 0.945 J (Section 6.3). The 8B model's absolute detection floors (the form computed from repeated single runs) were 1.69 to 3.23 J lower in the replication sessions than in the primary session: in the accounting of Section 6.8, the enlargement of a floor that rests on fewer than ten kept runs and each session's own drift allowance make up 0.503 to 1.99 J of each drop, and the rest, 0.673 to 1.34 J, is a lower floor before those terms, which reflects the replication's larger kept counts and, in five of the six floors, smaller per-run timing bounds, in shares we did not separate; why those bounds were smaller was not traced (single-source). The registered condition for the stronger statement, that timing attribution dominates the detection floor, needed twelve ratios of at least 2; three were below 2, and we make neither that statement nor its opposite (Section 6.4). Third, the rails are the smaller part of what the laptop draws: in a registered descriptive cross-check they held 0.36 to 0.38 of the energy a request added at the DC input plus the battery term (Section 3.4). The caution is that the one comparison registered for the phases was an easy one. The 8B model's phase energy exceeded the 1.7B model's by 14.4 times the floor in decode and 11.5 times in prefill, so the registered rule was never exercised near its threshold, and no independent instrument checked the phase split (Section 9; Appendix C, Phase attribution).
(Derived from Tables 2, 3, 5, 6 and S5; Table S10.)
<!-- RL-246 §2.2, on the line above that one, verbatim except its 8B floor-drop sentence, which fill_check_b6.py fill_shows renders (REPEATS) and requires here and in Section 9 (2026-12-11 repairs). The derived figures (±1.6% to ±11%, 19 to 29 times, 5% to 31%,
0.25% and 0.16%, under 0.2%, 14.4 and 11.5) are rows of Table S10 (Appendix H); the quoted ranges are listed under
it with their sources. The preview repeats no b5 or b6 site verbatim (scaffold item P). The line after the preview,
in the same paragraph, is RL-246 §1.5 (b)'s first-use label, "(derived from Tables …; Table S10)" (RLD:30754): the
preview is the body's first use of those figures, and its fixed text cannot carry the label inside it (round 3 on
PR #1030, gate item 1). Tables 2 (±1.6% to ±11%), 3 and 2 (5% to 31%), 5 and 3 (14.4 and 11.5), 6 (0.25% and
0.16%; under 0.2%) and S5 (19 to 29 times), as the rows of Table S10 name them. -->

⟨R-N1⟩ ⟨R-P2⟩
<!-- RL-246 §2.2, the two markers, which are instructions and not fill sites. ⟨R-N1⟩: only if N1's record is on
main by the cutoff, one sentence taken from N1's registration §8 wording, with the label RL-243 item 11 requires
(RLD:29800), ending "(Section 6.9)"; otherwise nothing prints here and the absent form prints in Section 9 and,
the same sentences, in Table 14's pulse-to-inference cell (Appendix K; lead exception, round 4 on PR #1030).
⟨R-P2⟩: written after the fill by the seat that applies it, from the filled Section 7.5 and P1-BY-CONCLUSION: one
sentence that gives the registered answer at all three boundaries in the registered words, then the X5-CON
sentence of Section 11 and, when the out-of-sample test is in, OOS-ABS, both verbatim. Delete this paragraph's
markers when both are resolved. -->

### 1.2 Approach

Each phase energy is printed with an interval, a bound on what edge timing alone could move, and the threshold a difference must exceed to be reported (Section 4).

The registrations fixed the counting and exclusion rules, the estimators and the fixed sentences before the data they govern, and dated errata and changes to them are disclosed in Section 5.5. This manuscript's branch prose was first written before any result was released, after primary collection (tag `paper1/blind-draft-2026-10-27`). Everything changed since the primary release of 8 November 2026 was changed by writers who could know the primary block's result. Appendix E.0 lists each change with its date and says what its writer had read.
<!-- RL-246 §1.1: the pointing paragraph, verbatim; the sentence above it is RL-246 §3's replacement for the
four-bullet list. Under the amended standing rule of RL-47 A-1 every later change to this manuscript adds its
clause to Appendix E.0, not here. -->

### 1.3 Contributions

1. **A phase-attribution method with explicit limits** for interval-average software power records: an overlap
   rule, timing bounds derived from in-session GPU-pulse calibration and a fitted clock mapping, a detection
   floor with timing-widened corners, an attribution floor, a dominance ratio, a drift allowance from
   reference requests with a labelled scaled sensitivity line, and a whole-machine cross-check at the laptop's
   power input (Sections 3 and 4; Appendix D).
2. **A pre-registered, blinded measurement with a registered replication** and a second implementation of the core arithmetic: reported phase energies for two models, two
   primary model contrasts under a multiplicity correction and a claims ladder that caps what each result may
   say, and a replication in further sessions whose agreement word was defined before replication collection (Sections 5
   and 6). The replication's results are reported beside the primary block's (Section 6.8). <!-- FACT H04: paper-audit C-10/C-11; RL-5 item 5; RL-147 §8; RUN_STATE item 312. -->
3. **BYTES, a pre-registered comparison of three predictors of decode energy per forward pass** (a byte count per pass calculated from the model files, resident size, decode time), fitted on three dense models and compared with seven held-out models, three of them mixture-of-experts, with the lines committed before any held-out energy from the sessions its registration counts was unblinded (Section 7); two earlier check sessions, which sized and tested the collection and which it does not count, were not blinded (Section 8.3).

Sections 2 to 5: background, instrument, method and design; Sections 6 and 7: results; Section 8: how AI agents ran the work and where controls failed; Sections 9 to 11: limitations, outlook and conclusion.
<!-- RL-246 §3, Section 1: former contribution 4 (the account of research run by AI agents) becomes this roadmap's
clause on Section 8; contribution 3 is RL-246 §4.3 (c)'s text, verbatim. Contribution 2 carries RL-246 §4.3 (f)'s
"a second implementation of the core arithmetic" after its bold header, which b6 pins (fill_check_b6.py S8_NEW);
Section 1 named the second program nowhere else, and the preview (§2.2) does not name it. The roadmap was
shortened by eight words to keep Section 1 within its cap (round 4 on PR #1030, lead's item 1). -->

### 1.4 What this paper does not claim

All measurements come from one laptop, one operating-system build per session, one inference framework and
one sampler. The phase split rests on the sampler's own timing; no independent instrument checked where energy
falls within a record or at a phase edge (Appendix C, Phase attribution). The decode workload uses one fixed prompt, and the prefill workload
one prompt length. The whole-machine meter measures power entering the laptop after its adapter, not at the
wall. Section 9 lists these and the other limitations in full.

The paper attributes energy to two kinds of structure only: the phases of a request, and format-derived bytes per token across models. It attributes no energy to an individual token, layer or expert within a model; the per-token values of Table 2 are a phase energy divided by a token count. It does not test whether energy depends on which experts a token is routed to. Split (disaggregated) inference, which runs the two phases on different devices and first motivated the phase measurement, is outside this paper's scope; prior work reports whole-run or GPU-only energy for it [17] [9] [8], and SplitZip makes no energy claim [18].

<!-- RL-246 §4.3 (b) replaces the sentence "It reports no energy per token, per layer or per expert within a model,
and it does not test whether energy depends on which experts a token is routed to." with the ruling's two
sentences; RL-246 §3 merges former Section 2.5 into this paragraph as its last sentence, with its four citations,
in place of the sentence that pointed to Section 2.5. -->

## 2. Background and related work

**Where the boundary of a measurement sits.** A software energy counter can be checked only at a boundary that a reference instrument shares. Khan et al. and Jay et al. compare the Running Average Power Limit (RAPL) counters of Intel and AMD processors with a wall meter, and Jay et al. decline component-level claims that their reference cannot test [4] [5]; *The Illusion of Power Capping in LLM Decode* compares sampled-power integrals with an H200 board's own energy counter [13]. Agreement of whole-request totals with a reference does not by itself check how a trace divides those totals between phases. No reference instrument sits at this paper's first boundary, the processor rails. The wider one, the laptop's DC input, carries a descriptive cross-check and does not check the rails' gain (Sections 3.2 and 9).

**What interval-average counters can and cannot time.** Hähnel et al. show that a counter's update interval limits how short a code path can receive a defensible energy attribution, and they time the measured path against the counter's updates [19]; Dauner et al. show that update behaviour and the requested sampling frequency can change an energy reading [15]. Here no measurement divides a power record. The paper fixes an allocation rule for a record that straddles a phase edge and reports how far edge timing alone can move what that rule assigns (Section 4.4).

**Phase and component attribution in earlier work.** TokenPowerBench reports prefill and decode energy without the boundary events, alignment rule or validation needed to reconstruct a phase-attribution error budget [6]; Ruf and Detyniecki obtain decode energy as a difference between runs of different output lengths [12]; the H200 study measures the two phases in separate run designs [13]. Decode at small batch is commonly described as memory-bandwidth-bound [23] [24], a statement about time, not energy. ML.ENERGY and Intelligence per Watt map energy across deployed configurations [7] [14], and Benazir and Lin characterise inference on Apple silicon without measuring energy [10]. Against these works, this paper adds a registered gate under which a difference between two models' phase energies is reported as a direction only above a registered detection floor (Sections 4.5 and 4.8), and a test in which lines fitted on three dense models are committed before seven held-out models, three of them mixture-of-experts, are unblinded (Section 7).

**Registration, blinding and benchmark discipline.** JouleSort, SPECpower and MLPerf Power require fixed workloads, explicit measurement rules, synchronised clocks and accounting for invalid samples [3] [1] [2] [11]. We carry their reject-on-missing-evidence discipline to a consumer software counter: missing timing evidence refuses a phase claim. Repetition, warm-up and uncertainty are part of performance evaluation [20], harmless-looking experimental choices can bias it [21], and paired minimum-detectable-effect methods let observed variability raise, but not lower, a threshold fixed in advance [16]. Pre-registration separates confirmatory from exploratory results [25], and blind analysis protects against tuning toward an expected answer [22]. Both studies withheld the energies of their registered sessions until a recorded release (Section 5.6).
<!-- RL-246 §3, Section 2: four paragraphs, one per question, every citation kept; former Sections 2.1 to 2.5 are
cut (summaries of single papers beyond one clause each) and 2.5 is merged into Section 1.4. -->
<!-- CITATIONS FOR THE LEAD TO ADD (not in the References, so not cited): Alfarizy et al., arXiv:2606.21428, MoE
versus dense inference on consumer and edge hardware (a deployment baseline beside [7] [14], and prior work on MoE
inference on laptop-class hardware); Vellaisamy et al., arXiv:2608.28044, request versus token energy accounting
(bears on the per-token and per-pass denominators of Sections 4.3 and 7.2). Named in the 4 December 2026 systems
review, concern 5. The Sol review of PR #997 (2026-12-04, MED-4) confirmed that both identifiers resolve to the named
papers; titles, full author lists and years are for the lead to enter. -->

## 3. The instrument and its two boundaries

### 3.1 The machine, the sampler and the measurement boundary

All measurements use one Apple M3 Max laptop (model identifier Mac15,9, 128 GB of unified memory) on its 140 W
mains adapter, dedicated to this work, with displays asleep and no other user workload. Models run in Apple's
MLX framework on the GPU. The operating-system build is recorded with every session
({{FILL: P1-ID-OS | operating-system build(s) of the primary-block sessions and of each replication session, from the identity pins and per-session records}}).

The power sampler is macOS `powermetrics`, asked for one record every 100 ms. Each **power record** states the
average power of three on-chip rails, the CPU cores, the GPU and the neural engine (ANE), over the record's own
time span, its **support**. The sampler never samples faster than requested, and in practice records arrive
somewhat more slowly ({{FILL: P1-M-RECORD-WIDTH | median record width and its range in the pre-collection probe sessions, from the registration's instrument description}}). Within a record the power is known
only as that average.

The **measurement boundary** of Part 1 is therefore the *processor package rails*: CPU plus GPU plus ANE as the
sampler reports them; its label, printed with every table of rail energies and with each result, is
M3 Max / MLX / powermetrics SoC rails. It excludes memory chips, storage, fans, power conversion and the display. We never call
this quantity "wall power" or "system energy". A second, wider boundary, the **DC input**, is the USB-C input
plus net battery discharge: the power an independent meter measures at the adapter's USB-C output, before the
laptop's MagSafe cable, together with the battery's contribution. It is used as a cross-check in Part 1 and as a
primary boundary in Part 2 (Section 3.2).

### 3.2 The DC-input boundary: USB-C input and battery

An inline USB-C power meter between the 140 W adapter and the laptop's MagSafe cable reports bus voltage and current 50 times a second. It measures the **USB-C input**, also called the meter-only DC input and labelled "DC input at the USB-C port" where a value is the meter's alone; the adapter's AC-to-DC loss is not measured, so no quantity in this paper is wall energy. The **DC input** adds net battery discharge (the battery term), from the laptop's own battery readings, and the **rest** is the DC input minus the rails (memory, conversion losses inside the laptop, storage and fans), a difference of two measurements and not a reading of memory energy. In Part 1 the meter gives two descriptions that decide nothing: the cross-check of Section 3.4 and, for each phase, the whole-machine energy estimated from the meter's samples alone (Table 18); in Part 2 the DC input and the rest are primary boundaries. Table 16 (Appendix F.2) states each quantity's cadence, timing model and what is not characterised, among them the meter's clock mapping and gain.

### 3.3 The known-bytes stream test

Whether reading more distinct bytes is accompanied by more energy at the GPU rail, at the rails and for the rest was tested by a registered known-bytes stream test; where the reads were served was not observed. The test compares GPU dispatches of matched geometry that use rotating or repeated addresses, changes no registered number and ran before BYTES's stage-1 unblinding (Section 5.6; Appendix F.3 gives its rule and the rule's history). With matched 32 MiB dispatches, the registered contrast of rotating minus repeated addresses, in joules per gigabyte of logical bytes, was 0.0092 ± 0.0021 at the rails, 0.00879 ± 0.00010 on the GPU rail, 0.0389 ± 0.0072 at the DC input and 0.0296 ± 0.0084 for the rest. Under the test's reading rule the rails, the GPU rail and the rest were classed RESOLVED, each interval wholly above zero, and the DC-input contrast was classed valid (Appendix F.3). The dispatch is latency-bound, so its transfer to bandwidth-bound decode traffic is a stated limit of the test (Appendix F.3).
<!-- RL-246 §3, Section 3: the known-bytes test as the two sentences of RL-246 §4.3 (e) and its registered contrast.
The first sentence above is (e)'s replacement for Section 3.3's opening; the values are those of the admitted
slot text (P1-BY-KB), which moved to Appendix F.3 byte for byte with its source lines. -->

### 3.4 Whole-machine cross-check

For each analysed session and model of the primary block, Table S1 gives the rails' share ρ of the energy a request added above its idle baseline at the DC input plus the battery term. For the two measured models its median was 0.36 to 0.38. No member run fell outside the registered hard plausibility band, every within-model spread was at most 0.2 and is described, as registered, as "consistent", and no session was clean, so no central band was set (Appendix F.4).

The boundary of this
cross-check is the DC input at the laptop's USB-C port plus the battery term; the adapter's AC-to-DC loss is not
included (Appendix C, Whole-machine boundary). It is never a claim number and removed nothing.

## 4. Phase attribution with explicit limits

This section defines the quantities the results print. Figure 1b draws the method, Table 12 lists what each printed quantity decides and Table 13 the timing elements; Appendix F.5 to F.12 give the section in full and Appendix D the worked examples.

![Figure 1. (a) Phase split by overlap, and the energy moved when an edge moves; (b) the method chain from power records to the claim gate; (c) the timing terms that place the phase markers (schematic).](figures/fig_p1_phase_split.svg)

*Figure 1. Schematic, no measured data. (a) Five power records (grey); record 3 straddles an illustrative single
edge shared by prefill and decode (in the runs, prefill's end and decode's start are two separate stamps; panel c).
Each record's energy is shared between the phases in proportion to its time overlap with each. Moving that shared
edge by g reassigns a slice of one record's energy (hatched) from one phase to the other; because the edge is
shared, the sum of the two phases does not change. The fixed-edge enclosure of the decode energy (synthetic example in Appendix D.1) runs from the records
wholly inside it (4 and 5) to every record that overlaps it (3 to 5). Values and widths are illustrative and not
to scale. (b) The six steps of Sections 4.1 to 4.8, from power records to the claim gate, each with the section
that defines it and the table that prints its result. Steps 1 to 4 estimate and steps 5 and 6 decide; the
attribution floor and the dominance ratios are printed beside the results and decide no contrast. (c) One
session, its sampler records and the host's phase markers are shown on three aligned lanes. The pulse captures
and bracket allowance give b. The whole trace may shift within ±m. Each marker may shift independently within
±g, where g = b + s, a registered sensitivity range; s, the span of the bracketed wall-minus-monotonic offsets
over the stream, enters both m and g (Section 4.2, Table 13). The markers are the ones the reduction pairs:
prefill starts before the generation stream opens; prefill ends and decode starts at two stamps taken one after
the other when the stream first yields, each with its own range; decode ends after the stream is exhausted and the
end-of-sequence setting restored, not at the last token. The bracket observes commanded GPU pulses at the
session's two ends, not the measured requests between them.*

| Quantity (section) | Built from | Printed in | What it decides |
| --- | --- | --- | --- |
| Assigned phase energy of a run (4.1) | Power records shared by time overlap under the held-average reconstruction; gross; refused below three records | Not printed per run | Input to every row below |
| First-kind timing bound of a run (4.2) | Largest change of the run's assigned energy over marker moves within ±g and trace shifts within the clock bound | Table S5, as cell averages | Enters B; its largest value in a cell is the attribution floor |
| Reported cell: mean and interval (4.3) | At least five kept units per stratum; mean ± (h + B), with h statistical and B a recorded allowance | Table 2; components in Table S5 | An instrument result (L1); nothing else |
| Attribution floor X (4.4) | Largest first-kind timing bound over the cell's kept runs | Table 2 | Nothing; printed beside the cell and not added to its interval |
| Detection floor, floor gate and floor class (4.5) | Point floor of same-workload runs in a floor session, widened over timing corners, guarded, plus that session's drift allowance | Table 3; the class in Section 6.3 | A contrast not exceeding the larger floor gate of its two sides is not resolvable; the class decides nothing |
| Dominance ratios R and R_cm, and the branch (4.6) | Corner-widened over point floor, both unguarded (eight values); a shared-sign replay for the comparative form (four values) | Table 4 | The dominance branch only: branch A needs all twelve at least 2 |
| Drift screen and allowance (4.7) | Start, midpoint and end reference requests, against the session's reference corpus | Tables S6 and S7 | A failed screen excludes the session; the allowance enters B, D and the floor gate |
| Contrast, its intervals, Holm-adjusted p and leave-one-quad-out (4.8) | At least five kept contrast quads of one session | Table 5; Section 6.5 | The outcome word, by precedence; verdict influence bars L2 |
| Claim level and descriptive estimates (4.8) | Outcome word, direction, leave-one-quad-out and confirmatory status; ratio and per-token difference | Table 5; Appendix H.5 | How strong a sentence the contrast may support; the descriptive estimates decide nothing |
| Replication word and whole-machine lines (5.4, 3.4) | Same outcome word and sign in every counting replication session; rails over the USB-C or DC input | Sections 3.4 and 6.8; Table S1 | Nothing new: descriptions, not tests |
<!-- RL-246 §3, Section 4: #998's Table 12 condensed to ten rows of at most 25 words a cell; the full table, its
notation note and its source comment moved to Appendix F.5 byte for byte. The caption below is the full table's,
unchanged. -->

*Table 12. Decision table for Part 1: each printed quantity, what it is built from, where it is printed and what
it decides. The rows that decide act on a contrast through its outcome word or claim level, or on a whole
session through the drift screen; the attribution floor, the floor class, the descriptive estimates, the
replication word and the whole-machine lines decide nothing. Symbols follow Appendix A; R here is the dominance
ratio, not the resident size R of Section 7.*

### 4.1 A run and its phases (examples in Appendix D.1)

A **run** is one inference request in its own process: an idle baseline, an untimed warm-up, the **measured request** and clean-up, under one continuous sampler stream; the program stamps each phase's start and end markers on the host (Table 13). Each power record contributes its average power times the overlap of its support with the phase, and no idle power is subtracted: the energy is **gross**. This **held-average reconstruction** assumes power is constant within a record, so a phase energy is an allocation of measured record energy, not a measurement of how the hardware's energy divided at the edge. A phase needs at least three records with positive overlap (Appendix F.6).

*Figure 8. A measured trace, pending: the lead draws it once, from released records, with the tool merged for it. One run per model, chosen by position before any trace was drawn. The figure shows how the records and the phase edges lie; it is not evidence that the assignment is right. (Appendix C, Phase attribution.)*
<!-- RL-246 §7.5: placeholder left for the lead, who runs docs/paper/paper1/figures/build_trace_figure.py (PR
#1016) once, on one released run per model chosen by its fixed rule, after deciding under P1-AVAIL whether those
two runs' raw records are released with the paper; a figure whose data are not released is not printed. The lead
then places the image line above this caption and deletes the words "A measured trace, pending: … for it." from
it; the remaining sentences are the tool's CAPTION, verbatim. A draft build prints this caption as a pending
figure; a final build refuses it until the image is placed. -->

### 4.2 Where the edges are: calibration, clock mapping and the timing bound (rationale and examples in Appendix D.2)

Before the first run of each session and after the last, a calibration drives the GPU through commanded one-second pulses, and the fit of their edges in the records gives the session's operative timing bound b. A clock fit places the first record, and its **effective clock bound** m includes s, the span of the wall-minus-monotonic offsets over the stream. Each marker moves within ±g, g = b + s, a registered sensitivity range, and the whole trace within ±m; a run's **first-kind timing bound** is the largest change in its assigned energy over those moves, recorded as `E_clock_anchor_shift_bound_j` and also called its **clock-anchor timing bound**. The bracket observes pulses, not the measured requests, and the bound's transfer to inference edges was not tested (Section 9; Appendix F.7).

| Element | What it is in this study | Where it enters | Defined or printed |
| --- | --- | --- | --- |
| Record cadence and support | One record per 100 ms requested; each record covers its own elapsed duration, ending at its placed time, with no gaps between records | Phase energy by overlap | Sections 3.1 and 4.1 |
| Record integrity | A malformed or missing record frame refuses the capture or removes the run; elapsed-time tiling alone cannot reveal an omitted frame | The kept runs | Appendix F.7 |
| Record time stamps and clock map | Whole-second wall-clock labels; a fit places the first record's end, and the effective bound m covers that placement plus s | The whole trace shifts within ±m | Section 4.2 |
| Movement within a stream | s, the span of the bracketed wall-minus-monotonic offsets over the stream's clock readings | Both m and g = b + s | Section 4.2 |
| Commanded-pulse bracket | Fits of commanded GPU pulses before and after the session, combined with a bracket allowance into b; the acceptance can refuse the session | g = b + s | Section 4.2; Appendix D.2 |
| Phase markers | Host events: prefill starts before the stream opens; prefill ends and decode starts at the first yield, as two stamps; decode ends after the stream is exhausted | Each marker moves within ±g, a registered sensitivity range | Section 4.1 |
| Minimum record support | At least three records with positive overlap | Refuses the phase | Section 4.1 |
| Exclusions | A run that fails a registered check removes its whole unit, a repeat or a quad | The kept units of each cell | Section 4.3; Table 1 |
| Realized record widths and gaps, marker ranges and integrity counts | Not printed in this paper; per-cell timing bounds are in Table S5 | — | Not printed |

*Table 13. Timing elements of a run: where each enters the analysis and where it is defined or printed. The full
table, with code pointers, is in Appendix F.7.*
<!-- RL-246 §3, Section 4: #998's Table 13 condensed to nine rows of at most 25 words a cell. The full table moved
to Appendix F.7 byte for byte. Its caption, which names the commit of its code pointers, could not stay in the
main text (RL-246 §3 rule 3: hex digests leave the main text) and is kept verbatim in a comment beside the full
table; the caption above is new. -->

### 4.3 Reported phase energy and its interval (weights and example in Appendix D.3)

A **reported cell** is one energy per model and phase from one session: absolute repeats (single runs) and null quads, each quad four runs A, B, B, A of one model and workload, so that its sides differ only through the instrument and the machine. With at least five kept units in each stratum, the cell's mean m weights repeats and quads by fixed weights (here m is an energy in joules, not the clock bound of Section 4.2), h is a Student-t half-width, and B adds the average first-kind timing bound, a zero interpolation bound and half the drift allowance. The interval m ± (h + B) covers variation inside one session plus the recorded bounds; it does not cover variation between sessions or bias from which units were removed, and it is not a calibrated coverage statement (Appendix C, Single window; Appendix F.8).

### 4.4 The attribution floor

Every run of a session is reduced under the same operative timing bound, so the part of the uncertainty it carries does not shrink when runs are averaged. Beside each cell we therefore print its **attribution floor**, the largest first-kind bound over the cell's kept runs; it is not added to the interval, and it bounds how far the assigned energy moves, not the physical energy of the phase (Appendix C, Attribution floor; Appendix F.8.1).

### 4.5 The detection floor (enumeration, guard and example in Appendix D.4)

The **detection floor** of a model and phase is a registered, session-specific decision threshold, computed in that model's floor session from runs that do the same thing: the repeats (absolute form) and the null-quad differences (comparative form). The **point floor** is the larger of the largest observed deviation and a 95% prediction amount; the operative floor widens it over the corners of each value's timing box, with a small-sample guard below ten units. Adding the session's drift allowance gives each form's published floor, and the larger form is the cell's **floor gate**. Exceeding the larger floor gate of a contrast's two sides is necessary for a direction, not sufficient. A floor is *attribution-limited* when the clock-anchor timing bound sets it, and it states no probability of detecting a real difference (Appendix F.9).

### 4.6 The dominance ratio (threshold rationale and example in Appendix D.5)

For each model, phase and floor form, R is the corner-widened floor over the point floor, both unguarded; R ≥ 2 means that letting each value move within its timing box at least doubles the floor. The comparative form also gets R_cm, a replay in which each quad's shared-edge allowance takes one sign across all quads. **Branch A**, which alone licenses the sentence that timing attribution dominates the detection floor, needs all twelve ratios at least 2; otherwise **branch B** names each ratio that failed (Appendix F.10).

### 4.7 Drift: reference requests and the drift screen (bound formula, rationale and example in Appendix D.6)

Each session runs a fixed reference workload: a corpus and a triplet at the start, a midpoint reference and an end triplet. The **drift screen** passes when the end and start triplet means differ by at most a registered bound; a session that fails, or whose screen is undefined, cannot count. The **drift allowance** is the larger of the bound and the spread of the three reference means, and each run carries half of it into its cell's B (Appendix F.11).

### 4.8 Model contrasts, outcome words and the claims ladder (descriptive estimates in Appendix D.7)

A **contrast** compares the two models in contrast quads ordered 1.7B, 8B, 8B, 1.7B; each kept quad gives a difference d_k, 8B side minus 1.7B side, and at least five of ten quads must be kept. The **metrology interval** is d̄ ± t\* × se, and the **decision interval** widens it by D, the recorded timing and drift bounds common to every run. The two contrasts form one Holm-corrected family, and the outcome is the first registered word that applies: *not estimable*, *not resolvable* (among other cases, |d̄| at or below the floor gate), *unresolved*, or *direction supported*. Claim level L2 needs *direction supported* in the registered direction, no verdict influence when each quad is left out in turn, and confirmatory status; otherwise the contrast is reported at L1 (Appendix F.12).

## 5. Registered design, blinding, release and recomputation

### 5.1 Models, workloads and stack

Part 1 uses Qwen3-1.7B and Qwen3-8B, both quantized to 4 bits and published as MLX checkpoints; model files, tokenizer, runtime packages, sampler and output policy are pinned by hash for every run (Appendix G.1). The **decode workload** is one fixed 42-token prompt, with greedy generation forced to exactly 512 output tokens; its decode phase is reported. The **prefill workload** is one fixed prompt of exactly 2,048 tokens, the shortest probed length at which every probe run of the smaller model overlapped at least five sampler records; its prefill phase is reported.

The four **target cells** are decode and 2,048-token prefill for each model. The results support no statement
about other prompts, other prompt lengths, other models, other machines or another measurement boundary.

### 5.2 Packs and the shape of a session

A **pack** is a frozen, hash-pinned plan for one measurement session. The 1.7B and 8B floor packs measure each model's reported cells and detection floors, and the contrast pack measures the two contrasts. A **session** is one unattended collection of a whole pack with no other workload; a live AI agent process is a hazard. Its shape is fixed: opening calibration, reference corpus and start triplet, the decode half, a midpoint reference, the prefill half, end triplet and closing calibration. Floor-pack halves hold repeats and then null quads, and contrast-pack halves hold contrast quads in the fixed order 1.7B, 8B, 8B, 1.7B (Figure 2; Appendix G.2).

### 5.3 The primary block

A **block** is a registered set of sessions. The primary block collected one analysed session of each pack, from files sealed before the first session armed. A session armed only after direct measurements showed none of the registered physical hazards; only such a hazard refuses collection or removes data, and every other condition is a **flag** with one registered effect. Battery assist and three load-correlated removal codes each get a labelled line beside the result. An attempt that a hazard stopped or a session-level rule excluded is listed and never analysed (Appendix G.3).

### 5.4 The replication block

A registered replication, nine further sessions on later days, was collected and analysed blind and released after the primary block. It was designed and registered before any primary-block number was seen: the same packs, session shape and estimators, applied to each counting session separately, three counting sessions per pack in rotating rounds, and floors paired by rule. Its one new estimator is a **between-session summary**, each session's value with their mean and sample standard deviation, on which no claim rests. A contrast is **replicated** when every counting replication session gives the primary session's outcome word and sign of d̄; this definition was fixed before replication collection and describes agreement, not a new test (Figure 3; Appendix G.4).
<!-- RL-246 §1.4: the first sentence is b6's pinned replication sentence, moved here verbatim from the abstract. -->

### 5.5 Pre-registration and changes after registration

Each registration fixed, before its first session, which data count, the estimators, the fixed sentences for the outcomes and the sizing. Errors found later were handled as prospective errata, registered deviations or disclosed repairs, each dated with its reason; the primary block's history holds two seals, three prospective errata, blind rulings with their addenda, four analysis versions and its deviation log, and the replication and BYTES add their own entries. BYTES also settled rules that can bear on a number before and during its collection. Two check sessions on 21 and 23 October 2026 measured its models without blinding, so their energies were seen as measured; after the first of them, and before its registration was sealed on 25 October (made binding by a dated commit after an independent review), it settled further rules that can move a printed result, among them a battery term in its DC-input energy (Appendix J.3 lists them). During collection it moved its last permitted session start and shortened the thermal window of its second pass (Section 8.3 and Table E2). After collection, two kinds of change could bear on a number: the repairs made after collection and before release, which restore the registered arithmetic (the primary block's r3 and r4, the replication's r2 and the BYTES comparison program's; Appendices H.7 and I.5), and the primary block's reason-mapping correction, ruled after a permitted structural read of floor-resolution status and reason words. Appendix G.5 gives the list, and Table E2 dates each entry.

### 5.6 Blinding and release

<!-- RL-230 §3.3 and RL-244 §B.4 shell for this section: the end of this section lists every read of the second
configuration's looks that began, with its date and one of "in this paper", "read, not in this release" or "read
failed" (RL-244, RLD:30079); with no read begun it lists nothing. RL-244 §E's sentences 1 and 2 print at the end in
every state (sentence 2 staged as a marker until the lead's step 4 check), and sentence 3 only once a read has
begun. Text and selection: OUTLOOK-INCLUSION-SHELLS.md §1 and §4. -->

From each block's first session until its release, no person or AI agent was to read a measured energy, power, phase duration, floor, ratio, contrast, outcome word or calibration value; during collection only structure was released, and the analysis programs ran over the real archives in a blind dry run whose numerical outputs stayed in custody. Three recorded departures are disclosed: status and reason words read before the primary release under a structural ruling; one held-out BYTES model's decode durations, read on 27 and 28 October 2026 before the commitment, with no energy or power field read; and a search on 3 December 2026 that printed fit-set attribution floors from the committed stage-1 files, with no held-out number read. For BYTES the rule covers its registered sessions, the twelve sessions of 25 to 30 October 2026 from which its results are computed; two check sessions before its registration was sealed measured its models without blinding, and their energies were read (Section 8.3). The primary block was released on 8 November 2026, the replication on 13 November 2026, and BYTES in two stages, stage 1 committing its predictions on 12 November and stage 2 releasing its results on 3 December 2026 (Appendix G.6; Appendix E).

### 5.7 A second implementation of the core arithmetic (registered name: independent recomputation)

The second implementation is independent in its code only. It shares with the registered analysis the run selection, the clock anchors, the calibration fits, the flags, the membership of the clean reference set and the drift decision, so agreement between the two is a check of arithmetic and not of those inputs. For the primary block it recomputes the core arithmetic from the raw power records, against bars fixed blind before release. For the replication block a different program prints the numbers and a second side compares them over its own keys; the floor packs' cell and floor estimators have one producer there and print as *single-source* (Appendix G.7).
<!-- RL-246 §4.3 (f): the heading and the paragraph's first two sentences are the ruling's text; the base heading
was "5.7 Independent recomputation". The registered name stays inside registered labels and pinned sites. -->

The bars, the counts and the agreement are given per family for the primary block in Table S8 and per class for the replication block in Table S9 (Section 6.7), with the quantities not covered and their separate reader checks.

## 6. Results I: phase allocation, operational floors and model contrasts

<!-- Primary-block values below were filled on 2026-11-11 (RL-24 seat 12) from
docs/analysis/b5/rederivation.tsv at 0b8763f0a, the RL-43 print authority, and in a second fill the same day
(RL-52, RL-55) from the extended ledger at 766f8d4bb, with every Block 5 value rounded once from its row by
RL-52's print-precision rule; docs/paper/paper1/fill_check_b5.py checks each one. Tables S1 to S8 are the
registered disclosure tables. Replication results and agreement are reported in Sections 6.8 and 6.7
(RL-147 §§8–10). The replication registration's §9.5 supplementary disclosures are a follow-up (RL-147 §10).
Fill remaining slots only from the issued artifacts named in fill_index.md, after the block's release. -->

In the primary block the four phase energies carried intervals of ±1.6% to ±11% of the energy, and the detection floors were 5% to 31% of the phase energy (derived from Tables 2 and 3; Table S10). The intervals carry recorded bounds on edge timing and drift, 19 to 29 times the statistical half-width (derived from Table S5; Table S10). Between sessions the result moved far less: the two contrasts' between-session standard deviations were 0.25% and 0.16% of their means, and the four phase energies' under 0.2%, single-source (derived from Table 6; Table S10). Appendix H gives the rest of this section in full (Appendix C, Phase attribution).

Every phase energy in this section rests on sampler timing; phase attribution was not checked by an independent
measuring instrument (Section 9). Every registered estimate (phase energies, floors, ratios and contrasts) in this
section is conditional on sessions that passed the registered physical-hazard checks at arm and kept at least five of ten
units per stratum after the registered exclusions; the kept units of each cell are printed beside it (Appendix C: Phase attribution, Conditionality). <!-- RL-237 item 3. -->

### 6.1 What was collected

The primary block collected one analysed session of each pack, after one attempt of the 1.7B floor pack, six of the 8B floor pack and one of the contrast pack under the second seal; every attempt not analysed is listed with its registered cause, and Table 1 gives each cell's kept and removed units (Appendix H.1). The registered exclusion rules removed 9 of the 20 planned contrast quads, keeping 6 of 10 for decode and 5 of 10 for 2,048-token prefill, so the prefill contrast rests on the registered minimum of 5 quads. The members that triggered removal were not balanced: 8 of the 11 were on the 8B side, and all 4 decode removals were triggered by an 8B member. That an 8B request, which runs longer, is more often overlapped by background work is an exploratory reading derived after release, not established. Every registered hazard probe passed at arm, and no kept run was battery-assisted.

### 6.2 Reported phase energies

| Model | Phase | Mean energy (J) | Interval (J) | Per token (J/token) | Attribution floor (J) |
|---|---|---|---|---|---|
| Qwen3-1.7B | decode | 51.21 | [48.92, 53.49] | 0.1000 | 2.13 |
| Qwen3-1.7B | prefill (2,048) | 26.25 | [23.32, 29.19] | 0.01282 | 2.73 |
| Qwen3-8B | decode | 198.36 | [195.23, 201.49] | 0.3874 | 2.86 |
| Qwen3-8B | prefill (2,048) | 128.28 | [125.19, 131.38] | 0.06264 | 2.85 |

*Table 2. Reported gross phase energy per request, M3 Max / MLX / powermetrics SoC rails (CPU + GPU + ANE as reported by
`powermetrics`), primary block, one session per model; the kept units of each cell are in Table 1. Each value is the gross energy assigned to the runtime-stamped phase under the registered reconstruction, on the counter's reported scale (Section 4.1). Interval = m ± (h + B) (Section 4.3). Means are rounded to nearest, interval ends outward and floors up, so a printed interval can be one last digit wider at each end than the printed terms give. The attribution-floor column is the X of the attribution-floor sentence (Appendix C,
Attribution floor), which applies to each row; the floor is printed beside the cell and is not added to the
interval. Decode per-token values divide by the 512 runtime-observed output tokens, 511 of them generated in the
decode phase. The two models were measured in separate sessions in a fixed order, and the 42-token prefill of the
decode workload is not reported (Appendix C: Separate windows, Short prefill). Phase attribution is reported
without a measured instrument phase-accounting check.*

Table S5 gives each interval's components, and Appendix H.2 the two labelled lines beside each cell; neither replaces the cell. Table 18, at the end of Part 1's results, sets each phase's whole-machine energy beside these energies.

### 6.3 Detection floors

| Model | Phase | Absolute floor (J) | Comparative floor (J) | Floor gate (J) | Drift allowance included (J) | n (abs / cmp) |
|---|---|---|---|---|---|---|
| Qwen3-1.7B | decode | 5.77 | 2.97 | 5.77 | 0.973 | 10 / 8 |
| Qwen3-1.7B | prefill (2,048) | 8.22 | 3.41 | 8.22 | 0.973 | 9 / 8 |
| Qwen3-8B | decode | 10.18 | 3.80 | 10.18 | 1.17 | 7 / 7 |
| Qwen3-8B | prefill (2,048) | 8.84 | 4.39 | 8.84 | 1.17 | 9 / 6 |

*Table 3. Detection floors, primary block, M3 Max / MLX / powermetrics SoC rails (Section 4.5). Each absolute and comparative value includes its small-sample guard where n < 10, followed by the floor session's whole gross drift allowance; the floor-gate column is the larger of those drift-widened values (Section 4.5). The allowance is each floor session's own drift allowance from its reference requests (Section 4.7, Table S6), and the guarded value of each form is the tabulated value less that allowance. A floor is a property of this machine, stack, boundary and session; it does not rank hardware or validate absolute scale. Floors are rounded up. Phase attribution is reported without a measured instrument phase-accounting check.*

All four published floors of Table 3, which are the floor gates of the two contrasts' sides (Section 4.5), are attribution-limited: each one's issued floor class is `attribution_limited`, with floor source `E_clock_anchor_shift_bound_j`, the clock-anchor timing bound. Their repeatability-only floors are the point floors that Table 4 gives as denominators, before the small-sample guard and the drift allowance. For the absolute forms, which set all four published floors, these are 0.591, 0.945, 0.827 and 0.771 J; with the guard they lie between 0.59 and 1.01 J.
<!-- FACT H14: RL-5 item 1; l9-rulings/RULING.md J5(b),(e); detection_floor.py:1818-1838. -->

In plain terms: the clock-anchor timing bound, not run-to-run repeatability, sets each of the four published floors, and each is several times its repeatability-only value. "Attribution-limited" here is the name of a floor class (Section 4.5) and describes how these four numbers were formed. It is not the registered dominance statement, which Section 6.4 tests separately and does not make.
<!-- Interpretive text (research lead, 2026-11-12), not a registered sentence. Authority: analysis plan §6;
RL-4(viii); docs/analysis/b5/RESULTS.md "not licensed" list (the D-078 floor class must not be written as the
D-165 subtitle). No ledger value is added. -->

### 6.4 Does timing movement at least double every floor?

Table 4 (Appendix H.4) gives the twelve dominance ratios, each with its numerator, denominator and n.

<!-- BRANCH 5.4.B selected (seat 12, 2026-11-11). From the table: comparative R_cm in ledger rows 276-278
are below the threshold of row 275, so at least one of the twelve ratios is below 2. From the registered
rule (analysis plan §6): branch A needs every one of the eight R and every required R_cm at least 2; a
failed required R_cm sends the block to branch B whatever the eight R are. RL-2 and RL-4 (viii) agree.
Branch 5.4.A is deleted. Second fill (2026-11-11): the eight R (rows 540-593, all at least 2) and the five-decimal
R_cm of row 1846 (RL-55) confirm it: three of the four R_cm fail, every R passes. -->

Timing movement did not at least double every detection floor. All eight independent-corner ratios R are at least 2. Three of the four shared-sign replays are not: R_cm = 1.7046 for 1.7B decode (1.34 ÷ 0.785 J, n = 8), R_cm = 1.99975 for 1.7B prefill (1.62854 ÷ 0.81437 J, n = 8) and R_cm = 1.7616 for 8B decode (1.71 ÷ 0.972 J, n = 7). The registered condition for stating that timing attribution dominates the detection floor is therefore not met, and no contingent subtitle is printed. Where a ratio is at least 2, it is reported as that component's diagnostic only. This is a different question from the floor class of Section 6.3: the class says which term sets each published floor, and the dominance branch requires every one of the twelve ratios to reach 2.

Sections 6.3 and 6.4 do not conflict. The four published floors are set by the clock-anchor timing bound, and a reader should use them as printed. The registered statement that timing attribution dominates the detection floor needed all twelve ratios to reach 2 and is not made; its opposite is not made either. The outcome does not rest on the near-threshold value: the 1.7B prefill replay falls just short of 2, and the 1.7B decode and 8B decode replays are short of it by a wider margin. Each ratio is a point diagnostic with no interval, so a value just below the threshold is reported as below it and is not read as a near-pass.
<!-- Interpretive text (research lead, 2026-11-12), not a registered sentence. Authority: analysis plan §6
(branch B reports each failed component with null framing; R >= 2, equality passes); RL-4(viii). No ledger
value is added. -->

<!-- BRANCH 5.4.R not selected (second fill, 2026-11-11): from the table, all twelve ratio statuses (ledger rows 807-862) are complete; from the registered rule (analysis plan §6, "A zero denominator refuses"), all twelve denominators (rows 805-860) are positive and every input is present. No ratio was refused. The branch and P1-B5-DOM-REFUSED are deleted. -->

### 6.5 The two model contrasts

| Contrast (8B − 1.7B) | Quads kept of planned | d̄ (J) | Metrology interval (J) | Decision interval (J) | Floor gate (J) | Holm-adjusted p | Outcome | Claim level |
|---|---|---|---|---|---|---|---|---|
| decode | 6 of 10 | 146.63 | [146.44, 146.82] | [141.35, 151.91] | 10.18 | 1.2 × 10⁻¹⁵ | direction supported | L2 |
| prefill (2,048) | 5 of 10 | 101.81 | [101.44, 102.18] | [95.80, 107.82] | 8.84 | 1.7 × 10⁻¹¹ | direction supported | L2 |

*Table 5. Primary contrasts, Qwen3-8B minus Qwen3-1.7B gross phase energy per request, M3 Max / MLX / powermetrics SoC rails,
one Holm family of two at α = 0.05. Each is a difference of gross energies assigned to runtime-stamped phases under
the registered reconstruction, on the counter's reported scale (Section 4.1). Quads ran in the fixed, unrandomized
order 1.7B, 8B, 8B, 1.7B. The p-values use the registered Student-t model, under which the quad differences are
independent draws once linear drift has cancelled. Additive linear drift cancels within a quad when the two sides
have the same mean observation time. Curvature, position effects and carryover can persist (Section 4.8). The floor gate comes from the
floor packs' sessions, collected separately; its transfer to the contrast session rests on the registered
assumption, quoted in Section 9, that the shared-edge treatment calibrated on floor quads applies unchanged at the
same quad timescale. Both contrasts reach level L2 under the registered gate; the claim level is the gate's
recorded output. The gate's eligibility inputs (selection, the absence of top-ups, replacement validity,
transport and current checks) are collection-time records; we did not re-derive them. Interval ends are rounded outward. Phase attribution is reported without a measured instrument phase-accounting check.*
<!-- Round 4 (review of PR #998 round 2, R4): the sentences from "Quads ran" to "(Section 4.8)." follow the
review's replacement, except that the model sentence keeps the registered condition from the analysis plan
(analysis_plan_block5.md:379, "The inference rests on the model that the quad differences are independent draws
once linear drift has cancelled."), so the caption states what the p-values assume and the next sentence states
when the cancellation holds. The pointer to the drift table is removed (RL-243 decision 4); the drift analysis is
in the exploratory block at the end of Part 1's results. -->

<!-- BRANCH 5.5.1 selected for both contrasts (seat 12, 2026-11-11). From the table: decode rows 530
(direction_supported), 531 (positive) and 532 (L2); prefill rows 533, 534 and 535. From the registered rule
(analysis plan §7.2) applied to the numeric rows: see fill_check_b5.py. Branches 5.5.2 to 5.5.5 are deleted.
The template asked that each contrast select its branch independently and that the paragraph be written once
per contrast, substituting its phase; that is done below. -->

On M3 Max / MLX / powermetrics SoC rails, the 8B model's decode phase used more gross processor-rail energy per request than the 1.7B model's, by 146.63 J (decision interval [141.35, 151.91] J, whose statistical part is the within-session 95% interval [146.44, 146.82] J). The estimate exceeds the floor gate of 10.18 J, both intervals exclude zero, Holm's correction rejects, and leaving out any one quad changes none of these. This is a comparative (L2) result under the registered claim gate, for this one prompt, this prompt length and this machine, from one session in which 6 of 10 planned quads were kept. Phase attribution is reported without a measured instrument phase-accounting check.

On M3 Max / MLX / powermetrics SoC rails, the 8B model's 2,048-token prefill phase used more gross processor-rail energy per request than the 1.7B model's, by 101.81 J (decision interval [95.80, 107.82] J, whose statistical part is the within-session 95% interval [101.44, 102.18] J). The estimate exceeds the floor gate of 8.84 J, both intervals exclude zero, Holm's correction rejects, and leaving out any one quad changes none of these. This is a comparative (L2) result under the registered claim gate, for this one prompt, this prompt length and this machine, from one session in which 5 of 10 planned quads were kept, the registered minimum of 5. Phase attribution is reported without a measured instrument phase-accounting check.
<!-- FACT H15: R2P P11; DEVIATION-LOG.md:252-278 (D5b); decision_log.md D-178/D-189;
analysis_engine/claims.py:333-382. These are code glosses, not selected outcomes. -->

<!-- RL-66: the reason-code table for unselected branches 5.5.4 and 5.5.5, with its lead-in, is cut; the outcome
words stay defined in Section 4.8. -->

| Regime | Contrast | Estimate (J) | Interval where one is printed (J) | Units kept | Registered word | Label |
|---|---|---|---|---|---|---|
| (a) Registered primary analysis | decode | 146.63 | metrology [146.44, 146.82]; decision [141.35, 151.91] | 6 of 10 quads | direction supported | registered result, as in Table 5 |
| (a) Registered primary analysis | prefill (2,048) | 101.81 | metrology [101.44, 102.18]; decision [95.80, 107.82] | 5 of 10 quads | direction supported | registered result, as in Table 5 |
| (b) Primary session, load-correlated exclusions not applied | decode | 146.80 | metrology [146.43, 147.17] | 8 quads, 2 restored | — | refused by the registered pipeline; second implementation only; not compared |
| (b) Primary session, load-correlated exclusions not applied | prefill (2,048) | 101.66 | metrology [101.22, 102.09] | 8 quads, 3 restored | — | refused by the registered pipeline; second implementation only; not compared |
| (c) Replication, first contrast session | decode | 147.38 | metrology [147.23, 147.54]; decision [141.79, 152.98] | 10 quads | direction supported | computed and compared |
| (c) Replication, first contrast session | prefill (2,048) | 101.67 | metrology [101.42, 101.91]; decision [95.52, 107.81] | 8 quads | direction supported | computed and compared |
| (c) Replication, second contrast session | decode | 147.37 | metrology [147.08, 147.65]; decision [143.10, 151.64] | 10 quads | direction supported | computed and compared |
| (c) Replication, second contrast session | prefill (2,048) | 102.05 | metrology [101.81, 102.30]; decision [97.01, 107.10] | 9 quads | direction supported | computed and compared |
| (c) Replication, third contrast session | decode | 147.31 | metrology [147.12, 147.51]; decision [142.90, 151.73] | 10 quads | direction supported | computed and compared |
| (c) Replication, third contrast session | prefill (2,048) | 101.77 | metrology [101.57, 101.97]; decision [96.77, 106.77] | 10 quads | direction supported | computed and compared |
| (d) Registered outside-processor rule, first replication contrast session | decode | 147.46 | [144.08, 150.83] | 2 quads | — | labelled line; not independently recomputed |
| (d) Registered outside-processor rule, first replication contrast session | prefill (2,048) | 101.68 | [101.00, 102.36] | 4 quads | — | labelled line; not independently recomputed |
| (d) Registered outside-processor rule, second replication contrast session | decode | 147.39 | [147.01, 147.78] | 3 quads | — | labelled line; not independently recomputed |
| (d) Registered outside-processor rule, second replication contrast session | prefill (2,048) | 102.09 | [100.15, 104.03] | 2 quads | — | labelled line; not independently recomputed |
| (d) Registered outside-processor rule, third replication contrast session | decode | 146.95 | [145.60, 148.30] | 2 quads | — | labelled line; not independently recomputed |
| (d) Registered outside-processor rule, third replication contrast session | prefill (2,048) | not computed | — | 0 quads | — | labelled line; not independently recomputed |
<!-- Table 19 sources, row by row (RL-246 §7.1: every value copied from where this paper prints it; nothing
computed). Line numbers are of docs/paper/paper1/paper1.md at the condensation base acc7498e4.
(a) Registered primary analysis, decode: Source: Table 5, decode row (paper1.md line 1435 at acc7498e4; now Section 6.5). b5 site "Table 19, (a) decode".
(a) Registered primary analysis, prefill (2,048): Source: Table 5, prefill row (paper1.md line 1436 at acc7498e4; now Section 6.5). b5 site "Table 19, (a) prefill".
(b) Primary session, load-correlated exclusions not applied, decode: Source: the load-correlated line of the Section 6.5 descriptive paragraph (paper1.md line 1477 at acc7498e4; now Appendix H.5). b5 site "Table 19, (b) decode".
(b) Primary session, load-correlated exclusions not applied, prefill (2,048): Source: as the row above (paper1.md line 1477 at acc7498e4). b5 site "Table 19, (b) prefill".
(c) Replication, first contrast session, decode: Source: Table 6, GAMMA panel, d̄ decode, r1-gamma (paper1.md line 1684 at acc7498e4); kept quads Table 6a r1-gamma (line 1701); word: the replication word paragraph (line 1737). Now Appendix H.8 and Section 6.8.
(c) Replication, first contrast session, prefill (2,048): Source: Table 6, d̄ prefill, r1-gamma (line 1685); Table 6a (line 1701); word (line 1739).
(c) Replication, second contrast session, decode: Source: Table 6, d̄ decode, r2-gamma (line 1684); Table 6a (line 1702); word (line 1737).
(c) Replication, second contrast session, prefill (2,048): Source: Table 6, d̄ prefill, r2-gamma (line 1685); Table 6a (line 1702); word (line 1739).
(c) Replication, third contrast session, decode: Source: Table 6, d̄ decode, r3-gamma (line 1684); Table 6a (line 1703); word (line 1737).
(c) Replication, third contrast session, prefill (2,048): Source: Table 6, d̄ prefill, r3-gamma (line 1685); Table 6a (line 1703); word (line 1739).
(d) Registered outside-processor rule, first replication contrast session, decode: Source: the replication's "Contention rule as registered" labelled line, r1-gamma decode (paper1.md line 1776 at acc7498e4; now Appendix H.8).
(d) Registered outside-processor rule, first replication contrast session, prefill (2,048): Source: line 1776, r1-gamma 2,048-token prefill.
(d) Registered outside-processor rule, second replication contrast session, decode: Source: line 1776, r2-gamma decode.
(d) Registered outside-processor rule, second replication contrast session, prefill (2,048): Source: line 1776, r2-gamma 2,048-token prefill.
(d) Registered outside-processor rule, third replication contrast session, decode: Source: line 1776, r3-gamma decode.
(d) Registered outside-processor rule, third replication contrast session, prefill (2,048): Source: line 1776, r3-gamma 2,048-token prefill: "not computed (below registered minimum; n = 0)".
The sentence under the table: its "within 0.1 J" is the tolerance RL-246 §7.1 fixes in that sentence (RLD:30969), not a
computed value; Appendix H.11 says so in print (round 3 on PR #1030, gate item 2). -->

*Table 19. The two contrasts, Qwen3-8B minus Qwen3-1.7B gross phase energy per request, M3 Max / MLX / powermetrics SoC rails, under four exclusion regimes, one session per row; every value is copied from where this paper prints it. (a) The registered primary analysis (Table 5). (b) The primary session with the load-correlated exclusions not applied: the registered pipeline refused this line, and the second implementation's value may stand only beside that refusal statement and rows (a); it is uncompared and carries no word. (c) The three counting replication contrast sessions under the replication's rules (Tables 6 and 6a). (d) The registered outside-processor rule applied to the replication sessions, as in that labelled line of Appendix H.8; no registered word exists under it. (Appendix C, Phase attribution.)*
<!-- RL-246 §7.1, built from printed values only; nothing was computed. Each row cites its source line at the
condensation base (acc7498e4, docs/paper/paper1/paper1.md) in the comment under the table. Rows (a) and (b) are b5 sites
rendered from the ledger rows that render Table 5 and the load-correlated line; rows (c) and (d) are checked by the
gate against the b6-rendered text they are copied from. -->

Under the registered outside-processor rule the replication contrasts keep 0 to 4 of the 5 quads required, so no registered word exists under it. The five estimates it leaves, over 2 to 4 quads, are 146.95 to 147.46 J for decode and 101.68 and 102.09 J for prefill, each inside, or within 0.1 J of, the range of the four registered estimates (146.63 to 147.38 J and 101.67 to 102.05 J). They are descriptions, not registered results. (Appendix C, Phase attribution.)

The leave-one-quad-out check, the decision intervals against the floor, the registered descriptive estimates and the labelled lines beside them are in Appendix H.5.

The exploratory analyses at the end of Part 1 report the enclosure of assigned phase energies and the sensitivity
of the contrast decisions to drift.
<!-- RL-243 decision 4: "A registered section may point to the block in one sentence with no number." This is
that sentence, the review's text (review of PR #998 round 2, R1); it is the only pointer to the block from a
registered results section. -->

### 6.6 Consistency checks beside the claims

Within the primary block, the 8B decode cell measured in the contrast session differs from the same model's floor-session cell by −0.422 J, more than their within-session intervals cover, and the other three cells agree; each session's drift screen passed on both energy families (Appendix H.6; Appendix C, Phase attribution). The monitors' processor time during collection is disclosed there and was not subtracted.

### 6.7 Agreement of the two implementations

For the primary block, the second implementation agreed with the registered pipeline on every compared row of 24 comparator families, one of which compared no rows (Table S8; Section 5.7). For the replication block every one of 3,296 compared rows agreed, and 945 rows printed by the first program only were not compared (Table S9). Three repairs changed printed output before release, two in the primary block and one in the replication (Section 5.5; Appendix H.7).

### 6.8 Replication

Table 20 sets the primary session's phase energies and contrasts beside each counting replication session's; Table 6 (Appendix H.8) gives every quantity with its label, and Table 6a the kept units, flags and floor pairings.

| Quantity | Primary session | Replication, first session | Replication, second session | Replication, third session | Between-session summary (4 sessions): mean, standard deviation | Label |
|---|---|---|---|---|---|---|
| Qwen3-1.7B decode (J) | 51.21 [48.92, 53.49] | 51.31 [48.90, 53.72] | 51.26 [48.95, 53.57] | 51.15 [49.07, 53.24] | 51.23, 0.0673 | single-source |
| Qwen3-1.7B prefill (2,048) (J) | 26.25 [23.32, 29.19] | 26.19 [23.19, 29.20] | 26.27 [23.28, 29.27] | 26.25 [23.48, 29.01] | 26.24, 0.0342 | single-source |
| Qwen3-8B decode (J) | 198.36 [195.23, 201.49] | 199.05 [196.19, 201.92] | 199.03 [196.26, 201.80] | 199.09 [196.45, 201.72] | 198.88, 0.349 | single-source |
| Qwen3-8B prefill (2,048) (J) | 128.28 [125.19, 131.38] | 128.65 [125.87, 131.42] | 128.65 [126.02, 131.28] | 128.64 [125.99, 131.29] | 128.55, 0.181 | single-source |
| d̄, decode (J) | 146.63 [146.44, 146.82]; decision [141.35, 151.91]; 6 of 10 quads | 147.38 [147.23, 147.54]; decision [141.79, 152.98]; 10 of 10 quads | 147.37 [147.08, 147.65]; decision [143.10, 151.64]; 10 of 10 quads | 147.31 [147.12, 147.51]; decision [142.90, 151.73]; 10 of 10 quads | 147.17, 0.364 | computed and compared |
| d̄, prefill (2,048) (J) | 101.81 [101.44, 102.18]; decision [95.80, 107.82]; 5 of 10 quads | 101.67 [101.42, 101.91]; decision [95.52, 107.81]; 8 of 10 quads | 102.05 [101.81, 102.30]; decision [97.01, 107.10]; 9 of 10 quads | 101.77 [101.57, 101.97]; decision [96.77, 106.77]; 10 of 10 quads | 101.83, 0.165 | computed and compared |
<!-- RL-246 §3, Section 6.8: Table 20 copies, and computes nothing. Primary session: Tables 2 and 5 (paper1.md lines
1333-1336 and 1435-1436 at acc7498e4). Replication sessions, summaries and labels: Table 6's ALPHA, BETA and GAMMA
panels (lines 1630, 1631, 1657, 1658, 1684, 1685); quads kept: Tables 5 and 6a (lines 1701-1703). The replication
sessions are, in Table 6's column order, r1-, r3- and r4-alpha for Qwen3-1.7B, r1-, r2- and r3-beta for Qwen3-8B and
r1-, r2- and r3-gamma for the contrasts. No whole-machine row (RL-246 §3). -->

*Table 20. The four phase energies and the two contrasts of the primary block, Qwen3-8B minus Qwen3-1.7B for d̄, beside each pack's three counting replication sessions in Table 6's order, M3 Max / MLX / powermetrics SoC rails. Intervals: a phase energy's interval as in Table 2; for d̄ the metrology interval, the decision interval and the quads kept of those planned, as in Table 5. Values are those of Tables 2, 5 and 6. The phase energies have one producer in the replication block and are labelled single-source; the contrasts and the summary of each were computed and compared. Values round to nearest, interval ends outward, standard deviations up. (Appendix C, Phase attribution.)*

**The replication word.** For each contrast:

<!-- BRANCH 5.7.1 selected for both contrasts (fill seat, 2026-11-13), from the released dry run at r2 (fill_check_b6.py): block.replication.<phase>.word is "replicated" and short is false for decode and prefill-p2048; each of the 3 counting GAMMA sessions gave direction_supported and positive, as the primary block did. From the registered rule (registration §11.2): every counting session has the primary block's outcome word and sign of d̄. Branches 5.7.2 to 5.7.4 are deleted. The template asks for the branch once per contrast; it is written once per contrast below. -->

The decode contrast **replicated**: every one of the 3 counting replication sessions gave the same outcome word as the primary block, *direction supported*, and the same sign of d̄. "Replicated" describes agreement of outcome words and signs across sessions; it is not a new test and carries no new interval. Any claim level is still that reached in each session separately.

The 2,048-token prefill contrast **replicated**: every one of the 3 counting replication sessions gave the same outcome word as the primary block, *direction supported*, and the same sign of d̄. "Replicated" describes agreement of outcome words and signs across sessions; it is not a new test and carries no new interval. Any claim level is still that reached in each session separately.

The replication words were "replicated" for decode and
"replicated" for 2,048-token prefill. Including sessions that did not count (n = 0): every attempt counted, so no session is added and the flagged-inclusive words are the registered ones, "replicated" for decode and "replicated" for 2,048-token prefill; they do not enter the registered word.

**What the replication shows.** *Between sessions.* In 7 of the 12 cross-session comparisons the contrast session and its paired floor session differ by more than their statistical half-widths. All six comparisons for the 8B model do, and in each the contrast session reads lower, by 0.352 to 0.549 J (primary block: −0.422 J for decode, which differed, and −0.261 J for prefill, which agreed); one of the six for the 1.7B model does (+0.372 J). The sign is the same in every 8B comparison of both blocks. Pack, position in the round and session are confounded in these comparisons, so we report the consistent sign and do not attribute it; we did not test a cause. The 8B differences are 0.2% to 0.4% of the phase energy and the 1.7B one 1.4%; all are far inside every decision interval, and the two separately collected cells are not differenced into any claim.

*Floors.* The replication's 8B absolute floors (6.95 to 7.79 J for decode, 6.75 to 7.14 J for prefill) are 1.69 to 3.23 J below the primary block's (10.18 and 8.83 J in Table 6, where floors round to nearest). Each is the operative floor before the guard (Table 6, absolute corner rows), plus what the small-sample guard adds, plus its floor session's own drift allowance. The guard added 1.65 J to the primary decode floor (7 kept repeats) and 0.439 J to the prefill floor (9), but only 0.365 J to one replication floor (r2-beta decode, 9 kept) and nothing to the others (10 kept, Table 6a); the drift allowance was 1.16 J in the primary block (Table 3 rounds it up to 1.17) and 0.825 to 1.10 J in replication. Charging each session's guard at that session's own operative floor, these two terms of the registered rule make up 0.503 to 1.99 J of each drop; this is one accounting, not a unique attribution, since charging the change of guard at the other session's operative floor gives other ranges. The rest, 0.673 to 1.34 J, is the fall of the operative floor before the guard. The repeatability-only floors (each operative floor divided by its ratio R) moved by only −0.0214 to +0.134 J (replication minus primary), so nearly all of the fall is in the widening over the runs' timing boxes: R was 6.2614 to 7.9129 in replication, against 8.9029 and 9.3794. Two mechanisms in the records act on that widening. First, it is larger when fewer runs are kept, because the multiplier t × √(1 + 1/n) of the 95% prediction amount (t the two-sided 95% Student-t value, n the number of kept runs) grows as n falls (Appendix F.9), and every replication floor rests on more kept runs than the primary one of its phase. Second, the runs' timing bounds were smaller in five of the six replication floors. Over the repeats a floor rests on, the mean bound was 0.200 to 0.459 J lower in five floors and not lower in the sixth (r1-beta decode). The attribution floor, the largest bound over all of a cell's kept runs, the null quads' runs included, was 0.227 to 0.367 J lower in every cell (Table 6). We did not separate the shares of the two, and we did not trace why the per-run bounds were smaller. One candidate is the blocks' different calibration acceptance (the pre-registered screen that refuses a session whose opening calibration capture exceeds a limit or whose two captures differ by more than an allowed drift, and whose constants enter each block's operative timing bound; Appendix F.7), which the registration sizes at up to 3.713 ms of timing bound, 0.175 J of floor at the energy per millisecond of a 1.7B prefill; it gives no sizing for an 8B floor. Because the two blocks' floors were formed under different calibration acceptances, the between-session summary is also printed for the replication sessions alone, as registered before the release (Table 6 caption).
(Appendix C, Phase attribution.)
<!-- RL-246 §1.2 label for the replication paragraph that §4.3 (j) edited (round 3 on PR #1030, gate item 1). It
follows the whole b6-rendered text P1-B6-SHOWS, which runs from "**What the replication shows.**" through the end of
the *Floors.* paragraph (fill_check_b6.py fill_shows), so that text still occurs once, unchanged. 2026-12-11: the *Floors.* sentences after the first were rewritten with their template in fill_shows (code-only; the lead runs b6); fix round 1 the same day named the guard-charging convention, the two mechanisms in the operative fall and what the registration's 0.175 J sizes (docs/registrations/block6_replication_DRAFT.md:391-392: 3.713 ms at 0.047 J per ms on a 1.7B prefill), and gave the registered reason for the Block-6-only summary (S17 decision 8d, docs/registrations/block6_s17_entries_DRAFT_2026-11-10.md:572-577 and finding 3 at :590-593, written 2026-11-10, before the 2026-11-13 release). Fix round 2 the same day (Fable delta check): smaller timing bounds are said of five of the six floors, from the mean over each floor's own repeats of floors|Qwen3-8B-4bit/<phase>/absolute|widths_j (Block 5 output) and sessions|<sid>|floors|Qwen3-8B-4bit/<phase>/absolute|widths_j (restricted.json); the attribution floor is described as the cell-wide largest bound. Attribution-floor fall: block|side_by_side|BETA|reported/qwen3-8b/<phase>/attribution_floor_j|session_deltas|<sid>; primary repeatability-only floors: RC.dominance.ratios[Qwen3-8B-4bit/<phase>/absolute].denominator_j. Sources: restricted.json keys recorded in docs/analysis/b6/fill_keys_b6.tsv (block|side_by_side|BETA|floor/qwen3-8b/<phase>/{absolute,comparative}/{floor_j,operative_j}, dominance/qwen3-8b/<phase>/absolute/R, sessions|<sid>|quantities|reported/qwen3-8b/<phase>/{n_r,n_b}); each replication drift allowance (0.825 to 1.10 J, not printed elsewhere) is floor_j less g(n) x operative_j, equal in both forms; primary n and allowance: RC.dominance.ratios[...].n and RC.floors[...].allowance_j (docs/analysis/b5/rederivation.tsv rows 289, 292, 575, 591). Decomposition table: docs/run_reports/2026-12-11-paper1-full-report-repairs.md. -->

In every replication pairing the dominance branch was B, and which components failed changed from session to session (Appendix H.8).

### Exploratory analyses (added in response to review)

We specified the enclosure, drift and phase-descriptive analyses after review. We report each whatever it shows, including refusals.
<!-- RL-243 decision 4 (pinned rulings 3c04907f3,
docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md:29913): "Exploratory analyses have one labelled
home in each part. X1 and X2 move out of §6.2 and §6.5 into a block at the end of Part 1's results, under the
same heading Part 2's block uses. A registered section may point to the block in one sentence with no number." Heading and lead-in: the lead's decision of 2026-12-04 13:40 and the review of PR #998
round 2, R1. Part 2's block (PR #1005) is to use the same heading. Both tables are placeholders, not FILL markers:
like Table [P1-FAMILY-TABLE] (RL-237), each is replaced by the table itself once the lead has run the tool on
released data; fill_index.md is regenerated with build_fill_index.py. Which replication sessions, if any, the
enclosure table extends to is the lead's decision under RL-243; this text scopes it to Table 2. Merge of main `1bbeca13d` (PR #1005) into PR #998: Section 6.9 and this
block are PR #998's; the Section 7 heading and Section 7.1 opening are PR #1005's, unchanged. -->

Table 18 sets each primary cell's phase energy beside the whole-machine energy of the same phase at the DC input from the meter alone, as Table 6 prints it; its four phase-descriptive columns are pending.

| Model | Phase | Table 2 energy (J) | Whole-machine energy at the DC input, meter only (J) | Rails' share | Mean phase duration (s) | Mean rail power (W) | Decode throughput (tokens/s) | Idle-subtracted rail energy (J) |
|---|---|---|---|---|---|---|---|---|
| Qwen3-1.7B | decode | 51.21 | 149.65 | 0.34 | pending | pending | pending | pending |
| Qwen3-1.7B | prefill (2,048) | 26.25 | 57.85 | 0.45 | pending | pending | — | pending |
| Qwen3-8B | decode | 198.36 | 589.25 | 0.34 | pending | pending | pending | pending |
| Qwen3-8B | prefill (2,048) | 128.28 | 285.62 | 0.45 | pending | pending | — | pending |
<!-- RL-246 §7.3 (built here; printed values only). Table 2 energy: Table 2 (paper1.md lines 1333-1336 at acc7498e4).
Whole-machine energy: Table 6's Primary column, "Whole-machine energy per phase" rows (lines 1650, 1651, 1677, 1678),
the released B5 program's meter-only gross phase value: scripts/b6_r3_table.py and
scripts/independent_recompute_b6.py:1025-1029 take it from disclosures.whole_machine.windows[pack].cells[cid].mean_j,
which scripts/independent_recompute_b5.py add_machine builds through machine_member ("Phases: 03:26 amendment, gross
meter only"; sampled_gross, no baseline, no battery) and phase_machine_mean; the replication's line uses the same
pinned add_machine (RL-246 §8 item 8 confirmed in code, so "from the meter alone" is said). Rails' share: Table 2
energy ÷ that value, rows of Table S10. RL-246 §7.2: the four pending columns are computed by the lead with
`scripts/p1_explore.py phase-descriptives` (PR #1016) on released records, once; they need new ledger rows and b5
sites, and the lead adds them after the run. If they are not in by the cutoff, delete those four columns and the
caption's last sentence before "(Appendix C" and the lead-in's last sentence; the table then prints with the two
DC-input columns and the Table 2 energies alone. -->

*Table 18. Phase descriptives of the four primary cells. The Table 2 energy is the registered mean, M3 Max / MLX / powermetrics SoC rails. The whole-machine energy is Table 6's Primary value for the same phase: DC input at the USB-C port; the adapter's AC-to-DC loss is not included; single implementation; not independently recomputed. These are gross energies from the meter alone, with no battery term and no idle subtraction. The edge-shift sensitivity of the whole-machine values was 6.79 to 12.18 J per cell (Table 6's caption). The rails' share is the Table 2 energy divided by the whole-machine energy (derived from Tables 2 and 6; Table S10); it is not the ρ of Table S1, which is idle-subtracted, over the whole request and includes the battery term. The four pending columns: post hoc, descriptive, specified after review; second implementation only; not registered; durations and the quantities computed from them are single-source and support no claim word. (Appendix C, Phase attribution.)*

The enclosure of the assigned energies and the drift sensitivity of the contrast decisions are reported in Appendix H.10 (Tables [P1-ENCLOSURE] and [P1-DRIFT]).

## 7. Results II, BYTES: what predicts decode energy per token?

### 7.1 The question

The three predictors are format-derived bytes per decode pass (b), resident weight storage (R) and measured decode time per pass (τ). The format-derived count includes the stored weights selected by the architecture's per-token rule, quantization scales and offsets, and the estimated KV cache. The resident-size predictor uses the stored weight size of the full model. The registered comparison checks whether each committed line predicts each held-out model's decode energy per forward pass within the registered uncertainty.
The registration, first drafted before any BYTES energy existed (Section 8.3 gives what was settled after its models were first measured), states its question as: *"Does decode energy per token
follow the format-derived bytes the model reads per token, the resident model size, or decode time?"* Part 2
answers it in that predictive sense only.
<!-- The first four sentences are review sol-review-pr1005r2-1204 R1's §7.1 replacement, verbatim (lead, round 5 on
PR #1005, 2026-12-04 14:30); the registered question follows as an attributed quotation, as R1 allows. -->
<!-- FACT PREREG-DRAFT: first draft `d1223517f:docs/registrations/bytes_pack_v1.md:18` (the question; committed
2026-10-20 08:18:46 PDT), unchanged at `6731d5249:…:20` and `8a5496581:…:20`; pushed as
`docs/2026-10-20-bytes-registration` (`bcd70a273:docs/process_traces/2026-10-20-magistrate-6cff3515/RECORD.md:27-28`).
"First drafted" replaces "written": the sealed text postdates the check sessions of 21 and 23 October 2026
(Section 8.3; lead's ruling of 2026-12-11 on the prereg audits). -->

Appendix I.1 gives the question in full.
<!-- Lead, round 2 on PR #1030 (2026-12-05 02:40): Section 7 was over its cap, so its paragraphs that are not registered text moved whole to Appendix I, each to the head of the subsection that holds its full text: the question (7.1) and the dense-versus-MoE sentence (7.1) to I.1; the boundaries (7.2), the base Models paragraph (base lines 1962-1968, back to its base position) and the run-design paragraph (7.2) to I.2; "How the results are read" (7.5) to I.5. -->

### 7.2 Design

Appendix I.2 gives the three boundaries, the models and how each was measured.

| Role | Model | Experts used per token (k of E) | b (GB) | R (GB) |
|---|---|---|---|---|
| fit | Qwen3-1.7B, 4-bit | dense | 1.232 | 0.968 |
| fit | Qwen3-4B, 4-bit | dense | 2.603 | 2.263 |
| fit | Qwen3-8B, 4-bit | dense | 4.597 | 4.608 |
| held out, dense | Qwen3-14B, 4-bit | dense | 8.248 | 8.308 |
| held out, dense | Qwen3-32B, 4-bit | dense | 18.596 | 18.430 |
| held out, dense | Llama-3.3-70B-Instruct†, 4-bit | dense | 39.852 | 39.688 |
| held out, dense | Qwen3-8B, 8-bit | dense | 8.381 | 8.703 |
| held out, MoE | Qwen3-30B-A3B, 4-bit | 8 of 128 | 1.938 | 17.175 |
| held out, MoE | Qwen3-Next-80B-A3B-Instruct, 4-bit | 10 of 512, plus shared experts | 2.166 | 44.844 |
| held out, MoE | Qwen3.5-122B-A10B, 4-bit | 8 of 256, plus shared experts | 5.281 | 68.691 |

*Table 7. BYTES roster. b = W + KV, the format-derived bytes per decode pass (weights used per pass, including
one embedding row, the whole output layer, k/E of the routed expert weights and any shared experts, plus the KV
cache averaged over the positions after prefill and after the last decode pass); R = all loaded weight storage.
Both are counted, not estimated, from the model files and recorded in a manifest frozen before the first session
(its SHA-256 is printed in Appendix I.2); 1 GB = 10⁹ bytes. Layers of recurrent or state-space type
have a constant-size state. The roster spans a 32-fold range of b and a 71-fold range of R.
† Per-request decode durations of this model's pass-1 session were read and published before the stage-1
commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the registered
families.*
<!-- RL-246 §3 rule 3 (hex digests leave the main text): this caption is the pre-condensation caption with the
manifest's SHA-256 replaced by a pointer; the digest and the caption as it was, verbatim, are in Appendix I.2. -->
<!-- P1-BY-MANIFEST: `8a5496581:docs/registrations/bytes_pack_v1.md:91`, §4. -->

![Figure 4. BYTES design: fit set, frozen rival lines, held-out predictions, two-stage unblinding (schematic).](figures/fig_p1_bytes_design.svg)

*Figure 4. Schematic, no measured data. Left: three fit-set models give three points per hypothesis. A line in b,
a line in R and a line in τ are fitted to the respective points and committed. Right: each held-out model's measured
interval is compared with each line's prediction interval; the word is the single hypothesis whose prediction
interval overlaps, or "unresolved" (two or more) or "neither" (none). In the explanatory text that follows,
this interval, the range of the predictions of eight fits through the fit points' interval endpoints, is
called the line's fit-cell endpoint envelope (registered term: prediction interval). Bottom: the stages of
unblinding.*
<!-- RL-239 item 3 (f331fa3a5): the envelope is named once, at first use; later explanatory text says
"envelope", and registered sentences keep "prediction interval". -->

### 7.3 Analysis

The cell estimate is Part 1's (Section 4.3), with bound terms for each boundary and a systematic bound B. In H1, an ordinary least-squares line per predictor is fitted to the three fit-set points; its envelope at a held-out model is the range of the eight fits through the corners of the fit points' intervals, and a hypothesis is consistent for a model when its envelope overlaps the model's measured interval. The envelope carries the fit points' uncertainty only, and three points leave each line one residual degree of freedom. H2 fits mean decode power against effective bandwidth over every model with a point; it is an association, not a prediction. Appendix I.3 gives the analysis, Table 15, the blinding stages and the evidence for their order.

**Multiplicity.** The registration (§10) states: “The pack's family of inferences is the H1 consistency checks plus the H2 intervals printed as primary, protected **familywise** (the chance of any false statement in the family at most 0.05) by **Bonferroni** (each of the k statements at level 0.05 / k) within the pack, as DIFFICULTY does (R5).”
The same section fixes the divisors per boundary: 21 checks for H1, and 9, 9 and 11 primary intervals for H2 at the rails, the DC input and the rest. The frozen analysis code applies exactly these, H2's within each selection and basis. Each boundary's H1 checks and each boundary's H2 intervals are therefore a separate family at 0.05. On the primary selection and gross basis there are six, and the union bound across them is 0.30, not the 0.05 that the registered sentence states. This paper claims no pack-wide familywise guarantee across H1, H2 and boundaries; Table 15 lists each family's unit, divisor and refusal behaviour. A single pack-wide divisor would widen every interval, so words, answers and intervals could differ under it; Table [P1-PACKWIDE] gives them at that divisor as a post hoc sensitivity.
The systematic term B is never widened.
<!-- RL-237 item 2 (ddcece181), as amended by RL-243 (3c04907f3); docs/bytes/DEVIATION-LOG.md; registration §10 and frozen estimator at 8a5496581, joulewise/bytes_analysis.py:300–315,398–404,1294–1298,1524–1529,1578–1587. -->

### 7.4 Extension models

Both registered extension models were dropped: one had no loadable compatible build, and the other was dropped under the registered rule that extension sessions are dropped first (Appendix I.4).

### 7.5 Results

<!-- Full registered report (RUN_STATE item 710; docs/bytes/TIER-CALL.md). Fill only from the released stage-2 records of the registered analysis (RL-201 §4.5 accession).
Select the H1 word branch per model and boundary, and the active-or-resident branch per boundary (RL-201 §2).
Extension results removed under RL-5 item 5 (H16). -->

Energies per pass carry the registered label "512 decode forward passes, one of which yields no returned
token". E, m, h and B are in J; e is in J per decode forward pass; τ in s per decode forward pass; P̄ in W;
BW and R/τ in GB/s; b and R in GB; ε and ρ in J/GB. Primary values are gross, from the primary selection;
idle-subtracted and flagged-inclusive lines are labelled and decide nothing. Figures 6 and 7 and
Supplementary Figures S1 and S2 draw primary values from Tables 8 to 10.

{{FILL: P1-BY-H1-TABLE | Table 9: per held-out model and boundary: word, measured interval for e, prediction interval for each of b, R, τ, consistency, ln(e_measured/e_predicted) for each; per-pass words as description}}

*Table 9. H1 words for the seven held-out models, by boundary (primary selection, gross basis). The
**pass mean** line carries the registered word; each **pass** line gives that pass's word, from lines fitted
to that pass's fit-set points, as description. Columns: the word, or for a model without a point `missing`
and the reason; the measured interval for e; and for each hypothesis (b, R, τ) its envelope,
whether that envelope overlaps the measured one (consistent: yes or no) and ln(e_measured/e_predicted).
Below the word rows, one row per boundary (rails, DC input and rest) gives the active-or-resident answer, or
the reason there is none. At a boundary whose record gives "H1 requires complete fit cells", no model has a
word and there is no answer (branch 6.5.F1).
Intervals are in J per decode forward pass to 6 decimals; log ratios to 4 decimals, printed whatever the
word and undefined when either energy is not positive. A positive log ratio means that the line predicts less
energy than was measured; the direction of a miss is read from the interval endpoints. Consistency
is overlap at the registered uncertainty (Section 7.3): a prediction
check on a model the line was not fitted to, not a goodness-of-fit test. Dense held-out models test
linearity over the format-derived bytes range; their small rival splits do not identify the hypothesis.
† Per-request decode durations of this model's pass-1 session were read and published before the stage-1
commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the registered
families.*

**[BRANCH 6.5.T9 — any row of Table 9 carries `missing`]** *Note to Table 9.* `missing`: no H1 word; the
reason column says whether the model's rows were withheld-missing or its passes refused. **[END BRANCH 6.5.T9]**
<!-- Table 9 (RL-201 §3.4): Llama-3.3-70B† in every row that names it; the caption's last sentence is
RL-201 §3.4's, verbatim. The note's sentence after "`missing`:" is RL-92's, verbatim; keep branch 6.5.T9
whenever any row carries `missing` and delete it with W6a–W6c when the BY-LABEL-1 clause prints (RL-201 §2.3).
Rendering from PR #994: replace the marker with the renderer's header row and rows and drop its "## Table 9"
heading, caption and note lines, which this caption and branch replace. -->

![Figure 6. Held-out energy at the processor rails.](figures/bytes-h1.pdf)

*Figure 6. H1 at the processor rails: each held-out model's measured energy per decode forward pass against
the envelopes of the three committed lines, with its word, and the active-or-resident answer (Table 9).
Table 9 gives the DC input, and Supplementary Figure S1 draws the rest. The dense held-out
models include Llama-3.3-70B† (deviation BY-BLIND-1; Section 8.3).*
<!-- Figure pipeline (PR #1000, merged): scripts/bytes_figures.py writes bytes-h1.pdf (rails) and its DC
companion bytes-h1-dc.pdf, which the build places as Figure 6b; both with .caption.md sidecars that the build
appends to the authored caption (docs/paper/build/paper_pdf.py, include_bytes_captions). The sidecars carry
the marker key, the arrows, the fit-range label, the MoE counts and the words' meanings, so this caption does
not repeat them. Draft builds tolerate the missing asset; a final build needs figures/bytes-h1.pdf and, for
6b, figures/bytes-h1-dc.pdf. The rest panel and the log ratios are Supplementary Figures S1 and S2 (lead,
round 3, 2026-12-04 10:10 PST; review of PR #1005, finding 3). The pipeline labels models by roster id and
prints no †; the authored caption carries it. When figures/bytes-h1-dc.pdf is placed, the build renames this figure 6a and inserts 6b below it: restore the three pointers that now name only Figure 6 (Section 7.5's "Figures 6 and 7", this caption's "Table 9 gives the DC input", and Appendix I.5's "Figure 6 draws") (cold pass of PR #1058, flag 3). -->

The words at the processor rails were {{FILL: P1-BY-H1-WORDS-rails | list of held-out model: word, rails}}, at the
DC input {{FILL: P1-BY-H1-WORDS-dc | list, DC input}} and for the rest {{FILL: P1-BY-H1-WORDS-rest | list, rest}}.
Over the six held-out models other than Llama-3.3-70B†, the words were {{FILL: P1-BY-H1-OTHER6-rails |
count of each H1 word over the other six, then the same count over all seven in parentheses, from the H1
words list keys}} at the rails, {{FILL: P1-BY-H1-OTHER6-dc | count of each H1 word over the other six,
then the same count over all seven in parentheses, from the H1 words list keys}} at the DC input and
{{FILL: P1-BY-H1-OTHER6-rest | count of each H1 word over the other six, then the same count over all
seven in parentheses, from the H1 words list keys}} for the rest. This is a second reading of the words
printed above: no interval is recomputed, the registered family size stays 21 checks per boundary, and
the active-or-resident answer, which is defined over the three MoE models, does not involve
Llama-3.3-70B.

<!-- RL-201 §§2.1, 2.3, 3.4. In every H1 words list, mark Llama-3.3-70B† and
render each model covered by W6 as "⟨model⟩: no word". When any W6 branch is kept, append:
The registered family size, 21 checks per boundary, is unchanged.

On the first commitment, if no held-out model has pass status `no_pass` on any of the three
boundaries, append this clause at the end of the H1 words paragraph:
Every held-out model had at least one computed pass at every boundary, so the labelling rule of deviation
BY-LABEL-1 applied to no real model.
Delete W6a–W6c, the Table 9 note and A4 in this case, and keep BY-LABEL-1 with date and blind
status in P1-DEV-LIST. Otherwise omit the clause and use W6 and A4 where they apply.
The clause concerns pass status only. It says nothing about the frozen fit lines: branch 6.5.F1 is kept or
deleted per boundary from the record's H1 status and reason alone (`H1 requires complete fit cells`), whether
or not the clause prints (review of PR #1005, finding 5; lead, round 3). -->

The registered comparison is read on the three MoE models: their words, one model at a time, and the active-or-resident answer below. It is a comparison of predictions, not a test of mechanism. Dense held-out
models test linearity over the format-derived bytes range; their small rival splits do not identify the
hypothesis.
<!-- RL-243, RL-239 amendment, item 4 (3c04907f3): the first two sentences replace "The three MoE models decide
between the hypotheses: their words, read one model at a time, and the active-or-resident answer below are
the test.", verbatim. -->

**Literal readings.** Beside each registered word and answer the paper states what was observed, in the
terms of the envelopes:

- `bytes`, `resident` or `time`: of the three envelopes, only that line's overlapped the model's measured
  interval;
- `unresolved`: two or three envelopes overlapped it;
- `neither`: all three envelopes were disjoint from it; whether each envelope lay above or below the measured
  interval, read from the interval endpoints in Table 9, gives the direction of each miss;
- `active`: on all three MoE models the resident-size envelope lay wholly above the measured interval at
  this boundary;
- `resident`: on all three MoE models the bytes envelope lay wholly below the measured interval at this
  boundary;
- `mixed`: neither of those patterns held on all three MoE models.

Beside `active` or `resident` the paper also prints, for each MoE model, which of the bytes and time
envelopes overlapped and the sign of each miss; for any answer, each model's result under all three lines is
in Table 9's consistency columns and interval endpoints. The resident pattern is checked first, so `active`
can be printed while the bytes line misses all three MoE models. A model without a point, or at a boundary
without complete fit cells, has no word and no literal reading.

For each held-out model and boundary, the word is interpreted by exactly one of the following:

**[BRANCH 6.5.W1 — word `bytes`]** Only the line in bytes read per pass predicts this model's decode energy per
pass within the registered uncertainty; the lines in resident size and in decode time do not. The word is a predictive comparison of three frozen lines fitted on three dense models. A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), so the word does not identify which physical traffic sets the energy. **[END BRANCH 6.5.W1]**

**[BRANCH 6.5.W2 — word `resident`]** Only the line in resident size predicts this model's energy per pass; the
bytes and time lines do not. The word is a predictive comparison of three frozen lines fitted on three dense models. A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), so the word does not identify which physical traffic sets the energy. **[END BRANCH 6.5.W2]**

**[BRANCH 6.5.W3 — word `time`]** Only the line in decode time predicts this model's energy per pass. The word is a predictive comparison of three frozen lines fitted on three dense models. A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), so the word does not identify which physical traffic sets the energy. **[END BRANCH 6.5.W3]**

**[BRANCH 6.5.W4 — word `unresolved`]** Two or more lines predict this model within the registered uncertainty,
so the test cannot tell them apart for this model. For a dense model this is the expected result: dense held-out
models test linearity over the format-derived bytes range; their small rival splits do not identify the
hypothesis. **[END BRANCH 6.5.W4]**

**[BRANCH 6.5.W5 — word `neither`]** No registered line predicts this model's energy per pass within the registered uncertainty. The log ratios ({{FILL: P1-BY-LOGR | for this model and boundary, ln(measured/predicted) under each line}}) give the size and direction of each miss. A log ratio is
undefined, and printed as such, when either energy is not positive; the direction of that miss is then read
from the interval endpoints in Table 9. **[END BRANCH 6.5.W5]**
<!-- RL-239 item 2 (f331fa3a5) as amended by RL-243 (3c04907f3): W1, W2 and W5 keep their first sentences and
words; the endings are replaced by the rulings' texts, verbatim (W5's "(…)" holds the P1-BY-LOGR fill). W1, W2
and W3 carry RL-243's two-sentence caveat, which replaces RL-239's; W3 keeps its first sentence and loses its
constant-power ending (RL-243). W4 is unchanged. The sentence after W5's ruled text is its availability
qualifier (review of PR #1005, finding 9; lead, round 3, 2026-12-04 10:10 PST): frozen h1_point() prints a null
log ratio when either energy is not positive. The ruled texts and their placeholder substitutions are kept in
docs/paper/paper1/drafts/rl239-branch-template.md. -->

**[BRANCH 6.5.W6a — no word: both passes withheld-missing]** ⟨Model⟩ has no point and no H1 word at
⟨boundary⟩: the withheld rows of both of its passes were missing (flag `bytes.withheld_missing`; ⟨n₁⟩ and
⟨n₂⟩ withheld rows recorded in the export sidecars). The model prints `missing`. **[END BRANCH 6.5.W6a]**

**[BRANCH 6.5.W6b — no word: both passes refused]** ⟨Model⟩ has no point and no H1 word at ⟨boundary⟩:
both of its passes were refused (pass 1: ⟨reason⟩; pass 2: ⟨reason⟩). The model is not labelled
`missing`. Its row in Table 9 carries the status `missing`, which in that table means only that there is
no H1 word (deviation BY-LABEL-1). **[END BRANCH 6.5.W6b]**

**[BRANCH 6.5.W6c — no word: one pass withheld-missing, the other refused]** ⟨Model⟩ has no point and no
H1 word at ⟨boundary⟩: the withheld rows of pass ⟨i⟩ were missing (flag `bytes.withheld_missing`) and
pass ⟨j⟩ was refused (⟨reason⟩). The model is not labelled `missing`, because that label is reserved for
a model both of whose passes are missing. Its row in Table 9 carries the status `missing`, which in that
table means only that there is no H1 word (deviation BY-LABEL-1). **[END BRANCH 6.5.W6c]**

<!-- Lead cold-pass rulings for PR #1056 (2026-12-10), finding 6; installed 2026-12-11 with Study 2 results masked. -->
**[BRANCH 6.5.W6d — no word: one pass collected]** ⟨Model⟩ has no point and no H1 word at ⟨boundary⟩: one pass was collected for it, and ⟨that pass was refused (⟨reason⟩) | the withheld rows of that pass were missing (flag `bytes.withheld_missing`)⟩. Its row in Table 9 carries the status `missing`, which in that table means only that there is no H1 word (deviation BY-LABEL-1). **[END BRANCH 6.5.W6d]**

**Active or resident.** {{FILL: P1-BY-AR-rails | the active-or-resident answer at the rails, with each MoE model's misses}} at the rails;
{{FILL: P1-BY-AR-dc | the answer at DC input, with misses}} at the DC input; and
{{FILL: P1-BY-AR-rest | the answer for the rest, with each MoE model's misses, from the record's rest row}} for the rest.

<!-- RL-201 §2.2. For a boundary where the record prints no answer because an MoE model has no point
(reason "active or resident requires all three MoE points"), the corresponding P1-BY-AR fill reads "no answer
(⟨k⟩ of the three MoE models had a point)" and branch 6.5.A4 applies. For a boundary whose record gives the
reason "H1 requires complete fit cells", the fill reads "no answer (H1 requires complete fit cells)" and branch
6.5.F1 applies instead of A4. Keep 6.5.A3 only when all three MoE models have a point and the record's answer
is `mixed`. RL-243, paper-bound decision 3 (3c04907f3): the rest answer prints here beside the rails and DC-input
answers whatever it is, with the same templates and fills, and in the same answer table, which the PR #994
renderer appends to Table 9 for all three boundaries. Its branch, A1 to A4 or F1, is chosen like the others. The
conclusion states all three answers in one sentence; the abstract may name fewer boundaries only if it names
them. -->

**[BRANCH 6.5.A1 — `active`]** On all three MoE models, the resident-size line overpredicts the measured energy
per pass beyond the registered uncertainty. The registered answer is therefore `active`. The answer records the resident-size line's overprediction on all three MoE models. It does not by itself show that the bytes line succeeded: {{FILL: P1-BY-AR-MISSES | for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss}}. The registered rule checks the resident pattern first, so it prints `active` whether or not the bytes line also misses. **[BRANCH 6.5.A1b — the record shows `bytes_below`
on all three MoE models at this boundary]** At this boundary the bytes line also underpredicts all three MoE models: each measured interval lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither line predicts these models within the registered uncertainty. **[END BRANCH 6.5.A1b]**
**[END BRANCH 6.5.A1]**
<!-- RL-243, RL-239 amendment (3c04907f3): A1's text after "beyond the registered uncertainty." is the ruling's
replacement, verbatim, and A1b is its conditional sentence, verbatim. Keep A1b only when, at this boundary,
the record's checks show the bytes envelope wholly below the measured interval for all three MoE models: each
of the three MoE rows of the record's `misses` has `bytes_below` true (`resident_above` is then true on all
three, since the answer is `active`). Otherwise delete it, here, in branch 6.5.AWb above, and wherever the
abstract or conclusion quote the answer. The figure pipeline prints the same sentence in the caption on the
same condition (scripts/bytes_figures.py, _moe_summary(), as PR #1013 left it at dc3783fd1). -->

**[BRANCH 6.5.A2 — `resident`]** On all three MoE models, the bytes line underpredicts the measured energy per pass
beyond the registered uncertainty. The registered answer is therefore `resident`. The answer records the bytes line's underprediction. It does not by itself show that the resident line succeeded; {{FILL: P1-BY-AR-MISSES | for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss}}. **[END BRANCH 6.5.A2]**
<!-- RL-239 item 2 (f331fa3a5): A2 ends after "beyond the registered uncertainty." and continues with the
ruling's text, verbatim (A1's text is RL-243's, above). RL-239 writes A2's P1-BY-AR-MISSES marker in short form, the id without a
description; the description is repeated here because the fill tools match only the "id | description" form,
and the printed text is the same.
The fill is rendered by PR #994 from h1.json checks per MoE model and boundary (RL-239 item 4). -->

**[BRANCH 6.5.A3 — `mixed`]** The three MoE models do not agree on either pattern; each model's misses are
printed, and no general statement about active versus resident bytes is made. **[END BRANCH 6.5.A3]**

**[BRANCH 6.5.A4 — no answer: fewer than three MoE models have a point]** At ⟨boundary⟩ no
active-or-resident answer is printed. The answer is defined over the H1 results of all three MoE models,
and ⟨each MoE model without a point, with its reason⟩ had no point. The words of the MoE models that do
have a point are in Table 9 and are read one model at a time. No statement about active versus resident
bytes is made at this boundary. **[END BRANCH 6.5.A4]**

**[BRANCH 6.5.F1 — no words and no answer: the record gives `H1 requires complete fit cells` at a boundary]**
At ⟨boundary⟩ the committed predictions hold no frozen lines, because a fit-set cell was unavailable
(⟨fit-set model and the record's reason⟩). No H1 word is printed for any held-out model at this boundary,
and no active-or-resident answer: H1 requires complete fit cells. Any held-out model with a computed point
there is reported only as its measured value and interval, in Table 8, with no word, answer, overlap reading,
prediction, envelope or log ratio; the analysis emits none there. Branches 6.5.W6a to 6.5.W6c and 6.5.A4 do
not apply at this boundary. **[END BRANCH 6.5.F1]**
<!-- Branch 6.5.F1 (lead, round 3, 2026-12-04 10:10 PST; review of PR #1005, finding 5) mirrors the scaffold's
C5 rule 4 as amended by RL-243 (a) (3c04907f3): measured value and interval only, no prediction, envelope or
log ratio. Keep it for a boundary if and only if the record's `unavailable` list has a row with the reason
"H1 requires complete fit cells" for that boundary (frozen evaluate(), 8a5496581:joulewise/bytes_analysis.py,
when the stage-1 rival lines for that selection, basis and boundary are null; the PR #994 renderer's reader
check prints that count). The evaluator then emits no word row for a computed held-out point; it may still
emit description-only per-pass rows where a single pass's fit set is complete, and those are not printed as
words under this branch. Delete F1 otherwise. -->

The interpretive endings first drafted for the `bytes`, `resident`, `time` and `neither` words and for the two answers were withdrawn on 4 December 2026 after review. Five were withdrawn by a ruling whose author had read the released outputs, and the sixth by a reviewer who had not; the withdrawn sentences are quoted in the deviation log.
<!-- RL-243, RL-239 amendment, item 4 (3c04907f3): printed once, after the branch list, verbatim. The six
endings (W1, W2, W3, W5, A1 and A2 at paper draft 037582d69) are quoted in docs/bytes/DEVIATION-LOG.md, the
RL-239 row. -->

![Figure 7. Decode power against effective bandwidth.](figures/bytes-h2.pdf)

*Figure 7. H2 at the three boundaries: mean decode power P̄ (W) against effective bandwidth BW (GB/s) for
every model with a point, with the simple fit, P̄ = P₀ + ε·BW (Table 10). The band is not a prediction
interval for one model, and a refused fit is drawn without a line. The primary ε is the resident-extended
fit's, which the line does not show.*
<!-- Figure pipeline (PR #1000, merged): scripts/bytes_figures.py writes bytes-h2.pdf and its .caption.md
sidecar, which the build appends to this caption (the band's construction, the registered ε interval, the
offset interval and the sign decisions per panel). Draft builds tolerate the missing asset; a final build
needs figures/bytes-h2.pdf (lead, round 3; review of PR #1005, finding 3). -->

The primary ε, the resident-extended fit's slope on effective bandwidth, is a fitted association in J per
format-derived GB on this roster, not a measured energy per byte. It was ε = {{FILL: P1-BY-H2-EPS-rails | resident-extended ε at rails with HC3 interval, J/GB}} at
the rails and {{FILL: P1-BY-H2-EPS-dc | resident-extended ε at DC input with HC3 interval and the label-offset alternative}} at the DC input.

The reading of the words, Table 10, the reading of ε and of the resident term ρ, the one-pass label, the commitment record and the agreement of the two implementations are in Appendix I.5.

### Exploratory analyses (added in response to review)

These six analyses (enclosure, drift, phase descriptives, H2 sensitivity, the format pair and the pack-wide divisor) are every analysis of measured data specified in response to review. Each is printed whatever it shows. Two other additions made in response to review analyse no further measured data: Table 19 arranges registered and labelled values that this paper already prints, and Appendix L applies the registered rules to simulated sessions. The first three concern Part 1: Table 18 is printed at the end of its results, and the enclosure and drift tables in Appendix H.10. The other three are post hoc, were specified after the stage-2 release, change no registered number and are given in Appendix I.6: Table [P1-H2-SENS] refits H2 with each model and each sub-pack session left out; Table [P1-QUANT-PAIR] sets Qwen3-8B at 4 and 8 bits side by side, as a description that does not isolate the effect of bytes read; and Table [P1-PACKWIDE] gives every word, answer and primary H2 interval at one pack-wide divisor beside the registered ones, replacing no registered result.
<!-- RL-243 (3c04907f3), (d) X4: the first two sentences are the ruled head-of-block sentences, verbatim.
RL-243, paper-bound decision 4, and the lead's round-4 and round-5 briefs (2026-12-04): this is Part 2's one
labelled home for its exploratory analyses. Its heading is exactly PR #998's Part 1 heading line, and it sits at
the end of Part 2's results, after the commitment and agreement paragraphs, as Part 1's block sits at the end of
Part 1's (review sol-review-pr1005r2-1204 R7). Part 1's block (X1 enclosure and X2 drift) arrives with PR #998;
until then this branch prints neither. The third sentence is the writer's pointer to that block. -->

<!-- RL-246 §2.4 amends the head sentence above. Its first three sentences are the ruling's six-analysis form,
with the third sentence naming only the additions that are in (Table 19 and Appendix L), as the ruling's
five-analysis form directs; the remaining sentences are this paragraph's own, shortened, with one sentence each for the three
analyses of Part 2 (RL-246 §3, Section 7). The six-analysis form is used because the phase-descriptive analysis (RL-246 §7.2) is specified,
with Table 18's placeholder columns, just as the other exploratory tables are placeholders until the lead
computes them. When Figure 8 is in, the third sentence becomes the ruling's, verbatim: "Three
other additions made in response to review analyse no further measured data: Table 19 arranges registered and
labelled values that this paper already prints, Figure 8 displays one run chosen by a rule fixed before any
trace was drawn, and Appendix L applies the registered rules to simulated sessions." If the lead does not compute
the phase descriptives, the ruling's five-analysis form applies: "These five analyses (enclosure, drift, H2
sensitivity, the format pair and the pack-wide divisor) are every exploratory analysis specified in response to
review." The paragraph replaced (base lines 2715 to 2718) is on the disposition list.
-->

## 8. Research automation: controls, and where they failed

This study was designed, implemented, collected, reviewed and drafted by AI agents working under one human researcher, who set the research direction, the methodological requirements and the process policy. Some controls were mechanical: digests fixed what a session read, a census of agent processes stopped or paused collection, the BYTES lines were committed under a timing kept by a third party, and two computations were compared under bars fixed blind. Others were rules that agents followed, custody on the analysis laptop among them. Appendix J gives how the work was organised, the integrity controls and every documented failure in full.

Table 11 sets out, for the decisions and controls of this section, who made or enforced each, whether a program
enforced it, and the documented failures that got past it. The researcher's decisions are those the project record
gives in the researcher's own words; every other decision was an agent's, under the delegations listed.

Table 11 shows six of its rows here, the controls that bore on a measured number; its other rows, among them the researcher's decisions and those of the research lead, an AI model's session to which the researcher delegated research-design rulings from 10 November 2026, continue it in Appendix J.

| Decision or control | Made or enforced by | Kind | Documented failure that got past it |
|---|---|---|---|
| What a session reads | Digest inventory and identity check at arm; executed-code check at harvest | Mechanical | — |
| No AI agent process during collection | Agent census at arm; stop (primary block) or pause (replication, BYTES) during a session | Mechanical | Agent processes on the measurement laptop cost sessions and held the loop; a leaked test process was not counted by the census until later (Section 8.3) |
| No measured value of a block's registered sessions read before its release (BYTES's earlier check sessions were not blinded; Section 8.3) | Restricted paths in a custody map; on the analysis laptop, custody by rule | Partly mechanical, partly a rule | Held-out timing read from raw records before the BYTES commitment (BY-BLIND-1; Section 8.3); lines of the committed stage-1 files printed in one seat's log on 3 December 2026, no held-out number read (Section 5.8) |
| BYTES lines committed before held-out values are unblinded | Guarded commands that append to a journal on a protected branch; the host's push log | Mechanical, timed by a third party | — |
| Agreement of two computations | Comparator with bars fixed blind (primary block); second side (replication); twin and comparison program (BYTES) | Mechanical | A fault in the BYTES comparison program passed its synthetic campaigns; its own stop exposed it before the release (BY-AGREE-2; Section 7.5) |
| A session's verdict follows what was captured | No such check, in a later study on the same laptop | None in place | A verdict of GO with nothing measured, unseen for 2.5 days (Section 8.3) |

*Table 11. Decisions and controls of the study: who made or enforced each, what kind of control it was, and the
documented failures that got past it, with the section that reports each. A dash means the record documents none,
not that none occurred. The model families of the agent roles are those of Section 8.1.*
<!-- FACT S9-14, one source per row. (1) b5a3b1154:docs/process/gate_policy.md:3-6 (Ed's policy, 2026-10-27); FACT H17.
(2) RUN_STATE items 252 and 257 (2026-11-10), item 256b (E1-E6 approved; E3: "the AI-use statement names the model
families. Ed writes the introduction and conclusion"). (3) Item 257 ("the single binding record for research-design
and paper-bound rulings"); research-lead models by the lead notes in the ruling log (Fable 5.2; Mythos 5.2 acting
from 2026-12-01, RL-230 lead note; Opus 5.5 acting, RL-236 lead note); the two sources: FACT S9-10, items 181 and 257.
(4) Item 231 (2026-11-08 11:17 PST, Ed: "unseal"; release check agreed at exit 0, item 229; RELEASE-RUNBOOK-lean §1:
unsealing "needs Ed's OK"). (5) FACT S9-02 (arm records; items 45, 70, 85; loop.py:285-310 `t0_not_before = clock + 1800`).
(6) FACT S9-09 (items 42 and 44). (7) Section 8.2 item 1; Sections 5.3 and 5.5. (8) FACT S9-01 and H19 (items 16, 67,
78, 158); FACT S9-05 (item 42: the orphaned process; item 198: the watchdog's later fixture-orphan census).
(9) Section 8.1 (registration_block5.md:4853, "kept by rule, not by the file system"); BY-BLIND-1, RL-201 §3.2;
the 3 December search, RL-235 §6 and RUN_STATE item 696 (FACT T01).
(10) RL-201 §3.1 (RLD:24838): journal lines committed and pushed before each guarded step; GitHub's push log.
(11) Sections 5.7 and 6.7; RL-235 §4.1 (RLD:29427: "The synthetic campaigns had not shown the difference").
(12) b5a3b1154:docs/process/gate_policy.md:28-34. (13) FACT S9-06 (item 249). (14) FACT S9-07 (item 165). -->

### 8.3 Failures and lessons

Three documented failures could have reached a number, and one exposure that fell outside the blinding rule preceded the BYTES registration's seal. Appendix J.3 gives them and the others in full, each a dated observation from the project record and not a rate.

**Held-out timing was read before the BYTES commitment.** On 27 and 28 October 2026 an operations agent read raw session records of one held-out model, Llama-3.3-70B, first for the timing of a thermal level and then for each request's decode duration, by a route that the closure of the analysis exports did not cover; no energy or power field of that session was read. The committed lines were computed by an estimator and from a manifest fixed before both reads, and the model stays in the registered families, marked †, with the words also stated without it (deviation BY-BLIND-1; Section 7.5).

**BYTES models were measured without blinding before the registration was sealed.** Two check sessions that the registration does not count measured BYTES models' energies on the registered workload with no hidden factors (the secret multipliers applied to every registered energy at harvest, so that no one sees a true value before its release): all ten models on 21 October 2026 and three of the seven held-out models on 23 October. Their energies were read. Rules settled after the first of them and before the seal on 25 October can move printed results. No check-session value enters the committed lines or the rules that turn them into words and answers; the rules settled after the first check session shape the fit points and intervals the lines are computed from (Appendix J.3). Appendix J.3 also names a post hoc recomputation, specified before its outcome was seen, that undoes two of those rules, the battery rules at DC input and the keeping of the 8-bit model, and varies no other.

**A release check held on failing comparisons.** The primary block's release check held on comparator rows that did not agree. A trace that read only identifiers, verdicts, reasons and coarse difference classes attributed every row to one of six defects, and the last was fixed in a later analysis version.

**An instrument assumption was silently false.** An early clock mapping assumed that the wall clock and the monotonic clock advance at the same rate, which could have moved every fitted edge in the same direction. A consult in August 2026 found the difference larger than the anchor margins, and the analysis uses the rate-aware fit of Section 4.2.

## 9. Limitations

**Phase attribution was not checked by an independent instrument.** Every phase energy rests on the sampler's own
records and on the held-average reconstruction. No external instrument measured where energy falls within a
record or at a phase edge (Appendix C, Phase attribution). The attribution floor bounds how far the *assigned* energy moves under the registered
timing domain; it is not a bound on the physical energy of a phase.
<!-- RL-230 §3.3 inclusion shell: only if the positive control is in under RL-230 §3.4, print after this paragraph,
verbatim: "The positive control of Supplement ‹n› used the same counters on another model and does not lift this
limitation." Nothing prints here otherwise. Text and selection: OUTLOOK-INCLUSION-SHELLS.md §3. -->
<!-- N1 shell (RL-238 items 7 and 11 as RL-243 replaces and adds them, RLD:29785-29800). N1, the phase-edge check
of PR #1008, prints if and only if its output record is on main by 2026-12-14 23:59:59 PST, whatever its numbers
or words, a structured refusal included. Otherwise the one form below that is true when the paper is printed
prints in place of every N1 sentence, chosen from the registration, close and record commits and the magistrate's
receipt and never from a word or number; in forms (b) to (d), "(N1: …)" is the registration's parenthesis as merged
on main.
(a) Registration not on main: "A phase-edge check (N1: …) was designed but not run for this print." Form (a) is the
one true now, and its parenthesis has no source when no registration is on main; its parenthesis and item 11's label
go to the research lead together. Until the research lead's wording arrives, the visible marker below stands in
for form (a), by the lead's decision of 2026-12-04 13:35; no text is drafted for it. The marker is moot, and is
removed, if PR #1008 merges before N1's smoke span S0 arms (RLD:29896); form (b), (c) or (d) then applies.
(b) Registered, no counted span closed: "A phase-edge check (N1: …) was registered on ⟨date⟩ and had not been run
when this paper was printed."
(c) Spans collected, no analysis output: "A phase-edge check (N1: …) was registered on ⟨date⟩ and its runs were
collected. Their energy had not been analysed when this paper was printed, and this paper reports no number from it."
(d) Analysis output exists, record not on main at the cutoff: "A phase-edge check (N1: …) was registered on ⟨date⟩,
run, and analysed on ⟨date⟩, but its public record was not on the project's main branch at this paper's cutoff of
14 December 2026, so this paper reports no result from it."
Forms (c) and (d) end: "That it is absent was decided by date, by a rule fixed before any N1 run." Wherever the
paper names N1, item 11's label applies (with form (a) it goes to the research lead with the parenthesis, since the
registration is not on main). The site is provisional: until the lead and PR #1008 name the N1 paragraph's site, it
is here, after the phase-attribution limitation N1 bears on (RL-243 places N1's OUTSIDE sentence in Part 1's
limitations, RLD:29888). scripts/paper1_consistency.py reports the marker as pending-marker. Forms verbatim, item 11
and the checks: OUTLOOK-INCLUSION-SHELLS.md §8. -->
<!-- RL-246 §8 item 7 and §4.3 (k): PR #1008 merged the N1 registration on 4 December 2026, so the visible marker
"⟨N1-FORM-A: …⟩" that stood here is removed. Public RUN_STATE (main a60ce9317, 2026-12-05) records that N1's S0
smoke and spans have not run, so form (b) is the one true now; it prints in the next paragraph with item 11's label,
both in the registration's wording (docs/registrations/n1_edge_v1.md §8.1 and §8.4). The writer re-checks the form
when N1's spans run; the lead re-checks it at print. Table 14's pulse-to-inference cell (Appendix K) prints the same
sentences (lead exception, round 4 on PR #1030); when the form changes here it changes there, and
scripts/paper1_consistency.py reports n1-form as an error if the two differ. -->

**Pulse-to-inference transfer is untested.** The timing bound comes from long, square GPU pulses. Inference has a
different sequence of work at the prefill-to-decode transition, which could make the bound too narrow or
unnecessarily wide. A phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on the same laptop and stack) was registered on 4 December 2026 and had not been run when this paper was printed. The N1 phase-edge check was added on 4 December 2026, after Part 1's analysis was complete. Its thresholds are Part 1's own average first-kind timing bounds from Table S5, borrowed as a yardstick. N1 was registered before any N1 run.
<!-- Wording follows docs/paper/protocol/prospective-comparison-protocol.md P.7 (TRANSFER-FIDUCIAL-01 is a kernel task row, shelved under D-174; it is not a pre-registration); "registered" removed 2026-11-12. -->

The registered rule was not exercised near its threshold: both contrasts were more than eleven times their floor gates, so this paper shows that the rule reports a large difference and does not show how it behaves for a difference near the floor. Appendix L gives its behaviour on simulated sessions. A contrast of known size on one model, with output lengths chosen around the floor, is the first experiment planned for a revision; it was not registered or run for this print.
<!-- RL-246 §5, fixed text, verbatim. Its middle sentence, "Appendix L gives its behaviour on simulated sessions.",
drops while Appendix L is not in; Appendix L (PR #1018) is in this file, so it stands (lead, round 2 on PR #1030). -->

**One machine, one stack, one boundary.** All results come from one Apple M3 Max laptop, its recorded operating
system build(s), one MLX runtime and one sampler configuration. A different chip, firmware, operating system,
runtime or sampler could change the edge response, the power scale or both, by an unquantified amount. The
replication is across sessions and days on the same machine, not across machines.

**The floors moved between sessions.** The 8B model's absolute detection floors (the form computed from repeated single runs) were 1.69 to 3.23 J lower in the replication sessions than in the primary session: in the accounting of Section 6.8, the enlargement of a floor that rests on fewer than ten kept runs and each session's own drift allowance make up 0.503 to 1.99 J of each drop, and the rest, 0.673 to 1.34 J, is a lower floor before those terms, which reflects the replication's larger kept counts and, in five of the six floors, smaller per-run timing bounds, in shares we did not separate; why those bounds were smaller was not traced. The replication's floors are single-source (Section 6.8). Contrasts are judged against floors measured in separate sessions, under a registered assumption quoted in Appendix K (Floor transfer), so a floor that moves between sessions moves the threshold that a contrast in another session must exceed.

**What the second implementation shares.** Agreement between the two implementations checks arithmetic, not the inputs they share: the run selection, the clock anchors, the calibration fits, the flags, the membership of the clean reference set and the drift decision (Section 5.7). In the replication block the floor packs' cell and floor estimators have no second producer, and some compared rows agree that a value is absent rather than on a number (Appendix K, Replication comparison).

**BYTES.** Format-derived bytes per decode pass are counts from the model files, not measured memory traffic, and dense held-out models cannot discriminate between the hypotheses. In the known-bytes test, the registered contrast between rotating and repeated reads was positive at the rails and for the rest (Section 3.3). The test did not observe where the reads were served, it does not show which component spends the energy, and it does not give the split of decode memory energy between the rails and the rest. The meter's label error was not measured, and one held-out model's decode durations were read before the commitment (Section 8.3; Appendix K, BYTES).
<!-- RL-246 §4.3 (e): the second and third sentences are the ruling's text, verbatim. The section's full BYTES
paragraph, with the replacement that PR #1005's review made in it, moved to Appendix K byte for byte. -->

**Automation.** The agents that ran the study also wrote much of this paper. The controls of Section 8 constrain what an agent could change in the data and the analysis; they do not make the prose neutral. Section 8 reports documented failures: it is not a census of failures or of review catches, and it cannot show a read that left no trace in the project record (Appendix J; Appendix K, Automation).

Tables 14 and 17 (Appendix K) list the threats to validity by boundary and the instrumentation contract the method relies on, and Appendix K gives each limitation in full.

## 10. Outlook: physical auditing of agents

A laptop's power counters report how much energy part of the machine drew, record by record. A separately registered study asks whether that is enough
to audit an AI agent's account of its own work: whether work that an agent ran but did not record in its log
appears in the energy measured while it works. Its premise is that the meter reads quantity, not intent. That study
was motivated by an earlier pilot, which is motivation and not evidence, and whose limits are these: its omissions
from the log were made at the desk by subtracting logged tokens, only two distinct trajectories of the agent
behaviour it studied were re-checked across sessions, it was scored on the GPU rail as host software reports it,
and its design was selected on the pilot's own earlier runs. This paper reports no pilot result and no result from
the registered agent-auditing tests; any measurement from that study's looks included here is descriptive.

An agent's turn has structure of the kinds measured here: phases, and work whose amount a record states. What this
paper offers such an audit is the terms in which an answer has to be given: a difference between runs is read only
against the differences that identical runs produce, and against how far timing alone can move the energy assigned
to a span (Sections 4 and 6).

<!-- RL-244 §B.3 and §B.4 (RLD:30038-30089): the state printed now is "not read" for both looks, which is S-7's
first form, verbatim except the host phrase: the neither-in opening (RLD:30060) and N for both looks (RLD:30065).
Inclusion is RL-244 §B.1's one test at one cutoff, 2026-12-14 23:59:59 PST (RUN_STATE item 713), read once by the
lead after the cutoff (RLD:30006). In any other state this paragraph is replaced by the row of
OUTLOOK-INCLUSION-SHELLS.md §1.2's table for the two looks' states, each state one of §1.1's five (in, N, L, W, F),
with the sentences of its §2. The row gives the opening: S-1 when a look is in, then, with the control out, the
control-out opening (S-4's first sentence with "collected"); the neither-in opening when no look is in. It then
gives each in look's ruled sentences and each out look's N, L, W or F sentence. With idle noise in the control may be
in, N, L, W or F (RLD:30086); N for the control alone is "Its energy had not been read when this paper was printed.
That it is absent was decided by date, before any of its energy was read." (RLD:30064). S-8 prints in this paragraph
only with the control (RLD:28685, 28760). RL-244 retires RL-240's state, case H and case E (RLD:30122-30124). RL-231
§1: no lower-dose clause. The host phrase is a visible pending marker until the lead compares one Paper 1 session's
hardware token with one `f2-inst` span's (RL-243 decision 5, RLD:29914): equal, "the same laptop"; different, "a
laptop of the same model"; either missing, the sentence goes to the research lead. The round-3 phrase "the same
measurement host (by its public host label)" is withdrawn by that decision. scripts/paper1_consistency.py reports
the marker as pending-marker. "Collected" stands in every form (RLD:30089); before print the lead confirms from
public RUN_STATE that 36 and twelve runs were made, and a different count goes to the research lead. -->
On a second configuration of ⟨HOST: "the same laptop" | "a laptop of the same model", per the lead's token comparison (RL-243 decision 5)⟩, set up for a separately registered study of agent auditing, we collected 36 idle-noise runs and a twelve-run positive control with scripted unlogged work (decoding of 128, 256 and 512 extra tokens, a single-core burn of 10, 30 and 90 s, an extra turn, and a split turn with its matched plain turn). Their energy had not been read when this paper was printed, and this paper reports no number from them. That they are absent was decided by date, before any of their energy was read.
<!-- FACT O01: RL-9 (RLD:214-221: no ALIGN result; the pilot as motivation "with its limits in the same sentence")
and paper-audit.md §2.5 (audit branch, lines 190-194: the limits, and "a design selected on pilots 4-7"); RL-230
§3.2 (RLD:28662-28667), §3.3 (RLD:28680-28689: section 10 holds RL-9's pilot sentence and design statements, "No
other number"), §3.6 S-7 (RLD:28752-28753), §3.8 (RLD:28774-28784: no K, S or Q word, "tripwire", "sabotage", "an
energy signature", detection language, adversary, other model or machine; "The meter reads quantity, not intent" may
stand as the registered study's premise, in those words). The study's frame, "an energy meter reads how much a model
computed": RLD:18066. RL-9's limit names the pilot's trajectories with a word RL-230 §3.8 excludes; the wording here
is "trajectories of the agent behaviour it studied", for the research lead to confirm. The first paragraph's last
sentence is drafted, not ruled: it is scoped to the pilot and the registered agent-auditing tests, and says that an
included look's measurements are descriptive, as S-1 does ("they are description", RLD:28733), so that it stays true
in every state of OUTLOOK-INCLUSION-SHELLS.md §1.1 (lead's decision of 2026-12-04 13:35; review of PR #999 round 3,
finding 2). It goes to the research lead with the section 10 draft. The section 10 draft returns to the research
lead once before it prints (RL-230, "What comes back to me", RLD:29000). -->

## 11. Conclusion

On one Apple M3 Max laptop, what the power counters can resolve about the two phases of a request has a numerical answer. The sampler's records assign gross processor-rail energy to prefill and decode by time overlap. The interval we report is ±1.6% to ±11% of a phase energy, because its recorded timing and drift bounds are 19 to 29 times its statistical half-width, and a difference between two models is reported as a direction only above a registered detection floor, which was 5% to 31% of the phase energy in the primary sessions. Between sessions the two registered contrasts moved far less than that: over four sessions their standard deviations were 0.25% and 0.16% of their means. The rails held 0.36 to 0.38 of the energy a request added at the laptop's DC input plus the battery term. We measured these quantities for two models under pre-registration, blinding and a second implementation of the core arithmetic; in the registered replication, nine further sessions, both contrasts gave the primary session's outcome word and sign, and the sessions differed from one another by more than their statistical half-widths cover (timing bounds not included). The assignment is an allocation under a held-average reconstruction, not a measured split of the phases' physical energy, and no independent instrument checked it (Section 4.1; Appendix C, Phase attribution).
<!-- RL-246 §2.3: the conclusion's first paragraph, verbatim. It replaces the paragraph that began "Under the
registered overlap reconstruction" and keeps fill_check_b6.py's pinned clause ("in the registered replication, nine
further sessions, both contrasts gave … (timing bounds not included).") verbatim. It carries no single-source
number (RL-41) and no number from the replication's floor sessions. The derived figures are rows of Table S10. -->

<!-- BRANCH 9.D: branch B selected (second fill, 2026-11-11). From the table: DISC dominance branch row 863
= B, sentence licence row 864 = false; failing components rows 843, 1846 and 853. From the registered rule
(analysis plan §6): all eight R pass and three required R_cm fail, so branch A cannot hold. The registered
branch-B sentence prints with the failing components named. -->
Allowing each value to move within its registered timing uncertainty at least doubled the detection floor in all eight independent-corner ratios, and did not in three of the four shared-sign replays (1.7B decode, 1.7B prefill, 8B decode). The registered condition for stating that timing attribution dominates the detection floor is therefore not met, and we make no statement about which source limits these measurements.

That sentence withholds the registered dominance statement; it does not withdraw the floor accounting of Section 6.3. Each of the four published detection floors is set by the clock-anchor timing bound and is several times its repeatability-only value. The registered statement that timing attribution dominates the detection floor needed all twelve ratios to be at least 2; three are not, so it is not made, and its opposite is not made either.
<!-- Interpretive text (research lead, 2026-11-12), not a registered sentence; the branch-B sentence above is
unchanged. Authority: analysis plan §6; RL-4(viii). -->

The 8B model used more gross processor-rail energy per request than the 1.7B model in both phases: by 146.63 J in decode (decision interval [141.35, 151.91] J) and by 101.81 J in 2,048-token prefill ([95.80, 107.82] J). Each contrast was *direction supported* at claim level L2 under the registered claim gate in one session, and each *replicated* under the registered definition: every one of the three replication contrast sessions gave the same outcome word and sign. Phase attribution is reported without a measured instrument phase-accounting check.
<!-- FACT H22: RL-5 item 5; R2P P11; paper-audit C-10. Unconditional resolution gloss removed. -->
<!-- MARGIN NOTE for Ed (Opus writer, 2026-12-04; gap survey task 4). Rounds 1 and 2 changed nothing in this section; round 3 changed one phrase of its opening sentence (see the end of this note). The Part 1
interpretation now ends in Section 6.9, which states six separate things: phase energies at L1; the attribution
floor; the floor class; the dominance statement, not made; the L2 contrasts; and the replication word. Sections 6.5 and 6.8 now carry RL-147 §9's caution that "replicated" records the same direction where it
was never in doubt and is not evidence that the cells, floors or dominance components replicate; the contrast
paragraph above uses the word without that caution, so you may want it, or a pointer to Section 6.9, when you
write the final conclusion. Section 6.9 closes by stating what each part does (Part 1 assigns reported
processor-rail energy to runtime-stamped intervals; Part 2 compares predictors for decode energy across models). The branch-B sentence and the contrast paragraph above are
pinned verbatim by fill_check_b5.py (CONCLUSION_9D, CONCLUSION_9C). Round 2 (same day): the three simulated
reviews quote this section's opening sentence ("A laptop's own power sampler can divide inference energy between
prefill and decode ...") as a claim of physical capability. Section 6 now states the estimand as the gross energy
*assigned* to a runtime-stamped interval under the registered reconstruction, on the counter's reported scale,
and calls the floors registered, session-specific decision thresholds (Sections 4.1, 4.5, 6); the lead's list
routes the matching conclusion wording to the scaffold seat (item A1) for you. Round 3 (same day): by the lead's
decision that this is an accuracy fix, not an authorship choice, the opening sentence's "divide ... between" now
reads "assign ... to" (comment after FACT H21), with the same minimal narrowing in the abstract, Section 1.2's
detection-floor bullet and the Section 7.1 transition. Your adoption of PR #1004 may replace any of them. Round 4
(same day): by the same decision, the opening sentence is replaced by the round-2 review's text (R3), which
reports what was assigned and drops "only within limits"; the abstract, Section 1.1's question, Section 1.2's
summaries and Section 6.9's close were narrowed with it. Section 7.1's causal hypotheticals, which the review also
flags, are left to PR #1005, which rewrites that subsection. -->

**[BRANCH 9.B — BYTES]** {{FILL: P1-BY-CONCLUSION | the H1 words for the MoE models; one sentence stating the active-or-resident answers at the rails, the DC input and the rest; the primary ε; in the registered wording; with the dense-model sentence}} **[END BRANCH 9.B]**
<!-- RL-201 §2.2: if the record gives no active-or-resident answer at a boundary, the
conclusion says "no active-or-resident answer at ⟨boundary⟩". Do not substitute `mixed`
or summarize the available MoE words as an answer. RL-243 (3c04907f3), paper-bound decision 3: the
conclusion states all three answers, the rest's included, in one sentence (the PR #994 renderer's conclusion
slot covers all three boundaries). RL-243, RL-239 amendment: for each boundary whose quoted answer is `active`
and whose record shows `bytes_below` on all three MoE models, the conclusion also prints that boundary's
conditional sentence (branch 6.5.A1b), and otherwise does not. -->
At a single pack-wide divisor, a post hoc sensitivity, the answers were {{FILL: P1-BY-X5-AR-rails | the pack-wide answer at the rails, read from Table [P1-PACKWIDE]'s pack-wide column: `active`, `resident`, `mixed` or "no answer"}} at the rails, {{FILL: P1-BY-X5-AR-dc | the pack-wide answer at the DC input, read from Table [P1-PACKWIDE]'s pack-wide column: `active`, `resident`, `mixed` or "no answer"}} at the DC input and {{FILL: P1-BY-X5-AR-rest | the pack-wide answer for the rest, read from Table [P1-PACKWIDE]'s pack-wide column: `active`, `resident`, `mixed` or "no answer"}} for the rest (Section 7.5).
<!-- RL-246 §2.3 item 3: X5-CON, printed in every outcome after P1-BY-CONCLUSION. The three X5 ids are new slots,
filled by the lead from the output of `scripts/p1_explore.py x5-packwide`, not by scripts/bytes_fill.py (RL-246 §2.1).
If the tool refuses, as its own first step allows, this sentence is replaced by: "A post hoc pack-wide sensitivity was
specified and could not be computed (Section 7.5)." OOS-ABS (RL-245, RLD:30410) follows this sentence, verbatim,
when the out-of-sample test is in. RL-246 §2.3 item 2: the sentence that followed the contrast paragraph above ("Here,
phase energy means energy assigned to each phase under the held-average reconstruction, an allocation rather than a
measured split (Section 4.1).") is deleted; no b5 site pins it, so the first paragraph's last sentence stands whole. -->

Another software power counter could be treated the same way only if it supplies known record support, phase timestamps on a clock mapped to its records, a timing calibration and enough repeats in each cell to form the registered floors (Sections 4.1, 4.2, 4.4 and 4.5). Here the method was applied to one sampler, and its calibration's transfer from GPU pulses to inference edges was not tested (Section 9).
<!-- Scaffold C9 (docs/paper/paper1/drafts/intro-conclusion-scaffold.md, merged in PR #1004), applied by the lead's
round-4 instruction on PR #997 (2026-12-04 10:20 PST). It replaces RL-66 J03's prospective sentence ("These methods
need only interval-average power records, so they can be applied to other software power counters; we have applied
them to one."), which the scaffold's checklist item 7 lists to keep out; the lead confirms the supersession. -->
<!-- RL-246 §2.3 item 4: the paragraph above is the ruling's two sentences, verbatim; they replace the paragraph's
six sentences as Scaffold C9 left them. -->

As for the automation, agents could run this study where the rules that protected it were mechanical; where a rule depended on an agent following it, Section 8.3 reports what got past.
<!-- RL-246 §4.3 (l) and §2.3 item 5: replaces "As for the automation, agents could run this study because the rules
that protected it were mechanical.", which Section 8.3 contradicts. Nothing follows it in this section. -->

## Declaration of AI use

AI agents took part in every stage of this study: its design, implementation, collection, review and analysis, and
the drafting of this manuscript (Section 8). The model families and versions used in each role are those listed in
Section 8.1. The researcher set the research direction, the methodological requirements and the process policy,
approved the unsealing of the primary block, and from 10 November 2026 delegated research-design and paper-bound
rulings to a research-lead session run by an AI model; Table 11 lists which decisions were the researcher's, which
were agents', and which controls a program enforced. The researcher will write the introduction and conclusion for the submitted paper.
Each results table names the released record it is printed from and the check behind it (Appendix E, Table E4).
The controls constrain what an agent could change in the data and the analysis; they do not make the prose neutral
(Section 9).
<!-- FACT D01: RUN_STATE item 256b E3 ("the AI-use statement names the model families. Ed writes the introduction and
conclusion"); the families are named once, by P1-AUTO-MODELS in Section 8.1, and this statement points there rather
than repeating the slot. Unsealing: item 231. Delegation: items 252 and 257. The sentence on the introduction and
conclusion is in the future tense while the scaffold stands (lead, round 4 of PR #999; review of PR #999 round 2,
finding 9); when the researcher's text replaces the scaffold it may say that they are the researcher's. The final
wording and the venue's declaration format are the researcher's. -->

## Evidence and code availability

{{FILL: P1-AVAIL | public release: repository revision, archive locator and SHA-256 manifest of registrations, sealed inventories, flag catalogs, analysis and recomputation code, harvest records, released energies and figure sources; primary-block custody locator, dry-run record digest, released bundle SHA256SUMS and release-event binding; which raw captures are and are not released; locators must be supplied by the authorized release record, never inferred}}
<!-- FACT H31: R2P P12 (synthesis); release locators are required at fill, not populated by this seat. -->
<!-- Fill-owner checklist for P1-AVAIL (no value here). BYTES: the numeric outputs reach the public through this
paper and the data release this slot names, and key material stays private until that release (RL-201 §4.4,
RLD:24913); the BYTES lineage is on main before submission (RL-201 §6 item 1, RLD:24999). Optional looks
(RL-230 §3.3; RL-244 §B.4 and §E): this slot lists every read of the second configuration's looks that began, with
its date and one of "in this paper", "read, not in this release" or "read failed", and that its records are held
for the other study's data release and are not in this one; with no read begun it lists none (RLD:30079). Beside
the looks' rows it prints RL-244 §E's sentence 4 verbatim (RLD:30159, 30162): "The steps for reading that test
were simplified on 4 December 2026, before either look was read. The test and its date did not change." Text:
OUTLOOK-INCLUSION-SHELLS.md §4.
Each block's release record and date: Appendix E, Table E1. -->

**A minimal replay without released data.** In the repository, `python3 -m unittest
tests.independent_recompute.test_examples` runs the independent recomputation (`scripts/independent_recompute_b5.py`,
Python standard library only) on 30 worked synthetic cases, each with its expected output stated in the test. The
input of the overlap case is a list of power records, each a start time and an end time in seconds and a mean power
in watts, and a phase's start and end; its output is the phase's energy in joules (Section 4.1). Other cases cover
the timing envelope, the reported estimate and its interval, the floors, the dominance ratio, the drift screen and
the contrast with its outcome word (Sections 4.2 to 4.8). Which printed values a second computation covers is in
Appendix E, Table E4.
<!-- FACT A01: tests/independent_recompute/test_examples.py (docstring "Every E1-E19 and S1-S11 worked arithmetic
acceptance case"; test_E1_overlap: records (9.90, 10.03, 20.), (10.03, 10.16, 30.), (10.16, 10.29, 30.) and the
phase [10.0, 10.25] give 7.2 J; E2-E19 and S1-S11 by name: envelope, crossing, reported estimate, unit removal,
absolute and comparative floors, dominance, contrast, NEG-8, attribution, Holm, outcome); tests/independent_recompute/support.py:1
("Independent synthetic inputs ... no repository estimator imports"); imports of scripts/independent_recompute_b5.py
are standard-library modules only. Run on 2026-12-04 at this PR's base: "Ran 30 tests ... OK". -->

The 30 cases are listed in Appendix D.
<!-- Round 5 on PR #1030 (lead, from the Sol delta gate): the round-3 sentence listing the 30 cases moved to Appendix D,
after its opening paragraph; this pointer replaces it. -->


## References

1. A. Tschand et al. "MLPerf Power: Benchmarking the Energy Efficiency of Machine Learning Systems from μWatts to MWatts for Sustainable AI." *IEEE HPCA*, 2025, pp. 1201–1216. DOI:10.1109/HPCA61900.2025.00092.
2. Standard Performance Evaluation Corporation. *Power and Performance Benchmark Methodology*, V2.3. https://www.spec.org/power/docs/SPEC-Power_and_Performance_Methodology.pdf.
3. S. Rivoire, M. A. Shah, P. Ranganathan, and C. Kozyrakis. "JouleSort: A Balanced Energy-Efficiency Benchmark." *ACM SIGMOD*, 2007, pp. 365–376. DOI:10.1145/1247480.1247522.
4. K. N. Khan, M. Hirki, T. Niemi, J. K. Nurminen, and Z. Ou. "RAPL in Action: Experiences in Using RAPL for Power Measurements." *ACM TOMPECS* 3(2), 2018, Article 9. DOI:10.1145/3177754.
5. M. Jay, V. Ostapenco, L. Lefèvre, D. Trystram, A.-C. Orgerie, and B. Fichel. "An Experimental Comparison of Software-Based Power Meters: Focus on CPU and GPU." *IEEE/ACM CCGrid*, 2023, pp. 106–118. DOI:10.1109/CCGrid57682.2023.00020.
6. C. Niu, W. Zhang, J. Li, Y. Zhao, T. Wang, X. Wang, and Y. Chen. "TokenPowerBench: Benchmarking the Power Consumption of LLM Inference." *AAAI* 40(38), 2026, pp. 32582–32590. arXiv:2512.03024.
7. J.-W. Chung et al. "The ML.ENERGY Benchmark: Toward Automated Inference Energy Measurement and Optimization." *NeurIPS Datasets and Benchmarks Track*, 2025. arXiv:2505.06371.
8. Z. Li et al. "Prima.cpp: Fast 30-70B LLM Inference on Heterogeneous and Low-Resource Home Clusters." *ICLR*, 2026. arXiv:2504.08791.
9. O. Basit, Y. Liu, Z. J. Kong, and Y. C. Hu. "DualScale: Energy-Efficient Disaggregated LLM Serving via Phase-Aware Placement and DVFS." arXiv:2602.18755, 2026.
10. A. Benazir and F. X. Lin. "Benchmarking and Characterization of Large Language Model Inference on Apple Silicon." *POMACS* 9(3), 2025, pp. 1–26. DOI:10.1145/3771563.
11. K.-D. Lange. "Identifying Shades of Green: The SPECpower Benchmarks." *IEEE Computer* 42(3), 2009, pp. 95–97. DOI:10.1109/MC.2009.84.
12. B. Ruf and M. Detyniecki. "The Cost of Context: Profiling the Energy Footprint of Input Tokens in Large Language Models." *HotCarbon '26*, 2026.
13. B. Ma, A. Afzal, J. Eitzinger, and G. Wellein. "The Illusion of Power Capping in LLM Decode: A Phase-Aware Energy Characterisation Across Attention Architectures." arXiv:2605.11999, 2026.
14. J. Saad-Falcon, A. Narayan, et al. "Intelligence per Watt: Measuring Intelligence Efficiency of Local AI." arXiv:2511.07885, 2025.
15. M. Dauner, M. Steinberg, A. Brunnert, B. Schicker, and B. Zönnchen. "Evaluating the Influence of Measurement Frequency on Energy Readings Using Intel RAPL and NVIDIA NVML." *HotCarbon '26*, 2026.
16. Z. Zhuang, Y. Li, and Z. Fan. "Pre-Registering the Detectable Effect: A Paired-MDE Budget for 4-bit Quantization Benchmarks, with a Pilot Audit." arXiv:2605.28873, 2026.
17. J. Li, Y. Zhu, B. Chen, E. K. Lee, and K. Nahrstedt. "Revisiting Disaggregated Large Language Model Serving for Performance and Energy Implications." *EuroMLSys '26*, 2026, pp. 397–406. DOI:10.1145/3805621.3807662.
18. Y. Guo and S. Joshi. "SplitZip: Ultra Fast Lossless KV Compression for Disaggregated LLM Serving." arXiv:2605.01708, 2026.
19. M. Hähnel, B. Döbel, M. Völp, and H. Härtig. "Measuring energy consumption for short code paths using RAPL." *ACM SIGMETRICS Performance Evaluation Review* 40(3), 2012, pp. 13–17. DOI:10.1145/2425248.2425252.
20. A. Georges, D. Buytaert, and L. Eeckhout. "Statistically Rigorous Java Performance Evaluation." *OOPSLA '07*, 2007, pp. 57–76. DOI:10.1145/1297027.1297033.
21. T. Mytkowicz, A. Diwan, M. Hauswirth, and P. F. Sweeney. "Producing Wrong Data Without Doing Anything Obviously Wrong!" *ASPLOS XIV*, 2009, pp. 265–276. DOI:10.1145/1508244.1508275.
22. J. R. Klein and A. Roodman. "Blind Analysis in Nuclear and Particle Physics." *Annual Review of Nuclear and Particle Science* 55, 2005, pp. 141–163. DOI:10.1146/annurev.nucl.55.090704.151521.
23. S. Williams, A. Waterman, and D. Patterson. "Roofline: An Insightful Visual Performance Model for Multicore Architectures." *Communications of the ACM* 52(4), 2009, pp. 65–76. DOI:10.1145/1498765.1498785.
24. R. Pope et al. "Efficiently Scaling Transformer Inference." *Proceedings of Machine Learning and Systems (MLSys)* 5, 2023, pp. 606–624. arXiv:2211.05102.
25. B. A. Nosek, C. R. Ebersole, A. C. DeHaven, and D. T. Mellor. "The Preregistration Revolution." *PNAS* 115(11), 2018, pp. 2600–2606. DOI:10.1073/pnas.1708274114.
26. S. Holm. "A Simple Sequentially Rejective Multiple Test Procedure." *Scandinavian Journal of Statistics* 6(2), 1979, pp. 65–70. https://www.jstor.org/stable/4615733.
27. J. G. MacKinnon and H. White. "Some Heteroskedasticity-Consistent Covariance Matrix Estimators with Improved Finite Sample Properties." *Journal of Econometrics* 29(3), 1985, pp. 305–325. DOI:10.1016/0304-4076(85)90158-7.
28. ChargerLAB. POWER-Z KM003C and KM002C technical support, with the KM003C user manual and its specifications. https://www.chargerlab.com/km003c-km002c-technical-support.

## Appendix A. Terms

| Term | Meaning (section of first use) |
|---|---|
| Prefill, decode | The phase that reads the prompt and computes the first output token; the phase that writes the remaining tokens (1.1) |
| Power record; support | One sampler output: average rail power over its own time span, the support (3.1) |
| Processor rails | CPU + GPU + neural engine power as reported by `powermetrics`; the Part 1 boundary (3.1) |
| Meter-only DC input; DC input; rest | Energy measured in the USB-C cable after the adapter; that energy plus the battery term (battery-adjusted); DC input minus rails (3.2, 6.8, 7.2) <!-- Source: RL-147 §3, e8ebbb1dd Sections 6.8 and 7.3, and the boundary names in PR #997. --> |
| Run; measured request; sampler stream | One request in its own process; the request whose energy is reported; the continuous sampler process of one run (4.1) |
| Gross energy | Energy with no idle power subtracted (4.1) |
| Held-average reconstruction | Treating power as constant within each record when sharing it between phases (4.1) |
| Fiducial bound; bracket; operative timing bound b | Largest pulse-edge displacement in one calibration capture; the opening and closing captures of a session; the session's timing bound (4.2) |
| Effective clock bound m; s; edge bound g | A run's bound on a common shift of its record trace, which includes s; the span of the bracketed wall-minus-monotonic offsets over its stream; g = b + s (4.2) |
| First-kind timing bound | Largest change in a run's assigned phase energy over the registered edge and trace movements (4.2) |
| Repeat; quad; null quad; contrast quad | Single run; four runs ordered A, B, B, A; a quad whose sides are identical; a quad whose sides are the two models (4.3, 4.8) |
| Unit; stratum; kept unit | One repeat or one quad; all units of one kind; a unit none of whose runs was excluded (4.3) |
| Reported cell; target cell | One energy per model and phase from one session; the four cells the paper reports (4.3, 5.1) |
| Attribution floor | Largest first-kind timing bound over a cell's kept runs (4.4) |
| Detection floor (absolute, comparative, operative) | Largest false difference the estimator allows between identical runs (4.5) |
| Floor gate | The larger of the two models' worse floors for a phase (4.5) |
| Dominance ratio R; R_cm; branch A, B | Corner-widened over point floor; the shared-sign replay; all twelve ratios at least 2, or not (4.6) |
| Reference workload; corpus; triplets; midpoint | Fixed drift-tracking requests and their placement in a session (4.7) |
| Drift screen; drift allowance; scaled sensitivity line | Start-versus-end reference test; the allowance added to B; the allowance scaled by energy or duration (4.7) |
| Metrology interval; decision interval | Statistical interval of d̄; the same widened by the deterministic bounds D (4.8) |
| Outcome words | Not estimable; not resolvable; unresolved; direction supported (4.8) |
| L1, L2 | Instrument result; comparative result (4.8) |
| Block; pack; session; member run; attempt | A registered set of sessions; frozen plan for one session; one armed span on the laptop, an unattended collection of a whole pack; one run of a session; one try at a session (5.2, 5.3) |
| Flag; physical hazard | Recorded code with one registered effect; a measured machine state that refuses collection (5.3) |
| Counting session; replicated | A replication session with no stop and no session-excluding condition; same outcome word and sign in every counting session (5.4) |
| Blind dry run; release event | End-to-end run writing only structure; the recorded moment after which numbers may be read (5.6) |
| Independent recomputation; second side; twin | Primary block: a second computation of the core arithmetic by separate code, with recorded collection-time judgments as inputs. Replication block: the twins, checker and reducer cross-check set against the printing program; it covers named families only and takes two named inputs from that program. BYTES: a second implementation written from the registration (5.7, 7.3) |
| Format-derived bytes b; resident size R; decode time τ; H2 coefficient ρ | BYTES regressors b, R and τ (7.1); ρ is the H2 coefficient on resident bytes per second (7.3). Part 1 uses b for a timing bound, R for a floor ratio and ρ for a rail share (3.2, 4.2, 4.6). <!-- Source: e8ebbb1dd, Sections 3.2, 4.2, 4.6, 7.1 and 7.3. --> |
| Fit set; held-out; word; active or resident | Models used to fit the lines; models whose energies those lines predict; the H1 verdict per model; the MoE answer (7.2, 7.3) <!-- Line fit: 8a5496581:joulewise/bytes_analysis.py:71–99. --> |

## Appendix B. Historical timing diagnostics

The method was developed on captures from the same laptop collected before the registered blocks, under an earlier
clock mapping that voids their energies for claim use. Re-derived under the current rate-aware mapping, one retained
pulse capture places all {{FILL: DX-012 | count of fitted onsets later than their commands}} of 59 fitted onsets after
their commands and {{FILL: DX-013 | count of fitted offsets earlier than their commands}} of 59 fitted offsets before
them, with medians of {{FILL: DX-010 | median onset lag}} and {{FILL: DX-011 | median offset lag}}. The pulses of one
capture are dependent; these statistics characterise that capture only, and the one-directional pattern has no
tested explanation, so no correction is applied and the symmetric timing domain includes it.

![Figure B1. Historical capture re-derived with the current clock method.](../figures/fig4_edge_excursions.svg)

*Figure B1. Fitted edge excursions of one historical GPU pulse capture under the current clock mapping (retained
figure of the methods draft). Historical, diagnostic only; it establishes neither phase-energy dominance nor
transfer to inference nor future coverage.*
<!-- Figure B1 source: docs/paper/figures/fig4_edge_excursions.svg, generated by scripts/paper_excursion_decomposition.py at commit 49b258d23 (2026-08-30) under anchor method powermetrics_native_second_rate_aware_set_membership_v1 (CLOCK_METHOD_V3; the rate-aware mapping landed 2026-08-18, commit 4efea1344). Provenance: docs/paper/figures/fig4-verification.md. Values for DX-010 to DX-013 must still be compared with the figure's printed values when filled. -->

## Appendix C. Fixed disclosure sentences

These are the registered fixed sentences, printed from the literals the disclosure producer uses (`joulewise/b5_analysis/disclosures.py`), so that each is verbatim; only the first letter is capitalized and a closing full stop supplied. X, Δ, k and S are filled where a sentence is used. Internal labels stay in the sentence and are glossed in brackets after it. The registered sentences say "window"; the body says "session" for the same thing. A sentence marked "not triggered" has a condition that did not occur in the primary block; it is listed so that the inventory is complete. The body prints a sentence in these words, or paraphrases it and cites its label here.

- *Conditionality*: "These numbers are conditional on a window that passed the registered physical-hazard checks at arm and kept at least 5 of 10 units per stratum after the registered exclusions; the kept units of each cell are printed beside it."
- *Single window*: "The units of this cell were measured in one window; the interval covers variation within that window, not between days or windows. The repeats and quads are modelled as independent units; that is an assumption (D-179 dependence caveat)." [D-179: the registered dependence caveat]
- *Attribution floor*: "Phase-edge timing alone could move the energy assigned to this phase of a single request by up to X J. The average of that bound over the kept members is already inside the interval, as part of B; X itself is not added. The bound says how far the assigned energy moves when power is taken as constant within each sampler record; it is not a bound on the physical energy of the phase."
- *Gross energy*: "Phase energy is gross: it includes the machine's baseline power over the phase, and the 8B phase lasts longer, so part of the difference is baseline power times the extra duration."
- *Cross-window agree/differ (agree)*: "GAMMA's and the floor window's estimates agree within their within-window intervals (difference Δ J)." [GAMMA: the contrast session]
- *Cross-window agree/differ (differ)*: "GAMMA's and the floor window's estimates differ by Δ J, more than their within-window intervals cover; the reported intervals understate between-window variation, which includes different interleaving and thermal history." [GAMMA: the contrast session]
- *Decision interval against the floor* (not triggered in the primary block): "The estimate exceeds the floor, but its decision interval reaches below the floor."
- *Leave-one-quad-out magnitude* (not triggered in the primary block): "Leaving out quad k moves the estimate by X J, more than a quarter of the floor; the direction, the floor status and the multiplicity decision are unchanged."
- *Order*: "Every quad ran 1.7B, 8B, 8B, 1.7B in that fixed order; the order was not randomized, and the p-value assumes the quad differences are independent."
- *Floor transfer assumption*: "The shared onset and offset edge treatment calibrated on floor blocks transfers unchanged to the consuming contrast at the same block timescale."
- *Floor transfer limit*: "The historical corpus records bounds, not realized member-level boundary errors."
- *Separate windows*: "The 1.7B and 8B reported cells were collected in separate windows in a fixed order; their difference is not a comparison (claims ladder: forced order stays below L2)."
- *Short prefill*: "The 42-token prefill of the decode workload is shorter than one power record and could not be resolved; as registered, no p42 value is reported." [p42: the 42-token prefill of the decode workload]
- *Dominance*: "R is a point diagnostic with no interval; 'independent' names the independent-corner component."
- *Phase attribution*: "Phase attribution is reported without a measured instrument phase-accounting check."
- *Fixed prompt*: "The decode contrast uses one fixed prompt; no prompt-population generality is claimed."
- *A hazard not read at arm* (not triggered in the primary block): "At this window's arm the [clock, battery, thermal, contention, disk] check returned no reading and did not refuse; the monitor measured it during the window."
- *Monitor cost*: "The hazard monitor ran on efficiency cores at background priority during collection, and the whole-machine meter's reader at ordinary priority; their CPU share is disclosed and was not subtracted."
- *Lost midpoint* (not triggered in the primary block): "The midpoint reference was lost, so drift inside this window that reverted by its end was not measured; the drift allowance uses the start and end references only."
- *Battery temperature* (not triggered in the primary block): "Stage S warmed by X K without levelling off; the window's NEG-8 screen [passed/failed], and the reported numbers rest on that screen, not on this reading." [NEG-8: the drift screen of Section 4.7]
- *Whole-machine boundary*: "Whole-machine DC input plus the battery term, measured at the USB-C input; the adapter's AC-to-DC loss is not included."

One registered sentence above says "block" for a quad (*Floor transfer assumption* [block: a quad]); the body says "quad".

Part 2 (BYTES) registered sentences:

- *BYTES dense models:* "Dense held-out models test linearity over the format-derived bytes range; their small
  rival splits do not identify the hypothesis."
- *BYTES per-token label:* "512 decode forward passes, one of which yields no returned token."
- *BYTES known-bytes stream test*, replaced (lead's round-5 decision on PR #1005, 2026-12-04, ruling id
  pending; docs/bytes/DEVIATION-LOG.md): the registered sentence "The test identifies memory-traffic energy on
  a boundary, not whether it is the memory controller, the fabric or the GPU waiting on memory; on rest it does
  not separate the memory chips from power conversion and fans." is printed in Section 3.3 as "This contrast
  measures the response to an address-reuse change at the stated boundary. Physical traffic and the
  contributions of individual components were not measured."
- *BYTES ordering* (registration §11): "predictions were committed before the held-out energies were
  unblinded", not "before they were measured".
- *BYTES label offset*, printed with Table 10 (registration §9): "δ has not been measured (block-6 M13);
  its structural bound is one sample period plus the poll round trip, 22 to 25 ms on the recorded 50 SPS
  streams; and the sensitivity dβ_j/dδ = Σ_i A_ji × (P_before-start,i − P_before-end,i) / T_i is printed in
  J/GB per ms, so a later measurement of δ applies without a new rule." [block-6 M13: the replication
  design's measurement of the meter's phase edges]
- *BYTES without-assisted line below the minimum* (registration §6): "below the registered minimum of 5
  units".
- *BYTES pass-2 thermal line* (registration §21 item 3): "member-hull OS window (pass-1 registered window)".

Part 2 (BYTES) sentences fixed by research-lead rulings made blind to every held-out value of the registered sessions (RL-92 and
RL-201 before any held-out row was read; RL-235 before the stage-2 release). Section 7.5 prints each where
its condition holds:

- *Llama-3.3-70B mark*, in the captions of Tables 7 to 10 (RL-201 §3.4) and of every later table that names
  the model: "† Per-request decode durations
  of this model's pass-1 session were read and published before the stage-1 commitment (deviation
  BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the registered families."
- *No H1 word*, the Table 9 note (RL-92): "no H1 word; the reason column says whether the model's rows were
  withheld-missing or its passes refused."
- *Family size* (RL-201 §2.1): "The registered family size, 21 checks per boundary, is unchanged."
- *No model without a pass* (RL-201 §2.3): "Every held-out model had at least one computed pass at every
  boundary, so the labelling rule of deviation BY-LABEL-1 applied to no real model."
- *No answer*, in Section 7.5, the abstract and the conclusion (RL-201 §2.2): "no answer (⟨k⟩ of the three
  MoE models had a point)" and "no active-or-resident answer at ⟨boundary⟩".
- *Agreement stop* (RL-235 §4.2): the paragraph of Section 7.5 beginning "The first stage-2 comparison
  stopped".

Part 2 (BYTES) sentences fixed by two research-lead rulings on branch texts drafted before the outcome:
RL-239 (2026-12-04), made after the ruler had read the released stage-2 outputs, and its amendment RL-243
(2026-12-04), by a research lead who had not read them; the reviews that prompted both had not seen them.
Each narrows a claim and changes no word, estimator, threshold, population or decision rule:

- *Envelope* (RL-239 item 3): the term is defined once, at first use, in the caption of Figure 4. Later
  explanatory text says "envelope", and registered sentences keep "prediction interval".
- *Words `bytes`, `resident` and `time`*, branches 6.5.W1, W2 and W3, after their first sentences (RL-239
  item 2, as amended by RL-243): "The word is a predictive comparison of three frozen lines fitted on three dense models. A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), so the word does not identify which physical traffic sets the energy."
- *Word `neither`*, branch 6.5.W5 (RL-239 item 2): "No registered line predicts this model's energy per pass within the registered uncertainty. The log ratios (⟨log ratios⟩) give the size and direction of each miss."
- *Answer `active`*, branch 6.5.A1, after its first sentence (RL-243, replacing RL-239's text): "The registered answer is therefore `active`. The answer records the resident-size line's overprediction on all three MoE models. It does not by itself show that the bytes line succeeded: ⟨for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss⟩. The registered rule checks the resident pattern first, so it prints `active` whether or not the bytes line also misses."
  Only where the record shows the bytes envelope wholly below the measured interval for all three MoE models
  at that boundary, there (branch 6.5.A1b), in "What the answer says" and wherever the abstract or the
  conclusion quote the answer (RL-243): "At this boundary the bytes line also underpredicts all three MoE models: each measured interval lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither line predicts these models within the registered uncertainty."
- *Answer `resident`*, branch 6.5.A2, after its first sentence (RL-239 item 2): "The registered answer is therefore `resident`. The answer records the bytes line's underprediction. It does not by itself show that the resident line succeeded; ⟨the same misses⟩."
- *The registered comparison*, Section 7.5 (RL-243): "The registered comparison is read on the three MoE models: their words, one model at a time, and the active-or-resident answer below. It is a comparison of predictions, not a test of mechanism."
- *Withdrawn endings*, Section 7.5, once after the branch list (RL-243): "The interpretive endings first drafted for the `bytes`, `resident`, `time` and `neither` words and for the two answers were withdrawn on 4 December 2026 after review. Five were withdrawn by a ruling whose author had read the released outputs, and the sixth by a reviewer who had not; the withdrawn sentences are quoted in the deviation log."

Later on 2026-12-04, decisions by the lead who wrote RL-239, and who had read the released outputs, on an
independent review of Section 7 that had not seen them narrowed three more Part 2 texts, again changing no
word, estimator, threshold, population or decision rule: branch 6.5.W5 adds when a log ratio is undefined;
branches 6.5.H1 and 6.5.H2 print ρ's signed interval and the registered criterion beside the flag and read ρ
as a fitted association; and the new branch 6.5.F1 prints the analysis's refusal, "H1 requires complete fit
cells", where the fit lines are incomplete. The deviation log records them.
<!-- Review of PR #1005 (Sol, 2026-12-04), findings 5, 6 and 9; lead's round-3 decisions, 2026-12-04 10:10 PST;
docs/bytes/DEVIATION-LOG.md, the last row (ruling id pending). Round 3's 6.5.A1b gate (finding 2) is replaced
by RL-243's conditional sentence, listed above. RL-243: origin/audit/2026-11-10-fable at 3c04907f3,
RESEARCH-LEAD-DECISIONS.md from line 29694. The verbatim ruled texts and their placeholder substitutions are
in docs/paper/paper1/drafts/rl239-branch-template.md. -->

## Appendix D. Estimator derivations, design rationale and synthetic examples

The worked examples, derivations and design rationale for Section 4, subsection by subsection. Every example is
synthetic and is not a result; the definitions they illustrate are in Section 4.

The 30 cases of the minimal replay (Evidence and code availability) are the worked examples E1 to E19 and S1 to S11, one test each, as the test module's docstring lists them ("Every E1-E19 and S1-S11 worked arithmetic acceptance case").
<!-- Round 3 on PR #1030, gate item 2 (gate §6, head line 1182: no inventory for the 30 cases). Source: the FACT A01
comment in Evidence and code availability, which prints the docstring and the run's "Ran 30 tests ... OK" of
4 December 2026; docs/run_reports/2026-12-04-paper1-release-timeline.md, T2. The writer re-ran the module at the
round-3 head (round-3 run report). Round 5 on PR #1030 (lead, from the Sol delta gate): moved here from Evidence and
code availability, which keeps a pointer; the move changed "The 30 cases" to "The 30 cases of the minimal replay
(Evidence and code availability)", because the paragraph that introduces the 30 cases stays there. -->

### D.1 Overlap example and historical minimum record support

*Synthetic example:* a phase runs from 10.00 s to 10.25 s; record 1 covers
9.90–10.03 s at 20 W (overlap 0.03 s, 0.60 J); record 2 covers 10.03–10.16 s at 30 W (0.13 s, 3.90 J); record 3
covers 10.16–10.29 s at 30 W (0.09 s, 2.70 J); the phase energy is 7.20 J. Figure 1a illustrates the rule and the
effect of moving an edge.

The fixed-edge enclosure (exploratory analyses at the end of Part 1's results) for the same records is [3.90,
10.40] J. Only record 2 lies wholly inside
the phase (3.90 J); records 1 and 3 straddle its edges and add their whole energies, 2.60 J and 3.90 J, to the
upper end. The held-average value, 7.20 J, lies between the two ends.

Historical captures on the same laptop showed the cutoff biting on short phases
({{FILL: DG-067 | historical count of short prefill phases that crossed only two records}} of
{{FILL: DG-068 | historical population size}} for a 1.5-billion-parameter model; {{FILL: DG-136 | historical count of identifiable phases for a 7-billion-parameter model}} of
{{FILL: DG-135 | its population size}} passed), which is why the prefill workload uses a 2,048-token prompt.

### D.2 Calibration rationale and timing-bound examples

The 59 commanded pulses of a calibration capture (Section 4.2) run on a fixed schedule of varied gaps, chosen so
that pulse edges do not repeatedly align with the sampler's cadence. Automatic network time correction is
disabled during collection, and a clock step is a physical hazard that refuses the affected data (Section 5.3).

If the displacements of the 59
pulses were independent draws from one distribution, their maximum would exceed that distribution's 95th
percentile with probability at least 0.95 (since 1 − 0.95⁵⁹ ≥ 0.95); pulses of one capture are not independent,
so this is a design rationale, not a demonstrated coverage.

*Synthetic example:* opening 40.0 ms, closing 30.0 ms, s_bracket 14.531 ms gives b = 40.0 + 14.531 =
54.531 ms.

Because power is never negative, assigned energy cannot rise as the start edge moves later or fall as
the end edge moves later, so the extremes lie at the four edge corners, each evaluated over the trace shift.

*Synthetic example:* b = 45.6 ms and s = 0.4 ms give g = 46 ms; with m = 2 ms, a start-edge record averaging 40 W
and an end-edge record averaging 10 W, moving the start 46 ms early and the end 46 ms late adds
0.046 × (40 + 10) = 2.30 J, and shifting both a further 2 ms early adds 0.002 × (40 − 10) = 0.06 J: the bound is
2.36 J. When a displaced edge crosses into a neighbouring record this closed form is only an approximation; the
registered quantity is the exact maximum.

### D.3 Reported-cell weights and interval example

The weights of the mean (Section 4.3, item 1) are fixed by design, because 10 of the 50 runs are repeats and 40
are quad members; with all units kept this equals the plain mean of the 50 runs.

*Synthetic example (all units kept):* repeats with mean 10.0 J and s_r = 0.2 J, quad means with mean 10.2 J and
s_q = 0.18257 J give m = 10.16 J, √V = 0.047889 J, h = 2.262157 × 0.047889 = 0.10833 J; with B = 0.060 J the
interval is [9.9917, 10.3283] J.

### D.4 Detection floor: corner enumeration, small-sample guard and example

The corner-widened floor of Section 4.5 is found over all 2ⁿ corners of the box of values, enumerated exactly;
the program refuses above 16 units rather than approximate. The point floor is a convex function of the values,
so its maximum over the box lies at a corner.

The small-sample guard g(n) = √(9/(n − 1)) is, for example, 1.0607 at n = 9 and 1.5 at n = 5; the factor is
undefined below five, which is why each stratum needs five kept units.

*Synthetic example:* ten repeats with s = 0.2 J and largest deviation 0.4 J give a prediction of
2.262 × 0.2 × √1.1 = 0.4745 J, the point floor. Ten null-quad differences with mean 0.04 J and s = 0.0966 J
give a point floor of 0.2692 J. With widths of 0.05 J per repeat and 0.30 J per quad, take 0.5730 J and
1.0349 J as illustrative corner-widened floors for D.5. Computing those floors requires the individual repeat and quad values (Section 4.5). <!-- Source: e8ebbb1dd, Appendix D.4 and Section 4.5. -->

### D.5 Dominance threshold and example

For R (Section 4.6), a threshold merely above 1 would let any positive timing width decide the answer, so the
registered threshold is a doubling.

Using the illustrative corner-widened and point floors before the small-sample guard and drift allowance,
the absolute R is 0.5730 / 0.4745 = 1.21 (fails) and the comparative R is 1.0349 / 0.2692 = 3.84 (passes).
<!-- Ratio definition: e8ebbb1dd, Section 4.6. -->

### D.6 Drift bound and scaled sensitivity line

**Drift bound.** From the clean corpus energies (the first twelve valid corpus runs in committed order, or all of them when fewer remain; at least ten
required in the primary block and six in the replication), with n_s surviving start references and n_e surviving end references, U_j the mean of the
corpus's j largest values and L_j the mean of its j smallest,

  bound(n_s, n_e) = max( max(U_{n_s} − L_{n_e}, U_{n_e} − L_{n_s}), t × s × √(1/n_s + 1/n_e) ).

The first term is the widest gap two means of those sizes could show if drawn from the corpus itself; the
second is a 95% repeatability bound for a difference of two means when nothing drifts.

**The scaled sensitivity line.** The allowance is measured on reference requests of a few tens of joules and
added, unscaled, to phases that may be much larger and longer. Whether drift transfers in proportion to energy
or duration is unmeasured. That is why each replication cell also prints the scaled sensitivity line defined in
Section 4.7.
*Synthetic example:* an allowance term of 0.49 J, E_ref = 37.0 J, T_ref = 4.0 s and a cell of 300 J over 9.0 s
give a factor of max(1, 8.108, 2.25) = 8.108 and a scaled term of 3.97 J.
In Part 2 the same scale is part of the registered estimator (Section 7.3), because the drift-transfer test, which
had no written pass criterion, established no pass before BYTES collection. That test runs a long BYTES workload
at a session's start and at its end, each alternating with the small reference request, and sets the workload's
start-to-end change against the reference's; a pass would have let the allowance apply unscaled (Appendix J.3).

### D.7 Contrast descriptive estimates

Beside each contrast two **registered descriptive estimates** are printed and decide nothing: the 8B-to-1.7B
ratio of phase energies, exp(mean of ln(B-side mean / A-side mean)) with its t interval and without the recorded
bounds; and d̄ per token (÷ 512 output tokens for decode, ÷ 2,048 prompt tokens for prefill). Phase energy is
gross, and the 8B phase lasts longer, so part of any difference is baseline power times the extra duration.

## Appendix E. Release timeline, event and attempt ledgers, reader map and arming chronology

This appendix supports Sections 5.8 and 8.1. Table E1 is the timeline of the three blocks. Table E2 is the event
ledger: the decisions and reads that changed what could be known or what was counted, in date order, with its last
row filled from the records it names. Table E3 is the layout of the attempt ledger, filled the same way. Table E4
maps each results table to the record it is printed from and the check behind it. Table E5 records what armed each
collection. Each entry cites the section of this paper that states it; the records behind those sections are named
in the comment after each table.

### E.0 Changes to this manuscript after the primary release

<!-- Standing rule (RL-47 A-1 as RL-50 narrowed it and RL-246 §1.1 amends it, verbatim): "The dated list of changes
made to this manuscript after the primary release lives in Appendix E, under the heading "E.0 Changes to this
manuscript after the primary release". Every later seat that changes the manuscript adds its own clause to that
list in the same commit, when RL-50's test says a clause is owed. Each clause says what its writer had read.
Section 1.2 carries the pointing paragraph below and no dated clause." The two paragraphs below and their comments
are Section 1.2's, moved byte for byte (RL-246 §1.1); the condensation's clause follows them. -->

The registrations fixed the counting and exclusion rules, estimators and specified fixed sentences before the
data they govern. Dated errata, interpretations and analysis-code changes are disclosed in Section 5.5.
The draft's additional branch prose was written before release, at commit `a1a5029fb`, after primary collection;
the blind draft is tagged `paper1/blind-draft-2026-10-27`. Everything changed after the primary release was changed by seats that could know the primary block's result. On 10 and 11 November 2026, statements of fact about the method and several branch glosses were corrected (`CORRECTIONS-2026-11-10.md`). On 11 November 2026, the sections were reordered with their text unchanged and the contingent subtitle was removed (`OUTLINE-MAP-2026-11-11.md`), Section 8 was rewritten from the project record, and the primary-block placeholders that the re-derivation table covers were filled from it, with the result sentences the fill required (`REDERIVATION.md`). On 12 and 13 November 2026, before the replication release, the primary block's statements and tables were made consistent across sections (`72ec92891`, `2fb76900a`, `5a8ea8e38`); after that release, on 13 November, the replication's results were filled (Sections 6.7 and 6.8; `bced84e11`), and on 21 November a stale sentence on its release was corrected (`82b93c157`). On 22 November 2026, before the BYTES release, the framing of the abstract and Section 1 around workload structure was revised (`2c6da31fa`) and the BYTES text ruled before release was entered (`4b37c470c`). On 4 December 2026, by a seat that had read no BYTES result, Section 4 was condensed around Figure 1 and a decision table (Table 12), with worked examples, derivations and design rationale moved to Appendix D; in response to internal review, Section 4 gained a table of the timing elements (Table 13) and the limits of the fixed quad order, Section 6 was retitled with its estimand stated, reader-facing interpretation was added to Sections 6.3 to 6.8 and a new Section 6.9, and two analyses specified after review, the enclosure of the assigned energies and the drift sensitivity of the contrasts, were placed in one labelled exploratory block at the end of Part 1's results. The registered sentences are unchanged, and the two exploratory tables are placeholders until they are run on released data. On 4 December 2026, after the BYTES release and before any BYTES result was filled, the release timeline (Section 5.8 and Appendix E), the bounds of Section 8 with the declaration of AI use, and the design-only outlook of Section 10 were written by a seat that had read no BYTES result. Each block's energies stayed hidden until its own recorded release, those of BYTES in two stages, with the exceptions that Section 5.8 lists;
the independent recomputation uses recorded collection-time judgments as inputs (Section 5).
<!-- FACT H03: R2P P3/P5/P7; RL-1/RL-5; LEAN-COVERAGE-AUDIT.md §4. Later clauses under RL-47 A-1's standing rule
(RLD:2066-2069): merge commits on main that changed paper1.md, dated by `git log --first-parent` (Pacific time);
replication release 2026-11-13 18:54:56 PST (`66469ccf4`, RUN_STATE item 312); BYTES release (event B) 2026-12-03
(`8a5496581`, RUN_STATE item 710). `5a301bd45` (2026-11-17) changed source comments only and gets no clause. -->
<!-- Merge of main `c48502ded` (PR #999) into PR #998, 2026-12-04: both PRs appended a 4 December clause to the
paragraph above. PR #999's text is kept verbatim, including its closing clause ("Each block's energies stayed
hidden until its own recorded release, ..."), which replaces PR #998's "Energies stayed hidden until a recorded
release;". PR #998's clause sits before PR #999's 4 December clause (review of PR #998 round 2, R9). -->

On 4 December 2026, in response to internal review, a writer seat that had read no BYTES result and no measured
value beyond those already printed in this manuscript reorganised Section 2 by evidentiary question; gave Section
3.2 a boundary and uncertainty table (Table 16) and Section 3.3 a qualifier beside its prescribed sentence; added a
validity table (Table 14) and an instrumentation-contract table (Table 17) to Section 9; narrowed the meter timing
wording of Section 7.3 and qualified the boundary sentence of Section 7.2; and, at the lead's instruction, gave the
conclusion the scaffold's wording on allocation and on what another counter needs. No result, estimator, threshold,
population or fill slot changed.
<!-- RL-47 A-1 standing rule (RLD:2056-2069): PR #997's own clause, kept as its own paragraph so that it merges
beside the clauses that PRs #998 and #999 append to the chronology above. Sol review of PR #997 round 2, LOW-3. -->

On 5 December 2026, under the research lead's ruling of 4 December 2026, a writer seat that had read no BYTES result condensed the main text to about 12,600 words. It moved the registered disclosure tables, the labelled lines and the detail of the method, design and automation to Appendices E to K byte for byte; installed the abstract's Part 1 summary, the introduction's preview and the conclusion's first paragraph from that ruling; and added Tables 18 to 20, Table S10 and Appendix L, with the place of Figure 8 reserved. It also made the ruling's corrections of wording, among them the title, the name of the second implementation, the statement of what the replication's consistent sign shows and the place of the phase-attribution sentence; condensed Tables 12 and 13 in the main text, with their full forms in Appendix F; and moved two digests from table captions to Appendices F and I. No registered estimate, interval, outcome word or fixed sentence changed. The ruling's author had read the released Part 1 values this manuscript prints and no BYTES result. The writer had read the same Part 1 values, the rulings, the registrations and the code, and of BYTES only the design and the known-bytes contrast that Section 3.3 prints; it read no held-out energy, word or answer. Appendix L was computed in a separate change, with no data input, from the values that Tables 2, 3 and S5 print.
<!-- RL-246 §1.1's clause, adapted: the date is the condensation's; "and added Tables 18 to 20, Table S10, Figure 8
and Appendix L" became "added Tables 18 to 20, Table S10 and Appendix L, with the place of Figure 8 reserved",
because the figure is drawn later by the lead (RL-246 §7.5). Appendix L was built in PR #1018 (RL-246 §7.4) and
brought into this file by the condensation PR (lead, round 2 on PR #1030); its inputs are those PR #1018's run
report (docs/run_reports/2026-12-04-p1-operating-characteristics.md) states. The third sentence and the writers'
reading are added because the standing rule asks each clause to say what its writer had read. When Figure 8
lands, its PR adds its own clause. -->

### 5.8 Release timeline: what could be read, and when

The three blocks were released separately, and BYTES in two events. Appendix E gives, for each block, its
registration, the analysis as fixed before release, what its comparison of two computations covered, its recorded
departures and its release (Table E1); the dated event ledger of decisions, reads and their entry in the record
(Table E2); the layout of the attempt ledger (Table E3); and, for each results table, the record it is printed from
and the check behind it (Table E4).

What could be read before a release differed by block. During every collection only structure was released
(Section 5.6). Before the primary release on 8 November 2026, analysis status and reason words were read under a
structural ruling (Section 5.6). The replication stayed blinded until its own release on 13 November 2026, after
the primary release (Section 5.6). BYTES held-out energies from the registered sessions were masked and released
in stages, with a disclosed precommitment timing exposure; two earlier check sessions, before the registration was
sealed, measured BYTES models without blinding (Section 8.3). The fit set's factors were released inside the analysis at stage 1, and on
12 November 2026 the predictions and the stage-1 summaries were committed to the public records branch before any
held-out row was admitted (Section 7.3). The held-out factors were then released to the programs only, inside
custody, and the stage-2 release record was pushed on 3 December 2026; when that release was called, no held-out
energy from the registered sessions had been read by any person or agent. The timing exposure came earlier, in raw session records of one held-out
model's pass-1 session, Llama-3.3-70B (deviation BY-BLIND-1; Section 8.3). On 27 October 2026 an operations agent
diagnosing a thermal hazard read the timing of the thermal level relative to request ends; that read motivated the
pass-2 thermal window, which applies to fit-set sessions too. On 28 October a structural check that the new window
required read each science request's decode duration and committed it to the project record, where it has been
public since. No energy or power field of that session was read. The estimator and the manifest from which the committed lines are
computed were fixed before both reads and did not change; what the first read changed is the pass-2 window, which
decides which runs count (Section 7.2 and Table E2). Section 8.3 also states what the public stage records of
every session allowed. The rule for project seats was not to open the committed stage-1 files before the release,
and to check them by hash. On 3 December 2026, before the release, a search by one seat printed lines
of those files into that seat's log, against that rule. The lines were attribution floors of fit-set models, which
enter no interval and no word, and no held-out number was read; that seat did no further BYTES work before the
release.
<!-- FACT T01: Section 5.6 (structure only; the D5b status read); RUN_STATE item 231 (primary unsealed 2026-11-08
11:17 PST); item 312 (replication released 2026-11-13); RL-201 §4.4 (RLD:24911: "No project seat opens
`predictions.json`, `lines-summary.txt` or `stage1-summary.json` either; they are public by registration and are
checked by hash"); RL-201 §4.1 (event A public on GitHub by 2026-11-12T20:00:59Z, the receipt for the push of
the commitment's empty child `f50e80d16`, RL-243 at RLD:29735; event B on the same branch); RL-201 §5.4's
`heldout_keys` state sentence (factors released inside custody, RLD:24977); RUN_STATE item 710 (tier call text:
"No BYTES held-out number, blinded or unblinded, had been read by any person or agent when it was made"; push of
`8a5496581` at 2026-12-03T18:29:38Z); "energy" is used here because the BY-BLIND-1 durations are held-out
timing (RL-44, RLD:1768-1772: "No energy or power field was read"). The two reads, kept apart as RL-44 keeps them
(RLD:1768-1771): "on 27 October a thermal diagnosis read when the OS thermal level rose relative to request ends
(M1); on 28 October a structural check required by the pass-2 thermal ruling read each science member's decode
duration and committed it to the project record, where it has been public since (M2)"; the operations agent: RL-201
§3.2 as printed in Section 8.3 (RLD:24848). Manifest and estimator: RL-44 (a) 1 (RLD:1776-1778: "Both precede the
reads and neither has changed"); the window "applies to fit-set members too, and it was motivated by structure seen
on this held-out session" (RLD:1788-1790). The stage timestamps of every session are RL-45 (RLD:1908-1909), stated
in Section 8.3 and not repeated here. The exposure and the pass-2 window: Table E2, FACT T04 rows 1 to 3. The 3 December search: RL-235 §6 (RLD:29441-29446: a breach of RL-201 §4.4's second
sentence, not its first; "The lines were fit-set attribution floors, which are printed beside B and enter no
interval and no word"; the seat "does no further BYTES work before event B") and RUN_STATE item 696; RL-235 is
dated 2026-12-03 04:44 PST, before event B at 10:29:38 PST. Printed plainly at the lead's decision of 2026-12-04
(docs/run_reports/2026-12-04-paper1-release-timeline.md, round 2). -->

| Block | Registration and collection | Analysis fixed before release | Comparison of two computations | Recorded departures | Release |
|---|---|---|---|---|---|
| Primary (block 5) | Registration, analysis plan, flag catalog and digest inventory committed together and sealed by an independent judgment before the first arm on 8 October 2026; a second seal after prospective Erratum 1 (Section 5.3). Collected 8 to 12 October 2026 (Section 8.1). | Estimators, counting and exclusion rules and fixed sentences, sealed with the plan; the comparison bars, fixed blind before release (DLE-0); the numbers that print are the blind dry run's outputs, verified byte for byte at release (DLE-1; Sections 5.6 and 5.7). | Independent recomputation against the registered pipeline in 24 families: every compared row agreed, and one family compared no rows. Seven disclosure families are not recomputed; the values printed from them were read against the released records by a separate reader (Table S8; Sections 5.7 and 6.7). | Two seals and three prospective errata; the L9 rulings and addendum; D-188 to D-190; the logged entries from DLE-0, including the repairs r3 and r4 adopted on 7 November 2026, before release; a structural read of analysis status before release (Sections 5.5 and 5.6). | 8 November 2026, 11:17 PST, after the release check agreed and the researcher approved the unsealing; the record ties the sealed documents to the analysed sessions' harvest records and the released output (Section 5.6). |
| Replication (block 6) | Decided on 14 October 2026, before any primary-block number was seen; registration judged by two blind judges and committed before the first round; revised on 15 October 2026, before collection (Sections 5.4, 5.5 and 8.3). Collected 17 to 21 October 2026, closing with three counting sessions per pack (Sections 5.4 and 8.1). | The primary block's estimator sources, byte-identical; the replication word, before collection; the bars of registration §12.3 item 4. Which program prints and how agreement is shown were fixed after the primary release, by entries labelled as such (Section 5.4). | First program against a second side, over the second side's keys: 3,296 rows compared in 17 classes, all agreeing; 945 rows printed by the first program only and not compared; 9 classes with no compared row; the floor packs' estimators single-source (Table S9; Sections 5.7 and 6.7). | The repair r2 (§17-R13), adopted on 13 November 2026, before release; the largest difference per class not printed (Section 6.7); the plain-mean drift factor not printed, and the per-session disclosure table to follow (Section 6.8). | 13 November 2026, 18:54:56 PST, when the release record was merged into `main` (`66469ccf4`), after collection closed and after the primary release (Section 5.6). |
| BYTES | Registration first drafted and pushed on 20 October 2026, before any BYTES model's power was measured; two check sessions on 21 and 23 October 2026, not blinded and not counted, preceded its seal (Section 8.3). Committed before its first registered session and judged for each pass by reviewers blind to each other and to every energy of the registered sessions; bytes manifest frozen on 22 October 2026 and estimator digest registered on 24 October 2026 (Sections 7.2, 7.3 and 8.3). Collected 25 to 30 October 2026, all 12 sub-packs counting (Section 8.1). | The registered estimator, an independent twin written from the registration, and the agreement bar (Section 7.3). The rival lines were committed on 12 November 2026, before any held-out row was admitted (commit `569591e5…` on the protected branch `records/2026-11-bytes-stage1`, public on GitHub by 20:00:59 UTC: that is the recorded receipt for the push of its empty child `f50e80d16`; the branch was created with `569591e5` at 19:59:21 UTC). The texts for a model with no word and a boundary with no answer were ruled on 22 November 2026, before any held-out row was admitted (Section 7.5). | The analysis against its twin at every stage, under the registered bar. The first stage-2 comparison stopped with 4 of 268,086 fields above the bar, attributed to the comparison program; under the corrected program none was above it (deviation BY-AGREE-2; counts per stage in Section 7.5). | BY-BLIND-1, the two held-out timing reads of 27 and 28 October 2026 (Section 8.3 and Table E2); BY-LABEL-1, ruled on 12 November 2026 and entered on 22 November, before any held-out row was read; BY-AGREE-2, entered on 3 December 2026, before release (Sections 5.5 and 7.5). | In two events: the commitment of 12 November 2026, and the stage-2 release on 3 December 2026 at 10:29:38 PST, when the release record was pushed to the same branch (`8a5496581`), before the tier test's cutoff of 3 December 2026, 23:59:59 PST; Part 2 is therefore the full registered report (Section 5.6). |

*Table E1. Release timeline per block. Times are Pacific unless marked UTC. A release is the event named in the
last column; before it, only the reading described in Section 5.8 was permitted.*
<!-- FACT T02, by block. Primary: SEAL_RECORD.md and FACT H07 (seals, Erratum 1); arm records, first
2026-10-08 (FACT S9-02), RUN_STATE item 31 (collection closed 2026-10-12); recompute_bars.json and DEVIATION-LOG.md
DLE-0, DLE-1, DLE-3 and DLE-4 (adopted 2026-11-07), DLE-5; Table S8; RUN_STATE item 231 (Ed's unseal OK,
2026-11-08 11:17 PST, after the release check of item 229). The log holds DLE-11 to DLE-14 (2026-11-12 and 13),
after the release; Section 5.5 names them and the event ledger lists them. Replication: RUN_STATE
item 37 (2026-10-14 01:18 PDT), item 42 (cold gate by two blind judges), block6_replication_DRAFT.md:32-43
(revision of 2026-10-15), items 45 and 59 (round 1 armed 2026-10-17; closed 2026-10-21); Table S9 and Section 6.7;
§17-R13; item 312 and its correction of 2026-11-13 20:04 PST (the release time is the merge commit's own time,
18:54:56 PST, `66469ccf4`, under RL-146 "Release time" and RL-147 §4 item 2; not GitHub's 18:54:57).
BYTES: items 69 and 85 (cold gates, passes 1 and 2), Section 8.3 (manifest 2026-10-22, estimator 2026-10-24),
items 70 and 151 (collection 2026-10-25 to 30, all 12 sub-packs count); RL-201 §4.1 (RLD:24877, event A
`569591e53ffcd91efbab7a9ebaff1d580bbc78ba`, `pushed_utc` 2026-11-12T20:00:59Z), which RL-243 attributes to the
push of the empty child `f50e80d16` (RLD:29735; RUN_STATE item 291b: branch created with `569591e53` at
19:59:21Z; RL-201c item 4, RLD:29572); RL-201 §2 and §2.5 (RLD:24783-24828,
written 2026-11-22, committed before the first `heldout_rows` event); RL-235 §3 item 5 and §4.1 (RLD:29418,
29427) and `8a5496581:docs/bytes/stage2/RELEASE.md` ("zero are above bar under the comparison program at" H;
"4 of 268,086 fields were above the bar" under the pinned one); RL-201 §2.4 (BY-LABEL-1 ruled 2026-11-12);
RUN_STATE item 710 (push of `8a5496581` at 2026-12-03T18:29:38Z, before the 23:59:59 PST cutoff of RL-7 (e) as
made exact by RL-201 §5.1, RLD:24944; full registered report; docs/bytes/TIER-CALL.md). The record's commit time
is 10:29:29 PST; the push time prints, as RL-201 §4.1 directs. The digests each release record ties are printed in Section 5.6. -->
<!-- FACT T02-PRE (BYTES registration cell): draft and check sessions as Table E2 rows (P1), (P2) and (P5) (FACT
T04-PRE). "Judged blind" is scoped: the two registration reviewers were independent of each other and read no
registered-session energy, none existing at the pass-1 seal; the pass-1 text they judged cites the check sessions
(`6731d5249:docs/registrations/bytes_pack_v1.md:197,259`), and neither gate report names the status sentence (Fable
prereg audit §4; Sol prereg audit, chronology item 3). -->

| Date (Pacific) | Event | Rule in force | Affects | Seen when decided | Approval or record | Impact |
|---|---|---|---|---|---|---|
| 20 Oct 2026, pushed 15:18 UTC; last changed 21 Oct, 09:49 UTC | BYTES registration first drafted and pushed to the project's GitHub repository (public; GitHub's push log records times, not visibility) | — | Every BYTES rule | No BYTES model's power had been measured | `d1223517f`, then `91b20d7c2`, on the branch `docs/2026-10-20-bytes-registration`; manifest `99c9099d8` on `lane/2026-10-20-bytes-manifest-kv`, pushed 23:18 UTC | Fixes the question and the three predictors, every model's byte counts b and R (in the manifest pushed separately the same day), the workload, the fit and held-out split (the 8-bit model conditional on a written resolvability check: three to five runs showing that its decode phase can be identified and bounded), the cell's mean, variance, statistical half-width and interval rule, the lines and envelopes, the consistency rule, the words, the MoE answer rule and its order, pass combining, the drift-scale formula, the multiplicity divisors, and H2's fits and primary intervals; none of these changed afterwards |
| 21 Oct 2026, from 11:55 PDT | First check session: all ten models on the BYTES workload | The draft registration; a check session is never counted and uses no hidden factors | No registered cell, fit point, word or interval | Its energies, read; some are in the public record | Session `bytes-h-20261021T185555335572Z`; desk record `1b35c555e` | None directly. The rules settled after it are the next rows |
| 21 Oct 2026, 20:37 PDT (commit; the ruling's heading says 20:45) | Battery term and its edge term v added to DC input | Draft: DC input is the cable meter's energy alone | DC input and rest of every model; not the rails | The first check session's data, not blinded, as the ruling states | BAT-2 ruling `e6595ae13` | Can move DC-input and rest points, intervals and words |
| 22 Oct 2026, 01:04 PDT | Battery term entered in the registration text | As the ruling | As the ruling | As the ruling | `bba4b2695` | Record of the ruling above |
| 23 Oct 2026, from 07:47 PDT | Second check session: three of the seven held-out models, alternating with the reference request | As the first check session | As the first check session | Its energies, read; some are in the public record | Session `bytes-h2-20261023T144711843389Z`; it also ran two 12-run soaks for sizing | None directly. The drift-transfer row below uses it |
| 23 Oct 2026, 14:35 PDT | 8-bit model kept | Draft §2: kept only if the resolvability check passes | The roster; the H1 family, 21 checks per boundary instead of 18 | The first check session's runs of that model | Ruling `c99302d10`; text `c58282f87` (14:57 PDT) | One more held-out model, with its own checks and its point in every H2 fit; the H1 family is 21 checks per boundary, the draft's branch for a kept model |
| 23 Oct 2026, ruled 14:35 PDT, recorded 14:57 PDT | Drift-transfer test recorded as "pass not established" | Draft §7: the drift scale max(1, E/E_ref, T/T_ref) holds until the test passes; no pass criterion written | The drift allowance of every model | The test was computed on the second check session; the record gives the missing criterion as the ground | Ruling `c99302d10`; table `c58282f87` (14:57 PDT) | The scale written on 20 October applies to every model |
| 24 Oct 2026, to 14:09 PDT | Drift references measured over the request span (first phase start to decode end) on every boundary; estimator digest registered | Draft §7: reference energies and durations over the whole request | B on every boundary, every model | An audit of the code against the text; reference span lengths from the check sessions | `68f5b408b`; estimator `86a0185da` | Code brought to the text; can move B |
| 25 Oct 2026, 01:25 PDT | Registration sealed for pass 1, with the rules above and the others Appendix J.3 lists | — | Every BYTES rule | Both check sessions; no registered session existed | `6731d5249`; executing review `81c78f79c` | The sentence under its Status heading, "No BYTES energy has been measured, and nothing below depends on one", kept from the draft, is false of the sealed text |
| 27 Oct 2026 | BY-BLIND-1, first read: thermal timing | BYTES registration §11 item 2: clock times kept out of analysis exports, not out of raw session records | Llama-3.3-70B, pass-1 session | Structure only: when the thermal level rose relative to request ends, read by an operations agent diagnosing a thermal hazard. No energy or power | Found by a structure-only check; entered 11 Nov 2026, 00:32 PST, before the commitment (`df4c73e55`; RL-44) | It motivated the next row. Label: the model stays in the registered families, marked †, and the H1 words are also stated over the other six |
| 27 Oct 2026, 13:27 PDT | Last permitted session start moved from 2 to 5 November | Registration §5: no session may start after 2 November 2026, 00:00 PST | Which sessions may start | Collection capacity after two lost pass-1 attempts; no energy of the registered sessions | The researcher's amendment `f79798a22` | None in the event: no session ran after 30 October |
| 28 Oct 2026 | Pass-2 thermal window | Registration §21, entered before any pass-2 session | Every pass-2 science run, fit set and held out | The 27 October read; no energy | Cold gate by two blind judges (RUN_STATE item 85) | Membership: pass 1 excludes a run for thermal pressure anywhere in its member span (the full hull); pass 2 only from the member's start to its request's end, with the full-hull line printed beside. A point pooling both passes averages cells selected under two windows; the matched-window lines are pass 2 under the full hull and, labelled post hoc, Llama-3.3-70B's pass-1 session under the request-end window |
| 28 Oct 2026 | BY-BLIND-1, second read: per-request timing | As the first read | Llama-3.3-70B, pass-1 session | Each science request's decode duration, read by a structural check that the pass-2 window required and committed to the project record, public since. No energy or power | As the first read | None on the committed lines: their estimator (24 Oct) and manifest (22 Oct) predate both reads and did not change. Apart from this read, the public stage records of every BYTES session allow a held-out stage's wall time to be derived coarsely; whether anyone did is not known (RL-45; Section 8.3) |
| 30 Oct 2026, 22:04 PDT | Known-bytes reading rule revised before the test ran | The rule admitted on 30 Oct | The known-bytes test (non-claim) | A desk replay in which the admitted rule refused four of four real scans; no outcome existed | `53bcceeac`, bound by the lead's arming from it; no record line admitted it before the run | None registered: the test changes no registered number (Section 3.3) |
| 30 Oct 23:21 to 31 Oct 00:38 PDT | Known-bytes test run | The revised rule (`53bcceeac`) | The known-bytes test | — | Window `attempt-3`; cold science gate and slot fill on 31 Oct | The outcome printed in Section 3.3 |
| 31 Oct 2026 | Two corrections to the rule's text, after the data | The rule as run | How the known-bytes outcome is read | The outcome, at the cold science gate | Disposed by the lead on 31 Oct; entered as the rule's Part B, dated and labelled post-outcome, on 11 Nov (`5bbc07c65`, 00:24 PST) | The result as run stands. The rule's literal lag count for the baseline variance estimator prints beside it, with every class unchanged; the GPU edge bound becomes the larger of the rails and GPU-rail envelopes, which the harvest already used (Section 3.3) |
| 6 Nov 2026 | DLE-2: the production program for blocks 6 onward | The registered release procedure | Which program prints the replication's numbers | Before the primary release; blind to Block 5 outcomes | DLE-2, adopted 6 Nov | Reporting path; entered in the replication registration on 13 Nov (below) |
| 7 Nov 2026, before 01:22:52 PST | D5b: structural read, then correction | A structural ruling on reading analysis status | The primary block's floor resolution | Status and reason words; no measured value | Correction `c7146ebfc` (01:22:52 PST), which bounds the read; in r3 (DLE-3) | Reason mapping corrected; a disclosed exception (Sections 5.5 and 5.6) |
| 7 Nov 2026, 05:49 PST | Repair r3 | The sealed analysis | Primary-block analysis code | After collection, blind | DLE-3; merged at 05:49 PST (`68e47e1f2`) | Disclosed repair, before the release (Section 5.5) |
| 7 Nov 2026, 16:53 PST | Block 6 design audit | The replication registration as collected | Which program prints the replication's numbers and how agreement is shown | Before the primary release | `07b9f704b` | Its recommended options become the defaults of the §17 entries (RL-6 (b)); nothing entered yet |
| 7 Nov 2026, 19:12 PST | Repair r4 | The sealed analysis | Primary-block analysis code | After collection, blind | DLE-4; merged at 19:12 PST (`ab1e0098d`) | Disclosed repair, before the release (Section 5.5) |
| 8 Nov 2026, 11:17 PST | Primary release | The primary registration's release procedure | Every primary-block result | The release check's agreement (RUN_STATE item 229) | The researcher's unseal (item 231); the event written into the seal record on 13 Nov (DLE-13) | Primary values released (Table E1) |
| 10 Nov 2026 (RL-6, 18:44 PST; RL-25, on the request of 20:07 PST) | Replication §17 choices made after the primary release | RL-6 (b) | The audit's open decisions and the drafter's flags | Block 5's released outcomes; blind to Block 6 | RL-6 (b) (18:44 PST) and RL-25 (decision request 5, 20:07 PST), then the later rulings the entries cite | Each labelled "decided after Block 5 outcomes were known"; where a choice changes a printed number, the alternative prints beside it |
| 11 Nov 2026, 00:24 PST | Known-bytes rule landed | — | The known-bytes test | The outcome | `5bbc07c65`: Part A byte-identical to the rule as run, Part B the corrections, dated and labelled as settled after the data | None: Part A unchanged |
| 11 Nov 2026 (request of 00:28 PST) | The rule's admission accepted after the outcome | — | The known-bytes test | The outcome | RL-44 (c), on decision request 17: the lead's binding of 30 Oct accepted as the rule's admission | None: Part A unchanged |
| 11 Nov 2026 | BY-AGREE-1: stage 1 stopped and the cause ruled | Registration §12 agreement bar | BYTES stage 1, every fit cell | The bar's stop; the cause attributed from text and code before any value was compared; blind to every BYTES energy of the registered sessions | RL-80 (request of 06:39 PST) and RL-82 (request of 12:52 PST) | The twin corrected (a timing-bound term; flag lists). No central estimate differed: the uncertainty and disclosure fields have their own audit history |
| 12 Nov 2026 | BY-LABEL-1 ruled | Registration §11 item 4 and §15 | The label of a model with no H1 word | Synthetic campaigns; no real held-out row read | RL-92 (request of 04:55 PST), before the commitment; RL-201 §2.4 | Label only; whether it applied to a real model is stated with the H1 words (Section 7.5). Entered 22 Nov (below) |
| 12 Nov 2026, 07:33 PST | BY-AGREE-1 entered | — | The BYTES deviation log | — | `8c165af3f`; merged into the BYTES run line at 11:57:57 PST (`d7098081d`), before the commitment | Record of the ruling above |
| 12 Nov 2026, 12:00:59 PST | Commitment (event A) | The registration as committed | Every BYTES line | Fit set only | `569591e5` public on GitHub by 20:00:59 UTC (recorded receipt for the push of its empty child `f50e80d16`; branch created with `569591e5` at 19:59:21 UTC) (RL-201 §4.1; RL-243) | — |
| 13 Nov 2026, 13:23 PST | Replication §17 entries entered (§17-R0, §17-DLE2, §17-R1 to R12) | The replication registration as collected | Which program prints the replication's numbers and how agreement is shown | Texts adopted or drafted before the primary release; choices after it labelled as such | `35b94bca5` (PR #748), under RL-6 (b) | Reporting path; no entry changes the registered arithmetic (Section 5.4) |
| 13 Nov 2026, RL-142 (14:28 PST) to the merge (17:38 PST) | Repair r2 (§17-R13) | The replication registration | Replication analysis code | After collection, blind | RL-142 (ruled 14:28 PST); `6c26c8751`, merged at 17:38 PST (`76a6eba99`) | Disclosed repair, before the release (Section 6.7) |
| 13 Nov 2026, 18:54:56 PST | Replication release | The replication registration's release procedure, as its §17 entries amend it | Every replication result | Its release check | `66469ccf4` (RUN_STATE item 312, as corrected under RL-147 §4 item 2) | Replication values released (Table E1) |
| 22 to 24 Nov 2026 | BY-LABEL-1 entered | RL-92; RL-201 §2.4 | As its ruling, 12 Nov | Before any held-out row was read | Row first committed 22 Nov, 01:34 PST (`346d5ec60`); ruled text restored and amended the same morning (`54709c97a`; `27485be5f`, RL-201b); landed on the records lineage 24 Nov (`35ef91504`, PR #949) | Record of the ruling of 12 Nov |
| 3 Dec 2026, 00:38 PST | Held-out rows admitted, still masked; blinded agreement | RL-201: blinded agreement, key release and stage 2 as one desk item | The analysis and the twin | Masked rows; no person or agent read them | `44b3f1c10`, `1873d7d82`; no field above the bar (RUN_STATE item 694) | None |
| 3 Dec 2026 (admission commit 00:38:54 PST) | Held-out factors released to the programs, inside custody | As above | The analysis and the twin | No person or agent read a value | Admission commit `4ba3a373d`, committed 00:38:54 PST; RUN_STATE item 694 records the release and this commit, and gives the release no separate time (RL-201 §5.4, the `heldout_keys` state) | None |
| 3 Dec 2026, 02:38 to 04:09 PST | Held-out analysis and twin run; the stage-2 comparison held | Registration §12 agreement bar | Every held-out cell | The comparison's counts; no held-out number read | `779b068c5` (02:38 PST), `3a3ecc82c` (04:09 PST); hold at 04:09 PST (RUN_STATE item 694) | Release held |
| 3 Dec 2026 (ruled 04:44 PST) | A search printed committed stage-1 lines into one seat's log | RL-201 §4.4: no project seat opens the committed stage-1 files before the release | Fit-set attribution floors | Those lines; no held-out number | RL-235 §6; RUN_STATE item 696 (04:48 PST) | None: the lines enter no interval and no word. The seat did no further BYTES work before the release |
| 3 Dec 2026, 04:44 to 10:27 PST | BY-AGREE-2 | Registration §12 agreement bar | The comparison program only | The comparison's stop; no held-out number read | RL-235 §4 (04:44 PST); fix `4db04f215` (06:22 PST), merged at 10:27 PST (`f6304fcba`), before the release | Comparison corrected: 4 of 268,086 fields above the bar under the old program, none under the corrected one. Analysis, twin and outputs unchanged |
| 3 Dec 2026, 10:29:38 PST | Stage-2 release (event B) | RL-201 §4.1 | Every BYTES result | — | `8a5496581`, pushed 10:29:38 PST | Held-out energies released (Table E1) |
| 4 Dec 2026, 02:12 PST | BYTES multiplicity wording (RL-237, amended by RL-243) | Registration §10's pack-wide sentence and its per-boundary divisors | The error-control statement for H1 and H2 (Section 7.3) | The frozen analysis code at the release, found by a review after it | RL-237 items 1 and 2, amended in the research lead's batch review of 4 Dec, 10:20 PST (RL-243); a row in the post-release deviation log, `docs/bytes/DEVIATION-LOG.md`, on `main` from 4 Dec (PR #995), whose cells RL-243 replaces | The registered sentence stays; its divisors control separate families, with a 0.30 union bound across the six primary families. A labelled post hoc pack-wide sensitivity is separate from the registered analysis. No registered estimate or word changes. |
| 4 Dec 2026, 03:08 PST | RL-239: five branch endings withdrawn (6.5.W1, W2, W5, A1 and A2) | The branch endings, written before the outcome (paper draft `037582d69`, 27 October 2026; the registration fixes only the question, the words and the rules) | The wording of the BYTES H1 and answer sentences | The released stage-2 outputs | RL-239; its deviation-log row | Wording only: each change narrows a claim (Section 7.5) |
| 4 Dec 2026, 10:20 PST | RL-243: the sixth ending withdrawn (6.5.W3) and RL-239 amended | As the row above | As the row above | No BYTES output | RL-243; the deviation-log row, which quotes the six withdrawn endings | Wording only: each change narrows a claim (Section 7.5) |
| *Every other entry, by group: the primary block's seals and prospective errata (`SEAL_RECORD.md`), L9 rulings J1–J8 with their erratum, roster ruling and addendum (`l9-rulings/`, `L9-RULING-ADDENDUM.md`), D-188 to D-190 (`docs/decision_log.md`), DLE-0 to DLE-14 (`docs/analysis/b5/DEVIATION-LOG.md`), the replication's other §17 entries, the BYTES deviation log at the release tree and its post-release log (`docs/bytes/DEVIATION-LOG.md`)* | — | — | — | — | — | — |

*Table E2. Event ledger: the decisions, reads and entries that changed what could be known, what was counted, or
what is claimed, in date order, Pacific time. Where a decision and its entry in a record fall on different dates, each has its own row.
For each: the rule in force when it happened; the sessions, stages or code it affects; what was seen when it was
decided; its approval or record; and whether it moved sample membership, an estimate, an interval, or only a label.
The rows of 20 to 25 October give what preceded the BYTES registration's seal, including two check sessions that
measured BYTES models without blinding (Section 8.3). BYTES held-out energies from the registered sessions were
masked and released in stages, with a disclosed precommitment timing exposure (the rows of 27 and 28 October,
BY-BLIND-1). The last row is replaced by its entries in date order, each with the same columns
({{FILL: P1-DEV-LIST | dated list of every erratum, deviation, interpretation and disclosed repair with applicability and blind status: primary-block SEAL_RECORD.md (two seals, three prospective errata), L9 rulings and addenda including the 2026-10-12 J5 floor-drift correction, docs/analysis/b5/DEVIATION-LOG.md DLE-0 through DLE-14, docs/decision_log.md D-188 through D-190, replication §17 and BYTES addenda}}).*
<!-- FACT T04-PRE: the nine rows dated 20 to 25 October 2026 precede row (1) below and are numbered (P1)-(P9) here, so
that rows (1) to (33) keep their numbers. The row of 27 October 2026 on the session-start cutoff follows row (1) and is
numbered (1a): `f79798a22` (2026-10-27 13:27:39 PDT, `docs/registrations/bytes_end_date_amendment_2026-10-27.md`);
draft cutoff `d1223517f:docs/registrations/bytes_pack_v1.md:86`; two lost pass-1 attempts as the ground (Sol prereg
audit, after-seal item 1); no session after 30 October (Table E1). Fix round 1 (cold check C6, C8, C11, C13, C14 and
smaller points): (P1) times cut to the minute, 09:49 UTC; (P1) wording of the fixed items and the manifest record;
(P3) ruling heading 20:45 PDT; (P5) soaks, RUN_STATE item 68; (P7) outcome first recorded at `c58282f87` 14:57:38 PDT. Lead's rulings of 2026-12-11 on the two blind prereg audits (Sol, 44 rules;
Fable, 48 rules) and FACTS.md (check sessions); no check-session energy value was opened for this text.
(P1) `d1223517f` (committed 2026-10-20 08:18:46 PDT), `91b20d7c2` (2026-10-21 09:49:57 UTC); push times from
GitHub's push log (Fable audit §0: branch created 15:18:49 UTC; head pushed 09:49:59 UTC);
`bcd70a273:docs/process_traces/2026-10-20-magistrate-6cff3515/RECORD.md:27-28` ("pushed as
`docs/2026-10-20-bytes-registration` d1223517f"). Identity: estimator functions `line`, `predict`, `freeze_lines`,
`h1_point`, `active_or_resident`, `_weighted`, `_registered_estimate`, `estimate_phase_energy`, `deviation` are
byte-identical between `cbae6f239:joulewise/bytes_analysis.py` (2026-10-15) and `86a0185da:joulewise/bytes_analysis.py`
(SHA-256 18582818…0a71), checked by AST source comparison on 2026-12-11. (P2) Session id (start 2026-10-21T18:55:55Z);
`1b35c555e` (19:07:35 PDT); non-claim rule `ce6e141f0:configs/campaigns/bytes_mac_check/README.md:5,26` ("never claim
data"; "Non-claim receipts never use blinding keys"), added 2026-10-20 15:02 UTC, before the session; sealed text
cites it, `6731d5249:docs/registrations/bytes_pack_v1.md:197`. (P3) `e6595ae13:docs/process_traces/2026-10-22-forward/BAT-RULING.md:9-10`
("BYTES is not registered and has no data"; "Nothing here is blinded"; "non-claim BYTES check session H"). (P4)
`bba4b2695` (2026-10-22 08:04:05 UTC = 01:04 PDT). (P5) Session id (start 2026-10-23T14:47:11Z); sealed text
`6731d5249:docs/registrations/bytes_pack_v1.md:259`. (P6) `c99302d10:docs/process_traces/2026-10-23-magistrate-786c0858/BYTES-P0-RULINGS.md:5`
(ruling 1, "8B-8bit: kept"); draft condition `d1223517f:docs/registrations/bytes_pack_v1.md:53`; sealed `6731d5249:…:57`;
`c58282f87` (14:57:38 PDT). (P7) Same ruling, line 7 ("computed at the desk from BY-H2"; "No rerun, and no invented
pass threshold"); draft scale `d1223517f:…:128`; sealed outcome `6731d5249:…:259`, reason `c58282f87:…:265` ("specifies
no numerical pass criterion; none is invented"). Whether the ruler had seen the comparison is not recorded (Fable
audit §4). (P8) `68f5b408b` (FIX-416-A, 11:33:09 PDT), `86a0185da` (FIX-416-C, 14:09:12 PDT); Sol audit row 14 and
Fable S7. (P9) `6731d5249` (01:25:45 PDT); `81c78f79c`; status sentence at `d1223517f:…:3`, `6731d5249:…:3` and
`8a5496581:…:3`. -->
<!-- FACT T04, by row. Commit times are committer times in Pacific time from `git log`; a push time prints where
RL-201 §4.1 makes it controlling (rows 19 and 29). (1) RL-44 (RLD:1768-1772: M1 on 27 October, "a thermal diagnosis
read when the OS thermal level rose relative to request ends"; RLD:1797-1810: the BY-BLIND-1 row); the operations
agent: RL-201 §3.2 as printed in Section 8.3 (RLD:24848); `df4c73e55` (2026-11-11 00:32:57 PST). (2) RUN_STATE item
85 (2026-10-28: "Registration §21 ... pass-2 science members get `thermal.os_level_nonzero` on [hull start, request
end], with the full hull printed beside"; cold gate "Fable and Opus, blind"); item 82 (thermal council round 2, ruled
for s5-p1: the registered result plus a labelled post hoc "request-end OS-window sensitivity" on [member start,
request end]); RL-44 (RLD:1788-1790: "applies to fit-set members too, and it was motivated by structure seen on this
held-out session"). (3) RL-44 (RLD:1769-1771: M2, "a structural check required by the pass-2 thermal ruling read each
science member's decode duration and committed it to the project record, where it has been public since"; RLD:1776-1778:
"Both precede the reads and neither has changed"); RL-45 (RLD:1908-1909: one timestamp per session stage, "from which
the wall time of a held-out stage can be derived coarsely, for every session ... Whether anyone derived it is not
known"). (4)-(6) Section 3.3 and its sources; the reading rule at `d7098081d`, landing header item 3 ("the two
rule-text corrections from the cold science gate, as the lead disposed them on 2026-10-31. They are dated and
labelled as settled after the data existed"), item 2 (window `attempt-3`, 23:21 PDT 2026-10-30 to 00:38 PDT
2026-10-31) and its history (`53bcceeac`, 2026-10-30 22:04:16 PDT); RL-201 §1.3. (7) DEVIATION-LOG.md DLE-2 ("The
production program for blocks 6 onward"); block6_replication_DRAFT.md:1433-1434 ("text adopted pre-unseal on
2026-11-06 (DLE-2)"). (8) Section 5.6 and FACT H10; `c7146ebfc` (2026-11-07 01:22:52 PST, "floor binding refusal maps
to floor_artifact_invalid (D5b)"), `4b33d26f1` (DLE-3, 01:26:31 PST). The public anchors bound the structural read
before the correction but give it no separate clock time. (9) FACT H09; `68e47e1f2` (05:49:16 PST). (10) `07b9f704b` (2026-11-07 16:53:41 PST); RL-6 (b)
(RLD:146-153). (11) FACT H09; `ab1e0098d` (19:12:50 PST). The repairs are in time order around the audit
(review of PR #999 round 2, finding 6). (12) RUN_STATE items 229 and 231;
Section 5.6; DLE-13 (Section 5.5). (13) RL-6 (RLD:141, 2026-11-10 18:44 PST; (b) at RLD:146-153); RL-25 (decision
request of 2026-11-10 20:07 PST, RLD:640-648: "Every ruling here carries the label 'decided after Block 5 outcomes
were known'"); block6_replication_DRAFT.md:1413-1418 (the rulings the entries cite). (14) `5bbc07c65` (2026-11-11
00:24:29 PST, "land the known-bytes reading rule"); the landing header's item 3, as rows (4)-(6). (15) RL-44 on
decision request 17 (RLD:1757, 2026-11-11 00:28 PST; part (c), RLD:1840); the rule's admission record at `d7098081d`,
line 61 ("Research lead, RL-44: the lead's act recorded above is accepted as this rule's admission. This acceptance
is made after the outcome was known. It changes nothing in Part A"). The landing and the acceptance are separate
rows (review of PR #999 round 2, finding 6); the public record gives the request's time, not the acceptance's. (16) RL-80 and RL-82 (decision requests 49 and 51, RLD:4383 and 4525; RL-82's BY-AGREE-1 row, RLD:4605-4615:
"No central estimate differed"); RUN_STATE items 264-269. (17) RL-92 (decision request 58, 2026-11-12 04:55 PST,
RLD:5342-5350; "The commitment may proceed"; its row, RLD:5449); RL-201 §2.4 (RLD:24822-24824). (18) `8c165af3f`
(2026-11-12 07:33:53 PST, "enter BY-AGREE-1"); `d7098081d` (11:57:57 PST, "Merge BY-AGREE-1 ... into the BYTES run
line"). (19) RL-201 §4.1 (RLD:24877: `569591e53ffcd91efbab7a9ebaff1d580bbc78ba`, `pushed_utc` 2026-11-12T20:00:59Z; committed
11:59:19 PST). RL-243 (RLD:29735, 29745): that push delivered the empty child `f50e80d16` (committed 12:00:57 PST),
and the commitment arrived with the branch at 19:59:21Z; RUN_STATE item 291b (the `branch_creation` event at
19:59:21Z and the empty commit pushed so that `record-push` could read a push event); RL-201c item 4 (RLD:29572:
"The later time is the conservative one"). (20) `35b94bca5` (2026-11-13 13:23:27 PST, PR #748); block6_replication_DRAFT.md:1413-1450 (entries
R0, DLE2 and R1: "Entered after the Block 5 unseal (2026-11-08); text drafted pre-unseal on 2026-11-07" or "adopted
pre-unseal on 2026-11-06"); Section 5.4 ("No entry changes the registered arithmetic"). (21) RL-142 (RLD:9976, its own heading's time, 2026-11-13 14:28 PST: a ruling, not a decision request);
`6c26c8751` (16:53:49 PST), `76a6eba99` (17:38:14 PST); §17-R13 (Section 6.7). (22) RUN_STATE item 312 and its
correction (FACT T02); RL-146, RL-147 §4 item 2. (23) `346d5ec60` (2026-11-22 01:34:14 PST, "align no-point reporting
with RL-92"), `54709c97a` (04:28:49 PST, "Restore the ruled BY-LABEL-1 text"), `27485be5f` (04:44:52 PST, "Pin the
RL-201b BYTES no-answer flag scope"), `35ef91504` (2026-11-24 08:33:39 PST, PR #949); RL-201 §2.4 and §2.5 (committed
before the first `heldout_rows` event). (24)-(26) RUN_STATE item 694 (2026-12-03 04:09 PST: the five admissions
"committed and push-verified on `records/2026-11-bytes-stage1`", the blinded-post comparison with "0 above bar", and
the hold at `stage2-comparison`); commit metadata of `44b3f1c10` (00:38:33), `1873d7d82` (00:38:44), `4ba3a373d`
(00:38:54), `779b068c5` (02:38:32) and `3a3ecc82c` (04:09:01 PST); RL-201 §5.4's `heldout_keys` state sentence
(RLD:24977). Subject lines and times only; no record content was opened. Row (25)'s time is the admission commit's
committer time; no record times the release itself to the second. Rows (8), (13), (21) and (25) label request,
ruling, correction and admission times as such (review of PR #999 round 3, finding 5). (27) RL-235 §6 (RLD:29441-29446; ruled
2026-12-03 04:44 PST); RUN_STATE item 696 ("The attribution seat does no further BYTES work before event B"). The
public anchors do not give the search's own time. (28) RL-235 §4.1 (RLD:29425-29427); `4db04f215` (06:22:09 PST),
`f6304fcba` (10:27:14 PST, PR #990). (29) RUN_STATE items 703 and 710; committed 10:29:29 PST, pushed 10:29:38 PST.
(30) RL-237 (RLD:29577-29582; ruled 2026-12-04 02:12 PST; the registered §10 sentence stays verbatim);
`docs/bytes/DEVIATION-LOG.md` on `main` (entered by `ec4f7dcd5`, 2026-12-04 04:14 PST; PR #995 merged at
05:25 PST, `2d5093213`). RL-243 (RLD:29761-29779; report finished 2026-12-04 10:20 PST, RLD:29696; committed
`3c04907f3`): the registration itself fixes the per-boundary divisors, so the analysis did not depart from the
registered procedure; the union bound across the six primary families is 0.30; a post hoc pack-wide sensitivity
table is added; the deviation row's cells are replaced (RLD:29769-29773). Event, rule and impact cells: review of
PR #999 round 2, finding 7. (31) and (32) RL-239 and RL-243, in the next comment. (33) The group row. The deviation log runs to DLE-14 (Section 5.5), and the slot's description says so from round 3
(PR #999 review, finding 7; the ID is unchanged). -->
<!-- RL-239 (ruled 2026-12-04 03:08 PST, after the release; the ruler had read the released stage-2 outputs, and the
ruling was triggered by four reviews that had not) withdrew the endings of branches 6.5.W1, W2, W5, A1 and A2 and
changes no word, estimator, threshold, population or decision rule (RLD:29612-29620). RL-243 (RLD:29802-29822,
report finished 10:20 PST) amends it: the endings are paper templates from `037582d69` (27 October 2026), not
registered text; W3's ending (`time`) is withdrawn the same way by a reviewer who had not read the outputs; the
deviation-log row quotes the six withdrawn endings and is on main before any BYTES fill merges. The branch texts
reach this manuscript with PR #1005. Rows (31) and (32) print the two rows that this comment fixed, after the
RL-237 row, from the merge of `main` at `c48502ded` (PR #999) into PR #1005, which carries the branch texts and
the row (`docs/bytes/DEVIATION-LOG.md`, the RL-239 row, which quotes the six endings). The cells as fixed:
"4 Dec 2026, 03:08 PST | RL-239: five branch endings withdrawn (6.5.W1, W2, W5, A1 and A2) | The branch endings,
written before the outcome (paper draft `037582d69`, 27 October 2026; the registration fixes only the question, the
words and the rules) | The wording of the BYTES H1 and answer sentences | The released stage-2 outputs | RL-239; its
deviation-log row | Wording only: each change narrows a claim (Section 7.5)" and
"4 Dec 2026, 10:20 PST | RL-243: the sixth ending withdrawn (6.5.W3) and RL-239 amended | As the row above | As the
row above | No BYTES output | RL-243; the deviation-log row, which quotes the six withdrawn endings | Wording only:
each change narrows a claim (Section 7.5)". The cells agree with §7.5's RL-243 disclosure ("Five were withdrawn by a
ruling whose author had read the released outputs, and the sixth by a reviewer who had not", RLD:29822) and with
PR #1005's deviation-log row for RL-239 ("Branch texts 6.5.W1, W2, W5, A1 and A2, written before the outcome";
RL-243 replaced that cell with "The branch endings, written before the outcome (paper draft `037582d69`, ...", which
the rule cell above quotes). -->

| Block | Pack, or sub-pack and pass | Attempt | Armed | Counted | Cause if not counted | Record |
|---|---|---|---|---|---|---|
| *Primary* | *1.7B floor, 8B floor, contrast* | — | — | — | — | arm records (`docs/process_traces/2026-10-block5/`); harvest verdicts |
| *Replication* | *the three packs, by round of the rotation* | — | — | — | — | the loop's attempt record; harvest verdicts |
| *BYTES* | *each sub-pack, passes 1 and 2* | — | — | — | — | the loop's BYTES records; harvest verdicts |

*Table E3. Layout of the attempt ledger: every armed attempt of every pack, in the order armed, including arms
refused with nothing captured. A round label names a place in the registered rotation (Figure 3); an attempt is one
armed span, so a place can hold more than one attempt. An attempt that did not count gives its cause family:
physical hazard, session-excluding rule, structural failure or refused at arm ({{FILL: P1-LEDGER | per-attempt verdicts (counting or not, with cause family) for every primary, replication and BYTES attempt, from the harvest verdicts and attempt histories}}).*
<!-- Layout only; no attempt is filled here. P1-LEDGER moved, unchanged, from the Figure 3 caption. Known public
anchors for the fill reader, not rows: primary arm records (FACT S9-02, 11 recorded arms); replication loop
attempts (fill_check_b6.py reads the loop's attempts.jsonl for counts per pack); BYTES items 70, 78 (r1-bytes-s6-p1
aborted, not counting), 85 and 151. Items 67 and 158 are refused arms of other measurement sessions on the laptop
(Section 8.3), not attempts of these three collections. -->

| Tables | Printed from | Second computation behind it | Further check |
|---|---|---|---|
| 1 to 5, S1, S2 and S5 to S7 (primary block) | The primary release's outputs, the blind dry run's, verified at release (Section 5.6) | The independent recomputation, for the families of Table S8 that cover a value; the seven disclosure families of Section 5.7 are not recomputed | Every printed value checked against the print-authority ledger (`fill_check_b5.py`); values with no second computation read against the released records by a separate reader (`REDERIVATION.md`) and labelled where printed |
| S3 and S4 (primary block) | The arm collection record (S3); the harvest records and the release's disclosure output (S4) | None: S3 is not re-derived, and S4 belongs to a disclosure family of Section 5.7 | Separate reader against the released records (`REDERIVATION.md`) |
| S8 | The release check's comparator output (Section 5.7) | Is the comparison | Release check agreed before the release (Section 5.6) |
| 6 and 6a, and the lines of Section 6.8 (replication) | The replication's released outputs, the dry run at r2 (Section 5.6) | The second side, for the classes of Table S9 with compared rows; the floor packs' estimators single-source; other lines not independently recomputed (Section 5.7) | Every value rendered by key (`fill_check_b6.py`) and re-read by key by a separate reader; copied disclosure families read against their sources (Section 6.7) |
| S9 | The comparator output of the same run (Section 6.7) | Is the comparison | A scripted check that every first-program-only key carries a label allowing non-comparison (Section 6.7) |
| 7 (BYTES) | The registration and the bytes manifest frozen before the first registered session (Section 7.2) | None: counted from the model files | Two digests (Section 5.6, note 1): the predictions file and the release record carry the analysis input manifest's SHA-256 (`3cd3956e…`) directly, and the record binds the frozen bytes manifest (`76452108…`) through the registration and estimator digests it carries, which both pin that manifest (Section 7.2) |
| 8 to 10, and the words, answers and coefficients of Section 7.5 | The stage-2 analysis output whose SHA-256 the release record prints (Section 5.6) | The independent twin at every stage, under the registered bar (Section 7.5) | Printed-table keys only, rendered by the fill renderer and re-read by a separate reader |

*Table E4. Reader map. For each results table: the record it is printed from, whether a second computation stands
behind it, and the further check. A value with no second computation carries its label where it is printed
(Sections 5.7 and 6.7). Five labels separate what a check covered: *compared*, two programs agreed under a bar;
*shared input*, both programs read the same recorded selection, clock-anchor inputs, calibration fits, hazard flags,
reference membership and drift-screen decision, so their agreement does not check those inputs; *single-source*,
one program produces the value; *first-program-only*, printed by the first program outside the second side's keys
and not compared; *reader-verified*, read against the released records by a separate reader. A family or class in
which no row was compared is printed with its count of zero, not as agreement.*
<!-- FACT T03: Sections 5.6, 5.7 and 6.7 for the primary and replication rows; fill_check_b5.py docstring (every
Block 5 value checked against the print authority recorded in docs/analysis/b5/REDERIVATION.md); fill_check_b6.py
docstring (every Block 6 value rendered from a named key of a released output); Section 6.7 (1,534 of 1,534 printed
elements re-read; 72 of 72 disclosure rows; RL-113 term 7). BYTES: RL-201 §4.4 (the fill reads printed-table keys
only, RLD:24912), §4.5 (accession, RLD:24917), §6 (fill renderer and its reader check, RLD:25011; renderer in draft
PR #994 at the time of writing). Table 7's manifest: P1-BY-MANIFEST (Section 7.2); the two digests and the indirect
binding: Section 5.6's note 1 as RL-243 replaced it (RLD:29735-29739: "`76452108` appears in neither
`docs/bytes/stage2/RELEASE.md` nor `release-record.json`"; `predictions.json` holds the analysis input manifest's
digest; review of PR #999 round 3, finding 6). Coverage labels: Section 5.7
("Recorded selection, clock-anchor inputs, pulse-calibration fits, hazard flags, clean reference membership and
the drift-screen decision remain inputs"; *first-program-only*; *single-source*; the separate reader check);
Tables S8 and S9 (a family, and classes, with no compared row). -->

Table E5 supports Section 8.1. The loop runs every 300 s under launchd. It could also start a headless agent
session at fixed desk points, and supervisory activations held or resumed packs through the loop's own commands.
Standing authority over when and whether to run, re-run, schedule and arm measurement sessions passed to the
headless supervisory agent on 6 November 2026, after all three collections had closed. It covers a later study's
sessions on the same laptop, not these collections.

| Collection | Sessions armed by | Agent's part |
|---|---|---|
| Primary block, 8 to 12 October 2026 | An agent. Each of the 11 recorded arms was performed by a headless supervisory agent activation. | Under the block's written brief, the activation ran the pre-arm checks, sent the arm notice and installed two launchd jobs: a launch job that started the session program at a calendar t0, and a dead-man job. It armed only packs that a program-read release line, set by recorded gates, released. |
| Replication, 17 to 21 October 2026 | The scheduled loop program. | An activation loaded the loop on 17 October and reloaded it after a fix the same evening. The loop then pre-checked each session, sent the arm notice, waited at least 1,800 s for the researcher's veto, checked again and started the session, until its terminal state, reached once nine sessions counted. |
| BYTES, 25 to 30 October 2026 | The scheduled loop program, under its BYTES configuration. | An activation loaded the loop for pass 1 on 25 October; another resumed it for pass 2 on 28 October. The loop armed the BYTES sessions as above until all 12 sub-packs counted. |

*Table E5. What armed each collection (Section 8.1). The record separates two questions: what performed each
arm, and who held standing authority over when to collect.*
<!-- FACT S9-02 (R-5; RL-40). Primary block: 11 arm records, docs/process_traces/2026-10-block5/{alpha-a1,alpha-a2,
alpha-a3}-arm.md and seal2-{alpha-a1,beta-a1..a6,gamma-a1}-arm.md, each headed "Magistrate activation <id> (Opus
5.5, headless)"; first alpha-a1-arm.md:3 (2026-10-08); procedure "sections 3 and 5 of
docs/process_traces/2026-10-07-block5-seal/40-magistrate-brief.md" (alpha-a1-arm.md:4); jobs
seal2-alpha-a1-arm.md:64-68 (labels `com.joulewise.night`, `com.joulewise.night.deadman`; the night job runs
`scripts/run_night.py run --plan <the plan>` on a calendar; dead-man calendar); release line `B5-ARM-RELEASED`
"read by a program" (RUN_STATE.md head block) and seal2-gamma-a1-arm.md ("Why it is armed"); collection closed
2026-10-12, RUN_STATE item 31. Replication: item 44 (first `launchctl bootstrap` refused by the agent's permission
classifier; Ed emailed the command), item 45 (activation 88c501e5, "Block-6 round 1 ARMED 18:05 PDT: the
`launchctl bootstrap` of `com.joulewise.b6loop` succeeded ... The loop sends the arm notice"), item 47
(re-bootstrapped 19:22 PDT), item 59 ("9 of 9 finished sessions counting. The loop moved to DONE at 02:54 PDT"
2026-10-21). Loop arming code at the replication pin f31aca19f: joulewise/b6/loop.py:285-310 (`_precheck`;
`arm_notice` with `t0_not_before = clock + 1800`) and :510 (transition to SESSION_RUN after the NO check).
BYTES: item 70 and its pointer (RUN_STATE "THE BYTES PASS-1 LOOP IS ARMED", written 2026-10-25 by activation
f18a96e1; configs/b6/loop_bytes.json at 6731d5249); item 85 (activation
39206674, 2026-10-28: "The loop was resumed 06:21"); item 151 (2026-10-30: "All 12 sub-packs count, and the loop is
DONE"); loop.py:301-326 and :526 at 6731d5249 and at 2649fad54. Loop interval:
configs/launchd/com.joulewise.b6loop.plist.template:7 at f31aca19f (`StartInterval 300`). Wake sessions: RUN_STATE
items 52 and 59 ("Loop wake ... headless"), item 261 (`b6_loop.py tick` "can ... bootstrap a `claude -p` wake
job"). Hold and resume: item 52 ("judged wrong and resumed"). Authority: RUN_STATE item 181 (2026-11-06 about
09:10 PST: "The magistrate decides when and whether to run, re-run, schedule and arm R0, R1, W1 and the calibration
windows"); paper-audit C-7 dates the agent's ownership of arming from item 181. -->

## Appendix F. Instrument and method in full

This appendix holds, byte for byte and in their original order, the parts of Sections 1.1, 3 and 4 that the condensation moved out of the main text (Appendix E.0). Each subsection names the main-text section it continues. Worked synthetic examples, derivations and design rationale remain in Appendix D.

**Hardware entry (Section 3.1).** One Apple M3 Max laptop, model identifier Mac15,9, with 128 GB of unified memory, on its 140 W mains adapter, as Section 3.1 describes it; this entry adds no value to that section.
<!-- Round 3 on PR #1030, gate item 2: the Sol 6.2 gate found no supplement hardware entry for "128 GB of unified
memory" (gate §6, head line 151). Every value here is Section 3.1's, inherited unchanged from the condensation base
(acc7498e4 line 281). Prints outside this manuscript: RL-155 F1, "which only the 128 GB machine can close" of the
measurement laptop (RLD:14266); docs/registrations/difficulty_pack_v2.md §2, "One Apple M3 Max laptop with 128 GB of
memory"; docs/paper/protocol/first-use-audit-ledger.md, row "Apple M3 Max / 128 GB unified memory". The writer
opened no session record or identity pin (custody); the lead can compare this entry with a session's identity pin when
filling P1-ID-OS. -->

### F.1 The two phases and the sampler (Section 1.1)

A large language model (LLM) generates text one *token* at a time; a token is a short piece of text such as a
word, part of a word or a digit. Serving one request has two phases. In **prefill** the model processes the whole
prompt and computes the first output token. In **decode** it produces each later token with one *forward pass*
through the network, reading its weights and the stored keys and values of earlier tokens (the *KV cache*) from
memory. The two phases load the hardware differently: prefill is dominated by arithmetic over many prompt
tokens at once, decode by memory traffic for one token at a time. Their energies therefore answer different
questions, from the cost of long prompts to the cost of long answers.

Measuring phase energy on a laptop is attractive because the sensors are already there. macOS exposes the
processor's power through its `powermetrics` sampler, with no external meter and no special hardware. But a
software sampler reports *averages over records*, not instantaneous power, and its records do not line up with
the phase boundary. A record that begins in prefill and ends in decode reports one average for both. Any split
of that record between the phases is an allocation, and the allocation moves when the boundary moves. For
phases, we ask how much gross processor-rail energy the registered overlap rule assigns to each runtime-stamped
interval and how that assignment changes when the markers move. For structure finer than a record, such as
tokens and the weights they read, we compare predictions across requests or models (Section 7).<!-- accuracy narrowing, lead 12-04; Ed's adoption of PR #1004 may replace. Round 4 (review of PR #998 round 2, R3; lead 2026-12-04 13:40): the review's replacement for the text from "For phases the question" to its Section 7 pointer, which read: "For phases the question is therefore not only "how much energy does each phase use?" but first "how finely can these sensors divide energy between phases at all, and what limits that?" For structure finer than a record, such as tokens and the weights they read, no division of a record is possible; what can be tested is whether energy across many requests or models follows a count of that structure (Section 7)." -->

### F.2 The DC-input boundary in full (Section 3.2)

An inline USB-C power meter (POWER-Z KM003C) sits between the 140 W adapter's USB-C output and the laptop's
MagSafe charging cable and reports bus voltage and current 50 times a second. By itself it measures the
**meter-only DC input**, the **USB-C input**: what leaves the adapter for the laptop, including what the MagSafe
cable itself dissipates. The adapter's AC-to-DC conversion loss is not measured, so neither this quantity nor the
DC input below is wall energy. When the laptop draws more than the adapter supplies, the
battery helps, and while the battery charges, part of the metered energy goes into it; the meter alone accounts
for neither. The **DC input** of this paper is therefore battery-adjusted, the USB-C input plus net battery
discharge: the meter-only DC input plus the battery's power into the machine, taken from the laptop's own battery
current and voltage readings and positive while the battery discharges (Section 7.3). The **rest** is the DC
input minus the rails; it includes memory, conversion losses, storage and fans, and it is a difference of two
measurements, not a reading of memory energy. The meter's sample clock is mapped to the laptop's monotonic clock
by a least-squares line through its earliest deliveries, and BYTES carries a registered edge allowance for the
meter's sample timing (Section 7.3); Table 16 states what that mapping does not identify and what that allowance
does not guarantee to cover.
<!-- Meter position: RUN_STATE item 210 (2026-11-07; Ed, verbatim: "the usb c power meter is between the magsafe
cord and the wallbrick"), also cited at FACT S9-03 in Section 8.3. Battery term and its sign:
joulewise/external/km003c_parse.py:6-18; Part 1 increment: km003c_parse.py:452-480 and joulewise/b5/harvest.py:6881-6884. -->

Some printed labels predate these names. The Part 1 fixed sentence reads "Whole-machine DC input plus the battery
term, measured at the USB-C input" (Appendix C, Whole-machine boundary), and the replication's per-phase line,
"Whole-machine energy per phase", has the boundary label "DC input at the USB-C port" (Section 6.8). In these
labels, "whole-machine" means the laptop's DC input, never the wall; "DC input" at the USB-C input or port names
the meter-only quantity; and "plus the battery term" makes it the DC input above.

In Part 1 the meter is a **descriptive cross-check** that never enters a claim: for each run, the rail energy
above the run's idle baseline (ΔE_rail), the DC-input energy above the same baseline (ΔE_machine: the meter's
energy plus the battery term when both the request and its baseline have battery readings, and the meter's alone
otherwise) and their ratio ρ = ΔE_rail / ΔE_machine. A registered descriptive screen, the **hard plausibility
band**, calls a run plausible when 0 < ρ ≤ 1 and ΔE_machine − ΔE_rail ≥ 0, since the rails are part of the
machine; runs outside it are listed with their meter flags, never removed. The screen is not a fault test. It
bounds neither instrument's gain, and a run can fall outside it with exact instruments: the baseline-subtracted
rest is negative whenever the components outside the rails draw less during the request than during its
baseline. The replication block additionally prints each phase's energy on the
meter-only DC input: gross, with no battery term added, with the rails' share per phase and each cell's count of
battery-assisted runs beside it (Section 6.8). That share is a ratio of gross energies on the meter-only boundary,
so it is not ρ. In Part 2 the DC input and the rest are primary boundaries. A BYTES run without the battery
readings it needs has no DC-input or rest energy, and its rails still count (Table 16).

Table 16 gives each quantity measured or derived at these boundaries a column. Its rows keep apart the configured
cadence, the timing model the analysis assumes, the firmware the recorder reads, any vendor specification, the
accuracy verified in this study (none), and the uncertainty terms the analysis carries, with their limits.
Section 9 lists what the controls and sensitivities can and cannot test (Table 14) and what another counter
would have to re-establish (Table 17).

| Aspect | Processor rails (M3 Max / MLX / powermetrics SoC rails) | Meter-only DC input, the USB-C input (labelled "DC input at the USB-C port") | Battery term (signed) | DC input (battery-adjusted: USB-C input plus net battery discharge) | Rest (DC input minus rails) |
|---|---|---|---|---|---|
| **What it is and where it is sensed** | CPU + GPU + ANE power as `powermetrics` reports it, averaged over each record's support; no memory rail (Section 3.1). Where and how the chip senses these rails is not documented in this paper's sources. | Bus voltage times current at a POWER-Z KM003C between the 140 W adapter's USB-C output and the laptop's MagSafe cable, so the cable's own loss is inside the reading and the adapter's AC-to-DC loss is outside it. The parser expects a USB Power Delivery 28 V extended-power-range contract and flags samples outside 26.6 to 29.4 V (disclose only). Energy over a window is the mean of the samples whose mapped times fall in it, times the window's length. | Battery power into the machine from the laptop's battery current (SMC key B0AC, mA, negative while discharging) and voltage (B0AV, mV): positive while the battery discharges, negative while it charges. | Meter-only DC input plus the battery term; excludes the adapter's AC-to-DC loss. Boundary of the Part 1 cross-check ρ (Section 3.4), with the meter-only fallback in the last row, and a primary boundary of Part 2. | A difference of two estimators from different instruments. It includes the memory chips, conversion losses inside the laptop, storage and fans; it is not a measurement of memory (DRAM) energy (Section 3.3). |
| **Configured cadence** | One record every 100 ms requested; records arrive somewhat more slowly, each with its own support (Section 3.1). | The device reports 50 samples per second (one per 20 ms); the host polls every 200 ms by default, and each stream header records the poll period used. A reporting cadence is not a bandwidth: the meter's analog bandwidth and averaging aperture are unknown. Dropped samples above 0.5% and duplicated samples are flagged. | Both keys are read at each meter poll, every 200 ms by default, so polls can repeat one gauge update. | As its two parts. | As its two parts. |
| **Timing model assumed** | Power is constant within a record (the held-average reconstruction, Section 4.1). | Clock mapping: a least-squares line through the least-delayed delivery in each time bin (a delivery is a poll's newest sample and its receive time) maps the device's sample clock to the laptop's monotonic clock. It estimates the clock rate. Its statistics (registered term: excess latency) are signed receipt residuals relative to the fitted line, and a delivery can lie below the line. The sign and size of the physical label error are not identified: a constant delay from digitization to label cannot be separated from the line's intercept, and the line can label a sample earlier or later than its digitization. A coherent constant displacement is the registered sensitivity model (Section 7.3). | The registered latency model, an assumed gauge response: the laptop publishes a reading about once a second, each averaging the second before, so battery energy is taken to arrive up to τ_b = 2 s plus the largest poll interval late, never early (Section 7.3). The code does not validate the gauge's filter or this one-sided bound; a delayed or missing refresh can fall outside it. | As its two parts. | As its two parts. |
| **Firmware** | The operating-system build is recorded per session (Section 3.1); the sensing firmware is not documented here. | Version fields are read from the meter and recorded in the stream header when readable; they are not printed here. | The gauge's firmware is not recorded. | As its two parts. | As its two parts. |
| **Vendor specification** | None located. | The manufacturer's manual states voltage and current specifications [28]; they are not reproduced here, and their applicability to this unit, this sense point and energy over a window is not verified. | None located. | As its two parts. | As its two parts. |
| **Verified accuracy** | None; the gain was not checked against an external instrument (Section 9, Counter gain). | None; no study-specific comparison with a calibrated reference is reported. A disclose-only flag compares the laptop's own input-power reading (SMC key PDTR) with the meter. Its pre-registered form, which was applied to the primary block's sessions, divides mean PDTR by mean meter power in each 1 s interval that has a PDTR reading and at least 1 W of meter power, and fires when the median of those ratios lies outside 0.95 to 1.02 or when no interval qualifies, so that no median can be computed. It fired in all three sessions of the primary block, because most 1 s intervals were at idle power, where a roughly constant offset between the two readings dominates the ratio. A corrected form, adopted on 22 October 2026, before the primary release of 8 November 2026 (Section 5.8), fits a straight line of mean PDTR against mean meter power over the 20 s intervals that have a PDTR reading and more than half of their expected meter samples, so that a constant offset goes into the intercept, and fires when the slope lies outside 0.951364 to 0.984889 (the mean ± 5 standard deviations of that slope over twelve sessions, the primary block's three among them; an engineering margin, not a confidence interval) or when the gain is not confirmed: no slope can be fitted, or the half-width of the slope's 95% interval cannot be computed or is not below about 0.029, the amount by which a 5% gain fault would carry a slope at the center of that band past its nearer edge; on the same three sessions the slopes are 0.966 to 0.971 and it does not fire. Neither input to that comparison is used as a calibrated reference in this study, so the flag can expose a gross gain disagreement, not establish accuracy. | None. | None. | None; not separately calibrated. |
| **Uncertainty carried** | The first-kind timing bound, the attribution floor and the drift allowance (Sections 4.2 to 4.4 and 4.7). | In Part 2, the registered edge allowance u: at each decode edge, the largest power among the samples adjacent to the edge and any within r_max, the largest absolute receipt residual of the clock fit, times (r_max + 20 ms), summed over both edges; and the label-offset alternative interval for H2 (Section 7.3). In the replication line, the edge-shift sensitivity: the largest change of the cell's mean over four corner shifts of the edges (Section 6.8; Table 14). | In Part 2, the registered edge allowance v, summed over both decode edges (Section 7.3); a battery-assist flag, with labelled lines without assisted units (Sections 6.2, 6.5, 6.8 and 7.2). | Both parts' terms; in Part 2, u + v, each term already summed over both decode edges (Section 7.3). | Both parts' errors, with any rail-gain error entering with the opposite sign; in Part 2, the rail bound plus u + v (Section 7.3). |
| **Limits, availability and what is not characterized** | Not characterized: gain, and the power shape within a record (Section 4.1). | u does not guarantee coverage of a shift's effect on which samples fall in the window. u is zero when every sample the edge rule selects (those adjacent to each edge and any within r_max of it) has zero power, yet moving both edges by less than one sample interval can still change the window's mean (Table 14). Not characterized: gain, aperture, and the sign and size of the label error. | Not characterized: gauge bias, filtering and latency. Where the request or its baseline has no battery reading, a Part 1 increment is the meter's alone; in BYTES that run has no DC-input or rest energy, and its rails still count. | Both parts' limits, including u's limit in the meter column. | Both parts' limits. |

*Table 16. Quantities at the three named boundaries and what is known about each, one quantity per column. Configured
settings, assumed timing models, recorded firmware, vendor specifications and verified accuracy are in separate rows; "none located",
"not documented", "unknown" and "not characterized" mark what this paper does not have. Sources: Sections 3.1,
3.3, 6.8 and 7.3, and the meter's parser, USB reader and stream recorder (`joulewise/external/km003c_parse.py`,
`joulewise/external/km003c_usb.py`, `scripts/km003c_monitor.py`).*
<!-- Table 16 sources. km003c_parse.py: STEP_MS 20 ms at rate index 2 (line 70; km003c_usb.py:54 RATES_SPS 2 -> 50);
drop limit 0.005 (78); PDTR gain band (92; derivation in the comment at 79-91 and in tests/external/test_km003c_parse.py:436-446: mean 0.968126 and sample SD 0.003353 of twelve session slopes, the first three the primary block's, mean +/- 5 SD; "an engineering margin, not a confidence interval") and slope fit (504-597; the half-width bar at 584-597 is min(lo - c/1.05, c/0.95 - hi) = 0.029339 with c the band centre 0.9681265), the corrected form of SEAL_RECORD.md Addendum 5 (2026-10-22), flag fires when out of band, absent or
"slope_undetermined" (635-640); the form applied to the primary block's sessions is configs/campaigns/v5_claim_25g83/registration_block5.md:3560 (median over 1 s bins of PDTR / meter outside 0.95-1.02), km003c_parse.py lines 77-78, 449-472 and 510-512 at the harvest pins 224a264c5 and b039c0257; corrected-form slopes 0.970861, 0.965836, 0.968834, all clear (Addendum 5 replay table); VBUS band 26.6-29.4 V, "28 V EPR contract +/- 5 %" (95); clock fit (272-315;
252-299 at 8a5496581): a first least-squares fit, the lowest-residual point per ~10 s bin, then a least-squares line
through those minima; "excess_latency" min/max are signed residuals of the used points relative to that line and
can be negative (Sol review of PR #997 round 2, MED-1, synthetic deliveries labelled 0.8 ms early to 7.3 ms late); window
energy = mean of samples in [t0, t1) x duration (423-437); battery W = -B0AC[mA] x B0AV[mV] / 1e6, SMC about once a
second (6-18); Part 1 increment with the meter-only fallback when the window or baseline has no battery read
(452-480). km003c_usb.py:317-337 device_info: firmware fields "null when unreadable"; "the versions are recorded,
never required". scripts/km003c_monitor.py:15-30 (header fields, SMC keys read after each poll), default poll
200 ms (124). Frozen BYTES estimator 8a5496581:joulewise/bytes_analysis.py: meter_decode 508-584 (u = sum of edge
powers x (r_max + interval), r_max = max |excess latency|; v summed over both edges; tau = 2 x T_SMC + largest poll
interval, 491-495); battery missing -> AnalysisError, "boundary-only unavailable flag; rails survive" (535-539).
Registration 8a5496581:docs/registrations/bytes_pack_v1.md lines 228 (u, "largest absolute recorded excess
latency") and 311 (label-offset alternative; its delta >= 0 model is the registered sensitivity assumption).
Vendor manual [28]: located and checked by the Sol reviews of PR #997 (2026-12-04, MED-2 and round-2 LOW-2): the
manufacturer's support page https://www.chargerlab.com/km003c-km002c-technical-support and the manual's
specifications page, https://device.report/m/b91f3f45c575884a304e959911bde81b2b27c1f79d316d466fa069e06d059fd2.pdf#page=10;
not opened by this seat (no web access), values not reproduced. Not opened: any meter stream or custody data. -->


### F.3 The known-bytes stream test in full (Section 3.3)

The sampler reports no memory rail. The rest is battery-adjusted DC input minus the processor rails (Section 7.2 and Table 16). The registered **known-bytes stream test** compares GPU dispatches of matched geometry that use rotating or repeated addresses. It reports the resulting energy contrast per gigabyte of logical bytes at each measurement boundary. The test is non-claim: it changes no registered number, exclusion or estimator. It
ran on 30 and 31 October 2026 (23:21 to 00:38 PDT), after pass-1 collection and before stage-1
unblinding, from its own non-claim checkout.

With matched 32 MiB dispatches, the contrast of rotating minus repeated addresses, in joules per gigabyte
of logical bytes, was 0.0092 ± 0.0021 at the rails, 0.00879 ± 0.00010 on the GPU rail, 0.0389 ± 0.0072 at
the DC input and 0.0296 ± 0.0084 for the rest. The rails, the GPU rail and the rest were each classed
RESOLVED (the whole interval lies above zero) and the DC-input contrast was valid. This contrast measures the response to an address-reuse change at the stated boundary. Physical traffic and the contributions of individual components were not measured. The rail
and rest boundaries are read as registered, and nothing is printed beside their claim lines. The 32 MiB
dispatch reads at 106 to 116 GB/s and is latency-bound, so transfer to bandwidth-bound decode traffic is
a stated limit of this test.

The rule by which the test is read was revised on the night of the test. A desk replay showed the rule
admitted on 30 October refusing four of four real scans; a matched-geometry revision replaced it before
the test ran and before any outcome existed. No record line admitted the revision before the run: the
lead bound it by disposing two cold reviews, re-executing and arming the test from the revised code
(`53bcceeac`), and the research lead accepted that act as the rule's admission on 11 November 2026, after
the outcome was known. Two corrections to the rule's text were settled after the data existed. The first
concerns the lag count of the baseline variance estimator: the result above uses the named 10 s estimator
as run (75 to 77 lags at the delivered cadence), and the rule's literal gloss of 100 lags gives 0.0092 ±
0.0020 J/GB at the rails and 0.0296 ± 0.0084 J/GB for the rest, with every class unchanged. The second
corrects the GPU edge bound to the larger of the rails and GPU-rail envelopes, which the harvest already
used; its effect is 3 × 10⁻⁸ J/GB.

Source: [BYTES registration §1 and §18 at `d7098081d`](https://github.com/mpmdw/JouleWise/blob/d7098081d/docs/registrations/bytes_pack_v1.md),
the [admitted slot text](../../process_traces/2026-10-31-magistrate-5cbfbcfc/KB-SLOT-FILL.md)
and the [reading rule, Parts A and B](https://github.com/mpmdw/JouleWise/blob/d7098081d/docs/registrations/bytes_known_bytes_reading_rule.md).
<!-- Lead, round 5 on PR #1005 (2026-12-04 14:30), review sol-review-pr1005r2-1204 R1 and the research lead's
cold read (mythos-p1-coldread-1204, L378): the opening through the dispatch description and the interpretive
sentence are the review's replacements, verbatim. They replace RL-201 §1.3's opening (the energy of reading memory
"is split between the rails and the rest"; "Whether memory traffic costs energy … was measured") and the registered
sentence printed with the test (registration §1 at d7098081d, line 45; quoted in Appendix C and
docs/bytes/DEVIATION-LOG.md). The published contrasts and their issued classes are unchanged. Ruling id pending. -->
<!-- P1-BY-KB source (RL-201 §1.2). Slot SHA-256: `5729d8c7dad4400b533d9939f885037e100fa6fd27e75d812bbe31035c970312`.
Reading rule Part A SHA-256 (the as-run rule at `53bcceeac`): `569601b3cce8b88dda20d8cbe7e4804c37d04fedfe5945f60c6492328ea79132`. -->

### F.4 The whole-machine cross-check in full (Section 3.4)

Table S1 gives, for each analysed session and model, the rails' share ρ = ΔE_rail / ΔE_machine over the model's member runs: its median, range and interquartile range, and the within-model spread (max ρ − min ρ) ÷ median ρ. No member run fell outside the hard plausibility band, so none is listed; every spread is at most 0.2 and is described, as registered, as "consistent". No session was clean (0 clean sessions): no clean session, no central band. A session is clean, for this cross-check, when it carries no session-level meter flag and none of its members carries the meter's battery-activity flag; the central band is set only from the first clean session.

| Session | Model | Member runs | Median ρ | Range | Interquartile range | Spread | Outside hard band | Word |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.7B floor | Qwen3-1.7B | 98 | 0.3779 | [0.3509, 0.3839] | [0.3574, 0.3798] | 0.0873 | 0 | consistent |
| 1.7B floor | Qwen2.5-1.5B (reference) | 25 | 0.3895 | [0.3798, 0.3977] | [0.3858, 0.3920] | 0.0459 | 0 | consistent |
| 8B floor | Qwen3-8B | 98 | 0.3660 | [0.3254, 0.3831] | [0.3471, 0.3812] | 0.1575 | 0 | consistent |
| 8B floor | Qwen2.5-1.5B (reference) | 24 | 0.3913 | [0.3819, 0.4000] | [0.3856, 0.3928] | 0.0461 | 0 | consistent |
| Contrast | Qwen3-1.7B | 38 | 0.3606 | [0.3532, 0.3828] | [0.3554, 0.3787] | 0.0823 | 0 | consistent |
| Contrast | Qwen3-8B | 38 | 0.3649 | [0.3268, 0.3842] | [0.3473, 0.3828] | 0.1575 | 0 | consistent |
| Contrast | Qwen2.5-1.5B (reference) | 27 | 0.3912 | [0.3797, 0.3978] | [0.3859, 0.3932] | 0.0463 | 0 | consistent |

*Table S1. Rails' share ρ of request energy on the whole-machine boundary, per analysed session and model, primary block (descriptive; Section 3.2). ρ and its spread print as issued, at four decimals.*

### F.5 The method in one chain, and Table 12 in full (Section 4)

This section defines every quantity the results print. Numbers in it are design constants; none is a
measurement. Worked synthetic examples, derivations and design rationale are in Appendix D.

The method is one chain, drawn in Figure 1b and followed by the subsections below. A run's power records are
shared between its phases by time overlap (Section 4.1). The phase markers are placed on the sampler's timeline
only within registered timing terms (Section 4.2): GPU-pulse captures in every session and a bracket allowance
give b; the effective clock bound m, which includes the within-stream span s, limits a shift of the whole trace;
and each marker may move independently within ±g, g = b + s. The runs of one model and phase form kept units; their reported cell is a mean with an
interval that combines unit-to-unit scatter with the recorded bounds, and the largest single-run timing bound is
printed beside it as the attribution floor (Sections 4.3 and 4.4). Runs that do the same thing give a detection
floor, widened by timing and by the session's drift allowance, and two models are compared only against that
floor (Sections 4.5 to 4.7). A fixed precedence turns each model contrast into one outcome word and caps the
sentence it may support (Section 4.8). Table 12 lists each printed quantity with what it is built from, where it
is printed and what, if anything, it decides. Figure 1c and Table 13 (Section 4.2) show what places a phase edge
in time and what each timing term covers.

| Quantity (section) | Built from | Printed in | What it decides |
| --- | --- | --- | --- |
| Assigned phase energy of a run (4.1) | Power records shared by time overlap under the held-average reconstruction, on the counter's reported scale; gross; refused below three records | Not printed per run | Input to every row below |
| First-kind timing bound of a run (4.2) | Largest change of the run's assigned energy over marker moves within the registered sensitivity range ±g and trace shifts within ±m<sup><a href="#note-m">a</a></sup> | Table S5, as cell averages | Enters B; its largest value in a cell is the attribution floor |
| Reported cell: mean m and interval (4.3) | Kept repeats and quads of one session, at least five per stratum; m ± (h + B), with h a conditional statistical uncertainty and B a recorded allowance | Table 2; components in Table S5 | An instrument result (L1); nothing else |
| Attribution floor X (4.4) | Largest first-kind timing bound over the cell's kept runs | Table 2 | Nothing; printed beside the cell and not added to its interval |
| Detection floor and floor gate (4.5) | A registered, session-specific decision threshold: the point floor of runs that do the same thing in a floor session, widened over the timing corners (refused above 16 units), small-sample guard, then that floor session's drift allowance | Table 3 | A contrast whose estimate does not exceed, in absolute value, the larger floor gate of its two paired floor sessions is not resolvable |
| Floor class `attribution_limited` (4.5) | Which term sets a published floor | Section 6.3 | Nothing; a label that does not select the dominance branch |
| Dominance ratios R and R_cm, and the branch (4.6) | R: the corner-widened floor, each value moved independently within its timing box, over the point floor, both unguarded (eight values). R_cm, comparative form only: the shared-sign replay, each quad's shared-edge allowance with one sign across all quads and its local uncertainty with its own sign, over the same point floor (four values) | Table 4 | The dominance branch only: branch A, which alone licenses the dominance sentence, needs all twelve at least 2; no contrast |
| Drift screen and allowance (4.7) | Start, midpoint and end reference requests, against the reference corpus | Tables S6 and S7 | A failed screen excludes the session; an undefined screen leaves no allowance, so no contrast in that session can be resolved; the allowance enters B, D and the floor gate |
| Contrast d̄, metrology and decision intervals, Holm-adjusted p (4.8) | Kept contrast quads of one session, at least five | Table 5 | The outcome word, by the precedence of Section 4.8 |
| Leave-one-quad-out (4.8) | The contrast recomputed without each kept quad in turn | Section 6.5 | Whether the contrast is verdict-influential, which bars L2 |
| Claim level L1 or L2 (4.8) | Outcome word, direction, leave-one-quad-out and confirmatory status | Table 5 | How strong a sentence the contrast may support |
| Registered descriptive estimates (4.8) | Ratio of phase energies and per-token difference (Appendix D.7) | Section 6.5 | Nothing |
| Replication word (5.4) | The same outcome word and sign of d̄ in every counting replication session | Section 6.8 | Nothing new: a description of agreement (same-stack decision agreement), not a test |
| Descriptive rails shares and USB-C phase cross-check (3.4) | Table S1 divides idle-subtracted processor-rail request energy by the sum of idle-subtracted USB-C input energy and the idle-subtracted signed battery term. The replication phase line uses gross USB-C meter energy over the phase. Its gross share divides gross assigned processor-rail phase energy by that meter value. Battery activity is flagged separately at request level | Table S1; Section 6.8 | Nothing; a descriptive cross-check |

<a id="note-m"></a><sup>a</sup> *Notation.* The letter m names two quantities in this paper. In the timing section
(Section 4.2) and the timing-bound row above, m is the effective clock bound in seconds. In the reported-cell
section (Section 4.3), the reported-cell row and Tables 2 and S5 (interval = m ± (h + B)), m is the mean assigned
energy in joules. The section and the unit tell them apart; no definition changes.
<!-- Methods narrative (Opus writer, 2026-12-04; gap survey task 2): Figure 1b and Table 12 restate Section 4's
definitions and decide nothing new. Authority for the split between Section 4 and Appendix D: RL-47 F-4, "the
method section keeps every definition the results use; examples, rationale and descriptive additions go to the
appendix" (RESEARCH-LEAD-DECISIONS.md at 492c636b3, lines 2021-2049). Table 12's last column paraphrases
Sections 3.2, 4.4-4.8 and 5.4; its separations follow FACT H06 (RL-4(viii)). Round 2 (same day; the lead's
reviewer-fix list of 2026-12-04, items M1-M4, from three simulated reviews): Table M1 is
numbered 12 in the main sequence (lead's answer 4; the next free number, so Tables 1-11 and their ruled and
checker-pinned captions keep their numbers); the two exploratory rows and the notation note (lead's answer 5;
no estimator text changed) are added; Figure 1c is the timing diagram of M3. The exploratory tables are built by
scripts/p1_explore.py (PR #1001) and are run by the lead on released data. Round 3 (review of PR #998, F4-F6,
F9): the timing row names ±g as the registered sensitivity range; the floor row names the floor session, the
pairing of a contrast's two floor sessions and the refusal above 16 units; the dominance row gives the R and R_cm
numerators separately (scripts/independent_recompute_b5.py:1438-1448); the drift row holds all else fixed; the
rails' row names both terms of each share (Section 3.2, Table S1 and Section 6.8's whole-machine line). Round 4
(review of PR #998 round 2, R1 and R7; RL-243 decision 4): the enclosure and drift rows and their caption
sentences are removed, because both analyses now sit in the exploratory block at the end of Part 1's results; the
rails' row takes the review's first two cells, which give the two denominators apart (Table S1's idle-subtracted
USB-C plus signed battery term; the replication's gross USB-C meter energy), from
scripts/independent_recompute_b5.py:2043-2118 (machine_member: "rho": rail / machine with machine =
meter["delta_J"] + battery["delta_J"]; the phase branch's "gross_share": gross_rail / energy). -->

### F.6 A run and its phases in full (Section 4.1)

A **run** is one inference request executed in its own process. Its steps are: an idle baseline, in which the
sampler records the quiet machine for a fixed number of records (576, about 75 s); **idle admission**, a set of
tests that the baseline was quiet; one untimed warm-up generation of the same request, so that the measured
request does not pay first-call costs; the **measured request**; and clean-up. One continuous sampler process,
the **sampler stream**, runs from the start of the baseline to the end of the measured request. Between runs a
**cooldown** waits until a short power reading is at most twice the previous run's baseline power with the
operating system's thermal state nominal, or until 300 s have passed.

The program that runs the model stamps a start marker and an end marker for each phase on the host (Table 13).
Prefill starts just before the generation stream is opened. When the stream first yields an output token, the
program stamps prefill's end and then, separately, decode's start; the two are consecutive clock readings, so the
short gap between them belongs to neither phase. Decode ends with a marker stamped after the stream is exhausted
and the end-of-sequence setting is restored, so host work after the last token falls inside decode. The markers
are host events, not GPU completion times.
<!-- Round 3 (review of PR #998, F2): the base text placed both edges at tokens ("Prefill ends, and decode begins,
at the first streamed output token. Decode ends with the last output token."). The markers the reduction pairs
are, in joulewise/adapters/mlx_runtime.py at 1e77a4f71: prefill phase_start at :825, before stream_generate is
called; prefill phase_end at :879 and decode phase_start at :887, inside `if index == 0:` at :846; decode
phase_end at :960, after the loop and the `finally` that restores EOS at :920. The reducer pairs one phase_start
with one phase_end per phase: joulewise/reduce.py:625 through joulewise/bundle_read.py:576, and the independent
recomputation at scripts/independent_recompute_b5.py:453-462. -->

**Phase energy by overlap.** Each power record contributes its average power multiplied by the length of the
overlap between its support and the phase (Figure 1a). Records wholly inside the phase count in full, a record that
straddles an edge counts in proportion to its overlap, and records outside count zero. No idle power is
subtracted: the energy is **gross**.

This rule, which we call the **held-average reconstruction**, assumes power is constant within each record. It
yields an *assigned* phase energy. It does not bound the physical energy of the phase under arbitrary power
variation inside a record; a record that straddles an edge could, physically, have spent all or none of its
energy on either side.

**What is estimated.** The registered phase energy is therefore the gross processor-rail energy *assigned* to
the runtime-stamped interval under the held-average reconstruction, on the scale that `powermetrics` reports. It
is an allocation of measured record energy, not a measurement of how the hardware's energy divided at the edge.

**Minimum record support.** A phase needs at least three records with positive overlap or the reduction refuses
it. Three allows a phase to cross two boundary records and contain one whole middle record. This is a fixed
cutoff, not a proof of adequate precision. The 42-token prefill of the decode workload lasts a few tens of
milliseconds, shorter than one record, and is registered in advance as not resolvable; it is never reported.

### F.7 Where the edges are, and Table 13 in full (Section 4.2)

Power records are stamped by the sampler; phase edges are stamped by the program that runs the model. To give
each phase its records, the two time bases must be laid on one timeline. Three bounds limit how well this is
done.

**The fiducial bound b (calibration with commanded pulses).** Before the first run of each session and after
the last, a **calibration capture** drives the GPU through 59 commanded one-second matrix-multiplication pulses
on a fixed schedule (Appendix D.2). For each pulse, an estimator fits the power records with a baseline plus a
rectangle whose onset and offset may be displaced from the commanded times, and returns every displacement
whose fit loss lies within a prescribed tolerance of the best fit's, max(1, 0.05 × best loss), each interval
then widened by the half-width of that pulse's commanded time stamp. A capture's **fiducial bound** is the largest absolute
displacement over all pulses, plus the uncertainty in placing that capture's trace on the wall clock.

The two captures form a **bracket**. A pre-registered
**calibration acceptance**, derived from earlier captures, refuses a session whose opening capture exceeds a
screen or whose two captures differ by more than an allowed drift
({{FILL: P1-M-ACCEPT | the registered acceptance constants for each block: pre-capture screen, bracket screen and drift limit, from the acceptance files named in the registrations}}). The session's **operative
timing bound** is

  b = max(opening, closing) + max(|closing − opening|, s_bracket),

where s_bracket is a fixed minimum allowance for movement between the two captures, taken from the acceptance.

**The clock bounds m and s.** The sampler records carry whole-second wall-clock labels. Each wall-clock reading
is bracketed by readings of the machine's monotonic clock (a counter that is never corrected to civil time). A
rate-aware fit uses those readings and the record labels to obtain an admissible interval for the first record's
end. Its midpoint places the first record. Let s be the span from the smallest lower to the largest upper
wall-minus-monotonic offset across the bracketed readings. The **effective clock bound** m<sup><a href="#note-m">a</a></sup> is the half-width
of the first-record endpoint interval plus s, the timestamp resolution and numerical padding, rounded outward.
The registered reconstruction uses m for the common trace shift and also uses s in the per-marker range.
<!-- Round 4 (review of PR #998 round 2, R2; lead 2026-12-04 13:40): m, s and g as the code computes them. The
replaced text called m the fit's spread and s "the change in wall-minus-monotonic time over the run's sampler
stream", a separate quantity; in the code m already contains s, and s is a span over the bracketed readings, so
it can be positive when the first and last offsets are equal. File:line at 1e77a4f71, unchanged at ea68fe4f3:
joulewise/uncertainty_evidence.py:354 _offset_envelope_s, with :365 raw_lowers.append(stamp.epoch_s -
stamp.monotonic_after_s), :366 raw_uppers.append(stamp.epoch_s - stamp.monotonic_before_s) and :372
max(raw_uppers) - min(raw_lowers), the unpadded span s;
:1311 half_width_ns = (anchor_upper_ns - anchor_lower_ns) / 2; :1321-1325 exact_placement_bound =
anchor_only_bound + Fraction(stamp_resolution_s) + Fraction(NUMERIC_PADDING_S); :1326 exact_effective_bound =
exact_placement_bound + Fraction(offset_span_s); :1328 effective_bound_s =
_round_outward_up(exact_effective_bound), emitted at :1360 as "effective_clock_anchor_bound_s", that is, m;
joulewise/reduce.py:1810 bundle_bound_s = float(derivation["effective_clock_anchor_bound_s"]), :1811 edge_span_s =
float(derivation.get("wall_minus_monotonic_span_s", 0.0)), :2220 common_only =
_anchor_shift_envelope(contributions, bundle_bound_s) and :2225 edge_bound_s = fiducial_bound_s +
wall_minus_monotonic_span_s;
scripts/independent_recompute_b5.py:397 self.m = get(anchor, "effective_clock_anchor_bound_s"), :398 self.s =
get(anchor, "wall_minus_monotonic_span_s"), :230 def shift_envelope(records, onset, offset, b, span, clock), :231
g = b + span, and :236 shifts = {-clock, clock}. docs/paper/paper1/figures/build_figures.py draws the same
definitions in Figure 1b and 1c. -->

**The edge bound g and the first-kind timing bound.** Each phase marker is moved over ±g, g = b + s, and the
whole trace over ±m. The range ±g is a registered sensitivity range, not an observed location of the true edge:
b is measured on pulse edges, and its transfer to inference markers is the untested assumption below. A run's **first-kind timing bound** is the largest change in its assigned
phase energy over every independent displacement of the two edges within ±g and every common shift of the trace
within ±m.

The pulse calibration measures how the sampler places the edges of long, square GPU work. Inference has a
different sequence of work at the prefill-to-decode transition. Applying the pulse-derived bound to inference
edges is an assumption that this study did not test (Section 9).

| Element | What it is in this study | Where it enters | Defined or printed |
| --- | --- | --- | --- |
| Record cadence | The requested cadence is one record per 100 ms. Reconstruction uses each retained record's own elapsed duration. Section 3.1's width slot concerns the pre-collection probe | Sets the record supports | Section 3.1, pre-collection probe slot |
| Record support | Each record's support ends at its placed time and starts its own elapsed time earlier; consecutive supports join end to start, so a stream has no gaps between records, and a delayed record covers a longer support | Phase energy by overlap | Section 4.1; support construction in `joulewise/adapters/powermetrics.py` |
| Record integrity | Capture parsing records a drop when plist decoding fails on the last nonempty frame after an earlier frame parsed. Other decoding or required-field failures refuse the capture. Accepted clock evidence requires a whole-second native label and positive elapsed duration for each retained record. The independent recomputation marks a run unusable if its primary plist is missing or unreadable or its placement anchor is unavailable. Its parser requires each nonempty frame to decode. Elapsed-duration tiling by itself cannot reveal an omitted frame | Refuses the capture, or removes the run | Code: `joulewise/adapters/powermetrics.py:1753` (`_parse_powermetrics_records`), `:2056` (`_powermetrics_documents`) and `:2259-2280`; `joulewise/uncertainty_evidence.py:976-1023`; `scripts/independent_recompute_b5.py:354-380` (`plist_records`) and `:412-448` |
| Record time stamps | Whole-second wall-clock labels; a run's records are placed by anchoring the first record's end to the middle of the interval the clock fit allows, then adding each record's elapsed time | Through m | Section 4.2; timestamp derivation in `joulewise/adapters/powermetrics.py` |
| Phase markers | Host events of the program that runs the model, one start and one end per phase: prefill starts before the generation stream opens; at the stream's first yield, prefill's end and then decode's start are stamped as two consecutive readings; decode ends after the stream is exhausted and the end-of-sequence setting restored, not at the last token. Not GPU completion times | The reduction pairs one start with one end per phase; each marker is moved over ±g, the registered sensitivity range | Section 4.1; code: `joulewise/adapters/mlx_runtime.py:825`, `:879`, `:887`, `:920`, `:960`; reducer `joulewise/reduce.py:625` (`joulewise/bundle_read.py:576`) and `scripts/independent_recompute_b5.py:453` |
| Clock map, wall to monotonic | The fit gives an admissible interval for the first record's end. The effective bound m adds its half-width, s, timestamp resolution and numerical padding, rounded outward | The whole trace shifts within ±m | Section 4.2; code: `joulewise/uncertainty_evidence.py:1311-1328` |
| Movement within a stream | s is the span of the bracketed wall-minus-monotonic offsets across the stream's clock readings. It enters both m and g | m; g = b + s | Section 4.2; code: `joulewise/uncertainty_evidence.py:354-372` |
| Commanded-pulse fit | Each capture fits onset and offset displacements for its commanded GPU pulses, projects the region within max(1, 0.05 × best loss) of the best fit, and widens each edge interval by that edge's commanded timestamp uncertainty. The capture bound adds its trace-anchor uncertainty to the largest absolute displacement. The opening and closing bounds combine with the bracket allowance as defined in Section 4.2 to give b | g = b + s; the acceptance can refuse the session | Section 4.2; Appendix D.2; code: `joulewise/powermetrics_fiducial.py:856-877`, `:1045` |
| Minimum record support | At least three records with positive overlap | Refuses the phase | Section 4.1 |
| Exclusions | A run that fails a registered check removes its whole unit, a repeat or a quad | The kept units of each cell | Section 4.3; Table 1 |
| Realized record widths and gaps, marker ranges and integrity counts per workload | **Missing from this draft.** No realized per-workload record width or gap summary, no realized range of marker displacement and no count of record-integrity refusals is printed; Section 3.1's slot holds pre-collection probe widths only. Per-cell timing bounds are in Table S5 | — | Not printed |

<!-- The caption of the full Table 13 as printed before the condensation, verbatim (its key, Table 13, is the
condensed table's in Section 4.2):
*Table 13. Timing elements of a run: what each is, where it enters the analysis and where it is defined or
printed. Design constants and rules only; no measured value. Code pointers are file:line at commit `1e77a4f71`.
Figure 1c draws the markers and timing terms on one timeline.*
-->

**What the pulse bracket checks, and what it does not.** The bracket checks how the sampler places the edges of
long, square GPU pulses at the session's two ends, under that session's clock fit, and the acceptance refuses a
session whose captures fail its screens. It does not observe the measured requests. It says nothing direct about
where the sampler places the first-yield markers, about work in which CPU and GPU activity overlap or the GPU runs
ahead of the program, about a change of power state at an edge, or about the delay between the device's work and
the program's markers; and a timing excursion between the two captures that has passed by the closing one
leaves no trace in it. The clock calculation constrains placement of the record trace and accounts for movement
between clocks during that stream. Transfer of the pulse-derived allowance to inference markers remains untested.
<!-- M3 (lead's reviewer-fix list, 2026-12-04; simulated measurement review concern 2). Table 13 restates
Sections 3.1, 4.1-4.3 and the code's support and timestamp rules (joulewise/adapters/powermetrics.py,
TIMESTAMP_DERIVATION and samples_from_records at 1e77a4f71). It adds no measured value; the realized record
widths stay in Section 3.1's placeholder. The "does not" list follows the measurement review's concern 2 and
this section's own transfer paragraph. Round 3 (review of PR #998, F2 and F5): the phase-marker row now names the
markers the reducer pairs, with file:line; record integrity is a row of its own, from the parser and the
recomputation; the pulse-fit row and Section 4.2 state the loss tolerance max(1, 0.05 × best loss) and the
commanded-stamp widening (joulewise/powermetrics_fiducial.py:858, :874-877, :1045); ±g is labelled a registered
sensitivity range; s is kept apart from the clock fit; the missing realized summaries are marked as missing.
Round 4 (review of PR #998 round 2, R2 and R5): the clock, movement and pulse-fit rows take the review's
definitions (m contains s; s enters both m and g; b combines the two captures' bounds with the bracket allowance);
the cadence row labels Section 3.1's width as the pre-collection probe; the integrity row states each parser's
rule for a malformed final frame (joulewise/adapters/powermetrics.py:2062-2075, a plistlib failure on the last
nonempty frame after an earlier one parsed is recorded as a drop and every other failure raises; the independent
parser, scripts/independent_recompute_b5.py:354-380, calls plistlib.loads on every nonempty frame and has no such
recovery, and :412-448 sets usable False when the placement is missing); the final paragraph's last two sentences
are the review's. -->

### F.8 Reported phase energy and its interval in full (Section 4.3)

A **reported cell** is one energy per model and phase, from that model's runs of one workload in one session:
10 **absolute repeats** (single runs) and 10 **null quads**. A **quad** is four consecutive runs in the order A,
B, B, A; in a null quad A and B are the same model and workload, so any difference between the sides comes only
from the instrument and the machine. A **unit** is what the statistics treat as one independent draw: one repeat
or one whole quad. The repeats and the quads are the two **strata**. Removing a run removes its entire quad,
preserving the four planned positions. Cancellation of additive linear drift also requires matching mean
observation times on the two sides (Section 4.8). A cell needs at least five kept units in each stratum.

For a cell with n_r kept repeats (energies r) and n_b kept quads (quad means q):

1. **Mean.** m = 0.2 × mean(r) + 0.8 × mean(q), with weights fixed by design (Appendix D.3).
2. **Variance.** V = 0.04 × s_r² / n_r + 0.64 × s_q² / n_b, with sample standard deviations (divisor n − 1).
3. **Half-width.** h = t(0.975, min(n_r, n_b) − 1) × √V, using the smaller stratum's degrees of freedom.
4. **Recorded bounds.** B is the sum of three stratified averages (0.2 × repeat mean + 0.8 × quad-member mean) of
   per-run bounds: the first-kind timing bound (Section 4.2); an interpolation bound, which is identically zero
   for these interval-support records; and half the session's drift allowance (Section 4.7).
5. **Interval.** [m − h − B, m + h + B], not clamped at zero.
6. **Per-token value.** For decode, m divided by the 512 runtime-observed output tokens ("decode-phase energy per
   output token; 512 output tokens, 511 of them generated in the decode phase"); for prefill, m divided by the
   2,048 prompt tokens.

The interval covers run-to-run and quad-to-quad variation inside one session over the kept units, plus the
recorded bounds. It does not cover variation between sessions or days, nor any bias from which units were
removed. Treating consecutive units as independent is a modelling assumption, since they share slow drifts
(Appendix C, Single window).

The two parts of the width are of different kinds. h is a conditional statistical uncertainty: it holds given
the kept units, their treatment as independent draws and the Student-t model. B, like D for a contrast (Section
4.8), is a recorded allowance for the modelled timing and drift displacements, added in full rather than
estimated. The interval is therefore conditional on the stated timing, drift and selection assumptions; it is
not a calibrated coverage statement for power shape within a record, for the transfer from pulses to inference
(Section 4.2), for the counter's gain or for floors carried between sessions.
<!-- M4 (lead's reviewer-fix list, 2026-12-04; simulated statistics review concern 4, measurement review concern
4): labels beside the registered definitions above, which are unchanged. -->

### F.8.1 The attribution floor in full (Section 4.4)

The first-kind timing bound enters each interval only through its average over the cell's runs. But every run of
a session is reduced under the same operative timing bound: if the sampler's edges sit late, they sit late in
every run, so this part of the uncertainty does not shrink when runs are averaged. We therefore print beside
each cell its **attribution floor**: the largest first-kind bound over the cell's kept runs, with the run that
attains it. It is printed and not added to the interval. Each cell carries the registered fixed sentence that
says so (Appendix C, Attribution floor): the bound says how far the assigned energy moves when power is taken as
constant within each sampler record, and it is not a bound on the physical energy of the phase.


### F.9 The detection floor in full (Section 4.5)

The **detection floor** of a model and phase is a registered, session-specific decision threshold, computed from
runs that do the same thing in that model's floor session. A model contrast is measured in its own session. Its
estimate must exceed the larger of its two paired floor sessions' gates in absolute value for the contrast to be
resolvable, one floor session per model (below). Its decision interval separately includes the contrast
session's own drift allowance (Section 4.7). The floor is not the largest difference the instrument can produce, and it states no
probability of detecting a real difference. It has two forms.
<!-- M4 (lead's reviewer-fix list, 2026-12-04; simulated measurement review concern 4, statistics review concern
4). The replaced sentence ("the largest difference the registered estimator allows between runs that do the same
thing; hence the smallest difference that this analysis will call resolved in that session") was not ruled text:
its second clause came from consistency-pass item A29 (docs/run_reports/2026-11-13-paper1-consistency.md),
applied in PR #761, and no RL entry fixes it. The estimator below is unchanged. Round 3 (review of PR #998, F4 and
F8): the floor's session and the contrast's session are named apart, following this section's own floor-gate
paragraph and scripts/independent_recompute_b5.py:1692; the refusal above 16 units, moved to Appendix D.4 in round
1, is restated here because the results use it (RL-47 F-4; corner_max and floor_estimate at
scripts/independent_recompute_b5.py:1407-1427). Round 4 (review of PR #998 round 2, R4): the gate is compared
in absolute value, as evaluate_outcome does (scripts/independent_recompute_b5.py:1533-1535, abs(mean) <= floor
gives not_resolvable), with contrast_floor at :1692-1697 taking the larger side's gate. -->


- **Absolute form**, from the kept repeats v₁ … v_n: deviations are vᵢ − mean(v); the prediction term is
  t × s × √(1 + 1/n), with s the sample standard deviation of the deviations and t the two-sided 95% Student-t
  value at n − 1 degrees of freedom.
- **Comparative form**, from the kept null-quad differences d = (B₁ + B₂ − A₁ − A₂)/2: deviations are the d
  themselves, not re-centred; the prediction term is |mean(d)| + t × s × √(1 + 1/n).

In both, the **point floor** is max(largest |deviation|, prediction): the first term keeps the largest
displacement already observed, the second is, under an independent-normal model, a two-sided 95% prediction
amount for one further value. It is not a deterministic bound on future errors.

**Corner widening.** Each value may lie anywhere within ± its timing half-width wᵢ. For the absolute form, wᵢ is
the largest distance of the run's phase energy from its unshifted value over the timing movements of Section
4.2. For the comparative form, each phase edge is treated as shared by the quad's four runs and moved by one
common amount within ±b, and each run's remaining local clock uncertainty is added. The **corner-widened floor**
is the largest point floor over every corner of the box of values, enumerated exactly; with more than 16 kept
units the program refuses the floor rather than approximate it (Appendix D.4). The **operative floor** is
max(point floor, corner-widened floor).

**Small-sample guard.** For fewer than ten kept units the operative floor is multiplied by
g(n) = √(9/(n − 1)), which is undefined below five (Appendix D.4).

A **model contrast** (Section 4.8) is judged against a **floor gate**. Each form first adds the floor session's
whole gross drift allowance to its guarded operative floor, giving `drift_widened_guarded_floor_j`.
For each model and phase, `floor_abs_j` and `floor_cmp_j` are those two drift-widened values, and the cell's
`floor_gate_j` is their maximum; the contrast uses the larger gate of its two sides. The allowance is added
after the guard, once per form. It does not enter the point or corner-widened diagnostics, the dominance ratios,
or the attribution floor. Each floor is disclosed with the guarded operative value, the allowance and its source,
and the resulting published floor. The contrast's decision interval separately carries the contrast session's
allowance (Section 4.7). The blind ruling of 12 October corrected the analysis plan's contrary description
without changing the code (Section 5.5). A detection floor is *attribution-limited* (class `attribution_limited`
under D-078) when its published value is set by the clock-anchor timing bound.
<!-- FACT H05: RUN_STATE item 33(b); l9-rulings/RULING.md:117-136 (J5); detection_floor.py:1534-1536,1818-1838. -->

### F.10 The dominance ratio in full (Section 4.6)

For each model, phase and floor form we print

  R = (corner-widened floor, unguarded) ÷ (point floor, unguarded).

R ≥ 2 (equality passes) means that letting each value move within its timing box at least doubles the floor.

For the comparative form we also print R_cm, a sensitivity replay in which each quad's energy allowance, derived from shared edge movements, is applied with *one* sign across all quads, and each quad's own local
uncertainty with its own sign, over every sign combination. R_cm retains one shared sign for scalar energy
allowances; it does not replay one physical time shift in every quad, and passing it licenses no claim of
robustness to a common physical timing error.

Two models, two phases and two forms give eight R values and four R_cm values. They share runs and are
correlated; "independent" in the registered name of R refers to the independent-corner box, not to statistical
independence. **Branch A** holds when every one of the twelve is at least 2, and licenses the sentence that timing
attribution dominates the detection floor. Otherwise **branch B** reports each
ratio that failed. A zero denominator refuses; no infinity is ever printed. Every ratio is printed with its
numerator, denominator and n, and labelled "point diagnostic; no interval".

The attribution floor of Section 4.4, the detection-floor class `attribution_limited` under D-078, and the
dominance branch are separate quantities. A floor-class label alone does not select the dominance branch.
<!-- FACT H06: paper-audit C-2/F-10; RL-4(viii); D-078 and D-165. -->

### F.11 Drift in full (Section 4.7)

The instrument may read differently at the end of a session than at its start. Each session runs a fixed
**reference workload** (Qwen2.5-1.5B, a 1,024-token prompt, 256 output tokens) at fixed places: a **corpus** of
18 reference runs at the start, then a **start triplet** of three, one **midpoint reference** between the decode
and prefill halves, and an **end triplet** of three. The reference energies are never science measurements.

**Drift screen.** The session passes when the absolute difference between the end-triplet and start-triplet
means is at most the bound, on gross energies and again on idle-subtracted energies. A session that fails is excluded. A session with too few clean corpus runs or too few surviving references has an **undefined** screen (Appendix D.6): it has no drift allowance, and it cannot count.
The **bound** is the larger of two terms (formula in Appendix D.6): an envelope term, the widest gap that a start
mean and an end mean of the realised sizes could show if both were drawn from the session's clean corpus, and a
prediction term, a 95% repeatability bound for the difference of two such means when nothing drifts.

**Drift allowance.** A = max(bound, spread), where the spread is the largest minus the smallest of the start
mean, the midpoint energy and the end mean. Each run carries ½A into its cell's B, so a contrast, which differs
two sides, carries it once. A lost midpoint reference leaves the allowance on the start and end references only,
which cannot see an excursion that reverted before the end; this is disclosed with a fixed sentence.

**Scaled sensitivity line.** Each replication cell also prints a labelled line with the allowance term
multiplied by max(1, E/E_ref, T/T_ref), where E and T are the cell's mean energy and mean phase duration and
E_ref and T_ref those of the surviving references (for a contrast, the maximum of this factor over both sides).
The line changes no registered number.

### F.12 Model contrasts, outcome words and the claims ladder in full (Section 4.8)

A **contrast** compares two models on the same workload in **contrast quads** ordered 1.7B, 8B, 8B, 1.7B. Each
kept quad k gives d_k = (B₁ + B₂)/2 − (A₁ + A₂)/2, with B the 8B side. Over n kept quads (at least five of ten):

1. d̄ = mean(d_k); se = s_d / √n.
2. **Metrology interval**: d̄ ± t* × se, with t* the 0.975 Student-t value at n − 1 degrees of freedom rounded to
   three places. No extra error term is added for phase energies, because each run's random error is already in
   s_d.
3. **Deterministic bound D**: for each recorded bound kind, a quad's bound is the A-side mean of its two runs'
   bounds plus the B-side mean; D sums, over kinds, the mean over kept quads. The **decision interval** is the
   metrology interval widened by D on both sides. Errors common to every run (a timing bias, a drift) are carried
   by D and the attribution floor, never by the statistical interval.
4. **Test**: t = d̄ / se, two-sided. The two primary contrasts (decode and prefill) form one family corrected by
   Holm's method at α = 0.05 [26]; a contrast that cannot be estimated keeps the family size at two.
5. **Floor gate** (Section 4.5).

A **leave-one-quad-out** check recomputes the contrast without each kept quad in turn. If dropping some quad
changes the sign, the floor status, the Holm decision or the outcome, the contrast is *verdict-influential*. If it
moves d̄ by more than a quarter of the floor gate, that is reported.

The outcome is one of four registered words, decided in this order of precedence:

- **not estimable**: a required input is missing or invalid, which includes fewer than five kept quads;
- **not resolvable**: there is no floor, or a required error term is unknown, or |d̄| does not exceed the floor gate, or the decision interval contains zero while the metrology interval does not. A session with an undefined drift screen (Section 4.7) has no allowance, so no deterministic bound D and no decision interval, and its contrast falls here;
- **unresolved**: the metrology interval contains zero, or Holm's correction does not reject;
- **direction supported**: otherwise; the direction is the sign of d̄.

**The claims ladder** caps how strong a sentence may be. **L1** (instrument result): on this exact stack and
boundary, this quantity was observed, with its interval. **L2** (comparative result): one condition differed
from another within one boundary, with intervals reported, interleaved order and the effect above the detection
floor. A contrast reaches L2 only when its outcome is *direction supported*, its direction is the registered one
(8B uses more phase energy than 1.7B), it is not verdict-influential under leave-one-quad-out, and it remained
confirmatory (no replacement or extra run was added after the fact). Otherwise it is reported in L1 wording.
Higher levels (a model checked on held-out cells, replication on other machines) are out of reach in Part 1.
The two floor packs' reported cells, collected in separate sessions in a fixed order, are printed side by side
at L1 and are never differenced into a comparison.

**What the fixed quad order removes, and what it does not.** A quad's d_k removes an additive drift that is
linear in time only when the two sides' mean observation times coincide, as they do for four equally spaced runs.
Runs of unequal duration or cooldown move the two sides' time centroids apart, and part of a linear drift then
stays in d_k. The order does not remove curvature: an additive drift c·j² at run positions j = 0 to 3 adds −2c to
every quad's d_k. Because the order is fixed (1.7B, 8B, 8B, 1.7B in every quad of every session), an effect tied
to a run's position in the quad, or carried over from the run before it, would repeat in every quad, in every
session and in every leave-one-quad-out recomputation. The registered tests assume such effects are absent; the
design cannot detect them.
<!-- M4 (lead's reviewer-fix list, 2026-12-04; simulated statistics review concern 4, measurement review concern
4, systems review concern 4). Design statement beside the registered definitions, which are unchanged; the -2c
term is the statistics review's, checked by hand: (1 + 4)c/2 - (0 + 9)c/2 = -2c. Round 4 (review of PR #998
round 2, R1; RL-243 decision 4): the pointer to the drift table is removed; the exploratory drift analysis is in
the labelled block at the end of Part 1's results. -->

## Appendix G. Design, changes after registration, blinding, release and the second implementation in full

This appendix holds, byte for byte and in their original order, the parts of Section 5 that the condensation moved out of the main text (Appendix E.0); each subsection names the main-text section it continues. Former Section 5.8, the release timeline, is in Appendix E.

### G.1 Models, workloads and stack in full (Section 5.1)

Part 1 uses two models from the same family, Qwen3-1.7B and Qwen3-8B, both quantized to 4 bits (each weight
stored in 4 bits with a scale and offset per group of weights) and published as MLX checkpoints. Model files,
tokenizer, runtime packages, kernel library, sampler and output policy are pinned by hash for every run
(Qwen3-1.7B-4bit at revision 3b1b1768f8f8…, artifact SHA-256 e1a4505d32a9…, and Qwen3-8B-4bit at revision 545dc4251c05…, artifact SHA-256 3e0fb77e7ce1…; mlx 0.31.2, mlx-lm 0.31.3, mlx-metal 0.31.2, numpy 2.5.1, safetensors 0.8.0, tokenizers 0.22.2, transformers 5.12.1, under Python 3.13.1; chat-template SHA-256 87a2728cb8dc… for both models; the prefill prompt built under tokenizer SHA-256 aeb13307a71a…; from the identity pins (`configs/campaigns/v5_claim_25g83/identity_pins.json`, bound by the seal record), the floor packs' decode prompt manifests and the prefill prompt pin). Two workloads are registered:

- **Decode workload.** One fixed prompt of 42 tokens, rendered through the model family's chat template with
  its "thinking" mode off. Generation is greedy (the most probable token each time) and forced to exactly 512
  output tokens by suppressing the end-of-sequence token. Its decode phase is reported. Its 42-token prefill is
  registered as not resolvable and never printed.
- **Prefill workload.** One fixed prompt of exactly 2,048 tokens, with 512 output tokens. Its prefill phase is
  reported. The length was chosen in a pre-collection probe as the shortest of 512, 1,024, 2,048 and 4,096 tokens
  at which every probe run of the smaller model overlapped at least five sampler records
  (the selection record `configs/campaigns/d117_floor_qwen3-1p7b_v5/prefill_pin/selection.json`, SHA-256 c694c4884ff7…, one record shared by the three packs).

### G.2 Packs and the shape of a session in full (Section 5.2)

A **pack** is a frozen, hash-pinned plan for one measurement session. Three packs are registered:

- the **1.7B floor pack** measures Qwen3-1.7B's reported cells and detection floors;
- the **8B floor pack** does the same for Qwen3-8B;
- the **contrast pack** measures the two contrasts, decode and prefill, in contrast quads.

A **session** is one armed span (armed: allowed to start, Section 5.3) on the measurement laptop: one unattended collection of a whole pack, of roughly six hours. Its runs are its **member runs**. No other workload is permitted, and a live AI agent process is treated as a hazard (Sections 5.3 and 8.3). Its shape is fixed (Figure 2): a fixed 60 s idle wait (registered as the settle; it is a duration, not a test of the machine's state); the opening
calibration capture; the 18-run reference corpus; the start triplet; the decode half; the midpoint reference;
the prefill half; the end triplet; and the closing calibration capture. In each floor pack each half holds 10
absolute repeats followed by 10 null quads (50 runs); in the contrast pack each half holds 10 contrast quads (40
runs), with one diagnostic reference run in the middle that enters neither the drift screen nor the allowance.
Quad order in the contrast pack is fixed, 1.7B, 8B, 8B, 1.7B, and not randomized: a linear drift cancels inside
each quad when the two sides' mean observation times coincide (Section 4.8), a curved drift does not.

![Figure 2. Shape of one measurement session (schematic).](figures/fig_p1_session_shape.svg)

*Figure 2. Schematic, no measured data. One session, left to right: settle, opening calibration capture,
reference corpus, start triplet, decode half, midpoint reference, prefill half, end triplet, closing capture.
The floor packs fill each half with 10 repeats and 10 null quads; the contrast pack with 10 contrast quads around
one diagnostic reference. Widths are not to scale.*

### G.3 The primary block in full (Section 5.3)

A **block** is a registered set of sessions. The primary block (registered internally as measurement block 5) collected one analysed session of each pack.
Its registration, analysis plan, flag catalog and an inventory of the SHA-256 digest of every code and
configuration file a session reads were committed together and sealed by an independent judgment before the
first session armed. There were two seals: prospective Erratum 1 required a second seal; Errata 2 and 3 later
governed only the attempts to which they applied. Every session ran from a separate checkout at its governing
sealed commit and applicable pins. The seal and erratum history is part of the change disclosure (Section 5.5).
<!-- FACT H07: SEAL_RECORD.md (docs/process_traces/2026-10-07-block5-seal/), Erratum 1 and Addenda 3-4; RL-5 item 2. -->

**What refuses, and what is only recorded.** A session is *armed*, that is allowed to start, only after direct
measurements show none of the registered physical hazards: a clock step or drift beyond budget, running on battery
or charging, thermal pressure, an outside process drawing power, too little free disk, a sampler that is not
sampling, and an AI agent process alive on the machine (an agent process draws {{FILL: P1-AUTO-AGENTPOWER | range of processor power drawn by an idle AI agent process, from the replication registration's hazard definition}} while nominally idle).
During the session a monitor measures the same hazards. Only a directly measured physical hazard refuses
collection or removes data. Every other condition is written as a **flag**, a recorded code beside the data, and
a registered catalog gives each code exactly one effect: exclude the run, exclude the session, or disclose only.
Battery assist (the battery helping the adapter at peak load) is disclosed, not excluded, because excluding it
would select runs by load; each affected cell also prints a labelled line without the assisted units. Removals
by three load-correlated codes (two thermal-pressure codes and outside-process overlap with a request) are
likewise accompanied by a labelled line computed as if those codes had not applied.

**Attempts.** An *attempt* is one try at a session. An attempt that a physical hazard stopped, or that the drift
screen or another session-level rule excluded, is kept, listed and never analysed; the pack is re-armed. Re-arming
may depend only on structure (verdicts, flag counts, unit counts), never on an energy. The attempt history of every
pack is printed with the results (Section 6.1).

### G.4 The replication block in full (Section 5.4)

A single session says how much a number moves from run to run within about six hours, and nothing about whether it holds on another day. The replication block (registered internally as block 6) was designed, registered and collected before any primary-block number was seen, so that it would be collected whatever the primary block showed. Which program prints its numbers, and how agreement with a second computation is shown, were fixed later, by dated entries made after the primary release and labelled as decided after primary-block outcomes were known (Sections 5.5 and 5.7). No entry changes the registered arithmetic. Its rules are:

- **Same experiment.** The same three packs and session shape, with no change inside a run: same models,
  workloads, prompts, token counts, idle baseline, cooldown rule and stage order. The four estimator source files
  are byte-identical to the primary block's.
- **What counts.** A session **counts** when no physical hazard stopped it and it carries no session-excluding
  condition. Those conditions are physical (a power-path change or clock step during calibration, an operative
  timing bound above a pre-set stop line, a stop for sampler loss, disk, heat, deadline or agent pauses); a
  number that would be undefined (missing calibration, too few clean references, fewer than five kept units in a
  target stratum, no science runs); wrong data (model files, runtime stack or number-bearing code differing from
  the registered ones); the drift screen; and structural failure of the collection code. Twenty-five of the
  primary block's 32 session-removing codes became flags only.
- **How many, and when it closes.** The target is 3 counting sessions per pack and the minimum 2. Sessions run in
  rotating rounds (floor packs and contrast pack in the orders 1.7B, 8B, contrast; then 8B, contrast, 1.7B; then
  contrast, 1.7B, 8B), so that slow changes of the machine spread over all packs and each pack's start time moves
  through the day. The block **closes** when every pack has 3 counting sessions or at the end of 1 November 2026,
  Pacific time, whichever is first; a pack with fewer than 3 is printed as **short**.
- **Floor pairing.** Each contrast session is judged against floors from a 1.7B and an 8B floor session: the same
  round's counting session if it exists, otherwise the next counting one, otherwise the previous one, and failing
  all of these the primary block's, labelled "floor from the primary block". Pairing depends only on which sessions
  count, never on an energy.
- **Estimators.** The primary block's four estimators, applied to each counting session separately; nothing is
  pooled across sessions.
- **The one new estimator**, a **between-session summary**: for each printed quantity, each session's value
  (the primary block's analysed session and every counting replication session), their mean and their sample
  standard deviation. No pooled interval, no test, and no claim rests on it.
- **The replication word.** A contrast is **replicated** when every counting replication session gives the same
  outcome word as the primary block's analysed session *and* the same sign of d̄; otherwise it is **not
  replicated**, and each session's word and sign are printed. If the primary contrast is not estimable, the word is
  not used. This definition was fixed before replication collection and is a description of agreement, not a new test.
- **The flagged-inclusive line.** Beside every registered result, a labelled line adds back the non-counting
  sessions that ran the registered experiment and can be computed, ignoring session-level exclusions. It never
  replaces the registered value and shows what the session-level rules cost.

Figure 3 shows the registered rotation as planned. It is not a record of what ran: the attempts as run, with their verdicts, are in the attempt ledger (Appendix E, Table E3).

Collection closed on 21 October 2026 with three counting sessions per pack, nine in total. The replication's
results were released on 13 November 2026 (Section 5.6) and are reported in Section 6.8.
<!-- FACT H08: paper-audit §4.2 (replication close), C-11; RL-6(e), DLE-10; RL-147 §8; RUN_STATE item 312. -->

![Figure 3. Registered rotation of measurement sessions (schematic, as planned).](figures/fig_p1_session_ledger.svg)

*Figure 3. Schematic of the registered rotation, as planned, with no outcomes. Rows are the primary block and the rounds of the replication block;
cells are the planned places of each pack in the registered rotation, with BYTES sessions planned between rounds
(Section 7.2). A cell is a place in the plan, not an attempt: a round label names a place in the rotation, a place
can hold more than one armed attempt, and a pack that has reached its target takes no further place. The attempts
as run, with their verdicts, are in Table E3.*

### G.5 Pre-registration and changes after registration in full (Section 5.5)

Each registration fixes, before its first registered session, which data count, the estimators, specified fixed sentences
for the outcomes, and the sizing. The primary block's files were sealed by recording their SHA-256 digests in a
seal record. At arm, the identity check refuses an OS-build or machine-model mismatch. An executed-code difference
is detected at harvest as `code.executed_differs_from_sealed` and excludes the session; changed seal documents
cause a harvest fault. The replication block's
registration passed an independent judgment and was committed before its first round began; the BYTES
registration likewise before its first registered session, after two check sessions that measured its models
without blinding and after which it settled further rules (Section 8.3; Appendix J.3).

Errors found after registration were handled in three ways, each recorded with its date and reason. A
**prospective erratum** changes a rule before any data it governs exist. A **registered deviation** records where
the executed procedure departed from the text. A **disclosed repair** corrects analysis or comparison code found,
after collection, to differ from the registered arithmetic; the repair restores the registered arithmetic and is
reported with the result, with the date and what could be read when it was made. In each block such a repair was
made after collection and before release: the primary block's r3 and r4, the replication's r2, and the BYTES
comparison program's (Sections 6.7 and 7.5). Keeping the registered estimator definitions did not mean that the analysis program or its reporting
rules stayed unchanged after collection. The primary block's history includes:

- two seals and three prospective errata, with attempt-specific applicability;
- the blind L9 rulings J1-J8, their erratum and roster ruling, and the later L9 addendum; in particular J5
  corrected the plan's statement about the floor session's drift allowance;
- D-188's result-equivalent analysis engineering, D-189's non-stopping claim-side-bound non-issuance, and
  D-190's handling of registered nulls in the disclosures;
- analysis versions r1 through r4 and DLE-0 through DLE-5: replacement of the Results cold gate by recompute
  agreement (0), verification of the pre-release dry-run outputs at release (1), the later-block production-path
  change and its coverage conditions (2), r3's disclosure-key correction and blind post-collection D5b
  reason-mapping correction plus the documented engineering and comparison changes (3), r4's campaign-log
  member-parse correction in the floor binder (4), and the comparator's floor-leaf coverage correction (5);
- the later reporting entries DLE-6 through DLE-10: the pre-print reader gate, placement, the phase-attribution
  limitation, fixed-sentence reporting, and printing the primary block while replication remains sealed;
- the entries DLE-11 through DLE-14, made after the release on 12 and 13 November 2026, none of which changes a
  number: a label and disclosed interpretations for the cross-instrument edge check (11, 12), the primary release
  recorded in the seal record five days late (13), and a cited rebind of an exclusion parameter after the fact (14).

The D5b correction followed a permitted structural read of floor-resolution status and reason words; it was not
a prospective change made before collection. These are changes to implementation, interpretation or reporting,
and cannot be hidden by saying that the estimators were unchanged.

The replication block's history adds the dated entries of its registration's §17, among them the entries, made
after the primary release and labelled as such, that fixed which program prints its numbers and how agreement is
shown (Section 5.4), and the repair r2 (§17-R13, adopted 13 November 2026). BYTES adds three registered
deviations: BY-BLIND-1, the two held-out timing reads of 27 and 28 October 2026, found by a check recorded before the
stage-1 commitment (Section 8.3); BY-LABEL-1, a change in how a model with no H1 word is labelled, made in the
analysis script and the twin but not the estimator, ruled on 12 November 2026 and entered on 22 November, after
the commitment and before any held-out row was read (Section 7.5); and BY-AGREE-2, the comparison program's repair of
3 December 2026 (Section 7.5). The event ledger (Appendix E, Table E2) gives the dated decisions, reads and entries
with their applicability and read state; the remaining entries of the three blocks are grouped in its last row
until their dated list is filled.
<!-- FACT H09: R2P P6/P7/P8; RL-5 items 1-2; SEAL_RECORD.md; l9-rulings/RULING.md J5;
L9-RULING-ADDENDUM.md; decision_log.md D-188-D-190; docs/analysis/b5/DEVIATION-LOG.md DLE-0-DLE-10, and DLE-11 to
DLE-14 by their headings (:945, :963, :980, :997; logged 2026-11-12, 2026-11-12, 2026-11-13, 2026-11-13).
Repair dates: DEVIATION-LOG.md DLE-3, DLE-4 (adopted 2026-11-07); replication §17-R13 (Section 6.7); BY-AGREE-2,
RL-235 §4.1 (RLD:29425-29427). Replication §17 entries after the primary release: Section 5.4. BY-BLIND-1: RL-201 §3.2
(RLD:24848). BY-LABEL-1: RL-201 §2.4 and §4.5 (RLD:24822-24824, 24922); entry commit `346d5ec60`
(2026-11-22 01:34 PST), Table E2. P1-DEV-LIST moved to Table E2; its description now names DLE-14 (round 3, ID
unchanged). The ledger sentence says what Table E2 holds and that its last row groups the rest for the fill (review
of PR #999 round 2, finding 6). -->

### G.6 Blinding and release in full (Section 5.6)

The rule for each block, from its first session until its release, is that no person or AI agent reads a measured energy, power, phase duration, floor, ratio, contrast, outcome word or calibration value. Three recorded departures are stated below, in Section 5.8 and in Section 8.2: status and reason words read before the primary release under a structural ruling, the BYTES held-out timing reads of 27 and 28 October 2026 (BY-BLIND-1), and a search on 3 December 2026 that printed fit-set attribution floors from the committed stage-1 files, with no held-out number read. For BYTES the rule covers its registered sessions; two check sessions before its registration was sealed measured its models without blinding, and their energies were read (Section 8.3). The replication block was under this rule from its first session until its release on 13 November 2026 (recorded below). The collection and analysis programs wrote
these into restricted files listed in a custody map; everything released during collection was **structure**
only: verdicts, whether a session counted, flag counts by code, kept-unit counts, hazard measurements, and timing
that is not a phase duration. A unit removed by a restricted code was reported only as "removed (restricted
code)".

Before the primary release, GAMMA floor-resolution status and reason words were read under a structural ruling;
the D5b reason-mapping correction was ruled after that read. This was a disclosed exception to the restriction
on reading analysis status, not a reading of measured values (Section 5.5).
<!-- FACT H10: R2P Decision 10(i), P8; DEVIATION-LOG.md:228-236,252-278; paper-audit C-9. -->

Before the primary release, the analysis programs ran end to end over the real archives in a **blind dry run**:
numerical outputs stayed in custody and only structure (exit codes, schema checks, refusal codes) was exposed.
A **release event** tied the digests of the sealed documents and final harvest records together. Under DLE-1,
the primary numbers designated for printing are the dry run's L9 outputs, produced before the event and verified
byte for byte at release, rather than outputs of a new post-event L9 run. Any unregistered analysis is labelled
exploratory. The replication stayed blinded until its own release, which required its closure and the prior primary release, because reading replication values first would have unblinded the same quantities. BYTES has a stronger, two-stage blinding
for its registered sessions, with hidden multiplicative offsets (Section 7.3).
<!-- FACT H11: R2P P2; DEVIATION-LOG.md:71-128 (DLE-1); paper-audit C-5/C-11; RL-147 §8; RUN_STATE item 312. -->

The primary block was released on 8 November 2026 at 11:17 PST, after its release check agreed; its record ties the sealed documents' digests to the three analysed sessions' harvest records and to the released output (`c06ee7c8…`). The record of that event was written into the seal record on 13 November 2026. The replication block was released on 13 November 2026 at 18:54:56 PST, when its release record was merged into `main` (`66469ccf4`). The record ties the registration (`7243a2bc…`), the flag catalog (`b5bce6c6…`), the custody manifest (`b2901d51…`), the nine sessions' harvest digests and the outputs of the blind dry run that print here (restricted `92e67c38…`, public `c2b5c409…`). The BYTES predictions were committed on 12 November 2026 (commit `569591e5…` on the protected branch `records/2026-11-bytes-stage1`; predictions file `a6cb172c…`; public on GitHub by 20:00:59 UTC), and the BYTES results were released on 3 December 2026 at 10:29:38 PST, when the stage-2 release record was pushed to the same branch (`8a5496581`). The record ties the commitment, the registration (`9e51eec4…`), the bytes manifest (`76452108…`) and the analysis input manifest built from it (`3cd3956e…`), the estimator (`18582818…`), the journal of the three held-out steps, the held-out key release of 3 December 2026, 00:38:54 PST and the outputs that print here (analysis `ea342505…`, twin `ef103066…`).<sup>[1](#bytes-manifest-note)</sup>

<a id="bytes-manifest-note"></a><sup>1</sup> The release record's prose names the analysis input manifest `3cd3956e…` as 'the bytes manifest'. The frozen bytes manifest is `76452108…` (registration §4). The record carries `3cd3956e…` directly. It binds `76452108…` through the registration and the estimator, whose digests it carries and which both pin that manifest.

<!-- P1-RELEASE-BYTES: clause from `records/2026-11-bytes-stage1@8a5496581:docs/bytes/stage2/RELEASE.md`
and `release-record.json` at the same commit. Event B push time from `docs/bytes/TIER-CALL.md`.
Manifest names and footnote follow RL-201c §3 (`ae8fb2660`). The footnote's last two sentences and "public on
GitHub by 20:00:59 UTC" are RL-243's replacements (RLD:29737-29745): GitHub logged the branch's creation with
`569591e5` at 19:59:21 UTC, and the 20:00:59 UTC push, whose receipt is used, carried its empty child `f50e80d16`
(RUN_STATE item 291b; RL-201c item 4, RLD:29572). -->

Section 10 reports on two looks at a second configuration, set up for a separately registered study: an idle-noise
read and a positive control. Whether each look entered this paper was decided by one test, fixed before either was read: its public record had to be on the project's main branch at 23:59:59 PST on 14 December 2026, as GitHub's log of pushes to that branch records. ⟨STAGED-RULESET: "That branch has refused history rewrites and deletion for every account since 4 December 2026, and the rule's own record shows no change since." prints only after the lead's step 4 check (RL-244 §B.1 and §E)⟩
<!-- RL-244 §E sentences 1 and 2, verbatim (RLD:30156-30157, placement RLD:30162); the first sentence of this
paragraph is this seat's and names the looks (drafted; OUTLOOK-INCLUSION-SHELLS.md §4). Sentence 2 is staged as a
visible pending marker (lead's decision of 2026-12-04 13:35), because its second half rests on a check due after the
cutoff: it prints only if step 4 of RL-244 §B.1 (RLD:30019-30028), run with the lead's inclusion item after the
cutoff, prints the ruleset line of RLD:30028 and no row. The lead then replaces the whole marker with the quoted
sentence and nothing else; otherwise the marker is removed and the output goes to the research lead (RLD:30157).
scripts/paper1_consistency.py reports the marker as pending-marker. Ruleset 28773225: RUN_STATE item 721.
Sentence 3 follows sentence 2 only once a read of either look has begun: "Each look's public record was
committed to that branch before anyone opened its numbers." (RLD:30158). No read had begun at RL-244 (RLD:29968,
30159). Every read that began is then listed after these sentences, with its date and status
(OUTLOOK-INCLUSION-SHELLS.md §4). -->

**Design counts of the second configuration (Section 10).** The counts that Section 10 gives are the design of the separately registered study, as the research lead's rulings fixed them: 36 planned idle-noise runs (RL-181; RL-243, amending RL-240); a positive control of twelve runs (RL-197); hidden decoding of 128, 256 and 512 tokens (RL-151, held by RL-197); and a single-core burn of 10, 30 and 90 s (RL-149 §2.5). RL-230 §3.6 fixes the Section 10 sentence that prints them.
<!-- Round 3 on PR #1030, gate item 2 (gate §6, head line 1062: no same-study support for 36, 12, 128/256/512 and
10/30/90 s). Sources, each a print of the research lead's log: 36 planned positions, RL-181 (RLD:19434), and "36
planned runs with the model loaded and the machine idle for 600 s", RL-243 amending RL-240 (RLD:29830); twelve
conditionless legs with 128, 256 and 512 hidden tokens and a 10, 30 and 90 s burn, RL-197's fixed text (RLD:23816,
23919); doses 128, 256 and 512, two legs each, RL-151 (RLD:13438); one core for 10, 30 and 90 s, RL-149 §2.5
(RLD:12541); the absent form S-7 that Section 10 prints, RL-230 §3.6 (RLD:28753). These are design counts; that the
runs were collected is the lead's check of public RUN_STATE before print (Section 10's comment). -->

### G.7 The second implementation in full (Section 5.7)

The primary block's **independent recomputation** checks core arithmetic from raw power records using separate
code written to the registered definitions. Recorded selection, clock-anchor inputs, pulse-calibration fits,
hazard flags, clean reference membership and the drift-screen decision remain inputs. Reapplying exclusions to
stored flags is not an independent detection of the hazards that produced those flags.

Seven disclosure families are not fully recomputed: monitor cost and probe census; arm/host and anchor summaries;
battery phase/subject summaries and discharged energies; stage battery temperatures; full reference/corpus
history and the complete drift screen; all-attempt history, yield and G10 derivation; and selection and full
eligibility adjudication. Other computed items, including the load-correlated sensitivity line, lack a numerical
comparison. A separate reader check against named sources is required before uncovered quantities can be
printed; recompute agreement alone does not establish them.

For Block 5 the bars were **fixed blind before release**, by the lead's ruling adopted in DLE-0, and are specified
per family in `configs/analysis/b5/recompute_bars.json`. Joule, watt and ordinary ratio families use
max(10⁻⁶ absolute, 10⁻⁶ × |L9 value|); p values and the rail/machine ratio ρ use 10⁻⁶ absolute only; the operative
timing bound uses 10⁻⁶ relative only. Counts and integer-nanosecond window edges are exact; legacy wall-placed
meter edges use 10⁻⁶ s absolute. Where a family specifies printed decimals, half a unit of that precision also
enters the maximum. Block 6's separate S-13 rule is 1 mJ for run phase energies and half a last printed digit
for printed quantities; it is not Block 5's bar set. The observed differences and comparison coverage must be printed beside the applicable bars (for the replication block the largest difference was not retained; Section 6.7), never used to choose them. Part 2 uses an independent **twin** (Section 7.3).
<!-- FACT H12: R2P P1/P3; RUN_STATE item 83 ruling 1; recompute_bars.json; DEVIATION-LOG.md DLE-0/DLE-6;
LEAN-COVERAGE-AUDIT.md §§2-4. No agreement or completion verdict is asserted here. -->

**Replication block.** A different program prints the replication block's numbers. The printing program, here the *first program*, is the lean recomputation; it loads the primary block's recomputation functions, pinned by digest. The *second side* is a harvest twin, a contrast-engine twin, a checker for counting, floor pairing and the between-session arithmetic, and a reducer cross-check. Exclusions are re-derived from the stored flags under the replication catalog, which, as in the primary block, is not an independent detection of the hazards. The heavy registered pipeline was not run as an audit for this block.

The comparison is made over the second side's keys only. A quantity that only the first program prints is not compared and not counted: it is recorded as *first-program-only*, with a count per class beside the compared, passed, failed and unmatched counts, and it does not change the verdict. A key that only the second side holds, with a value, fails. A row where both sides hold no value passes and is counted separately as *null on both sides*; that is agreement that a quantity is absent, not agreement on a number. Agreement is therefore stated over compared rows only, with those two counts beside it, and the rows agreeing on a value are the compared rows minus the null-on-both-sides rows. A class with no compared row carries no verdict. An excluded reference or corpus run of the drift screen (Section 4.7) is read but is not a compared run, and its trace flags do not stop the comparison; a reference or corpus run that is not excluded stays a compared run, and a missing trace on it stops the comparison. A pinned input or a pinned session that is not supplied refuses the run by name.

The second side has limits that are fixed by design. The cell and floor estimators of the two floor packs, and the dominance ratios copied from their output, have one producer in this block and print with the label *single-source*; the same pinned functions agreed with the registered analysis on the primary block in every compared family (Table S8). The labelled lines that rerun the estimators on another unit set, the scaled-allowance and single-step lines, the per-phase whole-machine line, and a contrast's ratio, per-token, t and cross-session fields print as *not independently recomputed*. For a session whose drift screen is undefined, the second side compares neither the screen row nor any contrast field, and requires only that the outcome word is not resolvable or not estimable. For a contrast with two to four kept quads it compares the count, the mean difference, its spread and the bounds; it does not compare p or the Holm-adjusted p, and requires that both are 1.0 and the word is not estimable. The Holm value of that session's other contrast is computed on both sides with p = 1.0 for the short one. Two inputs are shared and not independent: the engine twin is given the first program's floor gate, and the block check takes primary-block inclusion and the floor-binding defect mark from the first program.

## Appendix H. Part 1 in full: collection, disclosure tables, labelled lines, agreement and replication

This appendix holds, byte for byte and in their original order, the parts of Section 6 that the condensation moved out of the main text (Appendix E.0): what was collected, the registered disclosure tables, the labelled lines, the agreement tables, the replication in full, the six statements of what Part 1 establishes (H.9, numbered 6.9 before condensation) and the exploratory tables of Part 1. Each subsection names the main-text section it continues. Where a moved block added after the primary release printed the fixed phase-attribution sentence, it now carries the label instead; the registered captions and sites keep the sentence. Table S10, the derived figures, closes the appendix.

### H.1 The estimand and what was collected in full (Sections 6 and 6.1)

**Estimand.** Each phase energy below is the gross processor-rail energy assigned to a runtime-stamped interval
under the registered (held-average) reconstruction, on the counter's reported scale (Section 4.1). Each contrast
is a difference of two such energies, and each detection floor is a registered, session-specific decision
threshold (Section 4.5). None is a measured physical split of the hardware's energy at a phase edge.
<!-- M1 (lead's reviewer-fix list, 2026-12-04; all three simulated reviews): section retitled from "instrument
validation: phase energy, floors and contrasts"; the estimand is stated once here and in the captions of Tables 2
and 5. Captions pinned by docs/paper/paper1/fill_check_b5.py (Tables 1, 3, 4, S1-S8) and rendered by
fill_check_b6.py (Tables 6, 6a) are unchanged. -->

**Attempts.** The 1.7B floor pack (session name ALPHA) took 1 attempt under the second seal: attempt 1, verdict COLLECTED, cause none; 123 of 125 planned runs succeeded. The 8B floor pack (BETA) took 6 attempts: attempt 1, COLLECTED, cause NEG8, 117 of 125 runs; attempt 2, COLLECTED, cause CALIBRATION+NEG8+cell.below_minimum, 43 of 125; attempt 3, NO_COLLECTION, cause CALIBRATION+NEG8+ROSTER+cell.below_minimum, 0 of 125; attempt 4, COLLECTED, cause CALIBRATION, 120 of 125; attempt 5, COLLECTED, cause CALIBRATION, 119 of 125; and attempt 6, COLLECTED, cause none, the analysed attempt, in which 122 of 125 planned runs succeeded. The contrast pack (GAMMA) took 1 attempt: attempt 1, COLLECTED, cause none; of its 107 planned runs, all 107 bundles were present and raw-valid and 103 succeeded. Listed separately, as inputs to no number: the 3 first-seal attempts of the 1.7B floor pack, made before the second seal, were attempt 1 (COLLECTED, cause NEG8+cell.below_minimum, 114 of 119 runs), attempt 2 (NULL, cause hazard:contention, run counts none) and attempt 3 (COLLECTED, cause NEG8, 115 of 119 runs). Verdicts and cause families are the collection record's and were not re-derived; the run counts of attempts that were not analysed are from the registered disclosure record; not independently recomputed. A count of runs is of runs that succeeded. Under the registered rules only the analysed attempt of each pack enters any number; the earlier attempts of the 8B floor pack are listed with the registered cause that made each not claim-usable.

The analysed sessions were v5-b5-alpha-a1-20261009T2312Z (9 October 2026), v5-b5-beta-a6-20261011T2011Z (11 October 2026) and v5-b5-gamma-a1-20261012T0420Z (12 October 2026), dated in UTC.
Table 1 lists, for each target cell, the kept units and the removed units with the catalog family of the codes
that removed them and their positions in the session, so that a reader can see whether removals clustered.

| Cell | Kept repeats n_r | Kept quads n_b | Removed units (family, position) |
|---|---|---|---|
| 1.7B decode | 10 | 8 | quad (MEMBER_VALIDITY, PHYSICS_IN_SPAN; positions 26–29); quad (MEMBER_VALIDITY, PHYSICS_IN_SPAN; positions 38–41) |
| 1.7B prefill (2,048) | 9 | 8 | repeat (PHYSICS_IN_SPAN; position 57); quad (PHYSICS_IN_SPAN; positions 84–87); quad (PHYSICS_IN_SPAN; positions 96–99) |
| 8B decode | 7 | 7 | repeat (PHYSICS_IN_SPAN; position 2); repeat (PHYSICS_IN_SPAN; position 5); repeat (PHYSICS_IN_SPAN; position 9); quad (MEMBER_VALIDITY, PHYSICS_IN_SPAN; positions 10–13); quad (MEMBER_VALIDITY; positions 22–25); quad (PHYSICS_IN_SPAN; positions 46–49) |
| 8B prefill (2,048) | 9 | 6 | repeat (MEMBER_VALIDITY, PHYSICS_IN_SPAN; position 50); quad (PHYSICS_IN_SPAN; positions 68–71); quad (PHYSICS_IN_SPAN; positions 84–87); quad (PHYSICS_IN_SPAN; positions 88–91); quad (PHYSICS_IN_SPAN; positions 92–95) |
| Contrast, decode | — | 6 | quad (PHYSICS_IN_SPAN; positions 0–3); quad (PHYSICS_IN_SPAN; positions 16–19); quad (MEMBER_VALIDITY; positions 20–23); quad (MEMBER_VALIDITY, PHYSICS_IN_SPAN; positions 32–35) |
| Contrast, prefill (2,048) | — | 5 | quad (MEMBER_VALIDITY, PHYSICS_IN_SPAN; positions 40–43); quad (PHYSICS_IN_SPAN; positions 52–55); quad (PHYSICS_IN_SPAN; positions 60–63); quad (MEMBER_VALIDITY, PHYSICS_IN_SPAN; positions 72–75); quad (PHYSICS_IN_SPAN; positions 76–79) |

*Table 1. Kept and removed units per target cell in the primary block. Each removed unit is given with its stratum, the catalog families of the codes that removed it, and its positions in the session's sequence of target runs, counted from zero as the disclosure record numbers them; Table S2 names each unit, its stage and its codes.*

| Cell | Removed unit | Stage | Codes |
| --- | --- | --- | --- |
| 1.7B decode | d117-df-cmp-abba-ph-decode-qwen3-1p7b-b05 | 02_phase_decode_abba_blocks_01_05 | member.admission_aborted, member.span_unknown, member.strict_validation_failed, member.target_phase_precheck_failed |
| 1.7B decode | d117-df-cmp-abba-ph-decode-qwen3-1p7b-b08 | 03_phase_decode_abba_blocks_06_10 | member.admission_aborted, member.span_unknown, member.strict_validation_failed, member.target_phase_precheck_failed |
| 1.7B prefill (2,048) | d117fq31p7-df-ph-prefill-p2048-abs-r08 | 04_phase_prefill_p2048_absolute | contention.request_overlap |
| 1.7B prefill (2,048) | d117-df-cmp-abba-ph-prefill-p2048-qwen3-1p7b-b07 | 06_phase_prefill_p2048_abba_blocks_06_10 | contention.request_overlap |
| 1.7B prefill (2,048) | d117-df-cmp-abba-ph-prefill-p2048-qwen3-1p7b-b10 | 06_phase_prefill_p2048_abba_blocks_06_10 | contention.request_overlap |
| 8B decode | d117fq38-df-ph-decode-abs-r03 | 01_phase_decode_absolute | contention.request_overlap |
| 8B decode | d117fq38-df-ph-decode-abs-r06 | 01_phase_decode_absolute | contention.request_overlap |
| 8B decode | d117fq38-df-ph-decode-abs-r10 | 01_phase_decode_absolute | contention.request_overlap |
| 8B decode | d117-df-cmp-abba-ph-decode-qwen3-8b-b01 | 02_phase_decode_abba_blocks_01_05 | member.admission_aborted, member.span_unknown, member.strict_validation_failed, member.target_phase_precheck_failed |
| 8B decode | d117-df-cmp-abba-ph-decode-qwen3-8b-b04 | 02_phase_decode_abba_blocks_01_05 | member.anchor_not_bounded, member.target_phase_precheck_failed |
| 8B decode | d117-df-cmp-abba-ph-decode-qwen3-8b-b10 | 03_phase_decode_abba_blocks_06_10 | contention.request_overlap |
| 8B prefill (2,048) | d117fq38-df-ph-prefill-p2048-abs-r01 | 04_phase_prefill_p2048_absolute | member.admission_aborted, member.span_unknown, member.target_phase_precheck_failed |
| 8B prefill (2,048) | d117-df-cmp-abba-ph-prefill-p2048-qwen3-8b-b03 | 05_phase_prefill_p2048_abba_blocks_01_05 | contention.request_overlap |
| 8B prefill (2,048) | d117-df-cmp-abba-ph-prefill-p2048-qwen3-8b-b07 | 06_phase_prefill_p2048_abba_blocks_06_10 | contention.request_overlap |
| 8B prefill (2,048) | d117-df-cmp-abba-ph-prefill-p2048-qwen3-8b-b08 | 06_phase_prefill_p2048_abba_blocks_06_10 | contention.request_overlap |
| 8B prefill (2,048) | d117-df-cmp-abba-ph-prefill-p2048-qwen3-8b-b09 | 06_phase_prefill_p2048_abba_blocks_06_10 | contention.request_overlap |
| Contrast, decode | d117-decode-contrast-b01 | gamma-science-01-decode-contrast-blocks-01-05 | contention.request_overlap; triggered by decode:b01-b1 (contention.request_overlap) |
| Contrast, decode | d117-decode-contrast-b05 | gamma-science-01-decode-contrast-blocks-01-05 | contention.request_overlap; triggered by decode:b05-b1 (contention.request_overlap) |
| Contrast, decode | d117-decode-contrast-b06 | gamma-science-02-decode-contrast-blocks-06-10 | member.anchor_not_bounded, member.target_phase_precheck_failed, member.whole_window_member_failure; triggered by decode:b06-b2 (member.anchor_not_bounded, member.target_phase_precheck_failed, member.whole_window_member_failure) |
| Contrast, decode | d117-decode-contrast-b09 | gamma-science-02-decode-contrast-blocks-06-10 | member.admission_aborted, member.span_unknown, member.strict_validation_failed, member.target_phase_precheck_failed; triggered by decode:b09-b2 (member.admission_aborted, member.span_unknown, member.strict_validation_failed, member.target_phase_precheck_failed) |
| Contrast, prefill (2,048) | d117-prefill-p2048-contrast-b01 | gamma-science-03-prefill-p2048-contrast-blocks-01-05 | member.admission_aborted, member.span_unknown, member.target_phase_precheck_failed; triggered by prefill:b01-b1 (member.admission_aborted, member.span_unknown, member.target_phase_precheck_failed) and prefill:b01-a2 (member.admission_aborted, member.span_unknown, member.target_phase_precheck_failed) |
| Contrast, prefill (2,048) | d117-prefill-p2048-contrast-b04 | gamma-science-03-prefill-p2048-contrast-blocks-01-05 | contention.request_overlap; triggered by prefill:b04-a1 (contention.request_overlap) |
| Contrast, prefill (2,048) | d117-prefill-p2048-contrast-b06 | gamma-science-04-prefill-p2048-contrast-blocks-06-10 | contention.request_overlap; triggered by prefill:b06-b2 (contention.request_overlap) |
| Contrast, prefill (2,048) | d117-prefill-p2048-contrast-b09 | gamma-science-04-prefill-p2048-contrast-blocks-06-10 | contention.request_overlap, member.admission_aborted, member.span_unknown, member.target_phase_precheck_failed; triggered by prefill:b09-b1 (contention.request_overlap) and prefill:b09-a2 (member.admission_aborted, member.span_unknown, member.target_phase_precheck_failed) |
| Contrast, prefill (2,048) | d117-prefill-p2048-contrast-b10 | gamma-science-04-prefill-p2048-contrast-blocks-06-10 | contention.request_overlap; triggered by prefill:b10-b1 (contention.request_overlap) |

*Table S2. Removed units and quads of the primary block, with the stage they ran in and the registered codes that removed them, from the analysed sessions' exclusion records. For a contrast quad, the member or members that triggered the removal are named with their own codes; a removed member removes its whole quad.*

<!-- B5 FILL (seat 12): RL-4 (v). Ledger rows 11-14, 181-183, 223-231, 236-237, 432-433. -->
The registered exclusion rules removed 9 of the 20 planned contrast quads, keeping 6 of 10 for decode and 5 of
10 for 2,048-token prefill; the prefill contrast therefore rests on the registered minimum of 5 quads. A
removed member removes its whole quad, so every removal takes both models' runs alike, but the members that
triggered removal were not balanced: 8 of the 11 were on the 8B side and 3 on the 1.7B side, and all 4 decode
removals were triggered by an 8B member. Contention (an outside process above 0.05 CPU-s/s in a 10 s interval
overlapping the request) fired on 5 triggering members on the 8B side and 1 on the 1.7B side, an aborted idle
admission on 2 and 2, and an unbounded clock anchor on 1, on the 8B side. *Exploratory, derived after release:*
one reading is exposure, since an 8B request runs longer (about 3.3 times as long in decode and 4.3 times in
prefill, from the independent recomputation only), so a background process at a fixed rate overlaps 8B requests
more often. This reading is not established.

<!-- BRANCH 5.1.a not selected (seat 12, 2026-11-11): every pack has one analysed, claim-usable attempt
(ledger rows 509-512, from configs/analysis/b5/analysed_windows.json). The branch is deleted. -->

**Hazards.** At arm every registered hazard probe of each analysed session returned a reading and passed (Table S3); 0, 0 and 0 `arm_unmeasured` flags were written in the 1.7B floor, 8B floor and contrast sessions, so no hazard is named as unread. In the sessions, outside-process overlap with a request (`contention.request_overlap`) was flagged on 4, 14 and 10 members, and an unknown span (`member.span_unknown`) on 2, 3 and 4. Battery assist: 0, 0 and 0 members carried `battery.assist`; 0, 0 and 0 carried `battery.assist_outside_request`; 0, 0 and 0 `battery.capture_pair_assist`; 0, 0 and 0 `battery.smc_unavailable`; and 2, 2 and 2 calibration captures carried `calibration.capture_battery_assist`, 0, 0 and 0 `calibration.capture_battery_pair_assist`. Table S4 gives the battery-temperature rise of every stage; no stage was flagged `thermal.stage_battery_rise` or `thermal.battery_temperature_unmeasured`. Arm readings and verdicts and the stage harvest flags are the collection record's and were not re-derived; the counts are arithmetic over stored flags, not a new detection of the hazards.

| Arm probe | 1.7B floor session | 8B floor session | Contrast session |
| --- | --- | --- | --- |
| battery, instant: amperage / instant amperage (mA) | 0 / 0; PASS | 0 / 0; PASS | 0 / 0; PASS |
| battery, final: amperage / instant amperage (mA) | 0 / 0; PASS | 0 / 0; PASS | 0 / 0; PASS |
| clock, instant | PASS | PASS | PASS |
| clock, dwell and go | PASS | PASS | PASS |
| contention, dwell: `cpu_s_per_s` / `host_busy_cpu_s_per_s` / `tree_cpu_s_per_s` / `unattributed_cpu_s_per_s` | 0.00999 / 0.05427 / 0.00133 / 0.01632; PASS | 0.00633 / 0.05427 / 0.00100 / 0.01298; PASS | 0.00866 / 0.04561 / 0.00100 / 0.01665; PASS |
| disk, instant: free bytes | 219819450368; PASS | 150356848640; PASS | 138152624128; PASS |
| instrument, probe | PASS | PASS | PASS |
| thermal, instant | PASS | PASS | PASS |
| thermal, final | PASS | PASS | PASS |

*Table S3. Hazard measurements at arm, with each probe's verdict, from the arm collection record; not re-derived. Contention readings are in CPU-seconds per second.*

| Session | Stage | Rise (K) | Last three plateau | Unmeasured | Flagged (harvest / producer) |
| --- | --- | --- | --- | --- | --- |
| 1.7B floor | neg8_bound | 0.06 | yes | no | no / no |
| 1.7B floor | start_reference | 0.01 | yes | no | no / no |
| 1.7B floor | 01_phase_decode_absolute | −0.09 | yes | no | no / no |
| 1.7B floor | 02_phase_decode_abba_blocks_01_05 | −0.04 | yes | no | no / no |
| 1.7B floor | 03_phase_decode_abba_blocks_06_10 | −0.02 | yes | no | no / no |
| 1.7B floor | midpoint_reference | n/a | no | no | no / no |
| 1.7B floor | 04_phase_prefill_p2048_absolute | 0.04 | yes | no | no / no |
| 1.7B floor | 05_phase_prefill_p2048_abba_blocks_01_05 | 0.01 | yes | no | no / no |
| 1.7B floor | 06_phase_prefill_p2048_abba_blocks_06_10 | −0.02 | yes | no | no / no |
| 1.7B floor | end_reference | −0.02 | yes | no | no / no |
| 8B floor | neg8_bound | 0.03 | yes | no | no / no |
| 8B floor | start_reference | 0.01 | yes | no | no / no |
| 8B floor | 01_phase_decode_absolute | 0.02 | yes | no | no / no |
| 8B floor | 02_phase_decode_abba_blocks_01_05 | 0.03 | yes | no | no / no |
| 8B floor | 03_phase_decode_abba_blocks_06_10 | 0.01 | yes | no | no / no |
| 8B floor | midpoint_reference | n/a | no | no | no / no |
| 8B floor | 04_phase_prefill_p2048_absolute | 0.07 | yes | no | no / no |
| 8B floor | 05_phase_prefill_p2048_abba_blocks_01_05 | 0.13 | yes | no | no / no |
| 8B floor | 06_phase_prefill_p2048_abba_blocks_06_10 | −0.03 | yes | no | no / no |
| 8B floor | end_reference | −0.03 | yes | no | no / no |
| Contrast | neg8_bound_corpus | 0.14 | yes | no | no / no |
| Contrast | start_references | 0.02 | yes | no | no / no |
| Contrast | gamma-science-01-decode-contrast-blocks-01-05 | −0.05 | yes | no | no / no |
| Contrast | decode_midpoint_reference | n/a | no | no | no / no |
| Contrast | gamma-science-02-decode-contrast-blocks-06-10 | 0.03 | yes | no | no / no |
| Contrast | midpoint_reference | n/a | no | no | no / no |
| Contrast | gamma-science-03-prefill-p2048-contrast-blocks-01-05 | 0.10 | yes | no | no / no |
| Contrast | prefill_midpoint_reference | n/a | no | no | no / no |
| Contrast | gamma-science-04-prefill-p2048-contrast-blocks-06-10 | 0.02 | yes | no | no / no |
| Contrast | end_references | −0.02 | yes | no | no / no |

*Table S4. Battery-thermistor rise across each stage of each analysed session (last reading minus first), whether the last three readings plateau, and the stage flags. n/a: fewer than two readable readings, so no rise is defined; this is distinct from "unmeasured", which means no readable reading. The harvest flags are the collection record's; not re-derived. A flag changes no number and removes nothing.*

### H.2 Reported phase energies: components and labelled lines (Section 6.2)

Table S5 gives each interval's components: h, and the average first-kind timing bound, interpolation bound and drift term that make up B.
<!-- RL-52 (5), second fill: the exploratory B-share sentence (P1-B5-B-SHARE) is dropped; it was an unregistered derived value with no ledger row. -->

| Model | Phase | h (J) | B (J) | First-kind timing bound (J) | Interpolation bound (J) | Drift term (J) | Attribution floor attained by | Smallest first-kind bound (J) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen3-1.7B | decode | 0.0980 | 2.18 | 1.69 | 0.00 | 0.486 | d117fq31p7-df-ph-decode-abs-r06 | 1.15 |
| Qwen3-1.7B | prefill (2,048) | 0.132 | 2.79 | 2.31 | 0.00 | 0.486 | d117fq31p7-df-ph-prefill-p2048-abs-r01 | 1.99 |
| Qwen3-8B | decode | 0.153 | 2.97 | 2.39 | 0.00 | 0.581 | d117fq38-df-cmp-abba-ph-decode-b02-b1 | 2.06 |
| Qwen3-8B | prefill (2,048) | 0.102 | 2.99 | 2.41 | 0.00 | 0.581 | d117fq38-df-cmp-abba-ph-prefill-p2048-b02-b1 | 1.73 |

*Table S5. Components of the intervals of Table 2, M3 Max / MLX / powermetrics SoC rails: the half-width h, and B with its three stratified averages (Section 4.3), each an operand of a sum and rounded to nearest separately, so the averages can differ from B in the last digit; the kept run that attains the cell's attribution floor (Section 4.4), and the smallest first-kind bound over the cell's kept runs, rounded up. Phase attribution is reported without a measured instrument phase-accounting check.*

Labelled lines printed beside each cell, none of which replaces it:

- *Without battery-assisted units:* no kept run of any cell was battery-assisted (0 and 0 assisted runs among the repeats and the quads of 1.7B decode, 0 and 0 of 1.7B prefill, 0 and 0 of 8B decode, 0 and 0 of 8B prefill, from the collection record's battery-assist flags; not re-derived), so no unit was removed (0, 0, 0 and 0) and each line equals its cell: 51.21 J [48.92, 53.49] (n_r = 10, n_b = 8) for 1.7B decode, 26.25 J [23.32, 29.19] (n_r = 9, n_b = 8) for 1.7B prefill, 198.36 J [195.23, 201.49] (n_r = 7, n_b = 7) for 8B decode and 128.28 J [125.19, 131.38] (n_r = 9, n_b = 6) for 8B prefill. Phase attribution is reported without a measured instrument phase-accounting check.
- *Load-correlated exclusions not applied:* 1.7B decode: no such removal (0 lines). 1.7B prefill, with 1 repeat and 2 quads restored: 26.30 J [23.41, 29.19] (n_r = 10, n_b = 10). 8B decode: the registered pipeline refused this line (refused, `whole_window_verdict_provenance_invalid`); the independent recomputation's value, recompute only; not compared, with 3 repeats and 1 quad restored, is 198.70 J [195.25, 202.14] (n_r = 10, n_b = 8). 8B prefill, with 0 repeats and 4 quads restored: 128.28 J [125.18, 131.38] (n_r = 9, n_b = 10). Phase attribution is reported without a measured instrument phase-accounting check.

<!-- BRANCH 5.2.a not selected (seat 12, 2026-11-11): all four target cells were computed (ledger rows
133, 142, 151 and 160). The branch is deleted. -->

### H.3 What the floors mean for a comparison (Section 6.3)

**What the floors mean for a comparison.** Each gate in Table 3 was measured in a floor session: the 1.7B floor
pack's session (ALPHA) for Qwen3-1.7B and the 8B floor pack's session (BETA) for Qwen3-8B. A contrast is measured
in the contrast pack's own session (GAMMA). Its difference of assigned phase energies could be called *direction
supported* only if its estimate exceeded, in absolute value, the larger of the two paired floor sessions' gates,
both of its intervals excluded zero and Holm's correction rejected (Section 4.8); its decision interval carries
GAMMA's own drift allowance, not the floor sessions' (Section 4.5). Each replication contrast session is judged
against its own paired floor sessions, named in Section 6.8, which also shows how the floors moved. The attribution floor of Table 2 concerns one request's assigned energy and gates nothing
(Table 12; Appendix C, Phase attribution).
<!-- Interpretive text (Opus writer, 2026-12-04; gap survey task 4), not a registered sentence; no number added.
Sources: Section 4.8's precedence (analysis plan §7.2, as printed); Table 12; RL-4(viii) for keeping the
attribution floor distinct from the floor gate. Round 3 (review of PR #998, F4): the floor sessions and the
contrast session are named apart; the pairing is contrast_floor at scripts/independent_recompute_b5.py:1692 and
Section 4.5; the session names are Section 6.1's, and the replication pairings are Section 6.8's table. -->

### H.4 Dominance ratios (Section 6.4)

| Model | Phase | R, absolute (corner ÷ point, J), n | R, comparative (corner ÷ point, J), n | R_cm, comparative (numerator ÷ denominator, J), n |
|---|---|---|---|---|
| Qwen3-1.7B | decode | 8.1073 (4.79 ÷ 0.591), n = 10 | 2.2381 (1.76 ÷ 0.785), n = 8 | 1.7046 (1.34 ÷ 0.785), n = 8 |
| Qwen3-1.7B | prefill (2,048) | 7.2288 (6.83 ÷ 0.945), n = 9 | 2.6320 (2.14 ÷ 0.814), n = 8 | 1.99975 (1.62854 ÷ 0.81437), n = 8 |
| Qwen3-8B | decode | 8.9029 (7.36 ÷ 0.827), n = 7 | 2.2109 (2.15 ÷ 0.972), n = 7 | 1.7616 (1.71 ÷ 0.972), n = 7 |
| Qwen3-8B | prefill (2,048) | 9.3794 (7.23 ÷ 0.771), n = 9 | 4.2317 (2.40 ÷ 0.568), n = 6 | 2.7704 (1.57 ÷ 0.568), n = 6 |

*Table 4. Dominance ratios, primary block, M3 Max / MLX / powermetrics SoC rails, each over the kept units, with its numerator, denominator (J) and n. Point diagnostic; no interval. Each ratio is computed from the unrounded terms; the terms print to nearest, and the 1.7B prefill R_cm terms at the ledger's precision, because rounded they would divide to a value above the threshold while the ratio is below it. "Independent" in the registered name refers to the independent-corner box, not to statistical independence; the twelve values share runs and are correlated. An absolute R_cm is not defined by the registered replay. Phase attribution is reported without a measured instrument phase-accounting check.*

The replication repeats this result at the level of the branch and not of its components: the branch is B in
every replication pairing, and which ratios fail changes from session to session (Section 6.8).
<!-- Interpretive text (Opus writer, 2026-12-04; gap survey task 4), not a registered sentence; a forward pointer
to Section 6.8's dominance paragraph (RL-147 §10 (c), RESEARCH-LEAD-DECISIONS.md at 492c636b3). -->

### H.5 The two model contrasts in full (Section 6.5)

**Leave-one-quad-out.** Decode: no single quad changes the verdict; the 6 leave-one-out estimates run from 146.57 to 146.67 J. Prefill: no single quad changes the verdict; the 5 leave-one-out estimates run from 101.68 to 101.87 J, each over 4 quads, one fewer than a contrast's minimum of 5 kept quads (Section 4.8); the registered check recomputes the contrast on the remaining quads and does not re-apply that minimum. Phase attribution is reported without a measured instrument phase-accounting check.

**Decision interval against the floor.** In both contrasts the near end of the decision interval lies beyond the floor gate: 141.35 J against 10.18 J for decode, and 95.80 J against 8.84 J for 2,048-token prefill. Phase attribution is reported without a measured instrument phase-accounting check.

**Registered descriptive estimates** (decide nothing). The 8B-to-1.7B ratio of phase energies was 3.858 (the geometric mean over kept quads of the per-quad ratio; t interval [3.849, 3.866]) for decode and 4.884 (same quantity; t interval [4.858, 4.910]) for 2,048-token prefill; recorded timing bounds are not propagated into these t intervals. Per token, the difference was 0.2864 (metrology interval [0.2860, 0.2868]; decision interval [0.2760, 0.2967]) J per output token and 0.04971 (metrology interval [0.04953, 0.04990]; decision interval [0.04678, 0.05265]) J per prompt token. Phase energy is gross:
it includes the machine's baseline power over the phase, and the 8B phase lasts longer, so part of the difference
is baseline power times the extra duration. *Without quads holding battery-assisted runs:* no quad held a battery-assisted run (0 such quads, from the collection record's battery-assist flags; not re-derived), so this line equals the primary estimate: d̄ = 146.63 J, metrology interval [146.44, 146.82] J, n = 6 for decode, and d̄ = 101.81 J, metrology interval [101.44, 102.18] J, n = 5 for 2,048-token prefill. *Load-correlated exclusions not applied:* the registered pipeline refused this line (refused, `member_code_on_kept_unit`); the independent recomputation's value, recompute only; not compared, is d̄ = 146.80 J (metrology interval [146.43, 147.17] J, n = 8, 2 quads restored) for decode and 101.66 J ([101.22, 102.09] J, n = 8, 3 restored) for 2,048-token prefill. Phase attribution is reported without a measured instrument
phase-accounting check.

**What the contrasts license.** The two result sentences above record decisions of the registered claim gate on
*assigned* energy. In each, the quantity decided on is the 8B-minus-1.7B difference of gross processor-rail energy
assigned to the runtime-stamped phase under the registered reconstruction, on the counter's reported scale
(Section 4.1), and the gate's word is *direction supported*, 8B above 1.7B, at L2. On M3 Max / MLX / powermetrics
SoC rails, in one session, the decode decision interval is [141.35, 151.91] J with 6 of 10 planned quads kept, and
the 2,048-token prefill decision interval is [95.80, 107.82] J with 5 of 10 kept, the registered minimum (Table 5).
Each decision holds for this prompt, this prompt length and this machine, and it rests on assigned energies, not
on a measured split of either model's energy between its phases. Three things stand beside these decisions and are not part of them. Part of each difference is baseline power over the longer 8B phase (Appendix C, Gross energy). The
registered descriptive estimates above decide nothing. And the replication word of Section 6.8 says that the
later contrast sessions gave the same word and sign; it is not a new test and does not raise the claim level.
(Appendix C, Phase attribution.)
<!-- Interpretive text (Opus writer, 2026-12-04; gap survey task 4), not a registered sentence. Sources: Section
4.8 (claims ladder); Appendix C Gross energy; Section 5.4 and RL-147 §9 ("replicated" is a description of
agreement and carries no new interval or claim level). Round 3 (review of PR #998, F1): the paragraph no longer
restates the result as "used more"; it refers to the pinned branch 5.5.1 sentences (fill_check_b5.py) and, per
RL-4 (i), (iii) and (x), carries their decision intervals, boundary label, "one session" and kept of planned quads,
copied from Table 5 and the branch sentences without rounding. -->

**Beside the verdicts.** The words above are decisions of the registered gate, each in one session. The sign and
size of each estimate are reported apart from them: in Table 5 for the primary block, with the quads kept of
those planned, and in Tables 6 and 6a for each replication session. Three things stand beside them. The shifts
between each contrast session and its paired floor sessions are in Section 6.8. Each replication contrast's
scaled-allowance line (Section 4.7) shows the decision interval with the drift allowance scaled to the
contrast's size. And the registered outside-processor exclusion, applied as registered, leaves no replication
contrast with the registered minimum of quads (Section 6.8), so under that rule the contrasts are not estimable.
That describes the data the rule leaves, not the effect: it neither confirms nor contradicts the registered
result, and the result has not been shown to be robust to that rule.
<!-- M4 (lead's reviewer-fix list, 2026-12-04; simulated statistics review concern 4, measurement review concern
4). Interpretive text (Opus writer), not a registered sentence; no number added. "Beside the verdicts" restates
Tables 5, 6 and 6a, the scaled-allowance definition (Section 4.7) and the replication's contention-rule line
(Section 6.8, labelled lines). -->

### H.6 Consistency checks beside the claims (Section 6.6)

**Across sessions within the primary block.** For each model and phase, the mean of that model's side over the
contrast session's kept quads is compared with the model's reported cell from its floor session, within their
statistical half-widths (recorded bounds not included). For 1.7B decode, the contrast session's and the floor session's estimates agree within their within-session intervals (difference 0.104 J). For 1.7B prefill, they agree within their within-session intervals (difference −0.0411 J). For 8B decode, the contrast session's and the floor session's estimates differ by −0.422 J, more than their within-session intervals cover; the reported intervals understate between-session variation, which includes different interleaving and thermal history. For 8B prefill, they agree within their within-session intervals (difference −0.261 J). Each difference is the contrast session's mean minus the floor session's cell, Δ = G − F (Appendix C, Cross-window agree/differ). Phase attribution is reported without a measured instrument phase-accounting check.

**Reference drift.** Each analysed session's drift screen passed on both energy families (Table S6), and its reference and corpus record is in Table S7. No spare reference was measured and no midpoint reference was lost, so neither the spare listing nor the lost-midpoint sentence applies. The gross allowance is the session's drift allowance of Sections 4.3 and 4.5.

| Session | Energy family | Screen statistic (J) | Envelope term (J) | Prediction term (J) | Bound (J) | Reference excursion (J) | Allowance (J) | Screen |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.7B floor | gross | 0.278 | 0.839 | 0.671 | 0.839 | 0.973 | 0.973 | passed |
| 1.7B floor | idle-subtracted | 0.274 | 0.828 | 0.671 | 0.828 | 0.987 | 0.987 | passed |
| 8B floor | gross | 0.234 | 1.17 | 0.897 | 1.17 | 0.234 | 1.17 | passed |
| 8B floor | idle-subtracted | 0.236 | 1.18 | 0.898 | 1.18 | 0.243 | 1.18 | passed |
| Contrast | gross | 0.120 | 0.974 | 0.765 | 0.974 | 0.441 | 0.974 | passed |
| Contrast | idle-subtracted | 0.125 | 0.977 | 0.771 | 0.977 | 0.466 | 0.977 | passed |

*Table S6. Drift screen of each analysed session on the reference workload's request energy (Section 4.7). The screen statistic is the difference between the end and start reference means; the screen passes when it is at most the bound, which is the larger of its envelope and prediction terms. The allowance is the larger of the bound and the largest excursion of the start, midpoint and end references. Terms, bounds, excursions and allowances are rounded up, the statistic to nearest.*

|  | 1.7B floor session | 8B floor session | Contrast session |
| --- | --- | --- | --- |
| Corpus runs: ran / in the in-session bound / in the deciding bound | 18 / 18 / 12 | 18 / 17 / 12 | 18 / 18 / 12 |
| Corpus runs left out for status | 0 | 1 | 0 |
| Corpus runs left out for `contention.request_overlap` | none | 5 (neg8-refcorpus-r03, neg8-refcorpus-r05, neg8-refcorpus-r08, neg8-refcorpus-r12, neg8-refcorpus-r17) | 2 (neg8-refcorpus-r05, neg8-refcorpus-r16) |
| Corpus runs left out by the desk cap | 6 (neg8-refcorpus-r13, neg8-refcorpus-r14, neg8-refcorpus-r15, neg8-refcorpus-r16, neg8-refcorpus-r17, neg8-refcorpus-r18) | 0 | 4 (neg8-refcorpus-r14, neg8-refcorpus-r15, neg8-refcorpus-r17, neg8-refcorpus-r18) |
| References realised of planned: start, midpoint, end | 3 of 3, 1 of 1, 2 of 3 | 3 of 3, 1 of 1, 3 of 3 | 2 of 3, 1 of 1, 2 of 3 |
| Lost references: count; run (slot, reason) | 1; neg8-window-end-r2 (end, contention.request_overlap) | 0 | 2; neg8-window-start-r2 (start, contention.request_overlap) and neg8-window-end-r1 (end, contention.request_overlap) |
| Midpoint reference lost | no | no | no |
| Spares measured / in the deciding bound | 0 / 0 | 0 / 0 | 0 / 0 |
| References in the deciding bound | 6 | 7 | 5 |
| Drift-screen decision | passed | passed | passed |

*Table S7. Reference and corpus record of each analysed session's drift screen (Section 4.7). The deciding (clean) bound takes the first eligible corpus members in the committed order up to the registered cap; members after it are left out by the desk cap. Run names are the registered identifiers.*

**Monitor cost.** The hazard monitor ran on efficiency cores at background priority during collection, and the
whole-machine meter's reader at ordinary priority; their CPU share is disclosed and was not subtracted
(244.52 CPU-s for the hazard monitor, 115.88 CPU-s for the meter reader and 563 monitor probes inside target phases in the 1.7B floor session; 257.25, 115.15 and 1356 in the 8B floor session; 209.46, 94.02 and 568 in the contrast session; from the registered disclosure record; not independently recomputed).

### H.7 Agreement of the two implementations in full (Section 6.7)

<!-- RL-52 (4), second fill: P1-RECOMPUTE-SUMMARY is split. The primary-block paragraph is filled from ledger
rows 523 and 1651-1793 under RL-4 (vii). The replication paragraph and Table S9 were filled after the replication
release (`bced84e11`, runbook steps 14-16, fill_check_b6.py); no placeholder remains in this section. What stays
open is documented: the largest difference per class (below) and the per-session disclosure table of Section 6.8.
Table E4 maps both tables to their records and checks. -->
**Primary block.** The comparator set the independent recomputation's values against the registered pipeline's in 24 families, under the bars fixed blind before release (`configs/analysis/b5/recompute_bars.json`, DLE-0). Table S8 gives, per family, the bars, the rows compared, agreeing and failing, the largest absolute difference and the word. Every compared row agreed. One of the 24 comparator families, `window_edge_s`, compared no rows (0); its word is not-compared, not agreement. What was recomputed is what Table S8 lists: the per-run phase energies, the reported cells and per-token values, the floors and floor gates, the dominance ratios and branch, the contrasts with their p-values, Holm order and outcome words, the kept units and the re-derivation of the exclusions from the stored flags, and the whole-machine meter lines. What was not: the seven disclosure families named in Section 5.7 are not independently recomputed, and the collection-time judgments listed there are inputs. Each printed value from those families, and each value that only one program computed, was checked by a separate reader against the released records (`docs/analysis/b5/REDERIVATION.md`) and carries its label where it is printed. Two disclosed repairs changed the registered pipeline's output before release, both adopted on 7 November 2026: analysis version r3 corrected a disclosure key and relabelled a floor-binding refusal (DLE-3), and r4 corrected the floor binder's campaign-log parse, without which both contrasts would have been not estimable (DLE-4); the comparator's mapping of the attribution-floor leaves (DLE-5) changed no output (Section 5.5).

| Family | Bar: absolute / relative | Compared | Agreeing | Failing | Largest absolute difference | Word |
| --- | --- | --- | --- | --- | --- | --- |
| `b_op_s` | 0 / 10⁻⁶ | 14 | 14 | 0 | 6.9 × 10⁻¹⁸ | AGREE |
| `battery_term` | — | 696 | 696 | 0 | — | AGREE |
| `contrast_j` | 10⁻⁶ / 10⁻⁶ | 87 | 87 | 0 | 5.7 × 10⁻¹⁴ | AGREE |
| `contrast_p` | 10⁻⁶ / 0 | 30 | 30 | 0 | 1.5 × 10⁻²² | AGREE |
| `count` | 0 / 0 | 1860 | 1860 | 0 | 0 | AGREE |
| `descriptive_ratio` | 10⁻⁶ / 10⁻⁶ | 6 | 6 | 0 | 0 | AGREE |
| `dominance_branch` | — | 2 | 2 | 0 | — | AGREE |
| `dominance_ratio` | 10⁻⁶ / 10⁻⁶ | 12 | 12 | 0 | 10⁻¹¹ | AGREE |
| `exclusions_rederivation` | — | 3 | 3 | 0 | — | AGREE |
| `floor_gate_j` | 10⁻⁶ / 10⁻⁶ | 72 | 72 | 0 | 9.8 × 10⁻¹² | AGREE |
| `floor_j` | 10⁻⁶ / 10⁻⁶ | 201 | 201 | 0 | 9.8 × 10⁻¹² | AGREE |
| `holm_order` | — | 1 | 1 | 0 | — | AGREE |
| `kept_units` | — | 26 | 26 | 0 | — | AGREE |
| `machine_j` | 10⁻⁶ / 10⁻⁶ | 1740 | 1740 | 0 | 2.3 × 10⁻¹³ | AGREE |
| `meter_j` | 10⁻⁶ / 10⁻⁶ | 696 | 696 | 0 | 2.3 × 10⁻¹³ | AGREE |
| `meter_w` | 10⁻⁶ / 10⁻⁶ | 348 | 348 | 0 | 4.4 × 10⁻¹⁶ | AGREE |
| `outcome_word` | — | 579 | 579 | 0 | — | AGREE |
| `p42_status` | — | 6 | 6 | 0 | — | AGREE |
| `per_token_j` | 10⁻⁶ / 10⁻⁶ | 10 | 10 | 0 | 5.6 × 10⁻¹⁷ | AGREE |
| `reported_cell_j` | 10⁻⁶ / 10⁻⁶ | 144 | 144 | 0 | 5.7 × 10⁻¹⁴ | AGREE |
| `rho` | 10⁻⁶ / 0 | 738 | 738 | 0 | 5 × 10⁻¹⁶ | AGREE |
| `routing_id` | — | 1137 | 1137 | 0 | — | AGREE |
| `run_phase_energy_j` | 10⁻⁶ / 10⁻⁶ | 585 | 585 | 0 | 2.3 × 10⁻¹³ | AGREE |
| `window_edge_s` | 10⁻⁶ / 0 | 0 | 0 | 0 | — | not-compared |

*Table S8. Agreement of the independent recomputation with the registered pipeline, primary block, per comparator family. A bar is max(absolute, relative × |value|, half a unit of the printed decimals where a family specifies them), as fixed blind; "—": a categorical or exact family, with no numerical bar or largest difference.*

**Replication block.** The comparator set the first program's values against the second side's in 17 classes, under the replication registration's S-13 bars (Block 6 §12.3 item 4): each run's phase energy within 1 mJ, and every printed quantity, compared unrounded, within half a unit of its last digit in the ratified print specification, which carries more digits than the paper prints. Table S9 gives, per class, the bar and the counts. Agreement is stated over compared rows only: 3,296 rows were compared and every one agreed (0 failed, 0 unmatched); 0 of them held no value on either side, so 3,296 rows agreed on a value; 945 rows were printed by the first program only and were not compared. The 9 classes with no compared row (`attribution_floor`, `contrast_word`, `cross_session`, `descriptive`, `dominance`, `floor`, `lines`, `per_token` and `reported`) carry no verdict. What was compared: each run's phase energy, the calibration timing bound, each session's drift-screen verdict, bound and allowance, each contrast's count, d̄, D, p and Holm p, the between-session summaries, the flagged-inclusive summaries, the side-by-side differences and the two replication words. What was not: the first-program-only rows are the cell, per-token, attribution-floor and floor estimators and the dominance ratios of the two floor packs (single-source: one producer in this block, the same pinned functions that agreed with the registered analysis on the primary block), the per-phase whole-machine line (single implementation; not independently recomputed), and the labelled lines, the cross-session lines and a contrast's direction, ceiling, energy ratio, per-token value, t, metrology bounds and floor gate (not independently recomputed); a contrast's outcome word, spread and decision bounds are checked by the second side's gate, outside the comparison table. A scripted check (RL-113 term 7) found every first-program-only key under a label that allows non-comparison: 100 distinct keys single-source, 183 not independently recomputed, 24 single implementation and 8 compared in the gate only; it ran on the released restricted output, SHA-256 `92e67c389bb71813d1e57b962e98eb6dcacf65d2bc3957332a36881c821c14bb`, the digest that the release record and the check's own record (`structure.json`) both give. The eight copied disclosure families were read against their source files by a separate reader (8 families in 9 sessions: 72 of 72 rows hold their disclosure), and every printed value of Section 6.8 is rendered by key from the released output by `docs/paper/paper1/fill_check_b6.py` and re-read by key by a separate reader (1,534 of 1,534 printed elements agreed). One disclosed repair changed printed numbers before the release, adopted on 13 November 2026 (registration §17-R13, analysis revision r2): the first program had dropped the primary block's four released whole-machine per-phase values from the side-by-side rows and printed them as not computed; the repaired program includes them, which changes, for those four quantities only, the primary value and the differences of Table 6 and the between-session and flagged-inclusive summaries.

| Class | Bar | Compared | Failed | Unmatched | Null on both sides | Agreeing on a value | First-program-only |
|---|---|---|---|---|---|---|---|
| `attribution_floor` | — | 0 | — | — | — | — | 12 |
| `calibration` | b_op: 5 × 10⁻⁷ s | 9 | 0 | 0 | 0 | 9 | 0 |
| `contrast` | n exact; d̄ and D: 5 × 10⁻⁶ J; p and Holm p: 5 × 10⁻⁵ | 30 | 0 | 0 | 0 | 30 | 42 |
| `contrast_word` | — | 0 | — | — | — | — | 18 |
| `cross_session` | — | 0 | — | — | — | — | 84 |
| `descriptive` | — | 0 | — | — | — | — | 24 |
| `dominance` | — | 0 | — | — | — | — | 39 |
| `floor` | — | 0 | — | — | — | — | 156 |
| `inclusive` | as its quantity: J 5 × 10⁻⁶; R, R_cm and energy ratio 5 × 10⁻⁵; per token 5 × 10⁻⁹; n exact | 144 | 0 | 0 | 0 | 144 | 0 |
| `lines` | — | 0 | — | — | — | — | 474 |
| `neg8` | bound and allowance 5 × 10⁻⁶ J; verdict exact | 27 | 0 | 0 | 0 | 27 | 0 |
| `per_token` | — | 0 | — | — | — | — | 12 |
| `replication` | word exact | 2 | 0 | 0 | 0 | 2 | 0 |
| `reported` | — | 0 | — | — | — | — | 84 |
| `run_phase_energy` | 10⁻³ J | 2892 | 0 | 0 | 0 | 2892 | 0 |
| `side_by_side` | as its quantity: J 5 × 10⁻⁶; R and energy ratio 5 × 10⁻⁵; per token 5 × 10⁻⁹ | 48 | 0 | 0 | 0 | 48 | 0 |
| `summary` | as its quantity: J 5 × 10⁻⁶; R, R_cm and energy ratio 5 × 10⁻⁵; per token 5 × 10⁻⁹; n exact | 144 | 0 | 0 | 0 | 144 | 0 |
| Total | | 3,296 | 0 | 0 | 0 | 3,296 | 945 |

*Table S9. Agreement of the first program with the second side, replication block, per comparator class (dry run at r2). Bar: the S-13 bar from the ratified print specification; "—": a class with no compared row, which carries no verdict. Agreeing on a value = compared − null on both sides.*

The largest observed difference per class is not printed: the pinned program computed it and did not write it to its output, and the run was not repeated after the release. What the released output shows is that every compared row passed, so in each class the largest difference is no larger than that class's bar. This departs from the registration's §12.3 item 4, which says the observed agreement is printed beside the tolerance; the counts are printed and the largest difference is not.

### H.8 Replication in full (Section 6.8)

Table 6 compares the displayed phase energies, contrasts, floors and ratios for the primary block and counting replication sessions under the same estimators.
Intervals appear on the rows that report them. Table 6a gives the kept units and flags. <!-- Source: Tables 6 and 6a at e8ebbb1dd. -->

**ALPHA (Qwen3-1.7B).**

| Quantity | Primary | r1-alpha | r3-alpha | r4-alpha | Δ (each session) | Between-session summary (n sessions): mean, standard deviation | Label |
|---|---|---|---|---|---|---|---|
| Mean energy, decode (J) | 51.21 | 51.31 [48.90, 53.72] | 51.26 [48.95, 53.57] | 51.15 [49.07, 53.24] | +0.0355 (+0.103, +0.0556, −0.0521) | 4 sessions: 51.23, 0.0673 | single-source |
| Mean energy, prefill (2,048) (J) | 26.25 | 26.19 [23.19, 29.20] | 26.27 [23.28, 29.27] | 26.25 [23.48, 29.01] | −0.0153 (−0.0594, +0.0210, −0.00738) | 4 sessions: 26.24, 0.0342 | single-source |
| Per token, decode (J/token) | 0.1000 | 0.1002 | 0.1001 | 0.09991 | +0.00006931 (+0.0002011, +0.0001086, −0.0001018) | 4 sessions: 0.1001, 0.0001314 | single-source |
| Per token, prefill (2,048) (J/token) | 0.01282 | 0.01279 | 0.01283 | 0.01282 | −0.000007449 (−0.00002901, +0.00001026, −0.000003601) | 4 sessions: 0.01281, 0.00001669 | single-source |
| Attribution floor, decode (J) | 2.13 | 2.03 | 2.21 | 1.93 | −0.0725 (−0.0973, +0.0835, −0.204) | 4 sessions: 2.08, 0.124; Block 6 only, 3 sessions: 2.06, 0.146 | single-source |
| Attribution floor, prefill (2,048) (J) | 2.72 | 2.37 | 2.83 | 2.44 | −0.178 (−0.359, +0.110, −0.286) | 4 sessions: 2.59, 0.225; Block 6 only, 3 sessions: 2.55, 0.253 | single-source |
| Absolute floor, decode (J) | 5.77 | 6.19 | 5.77 | 5.22 | −0.0394 (+0.421, +0.00508, −0.544) | 4 sessions: 5.74, 0.396; Block 6 only, 3 sessions: 5.73, 0.485 | single-source |
| Absolute floor, prefill (2,048) (J) | 8.21 | 7.98 | 7.79 | 7.18 | −0.568 (−0.235, −0.429, −1.04) | 4 sessions: 7.79, 0.446; Block 6 only, 3 sessions: 7.65, 0.420 | single-source |
| Comparative floor, decode (J) | 2.96 | 3.28 | 2.83 | 3.07 | +0.0931 (+0.311, −0.139, +0.107) | 4 sessions: 3.03, 0.190; Block 6 only, 3 sessions: 3.06, 0.226 | single-source |
| Comparative floor, prefill (2,048) (J) | 3.40 | 4.00 | 3.82 | 3.29 | +0.299 (+0.593, +0.414, −0.109) | 4 sessions: 3.63, 0.334; Block 6 only, 3 sessions: 3.70, 0.365 | single-source |
| Absolute corner (R numerator), decode (J) | 4.79 | 4.73 | 4.86 | 4.09 | −0.234 (−0.0682, +0.0673, −0.702) | 4 sessions: 4.62, 0.356; Block 6 only, 3 sessions: 4.56, 0.411 | single-source |
| Absolute corner (R numerator), prefill (2,048) (J) | 6.83 | 6.15 | 6.88 | 6.05 | −0.473 (−0.683, +0.0470, −0.783) | 4 sessions: 6.47, 0.440; Block 6 only, 3 sessions: 6.36, 0.454 | single-source |
| Comparative corner (R numerator), decode (J) | 1.76 | 1.81 | 1.81 | 1.83 | +0.0599 (+0.0574, +0.0494, +0.0729) | 4 sessions: 1.80, 0.0316; Block 6 only, 3 sessions: 1.82, 0.0120 | single-source |
| Comparative corner (R numerator), prefill (2,048) (J) | 2.14 | 2.39 | 2.91 | 2.16 | +0.343 (+0.246, +0.763, +0.0203) | 4 sessions: 2.40, 0.355; Block 6 only, 3 sessions: 2.49, 0.381 | single-source |
| R, absolute, decode | 8.1073 | 5.2623 | 7.9610 | 5.7509 | −1.7826 (−2.8450, −0.1463, −2.3564) | 4 sessions: 6.7704, 1.4741 | single-source |
| R, absolute, prefill (2,048) | 7.2288 | 7.2531 | 11.0154 | 5.1733 | +0.5851 (+0.0243, +3.7866, −2.0556) | 4 sessions: 7.6676, 2.4355 | single-source |
| R, comparative, decode | 2.2381 | 2.3882 | 2.8452 | 3.3282 | +0.6158 (+0.1502, +0.6071, +1.0901) | 4 sessions: 2.6999, 0.4921 | single-source |
| R, comparative, prefill (2,048) | 2.6320 | 2.6531 | 2.3632 | 3.1850 | +0.1018 (+0.0212, −0.2688, +0.5530) | 4 sessions: 2.7083, 0.3441 | single-source |
| R_cm, comparative, decode | 1.7046 | 1.9557 | 1.8708 | 2.4276 | +0.3800 (+0.2511, +0.1661, +0.7229) | 4 sessions: 1.9897, 0.3100 | single-source |
| R_cm, comparative, prefill (2,048) | 1.99975 | 2.1905 | 1.6943 | 2.1743 | +0.0199 (+0.1908, −0.3055, +0.1745) | 4 sessions: 2.0147, 0.2305 | single-source |
| Whole-machine energy per phase, decode (J) | 149.65 | 150.06 [149.94, 150.18] | 150.26 [149.97, 150.55] | 149.89 [149.76, 150.01] | +0.421 (+0.412, +0.613, +0.238) | 4 sessions: 149.96, 0.261 | single implementation; not independently recomputed |
| Whole-machine energy per phase, prefill (2,048) (J) | 57.85 | 57.98 [57.74, 58.23] | 58.11 [57.91, 58.32] | 58.17 [58.00, 58.34] | +0.240 (+0.136, +0.266, +0.319) | 4 sessions: 58.03, 0.143 | single implementation; not independently recomputed |

**BETA (Qwen3-8B).**

| Quantity | Primary | r1-beta | r2-beta | r3-beta | Δ (each session) | Between-session summary (n sessions): mean, standard deviation | Label |
|---|---|---|---|---|---|---|---|
| Mean energy, decode (J) | 198.36 | 199.05 [196.19, 201.92] | 199.03 [196.26, 201.80] | 199.09 [196.45, 201.72] | +0.695 (+0.692, +0.667, +0.725) | 4 sessions: 198.88, 0.349 | single-source |
| Mean energy, prefill (2,048) (J) | 128.28 | 128.65 [125.87, 131.42] | 128.65 [126.02, 131.28] | 128.64 [125.99, 131.29] | +0.362 (+0.363, +0.367, +0.355) | 4 sessions: 128.55, 0.181 | single-source |
| Per token, decode (J/token) | 0.3874 | 0.3888 | 0.3887 | 0.3888 | +0.001357 (+0.001352, +0.001302, +0.001416) | 4 sessions: 0.3884, 0.0006799 | single-source |
| Per token, prefill (2,048) (J/token) | 0.06264 | 0.06282 | 0.06282 | 0.06281 | +0.0001767 (+0.0001772, +0.0001794, +0.0001735) | 4 sessions: 0.06277, 0.00008838 | single-source |
| Attribution floor, decode (J) | 2.85 | 2.60 | 2.62 | 2.48 | −0.281 (−0.250, −0.227, −0.367) | 4 sessions: 2.64, 0.154; Block 6 only, 3 sessions: 2.57, 0.0751 | single-source |
| Attribution floor, prefill (2,048) (J) | 2.84 | 2.52 | 2.53 | 2.49 | −0.330 (−0.318, −0.316, −0.356) | 4 sessions: 2.59, 0.166; Block 6 only, 3 sessions: 2.51, 0.0225 | single-source |
| Absolute floor, decode (J) | 10.18 | 7.79 | 7.21 | 6.95 | −2.86 (−2.39, −2.97, −3.23) | 4 sessions: 8.03, 1.48; Block 6 only, 3 sessions: 7.31, 0.429 | single-source |
| Absolute floor, prefill (2,048) (J) | 8.83 | 7.14 | 6.75 | 6.98 | −1.87 (−1.69, −2.08, −1.85) | 4 sessions: 7.43, 0.950; Block 6 only, 3 sessions: 6.96, 0.195 | single-source |
| Comparative floor, decode (J) | 3.79 | 2.77 | 4.30 | 2.86 | −0.486 (−1.03, +0.506, −0.939) | 4 sessions: 3.43, 0.744; Block 6 only, 3 sessions: 3.31, 0.861 | single-source |
| Comparative floor, prefill (2,048) (J) | 4.39 | 2.44 | 3.27 | 2.39 | −1.69 (−1.95, −1.12, −2.00) | 4 sessions: 3.12, 0.937; Block 6 only, 3 sessions: 2.70, 0.493 | single-source |
| Absolute corner (R numerator), decode (J) | 7.36 | 6.69 | 6.02 | 6.12 | −1.08 (−0.673, −1.34, −1.24) | 4 sessions: 6.55, 0.618; Block 6 only, 3 sessions: 6.28, 0.361 | single-source |
| Absolute corner (R numerator), prefill (2,048) (J) | 7.23 | 6.04 | 5.93 | 6.15 | −1.19 (−1.19, −1.30, −1.08) | 4 sessions: 6.34, 0.601; Block 6 only, 3 sessions: 6.04, 0.111 | single-source |
| Comparative corner (R numerator), decode (J) | 2.15 | 1.67 | 3.06 | 2.03 | +0.106 (−0.479, +0.916, −0.120) | 4 sessions: 2.23, 0.594; Block 6 only, 3 sessions: 2.25, 0.725 | single-source |
| Comparative corner (R numerator), prefill (2,048) (J) | 2.40 | 1.27 | 2.15 | 1.56 | −0.745 (−1.14, −0.251, −0.844) | 4 sessions: 1.85, 0.525; Block 6 only, 3 sessions: 1.66, 0.453 | single-source |
| R, absolute, decode | 8.9029 | 7.5941 | 6.2614 | 7.4232 | −1.8100 (−1.3088, −2.6415, −1.4797) | 4 sessions: 7.5454, 1.0815 | single-source |
| R, absolute, prefill (2,048) | 9.3794 | 7.2358 | 7.9129 | 7.3422 | −1.8824 (−2.1436, −1.4665, −2.0372) | 4 sessions: 7.9676, 0.9871 | single-source |
| R, comparative, decode | 2.2109 | 2.2476 | 1.3108 | 1.6865 | −0.4626 (+0.0367, −0.9001, −0.5244) | 4 sessions: 1.8639, 0.4491 | single-source |
| R, comparative, prefill (2,048) | 4.2317 | 5.6573 | 3.9376 | 4.0376 | +0.3124 (+1.4255, −0.2941, −0.1941) | 4 sessions: 4.4661, 0.8035 | single-source |
| R_cm, comparative, decode | 1.7616 | 1.6699 | 1.1625 | 1.3726 | −0.3599 (−0.0917, −0.5991, −0.3890) | 4 sessions: 1.4916, 0.2752 | single-source |
| R_cm, comparative, prefill (2,048) | 2.7704 | 4.2168 | 2.9995 | 2.6781 | +0.5277 (+1.4464, +0.2291, −0.0923) | 4 sessions: 3.1662, 0.7134 | single-source |
| Whole-machine energy per phase, decode (J) | 589.25 | 593.06 [592.69, 593.42] | 593.27 [592.57, 593.97] | 593.27 [592.97, 593.58] | +3.95 (+3.80, +4.01, +4.02) | 4 sessions: 592.21, 1.98 | single implementation; not independently recomputed |
| Whole-machine energy per phase, prefill (2,048) (J) | 285.62 | 287.46 [287.14, 287.78] | 287.35 [286.78, 287.93] | 287.29 [286.96, 287.63] | +1.75 (+1.85, +1.74, +1.68) | 4 sessions: 286.93, 0.880 | single implementation; not independently recomputed |

**GAMMA (contrast, Qwen3-8B − Qwen3-1.7B).**

| Quantity | Primary | r1-gamma | r2-gamma | r3-gamma | Δ (each session) | Between-session summary (n sessions): mean, standard deviation | Label |
|---|---|---|---|---|---|---|---|
| d̄, decode (J) | 146.63 | 147.38 [147.23, 147.54]; decision [141.79, 152.98] | 147.37 [147.08, 147.65]; decision [143.10, 151.64] | 147.31 [147.12, 147.51]; decision [142.90, 151.73] | +0.725 (+0.756, +0.737, +0.682) | 4 sessions: 147.17, 0.364 | computed and compared |
| d̄, prefill (2,048) (J) | 101.81 | 101.67 [101.42, 101.91]; decision [95.52, 107.81] | 102.05 [101.81, 102.30]; decision [97.01, 107.10] | 101.77 [101.57, 101.97]; decision [96.77, 106.77] | +0.0211 (−0.142, +0.245, −0.0397) | 4 sessions: 101.83, 0.165 | computed and compared |
| Energy ratio 8B ÷ 1.7B, decode | 3.858 | 3.872 [3.863, 3.881] | 3.876 [3.860, 3.893] | 3.876 [3.865, 3.887] | +0.017 (+0.014, +0.019, +0.018) | 4 sessions: 3.870, 0.009 | not independently recomputed |
| Energy ratio 8B ÷ 1.7B, prefill (2,048) | 4.884 | 4.827 [4.790, 4.864] | 4.905 [4.871, 4.938] | 4.850 [4.820, 4.881] | −0.023 (−0.057, +0.021, −0.034) | 4 sessions: 4.866, 0.035 | not independently recomputed |
| Floor gate, decode (J) | 10.18 | 7.79 | 7.21 | 6.96 | — | — | not independently recomputed |
| Floor gate, 2,048-token prefill (J) | 8.84 | 7.98 | 7.79 | 7.79 | — | — | not independently recomputed |

*Table 6. The primary block's value of every Part 1 quantity beside each counting replication session's value, M3 Max / MLX / powermetrics SoC rails, under the same estimators. Intervals: the mean's interval, the whole-machine interval, and for d̄ the metrology interval and the decision interval, as in Tables 2 and 5; the energy ratio's t interval; floors and ratios are point values with no interval. Δ is the mean over the counting replication sessions minus the primary value, then each session's own difference. The between-session summary is over the primary session and the counting replication sessions. Values, differences and means round to nearest, interval ends outward, standard deviations up. A floor printed here to nearest can be one unit in its last digit below the same floor in Tables 2 to 4, where it stands as a limit and rounds up. The whole-machine interval is the statistical half-width only; its edge-shift sensitivity, 6.45 to 11.13 J per cell (primary block: 6.79 to 12.18 J), is in the labelled lines. The floor-gate rows are not a §10 quantity and carry no Δ or summary; they round up. Label: each session value's producer label from the registered printed-quantity table (§17-R3); for d̄ the first clause of the conditional label applied in every session (drift screen passed, the twin estimated, and every contrast kept 5 or more quads); Δ and the summaries are labelled "§10-§11 arithmetic computed and compared". Floors: Block 5's floors were formed under its own calibration acceptance (minimum bracket allowance 14.531 ms) and Block 6's under its own (10.818 ms). The difference, up to 3.713 ms of timing bound and up to 0.175 J of floor by the registration's sizing, comes from the registered rule and not from the machine. The summary over Block 6 sessions alone is printed beside the summary over all sessions. The registration made that sizing at the energy per millisecond of a 1.7B prefill, not for an 8B floor (Section 6.8).*

| Session | Pack | Round | Kept units (n_r / n_b, or quads) | Program flags | Drift screen | Floor pairing | Primary-block codes carried |
|---|---|---|---|---|---|---|---|
| r1-alpha | ALPHA | 1 | decode: 10 / 10; prefill (2,048): 9 / 9 | `trace_csv_plist_mismatch` × 3 | passed | — | `code.executed_differs_from_sealed` |
| r3-alpha | ALPHA | 3 | decode: 10 / 9; prefill (2,048): 10 / 10 | `trace_csv_plist_mismatch` × 2 | passed | — | `code.executed_differs_from_sealed` |
| r4-alpha | ALPHA | 4 | decode: 10 / 9; prefill (2,048): 10 / 10 | `trace_csv_plist_mismatch` × 2 | passed | — | `code.executed_differs_from_sealed` |
| r1-beta | BETA | 1 | decode: 10 / 10; prefill (2,048): 10 / 9 | `trace_csv_plist_mismatch` × 1 | passed | — | `code.executed_differs_from_sealed` |
| r2-beta | BETA | 2 | decode: 9 / 8; prefill (2,048): 10 / 8 | `neg8_reference_lost` × 1, `trace_csv_plist_mismatch` × 6 | passed | — | `code.executed_differs_from_sealed` |
| r3-beta | BETA | 3 | decode: 10 / 10; prefill (2,048): 10 / 10 | none | passed | — | `code.executed_differs_from_sealed` |
| r1-gamma | GAMMA | 1 | decode: 10 quads; 2,048-token prefill: 8 quads | `trace_csv_plist_mismatch` × 2 | passed | r1-alpha (same round), r1-beta (same round) | `code.executed_differs_from_sealed` |
| r2-gamma | GAMMA | 2 | decode: 10 quads; 2,048-token prefill: 9 quads | `trace_csv_plist_mismatch` × 3 | passed | r3-alpha (next counting session), r2-beta (same round) | `code.executed_differs_from_sealed`; lost-midpoint rule (dropped) |
| r3-gamma | GAMMA | 3 | decode: 10 quads; 2,048-token prefill: 10 quads | none | passed | r3-alpha (same round), r3-beta (same round) | `code.executed_differs_from_sealed` |

*Table 6a. The counting replication sessions: kept units per cell, the program's flags (none stops the comparison), the drift-screen verdict, for each contrast session its floor sessions with the pairing rule, and the primary block's session-removing codes each session carries (derived from the copied flag record against the primary block's catalog; see the text). Every pairing is final, none provisional.*

The rules for which runs and sessions enter differ between the blocks (the replication block turned most record
conditions into flags), and each block's calibration acceptance sets its own operative timing bound; both facts
are printed with the table, and for each replication session the primary block's session-removing codes it would
have triggered are listed. Of the primary block's 32 session-removing codes, one is carried, by all nine replication sessions: `code.executed_differs_from_sealed`. The comparison it records is against the primary block's sealed file inventory, and the replication was collected from its own registered checkout, so the code fires by construction and is a flag in this block. One primary-block session rule that the replication dropped would have applied: r2-gamma's midpoint reference run overlapped outside processor work, which the primary block's rules would have removed, and on the contrast pack a lost midpoint removed the session (`neg8.midpoint_lost`); under the replication's rules the run is kept and the drift screen used it. Disclosed and, as registered, not listed as carried: r2-beta's stored bracket decision of the old drift screen is "failed" (`neg8.screen_failed`; conditions `neg8_bracket_reference_invalid`, `neg8_drift_bound_underived`, `neg8_idle_sub_drift_bound_underived`); the registered drift screen passed in that session, as in all nine.

**Which comparisons the two block-level changes reach.** Both changes act only between the blocks, and on
different quantities. The change of rules can move any quantity, because it changes which runs and sessions
enter. Apart from deciding which sessions may count, the change of calibration acceptance enters only the
quantities built from the timing bound (Sections 4.2 to 4.8 and Table 12): the interval ends through B, the
attribution floors, the detection floors and floor gates, the decision intervals through D, the numerators of R
and R_cm, and the whole-machine edge-shift sensitivity. It enters no mean energy, per-token value, point floor,
d̄ or metrology interval. Neither change enters a comparison inside one block, such as the cross-session
comparisons and the floor pairings, whose sessions share one rule set and one acceptance. In Table 6, therefore,
the Δ and the all-session summary of a floor or a ratio carry both changes besides the difference between
sessions; those of a mean, a per-token value or d̄ carry only the change of rules; and the summary over Block 6
sessions alone, printed on the floor rows, carries neither. Neither change was tested as the cause of any
difference.
<!-- Interpretive text (Opus writer, 2026-12-04; gap survey task 4), not a registered sentence; no number added.
It places the two block-level changes beside the comparisons they reach (RL-147 §10 and §9, "Scope",
RESEARCH-LEAD-DECISIONS.md at 492c636b3). The quantity map follows the definitions of Sections 4.2-4.8: s_bracket
comes from the acceptance and enters b, hence g, the first-kind bound, B, the attribution floor, the corner
widths, the operative floor and floor gate, D and the R numerators; the whole-machine sensitivity uses b_op
(Section 6.8, whole-machine line). No cause is asserted (RL-147 §12). -->

**Sessions collected.** ALPHA: 3 counting sessions of the 3 targeted, from 3 attempts; BETA: 3 counting sessions of the 3 targeted, from 3 attempts; GAMMA: 3 counting sessions of the 3 targeted, from 3 attempts. Every attempt counted, so no non-counting attempt and no cause family is listed, and no pack is short.

**How far the word reaches.** In every contrast session, primary and replication, each d̄ lies far beyond its
floor gate and each decision interval far from zero (Tables 5 and 6), so the direction was not in doubt in any
of them. The word therefore records that the same direction recurred where it was never in doubt: in plain
terms, same-stack decision agreement. It is not
evidence that the cells, the floors or the dominance components replicate; the next paragraph states what they
did. The claim level of each contrast is still the one reached in its own session.
<!-- Interpretive text (Opus writer, 2026-12-04; gap survey task 4), not a registered sentence; no number added.
Source: RL-147 §9, the research lead's caution "for every place the word travels" (RESEARCH-LEAD-DECISIONS.md at
492c636b3): the direction "was never in doubt in any session", and the word "is not evidence that the floors,
the dominance branch components or the cell means replicate". -->

**Dominance across sessions.** Per floor session, the four R per model and its two R_cm: r1-alpha (1.7B): R = 5.2623 and 2.3882 for decode (absolute, comparative) and 7.2531 and 2.6531 for prefill (2,048); R_cm = 1.9557 and 2.1905; r3-alpha (1.7B): R = 7.9610 and 2.8452 for decode (absolute, comparative) and 11.0154 and 2.3632 for prefill (2,048); R_cm = 1.8708 and 1.6943; r4-alpha (1.7B): R = 5.7509 and 3.3282 for decode (absolute, comparative) and 5.1733 and 3.1850 for prefill (2,048); R_cm = 2.4276 and 2.1743; r1-beta (8B): R = 7.5941 and 2.2476 for decode (absolute, comparative) and 7.2358 and 5.6573 for prefill (2,048); R_cm = 1.6699 and 4.2168; r2-beta (8B): R = 6.2614 and 1.3108 for decode (absolute, comparative) and 7.9129 and 3.9376 for prefill (2,048); R_cm = 1.1625 and 2.9995; r3-beta (8B): R = 7.4232 and 1.6865 for decode (absolute, comparative) and 7.3422 and 4.0376 for prefill (2,048); R_cm = 1.3726 and 2.6781. Every contrast pairing is branch B: timing movement did not at least double every detection floor. The failed components were, per pairing, r1-gamma (floors from r1-alpha and r1-beta): 1.7B decode R_cm and 8B decode R_cm; r2-gamma (floors from r3-alpha and r2-beta): 1.7B decode R_cm, 1.7B prefill (2,048) R_cm, 8B decode R_cm and 8B decode comparative R; r3-gamma (floors from r3-alpha and r3-beta): 1.7B decode R_cm, 1.7B prefill (2,048) R_cm, 8B decode R_cm and 8B decode comparative R. Each ratio is a point diagnostic with no interval, labelled single-source; the branch is labelled not independently recomputed. In the primary block all eight independent-corner ratios R were at least 2. In the replication the 8B decode comparative R is below 2 in two of the three 8B floor sessions (1.3108 and 1.6865). The branch is B in the primary block and in all three replication pairings; which components fail is not stable from session to session.

The numerators of these ratios are among the quantities that the change of calibration acceptance reaches, so a
comparison of components between the primary block and the replication carries that change as well as the change
of session and of rules; the three replication pairings share one acceptance. Neither change is offered as the
reason which components fail.
<!-- Interpretive text (Opus writer, 2026-12-04; gap survey task 4), not a registered sentence; no number added.
Places the calibration-regime change beside the cross-block dominance comparison (RL-147 §10 (c); Table 6
caption, "Floors" sentences). No cause asserted (RL-147 §12). -->

**Labelled lines in the replication block** (none changes a registered number):

- *Load-correlated sensitivity* (each estimate with the units restored that only thermal or contention codes removed): no kept unit was removed only by thermal or contention codes, so no unit is restored and the line equals the registered estimate in each of the 12 floor cells and the 6 contrasts.
- *Battery-assist line* (each estimate over the units with no battery-assisted run): no kept unit held a battery-assisted run, so no unit is removed and the line equals the registered estimate in each of the 12 floor cells and the 6 contrasts.
- *Scaled drift allowance* (Section 4.7): r1-alpha 1.7B decode: factor 1.519, [48.52, 54.10] J; r1-alpha 1.7B prefill (2,048): factor 1.000, [23.19, 29.20] J; r3-alpha 1.7B decode: factor 1.521, [48.71, 53.81] J; r3-alpha 1.7B prefill (2,048): factor 1.000, [23.28, 29.27] J; r4-alpha 1.7B decode: factor 1.521, [48.78, 53.53] J; r4-alpha 1.7B prefill (2,048): factor 1.000, [23.48, 29.01] J; r1-beta 8B decode: factor 5.349, [193.80, 204.31] J; r1-beta 8B prefill (2,048): factor 3.457, [124.52, 132.77] J; r2-beta 8B decode: factor 5.371, [194.46, 203.60] J; r2-beta 8B prefill (2,048): factor 3.472, [125.00, 132.30] J; r3-beta 8B decode: factor 5.381, [194.64, 203.53] J; r3-beta 8B prefill (2,048): factor 3.477, [124.97, 132.31] J; r1-gamma decode: factor 5.317, decision interval [135.30, 159.47] J, outcome word direction supported (unchanged); r1-gamma 2,048-token prefill: factor 3.431, decision interval [91.87, 111.46] J, outcome word direction supported (unchanged); r2-gamma decode: factor 5.334, decision interval [139.13, 155.60] J, outcome word direction supported (unchanged); r2-gamma 2,048-token prefill: factor 3.443, decision interval [94.77, 109.34] J, outcome word direction supported (unchanged); r3-gamma decode: factor 5.384, decision interval [139.09, 155.54] J, outcome word direction supported (unchanged); r3-gamma 2,048-token prefill: factor 3.476, decision interval [94.61, 108.93] J, outcome word direction supported (unchanged). The plain-mean factor, registered to print beside this one where a cell lost unequal numbers of units, is not in the released output and is not printed.
- *Single-step reconstruction diagnostic*: where a record straddles a phase edge, power inside it is taken to step once between neighbouring plateau levels at the time that reproduces the record's average, instead of being shared by time; printed as m ± h with no B, computed by the independent recomputation: r1-alpha 1.7B decode: 51.99 ± 0.0418 J beside 51.31 J; r1-alpha 1.7B prefill (2,048): 26.78 ± 0.0190 J beside 26.19 J; r3-alpha 1.7B decode: 51.97 ± 0.0912 J beside 51.26 J; r3-alpha 1.7B prefill (2,048): 26.77 ± 0.0213 J beside 26.27 J; r4-alpha 1.7B decode: 51.94 ± 0.0565 J beside 51.15 J; r4-alpha 1.7B prefill (2,048): 26.78 ± 0.0355 J beside 26.25 J; r1-beta 8B decode: 199.52 ± 0.102 J beside 199.05 J; r1-beta 8B prefill (2,048): 128.94 ± 0.0787 J beside 128.65 J; r2-beta 8B decode: 199.66 ± 0.242 J beside 199.03 J; r2-beta 8B prefill (2,048): 128.94 ± 0.138 J beside 128.65 J; r3-beta 8B decode: 199.63 ± 0.127 J beside 199.09 J; r3-beta 8B prefill (2,048): 128.94 ± 0.0834 J beside 128.64 J; not given for the contrast sessions.
- *Whole-machine energy per phase*: intervals are statistical half-widths only; the timing sensitivity is printed beside each: r1-alpha 1.7B decode: 150.06 J [149.94, 150.18], edge-shift sensitivity ± 8.82 J, rails' share 0.34 (median over 50 kept runs), 0 battery-assisted; r1-alpha 1.7B prefill (2,048): 57.98 J [57.74, 58.23], edge-shift sensitivity ± 6.66 J, rails' share 0.45 (median over 45 kept runs), 0 battery-assisted; r3-alpha 1.7B decode: 150.26 J [149.97, 150.55], edge-shift sensitivity ± 9.32 J, rails' share 0.34 (median over 46 kept runs), 0 battery-assisted; r3-alpha 1.7B prefill (2,048): 58.11 J [57.91, 58.32], edge-shift sensitivity ± 7.18 J, rails' share 0.45 (median over 50 kept runs), 0 battery-assisted; r4-alpha 1.7B decode: 149.89 J [149.76, 150.01], edge-shift sensitivity ± 8.52 J, rails' share 0.34 (median over 46 kept runs), 0 battery-assisted; r4-alpha 1.7B prefill (2,048): 58.17 J [58.00, 58.34], edge-shift sensitivity ± 6.46 J, rails' share 0.45 (median over 50 kept runs), 0 battery-assisted; r1-beta 8B decode: 593.06 J [592.69, 593.42], edge-shift sensitivity ± 11.13 J, rails' share 0.34 (median over 50 kept runs), 0 battery-assisted; r1-beta 8B prefill (2,048): 287.46 J [287.14, 287.78], edge-shift sensitivity ± 6.96 J, rails' share 0.45 (median over 46 kept runs), 0 battery-assisted; r2-beta 8B decode: 593.27 J [592.57, 593.97], edge-shift sensitivity ± 11.10 J, rails' share 0.34 (median over 41 kept runs), 0 battery-assisted; r2-beta 8B prefill (2,048): 287.35 J [286.78, 287.93], edge-shift sensitivity ± 6.76 J, rails' share 0.45 (median over 42 kept runs), 0 battery-assisted; r3-beta 8B decode: 593.27 J [592.97, 593.58], edge-shift sensitivity ± 10.93 J, rails' share 0.34 (median over 50 kept runs), 0 battery-assisted; r3-beta 8B prefill (2,048): 287.29 J [286.96, 287.63], edge-shift sensitivity ± 6.69 J, rails' share 0.45 (median over 50 kept runs), 0 battery-assisted, each labelled "single implementation; not independently recomputed", boundary "DC input at the USB-C port; the adapter's AC-to-DC loss is not included". Its exact definition, from the pinned code: For each run and phase, the phase's two edges are placed on the meter's clock by the meter stream's clock fit, and the phase's whole-machine energy is the mean of the meter's power samples (50 a second) that fall between the edges, multiplied by the phase length. It is gross: no idle baseline is subtracted and the battery term is not added. Per model and phase the runs are summarised with estimator 1's arithmetic (0.2 × the mean over repeats + 0.8 × the mean over quad means), and the interval printed is that estimator's statistical half-width only, with no timing bound. The rails' share is the median, over the kept runs, of the run's gross rail energy over the same phase divided by its whole-machine energy. The meter's clock-fit residual and the alignment bound do not enter the interval. They enter one labelled sensitivity: each edge is moved by ±(b_op + the stream's largest clock-fit residual), in the four sign combinations, and the largest change of the cell's mean is printed as the edge-shift sensitivity.
- *Contention rule as registered*: the registered exclusion for outside processor work was not applied in the first round because it would have removed a large share of quiet rehearsal runs; its result is printed beside each cell. Applied as registered, the outside-processor exclusion leaves none of the 12 floor cells with the registered minimum of units, and leaves the six contrasts 0 to 4 quads of the 5 required. It was not adopted for this block, as registered; applied to the replication's sessions it leaves no cell and no contrast at the registered minimum. Registered outside-processor rule (w = 5.432 J per CPU-s, c_q = 0.54 CPU-s): r1-alpha 1.7B decode: not computed (insufficient units; n_r = 5, n_b = 1); r1-alpha 1.7B prefill (2,048): not computed (below registered minimum; n_r = 4, n_b = 2); r3-alpha 1.7B decode: not computed (insufficient units; n_r = 6, n_b = 1); r3-alpha 1.7B prefill (2,048): not computed (below registered minimum; n_r = 8, n_b = 2); r4-alpha 1.7B decode: not computed (below registered minimum; n_r = 6, n_b = 3); r4-alpha 1.7B prefill (2,048): not computed (below registered minimum; n_r = 5, n_b = 3); r1-beta 8B decode: not computed (below registered minimum; n_r = 7, n_b = 2); r1-beta 8B prefill (2,048): not computed (below registered minimum; n_r = 6, n_b = 4); r2-beta 8B decode: not computed (insufficient units; n_r = 8, n_b = 0); r2-beta 8B prefill (2,048): not computed (below registered minimum; n_r = 8, n_b = 2); r3-beta 8B decode: not computed (below registered minimum; n_r = 9, n_b = 3); r3-beta 8B prefill (2,048): not computed (insufficient units; n_r = 6, n_b = 1); r1-gamma decode: d̄ = 147.46 J [144.08, 150.83] (n = 2, below the registered minimum of 5 quads); r1-gamma 2,048-token prefill: d̄ = 101.68 J [101.00, 102.36] (n = 4, below the registered minimum of 5 quads); r2-gamma decode: d̄ = 147.39 J [147.01, 147.78] (n = 3, below the registered minimum of 5 quads); r2-gamma 2,048-token prefill: d̄ = 102.09 J [100.15, 104.03] (n = 2, below the registered minimum of 5 quads); r3-gamma decode: d̄ = 146.95 J [145.60, 148.30] (n = 2, below the registered minimum of 5 quads); r3-gamma 2,048-token prefill: not computed (below registered minimum; n = 0).
- *Waited runs*: r1-alpha 1.7B decode: 51.31 J [48.90, 53.72] (n_r = 10, n_b = 10); r1-alpha 1.7B prefill (2,048): 26.19 J [23.19, 29.20] (n_r = 9, n_b = 9); r3-alpha 1.7B decode: 51.26 J [48.95, 53.57] (n_r = 10, n_b = 9); r3-alpha 1.7B prefill (2,048): 26.27 J [23.28, 29.27] (n_r = 10, n_b = 10); r4-alpha 1.7B decode: 51.15 J [49.07, 53.24] (n_r = 10, n_b = 9); r4-alpha 1.7B prefill (2,048): 26.25 J [23.48, 29.01] (n_r = 10, n_b = 10); r1-beta 8B decode: 199.05 J [196.19, 201.92] (n_r = 10, n_b = 10); r1-beta 8B prefill (2,048): 128.66 J [125.90, 131.41] (n_r = 10, n_b = 8); r2-beta 8B decode: 199.04 J [196.27, 201.81] (n_r = 8, n_b = 8); r2-beta 8B prefill (2,048): 128.64 J [125.99, 131.29] (n_r = 10, n_b = 7); r3-beta 8B decode: 199.09 J [196.45, 201.72] (n_r = 10, n_b = 10); r3-beta 8B prefill (2,048): 128.64 J [125.99, 131.29] (n_r = 10, n_b = 10); r1-gamma decode: d̄ = 147.38 J [147.23, 147.54] (n = 10); r1-gamma 2,048-token prefill: d̄ = 101.67 J [101.42, 101.91] (n = 8); r2-gamma decode: d̄ = 147.37 J [147.08, 147.65] (n = 10); r2-gamma 2,048-token prefill: d̄ = 102.05 J [101.81, 102.30] (n = 9); r3-gamma decode: d̄ = 147.31 J [147.12, 147.51] (n = 10); r3-gamma 2,048-token prefill: d̄ = 101.77 J [101.57, 101.97] (n = 10).
- *Cross-session consistency*: r1-gamma 1.7B decode: agree within the statistical half-widths; timing bounds B not included; r1-gamma 1.7B prefill (2,048): G − F = +0.372 J, beyond √(h_G² + h_F²) with h_G = 0.200 J and h_F = 0.127 J (between-session variation the intervals do not cover; timing bounds B not included); r1-gamma 8B decode: G − F = −0.352 J, beyond √(h_G² + h_F²) with h_G = 0.166 J and h_F = 0.124 J (between-session variation the intervals do not cover; timing bounds B not included); r1-gamma 8B prefill (2,048): G − F = −0.412 J, beyond √(h_G² + h_F²) with h_G = 0.151 J and h_F = 0.0825 J (between-session variation the intervals do not cover; timing bounds B not included); r2-gamma 1.7B decode: agree within the statistical half-widths; timing bounds B not included; r2-gamma 1.7B prefill (2,048): agree within the statistical half-widths; timing bounds B not included; r2-gamma 8B decode: G − F = −0.425 J, beyond √(h_G² + h_F²) with h_G = 0.172 J and h_F = 0.227 J (between-session variation the intervals do not cover; timing bounds B not included); r2-gamma 8B prefill (2,048): G − F = −0.458 J, beyond √(h_G² + h_F²) with h_G = 0.200 J and h_F = 0.133 J (between-session variation the intervals do not cover; timing bounds B not included); r3-gamma 1.7B decode: agree within the statistical half-widths; timing bounds B not included; r3-gamma 1.7B prefill (2,048): agree within the statistical half-widths; timing bounds B not included; r3-gamma 8B decode: G − F = −0.549 J, beyond √(h_G² + h_F²) with h_G = 0.174 J and h_F = 0.163 J (between-session variation the intervals do not cover; timing bounds B not included); r3-gamma 8B prefill (2,048): G − F = −0.436 J, beyond √(h_G² + h_F²) with h_G = 0.101 J and h_F = 0.103 J (between-session variation the intervals do not cover; timing bounds B not included).

The per-session disclosures of the replication registration's §9.5 (kept units and the positions of removed units; the attempt history; battery, thermal, contention and clock counts; reference drift with realised reference counts; monitor cost; the fixed sentences) are in the released record and in a supplementary table: {{FILL: P1-B6-DISCLOSURES | per counting replication session, the §9.5 disclosures from the copied records (read 72 of 72 under RL-104 check 3), as a supplementary table; follow-up PR (RL-147 §10)}}.

### H.9 What Part 1 establishes
<!-- Former heading "### 6.9 What Part 1 establishes" (paper1.md line 1782 at acc7498e4). RL-246 §1.0 item 3
(RLD:30649) gives the number 6.9 to N1 and folds #998's use of it into Section 6's opening paragraph and this appendix;
the text below is moved byte for byte, with the §4.3 (i) edit.
The anchor below keeps the dated E.0 clause's "a new Section 6.9" (moved byte for byte) a working link, to the text
it names. When N1's Section 6.9 heading arrives, the builder's duplicate-target check refuses the build until this
anchor is removed; the clause then links to N1's subsection, and E.0's date says which text it meant. -->

<a id="paper-section-6.9"></a>

Part 1 makes six statements. They come from the same sessions and share one timing bound, so they are not independent pieces of evidence; Table 12 says what each is built from.

- **Phase energies (L1).** Table 2 gives, for each model and phase, the gross processor-rail energy assigned to
  one request's phase under the registered reconstruction, on the counter's reported scale, with an interval that
  covers within-session scatter and the recorded allowances; Table 6 gives the same
  cells in three later sessions each. They are instrument results for this machine, stack, boundary, prompt and
  prompt length. The interval is a within-session interval: between sessions, several cells moved by more than
  their statistical half-widths (Section 6.8).
- **Attribution floor.** Phase-edge timing alone could move one request's assigned phase energy by up to the
  attribution floor of Table 2. The floor is printed beside the cell, is not part of its interval, and bounds the
  assigned energy under the held-average reconstruction, not the physical energy of the phase (Appendix C,
  Attribution floor).
- **Floor class.** The clock-anchor timing bound set each of the four published detection floors (Section 6.3).
  This says how each published floor was formed; it is not the dominance statement.
- **Dominance.** The registered statement that timing attribution dominates the detection floor needed all
  twelve ratios to reach 2, and three did not; it is not made, and neither is its opposite (Section 6.4). The
  branch was B in every replication pairing, with different failing components (Section 6.8).
- **Model contrasts (L2).** Section 6.5's result sentences record two decisions of the registered claim gate on
  assigned energy: the 8B-minus-1.7B difference of gross processor-rail energy assigned to the runtime-stamped
  phase was *direction supported*, 8B above 1.7B, at L2. On M3 Max / MLX / powermetrics SoC rails, in one
  session, the decision interval was [141.35, 151.91] J for decode, with 6 of 10 planned quads kept, and
  [95.80, 107.82] J for 2,048-token prefill, with 5 of 10 kept, the registered minimum. Part of each difference
  is baseline power over the longer 8B phase (Appendix C, Gross energy). Under the registered outside-processor
  exclusion the replication contrasts are not estimable (Section 6.5). (Appendix C, Phase attribution.)
- **Replication word.** Each contrast *replicated*: every later contrast session gave the same outcome word and
  sign (Section 6.8). This is agreement of words and signs, same-stack decision agreement. It adds no test, interval or claim level, and it is
  not evidence that the cells, the floors or the dominance components replicate.

What did not hold still is stated with the replication (Section 6.8): the 8B model's cells read lower in the
contrast sessions than in its floor sessions, with the same sign in every 8B comparison of both blocks; the
replication's 8B absolute floors were lower than the primary block's by more than their small-sample guard
and drift allowance account for, and the change of calibration acceptance was not separated from the rest; and which dominance components fail changed from session to session. No cause was
tested for any of these (Appendix C, Phase attribution).

Part 1 assigns reported processor-rail energy to runtime-stamped intervals. Part 2 compares predictors for decode
energy across models (Section 7).
<!-- Interpretive synthesis (Opus writer, 2026-12-04; gap survey task 4), not a registered sentence; no new
number (round 3 copies Table 5's decision intervals and quad counts into the contrast statement). Each statement restates printed text: phase energies Table 2, Section 4.3 and Section 6.8 (a); attribution
floor Section 4.4 and Appendix C; floor class Section 6.3 (RL-70 edit 2, RL-4(viii)); dominance Sections 6.4 and
6.8 (RL-70 edit 1, RL-147 §10 (c)); contrasts Section 6.5 (branch 5.5.1) and Appendix C Gross energy; replication
Section 6.8 (branch 5.7.1, RL-147 §9). The distinctness of the six follows FACT H06 and RL-147 §9. The closing framing follows
Section 1.1 and the workload-structure reframe merged in PR #948. Round 2 (2026-12-04, lead's reviewer-fix list
M1 and M4): the estimand wording of Section 4.1, the replication's contention-rule line (Section 6.8) and the
literal reading "same-stack decision agreement" (simulated measurement review concern 4). Round 3 (review of
PR #998, F1): the contrast statement refers to Section 6.5's pinned result sentences and carries their decision
intervals, boundary label, "one session" and kept of planned quads (RL-4 (i), (iii), (x)), copied from Table 5;
it no longer says "used more". Round 4 (review of PR #998 round 2, R3): the closing two sentences are the
review's; they replace "Part 1 is the coarsest case of the paper's question: two phases of one request, measured
with power records of about a tenth of a second (Section 1.1). Part 2 asks the finer question, about structure
that no record can split (Section 7)." -->

### H.10 The exploratory enclosure and drift analyses of Part 1

**Enclosure of the assigned energies** (exploratory, post hoc, in response to review; not a registered result).
Because record energies are nonnegative and their supports do not overlap, a phase's power records also enclose
its gross energy with no assumption about power inside a record. With the markers fixed, the lower end sums the
records wholly inside the phase, and the upper end adds every record that overlaps it at all, each counted once;
the held-average value lies between them (Figure 1a; synthetic example in Appendix D.1). With the markers allowed
to move over their registered ranges (±g for each marker and ±m for the whole trace; Section 4.2), the lower end
keeps only records wholly inside every allowed placement and the upper end includes every record that overlaps
any. The enclosure is conditional on the counter's scale, on the marker stamps and their timing ranges, and on
complete record support. Table [P1-ENCLOSURE] gives, for each cell of Table 2, the held-average value beside its
fixed-edge enclosure and its moving-edge enclosure. Each run's lower end, held-average value and upper end are
combined into the cell with the registered cell weights of Section 4.3 (0.2 on the mean over kept repeats, 0.8 on
the mean over kept quad means), so the cell's held-average line must reproduce its registered mean in Table 2, or
the cell is refused. Each width is a ratio of cell quantities, the cell's upper end minus its lower end divided by
the cell's held-average value, not a mean of run-level ratios. A cell in which any kept run lacks an enclosure is
refused rather than averaged over fewer runs, and the moving-edge enclosure is refused for a run whose timing
terms are missing. The enclosure is not a registered quantity and changes no registered number. It shows how much
of each cell's precision comes from the held-average reconstruction rather than from the records alone.

*Table [P1-ENCLOSURE]. Placeholder; exploratory (post hoc, reviewer response). M3 Max / MLX / powermetrics SoC
rails. Per cell of Table 2: the held-average value (J), which reproduces the registered mean; the fixed-edge
enclosure [lower, upper] (J) and the moving-edge enclosure [lower, upper] (J), each formed with the registered
cell weights (0.2 × repeat mean + 0.8 × quad mean); each width as (upper − lower) ÷ held-average value of the
cell; the kept repeats and quads; refused cells with their reason. To be computed by the lead from the released
archives with `scripts/p1_explore.py enclosure` (PR #1001); no value is printed in this draft. (Appendix C, Phase attribution.)*
<!-- M2 (lead's reviewer-fix list, 2026-12-04; simulated measurement review concern 1, systems review concern 1).
The fixed-edge definition is that of scripts/paper/partial_record_enclosure.py (enclose_phase: records fully
inside a window give lower_j; records with positive overlap are added for upper_j). Round 3 (review of PR #998,
F3): the aggregation is the tool's, scripts/p1_explore.py cell_enclosure (:198; width_ratio at :154, on main at
ea68fe4f3; PR #1001 merged them at 12ea4b11d, and PR #1012 added three lines above them): the registered cell estimate applied to the runs' nominal values and
to each end, a check that the nominal reproduces the registered mean, refusal on incomplete coverage, and
width_ratio computed on the cell quantities. Round 4 (review of PR #998 round 2, R1): the definition moved here
from Section 4.1 and the passage from Section 6.2; "always" before "lies between them" is dropped. -->

**Drift sensitivity of the contrast decisions** (exploratory, post hoc, in response to review; not a registered
result). Table [P1-DRIFT] replays each registered contrast, one phase at a time, under an assumed additive drift
that is linear in time. For each kept quad it takes the time centroid of each side, the mean of its two runs'
phase midpoints, measured from that contrast's earliest kept phase start. It subtracts slope × (8B centroid − 1.7B
centroid) from each registered d_k and recomputes d̄, the intervals and the Holm decision, holding fixed the other
contrast's registered p, the bound D, the floor gate and the kept quads. In each direction and for each
diagnostic, the table reports the first boundary beyond which the outcome word, the sign or the flag for the
decision interval lying beyond the floor gate changes. A change confined to an isolated equality is skipped. For
curvature c, the assumed contribution to each observed quad difference is −2c (Section 4.8), so the replay
subtracts that contribution by adding 2c to the observed difference. The table prints *none* for a diagnostic
with no tipping boundary in the queried direction, and *refused* with the reason when the replay cannot run, for
example for a contrast that was not estimable or whose markers do not line up with its kept quads. The replay
does not rerun the leave-one-quad-out check that L2 also requires, nor the replication word; it estimates no drift
and changes no registered word.

*Table [P1-DRIFT]. Placeholder; exploratory (post hoc, reviewer response). M3 Max / MLX / powermetrics SoC rails.
Per contrast session (primary and replication) and phase: d̄ (J) and the quads kept of those planned; the outcome
word; the mean time centroids of the 1.7B and 8B sides of the kept quads, from that contrast's earliest kept phase
start; in each direction, for each diagnostic (outcome word, sign, decision-interval-beyond-floor flag), the first
boundary beyond which it changes, as a linear drift (J per s) and as a curvature c (J per position²), *none* where
it does not change in that direction, or *refused* with the reason. The other contrast's p, D, the floor gate and
the kept quads are held fixed, and the leave-one-quad-out check is not rerun. To be computed by the lead with
`scripts/p1_explore.py drift` (PR #1001); no value is printed in this draft. (Appendix C, Phase attribution.)*
<!-- M4 (lead's reviewer-fix list, 2026-12-04; simulated statistics review concern 4, measurement review concern
4). Round 3 (review of PR #998, F6): the replay is described as the tool performs it. Line numbers are those of
scripts/p1_explore.py on main at ea68fe4f3, three lines below PR #1001's 12ea4b11d because PR #1012 added three
lines near the top: decision_tipping at :283; drift at :354, with the per-contrast origin at :373, the -2c replay
at :389 and the held-fixed inputs at :399. Round 4 (review of PR #998 round 2, R1 and R6): moved here from
Section 6.5. The thresholds are boundaries, not equalities: decision_tipping evaluates each interval between
candidate roots at its midpoint and records the interval's boundary nearer zero (:336-351, "This omits outcomes
attained only at an isolated equality"), separately per diagnostic and direction. The curvature replay passes
deltas of -2 per quad (:389), and decisions() subtracts slope × delta (:298-299), so it adds 2c to each observed
difference. -->

### H.11 Derived figures (Table S10)

Table S10 gives every figure in this paper that is arithmetic on values the paper prints: its formula, its operands with the table that prints each, and the result. Per cell, the order is 1.7B decode, 1.7B prefill, 8B decode, 8B prefill.

| Quantity | Formula and operands | Values | Quoted as |
|---|---|---|---|
| Interval half-width over the mean | (upper − lower) ÷ 2 ÷ m, Table 2 | 4.5%, 11%, 1.6%, 2.4% | ±1.6% to ±11% |
| Recorded bounds over statistical half-width | B ÷ h, Table S5 | 22.2, 21.1, 19.4, 29.3 | 19 to 29 times |
| Detection floor over the mean | floor gate ÷ m, Tables 3 and 2 | 11%, 31%, 5.1%, 6.9% | 5% to 31% |
| Between-session standard deviation of a contrast over its mean | Table 6, four sessions: 0.364 ÷ 147.17, 0.165 ÷ 101.83 (computed and compared) | 0.25% (decode), 0.16% (prefill) | 0.25% and 0.16% |
| Between-session standard deviation of a phase energy over its mean | Table 6, four sessions (single-source) | 0.13%, 0.13%, 0.18%, 0.14% | "under 0.2%", with the label; never in the abstract or conclusion |
| Contrast over its floor gate | d̄ ÷ the larger floor gate of its two sides, Tables 5 and 3 | 14.4 (decode), 11.5 (prefill) | 14.4 and 11.5 times |
| Rails over DC input, gross, per phase, primary block | m ÷ whole-machine energy, Tables 2 and 6 | 0.34, 0.45, 0.34, 0.45 | Table 18 only |

*Table S10. Arithmetic on printed values, which are themselves rounded (interval ends outward, floors and standard deviations up), so a figure can differ in its last digit from one computed at full precision. None is a registered quantity or a ledger row, and no claim word rests on any. (Appendix C, Phase attribution.)*
<!-- RL-246 §1.5: rows and caption verbatim. scripts/paper1_consistency.py (table-s10) recomputes every Values cell
from the operands it names in this file and reports a mismatch as an error. -->

Ranges quoted in the abstract, the introduction, Section 9 and the conclusion without arithmetic, with their sources: 26.25 to 198.36 J per request, the smallest and largest of the four cell means of Table 2; 5.77 to 10.18 J, the smallest and largest of the four floor gates of Table 3; 0.591 to 0.945 J, the smallest and largest of the four absolute point floors printed under Table 3 (Appendix H.3); 0.36 to 0.38, the smallest and largest of the four medians of Table S1 for the two measured models, at two decimals; 146.63 to 147.38 J and 101.67 to 102.05 J, the four sessions' decode and prefill contrasts of Table 6; 1.69 to 3.23 J, the differences between the replication's and the primary block's 8B absolute floors that Section 6.8 prints from Table 6; and 0.503 to 1.99 J and 0.673 to 1.34 J, the two parts of each of those differences that Section 6.8 derives from Tables 3, 6 and 6a (the guard and drift allowance; the operative floor before the guard).

Three other figures in the main text are neither rows of Table S10 nor ranges quoted from a table. *0.59 to 1.01 J* (Section 6.3): the four absolute-form repeatability-only floors, the denominators of Table 4, with the small-sample guard of Appendix D.4 applied and before the drift allowance; the sentence is RL-70's, its two ends are rendered from ledger rows, and this paper does not print the four guarded values. *0.2% to 0.4% and 1.4%* (Section 6.8): for the six 8B comparisons and the one 1.7B comparison that differs, |G − F| ÷ F × 100 to one decimal, rounded to nearest, where G − F is the difference that the cross-session consistency line of Appendix H.8 prints and F is the paired floor session's reported phase energy (Table 6); they are rendered with the rest of that paragraph from the unrounded session values. *Within 0.1 J* (the sentence under Table 19): a tolerance that RL-246 §7.1 fixed in that sentence before the table was built, not a computed value; the estimates it compares are Table 19's rows (c) and (d). (Appendix C, Phase attribution.)
<!-- Round 3 on PR #1030, gate item 2 (Sol 6.2 gate of 35bd39d07, §6). No value here is new; each is printed where
named. 0.59 to 1.01 J: RL-70 (2) fixes the sentence (RLD:3714-3718); fill_check_b5.py FLOOR_CLASS renders the two ends
from ledger rows r284 (lo) and r285 (hi); Table 3's values add the drift allowance, so they are not these. 0.2% to 0.4%
and 1.4%: fill_check_b6.py fill_shows (P1-B6-SHOWS) computes |delta_j| / F_j x 100, one decimal, ROUND_HALF_UP, over
the GAMMA sessions' cross_session quantities; F_j is the floor-side reported mean_j and delta_j = G - F
(scripts/independent_recompute_b5.py cross_window). They are a b6 site, not arithmetic on printed values, so they are
not S10 rows (RL-246 §1.5, last sentence: a quantity not computed from printed values needs a ledger row and a site).
0.1 J: RL-246 §7.1 (RLD:30969). -->

## Appendix I. BYTES in full

This appendix holds, byte for byte and in their original order, the parts of Section 7 that the condensation moved out of the main text (Appendix E.0); each subsection names the main-text section it continues. Supplementary Figures S1 and S2 follow the lettered appendices.

### I.1 The question in full (Section 7.1)

Part 2 asks a question across models rather than inside a record: which of three lines, fitted on three dense models and committed before any held-out energy from the registered sessions was unblinded, predicts decode energy per token on models it was not fitted to. It compares predictors; it does not measure memory traffic or attribute energy to any component (Appendix I.1).

On dense models b is close to R (Table 7) and the three lines nearly coincide, so a dense held-out model tests whether a line stays straight; on the mixture-of-experts models b is far below R, and the lines separate.

Part 1 assigned energy to the reported prefill and decode phases. The prefill workload was selected for overlap with sampler records (Section 5.1), and attribution to the phases still depends on sampler timing (Section 4.2). Part 2 asks a different question, across models rather than inside a record: three lines, one per predictor, are fitted on three dense models and committed before any held-out energy from the registered sessions was unblinded, and the question is which line predicts decode energy per token on models it was not fitted to. Two predictors are counted from the model files and the third is a measured duration. A mixture-of-experts model holds E expert blocks per layer and its format uses k of them per token, so its format-derived bytes per token are a small fraction of the bytes it holds, and on such models the predictors separate. Part 2 compares these predictors and nothing more. It does not test which weights a token reads or what memory traffic occurs, and it attributes no energy to the processor or to the memory chips. <!-- Record support and phase timing: e8ebbb1dd, Sections 5.1 and 4.2. Scope: lead's round-3 decision on review finding 1 (2026-12-04 10:10 PST) and the merged scaffold, docs/paper/paper1/drafts/intro-conclusion-scaffold.md §0 item 2, "Proxies, not traffic" (PR #1004). The opening sentence carries PR #998's narrowing ("divided energy between" became "assigned energy to"); on merging PR #998, keep this paragraph. -->

The three lines barely differ on dense models, whose b is close to their R (Table 7), so their predictions on
dense models differ by only a few per cent. Mixture-of-experts models separate them: the format of such a model
counts only k of its E expert blocks per token, so its b is far below its R. Dense held-out models therefore test
whether a line stays straight over the range of b; the MoE models test which line predicts them. This is said
wherever dense results are printed.

b is a count from the model format, never a reading of a memory-controller counter. Part 2 does not measure
memory traffic, does not test whether the memory system moves the counted bytes, and assigns no energy to any
component. The known-bytes stream test of Section 3.3 is a separate, non-claim test.

### I.2 Design in full (Section 7.2)

BYTES reports energy at three boundaries: the processor rails, the DC input with the battery term, and the rest, the DC input minus the rails, which is a residual and not a measured component (Section 3.2; Appendix I.2).

Every run is one fixed request. Each model was measured in floor modules of the Part 1 kind, in sub-pack sessions over two passes, with Part 1's flags and exclusions and a thermal rule whose window differs between the passes (Appendix I.2).

**Boundaries.** BYTES reports energy at three boundaries: the **processor rails** of Part 1, **DC input** (battery-adjusted),
and the **rest**. The replication block's whole-machine line uses the inline USB-C meter alone (Section 6.8).
**DC input** means the meter-only DC input plus the battery term (Section 7.3). The **rest** is an arithmetic
residual, this adjusted input minus the rails: a boundary, not a measured component. It holds whatever the
adjusted input carries outside the reported rails, which can include the memory chips, conversion losses,
storage, fans and other loads, together with the error of both measurements, and none of these is measured
separately. The sampler reports no memory (DRAM) rail, and BYTES attributes no energy at any boundary to memory
(Sections 3.2 and 3.3).
<!-- Boundaries: RL-147 §3 (replication); e8ebbb1dd, Sections 3.2, 6.8 and 7.3. The rest as a residual
boundary, not memory energy: lead's round-3 decision on review finding 1 (2026-12-04 10:10 PST), which
replaced the sentence "so the energy of reading memory is split: the chip's share appears in the rails, the
memory chips' share only in the rest." PR #997 (merged at dc3783fd1; its MED-3, 10:25 PST) kept that sentence
and qualified it as "an allocation by boundary, not a measured split"; the two edits were made without sight of
each other. In merging main (round 4) this paragraph keeps the PR #1005 decision and takes #997's section
reference; the choice is flagged to the lead. The §3.3 opening (RL-201 §1.3, ruled text) said the energy of
reading memory is split between the rails and the rest; the lead's round-5 decision on PR #1005 (2026-12-04 14:30;
review sol-review-pr1005r2-1204 R1) replaced it, as Section 3.3's comment records. -->

**Models.** Table 7 lists ten 4-bit or 8-bit MLX checkpoints. The frozen manifest identified in its caption records
the checkpoint revisions. The **fit set** is three dense models, Qwen3-1.7B, Qwen3-4B and Qwen3-8B, used to fit the rival lines. The seven **held-out** models
are predicted from those lines: four dense (Qwen3-14B, Qwen3-32B, Llama-3.3-70B-Instruct and Qwen3-8B at 8 bits,
which has the fit-set 8B's architecture and about twice its bytes per token) and three MoE (Qwen3-30B-A3B,
Qwen3-Next-80B-A3B-Instruct and Qwen3.5-122B-A10B). Llama-3.3-70B was chosen to set the upper end of the range of
bytes per token. <!-- Sources: e8ebbb1dd, Table 7; 8a5496581:docs/registrations/bytes_pack_v1.md §4, and scripts/bytes_manifest.py:306–337 at the same commit. -->

The manifest named in Table 7's caption has SHA-256 `76452108c1a10b1f63b48fc95b306b6c4aa936a0d2e94244be65dc067c356264`.
<!-- The caption of Table 7 as printed before the condensation, verbatim (the caption in Section 7.2 replaces
the digest with a pointer here):
*Table 7. BYTES roster. b = W + KV, the format-derived bytes per decode pass (weights used per pass, including
one embedding row, the whole output layer, k/E of the routed expert weights and any shared experts, plus the KV
cache averaged over the positions after prefill and after the last decode pass); R = all loaded weight storage.
Both are counted, not estimated, from the model files and recorded in a manifest frozen before the first session
(SHA-256 `76452108c1a10b1f63b48fc95b306b6c4aa936a0d2e94244be65dc067c356264`); 1 GB = 10⁹ bytes. Layers of recurrent or state-space type
have a constant-size state. The roster spans a 32-fold range of b and a 71-fold range of R.
† Per-request decode durations of this model's pass-1 session were read and published before the stage-1
commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the registered
families.*
-->

**Workload.** Every run is the same request: a prompt of exactly 2,048 token ids, then exactly 512 output tokens
chosen greedily with the end-of-sequence token suppressed, after a 4-token warm-up. The runtime dispatches 512
decode forward passes in the measured request, one of which computes a token that is never returned, so all
per-pass arithmetic divides by 512 and every per-token value is labelled "512 decode forward passes, one of which
yields no returned token". Prefill energies are recorded and not analysed.

**Collection.** Each model is measured in a **floor module** of the Part 1 kind: 10 absolute repeats and 10 null
quads (50 runs). The ten models are grouped into six **sub-packs**, one session each: 1.7B with 4B; 8B with
30B-A3B (the cleanest dense and MoE pair share a session); 14B with Next-80B; 32B with 8B-8-bit; Llama-70B; and
Qwen3.5-122B. Each session also runs the shared reference workload of Section 4.7. A **pass** is one session of
every sub-pack. The target is two passes, the minimum one; pass 2 reverses the module order within each sub-pack
and the order of sub-packs. BYTES sessions were interleaved with the replication rounds (planned rotation in Figure 3), never
displacing them. No session could start after the registered cutoff of 2 November 2026 at 00:00 PST, which an
amendment of 27 October 2026, made during collection, moved to 5 November; no session ran after 30 October.
<!-- P1-BY-END: `8a5496581:docs/registrations/bytes_end_date_amendment_2026-10-27.md`; registered cutoff and amendment
at `8a5496581:docs/registrations/bytes_pack_v1.md:114` (draft `d1223517f:…:86`); amendment commit `f79798a22`
(2026-10-27 13:27:39 PDT); last session 30 October (Table E1, all 12 sub-packs collected 25 to 30 October). -->

**What counts.** BYTES uses the replication block's flag catalog with a few disclose-only additions; any thermal
pressure above zero excludes the run. A run that is excluded, or has no usable record, removes its whole unit, and
a stratum with fewer than five kept units makes that cell unavailable. A run whose DC-input value is unavailable
leaves its rail record eligible. Battery assist during decode is disclosed, not excluded, and each affected cell
prints a labelled line without the assisted units. Beside every primary line a flagged-inclusive line restores
every unit excluded by a catalog code whose runs have a valid energy record.

**Thermal window by pass.** The thermal rule looks at different windows in the two passes. In pass 1 a run is
excluded for thermal pressure anywhere in its whole member span. Pass 2, under an amendment registered on
28 October 2026 before any pass-2 session, looks only from the member's start to the end of its request, for fit
set and held-out models alike, and prints the whole-span line beside it. A value that pools both passes therefore
averages cells selected under two windows. The lines with one window throughout are pass 2 under the whole span
and, labelled post hoc, the pass-1 session of Llama-3.3-70B under the request-end window. The amendment was
motivated by a structural read of that held-out session (deviation BY-BLIND-1; Section 8.3 and Table E2).
<!-- FACT T05: RUN_STATE item 85 (registration §21: "pass-2 science members get `thermal.os_level_nonzero` on [hull
start, request end], with the full hull printed beside"; registered and collecting 2026-10-28, before the first
pass-2 session); item 82 (thermal council round 2, ruled for s5-p1: registered result plus a labelled post hoc
"request-end OS-window sensitivity" on [member start, request end]); RL-44 (RLD:1788-1790: §21 item 3 "applies to
fit-set members too, and it was motivated by structure seen on this held-out session"). This paragraph states the
windows only; which pooled and matched-window lines print beside each result is the Part 2 fill's. -->

### I.3 Analysis in full (Section 7.3)

**Cell estimate.** For one model, pass and boundary, BYTES uses the Part 1 estimator of Section 4.3, with
boundary-specific bound terms. The statistical half-width uses the Student-t quantile at 1 − 0.05/(2 × 21)
for the registered H1 checks (Section 7.3, "Multiplicity"). The systematic bound B combines:
<!-- Implementation: 8a5496581:joulewise/bytes_analysis.py:1258–1298. -->

| Term | Rails | DC input | Rest |
|---|---|---|---|
| Phase-edge timing | the run's first-kind rail timing bound | u + v | rail bound + u + v |
| Interpolation | 0 (required) | 0 | 0 |
| Drift | ½ A_rails × scale | ½ A_DC × scale | ½ A_rest × scale |

- **u, the meter edge term:** u = (P_start + P_end) × (r_max + Δt), where P_edge is the largest meter power among
  the samples adjacent to that decode edge (and any within ±r_max of it), r_max is the largest absolute recorded
  excess latency of the meter's clock fit (a signed receipt residual relative to the fitted line, Table 16), and Δt
  is the meter's 20 ms sample interval.
- **The battery term and v.** At each meter poll (five a second) the laptop's latest published battery current
  and voltage give the battery's power into the machine, positive while discharging. Battery energy over a span is
  the mean of the polls in it times the span's length. BYTES's battery-adjusted DC-input energy is the meter's energy plus this term.
  The laptop publishes battery readings about once a second, each averaging the second before, and a poll sees
  them up to one poll interval later, so battery energy is reported up to τ_b = 2 s plus the largest poll interval
  late, never early. The edge term v sums, at each decode edge, the absolute battery energy in the polls received
  in the following τ_b.
- **Drift and its scale.** A_β is the session's drift allowance on boundary β (Section 4.7), computed from the
  reference requests' whole-request energies on that boundary. Because the allowance is measured on reference
  requests far smaller and shorter than many BYTES decode phases, and the registered drift-transfer test did not
  establish a pass for any regime before collection, the allowance is multiplied by
  scale = max(1, E/E_ref, T/T_ref) on every boundary. The test was computed on 23 October 2026 from a check session
  that measured three of the seven held-out models without blinding (Section 8.3); the registration had written no pass
  criterion, and none was added, so this scale, written on 20 October, applies to every model; the record gives the
  missing criterion, not the comparison's values, as the ground.
<!-- FACT PREREG-T7: draft scale rule `d1223517f:docs/registrations/bytes_pack_v1.md:128`; outcome "pass not
established for all three regimes" `6731d5249:…:259`; "specifies no numerical pass criterion; none is invented"
`c58282f87:…:265`; ruling `c99302d10:docs/process_traces/2026-10-23-magistrate-786c0858/BYTES-P0-RULINGS.md:7`;
Table E2 rows (P5) and (P7). -->

The largest u + v over a cell's kept runs is printed as its **meter attribution floor**, alongside the rail
attribution floor. A labelled secondary basis subtracts each run's own idle power times its decode duration.

**Per model.** With two computed passes, the model's energy E is the mean of the passes' m, with half-width the
mean of the passes' (h + B); h is not pooled, because B dominates and does not shrink with passes. Each pass's
value, their mean and their difference are printed. A **one-pass fallback**, fixed before any data, uses the
surviving pass, labelled *one pass*, when one pass of a model refuses or its withheld file is missing; a model with
neither pass has no point and no word. From E and the model's mean decode duration T: e = E/512 per decode pass,
τ = T/512, mean decode power P̄ = E/T and effective bandwidth BW = b × 512/T.

**H1: frozen rival lines.** For each hypothesis x ∈ {b, R, τ}, an ordinary least-squares line e = a + s·x is fitted
to the three fit-set points. Its **prediction interval** at a held-out model is the range of predictions from
2³ = 8 separate least-squares fits, one for each combination of the fit points' interval endpoints. Hypothesis x is
**consistent** for a held-out model when the model's measured interval for e and x's prediction interval overlap.
The **word** per held-out model and boundary is `bytes`, `resident` or `time` when exactly one hypothesis is
consistent, `unresolved` when two or more are, and `neither` when none is. For every model and hypothesis,
ln(e_measured/e_predicted) is printed whatever the word. Over the three MoE models, the answer is **active** if the
resident line is inconsistent on all three with its prediction interval above the measurement each time,
**resident** if the bytes line is inconsistent on all three with its prediction interval below the measurement
each time, and **mixed** otherwise, with each model's misses printed. The resident pattern is checked first:
when the bytes line also underpredicts all three, the registered rule still prints `active`. The envelope
propagates the fit points' uncertainty only. It has no term for a held-out model's departure from a straight
line, for model-to-model prediction error, or for error in a measured τ used as a predictor, and three fit
points leave each line one residual degree of freedom. The time line is evaluated at each held-out model's
measured τ, so it predicts energy from a measured duration, not from the model's format alone.
<!-- RL-239 items 1 and 3 (f331fa3a5): precedence, as joulewise/bytes_analysis.py active_or_resident() at
8a5496581 (same blob as f6304fcba) tests resident_above first; the envelope's scope. Reviewer-fix P1. -->
*Synthetic example (invented energies, not
measurements):* with fit-set energies of 0.030, 0.045 and 0.066 J per pass, ±0.001 J, the bytes line is
e = 0.016966 + 0.010685·b; a held-out model with b = 1.9378 GB and an invented measured e of 0.038 ± 0.001 J gets
prediction intervals of [0.036672, 0.038672] J (bytes), [0.181187, 0.197589] J (resident) and
[0.050714, 0.052714] J (time); only bytes overlaps, so the word is `bytes`.
This synthetic example uses the registration's rounded pilot regressors (b and R to four decimals, decode durations to hundredths of a second), rather than the manifest
entries printed in Table 7; recomputing from that table does not reproduce every printed digit.
<!-- FACT H32: paper-audit F-22; bytes_pack_v1.md:297 at origin/lane/2026-11-07-bytes-stage1 (912cf8c3a). Line and corner fits: 8a5496581:joulewise/bytes_analysis.py:71–108. -->

**H2: power against bandwidth.** Over models, on each boundary and basis, ordinary least-squares fits of
P̄ = P₀ + ε·BW (simple), and P̄ = P₀ + ε·BW + ρ·(R/τ) (resident-extended, whose ε is primary); "resident adds
nothing" when ρ's interval contains zero or ρ ≤ 0. With P̄ in W and BW and R/τ in GB/s, ε and ρ are in J/GB
and P₀ in W. Unlike H1, H2 is not a prediction: it is fitted at stage 2 to every model with a point, the fit
set included. Multiplied through by τ, the two fits read e = P₀τ + ε·b and e = P₀τ + ε·b + ρ·R in J per
decode forward pass, so H2 re-expresses the energies and durations that H1 uses: least squares in power
weights each model's energy-per-pass residual by 1/τ², and an error in a model's τ moves its response and
both regressors together. ε is therefore a fitted slope per format-derived GB on this roster, an association
across these checkpoints, not a measured energy per byte of memory traffic. A **tier fit** uses only the six
Qwen3 4-bit models, and each
other model (Llama-70B, Next-80B, Qwen3.5-122B, 8B-8-bit) is printed as a signed deviation from the tier line with
an interval that combines the fit's uncertainty and the model's own. On the rest boundary a fit adds P̄\_rails as a
regressor; its variance inflation factor is printed, and no conclusion is drawn from its intercept or from λ,
which are not identified. Because errors in P̄ scale with P̄, primary intervals use HC3 heteroscedasticity-robust
standard errors, in the form that divides each squared residual by (1 − leverage)², a simplification of the
jackknife estimator of MacKinnon and White [27], with Student t at n − p degrees of freedom; the ordinary errors
are printed beside them. A
fit with fewer than two residual degrees of freedom is refused. In synthetic campaigns of 400 draws per simulated
world, the HC3 intervals' plain 95% coverage was at least 0.9475 in every world and fit, above a pre-set floor of
0.93. That coverage is for one coefficient at a time in specified worlds; at these sample sizes HC3 with a
Student-t reference is a nominal procedure, sensitive to leverage, and it says nothing of the Bonferroni tails
or of joint coverage. The intervals are conditional on the mapped meter energies: they do not carry error in
the shared durations, a rail error that enters the rest fit's response and its P̄\_rails regressor with
opposite signs, or dependence among models measured in one sub-pack. A fit is also refused when its design is
singular or a model has unit leverage (Table 10); the Bonferroni family of each fit is set out in Table 15.
<!-- Reviewer-fix P2 (lead's list, 2026-12-04; simulated systems review concern 3, measurement concern 5,
statistics concern 3). Algebra: P̄ = e/τ, BW = b/τ, so P̄ = P₀ + ε·BW + ρ·R/τ times τ gives e = P₀τ + εb + ρR;
weighting from the power-space loss. Refusals and interval scope: 8a5496581:joulewise/bytes_analysis.py
h2() and ols() (interval_scope "statistical; conditional on the mapped meter energies"). -->

**Meter label-offset alternative.** The next sentence states the registered sensitivity model (registration,
Addendum 9), not an observed property of the meter. The meter's clock mapping labels each sample no earlier than it was
digitized, so an unmeasured constant label offset would move every model's DC-input decode window in the same
direction, a coherent error that the per-run term u budgets inside each cell but that H2's coefficient intervals do
not carry. The coherent constant displacement is a sensitivity assumption: the sign and size of the physical label
error are not identified, because the clock fit is a least-squares line through the least-delayed deliveries, its
receipt residuals are signed, and it can label a sample earlier or later than its digitization (Table 16). The term
u is the registered edge allowance, not a demonstrated bound on that error: a shift also changes which samples fall
in the decode window, which can move the window's mean even when every sample the edge rule selects has zero power
and u is therefore zero, so u does not guarantee coverage of that effect (Tables 14 and 16). Beside every H2 coefficient at DC input and rest a labelled alternative interval adds a term that
propagates the edge powers and battery edge terms through the fit, and every zero or sign statement at those
boundaries is printed under both intervals.

**Error-control families.** Table 15 sets out, family by family, the error control that the frozen analysis
applies. No family spans H1 and H2, two boundaries, or two selections or bases.

| Family | Unit and target | Scope | Level and divisor | On refusal | Covers | Holds only if |
|---|---|---|---|---|---|---|
| H1 consistency checks | One held-out model and one line (b, R or τ): does the line's envelope overlap the model's measured interval for e? Null: the line is exact at the model's predictor value | One boundary; the words are read on the primary selection and gross basis | Every cell interval, fit set and held-out, each pass: m ± (h + B), with h the Student-t half-width at 1 − 0.05/(2 × 21) and B a recorded allowance that is never widened. Divisor 21 = 7 held-out models × 3 lines, fixed by the frozen roster | A held-out model without a point has no word (`missing` in Table 9), and the divisor stays 21. An unavailable fit-set cell leaves its boundary without lines, words or answer (`H1 requires complete fit cells`; branch 6.5.F1) | False exclusions only: at one boundary, the chance that any of its 21 checks excludes a line that is exact at the models' fixed predictor values. A wrong line can still overlap and turn a word into `unresolved` while every cell interval covers, so no guarantee attaches to a word | Each cell interval covers its target at its nominal level, with B a bound; the predictor values, b, R and the measured τ, are held fixed; and the line is exact through the fit-set and held-out targets. A false exclusion at one boundary then needs a miss by at least one of at most 20 pass cells, each at nominal 0.05/21. No error rate attaches to a consistent result, to a word, to a word read as a mechanism, or to H1 jointly with H2 or across boundaries |
| Active-or-resident answer | The directional misses of the bytes and resident lines on the three MoE models | One boundary; primary selection, gross basis | None of its own: it reads six of the boundary's 21 H1 checks | No answer unless all three MoE models have a point and the fit lines exist | No separate guarantee: the answer reports a pattern of six H1 results and carries no calibration of its own | — |
| H2 primary intervals | Each coefficient, ε (simple), ε and ρ (resident-extended), tier ε and ρ and, at the rest, ε_rest and λ, and each non-tier model's tier deviation. Target: that coefficient of the regression over this roster | One selection, basis and boundary | HC3 standard error × t at 1 − 0.05/(2k), with its fit's n − p degrees of freedom. k counts the primary intervals emitted: 9 at the rails and DC input and 11 at the rest with every model and fit, fewer when a fit refuses or a non-tier model has no point. P₀ and c are printed and not counted | A refused fit emits no interval and leaves k; a refused tier fit refuses its deviations | Nominally, each primary HC3 interval and the zero-or-sign decision read from it | Nominal only: HC3 with Student t at these sizes, conditional on the mapped meter energies (Section 7.3) |
| Labelled alternatives | The OLS interval beside each primary interval and, at DC input and rest, the label-offset alternative | As the primary interval | The primary interval's critical value; the label-offset interval adds the coefficient's offset term | As the primary fit; the label-offset interval is also unavailable, with the record's flag, where the meter response bounds are missing | Nothing new: a zero or sign statement at DC input or rest is made under both intervals, and where they differ neither is chosen | The label-offset interval holds the observed regressors fixed |
| Sensitivity and description lines | Words, answers and fits on the flagged-inclusive selection or idle-subtracted basis; the two-pass H2 line; per-pass words; leave-one-out predictions; log ratios; the word count without Llama-3.3-70B† | As their primary line | The same rules: 21 for H1 cells and k counted per selection, basis and boundary for H2. The two-pass H2 line, printed whenever a model has no point or used the one-pass fallback, reuses the matching primary line's k whatever number of intervals it emits | As their primary line | Nothing: description and sensitivity, not further confirmations | — |

*Table 15. BYTES error-control families, with the divisors that registration §10 fixes and the frozen analysis
applies. Levels are nominal two-sided error rates per interval; a family's divisor is fixed as shown, and B is
never widened. Registration §10's first sentence describes one pack-wide family; the paper keeps that sentence,
claims only what this table sets out, and records the difference in the deviation log. † Per-request decode durations of this model's pass-1 session were read and
published before the stage-1 commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model
stays in the registered families.*
<!-- Table 15 is the family table that RL-237 item 2 (ddcece181) places beside registration §10's sentence; the
Multiplicity paragraph (PR #995) cites it, resolving its placeholder P1-FAMILY-TABLE. Reviewer-fix P3, simulated
statistics review concern 2. New main tables of this region start at 15 (lead, 2026-12-04 03:56). The caption's
first and third sentences follow RL-243's RL-237 amendment (3c04907f3): the registration fixed these divisors,
and the analysis did not depart from them; the registered sentence overstates what they guarantee. Sources:
registration §10; 8a5496581:joulewise/bytes_analysis.py (same blob as f6304fcba): H1_CHECKS and h1_checks() (lines
31, 398-404), the H1 cell half-width in _phase_cell() (1297), freeze_lines() and h1_point() (88-120),
active_or_resident() (123-135), ols() (159-230), h2() (250 on: k at 306, critical value at 311), evaluate()
(1524-1587: per selection, basis and boundary; two-pass line reuses the primary k). The H1 exclusion argument: the
envelope is the exact range of a linear prediction over the box of fit responses, attained at its corners, and a
pass-mean interval (mean of the passes' half-widths) covers the mean target when both pass intervals cover theirs.
-->

**Blinding in two stages.** At harvest every science energy and power was multiplied by a secret pack factor drawn
once, uniform on [0.8, 1.25], and each model configuration's by a secret factor uniform on [0.97, 1.03], adapting
the hidden-offset method of blind analysis [22] to multiplicative factors. A common factor leaves every H1 word unchanged, but the
configuration factors hide ratios only to about ±6%, while the MoE hypotheses differ by much larger factors; so,
in addition, the registration requires **held-out models' rows to stay withheld** from analysis exports until
the stage-1 commitment, and visible rows to carry no clock times, because gaps between reference runs could
reveal a withheld module's duration. The registered stages are:

1. **Blinded:** rails only, fit set and references, used to check that the analysis and its twin agree.
2. **Stage 1 (fit):** the fit set's and the references' factors are released; the fit points, the rival lines,
   their corner lines and the family sizes are computed and written to a predictions file whose SHA-256 is
   committed to the repository *before any held-out row enters the export*.
3. **Held-out agreement:** both implementations run on the real held-out rows, still blinded. A difference above
   the agreement bar is attributed before any held-out factor is released; a defect fix may restore the registered
   arithmetic but may not change it, and the committed predictions are never edited. If such a fix was needed, a
   second commitment is written and both results are printed, the first as registered.
4. **Stage 2 (held-out):** every held-out factor is released, the predictions file's hash is checked, and the H1
   words, the active-or-resident answer and every H2 fit are computed.

**What the ordering rests on.** The predictions were committed before the held-out energies were *unblinded*,
not before they were measured. All seven held-out models had in fact been measured, and their energies read, in two
check sessions before the registration was sealed; no run of those sessions enters a registered cell, fit point,
word or interval (Section 8.3). The commitment is commit `569591e5…` on the branch
`records/2026-11-bytes-stage1` of the project repository, a protected branch that cannot be force-pushed or
deleted. GitHub recorded the branch's creation with that commit at 19:59:21 UTC on 12 November 2026, and the
push of its empty child commit at 20:00:59 UTC; the later, receipted time is the one used. Each guarded held-out step (admitting
the held-out rows, releasing their keys, running the held-out analysis) first appended a line naming that
commitment to a journal on the same branch, and each line was committed and pushed before the next step.
The evidence for the order is therefore the order of commits on that branch and GitHub's push log, not the
project's own clocks. It has two limits. The journal records admissions made through the guarded commands;
it cannot show that a held-out file was never opened some other way, which is what custody (Section 8.2) is
for. And the offline check replays saved evidence, so the third party is GitHub's branch history and push log.

The primary block of Part 1 was released on 8 November 2026, four days before this commitment, and the
replication block on 13 November, after it and before the held-out release. Two of the three fit-set models,
Qwen3-1.7B and Qwen3-8B (4-bit), are the models of Part 1, measured there with a different prompt length.
Whoever made the commitment could therefore have known Part 1's released energies for those two models.
The committed lines cannot depend on that knowledge: they are computed from the fit set by an estimator
whose digest was registered on 24 October 2026, from a manifest frozen on 22 October 2026, and no analysis
choice was left open. The manifest was frozen after the first check session and the estimator digest was
registered after both; the manifest's byte counts are those pushed on 20 October, and the estimator functions that fit the lines and form the envelopes, the words
and the answer are unchanged since 15 October 2026 (Section 8.3). Held-out timing of one model was also read
before the commitment (Section 8.3).
<!-- RL-201 §3.1 and RL-201c item 4; RL-243 (RLD:29735) on which push carried which commit; RUN_STATE item
291b. GitHub recorded branch creation with `569591e53` at
19:59:21Z and the push of empty commit `f50e80d16` at 20:00:59Z on 12 November 2026. Ordering
checked against ruleset 27005939 and the journal entries in the public
`8a5496581:docs/bytes/stage2/release-record.json`. The comparison is Part 1's 42-token decode
workload (§5.1) against BYTES's 2,048-token prompt (§7.2). Check sessions, predictor values and estimator
functions: Table E2 rows (P1), (P2) and (P5) and FACT T04-PRE (manifest values identical between `99c9099d8`,
2026-10-20, and the frozen manifest at `bd4a5603c`, which added label fields only: Fable prereg audit §0 item 2;
function identity `cbae6f239` to `86a0185da`). -->

**Two implementations.** The analysis and an independent twin, written from the registration alone and sharing no
code with it, compute the same tables. They agree when every word, count, degree of freedom, refusal, label and
exit code matches exactly and every number matches within 1% of its cell's half-width (energies within 1% of
h + B; durations within 1 ms).

### I.4 Extension models (Section 7.4)

Both extension models, Qwen3.8-27B (8-bit) and NVIDIA Nemotron 3.5 Super 120B-A12B, were dropped.
Nemotron had no loadable compatible build; Qwen3.8-27B was dropped under the registered rule that extension
sessions are dropped first (extension registration at `386e1bbc7:docs/registrations/bytes_extension_models_2026-10-27.md`; RUN_STATE item 151 (Qwen3.8-27B); BY-EXT-1 status at `05cf212fe:RUN_STATE.md` (Nemotron)).
<!-- FACT H16: RL-5 item 5; paper-audit §4.2/F-18; RUN_STATE item 151 (Qwen drop). -->

### I.5 Results in full (Section 7.5)

**How the results are read.** An H1 word names the one hypothesis whose committed envelope overlaps a held-out model's measured interval, or is `unresolved` (two or more) or `neither` (none); no error rate attaches to a word. H2 is an association across models, and no word depends on it. On a dense held-out model `unresolved` is the expected word. Llama-3.3-70B is marked † (Section 8.3), and the words are also counted without it. Appendix I.5 gives this reading in full, the collection, Table 8, the committed lines and the fit ranges.

**How the results are read.** Two tests follow, and they answer different questions.

- **H1 is a prediction test, one held-out model at a time.** Each held-out model's measured energy per
  pass, e, is set against the predictions of three lines fitted to the three fit-set models and committed
  before any held-out energy from the registered sessions was unblinded. A hypothesis is *consistent* for a model when its envelope
  overlaps the model's measured interval; the word names the one consistent hypothesis, or is
  `unresolved` (two or more) or `neither` (none). Overlap means that a line fixed in advance predicts the
  model within the registered uncertainty. It is not a goodness-of-fit test, and no line is refitted to a
  held-out model. The registered error control bounds only false exclusions of a line that is exact at the
  models' predictor values; a consistent line, a word and an answer carry no error rate of their own
  (Table 15).
- **H2 is an association across models.** It fits mean decode power against effective bandwidth at stage 2,
  over every model with a point, the fit set included. Its coefficients are fitted associations, across this
  roster on this machine, of mean decode power with format-derived bytes per second and, in the
  resident-extended fit, with resident bytes per second; none is a measured energy per byte or a causal
  effect. H2 makes no held-out prediction and no H1 word depends on it, so a word and a coefficient can point
  different ways without contradiction.

The registered design places the rival predictions farther apart on the three mixture-of-experts models. The observed overlaps and directional misses determine which words and answers the frozen rules issue. Dense held-out models test linearity over the
format-derived bytes range; their small rival splits do not identify the hypothesis. On a dense model `unresolved` is therefore the expected word, and a dense `neither`
says that none of the three lines, which nearly coincide there, extends to that model within the registered
uncertainty. Llama-3.3-70B, which sets the top of the bytes range, is marked † (deviation BY-BLIND-1;
Section 8.3), and the words are also counted without it.
<!-- The paragraph's first two sentences are review sol-review-pr1005r2-1204 R2's replacement, verbatim (lead, round
5 on PR #1005, 2026-12-04 14:30). They replace "The mixture-of-experts models decide the test." and the design
calculation and caveat sentences after it; the registered dense-model sentence follows unchanged. -->

**Collection.** {{FILL: P1-BY-SESSIONS | per sub-pack and pass: counting or not with cause; per model: pass status (two passes, one pass, no pass) and kept units per stratum and boundary}}

**Per-model quantities.** {{FILL: P1-BY-TABLE | Table 8, per model and boundary (rails, DC input, rest), primary selection, gross basis: each pass's m with interval, the pass mean and difference, e with interval, τ, P̄ with half-width, BW, b, R, the drift scale, the rail and meter attribution floors, the battery term's stratified mean and largest value and count of nonzero runs, the largest v; with the flagged-inclusive and idle-subtracted lines and, where applicable, the without-assisted line}}

*Table 8. BYTES per-model quantities, by boundary. A model's **pass mean** line is its point: there m is E,
the mean of the passes' m; its half-width is the mean of the passes' h + B, h not being pooled; and "pass 2
minus pass 1" is the difference of the passes' m. Each **pass** line is one session's cell. Selection
**primary** is the registered line; **flagged-inclusive** restores every unit a catalogue code excluded whose
runs have a valid energy record, and decides nothing. Basis **gross** is primary; **idle-subtracted**
subtracts each run's own idle power over its decode and is a labelled secondary basis. A cell holding a
decode-assisted run is printed again **without assisted members**, as description; below 5 units that line
prints its counts and "below the registered minimum of 5 units". Every pass-2 primary line is also printed
with the full member hull, labelled "member-hull OS window (pass-1 registered window)", and, where the
OS thermal level removed a pass-1 science member, the pass-1 line with the pass-2 window is printed beside
the pass-1 primary, labelled "request-end OS-window sensitivity (post hoc; not a registered result)";
neither decides anything (registration §21 item 3). Status is computed, unavailable
(with its reason) or, for a pass whose withheld file was missing, `missing` with its withheld row count; pass
status is two passes, one pass (the registered one-pass fallback) or no pass. Units and printed precision
(registration §14): m, its interval, h, B, pass differences, attribution floors, the battery term's mean and
largest value and the largest v in J to 3 decimals; e and its interval in J per decode forward pass to 6
decimals (512 decode forward passes, one of which yields no returned token); τ in s per decode forward pass
to 6 decimals; P̄ and its half-width in W to 4 decimals; BW in GB/s and b and R in GB to 3 decimals; the
drift scale to 6 decimals; unit and run counts exact. The meter floor and the battery columns apply at DC
input and rest. Dense held-out models test linearity over the format-derived bytes range; their small rival
splits do not identify the hypothesis.
† Per-request decode durations of this model's pass-1 session were read and published before the stage-1
commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the registered
families.*
<!-- Table 8 (RL-201 §3.4): Llama-3.3-70B† in every row that names it; the caption's last sentence is
RL-201 §3.4's, verbatim. Rendering from PR #994: replace the marker with the renderer's header row and rows
and drop its "## Table 8" heading, caption and note lines, which this caption replaces. The renderer names
models by roster id (Qwen3-14B-4bit and so on); print Table 7's names or state the mapping once. The two
§21 thermal lines are not produced by the PR #994 renderer (labels: scripts/bytes_thermal_lines.py at
f6304fcba, the analysis pin; not on main); print them from their released record. Venue pass: the main text may keep the primary, gross pass-mean and pass
lines and move the other lines to a supplementary table that keeps these columns and this caption. -->

**The committed lines.** {{FILL: P1-BY-LINES | the predictions file's SHA-256 and commit, the commitment date relative to the stage-2 release, and for each boundary the three fit lines (intercept, slope) with their corner-line ranges; and, if a second commitment exists, both, labelled}}
The lines are those of the primary selection on the gross basis, fitted to the fit set's pass means of
Table 8. Each intercept a is in J per decode forward pass; each slope s is in J/GB for b and R and in J/s for
τ; both print to 6 decimals, and a corner-line range is the least and the greatest a, or s, over the eight
corner lines that give the envelopes.

**H1 words.** Table 9 gives, for each held-out model and boundary, the word, the three envelopes, the
measured interval and the three log ratios. Figure 6 draws the measured intervals against the three
envelopes at the rails; Supplementary Figure S1 draws the rest and
Supplementary Figure S2 the log ratios.

**Fit range.** {{FILL: P1-BY-FITRANGE | for each held-out model, line (b, R, τ) and boundary: in range, or outside with the model's value divided by the nearest end of the three fit-set models' range, at full precision from the stage-2 point records; unavailable, with the record's reason, for a model without a point or a boundary without three computed fit-set points}}
A prediction outside that range extrapolates its line beyond the three models it was fitted to.
<!-- Reviewer-fix P1 ("in/out of fit range per model"; simulated systems review concern 2, statistics concern
1). Source fields: docs/paper/paper1/build_fill_index.py, case P1-BY-FITRANGE (review of PR #1005, finding 8);
the figures print the same label. No value in this draft. PR #994's renderer has no slot for it yet. -->

**What the answer says.** The answer is read at each boundary from six of its 21 H1 checks, the bytes and
resident checks of the three MoE models, and adds nothing to the family. For each MoE model the record
prints two misses: whether the resident-size envelope lies wholly above the measured interval (the
resident-size line overpredicts) and whether the bytes envelope lies wholly below it (the bytes line
underpredicts). `active` records the first on all three models, `resident` the second on all three, and
`mixed` that neither holds on all three. `active` does not by itself show that the bytes line succeeded, nor
`resident` that the resident line did; beside either, the paper prints for each MoE model which of the bytes
and time envelopes overlapped the measured interval and the sign of each miss. The registered rule checks the
resident pattern first, so it prints `active` whether or not the bytes line also misses.
**[BRANCH 6.5.AWb — at ⟨boundary⟩ the answer is `active` and the record shows `bytes_below` on all three MoE
models; one copy per such boundary]** ⟨Boundary⟩. At this boundary the bytes line also underpredicts all three MoE models: each measured interval lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither line predicts these models within the registered uncertainty. **[END BRANCH 6.5.AWb]** Whether a given line's
envelope overlaps a given MoE model is in that model's consistency columns in Table 9; its H1 word names a line
only when that line's envelope alone overlaps.
<!-- Registered meaning: registration §8 (active, then resident, otherwise mixed) and
8a5496581:joulewise/bytes_analysis.py active_or_resident() (same blob as f6304fcba; resident_above =
resident inconsistent with prediction_lower > measured_upper; bytes_below = bytes inconsistent with
prediction_upper < measured_lower; `active` tested first). The precedence sentence is A1's last ruled sentence
(RL-243, RL-239 amendment, 3c04907f3), repeated here as a statement of the rule. Branch 6.5.AWb is RL-243's
conditional sentence, printed "here, in 'What the answer says'" only when the record shows it: keep one copy for
each boundary whose answer is `active` and whose record's `misses` rows have `bytes_below` true for all three
MoE models (resident_above is then true on all three, since the answer is `active`); delete it otherwise. Because
this paragraph covers all three boundaries, each copy starts with the boundary's name as a label ("Rails.", "DC
input." or "Rest.") and then prints the ruled sentence unchanged (review sol-review-pr1005r2-1204 R6; lead, round
5). The PR #994 renderer prints both misses per model and, under RL-239
item 4, the fill P1-BY-AR-MISSES. -->

**H2.** {{FILL: P1-BY-H2-TABLE | Table 10, per boundary and basis: each fit's n, p, df, status and k; ε (simple), ε and ρ (resident-extended), tier ε and ρ, with HC3 primary intervals and OLS errors; tier deviations of each non-tier model with both parts of their intervals; the rest fit with λ, ε_rest, VIF and r; leave-one-out predictions as description; at DC input and rest the label-offset alternative interval and dβ/dδ in J/GB per ms}}

*Table 10. H2 fits of mean decode power on effective bandwidth over models, by boundary, basis and
selection. The primary analysis uses every model with a point. Whenever a model has no point or used the
one-pass fallback, a labelled two-pass sensitivity line repeats the fits over the models with two computed
passes; it is description and adds nothing to the family, and when no model used the fallback it repeats
the primary fits. Fits: **simple**, P̄ = P₀ + ε·BW; **resident-extended**, P̄ = P₀ + ε·BW + ρ·R/τ, whose ε is
primary; **tier**, the resident-extended fit over the six Qwen3 4-bit models; and, at the rest,
P̄\_rest = c + ε_rest·BW + λ·P̄\_rails. Each fit prints n models, p coefficients, df = n − p and its status.
The primary line prints k, the number of primary intervals it emitted for that selection, basis and
boundary, which is the Bonferroni divisor of its critical value t at 1 − 0.05/(2k) (Table 15). The two-pass
line does not count its own intervals: it reuses the matching primary line's k as its divisor, and both
numbers are printed. Each coefficient, the intercepts P₀ and c included, prints its estimate, its HC3
interval, which is primary for every coefficient but the intercepts, its OLS interval at the same critical
value as a labelled alternative, and its HC3 and OLS standard errors; P₀ and c are not counted in k. At DC
input and rest each coefficient also prints, when available, the label-offset alternative interval (the
HC3 interval widened on each side by the coefficient's offset term), the zero-or-sign decision (positive,
negative or contains zero) under the HC3 and the label-offset interval, and dβ/dδ, its signed sensitivity
to a meter label offset. Where the record's meter response bounds are missing, the alternative interval
and its decision are unavailable and the record's flag is printed in their place ("missing response
bounds; alternative unavailable", or "response bounds unavailable:" with its reason); where the
sensitivity cannot be computed, its flag is printed instead of dβ/dδ. The resident-extended fit reads
"resident adds nothing" when ρ's interval contains zero or ρ ≤ 0, under the HC3 interval and, at DC input
and rest, under the alternative where it is available. The rest fit prints its variance inflation factor
and r, the correlation of BW and P̄\_rails; no conclusion is drawn from λ or c, which are not identified.
**Tier deviations** are not coefficients: below the tier fit, each other model prints its signed deviation
from the tier line (measured minus fitted), and an interval whose half-width is the tier fit's critical
value times the square root of the fit's residual mean square plus the HC3 variance of the fitted mean at
that model, added linearly to the model's own half-width of P̄; both parts are printed. The leave-one-out
predictions of the simple fit follow, as description. A refused fit has no interval and prints its issued
reason: `n - p < 2` (fewer than two residual degrees of freedom), `singular H2 design` (a regressor takes
one value over the fitted models, or the regressors are collinear to within rounding) or `HC3 undefined at
unit leverage` (a model has leverage one, so the fit passes through it whatever its power), or another
error the analysis returned for that fit; a refused tier fit refuses its deviations, each with the reason
`tier fit refused`. Units and printed precision (registration §14): ε, ρ and ε_rest in J/GB, λ
dimensionless, P₀, c, deviations, predictions and observed powers in W, dβ/dδ in J/GB per ms (W per ms for
P₀ and c, per ms for λ); coefficients, intervals and errors with the half-width to 2 significant figures and
the estimate, endpoints and errors to the same decimal place; VIF to 2 significant figures; r to 9 decimals.
Intervals are statistical and, at DC input and rest, conditional on the mapped meter energies. Disclosure
(registration §9): δ has not been measured (block-6 M13); its structural bound is one sample period plus
the poll round trip, 22 to 25 ms on the recorded 50 SPS streams; and the sensitivity
dβ_j/dδ = Σ_i A_ji × (P_before-start,i − P_before-end,i) / T_i is printed in J/GB per ms, so a later
measurement of δ applies without a new rule.
† Per-request decode durations of this model's pass-1 session were read and published before the stage-1
commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the registered
families.*
<!-- Table 10 (RL-201 §3.4): Llama-3.3-70B† in every row that names it, tier-deviation and leave-one-out
rows included; the caption's last sentence is RL-201 §3.4's, verbatim. Rendering from PR #994: replace the
marker with the renderer's header row and rows and drop its "## Table 10" heading, caption and note lines,
which this caption replaces. Registration §10 prints P₀ and c (not counted in the family); the PR #994
renderer emits neither, so the fill lane adds their rows (W, with the intercepts' offset sensitivities in W
per ms) and the OLS interval beside every coefficient before this table is printed. Sources, frozen h2()
and ols() at 8a5496581 (same blob as f6304fcba): ols_intervals at the fit's critical value; offset_intervals
= intervals ± coefficient_C; systematics_flag and sensitivity_flag strings; deviation() for the tier rows;
evaluate() runs the two-pass line "if missing or any one-pass" with family_size = the primary k and labels
its rows sensitivity_intervals; _inverse() raises "singular H2 design" for a collinear design (review of PR
#1005, finding 7; lead, round 3). Refusal reasons are the issued strings. -->

**How H2 is read.** H2 is an association across models, not a prediction. It is fitted at stage 2 to every
model with a point, the fit set included, and no H1 word depends on it. ε is a fitted slope per
format-derived GB on this roster: the change in mean decode power per GB/s of effective bandwidth, in J/GB,
across these checkpoints, not a measured energy per byte of memory traffic. In the resident-extended fit,
which gives the primary ε, resident bytes per second enter as a second regressor with coefficient ρ, and ρ's
interval is printed with its sign. A coefficient is a fitted association across this roster on this
machine at one boundary, not a causal effect: the models differ in more than their bandwidths and
resident sizes. Every zero or sign statement at DC input and rest is made under both the registered
interval and the label-offset alternative (Table 10's two decision columns); where the two "resident adds nothing" flags differ, branch 6.5.H3 prints both and chooses neither. "Resident adds nothing" has two clauses, ρ's interval contains zero or
ρ ≤ 0, the second including an interval wholly below zero. It records that the registered criterion for a
positive ρ was not met. It is not a test that ρ is zero: an interval that contains zero can also contain a
sizeable positive ρ, and no margin of equivalence was registered. No mechanism is read from ρ's sign. Each
primary line's k is the number of primary intervals actually emitted, the two-pass line reuses it, and a
refused fit prints its issued reason (Table 10). A tier deviation is positive when a model draws more power than the six-model Qwen3 4-bit line
predicts at its bandwidth and resident rate. Figure 7 draws the simple fit, not the resident-extended one.
<!-- Reviewer-fix P2 (simulated statistics review concern 3, systems concern 3, measurement concern 5): ε as a
fitted slope per format-derived GB on this roster; the two clauses of the registered flag; no equivalence
claim; realized k; refusal reasons. Flag clauses: registration §9 and 8a5496581:joulewise/bytes_analysis.py
h2(). Branches 6.5.H1 and 6.5.H2 were reworded in round 3 (lead, 2026-12-04 10:10 PST; review of PR #1005,
finding 6); see the comment after them. -->

**[BRANCH 6.5.H1 — "resident adds nothing" on a boundary]** On the {{FILL: P1-BY-H2-BOUNDARY | boundary or boundaries}}
boundary, the record reads "resident adds nothing": ρ = {{FILL: P1-BY-H2-RHO | ρ with interval}}, and the
registered criterion for a positive ρ, an interval wholly above zero, was not met (the flag is set when ρ's
interval contains zero or ρ ≤ 0). This does not show that ρ is zero; the interval gives the values of ρ that
remain compatible with the fit, which can include sizeable positive ones. {{FILL: P1-BY-H2-RHO-ALT | at DC input and rest only: ρ's label-offset interval and the flag under it, or the record's flag where the alternative is unavailable; nothing at the rails}} **[END BRANCH 6.5.H1]**

**[BRANCH 6.5.H2 — ρ positive and its interval excludes zero]** On the {{FILL: P1-BY-H2-BOUNDARY | boundary}} boundary,
ρ = {{FILL: P1-BY-H2-RHO | ρ with interval}}: the interval lies wholly above zero, so the registered
criterion for a positive ρ was met and "resident adds nothing" is not set. Across this roster, mean decode
power rose with resident bytes per second at a given bandwidth; this is a fitted association across models
that differ in more than these two rates, not an effect of residence. {{FILL: P1-BY-H2-RHO-ALT | at DC input and rest only: ρ's label-offset interval and the flag under it, or the record's flag where the alternative is unavailable; nothing at the rails}} **[END BRANCH 6.5.H2]**
<!-- Branches 6.5.H1 and 6.5.H2 reworded after the stage-2 release (lead, round 3, 2026-12-04 10:10 PST;
review of PR #1005, finding 6): "add nothing measurable" and "add to decode power" are dropped; the signed ρ
interval and the registered positive-slope criterion print beside the issued flag, with the label-offset
decision or its unavailability (frozen h2(): resident_adds_nothing, resident_adds_nothing_offset, the rho
row's offset_intervals, offset_decision or systematics_flag). The issued flag and its predicate are
unchanged. Where the two decisions differ at DC input or rest, branch 6.5.H3 also applies. Recorded in
docs/bytes/DEVIATION-LOG.md. -->

**[BRANCH 6.5.H3 — the two intervals disagree at DC input or rest]** Under the registered interval the statement
is {{FILL: P1-BY-H2-REG | decision under the registered interval}}; under the label-offset alternative it is
{{FILL: P1-BY-H2-ALT | decision under the alternative}}. The meter's label offset has not been measured, so we
report both and choose neither. **[END BRANCH 6.5.H3]**

**[BRANCH 6.5.H4 — a fit refused]** The {{FILL: P1-BY-H2-REFUSED | fit and boundary}} fit was refused
(⟨issued reason: fewer than two residual degrees of freedom, or the analysis error returned for the fit⟩).
It has no primary interval, and a refused tier fit refuses its deviations. **[END BRANCH 6.5.H4]**
<!-- RL-237 item 3; 8a5496581:joulewise/bytes_analysis.py:250–266,300–306. The original H4 edit
predated the released outputs' delivery to the Air at 01:07–01:08 PST (RUN_STATE item 714). -->

**One pass.** **[BRANCH 6.5.P1 — the one-pass fallback applied to any model]** {{FILL: P1-BY-ONEPASS | models labelled one pass and why}} carry the label *one pass*; H2 is also printed over the
models with two passes as a labelled sensitivity line ({{FILL: P1-BY-H2-TWOPASS | that line}}). That line is
description: its critical values reuse the primary line's divisor k rather than a count of its own
intervals, and it decides nothing. **[END BRANCH 6.5.P1]****[BRANCH 6.5.P1b — one pass, and no two-pass subset at any such boundary]** {{FILL: P1-BY-ONEPASS | models labelled one pass and why}} carry the label *one pass*. At each boundary where that label applies, no model has two computed passes, so the two-pass subset is empty and H2 has no sensitivity line there (Table 10). **[END BRANCH 6.5.P1b]**

<!-- Lead cold-pass rulings for PR #1056 (2026-12-10), finding 1; installed 2026-12-11 with Study 2 results masked. -->


**Commitment record.** {{FILL: P1-BY-COMMIT | the stage-2 record's commitment SHA-256, committed and evaluating module digests, any module-changed or not-rebuilt flags with field names; and, if a post-agreement fix produced a second commitment, both results with every differing word reported}}
The analysis script and the twin, but not the estimator, were changed after the commitment and before any
held-out row was read (deviation BY-LABEL-1); the estimator's digest is the committed one.

**Agreement of the two implementations.** {{FILL: P1-BY-TWIN | per stage: counts of printed fields compared and of differences under and above the bar; attribution and ruling of any difference above the bar}}
The first stage-2 comparison stopped: 4 of 268,086 fields were above the bar, all of them the meter
attribution floor of one held-out model's first pass on its flagged-inclusive lines, at DC input and at rest.
The stop was attributed from the registration's text and the programs, from field names and counts alone,
before anyone had read a held-out value of the registered sessions (deviation BY-AGREE-2). The analysis and the twin agreed on that
floor. The comparison program was also comparing it with the twin's floor for the primary line, which is a
different quantity. That second comparison was removed for flagged-inclusive lines, for the meter floor and
for the rails floor, which shared it and had not differed. Neither implementation, no output and no
commitment changed, and only the comparison was run again. The counts above are from the corrected program
(`⟨sha⟩…`).
<!-- RL-235 §4.2, verbatim, printed after the P1-BY-TWIN counts; deviation BY-AGREE-2 (bytes_deviation_log.md,
2026-12-03). The per-stage counts in the slot are the corrected comparison program's (RL-235 §4.2); the counts
under the program pinned at the hold stay in the release record (RL-235 §3.5). ⟨sha⟩ is that corrected
program's SHA-256 as the release record prints it, abbreviated as elsewhere. From the renderer's P1-BY-TWIN
slot (PR #994) print the counts only: its `deviation` string paraphrases this ruling and names the model,
which the ruled paper text does not. -->

### I.6 The exploratory analyses of Part 2 (Section 7.5)

*Sensitivity of H2 to single models and sessions.* Table [P1-H2-SENS] shows how far ε and ρ move when one model
or one sub-pack session is left out. It also gives the model with the largest leverage, the correlation of the
two regressors, and what the same predictors give when fitted directly in energy per decode forward pass,
without the registered fit's 1/τ² weighting. Each refit prints its residual degrees of freedom, and a refit
that refuses is shown refused.

*Table [P1-H2-SENS]. Placeholder; exploratory (post hoc, reviewer response). For each boundary, on the primary
selection and gross basis: the simple and resident-extended H2 fits refitted with each model left out in turn,
and with each sub-pack's session left out in turn (a model in that session keeps its other pass where it has
one); each refit's n, df, coefficients and HC3 interval at the original family size k, or its refusal reason;
the least and greatest ε and ρ over each set of refits, with the counts computed and refused; the correlation
of BW and R/τ, and the largest leverage with its model; and a descriptive unweighted least-squares fit of
e = P₀τ + ε·b + ρ·R through the origin in J per decode forward pass, which weights the models differently
from the registered fit. To be computed by the lead from the released stage-2 analysis output with
`scripts/p1_explore.py h2-sens` (PR #1001); no value is printed in this draft. Llama-3.3-70B is marked † in
every row that names it. † Per-request decode durations of this model's pass-1 session were read and published
before the stage-1 commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the
registered families.*

*One model at two weight formats.* Qwen3-8B at 4 bits is a fit-set model, and at 8 bits a held-out model of
the same architecture with about twice its bytes per token (Section 7.2). Table [P1-QUANT-PAIR] sets the two
side by side at the rails and the DC input: energy and time per decode forward pass, by measurement pass, and
the format-derived weight bytes each must store. The two ran in different sub-pack sessions, so the comparison
is descriptive across sessions, not a paired contrast. The two formats also run different arithmetic kernels, and one model is in the fit set while the other is held out, so the pair does not isolate the effect of bytes read and is not evidence for or against any registered line. No difference or ratio of the two is tested. No output quality was measured for either format, so the table supports no statement about efficiency at equal quality.
<!-- RL-243 (3c04907f3), (d) X4: the two sentences after "…not a paired contrast." are added, and the last
sentence replaces "No output-quality comparison of the pair was made, so the table says nothing about what the
smaller format costs in quality.", verbatim. -->

*Table [P1-QUANT-PAIR]. Placeholder; exploratory (post hoc, reviewer response), descriptive. For Qwen3-8B at 4
and 8 bits, at the rails and the DC input, on the gross and idle-subtracted bases: the format-derived weight
bytes (GB); for each measurement pass, its status and pass status, the decode energy (J) with h and B, the
decode time (s), and both per decode forward pass (512 decode forward passes, one of which yields no returned
token); and each model's combined point and interval in J per decode forward pass. To be computed by the lead
from the released stage-2 analysis output with `scripts/p1_explore.py quant-pair` (PR #1001); no value is
printed in this draft.*

*One divisor across the pack.* Table [P1-PACKWIDE] repeats, on the primary selection and gross basis at the
three boundaries, every H1 check and every primary H2 interval with one divisor: the sum of the family sizes
the record prints (92 at full roster: 3 × 21 H1 checks, and 9, 9 and 11 H2 intervals). It uses the frozen
analysis's own functions on the released inputs and changes nothing else (Section 7.3 and Table 15 give the
registered divisors). It gives each held-out model's word, each boundary's answer and each primary H2
interval at both divisors. No registered word, answer or interval is replaced by it.

*Table [P1-PACKWIDE]. Placeholder; exploratory (post hoc, reviewer response). On the primary selection and gross
basis, at the rails, the DC input and the rest: each held-out model's H1 word, each boundary's
active-or-resident answer and each primary H2 interval, at the registered divisor and at the pack-wide divisor.
The tool first reproduces every registered word, answer and primary interval exactly at the registered
divisors; if it cannot, this table is replaced by one sentence saying so. To be computed once by the lead from
the released stage-2 analysis output with `scripts/p1_explore.py x5-packwide` (PR #1012), the route of the
other exploratory tables; no value is printed in this draft. Llama-3.3-70B is marked † in every row that
names it. † Per-request decode durations of this model's pass-1 session were read and published before the
stage-1 commitment (deviation BY-BLIND-1; Section 8.3). No energy of that session was read. The model stays in the registered
families.*
<!-- RL-243, RL-237 amendment, item 4 (3c04907f3): the pack-wide divisor, X5. The tool is built in PR #1012
(explore/2026-12-04-p1-packwide, head 081d5df59 when this was written; its refusal sentence is
PACKWIDE_REFUSAL in scripts/p1_explore.py). Table 15's caption and the multiplicity paragraph of Section 7.3
(RL-237 amendment, PR #1011) point here. -->
<!-- Reviewer-fix P2 (exploratory LOO-model, LOO-subpack and leverage table; X3) and P4 (8B 4-bit vs 8-bit;
X4); simulated systems review concerns 3 and 5, measurement concern 5, statistics concern 3. Contents follow
scripts/p1_explore.py at PR #1001 head 12ea4b11d (h2_sens: power_fits, predictor_diagnostics, energy_fit,
leave_one_model_out, leave_one_subpack_out and their ranges; quant_pair: PAIR, PAIR_BOUNDARIES, BASES). Sub-pack
sessions: Section 7.2 (8B with 30B-A3B; 32B with 8B-8-bit). The lead labels these tables at the venue pass. -->

## Appendix J. The automation record in full

This appendix holds, byte for byte and in their original order, the parts of Section 8 that the condensation moved out of the main text (Appendix E.0): the section's opening paragraph, Sections 8.1, 8.2 and 8.4 under their own headings, the whole of Section 8.3, and the rows of Table 11 that Section 8 does not show.

Two documented cases show where the controls of this section reached and where they did not. In a later study
on the same laptop, a session refused before measuring and its record still read GO, because no program derived the
verdict from what was captured; its courier therefore sent normally, and a separate hold of the supervisory
watchdog, on a key it could not parse, delayed the loss's discovery for 2.5 days. Before the BYTES commitment, raw session
records of one held-out model's pass-1 session were read twice, by a route that the closure of the analysis exports
did not cover: on 27 October 2026 an operations agent diagnosing a thermal hazard read the timing of the thermal
level relative to request ends, which motivated a registered thermal window for pass 2; on 28 October a structural
check read each science request's decode duration and published it. No energy or power of that session was read, the estimator and
manifest behind the committed lines were fixed before both reads, and the exposure is a disclosed deviation
(BY-BLIND-1). Section 8.3 gives both cases in full. The rest of the section says how the work was done (8.1),
which controls were mechanical (8.2), what else failed (8.3) and who decided what (8.4); the arming and authority
chronology is in Appendix E (Table E5).
<!-- FACT S8-LEAD: the two cases are FACT S9-06 (RUN_STATE item 249) and P1-AUTO-BLINDCHECK (RL-44, RLD:1768-1790;
BY-BLIND-1), both restated from Section 8.3. Item 249 keeps the two causes apart: the stale GO, with which "the
courier sent normally, so nothing flagged the loss", and the watchdog's HOLD_UNSAFE on an unparsable plist key, which
is "Why it sat 2.5 days" (review of PR #999 round 3, finding 6). The two reads are kept apart as RL-44 keeps them (RLD:1768-1771, M1 on
27 October, M2 on 28 October "required by the pass-2 thermal ruling"); estimator and manifest: RLD:1776-1778. Placement and the move of the arming chronology:
docs/run_reports/2026-12-04-paper1-release-timeline.md, round 2 (T2). -->

### 8.1 How the work was done

This study was designed, implemented, collected, reviewed and drafted by AI agents working under one human
researcher. The researcher set the research direction, the methodological requirements (raw evidence kept for
every run, gross energy as the headline basis, a named measurement boundary on every number, no claim that cannot
be audited) and the process policy. The researcher was the escalation point for changes to what is measured or
claimed (registered constants, the deciding contrast, the model, the exclusion rules, results the design does
not cover and science-design forks), and from 10 November 2026 delegated research-design and paper-bound rulings
to a research-lead session, itself run by an AI model (below). Coordination was a **lead** role held by interactive agent sessions, one after another and for a time two at
once (a project lead and a primary-block lead). The lead decomposed the work, assigned it,
adjudicated design questions, chose the review gate each change passed before merge and kept the project's
record. **Worker** sessions, drawn from two model families from different vendors ({{FILL: P1-AUTO-MODELS | the model families and versions used for the lead, research-lead, supervisory, implementation, review and judgment roles over the study period}}), implemented code against written specifications, reviewed each other's work, wrote
tests and drafted text. Under the gate policy of 27 October 2026, registration text that changes what is
computed, excluded or counted is checked by one executing refuter session; where a registration required a judge, cold judge sessions with no part in the work
ruled before it bound. From 10 November 2026 a single **research-lead** session's decision log has been the one
binding record for research-design and paper-bound rulings. A ruling by any other session is a proposal until
that log enters it. This section was written by a seat that log assigned, and bounded on 4 December 2026 by a
seat the lead assigned (Section 1.2): its observations are dated, it makes no comparison that would need a census
(Section 8.3), and Section 8.4 states which decisions were the researcher's.
<!-- FACT H17: R2P P4. Roles and gates: b5a3b1154:docs/process/gate_policy.md:3-6 (Ed's policy, 2026-10-27), b5a3b1154:docs/process/gate_policy.md:37-39
(one executing refuter; a judge only where a registration requires one, or where the refuter's executed result
contradicts the lead on a counting or exclusion rule), b5a3b1154:docs/process/gate_policy.md:49-60 (amendment: the lead picks the
gate for each change; a refuter only when the text changes what is computed, excluded or counted). Two leads at once: RUN_STATE item 102 (Ed to "the second laptop session joulewise-28"),
item 108 ("joulewise-28, as block-5 lead"), item 165 ("block-5 lead, M4 Air analysis box"). Cold judges: item 42
(replication registration, "cold gate by two blind judges"), item 69 (BYTES pass 1, "registration cold gate ...
blind, executing"), item 85 (BYTES pass 2, registration section 21). Research lead: item 257 (2026-11-10 20:10
PST: the research lead's decision log is "the single binding record for research-design and paper-bound
rulings"; any other ruling "is a proposal until the research lead enters it in that log"), item 252 (Ed,
2026-11-10: "def fable 5.2 should be the final say for anything paper bound"), item 256b (Ed approved E1-E6 as
the research lead recommended); RL-24 seat 9 assigns this section. Escalation list: b5a3b1154:docs/process/gate_policy.md:54-57
(science-design forks; changes to what a registration computes, excludes or counts) and RUN_STATE item 181
("Escalate to Ed ... only for": registered constants, the deciding contrast, the model, the exclusion rules; a
result the design does not cover); delegation: item 257 ("have fable lead all research design work"), item
256b ("If Fable recommends them, go ahead"). -->

On the **measurement laptop**, a **headless supervisory agent** did the desk work between sessions. A launchd
watchdog evaluates a short tick every 300 s and, when a launch is safe, starts a fresh headless session. A working
activation reads the project's state file, takes the next permitted step, writes a record and exits; a short
launch that finds nothing to do can exit without a record. An agent
census on that laptop refuses an arm while any agent process is alive. What it does to a session already running
differed between collections. In the primary block an agent sighting during the chain stopped it. In the
replication and BYTES the chain paused, resumed after 600 s with no agent, and stopped once 7,200 s in total had
been spent paused. Interactive agent sessions also ran on the measurement laptop at times, and the census caught them
(Section 8.3). On the analysis laptop, agents ran blind dry runs over real custody under the user account that
holds custody, so custody was kept by rule rather than by the file system. Development and review also ran
locally; cloud machines were used for development, review, synthetic tests and continuous integration. This is a
separation of permitted activities and reading rules, not complete separation of agents from data by machine.
<!-- FACT S9-01: docs/process/MAGISTRATE_WATCHDOG.md:3 (`com.joulewise.magistrate`, "a short Python tick at load
and every 300 seconds"; "A safe tick forks a new session"). Activation pattern: RUN_STATE items 41-76 (working
activations "Magistrate activation <id> (Opus 5.5, headless, ...)" with a RECORD.md); docs/orchestration.md:141-142
("A headless relaunch that finds nothing to do writes no record"); items 51, 52 and 59 ("No record file (short
launch)"). The pause limit is cumulative: agent_pause.py:55-88. Census stops the chain in the
primary block: joulewise/b5/driver.py:1272-1276 at the primary claim head c27485347 ("POSITIVE ... the chain
stops"); no pause class at that commit. Pause in the replication and BYTES: joulewise/b6/agent_pause.py:12-13
(`PAUSE_RESUME_S = 600`, `PAUSE_LIMIT_S = 7200`; "ten clean minutes to resume, two paused hours total") and
joulewise/b5/driver.py:2599 (`PausingCensus`) at BYTES pass-2 code 2649fad54; agent_pause.py is identical in
length and constants at the replication pin f31aca19f and BYTES pass-1 pin 6731d5249; introduced at 495569dfc
(2026-10-14, "Block 6 driver: pause on agent sighting"). Arm census: driver.py:2194 at 2649fad54 ("Agent census:
the driver's first probe"). Analysis laptop: RUN_STATE item 108; registration_block5.md:4853 ("kept by rule, not
by the file system"); RL-5 item 3. -->

The code for the two looks of Section 10 was built and reviewed by agents. ⟨STAGED-A02: "Models that built or reviewed this code ran in an operating-system sandbox that denied the directories holding measurement data, and the one reviewer that had to check measurement-side files was given copies of the operational files alone. The sandbox was a list of denied paths and its completeness was not audited." prints only after the lead verifies the A02 launch note (RL-244 §C and §E)⟩
<!-- RL-244 §E sentence 5, verbatim (RLD:30160), placed "with the AI-use declaration in section 8" (RLD:30162):
Section 8.1 is this paper's account of how agents did the work, and the Declaration of AI use points to it. The
first sentence is this seat's and names the code (drafted; OUTLOOK-INCLUSION-SHELLS.md §4). The sandbox and the
copy-in: RL-244 §C (RLD:30093-30112). Sentence 5 is staged as a visible pending marker (lead's decision of
2026-12-04 13:35), because it states a copy-in and a sandboxed launch in the past tense, and the A02 packet on main
prescribes them but cannot show that they happened. When the lead has verified from the A02 launch note that the
reviewing seat ran as RL-244 §C describes, the lead replaces the whole marker with the quoted sentences and nothing
else; otherwise the marker is removed and the sentence goes to the research lead. scripts/paper1_consistency.py
reports the marker as pending-marker. -->

![Figure 5. The research pipeline (schematic).](figures/fig_p1_pipeline.svg)

*Figure 5. Schematic of the permitted activities. Agents develop and review code in the cloud and locally,
run on the measurement laptop between sessions, and run blind processing on the analysis laptop under custody
rules. No agent process may remain alive during collection. Primary-block L9 outputs are produced in the blind
dry run and verified at release (Section 5.6); printing additionally requires the independent comparison and
separate checks of uncovered quantities (Section 5.7). The analysis-host column shows the primary block. In the replication block the recomputation's functions print the numbers and a second side is compared with them (Section 5.7).*

**What armed each collection.** A headless supervisory agent activation armed each primary-block session; the
scheduled loop program armed the replication's and BYTES's sessions, each after its pre-checks and a veto period
for the researcher. Standing authority over when to collect passed to the supervisory agent on 6 November 2026,
after all three collections had closed. Appendix E (Table E5) gives the chronology.
<!-- Summary of Appendix E, Table E5; its sources are FACT S9-02 there (moved with the table, 2026-12-04). -->

### 8.2 Integrity controls

An agent can change a result in ways a human might not notice: by editing an analysis after seeing its output, by
choosing which runs to keep, or by perturbing the machine it measures. The controls below were designed against
these failure modes; each is mechanical, recorded, or both. Some were enforced by a program and some were rules
that agents followed; Table 11 (Section 8.4) says which, and where a documented failure got past each.

1. **Registration before data, by hash.** Every registration, analysis plan and flag catalog was committed, and
   for the primary block every code and configuration file a session reads was listed with its SHA-256 digest in
   a sealed inventory, before the sessions they govern. The arm checks OS build and machine model; harvest
   excludes a session for an executed-code difference and faults on changed seal documents. Changes after registration go only through a dated erratum, a registered
   deviation or a disclosed repair (Section 5.5).
2. **Blinding by custody.** Energies and every derived quantity were written to restricted paths listed
   in a custody map; everything released during collection was structure only, and analysis code was written and
   repaired by sessions that had read no restricted value (Section 5.6). On the analysis laptop custody was kept
   by rule, not by the file system (Section 8.1). BYTES added hidden multiplicative offsets
   and requires held-out rows of its registered sessions to stay withheld until its predictions are committed
   (Section 7.3); two earlier check sessions, before its registration was sealed, measured its models without
   blinding (Section 8.3). Three departures
   are disclosed: status and reason words were read before the primary release under a structural ruling
   (Section 5.6); one held-out BYTES model's timing was read before the stage-1 commitment (Section 8.3); and on
   3 December 2026 a search breached the stage-1 file rule and exposed fit-set attribution-floor lines, with no
   held-out number read (Section 5.8).
3. **Physics refuses; a short registered list of other grounds excludes; everything else is recorded.** Only a
   directly measured physical hazard stops collection, and the presence of an AI agent process on the measurement
   laptop is one of those hazards: the arm refuses while one is alive, and a running session stops (primary block)
   or pauses (replication and BYTES), as Section 8.1 describes. Data are removed only on a physical hazard or on
   the registered grounds beside it: in the primary block, that a number would be wrong or could not be attributed
   to what it claims to measure; in the replication, that the number is undefined, that the data are not of the
   registered model, runtime or code, the registered drift screen, or structural failure of the collection code.
   Every other condition is a flag with one registered effect. This constrains, rather than removes, the
   discretion through which an agent could select data.
4. **Executing review of number-bearing code.** From 27 October 2026, code that can compute, select or exclude a
   published number is reviewed by two sessions from different model families, launched together and instructed
   to probe and mutate the code rather than only read it, together with a regression test and a demonstration
   that the test fails without the change.
5. **Independent recomputation and a twin.** Separate code recomputes the primary block's core arithmetic with
   recorded collection-time judgments as inputs; uncovered quantities require separate checks (Section 5.7).
   In the replication block that recomputation's functions print the numbers, and a second side of twins and a checker covers named families only; the floor-pack cell and floor estimators have one producer there and are labelled so (Section 5.7). BYTES requires agreement with its independent twin (Section 7.3), against a tolerance fixed in advance; its comparison program stopped once on a fault of its own, repaired before the release (deviation BY-AGREE-2; Sections 5.5 and 7.5).
6. **Fail-closed refusals with reasons.** In the primary block's registered analysis, a refusal at any step stops
   the steps after it. A tooling refusal is repaired blind and the step re-runs on identical bytes; a refusal that
   is a registered scientific outcome is the result and is printed as such.
7. **Pre-written outcome text.** The registrations fix specified sentences, and the claims ladder caps claim
   strength (Section 4.8). The draft's additional branch prose was written before release, at commit `a1a5029fb`
   (tag `paper1/blind-draft-2026-10-27`), after primary collection, with results as placeholders. Corrections made after release are stated in Section 1.2.
<!-- FACT H18: R2P P3/P5/P6; RL-1/RL-5; sources as H03/H09/H12. Item 2's third departure: RL-235 §6
(RLD:29441-29446, a breach of RL-201 §4.4's second sentence; no held-out number read) and RUN_STATE item 696, as
FACT T01 in Section 5.8 (review of PR #999 round 2, finding 6). Item 3: as FACT S9-01 for the census;
exclusion grounds registration_block5.md:4469-4473 (PHYSICS and NUMBER_INTEGRITY) and
docs/registrations/block6_replication_DRAFT.md:551-559 (§8.1: P plus N, W, D, S). Item 6:
configs/campaigns/v5_claim_25g83/analysis_plan_block5.md:174-178 ("Refusals"), softened from the blind draft's
universal no-default/no-zero wording, which seat 9 could not source. Item 4:
b5a3b1154:docs/process/gate_policy.md:1 (binding 2026-10-27) and b5a3b1154:docs/process/gate_policy.md:28-34 (rule 3: "Two executing reviews from different model
families, launched together, each told to probe and mutate"; regression test and counterfactual). -->

### J.3 Failures and lessons in full (Section 8.3)

The controls did not prevent every failure. We report those that cost data or time, or could have affected a
number, with what each taught. Each item is a dated observation from the project record, not a rate: no census of
failures or of review catches is reported, so this section compares no control or kind of review with another. The
list runs to 10 November 2026; the BYTES events after it are in the paragraph that follows the list and in
Sections 5.5 and 7.5.

- **Agents perturbed the instrument they were studying.** An AI agent process is not idle: it draws power even
  when waiting. The census caught agent processes on the measurement laptop several times, and each catch cost a
  session or held the loop ({{FILL: P1-AUTO-LOST | estimated quiet-machine hours lost to agent presence during the three collections, and the sessions affected, counted from the census refusal, stop and pause records outside custody (arm records, RUN_STATE items, harvest verdict codes); structure only}}). In the primary block, an interactive agent
  session opened at the keyboard stopped a chain 2 h 32 min after its t0, and that attempt did not count. In BYTES,
  a software update left an agent's background daemon running; the session paused for two hours, then ended, and
  did not count. In other measurement sessions on the same laptop, agent processes alive at t0 caused refused arms with nothing
  captured. The headless supervisory
  agent's own sessions were bound by the same rule: while the loop was pre-checking, arming or collecting, an
  activation had to exit at once.
  <!-- FACT H19: RL-5 item 3; paper-audit C-7; RL-40 (the "shell guard" clause stays out: RUN_STATE item 80
  (1) says Ed installs a `~/.zshrc` guard keyed to `collection.active`, snippet in issue #589, and pipeline-audit
  CRITIQUE.md:27-35 describes its condition, but no record shows it installed or refusing anything, and seat 9
  did not inspect the home directory; the blind draft's "none corrupted a kept number" also stays out: SYNTHESIS.md:15
  calls each census hit to 27 October "a real contaminant" in an unadopted proposal and does not address kept
  numbers).
  RUN_STATE item 16 (BETA attempt 2: "A `claude` session opened at the keyboard at 13:28 PDT stopped the chain
  2 h 32 min after t0"; not claim-usable); item 78 (r1-bytes-s6-p1: `codex update` left an app-server daemon;
  "the fence paused 2 h, then ended the session"; "not counting"); items 67 and 158 (arms refused at t0 by the
  census, zero runs / "nothing captured"); item 78's next-activation pointer (RUN_STATE "(1) BYTES ...: if the loop
  is in PRECHECK, ARM_WAIT, SMOKE_* or SESSION_RUN, exit at once, quietly (a live agent on the Mac pauses the
  pre-check ...)"). -->
- **The October review credited executing review with the catches that could change a number.** The 27 October
  review of the October record found that the defects able to change a number had been found by reviewers that ran
  the code on realistic inputs, or by running the pipeline itself. Its examples: a reference run silently dropped when a file failed to read; a reference request's energy integrated over
  the wrong span; the twin implementation diverging from the analysis on compressed input. The same review judged
  that reviews of documents and bookkeeping, serial re-reviews and multi-model councils on process questions added
  time and little protection. These are that review's judgments from its own examples, not a count. Comparing kinds
  of review would need a census of catches by type and severity ({{FILL: P1-AUTO-CATCHES | counts of review catches by review type (executing, reading-only, council) and by severity, from the pipeline audit's segments (through 27 October 2026) and the gate-policy pruning tallies in session records after it}}); until one is printed, this paper makes no such comparison. Reading reviews could also repeat an error: for a later study on the same laptop,
  several model documents and cross-reviews stated that the external meter was outside the power path, and the
  researcher corrected them. By the same review, late review rounds mostly found defects in the previous round's
  fixes, but some were real, so a hard cap on rounds would have been unsafe. The project therefore kept two parallel executing reviews
  from different model families for number-bearing code, and reduced reviews of documents, records and code that
  cannot change a number to continuous integration and, for code, the change's own regression test.
  <!-- FACT S9-03: b5a3b1154:docs/process/gate_policy.md:13-21 ("What the October record showed": the #416 NEG-8
  reference-span blocker, RUN_STATE item 69; a reference silently dropped on a read failure; the twin diverging on
  compressed input, #573; late rounds; councils) and b5a3b1154:docs/process/gate_policy.md:25-34 (rules 1-3). Meter path: RUN_STATE item 210 of
  2026-11-07 (Ed, verbatim: "the usb c power meter is between the magsafe cord and the wallbrick, so it does catch
  all power"); docs/capstone/TALK-OUTLINE-v2.md H12. -->
- **Rules must be replayed on real non-claim data before they bind.** Two registered lines, written from first
  principles, proved wrong when replayed on rehearsal sessions: the primary block's drift bar, which every session
  fails by construction, because its widened difference is always at least the mean width of its two ranges; and the
  replication's exclusion for outside processor work, which would have removed a large fraction of quiet rehearsal runs
  ({{FILL: P1-AUTO-REPLAY | the replay counts for these two rules, from the replication registration's derivations}}). Both were changed in the
  replication registration's revision of 15 October 2026, after primary collection had closed and before
  replication collection began, and only for the replication and later packs. The primary block's drift bar became
  a disclosure there, and the replication decides drift by its own registered drift screen; the policy file keeps
  the bar's bytes, so the primary block's plan digests stay identical. The outside-processor exclusion became a
  flag for the replication's first round, with the registered rule's result printed as a labelled alternative.
  <!-- FACT S9-13: docs/registrations/block6_replication_DRAFT.md:32-43 (revision of 2026-10-15; "the NEG-8
  bracket decision is disclosure only (§9.5 item 7)"; the outside-processor line, S-8), :765-774 (replay of the
  registered outside-processor rule; "flag only (governs for round 1)"), :1046-1054 (§9.5 item 7: "that widened
  difference is at least the mean width of the two ranges, so the bar fails every session by construction"; "the
  policy file keeps the bar's bytes so that block 5's plan digests stay identical, packs registered after these
  three drop the bar, and drift is decided by the D1 screen's own bound"); RUN_STATE item 31 (primary collection
  closed 2026-10-12) and item 45 (replication round 1 armed 2026-10-17); item 42 (the outside-processor rule printed
  "as a labelled alternative"). Replay values are not reproduced. -->
- **An instrument assumption can be silently false.** An early clock mapping assumed that the wall clock and the
  monotonic clock advance at the same rate; that assumption could move every fitted edge in the same direction. A
  consult in August 2026 found the rate difference larger than the anchor margins and queued a rate-aware design;
  the analysis uses the rate-aware fit of Section 4.2.
  <!-- FACT S9-04: docs/decision_log.md:6222-6230 (D-099 item 2: consult of 2026-08-01; "the unmodeled controller
  wall/monotonic rate ... exceeds every margin"; "Rate-aware anchor design is a queued desk/paper item");
  paper1.md §4.2 ("A rate-aware fit retains every straight-line mapping between the clocks"). The blind draft's
  "replaced" and "voided for claim use" clauses are removed: seat 9 found no record of either event (the Sol
  review of seat 9, fix 3). -->
- **A leaked test process changes the machine.** An orphaned monitoring process that a test had left running was
  found on the quiet machine before the replication's first round, and the replication's background-load constant
  was measured only after it was gone. The supervisory watchdog now counts orphaned test processes.
  <!-- FACT S9-05: RUN_STATE item 42 (pid 43816, "an orphaned `scripts/hazard_monitor.py` that a test in the s3-cold
  lane leaked on 10-15"; the constant "measured without Spotify and an orphaned process"); item 198 ("The
  watchdog's fixture-orphan census had counted them"). The constant's value is not printed here. -->
- **A record can say GO when nothing was measured.** In a session of a later study on the same laptop, the session program refused before measuring, because a directory it needed had been created with the wrong owner. The session's top-level result still read GO and its courier sent normally, so nothing flagged the loss, and the
  supervisory watchdog was itself holding on an unparsable key. The loss sat for 2.5 days until an activation read
  the program's own result. A verdict has to be computed from what was captured, not carried from an earlier
  stage.
  <!-- FACT S9-06: RUN_STATE item 249 (activation 30693ba4, 2026-11-10: "R1 ... NEVER MEASURED"; `status: refused`,
  `host_lock_unavailable`; "`night/result.json` still says `verdict: GO` ... and the courier sent normally, so
  nothing flagged the loss"; "Why it sat 2.5 days: the watchdog held in HOLD_UNSAFE ... because it could not
  parse the installed plists' `ac_powermode` key"); items 250-251 concern a distinct later refusal and are not part of
  this cause. No measured value of that study is used. -->
- **Analysis runtime is a defect.** One run of the primary block's blind analysis died after 18.5 h when parallel
  agent test runs filled the disk with about 110 GB of fixtures. Another took 27.1 h. A rewrite ran in 1 h 46 min
  and was shown equivalent to the 27.1 h run under a fixed comparator. The two runs were on differently
  loaded machines and the faster was niced, so the gain is not attributed to the rewrite alone, and the comparison
  of the last steps was still pending at that record. Agents sharing a machine share its disk, and a slow analysis is a process failure to be profiled, not waited out.
  <!-- FACT S9-07: RUN_STATE item 165 ("Attempt D (r1, item 160) died at step 9 on ENOSPC after 18.5 h. Parallel
  agent test runs had filled the disk with about 110 GB of fixtures"; "Candidate 1 ran in 1 h 46 min (attempt E
  took 27.1 h) and is EQUIVALENT to attempt E under the fixed comparator"); D-188;
  docs/process_traces/2026-11-04-d188-retrospective/RETROSPECTIVE.md:9-15 ("Not all of that speedup is the
  rewrite. E ran on a more loaded machine than candidate 1, and candidate 1 was niced 5"; "The final comparison,
  which also covers steps 9b, 10 and 11, waits"). -->
- **A release hold can be traced blind.** A release check of the primary block held on 1,001 failing comparator
  rows in 11 families. A trace that read only leaf identifiers, verdicts, reasons and coarse difference classes
  attributed every row to one of six defects from structure alone; the last remaining defect was fixed in a later
  analysis version.
  <!-- FACT S9-08: docs/run_reports/2026-11-07-b5-release-hold-trace.md:3-8 (inputs read: identifiers, verdicts,
  reasons, types and a coarse relative-difference class only; "This report holds no value"), :14 ("1,001 failing
  rows in 11 families"), :159 ("Every failing row maps to one of six defects. No row is left unattributed");
  docs/analysis/b5/DEVIATION-LOG.md DLE-0, DLE-1, DLE-3; TALK-OUTLINE-v2.md H7 (D5 fixed in r4, PR #697). -->
- **The agents' own safety checks stopped measurement steps.** The permission check of an agent session refused
  to load the replication's loop and refused to stop a stray process; the researcher was sent the command each
  time. A check that cannot tell a measurement step from a risky one costs a human round trip, and the record has
  to show who ran the step.
  <!-- FACT S9-09: RUN_STATE item 44 ("the auto-mode classifier refused `launchctl bootstrap` of the loop ... Ed
  was emailed the one command"); item 42 (pid 43816: "The auto-mode classifier refused the ... `kill`. Ed was emailed"). -->
- **Authority has to be written in one place.** Twice the record had two sources of ruling on one question. On
  6 November, on the researcher's instruction, the lead's holds on re-running measurements were withdrawn and
  scheduling passed to the headless supervisory agent; on 10 November a design ruling convened by a supervisory activation was reclassified
  as a proposal, and the research-lead log became the single binding record.
  <!-- FACT S9-10: RUN_STATE item 181 ("Item 176 (2)'s and item 178 (1)'s 'the laptop lead decides' re-run holds
  were the lead over-reaching. They are withdrawn"); item 257 ("`docs/process_traces/2026-11-10-r1-g0/10-fable52-
  ruling.md` is therefore a proposal"; "Magistrates ... do not convene their own deciding seat"). -->
- **Review overhead held work back.** The 27 October review of the October record found that serial review rounds
  and gating had added time with little protection. The project's gate policy was rewritten then, before any primary,
  replication or BYTES result was seen, to fit the depth of review to whether a change can alter a number
  (Section 8.2, item 4). Analysis runtime was a second bottleneck (above).
  <!-- FACT S9-11: b5a3b1154:docs/process/gate_policy.md:8 ("This policy was made before any block-5, block-6 or BYTES result
  was seen") and b5a3b1154:docs/process/gate_policy.md:20-21 ("Councils on process questions, reviews of docs and bookkeeping, and serial re-reviews added
  time and little protection"); docs/process_traces/2026-10-27-pipeline-audit/SYNTHESIS.md (proposals, not adopted;
  corrected by CRITIQUE.md). -->

**Held-out timing was read before the BYTES commitment.** The BYTES registration kept clock times out of
analysis exports, so that a held-out model's decode duration could not be read before the predictions
were committed. That closure covered analysis exports. It did not cover reads of raw session records. On
27 and 28 October 2026 an operations agent diagnosing a thermal hazard read such records for the pass-1
session of one held-out model, Llama-3.3-70B: first the timing of the thermal level relative to request
ends, then each science request's decode duration, which was committed to the project record and was
public from then on. No energy or power field of that session was read. Separately, the public operational record of
every BYTES session carried one timestamp per session stage, from which the wall time of a held-out stage
can be derived coarsely; those records carry no per-request clock, and whether anyone derived a stage
time is not known. Each model's approximate decode time had been measured, without power, in the design
pilot of 14 October 2026 and written into the registration before collection; the two check sessions described
below then measured decode times with power. The committed lines cannot depend on the reads of 27 and 28 October
or on the stage timestamps: they are computed from the three fit-set models by an estimator whose digest dates from 24 October
2026 and a manifest frozen on 22 October 2026, both before these reads. One registered rule, the pass-2
thermal window, was motivated by the first read; it was registered before any pass-2 session and blind to
every energy of the registered sessions, and it applies to fit-set sessions too. A structure-only check recorded before the
commitment found these reads (deviation BY-BLIND-1). That check covers the committed project record only
and cannot show that held-out timing was never read by other means. Llama-3.3-70B stays in the registered
families, is marked † in every table, and the H1 words are also stated over the other six held-out models
(Section 7.5).
<!-- P1-AUTO-BLINDCHECK: BY-BLIND-1 in `d7098081d:docs/registrations/bytes_deviation_log.md`;
`d7098081d:docs/process_traces/2026-11-11-bytes-blindcheck/BLINDCHECK.md`; RL-44, RL-45, RL-201 §3.2.
Under Tier D the last sentence ends at "registered families." -->

**BYTES models were measured without blinding before the registration was sealed.** The BYTES registration was
first drafted and pushed to the project's GitHub repository on 20 October 2026 at 15:18 UTC, and last changed
there on 21 October at 09:49 UTC, nine hours before any BYTES model's power was measured on the BYTES workload.
The repository is public, and a tracked commit of 5 October 2026 already describes it as public; GitHub's push
log records the times of these pushes, not the repository's visibility. That draft fixed the question and the
three predictors; the workload; the split into fit set and held-out models, with the 8-bit model kept only if a
written resolvability check passed (a check, on three to five runs, that the model's decode phase can be
identified and bounded); the cell's mean, variance, statistical half-width and interval rule; the lines and their
envelopes; the consistency rule; the verdict words; the rule and order of the mixture-of-experts answer; how
passes combine; the formula of the drift scale; the multiplicity divisors; and H2's fits and primary intervals.
None of these changed afterwards. Every model's byte counts b and R were in a manifest pushed separately the same
day (23:18 UTC), and the frozen manifest carries the same values; the third predictor, decode time, is measured in
the registered sessions. The estimator functions that fit the lines and form the envelopes, the words and the
answer are byte-identical from 15 October 2026 to the frozen estimator.

Two check sessions followed. A check session runs the registered workload on the measurement laptop to size and
test the collection; the registration never counts it, and its runs carry no hidden factors, so its energies are
seen as measured. On 21 October 2026 one check session measured all ten models. On 23 October a second measured
three of the seven held-out models, Llama-3.3-70B, Qwen3-Next-80B-A3B-Instruct and Qwen3.5-122B-A10B, each
alternating with the reference request at the session's start and at its end, for the drift-transfer test, and
ran two 12-run soaks for sizing. The energies of both sessions were read, and some are in the public project
record. No run of either session enters a registered cell, fit point, word or interval: every BYTES result is
computed from the registered sessions of 25 to 30 October.

Between the first check session and the seal of 25 October, these rules that can move a printed result were
settled, among others. On all three boundaries:

- The 8-bit model was kept under the rule written on 20 October, applied to the first check session's runs. The
  draft had written both branches: 21 checks per boundary in the H1 family if the model was kept, 18 if it was
  dropped. Keeping it adds the model's own checks and words, and its point in every H2 fit.
- The drift-transfer test, computed on the second check session, was recorded as "pass not established". The
  registration had written no pass criterion, and none was added, so the fallback scale written on 20 October,
  max(1, E/E_ref, T/T_ref), applies to every model. The record gives the missing criterion, not the test's
  numbers, as the ground.
- The reference requests behind the drift allowance are measured over the request span, from the request's first
  phase start to its decode end, gaps included, on every boundary. The code had used a longer span around the
  request; the change brought it to the draft's "whole request" and wrote the span's definition into the text.
- A cell with fewer than five kept units makes only that cell unavailable and no longer excludes its whole
  session, which brought the code to the text.
- Contention, the power drawn by other processes during a run, is recorded as a flag only, because no measurement
  existed from which to evaluate the limit the draft set.

At DC input and rest only:

- The signed battery term was added to DC input, and so to the rest. It was designed openly on the first check
  session's DC-input energies, which were not blinded, and was settled on 21 October, after the first check
  session and before the second.
- Its edge term v was added to the bound B (Appendix I.3).
- The edge power in the meter's timing term u was widened to every meter sample within r_max of the edge. Its
  record finds no change on the check sessions' edges.
- A run with a dropped meter sample or no battery reading has no DC-input value.

Arming and custody gates, which decide whether a session runs or is excluded and contain no arithmetic, were settled in the same
days; the sealed registration (`6731d5249`) gives them. During collection two more rules changed: on 27 October the
last permitted session start moved from 2 to 5 November, and no session ran after 30 October; on 28 October the
pass-2 thermal window was shortened, as described above. The records give a physical, resolvability, capacity or integrity ground for each
of these changes and show no attempt to favour a predictor; none names a hypothesis or treats models differently
by rule. The records do not show what the other choice would have returned. The registration's status sentence,
"No BYTES energy has been measured, and nothing below depends on one", was written into the first draft and
survived unchanged into the sealed text, of which it is false.

No check-session value enters the committed lines or the verdict rules. The lines are computed only from the three
fit-set models' registered sessions. The rules that turn lines into words and answers were fixed in the 20 October
draft; their arithmetic did not change, though one guard in the program that calls them, and the program that
writes the predictions file, now read the number of models and the family size from the manifest. The rules settled after the first check session do shape the fit points and intervals
from which the lines are computed, so they can move the lines, the words and the answers. A recomputation of the
H1 words and the MoE answers was specified and pushed publicly on 11 December 2026 (branch
`analysis/2026-12-11-bytes-posthoc-sensitivity`, `docs/analysis/bytes/posthoc_rule_sensitivity.md`), before the
research lead or the paper's writers had seen any held-out result of the registered sessions. It recomputes them
with DC input taken from the meter alone (no battery term, battery edge term or battery-reading requirement), with
the 8-bit model dropped, and with both together; the other rules listed above are not varied. It is labelled post
hoc, and its outcome is to be added here after the fill of 15 December 2026, whatever it shows. Table E2 dates each event.
<!-- FACT PREREG-CHECK: lead's rulings of 2026-12-11 (facts 1 to 6) on the blind prereg audits by Sol (44 rules) and
Fable (48 rules) and on FACTS.md (check sessions). Draft and push: Table E2 row (P1) and FACT T04-PRE. Check
sessions: `bytes-h-20261021T185555335572Z` (all ten models) and `bytes-h2-20261023T144711843389Z` (Llama-3.3-70B,
Qwen3.5-122B-A10B, Qwen3-Next-80B-A3B; start and end stages, each alternating workload and reference); non-claim rule
`ce6e141f0:configs/campaigns/bytes_mac_check/README.md:5,26`; sealed text cites both at
`6731d5249:docs/registrations/bytes_pack_v1.md:197,259`. 8-bit: rows (P6); H1 k 21 vs 18 at
`d1223517f:docs/registrations/bytes_pack_v1.md:53`. Battery: rows (P3), (P4). Drift-transfer: row (P7) and FACT
PREREG-T7. Reference span: row (P8). Validity, custody, arming: Sol audit rows 21, 28 to 35 and 41; Fable S6, S9 to
S12. Deadline: `f79798a22`, I.2 (P1-BY-END). Pass-2 window: Table E2, 28 Oct. Status sentence: `d1223517f:…:3`,
`6731d5249:…:3`, `8a5496581:…:3`. Design pilot without power: `8a5496581:docs/registrations/bytes_pack_v1.md:64` ("a run of every model without power
capture on 2026-10-14"). No check-session
energy value was opened for this text.
Fix round 1 (cold check of 2026-12-11, C2 to C15; lead's rulings of the same day): public repository,
`6f3218a2d:.github/workflows/ci.yml:133` (2026-10-05 19:59:25 PDT, "hosted runners are free for this public repo").
Push times: GitHub push log (branch created 15:18:49Z with `d1223517f`; head `91b20d7c2` pushed 09:49:59Z).
Byte counts: manifest `99c9099d8` on `lane/2026-10-20-bytes-manifest-kv`, pushed 2026-10-20T23:18:03Z; values equal
to the frozen manifest at `bd4a5603c` (cold check C6 (a)). Draft branches 21/18: `d1223517f:…:171`; H2 three non-tier
models with the 8-bit model, `d1223517f:…:53`. Draft "whole request": `d1223517f:…:126,128`; sealed request span
`6731d5249:…:257`. Rules settled after the first check session, sealed text `6731d5249:docs/registrations/bytes_pack_v1.md`:
cell below minimum disclosed, :168; contention flag only, :125; battery term, :230; v in the bound and C_j, :302;
edge power within ±r_max and `bytes.meter_gap`, :219; missing battery reading, :250. Edge rule's record: "it changes
0 of 190 and 0 of 146 decode edges" (Fable prereg audit S5). Soaks: RUN_STATE item 68 (cold check, smaller points).
Caller guard and predictions family size: cold check, smaller points (`evaluate`, `frozen_predictions`). Post hoc
recomputation: `1df080879:docs/analysis/bytes/posthoc_rule_sensitivity.md` (committed and branch created
2026-12-11T19:42Z, GitHub push log), revised `7a74b44f5` and `bb06e051e` (both 2026-12-11 PST); variants as in the last. -->

The lesson we draw, an inference from this record rather than a demonstrated guarantee, is that agents can run a
measurement study with the rigour such a study needs only where the rigour is mechanical. Digests, physical
refusals, the agent census, independent recomputation of the core arithmetic and a commitment timed by a third
party are designed not to depend on what an individual agent believes. Custody and the reading rules were partly
rules that agents followed (Section 8.1), and the documented read of held-out timing before the BYTES commitment
came through raw session records, which the mechanical closure of the analysis exports did not cover. Where a
mechanical check was missing, as with a verdict carried from an earlier stage, the failure stayed unseen until
someone read the record.

### 8.4 Who decided, what a program enforced, and what got past

| Decision or control | Made or enforced by | Kind | Documented failure that got past it |
|---|---|---|---|
| Research direction, methodological requirements and process policy, including the review-gate policy of 27 October 2026 | The researcher | The researcher's decision | — |
| Delegating research-design and paper-bound rulings to a research lead (10 November 2026); approving its recommendations for this paper, among them that the AI-use statement names the model families and that the researcher writes the introduction and conclusion | The researcher | The researcher's decision | — |
| Research-design and paper-bound rulings from 10 November 2026 | A research-lead session run by an AI model, recorded in one decision log | An agent's decision under delegation, logged | None documented after it began; before it, two sources of ruling on one question on two occasions, which the single log was set up to end (Section 8.3) |
| Releasing the primary block | The researcher's approval to unseal, given after the release check agreed (8 November 2026) | The researcher's decision on a mechanical check | — |
| Arming each collection | Primary block: supervisory agent activations; replication and BYTES: the loop program, after its pre-checks and a veto period for the researcher | An agent's or a program's action under recorded checks | — |
| Steps an agent's own permission check refused (loading the replication's loop; stopping a stray process) | The researcher, from a command emailed to the researcher | The researcher's action | — |
| Review of number-bearing code by execution | Two executing reviews from different model families, from 27 October 2026 | A rule of the gate policy, carried out by agents | — |
| Room on a shared machine | No limit on agents' test fixtures | None in place | An analysis run died when parallel test runs filled the disk (Section 8.3) |

*Table 11, continued. The rows of Table 11 that Section 8 does not show, in their original order: the researcher's and the research lead's decisions, the release, arming, the steps a permission check refused, review by execution and room on a shared machine. Columns, dashes and sources are as in Table 11.*

## Appendix K. Validity and instrumentation tables, and the limitations in full

This appendix holds, byte for byte and in their original order, the parts of Section 9 that the condensation moved out of the main text (Appendix E.0). In Tables 14 and 17, "below" refers to the paragraphs of Section 9 and of this appendix. One cell of Table 14, what cannot be tested about the pulse-to-inference transfer, prints Section 9's sentences on the phase-edge check in place of a statement that the check's registration made untrue.
<!-- LEAD EXCEPTION (lead, round 4 on PR #1030), extending RL-246 §4.3 (k) to Table 14, for the research lead's batch:
the cell said the inserted-gap experiment "was not run", the obsolete text that (k) replaced in Section 9 (RLD:30936);
it now prints the same sentences as Section 9, N1's absent form (b) with RL-243 item 11's label (RLD:29800). Neither place uses a
BRANCH set or a FILL slot: the form that is true is chosen from public state and re-checked at print, and
scripts/paper1_consistency.py (n1-form) fails if the cell and Section 9's paragraph print different N1 sentences. -->

Table 14 lists seven threats to validity, the boundaries each affects, and what the registered controls and
labelled sensitivities can and cannot test about each. The boundaries are those of Section 3.2 and Table 16: the
processor rails; the DC input, which is battery-adjusted (the meter-only DC input, or USB-C input, plus net
battery discharge); and the rest, DC input minus rails. The replication's per-phase energy line, printed as
"Whole-machine energy per phase", is on the meter-only DC input by design. A Part 1 cross-check increment falls
back to the meter-only DC input when the request or its baseline has no battery reading, and a BYTES run without
the battery readings it needs has no DC-input or rest energy while its rails still count (Table 16). Table 17
lists what the method needs from a power counter and its software stack, which of those properties this study
measured on the Apple stack and which it assumed, and what another counter or stack would have to re-establish.
The paragraphs after the tables give each limitation in full.

| Threat (boundaries affected) | What the design assumes | What a control or sensitivity can test | What it cannot test |
|---|---|---|---|
| **Rail gain** (rails; the rest, which subtracts the rails) | Rail energies are on the sampler's own scale (Section 3.1). | The Part 1 descriptive screen at the DC input (meter-only where battery readings are missing) lists any run outside the hard plausibility band and describes the spread of ρ within each model (Sections 3.2 and 3.4). | The gain itself. No external instrument sits at the rail boundary, and a descriptive screen at a wider boundary validates neither the gain nor the phase split (Counter gain, below). No study-specific comparison of the meter with a calibrated reference is reported either (Table 16). |
| **Within-record phase allocation** (rails) | Power is constant within a record that straddles a phase edge (the held-average reconstruction), and a phase needs three records with positive overlap (Section 4.1). | The attribution floor states how far the assigned energy moves when the edges move within the registered timing domain (Section 4.4). The replication's single-step diagnostic prints each floor-session cell with the power inside a straddling record stepping once instead of being shared by time, from the independent recomputation (Section 6.8). | The physical energy of a phase under arbitrary variation inside a record. No independent instrument measured where energy falls within a record or at a phase edge (Appendix C, Phase attribution). The three-record minimum is a cutoff, not a proof of precision (Section 4.1). |
| **Pulse-to-inference transfer** (rails; in Part 2 also the rest, through its rail timing term) | The edge bound fitted on commanded one-second GPU pulses before and after each session applies to the prefill-to-decode edge of inference, which the runtime marks with host events (Section 4.2; Table 17, Marker semantics). | Calibration acceptance refuses a session whose opening capture exceeds a screen or whose two captures differ by more than an allowed drift (Section 4.2). | Whether inference edges behave like pulse edges. A phase-edge check (N1: a device-synchronized 1 s pause and a sampling-phase sweep on the same laptop and stack) was registered on 4 December 2026 and had not been run when this paper was printed. The N1 phase-edge check was added on 4 December 2026, after Part 1's analysis was complete. Its thresholds are Part 1's own average first-kind timing bounds from Table S5, borrowed as a yardstick. N1 was registered before any N1 run. The pulse maximum's coverage was not established (Pulse-to-inference transfer and Calibration coverage, below). |
| **Meter label offset** (DC input and rest; the meter-only per-phase line) | The registered sensitivity model: a coherent constant displacement of the meter's labels that moves every model's DC-input decode window in the same direction. It is an assumption; the sign and size of the physical label error are not identified (Section 7.3; Table 16). | Beside every H2 coefficient at DC input and rest a labelled alternative interval adds a term that propagates the edge powers and battery edge terms through the fit, and every zero or sign statement there prints under both intervals (Section 7.3). Beside each interval of the replication's per-phase line, the edge-shift sensitivity moves each edge by ±(the session's timing bound plus the meter stream's largest clock-fit residual), in the four sign combinations, and prints the largest change of the cell's mean over those four corner shifts (Section 6.8). | The sign and size of the label error, which were not measured: the clock fit does not separate a constant delay from its intercept and can label a sample early or late (Table 16). The edge-shift sensitivity is the maximum over the four tested corner shifts; an interior shift can change the mean by more. H2's registered coefficient intervals do not carry the offset (Section 7.3; BYTES, below). |
| **Meter sample membership** (DC input and rest; the meter-only per-phase line) | A window's energy is the mean of the samples whose mapped times fall in it, times its length (Table 16). In Part 2 the registered edge allowance u budgets timing error at the decode edges (Section 7.3). | In Part 2, u, summed over both decode edges, enters each run's bound B, and the largest u + v over a cell's kept runs prints as its meter attribution floor (Section 7.3). The replication line has the edge-shift sensitivity (Meter label offset, above). | Whether u covers a shift's effect on which samples fall in the window; u does not guarantee coverage. On a 20 ms grid with 10 W samples at 40 and 60 ms and zero elsewhere, and a clock fit with r_max = 0, the window [1, 91) ms gives 0.45 J and [11, 101) ms gives 0.36 J, although every sample the edge rule selects has zero power, so u is zero. The H2 alternative propagates the registered edge terms through the fit, so it does not establish coverage of this effect either (Section 7.3; BYTES, below). |
| **Temporal dependence** (all boundaries) | Repeats and quads are independent units. A quad's A, B, B, A order cancels an additive drift that is linear in elapsed time only when the A runs' and the B runs' time centroids coincide; unequal run lengths or cooldowns can separate them. Contrast quads ran in a fixed order. Each Part 1 interval covers variation within one session (Section 4.3; Statistical model, below). | The drift screen excludes a session whose start and end references differ by more than its bound, and half the drift allowance, the larger of that bound and the references' spread, enters each run's B (Section 4.7). The scaled drift line shows the results if drift scaled with energy or duration (Appendix D.6; replication values in Section 6.8). The replication's cross-session lines show where sessions differ by more than their statistical half-widths (Section 6.8). | Whether consecutive units are independent, whether each quad's time centroids coincide, a curved drift within a quad, and which drift scaling holds. The drift-transfer test, which had no written pass criterion, established no pass, so Part 2 scales its allowance by a registered rule (Section 7.3). The cause of the between-session differences was not tested (Section 6.8). |
| **Portability** (all boundaries) | One Apple M3 Max laptop, one recorded operating-system build per session, one MLX runtime, one sampler configuration, one decode prompt, one prefill length and one BYTES request (Sections 1.4, 3.1 and 7.2). | The replication repeats Part 1 in nine further sessions on later days, on the same machine (Section 6.8). | Another chip, firmware, operating system, runtime or sampler; other prompts, lengths, sampling settings, batch sizes or concurrent requests. Part 2 compares models and does not vary routing within a model (One machine, Workload and BYTES, below). Table 17 lists what another counter or stack would have to re-establish. |

*Table 14. Threats to validity by boundary: what the design assumes, what a registered control or labelled
sensitivity can test, and what remains untested. Section references point to the definitions and printed
values; "below" refers to the paragraphs of this section.*

| Contract item | What the method needs | This study (M3 Max, MLX, `powermetrics`) | Measured or assumed here | To re-establish on another counter or stack |
|---|---|---|---|---|
| **Interval semantics** | Each record states the average power over a known support, so that overlap with a phase can be computed (Section 4.1). | Each record gives the average power of the CPU, GPU and ANE rails over its own span; records are requested every 100 ms and arrive somewhat more slowly (Section 3.1). The interpolation bound is identically zero for these interval-support records; that zero is a property of the registered reduction, not a measured property of the sampler (Section 4.3). | Record widths were measured in the pre-collection probe sessions (Section 3.1).<!-- Round 4 (review of PR #998 round 2, R5): Section 3.1's width slot is the pre-collection probe; this read "Record widths are measured (Section 3.1)." --> That a record's value is the average over exactly its support is assumed; the sampler's averaging is not documented in this paper's sources and was not characterized (Table 16). | A documented or independently characterized averaging window for each record before overlap applies. A cumulative energy counter can instead be differenced between documented update times, as Hähnel et al. align their reads to counter updates [19]; update times alone give an opaque filtered power output no averaging support. |
| **Clock mapping** | A bounded mapping from the counter's timestamps to the clock that stamps the phase edges (Section 4.2). | Records carry whole-second wall-clock labels; each run's events are stamped on the wall clock and the monotonic clock, and a rate-aware fit gives an admissible interval for the first record's end; s is the span of the bracketed wall-minus-monotonic offsets over the stream, and the effective clock bound m is that interval's half-width plus s, the stamp resolution and padding, rounded outward.<!-- Round 4 (review of PR #998 round 2, R2): aligned with Section 4.2's definition; it read "a rate-aware fit gives the clock bound m; s is the change in wall-minus-monotonic time over the stream." --> Network time correction is disabled and a clock step refuses the affected data (Section 4.2). The meter's samples are mapped by a separate fit (Table 16). | m and s are measured per run (Section 4.2). The sign and size of the meter's label error are not identified (Table 16). | The counter's timestamp source and resolution, and a fit and bound for the new pair of clocks. |
| **Marker semantics** | Phase edges stamped at the event that separates the phases' work (Section 4.1). | The edges are host events written by the runtime adapter. Prefill end and decode start are two events recorded when the streaming iterator first yields an output token. Decode end is recorded after the iterator exits and the adapter restores its end-of-sequence setting, so cleanup after the last token can fall inside the decode window. The phase windows run between these events (Section 4.1). | Assumed: the relation of each host event to the device work it marks was not tested; it is a transfer assumption (Section 4.2; Pulse-to-inference transfer, below). | What host event each edge records on the new runtime, what runs between the last device work and that event, and whether the event precedes or follows the work it marks. |
| **Calibration stimulus** | A commanded stimulus with known edges, captured before and after each session, that bounds where the counter places an edge (Section 4.2). | 59 commanded one-second GPU matrix-multiplication pulses on a fixed schedule of varied gaps, captured before the first run and after the last; a registered acceptance, derived from earlier captures, refuses a session (Section 4.2). | The fiducial bound b is measured per session: it characterizes the sampler's response to those commanded pulse edges. Its coverage for other edges, including inference edges, is unmeasured (Pulse-to-inference transfer and Calibration coverage, below). | A stimulus on the rails being reduced, and acceptance constants derived from the new counter's own captures. |
| **Rail scope** | Known coverage of what the counter reports (Section 3.1). | CPU, GPU and ANE rails, with no memory rail; memory chips, storage, fans, power conversion and the display are outside (Section 3.1). | Scope is taken from the sampler's reported fields; where the chip senses these rails is not documented in this paper's sources (Table 16). | The rails the new counter covers, and what lies outside them. |
| **Rail gain** | A known scale for any absolute claim (Section 9). | Rail energies are on the sampler's own scale; the Part 1 descriptive screen sits at the wider DC-input boundary and does not check it (Section 3.2). | Assumed: the gain was not checked at the rail boundary (Counter gain, below). | For absolute energies, a reference at the same boundary. |
| **Refusal conditions** | Rules that refuse data the reduction cannot support. | A phase needs three records with positive overlap; the 42-token decode-workload prefill is registered as not resolvable (Section 4.1). Calibration acceptance (Section 4.2), the drift screen (Section 4.7), at least five kept units per stratum (Section 4.3) and physical-hazard refusals, such as a clock step (Section 4.2). | The constants are registered for this machine and sampler; the acceptance constants come from its earlier captures (Section 4.2). | Each constant that depends on the record width, the timing bound or the instrument's drift, set again from the new stack's own non-claim captures before any claim session. |

*Table 17. The instrumentation contract the method relies on: what it needs from a power counter and its software
stack, how this study met each need on the Apple stack, whether that property was measured or assumed here, and
what another counter or stack would have to re-establish. "Below" refers to the paragraphs of this section.*

**Calibration coverage is a design rationale.** The 59-pulse maximum is a 95/95 bound only if pulse displacements
are independent and identically distributed; pulses of one capture are not, and empirical coverage was not
established.

**The phase-edge check N1 (design entry for Section 9).** N1 is a device-synchronized 1 s pause and a sampling-phase sweep on the same laptop and stack. Its registration, `docs/registrations/n1_edge_v1.md`, reached the project's main branch on 4 December 2026, and its §8 fixes the parenthesis, the absent forms and the label that Section 9 prints. The N1 phase-edge check was added on 4 December 2026, after Part 1's analysis was complete. Its thresholds are Part 1's own average first-kind timing bounds from Table S5, borrowed as a yardstick. N1 was registered before any N1 run.
<!-- Round 3 on PR #1030, gate item 2 (gate §6: no N1 design entry for the 1 s pause and the 4 December 2026 date).
Sources: the parenthesis is docs/registrations/n1_edge_v1.md §8.4 verbatim; the last three sentences are its §8.1
label lines, which RL-238 item 11 requires wherever N1 is named (RLD:29800; RL-246 §1.3 item 11). PR #1008 merged the
registration at 2026-12-05T00:25:22Z, 16:25 PST on 4 December 2026 (merge f353da586; public PR metadata). No N1 state
is stated here; Section 9's absent form carries it and is re-checked at print. -->

**Counter gain.** The rail energies are on the sampler's own scale, whose gain was not checked against an external
instrument at the rail boundary. The Part 1 cross-check, the meter's energy plus the battery term (the meter's
alone when a request or its baseline has no battery reading), is a descriptive screen at a wider boundary; it
validates neither the rail gain nor the phase split, and it excludes the adapter's conversion loss. No
study-specific comparison of the meter with a calibrated reference is reported (Table 16).

**Replication comparison.** In the replication block the cell and floor estimators of the two floor packs have no second producer; they were compared on the primary block only. The second side covers counting, calibration, run phase energies, harvest bounds, the drift screen, the contrast engine, floor pairing and the between-session arithmetic. Its agreement counts cover compared rows only, and some compared rows agree that a value is absent, not on a number (Section 5.7).

**Workload.** One fixed decode prompt, one prefill length of 2,048 tokens and greedy generation of exactly 512
tokens. No claim is made about other prompts, lengths, sampling settings, batch sizes or concurrent requests.

**Statistical model.** Repeats and quads are modelled as independent units; consecutive units share slow drifts,
so independence is an assumption. Each Part 1 interval covers variation within one session (Appendix C, Single window); the
replication reports between-session variation descriptively and pools nothing. Contrast quads ran in a fixed, unrandomized
order. A quad's A, B, B, A order cancels an additive drift that is linear in elapsed time only when the A runs'
and the B runs' time centroids coincide, which unequal run lengths or cooldowns can prevent; a curved drift does
not cancel within a quad.

**Floor transfer.** Contrasts are judged against floors measured in separate sessions, under the registered
assumption that "the shared onset and offset edge treatment calibrated on floor blocks [quads] transfers unchanged to the
consuming contrast at the same block timescale"; the historical evidence for it records bounds, not realized
run-level boundary errors (Appendix C: Floor transfer assumption, Floor transfer limit).

**Drift transfer.** The drift allowance is measured on reference requests of a few tens of joules. The scaled
sensitivity line (defined in Appendix D.6; replication values in Section 6.8) shows how the replication results
would change if drift scaled with energy or duration; which is right was not measured.

**Gross energy.** Phase energies include the machine's baseline power over the phase. A longer phase therefore
carries more baseline energy, and part of any model difference is duration times baseline power (Appendix C, Gross energy).

**Excluded units.** The intervals do not cover bias from which units were removed. Labelled lines show the effect
of the load-correlated and battery-assist rules; no line can show the effect of physical-hazard removals, which are
required.

**BYTES.** Format-derived bytes per decode pass are counts from the model files, not measured memory traffic. Dense held-out models
cannot discriminate between the hypotheses. The known-bytes test reports the energy contrast between matched GPU dispatches with rotating and repeated addresses. Its estimates apply to that workload and those measurement boundaries (Section 3.3). The sign and size of the meter's label error were not
measured; the alternative interval assumes a coherent constant displacement as a sensitivity model. H2's zero
and sign statements at DC input and rest are printed under both the registered and the alternative interval
(Section 7.3). Neither interval is guaranteed to cover a shift's effect on which meter samples fall in a window
(Table 14).
The drift-transfer
test, computed on a check session that was not blinded, established no pass because no pass criterion
had been written, so the drift allowance is scaled by a registered rule rather than measured transfer. Both
extension models were dropped (Section 7.4). The KV cache size is averaged over the 512 decode passes of
one prompt length. BYTES compares models; it does not vary routing within a model, where the format-derived
bytes per decode pass are fixed by k. Before the registration was sealed, two check sessions measured BYTES
models' energies without blinding, held-out models included, and their energies were read; rules settled after
the first of them can move printed results, and the records do not show what the other choices would have
returned (Appendix J.3). Before the commitment, per-request decode durations
of one held-out model, Llama-3.3-70B, were read from a registered session and published, and per-stage
timestamps of every session were public; no energy of a registered session was read, and the estimator and
manifest from which the committed lines are computed were fixed before these reads (Section 8.3).
<!-- Known-bytes sentences: review sol-review-pr1005r2-1204 R1's replacement, verbatim (lead, round 5 on PR #1005,
2026-12-04 14:30; cold read mythos-p1-coldread-1204, L2168). They replace "The known-bytes test shows that memory
traffic costs energy at the rails and in the rest; it does not show which component spends it, and it does not
give the split of decode memory energy between them (Section 3.3)." -->

**Automation.** The agents that ran the study also wrote much of this paper. The controls of Section 8.2 constrain
what an agent could change in the data and the analysis; they do not make the prose neutral. The registrations'
specified sentences predate the data they govern; the draft's additional branch prose was written before
release, at commit `a1a5029fb`, after primary collection. Corrections made after release are stated in Section 1.2.
<!-- FACT H20: R2P P5; RL-1/RL-5; H16 for extension status. -->

## Appendix L. The registered rules on simulated sessions

Simulated sessions test the rules’ arithmetic under the stated assumptions and say nothing about whether the timing bound is right.

### Assumptions

Each draw generated two floor packs and one contrast pack. Each floor pack had a decode half and a 2,048-token prefill half, each with ten repeats followed by ten null quads of four runs on the same model. Each half of the contrast pack had ten quads in 1.7B, 8B, 8B, 1.7B order. We drew the same number of kept units in every stratum and half. We sampled positions uniformly without replacement independently of the run values. A quad was always kept or dropped whole.

The four floor-cell means are the Table 2 means. The printed floor inputs and reference kept counts come from Table 3. The interval components come from Table S5.

| Model | Phase | Mean (J) | Printed absolute floor (J) | Printed comparative floor (J) | Printed gate (J) | Whole drift allowance A (J) | Reference n (repeat / quad) | Printed h (J) | First-kind bound E₁ (J) | Interpolation (J) | Drift term in B (J) | Run σ (J) | Total null-quad half-width (J) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.7B | decode | 51.21 | 5.77 | 2.97 | 5.77 | 0.973 | 10 / 8 | 0.098 | 1.69 | 0.00 | 0.486 | 0.2675 | 0.38754 |
| 1.7B | prefill | 26.25 | 8.22 | 3.41 | 8.22 | 0.973 | 9 / 8 | 0.132 | 2.31 | 0.00 | 0.486 | 0.3570 | 0.46017 |
| 8B | decode | 198.36 | 10.18 | 3.80 | 10.18 | 1.17 | 7 / 7 | 0.153 | 2.39 | 0.00 | 0.581 | 0.3699 | 0.40687 |
| 8B | prefill | 128.28 | 8.84 | 4.39 | 8.84 | 1.17 | 9 / 6 | 0.102 | 2.41 | 0.00 | 0.581 | 0.2250 | 0.57452 |

**Noise.** We assumed normal run noise. The independent-run variance of the stratified mean is σ² × (0.04/n_r + 0.16/n_b). The term 0.16 includes averaging four runs in a quad. We chose σ in each cell to reproduce the printed h at the reference counts. The Student t multiplier uses min(n_r, n_b) − 1 degrees of freedom. Each pack used its own noise stream. We used independent standardized errors or a stationary AR(1) stream with lag-one correlation 0.5. The stream continued through both halves of a pack. We scaled each run by its model and phase σ.

**Drift.** We spaced member runs equally across each pack on a time coordinate t from 0 to 1. The three additive drifts were zero, A × (t − 0.5), and A × (0.5 − 4(t − 0.5)²). The linear and curved profiles both have range A. Each floor pack used its own printed A. The contrast pack used the larger allowance, 1.17 J. The recorded allowances stayed fixed in all three drift settings. The reported-cell intervals used the separately rounded Table S5 drift term.

**Timing.** We modelled one common timing offset per pack. We used 0, E₁/2 or E₁ as the resulting per-run energy shift. E₁ is the cell's first-kind average in Table S5. The absolute floor used E₁ as each run's timing half-width. The two sides of each null quad received the same injected shift. Their difference therefore cancels the shift. The contrast's recorded timing allowance was the sum of the two sides' E₁ values. Its recorded drift allowance was 1.17 J.

**Null-quad widths.** Each target was the printed Table 3 comparative floor. We bisected the total half-width to match the median frozen guarded floor plus A to that target. Each calibration used the Table 3 quad count. We used 512 draws of independent normal null differences with standard deviation σ in each cell. The cell seeds were 24641–24644 in table order. We held the draws fixed during bisection. The frozen medians matched the printed floors within 0.002 J on those draws.

On the independent, no-drift grid at the Table 3 quad counts, the comparative medians were 2.95, 3.42, 3.78 and 4.40 J in table order. In a separate check with 4,000 fresh draws per cell, the medians differed from the printed floors by −0.027, +0.017, −0.012 and −0.001 J. That check used seeds 99001–99004 in table order. For 1.7B decode, the approximate 95% interval for the median was 2.935–2.952 J. It excludes the 2.97 J target. For 1.7B prefill, the interval was 3.417–3.437 J. It excludes the 3.41 J target.

The printed tables give no shared/local split. The branch rates show the range across all shared, half local and all local. The split leaves the floor gates, outcome words and coverage unchanged.

**True differences.** We centred each pair of contrast means on the midpoint of its two Table 2 means. The true 8B minus 1.7B difference was the stated multiple of the larger printed Table 3 gate for that phase, 10.18 J in decode and 8.84 J in prefill. Each contrast decision used the gate estimated from that draw's simulated floor packs. The two phases always formed one Holm family of directional contrasts at α = 0.05. Section 4.8 specifies four outcome words for this family. The family has no equivalence margin.

**Arithmetic.** We used the frozen reported-cell, absolute and comparative floor, guard, paired estimator, Holm, claim and dominance-ratio functions. The primary common-mode replay requires an authenticated calibration bracket. We used the second implementation of the core arithmetic for that replay. We checked the equal-width corner calculation against its full enumeration on the first draw of every noise, drift and kept-count setting for all four cells and all three splits. The outcome words agreed with the second implementation in every draw.

**Draws.** We used 2,000 independent draws in each of the 36 noise, drift and kept-count settings. The base seed was 24604. Each setting reused its draws across its 18 offset and true-difference worlds. Within a world, consecutive disjoint pairs of draws estimated how often the dominance branch changed. Branch A required all eight independently widened ratios and all four common-mode ratios to reach two. Branch B covered the other draws.

Monte Carlo standard errors are at most 1.12 percentage points for rates from 2,000 draws and 1.59 points for branch-change rates from 1,000 pairs. The standard error of a difference between two independent 2,000-draw rates is at most 1.59 points. The bound is 2.24 points when the rates share draws.

### Sensitivity to assumptions

We probed each assumption with eight kept units and no drift. Each noise and selection probe used 2,000 draws at zero offset. The independent-noise probes used seed 54605 for Student-t innovations and 54606 for screening. The AR(1) probes used seed 54607 for Student-t innovations and 54608 for screening. Variance-matched Student-t innovations with five degrees of freedom changed m ± h coverage by at most 0.90 percentage points across the four cells and both correlation settings. Those innovations changed the cell gate medians by at most 0.07 J. The value-dependent screen dropped the two repeats farthest from their stratum median in energy. It also dropped the two quads farthest from their stratum median in quad difference. The screen changed m ± h coverage by −2.80 to −0.70 points. It changed the cell gate medians by −0.27 to −0.14 J. With independent noise and no drift at the Table 3 repeat counts, the simulated absolute-floor medians were 0.92–1.01 times the printed gates. At a true difference equal to the printed gate, the registered rule compares the estimated difference with a simulated gate that varies across draws. At that difference with independent noise, prefill gave *direction supported* in 11.95% of the normal, uniform-selection draws. With independent noise, the prefill rate was 19.20% under Student-t innovations. With independent noise, the prefill rate was 47.85% under the value-dependent screen. With independent noise, the screen changed all-local Branch A from 46.00% to 92.75%. With independent noise, moving from all shared to all local changed Branch A from 0.00% to 46.00%. At that difference with AR(1) noise, prefill gave *direction supported* in 19.05% of the normal, uniform-selection draws. With AR(1) noise, the prefill rate was 27.60% under Student-t innovations. With AR(1) noise, the prefill rate was 56.75% under the value-dependent screen. With AR(1) noise, the screen changed all-local Branch A from 93.30% to 99.85%. With AR(1) noise, moving from all shared to all local changed Branch A from 0.05% to 93.30%. At zero energy shift, m ± h coverage was 90.35–96.40% across these cells and settings. At either E₁/2 or E₁, m ± h coverage was 0.00%. The E₁ shift assumes a common timing displacement attains the first-kind energy bound. A real common timing displacement may shift energy by much less than E₁.

### Spread of the simulated floors

Each entry gives the 5th, 50th and 95th percentiles. The floors include the small-sample guard and whole drift allowance. The gate is the larger of the two forms in each draw. The distributions apply to every offset and true difference at the same noise, drift and kept count.

#### Absolute floor

| Noise | Drift | Kept | 1.7B decode (J) | 1.7B prefill (J) | 8B decode (J) | 8B prefill (J) |
| --- | --- | --- | --- | --- | --- | --- |
| Independent | none | 5 | 9.85 / 10.40 / 11.10 | 13.09 / 13.81 / 14.72 | 13.71 / 14.47 / 15.48 | 13.59 / 14.03 / 14.60 |
| Independent | none | 6 | 8.25 / 8.63 / 9.15 | 10.89 / 11.43 / 12.13 | 11.45 / 11.99 / 12.69 | 11.33 / 11.65 / 12.06 |
| Independent | none | 7 | 7.13 / 7.45 / 7.84 | 9.38 / 9.80 / 10.31 | 9.86 / 10.30 / 10.87 | 9.73 / 9.99 / 10.33 |
| Independent | none | 8 | 6.46 / 6.71 / 7.01 | 8.44 / 8.79 / 9.22 | 8.89 / 9.26 / 9.70 | 8.78 / 9.00 / 9.25 |
| Independent | none | 9 | 5.90 / 6.13 / 6.39 | 7.70 / 7.99 / 8.35 | 8.12 / 8.43 / 8.82 | 7.99 / 8.17 / 8.41 |
| Independent | none | 10 | 5.51 / 5.70 / 5.93 | 7.16 / 7.42 / 7.73 | 7.58 / 7.84 / 8.16 | 7.45 / 7.61 / 7.81 |
| Independent | linear | 5 | 9.86 / 10.41 / 11.11 | 13.08 / 13.82 / 14.77 | 13.72 / 14.47 / 15.48 | 13.57 / 14.03 / 14.64 |
| Independent | linear | 6 | 8.25 / 8.65 / 9.16 | 10.90 / 11.43 / 12.06 | 11.45 / 11.99 / 12.71 | 11.34 / 11.65 / 12.05 |
| Independent | linear | 7 | 7.13 / 7.46 / 7.85 | 9.39 / 9.81 / 10.35 | 9.87 / 10.30 / 10.86 | 9.74 / 10.01 / 10.34 |
| Independent | linear | 8 | 6.45 / 6.71 / 7.03 | 8.45 / 8.79 / 9.24 | 8.90 / 9.27 / 9.72 | 8.78 / 9.00 / 9.27 |
| Independent | linear | 9 | 5.90 / 6.13 / 6.40 | 7.70 / 7.99 / 8.35 | 8.13 / 8.43 / 8.80 | 8.00 / 8.19 / 8.41 |
| Independent | linear | 10 | 5.52 / 5.71 / 5.93 | 7.17 / 7.42 / 7.74 | 7.57 / 7.84 / 8.16 | 7.44 / 7.61 / 7.81 |
| Independent | curved | 5 | 9.91 / 10.48 / 11.27 | 13.12 / 13.81 / 14.74 | 13.76 / 14.54 / 15.58 | 13.58 / 14.04 / 14.65 |
| Independent | curved | 6 | 8.30 / 8.70 / 9.23 | 10.91 / 11.44 / 12.14 | 11.48 / 12.06 / 12.79 | 11.32 / 11.64 / 12.05 |
| Independent | curved | 7 | 7.16 / 7.50 / 7.92 | 9.39 / 9.80 / 10.34 | 9.92 / 10.37 / 10.97 | 9.73 / 9.99 / 10.32 |
| Independent | curved | 8 | 6.46 / 6.75 / 7.10 | 8.45 / 8.79 / 9.22 | 8.93 / 9.32 / 9.78 | 8.78 / 9.01 / 9.26 |
| Independent | curved | 9 | 5.92 / 6.16 / 6.46 | 7.69 / 8.00 / 8.37 | 8.17 / 8.49 / 8.86 | 7.99 / 8.18 / 8.40 |
| Independent | curved | 10 | 5.54 / 5.74 / 5.99 | 7.17 / 7.42 / 7.74 | 7.60 / 7.88 / 8.21 | 7.46 / 7.62 / 7.80 |
| AR(1), ρ = 0.5 | none | 5 | 9.79 / 10.28 / 10.95 | 13.02 / 13.67 / 14.64 | 13.64 / 14.31 / 15.29 | 13.53 / 13.95 / 14.55 |
| AR(1), ρ = 0.5 | none | 6 | 8.20 / 8.55 / 9.11 | 10.85 / 11.31 / 11.99 | 11.38 / 11.85 / 12.56 | 11.28 / 11.56 / 11.99 |
| AR(1), ρ = 0.5 | none | 7 | 7.07 / 7.37 / 7.82 | 9.30 / 9.69 / 10.25 | 9.80 / 10.20 / 10.76 | 9.70 / 9.94 / 10.27 |
| AR(1), ρ = 0.5 | none | 8 | 6.39 / 6.64 / 6.97 | 8.37 / 8.71 / 9.17 | 8.84 / 9.17 / 9.64 | 8.73 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | none | 9 | 5.84 / 6.06 / 6.37 | 7.62 / 7.92 / 8.30 | 8.05 / 8.34 / 8.75 | 7.96 / 8.13 / 8.38 |
| AR(1), ρ = 0.5 | none | 10 | 5.46 / 5.64 / 5.92 | 7.10 / 7.34 / 7.69 | 7.51 / 7.77 / 8.11 | 7.41 / 7.56 / 7.78 |
| AR(1), ρ = 0.5 | linear | 5 | 9.81 / 10.31 / 11.04 | 13.04 / 13.69 / 14.65 | 13.64 / 14.32 / 15.35 | 13.55 / 13.95 / 14.56 |
| AR(1), ρ = 0.5 | linear | 6 | 8.20 / 8.56 / 9.09 | 10.84 / 11.31 / 11.95 | 11.39 / 11.87 / 12.61 | 11.28 / 11.57 / 12.02 |
| AR(1), ρ = 0.5 | linear | 7 | 7.08 / 7.37 / 7.79 | 9.30 / 9.69 / 10.26 | 9.79 / 10.20 / 10.79 | 9.69 / 9.94 / 10.30 |
| AR(1), ρ = 0.5 | linear | 8 | 6.40 / 6.65 / 6.99 | 8.39 / 8.71 / 9.15 | 8.84 / 9.18 / 9.67 | 8.75 / 8.94 / 9.24 |
| AR(1), ρ = 0.5 | linear | 9 | 5.85 / 6.06 / 6.37 | 7.63 / 7.91 / 8.29 | 8.05 / 8.35 / 8.78 | 7.95 / 8.14 / 8.38 |
| AR(1), ρ = 0.5 | linear | 10 | 5.46 / 5.65 / 5.91 | 7.10 / 7.34 / 7.68 | 7.51 / 7.77 / 8.11 | 7.42 / 7.57 / 7.80 |
| AR(1), ρ = 0.5 | curved | 5 | 9.86 / 10.37 / 11.17 | 12.99 / 13.67 / 14.57 | 13.66 / 14.42 / 15.51 | 13.55 / 13.95 / 14.53 |
| AR(1), ρ = 0.5 | curved | 6 | 8.22 / 8.62 / 9.25 | 10.86 / 11.33 / 11.97 | 11.41 / 11.92 / 12.71 | 11.28 / 11.58 / 11.99 |
| AR(1), ρ = 0.5 | curved | 7 | 7.11 / 7.43 / 7.92 | 9.32 / 9.69 / 10.27 | 9.81 / 10.24 / 10.94 | 9.70 / 9.93 / 10.28 |
| AR(1), ρ = 0.5 | curved | 8 | 6.43 / 6.69 / 7.12 | 8.39 / 8.70 / 9.16 | 8.86 / 9.23 / 9.80 | 8.74 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | curved | 9 | 5.86 / 6.10 / 6.47 | 7.63 / 7.91 / 8.31 | 8.07 / 8.39 / 8.87 | 7.95 / 8.12 / 8.38 |
| AR(1), ρ = 0.5 | curved | 10 | 5.48 / 5.69 / 5.99 | 7.10 / 7.34 / 7.68 | 7.53 / 7.80 / 8.23 | 7.41 / 7.57 / 7.80 |

#### Comparative floor

| Noise | Drift | Kept | 1.7B decode (J) | 1.7B prefill (J) | 8B decode (J) | 8B prefill (J) |
| --- | --- | --- | --- | --- | --- | --- |
| Independent | none | 5 | 3.57 / 4.15 / 4.94 | 4.15 / 4.91 / 5.96 | 4.09 / 4.86 / 5.94 | 4.67 / 5.13 / 5.73 |
| Independent | none | 6 | 3.14 / 3.58 / 4.12 | 3.59 / 4.18 / 4.93 | 3.61 / 4.22 / 5.00 | 4.05 / 4.40 / 4.84 |
| Independent | none | 7 | 2.83 / 3.20 / 3.64 | 3.23 / 3.74 / 4.33 | 3.29 / 3.78 / 4.42 | 3.64 / 3.92 / 4.26 |
| Independent | none | 8 | 2.63 / 2.95 / 3.29 | 3.03 / 3.42 / 3.90 | 3.09 / 3.49 / 4.00 | 3.37 / 3.61 / 3.90 |
| Independent | none | 9 | 2.49 / 2.76 / 3.08 | 2.86 / 3.19 / 3.58 | 2.92 / 3.27 / 3.68 | 3.17 / 3.38 / 3.63 |
| Independent | none | 10 | 2.39 / 2.61 / 2.89 | 2.71 / 3.00 / 3.38 | 2.80 / 3.10 / 3.46 | 3.02 / 3.20 / 3.42 |
| Independent | linear | 5 | 3.58 / 4.16 / 4.91 | 4.15 / 4.92 / 5.87 | 4.10 / 4.90 / 5.95 | 4.65 / 5.13 / 5.74 |
| Independent | linear | 6 | 3.14 / 3.56 / 4.13 | 3.60 / 4.20 / 4.95 | 3.60 / 4.22 / 4.99 | 4.03 / 4.39 / 4.85 |
| Independent | linear | 7 | 2.84 / 3.19 / 3.62 | 3.27 / 3.74 / 4.34 | 3.29 / 3.81 / 4.40 | 3.64 / 3.93 / 4.29 |
| Independent | linear | 8 | 2.63 / 2.94 / 3.31 | 3.04 / 3.42 / 3.90 | 3.08 / 3.50 / 4.01 | 3.36 / 3.61 / 3.91 |
| Independent | linear | 9 | 2.50 / 2.76 / 3.06 | 2.86 / 3.20 / 3.61 | 2.91 / 3.26 / 3.70 | 3.18 / 3.38 / 3.62 |
| Independent | linear | 10 | 2.39 / 2.61 / 2.87 | 2.70 / 3.02 / 3.36 | 2.78 / 3.11 / 3.47 | 3.03 / 3.20 / 3.42 |
| Independent | curved | 5 | 3.59 / 4.18 / 4.93 | 4.15 / 4.93 / 5.97 | 4.07 / 4.88 / 5.90 | 4.67 / 5.15 / 5.76 |
| Independent | curved | 6 | 3.12 / 3.58 / 4.15 | 3.62 / 4.19 / 4.91 | 3.62 / 4.22 / 4.96 | 4.03 / 4.40 / 4.84 |
| Independent | curved | 7 | 2.85 / 3.20 / 3.64 | 3.28 / 3.75 / 4.31 | 3.30 / 3.80 / 4.42 | 3.63 / 3.93 / 4.28 |
| Independent | curved | 8 | 2.64 / 2.95 / 3.29 | 3.05 / 3.43 / 3.90 | 3.07 / 3.49 / 3.98 | 3.37 / 3.62 / 3.91 |
| Independent | curved | 9 | 2.49 / 2.76 / 3.07 | 2.86 / 3.20 / 3.61 | 2.92 / 3.26 / 3.69 | 3.18 / 3.38 / 3.63 |
| Independent | curved | 10 | 2.40 / 2.61 / 2.87 | 2.71 / 3.01 / 3.38 | 2.79 / 3.10 / 3.47 | 3.03 / 3.20 / 3.41 |
| AR(1), ρ = 0.5 | none | 5 | 3.46 / 3.87 / 4.42 | 3.95 / 4.53 / 5.28 | 3.89 / 4.49 / 5.27 | 4.54 / 4.89 / 5.36 |
| AR(1), ρ = 0.5 | none | 6 | 3.00 / 3.32 / 3.73 | 3.43 / 3.88 / 4.44 | 3.42 / 3.88 / 4.46 | 3.94 / 4.20 / 4.53 |
| AR(1), ρ = 0.5 | none | 7 | 2.72 / 2.98 / 3.30 | 3.10 / 3.45 / 3.87 | 3.12 / 3.49 / 3.93 | 3.54 / 3.75 / 4.02 |
| AR(1), ρ = 0.5 | none | 8 | 2.54 / 2.76 / 3.02 | 2.88 / 3.17 / 3.54 | 2.93 / 3.23 / 3.58 | 3.28 / 3.46 / 3.68 |
| AR(1), ρ = 0.5 | none | 9 | 2.40 / 2.59 / 2.82 | 2.71 / 2.96 / 3.26 | 2.78 / 3.05 / 3.34 | 3.09 / 3.25 / 3.42 |
| AR(1), ρ = 0.5 | none | 10 | 2.29 / 2.46 / 2.65 | 2.59 / 2.80 / 3.08 | 2.66 / 2.88 / 3.15 | 2.94 / 3.07 / 3.24 |
| AR(1), ρ = 0.5 | linear | 5 | 3.42 / 3.86 / 4.42 | 3.95 / 4.54 / 5.27 | 3.89 / 4.48 / 5.28 | 4.55 / 4.89 / 5.34 |
| AR(1), ρ = 0.5 | linear | 6 | 3.00 / 3.31 / 3.72 | 3.42 / 3.87 / 4.40 | 3.42 / 3.87 / 4.44 | 3.93 / 4.20 / 4.55 |
| AR(1), ρ = 0.5 | linear | 7 | 2.72 / 2.98 / 3.30 | 3.10 / 3.44 / 3.89 | 3.14 / 3.49 / 3.94 | 3.55 / 3.75 / 4.02 |
| AR(1), ρ = 0.5 | linear | 8 | 2.54 / 2.76 / 3.04 | 2.88 / 3.17 / 3.52 | 2.93 / 3.23 / 3.59 | 3.28 / 3.46 / 3.68 |
| AR(1), ρ = 0.5 | linear | 9 | 2.39 / 2.58 / 2.81 | 2.71 / 2.97 / 3.27 | 2.77 / 3.04 / 3.34 | 3.09 / 3.25 / 3.43 |
| AR(1), ρ = 0.5 | linear | 10 | 2.30 / 2.45 / 2.65 | 2.58 / 2.79 / 3.05 | 2.64 / 2.88 / 3.14 | 2.94 / 3.08 / 3.23 |
| AR(1), ρ = 0.5 | curved | 5 | 3.44 / 3.85 / 4.44 | 3.95 / 4.54 / 5.31 | 3.89 / 4.51 / 5.31 | 4.55 / 4.90 / 5.35 |
| AR(1), ρ = 0.5 | curved | 6 | 3.00 / 3.33 / 3.72 | 3.43 / 3.86 / 4.38 | 3.40 / 3.85 / 4.43 | 3.93 / 4.20 / 4.54 |
| AR(1), ρ = 0.5 | curved | 7 | 2.72 / 2.98 / 3.28 | 3.12 / 3.47 / 3.89 | 3.12 / 3.49 / 3.93 | 3.54 / 3.75 / 4.03 |
| AR(1), ρ = 0.5 | curved | 8 | 2.54 / 2.75 / 3.03 | 2.88 / 3.17 / 3.52 | 2.91 / 3.22 / 3.58 | 3.28 / 3.46 / 3.68 |
| AR(1), ρ = 0.5 | curved | 9 | 2.40 / 2.59 / 2.82 | 2.71 / 2.97 / 3.27 | 2.77 / 3.03 / 3.36 | 3.09 / 3.25 / 3.44 |
| AR(1), ρ = 0.5 | curved | 10 | 2.29 / 2.45 / 2.65 | 2.59 / 2.81 / 3.07 | 2.65 / 2.88 / 3.14 | 2.94 / 3.07 / 3.23 |

#### Floor gate

| Noise | Drift | Kept | 1.7B decode (J) | 1.7B prefill (J) | 8B decode (J) | 8B prefill (J) |
| --- | --- | --- | --- | --- | --- | --- |
| Independent | none | 5 | 9.85 / 10.40 / 11.10 | 13.09 / 13.81 / 14.72 | 13.71 / 14.47 / 15.48 | 13.59 / 14.03 / 14.60 |
| Independent | none | 6 | 8.25 / 8.63 / 9.15 | 10.89 / 11.43 / 12.13 | 11.45 / 11.99 / 12.69 | 11.33 / 11.65 / 12.06 |
| Independent | none | 7 | 7.13 / 7.45 / 7.84 | 9.38 / 9.80 / 10.31 | 9.86 / 10.30 / 10.87 | 9.73 / 9.99 / 10.33 |
| Independent | none | 8 | 6.46 / 6.71 / 7.01 | 8.44 / 8.79 / 9.22 | 8.89 / 9.26 / 9.70 | 8.78 / 9.00 / 9.25 |
| Independent | none | 9 | 5.90 / 6.13 / 6.39 | 7.70 / 7.99 / 8.35 | 8.12 / 8.43 / 8.82 | 7.99 / 8.17 / 8.41 |
| Independent | none | 10 | 5.51 / 5.70 / 5.93 | 7.16 / 7.42 / 7.73 | 7.58 / 7.84 / 8.16 | 7.45 / 7.61 / 7.81 |
| Independent | linear | 5 | 9.86 / 10.41 / 11.11 | 13.08 / 13.82 / 14.77 | 13.72 / 14.47 / 15.48 | 13.57 / 14.03 / 14.64 |
| Independent | linear | 6 | 8.25 / 8.65 / 9.16 | 10.90 / 11.43 / 12.06 | 11.45 / 11.99 / 12.71 | 11.34 / 11.65 / 12.05 |
| Independent | linear | 7 | 7.13 / 7.46 / 7.85 | 9.39 / 9.81 / 10.35 | 9.87 / 10.30 / 10.86 | 9.74 / 10.01 / 10.34 |
| Independent | linear | 8 | 6.45 / 6.71 / 7.03 | 8.45 / 8.79 / 9.24 | 8.90 / 9.27 / 9.72 | 8.78 / 9.00 / 9.27 |
| Independent | linear | 9 | 5.90 / 6.13 / 6.40 | 7.70 / 7.99 / 8.35 | 8.13 / 8.43 / 8.80 | 8.00 / 8.19 / 8.41 |
| Independent | linear | 10 | 5.52 / 5.71 / 5.93 | 7.17 / 7.42 / 7.74 | 7.57 / 7.84 / 8.16 | 7.44 / 7.61 / 7.81 |
| Independent | curved | 5 | 9.91 / 10.48 / 11.27 | 13.12 / 13.81 / 14.74 | 13.76 / 14.54 / 15.58 | 13.58 / 14.04 / 14.65 |
| Independent | curved | 6 | 8.30 / 8.70 / 9.23 | 10.91 / 11.44 / 12.14 | 11.48 / 12.06 / 12.79 | 11.32 / 11.64 / 12.05 |
| Independent | curved | 7 | 7.16 / 7.50 / 7.92 | 9.39 / 9.80 / 10.34 | 9.92 / 10.37 / 10.97 | 9.73 / 9.99 / 10.32 |
| Independent | curved | 8 | 6.46 / 6.75 / 7.10 | 8.45 / 8.79 / 9.22 | 8.93 / 9.32 / 9.78 | 8.78 / 9.01 / 9.26 |
| Independent | curved | 9 | 5.92 / 6.16 / 6.46 | 7.69 / 8.00 / 8.37 | 8.17 / 8.49 / 8.86 | 7.99 / 8.18 / 8.40 |
| Independent | curved | 10 | 5.54 / 5.74 / 5.99 | 7.17 / 7.42 / 7.74 | 7.60 / 7.88 / 8.21 | 7.46 / 7.62 / 7.80 |
| AR(1), ρ = 0.5 | none | 5 | 9.79 / 10.28 / 10.95 | 13.02 / 13.67 / 14.64 | 13.64 / 14.31 / 15.29 | 13.53 / 13.95 / 14.55 |
| AR(1), ρ = 0.5 | none | 6 | 8.20 / 8.55 / 9.11 | 10.85 / 11.31 / 11.99 | 11.38 / 11.85 / 12.56 | 11.28 / 11.56 / 11.99 |
| AR(1), ρ = 0.5 | none | 7 | 7.07 / 7.37 / 7.82 | 9.30 / 9.69 / 10.25 | 9.80 / 10.20 / 10.76 | 9.70 / 9.94 / 10.27 |
| AR(1), ρ = 0.5 | none | 8 | 6.39 / 6.64 / 6.97 | 8.37 / 8.71 / 9.17 | 8.84 / 9.17 / 9.64 | 8.73 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | none | 9 | 5.84 / 6.06 / 6.37 | 7.62 / 7.92 / 8.30 | 8.05 / 8.34 / 8.75 | 7.96 / 8.13 / 8.38 |
| AR(1), ρ = 0.5 | none | 10 | 5.46 / 5.64 / 5.92 | 7.10 / 7.34 / 7.69 | 7.51 / 7.77 / 8.11 | 7.41 / 7.56 / 7.78 |
| AR(1), ρ = 0.5 | linear | 5 | 9.81 / 10.31 / 11.04 | 13.04 / 13.69 / 14.65 | 13.64 / 14.32 / 15.35 | 13.55 / 13.95 / 14.56 |
| AR(1), ρ = 0.5 | linear | 6 | 8.20 / 8.56 / 9.09 | 10.84 / 11.31 / 11.95 | 11.39 / 11.87 / 12.61 | 11.28 / 11.57 / 12.02 |
| AR(1), ρ = 0.5 | linear | 7 | 7.08 / 7.37 / 7.79 | 9.30 / 9.69 / 10.26 | 9.79 / 10.20 / 10.79 | 9.69 / 9.94 / 10.30 |
| AR(1), ρ = 0.5 | linear | 8 | 6.40 / 6.65 / 6.99 | 8.39 / 8.71 / 9.15 | 8.84 / 9.18 / 9.67 | 8.75 / 8.94 / 9.24 |
| AR(1), ρ = 0.5 | linear | 9 | 5.85 / 6.06 / 6.37 | 7.63 / 7.91 / 8.29 | 8.05 / 8.35 / 8.78 | 7.95 / 8.14 / 8.38 |
| AR(1), ρ = 0.5 | linear | 10 | 5.46 / 5.65 / 5.91 | 7.10 / 7.34 / 7.68 | 7.51 / 7.77 / 8.11 | 7.42 / 7.57 / 7.80 |
| AR(1), ρ = 0.5 | curved | 5 | 9.86 / 10.37 / 11.17 | 12.99 / 13.67 / 14.57 | 13.66 / 14.42 / 15.51 | 13.55 / 13.95 / 14.53 |
| AR(1), ρ = 0.5 | curved | 6 | 8.22 / 8.62 / 9.25 | 10.86 / 11.33 / 11.97 | 11.41 / 11.92 / 12.71 | 11.28 / 11.58 / 11.99 |
| AR(1), ρ = 0.5 | curved | 7 | 7.11 / 7.43 / 7.92 | 9.32 / 9.69 / 10.27 | 9.81 / 10.24 / 10.94 | 9.70 / 9.93 / 10.28 |
| AR(1), ρ = 0.5 | curved | 8 | 6.43 / 6.69 / 7.12 | 8.39 / 8.70 / 9.16 | 8.86 / 9.23 / 9.80 | 8.74 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | curved | 9 | 5.86 / 6.10 / 6.47 | 7.63 / 7.91 / 8.31 | 8.07 / 8.39 / 8.87 | 7.95 / 8.12 / 8.38 |
| AR(1), ρ = 0.5 | curved | 10 | 5.48 / 5.69 / 5.99 | 7.10 / 7.34 / 7.68 | 7.53 / 7.80 / 8.23 | 7.41 / 7.57 / 7.80 |

### Dominance branches

The Branch A column gives the share of draws in branch A. Branch change gives the share of disjoint draw pairs with different branches. The rates apply to every offset and true difference at the same noise, drift and kept count. The branch-change range covers only the three tested splits, and under AR(1) Branch A crosses 50% between the half-local and all-local splits.

| Noise | Drift | Kept | Branch A range (%) | Branch change range (%) |
| --- | --- | --- | --- | --- |
| Independent | none | 5 | 0.00–49.00 | 0.00–51.20 |
| Independent | none | 6 | 0.00–45.90 | 0.00–48.20 |
| Independent | none | 7 | 0.00–46.55 | 0.00–48.50 |
| Independent | none | 8 | 0.00–46.00 | 0.00–48.60 |
| Independent | none | 9 | 0.00–48.85 | 0.00–50.50 |
| Independent | none | 10 | 0.00–44.70 | 0.00–51.00 |
| Independent | linear | 5 | 0.00–49.25 | 0.00–49.90 |
| Independent | linear | 6 | 0.00–45.05 | 0.00–51.70 |
| Independent | linear | 7 | 0.00–43.30 | 0.00–50.20 |
| Independent | linear | 8 | 0.00–45.25 | 0.00–52.10 |
| Independent | linear | 9 | 0.00–46.90 | 0.00–51.40 |
| Independent | linear | 10 | 0.00–46.55 | 0.00–48.90 |
| Independent | curved | 5 | 0.00–46.80 | 0.00–47.20 |
| Independent | curved | 6 | 0.00–43.70 | 0.00–48.60 |
| Independent | curved | 7 | 0.00–46.10 | 0.00–48.60 |
| Independent | curved | 8 | 0.00–45.90 | 0.00–48.00 |
| Independent | curved | 9 | 0.00–45.80 | 0.00–49.60 |
| Independent | curved | 10 | 0.00–46.85 | 0.00–50.90 |
| AR(1), ρ = 0.5 | none | 5 | 0.00–88.50 | 0.00–38.00 |
| AR(1), ρ = 0.5 | none | 6 | 0.00–89.05 | 0.00–39.90 |
| AR(1), ρ = 0.5 | none | 7 | 0.05–91.75 | 0.10–39.90 |
| AR(1), ρ = 0.5 | none | 8 | 0.05–93.30 | 0.10–41.80 |
| AR(1), ρ = 0.5 | none | 9 | 0.00–93.10 | 0.00–38.80 |
| AR(1), ρ = 0.5 | none | 10 | 0.00–94.55 | 0.00–43.00 |
| AR(1), ρ = 0.5 | linear | 5 | 0.00–88.60 | 0.00–37.90 |
| AR(1), ρ = 0.5 | linear | 6 | 0.05–90.25 | 0.10–38.20 |
| AR(1), ρ = 0.5 | linear | 7 | 0.05–91.10 | 0.10–39.70 |
| AR(1), ρ = 0.5 | linear | 8 | 0.00–92.65 | 0.00–39.20 |
| AR(1), ρ = 0.5 | linear | 9 | 0.00–93.60 | 0.00–38.60 |
| AR(1), ρ = 0.5 | linear | 10 | 0.05–94.85 | 0.10–41.20 |
| AR(1), ρ = 0.5 | curved | 5 | 0.05–87.40 | 0.10–37.70 |
| AR(1), ρ = 0.5 | curved | 6 | 0.05–91.30 | 0.10–41.30 |
| AR(1), ρ = 0.5 | curved | 7 | 0.00–91.05 | 0.00–39.10 |
| AR(1), ρ = 0.5 | curved | 8 | 0.05–92.65 | 0.10–44.40 |
| AR(1), ρ = 0.5 | curved | 9 | 0.00–92.55 | 0.00–42.90 |
| AR(1), ρ = 0.5 | curved | 10 | 0.05–94.70 | 0.10–43.80 |

### Coverage and outcome words

Each coverage entry gives coverage of m ± h and m ± (h + B), in that order, against the corresponding assumed floor-cell mean. Each contrast entry gives the rates of *not estimable*, *not resolvable*, *unresolved* and *direction supported*, in that order. The true difference column is a multiple of the printed gate for each phase.

The grid gave only *not resolvable* and *direction supported*.

#### Independent, no drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 11.00 / 0.00 / 89.00 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 6 | 2 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 64.55 / 0.00 / 35.45 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.15 / 0.00 / 99.85 | 0.00 / 88.05 / 0.00 / 11.95 |
| 8 | 1.5 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, no drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 3.20 / 0.00 / 96.80 | 0.00 / 99.80 / 0.00 / 0.20 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 25.45 / 0.00 / 74.55 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 | 0.00 / 80.60 / 0.00 / 19.40 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, no drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 1.10 / 0.00 / 98.90 | 0.00 / 99.75 / 0.00 / 0.25 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 99.95 / 0.00 / 0.05 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 5.45 / 0.00 / 94.55 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.00 / 0.00 / 29.00 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, linear drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 10.30 / 0.00 / 89.70 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 2 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 65.10 / 0.00 / 34.90 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.20 / 0.00 / 99.80 | 0.00 / 87.45 / 0.00 / 12.55 |
| 8 | 1.5 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, linear drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 3.25 / 0.00 / 96.75 | 0.00 / 99.95 / 0.00 / 0.05 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 26.65 / 0.00 / 73.35 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 80.35 / 0.00 / 19.65 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, linear drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.65 / 0.00 / 99.35 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 5.80 / 0.00 / 94.20 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.05 / 0.00 / 28.95 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, curved drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 11.20 / 0.00 / 88.80 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 72.80 / 0.00 / 27.20 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.25 / 0.00 / 99.75 | 0.00 / 87.60 / 0.00 / 12.40 |
| 8 | 1.5 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.10 / 0.00 / 99.90 |
| 9 | 1.5 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, curved drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 4.50 / 0.00 / 95.50 | 0.00 / 99.85 / 0.00 / 0.15 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 32.60 / 0.00 / 67.40 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 80.30 / 0.00 / 19.70 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.10 / 0.00 / 99.90 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### Independent, curved drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 2.00 / 0.00 / 98.00 | 0.00 / 99.70 / 0.00 / 0.30 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 8.75 / 0.00 / 91.25 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.60 / 0.00 / 28.40 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, no drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 5.70 / 0.00 / 94.30 | 0.00 / 99.95 / 0.00 / 0.05 |
| 5 | 2 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 53.35 / 0.00 / 46.65 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.30 / 0.00 / 99.70 | 0.00 / 80.95 / 0.00 / 19.05 |
| 8 | 1.5 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.10 / 0.00 / 99.90 |
| 9 | 1.5 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, no drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 1.85 / 0.00 / 98.15 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 16.90 / 0.00 / 83.10 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 70.00 / 0.00 / 30.00 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, no drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.75 / 0.00 / 99.25 | 0.00 / 99.70 / 0.00 / 0.30 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 99.95 / 0.00 / 0.05 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 2.85 / 0.00 / 97.15 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 59.10 / 0.00 / 40.90 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, linear drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 6.50 / 0.00 / 93.50 | 0.00 / 99.95 / 0.00 / 0.05 |
| 5 | 2 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 53.25 / 0.00 / 46.75 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.30 / 0.00 / 99.70 | 0.00 / 80.90 / 0.00 / 19.10 |
| 8 | 1.5 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, linear drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 2.35 / 0.00 / 97.65 | 0.00 / 99.85 / 0.00 / 0.15 |
| 5 | 2 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 16.60 / 0.00 / 83.40 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.65 / 0.00 / 28.35 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, linear drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.90 / 0.00 / 99.10 | 0.00 / 99.70 / 0.00 / 0.30 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 3.95 / 0.00 / 96.05 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 59.85 / 0.00 / 40.15 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, curved drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 10.10 / 0.00 / 89.90 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 58.50 / 0.00 / 41.50 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.35 / 0.00 / 99.65 | 0.00 / 80.50 / 0.00 / 19.50 |
| 8 | 1.5 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, curved drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 4.10 / 0.00 / 95.90 | 0.00 / 99.80 / 0.00 / 0.20 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 23.50 / 0.00 / 76.50 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.15 / 0.00 / 99.85 | 0.00 / 71.25 / 0.00 / 28.75 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

#### AR(1), ρ = 0.5, curved drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 1.45 / 0.00 / 98.55 | 0.00 / 99.65 / 0.00 / 0.35 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 6.30 / 0.00 / 93.70 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 59.80 / 0.00 / 40.20 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

<!-- RL-246 §1.0 items 1 and 4 and §7.4: Appendix L is PR #1018's (merge 5756edaf1), brought into this file by the
condensation PR (lead, round 2 on PR #1030) from docs/paper/paper1/drafts/appendix-L-operating-characteristics.md,
byte for byte except that each of its 27 heading lines has one more "#", so that its top heading sits at this
file's appendix level; the drafts file stays as the generator's standalone output
(scripts/p1_operating_characteristics.py --format markdown). Appendix M (the looks, RL-230 §3.1) is not reserved
because no look is in. -->

## Supplementary figures

{{FILL: P1-BY-FIG-S1 | image line for Supplementary Figure S1, alt text "Figure S1. Held-out energy at the rest boundary." and path figures/fig-s1-h1-rest.pdf, once the released figure is placed}}

*Figure S1. H1 for the rest, the residual boundary of Section 7.2: each held-out model's measured energy per
decode forward pass against the envelopes of the three committed lines, with its word and the
active-or-resident answer (Table 9). The dense held-out models include Llama-3.3-70B† (deviation
BY-BLIND-1; Section 8.3).*

{{FILL: P1-BY-FIG-S2 | image line for Supplementary Figure S2, alt text "Figure S2. H1 log ratios of the held-out models." and path figures/fig-c-log-ratios.pdf, once the released figure is placed}}

*Figure S2. H1 log ratios, ln(e_measured/e_predicted), of each held-out model under the bytes, resident and
time lines, at the three boundaries (Table 9). A log ratio compares the measured value with the line's central
prediction. The interval endpoints in Table 9 determine overlap and the direction of any miss. A log ratio is
undefined when either energy is not positive.*
<!-- Lead, round 3 (2026-12-04 10:10 PST; review of PR #1005, finding 3): the H1 rest panel and the log
ratios are supplementary, as the merged figure pipeline (PR #1000) and build expect. Each FILL becomes its
image line when the released figure is placed; the build then appends the .caption.md sidecar
(fig-s1-h1-rest.caption.md, fig-c-log-ratios.caption.md) to the authored caption. Until then a draft build
prints each caption as a pending figure. This section follows the lettered appendices so that the build
places it in the supplement. S2's second and third sentences are review sol-review-pr1005r2-1204 R6's
replacement (lead, round 5, 2026-12-04 14:30). -->
