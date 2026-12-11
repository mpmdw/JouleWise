# Paper 1 full report: repairs where a reader hit a dead end or a wrong statement

Opus 5.5 seat, written 2026-12-10 22:58 PST (`date`), branch `paper/2026-12-11-full-report-repairs` from `origin/main`
at `8a9ae146e`. Scope: the full report `docs/paper/paper1/paper1.md`, which stays structurally as it is. Only places
where a reader hits a dead end or a wrong statement were changed, with as few characters as possible. No line was
added to or removed from `paper1.md`, so no `{{FILL` line moved and `fill_index.md` is byte-identical
(sha256 `5fb7635d4a4d5d129d5a863510b3c4f5900d9c81b9ec9c6f0f5778a8bdd37da2`, before and after). No Study 2 (BYTES)
result was read.

## 1. The licence check's two findings on main

`python3 docs/paper/paper1/licence_check_b5.py` exited 1 on main with `RL4-ii` (Appendix G.7, home Section 5.7) and
`C9/RL4-vi` (Appendix H.5, home Section 6.5). Replaying the unchanged checker over history shows that neither came
from the RL-246 condensation: `RL4-ii` first appears at `e944ec1a7` and `C9/RL4-vi` at `587197829`, the two commits
that applied the research lead's consistency edits of 2026-11-13 (`docs/run_reports/2026-11-13-paper1-consistency.md`,
items A7 and A25). The condensation moved both findings to new line numbers. In both cases the checker's expectation
is stale and the manuscript is right.

**RL4-ii.** RL-4(ii) reads: "p-values appear in the results table only. They are not quoted in an abstract,
introduction or slide as a measure of strength." The flagged sentence is A7's ruled text, verbatim: "The Holm value
of that session's other contrast is computed on both sides with p = 1.0 for the short one." It states a rule of the
second implementation. The value 1.0 is assigned to a contrast with two to four kept quads (Section 4.8: "a contrast
that cannot be estimated keeps the family size at two"); it is not a measured p-value and not a measure of strength.
The checker exempts only that sentence: in a methods section (home Section 4 or 5), a `p =` whose whole numeric
token has value 1 and stands between "The Holm value of that session's other contrast is computed on both sides with "
and " for the short one." (fix round 1; the first version exempted any `p = 1…` in Sections 4 and 5). Any other
p comparison, including `p = 1.0` in another sentence and `p = 1e-3` inside this one, still fails.

**C9/RL4-vi.** RL-4(vi) reads: "The registered load-correlated line is reported as not computable by the registered
pipeline; the recompute's value may be printed beside that statement, labelled uncompared." The checker looked for
the literal strings "could not compute" and "uncompared". A25 replaced them with "the registered pipeline refused
this line (refused, `member_code_on_kept_unit`); the independent recomputation's value, recompute only; not compared,
is". The reason it gave: the same status had two labels, and one refusal had no reason (U11; analysis plan §8.2
control 6, "refusals with reasons"). `fill_check_b5.py` pins that wording (line 1094 of the checker), so the
manuscript cannot go back to the old words. A refusal with its code is the pipeline's statement that it did not
compute the line, and "recompute only; not compared" is the uncompared label. The checker accepts exactly two
forms: the original wording it accepted before ("could not compute" and "uncompared" in the paragraph), or the A25
line as one contiguous string, from the line's label to the value, read from `fill_check_b5.py`'s pin by AST (fix
round 1; the first version accepted any refusal code, a negated refusal or a label placed elsewhere).

**The third finding expected on fill day.** The BYTES fill-readiness rehearsal reported one more `RL4-ii` on BYTES
text. The renderer (`scripts/bytes_fill.py` at `e44018e`, lines 717 and 772) issues the refusal reason `n - p < 2`
for a fit with fewer than two residual degrees of freedom, where p is the number of fitted terms. The checker
exempts the complete expression `n - p < 2` (hyphen-minus or true minus, with token boundaries) wherever it appears,
and still reads every other p comparison in the same paragraph. A self-test confirms that inserting
"The fit was refused (`n - p < 2`)." in the Conclusion adds no finding; the checker on main flags the same line. I did
not open the filled rehearsal copy, so I have not confirmed that this string is the one it flagged. This change needs
no result: it holds for any rendering that prints that reason.

## 2. Figure references

**Figure 6b** (the plan check's "Figure 7b" is a reading draft's renumbering of it). The Figure 6 caption
and Appendix I.5 sent the reader to a Figure 6b. No such figure exists in the manuscript, and the consistency checker
resolves the reference to the rails figure, Figure 6. `docs/paper/build/paper_pdf.py` adds a DC panel numbered 6b
only when `bytes-h1-dc.pdf` exists. An authored image block cannot be added instead, because the draft build refuses
any missing figure asset other than Figures 6 and 7 (`paper_pdf.py`, "manuscript Figure … asset is missing"). Both
sentences now point to Table 9, which gives every boundary:

- Caption: "Figure 6b gives the DC input on the same scale, and Supplementary Figure S1 the rest." → "Table 9 gives
  the DC input, and Supplementary Figure S1 draws the rest."
- Appendix I.5: "envelopes at the rails and Figure 6b at the DC input; Supplementary Figure S1 draws the rest and" →
  "envelopes at the rails; Supplementary Figure S1 draws the rest and". The sentence before it already says that
  Table 9 gives each boundary.

