# Blind verification of five calibration history references

**Tier 2 reference check, v2 (reference wire format v1).** This blind desk check follows [lineage comparison](physical-followups-lineage.md). It preserves five immutable histories including all shared receipts. It grants no authority over a ledger, unresolved attempt, pin, issuing location, calibration, value access or launch. It does not issue a prior set or change any consumer. D-109 and the [ledger](../contracts/calibration_ledger.md) and [append](../contracts/calibration_ledger_append.md) contracts remain in force.

## Scope and trust

Verify the bytes of every governed file named by the supplied histories. Identify every declaration and finalization even when a session remains open. A missing finalization is an obligation with no file assertion. Success is limited to the sources authenticated and read on this pass.

The import-only entry point is `joulewise.followup_archive.verify_references(*, seed, sources, references, expected_sha256, proofs, routes, streams, max_metadata, max_records, max_members, max_body_bytes)`. No command line, globals holding evidence, paths opened, subprocesses, Git, network, automatic retrieval, extraction, writes or printing. Consume only the explicit metadata and one-pass iterables. Mutable caller collections must be stable during the call. Validate and freeze the metadata before iterating streams.

The independent input is an ordered roster of five expected reference SHA-256s supplied by the authorized reviewer from an independently authenticated record. Computing these from the candidate at verification time would verify nothing about provenance. Before such a record could be relied upon, its owner would have to verify the complete source list, physical exports, seed, immutable source identities, committed pin blobs at their exact commits and paths, source-to-copy mappings, and original transfer evidence. Preserve the prior reference set if a source changes. A new set would need its own provenance and full replay. The function verifies agreement with those bytes. It cannot discover omitted exports, authenticate Git or a sidecar's assertions, infer current availability from a past run, or protect against a dishonest trusted reader or rewritten trust roots.

## Private inputs

Use only manufactured examples publicly. All digests are lowercase 64-character hex SHA-256. Each export is a tuple of immutable bytes `(physical, committed_pin, working_pin)`. Supply one independent seed export and exactly five ordered source exports. Each source has a separate reference, also supplied in order. Use tuples for these three five-element lists. Explicitly reject missing bytes.

References and routes are strict UTF-8 JSON objects in `ledger.canonical_json_bytes` form followed by one LF. Require exact keys, types, versions and canonical bytes. Reject duplicate keys, nonfinite values and booleans in integer positions. Keep pin bytes in their original encoding and require strict JSON and the existing pin schema. Hash all evidence in its original byte form. The following fields are exhaustive.

| Object | Fields and meaning |
|---|---|
| Reference | `schema` equals `joulewise.followup_archive.v1`, `branch` is its 1-based roster index, `seed` and `export` are bindings, `attempts` is the ordered occurrence list. |
| Binding | `ledger`, `committed`, `working` are the three export hashes. `head` and `tip` give physical receipt count and last receipt digest. `evidence` is the hash of the private export provenance record. Require identical seed bindings and distinct source provenance records. |
| Occurrence | `at`, `slot`, `claim`, `final` are exactly the lineage comparison coordinates in reservation and declared-slot order. Coordinates start at 1. Null denotes absence. `links` maps exactly each owed filename to a route digest for each finalization and is empty otherwise. |
| Route | `kind` is `loose` or `pack`. `origin` is the exact original locator root. `prefix` is the corresponding member root. `evidence` is the hash of the acquisition or transfer record authenticating that correspondence. `archive` is null for loose custody or the SHA-256 of the complete original container as stored, including compression. |

Supply exact dictionaries `proofs` and `routes` keyed by the hashes of their immutable byte values. Proofs are the export and acquisition evidence records. Rehash them as opaque bytes. Include every referenced record exactly once and no unrelated entry. The acquisition evidence must bind the source identity, original locator root, exact destination and mapping, and for a pack its container identity, complete manifest and verification receipt. A loose receipt binds the authorized original tree or documented retained copy with the same chain of provenance. These are caller authentication requirements. A filename, directory listing, hash copied from the ledger or self-issued replacement receipt cannot prove a transfer.

## Independent replay

