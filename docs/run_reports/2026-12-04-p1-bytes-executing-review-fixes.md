# Paper 1 BYTES figure fixes after executing review

2026-12-04. Builder record for the follow-up to the executing review of
PR #1000 round 4. The review covered `4e93cf40f..ba3bed3d4`. The directional
caption is governed by RL-239 in the RL-243 batch at `3c04907f3`.

| Finding | Disposition |
| --- | --- |
| HIGH-1 | H1 registered words, counts and answers live in the captions. H1 plots disclose fit-point uncertainty and omitted nonpositive intervals. H2 prints its fitted-association units and mapped-meter qualification. Its registered sign decisions live in the caption. Every plot points to the model-ID key. |
| HIGH-2 | The final Paper 1 build refuses a missing, blank or whitespace-only sidecar for every included BYTES asset, including the auto-injected DC panel. |
| MED-1 | Interval endpoints independently determine overlap. The reader checks the consistency flags, all three MoE point and miss records, and the resident-first answer. An incomplete record with a missing answer suppresses the sentence. An inconsistent non-missing answer refuses the render. |
| MED-2 | The replacement sentence prints only when the resident-size envelope lies wholly above and the bytes envelope wholly below the observed interval for each of the three MoEs. |
| MED-3 | Figure B puts the fit refusal above the axes. |
| LOW-1 | Replayed M1 by bypassing the full-roster guard, M4 by restoring the unconditional figure banner, and M5 by restoring the excessive strip padding. Each triggered an assertion in a focused regression test. |
| LOW-2 | Figure provenance binds the raw bytes of both caption templates with SHA-256. |
| NIT-1 | IDs follow fit, dense held-out and MoE held-out order, using natural model-name order within groups. The split prints as Figures 6a and 6b and retains the legacy Figure 6 link. The build help names the sidecars. |

The targeted figure module passed 18 tests with Matplotlib 3.11.2. It
compared the emitted PDFs, PNGs, sidecars and provenance across repeat
runs. The targeted PDF CLI refusal test passed for 18 combinations of
figure, companion placement and sidecar state. A Pandoc pipeline replay
staged all five generated synthetic PDFs and attached their captions
once, with unchanged text inventories in both output layouts and with
authored and inferred DC panels. Print-size inspection of Figures B, C
and S1 and text-bound checks on the review's 33 figure variants and six
stress renders used synthetic fixtures.

Local tests ran at utility priority. The host did not have XeLaTeX.
The hosted `paper1-render` workflow covers PDF compilation. The whole
merged-tree replay and current-head independent and cold reviews are
owed separately in the gate ledger. All builder inputs were code,
rulings, process and PR metadata, or synthetic fixtures. RL-243's
released-data print gate remains lead-owned.

## Round 2

The lead assigned the Claude Opus 5.5 executing review
`op-review-pr1013-1204` to ledger rows 1 and 4. Its
`ACCEPT_WITH_NITS` verdict covers head
`891b5d5571d5d7172ad8878a6fdf276d2c2bff47`. The follow-up delta
addresses both LOWs and the three layout nits.

- LOW-1. Match BYTES captions by stem, including figure-directory overrides.
  The supplemental PNG refuses missing and blank sidecars. An explicitly
  authored DC PNG attaches its caption once and prevents PDF auto-injection.
- LOW-2. Test the sentence independently at all three boundaries and
  require the uncertainty qualifier on each standalone H1 figure. The
  Opus N9 and N12 mutations each triggered assertion failures.
- NITs. Clear the S1 tick labels and Figure B axis title from their notes.
  Add an H1 arrow key and give signed nonpositive values space above the
  caret. The print-size checks cover both note gaps and the clearance
  above and below a long negative label.

The focused builder rerun passed 19 figure tests with Matplotlib 3.11.2
and 14 synthetic PDF tests with Pandoc and the review's cached Tectonic
adapter. All six synthetic stress-layout checks passed. The PR records
the local merged-tree rerun and hosted CI for the final head. The
released-data print gate remains lead-owned.
