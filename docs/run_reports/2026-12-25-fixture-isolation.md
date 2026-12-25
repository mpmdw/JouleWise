# Stop two fixture failures when the CI test order changes

The [35-shard trial](https://github.com/mpmdw/JouleWise/actions/runs/51777194542)
failed in two jobs. The final gate correctly rejected the run. Its elapsed
time does not count as a successful benchmark. This change keeps the old
assertions, adds an isolated regression test and changes only test fixtures.

## Load the campaign runner outside the replay patch

In [shard 16](https://github.com/mpmdw/JouleWise/actions/runs/51777194542/job/160067973918),
19 bracket checks failed at the same synthetic setup step. This happened
after a worker ran the unsplit remainder of the source replay tests.
Four checks on bound data ran first. The next check intentionally made
the catalog loader return `None`. The fixture then imported a test helper
for the first time. That helper loaded both copies of the campaign runner
while the patch was active. Each copy kept the mock in a local binding
after the patch ended. The later writer refused the fixture because it
could no longer resolve campaign membership.

The fixture now imports that helper when it loads. Its synthetic idle
records and the authenticated catalog checks are unchanged. A new
regression runs in a fresh Python interpreter so earlier imports in the
test process cannot hide the fault. It exercises the adapter projection
under a patched catalog and verifies the real binding on both runners
after leaving the projection. The child uses the same interpreter as
the suite and needs no optional packages or external service.

Before the fix the new test failed under Python 3.13 and 3.14. In a
separate fresh worker without site packages, running
`test_catalog_authentication_schema_and_trigger_d_e_f` before
`test_accepts_explicit_valid_calibration_custody_store` reproduced the
writer refusal under Python 3.13. On the fixed tree that order passed on
both interpreters and both runner bindings were the original function.

## Publish the fake worker exit status in one rename

A test saw the path `worker.done` and read an empty string while expecting
exit code 7. The same assertion at line 404 failed on a
[December 19 PR job](https://github.com/mpmdw/JouleWise/actions/runs/50477938042/job/155753693240)
and again in the
[December 25 experimental schedule](https://github.com/mpmdw/JouleWise/actions/runs/51777194542/job/160067973920).
That experiment failed. Its elapsed time is excluded from successful timings.

The fake worker's parent waited for the return code and then wrote it to the
path observed by readers. Creating the file and making its contents visible
are separate operations. The test's wait could return between them. The
publisher now writes to a temporary sibling, closes it and atomically
replaces the final path. The directory is private to a synthetic job.
Readers, timeouts, exit codes and production behavior are unchanged.

### Verification

For both the prior and updated versions, a local harness extracted the
exact `fake-launchd` program from the test module. It supplied a synthetic
property list containing only a short-lived Python child returning a chosen
exit code. Only the fixture ran. The harness observed the final pathname
after the publisher opened its file and before it wrote any bytes.

On each of Python 3.13 and 3.14, all 20 forced observations of the old stub
saw an empty status. Zero of 20 forced observations of the revised stub saw
a premature final path. The exercise covered 0, 2, 7 and 143 five times
each, with one additional ordinary run per version and exit code. All 48
completions per interpreter preserved the expected code. The temporary
sibling was gone after each successful publication.

## Time at risk

The [successful retry](https://github.com/mpmdw/JouleWise/actions/runs/50477938042/job/155765351364)
of that shard used 31m10s. In the sampled 30 days, the primary PR failure
logs showed this symptom once. If the same run recurred at that duration,
this fix could avoid up to 31m10s of runner time. A different shard also
failed and its retry ran longer, so we credit zero end-to-end time on that
PR. The historical run predates the move to Arm. The estimate is an
illustration of retry exposure, not a current duration forecast.

Reverting this change restores the original write and its race. The check
continues to require the exact exit code and the same cleanup evidence.
