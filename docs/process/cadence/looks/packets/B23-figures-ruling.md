# B23. Chair ruling 3: the figures and first-print forms for the ALIGN looks

**Binds:** RL-244 §§A, B and E (RLD:29973-30089, 30152-30169), RL-230 §§3.3–3.8
(RLD:28680-28784) and §6.2 row 23 (RLD:28914), RL-243's host phrase and cutoff
(RLD:29910-29914), and RS713 and RS721. A14 and B22 verify publication immediately.
This ruling follows the shared cutoff.

## 1. Inclusion at the cutoff

Run the guarded step 1 in §1.1, then continue with `git fetch origin main` and steps 2–4 below.
For sentence L, also run step 5 in §1.1.

<!-- verbatim RLD:30002-30032 begin -->
### B.1 The rule

This text replaces SPEC-V2 §3 and B23 §1. It is RL-230 §3.4 item 2 (RLD:28696) with its procedure written out. The rule and the date do not change.

> **Inclusion.** A look is in Paper 1's first print if and only if its public record, `public/<look id>/PUBLIC.json`, is in the tree of main's commit at the cutoff. The cutoff is one instant for both looks: 2026-12-14 23:59:59 PST (2026-12-15T07:59:59Z), RUN_STATE item 713. Main's commit at the cutoff is the `after` commit of the newest row in GitHub's activity log for `refs/heads/main` stamped at or before that instant. Nothing about a look's numbers enters the test. The lead reads it once, after the cutoff, with the four commands below, and posts their output as one RUN_STATE item. Main has refused history rewrites and deletion for every account since ruleset 28773225 was created on 2026-12-04 (RUN_STATE item 721), so the answer is the same whenever it is read, and anyone can repeat it from the public repository.

```sh
# 1. main's commit at the cutoff: C is the last field of this row
gh api --paginate 'repos/mpmdw/JouleWise/activity?ref=refs/heads/main&per_page=100' \
  --jq '.[] | select(.timestamp <= "2026-12-15T07:59:59Z") | [.id, .timestamp, .activity_type, .after] | @tsv' | head -1
git fetch origin main
for look in lm-inst-01 lm-ctl-01; do
  # 2. a blob id means IN; ABSENT means OUT
  git rev-parse --verify -q "$C:public/$look/PUBLIC.json" || echo "ABSENT $look"
  # 3. the path's whole history on main: one commit, or none
  git log --format='%H %cI %s' origin/main -- "public/$look/PUBLIC.json"
done
# 4. the ruleset is as item 721 records it, and the log shows no rewrite since
gh api repos/mpmdw/JouleWise/rulesets/28773225 \
  --jq '[.enforcement, .updated_at, (.bypass_actors|length), ([.rules[].type]|join(","))] | @tsv'
for t in force_push branch_deletion; do
  gh api --paginate "repos/mpmdw/JouleWise/activity?ref=refs/heads/main&per_page=100&activity_type=$t" \
    --jq '.[] | select(.timestamp >= "2026-12-04T18:27:43Z") | [.id, .timestamp, .activity_type] | @tsv'
done
```

- Step 4 must print `active	2026-12-04T10:27:43.507-08:00	0	non_fast_forward,deletion` and no row after it.
- **A command that errors is run again.** There is no NO DECISION state, because waiting changes nothing.
- **Three outputs come to me with the item, before any sentence is chosen:** a path whose history in step 3 is more than one commit; any row from step 4's loop; a ruleset line that differs.
- **The path is the rule's.** If a look's registered layout names another repository path, the same bytes are also committed at `public/<look id>/PUBLIC.json`, and this path is the one read.
- **Moving the cutoff.** It is one instant for both looks (RL-230 §3.4 item 1, RLD:28695; RL-243, RLD:29911). Ed may move it by his words in a new RUN_STATE item only before the first executor read of either look begins (RL-243, RLD:29910). After that it does not move for this print, and a look that misses it enters a later version.
<!-- verbatim end -->