1. Require nonnegative exact integer limits. Count all six export triples, every reference and every proof and route value toward `max_metadata`, without deduplicating exports. Count physical lines including unfinished tails in all six ledgers under `max_records`. Check both before parsing. Rehash each reference against its independent pin. Verify every dependency and binding before member access.
2. Recompute from the actual exports. Reuse the ledger scanner, reducer and lineage semantics. Require canonical admitted lines at the actual offsets, including controls. Respect authenticated quarantines. Reject loose residue, unfinished intent, malformed or conflicting receipts and attempt or content conflicts. The seed must end cleanly at receipt 402 with exact committed pin and byte-identical working pin. Verify exact seed byte-prefix and receipt membership everywhere. Require five distinct, pairwise incomparable extensions, with a common prefix across all five of exactly 402. Two histories can share additional receipts. Do not infer relationships from height. Use strict replay throughout, without the lineage diagnostic inventory option.
3. Require byte-identical working and committed pins. An `exact` pin must match the physical head. A pin cannot land on an append intent or on a bracket session receipt other than its closing terminal slot finalization or governed abort. The sole admitted lag (`physical_ahead`) requires the exact seed pin bytes for both pins, with its digest at receipt 402. Reject all other relations. An open session stays open. No compensation or pin advance.
4. Rebuild the exact occurrence list for every branch, including the entire prefix, imports, invalids, abandoned, unused and unfilled slots. Count every final receipt once within its source, including completed slots withheld from terminal observations. Bind the final to the reservation or opening slot by attempt, exact original locator, epoch and full T1 with strict types. Preserve claims and aborts at their recorded coordinates. Never infer a claim from intent. Cross-check the complete list against the reference. Carry forward the actual receipt bytes as the binding of classifications, prior import provenance and identity. Do not interpret, compare, report or convert embedded bounds. Reject container-valued fields within epoch and T1. For the same attempt across sources require the same origin, original locator, epoch and T1. Its finals must also agree on disposition, content identity and the entire named artifact hash vector. Distinct attempts with the same content may differ in auxiliary files but must agree on classification and epoch. Do this before requesting any stream.
5. Valid and both classes of invalid finals owe five hashes and five links for `raw/powermetrics.plist`, `events.jsonl`, `power_trace.csv`, `instrument_evidence.json` and `manifest.json`. An abandoned final owes exactly the subset it names, from zero to five. It remains unresolved. No other names. Without a final, require no hashes and no links. Refuse a claimed standalone reservation or an unfilled slot in a completed session. Check link key equality before opening any stream. A separately documented retained copy requires its own authenticated route. A failed read cannot be replaced within this reference set. Keep the failure and require independent provenance and full replay for any new set.
6. Derive each relative member as `prefix / locator.relative_to(origin) / governed_name` by exact POSIX components. Origin and locator have matching absolute or relative form. Prefix is relative or empty. No absolute member name, traversal, dot components, empty interior components, trailing separator, backslash, NUL, alternate case, normalization or basename search. One route and member can serve repeated identical obligations only when original locator, governed name and expected hash agree. Preserve every occurrence even then. Different locations or routes need their own checks, including copies sharing a content ID.

## Authenticated stream boundary

The trusted, separately tested reader supplies `streams`, an exact dictionary keyed by route digest. Each value is a one-pass iterable of events. This interface assumes a reader under the operator's control. Synthetic events or a saved transcript cannot stand for a fresh read.

* Each regular requested member yields `("member", relative_name, byte_count, chunks)` once, in any order. Require an exact nonnegative integer size. Iterate to exhaustion over immutable, nonempty byte chunks. A zero-byte file has no chunks. Check both actual byte count and computed SHA-256 against the declared size and all corresponding ledger obligations. Reject duplicates, extras, wrong paths, mismatches or incomplete coverage. No parsing of member bytes, even JSON. Limit the number of distinct requested route/member pairs by `max_members` and the total delivered bytes by `max_body_bytes`. Check declared sizes and enforce actual limits while streaming.
* Require exactly one last event `("end", kind, evidence_sha256, archive_sha256_or_None)`, matching the bound route, then clean iterator exhaustion. An error after the last requested byte or end event still refuses. Recompute path-independent content identity from the observed SHA-256s of `instrument_evidence.json` and `manifest.json` via `ledger.content_id_from_artifact_hashes` for every final that names both primary files. Compare to the authenticated receipt. Check all owed auxiliary files even if a primary file was never named. Distinct content count does not reduce coverage.

Readers must hand over directly closable iterators for resources with cleanup obligations, including any already-started body. Guard the body as soon as the member event is unpacked, before validating the name, size, duplicate status or budget. On refusal close held body and event iterators when closable. Contain cleanup faults locally without replacing the primary refusal, starting a fresh body, printing an unraisable exception or changing global hooks. A late read failure on a normal path refuses, even after apparently complete input.
A production reader would authenticate the actual source and manifest, use no-follow regular-file reads and stable identity, and deliver only approved members. For packs it would hash the same complete stored stream it decodes, enforce resource limits on compressed and decoded input and headers, check the original transfer record, check safe unique effective names and types across the full archive, and validate terminal framing and decoder success before the end event. Hold unsupported or ambiguous formats, unsafe extensions, aliases, links, special files, changes, truncation, trailing data, incomplete scans, unavailable bytes or denied access. No extraction to disk or weaker fallback. This proposal introduces no decoder and assumes no particular archive format.

## Result

Return a frozen `ArchiveByteAccount` dataclass. Every subordinate record is a frozen dataclass and every collection below is a tuple. The account is neither a map nor a truth test. Its `__bool__` raises `TypeError("archive_account_not_boolean")`. Keep these exact fields.

