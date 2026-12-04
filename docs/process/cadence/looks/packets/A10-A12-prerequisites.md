# A10–A12½: what the chair's cold pass needs from the lead's desk (manifest, verifier, rehearsal, stamps-only pass)

**Binds:** RL-190 §3.4–§3.6 (RLD:22452-22473). RL-194a §1 (RLD:23337-23348). RL-193 §5 items 5 and 7 and the
executor-revision note (RLD:23182, 23184, 23189). RL-184 §1.4 (RLD:21017-21025). RL-230 §2.2 item 3 (RLD:28645) and
§6.3 item 2 (RLD:28932). RL-234 §6 and §8 (RLD:29279-29287, 29294-29305). RL-236 §1, §3, §4.1, §4.8
(RLD:29473-29482, 29491-29497, 29508-29518). RL-230 §3.4 item 1 (RLD:28695).

The lead does all of this, detached, on the named host, outside any seat (RLD:22473, 29480). This page is the
checklist of outputs the cold-pass packet (A13) binds. It is not a run book for the executor; that is #986's run
report at the admitted head.

## A10. On `main`: final manifest and deviations, then the `committed` row

| # | Output | Rule | Placeholder |
|---|---|---|---|
| 1 | Final manifest at `docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.manifest.json` | Its commit is a proper ancestor of stage 1 (two commits, RLD:23182) | ⟨manifest commit⟩, ⟨manifest sha256⟩ |
| 2 | `inputs.pins`, `inputs.record`, `inputs.row7_sample` | All three, or no gate passes (`PRODUCTION_INPUTS`). `record` is A02's final record **after ACCEPT** | ⟨pins path/sha256⟩, ⟨record path/sha256⟩, the five spans |
| 3 | `freeze2.coefficients_sha256` | RL-221's accepted coefficient hash, in full (RLD:28645) | ⟨64 hex, from RS612⟩ |
| 4 | `outputs.counts` = `["n_legs", "n_interval_ledger_mismatch"]` | RL-194b's public count (RLD:23382) | — |
| 5 | Code pins: the admitted executor revision's inventory | No refresh of `sampler.py` or `stamp_mapping`'s imports without the chair (RLD:29507) | ⟨executor commit⟩ |
| 6 | `docs/process/cadence/looks/lm-inst-01-DEVIATIONS.md` | RL-234 §8's five rows, plus the piece-1 section, verbatim (RLD:29294-29301, 29508-29512) | ⟨deviations sha256⟩ |
| 7 | The `committed` ledger row in `LOOKS.json` | `execution_host` is the named host's own `host-id` output, never typed from a note (RLD:21002). The executor requires it from `committed` on | ⟨`hw1:` + 64 hex⟩ |
| 8 | Copy attestation, `authority/copy.json` | `verified` true; binds `receipt_commit` and `execution_host` (`scoring_sources`) | ⟨attestation sha256⟩ |
| 9 | Ed's cutoff item, before `lm-inst-01`'s stage-2 reservation (RLD:28695) | RS713 names 2026-12-14 23:59:59 PST. Ed's own words in RUN_STATE may move it for this look only before this look's reservation (RLD:28699). The controlling item is the last such one before the reservation. Record it here before reserving; A14 §3.3 and B23 §1 read it | ⟨controlling item, its time, and the reservation's time⟩ |

The cold packet also carries two lists, kept separate (RLD:22432): **dropped** ⟨ids and reasons from stage 1's
census, or the census's own line that the list is empty⟩ and **not qualified** ⟨ids and reasons from the ruled
record, with RL-193 §6's lines (RLD:23194-23200), as stage 1's census confirms them⟩. Stage 1's census gives the
final lists. The chair's ruling must equal them (`_verify_cold_pass`).

## A11. The hash-only verifier, first

```sh
python3 -I -B joulewise/cadence_looks/description_verify.py ⟨copy root⟩ ⟨verifier report path⟩ < ⟨pins.json⟩
```

- It imports no decoder and no look code. Its report holds the word `pass` or `fail` and, per path, the pinned and
  observed digests. No size, count or float (RLD:23344-23345).
- `fail` stops everything before stage 1 parses anything, and consumes nothing (RLD:23346).
- For the cold packet: ⟨report sha256⟩, and the word ⟨pass⟩.

## A12. One literal rehearsal on the named host and executor revision

