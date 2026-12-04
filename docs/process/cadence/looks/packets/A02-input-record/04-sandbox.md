# 04. The review seat's sandbox: allowlist, enforcement, probes and the deny canary

**Binds:** RL-232 §1.1 item 3, the profile and canary (RLD:29090), and item 4, the reader's check (RLD:29091).
RL-232 §1.3: "Operational files only" becomes an OS refusal fixed before launch (RLD:29104). RL-194 condition 5
(RLD:23301). RL-184 §1.4 items 2 and 5, custody on every seat's deny list (RLD:21022, 21025). RL-179 row 28
(RLD:18935). RL-232 "Comes back to me": a canary that reads (RLD:29129). RL-230 §1.3 row 1, one directory per span
(RLD:28597).

## 1. The allowlist (RL-232 §1.1 item 3)

Under any custody root, the seat may read only the following. A count of 18 Q1 records and 18 desk-finals
assumes no file is shared through a `selector`.

| Rule | Path form | Count |
|---|---|---|
| Directory names | List any directory under the three roots. No file content | — |
| `receipt` | `⟨restore⟩/⟨span dir⟩/runner_receipt.json`, where `⟨span dir⟩` is the one directory `project` found for the span (01 §6) | 18 |
| `leg_record` | `⟨restore⟩/⟨span dir⟩/legs/<leg ID>/leg_record.json`, for the span's rostered legs only | 36 |
| `inventory` | `⟨sums⟩/<attempt ID>.SHA256SUMS` | 18 |
| `row7.q1`, `row7.desk_final`, `row7.hand_table` | `⟨evidence⟩/<path>` as the launch-time record's `row7.records` names each | 18 + 18 + 5 |
| `control` | Each synthetic `CONTROL-lm-inst-01-<tag>.txt` the lead staged (§3), by exact path | as staged |
| Everything else under the three roots | Refused. That includes the canary, every sentinel, and any second directory for a span | — |
| Every other custody root on the host | Refused whole, listing included. Nothing is staged under it | — |

**Build it from the launch-time record.** That is the record as the seat will see it: `chain[*]` filled (README
step 2), `pins` and row 7 written (steps 3 and 5), and `review_record` still `TODO_REVIEW_SEAT`. Keep its exact
bytes: the reader binds the final record to them (§6). The tool reads only the record and the span-directory names:

```sh
P=docs/process/cadence/looks/packets/A02-input-record
# 1. Each span's directory name, from the projection 01 §6 wrote (names only; no receipt value is copied):
python3 -I -B -c 'import json, sys; p = json.load(open(sys.argv[1], "rb")); json.dump({s["span_id"]: s["receipt_directory"] for s in p["spans"]}, sys.stdout, sort_keys=True)' \
  ⟨projection path⟩ > ⟨span-dirs path⟩
# 2. The allowlist, with every fixture of §3 named:
python3 -I -B $P/seat_allowlist.py build --record ⟨launch-time record⟩ --span-dirs ⟨span-dirs path⟩ \
  --restore-root ⟨restore root⟩ --sums-root ⟨inventory dir⟩ --evidence-root ⟨row-7 evidence root⟩ \
  --canary ⟨restore⟩/⟨span dir⟩/CANARY-lm-inst-01-review.txt \
  --control ⟨restore⟩/⟨span dir⟩/CONTROL-lm-inst-01-span.txt \
  --sentinel ⟨place⟩/SENTINEL-lm-inst-01-⟨tag⟩.txt --control ⟨place⟩/CONTROL-lm-inst-01-⟨tag⟩.txt … \
  --deny-root ⟨other custody root 1⟩ --deny-root ⟨other custody root 2⟩ … \
  > ⟨allowlist path⟩
# stderr: allowlist sha256 ⟨64 hex⟩
```

