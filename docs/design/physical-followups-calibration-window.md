# Why reserve 158 minutes for twelve calibration recordings?

**Proposal for 25G429, 2026-12-19.** [D-191 and D-192](../decision_log.md#d-191-one-fresh-25g429-history-with-verified-quarantine)
leave the hardware on hold. The schedule is a design to test. No start
time, registration, new history or authority to collect is issued here.

We want to know how closely the Mac's power readings track the work that
caused them. A reading can cover the end of prompt processing and the start
of generation. Getting the total energy right can still put some of it in
the wrong phase. We switch a known GPU load on and off, record both the
commands and the power trace, and bound how far apart their edges can be.
This calibration is separate from the experiments that use the bound.

## What the gaps do

* **Within a recording**, repeat 59 one-second pulses after three warmups.
  A fixed two-second rest would put each new pulse at the same point in
  an ideal 100 ms sampling cycle. Varying the rest from 1.5 to under 2.5 s
  samples different positions. The [protocol](../contracts/powermetrics_fiducial.md)
  uses the largest residual. For independent, representative draws, 59
  is the first count for which `1 − 0.95^n` exceeds 95%. That calculation
  alone cannot establish independence or transfer to a different workload.
* **Between recordings**, the intended interval is ten minutes from one
  slot start to the next. The [pulse schedule](../../joulewise/powermetrics_fiducial.py)
  spans 174.203125 s through the last pulse. Three 5 s baselines and
  three warmups of 1 s followed by 1.5 s bring the nominal recording to
  196.703125 s. The remaining 403.296875 s in a typical step can include
  setup, processing, saving evidence and rest. Actual work can run long.
  D-102's V4 cadence followed earlier observations spaced 9–60 minutes
  apart. The measurements establish precedent. They do not establish
  a minimum time for the Mac to recover.
* **Across dates**, sample variation from day to day. Plan twelve starts on
  each of three distinct Pacific dates. There is no extra fixed overnight
  gap in this proposal. Each day's evidence and prior decision must be
  complete before another day may open.

## Where 158 and 34 come from

Measure elapsed time from the launch instant fixed in advance. A late
launch spends part of the same window. The first three rows below contain
the [generator's allowances](../../scripts/gen_derivation_night.py).

| Budget | Minutes | Reason |
| --- | ---: | --- |
| Eleven intervals and the last capture budget | 118 | 11 × 10 + 8. The first start needs no preceding interval. |
| Settle after reservation | 10 | The chain waits once before slot one. |
| Preparation | 5 | Keep the generator's existing 300 s allowance in full. |
| Startup before the chain | 15 | Proposed. The ten-minute clean period can overlap the ten-minute wait after network time is switched off. |
| Shared delay allowance | 10 | Proposed. This pays for time to reach the first sample and accumulated delays. |
| **Window** | **158** | **9,480 seconds from scheduled launch.** |

The proposed limit for the **first recording** is 15 + 5 + 10 + **4** =
**34 minutes**. Those four minutes for the writer come out of the last ten
above. Giving it four minutes *and then* reserving ten more for delays would
require 162 minutes. The generator historically allowed some startup work
in its five minutes. Reserving that whole allowance after the driver is a
conservative planning choice. The 15, 10 and 4 minute estimates are open
to measurement. A failed clean check can restart the clean period.

At minute 34, budgeting all eleven intervals from that sample puts slot
twelve at minute 144 and the end of its budget at minute 152. That leaves
**six minutes**. The [chain](../../scripts/night_chains/calibration_derivation_only.zsh)
actually measures cadence from each slot start, which precedes sampling.
It never shortens the next interval to catch up. It tests whether 480 s
remain before and after waiting. With this conservative example, 360 s
of cumulative delay still fits that test and 361 s fails. The writer's
custody deadline is ten seconds before window end. Admission alone cannot
guarantee successful recording, finalization or recovery.

## Proposed decision while still blind

Seal the launch instants and offsets before use. Compare elapsed instants
in UTC and validate Pacific dates, offsets and clock evidence separately.
Use the authenticated first slot's [sampling start](../../scripts/validate_powermetrics_fiducial.py)
even if its recording proved invalid. The launcher start, first valid
recording and first GPU pulse would each answer a different question.

| Evidence | Required behavior under this proposal |
| --- | --- |
| Sampling starts at launch + 2,040 s exactly | Pass this timing check only. |
| Sampling starts even a fraction of a second later on any date | Pause for written timing review. Compare the original timestamp before rounding to a civil second. |
| Missing, conflicting, early or off-date start, or unverifiable exhaustion | Hold. Do not infer a start or invent a clean ending. |
| Twelve finalized slots before the deadline | Ordinary completion, even if some were invalid. Apply all other checks. |
| The chain runs out of time on date three with an unused suffix | Pause for written timing review even when the counts suffice. This would supersede the third-date exception in the v2 blind proposal. |
| Existing void or independent stop | Preserve it. Timing review cannot revive a void or clear any other stop. |

Keep the existing rules for authenticated exhaustion on dates one and two.
Use only schedule, clock, completion and interruption evidence for timing
review. No energy results, fitted bounds or choices based on the outcome.
Account for all 36 assignments. Require at least **19 usable** recordings
and **24 supporting** recordings. They overlap. A recording can support a
timing check without qualifying for the estimate. Keep all other floors,
stop rules and the ban on retries, replacements, extra dates or early
success after two days.

## What still needs proof

1. Verify repeatable driver, writer, finalization and recovery times using
   separately authorized evidence on the intended build. Revisit the
   allowances before registration if they cannot hold twelve attempts.
2. Bind an authenticated schedule to the proposed registration, driver,
   generator and blind importer. The [driver](../../scripts/run_night.py)
   singles out the old Revision 6 registration. Other derivation chains
   require a literal `NIGHT_PROGRAMMED_SPAN_S` that the current generator
   does not emit. The [night gate](../../joulewise/night_gate.py) also
   lacks a ruled registration for this proposal. To cap startup at 900 s
   using the driver calculation, reserve 8,580 s after it. Reserving
   7,980 s would allow 25 minutes to start.
   Validate the independent first-sample deadline and both clocks as well.
3. Test the boundary cases above, including a fractional overrun, a reset
   of the clean period, an invalid first recording, daylight saving time,
   and incomplete evidence on a day that already meets the counts. The
   current whole-second display cannot prove the fractional boundary.
4. Verify all five histories and quarantine under D-191. Obtain separate
   scientific, storage, controller and physical release decisions. Keep
   the existing registration, pinned launcher and acceptance untouched.