* `ArchiveByteAccount(authority, roster, distinct_attempts, distinct_contents, members, sources, register)`. Authority is always `"unresolved"`. The roster is the five expected reference digests in input order. Count unique declared attempts, distinct authenticated content IDs and distinct delivered route/member pairs, respectively. Return five sources in roster order.
* `SourceAccount(head, committed, pin_relation, attempts, finals, open, pending, unused, unresolved, aborts, target_seen)`. Report physical and committed sequences, relation, per-source declaration and final counts and ordered open and pending sequence tuples. Report aborts in receipt order as `AbortRecord(at, reason)` using the abort receipt sequence and only the class `window_exhausted` for that exact reason or `other` otherwise. Evaluate `followup_calibration.restricted_metadata` over every admitted receipt including controls, excluding bound lexemes and locators. The warning must cover at least all cases identified by `restricted_sessions`. Absence of a warning cannot qualify an epoch.
* `RegisterEntry(source, at, slot, flag)`. Use zero-based source index, reservation or opening sequence and 1-based slot where applicable. Represent inapplicable coordinates by `None`. Produce each applicable flag exactly once, sorted by source, sequence, slot and flag, missing coordinates first. Keep identifiers, paths, receipt hashes, free text and values out of both sources and register.

Derive the counts and flags from the reconstructed occurrences. Only an unclaimed, unfilled slot under a governed abort counts as unused. Count each of the following once toward unresolved and register its flag.

| State | Flag |
|---|---|
| Standalone reservation awaiting a final | `pending` |
| Unfilled open slot without or with a claim | `open_reserved` or `open_claimed` |
| Claimed slot aborted without a final | `aborted_claimed` |
| Abandoned final with any amount of named evidence | `abandoned` |

Also flag any finalized slot of an open session as `session_open`. For lagging pins add a source-level `pin_physical_ahead` with both coordinates absent, plus `uncommitted_suffix` for each occurrence declared or finalized after the committed sequence. These additional flags do not increase the unresolved count. They preserve unresolved obligations even if all named bytes were present. No flag or count supplies a disposition or changes ledger semantics.

Refuse without a partial report using a fixed ValueError code. Use `archive_input` for shape or type, `archive_budget` for limits, `archive_ledger` for history conflicts, `archive_reference` for broken provenance, `archive_unavailable` for missing or unreadable streams, members or completion, and `archive_mismatch` for conflicting file bytes. Suppress underlying exception text, identities, paths, values and hashes. The caller privately retains source records, accepted digests, reader and verifier versions, and the result together for replay.

A verifier success describes only the supplied authenticated references and
the complete streams read now. The issuing preflight still requires original
locators. Do not assemble a new ledger, treat a reserve as a result, skip an
unavailable file or turn a referenced copy into an active head. A separate
prospective ruling must govern how the inventory can be used. Keep the active
predecessor and every original export unchanged.

## Review clarifications for the second implementation

A supplied exact stream dictionary transfers responsibility for each directly
closable event reader at call entry. This includes readers on unknown routes
and refusals before any read. A reader transfers its body at position four
when an exact tuple or list with at least four positions begins with the
exact string `member`, even if that event is malformed or late. Other shapes
do not transfer bodies. The reader retains responsibility for bodies it has
not handed over. Reject bare text, bytes, bytearray, memoryviews and mappings
as event or chunk sources. Never enter an unused iterable to clean it up.

Retire a transferred resource and any distinct iterator acquired from it
exactly once. Include normal exhaustion before proceeding to another reader
or reporting success. Require independent resources for distinct transfers.
Failure at otherwise clean exhaustion, including close, is
`archive_unavailable`. Cleanup cannot replace an earlier refusal. Never log
a reader exception or let cleanup report private details at finalization.

Match the ledger rule of one live session. From each opening through the
terminal slot or governed abort, only that session's receipts and authorized
append controls may intervene. Check the full history, including sessions
that eventually closed and suffixes ahead of the seed. An exact pin is
impossible with an open session, including a pin on a trailing control.
Controls after terminal closure and standalone attempts outside sessions
retain the existing pin policy. Preserve open sessions with the seed pin.

For every repeated attempt, include the exact historical import input digests
and the reservation role in the cross-source agreement check. A standalone
attempt cannot also stand for a session slot. For a slot, match the ledger's
session identity, kind, position, name and expected time role. Receipt
positions may differ across branches. A branch may preserve a reservation
that later finalized elsewhere. Conflicting declarations refuse before any
stream is read.

Continue to refuse missing or blank build identity on a reservation or
finalization. Exclude actual scalar locators and bound lexemes from the
build scan. A slot with the same name as either field is still a slot. Scan
structured metadata in every admitted control, including abandoned intents.
A build warning withholds eligibility even if file hashes agree.

### Reader and timing details

For the same attempt in several exports, require exactly the same
`capture_wall_time_s` on each final that exists, including its spelling
and any absence. This is a chronology check. Never compare or use an
embedded bound, even to resolve a disagreement. Never rewrite either
receipt or attempt to choose the correct time.

Reject a mapping returned by an iterable as well as a bare mapping.
Reject mapping views and sets as readers. Check each acquired iterator
before reading its first element. A declared close operation that cannot
be obtained is a cleanup failure even on attribute lookup. If the same
resource is supplied again, including via a distinct wrapper or on
another route, refuse without entering or closing it a second time.
The built-in empty tuple represents no reader state. Retain no list of
delivered chunks. Use weak references where available to avoid pinning
a streaming reader after retirement. Readers that cannot be weakly
referenced may be retained for identity checking until return. Supply
bounded reader objects that release their buffers on close.