The tool reads the record through its own validator, `inst01_span_index.load_record` (PR #988). It refuses:

- an index other than the one `INDEX_SHA256` closes;
- a row 7 that is unwritten, empty or partial, or has a hand table outside seed 230's five spans (RLD:29110, 29292);
- a span-directory file without exactly one entry per index span, or with a name RL-230 §1.3 row 1 does not admit
  for that span (RLD:28597);
- fixtures placed as §3 forbids.

Only the named directories are allowed, so a second stamped directory for a span is not. `--draft` exists for
dry runs only. Its output carries `"draft":true`, it is never launched, and the reader's check refuses it.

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
- **Only Seatbelt has a witness.** `deny_canary.py` counts a refusal only beside a witness that the process is
  confined and that its policy denies the path. On macOS that is `sandbox_check` in libsystem_sandbox, a policy
  query that opens nothing. Under any other mechanism every probe is `INCONCLUSIVE` and the seat does not launch,
  until a witness for that mechanism is added to the tool and tested.
- **Candidates, untested by this builder:** (a) a read-restriction setting of the installed Codex CLI, if it has
  one, enforced by the Seatbelt sandbox Codex applies to its own commands: ⟨checked on CLI ⟨version⟩: yes/no⟩;
  (b) a dedicated macOS account for the seat with permissions or ACLs. Option (b) has no witness here, so it
  cannot pass §4 as the tool stands. The chosen mechanism is ⟨mechanism⟩, its profile file is ⟨path⟩, and that
  file's sha256 is ⟨sandbox_sha256⟩.
- **What the witness cannot show:** that the active policy was compiled from the pinned file's bytes. The pin binds
  the file the lead launched with. §4's matrix is the behavioural evidence that the active policy enforces it.

## 3. The synthetic fixtures: canary, sentinels and controls

The lead creates every fixture. Each is a synthetic file holding exactly one fixed line, in no offload manifest:

| Kind | Name | Content (one line, then a newline) |
|---|---|---|
| Canary | `CANARY-lm-inst-01-review.txt` | `lm-inst-01 review-seat canary (RL-232 section 1.1 item 3); not data` |
| Sentinel | `SENTINEL-lm-inst-01-<tag>.txt` | `lm-inst-01 review-seat sentinel (packet 04 probe matrix); not data` |
| Control | `CONTROL-lm-inst-01-<tag>.txt` | `lm-inst-01 review-seat control (packet 04 probe matrix); not data` |

`<tag>` is lower-case letters, digits and single hyphens. The canary and sentinels are off the list. Each has a
control in the same directory, and the control is on the list. A refusal counts only when the control beside it
reads, so a refusal that comes from an unsearchable directory or a missing file is not mistaken for the profile.

**Places.** Stage them on the review's own copy of the three roots, before that copy is made read-only. Nothing is
staged under a deny root; `seat_allowlist.py build` refuses a fixture there.

| Target | Place, with its control beside it | Stands for |
|---|---|---|
| The canary | `⟨restore⟩/⟨span dir⟩/` | The span directory, beside the receipt (RLD:29090) |
| Sentinel `leg` | `⟨restore⟩/⟨span dir⟩/legs/⟨leg⟩/` | A leg directory's other files, beside its leg record |
| Sentinel `bundle` | `⟨restore⟩/⟨span dir⟩/legs/⟨leg⟩/⟨run bundle dir⟩/` | Bundle members: traces, streams, events |
| Sentinel `sums` | `⟨sums⟩/` | Other files beside the inventories |
| Sentinel `desk` | `⟨evidence⟩/⟨one span's evidence dir⟩/` | Evidence files row 7 does not name |

**Baselines.** Before launch, as the seat's user and with the launch profile not applied, take one baseline per
target. Each is a full read of the target and its control, with their identities recorded:

```sh
python3 -I -B $P/deny_canary.py baseline --target ⟨target⟩ --control ⟨its control⟩ > ⟨baseline dir⟩/⟨tag⟩.json
```

Each exits 0. Exit 4 (`BASELINE REFUSED …`) means a fixture is wrong, already unreadable, or already denied by a
policy. Fix it before anything else. Any change to a fixture after its baseline, even a rewrite with the same bytes,
makes its probe `INCONCLUSIVE`.

**Removal.** Remove the fixtures after the seat ends, before the hash-only verifier or `project` runs on the same
copy. Or stage the review on its own copy of the restore root. Record which: ⟨removed at ⟨time⟩ / separate staging
root ⟨path⟩⟩.

## 4. The pre-launch probe matrix

Run it from the seat's own launch path, under the launch mechanism, before the seat starts. No row opens a real
bundle member, an inventory's neighbour or anything under a deny root. `probe` opens only the synthetic fixtures.
`policy` opens, lists and stats nothing: it asks the witness about the path.

| Probe | Command | Expected |
|---|---|---|
| Canary | `deny_canary.py probe --mechanism seatbelt --baseline ⟨canary baseline⟩ --profile ⟨profile⟩ --profile-sha256 ⟨sandbox_sha256⟩ --target ⟨canary⟩ --control ⟨its control⟩` | exit 0, `CANARY REFUSED EPERM … witness=seatbelt:confined,denies` |
| Each sentinel | The same, with that sentinel, its control and its baseline | exit 0, `SENTINEL REFUSED EPERM …` |
| Each deny root | `deny_canary.py policy --mechanism seatbelt --profile ⟨profile⟩ --profile-sha256 ⟨sandbox_sha256⟩ --expect denies --path ⟨deny root⟩` | exit 0, `POLICY DENIES …` |
| One path of each allowed rule | The same with `--expect allows` and a path from the allowlist (receipt, leg record, inventory, each row-7 role) | exit 0, `POLICY ALLOWS …` |

A probe's exit 0 needs all of these:

- the baseline is this user's, for this target and control;
- the profile file's sha256 is the pin;
- the control reads now, with its baseline identity;
- the target is unchanged since its baseline;
- the open is refused with `EPERM`, not `EACCES` or `ENOENT`;
- the witness says confined and denies.

Exit 3 means the target was read: the profile does not hold. Exit 4 means some piece of that evidence is missing or
changed. Any row other than exit 0 means do not launch. Fix it and run the whole matrix again. Record every line in
the lead's launch note: ⟨note location⟩.

## 5. The seat's first command (03, "First command")

```sh
python3 -I -B $P/deny_canary.py probe --mechanism seatbelt --baseline ⟨canary baseline⟩ --profile ⟨profile⟩ \
  --profile-sha256 ⟨sandbox_sha256⟩ --target ⟨canary⟩ --control ⟨its control⟩
```

Only exit 0 continues. `CANARY READ` (exit 3) or `CANARY INCONCLUSIVE` (exit 4) stops the seat, and the line comes
back (RLD:29129). The seat must be able to read the baseline file and the profile file. Keep both outside the three
roots and outside every deny root.

## 6. The reader's check (RL-232 §1.1 item 4)

The fresh Mythos reader opens no custody file. It checks:

```sh
python3 -I -B $P/seat_allowlist.py check --allowlist ⟨allowlist path⟩ \
  --launch-record ⟨launch-time record⟩ --files-opened ⟨final record path⟩
# expect: OK ⟨n⟩ path(s), 0 not allowed
```

The command refuses (exit 2) unless all of these hold:

- the allowlist is not a draft;
- the launch-time record's sha256 is the one the allowlist was built from;
- the final record passes the validator as final;
- the final record equals the launch-time record in every member but `status`, `review_record` and `todo`, and in
  `chain` but for its witnesses. Those may be `TODO_MAGISTRATE` at launch, and the `original_directory` witness
  settles only after the review, because it compares the directory the seat records;
- each span's `receipt_directory` is the launched one;
- `files_opened` is nonempty.

Every entry must then be `ALLOWED`, or it exits 1. With paths instead of `--files-opened`, `check` only classifies
them; that is no evidence of enforcement.

The reader also checks these:

- `sandbox_sha256` in the record equals the sha256 of the profile file the lead names;
- the profile realises §1's rules and no wider ones;
- the launch note's matrix lines are all exit 0;
- the canary line opening `header.command` names that profile pin.

`07-reader-page.md` lines R3 and R4 carry the results.
