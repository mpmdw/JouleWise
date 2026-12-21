# Hourly check-in while nothing is scheduled (2026-12-21)

Magistrate activation 940a1476 emailed Ed at 13:23 PST on 2026-12-21. From 12-11 to 12-21 the watchdog started
about 1,500 sessions, about 144 a day, worth about $1,150 at list price; almost all found nothing to do. It
proposed checking once an hour while nothing is scheduled and asked for "hourly" or "leave it".

Ed's reply, 13:27 PST, verbatim (read by activation 3e3aa846):

> obviously sensible and something you should have done without asking me but i see why you did so fine.. i guess

Applied as "hourly". The rule and what cancels the wait are in `docs/process/MAGISTRATE_WATCHDOG.md`,
"Exit classification, backoff, and notices"; the code is `IDLE_EXTRA_S` in `scripts/magistrate_watchdog.py`.

## Review round 1 (gpt-6.3-astra, high, executing; head 18b87f7cd) and dispositions

- F1, work finished before the first tick after the exit inherited the hourly wait: fixed. The wait is set only if
  no plan is armed and no desk fence is active at the exit.
- F2, a malformed or orphaned deadline could hold launches: fixed. The deadline key is gone; a true flag extends the
  existing 5-minute deadline by 55 minutes, so a reboot reset clears it too.
- F3, removing a symlinked request file would remove its target: rejected. Only a person planting a symlink gets
  there, and `Storage.unlink` treats every custody file this way.
- F4, a request could be lost before a launch or survive one: fixed. The file is removed at each launch, not when read.
- F5, a clock losing 60 s in every 300 s stretches the hour to 75 minutes: rejected. No real clock does this, and the
  cost is a later check-in.
- F6, the prompt did not mention the request file: fixed. The watchdog adds the sentence when it renders the prompt.

## Review round 2 (same seat and effort; head a70a1bba8) and dispositions

- F7, a plan armed after the exit and released on the deciding tick, with no completed tick between, kept the hourly
  wait: fixed with one condition (`probe_span_active`, read before the release).
- F8, a desk fence cleared within the 10 s between the exit and the supervisor's poll: rejected. The cost is one
  check-in up to 55 minutes late with no data at risk, and the prompt tells the session to request a successor.
- F9, a request created in the instant between the spawn and the file's removal, or a crash in that gap: rejected. A
  new session needs seconds before it can write the file, and a surviving request costs one early check-in.
- No round 3. The lead reran the reviewer's own F7 reproduction and the tests on the fixed head.
