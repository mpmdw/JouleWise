# HAND-TABLE: row 7's hand tables, Q1 print and signature for the f2-inst spans

These follow the dev hand/ pattern of `desk-cq-dev-05-s01-a2` on `audit/2026-11-10-fable` (c39ec7993). The plan is
ROW7-PLAN.md sections 1.2, 1.3 and 6. Round 2 adds RL-250, the late-desk ruling (draft, number provisional).

## RL-250 in these tools

- **No real desk runs before Mythos has ruled on RL-250 Q2** (Q3 item 1). Every tool below must also be named by
  commit and sha256 in a RUN_STATE item before it reads real input (Q3 item 3).
- **A DRAFT ruling text is for test worlds only.** AIR-DESK.sh, sign.py and rollup.py refuse a text whose `# RL-n (`
  heading line holds the word draft, in any case, inside or after the parentheses, unless they are given
  `--synthetic`. Without it the text must carry exactly one `# RL-n (` heading.
- **The lines are taken from the ruling text by program.** `late_desk.py` finds Q1 item 4's line and Q1 item 5's line
  in the text `--r1` names: RESEARCH-LEAD-DECISIONS.md once Mythos rules (the draft in test worlds). `--ruling`
  (default `RL-250`) is the number. A renumbering is that one word. On the draft text only the ruling's two
  self-references change. A non-draft text that carries another number is refused.
- **One ruling throughout.** AIR-DESK.sh records the ruling, the text's sha256 and the mode in DESK-RUN.json and in each
  RESULT.json (`late_desk`). sign.py refuses any `--r1`, `--ruling` or mode that differs from the desk's record.
  rollup.py refuses any difference among DESK-RUN.json, the RESULT.json records and the signatures (`signed_with`).
- **Every signature carries Q1 item 4's line verbatim.**
- **Disposed (Q2 item 4).** `auto/stops.json` holds only LEG_OVERTIME and/or CONTAMINATED_REDOS, and the receipt shows
  restore lines read back and feeds proven stopped (`late_desk.receipt_proof`; the pin-A lines are in its docstring).
  The close steps must be exactly restore, stop-volumes, stop-meter, stop-agents and close-volumes, each once. Every
  stop step must be proven. Every rc (a close step's and its result's), exit_code and observed must be an int 0; a
  JSON false does not count.
  - The desk slot reads `admissible`.
  - `sign.py` adds Q1 item 5's line. Its codes and detail are copied from `auto/stops.json` by program and must equal
    AIR-DESK.sh's recorded line.
  - With several codes, the details are joined as `CODE: detail | CODE: detail`, in stops.json's order.
- **HELD (Q2 item 5), never signed:**
  - a REFUSAL, an INSTRUMENT_FAULT or any other code;
  - a disposable code without the receipt proof;
  - a desk that did not build;
  - an identity check that is false;
  - a hand DISAGREE.

  AIR-DESK.sh runs all 18 spans in one run. It publishes every verdict in DESK-RUN.json and exits 3 after the run if
  any span is HELD.
- **The one stop is the quiet lock.** If a desk cannot take AIR-QUIET.lock (rc 4), that span and every later one are
  NOT RUN.
  - Each NOT RUN span gets a full row in DESK-RUN.json, with the same keys as every other row.
  - The lock-hit span's desk directory was made by this run, and it is removed.
  - The exit is 4.
  - rollup.py publishes the NOT RUN spans as not run and exits 3.
  - A lock held at the start is refused before `--work` is made.
- **The Q1 print gates nothing (Q3 item 6).** `late_desk.decide` takes no Q1 input, and AIR-DESK.sh calls it before
  the print runs.
  - Any print failure is recorded in `q1/q1print.err` and in DESK-RUN.json's `q1_print_failed`, and the verdict
    stands. Failures include a non-zero exit, unparsable output and a missing field.
  - `sign.py` checks only that the print exists.
  - The tests show that moving every Q1 temperature by +5 °C changes no verdict, no desk output and no signature byte.
