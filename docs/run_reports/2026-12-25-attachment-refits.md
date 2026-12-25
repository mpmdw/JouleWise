# Reuse identical fits inside positive G2-b attachment tests

## Scope

Five positive sweeps load 37 attachments. Each sweep uses one retained
Revision 5 test capture. Paths, controller configuration, runtime bindings,
the plan, and the synthetic launch and ledger still go through the normal
checks on every member. The controller still checks stored evidence against
the reconstruction. This is a fixture timing exercise. There was no new
power measurement.

A test-local callable keeps one successful, immutable reconstruction. It
compares both byte digests and a snapshot of the anchor and keyword options.
The callable exists only for one sweep and replaces the refit function only
during the positive loads and one additional refusal control. Wrong-root
calls fail before reconstruction. Separate uncached tests still exercise
the original function. The caching rule excludes exceptions, stopped
projections, missed pulses, spurious plateaus, recorded reasons and missing
bounds. Each successful load has to invoke the callable exactly once.
The extra control changes one pulse in the cached result and repeats the
last floor load. It must fail specifically on the stored residual interval.

## Evidence

- Pro fixture comparison on Python 3.13. The five sweeps took 484.677 s
  with 37 fits and 76.776 s with 5 fits. All 37 loads ran. Ordered trace and
  entry digests were compared within each sweep.
- [Paired Linux job](https://github.com/mpmdw/JouleWise/actions/runs/51754129585/job/159993652036).
  On one runner, the original 26 tests took 695.051 s. The prototype ran
  those 26 in the same order plus one guard in 143.400 s. This was one
  baseline-first module trial. That timing predates the extra refusal load
  and the added guard cases. The final timing map adds the two auxiliary
  sweeps as independent units.
- The previous four-worker estimate was 1,539.4 s. Scaling each measured
  duration by 1,539.4 / 695.051 gives a 317.6 s total scheduling hint.
  The sharder always discovers the remainder. That estimate is neither a
  timeout nor a promise of a fivefold change in overall CI time.
- Python 3.13 and 3.14 each passed all 91 tests across
  `tests.test_controller_g2b_attachment`, `tests.test_shard_tests`,
  `tests.test_shard_split` and `tests.test_bytes_campaign_split`.
  The focused regression changes the raw bytes, event bytes, nested
  anchor and options and then exercises refusal and retry. CI checks the
  integrated tree. No production file or stored capture changes.

## Review and rollback

Opus 5.6 identified repeated work in re-derivation. Astra instrumented the
calls and scoped reuse to successful reconstructions, after finding that
sharing only the final pulse detector left repeat parsing in place.
Independent review and the final decision belong in the PR ledger.

If reconstruction ever gains a new input outside the supplied arguments or
returns a mutable object, remove the helper and its five opt-ins, then
restore the preceding scheduling hints. Keep all original rejection tests.