### 1.1. Guarded lookup and publication date

In Bash, use this in place of step 1's pipeline. Stop on a failed request or an empty `C`.

```bash
set -o pipefail
row=$(gh api --paginate 'repos/mpmdw/JouleWise/activity?ref=refs/heads/main&per_page=100' \
  --jq '.[] | select(.timestamp <= "2026-12-15T07:59:59Z") | [.id, .timestamp, .activity_type, .after] | @tsv' | sed -n '1p') || exit 1
C=$(printf '%s\n' "$row" | cut -s -f4)
test -n "$C" || exit 1
printf '%s\n' "$row"
```

For a late look, set `P` to the single publication commit from step 3. Step 5 prints the PST date of the first activity whose resulting commit contains `P`.

```bash
# 5. first arrival on main for sentence L
rows=$(gh api --paginate 'repos/mpmdw/JouleWise/activity?ref=refs/heads/main&direction=asc&per_page=100' \
  --jq '.[] | select(.timestamp > "2026-12-15T07:59:59Z") | [.timestamp, .after] | @tsv') || exit 1
first=
while IFS=$'\t' read -r stamp after; do
  test -n "$after" || continue
  if git merge-base --is-ancestor "$P" "$after"; then
    first=$stamp
    break
  else
    test "$?" -eq 1 || exit 1
  fi
done <<< "$rows"
test -n "$first" || exit 1
jq -nr --arg stamp "$first" '$stamp | fromdateiso8601 - 28800 | strftime("%Y-%m-%d PST")'
```

## 2. States and sentences for the first print

<!-- verbatim RLD:30034-30089 begin -->
### B.2 A removed record is never "decided by date"

RL-243's rule stands (RLD:29852). With rewrites and deletion refused, a record can leave main only by a new commit, and that commit stays in main's history. Step 3 prints it. So the state cannot arise unseen. A record that was removed or changed comes to me with step 3's output. A removal does not hold the control's run; it changes only what the paper says. The paper then states what happened, with its date and reason, and no sentence containing "decided by date" prints for that look.

### B.3 The states

Each look has exactly one state at print. The two looks are judged separately (RLD:28700). The state is read from the public record.

| State | How it is known | What prints for that look |
|---|---|---|
| **in** | Step 2 prints a blob id | Its ruled sentences and table (RL-230 §3.6), after the ruling that names its numbers |
| **not read** | It has no PUBLISHED, SPENT or HALF-MADE notice when the paper is printed | N |
| **late** | It has a PUBLISHED notice and step 2 prints `ABSENT` | L |
| **failed** | It has a SPENT notice that is not `uncertain` | F |
| **withheld** (the control only) | A `ctl01_withheld` row, or the idle-noise read failed | W |

**To me, with no form:** SPENT-UNCERTAIN or HALF-MADE; a removed or changed record; the control in with idle noise not in; a chair read with no public record on main. The chain's order forbids the last two, so either is a breach and not a state.

**The paper is not printed while a read has begun and its PUBLISHED or SPENT notice is not posted.**

### B.4 The sentences

Dates print in Pacific Standard Time. The date of a read is the day the executor's stage 2 began. The date a record reached main is the timestamp of the activity row whose push first carried its commit.

**Openings.**
- At least one look in: S-1 as ruled (RLD:28733), with the host phrase as RL-243 decided it.
- Neither look in: the first sentence of S-7's first form, unchanged (RLD:28753), from "On a second configuration" to "its matched plain turn)."
- The control out while idle noise is in: S-4's first sentence with "collected" for "ran", as S-7's second form already has it (RLD:28754).

**N, not read.** As ruled.
- The control alone: "Its energy had not been read when this paper was printed. That it is absent was decided by date, before any of its energy was read." Idle noise is never unread alone. After L for idle noise, where "Its" would point at the wrong look, the sentence opens "The positive control's energy had not been read".
- Both looks: "Their energy had not been read when this paper was printed, and this paper reports no number from them. That they are absent was decided by date, before any of their energy was read."