**The pending trace figure.** In this manuscript the trace figure is Figure 8, and its registered pending caption
(`*Figure 8. A measured trace, pending: …`) is a target that the consistency checker registers. The one visible
reference, "with the place of Figure 8 reserved" in Appendix E.0, resolves to it, and the other mentions are inside
comments. Both unresolved references in the plan check belong to the reading draft, which rewrites the caption as
`*Figure 3 (pending).`. The consistency checker's caption pattern does not accept that form. Nothing in `paper1.md`
needed changing, and the pending form stays.

## 3. Meter passages

**Table 16 (Appendix F.2), meter column, "Verified accuracy."** The cell said that the flag "fits [PDTR] against the
meter in 20 s bins and fires when the slope leaves a fixed band". That is the corrected check, which is the one in the
code now. The primary block's sessions carry the registered check instead
(`configs/campaigns/v5_claim_25g83/registration_block5.md:3560`): the median over 1 s intervals of PDTR divided by the
meter, band 0.95 to 1.02. It fired in all three sessions. The cell now states both forms, and its added text is:

> Its pre-registered form, which was applied to the primary block's sessions, divides mean PDTR by mean meter power
> in each 1 s interval that has a PDTR reading and at least 1 W of meter power, and fires when the median of those
> ratios lies outside 0.95 to 1.02 or when no interval qualifies, so that no median can be computed. It fired in all
> three sessions of the primary block, because most 1 s intervals were at idle power, where a roughly constant offset
> between the two readings dominates the ratio. A corrected form, adopted on 22 October 2026, before the primary
> release of 8 November 2026 (Section 5.8), fits a straight line of mean PDTR against mean meter power over 20 s
> intervals, so that a constant offset goes into the intercept, and fires when the slope lies outside 0.951364 to
> 0.984889 or when the gain is not confirmed: no slope can be fitted, or the half-width of the slope's 95% interval
> cannot be computed or is too wide to tell a healthy meter from one whose gain is 5% off; on the same three sessions
> the slopes are 0.966 to 0.971 and it does not fire.

(Text as of fix round 1, which added the 1 W and no-median arms of the registered form and the meaning of an
unconfirmed gain.)

Sources (added to the Table 16 source comment):

- The registered definition is registration line 3560.
- The pinned parser is `km003c_parse.py` lines 77-78, 449-472 and 510-512, at the harvest pins `224a264c5` and
  `b039c0257`: bins without a PDTR read or under 1 W are skipped, and the flag fires when the median is absent.
- The corrected form's unconfirmed arms are `SEAL_RECORD.md` Addendum 5 and `km003c_parse.py` lines 567-597 and
  635-639 on the current tree.
- The corrected form, its band and the three sessions' slopes (0.970861, 0.965836, 0.968834, all "clear") are in
  `docs/process_traces/2026-10-07-block5-seal/SEAL_RECORD.md`, Addendum 5. That addendum also names the fixed sensor
  offset that "invalidated the idle-dominated median ratio".
- Lead edit after the seat's draft: the clause ", with medians of 1.15 to 1.17," was removed from the cell, because
  the medians have no tracked source (next item); the quotation above shows the text as merged.
- The issued medians are the `observed.median` of each session's archived harvest `derived/flags.jsonl`, which is
  not a tracked file. Fix round 1 also removed them from the Table 16 source comment, so neither the paper nor its
  source comments print a figure without a tracked source.

No checker pins this cell.

**Section 3.2.** "In Part 1 the meter is a descriptive cross-check" left out the per-phase whole-machine energies
that Tables 6 and 18 print from the meter alone. It now reads: "In Part 1 the meter gives two descriptions that decide
nothing: the cross-check of Section 3.4 and, for each phase, the whole-machine energy estimated from the meter's
samples alone (Table 18)". (The first version said the meter "records" the phase energy; it records voltage and
current samples, and the phase energy is estimated from them. Fixed in round 1.) "Decide nothing" is Table 12's
classification of the whole-machine lines. No checker pins this sentence.

No erratum line was needed, because neither passage is pinned.

## Checks

Commands were run from the clone with `/opt/homebrew/bin/python3.13`, `JW_B5_SYNTHETIC_ONLY=1` and `TMPDIR` under
the seat directory.

| Check | Before | After |
|---|---|---|
| `fill_check_b5.py` | exit 0; sites 67, filled 125 | exit 0; sites 67, filled 125 |
| `licence_check_b5.py` | exit 1; `RL4-ii`, `C9/RL4-vi` | exit 0; 0 findings |
| `licence_check_b5.py --self-test` | not run before | 5 tests OK (15 mutation copies) |
| `paper1_consistency.py --json` | 0 errors, 60 warnings | 0 errors, 60 warnings, the same findings at the same lines |
| `build_fill_index.py --stdout` vs `fill_index.md` | identical | identical (sha256 unchanged) |
| `tests.test_paper1_consistency` | 26 OK | 26 OK |
| `tests.test_fill_check_b6_pending` | 4 OK | 4 OK |
| `tests.test_paper1_fill_sources` | 9 OK | 9 OK |
| `tests.test_ci_docs_only` | 36 OK | 36 OK |
| `tests.b5_analysis.test_hand_check_phase2` | 72 OK | 72 OK |
| `tests.test_p1_explore` | 19 OK | 19 OK |

