# A Principled Approach to Measuring LLM Inference Energy on Apple Silicon

## Abstract

Laptops now run large language models (LLMs) locally, and macOS `powermetrics` measures inference energy coarsely: one power average requested every 100 ms (median per-run average interval 128.9 ms in practice). In two pre-registered studies on one Apple M3 Max laptop (withholding measured energies until recorded releases), Study 1 splits requests into *prefill* (reading the prompt) and *decode* (generating output tokens), and Study 2 tests whether average decode energy per forward pass (512 per request, one yielding no returned token) follows bytes used per pass, model size in memory, or decode time.

Study 1 allocates processor energy (CPU, GPU and neural engine, as `powermetrics` reports them) to phases by time overlap, carrying *timing bounds* (how far misplacing phase edges against sampler records could move assigned energy) and *drift* (change in a fixed reference request's energy over the session). Primary mean phase energies for Qwen3-1.7B and Qwen3-8B were 26.25 to 198.36 J per request; intervals (not confidence intervals) adding timing and drift allowances to a statistical half-width spanned ±1.6% to ±11% of phase energy. Detection floors (minimum reportable thresholds) were 5.77 to 10.18 J—8.7 to 12.3 times repeatability-only floors (0.591 to 0.945 J) after timing bounds, a small-sample guard factor (registered multiplier when fewer than 10 runs were kept), and drift—setting comparison thresholds of 10.18 J (decode) and 8.84 J (2,048-token prefill). The registered dominance statement—that timing uncertainty at least doubles the floor in all twelve floor ratios—is not made: all eight independent-error ratios passed (2.2 to 9.4), while three of four ratios that give every four-run group's (quad's) shared-edge timing allowance one sign common to all quads fell below 2 (1.7046, 1.7616, and 1.99975). Qwen3-8B exceeded Qwen3-1.7B by 146.63 J (decode) and 101.81 J (prefill); three later sessions agreed (between-session SDs 0.25% and 0.16% of their means). Processor rails held a median 36% to 38% of energy added above each run's idle baseline at the DC input (USB-C plus net battery discharge, excluding adapter loss). No independent instrument checked the phase split.

Study 2 fitted linear predictors on three *dense* models (using all weights per token) and committed them before releasing seven held-out models, including three mixture-of-experts (MoE) models activating a few weight groups (experts) per token, so bytes actively used per pass sit far below size resident in memory (joint MoE answers: `active`, `resident`, or `mixed`); one held-out model's timing, and no energy, was read before commitment. {{COPY: S7-HEADLINE | Study 2's one-sentence result}} Table 5 reports per-model predictor verdicts (including the time line) and the MoE answer for DC input minus processor rails.

## 1. Introduction

Large language models (LLMs) no longer run only in data centers. Quantized open-weight models—stored at reduced precision (4 bits per weight in Study 1; Study 2 adds an 8-bit model)—now run on laptops, keeping data private and offline without per-request fees [1] [2]. On a laptop, inference energy drains the battery and heats the machine, so knowing where it goes and what drives it is the first step toward reducing it.

An LLM generates text one *token* at a time; a token is a short piece of text such as a word, part of a word, or a digit. Serving one request has two phases. In **prefill**, the model processes the whole prompt and computes the first output token. In **decode**, it produces each later token with one *forward pass* through the network, reading its weights and the stored keys and values of earlier tokens (the *KV cache*) from memory. The two phases load the hardware differently: prefill is dominated by arithmetic over many prompt tokens at once, decode by memory traffic for one token at a time. Their energies therefore answer different questions, from the cost of long prompts to the cost of long answers.

Measuring these energies on a laptop is attractive because `powermetrics` is built into macOS, but it is coarse-grained: it emits **power records**, each reporting average processor power over the elapsed time since the previous record (100 ms requested; median per-run average interval 128.9 ms in practice, Section 3.1). These records do not necessarily line up with the boundary between prefill and decode. A record spanning both reports a single, combined average. Splitting it between phases is an allocation we choose, and assigned energy shifts if the boundary moves slightly.

We test what these sensors resolve on one Apple M3 Max laptop across multi-hour unattended **sessions**, each running repeated measured requests (**runs**). **Study 1** asks how overlap allocation divides processor energy between phases, how timing uncertainty moves that division, and what difference exceeds instrument error across three *primary sessions* and nine *replication sessions*. **Study 2** (BYTES in its pre-registration) compares average decode energy per forward pass (total decode energy, without idle subtraction, divided by 512 passes—no record isolates a pass, and no energy is attributed to an individual token or layer) across ten models using three predictors: bytes of weights and KV cache used per pass (counted from model files), total model size in memory, and decode time per pass. A *dense* model uses all weights per token, so the two file-counted predictors nearly coincide at 8B and above and differ modestly on our two smallest models because bytes per pass also includes the KV cache (Table 5). A *mixture-of-experts* (MoE) model stores many weight groups (*experts*) and activates few per token: Qwen3-30B-A3B selects 8 of 128 experts, holding 17.175 GB in memory while using 1.938 GB per pass, separating them. None of the three measures hardware memory traffic.

Both studies were pre-registered [3]: counting rules, exclusions, estimators, thresholds, and disclosures preceded collection. Measured energies were withheld until recorded releases (*masking*, adapted from physics [4]; Section 5). Every number traces to our supplement (the *full report*) or the tracked registrations, code, and records it cites.

In Study 1 (Section 6), we report measurements beside instrument limits:

