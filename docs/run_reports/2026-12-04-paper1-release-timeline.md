# Paper 1: release timeline, bounded methods account and AI-use declaration, design-only outlook

Writer seat `op-p1-timeline-1204` (Claude Opus 5.5), gap-survey tasks 8, 9 and 6. Written 2026-12-04 01:20 PST
(`date`). Base: `main` at `e8ebbb1dd`, rebased onto `1e77a4f71` (RUN_STATE items 713 and 714 only; no paper file
changed). Line numbers: "base" is `paper1.md` at `e8ebbb1dd`, "head" is this branch.

## Result

- **Task 8.** The procedural chronology is replaced by an auditable timeline:
  - a new §5.8, "Release timeline: what could be read, and when";
  - a new Appendix E. It holds Table E1 (per block: registration and collection, analysis fixed before release,
    comparison coverage, recorded departures, release), Table E2 (deviation-ledger layout), Table E3 (attempt-ledger
    layout) and Table E4 (reader map: each results table → its record → second computation → further check);
  - the BYTES facts: commitment `569591e5` (pushed 2026-11-12T20:00:59Z); release `8a5496581` (pushed 2026-12-03
    10:29:38 PST); BY-AGREE-2 under RL-235 (4 of 268,086 fields under the old comparison program, none under the
    corrected one). No numeric result is filled.
- **Task 9.** §8 is bounded:
  - every §8.3 item is a dated observation, not a rate. The October review's judgments are attributed to that
    review, and the comparative claim about kinds of review waits for `P1-AUTO-CATCHES`;
  - a new §8.4 with Table 11 says, for 14 decisions and controls, who made or enforced each, whether a program
    enforced it, and which documented failure got past it;
  - a new "Declaration of AI use" section points to §8.1 for the model families (RUN_STATE item 256b E3);
  - the §8.3 figure "27.1 h → 1 h 46 min" is unchanged. It agrees with item 165.
- **Task 6.**
  - §10 now holds the design-only Outlook: RL-9's pilot-as-motivation with its limits in the same paragraph, and
    RL-230 S-7's first form verbatim (round 2 changed its host phrase at the lead's decision).
  - The inclusion shells for both optional looks are in the new `docs/paper/paper1/OUTLOOK-INCLUSION-SHELLS.md`. It
    holds the ruled S-1 to S-8 forms verbatim (round 2: two decided changes, marked), the §9 sentence, the §5.6/`P1-AVAIL` read-event sentences, the
    supplement shell and pre-print checks.
  - The file uses `‹›` slots, which the fill-index generator does not scan.
  - Comments at §5.6, §9, §10 and `P1-AVAIL` point to it.
  - The cutoff of RUN_STATE item 713 (2026-12-14 23:59:59 PST) is cited in the shells file and the §10 comment.

## Sections changed

| Section | Base lines | Head lines | Change |
|---|---|---|---|
| §1.2 Approach | 98–100 | 98–103 | Dated provenance clauses (RL-47 A-1), including this seat's; "energies stayed hidden" made per block; FACT H03 extended |
| §5.4 Figure 3 | 637, 643–648 | 640, 646–653 | Figure described as the plan, not a record; caption says cells are places; `P1-LEDGER` moved unchanged to Table E3 |
| §5.5 | 662–664, 682–689 | 667–671, 690–704 | Disclosed-repair definition dated per block; replication §17 and BYTES entries; `P1-DEV-LIST` moved unchanged to Table E2 |
| §5.6 | after 688 | 708–712 | Comment only (RL-230 §3.3 read-event shell pointer); body lines untouched |
| §5.8 (new) | — | 767–791 | Release timeline prose, FACT T01 |
| §6.7 | 1037 | 1087–1090 | Stale RL-52 comment brought current (comment only) |
| §8.1 | 1594, 1602 | 1647, 1655–1657 | Research lead named as an AI-run session; the section's bounds stated |
| §8.2 | 1694, 1701, 1703, 1722 | 1749–1750, 1757, 1759–1760, 1779 | Table 11 pointer; "blinding by custody" says custody was by rule on the analysis laptop; BY-AGREE-2 clause |
| §8.3 | 1740, 1763–1771, 1886–1888 | 1797–1800, 1823–1832, 1947–1951 | Dated-observation framing; review bullet attributed; lesson paragraph without comparison |
| §8.4 (new) | — | 1955–1993 | Table 11, FACT S9-14 |
| §9 | after 1897 | 2001–2003 | Comment holding RL-230's ruled §9 sentence for the "both in" state |
| §10 | 1963–1964 | 2069–2101 | Design-only Outlook, S-7 first form, FACT O01 |
| Declaration of AI use (new) | — | 2130–2146 | FACT D01 |
| Evidence and code availability | after 1996 | 2151–2156 | Fill-owner checklist comment for `P1-AVAIL` (no value) |
| Appendix E (new) | — | 2361–2447 | Tables E1–E4, FACT T02, T03 |

`fill_index.md` is regenerated (census unchanged: 73 occurrences, 52 in the paper, 65 IDs, 57 new; only locations
moved). The 53 `{{FILL: …}}` markers and 19 branch markers are byte-identical to the base as multisets.

