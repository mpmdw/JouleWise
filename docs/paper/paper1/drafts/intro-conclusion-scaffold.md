<!--
SCAFFOLD FOR ED. NOT MANUSCRIPT TEXT AND NOT A FILL SOURCE.
Written 2026-12-04 by an Opus 5.5 writer seat (Paper 1 gap survey, task 1). Ed owns the final introduction and
conclusion (RUN_STATE item 256b, E3). This file changes nothing in paper1.md. build_fill_index.py scans only
paper1.md and variants/tier*.md, so every {{FILL: ...}} below names an existing manuscript id and adds no site.
-->

# Paper 1 introduction and conclusion: a scaffold for Ed

4 December 2026 · Opus 5.5 writer seat · manuscript `docs/paper/paper1/paper1.md` at main `1e77a4f71` (Paper 1
unchanged since the gap survey's `e8ebbb1dd`, so its `P:` line numbers hold) · rulings `audit/2026-11-10-fable` at
`64a14f5de`

**What this is.** Two complete candidate introductions (sections 1 and 2), one conclusion skeleton with reserved
sentences (section 3), the reserved look sentences that may not go in the conclusion (section 4), the choices left to
Ed (section 5) and an adoption checklist (section 6). It answers task 1 of the Paper 1 gap survey: "Give Ed a two-scale
introduction and conclusion scaffold."

**Blind status of the writer.** Blind to every BYTES held-out value, fit-set energy and fitted line, and to every
output of the instrument and control looks. I read Paper 1's public text, including Part 1's released results, the
ruling log, the research lead's framing note behind PR #948, the gap survey, and commit and PR metadata. I opened
no file under `docs/bytes/stage1/` or any custody, energy, transcript, key or sealed source.

**How to read the markers.**

- `[§4.1]`, `[App. C, Short prefill]`, `[RL-201 §3.1]`: the source of the claim before it. On adoption, convert to
  "(Section 4.1)" or delete. `P:n` is a line of `paper1.md` at `1e77a4f71`; `RLD:n` a line of the ruling log at `64a14f5de`.
- `{{FILL: <id> | …}}`: an existing manuscript slot, copied with its id and gloss unchanged.
- `⟨…⟩`: a field or sentence rendered later from the record or ruling named beside it. It is not a FILL id.
- `‹KEEP …›`: a sentence that stays verbatim in `paper1.md` because a fill checker pins it. It is cited here by line,
  not copied.
- `⟦F⟧`: the sentence carries choice F of section 5 (the "first" claim).

No result number appears in this file. Design facts (model names, token counts, dates) appear only where the paper
already states them.

## 0. The framing used

Ed's framing of 22 November, applied in PR #948, is used throughout: Paper 1 tests what a laptop's own power records,
each roughly a tenth of a second long, can attribute to the structure of an LLM request. It takes one case at each of
two scales.

| | Part 1 (Sections 4 to 6) | Part 2, BYTES (Section 7) |
|---|---|---|
| Structure | the two phases of one request, prefill and decode [§1.1] | what sets energy per decode pass: bytes read, resident size or time [§7.1] |
| Against one record | spans records: each reported phase has at least three records of support [§4.1] | finer than any record: which weights one token reads [§7.1] |
| How energy is attributed | time-overlap assignment: each record's energy goes to a phase in proportion to its overlap [§4.1] | across-model prediction: rival lines fixed on three dense models predict seven held-out models [§7.2; §7.3] |
| What is printed | interval, attribution floor, detection floor, dominance ratio [§4.3 to §4.6] | H1 word per held-out model and boundary, active-or-resident answer, H2 fits [§7.3] |
| The deciding contrast | 1.7B against 8B in each phase, under the claims ladder [§4.8] | the three mixture-of-experts models, which read far fewer bytes than they hold [§7.1] |
| What protects it | registration, blinding to a recorded release, registered replication, independent recomputation [§5.4 to §5.7] | registration, secret factors, withheld held-out rows, lines committed before any held-out energy was unblinded, independent twin [§7.3; RL-201 §3.1] |

Three limits on the framing:

1. The framing is motivation, not a fifth contribution. No title may present "attributing energy to workload structure"
   as an achievement (research-lead design note of 22 November, §§1.1 and 1.4, applied in PR #948).
2. The paper did not test structure finer than a record inside one model [§1.4; §9, BYTES].
3. "First" is a priority claim that Section 2 does not yet make (choice F).

## 1. Introduction, candidate A: the measurement question first

About 890 words without the markers. Use it in place of the current §1.1 and §1.3. The §1.2 provenance paragraph
(P:95–99) stays in its place (section 6, item 1). The four-quantity list of §1.2 is folded into A.4, and §1.4 into A.8.

**A.1** A laptop's power sensors report one average power for each record of roughly a tenth of a second [§3.1]. A
language-model request has structure at scales around that: two phases, many tokens in each, and for every token the
weights it reads from memory [§1.1; §7.1]. This paper asks what such records can attribute to that structure, and
within what stated limits. ⟦F⟧ To our knowledge it is the first test of that question at this resolution on commodity
hardware: one Apple M3 Max laptop, its own `powermetrics` sampler and an inline USB-C meter [§2.1; §2.2; §3.1; §3.2].

**A.2** A language model generates text one *token*, a short piece of text, at a time. In *prefill* it processes the
whole prompt and computes the first output token. In *decode* it produces each later token with one forward pass,
which reads from memory the weights it uses and the stored keys and values of earlier tokens (the *KV cache*). Prefill
is dominated by arithmetic, decode by memory traffic [§1.1; §2.3].

**A.3** What a record can attribute depends on scale. Structure that spans several records can be divided by time:
each record's energy is assigned to a phase in proportion to its overlap with the phase [§4.1]. Power within a record
is known only as its average, so this is an allocation, and it moves when the phase edge moves [§4.1]. Structure finer
than a record cannot be divided; even a 42-token prefill, shorter than one record, was registered in advance as not
resolvable [§4.1; App. C, Short prefill]. For such structure the testable question is prediction: whether energy
across models follows a count of the structure, by a rule fixed before the energies are seen [§7.1]. The paper takes
one case at each scale.

**A.4** Part 1 takes the coarsest structure, the two phases, at the processor-package rails [§3.1]. The instrument's
limits are reported as results. Each phase energy carries an interval with recorded timing and drift bounds. Beside it
are an *attribution floor*, how far edge timing alone could move one request's assigned energy, and a *detection
floor*, the largest difference the registered estimator allows between runs that do the same thing. The *dominance
ratio* is the factor by which timing uncertainty enlarges that floor [§4.2 to §4.7]. A pre-registered, blinded primary
block measures these quantities for Qwen3-1.7B and Qwen3-8B, with two model contrasts under a claims ladder. A
registered replication repeats the contrasts, and an independent recomputation checks the arithmetic from raw power
records [§4.8; §5.3; §5.4; §5.7; §6].

**A.5** Part 2, BYTES, takes structure that no record can split: what sets energy per decode pass [§7.1]. That energy
might follow the format-derived bytes a pass reads, the bytes the model holds in memory, or the time the pass takes.
On dense models these barely differ, because a dense model reads nearly every weight it holds. Mixture-of-experts
models are the deciding test. They use a few of many expert blocks for each token, so they read far fewer bytes than
they hold [§2.3; §7.1]. Rival lines fitted on three dense models predict seven held-out models, three of them
mixture-of-experts, at three boundaries: the processor rails, the laptop's DC input and the rest of the machine
[§7.2]. Each held-out model receives a registered word saying which line, if any, predicts it. Together the three
mixture-of-experts models give an active-or-resident answer, and a second analysis fits decode power against bandwidth
[§7.3].

**A.6** Both parts were designed so that no answer could be chosen after it was seen [§5.5; §5.6]. In BYTES, energies
were hidden behind secret multiplicative factors and held-out rows were withheld from analysis. The rival lines were
committed before any held-out energy was unblinded, as commit `569591e5` on a protected branch of the project
repository, pushed on 12 November 2026 [§7.3; RL-201 §3.1]. Per-request decode durations of one held-out model,
Llama-3.3-70B, were read before the commitment. No energy was read, and the lines come from the fit set alone [§8.3;
RL-201 §3.2]. An independent twin, written from the registration alone and sharing no code with the analysis, computes
the same tables, which must agree field by field [§7.3].

**A.7** The paper makes four contributions.

1. **A phase-attribution method with explicit limits** for interval-average software power records (Sections 3 and 4;
   Appendix D).
2. **A pre-registered, blinded measurement with a registered replication**: phase energies for two models and two
   primary contrasts under a multiplicity correction and a claims ladder (Sections 5 and 6). The replication's results
   are reported beside the primary block's (Section 6.8).
3. **BYTES, a pre-registered test of what sets decode energy per token across models**, with rival lines committed
   before any held-out energy was unblinded and mixture-of-experts models as the deciding case (Section 7).
   ⟨R-3: one clause on what the released test establishes, at the level its result supports, under the C5 rules of
   section 3⟩
4. **An account of research run by AI agents** under human direction, with its controls and their failures
   (Section 8).

**A.8** All results come from one laptop, one framework and one sampler [§1.4; §9]. Phase attribution is reported
without a measured instrument phase-accounting check [App. C, Phase attribution]. Bytes per token are counts from the
model files, not measured traffic, and routing within a model is not varied [§9, BYTES]. Per-token values are phase
totals divided by a count; no energy is attributed to an individual token, layer or expert [§1.4; §4.3; §7.2].

**A.9** Sections 2 to 5 give related work, the instrument, the method and the registered design. Sections 6 and 7
report Part 1 and BYTES. Sections 8 to 10 cover the automation, the limitations and an outlook on auditing agents with
the same instrument, and Section 11 concludes.

**A.R (optional results preview, choice P; not in the word count).** In Part 1, timing movement did not at least
double every detection floor, so the registered statement that timing attribution dominates the detection floor is not
made [§6.4]. The 8B model used more phase energy than the 1.7B model in both phases. Each contrast was *direction
supported* at claim level L2 under the registered claim gate in one session, and each *replicated* under the
registered definition [§6.5; §6.8]. ⟨R-P2: one sentence on Part 2, written after the fill from the filled §7.5 and
the abstract's `P1-ABS-PART2` sentence, in their registered wording and under the C5 rules; it is not a new FILL site⟩

## 2. Introduction, candidate B: the sparse-model stake first

About 895 words without the markers, counting the shared contributions list. It has the same scope and contributions
as candidate A, so it keeps the pinned strings of section 6, item 2. The difference is the order. Candidate A opens
with the measurement question. Candidate B opens with the reason to ask it.

**B.1** A mixture-of-experts model holds many blocks of expert weights in each layer and uses a few of them for each
token. It therefore reads far fewer bytes per token than it holds in memory [§2.3; §7.1]. Whether its decode energy
follows what it reads or what it holds decides what sparsity saves. If energy follows bytes read, a sparse model's
energy per token is set by its active part. If it follows bytes held, sparsity saves time but not proportionate energy
[§7.1]. A laptop's own power sensors are the cheapest place to ask. But they report one average for each record of
roughly a tenth of a second, and which weights a token reads is structure finer than any record [§3.1; §7.1]. The
energy question therefore needs a measurement question first: what can such records attribute to the structure of a
request? ⟦F⟧ To our knowledge this paper is the first test of that question at this resolution on commodity hardware
[§2.1; §2.2].

**B.2** A language model writes one *token*, a short piece of text, at a time. In *prefill* it processes the prompt
and computes the first output token. In *decode* it produces each later token with one forward pass, which reads from
memory the weights it uses and the stored keys and values of earlier tokens (the *KV cache*) [§1.1]. Prefill is
dominated by arithmetic, decode by memory traffic [§1.1; §2.3].

**B.3** The answer depends on scale, and the paper tests one case at each. Structure that spans records can be divided
by time. Structure finer than a record can only be tested by prediction. The two phases of a request are the first
case. Each record's energy is assigned to a phase in proportion to its time overlap, an allocation that moves when the
phase edge moves [§4.1]. Which weights a token reads is the second case. No record can be split to answer it, but it
can be answered across models, by asking which count, fixed on some models, predicts energy on others [§7.1].

**B.4** Part 1 measures the coarse case and, with it, the instrument. It uses one Apple M3 Max laptop running MLX, at
the processor-package rails reported by `powermetrics` [§3.1]. Every phase energy is printed with an interval, an
attribution floor, a detection floor and a dominance ratio. Together they say how far edge timing and repeatability
limit it [§4.3 to §4.6]. A pre-registered, blinded primary block measures them for Qwen3-1.7B and Qwen3-8B and
compares the two models in each phase. A registered replication repeats the comparison on later days, and an
independent recomputation checks the arithmetic from raw power records [§4.8; §5.3; §5.4; §5.7; §6]. The limit of
scale shows even here. A 42-token prefill, shorter than one record, was registered as not resolvable [§4.1; App. C,
Short prefill].

**B.5** Part 2, BYTES, asks the sparse-model question in its simplest form. Does decode energy per pass follow the
format-derived bytes a pass reads, the model's resident size, or decode time [§7.1]? Three dense models fix one
straight line for each hypothesis. The lines then predict seven held-out models at three boundaries: the processor
rails, the laptop's DC input from an inline USB-C meter, and the rest of the machine [§7.2]. The four dense held-out
models test whether the lines stay straight. The three mixture-of-experts models decide between the hypotheses,
because only there are bytes read and bytes held far apart [§7.1]. Each held-out model receives a registered word. The
mixture-of-experts models together give an active-or-resident answer [§7.3].

**B.6** The rules that give the answer were fixed before it could be seen. Energies were hidden behind secret
multiplicative factors, and held-out rows were withheld until the rival lines were committed. The commitment, commit
`569591e5` on a protected branch of the project repository, was pushed on 12 November 2026, before any held-out energy
was unblinded [§7.3; RL-201 §3.1]. Per-request decode durations of one held-out model, Llama-3.3-70B, were read before
the commitment. No energy was read, and the words are also stated without that model [§7.5; §8.3; RL-201 §3.2]. An
independent twin, written from the registration alone, computes every table beside the analysis, and the two must
agree before release [§7.3].

**B.7** The paper makes four contributions. ‹Use the list of A.7 unchanged. Its item 2 holds two strings pinned by
`fill_check_b6.py`.›

**B.8** All results come from one laptop, one framework and one sampler [§1.4; §9]. Phase attribution is reported
without a measured instrument phase-accounting check [App. C, Phase attribution]. Bytes per token are counts from the
model files, not measured traffic. BYTES varies the model, not the routing of tokens within it [§9, BYTES]. Per-token
values are phase totals divided by a count; no energy is attributed to an individual token, layer or expert [§1.4;
§4.3; §7.2].

**B.9** Sections 2 to 5 give related work, the instrument, the method and the registered design. Sections 6 and 7
report Part 1 and BYTES. Sections 8 to 10 cover the automation, the limitations and an outlook on auditing agents, and
Section 11 concludes.

**B.R (optional results preview, choice P).** Same as A.R.

## 3. Conclusion skeleton

The paragraphs are in order. "Drafted" text is outcome-independent and can stand now. "Reserved" text waits for the
named fill or record. Under RL-230 §3.1 (RLD:28660) the conclusion names neither the instrument look nor the control.
Their sentences are in section 4.

**C1, the question and the two scales (drafted).** We asked what a laptop's own power records, each roughly a tenth
of a second long, can attribute to the structure of an LLM request, and tested one case at each of two scales [§1.1].
Whole phases, which span several records, can be divided by time overlap, within limits that the measurement reports [§4].
Structure finer than any record, such as which weights a decode pass reads, cannot be divided. It can be tested
across models, by predictions committed before the held-out energies were unblinded [§7.1; §7.3].

**C2, Part 1's method and replication (kept).** ‹KEEP P:1967–1971, Ed's existing first paragraph. Its closing
replication clause, which ends "(timing bounds not included).", is pinned verbatim by `fill_check_b6.py` (`S8_NEW`) and
must appear exactly once.›

**C3, the dominance statement (kept).** ‹KEEP P:1978 verbatim, the branch 9.D sentence pinned by `fill_check_b5.py`
(`CONCLUSION_9D`).› P:1980 follows. It is the research lead's interpretive text of 12 November, not a registered
sentence, so Ed may reword it; it should not be strengthened. Its authority is in the comment at P:1981 [§6.3; §6.4].

**C4, the contrasts (kept).** ‹KEEP P:1984 verbatim, the branch 9.C sentence pinned by `fill_check_b5.py`
(`CONCLUSION_9C`). It ends with the fixed sentence "Phase attribution is reported without a measured instrument
phase-accounting check."›

**C5, Part 2's result (reserved).** The slot is copied from P:1987, with the id and gloss unchanged:

> {{FILL: P1-BY-CONCLUSION | one sentence: the H1 words for the MoE models and the active-or-resident answer at rails and DC input, and the primary ε, in the registered wording; with the dense-model sentence}}

Rendering rules for this slot, and for any Part 2 sentence that the introduction borrows (R-3, R-P2):

1. Use the registered wording only. The H1 words are `bytes`, `resident`, `time`, `unresolved` and `neither`. The
   answers are `active`, `resident` and `mixed` [§7.3; §7.5 branches 6.5.W1 to 6.5.A4].
2. Where a boundary's record prints no answer, the slot says "no active-or-resident answer at ⟨boundary⟩". It does
   not report `mixed`, and it does not summarise the available MoE words as an answer [RL-201 §2.2, RLD:24809].
3. The dense-model sentence is mandatory: "Dense held-out models test linearity over the format-derived bytes range;
   their small rival splits do not identify the hypothesis." [App. C, BYTES dense models; §7.1]
4. A zero or sign statement at DC input or rest is made under both the registered and the label-offset interval. If
   they disagree, both are reported and neither is chosen [§7.3, Meter label-offset alternative; §7.5 branch 6.5.H3].
5. The first commitment fills the conclusion. RL-235 §3 confirms there is no second commitment, so RL-201 §4.6's
   two-result form stays unused [RL-201 §4.6 item 4; RL-235 §3].
6. If the sentence names Llama-3.3-70B, mark it † as §7.5's word lists do [RL-201 §3.4; P:1472]. The MoE-only form
   does not name it.
7. Strip the **[BRANCH 9.B]** wrapper after rendering (gap survey §1).

**C6, how the Part 2 answer was protected (drafted, plus one reserved sentence).** The rival lines were committed on 12
November 2026, before any held-out energy was unblinded. They are on a protected branch whose push log, not the
project's own clocks, is the evidence for that order [§7.3; RL-201 §3.1]. Per-request decode durations of one held-out
model had been read before the commitment. No energy had been read [§8.3].
⟨C6-TWIN: one sentence rendered only from the filled `P1-BY-TWIN`. It says whether the analysis and its independent
twin agreed at the registered bar under the corrected comparison program. It names the first comparison's stop and its
attribution to the comparison program and to neither implementation (deviation BY-AGREE-2). Wording follows RL-235 §4
item 2 (RLD:29431) [§7.3; §7.5]. It gives no count that `P1-BY-TWIN` does not print.⟩

**C7, the two scales together (drafted, plus one reserved sentence).** Together the two parts locate the limit the
title asks about. For structure that spans records, a laptop's records can divide energy, and the price of the
division is a set of floors that must be printed with it [§4.4 to §4.6]. For structure finer than a record they cannot
divide energy at all. They can still test rival accounts of where it goes, provided that the accounts are fixed before
the energies are seen and that the models are chosen to separate them [§7.1; §7.3].
⟨C7-R: one sentence linking the Part 2 answer to the sparse-model question of §7.1, per boundary. It uses only the
registered gloss of the kept branch: 6.5.A1 (P:1532–1534), 6.5.A2 (P:1536–1538), 6.5.A3, where no general statement is
made (P:1540–1541), or 6.5.A4 with RL-201 §2.2's form (P:1543–1547). If the rails and the DC input differ, it says both.
It names no mechanism beyond the gloss. The gap survey §5 warns that predictive overlap is not a cause.⟩

**C8, what remains open (drafted).** These are results for one laptop, one framework and one sampler [§9]. The phase
division was not checked by an independent instrument. The transfer of its timing bound from GPU pulses to inference
was not tested [§9; App. C, Phase attribution]. The bytes are counts from the model files, not measured traffic, and
the routing of tokens within a model was not varied [§9, BYTES].

**C9, the close (kept or reworded).** ‹KEEP or reword P:1989–1991: the methods need only interval-average power
records and so apply to other software power counters, and the automation sentence.›
⟨Optional: "Section 10 discusses a further use of the same instrument." It names no look, prints no number and uses
none of RL-230 §3.8's excluded words (RL-230 §3.1).⟩

## 4. Look sentences: not in the conclusion

**Why they are here.** RL-230 §3.1 (RLD:28660): the instrument look's idle-noise figures and the control's prints "do
not go in section 3 or section 6, and the title, the abstract, the contributions of section 1 and the conclusion do not
name them." The lead's brief asked for look sentences in the conclusion skeleton. The ruling governs, so they are
reserved here for the places RL-230 §3.3 assigns (RLD:28680–28689): one paragraph in §10, one sentence in §9, read
events in §5.6 and `P1-AVAIL`, and a new supplement section. The §10 paragraph belongs to the Outlook writer, and
Ed may move it to the end of §6 under RL-230 §3.3's heading rule.

**The date test** [RL-230 §3.4, RLD:28691–28700]:

- **Cutoff:** 2026-12-14 23:59:59 PST (2026-12-15T07:59:59Z), Ed's time, recorded as RUN_STATE item 713.
- **Test:** a look is in if and only if its `PUBLIC.json` is on main at the cutoff, as GitHub's activity log shows.
  Nothing about its numbers enters the test.
- **Two looks, judged separately:** `lm-inst-01` (idle noise) and `lm-ctl-01` (positive control with scripted
  unlogged work). The lower-dose control `lm-ctl-02` is deferred past the first print [RL-231].
- **A look that is in prints, whatever it shows.** The paper waits for the ruling that names its numbers.
- **Moving the cutoff:** only by Ed's words in RUN_STATE, and only for a look whose reservation has not been made.

**Which sentences, by state.** S-1 to S-8 are RL-230 §3.6–§3.7's fixed sentences (RLD:28733–28767). They are named
here, not copied, except for the two short absent and late forms that carry no measured value.

| State at the cutoff | §10 paragraph | §9 | Supplement | §5.6 and `P1-AVAIL` |
|---|---|---|---|---|
| Both in | S-1, S-3, S-4, S-5 with its conditional additions, S-6, S-8 | "The positive control of Supplement ‹n› used the same counters on another model and does not lift this limitation." | S-1, S-2, the applicable sentences, the noise table and the twelve-position control table | each read event with its date; these records are not in this release |
| Idle noise in, control out | S-1, S-3, then S-7's "control alone is out" form | nothing | S-1, S-2, S-3, the noise table | the idle-noise read event |
| Both out | S-7's "neither look is in" form | nothing | none | nothing |
| Control collected and withheld (`ctl01_withheld`) | S-7's `ctl01_withheld` form, with the in or out form for idle noise | nothing | as for idle noise | as for idle noise |
| A read failed after it began | S-7's failed-read form for that look | nothing | as applicable | as applicable |
| Control in, idle noise out | **no ruled form.** S-7 has none for this state. It goes back to the research lead. | | | |

Rules that hold in every state: S-1 comes first whenever any look is in. RL-9's pilot sentence, with its limits, may
stand beside it [RL-230 §3.3]. S-6 always goes with S-4 or S-5. S-8 is required beside the control and allowed
without it [RL-230 §3.7]; §3.3 places it in the §10 paragraph when the control is in.

**The two short fixed forms, verbatim from RL-230 at `64a14f5de` (check against the log before printing):**

- Control alone out (S-7, RLD:28754): S-4's first sentence with "collected" for "ran", then "Its energy had not been
  read when this paper was printed. That it is absent was decided by date, before any of its energy was read."
- A later version that adds an out look (RL-230 §3.4 item 4, RLD:28698): "The ‹idle-noise read / positive control› was
  read on ⟨date⟩, after this paper's print of ⟨date⟩; that the first print reported no number from it was decided by
  date, before any of its energy was read."

**Words Paper 1 does not use about these looks** [RL-230 §3.8, RLD:28774–28784]: any K, S or Q word, statistic or
threshold; "tripwire", "sabotage", "an energy signature"; "detects", "detected", "catches" or a detection rate for the
control or anything else; "detection limit" for this configuration; "pre-registered" or "blinded" without "under a
separate registration"; idle noise beside Table 3's detection floors as if it were the same quantity; that the control
validates phase attribution, counter gain or any Part 1 number.

## 5. Choices for Ed

**T. Title.** The wording is Ed's. The constraints: it names only parts that have a release event in the 5 December
scope record [RL-8; RL-201 §5.5]; it names no look [RL-230 §3.1]; it has no "attribution-limited" subtitle [RL-8];
it uses no tripwire or sabotage phrase [RL-9; RL-230 §3.8]; and it does not present attribution to workload structure
as an achievement (design note §1.1).

| | Title | Note |
|---|---|---|
| T1 | What a Laptop's Power Counters Can Resolve: A Pre-registered, Blinded Measurement of LLM Inference Energy on Apple Silicon | Current title. Names no part and stands in either tier [RL-201 §5.5]. **Recommended.** |
| T2 | What a Laptop's Power Counters Can Resolve: A Pre-registered, Blinded Study of LLM Inference Energy by Phase and by Bytes Read, on Apple Silicon | Option B of the design note. Names both parts, so BYTES must be in the 5 December scope record with its event B. |
| T3 | Can a Laptop's Power Counters See the Structure of an LLM Request? A Pre-registered, Blinded Test on Apple Silicon | Ed's framing, posed as a question. Names no part. |
| T4 | Phases and Bytes: What a Laptop's Tenth-of-a-Second Power Records Can Attribute in LLM Inference | Names both parts, as T2 does. Drops "pre-registered" from the title. |

**I. Which introduction.** I recommend **A**. Its force does not depend on the Part 2 outcome, so it reads the same
under `active`, `resident`, `mixed` and no answer. **B** has the stronger hook, but it leads with the question that
Part 2 answers. If that answer is `mixed` or absent at a boundary, the opening promises more than the paper delivers. If
Ed picks between them after reading the Part 2 result, the §1.2 clause of section 6, item 1 records that he did so.

**F. The "first" claim (⟦F⟧ in A.1 and B.1).**

- (a) "To our knowledge, the first test …" as drafted. This needs Section 2 to show that no earlier work did the same. §2.1
  already cites energy attribution to short code paths at a software counter's update interval (Hähnel et al. [19]),
  and §2.2 cites phase energy measured against a GPU hardware counter [13] or at unspecified boundaries [6]. "First"
  would therefore have to be narrowed to LLM request structure, a sampler of about a tenth of a second and stated
  floors. No fresh literature search has been done, and the gap survey §4 excludes one.
- (b) Drop "first": "This paper tests …".
- (c) Narrow it: "the first pre-registered, blinded test …".

I recommend (b), unless the related-work rewrite (gap survey task 7) lands a comparison that supports (a) or (c).
Separately, "commodity" is the framing's word. The paper's own word is "consumer" (§2.4), and some readers will not
call a 128 GB M3 Max (§3.1) commodity hardware.

**O. The ordering sentence.** The framing's "predictions committed before held-out data were read" is not accurate as
written. One held-out model's per-request decode durations were read before the commitment (deviation BY-BLIND-1)
[§8.3; RL-201 §3.2]. The ruled form is "before any held-out energy was unblinded" [RL-201 §3.1; §7.3], and both
candidates and C6 use it.

**P. A results preview in the introduction.** A.R and B.R state Part 1's released words and reserve one Part 2
sentence. Without them, the introduction ends at the roadmap. A preview must not repeat a pinned sentence verbatim,
because the checkers count exactly one copy (section 6, item 2).

**E. Emphasis.**

- *Part 1 as "instrument validation" or as "the instrument's limits, measured".* §6's heading says validation. §1.4
  and §9 say that no independent instrument checked the phase split, and the gap survey flags the heading as stronger
  than §1.4 permits. Both candidates avoid "validation".
- *The weight of the automation account.* It can stay a contribution, as now, or move to the roadmap only. Either way,
  the AI-use statement names the model families (RUN_STATE 256b, E3).
- *H2 (power against bandwidth) in the introduction.* One clause (candidate A) or none (candidate B).
- *"Structure of a request" or "workload structure".* The abstract uses the first, and the candidates follow it.
- *The §10 pointer in C9.* Include it or not. It may not name a look.

## 6. Adoption checklist

1. **Chronology clause.** RL-47 A-1's standing rule (RLD:2056–2069): §1.2's chronology paragraph (P:95–99) survives in
   substance. Every change to the manuscript adds its own dated clause, including Ed's introduction and conclusion.
   The clause says what the writer could know, for example whether BYTES held-out results had been read.
2. **Strings the fill checkers pin.** Each of these must appear exactly once in `paper1.md`. Rewording one means
   changing its checker in the same PR.
   - §1.3 item 2: "**A pre-registered, blinded measurement with a registered replication**" (P:109) and "The
     replication's results are reported beside the primary block's (Section 6.8)." (P:112). Checker:
     `fill_check_b6.py` `S8_NEW`.
   - §11: the replication clause at P:1971 (`fill_check_b6.py` `S8_NEW`), the branch 9.D sentence at P:1978
     (`fill_check_b5.py` `CONCLUSION_9D`) and the branch 9.C sentence at P:1984 (`CONCLUSION_9C`).
   - These must stay absent (`fill_check_b6.py` `S8_GONE`): "remains blinded", "The replication results remain
     sealed", "with a collected, blinded replication", "no replication result is asserted".
3. **The looks.** Neither look is named in the title, abstract, contributions or conclusion [RL-230 §3.1]. The words of
   section 4 are kept out [RL-230 §3.8].
4. **The title and abstract** name only parts with a release event in the 5 December scope record [RL-8; RL-201 §5.5].
5. **The Part 2 no-answer form** in the abstract and conclusion follows C5 rule 2 [RL-201 §2.2].
6. **Overstatements the gap survey flagged.** Neither candidate contains any of these:
   - "most open models on a laptop are sparse", which has no citation (P:59);
   - "reports no energy per token", although per-token aggregates are printed (P:128);
   - "phases that each span many records", which the 42-token prefill does not (P:1223);
   - lines "drawn through" the fit points, which ordinary least squares need not interpolate (P:1251, 1304, 1348);
   - a predictive overlap or miss read as a cause (P:1485–1541).
7. **Concurrent edits.** Other writers are editing P:59–77 (validity and related work), P:95–100 and P:1963–1995
   (timeline, §8 and Outlook), P:295–529 and P:910–1204 (methods and the Part 1 interpretation). Rebase before
   adopting. The §10 paragraph is the Outlook writer's.
8. **The tier of the adoption PR.** It changes published sentences, so Impact (vi) is Yes and the PR is full tier.

## 7. Sources

- `paper1.md` at `1e77a4f71`: header, abstract, §1, §2, §3.1–§3.3, §4.1, §4.4–§4.5, §7 whole, §9, §11, Appendix C.
- Ruling log at `64a14f5de`: RL-7 (e)–(g), RL-8, RL-9, RL-47 A-1, RL-201 §§0–5, RL-230 §3, RL-231 heading, RL-235.
- RUN_STATE items 256b (Ed's decisions E1–E6), 710–711 (event B, tier call) and 713 (the cutoff).
- `docs/bytes/TIER-CALL.md` (full registered report).
- Commit `569591e5` metadata: authored 2026-11-12T19:59:19Z. RL-201 §3.1 gives the push as 20:00:59 UTC.
- PR #948 metadata and the research-lead design note it applied (22 November 2026).
- Gap survey, 4 December 2026 (Sol 6.2), §§1, 2, 4 and 5.
- `fill_check_b5.py` and `fill_check_b6.py`, the pinned-string lists only. Neither checker was run.
