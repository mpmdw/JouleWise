# ALIGN chain packets for `lm-inst-01` → `lm-ctl-01` → Paper 1 (no values): handoff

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
| `A02-input-record/03-review-brief.md` | A4 | The once-only review brief: lead notes, then the launch copy with RL-184 §3.3, RL-194 conditions 5-6, RL-232 §2 and RL-233 §1 verbatim (seven blocks, byte-equal to the RLD lines), the canary first, the allowlist and the typed output frame |
| `A02-input-record/04-sandbox.md`, `seat_allowlist.py`, `deny_canary.py` | A4 | The sandbox allowlist and its build/check tool, the deny-canary probe, and the pre-launch probe matrix |
| `A02-input-record/05-record-skeleton.md` | A5 | The input-record skeleton: magistrate, lead and seat fields; `validate --final` |
| `A02-input-record/06-row7-seed230-checklist.md` | A5 | The seed-230 writer checklist |
| `A02-input-record/07-reader-page.md` | A6 | The fresh Mythos reader's launch note and ACCEPT/RETURN page (RL-232 §1.1 item 4) |
| `A10-A12-prerequisites.md` | A10-A12½ | Manifest outputs, verifier, rehearsal, and the stamps-only pass with its notice and return item |
| `A13-cold-pass.md` | A13 | The binding checklist (Read / Checked myself / Not checked), separate dropped and not-qualified lists, the ruling skeleton with the stanza, `authority/cold.json` |
| `A14-instrument-run-sheets.md` | A14a/b | Stage 1 and stage 2 run sheets; the span-by-span comparison with #988's projection; the positions digest check; typed GO/NO-GO; publish, verify (GitHub activity log against RS713), spent and refused notices |
| `A15-B21-ruling-packet.md` | A15 + B21 | One ruling with two separable sections: Section I (freezing line, C5, lag caption, null cases, `ctl01_withheld`) and Section II (ctl bytes, certificates, anchor tally, hold-reason list, stanza); the split variant; the hold checklist |
| `B22-ctl-run-sheet.md` | B22 | ctl preconditions (both instrument hashes, certificate agreement, bound host and others), run order, exits 0/1/2/3/4, GO/NO-GO, notices |
| `B23-figures-ruling.md` | B23 | Inclusion by date, the case table A-G (in, out, withheld, spent, late), L1-L4 and C1-C5, formats, sentence fills by RLD line, the §3.8 checklist, the release allowlist, the ruling skeleton |

Tests: `tests/contracts/cadence_looks/test_align_packet_seat_tools.py` (synthetic only). `scripts/test_timings.json`
gains one `timing_exemptions` entry for that module, as PR #988 did for its own, so the shard completeness guard
admits it before a hosted timing exists.

## Verification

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
   (`sandbox_apply: Operation not permitted`), so the mechanism was not tested. Candidates are in `04`. The probe
   matrix must pass on the mechanism chosen before launch.
5. **"Both inventories" in RL-190 §3.5** is read as the code inventory and the input pin list. Confirm it (`A13` row 5).
6. **B23 §2.1:** the §10 text for the absent forms; S-7 has no form for "instrument spent and ctl never run"; and
   S-8's fixed text uses "tripwire", which §3.8 forbids. The figures ruling settles each.
7. **RL-220 B.2's hold** (RLD:26820): no freeze-2 read on a `main` that holds ctl's row until the successor reader
   is audited. This affects when ctl's row may land relative to `lm-inst-01`'s stage 1 and stage 2 (`B22` row 10).
8. **ctl's committed stage-1 snapshot.** `controls_run` reads a private `stage1.committed.json` at preflight. Its
   production step is the registered run book's. `B22` §2 marks it.
9. At `1e77a4f71`, `LOOKS.json` holds no `lm-inst-01` or `lm-ctl-01` row or event.

## Review

Full tier: the PR adds two stdlib tools and their tests. The independent review rows are left for a Sol 6.2 high
reviewer. The packets are templates. The assertions to check are the cites, the command names against the code, and
whether any line leaks or requires a value.

## Blind status

Blind. Opened: rulings (RLD), code and schemas at public commits, PR #986's files at `5b0e53dfc`, the committed
draft input record and its public index, the three kit files at audit commit `8c7f11535`, RUN_STATE item headers
(and the bodies of RS712 and RS713), `LOOKS.json`'s look ids, and `paper1.md` heading lines. No custody, energy,
power, meter, transcript, withheld, key, sealed, restricted, slot, hazard or registration-value file was opened,
listed or hashed. Nothing under `docs/bytes/stage1/`, `/Volumes/JW-EXT/bytes-release`, `night-*` or `campaign-out`
was opened, and no `stream.jsonl` or `events.jsonl`. No SSH. **One disclosure:** a local run of
`tests.test_shard_tests` imports, through unittest discovery, other modules whose `skipUnless` guards `stat`
paths under `/Users/edr/night-archive/` and `/Users/edr/night-custody/`. The sandbox refused every one with
`Operation not permitted`. Nothing was read, listed or hashed, and the module was not run again. `RUN_STATE.md`, `TASK_QUEUE.md` and `paper1.md` are
unchanged on this branch.
