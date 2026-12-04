# Tier D: BYTES as a registered design with its instrument-check evidence

<!-- RL-201 §5: use only if the GitHub activity log at 2026-12-03 23:59:59 PST lacks a qualifying
stage-2 release push on records/2026-11-bytes-stage1. The recorded call in docs/bytes/TIER-CALL.md
selects the full registered report for Paper 1. This contingency was unused. -->

## Abstract, Part 2 sentence (replaces)

In a second part, BYTES, we register a test of whether decode energy per token on the same laptop follows the
bytes a model reads per token, its resident size in memory or its decode time, with three straight lines fixed
on three dense models and seven held-out models, three of them mixture-of-experts. The lines were committed on
12 November 2026, before any held-out model was unblinded. We report the design, the collection and the
instrument checks; the held-out results were not released at this paper's scope freeze and none is reported.

## §1.3, contribution 3 (replaces)

**BYTES, a pre-registered test of what drives decode energy per token** on the same laptop: its design, its
collection and the commitment of its rival lines before any held-out model was unblinded. No BYTES result is
reported (Section 7).

## §7.5 (replaces the section)

### 7.5 Status of the test

BYTES collection closed at its registered end with {{FILL: P1-BYD-STRUCT | per sub-pack and pass: sessions attempted and counting, cause families, kept units per model; structure only}}.
Stage 1 was run: the fit set's and the references' factors were released and the three rival lines were
committed on 12 November 2026 ({{FILL: P1-BYD-STAGE | committed predictions SHA-256 and commit}}, Section 7.3).
{{FILL: P1-BYD-WHEN | the state sentence selected by the journal event names at the tier call; give no planned release date}}
Because the predictions were committed before any held-out energy was unblinded, and the design, the family
sizes and every output sentence are fixed, the result can be released later without any choice made in the
light of it. That this paper reports no BYTES result was decided by date on ⟨tier call date⟩, before any
held-out number had been read (`docs/bytes/TIER-CALL.md`).

<!-- RL-201 §5.4. Choose the state sentence from the journal event names at the call:
- No heldout_rows: "The held-out models' rows remain in the withheld store and their factors have not been released."
- heldout_rows, no heldout_keys: "The held-out models' rows have entered the blinded comparison of the two
  implementations, still multiplied by hidden factors that have not been released; no person or agent has read them."
- heldout_keys: "The held-out factors were released inside custody on ⟨date⟩ and the held-out analysis
  ⟨had / had not⟩ run, but its outputs had not been released; no person or agent had read them when the tier
  was called." If BY-AGREE-2 applies, append the RL-235 §4 item 4 sentence.
-->

**Instrument-check evidence (not used for claims).** Before collection the laptop's BYTES-specific instruments were
checked in non-claim sessions: a resolvability check for the 8-bit model, the meter's clock fit and sample
continuity, the battery-term timing, the clock-rate hold, the disk budget and a drift-transfer test for the three
longest regimes. {{FILL: P1-BYD-CHECKS | per check: what was measured, its registered use, and its outcome word (for the drift-transfer test, "pass not established" for all three regimes and the registered scale retained); no energy from these checks is used for any claim}} These checks set gates and sensitivity lines only.

**Synthetic validation.** The analysis and its independent twin agreed on every printed field in
{{FILL: P1-BYD-SYNTHETIC-COUNT | campaign count from the registered synthetic agreement suite}} synthetic
agreement campaigns, and in synthetic campaigns of 400 draws per simulated world, the HC3 intervals' plain
95% coverage was at least 0.9475 in every world and fit, above a pre-set floor of 0.93.

## Other manuscript edits for this tier

- Keep §3.3 as filled under RL-201 §1.3 and keep the Table 7 dagger. Omit the BYTES fit-set energies and lines,
  the held-out results and Tables 8 to 10.
- In §7.3 keep the two RL-201 §3.1 ordering paragraphs. Use "Each guarded held-out step first appends a line
  naming that commitment to a journal on the same branch." Drop "and before the held-out release."
- In §5.6 end the BYTES release clause at "pushed at 20:00:59 UTC)." Follow it with "No BYTES result had been
  released at the scope freeze."
- In §8.3 end the last sentence of the held-out timing disclosure at "registered families." Keep the
  §9 limitation sentence.

## §11, conclusion (replaces the BYTES branch)

For BYTES we report a registered design, a completed collection and a commitment of the rival predictions
made before any held-out model was unblinded. Its held-out results were not released at the scope freeze,
and this paper draws no conclusion from them.