**L, late.** New. It prints once for each late look.

> ‹The idle-noise runs were / The positive control was› read on ⟨date⟩, and ‹their / its› public record first reached the project's main branch on ⟨date⟩, after the cutoff of 14 December 2026, so this paper reports no number from ‹them / it›. That ‹they are / it is› absent was decided by date, by a rule fixed before either look was read.

**W, withheld.** S-7's third form as ruled (RLD:28755), with one fill added for a failed idle-noise read:

> The control was collected and was not read: the idle-noise read gave ‹no noise figure at DC input / no qualified run at the control's prompt size / a smallest dose under the noise after two doublings / no figure, because it failed after it had started›, and a rule fixed beforehand withholds the read in that case.

The fourth fill is true by RL-197's register row 2 (RLD:23947): no read of the control's energy without the idle-noise figures.

**F, failed.** S-7's fourth form as ruled (RLD:28756): "The read of ‹the idle-noise runs / the positive control› failed after it had started and its single read was spent. No number from it is reported." A failed read still comes to me, as RL-197 §3 item 4 orders (RLD:23906). A successor is a new look with its own ruling.

**Placement.** An out look's sentence stands where its in sentences would have stood: in section 10's paragraph, and in the supplement section when the other look is in. With neither look in there is no supplement section and no section 9 sentence. Section 5.6 and `P1-AVAIL` list every read that began, with its date and one of "in this paper", "read, not in this release" or "read failed".

**Lawful reach, checked for every form.** The chain's order is fixed: idle-noise read, its record on main, the chair's read, the control's read, its record on main.
- The control in forces idle noise in. So S-5's multiples of idle noise and its dose-limit sentence (RLD:28747) always have their source, and no limit is ever cut.
- Idle noise not read forces the control not read: N for both.
- Idle noise late forces the control out, as N, L, W or F.
- Idle noise failed forces W with the fourth fill.
- Idle noise in leaves the control free: in, N, L, W or F.
- L's last clause is true whenever L prints, because the cutoff cannot move once a read has begun.

**Collection.** "Collected" stands in every form: the runs were made and their energy is unread. Before print the lead confirms from public RUN_STATE that 36 and twelve runs were made. A different count comes to me.
<!-- verbatim end -->

### 2.1. Applying the ruled forms

- **Skeleton.** Both looks in uses §7.1. Idle noise in and control out uses §7.2. Neither in uses §7.3.
  The chair handles the returns named in §§B.1–B.3 before selecting a form.
- **Reading and releases.** A B23 control read requires both looks in, the B22 ON-MAIN notice and the
  effective A15 II.6 stanza. Idle-noise figures cite the source authorized under the instrument
  stanza (RLD:18933, 22466, 28914, 28934): ⟨A15 read and record or chair's authorized source⟩.
  A figure derived from an out look cannot print (RLD:30122). The dose limit carries through
  when the control is in (RLD:29836, 30082).
- **Host and placement.** Compare the hardware tokens from one Paper 1 session and one instrument span
  before print (RL-243 item 5, RLD:29914). Use "the same laptop" when they match and "a laptop of the
  same model" when they differ. A missing token goes to the chair. RL-244 §B.4 sets placement; if Ed
  chooses the end of §6, send the heading to the chair (RLD:28689).
- **S-8.** Keep RL-241's endorsed fourth sentence (RLD:29673, 29842-29844) and check the last sentence
  against §4.7 as required at RLD:28771 and 29001.
- **Later version.** RL-243's later-version sentence applies to either look when added after first
  print (RLD:29840, 30124).

## 3. The names: the closed list (RLD:28706-28725)

Only these. A listed number is withheld only for a reason that does not depend on its value, and the ruling says
which reason (RLD:28704).

### 3.1 From `lm-inst-01`

