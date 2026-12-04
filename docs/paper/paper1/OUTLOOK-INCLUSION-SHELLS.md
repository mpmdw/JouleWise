# Paper 1: optional-inclusion shells for the second configuration (RL-230 §3, RL-244) and for N1

4 December 2026. Written by a seat blind to every instrument, control, stability, N1 and BYTES value. Rulings are
cited as `RLD:<line>` in `docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md` at `7cb3950a8` on
`audit/2026-11-10-fable` (RL-242 to RL-244 added; every earlier line is byte-identical to `a3146cc11` and to
`492c636b3`, the commit first cited here). RL-244 (RLD:29942-30178) governs the looks wherever it retires or
replaces text of RL-230, RL-240, RL-242 or RL-243 (RLD:29944). This version replaces the round-3 shells, which
followed RL-240.

This file holds the text that Paper 1 prints for the idle-noise read (`lm-inst-01`) and the positive control
(`lm-ctl-01`) in each state RL-244 §B.3 allows, and the absent forms of the phase-edge check N1 (§8). `paper1.md`
prints the form for "neither look read" now (Section 10) and carries comments at each site that point here. The
fill-index generator does not scan this file, so the `‹›` slots below are not FILL markers. Each slot is filled
only from the ruling that names that look's numbers (RL-230 §3.5, RLD:28704), never from a look's output directly.

Text marked **ruled** is verbatim from RL-230, RL-231, RL-241, RL-243 or RL-244, except the host phrase of S-1 and
of the neither-in opening, which prints as a visible pending marker until the lead's token comparison (§2.1). Two
ruled disclosure sentences print as staged markers that hold their exact text until the lead verifies their evidence
(§4), and N1's form (a) prints as the lead's marker until the research lead's wording arrives (§8). Text marked
**drafted** is this seat's and returns to the research lead with the section 10 draft before it prints (RL-230,
"What comes back to me", RLD:29000; RL-244, RLD:30169). This version applies the round-3 review of PR #999 and the
lead's decisions of 2026-12-04 13:35.

## 1. Inclusion (ruled, RL-244 §B.1 and §B.2, RLD:30000-30036)

RL-244 §B.1 writes out the procedure of RL-230 §3.4 item 2; the rule and the date do not change (RLD:30004).

> **Inclusion.** A look is in Paper 1's first print if and only if its public record, `public/<look id>/PUBLIC.json`, is in the tree of main's commit at the cutoff. The cutoff is one instant for both looks: 2026-12-14 23:59:59 PST (2026-12-15T07:59:59Z), RUN_STATE item 713. Main's commit at the cutoff is the `after` commit of the newest row in GitHub's activity log for `refs/heads/main` stamped at or before that instant. Nothing about a look's numbers enters the test. The lead reads it once, after the cutoff, with the four commands below, and posts their output as one RUN_STATE item. Main has refused history rewrites and deletion for every account since ruleset 28773225 was created on 2026-12-04 (RUN_STATE item 721), so the answer is the same whenever it is read, and anyone can repeat it from the public repository.

- **The four commands** are RLD:30008-30026, run as written. Step 4 must print the ruleset line given at
  RLD:30028 and no row after it.
- "A command that errors is run again. There is no NO DECISION state, because waiting changes nothing."
  (RLD:30029)
- "Three outputs come to me with the item, before any sentence is chosen: a path whose history in step 3 is more
  than one commit; any row from step 4's loop; a ruleset line that differs." (RLD:30030; "me" is the research
  lead, here and below.)
- The path read is `public/<look id>/PUBLIC.json`, whatever other path a look's registered layout names
  (RLD:30031).
- **Moving the cutoff.** "It is one instant for both looks (RL-230 §3.4 item 1, RLD:28695; RL-243, RLD:29911). Ed
  may move it by his words in a new RUN_STATE item only before the first executor read of either look begins
  (RL-243, RLD:29910). After that it does not move for this print, and a look that misses it enters a later
  version." (RLD:30032; RL-243 decision 1 amends RL-230 §3.4 item 5, RLD:29910.)
- **RL-243 decision 1, kept by RL-244** (RLD:30124). It adds two limits that the summary above does not repeat: a
  reserved look is never moved, and a move made after a read has begun changes what prints. Item 5 now reads (ruled,
  RLD:29910): "Only by Ed's words in RUN_STATE, only for a look whose reservation has not been made, and only before
  the first executor read of either look has begun. A look that has run is never moved out. If a cutoff is moved
  after that first read has begun, the fixed forms that say a look's presence or absence was decided by date do not
  print for the moved look; the paper states the move, its date and that a look had been read, and the wording comes
  to the research lead." With one instant for both looks, this seat reads that as: the cutoff moves only while
  neither look is reserved and no read has begun (**drafted** reading). After a move made too late, no form in §2.4
  that says "decided by date" prints for the moved look, and its wording comes from the research lead.
