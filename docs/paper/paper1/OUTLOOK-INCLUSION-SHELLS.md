# Paper 1: optional-inclusion shells for the second configuration (RL-230 §3)

4 December 2026. Written by a seat blind to every instrument, control, stability and BYTES value. Rulings are
cited as `RLD:<line>` in `docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md` at `492c636b3` on
`audit/2026-11-10-fable`.

This file holds the text that Paper 1 prints if the idle-noise read (`lm-inst-01`) or the positive control
(`lm-ctl-01`) is in under RL-230 §3.4. `paper1.md` prints the design-only form now (Section 10, S-7's first form)
and carries comments at each site that point here. The fill-index generator does not scan this file, so the
`‹›` slots below are not FILL markers. Each slot is filled only from the ruling that names that look's numbers
(RL-230 §3.5, RLD:28704), never from a look's output directly.

Text marked **ruled** is RL-230's or RL-231's, verbatim except for two changes the lead decided on 2026-12-04 and
marked where they occur: the host phrase of S-1 and S-7 (§2.1), and one word of S-8 (§2.5). Text marked **drafted** is this seat's and returns to the
research lead with the section 10 draft before it prints (RL-230, "What comes back to me", RLD:29000).

## 1. Selection (ruled, RL-230 §3.4, RLD:28691-28700)

- The researcher names one cutoff time; the lead records it in RUN_STATE before `lm-inst-01`'s stage-2
  reservation. Recorded: **2026-12-14 23:59:59 PST** (2026-12-15T07:59:59Z), RUN_STATE item 713, the lead's
  reading of the researcher's "aim for dec 14th".
- A look is **in** if and only if its `PUBLIC.json` is on `main` at the cutoff, by GitHub's activity log. Nothing
  about its numbers enters the test. A look that is in prints whatever it shows, and the paper waits for the ruling
  that names its numbers.
- A look that is **out** prints its design-only sentence (§2.4).
- The two looks are judged separately: the idle-noise paragraph may print without the control.
- The cutoff moves only by the researcher's words in RUN_STATE, and only for a look whose reservation has not been
  made.
- `cl-ctl-02` is deferred past the first print; S-7 gains no lower-dose clause (RL-231 §1, RLD:29026-29029).

| State at the cutoff | Section 10 | Supplement | Section 9 | Section 5.6 and `P1-AVAIL` |
|---|---|---|---|---|
| Neither look in | S-7 first form (now in `paper1.md`) | none | nothing | nothing |
| Idle noise in, control out | S-1, S-3, then S-7's control-alone form | S-1, S-2, S-3, noise table | nothing | the idle-noise read event (§4) |
| Both in | S-1, S-3, S-4, S-5, S-6, S-8 | S-1, S-2, S-3 to S-6, S-8 and its companion sentence, both tables | the §3 sentence | both read events (§4) |
| Control withheld (`ctl01_withheld`) | S-1, S-3, then S-7's withheld form | as idle noise in | nothing | the idle-noise read event |
| A read failed after it began | S-7's failed form for that look | the other look's text, if in | nothing | the failed read's event |

The rows for "withheld" and "failed" combine RL-230 §3.6's S-7 forms with §3.3's placement. That combination is
**drafted**, not ruled.

## 2. Section 10: the inclusion paragraph

Order (ruled, RL-230 §3.3, RLD:28685): S-1, then S-3, S-4 and S-5 as far as each is in, then S-6 and S-8 when the
control is in. RL-9's pilot sentence and design statements about the registered study may stand beside it. No
other number. `paper1.md` already holds the pilot sentence and the design statements; this paragraph replaces only
the S-7 paragraph.

### 2.1 S-1, status (ruled, RLD:28733; host phrase changed, below). First in the supplement and in the section 10 paragraph

> The measurements in this section are not part of this paper's registered analysis. They come from a second configuration of the same measurement host (by its public host label), set up for a separately registered study of agent auditing: Qwen3.8-27B (8-bit) under that study's runtime and start-state gates. Their designs and their print code were fixed before any of their energy was read, each was read once, and they are description: there is no test, no outcome word and no independent recomputation. Their records are held for that study's data release and are not in this paper's release.

**Decided (lead, 2026-12-04).** RL-230 allows "the same laptop" only if the host records confirm it (RLD:28735).
The lead's rule: say it only if public RUN_STATE or process-trace host labels support it, otherwise "the same
measurement host (by its public host label)". S-1 and S-7 here and in `paper1.md` use the second form. Sources:
RUN_STATE item 296 (pointer `host: MBP Mac15,9 (measurement Mac)` for that study's night of 2026-11-12), item 181 (the supervisory agent orchestrates measurement on the MacBook Pro), item 570 (that agent's check of a `ctl-01` span), items 213 and 261 (the MBP for the primary block's campaign and for the replication and BYTES loops). no public label is attached to the look runs themselves; hence the second form.

### 2.2 S-3, idle noise (ruled, RLD:28739)

> With the model loaded and the machine idle for 600 s, the standard deviation of mean power over windows of 10, 40 and 128 s was ‹›, ‹› and ‹› W on the GPU rail, ‹›, ‹› and ‹› W on the sum of the rails, and ‹›, ‹› and ‹› W at DC input, pooled over ‹n› runs. ‹q› of 36 planned runs qualified under rules fixed beforehand; ‹m› were set aside because the runner flagged other load on the machine. One standard deviation of the energy of a 10 s window equals the decode energy of a median ‹› tokens on the GPU rail and ‹› tokens at DC input. This is noise at idle. It is not the detection floor or the attribution floor of Sections 4 and 6, which are defined on the registered estimator and were not computed for this configuration.

### 2.3 S-4, S-5 and S-6, the control (ruled, RLD:28741-28750)

> We ran one physical positive control on this configuration: twelve runs with no experimental condition in which the harness did scripted work that the run's log does not carry (decoding of 128, 256 and 512 extra tokens, a single-core burn of 10, 30 and 90 s, an extra turn, and a split turn with its matched plain turn). Its values were fixed before any of its energy was read, and it was read once, by frozen code, as description. It shows what unlogged work of known size costs on this instrument.

> A least-squares line of the energy of the unlogged call on the number of unlogged tokens had a slope of ‹› J per token on the GPU rail (‹› to ‹› when any one run is left out; ‹n› runs at three doses) and ‹› J per token at DC input (‹› to ‹›), where the value is cut at the end of the call and leaves out a lagging tail. Its intercept is the unlogged call's own prompt processing. At the smallest dose, 128 tokens, the two runs' unlogged decode energy was ‹› and ‹› times idle noise for a window of that length on the GPU rail, and ‹› and ‹› times at DC input. The control's own check, that energy by phase sums to the whole within 1 % and that the burn's energy rises with its length, ‹passed / did not pass (‹all_legs_close›, ‹cpu_burn_order›)›. All twelve runs are in Table ‹n›.

Conditional replacements and additions to S-5 (ruled, RLD:28745-28748):

- If the slope is null: its sentence is replaced by "Fewer than four runs over three doses were usable, so no slope is reported."
- If a multiple carries `under_shortest_window`: add "The decode was shorter than the shortest window measured, so this multiple may be overstated."
- If C5 says the rule would have raised the doses: add "At 128 tokens the unlogged decode was under one standard deviation of 10 s idle noise on both channels. The statements here hold for the doses above it."
- If the qualifier is `no`: the table's caption says "unqualified".

> There were two runs at each dose, on one machine and one model. The unlogged call was scripted, ran in the same process and came immediately before the logged call. The unlogged tokens were the first decoded after a 2,000-token prompt, so their energy per token need not hold later in a turn or at another prompt size. No alarm rule was applied to these runs and no detection rate is reported. Nothing here bears on an agent that hides work, or on what an agent intends.

S-6 always prints with S-4 or S-5.

### 2.4 S-7, the absent forms (ruled, RLD:28752-28756; host phrase changed as in §2.1)

- Neither look is in (the form `paper1.md` prints now):

  > On a second configuration of the same measurement host (by its public host label), set up for a separately registered study of agent auditing, we collected 36 idle-noise runs and a twelve-run positive control with scripted unlogged work (decoding of 128, 256 and 512 extra tokens, a single-core burn of 10, 30 and 90 s, an extra turn, and a split turn with its matched plain turn). Their energy had not been read when this paper was printed, and this paper reports no number from them. That they are absent was decided by date, before any of their energy was read.

- The control alone is out: S-4's first sentence with "collected" for "ran", then "Its energy had not been read when this paper was printed. That it is absent was decided by date, before any of its energy was read."
- `ctl01_withheld`: "The control was collected and was not read: the idle-noise read gave ‹no noise figure at DC input / no qualified run at the control's prompt size / a smallest dose under the noise after two doublings›, and a rule fixed beforehand withholds the read in that case."
- A look that failed after its read began: "The read of ‹› failed after it had started and its single read was spent. No number from it is reported."

### 2.5 S-8, the drift brackets (ruled, RLD:28767-28772; one word changed under §3.8, below). Prints whenever the control's numbers do

> A drift check registered with that study's calibration look measured, on development runs with no condition, how much the energy of a token changed within one generation started from that study's reference state. With prompts of 10,000 and 19,458 tokens the change was at most 2 %. With prompts of 2,000 tokens it was a rise of more than 30 % (12, 36 and 12 runs, in that order; only these brackets are public). The check was a check for one planned test and not a thermal characterization. Whether the large value at the smallest prompt is the machine or the check's estimator at that size has not been examined, and this paper draws no instrument specification from it. This paper's registered analysis has no within-turn drift check; its drift screen compares reference requests across a session (Section 4.7).

Beside it, in the supplement only (ruled, RLD:28770): "One restricted file of that look was read once before its
data release, by the research lead under a named ruling, as a projection of three cell-level statistics on runs
with no condition. A sign and a bracket for each cell were then made public."

**Check of S-8's last sentence against Section 4.7 (RLD:28771), done for this draft.** Section 4.7 of `paper1.md`
at this commit defines a drift screen on reference requests at the start, midpoint and end of a session and no
within-turn check, so the sentence stands as ruled. The lead repeats the check before print.

**One word changed (lead, 2026-12-04).** S-8 as ruled (RL-230 §3.6, RLD:28767-28772) said "a tripwire for one
planned test". RL-230 §3.8 lists "tripwire" among the words Paper 1 does not say (RLD:28776) and names no
replacement. The lead ruled that §3.8, the later and more specific rule, governs: the sentence keeps every other
word and uses "check". The repeated "check ... a check" is the cost of keeping the other words unchanged.
<!-- Source: RL-230 §3.6 S-8 (RLD:28767-28772) and §3.8 (RLD:28776); the lead's decision of 2026-12-04, recorded
in docs/run_reports/2026-12-04-paper1-release-timeline.md, round 2. -->

## 3. Section 9 (ruled, RLD:28686). Only if the control is in

After the first paragraph of Section 9:

> The positive control of Supplement ‹n› used the same counters on another model and does not lift this limitation.

## 4. Section 5.6 and `P1-AVAIL` (placement ruled, RLD:28687; sentences drafted)

RL-230 §3.3 asks for "the read events with their dates, and that these records are not in this release" and gives
no sentence. Drafted, for the end of Section 5.6, one sentence per look that is in:

> The idle-noise read of the second configuration (Supplement ‹n›) was made on ‹date› under its own registration; its records are held for that study's data release and are not in this paper's release.

> The positive control of the second configuration (Supplement ‹n›) was read on ‹date› under its own registration; its records are held for that study's data release and are not in this paper's release.

For `P1-AVAIL`, the same facts in the availability statement's own form: which records of the second configuration
exist, that they are excluded from this release, and where that study's data release will be named.

## 5. The supplement section shell (placement ruled, RLD:28684)

Heading (ruled): **A second configuration: idle noise and a positive control with scripted unlogged work**

Order: S-1, S-2, then the sentences that apply (§2), S-8 and its companion sentence when the control is in, then
two tables.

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

## 6. A later version (ruled, RLD:28698)

If a look that was out is added later:

> The ‹idle-noise read / positive control› was read on ⟨date⟩, after this paper's print of ⟨date⟩; that the first print reported no number from it was decided by date, before any of its energy was read.

## 7. Checks before any of this prints

- **Words.** Search the manuscript for RL-230 §3.8's list (RLD:28774-28784): any K, S or Q word, statistic or
  threshold; "tripwire" (none left: §2.5); "sabotage"; "an energy signature"; "detects", "detected", "catches", a
  detection rate, statistical power, H50 or H90; "detection limit" for this configuration; "pre-registered" or
  "blinded" for these looks without "under a separate registration"; any per-leg value of the instrument look; any
  drift value; any stability figure; the 27B energy per token on a BYTES table or line; the idle noise beside
  Table 3's detection floors; anything about an adversary, another model or another machine.
- **No other number in Section 10** besides the ruled sentences and RL-9's limits (RLD:28685).
- **Not Paper 1's** (RLD:28786-28788; RL-223, RLD:27657-27678): K, S or Q outputs, series-member results, the
  deferred lower-dose control, and the `paper1_data_lock` row (RLD:28940).
- **RL-9's pilot sentence** names the pilot's trajectories with a word that §3.8 excludes. `paper1.md` words it
  "trajectories of the agent behaviour it studied"; the research lead confirms or replaces that wording.
