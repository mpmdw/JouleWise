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
The checker now treats `p = 1` as an assignment only in a methods section (home Section 4 or 5). Any other value
anywhere, and `p = 1` outside those sections, still fails. Two new self-test cases show this: `p = 0.03` inserted
under Appendix G.7 and `p = 1.0` inserted in the Conclusion each still raise `RL4-ii`.

**C9/RL4-vi.** RL-4(vi) reads: "The registered load-correlated line is reported as not computable by the registered
pipeline; the recompute's value may be printed beside that statement, labelled uncompared." The checker looked for
the literal strings "could not compute" and "uncompared". A25 replaced them with "the registered pipeline refused
this line (refused, `member_code_on_kept_unit`); the independent recomputation's value, recompute only; not compared,
is". The reason it gave: the same status had two labels, and one refusal had no reason (U11; analysis plan §8.2
control 6, "refusals with reasons"). `fill_check_b5.py` pins that wording (line 1094 of the checker), so the
manuscript cannot go back to the old words. A refusal with its code is the pipeline's statement that it did not
compute the line, and "recompute only; not compared" is the uncompared label. The checker now accepts either form,
and it still requires both parts. Two new self-test cases show this: deleting the label raises `C9/RL4-vi`, and so
does deleting the refusal clause.

**The third finding expected on fill day.** The BYTES fill-readiness rehearsal reported one more `RL4-ii` on BYTES
text. The renderer (`scripts/bytes_fill.py` at `e44018e`, lines 717 and 772) issues the refusal reason `n - p < 2`
for a fit with fewer than two residual degrees of freedom, where p is the number of fitted terms. That reason can
reach `P1-ABS-PART2` and `P1-BY-CONCLUSION`, the only BYTES text slots inside the checker's Part 1 scope. The checker
now ignores `p` when it is directly preceded by `n -`. A self-test confirms that inserting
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

> Its pre-registered form, which was applied to the primary block's sessions, takes the median over 1 s intervals of
> PDTR divided by the meter's power and fires when that median lies outside 0.95 to 1.02. It fired in all three
> sessions of the primary block, because most 1 s intervals were at idle power, where a
> roughly constant offset between the two readings dominates the ratio. A corrected form, adopted on 22 October 2026,
> before the primary release of 8 November 2026 (Section 5.8), fits a straight line of PDTR against the meter over
> 20 s intervals, so that a constant offset goes into the intercept, and fires when the slope leaves 0.951364 to
> 0.984889 or cannot be determined; on the same three sessions the slopes are 0.966 to 0.971 and it does not fire.

Sources (added to the Table 16 source comment):

- The registered definition is registration line 3560.
- The pinned parser is `km003c_parse.py` lines 77-78, 449-472 and 510-512, at the harvest pins `224a264c5` and
  `b039c0257`.
- The corrected form, its band and the three sessions' slopes (0.970861, 0.965836, 0.968834, all "clear") are in
  `docs/process_traces/2026-10-07-block5-seal/SEAL_RECORD.md`, Addendum 5. That addendum also names the fixed sensor
  offset that "invalidated the idle-dominated median ratio".
- Lead edit after the seat's draft: the clause ", with medians of 1.15 to 1.17," was removed from the cell, because
  the medians have no tracked source (next item); the quotation above shows the text as merged.
- The issued medians (1.1604, 1.1672, 1.1518) are the `observed.median` of each session's harvest
  `derived/flags.jsonl`. Those files' hashes match the release dry run's input census. This is the one figure with no
  tracked source; a 2026-12-10 re-read with the pinned parser reproduced it exactly.

No checker pins this cell.

**Section 3.2.** "In Part 1 the meter is a descriptive cross-check" left out the per-phase whole-machine energies
that Tables 6 and 18 print from the meter alone. It now reads: "In Part 1 the meter gives two descriptions that decide
nothing: the cross-check of Section 3.4 and, for each phase, the energy the meter alone records over it (the
whole-machine energy of Table 18)". "Decide nothing" is Table 12's classification of the whole-machine lines. No
checker pins this sentence.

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
  to it.

## Not run

The whole suite, CI before push, any review pass, and the PDF build.