`docs/paper/build/test_paper_pdf.py` and `tests/contracts/description_looks/frozen/test_desc_looks_acceptance.py`
fail identically before and after on this machine: pandoc, pypdf and that suite's own dependencies are missing. They
are left to CI.

`fill_check_b6.py` was not run, because it opens custody files. I checked its code instead. It pins its rendered fills,
the replication-word sentence, branch 5.7.1, `S8_NEW` (which must each appear once) and `S8_GONE` (which must be
absent). An AST scan of its 863 string literals found the following:

- No 30-character window of any changed line occurs in any of its literals.
- No `S8_GONE` text appears in the new lines.
- Every `S8_NEW` text occurs as many times as before.
- No changed line holds Block 6 material.

## Wrong or incomplete statements found and not fixed

- Section 3.1: "It is used as a cross-check in Part 1 and as a primary boundary in Part 2", said of the DC input,
  leaves out the per-phase whole-machine energies, which are labelled "DC input at the USB-C port". This is the same
  omission repaired in Section 3.2, one paragraph earlier.
- Section 3.4 and Appendix F.4 say that no session was clean, so no central band was set. That is correct as the
  registered result, but neither gives the reason, and neither points to Table 16, which now does.
- When `bytes-h1-dc.pdf` exists, the PDF build inserts a Figure 6b. After this change, no sentence of the text refers
  to it. (Fix round 1 also removed "6b" from the Section 7.5 list of figures that draw primary values, so that
  sentence is true whether or not the panel is built.)

## Not run

The whole suite, CI before push, any review pass, and the PDF build.

## Fix round 1 (after the executing review of head `e4382be5b`)

An independent review that ran the code returned MERGE AFTER FIXES with ten findings. The lead's dispositions and
what was done:

| # | Finding | Disposition | Change |
|---|---|---|---|
| 1 | RL4-ii exemption admitted any `p = 1…` in Sections 4-5, including `p = 1e-3` and measured `p = 1.0` | fixed | exempt only A7's sentence with a p of value 1; whole numeric token parsed |
| 2 | `n -` prefix exemption admitted `n - p = 0.03` and `n - p < 3` | fixed | only the complete `n - p < 2` is exempt; other matches still read |
| 3 | load-sensitivity line accepted a wrong code, a negation, a detached label or a wrong producer | fixed | original wording, or the contiguous A25 string read from `fill_check_b5.py`'s pin |
| 4 | Section 3.2 said the meter records phase energy | fixed | "estimated from the meter's samples alone" |
| 5 | Table 16 omitted the registered no-median arm and left "not confirmed" unclear | fixed | both arms of each form stated |
| 6 | Section 7.5 listed Figure 6b among figures that exist | fixed | "Figures 6 and 7 and Supplementary Figures S1 and S2" |
| 7 | a C9 trigger can disappear with its heading | no change | predates the PR; `fill_check_b5.py` pins the line's text |
| 8 | `$p$ = 0.03`, `$p \leq 0.05$`, `p < .05` evade RL4-ii | no change | known limit, below |
| 9 | untracked medians in the Table 16 source comment | fixed | clause removed; parser and replay references kept |
| 10 | this report named the slots the `n - p < 2` reason reaches | fixed | statement removed; the exact expression is exempt wherever it appears |

**Known limit of the checker (finding 8, inherited from main).** RL4-ii does not see a p-value written as a TeX
variable followed by a relation outside the math (`$p$ = 0.03`), with a TeX relation (`$p \leq 0.05$`), or with a
leading decimal point (`p < .05`). The manuscript uses none of these forms; a reader of a filled copy must still read
p-values by eye.

**Self-tests added.** In `test_violating_copies`, each must add its finding: for finding 1, `p-one-measured`,
`p-one-wrong-assignment`, `p-a7-exponent`, `p-a7-exponent-decimal`, `p-a7-times-ten`, `p-a7-outside-methods`; for
finding 2, `df-other-operand`, `df-dash-before-p`, `df-beside-p`; for finding 3, `load-wrong-code`, `load-negated`,
`load-label-detached`, `load-wrong-producer`, `load-legacy-no-refusal`, `load-legacy-no-label`. Positive tests: the
`n - p < 2` reason with either minus, A7's sentence written with `p = 1`, the A25 pin found in the manuscript, and
the original wording passing. Run with the first version's `check()`, the self-test fails in exactly 11 cases: the
five finding-1 cases other than `p-a7-outside-methods`, `df-other-operand`, `df-dash-before-p`, and the four
`load-wrong-*`/`negated`/`detached` cases. `p-a7-outside-methods`, `df-beside-p` and the two legacy cases are guards
that both versions pass.

