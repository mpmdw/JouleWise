# RL-239 branch texts as amended by RL-243: verbatim template and placeholder substitutions

This file keeps the ruled replacement texts for the Part 2 branches and sentences of `paper1.md` §7.5 byte for
byte, and documents every way the manuscript's copy differs from them. It is a working file for writers and
reviewers; the build and the fill tools do not read it (`build_fill_index.py` scans only `paper1.md` and
`variants/tier*.md`).

Sources:

- RL-239 item 2, `f331fa3a5:docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md`, lines 29636
  to 29638 (the ruling spans lines 29612 to 29643): A2 and W5.
- RL-243, "RL-239: AMEND" and "(d) X4",
  `3c04907f3:docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md`, lines 29802 to 29822 and
  29898 to 29906 (the ruling starts at line 29694). Where RL-243 gives replacement text it governs over
  RL-239: A1, the conditional sentence, the W1, W2 and W3 caveat, two §7.5 sentences and the exploratory
  block's sentences.

Each text below is the quoted text of the ruling, copied by script from those lines, on one line, without
the surrounding quotation marks or blockquote marker.

## 1. Ruled texts, verbatim

Branch 6.5.A1, after its first sentence, which ends "beyond the registered uncertainty." (RL-243):

```text
The registered answer is therefore `active`. The answer records the resident-size line's overprediction on all three MoE models. It does not by itself show that the bytes line succeeded: {{FILL: P1-BY-AR-MISSES | for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss}}. The registered rule checks the resident pattern first, so it prints `active` whether or not the bytes line also misses.
```

Branch 6.5.A1b, and branch 6.5.AWb in "What the answer says": printed only where the record's checks at that
boundary show the bytes envelope wholly below the measured interval for all three MoE models, and deleted
otherwise, there and wherever the abstract or conclusion quote the answer (RL-243):

```text
At this boundary the bytes line also underpredicts all three MoE models: each measured interval lay wholly below the resident-size envelope and wholly above the bytes envelope, so neither line predicts these models within the registered uncertainty.
```

Branch 6.5.A2, after its first sentence, which ends "beyond the registered uncertainty." (RL-239):

```text
The registered answer is therefore `resident`. The answer records the bytes line's underprediction. It does not by itself show that the resident line succeeded; {{FILL: P1-BY-AR-MISSES}}.
```

Branches 6.5.W1, 6.5.W2 and 6.5.W3, after their first sentences (RL-243; W3's constant-power ending is
withdrawn):

```text
The word is a predictive comparison of three frozen lines fitted on three dense models. A held-out model also differs from the fit set in other ways (kernels, architecture, weight format), so the word does not identify which physical traffic sets the energy.
```

Branch 6.5.W5, whole text (RL-239):

```text
No registered line predicts this model's energy per pass within the registered uncertainty. The log ratios (…) give the size and direction of each miss.
```

§7.5, the sentences that replace "The three MoE models decide between the hypotheses: …" (RL-243):

```text
The registered comparison is read on the three MoE models: their words, one model at a time, and the active-or-resident answer below. It is a comparison of predictions, not a test of mechanism.
```

§7.5, printed once after the branch list (RL-243):

```text
The interpretive endings first drafted for the `bytes`, `resident`, `time` and `neither` words and for the two answers were withdrawn on 4 December 2026 after review. Five were withdrawn by a ruling whose author had read the released outputs, and the sixth by a reviewer who had not; the withdrawn sentences are quoted in the deviation log.
```

§7.5, the head of the exploratory block (RL-243, (d) X4):

```text
These five analyses (enclosure, drift, H2 sensitivity, the format pair and the pack-wide divisor) are every exploratory analysis specified in response to review. Each is printed whatever it shows.
```

§7.5, the format pair: added after "…not a paired contrast." (RL-243, (d) X4):

```text
The two formats also run different arithmetic kernels, and one model is in the fit set while the other is held out, so the pair does not isolate the effect of bytes read and is not evidence for or against any registered line. No difference or ratio of the two is tested.
```

and its last sentence (RL-243, (d) X4):

```text
No output quality was measured for either format, so the table supports no statement about efficiency at equal quality.
```

Branch 6.5.W4 is unchanged by either ruling.

## 2. Substitutions in `paper1.md`

| Site | Ruled text | Text in `paper1.md` | Reason |
|---|---|---|---|
| All | One line per text | One line per text, inside a longer source line where a branch label or a bullet's lead-in precedes it | None since round 5 (review sol-review-pr1005r2-1204 R6): each ruled text appears byte for byte |
| 6.5.W5 | `(…)` | `({{FILL: P1-BY-LOGR \| for this model and boundary, ln(measured/predicted) under each line}})` | The ruling keeps W5's log-ratio fill; `…` stands for it |
| 6.5.A2 | `{{FILL: P1-BY-AR-MISSES}}` | `{{FILL: P1-BY-AR-MISSES \| for each MoE model, whether the bytes and time envelopes overlapped the measured interval, and the sign of each miss}}` | The fill tools match only the `id \| description` form; the description is A1's, and the printed text is the same |
| 6.5.AWb | (none) | `⟨Boundary⟩.` before the unchanged sentence | "What the answer says" covers all three boundaries, so each copy starts with its boundary's name as a label; the ruled sentence follows unchanged (review sol-review-pr1005r2-1204 R6) |
| Appendix C | `{{FILL: …}}` markers and `(…)` | `⟨…⟩` placeholders | Appendix C quotes the texts and must not carry a fill slot; the placeholder repeats the marker's description |

## 3. Conditions and additions decided outside the rulings

None edits a ruled sentence.

- **6.5.A1b** is an inline sub-branch at the end of A1. Keep it only when, at that boundary, all three MoE
  rows of the record's `misses` have `bytes_below` true (`resident_above` is then true on all three, since the
  answer is `active`); otherwise delete it. The same condition keeps or deletes 6.5.AWb for that boundary and
  the sentence in the abstract and conclusion. This replaces round 3's A1b, which held RL-239's last two
  sentences.
- **6.5.W5 gains one sentence after the ruled text** (lead, round 3 on PR #1005, 2026-12-04 10:10 PST,
  finding 9): "A log ratio is undefined, and printed as such, when either energy is not positive; the
  direction of that miss is then read from the interval endpoints in Table 9." (frozen `h1_point()` prints a
  null log ratio in that case).
- **The exploratory block's head** adds, after the two ruled sentences, a pointer to Part 1's block for the
  enclosure and drift analyses, and keeps the block's post hoc statement.
- **Appendix C** quotes the ruled texts and states the conditional sentence's condition, so it is never
  printed unconditionally. The envelope term is spelled out once, in the Figure 4 caption, and Appendix C
  refers to it.

## 4. How to check

For each ruled text: take the manuscript's branch or sentence, drop a branch's first sentence, remove the
`**[BRANCH …]**` and `**[END BRANCH …]**` wrappers (A1 ends before A1b; A1b and AWb are checked against the
conditional sentence; AWb after its `⟨Boundary⟩.` label), drop the additions of section 3, and apply the
substitutions of section 2 in reverse. The result must equal the ruled text above byte for byte, with no
whitespace normalization: since round 5 every print site carries each text on one line.