| # | Quantity | Value, as printed by the look | Contributors | Format | Withheld? (reason) |
|---|---|---|---|---|---|
| L1 | Legs qualified of 36; not-qualified by reason | ⟨q⟩ of 36; ⟨reason: n, …⟩ | stage 1 | integers | ⟨⟩ |
| L2 | Pooled SD of window-mean power s(c, w), GPU rail / rail sum / DC-in, at 10, 40, 128 s | ⟨9 values⟩ | ⟨legs; retained windows⟩ for each | W, 3 s.f. | ⟨⟩ |
| L3 | Median 10 s noise in tokens, GPU rail and DC-in | ⟨2 values⟩ | ⟨n, n⟩ | tokens, whole; 1 dp under 10 | ⟨⟩ |
| L4 | Largest return time; largest decode-end lag | ⟨censored forms as printed⟩ | ⟨n, n⟩ | with bound | ⟨lag: RL-234 §8 caption or withheld (A15 I.2)⟩ |

Every per-leg value of the instrument look stays private (RLD:28715).

### 3.2 From `lm-ctl-01`: both looks in

Fill this table after the authorized control read for §7.1. The control's full ruled limits
carry through, including the dose-limit sentence when applicable (RLD:29836, 30082).

| # | Quantity | Value | Contributors | Format | Withheld? (reason) |
|---|---|---|---|---|---|
| C1 | Twelve rows: script kind, dose, disposition, any reason | ⟨table⟩ | 12 | words; integers | ⟨⟩ |
| C2 | GPU rail and DC-in: slope, intercept, leave-one-out range, contributing legs | ⟨⟩ | ⟨n, n⟩ | J/token, 3 s.f. | ⟨⟩ |
| C3 | Per hidden leg and channel: decode energy above baseline, noise figure with w\* and T, the multiple, J per delivered hidden token, every mark | ⟨⟩ | per row | J 3 s.f.; multiple 1 dp | ⟨⟩ |
| C4 | Qualifier word with `all_legs_close` and `cpu_burn_order`; the three burns' other-time CPU-rail joules; extra-turn, split and plain rows as printed | ⟨⟩ | — | words; J 3 s.f. | ⟨⟩ |
| C5 | What RL-187 §3.7's dose rule would have set | ⟨from A15 I.1⟩ | — | doses | — |

### 3.3 Format checklist (RLD:28727)

- [ ] Watts and joules to three significant figures.
- [ ] Tokens to the nearest whole token, and to one decimal under ten.
- [ ] Multiples of noise to one decimal.
- [ ] Rounding is half-even, from the look's printed value. It is never recomputed.
- [ ] A null prints as "not available (‹reason›)". A censored value prints with its bound.
- [ ] "idle noise" throughout, never "floor", for the instrument's quantity. A control value over its noise
      figure is "‹x› times idle noise" (RLD:28731).

## 4. Sentence fills

Copy each sentence **verbatim** from the cited RLD line, then fill its ‹› slots in order from the named sources.
Change no other word.

| Sentence | Text at | Slots in order → source |
|---|---|---|
| S-1 | RLD:28733 | Host phrase from RL-243 (RLD:29914) and §2.1 |
| S-2 | RLD:28737 | none (supplement only) |
| S-3 | RLD:28739 | GPU 10/40/128 s; rail sum 10/40/128 s; DC-in 10/40/128 s → L2. Runs pooled → L2's legs. ‹q› of 36 → L1. ‹m› set aside for load → L1 `loaded`. Tokens on GPU and at DC input → L3 |
| S-4 | RLD:28741 | none |
| S-5 | RLD:28743 | GPU slope, its leave-one-out range, ‹n› runs → C2. DC-in slope and range → C2. At 128 tokens, two GPU multiples and two DC-in multiples → C3. The check's words → C4 (`passed`, or `did not pass` with the two flags). Table ‹n› → the supplement's table number |
| S-5 variants | RLD:28745-28748 | Null slope → replace. `under_shortest_window` → add. C5 raised → apply the ruled dose-limit wording (RLD:28747, 29836, 30082). Qualifier `no` → caption "unqualified" |
| S-6 | RLD:28750 | none. Always with S-4 or S-5 |
| S-8 | RLD:28767, its fourth sentence replaced by RL-241's (RLD:29673) | none. Its last sentence is checked against §4.7 (P:477 at `1e77a4f71`) before print. If §4.7 holds a within-turn check, it comes back to the chair (RLD:28771, 29001): ⟨checked by ⟨⟩, result⟩ |
| Beside S-8 | RLD:28770 | none (supplement) |
| §9 sentence | RLD:28686 | ‹n› → the supplement's number. Only if the control is in |

