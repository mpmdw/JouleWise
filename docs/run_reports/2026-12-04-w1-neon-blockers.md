# W1 Neon blocker repairs, 2026-12-04

The signing branch had no active stop card. The five Neon issues took priority
in this worktree because they affect W1 admission, execution identity or
pre-release disclosure. The draft targets `ops/2026-11-26-w1-signing`.

| Finding | Synthetic reproduction on the base | Repair |
| --- | --- | --- |
| N1-1 | A generated launch view linked the W1 kit. The source checkout passed the complete registration validator. Install still refused at the validator because the view path included a symlink. | Install checks the source checkout and verifies that the launch view's code and kit point into it. |
| N1-2 | The same staging seam on a synthetic Git record sent the all-missing artifact digest to the real packet rebuild. | Arm rebuilds and checks Git evidence in the source checkout. The witness changes a bound file and verifies the packet comparison refuses the stale packet. |
| N1-15 | A second checkout's slots, schedule and runtime mutations escaped the readiness path. | Readiness passes the selected root through all seven audited sites and both fit paths. The witness also changes the anchor cap at the selected checkout's pinned commit. The generated launch tree refreshes its generator digest. |
| N6-2 | Real battery, contention and KM003C producers emitted shared clock fields on the benign members before and after a synthetic sabotage member. Benign start and stop differences changed with the sealed member's duration. | The output guard keeps member-local timing and strips the shared reference span and wall-clock stamps. |
| N6-6 | The real finalize, pack and unpack commands exposed exact session and payload sizes on stdout. | The public stdout projection permits transport status and checkout identity. The verified transport still restores the original bytes and writes its bound receipt. |

## Disclosure fields

- `km003c.members[id].member_span_ns` and `baseline_span_ns` use the
  member-span origin. Their inter-member differences had bracketed the sealed
  record in both output files. The meter clock-domain offset carries no
  member's clock position.
- `thermal.members[].battery.spans.member` and `request` use the episode
  origin in both files. The same pairs in
  `registration_diagnostics.battery_windows[*].members[].spans` use their
  own member origin in PILOT.
- `thermal.members[].contention.unmeasured_gaps` uses the episode origin.
  The number and duration of benign gaps are still available. Sealed
  members' contention and sample counts use the existing seal.
- `window_reference.span_ns` and `span_epoch_ns` are shared and removed.
  Publishing the same reference as an offset in two benign rows would
  reconstruct the difference between their starts. Clock pairs inside
  `entry_stamp`, `exit_stamp` and related records keep local monotonic
  offsets. Wall-clock fields including `epoch_ns`, `entry_epoch_s` and
  `exit_epoch_s` are removed. The existing guard also rebases the ordinary
  summary, coverage, turn and exclusion timestamps.
- Pack stdout formerly exposed `bytes`, `payload_bytes`, `files`,
  `elapsed_s`, `payload_sha256` and `finalized_manifest_sha256`.
  Unpack exposed `bytes`, `files` and `elapsed_s`. The stdout allowlist
  removes exact totals, the count and timing proxies, and both payload
  fingerprints. Paths and checkout identity remain available. The transport
  manifest and unpack receipt retain their existing verification fields.

The timing witness varies the duration of the sealed member between benign
ordinals 10 and 12. It compares every public field in both generated records
across the two variants, excluding the existing cryptographic commitments and
nonces. It checks the expected benign intervals and the absence of the
common window reference span. The transport witness varies only the sealed
member's sample bytes, confirms that both true totals change, restores the
sample stream and compares both public command outputs byte for byte after
JSON decoding.

## Verification and handoff

The five synthetic regression tests confirmed the failures on the base and
passed after the repairs. The targeted run passed 29 tests covering the
regressions, packet rebuild, desk seal, KM003C and contention. Local work
used the utility class, scratch temporary directories and at most two
compression threads. The whole-suite gate runs in GitHub CI for the draft.

This is synthetic pre-arm evidence. The lead still owns the final-head
independent review, signing gate results, and prospective W1 registration.