**Checks on the fix-round head.** `fill_check_b5.py` exit 0 (67 sites, 125 filled ids); `licence_check_b5.py` exit 0,
0 findings; `--self-test` 6 tests OK; `paper1_consistency.py --json` 0 errors, 60 warnings, JSON byte-identical to
main's; `build_fill_index.py --stdout` byte-identical to `fill_index.md` (sha256 unchanged,
`5fb7635d4a4d5d129d5a863510b3c4f5900d9c81b9ec9c6f0f5778a8bdd37da2`); `tests.test_paper1_consistency` 26 OK,
`tests.test_fill_check_b6_pending` 4 OK, `tests.test_paper1_fill_sources` 9 OK,
`tests.b5_analysis.test_hand_check_phase2` 72 OK, `tests.test_p1_explore` 19 OK. `paper1.md` keeps 5,377 lines.
`fill_check_b6.py` was not run; an AST scan of its 1,743 string literals shares no 30-character window with the
changed lines 181, 686 and 1934, and line 1945's shared fragments (the `configs/campaigns/v5_claim_25g83/` path and
" (median over ") were already on that comment line before this round.

## Delta review of the fix round, and the cold pass (2026-12-11)

**Delta review (Sol 6.2, executing, on 2f3d92673): MERGE AFTER FIXES, four findings.** Lead's dispositions:

| # | Finding | Disposition | Change |
|---|---|---|---|
| 1-3 | constructed sentences that still pass the lint (`n - p < 2%` set off by dashes; a negation placed before the pinned heading; a stale pin literal) | rejected | the lint targets a mistyped or carried-over sentence, not constructed evasion (D-161); second probe of the same class; the manuscript holds none of these forms |
| 4 | Table 16 omitted which 20 s intervals enter the fit and the reference slope of the precision test | fixed | 7897c5abf |

**Cold pass (Fable 5.2, blind, executing, on 7897c5abf): ADMIT-WITH-CORRECTIONS.** It ran the lint on 80 variant
sentences, the four manuscript checks, and 46 synthetic meter streams through the head parser and the parser at
pin 224a264c5. Lead's dispositions, each re-derived by the lead before the edit:

| # | Finding | Disposition | Change |
|---|---|---|---|
| C1 | the band 0.951364 to 0.984889 was printed with no derivation, and the three primary sessions it clears are among the twelve that set it | fixed | the cell states "the mean ± 5 standard deviations of that slope over twelve sessions, the primary block's three among them; an engineering margin, not a confidence interval"; recomputed from the twelve slopes in `tests/external/test_km003c_parse.py`: 0.951364, 0.984889 (34b38d466) |
| C2 | "too wide to tell a healthy meter at the center of the band from one 5% off" leads to 0.0461; the code's bar is 0.029339 | fixed | the cell states "is not below about 0.029, the amount by which a 5% gain fault would carry a slope at the center of that band past its nearer edge"; recomputed: min(lo - c/1.05, c/0.95 - hi) = 0.029339 with c = 0.9681265 (34b38d466) |
| F3 | when `figures/bytes-h1-dc.pdf` is placed, the build adds a Figure 6b that the text no longer names | noted for the fill day | one sentence in the Figure 6 comment names the three pointers to restore (634bc4163) |
| F4 | "It fired in all three sessions" has no cite in the Table 16 comment | no change | true by `docs/run_reports/2026-11-10-p1-seat4-opus-coldreview.md:129` and ledger row 528 |
| F5 | "dominates the ratio", "adopted on 22 October" (addendum date; merge 23 October), "(Table 18)" could read "(Tables 6 and 18)" | no change | wording points; none changes a number or a date order |
| F6 | fourteen natural p-value forms pass the lint on main and here | deferred | inherited known limit (finding 8 above); the manuscript uses none; a reader of a filled copy still reads p-values by eye |

**Checks on 634bc4163.** `fill_check_b5.py` exit 0 (67 sites, 125 filled ids, 162 comparisons);
`licence_check_b5.py` exit 0, 0 findings; `paper1_consistency.py --json` 0 errors, 60 warnings;
`build_fill_index.py --stdout` sha256 `5fb7635d4a4d5d129d5a863510b3c4f5900d9c81b9ec9c6f0f5778a8bdd37da2`,
unchanged. `paper1.md` keeps its line count: a first version of the Figure 6 note added three lines, which moved
the index's line numbers and failed `paper1_consistency` with `fill-stale`; the note now sits on one line.

## Second independent read: three corrections (2026-12-11, branch `paper/2026-12-11-full-report-repairs-2`)

Source: `/Volumes/JW-EXT/scratch/dispatch-1211/op-claim-read-r2/REVIEW.md` items 0.1, 1.1 and 5. Line count of
`paper1.md` unchanged (5,377).

**Line 258, the clock-anchor timing bound.** The line called the bound over the whole-trace move alone the
clock-anchor timing bound. The registered quantity of that name is the full first-kind bound: the analysis plan's
step 4 defines `E_clock_anchor_shift_bound_j` over independent edge moves within ±g and a common trace shift within
±m, and its step 7 names the first-kind bound by that field; `reduce.py:3246-3250` stores the corner-composed
envelope (`_corner_composed_anchor_shift_envelope`, method `common_trace_shift_plus_independent_edge_corners_v3`)
under it; `detection_floor.py:125` makes it the floor source. Rerun of the reviewer's `anchor_check.py` on the plan's
example (b = 45.6 ms, s = 0.4 ms, m = 2 ms, 40 W and 10 W edge records): stored 2.360000 J, the plan's 2.36 J; whole
trace alone 0.060000 J. The two names denote one quantity, so the line now reads "recorded as
`E_clock_anchor_shift_bound_j` and also called its **clock-anchor timing bound**" ("also called its" rather than the
reviewer's "called below the", because lines 28 and 74 use the name before line 258).

