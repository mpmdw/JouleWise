# Testing a timed-out sampler and the power grid's integer contract

The [interval-bound review](https://github.com/mpmdw/JouleWise/pull/1091)
exposed a race in an unrelated fake-sampler test and a gap in the
window-count tests. Both changes are confined to tests. No power,
calibration, measurement or selection logic changed.

## The fake must finish writing before the timeout starts

Two local quick-suite runs failed to retain the expected 220 complete
records. Other runs passed. The fixture allowed only half a second for
the new interpreter to start, install its handler and finish the file.

The revised fake touches a marker after the output stream closes.
The probe already calls its process-start callback before starting
the communicate timeout. The test waits for the marker in that callback,
bounded at ten seconds. It returns normally at the deadline so the
probe can still terminate and reap the child. After the probe returns,
the test requires confirmation that the marker appeared in time.
The 500 ms timeout, 200 ms handler delay, five-second sleep and 55 s
bound are unchanged from main.

## A valid size in the wrong type

A true Boolean has value one, which is already too few windows.
An integer subclass with value two distinguishes that minimum
from the requirement for a plain integer. Exercise both grid times
and both interval endpoints too. Invalid grid parameters must leave
the interval iterator untouched.

## Verification

Astra ran all six cadence tests and 27 grid and bound tests on
Python 3.13 and 3.14, with no skips, errors or failures. The fake uses
the python3 on the process path. The versions refer to the parent
interpreter. To reproduce from the repository root, run the two
commands below for each interpreter.

```sh
python3.13 -B scripts/quick_suite.py --module tests.test_run_night_probe_cadence
python3.13 -B scripts/quick_suite.py --module tests.test_power_bounds
```

For the following one-off checks, Astra changed source text only in
memory. No sampler outside the temporary test directory was called.

- Delaying the fake's interpreter by 850 ms returned zero records
  on the base and 220 with the revised test on both interpreters.
  Writing only 219 records still failed with the observed count.
- Replacing each strict type check with a check accepting integer
  subclasses other than Booleans, one at a time, survived all five
  times on the base. Only the window-count change failed at
  `e4b8e0218`. All five changes failed in the revised tests.
- With an intentional early exit and a one-second readiness deadline
  in the experiment, the assertion now includes exit status 4.
  Both versions removed the temporary directory.

## Review

Neon independently executed both modules at `e4b8e0218` and found
no functional defect. We verified two low-priority follow-ups from
the review. The revised assertion prints the returned diagnostic when
the fake exits early, and the other grid fields now have the same
subclass coverage. We kept the base's five-second sleep to preserve
the previous timing check. If the fake exits early the callback can
still wait ten seconds. A machine that cannot start this fixture in
ten seconds fails the test explicitly.

The pull request records the independent recheck and Opus 5.6's
decision on the exact final commit. This work confers no permission
to start a measurement or change any campaign state.
