# Paper 1: validity and boundary table, related work by evidentiary question (gap survey tasks 5 and 7)

4 December 2026 · Opus 5.5 writer seat `op-p1-validity-1204` · base `origin/main` `e8ebbb1dd`, rebased on `5219e155`

Scope is the gap survey's task 5 (validity and boundary table) and task 7 (related work as a comparison of
evidentiary questions), with line references to `paper1.md` at `e8ebbb1dd`. Text only. No number, registered
sentence, estimator, threshold, population, print, branch or fill slot changed. Every `{{FILL: …}}` marker and
ID is intact; `fill_index.md` was regenerated because its locations moved, and only the `paper1.md:N` locations
in 50 rows differ.

Round 2 (same day, same PR) adds the reviewer fixes V1 to V4 of the lead's list. Round 3 fixes the Sol review of
the round-2 head and applies the lead's table numbers. Round 1's Table 11 became Table V2 in round 2 and is now
**Table 14**; round 2's Table V1 is now **Table 16** and Table V3 is **Table 17**. The round sections below keep
the labels each round used. Round 4 is a narrow round on the MED and LOW findings of the second Sol review.

## Round 4: second Sol review, MED and LOW findings

The review is at `/Volumes/JW-EXT/scratch/sol-review-pr997r2-1204/REPORT.md`, CHANGES_REQUIRED on `f999fda8d`. The
lead's round-4 instruction (2026-12-04 10:20 PST) sets the scope: the MED and LOW findings only. Following it, I
merged main into the branch (`b5f30acb`, main `1727763b`: PRs #1004, #1000 and #993) and did not rebase. Line
references are to `paper1.md` at the round-4 commit. No estimator, threshold, population, print or FILL slot
changed. The prescribed §3.3 sentence, the §7.3 label-offset sentence, the §9 known-bytes sentence and the pinned
conclusion sentences (`CONCLUSION_9C`, `CONCLUSION_9D` and the replication clause) are byte-identical.

| Finding | Where (lines) | Change |
| --- | --- | --- |
| MED-1, sign of the label error | 302–305, 340, 345, 1471–1474, 1530–1541, 2089, 2101, 2170–2174 | A coherent constant displacement is now named the registered sensitivity model and an assumption. The sign and size of the physical label error are stated as not identified. The clock fit is described as it is coded (`km003c_parse.py` `clock_fit`): a least-squares line through the least-delayed delivery in each time bin, whose statistics are signed receipt residuals, with deliveries that can lie below the line. In §7.3 a new sentence before the registered sentence marks it as the registered model (registration Addendum 9: δ ≥ 0); the sentence itself is verbatim, and the next sentence gives the qualification. The u bullet glosses "excess latency" as a signed receipt residual. Table 17's clock row and §9 BYTES use the same wording. |
| MED-2, corner shifts | 2089, 344 | Table 14 now uses §6.8's fixed definition: each edge moved by ±(timing bound + the stream's largest clock-fit residual) in the four sign combinations, with the largest change of the cell's mean printed. The cannot-test column says the sensitivity is the maximum over the four tested corners and that an interior shift can change the mean by more. Table 16's uncertainty row says "over four corner shifts". |
| MED-3, §7.2 | 1390–1396 | The chip-versus-memory sentence is kept and qualified in the next sentence as "an allocation by boundary, not a measured split". The rest is a difference of two measurements that carries both instruments' errors and does not separate the memory chips from its other components, and no measurement divides the energy of reading memory between chip and memory. Neither #998 nor #1005 edits this paragraph (checked by merge-tree). |
| MED-3, conclusion | 2211, 2219–2228 | Two pieces of the merged scaffold's wording are applied. C4's clarifier ("Here, phase energy means energy assigned to each phase under the held-average reconstruction, an allocation rather than a measured split (Section 4.1).") follows the pinned 9.C paragraph. C9 replaces "These methods need only interval-average power records …"; its section brackets are rewritten as "Section" pointers, and the automation sentence is kept. The opening sentence is #998's region: #998 already changes "divide … between" to "assign … to", so it is not edited here and the merged text takes #998's wording. |
| LOW-1, r_max premise | 345, 1536–1540, 2090 | The example now states r_max = 0, and "although every sample the edge rule selects has zero power". Table 16 says u is zero when every sample the edge rule selects (adjacent, or within r_max) has zero power. The general limit now reads "does not guarantee coverage" in Tables 14 and 16, §7.3 and §9. |
| LOW-2, vendor source and PDTR | 342, 343, 2266 | The manual is reference [28] (ChargerLAB's KM003C/KM002C technical-support page with the user manual), cited in Table 16's vendor row. "Both sensors are uncalibrated" becomes "Neither input to that comparison is used as a calibrated reference in this study"; the flag can expose "a gross gain disagreement". |
| LOW-3, §1.2 clause | 105–113 | PR #997's dated RL-47 A-1 clause is its own paragraph after the chronology, so it merges beside the clauses that #998 and #999 append to that line. It names Tables 14, 16 and 17, the §7.2 and §7.3 changes and the conclusion wording, and what the writer could know: no BYTES result and no measured value beyond those printed in the manuscript. |

### Sources for the round-4 statements

- **Clock fit.** `joulewise/external/km003c_parse.py` `clock_fit` (252–299 at `8a5496581`). It computes a
  first least-squares fit, takes the lowest-residual point per bin, and fits a least-squares line through those
  minima. `above` holds the signed residuals of the used points, and `excess_latency_ms_min` can be negative. The
  review's synthetic deliveries are labelled from 0.8 ms early to 7.3 ms late. The registration's model is
  `8a5496581:docs/registrations/bytes_pack_v1.md`, "Meter label-offset alternative (Addendum 9)", "δ ≥ 0".
- **Corner shifts.** §6.8's fixed definition (`fill_check_b6.py` `WM_DEF`): "each edge is moved by ±(b_op + the
  stream's largest clock-fit residual), in the four sign combinations, and the largest change of the cell's mean
  is printed as the edge-shift sensitivity". The interior counterexample (0.200 J at the corners against 0.2425 J
  inside) is the review's.
