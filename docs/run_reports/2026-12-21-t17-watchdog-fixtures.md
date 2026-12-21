# T17 watchdog rehearsals, 21 December 2026

**PROVISIONAL.** Item 815 on main keeps the handoff closed. This follow-up
to the [controller rehearsal](2026-12-20-t17-session.md) changes only
synthetic tests and this record. No job, measurement, installation or
production service change.

## Reproduced failure

The watchdog checks three installation paths even when a test supplies a
temporary home and custody root. A machine with any of those paths present
therefore held the synthetic decision before its first observation. The
same three quick-tier modules failed on the parent and the controller
draft. The same dependency affected desk-fence and yield rehearsals.

The fixture now gives each rehearsal its own three installation paths.
The real permit check still runs. Introducing each path individually must
block the first observation, even for a different custody root. Service
tests that simulate a deployed installation retain their own paths.

## Between owner transactions

After admission and again after setup, the owner has dropped one lock and
has yet to take the next. At both points the reservation must exclude a
service restart on its own. A dangling launch marker introduced there
must prevent the next owner effect. Both copies must retain the reservation,
a second attempt must be refused, and independent recovery must preserve
the marker.

## Verification

- The Python 3.13 quick tier passed all 345 selected modules. The five
  watchdog, span, block-six, yield and desk-fence modules passed 263 tests.
  The physical follow-up suite passed 674 tests. These counts overlap.
- The 21 session tests and the new installation-path test passed on
  Python 3.11, 3.12, 3.13 and 3.14. The guarded runs reported no unexpected
  operations.
- Five in-memory changes each broke the intended test. Omitting each
  installation path broke its own case. Allowing service at reserve or
  ignoring the launch marker each broke both handoffs. Restoring the
  original behavior restored both tests.
- All 16 pin families and generated state and current pointer checks passed.
  The full split suite belongs in hosted CI under the
  [canonical test guidance](../../CANONICAL.md). The checks above do not
  establish live exclusion, independent exit evidence or release authority.
