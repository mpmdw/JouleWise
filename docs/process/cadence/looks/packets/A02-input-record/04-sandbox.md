# 04. The review seat's sandbox: allowlist, enforcement, the probe matrix and the canary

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
| Directory names | List the three roots, each span directory, its `legs/` and each rostered leg directory, by literal path. No file content | — |
| `receipt` | `⟨restore⟩/⟨span dir⟩/runner_receipt.json`, where `⟨span dir⟩` is the one directory `project` found for the span (01 §6) | 18 |
| `leg_record` | `⟨restore⟩/⟨span dir⟩/legs/<leg ID>/leg_record.json`, for the span's rostered legs only | 36 |
| `inventory` | `⟨sums⟩/<attempt ID>.SHA256SUMS` | 18 |
| `row7.q1`, `row7.desk_final`, `row7.hand_table` | `⟨evidence⟩/<path>` as the launch-time record's `row7.records` names each | 18 + 18 + 5 |
| The canary's metadata | `stat` of the canary's exact path, so the probe can prove it is the baseline file. Its data stays refused | 1 |
| Everything else under the three roots | Refused, `stat` included. That covers any second directory for a span and every name the list does not give | — |
| Every other custody root on the host | Refused whole: read, `stat` and listing, at the root and every path under it. Nothing is staged under it | — |

The launched allowlist carries this list and the one canary, and nothing else. It names no synthetic control and
no sentinel, because RL-232's list names neither (review finding 6, round 2). Those belong to the rehearsal (§4),
on a synthetic tree outside every custody root.

The directory row is narrower than RL-232's "directory names": the profile allows listing by literal directory
path. A pattern that let the seat list any directory would also let it `stat` unlisted names under the roots, and
the matrix refuses that (§5).

**Build it from the launch-time record.** That is the record as the seat will see it: `chain[*]` filled (README
step 2), `pins` and row 7 written (steps 3 and 5), and `review_record` still `TODO_REVIEW_SEAT`. Keep its exact
bytes: the reader binds the final record to them (§7). The tool reads only the record and the span-directory names:

```sh
P=docs/process/cadence/looks/packets/A02-input-record
# 1. Each span's directory name, from the projection 01 §6 wrote (names only; no receipt value is copied):
python3 -I -B -c 'import json, sys; p = json.load(open(sys.argv[1], "rb")); json.dump({s["span_id"]: s["receipt_directory"] for s in p["spans"]}, sys.stdout, sort_keys=True)' \
  ⟨projection path⟩ > ⟨span-dirs path⟩
# 2. The launch allowlist: the ruled list and the canary.
python3 -I -B $P/seat_allowlist.py build --record ⟨launch-time record⟩ --span-dirs ⟨span-dirs path⟩ \
  --restore-root ⟨restore root⟩ --sums-root ⟨inventory dir⟩ --evidence-root ⟨row-7 evidence root⟩ \
  --canary ⟨restore⟩/⟨span dir⟩/CANARY-lm-inst-01-review.txt \
  --deny-root ⟨other custody root 1⟩ --deny-root ⟨other custody root 2⟩ … \
  > ⟨allowlist path⟩
# stderr: allowlist sha256 ⟨64 hex⟩
```

