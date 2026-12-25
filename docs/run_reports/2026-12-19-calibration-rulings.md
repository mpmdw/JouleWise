# Calibration decisions and launch constraints, 19 December 2026

## Scope

Item 815 on `c8dfda87c` keeps the Pro on hold. The generated pointer
shows no armed item. The 74 open items and their contents were unchanged
when the hold was recorded. No reservation, attempt, measurement, transfer
of custody or analysis of new results took place.

Ed authorized recording the conditional history ruling (D-191) and
proposing the timing limits (D-192). The [design note](../design/physical-followups-calibration-window.md)
separates the programmed cadence from the estimated time allowances.
The five historical branches still require verification. Their scientific
status and the historical registrations remain unchanged.

## Desk checks

* Recomputed the schedule from the generator and pulse functions. The
  programmed span is 7,680 s and the current preparation allowance is
  300 s. In the proposed 9,480 s window, a 2,040 s first start leaves
  360 s spare after eleven intervals and the last budget. An extra
  second beyond those 360 fails the conservative example. Commanded
  recording time is 196.703125 s before runtime overhead.
* Ran 142 tests across documentation freshness, generated state and
  pointer consistency, the short-window refusal, the chain defaults and
  the post-bind minimum. All passed. Both generators passed `--check`
  and all 16 pin families passed `scripts/repin.py --check`.
  This change contains only documentation. The tests verify existing
  behavior and the arithmetic. They cannot validate a hardware schedule.
* Neon independently read the launcher on `7bd7568c0`. Retained its
  concerns about the driver inputs, clean period and writer timing.
  Adding four minutes to an untouched ten-minute reserve would give
  162 minutes. D-192 spends four of those ten. No startup estimate
  counts as measured. The private invocation manifest links the original
  prompt, response and disposition. No pass on the merge candidate is
  implied.

## Pending

Keep the draft under review. Check exact first-sample evidence before
conversion to whole seconds and require timing-only review for an
incomplete third day even if both floors are met. Verify the complete
quarantine record, admission and custody gates, storage decision and
timing feasibility before registration or use. T17's twelve uncounted
requests have a separate release path. Counted T17 and I17 stay closed.
