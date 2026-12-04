# Paper 1 introduction and conclusion scaffold for Ed (gap survey task 1)

Writer: Opus 5.5, 2026-12-04. Deliverable: `docs/paper/paper1/drafts/intro-conclusion-scaffold.md` (new file). This PR
does not edit `paper1.md`, `RUN_STATE.md` or `TASK_QUEUE.md`.

## What it contains (after round 2)

- Two complete candidate introductions, A at 898 words and B at 894 with the shared contributions list, citation and
  reserved markers stripped. Candidate A opens with the measurement question. Candidate B opens with the
  mixture-of-experts models, where the bytes and resident lines predict furthest apart. Both use Ed's 22 November
  framing (PR #948): a test of what a laptop's roughly 0.1 s power records can support about request structure, at
  two scales.
  - Part 1 assigns energy to whole phases by time overlap under the held-average reconstruction. This is an
    allocation, not a measured physical split.
  - Part 2 tests, by cross-model prediction, which of three frozen lines predicts energy per decode forward pass.
    Its words are predictive comparisons on this roster, not identifications of physical traffic (RL-239).
- Abstract sentence proposals (AB-1 to AB-4) and a denominators footnote (FN-1), from reviewer-fix A1.
- One conclusion skeleton, paragraphs C1 to C9.
  - Checker-pinned Part 1 sentences are kept by reference, not copied.
  - `{{FILL: P1-BY-CONCLUSION}}` keeps its manuscript id and gloss.
  - The rendering rules come from RL-201 §2.1–§2.3 and §4.6, RL-235 §3 and §4, RL-239 and Appendix C.
- The look sentences, per look, with in-by-date and out-by-date forms: cutoff 2026-12-14 23:59:59 PST (RUN_STATE item
  713), date test of RL-230 §3.4. They are outside the conclusion, as RL-230 §3.1 requires.
- A "choices for Ed" list and an adoption checklist.

Every claim carries a section or ruling citation. The file has no result number.

## Round 2 (Sol 6.2 review of PR #1004, CHANGES_REQUIRED; RL-239)

| Finding | Change |
|---|---|
| HIGH-1, mechanism language | All mechanism wording is gone ("sets", "deciding test", "decide between", the sparse-model conditional). Part 2 is framed as predictive compatibility of frozen lines on this roster. C5 rule 4 and C7-R use RL-239's replacement texts, the precedence rule and `{{FILL: P1-BY-AR-MISSES}}`; all stay conditional. "Fit-cell endpoint envelope (registered term: prediction interval)" is introduced once. Checklist item 6 no longer asserts that the candidates are clean, and item 7 lists the overstatements to keep out. |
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

1. **NEEDS RULING: control in, idle noise out.** The scaffold drafts one sentence and three questions (section 5).
2. **The ordering sentence and "first".** Both are decided by the lead in round 2. Choices O and F record them.
3. **Strings the fill checkers pin in Ed's regions.** `fill_check_b6.py` `S8_NEW` pins two §1.3 item-2 strings and the
   §11 replication clause. `fill_check_b5.py` pins the §11 9.D and 9.C sentences. Each must appear exactly once, or
   the checker must change in the same PR.
4. **Chronology.** RL-47 A-1 (RLD:2056–2069) requires the §1.2 chronology paragraph to survive in substance, and Ed's
   introduction and conclusion need their own dated clause.
5. **RL-239's timing.** RL-239 was ruled after its author read the stage-2 outputs. It changes no decision rule, but
   an adopted sentence must not say every printed branch text was fixed before unblinding (checklist item 6).

## Blind status and sources

- **Blind to:** every BYTES held-out value, fit-set energy and fitted line, and every look output.
- **Read:** `paper1.md` at `1e77a4f71` (including Part 1's released §6.4), the ruling log at `f331fa3a5` (RL-7, RL-8,
  RL-9, RL-47 A-1, RL-201 §§0–5, RL-230 §3, RL-235, RL-237, RL-239), RUN_STATE items 256b, 710, 711 and 713,
  `docs/bytes/TIER-CALL.md`, PR #948 metadata and its design note, the gap survey, the PR #1004 review,
  `P1-REVIEW-FIXES.md`, section 5 of the three simulated reviews, and commit `569591e5`'s metadata.
- **RL-239's author** had read the released BYTES outputs and says so. Every Part 2 sentence here stays conditional.
- **Fill checkers:** only the pinned-string lists of `fill_check_b5.py` and `fill_check_b6.py` were read. Neither
  checker was run.
- **Not opened:** nothing under `docs/bytes/stage1/`, no custody, energy, transcript, key or sealed source, and no
  `stream.jsonl` or `events.jsonl`.

## Verification

- Word counts per candidate, with citation and reserved markers stripped, from a script in the seat directory: A 898;
  B 784 plus the shared contributions list of 110, 894.
- No `D-nnn` token, which `tests/test_docs_freshness.py` resolves across `docs/**/*.md`.
- No energy value or interval.
- FILL ids: the manuscript's `P1-BY-CONCLUSION` and RL-239's `P1-BY-AR-MISSES` only.
- Local test: the two decision-reference tests of `tests/test_docs_freshness.py`, OK. Hosted CI runs the rest.

## Worktree note

This seat's clone pointed its object alternates at a path that the process may not read. Git could not resolve HEAD.
The alternates file was left untouched; it is a sensitive file and is backed up in the seat directory. Instead,
`main` and the ruling branch were fetched into the clone's own object store as a partial clone (`blob:none`, depth
300), with `remote.origin.promisor` set in the clone's `.git/config`. No other repository or worktree was changed.
