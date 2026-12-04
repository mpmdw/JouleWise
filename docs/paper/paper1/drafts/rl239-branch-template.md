# RL-239 branch texts: verbatim template and placeholder substitutions

This file keeps RL-239's replacement texts for the Part 2 branches of `paper1.md` §7.5 byte for byte, and
documents every way the manuscript's copy differs from them. It is a working file for writers and
reviewers; the build and the fill tools do not read it (`build_fill_index.py` scans only `paper1.md` and
`variants/tier*.md`).

Source: RL-239 item 2, `f331fa3a5:docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md`, lines
29636 to 29638 (the ruling spans lines 29612 to 29643). Each text below is the quoted text of the ruling,
copied by script from those lines, on one line, without the surrounding quotation marks.

## 1. Ruled texts, verbatim

Branch 6.5.A1, after its first sentence, which ends "beyond the registered uncertainty.":

```text
The registered answer is therefore `active`. The answer records the resident-size line's failure on all three MoE models. It does not by itself show that the bytes line succeeded: {{FILL: P1-BY-AR-MISSES | for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss}}. When the bytes line also underpredicts all three, the registered rule still prints `active` (it checks the resident pattern first). The paper then reads the result as: measured energy per pass lay below what resident size predicts and above what active bytes predict.
```

Branch 6.5.A2, after its first sentence, which ends "beyond the registered uncertainty.":

```text
The registered answer is therefore `resident`. The answer records the bytes line's underprediction. It does not by itself show that the resident line succeeded; {{FILL: P1-BY-AR-MISSES}}.
```

Branches 6.5.W1 and 6.5.W2, after their first sentences:

```text
The word is a predictive comparison of three frozen lines fitted on three dense models. Because the MoE models also differ from the dense fit set in kernels and architecture, it does not identify which physical traffic sets the energy.
```

Branch 6.5.W5, whole text:

```text
No registered line predicts this model's energy per pass within the registered uncertainty. The log ratios (…) give the size and direction of each miss.
```

Branches 6.5.W3 and 6.5.W4 are unchanged by the ruling.

## 2. Substitutions in `paper1.md`

| Site | Ruled text | Text in `paper1.md` | Reason |
|---|---|---|---|
| All five | One line per text | Hard-wrapped at about 110 columns | Line breaks are whitespace in Markdown; the printed text is the same |
| 6.5.W5 | `(…)` | `({{FILL: P1-BY-LOGR \| for this model and boundary, ln(measured/predicted) under each line}})` | The ruling keeps W5's log-ratio fill; `…` stands for it |
| 6.5.A2 | `{{FILL: P1-BY-AR-MISSES}}` | `{{FILL: P1-BY-AR-MISSES \| for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss}}` | The fill tools match only the `id \| description` form; the description is A1's, and the printed text is the same |

## 3. Conditions and additions decided after the ruling

Lead, round 3 on PR #1005 (2026-12-04 10:10 PST), on review findings 2, 9 and 10. None edits a ruled
sentence.

- **6.5.A1 is split.** The manuscript's A1 ends after the `P1-BY-AR-MISSES` sentence. The ruled text's last
  two sentences ("When the bytes line also underpredicts all three, …" and "The paper then reads the result
  as: …") sit in the inline sub-branch **6.5.A1b**. Keep A1b only when, at that boundary, all three MoE rows
  of the record's `misses` have both `resident_above` and `bytes_below` true; otherwise delete it. Kept,
  A1 followed by A1b, with the branch wrappers removed, is the ruled A1 text.
- **6.5.W5 gains one sentence after the ruled text**: "A log ratio is undefined, and printed as such, when
  either energy is not positive; the direction of that miss is then read from the interval endpoints in
  Table 9." (frozen `h1_point()` prints a null log ratio in that case).
- **6.5.W3 is unchanged.** Its constant-power gloss is limited by the adjacent literal reading for `time`
  in §7.5: "The time line is a straight line in τ with an intercept, so its overlap alone does not show that
  power was constant across models".
- **Appendix C** quotes A1 only up to the fill and describes A1b's condition, so the directional reading is
  never printed unconditionally. The envelope term is spelled out once, in the Figure 4 caption, and
  Appendix C refers to it.

## 4. How to check

For each ruled text: take the manuscript's branch, drop its first sentence, remove the `**[BRANCH …]**`
and `**[END BRANCH …]**` wrappers (keeping A1b inside A1), drop the round-3 additions of section 3,
apply the substitutions of section 2 in reverse, and collapse every run of whitespace to one space. The
result must equal the ruled text above exactly.