## What I read, and what I did not

**Read.**
- `paper1.md` in the assigned ranges and their neighbours.
- The gap survey's REPORT and brief.
- The rulings file at `492c636b3` on `audit/2026-11-10-fable`: RL-7, RL-9, RL-47, RL-201, RL-230, RL-231, RL-235 and
  the lead notes.
- `paper-audit.md` on the same branch.
- RUN_STATE items cited in the FACT comments.
- `DEVIATION-LOG.md` and `REDERIVATION.md` headings.
- The `fill_check_b5.py` and `fill_check_b6.py` docstrings.
- The descriptive lines of `8a5496581:docs/bytes/stage2/RELEASE.md` that RL-235 quotes.
- The PR template and `scripts/check_gate_ledger.py`.

**Blind status.** Opened no custody, energy, power, meter, transcript, withheld, key, sealed, restricted or
registration-value data, nothing under `docs/bytes/stage1/`, and no stream or events file. No SSH. No held-out
number was sought.

**Programs run.**
- `build_fill_index.py`, `check_markdown.py`, `build_paper.py`.
- `figures/build_figures.py`, which draws schematics from code constants. Its output is not in this PR; see below.

## Left deliberately

- **Figure 3's generator.** Left out of round 1 to keep the PR light tier. Applied in round 2 at the lead's
  decision, making the PR full tier (see Round 2).
- **Lines owned by PR #991.** §5.6's body (base 700–712) and base 1578–1583 are untouched. `P1-RELEASE-BYTES`,
  `P1-BY-COMMIT` and `P1-BY-TWIN` are left to PR #991 and the fill.
- **Ledger rows.** No FILL slot is filled. Tables E2 and E3 are layouts with group rows only.
- **Ed's text.** The §11 conclusion and the introduction's argument are not rewritten. §1.2 gained only RL-47's
  dated provenance clauses and the per-block hiding sentence.
- **Ruled text.** No registered wording, estimator, threshold, population or ruled sentence was changed. RL-201 §2
  texts and RL-230 S-forms are reproduced verbatim where used, except the two changes the lead decided in round 2.

## Open questions for the research lead

1. **RL-235 §6 breach.** On 2026-12-03 one seat's log printed fit-set attribution-floor lines; no held-out number
   was read. §5.8 states the rule for project seats, not compliance, so it prints nothing false. Should the paper
   print the breach, and where (§5.8 or §8.3)?
2. **S-8 versus RL-230 §3.8.** S-8's ruled text uses "tripwire", which §3.8 forbids in the paper. Which governs?
   (Shells file §2.)
3. **RL-9 wording.** §10 describes the pilot's object as "work that an agent ran but did not record in its log",
   with the pilot's limits, and avoids "sabotage". Is that acceptable as RL-9's motivation sentence?
4. **"The same laptop" (S-1, S-7).** Confirm it from the host records, or both sentences say "a laptop of the same
   model" (RL-230 §3.6).
5. **S-7's "collected".** It presumes both looks' runs exist at print. If a look has not run by the cutoff, S-7
   needs another form.
6. **`P1-DEV-LIST`'s description.** It says DLE-0 to DLE-10, but the log runs to DLE-14 (2026-11-12 and 13, after
   the primary release). The slot text is kept unchanged, and the Table E2 comment flags it. Should the fill
   include them, and should §5.5 name them?
7. **Replication release time.** Table E1 prints the commit time of `66469ccf4` (18:54:56 PST), while GitHub's merge
   time (item 312) is 18:54:57. Which prints?
8. **§11 conclusion.** "the rules that protected it were mechanical" is broader than bounded §8, where custody on
   the analysis laptop and the reading rules are rules, not mechanisms. This is Ed's text; flagged only.
9. **Table numbering.** PR #997 adds a "Table 11" in §9; this PR adds "Table 11" in §8.4, which comes first in the
   document. Whichever merges second renumbers. In document order #997's table becomes Table 12.
10. **BYTES release time.** Table E1 prints the push time (10:29:38 PST) as RL-201 §4.1 directs. The record's commit
    time is 10:29:29 PST, which is noted in FACT T02.

## Checks

- `docs/paper/build/check_markdown.py docs/paper/paper1/paper1.md`: 27 tables checked, 0 broken rows, 0 hard
  defects, exit 0.
- `check_markdown.py docs/paper/paper1/OUTLOOK-INCLUSION-SHELLS.md`: 0 hard defects, exit 0.
- `docs/paper/build/build_paper.py docs/paper/paper1/paper1.md`: exit 0, wrote `docs/paper/build/out/draft-v1.html`.
- `docs/paper/paper1/build_fill_index.py`: `73 52 65 57`, unchanged from the base.

## Round 2 (2026-12-04, after the lead's decisions of 03:20 PST)

Same branch, PR #999, now **full tier**: `figures/build_figures.py` changed. Line numbers are at the round-2 head.

