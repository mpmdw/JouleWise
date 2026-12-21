# Hourly check-in while nothing is scheduled (2026-12-21)

Magistrate activation 940a1476 emailed Ed at 13:23 PST on 2026-12-21. From 12-11 to 12-21 the watchdog started
about 1,500 sessions, about 144 a day, worth about $1,150 at list price; almost all found nothing to do. It
proposed checking once an hour while nothing is scheduled and asked for "hourly" or "leave it".

Ed's reply, 13:27 PST, verbatim (read by activation 3e3aa846):

> obviously sensible and something you should have done without asking me but i see why you did so fine.. i guess

Applied as "hourly". The rule and what cancels the wait are in `docs/process/MAGISTRATE_WATCHDOG.md`,
"Exit classification, backoff, and notices"; the code is `IDLE_RELAUNCH_S` in `scripts/magistrate_watchdog.py`.
