# ALIGN chain packets for `lm-inst-01` → `lm-ctl-01` → Paper 1 (no values): handoff

> Historical rounds 1–3. The current packet and verification handoff is the
> [v3 section of the build report](2026-12-04-align-look-packets-v2.md#v3--rl-244-lean-rebuild).

Builder: Opus 5.5, 2026-12-04 (PST). Plan: the Sol planning snapshot of 2026-12-04, steps A2/A4-6, A10, A11-12,
A13, A14a/b, A15+B21, B22 and B23. Cites: RLD at audit `64a14f5de`; RUN_STATE and code at `main` `1e77a4f71`; the
executor at PR #986's round-7 head `5b0e53dfc`, which is not admitted.

## What is here

Everything is under `docs/process/cadence/looks/packets/`. Every value that does not exist yet is `⟨…⟩`, and every
section opens with the RLD lines that bind it.

| File | Step | Contents |
|---|---|---|
| `README.md` | all | Rules for use, cites, the chain table, what is not included, blind status |
| `A02-input-record/README.md` | A2, A4-A6 | The ten-step sequence, observables and red branches |
| `A02-input-record/01-index-assembly.md` | A2 | The public 18-row index assembly outline: `validate`, `verify-public` on the three kits, draw replay, pins, the addendum item, the private projection |
| `A02-input-record/02-citations.md` | A2-A6 | The checked citation list |
| `A02-input-record/03-review-brief.md` | A4 | The once-only review brief: lead notes, then the launch copy with RL-184 §3.3, RL-194 conditions 5-6, RL-232 §2 and RL-233 §1 verbatim (seven blocks, byte-equal to the RLD lines), the canary first, the allowlist, the typed output frame and the final `BRIDGE_REPORT_V1` envelope. The copy starts at `BRIDGE_TASK_V1` |
| `A02-input-record/04-sandbox.md`, `seat_allowlist.py`, `deny_canary.py` | A4 | The sandbox allowlist, built from the launch-time record through its own validator and the exact span directories. The synthetic fixtures (canary, sentinels, controls) with baselines. The fail-closed probe matrix and policy queries. The seat's first command. The reader's `files_opened` check bound to the launch-time record |
| `A02-input-record/05-record-skeleton.md` | A5 | The input-record skeleton: magistrate, lead and seat fields; `validate --final` |
| `A02-input-record/06-row7-seed230-checklist.md` | A5 | The seed-230 writer checklist |
| `A02-input-record/07-reader-page.md` | A6 | The fresh Mythos reader's launch note and ACCEPT/RETURN page (RL-232 §1.1 item 4) |
| `A10-A12-prerequisites.md` | A10-A12½ | Manifest outputs, verifier, rehearsal, and the stamps-only pass with its notice and return item |
| `A13-cold-pass.md` | A13 | The binding checklist (Read / Checked myself / Not checked), separate dropped and not-qualified lists, the ruling skeleton with the stanza, `authority/cold.json` |
| `A14-instrument-run-sheets.md` | A14a/b | Stage 1 and stage 2 run sheets. The span-by-span comparison with a projection of the manifest-pinned record, with its invocation recorded. The positions digest check. Typed GO/NO-GO. Publish, verify (`main` at the look's own controlling deadline), spent and refused notices |
| `A15-B21-ruling-packet.md` | A15 + B21 | One ruling with two separable sections: Section I (freezing line, C5 against RL-187 §3.7's verbatim table, lag caption, null cases, `ctl01_withheld`) and Section II (ctl bytes, certificates, anchor tally, hold-reason list, stanza); the split variant; the hold checklist |
| `B22-ctl-run-sheet.md` | B22 | ctl preconditions (both instrument hashes, the byte-pass receipt and the audited kernel checked separately, certificate agreement, bound host, ctl's own controlling cutoff), run order, exits 0/1/2/3/4, GO/NO-GO, notices. Exit 3 is classified as published, failed or uncertain |
| `B23-figures-ruling.md` | B23 | Inclusion by date at each look's own deadline. The case table A-H, with anything unprescribed going to the chair. L1-L4, and C1-C5 in case A only. Formats, sentence fills by RLD line, the §3.8 checklist, a release allowlist for results with design numerals attributed. Three ruling skeletons: both looks, the instrument only, no number |
| `cutoff_state.py` | A14, B22, B23 | Reads GitHub's activity log and decides IN, OUT or NO DECISION from `main`'s tree at a look's controlling deadline |

Tests: `tests/contracts/cadence_looks/test_align_packet_seat_tools.py` (synthetic only). `scripts/test_timings.json`
gains one `timing_exemptions` entry for that module, as PR #988 did for its own, so the shard completeness guard
admits it before a hosted timing exists.

## Verification (round 1; round 2's is in "Round 2" below)

| Check | Command | Result |
|---|---|---|
| The two seat tools | `python3.13 -B -m unittest tests.contracts.cadence_looks.test_align_packet_seat_tools` | 16 tests OK |
| Scanners that walk `tests/` | `python3.13 -B -m unittest tests.test_single_count_discipline_census tests.test_git_fixture_maintenance tests.test_battery_float_consumers` (with the new files staged) | 30 tests OK, 1 skipped |
| A02/01 steps 1-3 on the committed draft record and the three kits at `8c7f11535` | as written in `01-index-assembly.md` | `validate` OK; `DRAW OK 230` with the five spans; `verify-public` OK, 18 rows, 0 problems |
| Verbatim blocks in `03-review-brief.md` | splice script, byte comparison with the RLD lines | 7 of 7 equal |
| Every RLD cite in the packets | each cited line printed at `64a14f5de` and read against its use | Three wrong cites fixed during the build; none open |
| Command names, exits and fields | read at `5b0e53dfc` (executor) and `1e77a4f71` (ctl launcher) | As written. Packet rule 5: re-read at the admitted head |
| GitHub activity API | `gh api -X GET repos/mpmdw/JouleWise/activity -f ref=refs/heads/main` | Returns `timestamp`, `activity_type`, `before`, `after`, `ref`, `id` |
| Paper anchors | `git show 1e77a4f71:docs/paper/paper1/paper1.md` | §4.7 P:477, §5.6 P:687, §9 P:1892, §10 P:1963, `P1-AVAIL` P:1995 |
| Docs-only classifier | `python3.13 -B -m unittest tests.test_ci_docs_only` | 36 tests OK |
| Shard completeness guard | the module is in `timing_exemptions` and not in `seconds_by_module` (read from the JSON) | Both hold. `tests.test_shard_tests` itself cannot run here: see Blind status |

The whole suite was not run locally. CI runs it.

## Open points: the packets mark each one, and none is decided here

1. **The Sol seat's eligibility for the input-record review.** RL-230 §5.2 asks for a Sol seat when a
   Claude-family seat built the executor (RLD:28865). RL-236a records Sol 6.2 as the builder of #986's rounds 5-7
   (RLD:29558-29559). The code admits only `gpt-6.2-sol`. The lead or chair confirms eligibility (`03`, "Lead
   notes").
2. **The second-model binding reader for the cold pass** (RL-230 §5.3 item 2, RLD:28877), now that both Mythos and
   Sol built #986 (`A13` §0).
3. **RL-236 and RL-236a are drafts** pending Mythos's batch review after the reset (`A13` §0).
4. **How the seat's allowlist is enforced.** Seatbelt does not nest inside this builder's sandbox
   (`sandbox_apply: Operation not permitted`), so no mechanism was tested end to end. Candidates are in `04`. The
   probe matrix must pass on the chosen mechanism before launch. Round 2 narrows this. `deny_canary.py` counts a
   refusal only beside the Seatbelt witness (`sandbox_check`). So a mechanism without a witness, such as ACLs on a
   dedicated account, is `INCONCLUSIVE` until a witness for it is added and tested. Nor can the witness show that
   the active policy was compiled from the pinned file's bytes. The pin binds the file, and the matrix is the
   behavioural evidence (`04` §2).
5. **"Both inventories" in RL-190 §3.5** is read as the code inventory and the input pin list. Confirm it (`A13` row 5).
6. **B23 §2.1:**
   - the §10 text for the absent forms;
   - S-7 has no form for the case where the instrument's read failed and ctl never ran;
   - case H: the wording of S-3's design clauses without values, and where RL-240's sentence sits relative to them
     (RL-240 places it after S-1 and before S-4);
   - which read ruling 3's L entries come from;
   - whether C5 is named in cases B to D.

   The figures ruling settles each. Round 3: S-8's "tripwire" is settled by RL-241 (RLD:29673), and case H by
   RL-240 (RLD:29661-29665). Both are pending Mythos 5.2's batch review after 2026-12-07 21:00 PST.
7. **RL-220 B.2's hold** (RLD:26820): no freeze-2 read on a `main` that holds ctl's row until the successor reader
   is audited. This affects when ctl's row may land relative to `lm-inst-01`'s stage 1 and stage 2 (`B22` row 10).
8. **ctl's committed stage-1 snapshot.** `controls_run` reads a private `stage1.committed.json` at preflight. Its
   production step is the registered run book's. `B22` §2 marks it.
9. At `1e77a4f71`, `LOOKS.json` holds no `lm-inst-01` or `lm-ctl-01` row or event.
10. **A once-only review after a protocol failure.** If the Sol seat's final envelope is missing or malformed,
    nothing is copied into the record. Whether the review may be launched again is not this packet's to decide
    (`03`, lead notes).
11. **Round 3: two narrowings and one addition to RL-232 item 3's profile, for the lead to confirm.** (a) The
    profile allows `stat` (metadata, not data) of the canary's exact path, because the lead's decision requires a
    positive identity check before the attempt. (b) Directory listing is allowed by literal directory path (the
    three roots, each span directory, its `legs/` and each rostered leg directory), narrower than RL-232's
    "directory names", because a pattern would also allow `stat` of unlisted names, which the matrix refuses.
    (c) Every other `stat` under the roots is refused. `04` §1 states all three.
12. **Round 3: the public paths.** `cutoff_state.py` fixes `public/lm-inst-01/PUBLIC.json` and
    `public/lm-ctl-01/PUBLIC.json`, after `public/lm-interim-01/PUBLIC.json`. If ctl's registered manifest names
    another repository path, the tool is changed by a reviewed PR before ctl's deadline (`B22` §5.1).

## Review

Full tier: the PR adds stdlib tools and their tests. The packets are templates. The assertions to check are the
cites, the command names against the code, and whether any line leaks or requires a value.

### Review chain

| Round | Head | Reviewer | Lens | Verdict | Report |
|---|---|---|---|---|---|
| 1 | `afde92b57aa97ca30c8d0ae3a01b9be8cfac642d` | Sol 6.2, fresh seat, launched by the lead | Executing: ran the module against a synthetic record, eight probes and two mutants; compared the seven verbatim blocks with the RLD at the pin and at the fetched tip; ran the ledger checker | CHANGES_REQUIRED, 14 findings (4 HIGH, 9 MEDIUM, 1 LOW) | `/Volumes/JW-EXT/scratch/sol-review-pr1006-1204/REPORT.md`, 54 lines, sha256 `930e11ed714a7596131f29bc3f87a58b2c00f851d65adc3a7b330dc4a383d103` (scratch, outside the repository) |
| 2 | `33ec2f1072b5329eb95e42bd1617c179e8a5f4c1` | Sol 6.2, fresh seat, launched by the lead | Executing: reran the 39 tests, the eight round-1 probes and four mutants; new cutoff probes C1-C9 and deny probes D1-D3 on synthetic inputs; byte spans of every quote; the ledger checker and hosted CI metadata | CHANGES_REQUIRED, 11 findings (5 HIGH, 3 MEDIUM, 3 LOW); of round 1's 14: 9 fixed, 4 partial, 1 open | `/Volumes/JW-EXT/scratch/sol-review-pr1006r2-1204/REPORT.md`, 68 lines, sha256 `f00383f6fd6fbfa1990cd3b6dbf870bc3b6d7c4b6945b60a7d1c6ecbab13d5f6` (scratch, outside the repository) |
| 3 | this branch's round-3 head (the PR's ledger row 3) | The lead returns to the spec after this round | — | Pending | — |

## Round 2 (2026-12-04): the fourteen findings

The lead returned round 1's review with priorities. Every finding is fixed on this branch. None is deferred, and
none is rejected. Each line names what changed and the evidence.

| # | Sev. | Finding (short) | Disposition | Evidence |
|---|---|---|---|---|
| 1 | HIGH | The deny canary counted any EACCES or EPERM, including a mode-000 file and a missing leaf under an unsearchable directory | **Fixed.** `deny_canary.py` fails closed. A refusal counts only with all of these: (1) a baseline, a full read of the exact synthetic target and a control in the same directory, taken as the same user with no profile applied, with identities recorded; (2) the control reading now with its baseline identity; (3) the target unchanged since its baseline; (4) the profile file's sha256 equal to the pin; (5) `EPERM`; (6) the Seatbelt witness (`sandbox_check`) saying confined and denies. Anything missing, changed or contradicted is `INCONCLUSIVE` (exit 4) | Tests: permission denied without a profile (exit 4, and no baseline can be taken); missing file under an unsearchable directory (exit 4, with or without a witness); EACCES with a witness present (exit 4); seven single-evidence removals; a replaced fixture; a read (exit 3); the reviewer's surviving mutant killed (below) |
| 2 | HIGH | The probe matrix opened a real bundle member and a file in a deny root | **Fixed.** `04` §3-§4: synthetic sentinels with controls at representative places under the three roots (leg directory, run-bundle directory, beside the inventories, a span's evidence directory). Nothing is staged under a deny root, and `seat_allowlist.py build` refuses a fixture there. Real deny roots and one real path per allowed rule are checked by `deny_canary.py policy`, a witness query that opens, lists and stats nothing. `probe` refuses any name but the three synthetic forms before opening anything | Tests: `os.open` and `os.lstat` patched to fail inside `policy`; a non-synthetic target refused without an open; deny-root fixtures refused by `build` |
| 3 | HIGH | The cutoff used first presence, fixed both looks to RS713, and rejected instrument-OUT/ctl-IN | **Fixed.** New `packets/cutoff_state.py` takes the `after` of the last activity at or before the deadline and checks that tree for the exact bytes. It gives NO DECISION when the log does not reach the deadline, has a gap across it, is behind `main`, has tied trees, or lacks the commit locally, or when the path holds other bytes. Each look has its own controlling cutoff, recorded before its own reservation (A10 row 9, B22 §1 row 14, RLD:28699). A14 §3.2, B22 §5.2 and B23 §1 use it. B23 adds case H (instrument OUT, ctl IN) and sends any combination without prescribed wording to the chair | Tests on synthetic histories: present at the deadline is IN; the reviewer's case (pushed 1 s before, removed at the deadline, restored later) is OUT; pushed after is OUT; a later per-look deadline takes a later tree; nine NO DECISION cases. A smoke run of the git lookup against this checkout (IN, OUT, not a file) |
| 4 | HIGH | B23 assumed a ctl read in every branch | **Fixed.** B23 §2 names a skeleton per case. §7.1 (case A) is the only one with a ctl read and C entries, and it needs ctl in by date, published, and its stanza effective. §7.2 (cases B, C, D) is instrument only: no ctl file opened, no C entry, and S-7 form 2, 3 or 4. §7.3 (cases E, F) names no number. §3.2's C table is case A only. §2.1 sends the L-entry source read and C5 outside case A to the chair | RLD:28695-28700, 28754-28756, 28914 read against each branch |
| 5 | MED | The allowlist builder accepted an empty row 7 or an out-of-sample hand table, and the stamp pattern admitted a second directory | **Fixed.** `seat_allowlist.py` (schema v2) reads the record through `inst01_span_index.load_record`. A launched build needs row 7 written with seed 230 and its exact sample, plus `--span-dirs` (one exact directory per span, `directory_fits`-checked, from the projection). The optional stamp pattern exists only in a draft, which is marked and never launched | Tests: empty row 7 refused (also as draft); out-of-sample hand table refused; missing span refused; six span-dirs errors; a second stamped directory and the bare attempt directory NOT ALLOWED |
| 6 | MED | `files_opened` could certify an unrelated document, or an empty list beside a positional path | **Fixed.** `check --files-opened` is exclusive (no positional paths) and needs `--launch-record`. It refuses a draft allowlist and a launch-time record with another sha256. The final record must pass `load_record(final=True)`. It must equal the launch-time record but for `status`, `review_record` and `todo`, and for the chain's `original_directory` witness, which settles only after the review. Each span's `receipt_directory` must be the launched one. The account must be nonempty, and every entry `ALLOWED` | Tests: the final record OK; one off-list file gives exit 1; seven refusals with exit 2 (a positional path, no launch record, another launch record, an empty account, a changed member, a non-final record, an unrelated document); a draft allowlist refused; the witness rule both ways |
| 7 | MED | A14 compared against a projection `input_record_sha256` that `project()` does not emit | **Fixed.** A14 §1.4(b) compares with a projection of the manifest-pinned final record, and records the invocation (command, record and manifest sha256, output, code). Stage 1's `input_record_sha256` is checked against the manifest pin and that record. `span_index_sha256` is checked against `INDEX_SHA256`, with a one-line check of the final record. The note says the CLI adds the field (`:1851`) and `project()` does not (`:1607`). A02/01 §6 says its draft projection is not A14's | `inst01_span_index.py:1607, 1851`; #986 `description.py:540, 632` |
| 8 | MED | B22 compared the byte-pass receipt with the kernel, and read exit 3 as a failed read | **Fixed.** B22 row 8 makes two separate checks. (a) The event's `receipt_sha256` against the committed receipt blob. (b) The manifest's kernel pins and the receipt's `kernel_sha256` against `AUDITED_KERNEL`. Exit 3 is classified (§6.1): (a) already published, with the event and the exact `PUBLIC.json` on `main`, so no notice; (b) failed read, SPENT; (c) uncertain, to the chair. No retry in any branch. §5.2 requires the event and the exact file on `main` before VERIFIED | `controls_book._verify_byte_pass` (`:278-301`); `controls_layout.require_unspent_history`; `cadence_controls_run.py:189, 250` |
| 9 | MED | A15's dose counterfactual left out the both-channel trigger, the smallest-k rule and the gap's ceiling | **Fixed.** A15 I.1 splices RL-187 §3.7's table verbatim (RLD:21797-21802) at the fill. Each cell asks for its deciding condition: under on both channels, the smallest k, the return-time rules, the lag branches with rounding up, and the prefill caption. I.3's DC-in row now reads "no qualified leg has" a usable floor. The kit stays fixed (RLD:23946, 23951-23954) | Splice byte-equal (checker below) |
| 10 | MED | B23's release allowlist would delete fixed design numerals | **Fixed.** B23 §6: (a) results, meaning L/C quantities and contributor counts, need a row or are removed; (b) design numerals and references are attributed to their sentence or label, never removed; a verbatim sentence prints whole or not at all | S-7 form 1's numerals checked against RLD:28753 |
| 11 | MED | Operational dispositions were prefilled | **Fixed.** A10-A12's lists, A13 §2's tables, A13 row 14, A02/05 §D and A02/02's RS subjects now hold placeholders and cites. The procedure's draw identifiers are kept, as the review allows | Grep of the packets for the lost positions' ids, `loaded` and the empty-list assertion: only ruling text and draw identifiers remain |
| 12 | LOW | Inline quotations were edited | **Fixed.** A13's RLD:28877 is now a marked verbatim splice. B23's RLD:28678 quote is exact, with "of 3.6". The `seat_allowlist.py` docstring is labelled a paraphrase. A15's template wordings and B23's own phrases are labelled or unquoted | Checker: 9 of 9 marked blocks byte-equal; every inline double-quoted span is either in the RLD byte for byte or a labelled template, code message or JSON string |
| 13 | MED | Ledger rows 1 and 5 were NOT-RUN, and row 2 lacked the calibration-exits-exclusive tail | **Fixed** in the PR body. Rows 1 and 5 cite this report (the review chain above, and this table). Rows 2 and 3 name the round-2 head, and row 2 carries every tail, including `calibration-exits-exclusive`'s | `scripts/check_gate_ledger.py` on the edited body and the round-2 head: exit 0 (PR body) |
| 14 | MED | The A02 launch copy began with the marker and a fence, and had no final envelope | **Fixed.** The marker line `=== LAUNCH COPY: THE NEXT LINE IS ITS FIRST ===` sits directly before `BRIDGE_TASK_V1`. There is no fence, and the cut command is given. The brief now ends with the two-line `BRIDGE_REPORT_V1` envelope and its status for completion and each early return (canary STOP, `NEEDS_RULING`, `BLOCKED`, `FAILED`). The lead notes say a bad envelope is a protocol failure | `awk` cut of the file: first line `BRIDGE_TASK_V1` |

**The reviewer's surviving mutant** (removing the allowlist's explicit refusal of the canary) is killed by
`test_canary_and_sentinels_refused_by_name_before_any_rule`, which classifies against an allowlist widened by a
catch-all rule. A mutant that restores round 1's rule (any refusal counts as enforcement) fails five tests. The
test module no longer reads the committed draft record. Every record it uses is built from the span-index tests'
synthetic fixture, so a reviewer need not substitute one as round 1's did.

**Found while fixing (not in the review).** The magistrate fills `chain[*]` before launch (README step 2). But the
`original_directory` witness compares the name with the directory the review seat records, so the validator
computes it `unavailable` until the review exists. README step 8, A02/05 table A and the `files_opened` binding
now let exactly that witness settle after the review, and nothing else in `chain`.

### Round 2 verification

| Check | Command | Result |
|---|---|---|
| Seat tools and the cutoff tool | `python3 -B -W error::ResourceWarning -m unittest tests.contracts.cadence_looks.test_align_packet_seat_tools` | 39 tests OK |
| Touched module plus the scanner suites | `python3 -B -m unittest tests.contracts.cadence_looks.test_align_packet_seat_tools tests.test_single_count_discipline_census tests.test_git_fixture_maintenance tests.test_battery_float_consumers tests.test_ci_docs_only` | 105 tests OK |
| The two named mutants | Mutated copies in the seat's scratch directory, with the module run against each | Both killed |
| Verbatim blocks and inline quotes in every packet | Scratch checker: each marked block against its RLD lines; each inline double-quoted span against the RLD | 9 of 9 blocks equal; no unlabelled edited quote |
| `cutoff_state.py`'s git lookup | Against this checkout's HEAD with a synthetic activity line | IN, OUT and not-a-file as expected |
| Host-command inventory | `tests/test_host_command_sites.py` scans `scripts/` and `joulewise/` only | The new tools are under `docs/`, so not in scope |
| `git diff --check` | — | Clean |

Not run locally: `tests.test_shard_tests`, for the round-1 reason in Blind status, and the whole suite. CI runs
both.

## Round 3 (2026-12-04): the eleven round-2 findings

Round 2 said every round-1 finding was fixed. The round-2 review did not uphold that for five of them: round-1
finding 1 was still open, and findings 3, 11, 12 and 13 were partial. Their remaining parts are round-2 findings
1-3, 5, 7, 8 and 9 below. The lead's message of 06:08 PST decided the five HIGHs:

- **Canary:** verify the baseline file's identity (inode, device, size, sha256) positively before the deny attempt.
  Metadata unavailable at deny time is INCONCLUSIVE, never a pass.
- **Sandbox matrix:** test recursive read, `stat` and listing of a synthetic descendant under every deny root,
  under the policy actually applied to the seat. A root-only deny must fail.
- **Cutoff and ctl's launch:** a design error. Publication is verified at once (the notice checks the file is on
  `main`), not at the cutoff. A15 and B22 depend only on that notice. In or out is decided once, after the cutoff,
  and feeds only B23 and the paper. With RS713 unchanged, ctl must be able to run and publish before 14 December.
- **RL-240:** case H (instrument OUT, ctl IN) is a signable branch, with RL-240's sentence, the read-event
  disclosure and no idle-derived figure.
- **Cutoff evidence:** a capture taken after the deadline, a consistent first-parent history from the deadline
  commit to the capture, and an activity log that connects. A lookup error, a gap or a pre-deadline snapshot gives
  NO DECISION, each with a test.

Every finding is dispositioned below. None is deferred or rejected.

| # | Sev. | Finding (short) | Disposition | Evidence (tests in `test_align_packet_seat_tools.py`) |
|---|---|---|---|---|
| 1 | HIGH | The canary passed with the target removed and its metadata hidden (D1) | **Fixed.** Before the attempt, `lstat` of the target must succeed under the profile and return the baseline identity: device, inode, mode, owner, link count, size, mtime, ctime and flags. A write changes size, mtime or ctime, and no user process sets a ctime, so the identity binds the baseline's sha256. The target must be read-only with one link before its baseline. Any `lstat` error is `INCONCLUSIVE target-metadata-unavailable-<errno>`. The witness must say data denied and metadata allowed, so the profile allows `stat` of the canary's exact path only. The identity is checked again after the attempt; a successful open reports the descriptor's identity and reads nothing | `test_d1_target_gone_and_its_metadata_hidden_is_inconclusive`; `test_a_changed_target_is_inconclusive` (new inode with the same bytes, touched, made writable); `test_a_change_during_the_attempt_is_inconclusive`; `test_missing_file_under_an_unsearchable_directory_is_inconclusive`; `test_baseline_refusals`; witness contradictions |
| 2 | HIGH | A root-only deny passed the root row (D2); a witness error read as allow (D3); the profile hash named an input file, not the applied policy | **Fixed.** `policy --subtree` asks the witness, for read and `stat`, on the root and on three descendants each run invents (a file, a directory and a file in it). Listing is `file-read-data` on a directory. `matrix` runs every row the launched allowlist implies, in the seat's own process as its first command: the canary; every deny root with `--subtree`; a synthetic name with `--subtree` under each root, span directory and leg directory; `allows` for every listed file. It is bound to the allowlist, baselines and profile pins, and ends `MATRIX PASS` with a digest of its lines. The witness treats any `sandbox_check` return other than 0 or 1 as unavailable. 04 §4 adds a rehearsal on a synthetic tree and a wrong-profile run that must stop | `test_d2_a_deny_on_the_root_name_alone_fails`; `test_stat_or_listing_left_open_under_a_deny_root_fails`; `test_the_descendants_are_new_each_run`; `test_d3_the_seatbelt_witness_refuses_a_nondecision`; `Matrix` (a correct profile passes; five wrong profiles stop at their row; seven pin failures stop before any row) |
| 3 | HIGH | A15 and B22 waited for an after-cutoff notice, so ctl could not run before the cutoff | **Fixed.** `cutoff_state.py on-main` checks, right after publication, that the fetched `main` equals `ls-remote` and holds the look's `PUBLIC.json` with the published bytes; it is labelled "publication only; not a cutoff decision". A14 §3.2 and B22 §5.2 post that ON-MAIN notice; A15 §0.1 and B22 row 1 and its GO line wait for it only. In or out is A14 §3.3 / B22 §5.3 / B23 §1, after the deadline, for B23 and the paper only | `CutoffOnMain` (on main; absent; other bytes; a directory; a moved ref; the fetched ref resolved by git) |
| 4 | HIGH | RL-240 was absent: case H went to the chair | **Fixed.** B23 §1 routes the pair from one capture, with an RL-240 check: the instrument was read and published after its cutoff, its cutoff is RS713's (the sentence prints 14 December 2026), and ctl is in, published, with its stanza effective. Case H has a row in §2, a ctl read, §3.2's C table without idle-derived entries (C3's noise figure and multiple, marks on a multiple, C5), S-5 without its multiples sentence and two variants, S-3's design clauses without values, RL-240's sentence, §5.6 and `P1-AVAIL` "read, not in this release", §9's sentence, and skeleton §7.4. The Mythos batch-review status is carried | `test_c2_the_rl240_pair_from_one_capture` (instrument OUT, ctl IN, the same capture) |
| 5 | HIGH | The cutoff tool decided from a pre-deadline snapshot (C3), a disconnected log (C4), bad UTF-8 (C5), repeated members (C6), and read a git error as absence (C8) | **Fixed.** `capture` records the activity log, then `main`'s ref, closed by GitHub's `Date` header (status 200, exactly one `Date`). `decide` needs the capture and this host's clock after the deadline, the log not behind the ref, a connected log with unique ids and `after`s and known types, no tie at the deadline, and the deadline commit then every later `after` in order on the tip's first-parent chain. Every git error is NO DECISION. The look's path is fixed per look; `--published-in` must hold the given sha256; `--absent` covers a look with no digest | C1-C9 ported: `test_c1_…`, `test_c3_…` (three forms, and the reviewer's future deadline), `test_c4_…` (disconnected entry and a gap), `test_c5_c6_…` (eleven malformed captures), `test_c7_…`, `test_c8_…`, `test_c9_…` (real trees: file, absent, directory, symlink); a foxtrot merge; out-of-order history; `CutoffCapture` (seven capture failures) |
| 6 | MED | The launched allowlist made synthetic controls readable under custody roots | **Fixed.** The launch allowlist (schema v3, `"mode":"launch"`) carries the ruled list and the canary only; `build` refuses a control or sentinel in launch mode, and `matrix` refuses a launch allowlist that names one. Controls and sentinels belong to `--rehearsal`, on a synthetic tree. Same-parent evidence at launch is the witness allowing the receipt beside the canary (`peer`), never opened | `test_a_launch_carries_no_control_or_sentinel`; `test_files_opened_refuses_a_draft_or_rehearsal_allowlist`; matrix pins |
| 7 | MED | The brief and 06 prefilled row-6 results and exclusion labels | **Fixed.** 03 quotes rows 1-5 and 7 verbatim (RLD:28595-28601, 28603-28606), row 6's rule as a one-line quote of RLD:28602's operative sentences, RL-232 §2 item 2's operative clause (RLD:29111) and item 3 verbatim (RLD:29112). The named spans and their window are left out. 06 fills the exclusion spans from `row7.required_spans` | Strict quote checker (below) |
| 8 | MED | Review not recorded; dispositions incomplete; merge-tree evidence stale | **Fixed.** This review is row 2 of the review chain, with this table. PR body rows 1 and 5 cite both and no longer say every round-1 finding was fixed. The new head's CI runs on GitHub's merge of the head with current `main`, which is the current merge tree. The hosted gate-ledger job skips drafts by design (`gate-ledger.yml`, the job's `if`); it runs when the lead marks the PR ready. Until then the evidence is the local `scripts/check_gate_ledger.py` run on the final body and head | PR body; checker output in the PR's final state |
| 9 | LOW | Three inline quotes wrapped across lines | **Fixed.** 03's RLD:28865 and B23's RLD:28678 and RLD:28753 quotes are each on one physical line, as is B23's "Comes back to me", which the stricter checker also found | Strict checker: 0 wrapped |
| 10 | LOW | RL-241 already rules S-8's fourth sentence | **Fixed.** B23 §2.1, §4, §5 and the skeletons use RL-241's sentence (RLD:29673) and carry its pending Mythos batch-review status | — |
| 11 | LOW | The early return lacked the NEEDS_RULING fields | **Fixed.** 03 requires `Question`, `Options considered`, `Recommendation` and `Blocked work` (contract §3) for a matrix STOP and for any NEEDS_RULING | — |

**Found while fixing (not in the review).** The strict quote checker also found wrapped posting templates in
A02/05, A10, A13 and A15; they are now fenced or on one line. Two cutoff guards (log behind the ref; something
present under `--absent`) were also caught by a later guard, so their mutants survived until the tests asserted the
specific reason. The matrix's check that `peer` is a listed receipt is now tested with a crafted allowlist.

### Round 3 verification

| Check | Command | Result |
|---|---|---|
| Seat tools and the cutoff tool | `python3 -B -m unittest tests.contracts.cadence_looks.test_align_packet_seat_tools` | 66 tests OK, 3.8 s |
| The four scanner suites | `python3 -B -m unittest tests.test_single_count_discipline_census tests.test_git_fixture_maintenance tests.test_battery_float_consumers tests.test_ci_docs_only` | 66 tests OK (1 skipped) |
| Mutants | 34 single mutations of the three tools, each applied in place, the module run, the file restored (sha256 checked after) | 34 of 34 killed, including the reviewer's two: cutoff `<=` to `<`, and the canary's witness check removed |
| Verbatim blocks and inline quotes | Strict scratch checker against the RLD at `a3146cc11`: each marked block byte-equal to its lines; each inline quote of 20 or more characters on one physical line and a raw substring of the RLD | 10 of 10 blocks equal; 0 wrapped; every other quoted span is a labelled template, tool output or code |
| Protected files | `git diff 1e77a4f71 -- RUN_STATE.md TASK_QUEUE.md docs/paper/paper1/paper1.md` | Empty |
| `git diff --check` | — | Clean |

Not run locally: `tests.test_shard_tests` and the whole suite, per the test budget. CI runs both. The timing
exemption for the module (`scripts/test_timings.json`) is updated to 66 tests and three tools.

## Blind status

Blind. Opened: rulings (RLD), code and schemas at public commits, PR #986's files at `5b0e53dfc`, the committed
draft input record and its public index, the three kit files at audit commit `8c7f11535`, RUN_STATE item headers
(and the bodies of RS712 and RS713), `LOOKS.json`'s look ids, and `paper1.md` heading lines. No custody, energy,
power, meter, transcript, withheld, key, sealed, restricted, slot, hazard or registration-value file was opened,
listed or hashed. Nothing under `docs/bytes/stage1/`, `/Volumes/JW-EXT/bytes-release`, `night-*` or `campaign-out`
was opened, and no `stream.jsonl` or `events.jsonl`. No SSH. **One disclosure:** a local run of
`tests.test_shard_tests` imports, through unittest discovery, other modules whose `skipUnless` guards `stat`
paths under `/Users/edr/night-archive/` and `/Users/edr/night-custody/`. The sandbox refused every one with
`Operation not permitted`. Nothing was read, listed or hashed, and the module was not run again.

**Round 2.** Still blind. Opened in addition: the round-1 review report in the reviewer's scratch directory, more
RLD lines and code at public commits (`controls_book.py`, `controls_layout.py`, `cadence_controls_run.py`,
`inst01_span_index.py`), PR #986's exported files, and CI logs of this PR. Every canary, sentinel, control and
activity history in the tests is synthetic, under a temporary directory. The one git smoke run of
`cutoff_state.py` looked up this repository's own `README.md`. Nothing listed above as not opened was opened.

**Round 3.** Still blind. Opened in addition: the round-2 review report (not its `events.jsonl`), RLD lines up to
RL-241 at `a3146cc11`, `controls_layout.py` and `controls_release.py` for the public file's name, and
`gate-ledger.yml`. The path `public/lm-interim-01/PUBLIC.json` appeared only in file listings; the file was not
opened. Every git history in the tests is a
disposable repository of synthetic commits, and every Seatbelt answer but one comes from a fake policy. The one
real `sandbox_check` call asks about a missing path in a temporary directory and opens nothing.

`RUN_STATE.md`, `TASK_QUEUE.md` and `paper1.md` are unchanged on this branch.