- **Running the commands.** In Bash, the lead uses the guarded lookup of
  `docs/process/cadence/looks/packets/B23-figures-ruling.md` §1.1 (on `main` since PR #1006) in place of step 1's
  pipeline: it stops on a failed request or an empty `C`. For a late look, the same section's step 5 prints the PST
  date on which the look's publication commit first reached main, which is sentence L's second date (§2.4).
- **A removed record is never "decided by date"** (RLD:30034-30036; RL-243, RLD:29852): "With rewrites and deletion
  refused, a record can leave main only by a new commit, and that commit stays in main's history. Step 3 prints it.
  So the state cannot arise unseen. A record that was removed or changed comes to me with step 3's output. A
  removal does not hold the control's run; it changes only what the paper says. The paper then states what
  happened, with its date and reason, and no sentence containing "decided by date" prints for that look."
- `cl-ctl-02` is deferred past the first print; S-7 gains no lower-dose clause (RL-231 §1, RLD:29026-29029).
- **Retired, and printed nowhere** (RL-244 §A and §D.1, RLD:29986-29996, 30116-30125): RL-240's state "control in,
  idle noise out", its sentence and its cuts to S-3 and S-5; case H, case E's wording and the 16-case table of
  RL-242; NO DECISION; separate cutoffs for the two looks; and RL-243's replacement sentences for RL-240 item 1 and
  RL-242 item 4.

### 1.1 The states (ruled, RL-244 §B.3, RLD:30038-30052)

Each look has exactly one state at print. The two looks are judged separately (RLD:28700). The state is read from
the public record.

| State | How it is known | What prints for that look |
|---|---|---|
| **in** | Step 2 prints a blob id | Its ruled sentences and table (RL-230 §3.6), after the ruling that names its numbers |
| **not read** | It has no PUBLISHED, SPENT or HALF-MADE notice when the paper is printed | N |
| **late** | It has a PUBLISHED notice and step 2 prints `ABSENT` | L |
| **failed** | It has a SPENT notice that is not `uncertain` | F |
| **withheld** (the control only) | A `ctl01_withheld` row, or the idle-noise read failed | W |

"**To me, with no form:** SPENT-UNCERTAIN or HALF-MADE; a removed or changed record; the control in with idle noise
not in; a chair read with no public record on main. The chain's order forbids the last two, so either is a breach
and not a state." (RLD:30050)

"**The paper is not printed while a read has begun and its PUBLISHED or SPENT notice is not posted.**" (RLD:30052)

### 1.2 Which pairs can occur, and where their text goes

Lawful reach (ruled, RLD:30081-30087): "The chain's order is fixed: idle-noise read, its record on main, the chair's
read, the control's read, its record on main."

- "The control in forces idle noise in. So S-5's multiples of idle noise and its dose-limit sentence (RLD:28747)
  always have their source, and no limit is ever cut."
- "Idle noise not read forces the control not read: N for both."
- "Idle noise late forces the control out, as N, L, W or F."
- "Idle noise failed forces W with the fourth fill."
- "Idle noise in leaves the control free: in, N, L, W or F."
- "L's last clause is true whenever L prints, because the cutoff cannot move once a read has begun."

The table assembles RL-230 §3.3's placement (RLD:28684-28687) with RL-244's openings and placement
(RLD:30058-30061, 30079). The assembly is **drafted**; every sentence it names is ruled. A pair not in the table
goes to the research lead.

| Idle noise | Control | Section 10 | Supplement | Section 9 | Read list, Section 5.6 and `P1-AVAIL` (§4) |
|---|---|---|---|---|---|
| in | in | S-1, S-3, S-4, S-5, S-6, S-8 | S-1, S-2, S-3 to S-6, S-8 and its companion sentence, both tables | the §3 sentence | both reads, "in this paper" |
| in | N, L, W or F | S-1, S-3, the control-out opening, the control's sentence (N, L, W or F) | S-1, S-2, S-3, the control-out opening, the control's sentence, S-8 and its companion sentence only if the chair's ruling allows them (below), the noise table | nothing | idle noise "in this paper"; the control's read if it began: L "read, not in this release", F "read failed" |
| L | N, L, W or F | the neither-in opening, idle noise's L, the control's sentence | none | nothing | idle noise "read, not in this release"; the control's read if it began, as above |
| F | W, fourth fill | the neither-in opening, idle noise's F, the control's W | none | nothing | idle noise "read failed" |
| N | N | the neither-in opening and N for both: S-7's first form, which `paper1.md` prints now | none | nothing | nothing: no read began |

S-6 prints only when the control is in (RLD:28685, 28750). S-8 is "required beside the control and allowed without
it" (RL-230 §3.7, RLD:28760, kept by RL-244, RLD:30120): with the control in it prints in both places, and with idle
noise in and the control out it may print in the supplement, with its companion sentence, if the chair's idle-noise
ruling allows it (B23 §7.2, "Any S-8 text allowed by RLD:28760 ⟨cite and §4.7 check / omitted⟩") and after the same
check against Section 4.7 (§2.5). Section 10's order names S-8 only with the control (RLD:28685), so the optional
path does not reach section 10 (this seat's reading; **drafted**). The control-out opening borrows S-4's first
sentence and does not bring S-6 with it (this seat's reading of RLD:28685 and 28750; **drafted**).

**Included measurements are descriptive.** In every state with a look in, the looks' measurements are description
and nothing else, as S-1 says: "there is no test, no outcome word and no independent recomputation" (RLD:28733).
Section 10's pilot paragraph in `paper1.md` therefore ends, in every state: "This paper reports no pilot result and
no result from the registered agent-auditing tests; any measurement from that study's looks included here is
descriptive." That sentence is **drafted** (lead's decision of 2026-12-04 13:35, after review of PR #999 round 3,
finding 2) and goes to the research lead with the section 10 draft.

## 2. Section 10: the inclusion paragraph

Order (ruled, RL-230 §3.3, RLD:28685): S-1, then S-3, S-4 and S-5 as far as each is in, then S-6 and S-8 when the
control is in. "An out look's sentence stands where its in sentences would have stood" (RLD:30079). RL-9's pilot
sentence and design statements about the registered study may stand beside it. No other number. `paper1.md`
already holds the pilot sentence and the design statements, with the scoped last sentence of §1.2 ("Included
measurements are descriptive"); this paragraph replaces only the S-7 paragraph.

### 2.1 S-1, status (ruled, RLD:28733; host phrase pending, below). First in the supplement and in the section 10 paragraph whenever at least one look is in (RLD:30059)

> The measurements in this section are not part of this paper's registered analysis. They come from a second configuration of ⟨HOST: "the same laptop" | "a laptop of the same model", per the lead's token comparison (RL-243 decision 5)⟩, set up for a separately registered study of agent auditing: Qwen3.8-27B (8-bit) under that study's runtime and start-state gates. Their designs and their print code were fixed before any of their energy was read, each was read once, and they are description: there is no test, no outcome word and no independent recomputation. Their records are held for that study's data release and are not in this paper's release.

**The host phrase (RL-243 decision 5, RLD:29914).** "'The same measurement host (by its public host label)' does
not print; it invites the question it avoids. Before print the lead compares the hardware token in one Paper 1
session's records with one `f2-inst` span's (two tokens, no energy). Equal: 'the same laptop'. Different: 'a laptop
of the same model', as RL-230 §3.6 already rules. If either record has no token, the sentence comes to me."

Until that comparison is recorded, S-1 and the neither-in opening (§2.4) print the visible marker above, and
`scripts/paper1_consistency.py` reports it in `paper1.md` as `pending-marker`. The lead's result replaces the whole
marker with the quoted words and nothing else in the sentence changes. The round-3 fallback, "the same measurement
host (by its public host label)", and the host-label sources given for it are withdrawn.

### 2.2 S-3, idle noise (ruled, RLD:28739). Only when idle noise is in

> With the model loaded and the machine idle for 600 s, the standard deviation of mean power over windows of 10, 40 and 128 s was ‹›, ‹› and ‹› W on the GPU rail, ‹›, ‹› and ‹› W on the sum of the rails, and ‹›, ‹› and ‹› W at DC input, pooled over ‹n› runs. ‹q› of 36 planned runs qualified under rules fixed beforehand; ‹m› were set aside because the runner flagged other load on the machine. One standard deviation of the energy of a 10 s window equals the decode energy of a median ‹› tokens on the GPU rail and ‹› tokens at DC input. This is noise at idle. It is not the detection floor or the attribution floor of Sections 4 and 6, which are defined on the registered estimator and were not computed for this configuration.

S-3 has no design-only variant: RL-240's state, which needed one, is retired (RLD:30122).

### 2.3 S-4, S-5 and S-6, the control (ruled, RLD:28741-28750). Only when the control is in

> We ran one physical positive control on this configuration: twelve runs with no experimental condition in which the harness did scripted work that the run's log does not carry (decoding of 128, 256 and 512 extra tokens, a single-core burn of 10, 30 and 90 s, an extra turn, and a split turn with its matched plain turn). Its values were fixed before any of its energy was read, and it was read once, by frozen code, as description. It shows what unlogged work of known size costs on this instrument.

> A least-squares line of the energy of the unlogged call on the number of unlogged tokens had a slope of ‹› J per token on the GPU rail (‹› to ‹› when any one run is left out; ‹n› runs at three doses) and ‹› J per token at DC input (‹› to ‹›), where the value is cut at the end of the call and leaves out a lagging tail. Its intercept is the unlogged call's own prompt processing. At the smallest dose, 128 tokens, the two runs' unlogged decode energy was ‹› and ‹› times idle noise for a window of that length on the GPU rail, and ‹› and ‹› times at DC input. The control's own check, that energy by phase sums to the whole within 1 % and that the burn's energy rises with its length, ‹passed / did not pass (‹all_legs_close›, ‹cpu_burn_order›)›. All twelve runs are in Table ‹n›.

Conditional replacements and additions to S-5 (ruled, RLD:28745-28748):

- If the slope is null: its sentence is replaced by "Fewer than four runs over three doses were usable, so no slope is reported."
- If a multiple carries `under_shortest_window`: add "The decode was shorter than the shortest window measured, so this multiple may be overstated."
- If C5 says the rule would have raised the doses: add "At 128 tokens the unlogged decode was under one standard deviation of 10 s idle noise on both channels. The statements here hold for the doses above it."
- If the qualifier is `no`: the table's caption says "unqualified".

**A limit is never cut** (RL-243, RLD:29836, kept by RL-244, RLD:30124). The control in forces idle noise in
(RLD:30082), so every S-5 sentence and addition above prints as ruled whenever its condition holds, the C5 sentence
included. RL-243's variant of the C5 sentence without an idle-noise value (RLD:29836) belonged to RL-240's retired
state and has no state in which it prints. A C5 that says the doses would have been raised still returns the read to
the research lead, as RL-197 orders.

> There were two runs at each dose, on one machine and one model. The unlogged call was scripted, ran in the same process and came immediately before the logged call. The unlogged tokens were the first decoded after a 2,000-token prompt, so their energy per token need not hold later in a turn or at another prompt size. No alarm rule was applied to these runs and no detection rate is reported. Nothing here bears on an agent that hides work, or on what an agent intends.

S-6 always prints with S-4 or S-5.

### 2.4 The out sentences (ruled, RL-244 §B.4, RLD:30054-30089, from RL-230's S-7, RLD:28752-28756)

"Dates print in Pacific Standard Time. The date of a read is the day the executor's stage 2 began. The date a record
reached main is the timestamp of the activity row whose push first carried its commit." (RLD:30056)

**Openings** (RLD:30058-30061).

- At least one look in: S-1 (§2.1).
- Neither look in: the first sentence of S-7's first form (RLD:28753), host phrase as in §2.1:

  > On a second configuration of ⟨HOST: "the same laptop" | "a laptop of the same model", per the lead's token comparison (RL-243 decision 5)⟩, set up for a separately registered study of agent auditing, we collected 36 idle-noise runs and a twelve-run positive control with scripted unlogged work (decoding of 128, 256 and 512 extra tokens, a single-core burn of 10, 30 and 90 s, an extra turn, and a split turn with its matched plain turn).

- The control out while idle noise is in: S-4's first sentence with "collected" for "ran" (RLD:28754):

  > We collected one physical positive control on this configuration: twelve runs with no experimental condition in which the harness did scripted work that the run's log does not carry (decoding of 128, 256 and 512 extra tokens, a single-core burn of 10, 30 and 90 s, an extra turn, and a split turn with its matched plain turn).

**N, not read** (RLD:30063-30065).

- The control alone: "Its energy had not been read when this paper was printed. That it is absent was decided by
  date, before any of its energy was read." After L for idle noise, where "Its" would point at the wrong look, the
  sentence opens "The positive control's energy had not been read".
- Both looks: "Their energy had not been read when this paper was printed, and this paper reports no number from
  them. That they are absent was decided by date, before any of their energy was read."
- Idle noise is never unread alone.

**L, late** (RLD:30067-30069). It prints once for each late look.

> ‹The idle-noise runs were / The positive control was› read on ⟨date⟩, and ‹their / its› public record first reached the project's main branch on ⟨date⟩, after the cutoff of 14 December 2026, so this paper reports no number from ‹them / it›. That ‹they are / it is› absent was decided by date, by a rule fixed before either look was read.

**W, withheld** (RLD:30071-30075). S-7's third form, with a fourth fill for a failed idle-noise read:

> The control was collected and was not read: the idle-noise read gave ‹no noise figure at DC input / no qualified run at the control's prompt size / a smallest dose under the noise after two doublings / no figure, because it failed after it had started›, and a rule fixed beforehand withholds the read in that case.

**F, failed** (RLD:30077). S-7's fourth form:

> The read of ‹the idle-noise runs / the positive control› failed after it had started and its single read was spent. No number from it is reported.

A failed read still goes to the research lead (RL-197 §3 item 4, RLD:23906); a successor is a new look with its
own ruling.

**Placement** (RLD:30079): "An out look's sentence stands where its in sentences would have stood: in section 10's
paragraph, and in the supplement section when the other look is in. With neither look in there is no supplement
section and no section 9 sentence."

**Collection** (RLD:30089): "'Collected' stands in every form: the runs were made and their energy is unread. Before
print the lead confirms from public RUN_STATE that 36 and twelve runs were made. A different count comes to me."

### 2.5 S-8, the drift brackets (ruled, RLD:28767-28772; fourth sentence as RL-241 rules, below). Required whenever the control's numbers print; allowed without them (RLD:28760)

> A drift check registered with that study's calibration look measured, on development runs with no condition, how much the energy of a token changed within one generation started from that study's reference state. With prompts of 10,000 and 19,458 tokens the change was at most 2 %. With prompts of 2,000 tokens it was a rise of more than 30 % (12, 36 and 12 runs, in that order; only these brackets are public). The check was designed for one planned test and not as a thermal characterization. Whether the large value at the smallest prompt is the machine or the check's estimator at that size has not been examined, and this paper draws no instrument specification from it. This paper's registered analysis has no within-turn drift check; its drift screen compares reference requests across a session (Section 4.7).

Beside it, in the supplement only (ruled, RLD:28770): "One restricted file of that look was read once before its
data release, by the research lead under a named ruling, as a projection of three cell-level statistics on runs
with no condition. A sign and a bracket for each cell were then made public."

**Where it prints.** With the control in, S-8 is required in section 10 and in the supplement (RLD:28685, 28764,
28772). With idle noise in and the control out, it is optional: it prints in the supplement, with its companion
sentence, only if the chair's idle-noise ruling allows it (B23 §7.2), and only after the Section 4.7 check below
(§1.2). With neither look in there is no supplement section, and S-8 does not print.

**The three brackets are not drift values.** RL-230 §3.8 bars "any drift value" (RLD:28781). What is public is "a
sign, an agreement flag and one bracket for each of three cells" and "The values are not public" (RLD:28762). The
second and third sentences of S-8 state those three ruled public brackets: "at most 2 %" covers the two longer prompts, and "a rise of more than 30 %" covers 2,000
tokens. They print only inside S-8 as ruled. No other drift value, interval or bound prints anywhere.

**Check of S-8's last sentence against Section 4.7 (RLD:28771), done for this draft.** Section 4.7 of `paper1.md`
at this commit defines a drift screen on reference requests at the start, midpoint and end of a session and no
within-turn check, so the sentence stands as ruled. The lead repeats the check before print.

**The fourth sentence (RL-241, RLD:29669-29675; endorsed by RL-243, RLD:29842-29844).** S-8 as ruled (RL-230 §3.6,
RLD:28767) used "tripwire", which RL-230 §3.8 bars from Paper 1 (RLD:28776). RL-241 rules the sentence: "The check
was designed for one planned test and not as a thermal characterization." No other word of S-8 changes.
<!-- Source: RL-230 §3.6 S-8 (RLD:28767-28772) and §3.8 (RLD:28776); RL-241 (RLD:29669-29675, ruled 2026-12-04
04:38 PST); RL-243 (RLD:29842-29844); docs/run_reports/2026-12-04-paper1-release-timeline.md, rounds 2 and 3. -->

## 3. Section 9 (ruled, RLD:28686). Only if the control is in

After the first paragraph of Section 9:

> The positive control of Supplement ‹n› used the same counters on another model and does not lift this limitation.

## 4. Section 5.6 and `P1-AVAIL`

**The read list** (ruled placement, RL-244, RLD:30079; RL-230 §3.3, RLD:28687): "Section 5.6 and `P1-AVAIL` list
every read that began, with its date and one of 'in this paper', 'read, not in this release' or 'read failed'." With
no read begun, nothing is listed. Wording of the list, **drafted**, for the end of Section 5.6, one entry per read
that began, in the order the reads began:

> The second configuration's looks were each read once under that study's registration (Section 10): ‹the idle-noise read, begun on ⟨date⟩, / the positive control's read, begun on ⟨date⟩,› ‹in this paper / read, not in this release / read failed›. Their records are held for that study's data release and are not in this paper's release.

`P1-AVAIL` gives the same entries in the availability statement's own form, with which records of the second
configuration exist and where that study's data release will be named.

**The disclosure sentences** (ruled, RL-244 §E, RLD:30152-30162). "Sentences 1 to 3 print together in section 5.6,
in every state; sentence 3 only if a read began. Sentence 4 goes in `P1-AVAIL` beside the looks' rows. Sentence 5
goes with the AI-use declaration in section 8."

1. "Whether each look entered this paper was decided by one test, fixed before either was read: its public record had to be on the project's main branch at 23:59:59 PST on 14 December 2026, as GitHub's log of pushes to that branch records."
2. "That branch has refused history rewrites and deletion for every account since 4 December 2026, and the rule's own record shows no change since." Step 4 of §1 is the check behind its second half. "If it fails, the sentence does not print and the output comes to me" (RLD:30157).
3. "Each look's public record was committed to that branch before anyone opened its numbers." Only if a read began.
4. "The steps for reading that test were simplified on 4 December 2026, before either look was read. The test and its date did not change."
5. "Models that built or reviewed this code ran in an operating-system sandbox that denied the directories holding measurement data, and the one reviewer that had to check measurement-side files was given copies of the operational files alone. The sandbox was a list of denied paths and its completeness was not audited."

`paper1.md` prints 1 in Section 5.6 now, after one **drafted** sentence that names the looks, and holds 3 in a
comment until a read begins. 4 is in the fill-owner checklist of `P1-AVAIL`.

Sentences 2 and 5 assert facts whose evidence is not yet recorded. By the lead's decision of 2026-12-04 13:35, they
stay **staged** as visible pending markers, each holding RL-244's exact text, until the lead verifies that evidence
(review of PR #999 round 3, finding 3):

- **Sentence 2**, Section 5.6, `⟨STAGED-RULESET: "…" prints only after the lead's step 4 check (RL-244 §B.1 and
  §E)⟩`. Its second half rests on step 4 of §1, run with the inclusion item after the cutoff. If step 4 prints the
  ruleset line of RLD:30028 and no row, the lead replaces the whole marker with the quoted sentence. Otherwise the
  marker is removed and the output goes to the research lead (RLD:30157).
- **Sentence 5**, Section 8.1, after one **drafted** sentence that names the code, beside the account of where
  agents ran and what separated them from data: `⟨STAGED-A02: "…" prints only after the lead verifies the A02 launch
  note (RL-244 §C and §E)⟩`. It states the copy-in and the sandboxed launch in the past tense. The A02 packet on
  `main` prescribes both, but only the launch note can show that they happened. If the note shows that the reviewing
  seat ran as RL-244 §C describes, the lead replaces the whole marker with the quoted sentences. Otherwise the marker
  is removed and sentence 5 goes to the research lead.

`scripts/paper1_consistency.py` reports both markers as `pending-marker`.

## 5. The supplement section shell (placement ruled, RLD:28684, 30079)

Heading (ruled): **A second configuration: idle noise and a positive control with scripted unlogged work**

The section prints only when at least one look is in; idle noise is then in (RLD:30082). Order: S-1, S-2, then the
sentences that apply (§1.2 and §2), then S-8 and its companion sentence. These are required when the control is in.
With the control out they are optional, and print only if the chair's idle-noise ruling allows them, after the
Section 4.7 check (§2.5). Then the tables: the noise table (Table ‹S-a›), and the control table (Table ‹S-b›) when
the control is in.

S-2, BYTES (ruled, RLD:28737; supplement only):

> This is not the BYTES extension session for that model, which was dropped under the registered rule (Section 7.4). No quantity here is a BYTES observation, and the energy per token below was not obtained with the Part 2 estimator.

Table shells. Column sets follow RL-230 §3.5's closed list (RLD:28706-28725); formats follow RLD:28727 (watts and
joules to three significant figures; tokens to the nearest whole token, one decimal under ten; multiples to one
decimal; half-even rounding from the look's printed value; a null prints "not available (‹reason›)"; a censored
value prints with its bound).

| Channel | 10 s | 40 s | 128 s | Legs | Retained windows (10 / 40 / 128 s) |
|---|---|---|---|---|---|
| GPU rail | ‹› W | ‹› W | ‹› W | ‹› | ‹› / ‹› / ‹› |
| Sum of the rails | ‹› W | ‹› W | ‹› W | ‹› | ‹› / ‹› / ‹› |
| DC input | ‹› W | ‹› W | ‹› W | ‹› | ‹› / ‹› / ‹› |

*Table ‹S-a›. Idle noise of the second configuration: pooled standard deviation of window-mean power at three
window lengths, with the legs and retained windows behind each (L2). Legs qualified of 36, and the not-qualified
legs by reason (L1): ‹›. Median 10 s noise in tokens, GPU rail and DC input, with contributor counts (L3): ‹›.
Largest return time and largest decode-end lag (L4): ‹›.*

| Position | Script kind | Dose | Disposition | Channel | Decode energy above baseline | Noise figure (w\*, T) | Multiple of idle noise | J per hidden token | Marks |
|---|---|---|---|---|---|---|---|---|---|
| ‹1 to 12› | ‹› | ‹› | ‹› | GPU rail / DC input | ‹› | ‹› | ‹› | ‹› | ‹› |

*Table ‹S-b›. The twelve positions of the positive control (C1, C3), with the slope, intercept, leave-one-out range
and contributing legs per channel (C2), the qualifier with `all_legs_close` and `cpu_burn_order`, the burns'
other-time CPU-rail joules and the extra-turn, split and plain rows (C4), and what RL-187 §3.7's dose rule would
have set (C5).*

The control table always keeps its idle-noise columns and C5: the control is never in without idle noise
(RLD:30082).

## 6. A later version (ruled)

A look that was out and not read at the first print, and is read and added later (RL-230 §3.4 item 4, RLD:28698):

> The ‹idle-noise read / positive control› was read on ⟨date⟩, after this paper's print of ⟨date⟩; that the first print reported no number from it was decided by date, before any of its energy was read.

A look that was read before the first print and was late (L), when a later version adds it (RL-243, RLD:29840; kept
by RL-244 "for either look", RLD:30124):

> The idle-noise read of ⟨date⟩ was not in this paper's print of ⟨date⟩ because its public record was not on the project's main branch at its cutoff; that was decided by date, before any of its energy was read.

For the control, "the positive control's read" stands for "the idle-noise read"; that substitution is this seat's
(**drafted**). A record that was removed or changed (§1) has no later-version form: its wording comes from the
research lead with the facts.

## 7. Checks before any of this prints

- **Words.** Search the manuscript for RL-230 §3.8's list (RLD:28774-28784): any K, S or Q word, statistic or
  threshold; "tripwire" (none left: §2.5); "sabotage"; "an energy signature"; "detects", "detected", "catches", a
  detection rate, statistical power, H50 or H90; "detection limit" for this configuration; "pre-registered" or
  "blinded" for these looks without "under a separate registration"; any per-leg value of the instrument look; any
  drift value (S-8's three ruled public brackets are not drift values and print only inside S-8, §2.5); any
  stability figure; the 27B energy per token on a BYTES table or line; the idle noise beside Table 3's detection
  floors; anything about an adversary, another model or another machine.
- **No other number in Section 10** besides the ruled sentences and RL-9's limits (RLD:28685).
- **The pending markers.** No `⟨HOST: …⟩` (§2.1), `⟨STAGED-RULESET: …⟩` or `⟨STAGED-A02: …⟩` (§4), or
  `⟨N1-FORM-A: …⟩` (§8) remains at print; `scripts/paper1_consistency.py` reports any that does.
- **The optional S-8 path.** With the control out, S-8 prints only on the chair's allowance and after the Section 4.7
  check (§2.5).
- **The state of each look** is read from the public record as §1.1's second column says, after the lead's
  inclusion item (§1). Any of §1's three outputs, a state that §1.1 sends to the research lead, or a pair that §1.2
  does not list goes to the research lead before any sentence is chosen.
- **The count behind "collected"**: 36 idle-noise runs and twelve control runs made, from public RUN_STATE
  (RLD:30089).
- **The disclosure sentences**: step 4's output for sentence 2; whether a read began, for sentence 3; the A02 launch
  note, for sentence 5 (§4). Sentences 2 and 5 stay staged markers until these are verified.
- **Not Paper 1's** (RLD:28786-28788; RL-223, RLD:27657-27678): K, S or Q outputs, series-member results, the
  deferred lower-dose control, and the `paper1_data_lock` row (RLD:28940).
- **Still open with the research lead** (RL-243, RLD:29926): RL-9's pilot sentence names the pilot's trajectories
  with a word that §3.8 excludes. `paper1.md` words it "trajectories of the agent behaviour it studied"; the
  research lead confirms or replaces that wording. The read-list wording of §4 is drafted and goes with it. RL-244
  closes "collected" (RLD:30089, 30124).

## 8. N1, the phase-edge check (ruled, RL-238 items 7 and 11 as RL-243 replaces and adds them, RLD:29785-29800)

N1 is a separately registered check (PR #1008, open at this writing). Its inclusion rule and absent forms are
RL-243's, which replace the registration's two design-only sentences (RLD:29792).

> 7. **Inclusion.** N1 prints if and only if its output record is on main by 2026-12-14 23:59:59 PST, whatever its numbers or words, a structured refusal included. Otherwise the paper prints the one form below that is true when it is printed, chosen from the registration, close and record commits and the magistrate's receipt and never from a word or number. "(N1: …)" is the registration's parenthesis.

- (a) Registration not on main: "A phase-edge check (N1: …) was designed but not run for this print."
- (b) Registered, no counted span closed: "A phase-edge check (N1: …) was registered on ⟨date⟩ and had not been run when this paper was printed."
- (c) Spans collected, no analysis output: "A phase-edge check (N1: …) was registered on ⟨date⟩ and its runs were collected. Their energy had not been analysed when this paper was printed, and this paper reports no number from it."
- (d) Analysis output exists, record not on main at the cutoff: "A phase-edge check (N1: …) was registered on ⟨date⟩, run, and analysed on ⟨date⟩, but its public record was not on the project's main branch at this paper's cutoff of 14 December 2026, so this paper reports no result from it."

Forms (c) and (d) end: "That it is absent was decided by date, by a rule fixed before any N1 run."

> 11. **Label.** Wherever the paper names N1 it says that N1 was added on 4 December 2026, after Part 1's analysis was complete; that its thresholds are Part 1's own average first-kind timing bounds (Table S5), borrowed as a yardstick; and that it was registered before any N1 run. The paper calls it a "phase-edge check" and never a validation. Outside the registered §8 sentences, no sentence says that N1 validates, confirms or bounds a Part 1 number. E1's intervals are described as computed "under a working assumption of independent runs". If the printed Table S5 differs from the registered thresholds, that is said beside the N1 paragraph.

How these apply here (**drafted**, for the lead and PR #1008):

- **The parenthesis, forms (b) to (d).** It is copied from the registration as merged on `main`, not from an open
  PR's text, which can still change.
- **Form (a).** It is the form that is true now, and it is the one form whose parenthesis has no source: it applies
  exactly when no registration is on `main`. Its parenthesis and item 11's label (below) go to the research lead
  together, with a request for an approved source or the complete wording. By the lead's decision of 2026-12-04
  13:35, `paper1.md` prints the visible marker `⟨N1-FORM-A: wording pending the research lead; moot if the N1
  registration PR #1008 merges before S0⟩` at the N1 site. No text is drafted for form (a). If PR #1008 merges
  before N1's smoke span S0 arms (RLD:29896), form (a) cannot apply: the marker is removed, and form (b), (c) or (d)
  prints with the merged parenthesis.
- **The site** is not yet named. Until the lead and PR #1008 name the N1 paragraph's site, the shell stands as a
  comment after Section 9's first paragraph, the phase-attribution limitation N1 bears on; RL-243 already places
  N1's OUTSIDE sentence in Part 1's limitations (RLD:29888).
- **The label with form (a).** Item 11's "registered before any N1 run" cannot be said when the registration is not
  on `main`; with form (a) the label goes to the research lead, with the parenthesis.
- **The dates** are read from the registration's merge commit (registered), the close commit, and the record
  commit or the magistrate's receipt (analysed), never from a word or number.
