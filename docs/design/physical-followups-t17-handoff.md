# T17 S0 planning and launch context contract v1

Tier 2 in the physical_followups cluster, frozen before implementation.
Applies to [the initial 25G429 exception](physical-followups-25G429.md)
and [service exclusion](physical-followups-interlock.md) only. It creates
no release, deployment, host permission, clearance or automatic retry.

## Evidence boundary

Use pure, import-only functions in `scripts/t17_launch.py`.
`prepared(ctx, evidence)` returns a tuple describing the single allowed
pinned invocation or None. `claimed(ctx, transfer)` returns literal True
only for a verified handoff record. Never launch, look up a PID, read the
host or filesystem, mutate inputs, call a model, emit evidence or authorize
an action here. Refuse invalid types (including boolean integer aliases),
duplicate JSON keys, non-finite values, malformed or extra records,
timeouts, missing bindings and exceptions. Check real pin serialization.

Only the trusted local controller can supply these in-memory views. It
authenticates the approved deployment, controller, release and paths before
use. It opens the real private records safely, bounds their sizes, binds
their identities and bytes, validates every transition and observes clocks
on one boot. Check for sleep, clock steps or other changes independently.
Context includes the actual setup PID plus birth, target user, reviewed
reservation digest, boot, S0 identities, precomputed bounds and actual T0
and A. Scope paths are absolute canonical role-specific paths on approved
internal storage. Keep the venv invocation name. Fixtures and claimed
values convey no authority. Pin the actual Pro sampler at admission,
handoff and close independently of the historical build and sampler. A
different executable digest neither predicts timing nor explains a failure.

## Prepare

Require an unexpired, independently authorized T17-S0-a1 reservation and
a consumed, one-use arm evaluation. Require authenticated, current full
census and clean service exclusion elsewhere. Check the following original
evidence in addition to all ordinary preflight, machine, storage, time,
safety and stop checks. The shapes are in `test_t17_launch.py`.

* A fresh trusted OFF receipt must bind this attempt, window, boot and
  plan. Re-run its existing admission and enforce 600 elapsed seconds
  on both clocks before any capture. Validate raw frequency evidence,
  require zero and recompute the exact frequency gate for each maximum
  applicable sampler duration. Require the externally justified list and
  its exact matching evidence. No guessed bound, no automatic remediation.
* Require the authenticated timer probe on Darwin in the target interpreter,
  zero exit, one clean line, one wait, the expected errno 22 and 0–5 ms
  inclusive. Require preflight begin, successful finish and census start
  in order, and a final continuous qualifying three-minute census of three
  sequential samples of at least 60 seconds each with every top foreign CPU
  strictly below 30%. T0 is the integer wall epoch at completion, strictly
  after preflight start and at most 3,600 seconds later. Keep earlier
  nonqualifying observations outside the final three. Do not round a failed
  measurement to a pass.
* Execute the pinned offline planner separately at T0 and A + 600, where A
  is the actual integer arm epoch from T0 through T0 + 600 inclusive. Bind
  each full result byte for byte to the independent expected complete
  schedule, plan and job. Check the schedule digest, 12 ordered specs, no
  redos, blackout clearance, 5,550 expected, 9,510 worst, launch fit 10,070
  and fence 10,970 seconds from each epoch. The launcher deadline is always
  T0 + 10,970. Do not substitute a work or admission deadline for it.
* T0 and A must be in the same eligible Pacific band, from 02:35:00 to
  10:40:00 or from 13:15:00 to 22:37:10 inclusive, during queue eligibility
  beginning Dec 17 and before Dec 24, 2026 11 am. The later plan is a
  conservative cutoff check. Queue expiry gates the start. Bind a separate
  latest dispatch bound no later than the validated operational cutoff,
  release expiry and legal fit, and an end covering the entire later plan
  and the pre-approved recovery horizon. No general deadline extension.
  Other windows, setup costs and availability can only narrow these bands.
* Construct only a fixed pinned launcher invocation with the T17 queue,
  full kit, checkout inputs, real owner, production root, custody,
  working directory and unmodified venv. No selectors, executable
  overrides, relaunch or new polling.

## Verify transfer

Match the exact launcher success record, sole fresh UUID token, label and
purpose, wrapper PID different from the setup owner, live fence, plist and
runner JSON. Reconstruct the entire plist and runner spec, including
`gui/<uid>`, original Bash wrapper, launch helper, installed path, clean
environment, one-shot semantics, correct bootout label, 30 s claim argument
(default), 180 s exit wait and 400 s timeout. Require exactly
`ProcessType=Interactive`. Default launchd coalescing was a documented
cadence fault on 25G83. Exclude any priority, QoS, environment, callback,
path or argv override. Verify boot, machine, OS and executable separately.
An intended plist is insufficient to attest actual runtime cadence.

The trusted local witness must independently observe the genuine wrapper
and clean setup-owner exit strictly before the original 180 s limit on
both clocks. Use the earliest plausible transfer bound. PID disappearance,
a recycled PID or a lone zero exit is insufficient. The pin may proceed if
the owner dies during handoff. Once dispatched, preserve full exclusion
until verified closure and recovery even on failed transfer, unknown start,
timeout or death. A failed transfer quarantines the attempt. No post hoc
verification can guarantee a job has not started. No second launch. Require
[separate terminal and structural checks](physical-followups-t17-acceptance.md)
and lead acceptance. No energy, analysis or counted progression.

## Handoff amendment v2

For the first uncounted smoke only, use the reviewed 25G429 system
sampler identity
`60552886b843f3b4483a4f859b06a2a1a4e904d112ea0113d1db10beac116116`.
An independent observation must match at admission, handoff and close.
Keep the reviewed Part 1 identity. The release and reservation hashes
must both be nonzero and distinct.

Preserve the 600-second upper bound on last arm minus the earliest
permitted T0, including at handoff. The grant covers every T0 through
the latest T0 and every allowed arm through last arm. Check both outer
plan edges and stay within the queue. Retain the separate arm age check.
The latest arm plus 180 seconds must fit before or at grant expiry.

The original OFF receipt must already be 600 seconds old on both clocks
at the **start** of the first CPU sample. The three contiguous samples each
take at least 60 seconds. Therefore reservation wall plus 780 seconds must
be strictly earlier than the end of the integer T0 second. Keep the other
freshness, setup and frequency checks. A setup budget must fit at admission.
It sets no minimum duration above the mandatory waits and is no substitute
for measured readiness.

At dispatch, require room on both clocks for 30 seconds through T0 + 900
and 180 seconds through the earliest of A + 600, grant expiry and queue
expiry. Anchor elapsed time at the same reservation wall instant. Count
the setup owner's **entire** exit interval from the dispatch evidence,
strictly under 180 seconds on each clock, even if transfer is later.
Transfer must fit through T0 + 900. Exit must precede each cutoff. These
are necessary conditions only. A transfer or exit receipt cannot prove
a timely runner start. Retain the independent start checks and withhold
clearance for any indeterminate handoff.
