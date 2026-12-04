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

## Round 3 (2026-12-04, after the Sol 6.2 review of 04:40 PST)

Same branch, PR #999, full tier. Review: `/Volumes/JW-EXT/scratch/sol-review-pr999-1204/REPORT.md`
(CHANGES_REQUIRED, 7 findings). Rulings are cited at `a3146cc11`, whose first 29,548 lines are byte-identical to
`492c636b3`, so every earlier `RLD:` line still holds. Line numbers are at the round-3 head.

**Integration (finding 4).** Main at `59645c059` (PR #991) is merged into the branch by a merge commit, not
rebased. The branch was already pushed at `abb2ea879`, and pushing a rebase would need a force push, which the
standing rules forbid. The merged tree is byte-identical to the tree of a local rebase made first. The only conflict
was `fill_index.md`, a generated file, resolved by regenerating it (`67 48 60 52`). `RUN_STATE.md` and
`TASK_QUEUE.md` equal `main`'s.

| Finding | What changed |
|---|---|
| 1 HIGH, RL-240 | `OUTLOOK-INCLUSION-SHELLS.md`: a state row "Control in, idle noise out (RL-240)" (§1, line 38); RL-240's sentence verbatim as S-7's "idle noise alone out" form (§2.4, 114–119); S-3's design clauses without values (§2.2, 69–74); S-5 cut to its sentences with no idle-noise value (§2.3, 89–100); the control table without its two idle-noise columns or C5, and no noise table (§5); both read events, with idle noise "read, not in this release" (§4, 155–162); and two pre-print checks: S-7's facts, and no idle-noise figure (§7, 220–228). `paper1.md`: RL-240 pointers at §5.6 (716–721), §10 (2148–2151) and `P1-AVAIL` (2221–2224). |
| 2 HIGH, BY-BLIND-1 | The 27 October read (thermal timing relative to request ends, by an operations agent; it motivated the pass-2 window) and the 28 October read (each science request's decode duration, by a structural check that window required, then public) are stated apart in §5.8 (799–807), the §8 lead (1716–1722), §5.5 (699) and Table E1. Both say the estimator and manifest predate both reads and did not change, and that the pass-2 window decides which runs count. E2 gives the second read its own row, labelled per-request timing, with RL-45's coarse stage timing (public for every session; readership unknown) beside it. §8.3 is unchanged and is the pointer for RL-45. |
| 3 MED, chronology | Table E2 (2482–2574) is now 27 dated rows plus the group row, in Pacific time. Rulings and entries are separate rows: BY-AGREE-1 (stopped and ruled 11 Nov; entered `8c165af3f` 07:33, merged `d7098081d` 11:57:57 on 12 Nov, before event A) and BY-LABEL-1 (RL-92, 12 Nov, before the commitment; row committed 22 Nov `346d5ec60`, restored `54709c97a`, amended `27485be5f`; landed 24 Nov `35ef91504`). Known-bytes has four rows: revision (`53bcceeac`, 30 Oct 22:04 PDT); run (23:21 to 00:38 PDT); the two post-data corrections (lag count; GPU edge bound), disposed 31 Oct and entered as Part B on 11 Nov (`5bbc07c65`, source: the reading rule at `d7098081d`, landing header item 3); and the post-outcome acceptance (RL-44). The replication has four rows: DLE-2 adopted 6 Nov, the 7 Nov audit `07b9f704b`, the post-release choices of 10 Nov (RL-6 (b), RL-25) and the 13 Nov entry `35b94bca5`. New rows: both releases (8 Nov 11:17; 13 Nov 18:54:56), and the stage-2 sequence of 3 Dec, ending with event B (masked rows and blinded agreement 00:38; factors released inside custody 00:38:54; analysis and twin 02:38 and 04:09; hold 04:09). A comment drafts the RL-239 row for when PR #1005 lands (2568–2574). FACT T04 cites every row. |
| 4 MED, gate evidence | Main merged (above); ledger rows 2 and 3 move to the new head after CI. |
| 5 MED, peer conflicts | See below. |
| 6 LOW | S-8's fourth sentence is RL-241's, "The check was designed for one planned test and not as a thermal characterization.", and no other word changes (checked sentence by sentence against RLD:28767). Figure 3's SVG title and `aria-label` are "Registered rotation, schematic"; only that SVG changes. |
| 7 LOW | The `P1-DEV-LIST` description and `build_fill_index.py`'s source note say DLE-0 through DLE-14. The ID is unchanged. `fill_index.md` is regenerated. No code pins the description: `fill_coverage_b5.py` matches by ID, and its TSV reads a pinned paper blob. |

**Peer PRs (finding 5), by `git merge-tree` against the round-3 head.**
- PR #997 and PR #1004 merge cleanly.
- PR #1005 conflicts only in `fill_index.md`; regenerate it.
- PR #998 conflicts in `fill_index.md` and in two `paper1.md` hunks. Resolution, tested in scratch:
  - **§1.2**, one line on each side. Keep this PR's line, and insert #998's clause ("On 4 December 2026, by a seat
    that had read no BYTES result, Section 4 was condensed … until they are run on released data.") just before
    "Each block's energies stayed hidden". Both provenance clauses then print, and the closing sentence is this
    PR's.
  - **§5.8 and §6.** Keep this PR's §5.8 with its FACT T01 comment, then #998's heading "## 6. Results I: phase
    allocation, operational floors and model contrasts".

  The resolved file passes `check_markdown.py`: 29 tables, 0 broken rows. Its one "missing image" is
  `../figures/fig4_edge_excursions.svg`, which resolves only from the paper's own directory. If #998 lands
  first, rerun `figures/build_figures.py`: both PRs edit it, and git merges them cleanly.

**Drafted, for the research lead.** RL-240 rules the content; these are this seat's wordings and are marked
**drafted** in the shells file:
- S-3's design-only sentence;
- which S-5 sentences are cut;
- C5 is treated as idle-derived: RL-187 §3.7's dose rule is set by the 10 s idle-noise floor (RLD:23889);
- the §4 idle-noise read sentence around the ruled phrase.

The Figure 3 title follows the other figures' titles, with no final period.

**Checks, round 3.**
- `check_markdown.py`: `paper1.md` 27 tables, 0 broken rows, 0 hard defects; shells file 0 hard defects.
- `build_paper.py`: exit 0.
- `build_figures.py`: exit 0; only `fig_p1_session_ledger.svg` changed.
- `build_fill_index.py`: `67 48 60 52`, the same as `main`'s.
- FILL markers: 49, equal to `main`'s except the `P1-DEV-LIST` description. Branch markers: 38, equal to
  `main`'s.
- The §8.3 figure "27.1 h" and "1 h 46 min" is unchanged.
- `git diff --check`: clean.

**Round 3, second integration.** While CI ran on `8d20f6a04`, three PRs merged into `main`: #995, #996 and #1001
(`559a40bc7`). GitHub then reported this PR as conflicting, again only in the generated `fill_index.md`.
- `main` is merged in again by a merge commit, and the index is regenerated (`67 48 60 52`). `paper1.md` merges
  cleanly, and none of `main`'s hunks touches this PR's sections.
- PR #995 brought RL-237 (2026-12-04 02:12 PST, after the release) and its row in the new post-release log
  `docs/bytes/DEVIATION-LOG.md`. Table E2 gains a row for it after event B (claim only: no estimate or outcome word
  changes), and the group row names that log. Table E2 now has 28 dated rows. The drafted RL-239 row follows the
  RL-237 row.
- CI ran again on the new head; its run and result are in the PR body.

## Round 4 (2026-12-04, after the second Sol 6.2 review and RL-244)

Same branch, PR #999, full tier. Review: `/Volumes/JW-EXT/scratch/sol-review-pr999r2-1204/REPORT.md`
(CHANGES_REQUIRED, 9 findings). The lead's round-4 order applies RL-243's replacement text (audit `3c04907f3`,
from RLD:29694) except where RL-244 (audit `7cb3950a8`, RLD:29942-30178) governs the outlook shells. Rulings are
cited at `7cb3950a8`. Its first 29,940 lines are byte-identical to `3c04907f3`, and its first 29,675 to
`a3146cc11`, so every earlier `RLD:` line holds. Line numbers below are at the round-4 head.

**Integration (finding 8).** `main` at `dae9e620a` (PR #1004, #1000, #993, #1002, #1009) is merged in by a merge
commit, not rebased. It merged cleanly, and `fill_index.md` regenerates byte-identical (`67 48 60 52`).
- PR #1011 ("apply RL-243 amendments on main") is still open. The round-4 order says it is on `main`; it is not.
- This branch therefore applies #1011's five `paper1.md` hunks byte for byte, with `git apply` of #1011's own diff:
  introduction :62, §5.6 :743 and footnote :745, Table 7 :1381, and §7.3 :1511. Both sides then make the same
  change, so they merge cleanly whichever lands first.
- #1011's deviation-log rows and scaffold edit stay in #1011.
- `scripts/paper1_rulings_pin.txt` moves to `7cb3950a8` through the checker's `--refresh-rulings-pin`, which checks
  that the history is append-only. #1011 moves the same line to `3c04907f3`, so whichever lands second has a one-line
  conflict. Take `7cb3950a8`, which descends from it.
- `RUN_STATE.md` and `TASK_QUEUE.md` equal `main`'s.

| Finding | What changed |
|---|---|
| 1 HIGH, the control-in branch | Followed RL-244, not RL-243, as the lead ordered. RL-244 retires RL-240's state, case H, case E and separate cutoffs (RLD:30122-30124). The control in forces idle noise in (RLD:30082), so no limit is cut: S-5's C5 sentence prints as ruled whenever C5 says so, and the control table keeps its idle-noise columns (shells §2.3, §5). The RL-240 row, its sentence, the S-3 design-only clause and the S-5 cut lists are removed. The later-version sentence of RL-243 (RLD:29840) is kept for a late look, beside RL-230's form for a look read after the print (shells §6). |
| 2 HIGH, selection | Shells §1 is RL-244 §B.1 verbatim: one test, one cutoff, read once after it with the four commands of RLD:30008-30026, with no NO DECISION state. Also there: the three outputs that go to the research lead; the cutoff-move rule (RLD:30032, building on RL-243 decision 1); and §B.2's removed-record rule, under which no "decided by date" sentence prints. §1.1 is §B.3's five states, with its "to me, with no form" list. §1.2 lists the lawful pairs (RLD:30081-30087) and the text each puts in Section 10, the supplement, Section 9 and the read list. Shells §2.4 gives §B.4's openings and N, L, W and F sentences verbatim, with W's fourth fill, the placement rule, and "collected" with its count check. |
| 3 HIGH, host phrase | "by its public host label" is gone from S-1, the neither-in opening and `paper1.md` §10 (:2206). They print the lead's marker ⟨HOST: "the same laptop" \| "a laptop of the same model", per the lead's token comparison (RL-243 decision 5)⟩. RL-243 decision 5 is quoted in shells §2.1, and the round-3 fallback paragraph and its sources are removed. `scripts/paper1_consistency.py` gains a `pending-marker` warning for a typed ⟨NAME: …⟩ marker in visible prose; untyped ⟨date⟩ slots and comments are not reported. A new test covers it, and a mutant that disables the rule fails that test. The checker reports the marker at :2206. |
| 4 MED, N1 | Shells §8 quotes RL-238 item 7 as RL-243 replaces it: the four absent forms, their ending, and how a form is chosen. It also quotes item 11, the label. `paper1.md` §9 (:2095) carries the forms verbatim in a comment shell after the phase-attribution limitation. That site is provisional until the lead and PR #1008 name one (RL-243 puts N1's OUTSIDE sentence in Part 1's limitations, RLD:29888). The parenthesis "(N1: …)" is the registration's as merged on `main`, not copied from the open PR. Item 11's "registered before any N1 run" cannot be said with form (a); that case goes to the research lead. |
| 5 MED, event A | §5.6 "public on GitHub by 20:00:59 UTC" and the footnote's RL-243 sentences are applied with #1011's hunks. §7.3 (:1537): GitHub recorded the branch's creation with the commitment at 19:59:21 UTC, and the push of its empty child at 20:00:59 UTC. Table E1 (:2513) and Table E2 (:2558) give the review's wording, and E2 keeps 12:00:59 PST. The source comments at FACT T01, FACT T02, P1-RELEASE-BYTES, §7.3 and FACT T04 (19) cite RUN_STATE item 291b, RL-201c item 4 (RLD:29572) and RL-243 (RLD:29735). The commit metadata of `f50e80d16` (parent `569591e53`, 12:00:57 PST, an empty commit pushed so that `record-push` could read a push event) agrees. §7.2's manifest wording comes from #1011's hunk. |
| 6 MED, three departures and the ledger | §5.6 (:723) and §8.2 item 2 (:1847) each name three departures: the structural read, BY-BLIND-1, and the 3 December stage-1 search breach (Section 5.8); FACT H18 cites RL-235 §6. Table E2 splits r3 (05:49) and r4 (19:12) around the 16:53 audit (:2548-2550), and splits the 00:24 landing from RL-44's acceptance (request 17 at 00:28 PST, RLD:1757; part (c), RLD:1840) (:2554). §5.5 (:703) now says Table E2 gives the dated rows and groups the rest for the fill. Table E2 has 30 dated rows plus the group row, and FACT T04 is renumbered to match (push rows 19 and 29). |
| 7 MED, Part 2 wording | The intro's "may then depend" and §7.3's RL-237 sentences come in byte-identical with #1011. The E2 RL-237 row (:2569) takes the review's event, rule and impact cells, with the RL-243 batch amendment of 10:20 PST in its record cell. The commented RL-239 row (:2639) now has two rows to print. The first is the five endings of 03:08 PST, its rule cell "The branch endings, written before the outcome (paper draft `037582d69`, 27 October 2026; …)". The second is RL-243's blind withdrawal of W3, at 10:20 PST. Their cells agree with RL-243's §7.5 disclosure and with #1005's deviation row. The branch texts W1, W2, W3, W5, A1 and A2, the §7.5 disclosure and the rest-boundary answer are #1005's lane and are left to it (its head `55ff920bd` still cites RL-239 at `f331fa3a5`). |
| 8 MED, gate | Integration above; ledger rows 2 and 3 move to the new head after CI. Rows 1 and 5 remain the gate review's. |
| 9 LOW, AI-use | "The researcher will write the introduction and conclusion for the submitted paper." (:2255). Table 11 (:2054) reads "that the researcher writes the introduction and conclusion". FACT D01 says when the present tense may return. |

**RL-244 §E's disclosure sentences.**
- §5.6 (:754) prints sentences 1 and 2 after one drafted sentence that names the looks. Sentence 2 prints only if
  step 4 passes at the lead's inclusion read. Sentence 3 waits in a comment until a read begins.
- `P1-AVAIL`'s fill-owner checklist (:2273) carries sentence 4 and the read-list rule (every read that began, with
  its date and one of three statuses).
- §8.1 (:1810) prints sentence 5 after one drafted sentence that names the code, beside the account of where agents
  ran. RL-244 places it "with the AI-use declaration in section 8", and §8.1 is the paper's account of how agents did
  the work. Before print the lead confirms from the A02 launch note that the seat ran under RL-244 §C.

**Drafted, for the research lead.** Each is marked **drafted** in the shells file or its source comment:
- the assembly of the pairs table, shells §1.2;
- the reading that the control-out opening does not bring S-6 with it;
- the read-list wording, shells §4 (RL-243 left "the §5.6 idle-noise read sentence" open);
- the two naming sentences before the RL-244 §E sentences in §5.6 and §8.1;
- "the positive control's read" in RL-243's later-version sentence;
- the N1 site and the label with form (a).

RL-9's pilot wording is still open (RL-243, RLD:29926). RL-244 closes "collected".

**Checks, round 4.**
- `paper1_consistency.py` at pin `7cb3950a8`: 0 errors and 17 warnings. The warnings are 15 from `main` plus the
  new `[P1-PACKWIDE]` slot from #1011's text and the HOST marker.
- `tests.test_paper1_consistency`: 17 tests pass. The new test fails with the rule disabled.
- `check_markdown.py`: 0 hard defects in both files.
- `build_paper.py`: exit 0, and the marker renders once.
- `build_fill_index.py`: `67 48 60 52`. The FILL-ID and branch-marker multisets equal `main`'s, and the index moves
  only by line numbers.
- Every blockquote in the shells file, and every RL-244 §E sentence and N1 form in `paper1.md`, is a substring of
  the ruling text after whitespace normalization. The exceptions are the drafted read list and the two ruled
  substitutions: S-4 with "collected", and S-8 with RL-241's sentence.
- `git diff --check`: clean.
- A slip, corrected before any push. The first local run of `tests.test_paper1_consistency` inherited this seat's
  exported `GIT_DIR`. Its CLI fixture therefore ran against the seat's private clone:
  - it committed the round-4 working tree there, as a local commit "Pin synthetic rulings" with the fixture's
    author;
  - it set four auto-maintenance keys in that clone's config.

  Nothing else was touched: the branch on GitHub, `main` and the worktree's own `.git` are unchanged. A soft reset
  undid the commit, the keys were removed, and the tests were rerun with `GIT_DIR` unset.

**Round 4, second integration.**
- `ci` run 47405092705 on `10983858d` passed on attempt 1: 20 of 20 jobs. Shards 1 to 6 ran 27,651 tests with 0
  failures, 0 errors and 220 skipped. `paper1-render` passed.
- During that run PR #1011 merged into `main` (`93c9a08a2`), and `main` is merged in again by a merge commit at
  `dee0a297b`. `paper1.md` merges with no change, because this branch already had #1011's hunks byte for byte.
- The only conflict was the predicted pin line. It keeps `7cb3950a8`, which descends from #1011's `3c04907f3`.
- The index regenerates byte-identical, and the checker reports 0 errors.
- CI on the resulting head is in the PR body.

## Round 5 (2026-12-04, after the third Sol 6.2 review and the lead's decisions of 13:35 PST)

A narrow round, under the lead's round-cap exception: MED findings only, converging, and the lead verifies the delta.
The review is `sol-review-pr999r3-1204` (Sol 6.2, high effort) at head `84b467962`, verdict CHANGES_REQUIRED, eight
findings. The lead's decisions govern where they differ from the review's suggestions.

**Integration.** `main` at `dc3783fd1` (PRs #997, #1006 and #1013; #1011 was already in) is merged by merge commit
`5ef255c4a`, not rebased. Only the generated `fill_index.md` conflicted. It is regenerated from the merged
manuscript, census `67 48 60 52`. `paper1.md` auto-merged.

### Gate review (ledger row 1)

Three independent reviews by a non-author, each with a lens that executes code (focused tests, the index generator,
the figure build and merge-tree runs), all Sol 6.2 at high effort:

| Review | Head reviewed | Verdict | Findings | Fixed in |
|---|---|---|---|---|
| `sol-review-pr999-1204` | `abb2ea879` | CHANGES_REQUIRED | 7 | Round 3 |
| `sol-review-pr999r2-1204` | `08735a9b8` | CHANGES_REQUIRED | 9 | Round 4 |
| `sol-review-pr999r3-1204` | `84b467962` | CHANGES_REQUIRED | 8 | Round 5, below |

The reports sit in the seat scratch directories named in the first column. The round-5 delta goes to the lead's own
check under the round-cap exception; that check is the lead's, and this report does not record its result.

### Dispositions (ledger row 5)

Rounds 3 and 4 above disposition the first two reviews' findings. The third review's:

| # | Finding | Disposition |
|---|---|---|
| 1 | MED: index conflict with current `main`; ledger rows 1 and 5 open | Fixed. `main` merged, the index regenerated, CI and the paper render rerun on the new head, and rows 1 and 5 cite this section |
| 2 | MED: Outlook routing omits N, overstates "no result", and drops the optional bracket path | Fixed. The §10 comment points to the shells' states table, names the openings, and gives N for an unread control. The pilot paragraph's last sentence is scoped, and says that included look measurements are descriptive; it is **drafted** and goes to the research lead with the section 10 draft. The shells carry RL-230 §3.7's optional S-8 path (chair's allowance, §4.7 check, supplement only), and separate S-8's three ruled public brackets from barred drift values |
| 3 | MED: draft asserts A02 copy-in and the ruleset record before their checks | Fixed by the lead's decision. Sentences 2 and 5 of RL-244 §E are visible staged markers, `STAGED-RULESET` in §5.6 and `STAGED-A02` in §8.1, each holding RL-244's exact text until the lead verifies step 4 and the A02 launch note |
| 4 | MED: N1 form (a) has no source for its parenthesis | Fixed by the lead's decision. The lead's visible marker `N1-FORM-A` stands at the N1 site, and no text is drafted. Form (a)'s parenthesis and item 11's label go to the research lead together; forms (b) to (d) keep the merged registration's parenthesis |
| 5 | LOW: E2 conflates request, ruling, correction and admission times | Fixed. The 10 November row names RL-6 (18:44) and RL-25 on decision request 5 (20:07). D5b reads "before 01:22:52 PST", bounded by the correction commit. The key-release row gives 00:38:54 PST as the admission commit's time. One difference from the review: RLD:9976 is RL-142's own heading, not a decision request, so 14:28 is labelled as the ruling's time |
| 6 | LOW: §8 opening and E4 overstate their sources | Fixed. §8's opening separates the stale GO, with which the courier sent normally, from the watchdog's parser hold that delayed discovery 2.5 days. E4's BYTES row names both digests and the indirect binding, as §5.6's note does |
| 7 | LOW: the cutoff shortcut omits RL-243 decision 1's safeguards | Fixed. Shells §1 quotes decision 1's item 5 whole and points to B23 §1.1's guarded lookup and step 5 |
| 8 | MED: Part 2 overlay deferred to #1005 | Deferred to PR #1005 by the lead's decision. No Part 2 region is edited here. #1005 still owes RL-243's W1 to W3 and A1 wording, the §7.5 disclosure and the rest answer before E2's two commented RL-239 rows are enabled |

No NIT was listed. Check 3's note on RL-241 needs no change: S-8's fourth sentence is RL-241's, byte for byte.

**Checks, round 5.**
- `paper1_consistency.py` at pin `7cb3950a8`: 0 errors and 28 warnings.
  - The merged tree has 25: `main`'s 23, less its generator-revision warning and one summary-number warning, plus
    this branch's HOST marker, its RL-201b warning and two summary-number warnings. `main`'s table-sequence warning
    becomes "skips 12 before 16" with this PR's Table 11.
  - The three new ones are the `STAGED-RULESET`, `STAGED-A02` and `N1-FORM-A` markers.
- `tests.test_paper1_consistency` and `tests.test_paper1_fill_sources`: 25 tests pass, run with `GIT_DIR` unset.
- `check_markdown.py`: 0 hard defects in both files. `build_paper.py`: exit 0, and each of the four markers renders
  once.
- `build_fill_index.py`: `67 48 60 52`. The FILL-ID and branch-marker multisets equal `main`'s.
- Every ruled quote added this round is a substring of the ruling text after whitespace normalization, and each
  staged marker holds RL-244's sentence exactly.
- `git diff --check`: clean. `RUN_STATE.md` and `TASK_QUEUE.md` equal `main`'s.