- **Scaffold.** `docs/paper/paper1/drafts/intro-conclusion-scaffold.md` on main: C4 (lines 310–315) and C9
  (415–422), and checklist item 7, which lists "these methods need only interval-average power records".
- **RL-66 J03.** The replaced conclusion sentence is RL-66 J03's "prospective" wording (RLD:3503–3504). It is
  replaced here only at the lead's explicit round-4 instruction to apply the scaffold's wording. A source comment
  beside C9 records this, and **the lead confirms the supersession**.
- **Reference [28].** Located and checked by the Sol reviews (round 1 MED-2; round 2 LOW-2, which gives the
  ChargerLAB page). This seat has no web access and did not open it. The entry names only the page and what the
  review found there; no specification value is reproduced.

### Left for others after round 4

- **#998.** The conclusion's opening sentence and its "only within limits that the measurement must report"; the
  abstract, the §1.2 detection-floor bullet ("the largest energy difference the instrument produces") and the §6
  title. The review records #998 fixing the abstract and approach gloss, §4.1 and the §6 title.
- **Introduction P:62.** "Most open models that run on a laptop today are sparse": Ed's and the scaffold's
  (candidate A), outside the lead's round-4 scope for this PR.
- **The scaffold's C2, C7 and C8.** Not applied. They are Ed's adoption choices, and C2 overlaps #998's opening
  sentence.
- **Assembly.** Merging this PR still conflicts with #998, #999 and #1005 only in the generated `fill_index.md`.

### Round 4 checks

- The merge `b5f30acb` was clean, and `fill_index.md` regenerated byte-identically. After the edits,
  `build_fill_index.py` prints `67 48 60 52`, a rerun is byte-identical, and the diff from main is locations only
  (46 rows). The FILL tokens are identical to main's.
- `build_paper.py` exits 0. `check_markdown.py` reports 0 hard defects. `git diff --check` is clean.
- Under the PDF renderer's own `REFERENCE` pattern, every table reference resolves. References [1]–[28] are each
  cited and listed. Tables 14, 16 and 17 keep 8, 9 and 8 rows, so they stay page-breaking.
- Neither fill checker pins any removed phrase. `fill_check_b6.py` pins only §6.8's own edge-shift definition,
  which is untouched.
- `git merge-tree` from the round-4 tree: clean with `origin/main`. With #998 `f303c58a0`, #999 `08735a9b8` and
  #1005 `250b354c7`, the only conflict is `fill_index.md`, and `paper1.md` auto-merges, including the §1.2
  paragraph, §7.2 and the conclusion. #1002 is clean. #994 conflicts only in its own non-paper files.

