# ALIGN chain packets: `lm-inst-01` → `lm-ctl-01` → Paper 1 (no values)

Prebuilt desk packets for every step of the instrument-to-control chain that a fresh Mythos seat, the chair
(research lead) or the lead must take after the 2026-12-07 21:00 PST reset. Each packet is a template. It names
its owner, its inputs, its terminal observable and the ruling lines that bind it. It holds **no value**: every
field that does not exist yet is a placeholder `⟨…⟩`.

Built 2026-12-04 by an Opus 5.5 builder seat from the Sol planning snapshot of the same day (steps A2/A4–6, A10,
A11–12, A13, A14a/b, A15+B21, B22, B23). That snapshot numbers steps by RL-230 §6.1 (RLD:28886-28916).

## Rules for using these files

1. **Never fill a packet in place on `main`.** Copy it to the destination its step names: a RUN_STATE item posted
   by the lead, a ruling on the audit branch, a private custody file, or a seat brief. The copies carry the
   values. These templates stay value-free (RL-179 row 26, RLD:18933).
2. **`⟨…⟩` marks a value that does not exist yet.** A filled copy has no `⟨` left. Text outside the brackets is
   fixed. Where a packet quotes a ruling verbatim, the quote may not be edited. Where a ruling's sentence has fill
   slots `‹…›`, those slots belong to the chair.
3. **Every section opens with a `Binds:` line.** It lists the ruling lines that govern that section. A packet line
   that conflicts with a cited ruling is wrong. The ruling governs, and the conflict goes to the lead.
4. **Value-bearing fills belong to the chair alone.** These include the B23 figures, the instrument read's public
   figures in the A15 section and anything read under `RESTRICTED-READ`. They are made in the chair's ruling and
   nowhere else (RL-230 §5.3 item 3, RLD:28878). No seat that has made a restricted read fills or edits a packet
   for an unfrozen look.
5. **Re-verify code names at the admitted exact head.** The executor commands below are those of PR #986 at
   round 7's head `5b0e53dfc`, which is not yet admitted. The step that pins the admitted executor (A10) re-reads
   the subcommands, statuses and notice fields against that exact revision. A difference makes the packet line
   wrong, not the code.

## Cites

