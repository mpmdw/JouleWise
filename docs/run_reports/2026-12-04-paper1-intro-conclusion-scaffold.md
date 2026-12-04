# Paper 1 introduction and conclusion scaffold for Ed (gap survey task 1)

Writer: Opus 5.5, 2026-12-04. Deliverable: `docs/paper/paper1/drafts/intro-conclusion-scaffold.md` (new file). This PR
does not edit `paper1.md`, `RUN_STATE.md` or `TASK_QUEUE.md`.

## What it contains (after round 4)

- Two complete candidate introductions, A at 899 words and B at 896 with the shared contributions list, citation and
  reserved markers stripped. **A is recommended**; B is kept available. Candidate A opens with the question of which
  inferences about LLM inference energy a laptop's roughly 0.1 s power records support. Candidate B opens with the mixture-of-experts models, on which the byte-count and resident-size proxies differ most. Both narrow Ed's 22 November framing (PR
  #948) by RL-239.
  - Part 1 assigns energy to whole phases by time overlap under the held-average reconstruction. This is an
    allocation, not a measured physical split. Its timing and repeatability diagnostics rest on a GPU-pulse
    calibration whose transfer to inference edges was not tested.
  - Part 2 compares energy predictions from three proxies (format-derived byte count, resident size, decode time) on
    this roster. It does not test which weights a token reads, and its words do not identify physical traffic.
  - Part 1 does not validate Part 2.
- Abstract sentence proposals (AB-1 to AB-4) and a denominators footnote (FN-1), from reviewer-fix A1.
- One conclusion skeleton, paragraphs C1 to C9.
  - Checker-pinned Part 1 sentences are kept by reference, not copied.
  - `{{FILL: P1-BY-CONCLUSION}}` keeps its manuscript id and gloss.
  - The rendering rules come from RL-201 §2.1–§2.3 and §4.6, RL-235 §3 and §4, RL-239, the frozen evaluator and
    Appendix C.
- The look sentences, per look, with in-by-date and out-by-date forms: cutoff 2026-12-14 23:59:59 PST (RUN_STATE item
  713), date test of RL-230 §3.4, and RL-240 for "control in, idle noise out". They are outside the conclusion, as
  RL-230 §3.1 requires.
- A "choices for Ed" list and an adoption checklist.

Every claim carries a section or ruling citation. The file has no result number.

## Round 4 (third Sol 6.2 review, CHANGES_REQUIRED; final, narrow round)

Lead, 2026-12-04 06:57 PST: fix exactly the MED and LOW findings of
`/Volumes/JW-EXT/scratch/sol-review-pr1004r3-1204/REPORT.md`, and nothing else. After this round the lead checks the
delta directly. Line numbers are `intro-conclusion-scaffold.md` at `42bbea906` (before) and at this round's head
(after).

| Finding | Before | After | Change |
|---|---|---|---|
| 1 MED, C5 rule 4 awaited a ruling | 330; checklist 591; legend 52; this report 69 | 333–339; checklist 603–605; legend removed; this report "Points" item 1 | The lead's ruling: no H1 word for any model at that boundary, `H1 requires complete fit cells` verbatim, computed points descriptive only, and the branch recorded as unreached because the released analysis has H1 answers at every boundary. No `NEEDS RULING` marker remains. |
| 2 MED, proxy wording and pre-comparison separation | table 67, 71; A.5 128–130; A.7 156; B note 182; B.1 185–188; AB-3 257; C1 281–285; C7 380–385 | table 68, 72; A.5 129–131; A.7 156; B note 182; B.1 185–189; AB-3 258; C1 282–286; C7 390–397 | The proxy is "a format-derived byte count per decode pass", calculated from the model files, never "bytes the model reads". The gap between byte count and resident size is given as the reason to look at the MoE models. Whether the fitted predictions separate is left to the recorded comparisons. |
| 3 MED, two placements for the RL-239 slot | C5 rule 6, 340–343; C7-R 387–396 | C5 rule 6, 345–352; C7-R 398–407 | C5 rule 6 holds both RL-239 templates verbatim, each with `P1-BY-AR-MISSES` once, in place, and nothing appended. The precedence reading describes the result only when both directional failures hold. C7-R follows C5's rails and DC-input scope and adds no second copy. |
| 4 MED, C4 offered a checker edit | C4 309–311; checklist item 2, 566–567 | C4 310–314; checklist item 2, 578–580 | The registered sentence stays verbatim and its checker is not edited. A drafted clarification follows as the next sentence. A change to the registered sentence needs a wording ruling first. |
| 5 LOW, the two reads conflated | A.6 140–146; B.6 224–230; AB-3 257; C6 371–373; choice O 536–538; table 72 | A.6 140–146; B.6 224–231; AB-3 258; C6 380–383; choice O 547–550; table 73 | The reads are named in order: first the thermal timing relative to request ends, which motivated the pass-2 window, then the per-request decode durations. Neither opened an energy or power field (RL-201 §3.2). |
| 6 LOW, S-8 pointer predated RL-241 | 442 | 451–453 | RL-241's replacement fourth sentence of S-8 is given beside the pointer. No other word of S-8 changes. |

Consequential edits only: the header and sources cite the ruling log at `a3146cc11` (RL-241) and the third review.
Word counts are A 899 and B 896.

## Round 3 (second Sol 6.2 review, CHANGES_REQUIRED; RL-240)

Lead, 2026-12-04 04:23 PST. Review: `/Volumes/JW-EXT/scratch/sol-review-pr1004r2-1204/REPORT.md`. Ruling: RL-240 at
`80b0b0b06`.

| Finding | Change |
|---|---|
| 1 HIGH, prediction read as "which weights a token reads" | Both openings, A.3/B.3, A.5/B.5, C1, C7, the §0 framing table and AB-3 now say Part 2 compares energy predictions from three proxies (format-derived byte count, resident size, decode time) on this roster, using model and runtime information beyond the records. B.1 names only the bytes-versus-resident separation and leaves the time line to the recorded comparisons. §0 limit 2 records RL-239 item 1's case: `active` can print when only the time line overlaps. T2's "by Bytes Read" became "Across Models"; T4 was reworded; a title constraint was added. |
| 2 MED, a computed point alone does not yield a word | Words only where a computed point and the frozen fit lines both exist (A.5, B.5, §0, C5 rule 1). W6 is limited to its ruled pass statuses. C5 rule 4 covers the missing-fit-lines state from the frozen evaluator (`H1 requires complete fit cells`); no ruled branch describes it, so it is marked NEEDS RULING. |
| 3 MED, C5 and C7 conflict | Both answer branches of C7-R use RL-239's text verbatim with `P1-BY-AR-MISSES` and miss signs, and each says the answer records one line's failure, not the named line's success. The BY-LABEL-1 no-real-case clause is confined to the end of §7.5's H1 words paragraph under RL-201 §2.3's condition (C5 rule 5). C5 rule 7 and both candidates carry RL-239 item 3's "fit-point uncertainty only". |
| 4 MED, chronology | The fit-and-commit sequence is stated (factors released, lines fitted, then committed), and B.6 now says the estimator was registered in advance, not the lines. The public per-stage timestamps are in A.6, B.6, AB-3, C6 and choice O. "No energy or power field" is attached to the diagnostic read. C6 keeps both of RL-201 §3.1's push-evidence limits. |
| 5 MED, instrument and portability language | Part 1 is described by "timing and repeatability diagnostics for the reconstruction, on the reported scale" in A.4, B.4, C2 and C7, with the untested calibration transfer and the unchecked split beside them. B.4 uses A.4's numerator and comparator and the recomputation's coverage limit. C9's calibration "supports a conditional edge allowance". |
| 6 LOW, failed-read metadata | The failed-read row adds the date and the out-of-release statement for the affected look only. |
| RL-240 | Section 5 gains the "idle noise alone out" form verbatim, a state row, and items (a) to (c): no idle-derived figure, S-3's design clauses only, and the read event named "read, not in this release". `‹NEEDS RULING›` there is replaced by RL-240. |
| Lead item 3 | Choice I marks A as recommended and keeps B, whose framing of Part 1 as a precondition for Part 2 is removed. |

The round-2 review judged round-1 findings 1–4, 6 and 7 only partly closed by round 2. The round-2 table below records
what round 2 changed, not closure.

## Round 2 (Sol 6.2 review of PR #1004, CHANGES_REQUIRED; RL-239)

| Finding | Change |
|---|---|
| HIGH-1, mechanism language | The mechanism endings were removed ("sets", "deciding test", "decide between", the sparse-model conditional). Part 2 is framed as predictive compatibility of frozen lines on this roster. C5 rule 4 and C7-R use RL-239's replacement texts, the precedence rule and `{{FILL: P1-BY-AR-MISSES}}`; all stay conditional. "Fit-cell endpoint envelope (registered term: prediction interval)" is introduced once. Checklist item 6 no longer asserts that the candidates are clean, and item 7 lists the overstatements to keep out. |
| HIGH-2, assignment is not a physical split | C1, C2, A.3/A.4 and B.3/B.4 use "assigned under the held-average reconstruction". C2 is new text for P:1967–1970 that leads into the pinned replication clause, which is kept verbatim. C9 states the prerequisites for another counter: known record support, phase timestamps on a mapped clock, a timing calibration, enough support and repeats. T4 now says "Assigning and Predicting". |
| MED-3, ordering | RL-201 §3.1's wording: fitted on the released fit set and committed before any held-out energy was unblinded. The Llama-3.3-70B timing exception is beside it, with no energy or power field read, the pass-2 thermal window and the public stage timestamps. The twin matches "under a registered comparison bar". C6 gives the push-log evidence and its limits. |
| MED-4, floors | Detection floor = registered session-specific decision threshold, not a bound. Dominance ratios = point diagnostics comparing the timing-widened floor with the point floor. A.R says the shared-sign replays blocked the branch-A statement. The recomputation checks core arithmetic from recorded inputs, with limited coverage. |
| MED-5, boundaries | Rails, battery-adjusted DC input (meter plus battery term), and the rest as a derived residual. Kept distinct from §6.8's whole-machine replication line. |
| MED-6, no-word and family size | "Where a model has a point" throughout. C5 rule 2 carries the W6 "no word" path and RL-201 §2.1's family-size sentence. It stays separate from the boundary-level no-answer form (A4). |
| MED-7, looks | The table is per look, and every "in" row says the records are not in this release. Failed-read forms name only the affected look. The §9 sentence prints if and only if the control is in. The §6-move heading review is in checklist item 4. The "control in, idle noise out" sentence is drafted and marked NEEDS RULING. |
| MED-8 and lead answer (4), superlatives | "First", "cheapest" and "commodity" are dropped. Choice F records the lead's decision. |
| LOW-9, wording | "In this study, by cross-model prediction"; "these power records"; prefill and decode described as a single-request account; "the 42-token prefill of the decode workload"; "the reported phases". |
| LOW-10, adoption base | Checklist item 3: resolve every locator and pinned clause against the actual adoption base, regenerate the fill index there, and wait for `P1-BY-AR-MISSES` (PR #994). RL-237 is cited for any multiplicity sentence. |
| A1 (`P1-REVIEW-FIXES.md`) | Section 3: abstract proposals AB-1 to AB-4 under M1, M4 and P1, and footnote FN-1 on denominators. The three systems-review §5 sentences are replaced in C2 and C9 or left to the Part 2 writer's region, and none is restated. |

## Points for the lead and Ed

1. **Settled in round 4, a boundary whose frozen fit lines do not exist.** By the lead's ruling, scaffold C5 rule 4
   says: print no H1 word for any model at that boundary; give `H1 requires complete fit cells` verbatim; report
   computed points descriptively only. The branch was not reached, because the released analysis has H1 answers at
   every boundary (lead). No `NEEDS RULING` marker remains in the scaffold.
2. **Settled earlier:** "control in, idle noise out" by RL-240; the ordering sentence and "first" by the lead in
   round 2 (choices O and F); candidate A as the base by the lead in round 3 (choice I).
3. **Strings the fill checkers pin in Ed's regions.** `fill_check_b6.py` `S8_NEW` pins two §1.3 item-2 strings and the
   §11 replication clause. `fill_check_b5.py` pins the §11 9.D and 9.C sentences. Each must appear exactly once,
   verbatim. Rewording one needs a wording ruling before its checker changes; a clarification goes in an adjacent
   sentence (scaffold C4).
4. **Chronology.** RL-47 A-1 (RLD:2056–2069) requires the §1.2 chronology paragraph to survive in substance, and Ed's
   introduction and conclusion need their own dated clause.
5. **RL-239's timing.** RL-239 was ruled after its author read the stage-2 outputs. It changes no decision rule, but
   an adopted sentence must not say every printed branch text was fixed before unblinding (checklist item 6).
6. **Main has moved.** PR #991 merged as `cf0691f54` after this scaffold's base. The writer did not open `paper1.md`
   there. Every `P:` locator refers to `1e77a4f71` and must be re-resolved at adoption (checklist item 3).

## Blind status and sources

- **Blind to:** every BYTES held-out value, fit-set energy and fitted line, and every look output.
- **Read:** `paper1.md` at `1e77a4f71` (including Part 1's released §5.7 and §6.4), the ruling log at `a3146cc11`
  (RL-7, RL-8, RL-9, RL-47 A-1, RL-201 §§0–5, RL-230 §3, RL-235, RL-237, RL-239 to RL-241), the frozen evaluator's
  `evaluate` function (`joulewise/bytes_analysis.py` at `8a5496581`, code only), RUN_STATE items 256b, 710, 711 and
  713, `docs/bytes/TIER-CALL.md`, PR #948 and PR #991 metadata, the design note, the gap survey, all three PR #1004
  reviews, the lead's round-4 instructions, `P1-REVIEW-FIXES.md`, section 5 of the three simulated reviews, and commit `569591e5`'s metadata.
- **RL-239's author** had read the released BYTES outputs and says so. Every Part 2 sentence here stays conditional.
  RL-240's author had read neither look. That the released analysis has H1 answers at every boundary was supplied by
  the lead in round 4; the writer did not read the release.
- **Fill checkers:** only the pinned-string lists of `fill_check_b5.py` and `fill_check_b6.py` were read. Neither
  checker was run.
- **Not opened:** `paper1.md` at `cf0691f54`, anything under `docs/bytes/stage1/`, any custody, energy, transcript,
  key or sealed source, and any `stream.jsonl` or `events.jsonl`.

## Verification

- Word counts per candidate, with citation and reserved markers stripped, from a script in the seat directory: A 899;
  B 785 plus the shared contributions list of 111, 896.
- No `D-nnn` token, which `tests/test_docs_freshness.py` resolves across `docs/**/*.md`.
- No energy value or interval.
- FILL ids: the manuscript's `P1-BY-CONCLUSION` and RL-239's `P1-BY-AR-MISSES` only.
- Every RLD line cited was re-checked at `a3146cc11`; the log only appended after `f331fa3a5` (and after
  `80b0b0b06`), so earlier line numbers are unchanged.
- Local test: the two decision-reference tests of `tests/test_docs_freshness.py`, OK. Hosted CI runs the rest.

## Worktree note

This seat's clone pointed its object alternates at a path that the process may not read. Git could not resolve HEAD.
The alternates file was left untouched; it is a sensitive file and is backed up in the seat directory. Instead,
`main` and the ruling branch were fetched into the clone's own object store as a partial clone (`blob:none`, depth
300), with `remote.origin.promisor` set in the clone's `.git/config`. No other repository or worktree was changed.
