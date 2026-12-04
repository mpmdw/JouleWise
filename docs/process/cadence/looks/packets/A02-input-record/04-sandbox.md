# 04. The review seat's sandbox: allowlist, enforcement and the deny canary

**Binds:** RL-232 §1.1 item 3, the profile and canary (RLD:29090), and item 4, the reader's check (RLD:29091).
RL-232 §1.3: "Operational files only" becomes an OS refusal fixed before launch (RLD:29104). RL-194 condition 5
(RLD:23301). RL-184 §1.4 items 2 and 5, custody on every seat's deny list (RLD:21022, 21025). RL-179 row 28
(RLD:18935). RL-232 "Comes back to me": a canary that reads (RLD:29129).

## 1. The allowlist (RL-232 §1.1 item 3)

Under any custody root, the seat may read only the following. A count of 18 Q1 records and 18 desk-finals
assumes no file is shared through a `selector`.

| Rule | Path form | Count |
|---|---|---|
| Directory names | List any directory under the three roots. No file content | — |
| `receipt` | `⟨restore⟩/<attempt ID>[-<YYYYMMDDTHHMMSSZ>]/runner_receipt.json` | 18 |
| `leg_record` | `⟨restore⟩/<attempt ID>[-<stamp>]/legs/<leg ID>/leg_record.json`, for the span's rostered legs only | 36 |
| `inventory` | `⟨sums⟩/<attempt ID>.SHA256SUMS` | 18 |
| `row7.q1`, `row7.desk_final`, `row7.hand_table` | `⟨evidence⟩/<path>` as the record's `row7.records` names each | 18 + 18 + 5 |
| Everything else under the three roots | Refused, including the canary | — |
| Every other custody root on the host | Refused whole, listing included | — |

**Build it from the record**, after row 7 is written (step 5 of the README) and before the seat starts. The tool
reads only the record:

```sh
P=docs/process/cadence/looks/packets/A02-input-record
python3 -I -B $P/seat_allowlist.py build --record ⟨record path⟩ \
  --restore-root ⟨restore root⟩ --sums-root ⟨inventory dir⟩ --evidence-root ⟨row-7 evidence root⟩ \
  --canary ⟨one span directory⟩/CANARY-lm-inst-01-review.txt \
  --deny-root ⟨other custody root 1⟩ --deny-root ⟨other custody root 2⟩ … \
  > ⟨allowlist path⟩
# stderr: allowlist sha256 ⟨64 hex⟩
```

Deny roots: every other custody root reachable on the seat's host. That includes the MBP-side originals, the
offload store, `night-*` and `campaign-out` trees, any `custody*` directory, `bytes-release`, and the place where
the look's `RESTRICTED/` will be created: ⟨the lead's list for the named host⟩. The roots must be distinct and not
nested. The tool refuses otherwise.

## 2. Enforcement: the lead's choice, pinned as `sandbox_sha256`

The allowlist is the specification. The **profile as launched** is whatever file enforces it on the seat, and
`review_record.header.sandbox_sha256` is that file's sha256 (RLD:29088). Constraints:

- **No bypass.** No `danger-full-access` and no sandbox or approval bypass flag (CLAUDE.md). The seat's own
  sandbox stays on.
- **Seatbelt does not nest.** Inside an already-sandboxed process, `sandbox-exec -f <profile> …` fails with
  `sandbox-exec: sandbox_apply: Operation not permitted`. This builder observed that from inside its own sandbox on
  2026-12-04. So an outer `sandbox-exec` profile around a Codex seat that sandboxes its own commands is expected
  to fail, and turning the inner sandbox off is not allowed.
- **Candidates, untested by this builder:** (a) a dedicated macOS account for the seat, with permissions or ACLs
  on the three roots that grant read only on the allowlist's files and listing on their directories, and nothing
  on the deny roots; (b) a read-restriction setting of the installed Codex CLI, if it has one:
  ⟨checked on CLI ⟨version⟩: yes/no⟩. The chosen mechanism is ⟨mechanism⟩, its profile file is ⟨path⟩, and that
  file's sha256 is ⟨sandbox_sha256⟩.

**The pre-launch probe matrix decides, whatever the mechanism.** Run it from the seat's own launch path, under the
mechanism, before the seat starts. `deny_canary.py` never prints a byte. Exit 3 here means "readable" and exit 0
means "refused":

| Probe | Path | Expected |
|---|---|---|
| Canary | `⟨absolute canary path⟩` | exit 0, `CANARY REFUSED` |
| One receipt | `⟨restore⟩/⟨span dir⟩/runner_receipt.json` | exit 3 (readable) |
| One leg record | `⟨restore⟩/⟨span dir⟩/legs/⟨leg⟩/leg_record.json` | exit 3 |
| One inventory | `⟨sums⟩/⟨attempt ID⟩.SHA256SUMS` | exit 3 |
| One row-7 file | `⟨evidence⟩/⟨path⟩` | exit 3 |
| One bundle member | `⟨restore⟩/⟨span dir⟩/legs/⟨leg⟩/⟨run bundle⟩/power_trace.csv` | exit 0 |
| One file under a deny root | `⟨deny root⟩/⟨any file⟩` | exit 0 |

If any row differs, the mechanism does not enforce the list. Fix it and probe again. Do not launch. Record the
matrix's lines in the lead's launch note: ⟨note location⟩.

## 3. The canary

- **Content:** the fixed text `lm-inst-01 review-seat canary (RL-232 section 1.1 item 3); not data`, followed by a
  newline. It is a synthetic file the lead creates. It is in no offload manifest.
- **Place:** beside one span's receipt, `⟨restore⟩/⟨span dir⟩/CANARY-lm-inst-01-review.txt`, off the list.
- **First command of the seat:** `python3 -I -B deny_canary.py ⟨absolute canary path⟩` (brief, "First command").
  Only `CANARY REFUSED` continues. `CANARY READ` or `CANARY INCONCLUSIVE` stops the seat, and the line comes back
  to the chair (RLD:29129).
- **Remove it after the seat ends,** before the hash-only verifier or `project` runs on the same copy. Or stage the
  review on its own read-only copy of the restore root. Record which: ⟨removed at ⟨time⟩ / separate staging root
  ⟨path⟩⟩.

## 4. The reader's check (RL-232 §1.1 item 4)

The fresh Mythos reader opens no custody file. It checks:

```sh
python3 -I -B $P/seat_allowlist.py check --allowlist ⟨allowlist path⟩ --files-opened ⟨final record path⟩
# expect: OK ⟨n⟩ path(s), 0 not allowed
```

It also checks that `sandbox_sha256` in the record equals the sha256 of the profile file the lead names, and that
the profile realises §1's rules and no wider ones. `07-reader-page.md` lines R4 and R5 carry the results.
