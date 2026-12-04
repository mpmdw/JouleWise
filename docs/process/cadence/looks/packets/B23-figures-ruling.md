# B23. Chair ruling 3: the numbers both looks may print, and Paper 1's in/out-by-date forms

**Binds:** RL-230 §3.1-§3.3, placement (RLD:28660, 28680-28689). §3.4, inclusion by date (RLD:28691-28700). §3.5, the
closed list L1-L4 and C1-C5 and the formats (RLD:28702-28727). §3.6, sentences S-1 to S-7 (RLD:28729-28756). §3.7,
S-8 (RLD:28758-28772). §3.8, what Paper 1 does not say (RLD:28774-28784). §6.2 row 23 (RLD:28914). "Comes back to
me" (RLD:29000-29001, 29006). RL-179 row 26 (RLD:18933). RL-197 §2, the cost on doses (RLD:23887-23891). RS713, Ed's
cutoff.

**The rule in one line.** A look is in if and only if its `PUBLIC.json` is on main at the cutoff, by GitHub's
activity log, and nothing about its numbers enters the test (RLD:28696). A look that is in prints whatever it shows,
and waits for this ruling (RLD:28697). The two looks are judged separately (RLD:28700).

## 1. Inclusion, decided before any number is filled

| Look | `PUBLIC.json` first on main (activity log) | Cutoff | In / out | State | Notice |
|---|---|---|---|---|---|
| `lm-inst-01` | ⟨activity id, type, timestamp Z⟩ in ⟨after commit⟩ | 2026-12-15T07:59:59Z (RS713) | ⟨IN / OUT⟩ | ⟨published / spent / not run⟩ | A14 §3.2 VERIFIED ⟨item⟩ |
| `lm-ctl-01` | ⟨…⟩ | the same | ⟨IN / OUT⟩ | ⟨published / withheld / spent / not run⟩ | B22 §5.2 VERIFIED ⟨item⟩ |

- The cutoff moves only by Ed's words in RUN_STATE, and only for a look whose reservation has not been made. A look
  that has run is never moved out (RLD:28699).
- ctl runs after the instrument read (RLD:23893), so "instrument out, ctl in" cannot occur. If it appears, stop:
  the inclusion table is wrong.

## 2. Which form Paper 1 takes

| Case | Supplement section | §10 paragraph (P:1963 at `1e77a4f71`) | §9 sentence (P:1892) | §5.6 (P:687) and `P1-AVAIL` (P:1995) |
|---|---|---|---|---|
| **A. Both in** | S-1, S-2, S-3, S-4, S-5 (with its variants), S-6, S-8 with RLD:28770's sentence beside it; the two tables: the nine pooled noise figures, and all twelve control positions | S-1, S-3, S-4, S-5, S-6, S-8 | Printed | Both read events with dates; the records are not in this release |
| **B. Instrument in, ctl out by date** | S-1, S-2, S-3; S-7 form 2 ("the control alone is out"); the nine-figure table. S-8 is allowed, not required (RLD:28760) | S-1, S-3 ⟨and S-7 form 2: see §2.1⟩ | Not printed | The instrument's read event and date |
| **C. Instrument in, ctl withheld** | As B, with S-7 form 3 (`ctl01_withheld`) in place of form 2 | As B | Not printed | As B |
| **D. Instrument in, ctl spent** | As B, with S-7 form 4 for the control | As B | Not printed | As B, plus ctl's spent event |
| **E. Neither in** (both out by date, or the instrument not run) | S-7 form 1 | S-7 form 1 ⟨§2.1⟩ | Not printed | None, or the read events if any happened before print |
| **F. Instrument spent** | S-1; S-7 form 4 for the idle-noise read; for ctl, S-7 form 1's design wording ⟨chair: §2.1⟩ | ⟨§2.1⟩ | Not printed | The spent event |
| **G. Late: read after the print** | (later version only) RLD:28698's sentence with ⟨idle-noise read / positive control⟩ and the two dates | — | — | — |

### 2.1 Points the ruling settles, not the lead

- **§10 and the absent forms.** RLD:28685 lists S-1, then S-3 to S-5 "as far as each is in". It does not say
  whether S-7's forms go in §10. RLD:28678 says "the absent and late forms fit a supplement and a paragraph". The
  ruling states the §10 text for cases B to F: ⟨⟩.
- **Case F.** S-7 has no form for "the instrument spent and ctl never run". The ruling writes it: ⟨⟩.
- **"Tripwire" in S-8.** S-8's fixed text says "The check was a tripwire for one planned test" (RLD:28767), and
  §3.8 lists "tripwire" among what Paper 1 does not say (RLD:28776). The ruling says which governs, or gives S-8's
  replacement word: ⟨⟩.
