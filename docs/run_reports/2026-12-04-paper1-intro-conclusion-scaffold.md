# Paper 1 introduction and conclusion scaffold for Ed (gap survey task 1)

Writer: Opus 5.5, 2026-12-04. Deliverable: `docs/paper/paper1/drafts/intro-conclusion-scaffold.md` (new file). This PR
does not edit `paper1.md`, `RUN_STATE.md` or `TASK_QUEUE.md`.

## What it contains

- Two complete candidate introductions, each about 890 words without citation markers. Candidate A opens with the
  measurement question. Candidate B opens with the sparse-model stake. Both use Ed's 22 November framing (PR #948): a
  test of what a laptop's roughly 0.1 s power records can attribute to request structure, at two scales.
  - Part 1 divides whole phases by time-overlap assignment.
  - Part 2 tests sub-record structure by across-model prediction, with mixture-of-experts models as the deciding test.
- One conclusion skeleton, paragraphs C1 to C9.
  - Checker-pinned Part 1 sentences are kept by reference, not copied.
  - `{{FILL: P1-BY-CONCLUSION}}` keeps its manuscript id and gloss.
  - Rendering rules come from RL-201 §2.2 and §4.6, RL-235 §3 and §4, and Appendix C.
- The look sentences, with in-by-date and out-by-date variants: cutoff 2026-12-14 23:59:59 PST (RUN_STATE item 713),
  date test of RL-230 §3.4.
- A "choices for Ed" list (title, which introduction, the "first" claim, ordering wording, results preview, emphasis)
  and an adoption checklist.

Every claim carries a section or ruling citation. The file has no result number.

## Points for the lead and Ed

1. **The brief and RL-230 §3.1 conflict.** The brief asked for look sentences in the conclusion skeleton. RL-230 §3.1
   (RLD:28660) says the conclusion does not name the looks. The ruling governs. The variants are reserved in the
   scaffold's section 4 for the places RL-230 §3.3 assigns: §10, §9, §5.6 and `P1-AVAIL`, and a supplement.
2. **No ruled form for one state.** If the control is in by date and idle noise is out, RL-230 §3.6 S-7 has no
   sentence for that state. It would go to the research lead.
3. **The framing's ordering phrase.** "Predictions committed before held-out data were read" is inaccurate. One
   held-out model's decode durations were read before the commitment (BY-BLIND-1). The scaffold uses RL-201 §3.1's
   "before any held-out energy was unblinded".
4. **The "first" claim.** §2.1 already cites energy attribution to short code paths at a software counter's update
   interval (Hähnel et al. [19]). The scaffold recommends dropping "first" unless the related-work rewrite supports a
   narrowed form.
5. **Strings the fill checkers pin in Ed's regions.** `fill_check_b6.py` `S8_NEW` pins two §1.3 item-2 strings and the
   §11 replication clause. `fill_check_b5.py` pins the §11 9.D and 9.C sentences. Each must appear exactly once, or
   the checker must change in the same PR.
6. **Chronology.** RL-47 A-1 (RLD:2056–2069) requires the §1.2 chronology paragraph to survive in substance. Ed's
   introduction and conclusion need their own dated clause. The scaffold seat is asked to tell him so, and the
   adoption checklist does.

## Blind status and sources

- **Blind to:** every BYTES held-out value, fit-set energy and fitted line, and every look output.
- **Read:** `paper1.md` at `1e77a4f71` and the ruling log at `64a14f5de` (RL-7, RL-8, RL-9, RL-47 A-1, RL-201 §§0–5,
  RL-230 §3, RL-235). Also RUN_STATE items 256b, 710, 711 and 713, `docs/bytes/TIER-CALL.md`, PR #948 metadata and its
  design note, the gap survey, and commit `569591e5`'s metadata.
- **Fill checkers:** only the pinned-string lists of `fill_check_b5.py` and `fill_check_b6.py` were read. Neither
  checker was run.
- **Not opened:** nothing under `docs/bytes/stage1/`, no custody, energy, transcript, key or sealed source, and no
  `stream.jsonl` or `events.jsonl`.

## Verification

- Word counts per candidate, with citation and reserved markers stripped, from a script in the seat directory:
  - A: 891;
  - B: 787 plus the shared contributions list, about 895.
- No `D-nnn` token, which `tests/test_docs_freshness.py` resolves across `docs/**/*.md`.
- No energy value or interval.
- No FILL id other than the manuscript's `P1-BY-CONCLUSION`.
- Local test: `tests/test_docs_freshness.py`, decision-reference tests only (see the PR body). Hosted CI runs the rest.

## Worktree note

This seat's clone pointed its object alternates at a path that the process may not read. Git could not resolve HEAD.
The alternates file was left untouched; it is a sensitive file and is backed up in the seat directory. Instead,
`main` and the ruling branch were fetched into the clone's own object store as a partial clone (`blob:none`, depth
300), with `remote.origin.promisor` set in the clone's `.git/config`. No other repository or worktree was changed.