**Lines 74 and 562, the 8B floors in replication.** Both said the drop is a difference "the registered rule does not
explain". Each published floor is g(n) × the operative floor before the guard + the floor session's own drift
allowance A, with g(n) = √(9/(n − 1)) below ten kept units, so each drop (primary minus replication) splits exactly
into three parts. Sources: Block 5, `docs/analysis/b5/rederivation.tsv` rows 288-293 (guarded floor, allowance,
published floor), 575 and 591 (n), and the `block5` columns of Table 6's restricted.json keys; Block 6,
`docs/analysis/b6/fill_keys_b6.tsv` (`block|side_by_side|BETA|floor/qwen3-8b/<phase>/{absolute,comparative}/{floor_j,operative_j}`,
`dominance/qwen3-8b/<phase>/absolute/R`, `sessions|<sid>|quantities|reported/qwen3-8b/<phase>/{n_r,n_b}`). A per
session is not a tracked key: it is floor_j − g(n) × operative_j, and the absolute and comparative forms give the same
A within 4.4e-16 J in all six cells (bar 1e-6 J). Primary: g × operative reproduces the ledger's guarded floor
(9.01530, 7.66749 J) and + A its published floor within 1.9e-6 J (the ledger's five-decimal rounding).

| Floor | n kept | g(n) | operative before guard (J) | guard adds (J) | A (J) | published (J) | R | repeatability-only (J) |
|---|---|---|---|---|---|---|---|---|
| decode, primary | 7 | 1.2247 | 7.36096 | 1.65434 | 1.16277 | 10.17807 | 8.9029 | 0.82681 |
| decode, r1-beta | 10 | 1 | 6.68811 | 0 | 1.09875 | 7.78687 | 7.5941 | 0.88070 |
| decode, r2-beta | 9 | 1.0607 | 6.01626 | 0.36495 | 0.82477 | 7.20598 | 6.2614 | 0.96085 |
| decode, r3-beta | 10 | 1 | 6.12473 | 0 | 0.82609 | 6.95082 | 7.4232 | 0.82508 |
| prefill, primary | 9 | 1.0607 | 7.22898 | 0.43851 | 1.16277 | 8.83026 | 9.3794 | 0.77073 |
| prefill, r1-beta | 10 | 1 | 6.04227 | 0 | 1.09875 | 7.14102 | 7.2358 | 0.83505 |
| prefill, r2-beta | 10 | 1 | 5.92960 | 0 | 0.82477 | 6.75437 | 7.9129 | 0.74935 |
| prefill, r3-beta | 10 | 1 | 6.15038 | 0 | 0.82609 | 6.97647 | 7.3422 | 0.83768 |

| Drop | total (J) | guard part (J) | drift part (J) | operative-floor part (J) |
|---|---|---|---|---|
| decode, r1-beta | 2.39120 | 1.65434 | 0.06402 | 0.67285 |
| decode, r2-beta | 2.97209 | 1.28939 | 0.33800 | 1.34470 |
| decode, r3-beta | 3.22725 | 1.65434 | 0.33668 | 1.23623 |
| prefill, r1-beta | 1.68924 | 0.43851 | 0.06402 | 1.18671 |
| prefill, r2-beta | 2.07589 | 0.43851 | 0.33800 | 1.29938 |
| prefill, r3-beta | 1.85379 | 0.43851 | 0.33668 | 1.07860 |

Guard part = (g_primary − 1) × operative_primary − (g_replication − 1) × operative_replication. The parts sum to the
drop within 1.9e-6 J (the ledger's five-decimal allowance). Guard and drift together: 0.503 to 1.99 J; the rest, the
fall of the operative floor before the guard, 0.673 to 1.34 J (Table 6's absolute corner Δ). R fell in all six
(6.2614 to 7.9129 against 8.9029 and 9.3794) while the repeatability-only floor moved by −0.0214 to +0.134 J; the
registration sizes the calibration-acceptance difference at up to 0.175 J of floor. Line 562 is b6-rendered
(P1-B6-SHOWS), so `fill_check_b6.py` `fill_shows` was changed with it, code-only (precedent 1ff913593); the new
template derives every new number from the keys above, fails if the two forms imply different allowances, if the
primary floor is not g(n) × operative + allowance, or if the three parts do not sum to the drop (bar 1e-6 J each).
Rendered off-line from the tracked keys, it gives line 562 verbatim with no failure; a wrong primary n, or a wrong
replication n_b, each makes it fail. **The lead must run `fill_check_b6.py`** (this seat may not read its inputs).

Not edited, same claim: line 1034 ("a difference the registered rule does not explain") and `paper1-short.md:244`
("the rest is unexplained between-session variation").

**Checks** (clone root, `/opt/homebrew/bin/python3.13 -B`, `JW_B5_SYNTHETIC_ONLY=1`): `fill_check_b5.py` exit 0;
`licence_check_b5.py` exit 0, 0 violations; `paper1_consistency.py --json` 0 errors, 60 warnings (line 74's are the
pre-existing ones); `build_fill_index.py --stdout` sha256 `5fb7635d4a4d5d129d5a863510b3c4f5900d9c81b9ec9c6f0f5778a8bdd37da2`;
`tests.test_paper1_consistency`, `tests.test_paper1_fill_sources`, `tests.test_fill_check_b6_pending`,
`tests.b5_analysis.test_hand_check_phase2`: 111 tests OK.

**Lead, after the seat (2026-12-11).** Line 1034 carried the same claim as line 74 ("a difference the registered
rule does not explain") and now carries the same corrected sentence. The lead ran `fill_check_b6.py` in check mode,
which the seat could not: at f706f373b "20 fills rendered; 1547 printed elements by key; PASS", and with these
edits "20 fills rendered; 1567 printed elements by key; PASS", so the new template renders line 562 from the
released Block 6 outputs and its internal checks (each floor equals guard times operative floor plus allowance, in
both forms) hold on the real files. `fill_check_b5.py`, `licence_check_b5.py` and `paper1_consistency.py` pass and
the fill index sha256 is unchanged; `paper1.md` keeps 5,377 lines.

## Fix round 1 on the second set of corrections (2026-12-11)

Reviews of `f706f373b..518af942d`: Sol executing review (MERGE AFTER FIXES) and Fable cold pass
(ADMIT-WITH-CORRECTIONS). Both confirmed line 258 and every printed number. The lead accepted every finding below.

| Finding | Disposition | What was verified first |
|---|---|---|
| 0.175 J used as a cap on the 8B fall (Sol 1, Fable 1) | Fixed. Lines 74 and 1034 drop it; line 562 says what the registration sizes: up to 3.713 ms of timing bound, 0.175 J of floor at the energy per millisecond of a 1.7B prefill, with no 8B sizing. Table 6 caption's last sentence (template) and lines 3209-3210 aligned; the registered label is unchanged. Lines 3115-3125 make no such claim and are unchanged. | `block6_replication_DRAFT.md:391-392` (3.713 ms × 0.047 J per ms = 0.174511 J); the template now checks that text still says "1.7B prefill" and that the product rounds to the label's figure. |
| Two mechanisms in the operative fall (Fable 2) | Fixed in line 562: the point floors moved only −0.0214 to +0.134 J, so nearly all of the fall is in the timing-box widening; that widening is larger with fewer kept runs (multiplier t × √(1 + 1/n), Appendix F.9), and the per-run bounds were smaller (attribution floor 0.227 to 0.367 J lower, Table 6). Shares not separated; "not traced" now attaches to why the bounds were smaller. The summaries say the same in one clause. | Multipliers 2.797, 2.682, 2.562, 2.501 at n = 7, 8, 9, 10 from `detection_floor.absolute_false_effect_floor` on equal values and unit widths. Not printed: they are not released keys. The 0.227 to 0.367 J is rendered from `reported/qwen3-8b/<phase>/attribution_floor_j|session_deltas`. |
| Reason for the Block-6-only summary (Fable 3) | Fixed: the two blocks' floors were formed under different calibration acceptances, registered before the release. | S17 decision 8d and finding 3, `block6_s17_entries_DRAFT_2026-11-10.md:572-577, 590-593`; file history dated 2026-11-10; release 2026-11-13. |
| Accounting convention, "absolute" (Sol 3) | Fixed: line 562 says each session's guard is charged at its own operative floor and that this is one accounting among others; lines 74 and 1034 say "absolute detection floors" with a gloss, and line 562 states "replication minus primary" for the signed range. | Sol's alternative orderings table (shifts up to 0.302 J); comparative r2-beta decode rose 0.506 J (Table 6). |
| Template (Sol 2, 4, 5; Fable 4, F1, F5) | Fixed. The guard-plus-drift subtotal and the operative fall are computed once and closure is checked on those variables; the operative fall is also checked against the stored operative delta; the signed repeatability change is checked against Block 5's point floor (`dominance.ratios[...].denominator_j`), read separately. The summary sentence is rendered from the same strings and must appear twice (lines 74 and 1034). Shape clauses raise SystemExit with a message; parts are picked by phase. One bar, TOL = 5e-7 J, with its derivation beside it; the exact-equality clause states why bit-identity is the property. | Float noise of these sums against 50-digit Decimal: at most 1.35e-15 J, so 1e6 × noise = 1.4e-9 J; the paragraph's finest printed increment is 0.0001 J (−0.0214), so 1% is 1e-6 J. |
| Bookkeeping (Fable F3, F6) | Fixed. Line 3317 lists the two new ranges; the comment at line 76 no longer calls line 74 verbatim; `fill_keys_b6.tsv` regenerated with `--manifest`: 23 rows added (the first round's 20 and this round's 3), 0 removed or changed. | `git diff --numstat`: 23 added, 0 deleted. |
| Line 1484, corpus minimum | Fixed: at least ten in the primary block, six in the replication; all runs used when fewer than twelve remain. No fill check or consistency rule pins the line. | `registration_block5.md:2792-2799`; `whole_window.NEG8_DRIFT_MINIMUM_N` = 10; `block6_replication_DRAFT.md:225-226`. |

**Replays** (against the new template, nothing written to the clone): 70 of 70 behaved as intended. The sign error in
the drift difference, the guard premium or the operative fall, regenerated into both the paragraph and the two
summaries, now fails the closure check; the reversed repeatability-only change fails its own check. A one-digit
edit to any of four numbers in line 74 or line 1034 fails the two-copy check. Every number in line 562, changed by
one digit, fails. No replication floor below ten, two below ten, or a primary floor at ten each stop with the named
message instead of an IndexError.

**Checks**: `fill_check_b6.py` (default) "20 fills rendered; 1570 printed elements by key; PASS"; `fill_check_b5.py`
PASS; `licence_check_b5.py` 0 violations; `paper1_consistency.py --json` 0 errors, 60 warnings (the same set, columns
on line 74 shifted); `build_fill_index.py --stdout` sha256 `5fb7635d…7da2`; the four test modules, 111 tests OK;
`paper1.md` 5,377 lines.

## Fix round 2 (lead), after the Fable delta check of fix round 1

The delta check (`fable-delta-repairs-2/DELTA.md` in the dispatch scratch) admitted fix round 1 with two corrections
and found every printed number right. Both are applied here by the lead.

1. **"The runs' timing bounds were smaller in replication" was not true of one floor.** Both blocks' outputs store
   the timing bound of every repeat an absolute floor rests on (`widths_j`). Over those repeats the mean bound was
   0.200 to 0.459 J lower in five replication floors and not lower in r1-beta decode (+0.00479 J). The
   0.227 to 0.367 J figure is the attribution floor, the largest bound over all of a cell's kept runs, null-quad
   runs included. Line 562 now says "in five of the six replication floors", prints the 0.200 to 0.459 J range from
   the two `widths_j` keys, names the sixth floor and describes the attribution floor as cell-wide. The summary
   sentence at lines 74 and 1034 says "in five of the six floors". The sixth floor's own figure is not printed.
   The template stops with a message unless exactly five of six mean bounds are lower.
2. **The printed guard additions were computed apart from the checked subtotal.** `gP` and `gR` are now the
   variables `guard_drift` is built from, so a slip in either fails closure.

Flags taken up: the session's operative floor over R is pinned against the session's stored point floor (F: session
R read from the comparative form survived); "0.175" must occur exactly three times in the paper (F1); the three
ranges in Appendix H.11's list are rendered and required once (F3); three glosses at line 562 (t and n named,
"each operative floor" for "each corner value", calibration acceptance glossed with a pointer to Appendix F.7).
Flags left: F2 (fixed words with no shape clause; unreachable while the output digests are pinned), F4 (line 74
outside the rendered sentence is not this check's text), F5 (shares not separated: true of what the paper did).

Checks on this head: `fill_check_b6.py` "20 fills rendered; 1572 printed elements by key; PASS";
`fill_keys_b6.tsv` +2 rows, none changed; `fill_check_b5.py` PASS; `licence_check_b5.py` 0 violations;
`paper1_consistency.py` 0 errors, 60 warnings; fill index sha256 unchanged; 5,377 lines.

Planted mistakes on fix round 2's own lines (lead, scratch copy): 22 planted, 20 caught. Caught: four slips in
`gP` or `gR` (closure), five in the mean-bound difference or its keys (the five-of-six shape clause), session R
read from the comparative form (the new pin), and nine edits to the paper's new words and figures at lines 74, 562,
1034, 3210 and 3317, two of them a reworded fourth "0.175". Survived: the printed range's sign reversed inside its
own print expression, and the sixth floor picked from the wrong list. Both are slips in the template's own words,
visible in the rendered text, which the check pins once written; the delta check classed this kind as a flag.
The printed 0.200 to 0.459 J and "r1-beta decode" match the delta check's independent derivation.

## Repairs 3: two sentences (lead, 2026-12-11 night)

Two wording changes, no number, line count or fill site changed.

- Line 28 used "clock-anchor timing bound" 230 lines before Section 4.2 defines it. It now carries the definition in
  plain words: the largest change in a run's assigned energy when each phase edge and the whole record trace are
  moved within their recorded timing bounds.
- Appendix I.3 called the registration's pilot regressors "four-decimal". The sizes b and R are printed to four
  decimals and the decode durations to hundredths of a second; the sentence now says so.

Cold executing check by a seat that did not write them (Fable 5.2, on commit `9ad14a4a8`): ADMIT, no correction
required. On six synthetic runs the production function for `E_clock_anchor_shift_bound_j`, the second implementation
and a brute-force search over the moves the gloss names agreed to about 1e-12 relative (bar 1e-6 relative, the
project's rule for a stored value against its re-derivation where no printed half-width applies). The registration at
`912cf8c3a` prints b and R to four decimals and the fit decode durations as 2.37, 4.48 and 7.70 s over 512; its
printed time interval is reproduced with a held-out duration of 5.55 s over 512 and not with the 0.010840 s it prints,
so the held-out time is also a hundredths duration (an inference; the registration does not print 5.55).

Disposition of its one optional suggestion: adopted. "Recorded timing limits" became "recorded timing bounds", the
word lines 74, 281 and 357 already use, so the report has one word for the thing. The reviewer supplied the word; no
other text changed after the check.

A first wording that ended the gloss with "; Section 4.2" was dropped before the check: the consistency checker reads
a section pointer in a summary sentence as the source of that sentence's numbers and raised six warnings on line 28.

Checks on the final text: `fill_check_b6.py` PASS (20 fills, 1,572 printed elements); `fill_check_b5.py` PASS;
`licence_check_b5.py` 0 violations; `paper1_consistency.py` 0 errors, 60 warnings (the same 60 as main);
`build_fill_index.py --stdout` equals the tracked index (sha256 `3ba84ba3...fb0f`); `paper1.md` 5,382 lines.

## Pre-registration disclosure for Study 2 (branch `paper/2026-12-11-prereg-disclosure`, 2026-12-11)

**What was wrong.** The full report said or implied that the BYTES registration preceded every BYTES energy, and
that no energy had been read before the stage-1 commitment, with no scope. The record is narrower:

- The registration was first drafted and pushed on 20 October 2026, before any BYTES model's power was measured.
- Two check sessions on 21 and 23 October then measured BYTES models' energies without blinding, held-out models
  included. The registration does not count these sessions, but their energies were read.
- Rules that can move a printed result were settled after the first check session and before the seal of
  25 October.
- The registration's own status sentence, "No BYTES energy has been measured, and nothing below depends on one",
  survived into the sealed text, of which it is false.

**How it was found.** Two history audits, blind to each other, compared the 20 October draft with the sealed
registration rule by rule (Sol, 44 rules; Fable, 48 rules). A cold check of the first correction then found 15
sentences that still needed a change of words, plus completeness hits elsewhere in the report. This section covers
the correction and its fix round.

**What changed.**

- Section 8.3 and Appendix J.3 now disclose:
  - the draft and what it fixed;
  - what a check session is, and the two sessions;
  - the rules settled after the first check session, grouped into those that act on all three boundaries and
    those that act on DC input and rest only, with arming and custody gates named as a class;
  - the two changes during collection;
  - the false status sentence;
  - that no check-session value enters the committed lines or verdict rules, while the rules settled after the
    first check session shape the fit points and intervals the lines are computed from;
  - a post hoc recomputation specified and pushed on 11 December 2026, before its outcome was seen. It drops the
    battery rules at DC input, drops the 8-bit model, and does both together; it varies no other rule.
- Table E2 gains dated rows for 20 to 25 October and for the 27 October cutoff amendment.
- "Unblinded", "masked", "withheld", "blind" and "no energy was read" are scoped to the registered sessions
  throughout: the abstract, Sections 1, 5.5, 5.6, 7.1, 8.2 and 8.3, Appendices C, D.6, E, G.5, G.6, I and J, and the
  limitations.
- The † caption sentence now reads "No energy of that session was read." in all nine places, in
  `scripts/bytes_fill.py` and in `tests/test_bytes_fill.py`.
- The registered session-start cutoff is stated as 2 November, with the 27 October amendment to 5 November.
- `fill_index.md` was regenerated; only line locators moved.

**Checks, before and after (homebrew python3.13, `JW_B5_SYNTHETIC_ONLY=1`).**

- Unittest runs give the same counts before and after:
  - `test_bytes_fill_apply`: 29 OK
  - `test_ci_docs_only`: 36 OK
  - `test_fill_check_b6_pending`: 4 OK
  - `test_paper1_consistency`: 26 OK
  - `test_paper1_fill_sources`: 9 OK
  - `test_bytes_fill`: 46 OK. Its caption assertion confirms the program emits the new sentence, and the nine
    report places equal the program's note.
- `paper1_consistency.py`: 0 errors and 60 warnings, the same 60 as main once line numbers are ignored.
- `fill_check_b6.py`: PASS, with 20 fills and 1,572 printed elements.
- `fill_check_b5.py`: PASS (SHA-256 `41b7e577…`).
- `licence_check_b5.py`: 0 violations.
- `build_fill_index.py --stdout` equals the tracked index.
- The fill markers equal main's.

**Masking note.** No writer of this text opened a check-session record, a release, a result or a prediction file.
During the cold check, one reviewer seat printed a registration table of the 23 October comparison with its numbers
masked and their signs visible. It used none of it, and that seat writes no paper text.

**Delta check of the fix round (Fable 5.2, head c7c1b82d5): admit with corrections.** All of C1 to C15, the five
smaller points, every completeness row and the dagger caption were found fixed and true to the record; no new
sentence gives a check-session direction. Three corrections, applied by the lead in the next commit:

- Appendix J.3: the arming and custody gates "decide whether a session runs or is excluded" (an excluded session
  changes which data count).
- Appendix J.3: the recorded grounds are "physical, resolvability, capacity or integrity" (the 8-bit model was kept
  on a resolvability check; the 27 October cutoff amendment gives capacity as its reason).
- The source comment for the post hoc recomputation now also cites the specification's revision `7a74b44f5`, whose
  meter-only variant drops the battery-reading requirement as the visible sentence says.
  The specification was revised once more the same day (`bb06e051e`, after its own executing delta check);
  the three variants and the date are unchanged, and the comment cites both revisions.

Lead's checks after these edits: no line added or removed; `build_fill_index.py --stdout` equals the tracked index;
`paper1_consistency.py --json` byte-identical to the fix-round head's; `fill_check_b5.py` exit 0;
`licence_check_b5.py` 0 violations; `test_paper1_consistency` 26, `test_fill_check_b6_pending` 4,
`test_paper1_fill_sources` 9 and `test_bytes_fill` OK. If the post hoc specification is revised again, the date
and the "before any held-out result was seen" clause in J.3 are rechecked.