- **Tight repeatability.** Qwen3-8B exceeded Qwen3-1.7B by 146.63 J (decode) and 101.81 J (2,048-token prefill), with four-session SDs of 0.25% and 0.16% of their means; each phase energy's SD was under 0.2% of its mean (*single-source*: one program).
- **Wide intervals.** Phase intervals span ±1.6% to ±11% because timing and drift bounds are 19 to 29 times the statistical half-width.
- **Wide thresholds.** Directions print only above the **applicable floor** (larger of both models' **detection floors**): primary floors were 5.77 to 10.18 J (5% to 31% of phase energy; 8.7 to 12.3 times repeatability-only floors, 0.591 to 0.945 J), setting thresholds of 10.18 J (decode) and 8.84 J (prefill). The registered dominance statement—that timing uncertainty at least doubles the floor in all twelve floor ratios—is withheld because three of four shared-sign quad ratios fell below 2 while all eight independent ratios passed (Section 6.3).
- **Smaller processor share.** Processor rails held a median 36% to 38% of energy added at the DC input (USB-C plus net battery discharge, excluding adapter loss; Section 3.4).

Those primary differences stood 14.4 and 11.5 times their applicable floors—never testing near threshold—and no independent instrument checked the phase split (Section 8; Appendix B (Registered sentences), Phase attribution). Split inference [5] [6] [7] [8] motivated phase measurement but lies outside our scope.

We contribute a **phase-attribution method** for coarse-grained records with per-session calibration and detection floors (Sections 3 and 4); a **pre-registered measurement and replication** verified arithmetically by a second implementation (replication floors single-source; Sections 5 and 6); and a **pre-registered prediction test** of decode energy per pass committed on three dense models before releasing seven held-out models, three MoE (Section 7). Section 2 reviews related work; Sections 8 to 10 cover limitations, automation, and conclusions.

## 2. Related work

**Checking a software power counter.** A software counter can be checked only against a reference measuring the same subsystem. Khan et al. [9] and Jay et al. [10] compare Intel and AMD Running Average Power Limit (RAPL) counters with a wall meter; Jay et al. show load-dependent disagreement and decline claims about unobserved components. Ma et al. [11] compare sampled power integrals with the board's energy counter on an NVIDIA H200 GPU during decode. Whole-request meter agreement does not validate intra-trace phase division. No reference observes Apple Silicon's processor rails, so `powermetrics` magnitude accuracy is unverified; our external meter observes whole-laptop DC input.

**Timing limits of interval-average counters.** Hähnel et al. [12] show RAPL's update period limits how short a code path can receive a defensible energy by starting code right after an update, reading at the next update, and subtracting waiting energy. Dauner et al. [13] show for RAPL and NVIDIA Management Library (NVML) counters that update behavior and sampling frequency alter readings. LLM requests cannot be synchronized this way because prefill ends wherever prompt processing finishes, and neither work bounds how boundary uncertainty inside one averaging interval shifts phase energy.

**Energy of prefill and decode.** Niu et al. [14] report prefill and decode energy without the boundary events, alignment rule, or validation needed to bound phase-division error. Ruf and Detyniecki [15] estimate prefill by generating one token and infer decode by subtracting runs of different lengths, avoiding intra-trace splits; Ma et al. [11] separate phases into distinct run designs. Zhuang et al. [16] set a minimum detectable effect before seeing results and let variability raise but never lower it; our detection floor borrows the idea that variability and uncertainty raise a threshold, though each floor is computed from its session's own data. Prior phase-energy studies state no threshold below which a difference falls inside instrument error.

**What predicts decode energy across models.** Single-request decode is commonly called memory-bandwidth-limited because each pass reads active weights with little arithmetic per byte—a finding from execution-time studies (Roofline [17], TPU scaling [18]), not energy measurements. ML.ENERGY [19] and Intelligence per Watt [2] survey deployed configurations, and Benazir and Lin [1] characterize Apple Silicon inference without measuring energy. None tests a decode-energy prediction committed before held-out energies are seen, nor uses MoE models to separate per-token bytes from stored size.

## 3. Measurement setup

### 3.1 The laptop and processor power sampler

All data come from one dedicated Apple M3 Max laptop (Mac15,9, 128 GB unified memory) on its 140 W adapter with display asleep. Primary sessions ran macOS build 25G83 (logged per session), running models on the GPU in Apple's MLX framework.

We sample processor power with macOS `powermetrics`, requesting one record every 100 ms. Each record gives average combined power of three on-chip rails (CPU, GPU, and neural engine, ANE) over the time since the previous record. Records never arrive faster than requested and run slower in practice: across 37 probe runs, median run-mean record length was 128.9 ms (run means 127.0 to 131.7 ms). Only that average is reported. Study 1 measures these **processor rails** ($E_{\mathrm{rails}}$), excluding memory, storage, fans, internal conversion, and display; we never call it wall power or system energy.

### 3.2 Power path and measured quantities

To compare processor energy against the whole laptop, we also measure electrical input power (Figure 1).

![Figure 1: Power path.](figures/fig_p1_power_path.svg)

*Figure 1. Schematic, no measured data. Power flows from wall outlet through 140 W adapter, inline USB-C meter, and MagSafe cable into the laptop. `powermetrics` samples processor rails internally, the battery gauge supplies the battery term (net discharge), the remainder (DC input minus rails) has no sensor, and adapter loss is unmeasured.*

An inline USB-C meter (POWER-Z KM003C) between adapter and MagSafe cable logs voltage and current 50 times a second (every 20 ms). Integrating their product gives **USB-C input** energy $E_{\mathrm{USB}}$ (including MagSafe cable loss, excluding adapter AC-to-DC loss; no quantity here is wall energy). When laptop demand exceeds adapter supply, the battery discharges; while charging, part of metered power enters the battery. We add a signed **battery term** $E_{\mathrm{batt}}$ from the laptop's internal battery gauge (current × voltage), positive while discharging and negative while charging.

These define the laptop's **DC input** $E_{\mathrm{DC}}$ and the **remainder (DC input minus processor rails)** $E_{\mathrm{rem}}$ (called `rest` in the pre-registration):

$$E_{\mathrm{DC}} = E_{\mathrm{USB}} + E_{\mathrm{batt}}, \qquad E_{\mathrm{rem}} = E_{\mathrm{DC}} - E_{\mathrm{rails}}$$

The remainder includes memory, storage, fans, internal conversion losses, and both instruments' errors; it is an arithmetic difference, not a measurement of any component or memory energy. Study 1 uses DC input only in Section 3.4; Study 2 reports decode energy at all three *points of measurement*: processor rails, DC input, and remainder (Section 7). None of these instruments was calibrated against a reference (Table 1).

| | Processor rails ($E_{\mathrm{rails}}$) | USB-C input ($E_{\mathrm{USB}}$) | Battery term ($E_{\mathrm{batt}}$) |
|---|---|---|---|
| **Instrument** | macOS `powermetrics`: CPU + GPU + ANE | Inline USB-C meter between adapter and MagSafe cable | Laptop's battery gauge: current × voltage |
| **Sampling interval** | 100 ms requested; longer in practice | 20 ms | Polled every 200 ms; updates about once a second |
| **Placing samples in time** | Constant power assumed within each record (Section 4.1) | Polled every 200 ms; least-squares line through least-delayed arrival per ~10 s bin maps meter clock to laptop clock; constant internal delay unknown | Modeled as up to 2 s plus largest poll interval late, never early |
| **Reference calibration** | No | No | No |
| **Timing uncertainty included** | Timing bound and drift allowance (Section 4) | Meter edge allowance in Study 2 (full report, Section 7.3) | Battery lag allowance in Study 2 (full report, Section 7.3) |
| **Not characterized** | Magnitude accuracy; within-record power shape | Magnitude accuracy; averaging time; constant time offset | Gauge accuracy, filtering, and actual delay |

*Table 1. Measured quantities; $E_{\mathrm{DC}}$ and $E_{\mathrm{rem}}$ inherit their limits. Study 2 edge formulas: Appendix C; full specification: full report, Table 16.*

### 3.3 Known-bytes stream test

Study 2 presupposes that reading more bytes from memory uses measurably more energy on this laptop and that our sensors see it. Before releasing Study 2 energies, we ran the **known-bytes stream test** (reading rule revised before the run, admitted after the outcome, with two post-data text corrections leaving classes unchanged; full report, Appendix F.3): matched 32 MiB GPU reads hit new addresses (intended to fetch from memory) or repeated addresses (cache), giving additional energy per gigabyte read (Table 2). Because hardware counters did not observe where reads were served, this measures sensitivity to address reuse, not memory traffic.

| Point of measurement | Additional energy (J per GB) |
|---|---|
| GPU rail alone | 0.00879 ± 0.00010 |
| Processor rails | 0.0092 ± 0.0021 |
| DC input | 0.0389 ± 0.0072 |
| Remainder | 0.0296 ± 0.0084 |

*Table 2. Known-bytes stream test: additional energy per GB for matched 32 MiB reads to new versus repeated addresses (± pre-registered half-width). Full report, Appendix F.3.*

Every interval lies above zero, with most of the DC-input increase in the remainder (0.0296 of 0.0389 J per GB). Because the two arms ran at speeds enclosed by 106 to 116 GB/s and were latency-limited whereas decode is thought bandwidth-limited, values may not transfer to decode; the test changed no Study 2 number or rule.

### 3.4 Processor share of DC input

For every primary run of Qwen3-1.7B and Qwen3-8B, we computed the processor's share of energy added above each run's **idle baseline** (~75 s quiet recording starting each run; Section 4.1):

$$f_{\mathrm{rail}} = \frac{\Delta E_{\mathrm{rails}}}{\Delta E_{\mathrm{DC}}}$$

Median $f_{\mathrm{rail}}$ for both models was 36% to 38% (Appendix C). Within each model and session, relative spread $(\max f_{\mathrm{rail}} - \min f_{\mathrm{rail}}) / \operatorname{median} f_{\mathrm{rail}}$ was at most 0.1575, inside the pre-registered 0.2 ceiling for describing a model's share as consistent (full report, Table S1). Every run passed $0 < f_{\mathrm{rail}} \le 1$, a plausibility check that cannot prove accuracy and can fail even with exact sensors if other laptop components draw less during a request than at idle.

The external meter recorded in all three primary sessions. A planned reference range for $f_{\mathrm{rail}}$ from the first **clean session** (zero battery current during requests, no session-level meter warning) was never set: none had battery activity, but all three tripped a warning requiring the 1-second median ratio (laptop internal input-power reading, macOS SMC key `PDTR`, used only for this cross-check, divided by the USB-C meter) to lie in the 0.95 to 1.02 ratio band. That ratio check fired because most 1-second intervals sat at idle, where a small fixed offset dominates a ratio. Over 20-second intervals across loads, a later ordinary least-squares check gave primary slopes of 0.966 to 0.971, inside its 0.951364 to 0.984889 slope band (mean ± 5 SD across 12 sessions, including the three primary sessions; Appendix C). Neither sensor was calibrated, so agreement shows consistency, not accuracy; nothing else depends on it.

## 4. Attributing energy to phases

This section builds every Study 1 quantity in six steps (Figure 2b), using Study 1's primary 1.7B decode measurement (Table 3) for worked examples (full formulas: Appendix C; full report, Section 4 and full report, Appendix F).

![Figure 2: Overlap split, steps, and timeline.](figures/fig_p1s_phase_split.svg)

*Figure 2. Schematic, no measured data. (a) Overlap split on Section 4.1's 40 W, 100 ms example (boundary at 46 ms); hatched slice shifts phase if the boundary moves 46 ms earlier. (b) Six steps matching Sections 4.1 to 4.6 (blue estimates, orange decides). (c) Session timeline showing $b_{\mathrm{op}}$, expanded run (orange), common shift $\pm m_{\mathrm{clk}}$, and boundary shifts $\pm g = \pm(b_{\mathrm{op}} + s)$.*

### 4.1 Splitting a power record between phases

A **run** executes one request in its own OS process under one continuous `powermetrics` stream: 576 idle-baseline records (~75 s) on the quiet laptop, quiet checks, an untimed warm-up, the **measured request**, and clean-up. Between runs, a cooldown waits until power nears idle with nominal thermal state, or at most 300 s.

The inference program logs CPU time stamps for prefill start (before opening the stream), prefill end and decode start (consecutive readings at the first token), and decode end (after stream finish); none is a GPU signal. Each phase gets every record's average power times its overlap with that phase (Figure 2a). Illustratively, if prefill ends 46 ms into a 100 ms, 40 W record, prefill gets 1.84 J ($40\text{ W} \times 0.046\text{ s}$) and decode gets 2.16 J ($40\text{ W} \times 0.054\text{ s}$). No idle power is subtracted, so phase energies are **gross**.

Assuming constant power within each record makes phase energy an *allocation* to software-stamped intervals rather than physical hardware energy, since power inside a straddling record could sit on either side. Phases must overlap at least three records, so our decode workload's 42-token prefill (under one record) is never reported; prefill uses a 2,048-token prompt (Section 5; Appendix B, Short prefill).

### 4.2 Bounding timing error

Records are stamped by `powermetrics` and phase boundaries by the inference program; misaligning them shifts energy across phases (moving Section 4.1's boundary 46 ms earlier shifts all 1.84 J from prefill to decode; Figure 2a). Three quantities bound this error: $b_{\mathrm{op}}$, $s$, and $m_{\mathrm{clk}}$.

**Calibration bound $b_{\mathrm{op}}$.** Before the first run and after the last, a calibration runs 59 commanded one-second GPU matrix-multiplication pulses. Fitting a baseline plus rectangle to each pulse minimizes a dimensionless robust (Huber) loss over noise-scaled power residuals near the pulse (Appendix C) and retains every onset and offset displacement within $\max(1,\ 0.05 \times \text{best loss})$ of the best fit, widened by that pulse's commanded-stamp uncertainty; the largest absolute displacement across all 59 pulses plus clock-placement uncertainty is that calibration's **bound** (ms). Combining opening and closing bounds gives

$$b_{\mathrm{op}} = \max(\text{opening}, \text{closing}) + \max(|\text{closing} - \text{opening}|,\ a_{\min}),$$

with pre-registered $a_{\min} = 14.531\text{ ms}$ (primary) and 10.818 ms (replication; full report, Table 6). Two acceptance tests from 24 quiet calibrations govern primary sessions (values rounded for display; decisions test the exact registered constants in Appendix C): opening bound at most 36.46 ms (largest of the 24), and $\max(|\text{closing} - \text{opening}|,\ 14.531\text{ ms})$ (14.531 ms being their range) at most 15.50 ms (primary registration, Section 0.11). Exceeding either excluded a primary session, whereas replication sessions log a **flag** (a condition code whose catalog excludes the run, excludes the session, or discloses only) and carry the opening bound directly into $b_{\mathrm{op}}$ up to a pre-registered ceiling (Appendix C). Calibrations observe long rectangular pulses at session ends, not inference requests in between; transfer to prefill/decode transitions (where CPU and GPU overlap) is untested (Section 8), and calibrations miss disturbances between them.

**Clock conversion ($s$ and $m_{\mathrm{clk}}$).** `powermetrics` stamps whole-second wall-clock times, while the inference program uses the monotonic clock (never adjusted to civil time). Wall-clock readings bracketed by monotonic readings pin wall minus monotonic to narrow ranges (Figure 3a), with total spread $s$. A straight-line fit allowing slight rate differences keeps every line crossing all ranges and matching whole-second labels (Appendix C), bounding the first record's wall-clock end time (Figure 3b). Placing it at the midpoint and later records by measured duration, the **clock bound** $m_{\mathrm{clk}}$ adds $s$, stamp resolution, and numerical margin to that half-width, bounding common shift of all records. Network time sync is disabled; any wall-clock jump (*clock step*) discards the session (Section 5).

![Figure 3: Clock conversion.](figures/fig_p1_clock_fit.svg)

*Figure 3. Schematic, no measured data. (a) Paired readings pin clock differences to narrow ranges; kept lines allow rate differences, with spread $s$. (b) Kept lines bound the first record's end; $m_{\mathrm{clk}}$ bounds common shift of all records.*

**Timing bound.** Letting each boundary move independently by $\pm g$ ($g = b_{\mathrm{op}} + s$) and all records together by $\pm m_{\mathrm{clk}}$ (Figure 2c), the largest change in assigned phase energy is the run's **timing bound**. Primary 1.7B decode kept runs had timing bounds of 1.15 to 2.13 J.

### 4.3 Checking and budgeting session drift

Every session runs a fixed **reference workload** (Qwen2.5-1.5B, 1,024-token prompt, 256 output tokens) to track drift: 18 initial reference runs, 3 starting runs, 1 midpoint run between decode and prefill, and 3 final runs. The **drift check** excludes the session if final and starting means differ by more than a bound from the first 12 valid initial reference runs—requiring at least 10 surviving runs in primary sessions (using all 10 or 11 if fewer than 12 survive) and at least 6 in replication sessions (Appendix C; full report, Appendix D.6). For passing sessions, the **drift allowance** $A_{\mathrm{drift}}$ is the larger of that bound and the span of starting mean, midpoint run, and final mean. Measured on reference requests of a few tens of joules, $A_{\mathrm{drift}}$ is added unscaled to larger target phases; whether drift scales with energy or duration was not measured (full report, Appendix D.6). In primary 1.7B floor collection, group means differed by 0.278 J against a 0.839 J bound (passing), and the three points spanned 0.973 J, setting $A_{\mathrm{drift}} = 0.973\text{ J}$.

### 4.4 Reported phase energy, interval, and attribution floor

A **cell** is one reported phase energy (model, phase, session). A **floor session** measures one model's cells and floors using 10 single runs (**repeats**) and 10 **null quads** (four consecutive identical-workload runs in symmetric 1–2–2–1 order, so side-2 minus side-1 reflects only machine and instrument). Each repeat or quad is a **unit**; any failing run excludes its unit, and cells need at least five **kept units** per kind.

From kept repeats ($r$) and kept null-quad averages ($q$), we compute $m = 0.2\,\text{mean}(r) + 0.8\,\text{mean}(q)$, its 95% Student-$t$ **statistical half-width** $h$ (stratified variance and degrees of freedom in Appendix C), and **recorded allowance** $B$: the same weighted mean of run timing bounds plus half of $A_{\mathrm{drift}}$. The interval is $m \pm (h + B)$. For primary 1.7B decode (10 repeats, 8 null quads), $m = 51.21\text{ J}$, $h = 0.0980\text{ J}$, and $B = 2.18\text{ J}$ (1.69 J timing plus 0.486 J drift), giving $[48.92, 53.49]\text{ J}$ from unrounded components rounded outward—so a printed end can sit one last digit wider than substituting rounded terms gives ($B/h = 22.2$). Because $h$ assumes within-session independence and $B$ is added in full, this is not a calibrated confidence interval and omits between-session variation, exclusion bias, and magnitude accuracy (Appendix B, Single window).

Because every run shares $b_{\mathrm{op}}$, averaging cannot shrink shared timing error. Beside each cell we print its **attribution floor** $X$: the largest timing bound among kept runs (2.13 J for primary 1.7B decode), showing how far boundary timing alone could move one request's assigned energy under constant within-record power. It is not added to the interval and does not bound hardware energy.

### 4.5 The detection floor and dominance ratio

To know how large a difference appears when nothing differs, each floor session computes a **detection floor** per phase in **absolute** (repeat deviations from mean) and **comparative** (null-quad side-2 minus side-1 differences $\nu_j$) forms:

1. **Point floor (repeatability alone).** Larger of largest observed deviation and a 95% prediction bound for one further value, $t_{\mathrm{crit}}\,\hat{\sigma}\sqrt{1 + 1/n}$ ($n$ values, sample SD $\hat{\sigma}$, two-sided Student-$t$ critical value $t_{\mathrm{crit}}$; comparative adds the absolute mean null-quad difference $|\bar{\nu}|$).
2. **Corner widening (timing uncertainty).** Moving each value across its timing half-width defines a box of $2^n$ corners (comparative widths in Appendix C); recompute the point floor at every corner and take the maximum (Figure 4a).
3. **Small-sample guard factor.** If $n < 10$, multiply by $\sqrt{9/(n - 1)}$.
4. **Drift.** Add the session's full drift allowance $A_{\mathrm{drift}}$.

![Figure 4: Corner widening and applicable floor.](figures/fig_p1s_floor.svg)

*Figure 4. Schematic, no measured data; illustrative values. (a) Corner widening for two values (dots) free within timing bounds ($2^n$ corners evaluated). (b) With model floors of 1.0 J and 1.4 J, the larger floor (1.4 J) applies: 1.2 J is labeled `not_resolvable` (no direction reported); 2.0 J proceeds to Section 4.6.*

The larger form is that model's floor, and a two-model difference must exceed the **applicable floor** (larger of both models' floors) to report a direction (Figure 4b). For primary 1.7B decode, absolute point floor 0.591 J widens to 4.79 J ($n = 10$, factor 1); adding 0.973 J drift and rounding up gives 5.77 J (above comparative 2.97 J). Primary 8B decode has floor 10.18 J, setting the decode threshold. A floor is **timing-limited** (registered class `attribution_limited`) when the largest linear deviation admitted by the runs' timing half-widths exceeds the guarded repeatability-only point floor (Appendix C); it is a decision threshold, not a detection probability.

Our own diagnostic (not a standard term), the **dominance ratio** $R_{\mathrm{dom}}$, is the corner-widened floor divided by the point floor (both unguarded, before drift; 8.1073 for primary 1.7B decode absolute); at least 2 means timing at least doubles the floor. Because independent corners can overstate shared timing errors, each comparative form also gets shared-sign ratio $R_{\mathrm{cm}}$ applying one shared sign to every quad's shared-edge width while letting each quad's local clock width take its own sign (Appendix C). Two models, two phases, and two forms give twelve point ratios (eight $R_{\mathrm{dom}}$, four $R_{\mathrm{cm}}$) without intervals. We state timing dominates the floor only if all twelve reach at least 2; otherwise we withhold that statement and list ratios below 2.

### 4.6 Comparing two models

Because separate floor sessions confound models with sessions (Appendix B, Separate windows), comparisons run inside one **contrast session** of 10 **contrast quads** per phase in fixed 1–2–2–1 order (1.7B, 8B, 8B, 1.7B). Each kept quad gives $d_j$ (8B pair mean minus 1.7B pair mean; at least five kept required). We compute mean $\bar{d}$, its 95% Student-$t$ **statistical interval**, and a **decision interval** widening each end by $D$ (sum of both sides' average recorded allowances). Decode and prefill are tested together as one **family** (tests sharing one 0.05 false-positive budget) via two-sided $t$-tests and Holm's correction at $\alpha = 0.05$ [20] (Appendix C), plus leave-one-quad-out checks. Each comparison takes the first **outcome label** that applies:

- `not_estimable`: missing required input (e.g., fewer than five kept quads);
- `not_resolvable`: no floor available, a required error term unknown, $|\bar{d}|$ does not exceed the applicable floor, or the decision interval includes zero while the statistical interval does not;
- `unresolved`: the statistical interval includes zero, or Holm's correction does not reject;
- `direction_supported`: none of the above; direction is the sign of $\bar{d}$.

We report a direction only when the label is `direction_supported` in the pre-registered direction (8B higher), no left-out quad changes that outcome, and no run was added or replaced after planning. Because 8B runs take longer than 1.7B runs, fixed unrandomized 1–2–2–1 order cancels linear drift only approximately and cannot cancel curved drift, position effects, or carryover; $p$-values assume no such effects remain (Appendix B, Order).

## 5. Study design

**Models and workloads.** Study 1 tests 4-bit MLX checkpoints of Qwen3-1.7B and Qwen3-8B, with model files, tokenizer, runtime, and sampler hash-pinned. The **decode workload** runs one fixed 42-token prompt with greedy generation forced to 512 output tokens (decode reported); the **prefill workload** runs one fixed 2,048-token prompt (shortest tested length where every trial 1.7B run overlapped at least five records; prefill reported). Results apply only to this prompt, prompt length, stack, and laptop.

**Sessions and hazards.** Each session runs opening calibration, 18 initial reference runs, 3 starting references, decode half, midpoint reference, prefill half, 3 final references, and closing calibration. Collection starts only after direct checks clear all pre-registered **physical hazards** (clock step or drift, battery discharge or charging, thermal pressure, competing processes, low disk space, inactive sampler, or any AI agent process; full report, Appendix G.3). Only directly measured hazards halt collection; other conditions record a flag whose catalog excludes the run (and its quad), excludes the session, or discloses only.

**Primary and replication sessions.** Three **primary sessions** (1.7B floor, 8B floor, contrast) are followed by nine **replication sessions** (three per plan on later days), registered before primary release and analyzed individually with the same estimators; between-session means and SDs print beside them without formal claims. A comparison is `replicated` if every **counting** replication contrast session (one that passes its session checks and enters the registered analysis) matches the primary label and sign of $\bar{d}$, recording decision agreement rather than a new test.

**Pre-registration, masking, and release.** Registrations fixed counting rules, exclusions, estimators, and disclosures before collection. Two pre-release changes could affect numbers: code repairs restoring registered formulas, and one primary repair to exclusion-reason mapping after the first structure-only read below (full report, Section 5.5). Until each release, no person or AI agent was permitted to read measured energies, powers, durations, floors, ratios, differences, outcome labels, or calibration values; Study 2 also multiplied intermediate energies by secret random factors removed at staged releases (full report, Appendix I.3). Two non-result pre-release reads are disclosed here: before primary release, floor-status labels and exclusion reasons under a structure-only ruling; and on December 3, 2026, fit-set attribution floors from committed stage-1 files (Section 9 details the failures that could have reached a number). Releases occurred November 8, 2026 (primary), November 13, 2026 (replication), and December 3, 2026 (Study 2 results); the Study 2 lines were committed on November 12, 2026.

**Second implementation.** Core arithmetic was independently re-implemented and checked against tolerances set while masked. Because both programs share run selections, clock placements, calibrations, flags, and drift decisions, agreement verifies arithmetic only. Replication floor-session energies and floors used one program only (*single-source*; full report, Section 5.7).

## 6. Study 1 results

Phase attribution is reported without a measured instrument phase-accounting check. Plainly: no instrument independent of `powermetrics` and software time stamps checked how energy divided between prefill and decode, so every phase energy, floor, and difference below is assigned by Section 4's rule (Appendix B, Phase attribution).

### 6.1 What was collected

Primary sessions are one analyzed session per plan (1.7B floor, 8B floor, contrast); the 8B floor session took 6 attempts (full report, Appendix H.1). All numbers below are conditional on passing start-of-session hazard checks and keeping at least five units per kind; no kept run drew battery power.

In the primary contrast session, exclusions removed 9 of 20 planned quads, keeping 6 of 10 (decode) and 5 of 10 (prefill, the minimum). Failing runs exclude their whole quad; 8 of 11 triggering runs were 8B runs (including all 4 decode removals), mostly overlapped by competing work. All nine replication sessions counted on first attempt; each replication contrast session pairs with one 1.7B and one 8B replication floor session by rule (full report, Table 6a). The second implementation agreed on every compared row (replication floors single-source; Appendix E and full report, Section 6.7), after three pre-release code repairs (two primary, one replication).

### 6.2 Phase energies and detection floors

| Model | Phase | Energy (J) | Interval (J) | ± (%) | Attribution floor (J) | Detection floor (J) | Scatter-only floor (J) | Kept units |
|---|---|---|---|---|---|---|---|---|
| Qwen3-1.7B | decode | 51.21 | [48.92, 53.49] | 4.5 | 2.13 | 5.77 | 0.591 | 10 / 8 |
| Qwen3-1.7B | prefill (2,048 tokens) | 26.25 | [23.32, 29.19] | 11 | 2.73 | 8.22 | 0.945 | 9 / 8 |
| Qwen3-8B | decode | 198.36 | [195.23, 201.49] | 1.6 | 2.86 | 10.18 | 0.827 | 7 / 7 |
| Qwen3-8B | prefill (2,048 tokens) | 128.28 | [125.19, 131.38] | 2.4 | 2.85 | 8.84 | 0.771 | 9 / 6 |

*Table 3. Primary phase energies and floors (processor rails, `powermetrics`). Energy: mean gross energy per request. Interval: $m \pm (h + B)$ (Section 4.4), from unrounded components rounded outward; ±: half-width over energy, computed from printed values (full report, Table S10). Detection floor: larger form (rounded up); scatter-only: absolute point floor (nearest). Kept units: repeats / null quads. Phase split unchecked independently (Section 6 opening). Full report, Tables 2, 3, 4, S10.*

The four primary mean phase energies were 26.25 to 198.36 J per request (±1.6% to ±11%; Table 3), with allowances $B$ equal to 19 to 29 times $h$ (full report, Tables S5, S10). Primary detection floors were 5.77 to 10.18 J (5% to 31% of phase energy), all four timing-limited (Section 4.5) and 9.8, 8.7, 12.3, and 11.5 times scatter-only floors (0.591 to 0.945 J): for 8B decode, timing bounds, the small-sample guard factor (7 repeats), and the 8B floor session's 1.17 J drift allowance (full report, Table 3) raise 0.827 J 12.3-fold to 10.18 J. Across the primary and three replication sessions per model, every phase energy's between-session SD was under 0.2% of its mean (single-source, Section 5).

### 6.3 The dominance statement is not made

Stating timing dominates the floor required all twelve ratios to reach at least 2 (Section 4.5). All eight $R_{\mathrm{dom}}$ passed (2.2109 to 9.3794), but three of four $R_{\mathrm{cm}}$ fell below 2: 1.7046 (1.7B decode), 1.99975 (1.7B prefill), and 1.7616 (8B decode; 8B prefill was 2.7704; full report, Table 4). Neither dominance nor its opposite is stated. As point diagnostics without intervals, 1.99975 counts below 2, though the outcome does not turn on it. Every replication pairing also had ratios below 2, with failing components varying across sessions. This agrees with Section 6.2: *timing-limited* records timing bounds exceeding the guarded point floor per cell, whereas dominance required doubling across all twelve ratios.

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

*Table 4. Model comparisons (Qwen3-8B minus Qwen3-1.7B, processor rails) across primary and replication contrast sessions. $\bar{d}$: mean over kept quads. Intervals rounded outward (Section 4.6); applicable floor: larger paired floor, rounded up. Phase split unchecked independently (Section 6 opening). Full report, Tables 5, 6, 20.*

In the primary contrast session, Qwen3-8B used 146.63 J more than Qwen3-1.7B in decode (decision interval $[141.35, 151.91]\text{ J}$) and 101.81 J more in 2,048-token prefill ($[95.80, 107.82]\text{ J}$; Table 4). Both clear their applicable floors, both intervals exclude zero, Holm's correction rejects (adjusted $p = 1.2 \times 10^{-15}$ and $1.7 \times 10^{-11}$), and leave-one-quad-out checks preserve every outcome, giving `direction_supported` (8B higher). Because phase energies are gross, part of each difference reflects baseline power over 8B's longer runtime. Results hold only for this prompt, prompt length, stack, and laptop.

All three replication contrast sessions also gave `direction_supported` (8B higher), so both comparisons `replicated` (session agreement, not a new test or interval). Across four sessions, $\bar{d}$ ranged from 146.63 to 147.38 J (decode) and 101.67 to 102.05 J (prefill), with SDs of 0.25% and 0.16% of their means. Primary contrasts stood 14.4 and 11.5 times their applicable floors (Figure 5), never testing the rule near threshold.

![Figure 5: Study 1 floors and contrasts.](figures/fig_p1s_study1_summary.svg)

*Figure 5. Study 1 summary from Tables 3 and 4 (processor rails). (a) Primary detection floors (5.77 to 10.18 J) beside scatter-only floors (0.591 to 0.945 J), showing 8.7- to 12.3-fold widening. (b) Contrasts $\bar{d}$ over four sessions, decision intervals (bars), statistical brackets above each dot (narrower than the marker), and phase-specific floor bands (decode 10.18 J, prefill 8.84 J) with dashed primary lines and solid replication ticks (at or below each floor: `not_resolvable`). Phase split unchecked independently (Section 6 opening).*

### 6.5 What did not hold still

First, a stricter replication exclusion rule (removing units whose outside CPU time exceeds a fixed limit, printed beside results rather than applied) leaves 0 to 4 of 5 required quads, giving no outcome label (full report, Table 19); that null neither confirms nor contradicts Table 4.

Second, in all six replication cross-session checks for 8B and primary 8B decode, 8B read lower in the contrast session than in its paired floor session beyond statistical half-widths: by 0.352 to 0.549 J (0.2% to 0.4%) in replication and 0.422 J in primary decode. Plan, position, and session are confounded and untested; within-session intervals understate between-session variation.

Third, 8B absolute detection floors (from repeated single runs; rounded to nearest in full report, Table 6) were 1.69 to 3.23 J lower in the three replication sessions than in the primary session (decode: 10.18 J versus 7.79, 7.21, and 6.95 J; prefill: 8.83 J versus 6.75 to 7.14 J; Table 4's rounded-up replication prefill thresholds of 7.98 and 7.79 J were set by 1.7B; single-source). Under an accounting charging each session's small-sample guard factor at its own floor, 0.503 to 1.99 J of each drop is assigned to that factor (7 and 9 kept primary repeats versus mostly 10 in replication) and each session's drift allowance (one accounting; charging the guard change at the other session's floor gives other ranges). The rest, 0.673 to 1.34 J, is a lower pre-guard floor on which two effects in the records act: timing widening grows with fewer kept repeats, and in five of the six replication floors kept repeats' timing bounds were smaller (mean lower by 0.200 to 0.459 J; not lower in Replication 1 decode). We did not separate those two shares or trace why bounds were smaller. For one candidate cause of the smaller bounds, Section 4.2's $a_{\min}$ change from 14.531 to 10.818 ms, the registration sizes 0.175 J on a 1.7B prefill and gives no sizing for any 8B floor (full report, Section 6.8).

## 7. Study 2: predicting decode energy across models

Study 2 tests which of three predictors tracks $e$, gross decode energy divided by 512 decode forward passes (one yielding no returned token), across dense and MoE models (routing $k$ of $E$ experts plus any *shared experts* used on every token): $b$, stored bytes of weights used per pass (all non-expert weights except the embedding table—one row counted—plus the full output layer, $k/E$ of routed experts, and shared experts, with quantization scales and offsets) plus KV cache averaged over the positions after prefill and after the last decode pass; $R$, all loaded weight storage; and $\tau$, measured decode time per pass. Both $b$ and $R$ are counted from frozen model files, not hardware counters (full report, Appendix I.2).

**Design and commitment.** Every run executes one fixed 2,048-token prompt and 512 greedy decode passes across ten MLX models spanning a 32-fold range of $b$ and 71-fold range of $R$ (Table 5): three dense models form the **fit set**, and seven are **held out** (four dense, three MoE). Each model's session scheduled 50 runs per **floor module** (10 repeats, 10 null quads) in up to two **collection rounds** (passes in the pre-registration). Cell intervals use Section 4.4's stratified form with Bonferroni-adjusted Student-$t$ ($1 - 0.05/(2 \times 21)$ across each point's 21 checks), scaled drift, and meter and battery edge allowances at DC input and remainder (Appendix C; full report, Section 7.3). Both registered extension models were dropped under registered rules (full report, Section 7.4). For each predictor $x \in \{b, R, \tau\}$ per point, ordinary least squares ($e = c_0 + c_1 x$) on the three fit-set points yields the *bytes*, *size-in-memory*, and *time* lines, hashed (SHA-256) and pushed to a protected branch on November 12, 2026 (GitHub-timed) as **committed lines** while held-out energies remained masked until December 3, 2026.

**Envelopes, verdicts, and the MoE answer.** Because each fit point is an interval, each predictor yields $2³ = 8$ lines across endpoint combinations. A line's **envelope** at a held-out model is their range, and the line is **consistent** if it overlaps the model's measured interval for $e$. In the registration's synthetic example (invented fit energies 0.030, 0.045, and 0.066 J per pass, ±0.001 J; held-out $b = 1.9378\text{ GB}$, invented $e = 0.038 \pm 0.001\text{ J}$, using the registration's rounded pilot regressors; Appendix C), envelopes are $[0.036672, 0.038672]\text{ J}$ (bytes), $[0.181187, 0.197589]\text{ J}$ (size in memory), and $[0.050714, 0.052714]\text{ J}$ (time), so only bytes overlaps and the **verdict** is `bytes` (full report, Appendix I.3). Each held-out model gets one verdict per point: `bytes`, `resident`, or `time` (sole overlap), `unresolved` (two or three), `neither` (none), `missing` with reason (no point), or `H1 requires complete fit cells` (incomplete fit set; `H1` is the pre-registration's name for this three-predictor test).

Jointly across the three MoE models, each point gets one **MoE answer**—where `active` names energy following bytes actively used per pass and `resident` names energy following size resident in memory: `active` if the size-in-memory envelope lies wholly above all three measured intervals; else `resident` if the bytes envelope lies wholly below all three; else `mixed`. Because size in memory is checked first, `active` and `resident` record one line's failure rather than the other's success, and `active` still prints if bytes also under-predicts all three. Missing any MoE point or fit cell gives no MoE answer. The MoE answer `resident` (bytes under-predicted all three) differs from the single-model verdict `resident` (only size in memory overlapped).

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

*Table 5. Study 2 roster ($b, R$ in GB, $10^9$ bytes), verdicts, and MoE answers (fit models have no verdict). Cells print in plain text to match the full report's compact table (prose uses code font). In the MoE answer row, `active` records size-in-memory over-predicting all three MoE models (not bytes succeeding), and `resident` records bytes under-predicting all three. `missing` (reason): no point; `H1 requires complete fit cells`: incomplete fit set (`H1` names this three-predictor test). Full intervals, envelopes, log ratios, and secondary power regressions: full report, Table 9 and full report, Section 7.5. † Round-1 decode durations read before commitment (no energy read); stays in registered families, with the other six held-out models' verdicts above (Section 9).*

**Results.** Dense held-out models test linearity as $b$ grows, where `unresolved` is expected. The test rests on the three MoE models, whose $R$ is 8.9 to 20.7 times their $b$ (Table 5). {{COPY: S7-HEADLINE | Study 2's one-sentence result}} {{PICK: S7-REMAINDER}} For the remainder (DC input minus processor rails), the registered MoE answer was {{COPY: CT[Active or resident][rest] | answer word}}. {{OR}} For the remainder (DC input minus processor rails), the registered MoE answer was `active`, and the bytes line also under-predicted all three MoE models, so neither line predicts them within the registered uncertainty. {{OR}} For the remainder (DC input minus processor rails), the record gives {{COPY: CT[Active or resident][rest] | no-answer cell}}. {{END}} Table 5 gives per-model verdicts across all three predictors, including the time line. Because each line was fitted on three dense models (one residual degree of freedom) and held-out models differ in kernels, architecture, and weight format, no verdict or answer identifies which physical traffic sets energy.

**Multiplicity.** Registration states a 0.05 familywise bound across Study 2, but the analysis applies Bonferroni protection (widening $h$, never $B$) separately to each point's 21 verdict checks (7 held-out models × 3 lines) and each point's secondary regression of mean decode power on effective byte rate ($b/\tau$, reported in the full report): six families with union bound 0.30 (full report, Table 15). {{PICK: S7-PACKWIDE}} In a post hoc sensitivity using a single Study 2-wide divisor, the MoE answers were {{COPY: X5-AR-rails | post hoc single-divisor answer at the processor rails}} at the processor rails, {{COPY: X5-AR-dc | post hoc single-divisor answer at the DC input}} at the DC input, and {{COPY: X5-AR-rest | post hoc single-divisor answer for the remainder}} for the remainder (full report, Section 7.5). {{OR}} A post hoc Study 2-wide sensitivity was specified and could not be computed. {{END}}

## 8. Limitations

**Phase attribution was not checked by an independent instrument.** Phase attribution is reported without a measured instrument phase-accounting check: Study 1 phase energies rest on `powermetrics` records and constant within-record power, and the attribution floor bounds *assigned* energy under timing bounds, not physical energy.

**Pulse-to-inference calibration transfer is untested.** $b_{\mathrm{op}}$ comes from long rectangular GPU pulses, whereas inference overlaps CPU and GPU work across phase boundaries, which could make $b_{\mathrm{op}}$ too narrow or too wide. {{COPY: N1-FORM | registered N1 sentence, absent form unless the check runs by 14 December 23:59:59 PST}}

**The floor rule was not tested near threshold.** Primary contrasts stood at 14.4 and 11.5 times their applicable floors, showing consistency on large differences, not near-floor behavior (simulations: full report, Appendix L).

**One machine, one prompt, and between-session variation.** Data come from one Apple M3 Max laptop, its recorded OS builds, MLX runtime, and sampler setup; another machine or stack could change timing or power scale. Replication spans days on one laptop; Study 1 uses one 42-token decode prompt and one 2,048-token prefill prompt. Intervals cover within-session variation only; sessions differed beyond statistical half-widths, and replication floors are single-source (Section 6.5).

**Magnitudes are not calibrated.** Neither `powermetrics` nor the USB-C meter was checked against a reference, so 20-second agreement (Section 3.4) shows consistency, not accuracy. Every joule sits on an unchecked scale, DC input omits adapter loss, and any constant meter time offset is unmeasured.

**Byte counts are not memory traffic.** $b$ and $R$ are file counts, not hardware traffic counters. The stream test (Section 3.3) ran latency-limited reads without observing where reads were served; the remainder is an arithmetic difference, not a memory rail, so Study 2 neither identifies which component spends energy nor splits memory energy between rails and remainder. Dense models cannot separate $b$ from $R$.

## 9. How the work was done

AI agents from two families (Anthropic's Claude, OpenAI's GPT) designed, implemented, collected, and reviewed the study and drafted the full report; a model from a third family (Google's Gemini) designed and drafted this short paper. One human researcher set direction, requirements, and policy; AI sessions made analysis rulings during collection from October 2026 (including the timing-bound and drift-placement rulings), and research-design and paper rulings were delegated from November 10, 2026 to an AI-run **research-lead session**. Mechanical controls were digests pinning inputs and code, an **agent-process census** (periodic scan for live agents) that halted or paused collection when it detected an agent, GitHub's push log timing Study 2's commitment, and a second implementation checking arithmetic against masked tolerances. Keeping agents from masked files on the analysis laptop relied partly on rules agents followed rather than file-system permissions.

Three failures could have reached a number (full report, Section 8.3 and full report, Appendix J.3):

1. On October 27, 2026 an agent read thermal-level timing relative to request ends, and on October 28, 2026 a check read round-1 decode durations (no energy or power) of Llama-3.3-70B-Instruct† before commitment.
2. Primary release halted on disagreeing rows, traced via identifiers, verdicts, reasons, and coarse difference classes to six software defects fixed within the two primary repairs.
3. An early clock mapping assumed equal wall and monotonic rates, caught in August 2026 and replaced by Section 4.2's rate-aware fit.

## 10. Conclusion

On one Apple M3 Max laptop, `powermetrics` records repeat closely across days yet impose wide limits on reportable phase-energy comparisons. Overlap allocation gives ±1.6% to ±11% intervals and timing-limited floors of 5.77 to 10.18 J (8.7 to 12.3 times repeatability alone, 0.591 to 0.945 J), raised by timing bounds, a small-sample guard factor, and drift; with 3 of 12 dominance ratios below 2 (each a shared-sign quad ratio), the registered dominance statement is not made. Qwen3-8B exceeded Qwen3-1.7B by 146.63 J (decode) and 101.81 J (2,048-token prefill); three replication sessions agreed (between-session SDs 0.25% and 0.16% of their means). Processor rails held a median 36% to 38% of energy added at the DC input. {{COPY: S7-HEADLINE | Study 2's one-sentence result}} {{PICK: S7-REMAINDER}} For the remainder (DC input minus processor rails), the registered MoE answer was {{COPY: CT[Active or resident][rest] | answer word}}. {{OR}} For the remainder (DC input minus processor rails), the registered MoE answer was `active`, and the bytes line also under-predicted all three MoE models, so neither line predicts them within the registered uncertainty. {{OR}} For the remainder (DC input minus processor rails), the record gives {{COPY: CT[Active or resident][rest] | no-answer cell}}. {{END}} Table 5 reports per-model verdicts (including the time line); in every MoE answer, `active` records size-in-memory over-predicting all three models and `resident` records bytes under-predicting all three, without by itself showing the competing line succeeded. No independent instrument checked the phase split; porting this method requires known record spans, aligned clocks, pulse calibration, and repeated runs for floors, and testing a known contrast near threshold is the next experiment.

## Code and evidence availability

{{COPY: P1-AVAIL | public release locator and SHA-256 manifest from the authorized release record}} Readers can replay Section 4's arithmetic without released captures on 30 synthetic worked cases via `python3 -m unittest tests.independent_recompute.test_examples` (standard-library Python only; full report, Appendix D).

## References

1. A. Benazir and F. X. Lin. "Benchmarking and Characterization of Large Language Model Inference on Apple Silicon." *POMACS* 9(3), 2025, pp. 1–26. [DOI:10.1145/3771563](https://doi.org/10.1145/3771563).
2. J. Saad-Falcon, A. Narayan, et al. "Intelligence per Watt: Measuring Intelligence Efficiency of Local AI." arXiv:2511.07885, 2025.
3. B. A. Nosek, C. R. Ebersole, A. C. DeHaven, and D. T. Mellor. "The Preregistration Revolution." *PNAS* 115(11), 2018, pp. 2600–2606. [DOI:10.1073/pnas.1708274114](https://doi.org/10.1073/pnas.1708274114).
4. J. R. Klein and A. Roodman. "Blind Analysis in Nuclear and Particle Physics." *Annual Review of Nuclear and Particle Science* 55, 2005, pp. 141–163. [DOI:10.1146/annurev.nucl.55.090704.151521](https://doi.org/10.1146/annurev.nucl.55.090704.151521).
5. Z. Li et al. "Prima.cpp: Fast 30-70B LLM Inference on Heterogeneous and Low-Resource Home Clusters." *ICLR*, 2026. arXiv:2504.08791.
6. O. Basit, Y. Liu, Z. J. Kong, and Y. C. Hu. "DualScale: Energy-Efficient Disaggregated LLM Serving via Phase-Aware Placement and DVFS." arXiv:2602.18755, 2026.
7. J. Li, Y. Zhu, B. Chen, E. K. Lee, and K. Nahrstedt. "Revisiting Disaggregated Large Language Model Serving for Performance and Energy Implications." *EuroMLSys '26*, 2026, pp. 397–406. [DOI:10.1145/3805621.3807662](https://doi.org/10.1145/3805621.3807662).
8. Y. Guo and S. Joshi. "SplitZip: Ultra Fast Lossless KV Compression for Disaggregated LLM Serving." arXiv:2605.01708, 2026.
9. K. N. Khan, M. Hirki, T. Niemi, J. K. Nurminen, and Z. Ou. "RAPL in Action: Experiences in Using RAPL for Power Measurements." *ACM TOMPECS* 3(2), 2018, Article 9. [DOI:10.1145/3177754](https://doi.org/10.1145/3177754).
10. M. Jay, V. Ostapenco, L. Lefèvre, D. Trystram, A.-C. Orgerie, and B. Fichel. "An Experimental Comparison of Software-Based Power Meters: Focus on CPU and GPU." *IEEE/ACM CCGrid*, 2023, pp. 106–118. [DOI:10.1109/CCGrid57682.2023.00020](https://doi.org/10.1109/CCGrid57682.2023.00020).
11. B. Ma, A. Afzal, J. Eitzinger, and G. Wellein. "The Illusion of Power Capping in LLM Decode: A Phase-Aware Energy Characterisation Across Attention Architectures." arXiv:2605.11999, 2026.
12. M. Hähnel, B. Döbel, M. Völp, and H. Härtig. "Measuring energy consumption for short code paths using RAPL." *ACM SIGMETRICS Performance Evaluation Review* 40(3), 2012, pp. 13–17. [DOI:10.1145/2425248.2425252](https://doi.org/10.1145/2425248.2425252).
13. M. Dauner, M. Steinberg, A. Brunnert, B. Schicker, and B. Zönnchen. "Evaluating the Influence of Measurement Frequency on Energy Readings Using Intel RAPL and NVIDIA NVML." *HotCarbon '26*, 2026.
14. C. Niu, W. Zhang, J. Li, Y. Zhao, T. Wang, X. Wang, and Y. Chen. "TokenPowerBench: Benchmarking the Power Consumption of LLM Inference." *AAAI* 40(38), 2026, pp. 32582–32590. arXiv:2512.03024.
15. B. Ruf and M. Detyniecki. "The Cost of Context: Profiling the Energy Footprint of Input Tokens in Large Language Models." *HotCarbon '26*, 2026.
16. Z. Zhuang, Y. Li, and Z. Fan. "Pre-Registering the Detectable Effect: A Paired-MDE Budget for 4-bit Quantization Benchmarks, with a Pilot Audit." arXiv:2605.28873, 2026.
17. S. Williams, A. Waterman, and D. Patterson. "Roofline: An Insightful Visual Performance Model for Multicore Architectures." *Communications of the ACM* 52(4), 2009, pp. 65–76. [DOI:10.1145/1498765.1498785](https://doi.org/10.1145/1498765.1498785).
18. R. Pope et al. "Efficiently Scaling Transformer Inference." *Proceedings of Machine Learning and Systems (MLSys)* 5, 2023, pp. 606–624. arXiv:2211.05102.
19. J.-W. Chung et al. "The ML.ENERGY Benchmark: Toward Automated Inference Energy Measurement and Optimization." *NeurIPS Datasets and Benchmarks Track*, 2025. arXiv:2505.06371.
20. S. Holm. "A Simple Sequentially Rejective Multiple Test Procedure." *Scandinavian Journal of Statistics* 6(2), 1979, pp. 65–70. https://www.jstor.org/stable/4615733.

## Appendix A. Terms

Every term of art, registered label, and symbol used in the short paper appears below in reading order. Each symbol has exactly one meaning throughout the main text and appendices; letters that Appendix C quotes as names used in code are not symbols of the paper.

### Terms of art and registered labels

| Term or label | Plain definition | First use |
|---|---|---|
| Prefill | Request phase that processes the full prompt and computes the first output token | Abstract (built §1) |
| Decode | Request phase that generates each remaining output token, one forward pass per token | Abstract (built §1) |
| Forward pass | One full pass through the model's layers to compute a single output token | Abstract (built §1) |
| Token | Short unit of text (word, subword, or digit) processed or emitted by an LLM | Abstract (built §1) |
| Pre-registration | Written specification of counting rules, exclusions, estimators, thresholds, and disclosures committed before collection | Abstract (built §1) |
| Detection floor | Registered, session-specific decision threshold below which a two-model difference is not reported as a direction | Abstract (built §4.5) |
| Small-sample guard factor | Multiplier $\sqrt{9/(n - 1)}$ applied to a floor form when kept-unit count $n < 10$ (1 for $n \ge 10$) | Abstract (built §4.5) |
| Timing bound | Largest change in a run's assigned phase energy over independent boundary moves $\pm g$ and common record shifts $\pm m_{\mathrm{clk}}$ | Abstract (built §4.2) |
| Session | One unattended multi-hour collection run on the idle laptop executing one frozen plan | Abstract (built §1) |
| Processor rails | Combined CPU, GPU, and neural-engine (ANE) power as reported by macOS `powermetrics`; excludes memory, storage, fans, conversion, and display | Abstract (built §3.1) |
| DC input | Energy entering the laptop after its power adapter: USB-C input plus net battery discharge (excludes adapter AC-to-DC loss) | Abstract (built §3.2) |
| Dense model | Model that uses all of its weights on every forward pass | Abstract (built §1) |
| Mixture-of-experts (MoE) model; experts | Model storing $E$ groups of weights (*experts*) per layer and routing each token through only $k < E$ of them (plus any shared experts) | Abstract (built §1) |
| Fit set; held out | Study 2's three dense training models used to fit predictor lines, and seven test models predicted from those committed lines | Abstract (built §7) |
| Verdict (`bytes`, `resident`, `time`, `unresolved`, `neither`, `missing`, `H1 requires complete fit cells`) | Registered single-model predictive outcome in Study 2 (`H1` is the pre-registration's name for this three-predictor test) | Abstract (built §7) |
| MoE answer (`active`, `resident`, `mixed`) | Registered joint outcome over the three MoE models per point of measurement: `active` names bytes actively used per pass (assigned if size-in-memory over-predicts all three), `resident` names size resident in memory (assigned if bytes under-predicts all three), else `mixed` | Abstract (`S7-HEADLINE`, built §7) |
| KV cache | Stored attention keys and values from earlier tokens, read from memory on each decode forward pass | §1 |
| Power record | One `powermetrics` output reporting average processor-rail power over the elapsed time since the previous record | §1 |
| Allocation | Assigning record energy across phases by time overlap under constant within-record power, rather than measuring physical hardware split | Abstract (built §4.1) |
| Run; measured request | One inference request executed in its own OS process under one continuous `powermetrics` stream; the timed inference call inside a run whose phase energy is recorded | §1 (built §4.1) |
| Primary sessions | The initial set of three analyzed Study 1 sessions (1.7B floor, 8B floor, contrast) | §1 (built §5) |
| Replication sessions | Nine later-day Study 1 sessions (three per plan) collected under the replication registration | §1 (built §5) |
| Masking | Withholding measured energies and derived numeric outcomes from everyone doing the work until a recorded release | §1 (built §5) |
| Full report | The registered, machine-checked report (`docs/paper/paper1/paper1.md`) published as this short paper's supplement | §1 |
| Single-source | Quantity computed by one implementation only (not cross-checked by a second program) | §1 (built §5) |
| Statistical half-width | Conditional 95% Student-$t$ half-width $h$ of the stratified cell mean $m$ | Abstract (built §4.4) |
| Applicable floor | Larger of the two compared models' detection floors for a phase; a contrast must exceed it to report a direction | §1 (built §4.5) |
| USB-C input | Energy integrated from the inline USB-C meter (voltage × current at 50 Hz) between the adapter and MagSafe cable | §3.2 |
| Battery term | Signed energy from the laptop's internal battery gauge (current × voltage), positive while discharging and negative while charging | §3.2 |
| Remainder (`rest`) | Computed difference DC input minus processor rails; includes memory, storage, fans, internal conversion losses, and both instruments' errors, not a measured component | §3.2 |
| Point of measurement | One of the three energy locations reported in Study 2: processor rails, DC input, or remainder | §3.2 |
| Drift allowance | Larger of the drift-check bound and the span of starting mean, midpoint reference, and final mean | Abstract (built §4.3) |
| Known-bytes stream test | Non-claim test comparing matched 32 MiB GPU reads to new versus repeated addresses to measure sensitivity to address reuse | §3.3 |
| Idle baseline | Quiet recording (~75 s, 576 `powermetrics` records) starting each run before the warm-up and measured request | Abstract (built §4.1) |
| Clean session | Session with zero battery current during measured requests and no session-level meter warning | §3.4 |
| Gross energy | Phase energy with no idle power subtracted | §4.1 |
| Calibration bound | Largest pulse-edge displacement across 59 commanded 1 s GPU pulses plus clock-placement uncertainty, combined across opening and closing captures into $b_{\mathrm{op}}$ | §4.2 |
| Flag | Logged condition code whose pre-registered catalog assigns exactly one effect: exclude the run (and its quad), exclude the session, or disclose only | §4.2 |
| Clock step | Sudden jump in the wall clock relative to the monotonic clock; a physical hazard discarding the session | §4.2 |
| Reference workload | Fixed Qwen2.5-1.5B request (1,024-token prompt, 256 output tokens) run solely to track within-session drift | §4.3 |
| Drift check | Test comparing final and starting reference means against a bound from the first 12 valid initial reference runs; failing excludes the session | §4.3 |
| Cell | One reported phase energy for one model, phase, and session | §4.4 |
| Floor session | Session measuring one model's cells and detection floors using 10 repeats and 10 null quads per phase | §4.4 |
| Repeat; null quad; unit; kept unit | Single run; four consecutive identical-workload runs in symmetric 1–2–2–1 order (registered name: ABBA; Abstract introduces quads as four-run groups); one repeat or one whole quad; a unit with no failing run | §4.4 |
| Recorded allowance | Stratified mean of per-run timing bounds plus half the drift allowance, added in full to $h$ | §4.4 |
| Attribution floor | Largest single-run timing bound among a cell's kept runs, printed beside the cell and not added to its interval | §4.4 |
| Absolute form; comparative form | Two detection-floor forms: deviations of kept repeats from their mean, and side-2 minus side-1 differences of kept null quads | §4.5 |
| Point floor | Repeatability-only floor before timing widening, small-sample guard factor, and drift | §4.5 |
| Corner widening | Recomputing the point floor at all $2^n$ vertices of the timing-uncertainty box and taking the maximum | §4.5 |
| Timing-limited (`attribution_limited`) | Floor class assigned when the largest linear deviation admitted by the runs' timing half-widths exceeds the guarded repeatability-only point floor | §4.5 |
| Dominance ratio | Corner-widened unguarded floor divided by repeatability-only unguarded point floor ($R_{\mathrm{dom}}$; comparative shared-sign replay $R_{\mathrm{cm}}$) | §4.5 |
| Contrast session; contrast quad | Session comparing two models in 10 four-run quads per phase ordered 1.7B, 8B, 8B, 1.7B | §4.6 |
| Statistical interval; decision interval | Contrast 95% Student-$t$ interval around $\bar{d}$, and that interval widened on each side by deterministic bound $D$ | §4.6 |
| Family | Group of statistical checks sharing a single nominal 0.05 familywise false-positive budget | §4.6 |
| Outcome labels (`not_estimable`, `not_resolvable`, `unresolved`, `direction_supported`) | Registered four-way precedence verdict for a model contrast | §4.6 (Fig. 4 glosses `not_resolvable`) |
| Physical hazards | Directly measured machine conditions (clock, battery, thermal, contention, disk, sampler, or live AI agent) that refuse or halt collection | §5 |
| Counting session; `replicated` | Replication session that passes its checks and enters the registered analysis; registered label recording that every counting replication contrast session matched the primary label and sign of $\bar{d}$ | §5 |
| Shared experts | MoE weight groups executed on every token alongside the $k$ routed experts | §7 |
| Floor module; collection round | 50-run set (10 repeats, 10 null quads) measuring one model in Study 2; one full sweep over all six Study 2 session groups (called a pass in the pre-registration) | §7 |
| Committed lines; envelope; consistent | Predictor OLS lines hashed and pushed before held-out release; min-to-max range of their 8 fit-endpoint predictions; overlap between envelope and measured interval | §7 |
| Research-lead session | AI-run session holding binding authority over research-design and paper rulings from November 10, 2026 (earlier AI sessions made analysis rulings during collection from October 2026) | §9 |
| Agent-process census | Periodic scan for live AI agent processes on the measurement laptop that halts or pauses collection when it detects one | §9 |

### Symbols

| Symbol | Plain definition | First use |
|---|---|---|
| $E_{\mathrm{rails}}$ | Gross energy at the processor rails (CPU + GPU + ANE from `powermetrics`, J) | §3.1 |
| $E_{\mathrm{USB}}$ | Energy measured at the inline USB-C meter (J) | §3.2 |
| $E_{\mathrm{batt}}$ | Signed battery energy term from the laptop's battery gauge (+ discharging, − charging, J) | §3.2 |
| $E_{\mathrm{DC}}$ | Laptop DC input energy, $E_{\mathrm{USB}} + E_{\mathrm{batt}}$ (J) | §3.2 |
| $E_{\mathrm{rem}}$ | Remainder energy, $E_{\mathrm{DC}} - E_{\mathrm{rails}}$ (J) | §3.2 |
| $\Delta E_{\mathrm{rails}}, \Delta E_{\mathrm{DC}}$ | Processor-rail and DC-input energy added above a run's idle baseline (J) | §3.4 |
| $f_{\mathrm{rail}}$ | Processor share of request energy added at DC input, $\Delta E_{\mathrm{rails}} / \Delta E_{\mathrm{DC}}$ | §3.4 |
| $b_{\mathrm{op}}$ | Session operative calibration bound combining opening and closing pulse bounds with $a_{\min}$ (ms) | §4 (Fig. 2c, built §4.2) |
| $s$ | Within-run clock spread: span of bracketed wall-minus-monotonic clock offsets (ms) | §4 (Fig. 2c, built §4.2) |
| $m_{\mathrm{clk}}$ | Effective clock bound on a common time shift of all power records in a run (ms) | §4 (Fig. 2c, built §4.2) |
| $g$ | Per-boundary independent timing sensitivity bound, $g = b_{\mathrm{op}} + s$ (ms) | §4 (Fig. 2c, built §4.2) |
| $a_{\min}$ | Pre-registered minimum calibration bracket allowance (14.531 ms primary, 10.818 ms replication) | §4.2 |
| $A_{\mathrm{drift}}$ | Session gross drift allowance from reference runs (J) | §4.3 |
| $r, q$ | Kept repeat phase energies and kept null-quad mean energies in a cell (J) | §4.4 |
| $m$ | Stratified cell mean phase energy, $0.2\,\text{mean}(r) + 0.8\,\text{mean}(q)$ (J) | §4.4 |
| $h$ | Conditional 95% Student-$t$ statistical half-width of $m$ (J) | §4.4 |
| $B$ | Cell recorded allowance: stratified mean timing bound plus $\frac{1}{2} A_{\mathrm{drift}}$ (J) | §4.4 |
| $X$ | Cell attribution floor: largest single-run timing bound among kept runs (J) | §4.4 |
| $n$ | Number of kept units entering a floor form or contrast | §4.5 |
| $\hat{\sigma}$ | Sample standard deviation (divisor $n - 1$; subscripted $\hat{\sigma}_r, \hat{\sigma}_q, \hat{\sigma}_d, \hat{\sigma}_{\mathrm{ref}}$ in Appendix C) | §4.5 |
| $t_{\mathrm{crit}}$ | Two-sided Student-$t$ critical quantile (tabulated 3-dp value $t^*$ in drift bounds, point floors, and contrasts; exact quantile in phase-mean intervals) | §4.5 |
| $\nu_j, \bar{\nu}$ | Null-quad side-2 minus side-1 difference in kept null quad $j$ and mean null-quad difference in the comparative detection floor (J) | §4.5 |
| $R_{\mathrm{dom}}$ | Independent-corner dominance ratio (unguarded corner-widened floor ÷ point floor) | §4.5 |
| $R_{\mathrm{cm}}$ | Comparative shared-sign dominance ratio (one shared edge sign across quads) | §4.5 |
| $d_j, \bar{d}$ | Contrast difference in kept quad $j$ (8B minus 1.7B) and mean contrast over kept quads (J) | §4.6 |
| $D$ | Contrast deterministic bound added to each end of the statistical interval (J) | §4.6 |
| $\alpha$ | Nominal familywise significance level (0.05) | §4.6 |
| $p$, $\tilde{p}$ | A contrast's two-sided $p$-value before Holm adjustment, and after it ("adjusted $p$" in the main text) | §4.6 |
| $k, E$ | Routed experts activated per token ($k$) out of total routed experts per layer ($E$) | §7 |
| $e$ | Gross decode energy per forward pass, total decode energy ÷ 512 (J/pass) | §7 |
| $b$ | Format-derived bytes of weights and average KV cache used per decode forward pass (GB, $10^9$ bytes) | §7 |
| $R$ | Total loaded weight storage (model size in memory, GB, $10^9$ bytes) | §7 |
| $\tau$ | Measured decode duration per forward pass, total decode time ÷ 512 (s/pass) | §7 |
| $x$ | Generic Study 2 predictor variable, $x \in \{b, R, \tau\}$ | §7 |
| $c_0, c_1$ | Intercept and slope of an ordinary least-squares Study 2 predictor line, $e = c_0 + c_1 x$ | §7 |
| $n_r, n_q$ | Kept repeat count and kept quad count in a cell (full report writes $n_b$ for $n_q$) | App. C |
| $V$ | Stratified sampling variance of the cell mean $m$ ($\text{J}^2$) | App. C |
| $w_i, w_j$ | Timing half-width of repeat $i$ or quad $j$ in corner widening (J; split into $w_{j,\mathrm{shared}} + w_{j,\mathrm{local}}$ for comparative form) | App. C |
| $g_{\mathrm{guard}}$ | Small-sample guard factor, $\sqrt{9/(n - 1)}$ for $5 \le n < 10$ and $1$ for $n \ge 10$ | App. C |
| $\mathrm{se}, t_{\mathrm{stat}}$ | Standard error of $\bar{d}$ (J) and contrast test statistic $\bar{d} / \mathrm{se}$ | App. C |
| $\gamma_0, \gamma_1, T_1$ | Affine monotonic-to-wall clock intercept, rate, and first-record wall-clock end time | App. C |
| $\theta_{\mathrm{pre},-}, \theta_{\mathrm{fp},+}$ | Monotonic readings taken just before the sampler is started and just after its first record is parsed (s) | App. C |
| $\zeta, \sigma_{\mathrm{cal}}$ | Standardized per-record power residual and baseline noise scale $\max(1.4826 \times \text{MAD},\ 0.001\text{ W})$ in calibration Huber loss | App. C |
| $u, v, \rho_{\max}, \Delta t, \tau_b$ | Study 2 meter edge allowance, battery edge allowance, max meter clock residual, 20 ms sample period, and battery lag bound | App. C |
| $E_{\mathrm{round}}, T_{\mathrm{round}}$ | Single-round cell mean decode energy and duration in Study 2 drift scaling (J, s) | App. C |
| $E_{\mathrm{mod}}, T_{\mathrm{mod}}$ | Pooled per-model decode energy and duration in Study 2 (J, s) | App. C |
| $E_{\mathrm{ref}}, T_{\mathrm{ref}}$ | Mean energy and duration of surviving reference runs in Study 2 drift scaling (J, s) | App. C |

## Appendix B. Registered sentences

The short paper paraphrases registered and research-lead-ruled fixed disclosure sentences for readability while printing the phase-attribution caveat verbatim twice (Section 6 opening and Section 8). Each entry below copies the governing verbatim text (or clearly labeled per-phase or conditional templates) from the full report (`docs/paper/paper1/paper1.md`) with its section or appendix location and maps it to where the short paper prints or paraphrases it.

| Label and full-report locator | Verbatim registered or ruled sentence (or template/excerpt where noted) | Short-paper location |
|---|---|---|
| Phase attribution (full report, Appendix C) | "Phase attribution is reported without a measured instrument phase-accounting check." | Verbatim at §6 opening and §8 ¶1; paraphrased in Abstract, §1, §10, and captions of Tables 3–4 and Fig. 5 |
| Whole-machine boundary (full report, Appendix C) | "Whole-machine DC input plus the battery term, measured at the USB-C input; the adapter's AC-to-DC loss is not included." | Paraphrased in Abstract, §1, §3.2, Fig. 1 caption, and §8 |
| Known-bytes stream test (full report, Appendix C) | "This contrast measures the response to an address-reuse change at the stated boundary. Physical traffic and the contributions of individual components were not measured." | Paraphrased in §3.3 and §8 |
| Short prefill (full report, Appendix C) | "The 42-token prefill of the decode workload is shorter than one power record and could not be resolved; as registered, no p42 value is reported." | Paraphrased in §4.1 |
| Single window (full report, Appendix C) | "The units of this cell were measured in one window; the interval covers variation within that window, not between days or windows. The repeats and quads are modelled as independent units; that is an assumption (D-179 dependence caveat)." | Paraphrased in §4.4 and §8 |
| Attribution floor (full report, Appendix C) | "Phase-edge timing alone could move the energy assigned to this phase of a single request by up to X J. The average of that bound over the kept members is already inside the interval, as part of B; X itself is not added. The bound says how far the assigned energy moves when power is taken as constant within each sampler record; it is not a bound on the physical energy of the phase." | Paraphrased in §4.4 and §8 |
| Separate windows (full report, Appendix C) | "The 1.7B and 8B reported cells were collected in separate windows in a fixed order; their difference is not a comparison (claims ladder: forced order stays below L2)." | Paraphrased in §4.6 |
| Order (full report, Appendix C) | "Every quad ran 1.7B, 8B, 8B, 1.7B in that fixed order; the order was not randomized, and the p-value assumes the quad differences are independent." | Paraphrased in §4.6 |
| Conditionality (full report, Appendix C) | "These numbers are conditional on a window that passed the registered physical-hazard checks at arm and kept at least 5 of 10 units per stratum after the registered exclusions; the kept units of each cell are printed beside it." | Paraphrased in §6.1 |
| Dominance (full report, Appendix C and Section 6.4) | *(Appendix C)* "R is a point diagnostic with no interval; 'independent' names the independent-corner component." *(Section 6.4 excerpt)* "Timing movement did not at least double every detection floor. … The registered condition for stating that timing attribution dominates the detection floor is therefore not met, and no contingent subtitle is printed." | Paraphrased in Abstract, §1, §6.3, and §10 |
| Primary contrast result (full report, Section 6.5) | *(Per-phase template, decode / 2,048-token prefill)* "On M3 Max / MLX / powermetrics SoC rails, the 8B model's [decode / 2,048-token prefill] phase used more gross processor-rail energy per request than the 1.7B model's, by [146.63 / 101.81] J (decision interval [141.35, 151.91] / [95.80, 107.82] J …). The estimate exceeds the floor gate of [10.18 / 8.84] J, both intervals exclude zero, Holm's correction rejects, and leaving out any one quad changes none of these." | Paraphrased in §6.4 (omitting internal claim-level labels) |
| Gross energy (full report, Appendix C) | "Phase energy is gross: it includes the machine's baseline power over the phase, and the 8B phase lasts longer, so part of the difference is baseline power times the extra duration." | Paraphrased in §6.4 |
| Fixed prompt (full report, Appendix C) | "The decode contrast uses one fixed prompt; no prompt-population generality is claimed." | Paraphrased in §5, §6.4, and §8 |
| Replication result (full report, Section 6.8) | *(Per-phase template, decode / 2,048-token prefill)* "The [decode / 2,048-token prefill] contrast **replicated**: every one of the 3 counting replication sessions gave the same outcome word as the primary block, *direction supported*, and the same sign of d̄. 'Replicated' describes agreement of outcome words and signs across sessions; it is not a new test and carries no new interval." | Paraphrased in §5 and §6.4 |
| Cross-window differ (full report, Appendix C) | "GAMMA's and the floor window's estimates differ by Δ J, more than their within-window intervals cover; the reported intervals understate between-window variation, which includes different interleaving and thermal history." | Paraphrased in §6.5 and §8 |
| Study 2 per-token label (full report, Appendix C) | "512 decode forward passes, one of which yields no returned token." | Paraphrased in §7 |
| Study 2 dense models (full report, Appendix C) | "Dense held-out models test linearity over the format-derived bytes range; their small rival splits do not identify the hypothesis." | Paraphrased in §7 and §8 |
| Study 2 ordering (full report, Appendix C) | "'predictions were committed before the held-out energies were unblinded', not 'before they were measured'." | Paraphrased in §7 |
| Study 2 verdict scope (full report, Appendix C) | "The word is a predictive comparison of three frozen lines fitted on three dense models. A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), so the word does not identify which physical traffic sets the energy." | Paraphrased in §7 |
| Study 2 answer `active` and `A1b` (full report, Appendix C) | *(Answer `active`)* "The answer records the resident-size line's overprediction on all three MoE models. It does not by itself show that the bytes line succeeded … The registered rule checks the resident pattern first, so it prints `active` whether or not the bytes line also misses." *(Conditional A1b, when bytes also under-predicts all three)* "At this boundary the bytes line also underpredicts all three MoE models: each measured interval lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither line predicts these models within the registered uncertainty." | Paraphrased in §7, Table 5 caption, `S7-HEADLINE`, `S7-REMAINDER`, and §10 |
| Study 2 answer `resident` (full report, Appendix C) | "The answer records the bytes line's underprediction. It does not by itself show that the resident line succeeded" | Paraphrased in §7, Table 5 caption, `S7-HEADLINE`, and §10 |
| Study 2 no answer (full report, Appendix C) | "no answer (⟨k⟩ of the three MoE models had a point)" and "no active-or-resident answer at ⟨boundary⟩" | Printed via `CT[Active or resident][*]` in Table 5 and `S7-REMAINDER`; paraphrased as "no MoE answer" in `S7-HEADLINE` |
| Study 2 multiplicity (full report, Section 7.3 and Section 11) | *(Registered multiplicity excerpt, full report, Section 7.3)* "The pack's family of inferences is the H1 consistency checks plus the H2 intervals printed as primary, protected **familywise** … by **Bonferroni** … On the primary selection and gross basis there are six, and the union bound across them is 0.30 …" *(Conditional post hoc sensitivity templates, full report, Section 11 — outcome masked)* If computed: "At a single pack-wide divisor, a post hoc sensitivity, the answers were ⟨rails⟩ at the rails, ⟨DC input⟩ at the DC input and ⟨rest⟩ for the rest (Section 7.5)." If refused: "A post hoc pack-wide sensitivity was specified and could not be computed (Section 7.5)." | Paraphrased in §7 Multiplicity and `S7-PACKWIDE` |
| Llama-3.3-70B mark (full report, Appendix C and Section 8.3) | "† Per-request decode durations of this model's pass-1 session were read and published before the stage-1 commitment (deviation BY-BLIND-1; Section 8.3). No energy was read. The model stays in the registered families." | Paraphrased in Table 5 caption and §9 (briefly noted in Abstract) |

## Appendix C. Estimator definitions and derivations

This appendix supplies the exact formulas and acceptance rules needed to rebuild every mechanism in Sections 3, 4, and 7 from the short paper alone, copied from the full report, registrations, and analysis code (cited by section, table, appendix, or function name), followed by the derivation table for every derived numeral in the main text.

### C.1 Estimator definitions and formulas

**1. Clock-line constraint set and $m_{\mathrm{clk}}$ (Section 4.2).** Source: `joulewise/uncertainty_evidence.py` (module constants, `_offset_envelope_s`, `_native_v3_constraints`, `_eliminate_alpha_v3`, `_round_outward_up`, `derive_powermetrics_anchor_v3`) and full report, Appendix F.7. Wall time is modeled as an affine function of monotonic time, $t_{\mathrm{wall}}(t_{\mathrm{mono}}) = \gamma_0 + \gamma_1 (t_{\mathrm{mono}} - \theta_0)$ (written $\alpha, \beta, m_0$ in code), where $\theta_0$ is the monotonic reading taken just before the sampler is started (`derive_powermetrics_anchor_v3`). Feasible lines satisfy three linear constraint sets in exact rational arithmetic:

- *Paired clock stamps* (`derive_powermetrics_anchor_v3`): for each reading $j$ with wall stamp $W_j$, monotonic bracket $[\theta_{j,-}, \theta_{j,+}]$, and resolution $\delta_j = \max(\text{wall\_res}_j, \text{mono\_res}_j)$,
  $$W_j - \delta_j - \gamma_1(\theta_{j,+} + \delta_j - \theta_0) \le \gamma_0 \le W_j + \delta_j - \gamma_1(\theta_{j,-} - \delta_j - \theta_0).$$
  Eliminating $\gamma_0$ across pairs constrains $\gamma_1$ (`_eliminate_alpha_v3`).
- *Causal first-record bounds* (`derive_powermetrics_anchor_v3`, `_eliminate_alpha_v3`): letting $\theta_{\mathrm{pre},-}$ be the monotonic reading taken just before the sampler is started, $\theta_{\mathrm{fp},+}$ the monotonic reading taken just after its first record is parsed, $\kappa_{\mathrm{pre}} = \theta_{\mathrm{pre},-} - \delta_{\mathrm{pre}} - \theta_0 + \Delta_{\mathrm{rec},1}$, and $\kappa_{\mathrm{fp}} = \theta_{\mathrm{fp},+} + \delta_{\mathrm{fp}} - \theta_0$, the first record's wall-clock end time $T_1$ (written $A$ in code) satisfies $\gamma_0 + \gamma_1 \kappa_{\mathrm{pre}} \le T_1 \le \gamma_0 + \gamma_1 \kappa_{\mathrm{fp}}$.
- *Whole-second native labels* (module constants, `_native_v3_constraints`, `derive_powermetrics_anchor_v3`): for each record $i$ with whole-second native wall label $N_i$ (integer floor of its wall-clock end time), cumulative elapsed time $Q_i = \sum_{\ell=2}^{i} \Delta_{\mathrm{rec},\ell}$ ($Q_1 = 0$), and fixed affine departure allowance $\eta = 250\,\mu\text{s}$,
  $$N_i - \eta \le T_1 + \gamma_1 Q_i \le N_i + 1\text{ s} + \eta.$$

Linear programming (`derive_powermetrics_anchor_v3`) first solves over a wider solver box ($|\gamma_1 - 1| \le 1{,}000\text{ ppm}$), then refuses the run if any feasible rate reaches a solver-box edge or exceeds the $\pm 50\text{ ppm}$ physical rate limit ($\gamma_{1,\min} < 1 - 50\text{ ppm}$ or $\gamma_{1,\max} > 1 + 50\text{ ppm}$). The fit also refuses the run if the wall-minus-monotonic offset spread $s$ exceeds 5 ms or if the first-parse lag (time from the first record's end to the controller's first parse of the sampler output, at the largest value the feasible lines allow) lies outside 0 to 0.25 s (module constants, `derive_powermetrics_anchor_v3`). Otherwise, the LP finds $[T_{1,\min}, T_{1,\max}]$ over feasible $(\gamma_1, T_1)$. The first record ends at midpoint $(T_{1,\min} + T_{1,\max})/2$ with half-width $H = (T_{1,\max} - T_{1,\min})/2$. With offset spread $s = \max_j (W_j - \theta_{j,-}) - \min_j (W_j - \theta_{j,+})$ (`_offset_envelope_s`), $\delta_{\max} = \max_j \delta_j$ (`derive_powermetrics_anchor_v3`), and numerical padding $\epsilon_{\mathrm{num}} = 10^{-6}\text{ s}$ (module constants),
$$m_{\mathrm{clk}} = \operatorname{round\_up}\!\left(H + \delta_{\max} + \epsilon_{\mathrm{num}} + s\right)$$
where $\operatorname{round\_up}$ (`_round_outward_up`) rounds exact rational seconds up to the least representable floating-point value at least as large (the value itself when it is exactly representable). The run is also refused if $m_{\mathrm{clk}}$ exceeds 5 ms (module constant `MAX_EFFECTIVE_CLOCK_ANCHOR_BOUND_S`), a test separate from the 5 ms limit on $s$ alone. The remaining conditions a run must meet (`registration_block5.md`, §0.14 (a), (b), and (f)) are that the record durations after the first record sum to at least 60 s, that the controller's monotonic clock spans at least that sum from just before it starts the sampler to after it parses the sampler output, that the whole-second label changes at least twice, and that the inputs are sound as condition (f) lists them. No realized claim-session $s$, $m_{\mathrm{clk}}$, or $b_{\mathrm{op}}$ in milliseconds is printed in a tracked file (full report, Appendix F.7; for non-claim rehearsal sessions, the replication registration, Section 3.3, prints $b_{\mathrm{op}}$ values of 41.3, 41.4, and 51.0 ms).

**2. Pulse calibration fit tolerance, acceptance, and replication handling (Section 4.2).** Source: full report, Appendix F.7; `joulewise/powermetrics_fiducial.py` (module constants, `_huber`, `_overlap_fraction`, `_pulse_loss`, `_baseline_stats`, `_fit_pulse`); `configs/campaigns/v5_claim_25g83/registration_block5.md` (§0.11); `docs/registrations/block6_replication_DRAFT.md` (§3.2, §3.3, and §8.6). For each of the 59 commanded 1 s GPU pulses, the dimensionless fit loss sums the Huber loss (constant 1.345: $\frac{1}{2}\zeta^2$ for $|\zeta| \le 1.345$, else $1.345(|\zeta| - 1.345/2)$) over every record overlapping within 0.75 s of the commanded pulse (`_huber`, `_pulse_loss`), where each record's standardized residual is $\zeta = (\text{record power} - \text{baseline} - \text{amplitude} \times \text{overlap fraction}) / \sigma_{\mathrm{cal}}$ (`_overlap_fraction`), baseline is the median power of records outside every pulse's 0.75 s margin, amplitude is fixed before the edge search (not fitted) as the median power of records lying wholly between 0.25 s after the commanded onset and 0.25 s before the commanded offset, minus the baseline (`_fit_pulse`), and noise scale $\sigma_{\mathrm{cal}} = \max(1.4826 \times \text{MAD},\ 0.001\text{ W})$ uses those baseline records' median absolute deviation (`_baseline_stats`). The fit projects every onset and offset displacement with loss at most $\text{best loss} + \max(1,\ 0.05 \times \text{best loss})$ (`_fit_pulse`), then widens each edge interval by that pulse's commanded-stamp half-width. The capture bound is the largest absolute endpoint across all 59 pulses plus trace clock-placement uncertainty, and $b_{\mathrm{op}} = \max(\text{opening}, \text{closing}) + \max(|\text{closing} - \text{opening}|,\ a_{\min})$.

- *Primary acceptance* (`registration_block5.md`, §0.11; 24 quiet captures): opening bound $\le 0.036462861644980\text{ s}$ (36.46 ms, largest of the 24); $a_{\min} = 0.014531\text{ s}$ (14.531 ms, their range); $\max(|\text{closing} - \text{opening}|,\ a_{\min}) \le 0.01550217418713139\text{ s}$ (15.50 ms). Exceeding either excludes the session.
- *Replication acceptance* (`block6_replication_DRAFT.md`, §3.2, §3.3, and §8.6; 13 quiet captures): alignment reference $37.054941476587\text{ ms}$ (37.05 ms, largest of the 13); $a_{\min} = 10.818\text{ ms}$ (registered floor binding over the 9.675 ms range); drift budget $15.50217418713139\text{ ms}$. Exceeding the alignment reference or drift budget records a disclose-only flag rather than excluding the session; the opening bound enters $b_{\mathrm{op}}$ directly through $\max(\text{opening}, \text{closing})$ with no added penalty. A 139 ms ceiling applies to the final operative bound $b_{\mathrm{op}}$ for 1.7B and contrast sessions (no ceiling for 8B), with an early stop at the opening capture if $\text{opening} + a_{\min}$ already exceeds 139 ms (since closing can only leave $b_{\mathrm{op}}$ at least as large).

**3. Drift screen bound and allowance (Section 4.3).** Source: full report, Appendix D.6 and Appendix F.11; `configs/campaigns/v5_claim_25g83/registration_block5.md` (§5.3); `docs/registrations/block6_replication_DRAFT.md` (§1.8); `joulewise/whole_window.py` (`build_neg8_drift_bound_artifact`, `neg8_count_adjusted_bound`); `joulewise/aggregate.py` (`student_t_critical_95`). From the first 12 valid runs of the 18-run initial reference corpus in committed order—or all surviving runs when fewer than 12 survive, with a minimum of 10 in primary sessions and 6 in replication sessions—let $n_s$ and $n_e$ be the surviving start and end reference counts, $U_j$ the mean of the corpus's $j$ largest energies, $L_j$ the mean of its $j$ smallest, $\hat{\sigma}_{\mathrm{ref}}$ the sample SD of the clean corpus, and $t^*_{\mathrm{ref}}$ the tabulated two-sided 95% Student-$t$ critical value rounded to three decimal places at $n_{\mathrm{corpus}} - 1$ degrees of freedom (e.g., 2.262 at 9 df; `student_t_critical_95`):
$$\text{bound}(n_s, n_e) = \max\!\left(\max(U_{n_s} - L_{n_e},\ U_{n_e} - L_{n_s}),\ t^*_{\mathrm{ref}}\,\hat{\sigma}_{\mathrm{ref}}\sqrt{\frac{1}{n_s} + \frac{1}{n_e}}\right).$$
The session passes if $|\text{end mean} - \text{start mean}| \le \text{bound}(n_s, n_e)$ on both gross and idle-subtracted reference energies. On the gross family, $A_{\mathrm{drift}} = \max(\text{bound},\ \text{spread})$, where $\text{spread}$ is the maximum minus minimum of starting mean, midpoint energy, and final mean; when the midpoint reference is lost, only starting and final means enter the span (full report, Appendix F.11).

**4. Cell mean, variance, degrees of freedom, and interval (Section 4.4).** Source: full report, Appendix F.8; `configs/campaigns/v5_claim_25g83/analysis_plan_block5.md` (§4). With $n_r$ kept repeats ($r$) and $n_q$ kept null-quad averages ($q$; written $n_b$ in the full report), sample SDs $\hat{\sigma}_r, \hat{\sigma}_q$ (divisor $n - 1$), and exact two-sided 95% Student-$t$ quantile $t_{0.975,\ \min(n_r, n_q) - 1}$ (e.g., 2.262157162798205 at 9 df, not the three-decimal table):
$$m = 0.2\,\operatorname{mean}(r) + 0.8\,\operatorname{mean}(q), \qquad V = 0.04\,\frac{\hat{\sigma}_r^2}{n_r} + 0.64\,\frac{\hat{\sigma}_q^2}{n_q}, \qquad h = t_{0.975,\ \min(n_r, n_q) - 1}\,\sqrt{V}.$$
$B$ sums three stratified averages ($0.2 \times \text{repeat mean} + 0.8 \times \text{quad-member mean}$) of per-run timing bounds, interpolation bounds (identically zero for interval-support records), and $\frac{1}{2} A_{\mathrm{drift}}$. Interval: $[m - h - B,\ m + h + B]$, unclamped.

**5. Detection floor, comparative corner widths, timing-limited test, and dominance ratios (Section 4.5).** Source: full report, Appendices F.9 and F.10; `configs/campaigns/v5_claim_25g83/analysis_plan_block5.md` (§5 and §6); `joulewise/detection_floor.py` (`build_method_block`, `absolute_false_effect_floor`, `comparative_false_effect_floor`, `admissible_set_uncertainty_dominates_point_floor`, `_linear_corner_widened_max`, `_add_attribution_limit_metadata`); `joulewise/aggregate.py` (`student_t_critical_95`).

- *Point floor:* Both forms use the tabulated three-decimal two-sided 95% Student-$t$ critical value $t^*_{n-1}$ (`student_t_critical_95`, e.g., 2.262 at 9 df). Absolute form ($n = n_r$ kept repeats $r_i$, deviations $\tilde{r}_i = r_i - \bar{r}$, sample SD $\hat{\sigma}$): $\text{point} = \max(\max_i |\tilde{r}_i|,\ t^*_{n-1}\,\hat{\sigma}\sqrt{1 + 1/n})$. Comparative form ($n = n_q$ kept null-quad differences $\nu_j = (y_{j,1} + y_{j,2} - z_{j,1} - z_{j,2})/2$, not re-centered, sample SD $\hat{\sigma}$): $\text{point} = \max(\max_j |\nu_j|,\ |\bar{\nu}| + t^*_{n-1}\,\hat{\sigma}\sqrt{1 + 1/n})$.
- *Corner half-widths $w_i, w_j$:* For the absolute form, $w_i$ is the run's timing bound (maximum $|\Delta E_{\mathrm{rails}}|$ over independent boundary moves $\pm g$ and common trace shift $\pm m_{\mathrm{clk}}$, plus zero interpolation bound). For the comparative form (`analysis_plan_block5.md`, §5), within quad $j$ the phase onset and offset are treated as shared across its four runs and each swept across $[-b_{\mathrm{op}}, b_{\mathrm{op}}]$; with $\nu_{j,0}$ the null-quad difference at zero shift, the shared width is
  $$w_{j,\mathrm{shared}} = \max\!\left(|\nu_{\min,\mathrm{on}} - \nu_{j,0} + \nu_{\min,\mathrm{off}} - \nu_{j,0}|,\ |\nu_{\max,\mathrm{on}} - \nu_{j,0} + \nu_{\max,\mathrm{off}} - \nu_{j,0}|\right) + |\nu_{j,0} - \nu_j|,$$
  and the local width $w_{j,\mathrm{local}}$ is half the sum of the four runs' residual timing bounds evaluated at $b_{\mathrm{op}} = 0$ (retaining only $m_{\mathrm{clk}}$ and $s$); $w_j = w_{j,\mathrm{shared}} + w_{j,\mathrm{local}}$. Corner-widened floor is the maximum point floor over all $2^n$ vertices ($r_i \pm w_i$ or $\nu_j \pm w_j$, refused if $n > 16$).
- *Guard and drift:* Guard factor $g_{\mathrm{guard}}(n) = \sqrt{9/(n-1)}$ for $5 \le n < 10$ (1 for $n \ge 10$); guarded operative floor $= g_{\mathrm{guard}}(n)\,\max(\text{point}, \text{corner-widened})$; then add $A_{\mathrm{drift}}$ once per form. Cell floor is $\max(\text{absolute}, \text{comparative})$; applicable floor is the larger of both models' floors.
- *Timing-limited test (`attribution_limited`, `admissible_set_uncertainty_dominates_point_floor`):* Assigned when the largest linear deviation admitted by the widths exceeds $g_{\mathrm{guard}}(n)\cdot \text{point}$: for the absolute form,
  $$\max_i\!\left(|\tilde{r}_i| + w_i\frac{n-1}{n} + \frac{\sum_{\ell \ne i} w_\ell}{n}\right) > g_{\mathrm{guard}}(n)\cdot \text{point},$$
  and for the comparative form, the largest corner-widened linear bound $\max_j (|\nu_j| + w_j)$ exceeds $g_{\mathrm{guard}}(n)\cdot \text{point}$ (`_linear_corner_widened_max`).
- *Dominance ratios (full report, Appendix F.10; `analysis_plan_block5.md`, §6):* $R_{\mathrm{dom}} = \text{corner-widened (unguarded)} / \text{point (unguarded)}$. For comparative $R_{\mathrm{cm}}$, the numerator instead maximizes the point floor over one shared sign $\sigma_{\mathrm{cm}} \in \{-1, +1\}$ applied to $w_{j,\mathrm{shared}}$ across all kept quads together with independent signs on each $w_{j,\mathrm{local}}$.

**6. Model contrasts, test statistic, and `not_resolvable` rules (Section 4.6).** Source: full report, Appendix F.12; `configs/campaigns/v5_claim_25g83/analysis_plan_block5.md` (§7.1 and §7.2). Over $n \ge 5$ kept contrast quads with $d_j = (y_{j,1} + y_{j,2})/2 - (z_{j,1} + z_{j,2})/2$ (8B minus 1.7B): $\bar{d} = \operatorname{mean}(d_j)$, $\mathrm{se} = \hat{\sigma}_d / \sqrt{n}$, statistical interval $\bar{d} \pm t^*\,\mathrm{se}$ with $t^* = \operatorname{round}(t_{0.975, n-1}, 3)$, deterministic bound $D$ equal to the mean over kept quads of each quad's (side-1 mean bound + side-2 mean bound) summed across bound kinds, decision interval $[\bar{d} - t^*\mathrm{se} - D,\ \bar{d} + t^*\mathrm{se} + D]$. Test statistic: $t_{\mathrm{stat}} = \bar{d} / \mathrm{se}$, two-sided Student-$t$ $p$-value ($n - 1$ degrees of freedom). Holm adjustment (two hypotheses, $p_{(1)} \le p_{(2)}$): $\tilde{p}_{(1)} = \min(1, 2p_{(1)})$, $\tilde{p}_{(2)} = \min(1, \max(2p_{(1)}, p_{(2)}))$, rejected when $\tilde{p} \le 0.05$. Complete `not_resolvable` conditions (full report, Appendix F.12): no floor is available, a required error term is unknown (including an undefined drift screen leaving no $D$), $|\bar{d}| \le \text{applicable floor}$, or the decision interval contains zero while the statistical interval does not.

**7. Study 2 cell intervals, envelopes, and synthetic example (Section 7).** Source: full report, Appendix D.6, Appendix I.3, and Table 15; Study 2 registration (`docs/registrations/bytes_pack_v1.md` at commit `912cf8c3a`, §8). Each model, collection round, and point of measurement uses Section 4.4's stratified estimator with two modifications: (i) $h$ uses the Bonferroni Student-$t$ quantile at $1 - 0.05/(2 \times 21)$ ($21 = 7\text{ held-out models} \times 3\text{ lines}$), and (ii) $B$ combines point-specific timing bounds (rails: run timing bound; DC input: $u + v$; remainder: rail timing bound $+ u + v$) with scaled drift $\frac{1}{2} A_{\mathrm{drift},\mathrm{pt}} \times \max(1,\ E_{\mathrm{round}}/E_{\mathrm{ref}},\ T_{\mathrm{round}}/T_{\mathrm{ref}})$, where $A_{\mathrm{drift},\mathrm{pt}}$ is the session's drift allowance computed from reference whole-request energies at that point of measurement, $E_{\mathrm{round}}$ and $T_{\mathrm{round}}$ are that round's cell mean decode energy and duration, and $E_{\mathrm{ref}}$ and $T_{\mathrm{ref}}$ are those of the surviving reference runs. Here $u = (P_{\mathrm{start}} + P_{\mathrm{end}})(\rho_{\max} + \Delta t)$ uses the largest meter power adjacent to or within $\pm \rho_{\max}$ of each decode edge, the largest absolute clock-fit residual $\rho_{\max}$, and $\Delta t = 20\text{ ms}$; $v$ sums absolute battery energy in polls received within $\tau_b = 2\text{ s} + \max(\text{poll interval})$ after each decode edge. With two computed rounds, pooled model energy $E_{\mathrm{mod}}$ is the mean of the rounds' $m$, its half-width is the mean of the rounds' $(h + B)$, and $T_{\mathrm{mod}}$ is the mean of the rounds' $T_{\mathrm{round}}$; if only one round survives (the other refuses or its withheld file is missing), a pre-registered one-round fallback uses the surviving round alone; if neither round computes, the model has no point and no verdict (full report, Appendix I.3). From the model values, $e = E_{\mathrm{mod}}/512$ and $\tau = T_{\mathrm{mod}}/512$. For each predictor $x \in \{b, R, \tau\}$, OLS fits $e = c_0 + c_1 x$ over the three fit-set points; the envelope is the min-to-max prediction over all $2³ = 8$ combinations of fit-point interval endpoints. The synthetic worked example in Section 7 uses the registration's rounded pilot regressors rather than the three-decimal manifest entries in Table 5 (Study 2 registration, Section 8; full report, Appendix I.3): fit-set bytes per pass $b = 1.2322$, $2.6027$, $4.5974\text{ GB}$, size in memory $R = 0.9680$, $2.2629$, $4.6077\text{ GB}$, and time per pass $\tau = 2.37/512$, $4.48/512$, $7.70/512\text{ s}$; held-out $b = 1.9378\text{ GB}$, $R = 17.1746\text{ GB}$, and $\tau = 5.55/512\text{ s}$ (the registration prints this $\tau$ only as $0.010840\text{ s}$, which gives $[0.050715, 0.052715]\text{ J}$; its printed time envelope $[0.050714, 0.052714]\text{ J}$ is reproduced by $5.55/512\text{ s}$, the pilot's held-out decode duration rounded to hundredths of a second like the fit durations, from `docs/design/bytes_pilot/summary_rows.json` at the same commit). All envelope ends are rounded to nearest, as the registration prints them.

### C.2 Derived numbers in the short paper

Every derived number printed in the main text is listed below with its exact formula, copied source operands, exact value, and editorial display rounding (all use half-to-even nearest rounding; no tie occurred; these display precisions are short-paper editorial choices rather than registered rules). Figures in Table 3, Section 6, and Section 10 that already appear in the full report's Table S10 (full report, Appendix H.11, Table S10: `±1.6% to ±11%`, `4.5%`, `11%`, `1.6%`, `2.4%`, `19 to 29`, `22.2`, `5% to 31%`, `0.25%`, `0.16%`, `under 0.2%`, `14.4`, and prefill `11.5`) are copied verbatim from the full report's Table S10 rather than re-derived here.

| Printed value | Where printed | Formula and copied source operands | Exact value | Display rounding (editorial) | Operand sources |
|---|---|---|---|---|---|
| `36`, `38` (%) | Abstract, §1, §3.4, §10 | `0.36 × 100`, `0.38 × 100` | `36`, `38` | 0 dp nearest | full report, Section 3.4 and Table S10 |
| `0.966`, `0.971` | §3.4 | `min` and `max` of `0.970861`, `0.965836`, `0.968834` | `0.965836`, `0.970861` | 3 dp nearest | `docs/process_traces/2026-10-07-block5-seal/SEAL_RECORD.md` (Addendum 5, Verification and replay) |
| `1.84`, `2.16`, `0.054` | §4.1, §4.2, Fig. 2a | `40 × 46 / 1000`, `40 × (100 − 46) / 1000`, `(100 − 46) / 1000` (constructed illustrative example: boundary placed 46 ms into a 100 ms, 40 W record; a separate 46 ms earlier edge displacement shifts that 1.84 J slice) | `1.84`, `2.16`, `0.054` | exact | Schematic `docs/paper/paper1/figures/fig_p1s_phase_split.svg` (constructed boundary placement); full report, Appendix D.2 (40 W power and 46 ms edge displacement); full report, Section 3.1 (100 ms nominal record) |
| `36.46`, `15.50` (ms) | §4.2 | `0.036462861644980 × 1000`, `0.01550217418713139 × 1000` | `36.462861644980`, `15.50217418713139` | 2 dp nearest | `configs/campaigns/v5_claim_25g83/registration_block5.md` (§0.11; `36.46` also verbatim in `docs/registrations/block6_replication_DRAFT.md`, §3.2) |
| `9.8`, `8.7`, `12.3`, `11.5` | Abstract, §1, §6.2, Fig. 5a, §10 | `5.77 / 0.591`, `8.22 / 0.945`, `10.18 / 0.827`, `8.84 / 0.771` | `9.7631…`, `8.6984…`, `12.3095…`, `11.4656…` | 1 dp nearest | full report, Section 6.3, Appendix H.4, and Tables 3 and 4 (floors and point floors) |
| `2.2`, `9.4` | Abstract | `min` and `max` of the eight independent $R_{\mathrm{dom}}$ ratios (`2.2109` to `9.3794`) | `2.2109`, `9.3794` | 1 dp nearest | full report, Appendix H.4 (Table 4) |
| `0.422` (J) | §6.5 | `abs(−0.422)` (expressed as directional "lower by") | `0.422` | 3 dp nearest | full report, Section 6.6, Section 6.8, and Appendix H.6 |
| `8.9`, `20.7` (and `13.0` for 122B) | §7 | `17.175 / 1.938`, `44.844 / 2.166`, `68.691 / 5.281` | `8.8622…`, `20.7036…`, `13.0071…` | 1 dp nearest | full report, Section 7.2 and Table 7 (`R` and `b`) |

## Appendix D. Table crosswalk

This appendix maps each table, figure, and reference in the short paper to its source in the full report (`docs/paper/paper1/paper1.md`), released evidence records, and second-implementation check coverage (adapted from full report, Appendix E, Table E4).

### Table D1. Short-paper tables and figures crosswalk

| Short-paper asset | Full-report tables, figures, or appendices | Released record or tracked source | Second-implementation coverage | Notes |
|---|---|---|---|---|
| Table 1 | full report, Table 16 | [Instrumentation contract](paper1.md#L1938) | Shared inputs | Sampling and timing specifications. |
| Table 2 | full report, Appendix F.3 | [Known-bytes test](paper1.md#L1964); [released test record](../../process_traces/2026-10-31-magistrate-5cbfbcfc/KB-SLOT-FILL.md) | Reading rule applied to the released test record. | Matched GPU address streams. |
| Table 3 | full report, Tables 2, 3, 4, S5 and S10 | [Primary released cells and floors](paper1.md#L374); [primary release](../../analysis/b5/RESULTS.md) | Compared primary arithmetic on shared inputs; see full report, Table S8. | Relative widths use printed interval endpoints. |
| Table 4 | full report, Tables 5, 6, 19 and 20 | [Released contrasts and replication comparison](paper1.md#L547) | Compared contrast arithmetic. Replication floor estimates are single-source and reader-verified; coverage by field in full report, Tables S8 and S9. | First-program-only rows carry no comparator verdict. |
| Table 5 | full report, Tables 7 and 9 and full report, Section 7.5 | [Roster and registered result specifications](paper1.md#L639) | Roster counted from model files. The twin compares the registered analysis and a separate reader verifies the printed result keys. | Outcome and answer cells await the checked fill. |
| Figure 1 | full report, Table 16 and full report, Section 3.2 | [Instrument boundaries](paper1.md#L1938); [tracked figure](figures/fig_p1_power_path.svg) | Schematic | Power path and points of measurement. |
| Figure 2 | full report, Figure 1 and full report, Section 4 | [Phase allocation and worked example](paper1.md#L204); [tracked figure](figures/fig_p1s_phase_split.svg) | Schematic | Example powers and offsets illustrate the calculation. |
| Figure 3 | full report, Section 4.2 and full report, Table 13 | [Clock constraints](paper1.md#L256); [tracked figure](figures/fig_p1_clock_fit.svg) | Schematic | Admissible clocks and record placement. |
| Figure 4 | full report, Section 4.5 and full report, Appendix F.9 | [Detection-floor definition](paper1.md#L2277); [tracked figure](figures/fig_p1s_floor.svg) | Schematic | Illustrative floor and contrast values. |
| Figure 5 | full report, Tables 3, 4, 5, 6 and 20 | [Primary floors and contrast sessions](paper1.md#L396); [tracked figure](figures/fig_p1s_study1_summary.svg) | Compared contrasts. Replication floor estimates are single-source; see full report, Tables S8 and S9. | Redrawn from the tabulated values. |

### Table D2. Bibliography crosswalk

| Short-paper citation | Full-report citation | Authors and year | Full-report reference line |
|---|---|---|---|
| [1] | full report, [10] | A. Benazir and F. X. Lin. 2025 | [Benchmarking and Characterization of Large Language Model Inference on Apple Silicon.](paper1.md#L1228) |
| [2] | full report, [14] | J. Saad-Falcon, A. Narayan, et al. 2025 | [Intelligence per Watt: Measuring Intelligence Efficiency of Local AI.](paper1.md#L1232) |
| [3] | full report, [25] | B. A. Nosek, C. R. Ebersole, A. C. DeHaven, and D. T. Mellor. 2018 | [The Preregistration Revolution.](paper1.md#L1243) |
| [4] | full report, [22] | J. R. Klein and A. Roodman. 2005 | [Blind Analysis in Nuclear and Particle Physics.](paper1.md#L1240) |
| [5] | full report, [8] | Z. Li et al. 2026 | [Prima.cpp: Fast 30-70B LLM Inference on Heterogeneous and Low-Resource Home Clusters.](paper1.md#L1226) |
| [6] | full report, [9] | O. Basit, Y. Liu, Z. J. Kong, and Y. C. Hu. 2026 | [DualScale: Energy-Efficient Disaggregated LLM Serving via Phase-Aware Placement and DVFS.](paper1.md#L1227) |
| [7] | full report, [17] | J. Li, Y. Zhu, B. Chen, E. K. Lee, and K. Nahrstedt. 2026 | [Revisiting Disaggregated Large Language Model Serving for Performance and Energy Implications.](paper1.md#L1235) |
| [8] | full report, [18] | Y. Guo and S. Joshi. 2026 | [SplitZip: Ultra Fast Lossless KV Compression for Disaggregated LLM Serving.](paper1.md#L1236) |
| [9] | full report, [4] | K. N. Khan, M. Hirki, T. Niemi, J. K. Nurminen, and Z. Ou. 2018 | [RAPL in Action: Experiences in Using RAPL for Power Measurements.](paper1.md#L1222) |
| [10] | full report, [5] | M. Jay, V. Ostapenco, L. Lefèvre, D. Trystram, A.-C. Orgerie, and B. Fichel. 2023 | [An Experimental Comparison of Software-Based Power Meters: Focus on CPU and GPU.](paper1.md#L1223) |
| [11] | full report, [13] | B. Ma, A. Afzal, J. Eitzinger, and G. Wellein. 2026 | [The Illusion of Power Capping in LLM Decode: A Phase-Aware Energy Characterisation Across Attention Architectures.](paper1.md#L1231) |
| [12] | full report, [19] | M. Hähnel, B. Döbel, M. Völp, and H. Härtig. 2012 | [Measuring energy consumption for short code paths using RAPL.](paper1.md#L1237) |
| [13] | full report, [15] | M. Dauner, M. Steinberg, A. Brunnert, B. Schicker, and B. Zönnchen. 2026 | [Evaluating the Influence of Measurement Frequency on Energy Readings Using Intel RAPL and NVIDIA NVML.](paper1.md#L1233) |
| [14] | full report, [6] | C. Niu, W. Zhang, J. Li, Y. Zhao, T. Wang, X. Wang, and Y. Chen. 2026 | [TokenPowerBench: Benchmarking the Power Consumption of LLM Inference.](paper1.md#L1224) |
| [15] | full report, [12] | B. Ruf and M. Detyniecki. 2026 | [The Cost of Context: Profiling the Energy Footprint of Input Tokens in Large Language Models.](paper1.md#L1230) |
| [16] | full report, [16] | Z. Zhuang, Y. Li, and Z. Fan. 2026 | [Pre-Registering the Detectable Effect: A Paired-MDE Budget for 4-bit Quantization Benchmarks, with a Pilot Audit.](paper1.md#L1234) |
| [17] | full report, [23] | S. Williams, A. Waterman, and D. Patterson. 2009 | [Roofline: An Insightful Visual Performance Model for Multicore Architectures.](paper1.md#L1241) |
| [18] | full report, [24] | R. Pope et al. 2023 | [Efficiently Scaling Transformer Inference.](paper1.md#L1242) |
| [19] | full report, [7] | J.-W. Chung et al. 2025 | [The ML.ENERGY Benchmark: Toward Automated Inference Energy Measurement and Optimization.](paper1.md#L1225) |
| [20] | full report, [26] | S. Holm. 1979 | [A Simple Sequentially Rejective Multiple Test Procedure.](paper1.md#L1244) |

## Appendix E. Deviations and comparator accounting

Pre-registration amendments, errata, pre-release code repairs, masking disclosures, and comparator-row accounting are summarized below from the tracked project records (`docs/paper/paper1/paper1.md`, full report, Appendix E and full report, Tables S8 and S9, `docs/analysis/b5/DEVIATION-LOG.md`, and `docs/registrations/`).

### Summary of pre-registration deviations and disclosures

- The primary sessions were resealed before further collection to enlarge the initial reference corpus; all first-seal attempts remain in the attempt history.
- Prospective primary errata addressed missing reference-source lists and calibration-ledger flags; October analysis rulings authenticated those records and clarified where the full floor-session drift allowance enters the reported decision.
- Before primary release, an independent recomputation replaced the scheduled cold re-derivation and the release check switched to digest verification and comparison; masked repairs corrected the floor binder, printed labels, and verification coverage (full primary and replication comparator-row counts, including uncompared single-program rows, appear in Table E1 and full report, Tables S8 and S9).
- After primary release, reporting rulings fixed the placement and wording of results and limitations, and the exploratory cross-instrument diagnostic recorded its label repair and uncertainty caveats.
- Replication amendments were entered after primary release while replication outcomes were masked; they specify production and verification paths, flag handling, session pairing, and a masked repair to omitted primary comparison values.
- Study 2 (BYTES) collection records disclose a plan-file repair, extended collection deadline, and prospective round-2 thermal rule; a pre-commitment timing exposure affected one held-out model (October 27 thermal-level timing and October 28 per-request decode durations) while its energy and power remained masked.

### Table E1. Dated deviations and comparator-coverage log

| Date (Pacific) | Study scope | Recorded change or comparator summary | Masking status when decided | Tracked source |
|---|---|---|---|---|
| 2026-10-08 | Primary | Initial registration, analysis and digest inventory sealed. | Before first collection | [Seal record](../../process_traces/2026-10-07-block5-seal/SEAL_RECORD.md#L3) |
| 2026-10-09 | Primary | Resealed with an enlarged reference corpus. Earlier attempts retained. | Masked | [Seal record](../../process_traces/2026-10-07-block5-seal/SEAL_RECORD.md#L374) |
| 2026-10-10 | Primary | Authenticated reference-source fallback admitted prospectively. | Masked | [Seal record](../../process_traces/2026-10-07-block5-seal/SEAL_RECORD.md#L480) |
| 2026-10-11 | Primary | Calibration-bracket flag rule corrected prospectively. | Masked | [Seal record](../../process_traces/2026-10-07-block5-seal/SEAL_RECORD.md#L537) |
| 2026-10-12 | Primary | Full floor-session drift allowance added after the small-sample guard. | Masked | [Analysis ruling](../../process_traces/2026-10-block5/l9-rulings/RULING.md#L5) |
| 2026-10-12 | Primary | Treatment of excluded reference runs clarified. | Masked | [Analysis ruling](../../process_traces/2026-10-block5/l9-rulings/ERRATUM-RULING.md#L5) |
| 2026-10-12 | Primary | Reference and spare membership reconstructed against the authenticated plan. | Masked | [Analysis ruling](../../process_traces/2026-10-block5/l9-rulings/ROSTER-RULING.md#L5) |
| 2026-10-14 | Primary | Independent recomputation selected in place of the separate results gate. | Masked | [Deviation log](../../analysis/b5/DEVIATION-LOG.md#L46) |
| 2026-10-20 | Primary | Analysis rulings amended after cold review on fixtures. | Masked | [Analysis addendum](../../process_traces/2026-10-20-magistrate-6cff3515/L9-RULING-ADDENDUM.md#L1) |
| 2026-10-25 | Study 2 | Missing plan-tree sidecars repaired after the initial session refused all requests. | No energy collected by that attempt | [Collection record](../../../RUN_STATE.md#L275) |
| 2026-10-27 | Study 2 | Thermal-level timing read for the held-out Llama session | Thermal timing visible, energy masked | [Event ledger](paper1.md#L1641) |
| 2026-10-27 | Study 2 | Collection deadline extended. | Before later sessions | [Deadline amendment](../../registrations/bytes_end_date_amendment_2026-10-27.md#L1) |
| 2026-10-28 | Study 2 | Thermal screen shortened prospectively for the next collection round | Timing read, energy masked | [Event ledger](paper1.md#L1642) |
| 2026-10-28 | Study 2 | Per-request decode durations read and recorded for that Llama session | Durations visible, energy masked | [Event ledger](paper1.md#L1643) |
| 2026-10-30 | Known-bytes test | Known-bytes reading rule revised after a desk replay | Before the test outcome | [Event ledger](paper1.md#L1644) |
| 2026-10-30 to 2026-10-31 | Known-bytes test | Known-bytes test run under the revised rule | Outcome available at the subsequent review | [Event ledger](paper1.md#L1645) |
| 2026-10-31 | Known-bytes test | Known-bytes variance and timing-bound wording corrected | After the outcome | [Event ledger](paper1.md#L1646) |
| 2026-11-02 | Primary | Engineering changes required result equivalence. | Masked | [Decision record](../../decision_log.md#L12239) |
| 2026-11-04 | Primary | Failure to issue a claim-side bound recorded without stopping the blinded analysis. | Masked | [Decision record](../../decision_log.md#L12251) |
| 2026-11-04 | Primary | Registered unresolved or inestimable contrast carried through disclosures as null. | Masked | [Decision record](../../decision_log.md#L12263) |
| 2026-11-06 | Replication | Production program chosen for replication | Primary results masked | [Event ledger](paper1.md#L1647) |
| 2026-11-06 | Primary | Earlier agreement decision entered. Release check uses digest verification and comparison. | Masked | [Deviation log](../../analysis/b5/DEVIATION-LOG.md#L73) |
| 2026-11-07 | Primary | Status read disclosed and reason mapping corrected | Status and reason words visible | [Event ledger](paper1.md#L1648) |
| 2026-11-07 | Primary | Analysis repaired after collection | Primary results masked | [Event ledger](paper1.md#L1649) |
| 2026-11-07 | Replication | Replication reporting-path audit recorded | Before primary release | [Event ledger](paper1.md#L1650) |
| 2026-11-07 | Primary | Floor computation repaired after collection | Primary results masked | [Event ledger](paper1.md#L1651) |
| 2026-11-07 | Primary | Verification expanded to cover the contrast-session attribution-floor fields. | Masked | [Deviation log](../../analysis/b5/DEVIATION-LOG.md#L513) |
| 2026-11-08 | Primary | Primary results released | Release comparison available | [Event ledger](paper1.md#L1652) |
| 2026-11-08 | Primary | 23 of 24 comparator families compared 8,993 rows (8,993 agreeing, 0 failing); 1 family (`window_edge_s`) compared 0 rows and carried no verdict (family list: full report, Section 6.7 and Table S8). | Release comparison | [Primary comparator](paper1.md#L2965); [Primary analysis results](../../analysis/b5/RESULTS.md#L421) |
| 2026-11-10 | Replication | Replication reporting choices made | Primary released, replication masked | [Event ledger](paper1.md#L1653) |
| 2026-11-10 | Primary | Reporting rules fixed placement, phase-energy caveat, registered sentences and presentation beside replication. | Primary released | [Deviation log](../../analysis/b5/DEVIATION-LOG.md#L713) |
| 2026-11-11 | Known-bytes test | Known-bytes rule and dated corrections entered | Outcome known | [Event ledger](paper1.md#L1654) |
| 2026-11-11 | Known-bytes test | Earlier admission of the known-bytes rule accepted | Outcome known | [Event ledger](paper1.md#L1655) |
| 2026-11-11 | Study 2 | Fit-set agreement stop investigated and independent program corrected | Status visible, energies masked | [Event ledger](paper1.md#L1656) |
| 2026-11-12 | Study 2 | Verdict wording for an unavailable fit specified | Synthetic inputs only | [Event ledger](paper1.md#L1657) |
| 2026-11-12 | Study 2 | Fit-set agreement repair entered | Before prediction commitment | [Event ledger](paper1.md#L1658) |
| 2026-11-12 | Study 2 | Prediction commitment published | Fit set only | [Event ledger](paper1.md#L1659) |
| 2026-11-12 | Primary | Cross-instrument edge check received a label correction and post-review interpretation disclosures. | Primary released | [Deviation log](../../analysis/b5/DEVIATION-LOG.md#L947) |
| 2026-11-13 | Replication | Replication amendments entered with timing of decisions disclosed | Primary released, replication masked | [Event ledger](paper1.md#L1660) |
| 2026-11-13 | Replication | Missing primary comparison values restored | Replication masked | [Event ledger](paper1.md#L1661) |
| 2026-11-13 | Replication | Replication results released | Release check available | [Event ledger](paper1.md#L1662) |
| 2026-11-13 | Primary | Earlier release entered in the seal record. Flag interface change recorded retrospectively. | Primary released | [Deviation log](../../analysis/b5/DEVIATION-LOG.md#L982) |
| 2026-11-13 | Replication | 8 of 17 comparator classes compared 3,296 rows (3,296 agreeing, 0 failing, 0 unmatched); 945 first-program-only rows (9 classes with 0 compared rows totaling 903 rows, plus 42 in `contrast`) carried no comparator verdict (class list: full report, Section 6.7 and Table S9). | Release comparison | [Replication comparator](paper1.md#L3017) |
| 2026-11-22 to 2026-11-24 | Study 2 | Verdict wording entered and amended | Held-out rows unread | [Event ledger](paper1.md#L1663) |
| 2026-12-03 | Study 2 | Held-out rows admitted to the blinded check | Masked | [Event ledger](paper1.md#L1664) |
| 2026-12-03 | Study 2 | Held-out factors made available to the programs | Values unread by analysts | [Event ledger](paper1.md#L1665) |
| 2026-12-03 | Study 2 | Comparison held after the independent programs ran | Comparison counts visible, held-out values unread | [Event ledger](paper1.md#L1666) |
| 2026-12-03 | Study 2 | Committed fit-set floor lines exposed to a project seat | Held-out values unread | [Event ledger](paper1.md#L1667) |
| 2026-12-03 | Study 2 | Comparison program corrected | Held-out values unread | [Event ledger](paper1.md#L1668) |
| 2026-12-03 | Study 2 | Held-out results released to the registered process | Release event | [Event ledger](paper1.md#L1669) |
| 2026-12-04 | Study 2 | Multiplicity wording corrected and post hoc sensitivity distinguished | After release | [Event ledger](paper1.md#L1670) |
| 2026-12-04 | Study 2 | Several prewritten result sentences narrowed | Released outputs seen | [Event ledger](paper1.md#L1671) |
| 2026-12-04 | Study 2 | Further prewritten wording narrowed | No output read for this ruling | [Event ledger](paper1.md#L1672) |