**The lead's decisions, applied.**
- **Table numbering.** This PR's §8.4 table stays Table 11; PR #997's becomes Table 12.
- **Figure 3.** The generator's title and cell text now say "planned place" (two string literals), and
  `fig_p1_session_ledger.svg` is regenerated; no other SVG changes. The caption is back to its round-1 ending.
- **The 3 December slip** is printed plainly and dated in §5.8 (head 770–805), in Table 11's custody row and in
  the event ledger. Sources: RL-235 §6 (RLD:29441-29446) and RUN_STATE item 696.
- **"tripwire".** RL-230 §3.8 (RLD:28776) names no replacement word, so S-8 now reads "The check was a check for one
  planned test". Every other word is kept, and a source comment cites RL-230 §3.6 S-8 and §3.8
  (`OUTLOOK-INCLUSION-SHELLS.md` §2.5).
- **"the same laptop".** Public labels name the measurement host but are not attached to the two looks' runs:
  - RUN_STATE item 296's pointer reads `host: MBP Mac15,9 (measurement Mac)` for that study's night;
  - items 181 and 570 put the supervisory agent, which checks the `ctl-01` spans, on the MacBook Pro;
  - items 213 and 261 put the primary block's campaign and the replication and BYTES loops on the MBP.

  S-1 and S-7 therefore say "the same measurement host (by its public host label)", in §10 (head 2096–2104) and in
  the shells file (§2.1, §2.4), with those sources.

**Reviewer fixes T1 and T2** (simulated statistics review, concern 5; systems review, "artifact usability").
- **T1, one event ledger.** Table E2 (head 2425–2462) replaces the deviation-ledger layout. It has 13 dated rows
  plus one group row that `P1-DEV-LIST` fills, with the slot text unchanged. Its columns are rule in force,
  affected sessions or code, what was seen when decided, approval or record, and impact on membership, estimate,
  interval or label. The rows are:
  - BY-BLIND-1;
  - the pass-2 thermal window;
  - the known-bytes rule's revision, admission and corrections;
  - the D5b read;
  - r3 and r4;
  - the replication's post-release print-path entries;
  - BY-AGREE-1;
  - event A;
  - BY-LABEL-1;
  - r2;
  - the 3 December search;
  - BY-AGREE-2;
  - event B.

  The caption and §5.8 use the lead's sentence, "held-out energies were masked and released in stages, with a
  disclosed precommitment timing exposure". The Llama-3.3-70B pass-1 durations are the ledger's first row. Source
  note: FACT T04.
- **T1, the two windows.** The pass-1 whole-member window and the pass-2 request-end window are spelled out in §7.2
  ("Thermal window by pass", head 1370–1382, FACT T05: RUN_STATE items 82 and 85, RL-44), and in the ledger with
  the matched-window lines.
- **T2, the §8 lead.** §8 now opens with the stale-verdict case and the timing side channel (head 1666–1678).
- **T2, the arming chronology.** The chronology table, its paragraph and FACT S9-02 moved byte for byte from §8.1 to
  Appendix E as Table E5 (head 2508–2543). §8.1 keeps a four-line summary (head 1749–1753).
- **T2, the replay.** "Evidence and code availability" gains a minimal replay that needs no released data (head
  2170–2183, FACT A01). `python3 -m unittest tests.independent_recompute.test_examples` runs 30 worked synthetic
  cases with expected outputs, using the standard library only. It was run on 2026-12-04 and passed: "Ran 30 tests
  in 0.158s / OK".
- **T2, coverage labels.** Table E4's caption now defines five coverage labels: compared, shared input,
  single-source, first-program-only and reader-verified. A family with zero compared rows is not counted as
  agreement.

**The other open questions, with the option chosen.**
- **3, RL-9 wording.** Kept as drafted.
- **5, S-7's "collected".** Kept. The §10 comment asks the lead to check it with the cutoff.
- **6, DLE-11 to DLE-14.** §5.5 now names them (head 685–687; FACT H09 cites their headings), and the ledger's
  group row covers DLE-0 to DLE-14. The `P1-DEV-LIST` slot text is unchanged.
- **7, replication release time.** No change needed: item 312's correction of 2026-11-13 20:04 PST rules the merge
  commit's own time, 18:54:56 PST (RL-146, RL-147 §4 item 2). FACT T02 now cites that ruling.
- **8, §11's "mechanical".** Left as is; it is Ed's text.
- **10, BYTES release time.** Push time kept (RL-201 §4.1).
- **11, §1.2.** Kept; rebased on main.

**Not done here.** The review asks to move the timing exception into the abstract or summary of design. The
abstract is Ed's, so this is left for the abstract seat.

**Checks, round 2.**
- `check_markdown.py`: 27 tables, 0 broken rows, 0 hard defects.
- `build_paper.py`: exit 0.
- `build_figures.py`: exit 0, run from the repository root; only `fig_p1_session_ledger.svg` changed.
- `build_fill_index.py`: `73 52 65 57`, unchanged.
- FILL (53) and branch (38, with END markers) multisets equal to `main`'s.
- `tests.independent_recompute.test_examples`: 30 OK. It is not a touched test; it was run once to verify the
  replay pointer.