### 4.1. Required disclosures (RL-244 §E, RLD:30154-30162)

Use E1 through E3 together in **§5.6** in every state. E2 requires the step 4 check in
§1. If it fails, omit E2 and send the output to the chair. E3 prints only if a read
began. Put E4 in **`P1-AVAIL`** beside the look rows and E5 in the **§8 AI-use declaration**.

**E1**

> Whether each look entered this paper was decided by one test, fixed before either was read: its public record had to be on the project's main branch at 23:59:59 PST on 14 December 2026, as GitHub's log of pushes to that branch records.

**E2**

> That branch has refused history rewrites and deletion for every account since 4 December 2026, and the rule's own record shows no change since.

**E3**

> Each look's public record was committed to that branch before anyone opened its numbers.

**E4**

> The steps for reading that test were simplified on 4 December 2026, before either look was read. The test and its date did not change.

**E5**

> Models that built or reviewed this code ran in an operating-system sandbox that denied the directories holding measurement data, and the one reviewer that had to check measurement-side files was given copies of the operational files alone. The sandbox was a list of denied paths and its completeness was not audited.

## 5. What Paper 1 does not say (RLD:28776-28784). Each box is ticked against the filled text

- [ ] No K, S or Q word, statistic or threshold; not "tripwire", "sabotage" or "an energy signature". S-8 prints
      with RL-241's fourth sentence, which does not use "tripwire" (RLD:29673).
- [ ] Not "detects", "detected", "catches", a detection rate, power, H50 or H90. Not "detection limit" for this
      configuration.
- [ ] Not LR:68's line as a finding. "The meter reads quantity, not intent" only in §10, in those words.
- [ ] Not that the control validates phase attribution, the counter's gain or any Part 1 number.
- [ ] Not "pre-registered" or "blinded" without "under a separate registration".
- [ ] No per-leg instrument value, drift value or stability figure.
- [ ] No 27B energy per token on a BYTES table or figure, or against a BYTES line.
- [ ] Idle noise not set beside Table 3's detection floors as the same quantity.
- [ ] Nothing about an adversary, another model or another machine.

## 6. Release allowlist: every number in the filled text, by kind

The allowlist governs **results**: each quantity a look measured, and its contributor counts. Fixed design
numerals and references are not results. They are attributed, never removed. That covers the sentences of §4,
which are copied verbatim. For example, S-7 form 1 (RLD:28753) has these:
"36 idle-noise runs", "twelve-run", "128, 256 and 512 extra tokens" and "10, 30 and 90 s".
It also covers section, table and supplement numbers, dates, and RL-9's
pilot sentence (RLD:28685).

**(a) Result quantities and contributor counts**

| Paper location (re-located at fill time) | Text with the number | L/C id | Ruling cite | Printed value → rounded (rule) |
|---|---|---|---|---|
| ⟨§ / supplement, line⟩ | ⟨⟩ | ⟨L2⟩ | RL-⟨id⟩ | ⟨⟩ → ⟨⟩ (W, 3 s.f., half-even) |

**(b) Design numerals and references**

| Paper location | Text with the numeral | Its source: the sentence (S-n at RLD:n), the table label or the reference |
|---|---|---|
| ⟨§ / supplement, line⟩ | ⟨⟩ | ⟨S-7 form 1, RLD:28753⟩ |

- A result quantity with no row in (a) is removed. So is a number that is in neither table.
- A numeral inside a verbatim sentence is never edited out. If the sentence does not apply to the case, the whole
  sentence does not print.
