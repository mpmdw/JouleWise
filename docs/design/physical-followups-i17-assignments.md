# I17 offline assignment verification · proposed v1

Tier 2. PROVISIONAL. This is the immutable design input to a future controller.
It grants no authority to run, recover, qualify, inspect outcomes or publish.
The [assignment table](physical-followups.md#exact-idle-assignment) and
[packet digests](physical-followups-storage.md) remain authoritative.

## Interface

`joulewise.i17_assignments.verify_packet(files)` is a pure, import-only check.
The caller supplies an exact built-in dict of relative str paths to immutable
bytes. It must acquire one stable snapshot, reject duplicate sources, links,
aliases, races, missing files and unexpected sources before building the dict,
and bind the complete outer inventory and executed bytes separately. A dict
cannot represent duplicate input paths. No path lookup, sorting fallback, JSON
normalization of input bytes, caller-provided key, threshold or policy override.

Supply 69 files from the v2 packet (the plan, four manifests and 64 configs)
plus the repository policy at the execution pin. Limit each key to
128 characters and each value to 32 KiB before hashing. Authenticate the exact
raw plan and B5 policy via the adopted SHA-256 pins **before** parsing. Validate
all 64 config digests using that plan. Reconstruct the four offline-only order
manifests exactly from its ordered rows without the session field. Compare their
raw bytes including the final LF. Refuse any mismatch, partial session,
substitution, repinning, duplicate JSON key, changed type, changed label or
new role with `ValueError("i17_packet")` and no file or data in the message.
Return no partial results.

Success returns a tuple of 64 plain tuples in assignment order with fields
`(session, index, block_index, position_in_block, workload, records, run_id,
config_rel, config_sha256)`. All indices start at one and index resets each
session. No input object is retained. No data are read back from disk.
The red contracts reconstruct the plan independently from the published table
and workload templates, test every path, and cross-check order and nominal
sample counts against the runner and adapter without starting either.

## Boundaries

The seed and four sessions of sixteen stay frozen, with 576 or 288 requested
readings, native workloads, no order role and the one-second B5 post dwell.
Actual sampling, a possible idle retry, the first counted failure stop, loss
accounting over all 64 assignments, calibration, blind close and analysis,
NEG-8 controls, session budget, storage, power, build and process guards
remain separate obligations. A valid plan says nothing about their status.
The first controller must refuse if it cannot bind this exact projection and
the corresponding external guards. No release, date, extra attempt or
behavior change follows from this proposal.