- `RLD:n` is a line of `docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md` on
  `audit/2026-11-10-fable` at `a3146cc11`. The log is append-only: lines 1-29563 are the same at `64a14f5de` (the
  first round's pin) and lines 1-29667 at `80b0b0b06`. Lines 1-29548 are byte-identical at `492c636b37`, which the
  planning snapshot cites. RL-236a is at RLD:29550-29563. RL-240, the "control in, idle noise out" state, is at
  RLD:29657-29667, and RL-241, S-8's fourth sentence, at RLD:29669-29675. The lead ruled both for the research lead
  on 2026-12-04, and both are pending Mythos 5.2's batch review after 2026-12-07 21:00 PST.
- `RS<n>` is RUN_STATE item n on `main` at `1e77a4f71`. RS713 is Ed's Paper 1 cutoff, **2026-12-14 23:59:59 PST**
  (2026-12-15T07:59:59Z). It is each look's cutoff unless Ed's words in RUN_STATE move it for that look before that
  look's reservation (RLD:28699). Each look's controlling item is recorded before its own reservation: A10 row 9
  for the instrument, B22 §1 row 14 for ctl. A look is in if its `PUBLIC.json` is on `main` **at** its deadline,
  which [`cutoff_state.py`](cutoff_state.py) decides once, after the deadline, from a capture of GitHub's activity
  log (B23 §1). That decision feeds only B23 and the paper. Publication is checked at once by the same tool's
  `on-main` (A14 §3.2, B22 §5.2), and A15 and B22 wait for that only.
- Code on `main` at `1e77a4f71`: `joulewise/cadence_looks/inst01_span_index.py` (PR #988),
  `controls_dc_certificates.py` (PR #985), `controls_run.py` and `scripts/cadence_controls_run.py`. Executor code:
  PR #986 at `5b0e53dfc` (`scripts/cadence_description_run.py`, `joulewise/cadence_looks/description*.py`).
- `P:n` is a line of `docs/paper/paper1/paper1.md` at `1e77a4f71`. Other writers are editing that file, so
  re-locate each anchor at fill time.

## The chain

The order is RL-230 §6.1 as amended by RL-236 §1.2 (RLD:29476): the stamps-only pass comes after the rehearsal
and before the cold pass.

| Step | Owner | Packet | Binds | Terminal observable |
|---|---|---|---|---|
| A2, A4–A6: one input record | Lead assembles, magistrate fills the chain, one fresh Sol 6.2 seat reviews once, one fresh Mythos seat reads once | [`A02-input-record/`](A02-input-record/README.md) | RLD:28892-28896, 28930-28931, 29084-29112, 29150-29171, 29289-29292 | Reader page ending ACCEPT, with the record's and the page's sha256 |
| A10–A12½: manifest, verifier, rehearsal, stamps-only pass | Lead (detached, named host) | [`A10-A12-prerequisites.md`](A10-A12-prerequisites.md) | RLD:22452-22473, 23337-23348, 29279-29287, 29473-29518 | The pass's notice line, captured verbatim |
| A13: the cold pass | Chair (fresh seat) | [`A13-cold-pass.md`](A13-cold-pass.md) | RLD:22426-22432, 22463-22466, 28872-28880, 28983, 29479-29482, 29514-29518 | The ruling with its stanza on the audit branch, and `authority/cold.json` |
| A14a: stage 1 | Lead (detached) | [`A14-instrument-run-sheets.md`](A14-instrument-run-sheets.md) §1 | RLD:22452-22456, 23182-23189, 28943-28952, 29168-29171, 29476-29481 | The stage-1 artifact commit, then the `stage1_committed` row commit |
| A14b: stage 2, once | Lead (detached) | [`A14-instrument-run-sheets.md`](A14-instrument-run-sheets.md) §2–§4 | RLD:18933-18935, 19063-19076, 22466, 23370-23382, 28695-28700, 29271-29273, 29479 | `PUBLIC.json` at `public/lm-inst-01/PUBLIC.json` on `main` with its ON-MAIN notice; after the deadline, its AS OF CUTOFF notice |
| A15 + B21: freezing line and ctl bytes | Chair | [`A15-B21-ruling-packet.md`](A15-B21-ruling-packet.md) | RLD:22475-22487, 22513-22533, 23887-23908, 28934, 29303 | One ruling with two separable sections, or a typed `ctl01_withheld` |
| B22: the ctl look, once | Lead / registered analyst (detached) | [`B22-ctl-run-sheet.md`](B22-ctl-run-sheet.md) | RLD:23869-23874, 23893-23907, 23944-23955, 28695-28700, 28909-28914, 28943-28952 | ctl `PUBLIC.json` at `public/lm-ctl-01/PUBLIC.json` and its `published` event on `main`, with its ON-MAIN notice; after ctl's deadline, B23 §1 decides it |
| B23: the figures ruling | Chair, then lead and Ed | [`B23-figures-ruling.md`](B23-figures-ruling.md) | RLD:28656-28788, 28914, 29000-29006, 29657-29675 | Both looks' in/out from one capture after the later deadline, then the ruling the case selects: both looks named, the instrument only (no ctl read), ctl only under RL-240 (case H), or no number. A case with no prescribed wording goes to the chair |

The chain's observables, in order: ACCEPT/RETURN page → exact-tree admission → verifier, rehearsal and stamps
notice → cold ruling → committed stage-1 artifact and evidence → `PUBLIC.json` on main → freezing line and ctl bytes
ruling (or a typed withhold) → ctl `PUBLIC.json` on main → numbers ruling. When an observable is missing at its
deadline, or a step refuses, the lead takes the red branch its packet names. Silence proves nothing, and it gives
no authority to start again.

## Tools beside the packets

| Tool | Used in | Tested in |
|---|---|---|
| [`A02-input-record/seat_allowlist.py`](A02-input-record/seat_allowlist.py): the launch or rehearsal allowlist, and the reader's `files_opened` check | A02/04 §1, §4, §7 | `tests/contracts/cadence_looks/test_align_packet_seat_tools.py` |
| [`A02-input-record/deny_canary.py`](A02-input-record/deny_canary.py): baselines, the identity-checked canary probe, policy queries with synthetic descendants, and the probe matrix (the seat's first command) | A02/04 §3–§6, A02/03 | the same, under a fake Seatbelt policy |
| [`cutoff_state.py`](cutoff_state.py): `on-main` (published, now), `capture` and `decide` (in or out at a deadline, once, after it) | A14 §3.2–§3.3, B22 §5.2–§5.3, B23 §1 | the same, on disposable git histories |

## Not in these packets

- A1 and A7–A9 (#986's exact-head gate and admission), A3 (the freeze-2 reader's fetch checks), B16–B20 (the ctl
  suite's second freeze, manifest and route PR, its audit and the hold-reason re-check). Those are engineering
  lanes with their own seats.
- B19's certificate run (`controls_dc_certificates pins` then `certify`, CANONICAL.md "Cadence looks") and the
  ctl rail-anchor tally. Other seats are building those. B21's section only consumes their outputs, as
  placeholders.
- Paper 1's text. B23 supplies the ruling template. The manuscript fill happens in the lead's separate paper lane,
  after the ruling.

## Blind status of these files

Built from rulings, code at public commits, schemas, the committed draft input record (public index), PR metadata
and the public text and typed headers of RUN_STATE items. No custody, energy, power, meter, transcript, withheld,
key, sealed, restricted or registration-value file was opened, listed or hashed. No real receipt, inventory or stream
was read. `LOOKS.json` on this branch's base was read only for its schema name, its look ids and whether it holds a
`lm-inst-01` or `lm-ctl-01` row or event. It holds neither.