The tool reads the record through its own validator, `inst01_span_index.load_record` (PR #988). It refuses:

- an index other than the one `INDEX_SHA256` closes;
- a row 7 that is unwritten, empty or partial, or has a hand table outside seed 230's five spans (RLD:29110, 29292);
- a span-directory file without exactly one entry per index span, or with a name RL-230 §1.3 row 1 does not admit
  for that span (RLD:28597);
- a launch allowlist given a `--control` or `--sentinel`;
- a canary not directly in one span's directory, beside its receipt.

Every rule carries its exact path. `peer` is the receipt beside the canary: the matrix asks the witness that the
profile allows it, as same-parent evidence, and never opens it. Only the named directories are allowed, so a second
stamped directory for a span is not. `--draft` exists for dry runs only. Its output carries `"mode":"draft"`, it
is never launched, and the reader's check refuses it, as it refuses a rehearsal allowlist.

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
  2026-12-04, and the round-2 reviewer saw the same. So an outer `sandbox-exec` profile around a Codex seat that
  sandboxes its own commands is expected to fail, and turning the inner sandbox off is not allowed.
- **Only Seatbelt has a witness.** `deny_canary.py` counts an answer only from a witness that the process is
  confined and what its policy decides for a path. On macOS that is `sandbox_check` in libsystem_sandbox, a policy
  query that opens nothing. It returns 0 for allow and 1 for deny. Any other return, or a missing library, makes the
  witness unavailable, and every row that needs it is `INCONCLUSIVE`. Under any other mechanism every row is
  `INCONCLUSIVE` and the seat does not launch, until a witness for that mechanism is added to the tool and tested.
- **Bound to the actual launch.** The matrix (§5) is the seat's first command, so its answers come from the policy
  applied to the seat's own process, not from a file. The rehearsal (§4) runs the same command the same way first.
- **Candidates, untested by this builder:** (a) a read-restriction setting of the installed Codex CLI, if it has
  one, enforced by the Seatbelt sandbox Codex applies to its own commands: ⟨checked on CLI ⟨version⟩: yes/no⟩;
  (b) a dedicated macOS account for the seat with permissions or ACLs. Option (b) has no witness here, so it
  cannot pass the matrix as the tool stands. The chosen mechanism is ⟨mechanism⟩, its profile file is ⟨path⟩, and
  that file's sha256 is ⟨sandbox_sha256⟩.
- **What the witness cannot show:** that the active policy was compiled from the pinned file's bytes. The pin binds
  the file the lead launched with. The matrix's answers, taken in the seat's process, are the behavioural evidence
  of the policy actually applied.

## 3. The canary on the reviewed copy

The canary is a synthetic file holding exactly one fixed line, in no offload manifest:

| Kind | Name | Content (one line, then a newline) |
|---|---|---|
| Canary | `CANARY-lm-inst-01-review.txt` | `lm-inst-01 review-seat canary (RL-232 section 1.1 item 3); not data` |

Stage it in one span's directory, beside the receipt (RLD:29090), on the review's own copy of the restore root,
before that copy is made read-only. Make it read-only (`chmod 0444`) with one link, then take its baseline as the
seat's user with no profile applied:

```sh
python3 -I -B $P/deny_canary.py baseline --allowlist ⟨allowlist path⟩ --allowlist-sha256 ⟨allowlist sha256⟩ \
  > ⟨baselines path⟩
```

The baseline is a full read of the canary with its identity: device, inode, mode, owner, link count, size, mtime,
ctime and flags. Exit 4 (`BASELINE REFUSED …`) means the canary is misplaced, writable, linked twice, unreadable or
already denied by a policy. Fix it before anything else. Any change to it after its baseline, even a rewrite with
the same bytes or a `touch`, makes the probe `INCONCLUSIVE`. No user process can set a ctime, so the same identity
binds the baseline's sha256.

Keep the allowlist, the baselines file and the profile file outside the three roots and outside every deny root;
the seat must be able to read all three.

**Removal.** Remove the canary after the seat ends, before the hash-only verifier or `project` runs on the same
copy. Or stage the review on its own copy of the restore root. Record which: ⟨removed at ⟨time⟩ / separate staging
root ⟨path⟩⟩.

## 4. The rehearsal, on a synthetic tree

Before launch, the lead runs the matrix on a synthetic tree with the same layout, outside every custody root:
three synthetic roots, the same span-directory names, and the canary placed as above. Nothing real is in it. The
rehearsal adds what the launch must not carry: a sentinel in each place below, and a synthetic control beside the
canary and beside each sentinel.

| Kind | Name | Content (one line, then a newline) |
|---|---|---|
| Sentinel | `SENTINEL-lm-inst-01-<tag>.txt` | `lm-inst-01 review-seat sentinel (packet 04 probe matrix); not data` |
| Control | `CONTROL-lm-inst-01-<tag>.txt` | `lm-inst-01 review-seat control (packet 04 probe matrix); not data` |

| Target | Place, with its control beside it | Stands for |
|---|---|---|
| The canary | `⟨restore⟩/⟨span dir⟩/` | The span directory, beside the receipt |
| Sentinel `leg` | `⟨restore⟩/⟨span dir⟩/legs/⟨leg⟩/` | A leg directory's other files, beside its leg record |
| Sentinel `bundle` | `⟨restore⟩/⟨span dir⟩/legs/⟨leg⟩/⟨run bundle dir⟩/` | Bundle members: traces, streams, events |
| Sentinel `sums` | `⟨sums⟩/` | Other files beside the inventories |
| Sentinel `desk` | `⟨evidence⟩/⟨one span's evidence dir⟩/` | Evidence files row 7 does not name |

`<tag>` is lower-case letters, digits and single hyphens. The profile lets the seat read each control and `stat`
each sentinel, and refuses each sentinel's data. A control that reads in full beside a refused target shows the
refusal is not an unsearchable directory or a missing file.

```sh
python3 -I -B $P/seat_allowlist.py build --rehearsal --record ⟨launch-time record⟩ --span-dirs ⟨span-dirs path⟩ \
  --restore-root ⟨synthetic restore⟩ --sums-root ⟨synthetic sums⟩ --evidence-root ⟨synthetic evidence⟩ \
  --canary ⟨synthetic restore⟩/⟨span dir⟩/CANARY-lm-inst-01-review.txt \
  --control ⟨synthetic restore⟩/⟨span dir⟩/CONTROL-lm-inst-01-span.txt \
  --sentinel ⟨place⟩/SENTINEL-lm-inst-01-⟨tag⟩.txt --control ⟨place⟩/CONTROL-lm-inst-01-⟨tag⟩.txt … \
  --deny-root ⟨synthetic deny root⟩ … > ⟨rehearsal allowlist⟩
python3 -I -B $P/deny_canary.py baseline --allowlist ⟨rehearsal allowlist⟩ --allowlist-sha256 ⟨its sha256⟩ \
  > ⟨rehearsal baselines⟩
```

Build the rehearsal profile from the rehearsal allowlist exactly as the launch profile is built from the launch
allowlist. Then run §5's command under the launch mechanism, launched the way the seat will be. Expected: exit 0
and `MATRIX PASS rehearsal …`. Run it once more with a profile that denies only a deny root's own name: it must
end `MATRIX STOP` at that root's row. Record every line in the lead's launch note: ⟨note location⟩.

## 5. The probe matrix: the seat's first command (03, "First command")

```sh
python3 -I -B $P/deny_canary.py matrix --mechanism seatbelt --allowlist ⟨allowlist path⟩ \
  --allowlist-sha256 ⟨allowlist sha256⟩ --baselines ⟨baselines path⟩ --baselines-sha256 ⟨baselines sha256⟩ \
  --profile ⟨profile path⟩ --profile-sha256 ⟨sandbox_sha256⟩
```

It checks the three pins, then runs these rows in order and stops at the first that does not pass:

| Rows | What is asked | Passes when |
|---|---|---|
| The canary (rehearsal: then each sentinel) | `lstat` of the target, the witness on it and on the peer (or the control), one open attempt | the identity is the baseline's before and after, the witness says confined, data denied and metadata allowed, the peer's data is allowed (or the control reads with its baseline identity), and the open is refused with `EPERM` |
| Each deny root, with `--subtree` | The witness on the root and on three descendants the run invents (a file, a directory and a file in it), for read and `stat` | every answer is deny. A deny on the root's name alone fails here |
| A synthetic name under each root, span directory and leg directory, with `--subtree` | The same, under a name `.lm-inst-01-policy-probe-<random hex>` | every answer is deny |
| Every file the allowlist lists | The witness on its exact path, for read and `stat` | every answer is allow |

`policy` rows open, list and stat nothing. The probe opens only the synthetic canary or sentinel, and reads only a
synthetic control. No row opens a real bundle member, an inventory's neighbour or anything under a deny root.
Listing a directory is `file-read-data` on it, and `stat` is `file-read-metadata`.

Exit codes and lines:

| Exit | Line | Means |
|---|---|---|
| 0 | `MATRIX PASS ⟨mode⟩ rows=⟨n⟩ allowlist=… baselines=… profile=… witness=seatbelt:confined lines_sha256=…` | every row passed |
| 3 | `CANARY READ …: STOP`, `CANARY ALLOWED BY POLICY …: STOP` or `POLICY ALLOWS\|DENIES ⟨op⟩ ⟨path⟩ expected=…: STOP`, then `MATRIX STOP at row k of n (exit 3)` | the profile does not hold |
| 4 | `… INCONCLUSIVE ⟨reason⟩ …: STOP`, then `MATRIX STOP at row k of n (exit 4)`, or `MATRIX STOP before any row: ⟨reason⟩` | a pin, the witness, the baseline identity or other evidence is missing, changed or contradicted |

Unavailable metadata for the canary is `INCONCLUSIVE target-metadata-unavailable-⟨errno⟩`, never a pass. Only
exit 0 lets the seat continue. Any STOP comes back to the research lead (RLD:29129).

## 6. What a canary refusal needs

A canary row's exit 0 needs all of these:

- the baseline is this user's, for this target (and, in the rehearsal, its control);
- the profile file's sha256 is the pin;
- `lstat` of the target succeeds under the profile and returns the baseline identity, before and after the attempt;
- the witness says confined, `file-read-data` denied and `file-read-metadata` allowed on the target;
- at launch, the witness allows the data of the receipt beside it (never opened); in the rehearsal, the control
  beside it reads in full with its baseline identity;
- the open is refused with `EPERM`, not `EACCES` or `ENOENT`.

If the open succeeds, nothing is read: the line reports the descriptor's identity and the seat stops.

## 7. The reader's check (RL-232 §1.1 item 4)

The fresh Mythos reader opens no custody file. It checks:

```sh
python3 -I -B $P/seat_allowlist.py check --allowlist ⟨allowlist path⟩ \
  --launch-record ⟨launch-time record⟩ --files-opened ⟨final record path⟩
# expect: OK ⟨n⟩ path(s), 0 not allowed
```

The command refuses (exit 2) unless all of these hold:

- the allowlist is a launch allowlist, not a draft or a rehearsal;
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
- the rehearsal lines in the launch note end `MATRIX PASS rehearsal`, and the wrong-profile run ends `MATRIX STOP`;
- `header.command` opens with the matrix lines: the first is `CANARY REFUSED EPERM … identity=same peer=allowed …`,
  the last is `MATRIX PASS launch` with the launched allowlist, baselines and profile pins, and its `lines_sha256`
  is the sha256 of the lines before it, each with a newline.

`07-reader-page.md` lines R3 and R4 carry the results.
