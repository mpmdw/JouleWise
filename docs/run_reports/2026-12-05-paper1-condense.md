# Paper 1 condensation under RL-246, 2026-12-05

A Claude Opus 5.5 writer seat condensed Paper 1's main text under the research lead's ruling RL-246 (Mythos 5.2,
4 December 2026; `origin/audit/2026-11-10-fable`, RESEARCH-LEAD-DECISIONS.md lines 30578-30995, cited here as
RLD:n). The seat read no BYTES result. Part 2's result sentences stay `{{FILL: …}}` slots and BRANCH sets; the fill
is applied after this PR merges (RL-246 §4.2).

Branch `condense/2026-12-05-paper1`. Its first parent is PR #998's final head `42abbf402`, which RL-246 §4.2 makes
the condensation base, and `acc7498e4` merged main `41b4f9063` (PR #999, PR #1005 and PR #1016 included) cleanly.
"Base" below is `acc7498e4`'s `docs/paper/paper1/paper1.md` (4,023 lines, sha256
`d50003625f4961bc7a5c5234c7adb9a2e69bac2117cfd61ee11b6304622d41e1`). This PR therefore also carries PR #998's
commits. The lead closed PR #998 with a pointer to this PR on 5 December 2026.

**Round 2 (lead, 2026-12-05 02:40).** Main was merged again (`5756edaf1`, PR #1018), Appendix L was brought into
this file, and Section 7 was brought within its cap by moving its non-registered paragraphs to Appendix I. The
sections below describe the head after round 2; "Round 2" near the end lists what changed and why.

**Round 3 (lead, 2026-12-05 04:30).** The Sol 6.2 gate on `35bd39d07` asked for two changes, and the lead asked for
those two only: RL-246 §1.5's derived-figure label where the body first prints the derived figures, the §1.2 label on
the (j) paragraph, and supplement notes giving a printed source for seven values the gate's provenance scan could not
match. "Round 3" near the end lists them.

**Round 4 (lead, 2026-12-05 05:24).** Two items. Section 1 now says "a second implementation of the core arithmetic"
(RL-246 §4.3 (f)). Table 14's pulse-to-inference cell now prints Section 9's N1 sentences, a lead exception extending
§4.3 (k) to Table 14, and a new consistency rule fails if the two differ. "Round 4" near the end gives the detail.

**Round 5 (lead, 2026-12-05 07:24).** The Sol delta gate's two text items. Appendix H's opening paragraph no longer
names N1. The sentence listing the 30 replay cases moved to Appendix D, and the availability statement keeps a
pointer. "Round 5" near the end gives the detail. The census, the byte-identity proof and the checks below are at
the round-5 head.

## What I read

RL-246 in full (RLD:30578-30995), and the rulings it cites where a rule needed its source (RL-47 A-1, RL-50, RL-147
§8 and §10, RL-243 items 8 and 11, RL-245's OOS-ABS sentence). The base manuscript and its Part 1 values, which the
manuscript already prints. The code and tests of `fill_check_b5.py`, `fill_check_b6.py`, `licence_check_b5.py`,
`build_fill_index.py`, `scripts/paper1_consistency.py`, `docs/paper/build/` and `docs/analysis/b5/fill_coverage_b5.py`.
The N1 registration's §8 wording (`docs/registrations/n1_edge_v1.md`) for the (k) pointer. For Section 4.2's
definition of the clock-anchor timing bound: `joulewise/reduce.py:3236-3262`, `joulewise/detection_floor.py:125` and
the docstring at `joulewise/analysis_engine/inputs.py:4347-4361`. `docs/paper/build/paper_pdf.py`'s reference and
anchor handling. Public PR metadata (state
and head) of PRs #998, #999, #1005, #1008, #1012, #1016 and #1018, and public RUN_STATE text on main for N1's state.
The b5 ledger `docs/analysis/b5/rederivation.tsv`, through `fill_check_b5.py`, for Part 1 rows the paper already
prints. Nothing under custody, `night-*`, `campaign-out`, `docs/bytes/stage1/` or `bytes-release`. No BYTES record,
release file, renderer output or fill value. No discussion of PR #994 or PR #1014.

## What moved where (RL-246 §1.0 appendix map)

| Appendix | Holds (base lines) |
|---|---|
| A to D | Unchanged (base 3501-3753) |
| E | E.0: the chronology's standing-rule comment, Section 1.2's two paragraphs with their comments (base 101-124), and this condensation's clause; then former Section 5.8, the release timeline (base 1140-1189), and the existing Appendix E (base 3754-3762, 3763-4001) |
| F | Section 1.1's setting (68-84); Sections 3.2 to 3.4 in full (302-436); Section 4 in full: the chain and Table 12 (443-526), 4.1 to 4.8 (529-874), with former 4.4 as F.8.1 |
| G | Section 5 in full: 5.1 to 5.7 (879-1137) |
| H | Section 6 in full: 6 and 6.1 (1205-1328), 6.2 to 6.8 (1346-1781); former Section 6.9 "What Part 1 establishes" as H.9 (1783-1835, heading renumbered, with an anchor for E.0's dated reference; see flag 10); Part 1's exploratory block as H.10 (1850-1918); Table S10 as H.11 (new) |
| I | Section 7 in full: 7.1 to 7.5 (1923-2712) and Part 2's exploratory analyses (2726-2788) |
| J | Section 8 in full: the opening, 8.1 and 8.2 under their own headings (2791-2948), 8.3 in full as J.3 (2951-3109), 8.4 (3110-3111), and Table 11's eight other rows (3118-3123, 3129, 3131) |
| K | Section 9 in full (3153-3298) |
| L | PR #1018's Appendix L (RL-246 §7.4), from `docs/paper/paper1/drafts/appendix-L-operating-characteristics.md` at main, byte for byte except that each heading line has one more `#` (round 2; table below) |
| M | Not reserved: no look is in (RL-246 §1.0 item 4) |

The main text keeps Sections 1 to 11 with the subsection numbers RL-246 §1.0 item 3 names (RLD:30646). Base lines
not copied anywhere are the ones RL-246 replaces or cuts: the title (§6), the abstract (§2.1), Section 1.1's question
paragraph ((a)), Section 1.2's bullets, contributions 3 and 4 ((c) and the roadmap), Section 2 (rewritten to its
budget from the base's own claims), the old Section 5.7 and 6.7 headings ((f)), the two exploratory head sentences
(§2.4), the N1 marker, the conclusion's first paragraph and the sentence after it (§2.3 items 1 and 2), the
counter paragraph (§2.3 item 4), the automation sentence ((l)) and the 6.9 heading. `work/dispositions.txt` in the
seat's scratch lists each with its reason.

## The texts RL-246 §2 fixes, installed verbatim

- §2.1, the abstract: head lines 24-63 (paragraphs at 26, 28, 38 and the closing sentence). The Part 1 paragraph is b5's six fragment sites A1-A6 and the derived
  figures between them; the replication sentence is b6's pin. The Part 2 paragraph is RL-246's, then P1-ABS-PART2 and
  X5-ABS with three new slots (`P1-BY-X5-AR-rails`, `-dc`, for the lead's fill from `scripts/p1_explore.py
  x5-packwide`, not `bytes_fill.py`). The closing sentence on the agents is RL-246's.
- §2.2, the introduction's preview: head line 74, with the ⟨R-N1⟩ and ⟨R-P2⟩ markers left as instructions (N1's record
  is not on main: RUN_STATE at `a60ce9317` shows the registration merged and no span run).
- §2.3, the conclusion's first paragraph: head line 1090, keeping b6's pinned clause verbatim; the following
  "Here, phase energy means …" sentence is deleted (item 2); X5-CON follows P1-BY-CONCLUSION with the three X5 slots
  (item 3); the counter paragraph is RL-246's two sentences (item 4); the automation sentence is (l) (item 5).
- §2.4, the exploratory head: head line 906 in the six-analysis form, with the five-analysis form in a comment
  beside it (see flag 6). Part 1's block opens with RL-246's sentence (head line 568).
- §6, the title: "What a Laptop's Power Counters Can Resolve: Pre-registered, Blinded Measurements of LLM Inference
  Energy on One Apple M3 Max Laptop" (head line 20).

## The over-claim fixes (RL-246 §4.3), by their words

Each new wording occurs once in the file and each old wording nowhere in visible text (script check in the seat).

- (a) Section 1.1: the two sentences do not return; the motivation sentence is RL-246's.
- (b) Section 1.4 (head line 127): the per-token sentence replaced by RL-246's two sentences.
- (c) Contribution 3 is RL-246's; "What drives" is gone.
- (d) The "second case … follows the bytes" passage is replaced by the abstract's Part 2 paragraph.
- (e) Both targets were already replaced on main by PR #1005; the new wording is present once (Section 3.3).
- (f) Heading 5.7 and heading 6.7 renamed; Section 5.7's first paragraph is RL-246's; the abstract, Section 1 and
  Section 11 say "a second implementation of the core arithmetic". Pinned b5 templates whose prose still carries the
  words, left as RL-246 allows and listed here: "Section 6.2, load-correlated line", "Section 6.5, battery-assist and
  load-correlated lines", "Section 6.7, primary-block recomputation (RL-4 vii)" and "Table S8, comparator families"
  (all moved byte for byte into Appendix H). The code-availability paragraph names the program "the independent
  recomputation" (kept block; not in the sections (f) lists). b6 templates carry the words only inside labels.
- (g) The title (§6).
- (h) Section 10's counter sentence.
- (i) The "six separate statements" sentence is cut; the list in Appendix H.9 is introduced by RL-246's sentence.
- (j) The replication paragraph of Section 6.8. RL-246 says the lead changes the b6 template "in the same commit";
  I made that template change, code-only, in `fill_check_b6.py`'s `a_text`, because b6 reads custody and the lead
  could not otherwise land it in the same commit (flag 9). The template's literal parts match the new paragraph once.
- (k) The inserted-gap sentences are replaced by N1's form (b) with RL-243 item 11's label sentences, in the
  registration's wording (Section 9, "Pulse-to-inference transfer is untested").
- (l) Section 11's automation sentence. Table 11's "Partly mechanical, partly a rule" cell is unchanged.

## Desk items (RL-246 §7)

- §7.1 Table 19 (head line 501, Section 6.5): every value copied from where the paper prints it, with a source comment
  per row under the table; RL-246's under-table sentence; rows (a) and (b) are four new b5 sites rendered from the
  ledger rows that render Table 5 and the load-correlated line. Rows (c) and (d) are for the gate to compare with the
  b6-rendered text they copy.
- §7.3 Table 18's two DC-input columns (head line 600): Table 6's Primary whole-machine values and the rails' share
  (Table S10's row), with RL-246's caption text. The four §7.2 columns print "pending" until the lead's run.
- §7.2 and §7.5: placeholders as RL-246 says (Table 18's four columns; Figure 8's caption, head line 244).
- §7.4: Appendix L, built in PR #1018, is in this file from round 2 (head lines 4377-5330).

## Cold read of the main text

Before pushing, a fresh subagent read the condensed main text with a blinded brief. It saw the manuscript only:
the main text and the appendix passages its pointers reach, and no other file. It looked for contradictions, pointers
that miss, undefined terms, cut or duplicated text and editorial residue. In my own new prose I fixed:

- Section 3.2 ties the registered label "DC input at the USB-C port" to the meter-only reading and names net battery
  discharge the battery term. Table 18's caption ("from the meter alone, with no battery term") and the §2 texts'
  "DC input plus the battery term" now read consistently with it, and Table 18's column says "meter only".
- Section 3.3 prints the issued classes (RESOLVED at the rails, the GPU rail and the rest; valid at the DC input; Appendix
  F.3), not "positive … and valid", and points to Section 5.6 for stage 1.
- Section 4.2 defines the clock-anchor timing bound, which the abstract, the preview, Sections 4.5 and 6.3 and the
  conclusion use: the largest change in a run's assigned energy over the whole-trace move within ±m
  (`E_clock_anchor_shift_bound_j`, `joulewise/reduce.py:3246`, the floor source of `joulewise/detection_floor.py:125`).
- Table 12 points the descriptive estimates to Appendix H.5. Table 13's cell "Missing from this draft", #998's
  drafting note, reads "Not printed in this paper".
- Section 5.5 points the repairs to Appendices H.7 and I.5, and Section 5.6 names stage 1 and stage 2.
- The Part 1 block's pointer to H.10 names the keyed tables. Part 2's head sentence says where Part 1's three
  analyses are: Table 18 at the end of Part 1's results, enclosure and drift in H.10.
- Section 7.3's "never widened" appeared twice, in my sentence and in the kept multiplicity paragraph; I dropped it
  from mine.
- Section 8 glosses the research lead at first use. Section 9's floor-transfer sentence says where the registered
  assumption is quoted (Appendix K).

Left as they are, because the text is kept or moved bytes (RL-246 §1.0 item 2) or fixed by RL-246 §2; listed here
for the gate and the venue pass:

- Some pointers in kept or moved text now land on a short main section that points on:
  - Table 5's caption, to Section 4.8 and "quoted in Section 9";
  - Table 11's "(Section 8.3)" and "(Section 7.5)" cells;
  - Appendix C's "printed in Section 3.3" and "the paragraph of Section 7.5 beginning …".

  Each resolves in one more hop. The venue pass's renumbering commit is the place to re-point them.
- References to Sections 5.8 and 8.1 resolve to headings kept inside Appendices E and J, because numbers are keys
  (RL-246 §1.0 item 3). Section 8 in the main text therefore runs from its opening to 8.3.
- The conclusion keeps the base's sentence "we make no statement about which source limits these measurements"
  beside its next sentence's floor accounting, which is the base's own reconciliation of the two.
- These kept or fixed items stay too:
  - "single-source" in the fixed preview comes before its definition in Section 5.7;
  - b (timing bound; bytes per pass) and ρ (rails' share; a BYTES J/GB term) each have two meanings in kept text;
  - the registered §10 quotation names DIFFICULTY and R5;
  - a kept Table 11 cell says "seat";
  - Section 6.3's kept paragraph prints code identifiers;
  - Section 10's kept text says "that study's looks".
- Pending markers, keyed tables, Figure 8's placeholder and the ⟨HOST⟩ marker are intended until the lead's runs and
  the venue pass. Figure 8 prints before Figures 2 to 7 until the renumbering (8 → 2).

## Checker and tool changes in this PR

- `fill_check_b5.py`: `ABSTRACT_PART1` replaced by six sites A1-A6 (RL-246 §1.4), with `check_abstract_ranges`
  (A1, A2, A4 and A6 print the smallest and largest of the four named rows, also at print precision; A3 needs branch
  row 863 = B). A4 prints Table S1's medians at two decimals beside Table S1's four, so rows 731 and 767 alone may
  carry `sh4` and `sh2`; Table S1's stated comparisons are read at four decimals. That also makes the comparison
  check deterministic: with two formats it had picked one from a set, so its result depended on the hash seed.
  Four Table 19 sites (§7.1). No other template changed. Sites: 58 at base, 67 here.
- `fill_check_b6.py`: the (j) template, code-only (flag 9).
- `licence_check_b5.py`, in its own commit, which the lead may drop: RL-246 says the lead retires or re-keys this
  lint (RLD:30702). I re-keyed it minimally so that the brief's check reports like for like: an appendix subsection
  whose heading ends "(Section N.N)" keeps that home section, so each section-keyed rule reads the moved text as
  before and BYTES text in Appendix I stays out of Part 1's scope; and the meta-dominance exemption also accepts
  "statement, that" (RL-246 §2.2's wording). Self-test case added. Without this commit the lint reports six
  violations at this head: one of the base's two (G.7's p-value; the other, in the moved load-sensitivity line, drops
  out because H.5 is no longer read as Section 6.5), plus five that come only from its section keys: the two §4.8
  rules and the §6.4 rule no longer see Appendices F.12 and H.4, BYTES text in I.5 enters Part 1's scope, and the
  preview's comma form.
- `scripts/paper1_consistency.py`: a `table-s10` check that recomputes every Values cell of Table S10 from the cells it
  names and fails on a mismatch, also checking the quoted ranges, row 4's printed operands and Table 18's shares
  (RL-246 §1.5, RLD:30756); and an empty anchor `<a id="paper-section-N"></a>`, the form the PDF builder already
  links "Section N" to, counts as Section N's target, with a heading of the same number a duplicate as in the build
  (flag 10). Synthetic tests for both. On the base paper the new checker gives the base's own result (0 errors, 41
  warnings). Round 4 adds an `n1-form` check. Section 9's pulse-to-inference paragraph and Table 14's
  pulse-to-inference cell must print the same N1 sentences, from the first sentence that names N1 through the end of
  the label. The check fires only when both places exist. Its synthetic test covers a cell with another form, a stale
  cell and a dropped label, and fails with the check disabled. At the round-3 head `831a3c4b2` the check reports the
  stale cell as one error.
- `build_fill_index.py`: the three X5 slot ids route to the lead's X5 fill, not `bytes_fill.py`; test added;
  `fill_index.md` regenerated.
- `scripts/paper1_rulings_pin.txt`: advanced to `c7364113c`, the commit that adds RL-246, so the manuscript's RL-246
  cites resolve (the audit head is RL-248, `0059438a2`).

## Word census (RL-246 §3, by its stated rule)

| Section | Words by RL-246 §3 (tables excluded, comments stripped, slot markers as printed) | Slot-marker words | Pre-fill estimate (slot markers removed, each BRANCH set once at its longest) | Budget | Cap (+5%) | Pre-fill within cap |
|---|---|---|---|---|---|---|
| Abstract | 524 | 81 | 443 | 540 | 567 | yes |
| 1 | 1049 | 0 | 1049 | 1000 | 1050 | yes |
| 2 | 496 | 0 | 496 | 700 | 735 | yes |
| 3 | 764 | 40 | 724 | 750 | 788 | yes |
| 4 | 1574 | 0 | 1574 | 1500 | 1575 | yes |
| 5 | 945 | 0 | 945 | 900 | 945 | yes |
| 6 | 2823 | 0 | 2823 | 2700 | 2835 | yes |
| 7 | 3186 | 258 | 2285 | 2200 | 2310 | yes |
| 8 | 509 | 0 | 509 | 600 | 630 | yes |
| 9 | 688 | 0 | 688 | 700 | 735 | yes |
| 10 | 346 | 0 | 346 | 340 | 357 | yes |
| 11 | 680 | 100 | 580 | 700 | 735 | yes |
| Total | 13584 | | 12462 | 12630 | | |

The pre-fill estimate is what the counting rule gives before the fill: a slot counts at its filled length, unknown
here, so the column removes the slot markers, and each BRANCH set counts once at its longest member. Total pre-fill:
12,462 against RL-246's 12,630, before the Part 2 fill text and Section 7's slots; every section is within its
cap. Round 3 added 11 words to Section 1 (1,049 of 1,050) and 4 to Section 6 (2,823 of 2,835). Round 4 added 8
words to contribution 2 and cut 8 from the roadmap sentence, so Section 1 stays at 1,049.

**Section 7.** In round 1 it was 2,611 pre-fill words against a cap of 2,310. In round 2 (lead's item 2) every
paragraph of Section 7 that is not registered text, and that RL-246 §3's Section 7 row does not keep there, moved
whole to Appendix I, each to the head of the subsection that holds its full text, with a pointer:

| Paragraph (round-1 head line) | Words | Kind | Now |
|---|---|---|---|
| 7.1 "Part 2 asks a question across models …" (597) | 58 | writer's prose (round 1) | Appendix I.1, first paragraph |
| 7.1 "On dense models b is close to R …" (606) | 40 | writer's prose (round 1) | Appendix I.1, second paragraph |
| 7.2 "BYTES reports energy at three boundaries …" (610) | 38 | writer's prose (round 1) | Appendix I.2, first paragraph |
| 7.2 **Models.** paragraph, base lines 1962-1968 (612-617) | 92 | #1005's prose, base block | Appendix I.2, at its base position after base line 1961 |
| 7.2 "Every run is one fixed request …" (645) | 42 | writer's prose (round 1) | Appendix I.2, second paragraph |
| 7.5 **How the results are read.** "An H1 word names …" (678) | 91 | writer's prose (round 1) | Appendix I.5, first paragraph |
| Sum moved | 361 | | |

The pointers added are "Appendix I.1 gives the question in full." (7.1), "Appendix I.2 gives the three boundaries,
the models and how each was measured." (7.2), and "The reading of the words," at the head of Section 7.5's existing
pointer to Appendix I.5. Each moved paragraph occurs once in the file, verbatim. The writer's four round-1 summaries
now stand at the head of the appendix text they summarise; the cut is the venue pass's to make. What stays in
Section 7 that is not registered text is what RL-246 §3 keeps there: the three predictors and the registered
question (7.1), Table 7 with its caption (7.2), the fit and the bound (7.3, head line 662), the extension models'
sentence (7.4), the pointer to Appendix I.5 and the exploratory block's sentences for X3, X4 and X5.

Section 7 now counts 2,285 pre-fill words against its cap of 2,310. Round 2 also added nine words to it: the §2.4
head sentence now names Appendix L. RL-246 §8 item 3 still asks for Section 7's count after the fill, if a
registered branch takes it past 2,300 words.

## Byte-identity proof (RL-246 §3 rule 1)

`tools/assemble.py` builds the file from a plan of base line ranges and new text and logs every copied block;
`tools/verify.py` locates each block in the head and compares sha256 before and after, checks that every base line is
copied exactly once or listed with a reason, and counts the fixed sentence.

164 blocks copied from the base by the assembler; 154 have the same sha256 before and after; 10 differ, each by one edit named in the Edit column (a ruled edit, or from round 4 the lead's exception `k14`) and nowhere else.

Verifier output at the head:

```
blocks: 164; identical 154; edited 10 (edits: ['b', 'contrasts_license', 'explore', 'f', 'floors_mean', 'h', 'j', 'k', 'k14', 'six'])
base lines 4023: covered 3812, disposed 211
fixed sentence: main 7 file 16 (with comments: file 16 )
hex digests in main visible text: []
internal names in main visible text: {('seat', 'table'): 1, ('RL-243', 'prose'): 1}
numbers in main prose found nowhere else: ['1.3', '15,', '18,']
OK
```

The ten edits are nine ruled ones and the lead's exception `k14`:
- `b` (§4.3 (b)), `j` ((j)), `k` ((k)) and `h` ((h));
- `six` ((i)), which also gives two of the six verbatim printings #998 added the label;
- `floors_mean`, `contrasts_license` and `explore`, which give the other four of those printings the label
  (RL-246 §1.2, "Nowhere else", RLD:30700);
- from round 4, `f` ((f): contribution 2 gains "a second implementation of the core arithmetic" after its b6-pinned
  bold header);
- from round 4, `k14` (the lead's exception extending (k) to Table 14's pulse-to-inference cell, which now prints
  the same N1 sentences as `k`, from one constant in the seat's `tools/edits.py`).

The fixed phase-attribution sentence prints 7 times in the main
text and 16 in the file (RL-246 §1.2). The internal names left in main visible text are a Table 11 cell ("seat") and
Section 10's kept ⟨HOST⟩ marker ("RL-243"), both kept bytes. Numbers in main prose found in no table or appendix:
1.3, 15 and 18, a citation and reference metadata. Before round 3 the script also listed 0.59, 0.1, 90 and 128;
round 3's supplement notes now print each with its source.

**Appendix L (round 2).** `tools/assemble.py`'s `@@file` directive copies the drafts file whole and gives each heading
line one more `#`; `tools/check_files.py` reads the head at the logged lines, checks their sha256, undoes the one
transform and compares the result with the file as committed on main, byte for byte:

| Source file (at origin/main) | Lines | Heading lines shifted | Lines in head | sha256 before (source) | sha256 after (in head) | sha256 after, heading shift undone | Result |
|---|---|---|---|---|---|---|---|
| `docs/paper/paper1/drafts/appendix-L-operating-characteristics.md` | 954 | 27 | 4394-5347 | `27e2fd116f1f7294659ac75f93506a66fb5c6f76a5249247c197498c0d1c8a1f` | `c2280015af4f8307d08d57df52c04f9800209a62fe22e5eea3bd89cc41554fe9` | `27e2fd116f1f7294659ac75f93506a66fb5c6f76a5249247c197498c0d1c8a1f` | identical except the heading shift |

The six Section 7 paragraphs that moved in round 2 are one base block (the Models paragraph, in the per-block table
below as base lines 1962-1968) and five paragraphs of round-1 prose. Each occurs once in the head, verbatim, under
the appendix subsection named in the Section 7 table above.

Per-block table (base lines, destination stream, kind, edit, head lines, sha256 before and after):

| Base lines | Destination | Kind | Edit | Lines in head | sha256 before | sha256 after | Result |
|---|---|---|---|---|---|---|---|
| 1-19 | main | keep | — | 1-19 | `c539034189b09daa6094830a9a86c6b19aace76faf72059f0b45e05a280885e6` | `c539034189b09daa6094830a9a86c6b19aace76faf72059f0b45e05a280885e6` | identical |
| 21-23 | main | keep | — | 23-25 | `745a7afc34ba782458355fef11eaf1a87d3ef269e6212af4f05e260bb8f47316` | `745a7afc34ba782458355fef11eaf1a87d3ef269e6212af4f05e260bb8f47316` | identical |
| 53-60 | main | keep | — | 53-60 | `8b1e6a29427961879544c2c6ef1db24a6e6ee23d0dddfd806eb1e4b7b0b1f06e` | `8b1e6a29427961879544c2c6ef1db24a6e6ee23d0dddfd806eb1e4b7b0b1f06e` | identical |
| 61-65 | main | keep | — | 63-67 | `56eeec5977c21553ec1d248dc5bd328b547528531b4291fbeb11c3bfa14a613b` | `56eeec5977c21553ec1d248dc5bd328b547528531b4291fbeb11c3bfa14a613b` | identical |
| 68-75 | F | move | — | 1864-1871 | `f99a5a3fee13ac84a277ceea6bb73347d4466cfddbc4576b8ffbef39cce269db` | `f99a5a3fee13ac84a277ceea6bb73347d4466cfddbc4576b8ffbef39cce269db` | identical |
| 76-84 | F | move | — | 1872-1880 | `9dafebd58b77c104cb8a78152ab26ae895abc20541923a743a8e0323b77a3f17` | `9dafebd58b77c104cb8a78152ab26ae895abc20541923a743a8e0323b77a3f17` | identical |
| 85-86 | main | keep | — | 94-95 | `95bc8c85b96ef17a87d5c2e75a5edcbbde1a1dda130a1bd778fdf54a48c4271c` | `95bc8c85b96ef17a87d5c2e75a5edcbbde1a1dda130a1bd778fdf54a48c4271c` | identical |
| 101-124 | E | move | — | 1527-1550 | `0ce3ae4db8e0f08c75aacde74e006e9b816ebc008b6fc960ac7d7198084b4c0c` | `0ce3ae4db8e0f08c75aacde74e006e9b816ebc008b6fc960ac7d7198084b4c0c` | identical |
| 125-126 | main | keep | — | 103-104 | `e29925be2ce8a3cb659b261d1fe831205314a71af8ae2845543eddb53bc9acd8` | `e29925be2ce8a3cb659b261d1fe831205314a71af8ae2845543eddb53bc9acd8` | identical |
| 127-131 | main | keep | — | 105-109 | `b25399d21127021db2719fab556bddd35c6e6b951efa2417f29f1066c0055a79` | `b25399d21127021db2719fab556bddd35c6e6b951efa2417f29f1066c0055a79` | identical |
| 132-135 | main | edit | f | 110-113 | `d77955e7eaa663dc17f9194ef07c8e30eecdbd957b39e1827192b304f3e51ad8` | `45fbf702ac5d2a0b50a70ea1a20fa468f1e9a50be1b9abac4fdb4ab34583b8fa` | edited |
| 143-150 | main | keep | — | 123-130 | `3f1bcba52abd3593d976bb5a556a6d2d6762a6f0c483a39f04b2a0ec07f0ac59` | `3f1bcba52abd3593d976bb5a556a6d2d6762a6f0c483a39f04b2a0ec07f0ac59` | identical |
| 151-152 | main | edit | b | 131-132 | `34d46ac7026582bb7ff971496d5ce7a5f4780d96754b4d28dd1b1b441f735a46` | `266ed96ee7dde5fe5b2b13dece116ff61c02f6d1017b0ed5f50e40bf9db80fa0` | edited |
| 153-154 | main | keep | — | 138-139 | `212be55d40790b91f6532d121ad50157c99e86b8fe46f6d7a2cbd35b93081ce1` | `212be55d40790b91f6532d121ad50157c99e86b8fe46f6d7a2cbd35b93081ce1` | identical |
| 171-176 | main | keep | — | 149-154 | `782e0daede621e233a900b972d29af2c2daa1ef26eff786c2285571cc5bcae48` | `782e0daede621e233a900b972d29af2c2daa1ef26eff786c2285571cc5bcae48` | identical |
| 277-299 | main | keep | — | 156-178 | `92987fbb1044fbb9f57a83885d4e2412bc634fe042e0e86778891ae598beff70` | `92987fbb1044fbb9f57a83885d4e2412bc634fe042e0e86778891ae598beff70` | identical |
| 300-301 | main | keep | — | 179-180 | `1a76cddca58bfec6d849017a9ece95e78f5ded0be3a9b7eee1d9ba93ed9c8a32` | `1a76cddca58bfec6d849017a9ece95e78f5ded0be3a9b7eee1d9ba93ed9c8a32` | identical |
| 302-382 | F | move | — | 1883-1963 | `2e02bc9608bf7bd248dd6b353c484eb754c4b61063ea7d562644866cd404a796` | `2e02bc9608bf7bd248dd6b353c484eb754c4b61063ea7d562644866cd404a796` | identical |
| 383-384 | main | keep | — | 183-184 | `201046e4fd6af398d1ac565b9fbe605ee16452e21168c3dd35c2921ab7989359` | `201046e4fd6af398d1ac565b9fbe605ee16452e21168c3dd35c2921ab7989359` | identical |
| 385-420 | F | move | — | 1966-2001 | `3d81092faabcc6846aea99932ee9c84afb3f931ada0136c9bdf122fe75037221` | `3d81092faabcc6846aea99932ee9c84afb3f931ada0136c9bdf122fe75037221` | identical |
| 421-422 | main | keep | — | 190-191 | `bd55b8120d2a68602feea5297d4f27f0aee80a8aa4d5881c58cf8187320c3a35` | `bd55b8120d2a68602feea5297d4f27f0aee80a8aa4d5881c58cf8187320c3a35` | identical |
| 423-436 | F | move | — | 2004-2017 | `42667cf5b8c14c242f70f4e3ca78091f0644d2a8a4d9ed1a63521edfbaa1b5c4` | `42667cf5b8c14c242f70f4e3ca78091f0644d2a8a4d9ed1a63521edfbaa1b5c4` | identical |
| 437-440 | main | keep | — | 194-197 | `0eba0c498535692e9b10f7554bf93f3b94c26ec13eb052182b714409b4510f1c` | `0eba0c498535692e9b10f7554bf93f3b94c26ec13eb052182b714409b4510f1c` | identical |
| 441-442 | main | keep | — | 198-199 | `d1c3ee2b2dfd9d16a883df5cf33092f9b2acf43634d50dafa172d890370cdf3c` | `d1c3ee2b2dfd9d16a883df5cf33092f9b2acf43634d50dafa172d890370cdf3c` | identical |
| 443-458 | F | move | — | 2020-2035 | `4cf39c72f26f4292bc04b60445019325a39508bef563a27625ca186ebbc150c7` | `4cf39c72f26f4292bc04b60445019325a39508bef563a27625ca186ebbc150c7` | identical |
| 459-478 | main | keep | — | 202-221 | `f476116a7788f0a59e911debc8c0a570c0652a47474ee12a8e3547e61d41d211` | `f476116a7788f0a59e911debc8c0a570c0652a47474ee12a8e3547e61d41d211` | identical |
| 479-495 | F | move | — | 2036-2052 | `fa6a942bd804efaecba8b30163871378a1083dcfbf83e46b70d41d26924f81f1` | `fa6a942bd804efaecba8b30163871378a1083dcfbf83e46b70d41d26924f81f1` | identical |
| 496-501 | main | keep | — | 238-243 | `469a06726588166e9af3addf5ef922b559cf6a13d20dfaae7520c7540ef708d6` | `469a06726588166e9af3addf5ef922b559cf6a13d20dfaae7520c7540ef708d6` | identical |
| 502-526 | F | move | — | 2053-2077 | `d4a4c04304a41511dc6e9cbe9593ee2728b968ef5801a5fb5ed9acd37ae0c48f` | `d4a4c04304a41511dc6e9cbe9593ee2728b968ef5801a5fb5ed9acd37ae0c48f` | identical |
| 527-528 | main | keep | — | 244-245 | `d2e4794a01456bbe8237b8af7e55b90e617c228312a2f2161c7b0de4433ee806` | `d2e4794a01456bbe8237b8af7e55b90e617c228312a2f2161c7b0de4433ee806` | identical |
| 529-569 | F | move | — | 2080-2120 | `501a4d359070262f046748db2e130012028d50d4e63523ff6d6b2a11278bf7c8` | `501a4d359070262f046748db2e130012028d50d4e63523ff6d6b2a11278bf7c8` | identical |
| 570-571 | main | keep | — | 256-257 | `086d71692d2d710df391fb697fd4b525b2bee0c58f2c38a8c53f894ebf725266` | `086d71692d2d710df391fb697fd4b525b2bee0c58f2c38a8c53f894ebf725266` | identical |
| 572-630 | F | move | — | 2123-2181 | `598e501b5006319f82264496408e5bd1a045af6c32c6bda9e0e8cdb5b22cc557` | `598e501b5006319f82264496408e5bd1a045af6c32c6bda9e0e8cdb5b22cc557` | identical |
| 631-644 | F | move | — | 2182-2195 | `644f82c11d0c007483aa86152888f68055793ee88ee645985af40b7d58f523dd` | `644f82c11d0c007483aa86152888f68055793ee88ee645985af40b7d58f523dd` | identical |
| 645-647 | F | move | — | 2198-2200 | `bbc14c6c3ff21948969da57bcc9cce0fd187158b7e63155f42205be985832d3f` | `bbc14c6c3ff21948969da57bcc9cce0fd187158b7e63155f42205be985832d3f` | identical |
| 649-674 | F | move | — | 2203-2228 | `bec0c05153066209b1c8185733c18b2f6d9cb225137be0637f6f8868c873bd15` | `bec0c05153066209b1c8185733c18b2f6d9cb225137be0637f6f8868c873bd15` | identical |
| 675-676 | main | keep | — | 279-280 | `75f67951c761a24034a1e849df3eb45006cb3a46e3ebd410c64cf5891daeb937` | `75f67951c761a24034a1e849df3eb45006cb3a46e3ebd410c64cf5891daeb937` | identical |
| 677-711 | F | move | — | 2231-2265 | `539f7292ee5349cfb4e784d6df3ba66630eb7b3e436df08ae689c109e5ee5bb8` | `539f7292ee5349cfb4e784d6df3ba66630eb7b3e436df08ae689c109e5ee5bb8` | identical |
| 712-713 | main | keep | — | 283-284 | `79defa50bbbd28589f461e7fcbd73d4916fad4ddcf925bb3db53b5434a95a402` | `79defa50bbbd28589f461e7fcbd73d4916fad4ddcf925bb3db53b5434a95a402` | identical |
| 714-721 | F | move | — | 2268-2275 | `4a9e6d41fe3d0832eff4499fb552dedc71836e1d61e5d26fcee1cf732dc86a82` | `4a9e6d41fe3d0832eff4499fb552dedc71836e1d61e5d26fcee1cf732dc86a82` | identical |
| 722-723 | main | keep | — | 287-288 | `f59645999178397c2d052dc8b1a8872acbaa200bd02919205ba343592ce0766a` | `f59645999178397c2d052dc8b1a8872acbaa200bd02919205ba343592ce0766a` | identical |
| 724-775 | F | move | — | 2279-2330 | `4cda5c6b648c7382ff8c9cd32dd4fea9dbbd730d5c921e36f2ac82150e001e4a` | `4cda5c6b648c7382ff8c9cd32dd4fea9dbbd730d5c921e36f2ac82150e001e4a` | identical |
| 776-777 | main | keep | — | 291-292 | `5895fb8ccbaf9a9430d6d2258c8f3190cd720fdb36d141c4999ded9302745922` | `5895fb8ccbaf9a9430d6d2258c8f3190cd720fdb36d141c4999ded9302745922` | identical |
| 778-799 | F | move | — | 2333-2354 | `1aa79c97e610a2ba4331fafbddd49aed5f6b4f535f0b743c01b851189ccc4694` | `1aa79c97e610a2ba4331fafbddd49aed5f6b4f535f0b743c01b851189ccc4694` | identical |
| 800-801 | main | keep | — | 295-296 | `e62ff64baca72eff93acb11fb165a3eb8737a21dc1d06e0ab0dcaf81437fc4b4` | `e62ff64baca72eff93acb11fb165a3eb8737a21dc1d06e0ab0dcaf81437fc4b4` | identical |
| 802-822 | F | move | — | 2357-2377 | `f76c0bd5983e2129736f3037b05500d65c85efcd0f9f640748e3202bd5aa1c96` | `f76c0bd5983e2129736f3037b05500d65c85efcd0f9f640748e3202bd5aa1c96` | identical |
| 823-824 | main | keep | — | 299-300 | `bb8a6a57026a07e41d34985b16e9b9716b85a05e54dad575b659f7d3d38cb9ec` | `bb8a6a57026a07e41d34985b16e9b9716b85a05e54dad575b659f7d3d38cb9ec` | identical |
| 825-874 | F | move | — | 2380-2429 | `76b3b5dd30b5c5ff6d93a371527fce2f1a79593fc706afe0c3694c435109ac7c` | `76b3b5dd30b5c5ff6d93a371527fce2f1a79593fc706afe0c3694c435109ac7c` | identical |
| 875-878 | main | keep | — | 303-306 | `e40b1e5f4dbed44b7751b24a7a30dfcec124e5a4f2add714d2a64fd37b9ad3ab` | `e40b1e5f4dbed44b7751b24a7a30dfcec124e5a4f2add714d2a64fd37b9ad3ab` | identical |
| 879-892 | G | move | — | 2436-2449 | `560f2a92cd3a16d7a4745dc5449bda6a864d87763266175a0a6a1c3171e71ea7` | `560f2a92cd3a16d7a4745dc5449bda6a864d87763266175a0a6a1c3171e71ea7` | identical |
| 893-895 | main | keep | — | 309-311 | `09284a6e7119ed5fd657706dda0400b48a019109e7b2d866a94a67fb8fd85ace` | `09284a6e7119ed5fd657706dda0400b48a019109e7b2d866a94a67fb8fd85ace` | identical |
| 896-897 | main | keep | — | 312-313 | `dc4eed96011773ce7f566adbae8e27ec0ff946fa9154521a31ad59fd9d54be27` | `dc4eed96011773ce7f566adbae8e27ec0ff946fa9154521a31ad59fd9d54be27` | identical |
| 898-918 | G | move | — | 2452-2472 | `ceaa45382591f43865b6ee0d65f17cd004f5cc5467e75354c70979e38d829114` | `ceaa45382591f43865b6ee0d65f17cd004f5cc5467e75354c70979e38d829114` | identical |
| 919-920 | main | keep | — | 316-317 | `93d5f654af2352dd75eb0f5f522e5a1f4839170e1b50b8bd044de2cc45881e48` | `93d5f654af2352dd75eb0f5f522e5a1f4839170e1b50b8bd044de2cc45881e48` | identical |
| 921-945 | G | move | — | 2475-2499 | `f76ade5703f5fd9378d4f68014a7e4b282736e9b874fa701dbaeca8e6b4427e8` | `f76ade5703f5fd9378d4f68014a7e4b282736e9b874fa701dbaeca8e6b4427e8` | identical |
| 946-947 | main | keep | — | 320-321 | `f7417c5367594c8966d7e689e28871652f9d436e42c1528b867801cc4ec145e0` | `f7417c5367594c8966d7e689e28871652f9d436e42c1528b867801cc4ec145e0` | identical |
| 948-995 | G | move | — | 2502-2549 | `9b196d9a12090c88b2b5606b7789c9e372446297c852665d156412d06e55ca91` | `9b196d9a12090c88b2b5606b7789c9e372446297c852665d156412d06e55ca91` | identical |
| 996-997 | main | keep | — | 325-326 | `9ace504890ee514cecb876e07a47e23eaf5a41b15548e5a919ef814d1b8d7011` | `9ace504890ee514cecb876e07a47e23eaf5a41b15548e5a919ef814d1b8d7011` | identical |
| 998-1054 | G | move | — | 2552-2608 | `53af345fb047cd2591316a0388606db5ecb87af3cd025de10feec3f8f215d023` | `53af345fb047cd2591316a0388606db5ecb87af3cd025de10feec3f8f215d023` | identical |
| 1055-1056 | main | keep | — | 329-330 | `5bd339c537793ec8ae7ffc0e5d8e8a810ca2f2379971e9e5c1d70e54557e4b94` | `5bd339c537793ec8ae7ffc0e5d8e8a810ca2f2379971e9e5c1d70e54557e4b94` | identical |
| 1057-1062 | main | keep | — | 331-336 | `a50a2553b5433f066ea671c16f283deed1c3d0334b7e0a17c0c0fc4c0c44807d` | `a50a2553b5433f066ea671c16f283deed1c3d0334b7e0a17c0c0fc4c0c44807d` | identical |
| 1063-1107 | G | move | — | 2611-2655 | `54da3c96b1544de3718fda1b9f6b58ad19c1ab0bf65f472466dee542c48a9c65` | `54da3c96b1544de3718fda1b9f6b58ad19c1ab0bf65f472466dee542c48a9c65` | identical |
| 1110-1137 | G | move | — | 2667-2694 | `5af1adac0a8ef900adb473967fe0f917253b4168591590ad89dfc80826c88f2f` | `5af1adac0a8ef900adb473967fe0f917253b4168591590ad89dfc80826c88f2f` | identical |
| 1138-1139 | main | keep | — | 345-346 | `ee384346f9a225e597a7c4532fef7b4e1120343729f38de2033737b0e2227cc2` | `ee384346f9a225e597a7c4532fef7b4e1120343729f38de2033737b0e2227cc2` | identical |
| 1140-1189 | E | move | — | 1560-1609 | `2ab70efd36a9a40281b4c7aef34ea4db07b53d5547a2f20957d93dc9fbd6e71a` | `2ab70efd36a9a40281b4c7aef34ea4db07b53d5547a2f20957d93dc9fbd6e71a` | identical |
| 1190-1199 | main | keep | — | 347-356 | `81aac31db18310474fa1af37fca0a9ad3f1b7bf286c2c5a5aa79c3ceb00a249e` | `81aac31db18310474fa1af37fca0a9ad3f1b7bf286c2c5a5aa79c3ceb00a249e` | identical |
| 1200-1204 | main | keep | — | 359-363 | `9c268bdd9dbd2f0c04d303a838a2064690786afa08d39da7f777e800b42e064d` | `9c268bdd9dbd2f0c04d303a838a2064690786afa08d39da7f777e800b42e064d` | identical |
| 1205-1213 | H | move | — | 2701-2709 | `c7a1b6c7b77f6fab4e8120948c64afd617e45cc9cc5d6e8147a6eeabeefab396` | `c7a1b6c7b77f6fab4e8120948c64afd617e45cc9cc5d6e8147a6eeabeefab396` | identical |
| 1214-1215 | main | keep | — | 364-365 | `903ec8ff462fab8b7465f14666506a727654a857f4298248fab73c542437d27c` | `903ec8ff462fab8b7465f14666506a727654a857f4298248fab73c542437d27c` | identical |
| 1216-1328 | H | move | — | 2710-2822 | `1b6fe87ee3d148dbfd3557e91d97358f89bbb6340e9f9c19604ab51f2e8428fc` | `1b6fe87ee3d148dbfd3557e91d97358f89bbb6340e9f9c19604ab51f2e8428fc` | identical |
| 1329-1345 | main | keep | — | 368-384 | `93bd10c06334693e9f1ce9d8c6501a2803e7a9d703bf72e077c652ec8f468859` | `93bd10c06334693e9f1ce9d8c6501a2803e7a9d703bf72e077c652ec8f468859` | identical |
| 1346-1365 | H | move | — | 2825-2844 | `382d81ac03bc337fb885f00915d12746d5518ea23e3ffc7d3b92f61e0c9e47c8` | `382d81ac03bc337fb885f00915d12746d5518ea23e3ffc7d3b92f61e0c9e47c8` | identical |
| 1366-1384 | main | keep | — | 387-405 | `7d87eccc16fd3f1d40635142de263e81dc2d23bc2aa08762f8005908fd26b4f8` | `7d87eccc16fd3f1d40635142de263e81dc2d23bc2aa08762f8005908fd26b4f8` | identical |
| 1385-1398 | H | edit | floors_mean | 2847-2860 | `aee10345ecabc1263e248c36e10d7116bf35dd5cf664c8b3a49026597078fe15` | `2913b459becb7daf7c5a3400439aa567086e15ec50319180764e398092a2f8a8` | edited |
| 1399-1400 | main | keep | — | 406-407 | `4d7636e6395bf8c945110004e9ca459a232b478cccafa4c336193cabeeff15b3` | `4d7636e6395bf8c945110004e9ca459a232b478cccafa4c336193cabeeff15b3` | identical |
| 1401-1409 | H | move | — | 2863-2871 | `0d8d36191730825f2cf1d36e23cf90893407b56139b239edcca4b137c8939afb` | `0d8d36191730825f2cf1d36e23cf90893407b56139b239edcca4b137c8939afb` | identical |
| 1410-1423 | main | keep | — | 410-423 | `aaaa45cb10e57c9eddd47753a7a006caa63bd8a926fbb87ceff6178aec3d3ea7` | `aaaa45cb10e57c9eddd47753a7a006caa63bd8a926fbb87ceff6178aec3d3ea7` | identical |
| 1424-1428 | H | move | — | 2872-2876 | `5db96f423f619c472d3cb4c7414bd8df51624df6bc184b37e481f969d3b09ef6` | `5db96f423f619c472d3cb4c7414bd8df51624df6bc184b37e481f969d3b09ef6` | identical |
| 1429-1432 | main | keep | — | 424-427 | `f311f7b5c2318d0fccd2f141532baab407d32767f9af5ef636f08aac4de0cabb` | `f311f7b5c2318d0fccd2f141532baab407d32767f9af5ef636f08aac4de0cabb` | identical |
| 1433-1470 | main | keep | — | 428-465 | `bc702179ccf7802f8290cef6e77d06e1e9d287fe7a951a7ce1662276ce8e93be` | `bc702179ccf7802f8290cef6e77d06e1e9d287fe7a951a7ce1662276ce8e93be` | identical |
| 1471-1479 | H | move | — | 2879-2887 | `234df741c30c9d900275aedda17062e69a51b8a31901ae26d031daf71677131b` | `234df741c30c9d900275aedda17062e69a51b8a31901ae26d031daf71677131b` | identical |
| 1480-1497 | H | edit | contrasts_license | 2888-2905 | `fdc12c68dd11ce9a28913f87bc8a31adf6e3d0e073fa326516fad79aeb19e3be` | `ae7346a00acc140e5e28facd166e12a9b91339b35edcf4bb53a2d09433014ce9` | edited |
| 1498-1511 | H | move | — | 2906-2919 | `d1c5f827a140d7167c70c140dd0e7b7e7809317c10e3a76b425378afd2d4f37b` | `d1c5f827a140d7167c70c140dd0e7b7e7809317c10e3a76b425378afd2d4f37b` | identical |
| 1512-1517 | main | keep | — | 515-520 | `9a76d80f5636009b6d629acf6de829e1f05b374b667d20d4751827c43d6ef901` | `9a76d80f5636009b6d629acf6de829e1f05b374b667d20d4751827c43d6ef901` | identical |
| 1518-1519 | main | keep | — | 521-522 | `f18384104afb13c459df48af5d41ce8a9cda9623f65bfa5c34af65a1f3d2c0a2` | `f18384104afb13c459df48af5d41ce8a9cda9623f65bfa5c34af65a1f3d2c0a2` | identical |
| 1520-1555 | H | move | — | 2922-2957 | `3bab99d6eed1dbd021d8d4083bdcdba3481d49b7a527989dc9aa3cb1d47d34f6` | `3bab99d6eed1dbd021d8d4083bdcdba3481d49b7a527989dc9aa3cb1d47d34f6` | identical |
| 1558-1620 | H | move | — | 2960-3022 | `c4eec16f42dfdc2978aca9c207ada918a8de64bb847eddd63fe583fbdb729dc3` | `c4eec16f42dfdc2978aca9c207ada918a8de64bb847eddd63fe583fbdb729dc3` | identical |
| 1621-1622 | main | keep | — | 529-530 | `fc3d25ebd8f543d8014a94089df82db38f9b59f5f3aa04cee34a5cd319030a72` | `fc3d25ebd8f543d8014a94089df82db38f9b59f5f3aa04cee34a5cd319030a72` | identical |
| 1623-1732 | H | move | — | 3025-3134 | `696275a94c731a551fd28912da59c7b9f1fb85fe9506d9c09928b1050a4f8d53` | `696275a94c731a551fd28912da59c7b9f1fb85fe9506d9c09928b1050a4f8d53` | identical |
| 1733-1743 | main | keep | — | 549-559 | `2fb9c4ac2879becb8188f433bbe926aeb0ca2746c654f51c344fae7f6ac94d43` | `2fb9c4ac2879becb8188f433bbe926aeb0ca2746c654f51c344fae7f6ac94d43` | identical |
| 1744-1754 | H | move | — | 3135-3145 | `0ceac8cf3b19069df53675feb98062be9de566cd4e07ff164b0a6ff2fb1db291` | `0ceac8cf3b19069df53675feb98062be9de566cd4e07ff164b0a6ff2fb1db291` | identical |
| 1755-1756 | main | edit | j | 560-561 | `86133b0dae545d61795b826575d5a20fd50a8683610344bf936607310e16940b` | `c37f3e0459c438d84f5eff0491f83a08ccc9918d25b64515839ed20b492f0f26` | edited |
| 1757-1757 | main | keep | — | 562-562 | `3f4865369b43365366402f48c40c00427e41b67104d284954dde727e4be12081` | `3f4865369b43365366402f48c40c00427e41b67104d284954dde727e4be12081` | identical |
| 1759-1781 | H | move | — | 3146-3168 | `3e773d75ddc0ac2c95f3f0a8c5403970156419add200efda465fda82b74b1238` | `3e773d75ddc0ac2c95f3f0a8c5403970156419add200efda465fda82b74b1238` | identical |
| 1783-1783 | H | move | — | 3178-3178 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | identical |
| 1784-1835 | H | edit | six | 3179-3229 | `4efb292b3168e116d5a5193a22f14a044341b23959e4d5e6ed4cc34aecec9f2b` | `c00807d1cc0bc95ffa710fb87c33a2651fbb10c42d9b55d5463e2e1ae9e04fd1` | edited |
| 1836-1837 | main | keep | — | 570-571 | `6645e7d5452618257bc4d1c4206cc06e66ca65e2f79c0cffdb85406b8487970c` | `6645e7d5452618257bc4d1c4206cc06e66ca65e2f79c0cffdb85406b8487970c` | identical |
| 1840-1849 | main | keep | — | 573-582 | `a5c33d74198c22adb4f0c14f8de76fd604ee4ec9f7c145110d8adef0c6750531` | `a5c33d74198c22adb4f0c14f8de76fd604ee4ec9f7c145110d8adef0c6750531` | identical |
| 1850-1918 | H | edit | explore | 3232-3298 | `2944e630b2ff31f58560c1d6234b2c69c8ca8be64adfeb06e9a5e6a806bc5263` | `12f3209a57a44fc1a2a294242d6cc996aa20fd070740365ab8cdd8d5825d9198` | edited |
| 1919-1922 | main | keep | — | 608-611 | `325a777a268d3401fa1245ece1b256b15547320901f8f63e4b1e3620a150e7e8` | `325a777a268d3401fa1245ece1b256b15547320901f8f63e4b1e3620a150e7e8` | identical |
| 1923-1924 | I | move | — | 3339-3340 | `92a87662b9e7fe7f41836c1d59734ad36133edff47e8e7a25797d4f4d0616460` | `92a87662b9e7fe7f41836c1d59734ad36133edff47e8e7a25797d4f4d0616460` | identical |
| 1925-1931 | main | keep | — | 612-618 | `07dd48ca8c397599a5b337f47f91e9374d4db3d3aed03a73cc340bf668371a91` | `07dd48ca8c397599a5b337f47f91e9374d4db3d3aed03a73cc340bf668371a91` | identical |
| 1932-1941 | I | move | — | 3341-3350 | `fb14e5595d7044c9ae6bbac334fc78b232ad67501bfd068e9b3904ef633431ba` | `fb14e5595d7044c9ae6bbac334fc78b232ad67501bfd068e9b3904ef633431ba` | identical |
| 1942-1943 | main | keep | — | 622-623 | `e8c97e464eb079931eb9e4f477c437fb5cfd05a802d0d944f9cfc74a45003491` | `e8c97e464eb079931eb9e4f477c437fb5cfd05a802d0d944f9cfc74a45003491` | identical |
| 1944-1961 | I | move | — | 3357-3374 | `c7148d885a33b613455b6726f183f72b222e17469956449b31d0009c983f339f` | `c7148d885a33b613455b6726f183f72b222e17469956449b31d0009c983f339f` | identical |
| 1962-1968 | I | move | — | 3375-3381 | `6f7a6a98cbf4ab56e5014b5660ee60e45dc65811cd30e75be3c12612b8cac607` | `6f7a6a98cbf4ab56e5014b5660ee60e45dc65811cd30e75be3c12612b8cac607` | identical |
| 1969-1981 | main | keep | — | 626-638 | `652c5a391be16ca7f71fb40c4f6a604242faabe8eb27b50f4f24c072f55b803c` | `652c5a391be16ca7f71fb40c4f6a604242faabe8eb27b50f4f24c072f55b803c` | identical |
| 1982-1990 | I | move | — | 3385-3393 | `57a5e3fb5f7f9e5715ec9163d21266840140b0c621204db35c36869ca0a31ee2` | `57a5e3fb5f7f9e5715ec9163d21266840140b0c621204db35c36869ca0a31ee2` | identical |
| 1991-1992 | main | keep | — | 650-651 | `83484764d816382d2a3705736e805a4aaa3f02dbcf86be7eb9115ed7e629c046` | `83484764d816382d2a3705736e805a4aaa3f02dbcf86be7eb9115ed7e629c046` | identical |
| 1993-2028 | I | move | — | 3396-3431 | `95028e1e4c324ee723013f4cfdd402f8faf983440737e3115ccdd4c41ee0b856` | `95028e1e4c324ee723013f4cfdd402f8faf983440737e3115ccdd4c41ee0b856` | identical |
| 2029-2042 | main | keep | — | 652-665 | `ab5bf820bf419ec50195321d1b691a9173807ddcaa682622dfee5565ab40743a` | `ab5bf820bf419ec50195321d1b691a9173807ddcaa682622dfee5565ab40743a` | identical |
| 2043-2149 | I | move | — | 3434-3540 | `c5a65c036971e507dc81a149498b28455dab5d5aa8063972aff77f02d5cc27c0` | `c5a65c036971e507dc81a149498b28455dab5d5aa8063972aff77f02d5cc27c0` | identical |
| 2150-2154 | main | keep | — | 668-672 | `868c8b435867b5ed38b842e3ca4086ff7fcaa97f4c03b732602d8bd1a89b92e5` | `868c8b435867b5ed38b842e3ca4086ff7fcaa97f4c03b732602d8bd1a89b92e5` | identical |
| 2155-2234 | I | move | — | 3541-3620 | `b510e8881b49fe68ee89dca9b015d98699bf133cba78d18b7c08e48dc17eff9a` | `b510e8881b49fe68ee89dca9b015d98699bf133cba78d18b7c08e48dc17eff9a` | identical |
| 2235-2236 | main | keep | — | 673-674 | `4d5667e11a1e9503c2686dc30011c9b97a8ac65110401d0e2d4040ce55295843` | `4d5667e11a1e9503c2686dc30011c9b97a8ac65110401d0e2d4040ce55295843` | identical |
| 2237-2241 | I | move | — | 3623-3627 | `ad03a95bc8cdb64bd76a1f7efe27de917853bbef4b5922dd68c1719aa1a5694d` | `ad03a95bc8cdb64bd76a1f7efe27de917853bbef4b5922dd68c1719aa1a5694d` | identical |
| 2242-2247 | main | keep | — | 677-682 | `9ad9813d15da1323a000ab41e12c4fb7b42d6f195352a5e60179b39925f69b05` | `9ad9813d15da1323a000ab41e12c4fb7b42d6f195352a5e60179b39925f69b05` | identical |
| 2248-2274 | I | move | — | 3632-3658 | `93be886c2f74f5bd9a371a6e1c4ec45e3866155ad88f7b08958bc93d2e253a23` | `93be886c2f74f5bd9a371a6e1c4ec45e3866155ad88f7b08958bc93d2e253a23` | identical |
| 2275-2280 | main | keep | — | 683-688 | `d10babb8178ef4ef7b62968040b43b649acb63e0dc972e8772e168b1cbe6879f` | `d10babb8178ef4ef7b62968040b43b649acb63e0dc972e8772e168b1cbe6879f` | identical |
| 2281-2333 | I | move | — | 3659-3711 | `f85b69c189986f7fba0cf91e9270f06ce2266ccfd17596d2e4c8488ac121fcc4` | `f85b69c189986f7fba0cf91e9270f06ce2266ccfd17596d2e4c8488ac121fcc4` | identical |
| 2334-2485 | main | keep | — | 689-840 | `8f41ab65b8a26fbc37c784d06ff41b3f7d198b29db38adcdb0bdda403247a048` | `8f41ab65b8a26fbc37c784d06ff41b3f7d198b29db38adcdb0bdda403247a048` | identical |
| 2486-2511 | I | move | — | 3712-3737 | `d7904c566185fc5f9c5e74d630f4b61b8e2fa8e01983c6a73e28d958a3d02c0a` | `d7904c566185fc5f9c5e74d630f4b61b8e2fa8e01983c6a73e28d958a3d02c0a` | identical |
| 2512-2561 | main | keep | — | 841-890 | `e858035f855bd49cb8adea707b4f9a6d01ce2861fc5ead8aaf4c8821cdf65bae` | `e858035f855bd49cb8adea707b4f9a6d01ce2861fc5ead8aaf4c8821cdf65bae` | identical |
| 2562-2641 | I | move | — | 3738-3817 | `bfceef518a709ec60ceaccbab524ece0e459fc7c84542f9bb1095b1ccea39dd5` | `bfceef518a709ec60ceaccbab524ece0e459fc7c84542f9bb1095b1ccea39dd5` | identical |
| 2642-2656 | main | keep | — | 891-905 | `47994a864143e6a8f1303544fec46c5e835503f13fe6e76dfef7f29cfcd3a3f3` | `47994a864143e6a8f1303544fec46c5e835503f13fe6e76dfef7f29cfcd3a3f3` | identical |
| 2657-2712 | I | move | — | 3818-3873 | `863b3515d73506ef4182e9d33c296af7d31c1cc152a7da0cee717ae56b518cc5` | `863b3515d73506ef4182e9d33c296af7d31c1cc152a7da0cee717ae56b518cc5` | identical |
| 2713-2714 | main | keep | — | 908-909 | `6645e7d5452618257bc4d1c4206cc06e66ca65e2f79c0cffdb85406b8487970c` | `6645e7d5452618257bc4d1c4206cc06e66ca65e2f79c0cffdb85406b8487970c` | identical |
| 2719-2725 | main | keep | — | 911-917 | `0a492e1bfbf790ab1a6c5cc01cdc770217d1ca1fba60196b6e03912489b84b22` | `0a492e1bfbf790ab1a6c5cc01cdc770217d1ca1fba60196b6e03912489b84b22` | identical |
| 2726-2788 | I | move | — | 3876-3938 | `d636b044d22723e9c697f2d5516983cca5e72be5c1161f280fef1c4c1f4be96c` | `d636b044d22723e9c697f2d5516983cca5e72be5c1161f280fef1c4c1f4be96c` | identical |
| 2789-2790 | main | keep | — | 932-933 | `7b8c695245b1322db658d74bb39f18363415fbc21283d6efe741becd1d1d8c6f` | `7b8c695245b1322db658d74bb39f18363415fbc21283d6efe741becd1d1d8c6f` | identical |
| 2791-2809 | J | move | — | 3943-3961 | `8395be14f83abd120c9c1b1700dfcfd917d136a079b91abd16ff0dfba4b59396` | `8395be14f83abd120c9c1b1700dfcfd917d136a079b91abd16ff0dfba4b59396` | identical |
| 2810-2948 | J | move | — | 3962-4100 | `959b055b806b2bd48d4a2a7f8ae40629a8a28c412a2f2959a67a6fffbe99cb41` | `959b055b806b2bd48d4a2a7f8ae40629a8a28c412a2f2959a67a6fffbe99cb41` | identical |
| 2949-2950 | main | keep | — | 969-970 | `dcaab5a1bffbd34ea90fe707264c4fa9971a5343c0fff1bfd3d5d4b21a9dc086` | `dcaab5a1bffbd34ea90fe707264c4fa9971a5343c0fff1bfd3d5d4b21a9dc086` | identical |
| 2951-3109 | J | move | — | 4103-4261 | `9c233540c463ffeed9f7d6e17f5f94ae2d968a45bc780043138997718c22b050` | `9c233540c463ffeed9f7d6e17f5f94ae2d968a45bc780043138997718c22b050` | identical |
| 3110-3111 | J | move | — | 4262-4263 | `630b4a664f3b04889f359f6d31c58e0cc0a957f9d2a71c41f39816001e79770c` | `630b4a664f3b04889f359f6d31c58e0cc0a957f9d2a71c41f39816001e79770c` | identical |
| 3112-3115 | main | keep | — | 936-939 | `50b9e5f613b18f9fa41ad87244e19be085a50c00ff108f873472b18d04e0de9d` | `50b9e5f613b18f9fa41ad87244e19be085a50c00ff108f873472b18d04e0de9d` | identical |
| 3116-3117 | main | keep | — | 942-943 | `e569a0bbec4643c0f2e1a421199ac0f7cceee656cd36d8b003fbd3d64e293ee5` | `e569a0bbec4643c0f2e1a421199ac0f7cceee656cd36d8b003fbd3d64e293ee5` | identical |
| 3118-3123 | J | move | — | 4266-4271 | `e83db7e7e39f3acb092c1d0ba9daa52c53e7bca9ab00710b7b4ffb0b9e84240f` | `e83db7e7e39f3acb092c1d0ba9daa52c53e7bca9ab00710b7b4ffb0b9e84240f` | identical |
| 3124-3128 | main | keep | — | 944-948 | `a84cb2010b18f46a567b56088071d150fc8902a0605c27c02cc8e9117d4bf8d2` | `a84cb2010b18f46a567b56088071d150fc8902a0605c27c02cc8e9117d4bf8d2` | identical |
| 3129-3129 | J | move | — | 4272-4272 | `cd66a96bac604adc8327e44d297b7e1082cd4715c1253e99c3428c4d978b09ea` | `cd66a96bac604adc8327e44d297b7e1082cd4715c1253e99c3428c4d978b09ea` | identical |
| 3130-3130 | main | keep | — | 949-949 | `653c98b40ce2c69f465cb1ce90048254a3b3806c573ab09aa9ca77526dde4f75` | `653c98b40ce2c69f465cb1ce90048254a3b3806c573ab09aa9ca77526dde4f75` | identical |
| 3131-3131 | J | move | — | 4273-4273 | `fb634dc34cfa7ee782f75ee38c245915b25dc47cc689fa537c7b4487dbf10856` | `fb634dc34cfa7ee782f75ee38c245915b25dc47cc689fa537c7b4487dbf10856` | identical |
| 3132-3150 | main | keep | — | 950-968 | `ada553a129c55e1e5c24b76b38d931e482b6808377176f7c602e2942bbe5306e` | `ada553a129c55e1e5c24b76b38d931e482b6808377176f7c602e2942bbe5306e` | identical |
| 3151-3152 | main | keep | — | 979-980 | `73ad80657c8d16ed92e7c571c6ecff3b4e59e876b22160205e54a3f02027dc4f` | `73ad80657c8d16ed92e7c571c6ecff3b4e59e876b22160205e54a3f02027dc4f` | identical |
| 3153-3167 | K | move | — | 4286-4300 | `48a5ec242074303cb76dc16f6af02333d28a4e2668f7369b46fcf9c3b5b86ac2` | `48a5ec242074303cb76dc16f6af02333d28a4e2668f7369b46fcf9c3b5b86ac2` | identical |
| 3168-3168 | K | edit | k14 | 4301-4301 | `c12d985b95c4e8b52720cac3d88191eb4f5ac347409f245132014c4c2e0cb480` | `4948bb6f4ad32c903d51f5934e9f628376b319f81ad34842110778e25f096fcf` | edited |
| 3169-3191 | K | move | — | 4302-4324 | `5a237397724b0494e55b2d50681d418ccf71b806d64982c59f05529c1d1b2d0c` | `5a237397724b0494e55b2d50681d418ccf71b806d64982c59f05529c1d1b2d0c` | identical |
| 3192-3222 | main | keep | — | 981-1011 | `b6e124c199bf4c795fe7f8dfc2195eff317099d0ab67959eb18520041a470270` | `b6e124c199bf4c795fe7f8dfc2195eff317099d0ab67959eb18520041a470270` | identical |
| 3225-3231 | main | edit | k | 1020-1024 | `6741ce6ca2483fceb1f776a42e36692f44ad49148d2996d3b756c0237ec5d7b9` | `866cb1dde4425646d0e813a08c2ae757980fb2cc9cc60da1c935b37eb35d34f8` | edited |
| 3232-3235 | K | move | — | 4325-4328 | `76a42238c4f5c74f3342802ce643f432171c8c0f3769d8b61ddbe5496367377e` | `76a42238c4f5c74f3342802ce643f432171c8c0f3769d8b61ddbe5496367377e` | identical |
| 3236-3240 | main | keep | — | 1029-1033 | `b732e76bb15172de83f268a3d12c82419f824b4d0fd15539baf6feeb8beb45cb` | `b732e76bb15172de83f268a3d12c82419f824b4d0fd15539baf6feeb8beb45cb` | identical |
| 3241-3298 | K | move | — | 4336-4393 | `02660bd1ed0526dc828945c8b3369e0056a4cd5b307ed0ede2d91a930f4e6c60` | `02660bd1ed0526dc828945c8b3369e0056a4cd5b307ed0ede2d91a930f4e6c60` | identical |
| 3299-3346 | main | edit | h | 1046-1093 | `cba13a4a1b7ecb1de83cfed443877b985226a6ee20aa154480b32bc3bac3164e` | `5b2ca202ac580c451bbf6690dab0d5ed0fb71e8c0edd472d9ce6493e71315c95` | edited |
| 3347-3348 | main | keep | — | 1094-1095 | `85668132468a83b603ddb893f3d633c3d310797d8e715962bb28e0de7b8d0fc5` | `85668132468a83b603ddb893f3d633c3d310797d8e715962bb28e0de7b8d0fc5` | identical |
| 3365-3375 | main | keep | — | 1102-1112 | `81c26d3e478fff967ca0a8ab714e04e6cfc76599e4ff6aebcdcd4cbf32b6a058` | `81c26d3e478fff967ca0a8ab714e04e6cfc76599e4ff6aebcdcd4cbf32b6a058` | identical |
| 3377-3406 | main | keep | — | 1113-1142 | `313385a1d4b1d99e0ed3623b052c47e79ae80727445609a7358f9fdc6bbcd250` | `313385a1d4b1d99e0ed3623b052c47e79ae80727445609a7358f9fdc6bbcd250` | identical |
| 3414-3417 | main | keep | — | 1153-1156 | `a2d334a677b60137ef508e8c1dea6a90d5e893dcce1516fd15cda0e2dbf4de75` | `a2d334a677b60137ef508e8c1dea6a90d5e893dcce1516fd15cda0e2dbf4de75` | identical |
| 3421-3467 | main | keep | — | 1164-1210 | `5249eb47f86db4d956d7cbad3a2bb863c6056edcafc4e3e425ee9dfe64e1eea2` | `5249eb47f86db4d956d7cbad3a2bb863c6056edcafc4e3e425ee9dfe64e1eea2` | identical |
| 3468-3500 | main | keep | — | 1215-1247 | `8edced44a501061684682b636b91ea603737d9aa802664aaf5746ac46fa91175` | `8edced44a501061684682b636b91ea603737d9aa802664aaf5746ac46fa91175` | identical |
| 3501-3654 | A | move | — | 1248-1401 | `b62483a4dc07d71812b84137a159875d2fcb3bf3f1db2cde4a657eb23f9e71cb` | `b62483a4dc07d71812b84137a159875d2fcb3bf3f1db2cde4a657eb23f9e71cb` | identical |
| 3655-3753 | A | move | — | 1410-1508 | `7b3da04d7fa28d45ce3fd19fda043e74679e5239a54f1f67da0fc0884be0f5a4` | `7b3da04d7fa28d45ce3fd19fda043e74679e5239a54f1f67da0fc0884be0f5a4` | identical |
| 3754-3762 | E | move | — | 1509-1517 | `85ece7ac2c7542a6131c9c60c0b24a059f45c9e86a14efc872d77b98225a0c0b` | `85ece7ac2c7542a6131c9c60c0b24a059f45c9e86a14efc872d77b98225a0c0b` | identical |
| 3763-4001 | E | move | — | 1610-1848 | `1b7a945107aff22761505690a73eff02fba13a29e6070c5bedb163c6ca04885b` | `1b7a945107aff22761505690a73eff02fba13a29e6070c5bedb163c6ca04885b` | identical |
| 4002-4023 | SUPFIG | move | — | 5356-5377 | `49f03c779b6d57b4e8f39612b5a4af14eab69701bbd6a0ddd961bde226e5b8ee` | `49f03c779b6d57b4e8f39612b5a4af14eab69701bbd6a0ddd961bde226e5b8ee` | identical |

## Checks run, with results

All local runs used `taskpolicy -c utility` and a private TMPDIR.

Rows marked "round 2" were run at `35bd39d07` and not re-run in rounds 3 to 5. Those rounds changed only
`paper1.md`'s text, `fill_index.md`'s line numbers, and in round 4 the consistency checker and its test.

| Check | Result at this head | At base `acc7498e4` |
|---|---|---|
| `fill_check_b5.py` | Rounds 3 to 5: not run in the seat (the lead runs it at each head). Its blind-safe parts, run by the seat's `b5_blind.py` with no ledger loaded: no placeholder of a filled, deleted or dropped id, every selection record present, no digit in any site's literal text; with every value slot a wildcard, 64 of the 67 site templates occur exactly their stated count, and the other 3 over-match (the two slot-only `({c:…})` templates, and the Table 3 8B-prefill row, whose wildcard shape also matches Table 2's 8B-prefill row), identically at `35bd39d07`, `831a3c4b2` and `97d6cce55`, where the lead's full runs passed (162 comparisons, `41b7e577…`). Round 2: PASS, 67 sites, 1,090 ledger rows cited, 162 stated comparisons, under eight hash seeds | PASS: 58 sites |
| `fill_check_b6.py` | NOT RUN: reads custody (`/Volumes/JW-EXT/b6-custody-run`); the lead runs it. Static proxy in the seat: every b6 rendered text recoverable from the fill commits, the RL-147 §8 strings, the abstract clause, the replication-word sentence and the gone markers occur the same number of times at base and head (27 rows, 0 differ); P1-B6-SHOWS as printed at `35bd39d07` (where the lead's b6 passed) occurs once at this head, followed by the round-3 label; each of b6's seven RL-147 §8 strings, contribution 2's bold header among them, occurs once | not run |
| `licence_check_b5.py` (round 2) | FAIL, 2 violations: the same two as at base (a p-value in G.7's kept paragraph; the load-sensitivity line in H.5) | FAIL, 2 |
| `licence_check_b5.py --self-test` (round 2) | OK, 4 tests | OK, 3 |
| `docs/paper/build/check_markdown.py` | 2 hard defects, the same as base: the BYTES figures not yet placed, and the P1-ABS-PART2 instruction's three `*` | 2 |
| `build_paper.py pdf --layout twocolumn` | both PDFs build: paper1.pdf 28 pages, supplement 149 pages, 63 tables, 11 figures, 62 fills; the preview's label and the (j) label print in paper1.pdf, the five notes in the supplement and the availability section | 71 and 29 pages |
| `build_paper.py pdf --layout arxiv` | builds, 178 pages | |
| `build_fill_index.py` | 62 slots in paper1.md, 69 ids; FILL multiset = main's plus the five X5 slots (rails ×2, dc ×2, rest ×1); nothing removed; round 3 moved only line numbers | |
| `scripts/paper1_consistency.py` | 0 errors, 60 warnings, the same messages as at `35bd39d07`, `831a3c4b2` and `97d6cce55` (base 41); `n1-form` reports nothing. The round-4 checker run on `831a3c4b2` reports 1 error there, `n1-form`, the stale Table 14 cell. Two are Appendix L's "always" (overclaim lint, moved bytes). The other 17: 7 summary-number (number words such as "ten models" in Section 1.1's new text, and the fixed preview's numbers, matched against sections whose tables moved), 5 pending-target (the keyed tables now named in main text), 3 caption-order and 3 section-order (numbers are keys until the venue pass; kept headings 5.8, 8.1, 8.2 and 8.4 inside Appendices E and J), less the N1 pending marker | 0 errors, 41 warnings |
| `tests.test_paper1_consistency` | 26 tests OK (two added in round 4) | |
| `tests.test_paper1_fill_sources` | 9 tests OK | |
| `tests.test_fill_check_b6_pending`, `tests.test_paper_build` | OK (2 skipped: markdown-it-py not installed) | |
| `tests.independent_recompute.test_examples` (round 3, for the availability inventory) | Ran 30 tests, OK | |
| `docs/paper/build/test_paper_pdf.py` (round 2) | 15 tests OK (one added in round 2), run from `docs/paper/build` with the seat's pandoc, tectonic (xelatex adapter) and pypdf on PATH | |
| `tests.test_p1_operating_characteristics` (round 2; PR #1018's, on the merged tree) | 14 tests OK | |
| `tests.b5_analysis.test_hand_check_phase2` (round 2) | 71 of 72 OK; the other errors with the seat sandbox's refusal to create a directory named `restricted`, identically at base | same error |

## What I did not run

- `fill_check_b6.py`: it opens custody paths; the static proxy above stands in for it, and the lead runs it.
- `fill_check_b5.py` in full, in round 3: the lead runs it at this head; the seat ran the blind-safe parts above.
- The full test tree and hosted-CI-only suites; hosted CI runs them on the PR.
- `test_hand_check_phase2`'s `restricted`-directory case (seat sandbox), and `test_paper_build`'s two
  markdown-it cases (not installed).
- §7.2's tool and §7.5's figure (the lead's, on released records), and any BYTES renderer or fill.

## Flags: what in RL-246 I could not meet as written, with the reading I followed

1. Section 7's cap (RLD:30861): over in round 1; within it after round 2's moves (2,285 of 2,310), before the fill.
2. §1.0 item 3 keeps 7.4 and 7.5 with their present subjects (Extension models; Results), while §3's Section 7 row
   (RLD:30861) describes 7.4 and 7.5 differently. I kept the numbers and subjects.
3. §3's Section 7 row names "Figure 6" in 7.2 (RLD:30861) and its Section 4 row lists Figure 4 (RLD:30858); Figure 4
   is the BYTES design schematic and stays in 7.2, Figure 6 in 7.5, and Section 4 keeps Figure 1.
4. The brief's "FILL multiset equal to main; every slot id still occurs exactly once" cannot both hold: RL-246 §2.1 and
   §2.3 add the X5 slots, two of them twice, and main already repeats four ids (`P1-BY-AR-MISSES`,
   `P1-BY-H2-BOUNDARY`, `P1-BY-H2-RHO`, `P1-BY-H2-RHO-ALT`). The multiset is main's plus the X5 slots; no id was
   lost or added otherwise.
5. (e)'s targets (RLD:30920) were already replaced on main by PR #1005; nothing to change.
6. §2.4 (RLD:30837): "the one that is true at print is used". Table 18's computed columns are the lead's run, before
   print, so I installed the six-analysis form and put the five-analysis form beside it in a comment. The third
   sentence names the additions that are in: Table 19, and from round 2 Appendix L; Figure 8 is not in. If the lead does not run §7.2 before
   print, the comment's form replaces it.
7. §1.1's E.0 clause (RLD:30678) says "added … Figure 8 and Appendix L". Figure 8 is not in, so the clause says its
   place is reserved; from round 2 it names Appendix L and says what Appendix L was computed from. It adds what the
   writer read, as the standing rule asks each clause to.
8. Section 4's budget (1,500; RLD:30858) is tight beside Figure 1's 325-word caption, which is #998's and kept. Former
   Section 4.4, the attribution floor, kept its number with a two-sentence pointer; its text is Appendix F.8.1.
   Table 12 and Table 13 print in condensed form in the main text with their full forms in Appendix F, and Table 7's and
   Table 13's captions are new short captions with the old ones kept in comments (rule 3 moves the digests out of main).
9. (j) (RLD:30934): "The lead changes the b6 template in the same commit." I made the change, code-only, so the text and
   template land together; the lead should run b6 to confirm.
10. §1.0 item 3 (RLD:30649) gives Section 6.9 to N1 and folds #998's "What Part 1 establishes" into Section 6 and
    Appendix H. I renumbered that heading H.9 (the text is moved bytes). #998's dated E.0 clause, moved byte for byte,
    still says "a new Section 6.9", and the PDF builder refuses an unresolved reference. H.9 therefore carries an
    empty anchor `<a id="paper-section-6.9"></a>`, the builder's own target form, so the clause links to the text it
    names, and the consistency checker accepts the same anchor. When N1's Section 6.9 arrives, the builder and the
    checker both refuse the duplicate until the anchor is removed; a comment at the anchor says so.
11. Table 11 has 14 rows; six are in Section 8, eight continue in Appendix J (RLD:30986 item 4).
12. Kept Section 10 text carries a ⟨HOST⟩ marker naming RL-243 in visible text (rule 3 vs byte-for-byte kept text).
13. The coverage test (`test_coverage_checks_the_filled_working_paper_against_the_map`, (59, 6)) counts mapped
    placeholders, not sites, so it does not move with the six sites (RLD:30746); it passes unchanged.
14. b6's comment near line 1193 still names the b5 site "Abstract, Part 1 summary"; b6 is the lead's, so I left it.
15. The supplementary figures stay after the lettered appendices (the builder's rule), not inside Appendix I.

## Round 2 (lead, 2026-12-05 02:40)

1. **Main merged** (`5756edaf1`, PR #1018 and the RUN_STATE entries since); no conflict. RUN_STATE.md and
   TASK_QUEUE.md equal main's.
2. **Appendix L** is in `paper1.md` at the place reserved, from the drafts file as committed on main, byte for byte
   except one more `#` on each of its 27 heading lines. Its h1 title cannot stand in the file: the builder demotes
   every heading after the paper's title by one level, so the draft's `#` and `##` would print above the appendix
   level. The move-check table is above. **The drafts file is kept.** It is
   `scripts/p1_operating_characteristics.py --format markdown`'s standalone output, which PR #1018's validation
   compared byte for byte and which this PR's move-check proves the appendix against; nothing builds from it
   (`paper_pdf.py` reads `paper1.md` only, `build_fill_index.py` reads `paper1.md` and `variants/`), so
   `paper1.md` stays the one manuscript file of RL-246 §1.0 item 1. If the appendix is edited later, it is edited
   in `paper1.md`, and the drafts file is then a historical render; deleting it is the lead's call at the venue
   pass.
3. **Texts that RL-246 makes conditional on Appendix L**, changed because it is now in:
   - the §2.4 head sentence of Part 2's exploratory block names it ("Two other additions … and Appendix L applies
     the registered rules to simulated sessions.", RLD:30837);
   - RL-246 §5's Section 9 sentence "Appendix L gives its behaviour on simulated sessions." returns, verbatim, after
     "near the floor." (RLD:30955; the drop rule is RLD:30957);
   - the E.0 clause names Appendix L, with the place of Figure 8 still reserved, and says Appendix L was computed
     with no data input from the values Tables 2, 3 and S5 print (PR #1018's run report).
4. **Section 7 within its cap**: the six paragraphs listed under the word census moved to Appendix I with three
   pointers; 2,285 of 2,310 pre-fill.
5. **PDF builder** (`docs/paper/build/paper_pdf.py`), two changes that Appendix L needed to build, with a test that
   failed on each before its fix: (a) a heading's Unicode sub- and superscripts are typeset as in running text,
   because the bold heading font has no "₁" (twelve "energy shift E₁" headings gave twelve TeX "Missing character"
   errors); (b) the reader adds pandoc's `ascii_identifiers`, because a heading id with "ρ" or "₁" did not match its
   PDF destination. Only Appendix L's 15 headings have non-ASCII ids, and nothing links to a heading id.

## Round 3 (lead, 2026-12-05 04:30)

The Sol 6.2 gate on `35bd39d07` (CHANGES_REQUIRED) passed the budget, the move check (151 identical + 8 ruled),
Appendix C, §4.3 and the templates, and asked for three things: (1) the §1.5 label where the body first prints the
derived figures, and the §1.2 label on the (j) paragraph; (2) a printed source in the supplement for seven values
its provenance scan could not match; (3) a full b5 run at the exact head, which is the lead's. The lead asked for
(1) and (2) only, with pinned wording kept byte for byte, notes outside the cap, and no value that a printed or
ruled source does not already give.

1. **§1.5's label at first use.** The fixed preview (RL-246 §2.2) is the body's first print of the derived figures;
   its text cannot carry the label inside it, so the next line, in the same paragraph, reads "(Derived from Tables 2,
   3, 5, 6 and S5; Table S10.)", RL-246 §1.5 (b)'s form (RLD:30754). It names the tables of the rows of Table S10
   behind each figure: 2 (±1.6% to ±11%), 3 and 2 (5% to 31%), 5 and 3 (14.4 and 11.5), 6 (0.25% and 0.16%, under
   0.2%) and S5 (19 to 29 times). The preview's line is unchanged. Eleven words: Section 1 is 1,049 of its 1,050.
2. **§1.2's label on the (j) paragraph.** b6's rendered text for P1-B6-SHOWS is "**What the replication shows.** "
   plus the (j) paragraph, a blank line and the *Floors.* paragraph (`fill_check_b6.py` `fill_shows`), and b6 asks
   that it occur once. A label between the two paragraphs would break that, so "(Appendix C, Phase attribution.)"
   follows the *Floors.* paragraph's last sentence, on the next line. That span as printed at `35bd39d07` (235
   words) occurs once at the new head. Four words: Section 6 is 2,823 of its 2,835.
3. **Provenance notes**, each in the supplement or after Section 11. No note changes a pinned sentence, and no number
   in them is new: each was already printed in the manuscript or in a ruling, as cited.

| Value (gate §6) | Note, and where | Its source |
|---|---|---|
| 128 GB of unified memory (Section 3.1) | "Hardware entry (Section 3.1)", the first paragraph of Appendix F: the machine as Section 3.1 gives it | Section 3.1 (base line 281); in its comment, RL-155 F1's "the 128 GB machine" (RLD:14266), the DIFFICULTY v2 registration §2 ("One Apple M3 Max laptop with 128 GB of memory") and the first-use audit ledger's row |
| 0.59 to 1.01 J (Section 6.3) | Under Table S10 (Appendix H.11): the four absolute-form repeatability-only floors of Table 4 with the small-sample guard of Appendix D.4 and before the drift allowance; the sentence is RL-70's, its ends are rendered from ledger rows, and the four guarded values are printed nowhere | RL-70 (2) (RLD:3714-3718); `fill_check_b5.py` `FLOOR_CLASS`, rows 284 and 285 (in the comment) |
| "within 0.1 J" (the sentence under Table 19) | Under Table S10, and in Table 19's source comment: a tolerance RL-246 §7.1 fixed in that sentence, not a computed value | RL-246 §7.1 (RLD:30969) |
| 0.2% to 0.4% and 1.4% (Section 6.8) | Under Table S10: \|G − F\| ÷ F × 100 to one decimal, rounded to nearest, for the six 8B comparisons and the one 1.7B comparison that differs; G − F as Appendix H.8's cross-session consistency line prints it, F the paired floor session's reported phase energy (Table 6); rendered with the paragraph from the unrounded session values | `fill_check_b6.py` `fill_shows` (P1-B6-SHOWS); `scripts/independent_recompute_b5.py` `cross_window` |
| N1's 1 s pause and 4 December 2026 (Section 9) | "The phase-edge check N1 (design entry for Section 9)", Appendix K after the calibration-coverage paragraph, with RL-238 item 11's label | `docs/registrations/n1_edge_v1.md` §8.4 (the parenthesis) and §8.1 (the label); RL-238 item 11 (RLD:29800); PR #1008 merged at 2026-12-05T00:25:22Z, 16:25 PST on 4 December |
| 36 idle-noise runs, twelve control runs, 128/256/512 tokens, 10/30/90 s (Section 10) | "Design counts of the second configuration (Section 10)", Appendix G.6 after the paragraph on the two looks (the RL-230 placement's home in this file) | RL-181 (RLD:19434) and RL-243 amending RL-240 (RLD:29830) for 36; RL-197 (RLD:23816, 23919) for twelve, the doses and the burns; RL-151 (RLD:13438) for the doses; RL-149 §2.5 (RLD:12541) for the burns; RL-230 §3.6 S-7 (RLD:28753) for the sentence |
| 30 synthetic replay cases (Evidence and code availability) | After the replay paragraph's FACT A01 comment: "The 30 cases are the worked examples E1 to E19 and S1 to S11, one test each, as the test module's docstring lists them" | The docstring (which FACT A01 prints) and the module's 30 test methods, E1-E19 and S1-S11; re-run at this head, "Ran 30 tests … OK" |

   The gate's "an H.8 or S10 row" for the replication percentages became a note under Table S10, not a row. b6
   computes them from unrounded session values, so they are a site's values, not arithmetic on printed ones (RL-246
   §1.5, last sentence), and an S10 row would have needed the seat to recompute seven percentages from rounded
   prints.
4. **Values with no printed source.** None of the seven. One qualification: 128 GB has no record-level source the
   seat could open (the identity pins are custody); its printed sources are Section 3.1 itself, one ruling (RL-155)
   and two repository documents. The lead can compare it with a session's identity pin when filling P1-ID-OS.
5. **Move check.** 160 blocks: 152 identical and the same 8 ruled edits. One more identical block than round 2,
   because the availability range (base 3421-3500) splits at the end of the FACT A01 comment for the inventory line.
   Base line 1758, the blank line after the *Floors.* paragraph, is now a listed disposition: the label and its
   comment end that paragraph, and a new blank line follows. Appendix L's file check is unchanged
   (origin/main `60e2cae7d`).
6. **Not done.** The gate's §5 (f) also notes that Section 1 lacks the phrase "a second implementation of the core
   arithmetic" (the abstract's controlling text omits it). It is not gate item 1 or 2, so it is left for the lead's
   decision, with one word of room left in Section 1.

## Round 4 (lead, 2026-12-05 05:24)

The lead ran `fill_check_b5` (PASS, 162 comparisons, `41b7e577…`) and `fill_check_b6` (PASS, 20 fills) at
`831a3c4b2` and asked for two items.

1. **§4.3 (f) in Section 1.** Before this round, Section 1 named the second program nowhere. The base's only mention
   ("the independent recomputation uses recorded collection-time judgments as inputs") was in Section 1.2's
   chronology paragraph, which moved to Appendix E.0. The preview (§2.2) does not name it. So there was no wording to
   replace, and the phrase is added where §3's Section 1 row puts the registered measurement:
   - contribution 2 now opens "**A pre-registered, blinded measurement with a registered replication** and a second
     implementation of the core arithmetic: reported phase energies …";
   - b6 pins the bold header (`fill_check_b6.py` `S8_NEW`), so the phrase follows it and the header is unchanged;
   - the abstract stays as §2.1 fixes it.

   Paying for the eight words, the roadmap sentence (this seat's text) is eight words shorter: "Sections 2 to 5:
   background, instrument, method and design; Sections 6 and 7: results; Section 8: how AI agents ran the work and
   where controls failed; Sections 9 to 11: limitations, outlook and conclusion." Section 1 stays at 1,049 of
   its 1,050.
2. **Table 14 and N1: a LEAD EXCEPTION extending §4.3 (k) to Table 14.** Table 14's pulse-to-inference cell said the
   inserted-gap experiment "was not run", the text (k) found false in Section 9 once N1 was registered (RLD:30936). It
   now prints Section 9's sentences byte for byte: N1's absent form (b) with RL-243 item 11's label. The coverage
   sentence and the pointer to the paragraphs below are kept. (RL-243 added item 11 to RL-238, RLD:29781-29800;
   round 3's supplement note calls it RL-238 item 11, the same text.)
   - **No shared mechanism existed.** Section 9 uses no BRANCH set or FILL slot: it prints the form true now as
     static text, chosen from public state and re-checked at print (its comment).
   - **One source in the seat.** Both texts come from one constant in the seat's `tools/edits.py`.
   - **A check in the paper.** A new `scripts/paper1_consistency.py` error, `n1-form`, fails if the cell and
     Section 9's paragraph print different N1 sentences, so whichever form or pointer prints at the cutoff must print
     in both.
   - **Comments.** Section 9's comment, the Introduction's ⟨R-N1⟩ comment and a comment at Appendix K's head say so.
     Appendix K's opening paragraph names the changed cell in print.
3. **Move check.** 163 blocks: 153 identical and 10 edited. The edits are the 8 ruled ones, plus `f` and `k14`.
   Base 127-135 splits at contribution 2, and base 3153-3191 at Table 14's row.
4. **For the lead.** Appendix H's opening paragraph (this seat's text, round 1) names N1 ("numbered 6.9 before the
   condensation gave that number to N1") without RL-243 item 11's label. It is outside this round's two items and
   is unchanged. Rewording it to "… gave that number to the phase-edge check of Section 9" would remove the bare
   name.

## Round 5 (lead, 2026-12-05 07:24)

The Sol delta gate on `97d6cce55` returned CHANGES_REQUIRED with two text items, and passed everything else: the
preview bytes, the labels, §4.3 (f), Table 14 against Section 9, the `n1-form` check, the caps, the move check and
Appendix C. Both items change this seat's own text, not base bytes.

1. **Appendix H's opening paragraph.** "(H.9, numbered 6.9 before the condensation gave that number to N1)" is now
   "(H.9, numbered 6.9 before condensation)", the gate's exact replacement. It removes a bare "N1" that RL-243 item
   11's label rule (RLD:29800; RL-246 §1.3 item 11) covers. The only visible "N1" outside a labelled paragraph is
   now the preview's ⟨R-N1⟩ marker.
2. **The 30 replay cases, to Appendix D.** Round 3's sentence listing the 30 cases, with its source comment, moved
   from Evidence and code availability to Appendix D, after D's opening paragraph.
   - The availability statement keeps a pointer: "The 30 cases are listed in Appendix D." The statement is outside
     RL-246 §3's cap (RLD:30868).
   - The move changed only the sentence's subject: "The 30 cases" became "The 30 cases of the minimal replay
     (Evidence and code availability)". The paragraph that introduces the cases stays in the main paper, so the
     sentence needed its antecedent.
3. **Move check.** 164 blocks: 154 identical and the same 10 edits.
   - The new block comes from splitting base 3501-3753 at the end of Appendix D's opening paragraph.
   - Neither item touches base bytes, so the edit list (`tools/edits.py`) is unchanged.
   - The diff against `97d6cce55` is exactly these two changes, and everything from the title through the
     declaration of AI use is byte-identical to `97d6cce55`.
4. **Checks at the head:**
   - census: unchanged (Section 1 at 1,049 of 1,050; 12,462 words before the fill);
   - preview: RL-246 §2.2's two quoted lines each occur once, as whole lines;
   - Appendix C: sha256 `cff6f32f…` at base, at `97d6cce55` and at this head;
   - `paper1_consistency`: 0 errors, 60 warnings, the same messages as round 4; `n1-form` reports nothing;
   - `check_markdown`: the same 2 hard defects;
   - b6 static proxy: 0 of 27 rows differ; b5 blind-safe parts: the same 64 of 67;
   - Appendix L file check: OK;
   - tests: `test_paper1_consistency` (26), `test_paper1_fill_sources` (9), `test_fill_check_b6_pending` and
     `test_paper_build`, all OK, 2 skipped;
   - PDFs: both layouts build (two-column 28 + 149 pages, arXiv 178; 63 tables, 11 figures, 62 fills). The pointer
     prints in paper1.pdf, and the moved sentence and the new H.9 wording print in the supplement;
   - not run: `fill_check_b5` in full and `fill_check_b6`, which the lead runs.
5. **For the lead: the gate's remark on `n1-form`.** The gate notes that the check accepts two different texts when
   neither side has an extractable labelled passage. The present form (b) is covered exactly. I left the check
   unchanged, because the round asked for the two text items only.

## Lead decisions recorded

1. Table [P1-ENCLOSURE] covers the Table 2 sessions only, not the replication sessions; the exploratory scope stays as
   narrow as review asked, and an extension can come at revision. This settles PR #998's first open question.
2. Tables, figures and appendices are numbered by order of appearance in the condensed file, except where RL-246 §1.0
   item 3 keeps literal numbers as keys until the venue pass. This settles PR #998's second open question.

Keys whose final number changes at the venue pass, numbering by order of appearance of each caption, main text first:

- Main-text tables: 12 → 1, 13 → 2, 2 → 3, 3 → 4, 5 stays 5, 19 → 6, 20 → 7, 18 → 8, 7 → 9, 9 → 10, 11 stays 11.
- Supplement tables, after them: 16 → 12, 1 → 13, 4 → 14, 6 and 6a → 15 and 15a, 15 → 16, 8 → 17, 10 → 18, 14 → 19,
  17 → 20; the five keyed tables ([P1-ENCLOSURE], [P1-DRIFT], [P1-H2-SENS], [P1-QUANT-PAIR], [P1-PACKWIDE]) take
  numbers in their places when filled, which shifts the later ones. S1-S10 and E1-E5 keep theirs.
- Figures: 1 stays 1, 8 → 2, 4 → 3, 6 → 4, 7 → 5; in the supplement 2 → 6, 3 → 7, 5 → 8. B1, S1 and S2 keep theirs.
- Appendices A to L already run in order. Section 6.9 is N1's when N1 is in.
