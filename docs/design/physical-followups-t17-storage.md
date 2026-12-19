# T17 S0 storage evidence, contract v2

Tier 2, physical_followups. Freeze this contract and its synthetic tests before
implementation. Applies only to T17 S0 attempt 1, the twelve uncounted requests
under [item 810](physical-followups-storage.md) and [item 813](physical-followups-25G429.md).
Keep [service exclusion](physical-followups-interlock.md), the [handoff](physical-followups-t17-handoff.md)
and every ordinary gate. No release, host action, polling, retry or outcome access.

## Boundary

Use four import-only standard-library functions in `scripts/t17_storage.py`.
The closed in-memory shapes are in `test_t17_storage.py`. Never call a host,
reader, clock, command or private tool, mutate inputs, emit output or expose
exceptions. Refuse missing, extra, ambiguous or malformed evidence silently.
Use exact built-in types, positive integer monotonic ns on one boot and
lowercase hexadecimal SHA-256. Reject boolean numeric aliases, non-finite
numbers, malformed UTF-8, duplicate JSON keys and broken JSONL framing.
Three functions return literal booleans. `assessed` returns a fresh comparison
dict on agreement and None on any defect. Keep the result private.

Only the trusted local adapter may supply these views. It authenticates the
typed release, controller, original hardware baseline, live boot, durable
reservation and source records. Bind every observation to its role, original
bytes, acquisition interval, clocks and transaction before projection.
Check stable private files and verified code on internal storage. Reject
substitution, aliasing, truncation, unknown coverage, clock faults or host
changes. A digest or caller assertion alone cannot attest any of this.
No deserialized approvals, desktop summaries or user-supplied pass flags.

* Require the published execution pin and both storage digests. Verify the
  entire tools manifest and config, including the pinned inventory and census,
  before use. Preserve all preparation-only flags. Keep external logging off.
  Independently check destination identity, capacity and the remaining gates.
* Match every `bound` to the authenticated attempt `T17-S0-a1`, release,
  reservation, controller UUID and boot. Use canonical nonzero hyphenated
  UUIDs, comparing boot as a UUID across sources. Preserve original spelling.
  The comparator requires uppercase boot. Never substitute a PID or the
  controller UUID for an IORegistry entry.
* Match the authorized volume UUID, exact device path and same physical disk,
  container, volume, store UUID, controller and driver instance throughout.
  Both registry IDs are positive integers. Physical and container are distinct
  `disk[0-9]+` identifiers. Volume is that container plus `s[0-9]+`.
  Require precisely one external physical disk, one store and one unlocked
  volume, no sibling, other external mount or acquisition error. The adapter
  verifies the actual APFS links, layout, parent, port and registry ancestry.
  Pin the original canonical absolute mount path, exact ordered list of distinct
  nonempty mount option strings and disabled indexing. Reject controls, aliases
  and ambiguous identities.

## Sequence

1. `available(ctx, original)` checks the current mounted baseline after
   durable reservation and before any unmount. Require the six inventory
   fields in the fixture, exact target, successful open-file scan with no
   users, clean mount and chain evidence and original settings. Busy, missing
   or unknown means hold. Preserve work. Never force, eject, unplug, change
   power or indexing, or issue a redundant remount for an untouched volume.
2. `prepared(ctx, original, pre)` repeats that check and requires one
   later successful ordinary unmount of the original UUID. Prove at least
   60 full seconds from completion to **start** of the pre-soak observation.
   Require `settled_s` equal to the floor of that interval in seconds.
   The snapshot's final tick cannot pay any of this wait. Finish before the
   final quiet census. Keep the full soak. No launch follows a failed check.
   Version 2 adds the authenticated preflight begin tick to this projection.
   It falls within the reservation and no later than the census start.
   Allow at most 3,420 s between those starts, leaving the three required
   60 s samples within the existing 3,600 s preflight bound. Bind both
   starts again to actual launch evidence. The independent post check owns
   chronology against the runner and close, which are unknowable at setup.
3. `assessed(ctx, original, pre, post, feed)` repeats preparation. Require
   census start before runner start, ordered complete runner records,
   independently verified terminal stop after runner end, then the entire
   post-close observation before remount. Reject observed attachment or
   mount changes. Check both snapshots and the original comparator result
   as below. Missing, conflicting or failed evidence quarantines the attempt.
4. `restored(ctx, recovery)` checks storage recovery after unmount, including
   on refusal or quarantine. Require independent positive proof of terminal
   stop or proven non-dispatch under the same reservation after its start,
   with no active groups, pending launch jobs or outstanding work fences.
   The service interlock remains reserved. Require a sealed post-close
   observation or documented failed acquisition after stop and before the
   sole ordinary mount by original UUID. Check zero exit, then fresh local
   inventory, chain, mount path, options and disabled indexing. A failed
   observation can never pass `assessed`. Do not require a clean run, quiet
   counters or reopened applications for recovery. Unknown closure, identity
   or recovery requires supervised handling. No timeout or forced fallback.

## Snapshots and coverage

The adapter takes the unchanged inventory and snapshot outside the launcher.
Keep its exact six inventory fields plus volume UUID, device path, boot,
external count, power index and final tick. Add only `binding` and, for the
first snapshot only, `settled_s`. Require the list
`[storage_sha256, "T17", "n1-edge-smoke", "T17-S0-a1", point]` with
`pre_soak` then `post_close`. Require null or empty-string mount, integer
zero external count, nonnegative integer power index and four nonnegative
integer counters. Begin each observation no later than its final tick.
Require its complete mount census, root present, no errors or external mounts.

Reuse the authenticated `runner_receipt.json` and `volume_censuses.jsonl`
bytes from the [terminal contract](physical-followups-t17-acceptance.md).
Check both hashes before parsing and match the post receipt hash and the
inner volume file hash. Require the pinned non-mock S0 identity, 44 ordered
successful steps, proven volume stop and 15 ordered `r1-smoke` PASS entries.
Bind wall and monotonic stamps to the enclosing step at start, before soak,
before each L001–L012 request and at close after stop. Require no reasons,
no external rows and classified internal or pseudo mounts only. Use the same
four-field mount projection for endpoints. Reject duplicate mount points,
unclassified sources, network shares, images and any known external disk
or descendant even if labeled internal. Keep all terminal checks separate.

Run the unchanged private inspect and compare procedures through the trusted
adapter. Independently subtract before from after in the order bytes read,
bytes written, reads, writes. Preserve all four signed deltas privately even
on refusal. Accept only four integer zeros. Recompute the literal power-change
flag, including on a change to zero, and require the exact `ENDPOINTS_ONLY`
comparison in the fixture. A power change alone is flagged. Record log gaps
and the item 810 condition label. Neither snapshots nor logs prove continuous
absence or bound heat or power effects. Add no in-fence observation.

Storage recovery never clears quarantine. Require verified safe closure, both
reserved-end clocks and independent local resolution before reconnection.
[Managed applications](physical-followups-t17-census.md) follow resolution.
Structural inspection still requires terminal acceptance and every independent gate. Exercise the
full `tests/contracts/physical_followups/` cluster for any cluster change.
Fixtures cannot qualify the host, adapters or recovery.