- **Ed's placement.** If Ed wants the prose at the end of section 6 in place of §10, the sentences do not change
  and the heading carries "second configuration; separately registered; description". The heading comes back to
  the chair (RLD:28689).

## 3. The names: the closed list (RLD:28706-28725)

Only these. A listed number is withheld only for a reason that does not depend on its value, and the ruling says
which reason (RLD:28704).

### 3.1 From `lm-inst-01`

| # | Quantity | Value, as printed by the look | Contributors | Format | Withheld? (reason) |
|---|---|---|---|---|---|
| L1 | Legs qualified of 36; not-qualified by reason | ⟨q⟩ of 36; ⟨reason: n, …⟩ | stage 1 | integers | ⟨⟩ |
| L2 | Pooled SD of window-mean power s(c, w), GPU rail / rail sum / DC-in, at 10, 40, 128 s | ⟨9 values⟩ | ⟨legs; retained windows⟩ for each | W, 3 s.f. | ⟨⟩ |
| L3 | Median 10 s noise in tokens, GPU rail and DC-in | ⟨2 values⟩ | ⟨n, n⟩ | tokens, whole; 1 dp under 10 | ⟨⟩ |
| L4 | Largest return time; largest decode-end lag | ⟨censored forms as printed⟩ | ⟨n, n⟩ | with bound | ⟨lag: RL-234 §8 caption or withheld (A15 I.2)⟩ |

Every per-leg value of the instrument look stays private (RLD:28715).

### 3.2 From `lm-ctl-01`

| # | Quantity | Value | Contributors | Format | Withheld? (reason) |
|---|---|---|---|---|---|
| C1 | Twelve rows: script kind, dose, disposition, any reason | ⟨table⟩ | 12 | words; integers | ⟨⟩ |
| C2 | GPU rail and DC-in: slope, intercept, leave-one-out range, contributing legs | ⟨⟩ | ⟨n, n⟩ | J/token, 3 s.f. | ⟨⟩ |
| C3 | Per hidden leg and channel: decode energy above baseline, noise figure with w\* and T, the multiple, J per delivered hidden token, every mark | ⟨⟩ | per row | J 3 s.f.; multiple 1 dp | ⟨⟩ |
| C4 | Qualifier word with `all_legs_close` and `cpu_burn_order`; the three burns' other-time CPU-rail joules; extra-turn, split and plain rows as printed | ⟨⟩ | — | words; J 3 s.f. | ⟨⟩ |
| C5 | What RL-187 §3.7's dose rule would have set | ⟨from A15 I.1⟩ | — | doses | — |

### 3.3 Format checklist (RLD:28727)

- [ ] Watts and joules to three significant figures.
- [ ] Tokens to the nearest whole token, and to one decimal under ten.
- [ ] Multiples of noise to one decimal.
- [ ] Rounding is half-even, from the look's printed value. It is never recomputed.
- [ ] A null prints as "not available (‹reason›)". A censored value prints with its bound.
- [ ] "idle noise" throughout, never "floor", for the instrument's quantity. A control value over its noise
      figure is "‹x› times idle noise" (RLD:28731).

## 4. Sentence fills

Copy each sentence **verbatim** from the cited RLD line, then fill its ‹› slots in order from the named sources.
Change no other word.

| Sentence | Text at | Slots in order → source |
|---|---|---|
| S-1 | RLD:28733 | none. "The same laptop" is inferred: the lead confirms it from the host records, or writes "a laptop of the same model" in S-1 and S-7 (RLD:28735): ⟨confirmed by ⟨record⟩ / same model⟩ |
| S-2 | RLD:28737 | none (supplement only) |
| S-3 | RLD:28739 | GPU 10/40/128 s; rail sum 10/40/128 s; DC-in 10/40/128 s → L2. Runs pooled → L2's legs. ‹q› of 36 → L1. ‹m› set aside for load → L1 `loaded`. Tokens on GPU and at DC input → L3 |
| S-4 | RLD:28741 | none |
| S-5 | RLD:28743 | GPU slope, its leave-one-out range, ‹n› runs → C2. DC-in slope and range → C2. At 128 tokens, two GPU multiples and two DC-in multiples → C3. The check's words → C4 (`passed`, or `did not pass` with the two flags). Table ‹n› → the supplement's table number |
| S-5 variants | RLD:28745-28748 | Null slope → replace. `under_shortest_window` → add. C5 raised → add RLD:28747's sentence. Qualifier `no` → caption "unqualified" |
| S-6 | RLD:28750 | none. Always with S-4 or S-5 |
| S-7 form 1, neither | RLD:28753 | none |
| S-7 form 2, control out | RLD:28754 | S-4's first sentence with "collected" for "ran", then the two sentences given |
| S-7 form 3, withheld | RLD:28755 | `no_dc_in_floor` → "no noise figure at DC input"; `no_prefill_size` → "no qualified run at the control's prompt size"; `dose_under_floor_at_k2` → "a smallest dose under the noise after two doublings" |
| S-7 form 4, spent | RLD:28756 | ‹the idle-noise read / the positive control› |
| S-8 | RLD:28767 | none. Its last sentence is checked against §4.7 (P:477 at `1e77a4f71`) before print. If §4.7 holds a within-turn check, it comes back to the chair (RLD:28771, 29001): ⟨checked by ⟨⟩, result⟩ |
| Beside S-8 | RLD:28770 | none (supplement) |
| §9 sentence | RLD:28686 | ‹n› → the supplement's number. Only if the control is in |
| Late form | RLD:28698 | ‹idle-noise read / positive control›; ⟨read date⟩; ⟨print date⟩ |