- **What sign.py also requires.**
  - Every identity check is true.
  - The slot reads `admissible`.
  - `--r2` is given only on a HOLD R2 span.
  - `--signer` and `--r2` are each one line, and neither is empty or white space only.
  - A sampled span has its hand table built in (`hand_table_supplied`), with `hand/agreement.json` for this span:
    inclusion and stops agree, AGREE on FINAL, HOLD on HOLD R2.

## Order

1. `AIR-DESK.sh … --r1 <ruling text>` builds `desk-<attempt>/` for all 18 spans. It runs `q1print.py` on every span,
   after the verdict, and `keyscan.py` on every copied file.
2. `run_hand.sh <desk> <copy span dir> [check.json]` runs on each of the 5 sampled spans. It copies the hand scripts
   into `desk-<attempt>/hand/` and runs them there, as dev-05 did, in this order:
   1. `keyscan.py`
   2. `hand_table.py`
   3. `sampler.py`, `oslevel.py`, `rule5_place.py`
   4. `agree.py`: does the hand agree with the desk, stops included?
   5. `build_result.py`: the desk verdict combined with the agreement. A DISAGREE is HELD.

   It appends the hand's opens to OPENED.txt.
3. `sign.py <desk> <evid> --signer … --r1 <ruling text> [--ruling RL-n] [--r2 …]` runs on each of the 18 spans, with
   the same `--r1` and `--ruling` as AIR-DESK.sh. It refuses HELD spans.
4. `rollup.py <evid> <work>/DESK-RUN.json <out> --r1 <ruling text> --ruling-commit <audit sha>` writes
   `DESK-RUN.final.json` (every final verdict) and `DEVIATIONS-section.md` (RL-250 Q1 item 6). It refuses a missing
   RESULT.json on any span DESK-RUN.json does not call HELD, and a SIGNED FINAL span whose verdict is not FINAL or
   HOLD R2. The section holds the
   line verbatim and the ids of disposed and HELD spans, with code names and shapes only and no value. The lead
   commits it.

## Provenance

The dev sha256 is of the `desk-cq-dev-05-s01-a2/hand/` blob on the audit branch.

| File | Source |
|---|---|
| keyscan.py, sampler.py, oslevel.py, rule5_place.py | verbatim dev-05 |
| hand_table.py | dev-05's (6e3d9015…702b) with four marked F2 changes; `hand_table.dev05.diff` is the whole diff |
| q1print.py | dev-05's r1print.py (4fa69a55…9ffb) reads and line shapes, own-shaped, roster from the receipt |
| build_result.py | new; dev-05's build_result.py (b15e0515…a76d) RESULT key form where an own-shaped q600 span has the key |
| agree.py | new; the agreement check against desk-final (F-3 b; RL-218 section 4.1 as RL-250 Q2 item 4 reads it) |
| late_desk.py | new (round 2); RL-250's lines, the receipt proof and the verdict rule, shared by AIR-DESK.sh and sign.py |
| rollup.py | new (round 2); every final verdict and the DEVIATIONS section |
| run_hand.sh | new driver |
| sign.py | new; the dev REPORT.md signature form and validate_q1_record's rules (PR #799 branch); RL-250 lines (round 2) |

The full sha256 of every file is in the seat's REPORT.md.

## The F2 changes to hand_table.py

| | Change |
|---|---|
| F2-1 | q600 band: `0 <= release_to_turn - quiet_s < 5` (RS444) |
| F2-2 | No consumer: the desk's span-level `span_reference` must be absent (RS444) |
| F2-3 | `redo_quota 0`: the redo list is every contaminated attempt's reason (`legs.leg_summary` `redo_reasons`) |
| F2-4 | `deadlines/` names come from the staged inventory |

Every other line, threshold and comparison is dev-05's.