## Round 3: Sol review of PR #997

The review (`/Volumes/JW-EXT/scratch/sol-review-pr997-1204/REPORT.md`, CHANGES_REQUIRED at `f44ed5f1d`) has one
HIGH, five MED, three LOW and one NIT finding. The lead's round-3 decisions (2026-12-04 07:02 PST) set the
treatment of each. Line references are to `paper1.md` at the round-3 commit `2b224d52f`. No estimator,
threshold, population, print, FILL slot or registered or ruling-fixed sentence changed. The prescribed §3.3
sentence (RL-201 §1.3), the §7.3 label-offset sentence and the §9 known-bytes sentence (RL-201 rule 5) are
byte-identical; each is qualified in an adjacent sentence.

| Finding | Where (head lines) | Change |
| --- | --- | --- |
| HIGH-1, u coverage | 328 (Table 16, meter row), 330, 1450–1452, 1508–1515, 2063 (Table 14), 2139–2150 | u is described as the registered edge allowance: at each decode edge, the largest power among the adjacent samples and any within r_max, times (r_max + 20 ms), summed over both edges. r_max is the largest **absolute** excess latency, matching `bytes_analysis.py` and registration line 228. u + v is the total across both decode edges, and the largest u + v over a cell's kept runs is the meter attribution floor. The coverage limit is new in Table 16, in Table 14 and in the sentence after the §7.3 one: a shift also changes which samples fall in the window, and u does not cover that. Table 14 gives the review's synthetic case ([1, 91) ms gives 0.45 J and [11, 101) ms gives 0.36 J, with u = 0). The H2 alternative propagates the registered edge terms, so it does not establish coverage either. The edge-shift sensitivity is described as recomputing the line with the edges moved. |
| MED-1, Table 17 | 2073, 2075, 2076; 2062 | Interval semantics: a documented or independently characterized averaging window is required. A cumulative counter can be differenced at documented update times, as Hähnel et al. align their reads to counter updates [19]. Update times alone give an opaque filter no averaging support. Interpolation zero is a property of the registered reduction. Marker semantics: prefill end and decode start are two host events recorded when the streaming iterator first yields; decode end is recorded after the iterator exits and the adapter restores its end-of-sequence setting; the relation to device work is an untested transfer assumption. Calibration: the pulses characterize the sampler's response to those commanded edges, and coverage for other edges is unmeasured. Table 14's transfer row points to Table 17's marker row. |
| MED-2, Table 16 | 325–352 | Five kinds of statement are kept apart: configured cadence (50 samples/s reporting, 200 ms default host poll, 100 ms rail requests); the assumed timing models (held-average records; the gauge response, labelled as the registered latency model, not validated by the code, and a delayed or missing refresh can fall outside it); firmware (meter version fields recorded in the stream header when readable, not printed; gauge firmware not recorded); vendor specification (the manufacturer's manual states V/I specifications, not reproduced, applicability not verified; "none located" for the rails and the gauge); and verified accuracy (none for every row). The clock fit estimates rate and latency above the fitted line, and a constant delay cannot be separated from its intercept, so the label offset is not identified. The PDTR flag also fires when the slope cannot be determined. |
| MED-3, screen and ABBA | 305–313, 2060, 2064, 2105–2109, 2116–2121 | The registered label **hard plausibility band** (analysis plan §8.2) is kept and called a descriptive screen, not a fault test. "Implausible" is gone. ABBA cancels an additive drift linear in elapsed time only when the A and B time centroids coincide; unequal run lengths or cooldowns can separate them. The fixed sequences are unchanged. |
| MED-4, §2 predictors | 202–230, 2139–2150 | The §2.3 heading names format-derived bytes, size and time. The predictors are named **format-derived bytes per decode pass** (b), **resident weight storage** (R) and **decode time per pass** (τ). None measures memory traffic, and the paper's addition is scoped to its registered test rather than to "the laptop or the MoE setting as such". §9 BYTES uses the same term twice. The review confirmed that Alfarizy et al. and Vellaisamy et al. resolve to the named papers. The §2 lead's HTML comment records that; adding them to the References is the lead's step. |
| MED-5, §3.3 | 357–359 | The prescribed sentence is unchanged. The new adjacent sentence reads: "That sentence says where such energy can appear, not that it was divided: the rest is the difference of two measurements (Table 16), and no boundary in this study is a memory rail." This seat's sections now make no physical-traffic, physical-split or instrument-limit claim. The abstract (P:35), introduction (P:62), §6 title (P:869) and conclusion (P:2188) belong to Ed and PRs #998 and #1004 and are not edited here. |
| LOW-1, boundary names | 305–317, 2047–2056, 2105–2109 | The Part 1 cross-check is the meter's energy plus the battery term when both the request and its baseline have battery readings, and the meter's alone otherwise. The replication per-phase line is meter-only by design. A BYTES run without the needed battery readings has no DC-input or rest energy, and its rails still count (`bytes_analysis.py:535–539` at `8a5496581`). The Appendix C sentence, the §3.4 heading and the fill templates are unchanged. |
| LOW-2, holdout | 221–230 | "No held-out model contributes a row to the fitted lines". The exposure is limited to decode durations, with no held-out energy or power field read. §8.3 is cited for the pass-2 thermal eligibility rule, which also applies to the fit set, and for the public stage timestamps. |
| LOW-3, numbering | all | V2 → Table 14, V1 → Table 16, V3 → Table 17, in captions and every cross-reference (§§2.1, 3.2, 3.3, 7.3, 9). No "Table V" label remains. #999's Table 11, #998's Tables 12–13 and #1005's Table 15 are untouched. |
| NIT-1, Ma and Hähnel | 166–168, 180–182, 193–196 | Ma et al.: decode runs only, sampled-power integrals against the H200 **board's** NVML energy counter, separate prefill and decode run designs, and single runs at some long decode settings. Hähnel et al.: the path starts just after a counter update, and the closing reading is taken at the next update after the path returns, with the energy of that calibrated wait accounted for. |

### Sources for the round-3 statements

- **u, v and availability.** Frozen estimator `8a5496581:joulewise/bytes_analysis.py`: `meter_decode` 508–584
  (u = sum of the two edge powers × (r_max + interval); r_max = max(|excess_latency_ms_min|,
  |excess_latency_ms_max|)/1000; v summed over both edges), τ_b 491–495, and the missing-battery path 535–539.
  Registration `8a5496581:docs/registrations/bytes_pack_v1.md` lines 228 and 311.
- **Window energy.** `joulewise/external/km003c_parse.py:423-437` (mean of the samples in [t0, t1) × duration).
  The synthetic case is the review's. It needs no measured data: on a 20 ms grid, [1, 91) ms holds the samples at
  20, 40, 60 and 80 ms (mean 5 W × 0.09 s = 0.45 J) and [11, 101) ms holds the samples at 20 to 100 ms (mean 4 W ×
  0.09 s = 0.36 J).
- **Clock fit and flags.** `km003c_parse.py:272-315` (lower envelope; rate and excess latency above it) and
  635–640 (the PDTR flag fires when the slope is out of band, absent or undetermined).
- **Firmware and cadence.** `joulewise/external/km003c_usb.py:54` (rate index 2 → 50 samples/s) and 317–337
  (version fields "null when unreadable"; "the versions are recorded, never required");
  `scripts/km003c_monitor.py:15-30` and 124 (header fields; 200 ms default poll).
- **Host markers.** `joulewise/adapters/mlx_runtime.py:845-890` (prefill `phase_end` and decode `phase_start` on
  the first yield), 891 (token timestamp), 919–920 (`_restore_eos` in `finally`) and 950–960 (decode `phase_end`
  after the loop). BYTES phase spans: `bytes_analysis.py:461` at `8a5496581`.
- **Vendor manual.** Located by the Sol review (MED-2):
  <https://device.report/m/b91f3f45c575884a304e959911bde81b2b27c1f79d316d466fa069e06d059fd2.pdf#page=10>. This seat
  did not open it (no web access), so it is named in Table 16 without values and kept in a source comment, not
  added to the References.
- **Ma et al. and Hähnel et al.** The review's primary-source reading (NIT-1 and MED-1) and the existing
  characterisations; no new claim beyond those.

### Left for others after round 3

- **§4.1 marker sentence (P:430–431, methods writer, PR #998).** "Decode ends with the last output token" does not
  match the adapter, which records decode end after the iterator exits and the end-of-sequence setting is
  restored. Table 17 states the recorded events.
- **MED-5 outside this seat.** The abstract's instrument-limit wording (P:35), the introduction's laptop-model
  generalisation (P:62), the §6 title "instrument validation" (P:869, #998 retitles it) and the conclusion's
  "need only interval-average power records" (P:2188). The #1004 scaffold is a separate file, so merging it does
  not change the manuscript. These belong to Ed and the scaffold.
- **§7.1–7.2 wording in the BYTES writer's range.** P:1352 ("format-derived bytes read per pass"), P:1360 ("reads
  far fewer bytes per token") and P:1374 ("the energy of reading memory is split") carry the physical-traffic
  reading that MED-4 and MED-5 describe. They are outside this seat's sections.
- **Table [P1-FAMILY-TABLE] (P:1518).** It is #1005's placeholder for its Table 15. Retiring it at assembly is
  #1005's step.
- **References.** Alfarizy et al. and Vellaisamy et al. (resolved by the review), and the KM003C manual if the
  lead wants its stated specifications cited.
- **RL-47 A-1 clause, updated:** "On 4 December 2026, Section 2 was reorganised by evidentiary question,
  Section 3.2 gained a boundary and uncertainty table (Table 16), and Section 9 gained a validity table (Table 14)
  and an instrumentation-contract table (Table 17); no result, registered sentence or fill slot changed."

### Round 3 checks

- `build_fill_index.py` prints `67 48 60 52`, main's census at `d41a2fcd`. A rerun is byte-identical. The index
  differs from main's only in `paper1.md:N` locations (46 rows). The FILL tokens are identical to main's.
- `build_paper.py` exits 0 with 25 tables. At `2b224d52f`, Table 16 rendered as 6 × 5, Table 14 as 7 × 4 and
  Table 17 as 7 × 5, header rows included; the render fix below changes these to 9 × 6, 8 × 4 and 8 × 5. No comment text is visible. `check_markdown.py`: 0 hard defects. `git diff --check` is
  clean.
- `git merge-tree`: clean with `origin/main` (`d41a2fcd`) and with #1004 (`afedce024`). With #998 (`2f7b0713d`),
  #999 (`42cae4656`) and #1005 (`49aaf4c0c`), the only conflict is the generated `fill_index.md`. `paper1.md`
  auto-merges in each, including §7.3 with #1005. Rerunning the generator after any merge resolves the index.
- `RUN_STATE.md` and `TASK_QUEUE.md` are unchanged from the merge base.

### Round 3 PDF render fix

Main gained the Paper 1 PDF pipeline (PR #1003) while round-3 CI ran, and `dc3c52a7c` merged it. Its
`paper1-render` job failed on that head with `paper1 TeX checks failed: {'Float too large': 3}` (run
47375184821). In the two-column layout, `docs/paper/build/paper_pdf.py` sets a table with fewer than 8 rows,
header included, as a non-breaking full-width float. A table with 8 or more rows goes on full-width pages that
break between rows. Tables 14, 16 and 17 had 7, 6 and 7 rows, and each was taller than a page. Without changing
any fact, I restructured them:

- **Table 16** is transposed: one column per quantity and one row per aspect. The rows are what it is and where
  it is sensed, configured cadence, timing model assumed, firmware, vendor specification, verified accuracy,
  uncertainty carried, and limits. The cell text is unchanged, only regrouped; the two tables' vocabularies
  differ only in the row labels and pointers. The result is 9 rows × 6 columns, and the §3.2 lead-in and the
  caption say so.
- **Table 14**'s "Meter label offset and sample membership" becomes two threats, "Meter label offset" and "Meter
  sample membership", the two issues HIGH-1 separates. The table now has 7 threats, 8 rows × 4 columns, and the
  §9 lead says "seven threats".
- **Table 17**'s "Rail scope and gain" becomes "Rail scope" and "Rail gain", giving 8 rows × 5 columns.

The local HTML build counts 9, 8 and 8 rows. Every table reference still resolves under the renderer's own
`REFERENCE` pattern, applied in Python because pandoc and XeLaTeX are not installed on this machine. The hosted
`paper1-render` job is the check of record.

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