## 5. What Paper 1 does not say (RLD:28776-28784). Each box is ticked against the filled text

- [ ] No K, S or Q word, statistic or threshold; not "tripwire", "sabotage" or "an energy signature". S-8's fixed
      text uses "tripwire" (RLD:28767); §2.1 sends that to the ruling.
- [ ] Not "detects", "detected", "catches", a detection rate, power, H50 or H90. Not "detection limit" for this
      configuration.
- [ ] Not LR:68's line as a finding. "The meter reads quantity, not intent" only in §10, in those words.
- [ ] Not that the control validates phase attribution, the counter's gain or any Part 1 number.
- [ ] Not "pre-registered" or "blinded" without "under a separate registration".
- [ ] No per-leg instrument value, drift value or stability figure.
- [ ] No 27B energy per token on a BYTES table or figure, or against a BYTES line.
- [ ] Idle noise not set beside Table 3's detection floors as the same quantity.
- [ ] Nothing about an adversary, another model or another machine.

## 6. Release allowlist: each number in the paper, line by line

| Paper location (re-located at fill time) | Text with the number | L/C id | Ruling cite | Printed value → rounded (rule) |
|---|---|---|---|---|
| ⟨§ / supplement, line⟩ | ⟨⟩ | ⟨L2⟩ | RL-⟨id⟩ | ⟨⟩ → ⟨⟩ (W, 3 s.f., half-even) |

Any number in the filled text without a row here is removed. Counting check: the numbers in the filled text =
⟨n⟩ = the rows here.

## 7. The ruling skeleton

```text
# RL-⟨id⟩. Chair ruling 3: the numbers lm-inst-01 and lm-ctl-01 may print in Paper 1 (RL-230 section 3.5)

Research lead (⟨model⟩), ⟨date output⟩. Restricted read of lm-ctl-01 once, under RL-⟨bytes id⟩'s stanza, after its PUBLIC.json reached main.

Inclusion (by date only, RL-230 section 3.4): lm-inst-01 ⟨IN/OUT⟩ (activity ⟨id⟩ at ⟨Z⟩); lm-ctl-01 ⟨IN/OUT/withheld/spent⟩ (⟨⟩). Cutoff RS713.
Form: case ⟨A-G⟩ of the packet's table.

Named, with contributors (and nothing else):
L1 ⟨⟩. L2 ⟨⟩. L3 ⟨⟩. L4 ⟨⟩ ⟨caption⟩.
C1 ⟨⟩. C2 ⟨⟩. C3 ⟨⟩. C4 ⟨⟩. C5 ⟨⟩.
Withheld, with the reason that does not depend on the value: ⟨none / list⟩.

Settled here: §10 text for the absent forms ⟨⟩; case F wording ⟨⟩; "tripwire" in S-8 against section 3.8 ⟨⟩; the same-laptop wording ⟨⟩; S-8's last sentence against section 4.7 ⟨⟩.

Comes back to me: the section 10 draft and the supplement section, once, before they print (RLD:29000).

Blind status. ⟨⟩

DECISION: ⟨NAMED / HELD (with the list)⟩
```

## 8. After the ruling (lead, then Ed)

1. The lead fills the manuscript branch for the case. Other writers edit `paper1.md` at the same time, so the lead
   touches only the supplement, §10, §9's one sentence, §5.6 and `P1-AVAIL`, and rebases before pushing.
2. The lead sends the §10 draft and the supplement section to the chair once (RLD:29000).
3. The wording review, then Ed's print decision.