One detached run on synthetic roots, with the real directory name and the real `host-id` (RLD:21023, 22472,
28932):

| # | Step | Expected | Captured |
|---|---|---|---|
| 1 | Verifier on the synthetic copy | `pass` | ⟨log sha256⟩ |
| 2 | `stamps` on the synthetic `committed` row (RL-234 §6.1) | exit 0, one notice line | ⟨notice line⟩ |
| 3 | `stage1`, real freeze-2 authority, synthetic cold authority | exit 0 | ⟨log sha256⟩ |
| 4 | The row moves to `stage1_committed` (synthetic ledger) | — | ⟨commit⟩ |
| 5 | `stage2` | exit 0; `PUBLIC.json` written | ⟨log sha256⟩ |
| 6 | A second `stage2` on the same id | **Refuses** (once-only test) | ⟨refusal line⟩ |
| 7 | Refusal cases kept: a bundle member missing from the copy makes `stamps` exit 2 with no record and the path named (RLD:29497) | exit 2 | ⟨line⟩ |

- The rehearsal binds to the **executor revision**: the content of its pinned code paths. A later commit that
  touches none of them needs no new rehearsal, and the lead records that in one line (RLD:23189).
- Each command has the form `python3 -B scripts/cadence_description_run.py <stage> --repo ⟨checkout⟩ --look-id
  lm-inst-01`, with `<stage>` one of `host-id`, `stamps`, `stage1`, `stage2` or `validate-public` (#986 at
  `5b0e53dfc`). Re-read them at the admitted head.

## A12½. The stamps-only pass on the real copy (before the cold pass and stage 1)

```sh
python3 -B scripts/cadence_description_run.py stamps --repo ⟨checkout at main⟩ --look-id lm-inst-01 \
  > ⟨notice path⟩ 2> ⟨stderr path⟩; echo "exit $?"
```

- **Row status `committed` only.** On `stage1_committed` it refuses before opening a leg file (RLD:29477).
- **One record per manifest:** `stamps-pass.<manifest sha256>.json`, private, mode 0600. A second pass on the same
  manifest refuses (RLD:29478).
- **The notice** is one canonical JSON line on stdout, on both exits (RLD:29518):

```text
{"counts":{"legs":⟨n⟩,"readable":⟨n⟩,"sites":{⟨site:count⟩},"meter_present":{⟨…⟩},"meter_clean":{⟨…⟩},"anchor_status":{⟨…⟩},"trace_fallback_method":{⟨…⟩}},"input_record_sha256":"⟨64 hex⟩","look_id":"lm-inst-01","manifest_sha256":"⟨64 hex⟩","positions_sha256":"⟨64 hex⟩","record_sha256":"⟨64 hex⟩"}
```

  The key order is the canonical writer's. The exact nesting of the four tallies is the admitted code's (R6-2):
  copy the line as printed and do not retype it.

| Exit | Meaning | Lead's act |
|---|---|---|
| 0 | Every leg `readable` | Notice → cold packet |
| 2, with a notice and the stderr line "… legs return before the reservation (RL-234 section 6.4)" | One or more returns. The record is written | Return item to the chair as a count and a shape: the three counts and the sites. **The cold pass is not signed while a return is outstanding** (RLD:29481) |
| 2, with no notice | A file the gates cannot vouch for: the whole pass stops, no record, nothing reserved (RLD:29491-29495) | Fix the input record or the copy. A changed record goes back through the Sol check (RLD:29494) |

**Return item (count only), for the lead to post:**

```text
lm-inst-01 stamps-only pass on manifest ⟨sha256⟩: notice ⟨record sha256⟩; legs ⟨n⟩, readable ⟨n⟩; sites ⟨site: count, …⟩. To the research lead under RL-234 §6.4 and RL-236 §1.7. Owner: research lead. Deadline: ⟨⟩. Branches: (a) ruled with no code change → cold pass may proceed on this notice; (b) ruled code change → new executor revision, rehearsal and pass again (RLD:29481); (c) `stream.none` → RL-202 §2.2's true-absence test (RLD:29489).
```

**Still owed, separately (RS712):** the ctl legs' `clock_anchor.status` count. At `5b0e53dfc` this pass accepts
`lm-inst-01` only, so the ctl count needs its own producer (RLD:29307). Other seats are building it. B21 consumes
it as a placeholder.
