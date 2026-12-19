# T17 S0 control inputs · contract v1

Tier 2, physical_followups, PROVISIONAL. Implement only the first two callbacks of the [existing admission](physical-followups-t17-intake.md) in import-only `scripts.t17_control.Control(io)`. The reviewed installation delegates `approved()` and `remote()` to this instance inside `t17_intake.reserve_once`. Keep the same mutex, spent intent, local checks, seal and enrollment. No CLI, new grant fields, Git checkout, setup, approval, credential discovery or retry. Only T17-S0-a1 uncounted. Items 810 and 813 still apply.

## Where authority comes from

1. The independent lead authenticates the exact reviewed controller commit C on main and the installed closure, review originals, stop sources and existing release prerequisites. The private release binds C, the sixteen prior review digests, assigned item and independent closer's opening commitment. No setup code sees the opening.
2. The existing typed item binds the private release digest. The lead verifies the actual allocated item and exact later main M containing it, including strict ancestry C before M, unchanged controller closure, exact M blobs for RUN_STATE and CURRENT, earlier decisions, no active stop card or conflicting transitions and the reviewed amendments. Use the authenticated repository history, without replacement objects, grafts, lazy fetch, shallow assumptions or working-tree substitutions. Fail on numbering races or changed pins. Only now can the lead fix the existing `t17_release.APPROVAL` values, including M. Separately retain the exact original provision prefix digest after enrollment of this same release. Neither M nor that prefix belongs inside the earlier private release.
3. The installed trust boundary authenticates this association through the separate lead channel before use, including issuer, exact record, deployment, code history, controller and transport closure, consent and freshness. No self-declared approval file, boolean, local hash alone, origin alias or cached ref can substitute. No network for staging during admission. The independent lead and original enrollment records remain outside setup's write authority.

## Reader

The fixture in `test_t17_control.py` defines the in-memory calls. Use built-in types and immutable byte values. These projections add no serialized records. The installation supplies one synchronous, trusted device interface. Nothing reads paths, contacts a machine or executes a command at import or construction.

* `io.lead()` supplies the authenticated existing approval as compact canonical UTF-8 bytes, original prefix SHA-256, expected installed file digests by canonical absolute path, approved HTTPS origin and positive integer nanosecond bound from the reviewed installation. Require all five, unique unaliased paths, nonempty closure including the reviewed Git executable and control reader, exact origin, existing keys and nonzero digests. Reject duplicate JSON keys and noncanonical encodings. The installation binds the complete manifest to the reviewed controller and deployment, including the actual loaded program and dependencies, Git helper and TLS trust configuration.
* `io.read()` supplies exact M state and pointer bytes, private document, original review bytes by all and only `t17_release.REVIEWED` roles and installed bytes by the exact approved path set. Hash the bytes independently and compare each to its authenticated pin. Require `t17_release.verify` at the fresh start second. Return the unchanged six inputs expected by intake, including the original prefix digest. Intake must still compare the installed release and actual unused locked enrollment before `remote()`.
* Snapshot by value. Recheck the local originals against those pins before and after discovery. Reject drift in the returned authority or start pair. The installation keeps these bounded, private, internal, stable, single-link, identity-checked, non-aliased originals through seal, with descriptor and path checks and protection against replacement and rollback. It independently rechecks installed code and live eligibility through dispatch.
* `io.stamp()` supplies fresh [wall, monotonic] ns at entry, before discovery and after its completion and readback. Require ordered positive pairs on one verified boot. Reserve the whole setup budget under both clocks. Bound the whole transaction by the smaller of the reviewed bound and remaining setup slack at entry. Use one absolute monotonic deadline. No contact at or after that bound and no acceptance of a late reply under either clock. Require `io.cancelled()` literally False at entry and both edges. The installation must latch a stop or cancellation.
* `remote()` requests exactly one synchronous `io.discover` call with the fixed argument tuple, fresh closed environment, neutral cwd, deadline and live cancellation function in the fixture. Use the watchdog's exact HTTPS repository, main ref and full ops/stop* glob together. Require the exact plain result map with integer rc 0, empty stderr bytes and just the approved 40-byte OID, tab, refs/heads/main and LF. Retain raw bytes. Any other output, STOP, missing positive control or warning refuses. Never synthesize a positive row from a summary.
* Consume each step before calling out. Wrong order, repeated use, missing bindings, timeout, cancellation, mutation, exception including SystemExit or any uncertainty ends the instance. Raise only `ValueError("T17_CONTROL_UNBOUND")` without private diagnostics. Intake returns None. Preserve the spent attempt under its existing rules.

## Installed transport obligations

Before enabling the call, independently verify the exact approved Git executable, helper chain and active HTTPS trust roots or keys. Require direct TLS peer and hostname validation, no redirects, proxies, aliases, prompts, credentials from ambient files, repository discovery or local config, no cached response, and complete advertised visibility of main and every stop branch including nested names. Verify the neutral root and home contain no repository or configuration sources. Fail closed if anonymous discovery is unavailable or any binding is missing. Never inherit process environment, STDIN or control descriptors. No shell, fetch, write, retry or fallback. Bound stdout and stderr as read. Respect the deadline and cancellation during connection, transfer and teardown. Finish and account for every helper and connection before returning even on failure. A timeout on a direct child alone cannot prove this.

An independent deployment check must establish these properties. A program cannot infer them from the output row. The authenticated final advertisement only establishes the observation at that instant. Keep local STOP, owner veto and competing-work controls current after the network boundary. If later network contact would be needed, or a transport can outlive admission, hold. No remote activity during isolation. Synthetic tests grant no release, installation or live permission.

## Binding and cancellation cases

Require exactly one reader at the end of a canonical path with suffix
`/scripts/t17_control.py`, one such `/scripts/t17_intake.py` in the same
installation, the fixed Git executable, and a unique
`/git-remote-https` helper. Verify the separately reviewed complete
closure and trust configuration before staging. Reject empty originals,
case or normalization collisions and segment aliases. Any attempted
reentry invalidates the outer call even if a callback swallows the
nested exception. Bind the start to the entry clock, copy all returned
authority and readback values before calling out, and check both clocks
and cancellation through the final local comparison. Include the
caller-approved immutable bytes and inputs across all three reads.
