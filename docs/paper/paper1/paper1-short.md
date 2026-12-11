# A Principled Approach to Measuring LLM Inference Energy on Apple Silicon

## Abstract

Laptops can now run large language models (LLMs) locally, and macOS `powermetrics` offers a built-in way to measure inference energy, but coarsely: one power average about every 100 ms. We test what such averages resolve in two pre-registered studies on one Apple M3 Max laptop, withholding measured energies until a recorded release. Study 1 separates each request into two coarse-grained phases, *prefill* (reading the prompt) and *decode* (generating output tokens). Study 2 tests whether decode energy per token follows bytes used per token, model size in memory, or decode time.

Study 1 assigns processor energy to each phase (prefill or decode) by time overlap, adding timing and drift bounds. For Qwen3-1.7B and Qwen3-8B, phase energies were 26.25 to 198.36 J per request (±1.6% to ±11%), repeating across sessions to under 0.2%. Yet the smallest reportable difference was 5.77 to 10.18 J, set by boundary-timing uncertainty rather than scatter (0.591 to 0.945 J). Qwen3-8B used 146.63 J more than Qwen3-1.7B in decode and 101.81 J more in 2,048-token prefill; three later sessions agreed. Processor rails held a median 36% to 38% of energy added at the DC input. No independent instrument checked the phase split. Study 2 committed linear predictors fitted on three dense models before releasing seven held-out models (three mixture-of-experts). {{COPY: S7-HEADLINE | Study 2's one-sentence result}}

## 1. Introduction

Large language models (LLMs) are no longer run only in data centers. Quantized open-weight models, published for anyone to run and stored at reduced precision (4 bits per weight here), now run on laptops, where users keep data private, work offline, and avoid per-request fees [1] [2]. On a laptop, inference energy drains the battery and heats the machine, so knowing where it goes and what drives it is the first step toward reducing it.

An LLM generates text one *token* at a time; a token is a short piece of text such as a word, part of a word, or a digit. Serving one request has two phases. In **prefill**, the model processes the whole prompt and computes the first output token. In **decode**, it produces each later token with one *forward pass* through the network, reading its weights and the stored keys and values of earlier tokens (the *KV cache*) from memory. The two phases load the hardware differently: prefill is dominated by arithmetic over many prompt tokens at once, decode by memory traffic for one token at a time. Their energies therefore answer different questions, from the cost of long prompts to the cost of long answers.

Measuring these energies on a laptop is attractive because `powermetrics` is built into macOS, but it is coarse-grained: it emits **power records**, each reporting average processor power over the roughly 100 ms since the previous record. These records do not necessarily line up with the boundary between prefill and decode. A record spanning both reports a single, combined average. Splitting it between phases is an allocation we choose, and assigned energy shifts if the boundary moves slightly.

We test what these sensors resolve in two studies on one Apple M3 Max laptop, using unattended **sessions** lasting several hours on the idle laptop, each executing repeated measured requests (**runs**). **Study 1** asks how overlap allocation divides processor energy between phases, how far timing uncertainty moves that division, and how large a difference between models must be to exceed instrument error, across three *primary sessions* and nine *replication sessions* on later days. **Study 2** (called BYTES in its pre-registration) examines the individual token, finer than any record, comparing ten models across three candidate predictors of decode energy per token: bytes of weights and KV cache used per forward pass (counted from model files), total model size in memory, and decode time per pass. A *dense* model uses all weights per token, so the first two nearly coincide. A *mixture-of-experts* (MoE) model stores many groups of weights (*experts*) and activates only a few per token: Qwen3-30B-A3B selects 8 of 128 experts, holding 17.175 GB in memory while using 1.938 GB per pass, separating the two predictors. None of the three measures hardware memory traffic, and whether the memory system moves the counted bytes is not measured.

Both studies were pre-registered [3]: counting rules, exclusions, estimators, thresholds, and disclosures were written before collection. Measured energies were withheld from everyone doing the work until a recorded release; we call this *masking*, adapted from physics [4] (Section 5). Every number traces to the registered report published as our supplement (the *full report*).

In Study 1 (Section 6), we report measurements beside instrument limits:

- **Tight repeatability.** Qwen3-8B used 146.63 J more than Qwen3-1.7B in decode and 101.81 J more in 2,048-token prefill. Over the primary session and three replication sessions, those differences had SDs of 0.25% and 0.16% of their means, and each phase energy repeated to under 0.2%.
- **Wide stated intervals.** Phase energies have ±1.6% to ±11% intervals because timing and drift bounds are 19 to 29 times the statistical half-width.
- **Timing-set reporting threshold.** We report a model difference only above a session-specific **detection floor** built from identical runs and timing bounds: 5.77 to 10.18 J (5% to 31% of phase energy), 8.7 to 12.3 times what scatter alone allows (0.591 to 0.945 J).
- **Smaller processor share.** Processor rails held a median 36% to 38% of energy a request added at the DC input (Section 3.4).

Two cautions apply: Study 1's contrast stood 14.4 and 11.5 times above its floor, never testing the rule near threshold, and no independent instrument checked the phase split (Section 8; Appendix B (Registered sentences), Phase attribution). Split (disaggregated) inference [5] [6] [7] [8] motivated phase measurement but lies outside our scope.

We contribute **a systematic method of attributing energy to language-model phases (prefill and decode)** from coarse-grained records with per-session timing calibration and reporting floors (Sections 3 and 4); **a pre-registered measurement and replication** verified by a second implementation (Sections 5 and 6); and **a pre-registered prediction test** of decode energy per token with lines fitted on three dense models and committed before releasing seven held-out models, three MoE (Section 7). Section 2 reviews related work; Sections 8 to 10 cover limitations, automation, and conclusions.

## 2. Related work

**Checking a software power counter.** A software counter can be checked only against a reference measuring the same subsystem. Khan et al. [9] and Jay et al. [10] compare Intel and AMD Running Average Power Limit (RAPL) counters with a wall meter to assess power magnitude; Jay et al. show load-dependent disagreement and decline claims about components their meter cannot observe. Ma et al. [11] compare sampled power integrals with the board's energy counter on an NVIDIA H200 GPU during decode. Agreement of whole-request totals with a reference meter does not by itself validate how a software trace divides those totals between phases. Here no reference observes Apple Silicon's processor rails, so `powermetrics` magnitude accuracy is unverified; our external meter observes whole-laptop DC input.

**Timing limits of interval-average counters.** Hähnel et al. [12] show that RAPL's update period limits how short a code path can receive a defensible energy: they start code right after an update, read the counter at the next update after completion, and subtract waiting energy. Dauner et al. [13] show for RAPL and the NVIDIA Management Library (NVML) counter that update behavior and sampling frequency alter readings. An LLM request cannot be synchronized this way because prefill ends wherever prompt processing finishes. Neither work bounds how far boundary uncertainty inside one averaging interval shifts energy between phases.

**Energy of prefill and decode.** Niu et al. [14] report prefill and decode energy across context lengths without the boundary events, alignment rule, or validation needed to bound phase-division error. Ruf and Detyniecki [15] measure one-token prefill and infer decode by subtracting runs of different output lengths, avoiding intra-trace splits. Ma et al. [11] separate the phases into distinct run designs. For quantization benchmarks, Zhuang et al. [16] set a minimum detectable effect before seeing results and let observed variability raise but never lower it; our detection floor follows that rule. Prior phase-energy studies state no threshold below which a difference falls inside instrument error, leaving readers unable to separate real differences from timing artifacts.

**What predicts decode energy across models.** Single-request decode is commonly described as memory-bandwidth-limited because each pass reads active weights with little arithmetic per byte. That description comes from execution-time studies, not energy measurements: the Roofline model of Williams et al. [17] and TPU measurements by Pope et al. [18]. Benchmarks such as ML.ENERGY [19] and Intelligence per Watt [2] survey deployed configurations, and Benazir and Lin [1] characterize Apple Silicon inference without measuring energy. None tests a decode-energy prediction committed before held-out energies are seen, and none uses MoE models to separate per-token bytes from stored weight size.

## 3. Measurement setup

### 3.1 The laptop and processor power sampler

All data come from one Apple M3 Max laptop (Mac15,9, 128 GB unified memory) on its 140 W power adapter, dedicated to this work with display asleep. Primary sessions ran macOS build 25G83 (logged per session), executing models on the GPU in Apple's MLX framework.

We sample processor power with macOS `powermetrics`, requesting one record every 100 ms. Each record gives the average combined power of three on-chip rails (CPU cores, GPU, and neural engine, ANE) over the time since the previous record. Records never arrive faster than requested and run slower in practice: over 37 probe runs before collection, median run-mean record length was 128.9 ms (run means 127.0 to 131.7 ms). Within a record, only that average is reported. Study 1 measures energy at these **processor rails** ($E_{\mathrm{rails}}$), excluding memory chips, storage, fans, internal conversion, and display; we never call it wall power or system energy.

### 3.2 Power path and measured quantities

To compare processor energy against the whole laptop, we also measure electrical power entering the machine (Figure 1).

![Figure 1. Power path from the wall to the processor and points of measurement (schematic).](docs/paper/paper1/figures/fig_p1_power_path.svg)

*Figure 1. Schematic, no measured data. Power flows from wall outlet through 140 W adapter, inline USB-C meter, and MagSafe cable into the laptop, where the battery discharges or charges. Only processor rails have an internal sensor; adapter AC-to-DC loss is unmeasured.*

An inline USB-C meter (POWER-Z KM003C) between the 140 W adapter and MagSafe cable reports voltage and current 50 times a second (every 20 ms). Integrating their product gives **USB-C input** energy $E_{\mathrm{USB}}$, including MagSafe cable loss and excluding upstream adapter AC-to-DC loss; no quantity here is wall energy. When laptop demand exceeds adapter supply, the battery discharges; while charging, part of metered power enters the battery. We add a signed **battery term** $E_{\mathrm{batt}}$ from the laptop's battery current and voltage readings, positive while discharging and negative while charging.

These define the laptop's **DC input** $E_{\mathrm{DC}}$ and the **remainder (DC input minus processor rails)** $E_{\mathrm{rem}}$ (called `rest` in the pre-registration):

$$E_{\mathrm{DC}} = E_{\mathrm{USB}} + E_{\mathrm{batt}}, \qquad E_{\mathrm{rem}} = E_{\mathrm{DC}} - E_{\mathrm{rails}}$$

The remainder covers memory chips, storage, fans, internal conversion losses, and both instruments' errors; it is an arithmetic difference, not a measurement of any component or of memory energy. Study 1 uses DC input only in Section 3.4's cross-check, and no Study 1 result depends on it. Study 2 reports decode energy at all three *points of measurement*: processor rails, DC input, and remainder (Section 7). None of the three instruments was calibrated against a reference (Table 1).

| | Processor rails ($E_{\mathrm{rails}}$) | USB-C input ($E_{\mathrm{USB}}$) | Battery term ($E_{\mathrm{batt}}$) |
|---|---|---|---|
| **Instrument** | macOS `powermetrics`: CPU + GPU + ANE | Inline USB-C meter between adapter and MagSafe cable | Laptop's battery gauge: current × voltage |
| **Sampling interval** | 100 ms requested; longer in practice | 20 ms | Polled every 200 ms; updates about once a second |
| **Placing samples in time** | Constant power assumed within each record (Section 4.1) | Polled every 200 ms; least-squares line through least-delayed arrival per ~10 s bin maps meter clock to laptop clock; constant internal delay unknown | Modeled as up to 2 s plus largest poll interval late, never early |
| **Reference calibration** | No | No | No |
| **Timing uncertainty included** | Timing bound and drift allowance (Section 4) | Meter edge allowance in Study 2 (full report, Section 7.3) | Battery lag allowance in Study 2 (full report, Section 7.3) |
| **Not characterized** | Magnitude accuracy; within-record power shape | Magnitude accuracy; averaging time; constant time offset | Gauge accuracy, filtering, and actual delay |

*Table 1. Measured quantities; $E_{\mathrm{DC}}$ and $E_{\mathrm{rem}}$ inherit their limits. Full specification: full report, Table 16.*

### 3.3 Known-bytes stream test

Study 2 presupposes that reading more bytes from memory consumes measurably more energy on this laptop and that our sensors see it. Before releasing Study 2 energies, we ran the pre-registered **known-bytes stream test**: matched 32 MiB GPU reads hit either new addresses (intended to fetch from memory) or repeated addresses (intended to hit cache), yielding additional energy per gigabyte read (Table 2). Because hardware counters did not observe where reads were served, the test measures the response to address reuse, not memory traffic.

| Point of measurement | Additional energy (J per GB) |
|---|---|
| GPU rail alone | 0.00879 ± 0.00010 |
| Processor rails | 0.0092 ± 0.0021 |
| DC input | 0.0389 ± 0.0072 |
| Remainder | 0.0296 ± 0.0084 |

*Table 2. Known-bytes stream test: additional energy per GB for matched 32 MiB reads to new versus repeated addresses (± pre-registered half-width). Full report, Appendix F.3.*

Every interval lies above zero, with most of the DC-input increase in the remainder (0.0296 of 0.0389 J per GB). Because these reads ran at 106 to 116 GB/s and were latency-limited whereas decode is thought to be bandwidth-limited, values may not transfer to decode. The test changed no Study 2 number or rule.

### 3.4 Processor share of DC input

For every run of Qwen3-1.7B and Qwen3-8B in Study 1's primary sessions, we computed the processor's share of energy added above each run's idle baseline (~75 s quiet recording starting each run; Section 4.1):

$$f_{\mathrm{rail}} = \frac{\Delta E_{\mathrm{rails}}}{\Delta E_{\mathrm{DC}}}$$

Median $f_{\mathrm{rail}}$ for both models was 0.36 to 0.38. Within each model and session, spread, $(\max f_{\mathrm{rail}} - \min f_{\mathrm{rail}}) / \operatorname{median} f_{\mathrm{rail}}$, was at most 0.1575, inside the 0.2 consistency limit (full report, Table S1). Every run passed $0 < f_{\mathrm{rail}} \le 1$, a plausibility check that cannot prove accuracy and can fail even with exact sensors if components outside the processor draw less during a request than at idle.

The external meter recorded throughout all three primary sessions. A planned reference range for $f_{\mathrm{rail}}$ from the first *clean* session (zero battery current during measured requests, no session-level meter warning) was never set: none had battery activity, but all three raised one pre-registered warning requiring the median over 1-second intervals of (laptop input-power sensor ÷ meter) to lie in 0.95 to 1.02. Because the laptop sat mostly at idle, a small fixed offset pushed that 1-second ratio above 1.02; fitted linearly over 20-second intervals, the readings track each other with slope 0.966 to 0.971. The warning reflects an idle-dominated ratio check, not scale disagreement; since neither sensor was calibrated, agreement shows consistency, not accuracy. Nothing else depends on it.

## 4. Attributing energy to phases

This section builds every quantity Study 1 reports in six steps (Figure 2b), using Study 1's primary 1.7B decode cell (Table 3) for real-number examples (full formulas: full report, Section 4 and Appendix F).

![Figure 2. (a) Phase split by time overlap; (b) the six steps of Section 4; (c) the timing terms on one session's timeline (schematic).](docs/paper/paper1/figures/fig_p1s_phase_split.svg)

*Figure 2. Schematic, no measured data. (a) Power records split by time overlap using Section 4.1's 40 W, 100 ms example (boundary at 46 ms); hatched slice shifts phase if the boundary moves by $g$. (b) Six steps matching Sections 4.1 to 4.6 (blue estimates, orange decides). (c) Session timeline showing $b_{\mathrm{op}}$, common shift $\pm m_{\mathrm{clk}}$, and marker shifts $\pm g = \pm(b_{\mathrm{op}} + s)$.*

### 4.1 Splitting a power record between phases

A **run** executes one request in its own OS process under one continuous `powermetrics` stream: 576 idle-baseline records (~75 s) on the quiet laptop, quiet checks, an untimed warm-up, the **measured request**, and clean-up. Between runs, a cooldown waits until power nears idle with nominal thermal state, or at most 300 s.

The inference program logs four CPU time stamps: prefill start (before opening the stream), prefill end and decode start (consecutive readings at the first token), and decode end (after stream finish); none is a GPU hardware signal. Each power record reports only average power over its span, so each phase receives every record's average power times its overlap with the phase (Figure 2a). Illustratively, if prefill ends 46 ms into a 100 ms, 40 W record, prefill gets 1.84 J ($40\text{ W} \times 0.046\text{ s}$) and decode gets 2.16 J ($40\text{ W} \times 0.054\text{ s}$). No idle power is subtracted, so phase energies are **gross**.

Treating power as constant within each record makes reported phase energy an *allocation* to software-stamped intervals rather than physical hardware energy, since power inside a straddling record could sit on either side. Phases must overlap at least three records, so our decode workload's 42-token prefill (tens of milliseconds, under one record) is never reported; prefill uses a separate 2,048-token prompt (Section 5; Appendix B (Registered sentences), Short prefill).

### 4.2 Bounding timing error

Records are stamped by `powermetrics` and phase boundaries by the inference program; misaligning them shifts energy across phases (moving the 40 W boundary 46 ms late shifts all 1.84 J from decode to prefill). Three quantities bound this error: $b_{\mathrm{op}}$, $s$, and $m_{\mathrm{clk}}$.

**Calibration bound $b_{\mathrm{op}}$.** Before the first run and after the last, a calibration runs 59 commanded one-second GPU matrix-multiplication pulses. Fitting a baseline plus rectangle to each pulse's records retains every onset and offset displacement fitting nearly as well as the best fit; the largest displacement across all 59 pulses plus clock-placement uncertainty is that calibration's **bound** (ms). Combining opening and closing bounds gives

$$b_{\mathrm{op}} = \max(\text{opening}, \text{closing}) + \max(|\text{closing} - \text{opening}|,\ a_{\min}),$$

with pre-registered minimum allowance $a_{\min} = 14.531\text{ ms}$ (primary) and 10.818 ms (replication; full report, Table 6 caption). Both bounds are checked against acceptance thresholds from 24 earlier quiet calibrations (full report, Appendix F.7): exceeding either excluded primary sessions, whereas replication sessions flag it and widen $b_{\mathrm{op}}$ when opening exceeds threshold. Calibrations observe long rectangular pulses at session ends, not inference requests in between; applying $b_{\mathrm{op}}$ to real prefill/decode transitions (where CPU and GPU work overlap) is untested (Section 8), and calibrations miss disturbances confined between them.

**Clock conversion ($s$ and $m_{\mathrm{clk}}$).** `powermetrics` stamps whole-second wall-clock times, while the inference program uses the monotonic clock (never adjusted to civil time). Wall-clock readings bracketed by monotonic readings pin the difference (wall minus monotonic) to narrow ranges (Figure 3a), with total spread $s$. A straight-line fit allowing slight rate differences keeps every line crossing all ranges and matching whole-second labels, bounding the first record's monotonic end time (Figure 3b). Placing it at the midpoint and later records by measured duration, the **clock bound** $m_{\mathrm{clk}}$ adds $s$, stamp resolution, and numerical margin to that interval's half-width, bounding common shift of all records. Network time sync is disabled, and any wall-clock jump (*clock step*) discards the session (Section 5).

![Figure 3. Converting between the wall clock and the monotonic clock (schematic).](docs/paper/paper1/figures/fig_p1_clock_fit.svg)

*Figure 3. Schematic, no measured data. (a) Paired readings pin clock differences to narrow ranges; kept lines allow rate differences, with spread $s$. (b) Kept lines bound the first record's end; $m_{\mathrm{clk}}$ bounds common shift of all records.*

**Timing bound.** Letting each boundary move independently by $\pm g$ ($g = b_{\mathrm{op}} + s$) and all records move together by $\pm m_{\mathrm{clk}}$ (Figure 2c), the largest change in assigned phase energy is the run's **timing bound**; moving all records alone gives its **clock-anchor timing bound**. Primary 1.7B decode kept runs had timing bounds of 1.15 to 2.13 J.

### 4.3 Checking and budgeting session drift

Every session runs a fixed **reference workload** (Qwen2.5-1.5B, 1,024-token prompt, 256 output tokens) solely to track drift over several hours: 18 initial runs, a starting group of three, one midpoint run between decode and prefill, and a final group of three. The **drift check** excludes the session if final and starting means differ by more than a pre-registered bound from the 18 initial runs (full report, Appendix D.6). For passing sessions, the **drift allowance** is the larger of that bound and the span of starting mean, midpoint run, and final mean. In primary 1.7B floor collection, group means differed by 0.278 J against a 0.839 J bound (passing), and the three points spanned 0.973 J, setting the drift allowance to 0.973 J.

### 4.4 Reported phase energy, interval, and attribution floor

A **cell** is one reported phase energy (one model, phase, and session). A **floor session** measures one model's cells and floors using 10 single runs (**repeats**) and 10 **null quads** (four consecutive runs A, B, B, A of identical workload, so B-minus-A reflects only machine and instrument). Each repeat or quad is a **unit**; any failing run excludes its unit, and cells require at least five **kept units** per kind.

From kept repeats ($r$) and kept null-quad averages ($q$), we compute $m = 0.2\,\text{mean}(r) + 0.8\,\text{mean}(q)$, its 95% Student-t **statistical half-width** $h$, and **recorded allowance** $B$: the same weighted mean of each run's timing bound plus half the drift allowance (interpolation is zero). The reported interval is $m \pm (h + B)$. For primary 1.7B decode (10 repeats, 8 null quads), $m = 51.21\text{ J}$, $h = 0.0980\text{ J}$, and $B = 2.18\text{ J}$ (1.69 J timing plus 0.486 J drift), giving $[48.92, 53.49]\text{ J}$ rounded outward ($B/h = 22.2$). Because $h$ assumes within-session independence and $B$ is added in full, this is not a calibrated confidence interval and omits between-session variation, exclusion bias, and magnitude accuracy (Appendix B (Registered sentences), Single window).

Because every run shares $b_{\mathrm{op}}$, averaging cannot shrink shared timing error. Beside each cell we print its **attribution floor** $X$: the largest timing bound among kept runs (2.13 J for primary 1.7B decode), showing how far boundary timing alone could move one request's assigned energy under constant within-record power. It is not added to the interval and does not bound hardware energy.

### 4.5 The detection floor and dominance ratio

To know how large a difference appears when nothing differs, each floor session computes a **detection floor** per phase in **absolute** (repeat deviations from mean) and **comparative** (null-quad B-minus-A differences) forms across four steps:

1. **Point floor (repeatability alone).** Larger of largest observed deviation and a 95% prediction bound for one further value, $t\,\hat{\sigma}\sqrt{1 + 1/n}$ ($n$ values, sample SD $\hat{\sigma}$, two-sided Student-t $t$; comparative adds absolute mean difference).
2. **Corner widening (timing uncertainty).** Moving each value across its timing bound defines a box of $2^n$ corners; recompute the point floor at every corner and take the maximum (Figure 4a).
3. **Small-sample factor.** If $n < 10$, multiply by $\sqrt{9/(n - 1)}$.
4. **Drift.** Add the session's full drift allowance.

![Figure 4. Corner widening of the detection floor and applying the larger floor to a comparison (schematic).](docs/paper/paper1/figures/fig_p1s_floor.svg)

*Figure 4. Schematic, no measured data; illustrative values. (a) Corner widening for two values (dots) free within timing bounds ($2^n$ corners evaluated). (b) With illustrative model floors of 1.0 J and 1.4 J, the larger floor (1.4 J) applies: 1.2 J is labeled `not_resolvable`; 2.0 J proceeds to Section 4.6.*

The larger form is that model's floor, and a two-model difference must exceed the **applicable floor** (the larger of both models' floors) to report a direction (Figure 4b). For primary 1.7B decode, absolute point floor 0.591 J widens to 4.79 J ($n = 10$, factor 1); adding 0.973 J drift and rounding up gives 5.77 J (above comparative 2.97 J). Primary 8B decode has floor 10.18 J, setting the decode threshold. A floor is **timing-limited** when the clock-anchor timing bound sets its value; it is a decision threshold, not a detection probability.

Our own diagnostic (not a standard term), the **dominance ratio** $R_{\mathrm{dom}}$, is step 2 divided by step 1 (8.1073 for primary 1.7B decode absolute); at least 2 means timing uncertainty at least doubles the floor. Because independent corners can overstate shared timing errors, each comparative form also gets shared-sign ratio $R_{\mathrm{cm}}$ moving the shared part of every quad's timing allowance together. Across two models, two phases, and two forms, this yields twelve point ratios (eight $R_{\mathrm{dom}}$, four $R_{\mathrm{cm}}$) without intervals. We state that timing uncertainty dominates the floor only if all twelve reach at least 2; otherwise we withhold that statement and list ratios below 2.

### 4.6 Comparing two models

Because separate floor sessions confound models with sessions (Appendix B (Registered sentences), Separate windows), comparisons run inside one **contrast session** of 10 **contrast quads** per phase ordered 1.7B, 8B, 8B, 1.7B. Each kept quad gives $d_k$ (mean of its two 8B runs minus mean of its two 1.7B runs; at least five kept required). We compute mean $\bar{d}$, its 95% Student-t **statistical interval**, and a **decision interval** widening each end by $D$ (sum of both sides' average recorded allowances). Decode and prefill are tested jointly with Holm's correction at $\alpha = 0.05$ [20], plus leave-one-quad-out checks. Each comparison takes the first **outcome label** that applies:

- `not_estimable`: missing required input (e.g., fewer than five kept quads);
- `not_resolvable`: $|\bar{d}|$ does not exceed the applicable floor, or the decision interval includes zero while the statistical interval does not (among other checks);
- `unresolved`: the statistical interval includes zero, or Holm's correction does not reject;
- `direction_supported`: none of the above; direction is the sign of $\bar{d}$.

We report a direction only when the label is `direction_supported` in the pre-registered direction (8B higher), no left-out quad changes that conclusion, and no run was added or replaced after planning. Because 8B runs take longer than 1.7B runs, fixed unrandomized ABBA order cancels linear drift only approximately and cannot cancel curved drift, position effects, or carryover; p-values assume no such effects remain (Appendix B (Registered sentences), Order).

## 5. Study design

**Models and workloads.** Study 1 tests 4-bit MLX checkpoints of Qwen3-1.7B and Qwen3-8B, with model files, tokenizer, runtime libraries, and sampler pinned by cryptographic hash. The **decode workload** runs one fixed 42-token prompt with greedy generation forced to 512 output tokens (decode reported); the **prefill workload** runs one fixed 2,048-token prompt (shortest tested length where every trial 1.7B run overlapped at least five records; prefill reported). Results apply only to this prompt, prompt length, stack, and laptop.

**Sessions and hazards.** Each unattended session runs opening calibration, 18 baseline and 3 starting reference runs, decode half, midpoint reference run, prefill half, 3 final reference runs, and closing calibration. Collection starts only after direct checks clear all pre-registered physical hazards (clock step or excessive drift, battery discharge or charging, thermal pressure, competing processes, low disk space, inactive sampler, or any AI agent process; full report, Appendix G.3). Only hazards stop collection or discard data; other conditions record a **flag** with one pre-registered effect.

**Primary and replication sessions.** Three **primary sessions** (1.7B floor, 8B floor, contrast) are followed by nine **replication sessions** (three per plan on later days), registered before primary release and analyzed individually with the same estimators; between-session means and standard deviations print beside them without supporting formal claims. A comparison is `replicated` if every counting replication contrast session (neither halted by a hazard nor excluded by a session-level rule) matches primary label and sign of $\bar{d}$, recording decision agreement rather than a new test.

**Pre-registration, masking, and release.** Registrations specified counting rules, exclusions, estimators, and disclosures before collection. Two pre-release changes could affect numbers: code repairs matching software to registered formulas, and one primary-session repair to exclusion-reason mapping after the first structural read below (full report, Section 5.5). Until each release, no person or AI agent could read measured energies, powers, durations, floors, ratios, differences, outcome labels, or calibration values; Study 2 also multiplied intermediate energies by secret random factors removed at staged releases (full report, Appendix I.3). Three early reads are disclosed: (1) before primary release, floor status and exclusion reasons under a structural-read ruling; (2) October 27 and 28, 2026, decode durations (no energy or power) of one held-out Study 2 model before line commitment (Section 9); and (3) December 3, 2026, attribution floors of Study 2's three fit-set models from committed files. Releases occurred on November 8, 2026 (primary), November 12, 2026 (Study 2 line commitment), November 13, 2026 (replication), and December 3, 2026 (Study 2 results).

**Second implementation.** Core arithmetic was re-implemented independently and checked against tolerances set while masked. Because both programs share run selections, clock placements, calibrations, flags, and drift decisions, agreement verifies arithmetic only. Replication floor-session energies and floors used one program only and are labeled *single-source* (full report, Section 5.7).

## 6. Study 1 results

Phase attribution is reported without a measured instrument phase-accounting check. In plain words: no instrument independent of `powermetrics` and software time stamps checked how energy divided between prefill and decode, so every phase energy, floor, and difference below is assigned by Section 4's rule (Appendix B (Registered sentences), Phase attribution).

### 6.1 What was collected

The primary sessions are one analyzed session per plan (1.7B floor, 8B floor, contrast). The 8B floor session took 6 attempts; earlier attempts were excluded or collected nothing (full report, Appendix H.1). All numbers below are conditional on each session passing start-of-session hazard checks and keeping at least five units per kind; no kept run drew battery power.

In the primary contrast session, exclusions removed 9 of 20 planned quads, keeping 6 of 10 for decode and 5 of 10 for 2,048-token prefill (the minimum). Failing runs exclude their whole quad; 8 of 11 triggering runs were 8B runs (including all 4 decode removals), mostly overlapped by competing processor work. All nine replication sessions (three per plan) counted on first attempt; each replication contrast session pairs with a 1.7B and an 8B replication floor session by registered rule (full report, Table 6a). The second implementation agreed on every compared row across all 23 populated primary comparator families (1 of 24 compared zero rows) and all 3,296 compared replication rows (945 single-program rows uncompared), after three pre-release code repairs (two primary, one replication; full report, Section 6.7).

### 6.2 Phase energies and detection floors

| Model | Phase | Energy (J) | Interval (J) | ± (%) | Attribution floor (J) | Detection floor (J) | Scatter-only floor (J) | Kept units |
|---|---|---|---|---|---|---|---|---|
| Qwen3-1.7B | decode | 51.21 | [48.92, 53.49] | 4.5 | 2.13 | 5.77 | 0.591 | 10 / 8 |
| Qwen3-1.7B | prefill (2,048 tokens) | 26.25 | [23.32, 29.19] | 11 | 2.73 | 8.22 | 0.945 | 9 / 8 |
| Qwen3-8B | decode | 198.36 | [195.23, 201.49] | 1.6 | 2.86 | 10.18 | 0.827 | 7 / 7 |
| Qwen3-8B | prefill (2,048 tokens) | 128.28 | [125.19, 131.38] | 2.4 | 2.85 | 8.84 | 0.771 | 9 / 6 |

*Table 3. Primary phase energies and floors (1.7B and 8B floor sessions), processor rails (`powermetrics`). Energy: mean gross energy per request. Interval: $m \pm (h + B)$ (Section 4.4), rounded outward; ±: half-width over energy. Detection floor: larger of absolute and comparative forms; scatter-only floor: absolute point floor before timing, small-sample factor, and drift. Floors round up, scatter-only to nearest. Kept units: repeats / null quads. Phase split unchecked independently (Section 6 opening). Full report, Tables 2, 3, 4, and S10.*

Primary phase energies were 26.25 to 198.36 J per request (±1.6% to ±11%; Table 3), with timing and drift allowances $B$ equal to 19 to 29 times the statistical half-width $h$ (full report, Tables S5 and S10).

Primary detection floors were 5.77 to 10.18 J (5% to 31% of each phase energy), all four timing-limited and set by the clock-anchor timing bound (Section 4.5). Across the four cells, floors are 9.8, 8.7, 12.3, and 11.5 times scatter-only floors (0.591 to 0.945 J). For 8B decode, scatter alone gives 0.827 J; timing uncertainty, the small-sample factor for 7 kept repeats, and drift raise it 12.3-fold to 10.18 J. Over the primary and three replication sessions per model, every phase energy's between-session SD was under 0.2% of its mean (single-source, Section 5).

### 6.3 The dominance statement is not made

Stating that timing uncertainty dominates the detection floor required all twelve ratios to reach at least 2 (Section 4.5). All eight $R_{\mathrm{dom}}$ values passed (2.2109 to 9.3794), but three of four shared-sign ratios $R_{\mathrm{cm}}$ fell below 2: 1.7046 (1.7B decode), 1.99975 (1.7B prefill), and 1.7616 (8B decode; 8B prefill was 2.7704; full report, Table 4). Neither the dominance statement nor its opposite is made. Each ratio is a point diagnostic without an interval, so 1.99975 counts as below 2, though the outcome does not turn on it. Every replication contrast pairing also had ratios below 2, with failing components changing across sessions. This does not conflict with Section 6.2: *timing-limited* identifies the term setting each floor's value, whereas the dominance statement required doubling in all twelve ratios.

### 6.4 The two model comparisons

| Session | Phase | $\bar{d}$ (J) | Statistical interval (J) | Decision interval (J) | Quads kept | Applicable floor (J) | Label |
|---|---|---|---|---|---|---|---|
| Primary | decode | 146.63 | [146.44, 146.82] | [141.35, 151.91] | 6 of 10 | 10.18 | `direction_supported` |
| Primary | prefill (2,048 tokens) | 101.81 | [101.44, 102.18] | [95.80, 107.82] | 5 of 10 | 8.84 | `direction_supported` |
| Replication 1 | decode | 147.38 | [147.23, 147.54] | [141.79, 152.98] | 10 of 10 | 7.79 | `direction_supported` |
| Replication 1 | prefill (2,048 tokens) | 101.67 | [101.42, 101.91] | [95.52, 107.81] | 8 of 10 | 7.98 | `direction_supported` |
| Replication 2 | decode | 147.37 | [147.08, 147.65] | [143.10, 151.64] | 10 of 10 | 7.21 | `direction_supported` |
| Replication 2 | prefill (2,048 tokens) | 102.05 | [101.81, 102.30] | [97.01, 107.10] | 9 of 10 | 7.79 | `direction_supported` |
| Replication 3 | decode | 147.31 | [147.12, 147.51] | [142.90, 151.73] | 10 of 10 | 6.96 | `direction_supported` |
| Replication 3 | prefill (2,048 tokens) | 101.77 | [101.57, 101.97] | [96.77, 106.77] | 10 of 10 | 7.79 | `direction_supported` |

*Table 4. Model comparisons, Qwen3-8B minus Qwen3-1.7B, across primary and replication contrast sessions (processor rails). $\bar{d}$: mean over kept quads. Intervals as in Section 4.6, rounded outward; applicable floor: larger detection floor of paired floor sessions, rounded up. Phase split unchecked independently (Section 6 opening). Full report, Tables 5, 6, and 20.*

In the primary contrast session, Qwen3-8B used 146.63 J more than Qwen3-1.7B in decode (decision interval $[141.35, 151.91]\text{ J}$) and 101.81 J more in 2,048-token prefill ($[95.80, 107.82]\text{ J}$; Table 4). Both clear their applicable floors, both intervals exclude zero, Holm's correction rejects (adjusted $p = 1.2 \times 10^{-15}$ and $1.7 \times 10^{-11}$), and leave-one-quad-out checks preserve every outcome, giving `direction_supported` with 8B higher. Because phase energies are gross, part of each difference reflects baseline power over 8B's longer runtime. Each result holds only for this prompt, prompt length, stack, and laptop.

All three replication contrast sessions also gave `direction_supported` with 8B higher in both phases, so both comparisons `replicated` (agreement across sessions, not a new test or interval). Over four sessions, $\bar{d}$ ranged from 146.63 to 147.38 J (decode) and 101.67 to 102.05 J (prefill), with SDs of 0.25% and 0.16% of their means. Primary differences stood 14.4 and 11.5 times above their floors, with every decision interval far above threshold (Figure 5), so the rule was never tested near its floor.

![Figure 5. Study 1 summary from Tables 3 and 4: (a) detection floors versus scatter-only floors; (b) decode and prefill contrasts across four sessions against their applicable floors.](docs/paper/paper1/figures/fig_p1s_study1_summary.svg)

*Figure 5. Measured Study 1 summary plotted directly from Tables 3 and 4 (processor rails). (a) Primary detection floors (5.77 to 10.18 J) beside scatter-only floors (0.591 to 0.945 J), showing 8.7- to 12.3-fold widening. (b) Four-session contrasts $\bar{d}$, statistical intervals (narrower than markers), decision intervals, and shaded floor band below 10.18 J. Phase split unchecked independently (Section 6 opening).*

### 6.5 What did not hold still

First, a stricter exclusion rule registered for replication (removing units whose outside CPU time exceeds a fixed limit, printed beside results rather than applied) leaves 0 to 4 of 5 required quads, producing no outcome label (full report, Table 19); that null neither confirms nor contradicts Table 4.

Second, in all six replication cross-session checks for 8B and in primary 8B decode, the 8B cell read lower in the contrast session than in its paired floor session beyond statistical half-widths: by 0.352 to 0.549 J (0.2% to 0.4% of phase energy) in replication and 0.422 J in primary decode. Plan, position, and session are confounded and untested; within-session intervals understate between-session variation.

Third, applicable decode floors dropped from 10.18 J (primary) to 7.79, 7.21, and 6.96 J in replication sessions, and prefill floors from 8.84 J to 7.98 and 7.79 J (Table 4; single-source). The calibration-rule change ($a_{\min}$ from 14.531 to 10.818 ms; Section 4.2) explains at most 0.175 J of that shift; the rest is unexplained between-session variation.

## 7. Study 2: predicting decode energy across models

Study 2 tests whether decode energy per forward pass across models follows bytes used per pass, stored model size, or decode time. As Section 1 noted, dense models activate every weight per token so the first two counts nearly coincide, whereas MoE models route each token through $k$ of $E$ experts (plus any *shared experts* used on every token), separating active bytes from stored size (Table 5).

We compare three predictors of $e$, gross decode energy divided by 512 decode forward passes (one yielding no returned token): $b$, stored bytes of weights used per pass ($k/E$ of routed experts plus shared experts) plus average KV cache; $R$, all loaded weight storage; and $\tau$, measured decode time per pass. Both $b$ and $R$ are counted from frozen model files, not hardware counters (full report, Appendix I.2).

**Design and commitment.** Every run executes one fixed 2,048-token prompt and 512 greedy decode passes across ten MLX models spanning a 32-fold range of $b$ and a 71-fold range of $R$ (Table 5): three dense models form the **fit set**, and seven are **held out** (four dense, three MoE). Each model ran 50 times per session (10 repeats, 10 null quads) in up to two passes, with intervals built as in Section 4 plus meter and battery allowances at DC input and remainder (full report, Section 7.3). Two registered extension models were dropped under registered rules (full report, Section 7.4). For each predictor $x \in \{b, R, \tau\}$ per point of measurement, ordinary least squares ($e = a + s \cdot x$) through the three fit-set points yields the *bytes line*, *size-in-memory line*, and *time line*. These **committed lines** were hashed (SHA-256) and committed to a protected branch on November 12, 2026 (GitHub-timed), while held-out energies remained masked until December 3, 2026.

**Envelopes, verdicts, and the MoE answer.** Because each fit-set point is an interval, each predictor yields $2^3 = 8$ lines across all interval-endpoint combinations. A line's **envelope** at a held-out model is the range of those eight predictions, and the line is **consistent** if its envelope overlaps the model's measured interval for $e$. In the registration's synthetic example (invented fit energies 0.030, 0.045, and 0.066 J per pass, each ±0.001 J; held-out $b = 1.9378\text{ GB}$ and invented $e = 0.038 \pm 0.001\text{ J}$), envelopes are $[0.036672, 0.038672]\text{ J}$ (bytes), $[0.181187, 0.197589]\text{ J}$ (size in memory), and $[0.050714, 0.052714]\text{ J}$ (time), so only bytes overlaps and the **verdict** is `bytes` (full report, Appendix I.3). Each held-out model gets one verdict per point of measurement: `bytes`, `resident`, or `time` (only that line overlapped), `unresolved` (two or three overlapped), `neither` (none), `missing` with reason (no measured point), or `H1 requires complete fit cells` (incomplete fit set left no lines).

Jointly across the three MoE models, each point of measurement gets one registered **MoE answer**: `active` if the size-in-memory envelope lies wholly above the measured interval for all three; else `resident` if the bytes envelope lies wholly below it for all three; else `mixed`. Because size-in-memory is checked first, `active` and `resident` each record one line's failure rather than the competing line's success, and `active` still prints if bytes also under-predicts all three. Missing any MoE point or fit-set cell gives no answer. The MoE answer `resident` (bytes under-predicted all three MoE models) differs from the single-model verdict `resident` (only size-in-memory overlapped).

| Model | Role | Experts used per token | $b$ (GB) | $R$ (GB) | Verdict: processor rails | Verdict: DC input | Verdict: remainder |
|---|---|---|---|---|---|---|---|
| Qwen3-1.7B, 4-bit | fit | dense | 1.232 | 0.968 | — | — | — |
| Qwen3-4B, 4-bit | fit | dense | 2.603 | 2.263 | — | — | — |
| Qwen3-8B, 4-bit | fit | dense | 4.597 | 4.608 | — | — | — |
| Qwen3-14B, 4-bit | held out | dense | 8.248 | 8.308 | {{COPY: CT[Qwen3-14B][rails] \| verdict}} | {{COPY: CT[Qwen3-14B][DC input] \| verdict}} | {{COPY: CT[Qwen3-14B][rest] \| verdict}} |
| Qwen3-32B, 4-bit | held out | dense | 18.596 | 18.430 | {{COPY: CT[Qwen3-32B][rails] \| verdict}} | {{COPY: CT[Qwen3-32B][DC input] \| verdict}} | {{COPY: CT[Qwen3-32B][rest] \| verdict}} |
| Llama-3.3-70B-Instruct†, 4-bit | held out | dense | 39.852 | 39.688 | {{COPY: CT[Llama-3.3-70B†][rails] \| verdict}} | {{COPY: CT[Llama-3.3-70B†][DC input] \| verdict}} | {{COPY: CT[Llama-3.3-70B†][rest] \| verdict}} |
| Qwen3-8B, 8-bit | held out | dense | 8.381 | 8.703 | {{COPY: CT[Qwen3-8B-8bit][rails] \| verdict}} | {{COPY: CT[Qwen3-8B-8bit][DC input] \| verdict}} | {{COPY: CT[Qwen3-8B-8bit][rest] \| verdict}} |
| Qwen3-30B-A3B, 4-bit | held out | 8 of 128 | 1.938 | 17.175 | {{COPY: CT[Qwen3-30B-A3B][rails] \| verdict}} | {{COPY: CT[Qwen3-30B-A3B][DC input] \| verdict}} | {{COPY: CT[Qwen3-30B-A3B][rest] \| verdict}} |
| Qwen3-Next-80B-A3B-Instruct, 4-bit | held out | 10 of 512, plus shared experts | 2.166 | 44.844 | {{COPY: CT[Qwen3-Next-80B-A3B][rails] \| verdict}} | {{COPY: CT[Qwen3-Next-80B-A3B][DC input] \| verdict}} | {{COPY: CT[Qwen3-Next-80B-A3B][rest] \| verdict}} |
| Qwen3.5-122B-A10B, 4-bit | held out | 8 of 256, plus shared experts | 5.281 | 68.691 | {{COPY: CT[Qwen3.5-122B-A10B][rails] \| verdict}} | {{COPY: CT[Qwen3.5-122B-A10B][DC input] \| verdict}} | {{COPY: CT[Qwen3.5-122B-A10B][rest] \| verdict}} |
| **MoE answer** | — | — | — | — | {{COPY: CT[Active or resident][rails] \| answer}} | {{COPY: CT[Active or resident][DC input] \| answer}} | {{COPY: CT[Active or resident][rest] \| answer}} |

*Table 5. Study 2 roster ($b$ and $R$ in GB, $10^9$ bytes), verdicts, and MoE answers across three points of measurement. Fit models have no verdict. `missing` (reason): no measured point; `H1 requires complete fit cells`: incomplete fit set left no lines or answer. Intervals, envelopes, miss signs, and log ratios: full report, Table 9. † Pass-1 decode durations read before commitment; no energy read; stays in families (Section 9).*

**Results.** Dense held-out models test linearity as $b$ grows, where `unresolved` is expected. The test rests on the three MoE models, whose $R$ is 8.9 to 20.7 times their $b$ (Table 5). {{COPY: S7-HEADLINE | Study 2's one-sentence result}} {{PICK: S7-REMAINDER}} For the remainder (DC input minus processor rails), the registered answer was {{COPY: CT[Active or resident][rest] | answer word}}. {{OR}} For the remainder (DC input minus processor rails), the registered answer was `active`, and the bytes line also under-predicted all three MoE models, so neither line predicts them within the registered uncertainty. {{OR}} For the remainder (DC input minus processor rails), the record gives {{COPY: CT[Active or resident][rest] | no-answer cell}}. {{END}} Because each line was fitted on three dense models (one residual degree of freedom) and held-out models also differ in kernels, architecture, and weight format, no verdict or answer identifies which physical traffic sets energy. Full intervals, envelopes, log ratios, miss signs, and secondary power-versus-bandwidth regressions appear in the full report, Section 7.5 and Appendix I.5.

**Multiplicity and early timing read.** The pre-registration states a 0.05 familywise error bound across Study 2, but the code applies Bonferroni protection at 0.05 separately to each point's 21 verdict checks (seven held-out models times three lines) and each point's secondary power-versus-bandwidth regression: six groups with a combined union bound of 0.30 (full report, Table 15; $B$ is never widened). One dense held-out model, Llama-3.3-70B-Instruct†, had pass-1 decode durations read before commitment (Section 9); no energy was read, it does not enter the MoE answer, and verdicts over the other six held-out models appear directly in Table 5 (full report, Section 7.5).

## 8. Limitations

**Phase attribution was not checked by an independent instrument.** Every Study 1 phase energy rests on `powermetrics` records and constant within-record power; no external instrument measured where energy falls inside a straddling record or at a phase boundary. Phase attribution is reported without a measured instrument phase-accounting check. The attribution floor bounds *assigned* energy under timing bounds, not physical hardware energy. {{COPY: N1-FORM | registered N1 sentence, absent form unless the check runs by 14 December 23:59:59 PST}}

**Pulse-to-inference calibration transfer is untested.** $b_{\mathrm{op}}$ comes from long rectangular GPU pulses, whereas inference overlaps CPU and GPU work across the phase boundary, which could make $b_{\mathrm{op}}$ too narrow or wider than needed.

**The floor rule was not tested near threshold.** Both primary contrasts stood over elevenfold above their floors (14.4 and 11.5 times), showing consistency on large differences, not near-floor behavior (simulated-session behavior: full report, Appendix L).

**One machine, one prompt, and between-session variation.** All data come from one Apple M3 Max laptop, its recorded OS builds, one MLX runtime, and one sampler setup; another machine or stack could change timing response or power scale. Replication spans days on this laptop, not machines, and Study 1 covers one 42-token decode prompt and one 2,048-token prefill prompt. Intervals cover within-session variation only: sessions differed beyond statistical half-widths, and replication floor values are single-source (Section 6.5).

**Magnitudes are not calibrated.** Neither `powermetrics` nor the USB-C meter was checked against a reference, so 20-second agreement (Section 3.4) shows consistency, not accuracy. Every joule sits on an unchecked scale, DC input omits adapter AC-to-DC loss, and any constant meter time offset is unmeasured.

**Byte counts are not memory traffic.** $b$ and $R$ are file counts, not hardware traffic counters. The stream test (Section 3.3) ran latency-limited reads without observing where reads were served; the remainder is an arithmetic difference rather than a memory rail, so Study 2 neither identifies which component spends the energy nor splits decode memory energy between rails and remainder. Dense held-out models cannot separate $b$ from $R$.

## 9. How the work was done

AI agents from two model families (Anthropic's Claude and OpenAI's GPT) designed, implemented, collected, reviewed, and drafted this study under one researcher, who set direction, requirements, and process policy. Four controls were mechanical: digests pinned session inputs and code; an agent-process census halted or paused collection whenever an agent ran on the laptop; GitHub's push log timed Study 2's commitment; and a second implementation checked arithmetic against tolerances set while masked. Custody of masked files on the analysis laptop relied partly on rules agents followed.

Three documented failures could have reached a number (full report, Section 8.3 and Appendix J.3): (1) on October 27 and 28, 2026, an agent read raw pass-1 decode durations (no energy or power) of Llama-3.3-70B-Instruct† before Study 2's commitment; (2) the primary release check halted on disagreeing comparator rows, traced without reading values to six software defects repaired before release; and (3) an early clock mapping assumed equal wall and monotonic clock rates, caught in August 2026 and replaced by Section 4.2's rate-aware fit.

## 10. Conclusion

On one Apple M3 Max laptop, built-in `powermetrics` records repeat closely across days yet impose wide limits on reportable phase-energy comparisons. Assigning gross processor-rail energy by time overlap gives ±1.6% to ±11% intervals and detection floors of 5.77 to 10.18 J, 8.7 to 12.3 times what scatter alone (0.591 to 0.945 J) allows, because boundary-timing uncertainty enters every estimate. Qwen3-8B used 146.63 J more than Qwen3-1.7B in decode and 101.81 J more in 2,048-token prefill; all three replication sessions agreed in label and sign, with between-session SDs of 0.25% and 0.16%. Processor rails held a median 36% to 38% of the energy added at the DC input. {{COPY: S7-HEADLINE | Study 2's one-sentence result}} No independent instrument checked the phase split; porting this method to another counter requires known record spans, aligned clocks, pulse calibration, and repeated runs for floors, and testing a known contrast near the floor is the next experiment.

## Code and evidence availability

{{COPY: P1-AVAIL | public release locator and SHA-256 manifest from the authorized release record}} Readers can replay Section 4's arithmetic without released captures on 30 synthetic worked cases via `python3 -m unittest tests.independent_recompute.test_examples` (standard-library Python only; full report, Appendix D).

## References

1. A. Benazir and F. X. Lin. "Benchmarking and Characterization of Large Language Model Inference on Apple Silicon." *POMACS* 9(3), 2025, pp. 1–26. DOI:10.1145/3771563.
2. J. Saad-Falcon, A. Narayan, et al. "Intelligence per Watt: Measuring Intelligence Efficiency of Local AI." arXiv:2511.07885, 2025.
3. B. A. Nosek, C. R. Ebersole, A. C. DeHaven, and D. T. Mellor. "The Preregistration Revolution." *PNAS* 115(11), 2018, pp. 2600–2606. DOI:10.1073/pnas.1708274114.
4. J. R. Klein and A. Roodman. "Blind Analysis in Nuclear and Particle Physics." *Annual Review of Nuclear and Particle Science* 55, 2005, pp. 141–163. DOI:10.1146/annurev.nucl.55.090704.151521.
5. Z. Li et al. "Prima.cpp: Fast 30-70B LLM Inference on Heterogeneous and Low-Resource Home Clusters." *ICLR*, 2026. arXiv:2504.08791.
6. O. Basit, Y. Liu, Z. J. Kong, and Y. C. Hu. "DualScale: Energy-Efficient Disaggregated LLM Serving via Phase-Aware Placement and DVFS." arXiv:2602.18755, 2026.
7. J. Li, Y. Zhu, B. Chen, E. K. Lee, and K. Nahrstedt. "Revisiting Disaggregated Large Language Model Serving for Performance and Energy Implications." *EuroMLSys '26*, 2026, pp. 397–406. DOI:10.1145/3805621.3807662.
8. Y. Guo and S. Joshi. "SplitZip: Ultra Fast Lossless KV Compression for Disaggregated LLM Serving." arXiv:2605.01708, 2026.
9. K. N. Khan, M. Hirki, T. Niemi, J. K. Nurminen, and Z. Ou. "RAPL in Action: Experiences in Using RAPL for Power Measurements." *ACM TOMPECS* 3(2), 2018, Article 9. DOI:10.1145/3177754.
10. M. Jay, V. Ostapenco, L. Lefèvre, D. Trystram, A.-C. Orgerie, and B. Fichel. "An Experimental Comparison of Software-Based Power Meters: Focus on CPU and GPU." *IEEE/ACM CCGrid*, 2023, pp. 106–118. DOI:10.1109/CCGrid57682.2023.00020.
11. B. Ma, A. Afzal, J. Eitzinger, and G. Wellein. "The Illusion of Power Capping in LLM Decode: A Phase-Aware Energy Characterisation Across Attention Architectures." arXiv:2605.11999, 2026.
12. M. Hähnel, B. Döbel, M. Völp, and H. Härtig. "Measuring energy consumption for short code paths using RAPL." *ACM SIGMETRICS Performance Evaluation Review* 40(3), 2012, pp. 13–17. DOI:10.1145/2425248.2425252.
13. M. Dauner, M. Steinberg, A. Brunnert, B. Schicker, and B. Zönnchen. "Evaluating the Influence of Measurement Frequency on Energy Readings Using Intel RAPL and NVIDIA NVML." *HotCarbon '26*, 2026.
14. C. Niu, W. Zhang, J. Li, Y. Zhao, T. Wang, X. Wang, and Y. Chen. "TokenPowerBench: Benchmarking the Power Consumption of LLM Inference." *AAAI* 40(38), 2026, pp. 32582–32590. arXiv:2512.03024.
15. B. Ruf and M. Detyniecki. "The Cost of Context: Profiling the Energy Footprint of Input Tokens in Large Language Models." *HotCarbon '26*, 2026.
16. Z. Zhuang, Y. Li, and Z. Fan. "Pre-Registering the Detectable Effect: A Paired-MDE Budget for 4-bit Quantization Benchmarks, with a Pilot Audit." arXiv:2605.28873, 2026.
17. S. Williams, A. Waterman, and D. Patterson. "Roofline: An Insightful Visual Performance Model for Multicore Architectures." *Communications of the ACM* 52(4), 2009, pp. 65–76. DOI:10.1145/1498765.1498785.
18. R. Pope et al. "Efficiently Scaling Transformer Inference." *Proceedings of Machine Learning and Systems (MLSys)* 5, 2023, pp. 606–624. arXiv:2211.05102.
19. J.-W. Chung et al. "The ML.ENERGY Benchmark: Toward Automated Inference Energy Measurement and Optimization." *NeurIPS Datasets and Benchmarks Track*, 2025. arXiv:2505.06371.
20. S. Holm. "A Simple Sequentially Rejective Multiple Test Procedure." *Scandinavian Journal of Statistics* 6(2), 1979, pp. 65–70. https://www.jstor.org/stable/4615733.

## Appendix plan

The short paper ships with five compact printed appendices (to be written in the appendix pass), pointing to the full report (`docs/paper/paper1/paper1.md`, cited by commit) for raw tables, simulation grids, and full process records:

- **Appendix A (Terms):** A concise glossary (~25 rows) of every technical term and symbol used in the short paper (excluding retired labels such as `block`, `pack`, `rest`, `metrology interval`, `floor gate`, and `L1/L2`), each with its plain definition and section of first use.
- **Appendix B (Registered sentences):** Every registered and research-lead-ruled fixed disclosure sentence copied verbatim from the full report's Appendix C, adding one column ("Where paraphrased in short paper") mapping each verbatim string to its plain-English paraphrase and section in `paper1-short.md`.
- **Appendix C (Derivations):** One table giving the exact formula, copied source operands (with full-report table locators), rounding rule, and printed value for every derived figure in `paper1-short.md` (the Table S10 rows carried into the short paper, plus the four floor-to-scatter ratios 9.8, 8.7, 12.3, and 11.5, the MoE $R/b$ ratios 8.9, 20.7, and 13.0, and the percentage conversion 0.36–0.38 → 36%–38%).
- **Appendix D (Table crosswalk):** A one-page mapping from every short-paper table and figure (Tables 1–5, Figures 1–5) to its exact full-report tables/appendices, released artifact records, and independent-recomputation coverage (adapted from full report Table E4), plus the reference crosswalk between `[1]`–`[20]` and the full report's `[1]`–`[28]`.
- **Appendix E (Deviations):** The six-line dated summary of pre-registration amendments, code repairs, and masking disclosures (from `sol-nonbytes-fills/FILLS.md`, `P1-DEV-LIST` short version, updated to short-paper terminology), pointing to the full report's Appendix E and repository deviation logs for complete records.