- Counting check: the numbers in the filled text = ⟨results⟩ + ⟨design and references⟩ = the rows of (a) + (b).

## 7. Ruling skeletons

Use the RUN_STATE item containing §1's lookup outputs, and record the lawful state
for each look from §2. Fill each read date from the executor's stage-2 start in PST
and each late publication date from step 5.

### 7.1 Both looks in

```text
# RL-⟨id⟩. Chair ruling 3: the figures from both looks (RL-230 §3.5)

First-print lookup ⟨RUN_STATE item⟩ at the shared cutoff. Idle noise in. Control in.
Authorized control read ⟨stanza, ON-MAIN notice, chair read date⟩. Idle-noise figure source ⟨§2.1⟩.

Named with contributors: L1 ⟨⟩, L2 ⟨⟩, L3 ⟨⟩, L4 ⟨⟩; C1 ⟨⟩, C2 ⟨⟩, C3 ⟨⟩, C4 ⟨⟩, C5 ⟨⟩.
Ruled null, censoring, dose limit and any withheld entries with reasons ⟨⟩.

Supplement: S-1 through S-6, S-8 with RLD:28770, and both tables.
§10: S-1, S-3 through S-6 and S-8. §9: control sentence.
Host phrase ⟨⟩. S-8's last sentence checked against §4.7 ⟨⟩.
§5.6 and P1-AVAIL: both read dates and statuses (§B.4). Disclosures at §4.1.

Return §10 and the supplement to the chair for wording review.
Blind status ⟨⟩. DECISION ⟨NAMED / HELD⟩.
```

### 7.2 Idle noise in, control out

```text
# RL-⟨id⟩. Chair ruling 3: the idle-noise figures (RL-230 §3.5)

First-print lookup ⟨RUN_STATE item⟩ at the shared cutoff. Idle noise in. Control state and notice ⟨not read / late / failed / withheld; evidence⟩.
Idle-noise figure source ⟨§2.1⟩. No new control read under this ruling.

Named with contributors: L1 ⟨⟩, L2 ⟨⟩, L3 ⟨⟩, L4 ⟨⟩. Withheld entries with reasons ⟨⟩.
Supplement: S-1, S-2, S-3 and the idle-noise table, then the control's opening and sentence ⟨N / L / F / W⟩.
§10: S-1 and S-3, then the control's opening and the same sentence. No §9 control sentence.
Host phrase ⟨⟩. Any S-8 text allowed by RLD:28760 ⟨cite and §4.7 check / omitted⟩.
§5.6 and P1-AVAIL: each read that began, date and status (§B.4). Disclosures at §4.1.

Return §10 and the supplement to the chair for wording review.
Blind status ⟨⟩. DECISION ⟨NAMED / HELD⟩.
```

### 7.3 Neither look in

```text
# RL-⟨id⟩. Chair ruling 3: neither look's figures print (RL-230 §3.4)

First-print lookup ⟨RUN_STATE item⟩ at the shared cutoff.
Idle-noise state and notice ⟨not read / late / failed; evidence⟩.
Control state and notice ⟨not read / late / failed / withheld; evidence⟩.

Named: none. No new read under this ruling.
§10: the S-7 first-form opening, with the checked host phrase ⟨⟩. Then ⟨joint N / idle-noise L followed by the control's N, L, F or W / idle-noise F followed by W with its fourth fill⟩.
No supplement section or §9 control sentence.
§5.6 and P1-AVAIL: each read that began, date and status (§B.4). Disclosures at §4.1.

Return §10 to the chair for wording review.
Blind status ⟨⟩. DECISION ⟨FORM SET / HELD⟩.
```

## 8. After the ruling

The lead returns the rebuilt B23 and §10 draft to the research lead once
(RLD:30169), with the supplement section when applicable. Apply the placement
in §B.4 and §4.1, including the §8 AI-use declaration. Ed owns the print decision.
