# N1 edge v1: amendment A3, the wait timer after the second S0 NO-GO (lead, 2026-12-06)

**Date.** Sunday 2026-12-06, after the second S0 smoke attempt and before any counted span. No counted span has armed.

**Who ruled.** The lead (Claude Opus 5.5) ruled, under the standing authority to rule on preregistration changes, and records the ruling publicly per §12. This file is the §12 deviation-log entry: the date, the reason, who ruled and whether data existed. As for A1 and A2, the research lead (Mythos 5.2) reviews it in its batch from Mon 2026-12-07 21:00 PST.

**Whether data existed.** The second S0 attempt (`n1-edge-v1-a2/cq-n1-edge-smoke-a1` at pin `e8858b3fd`, kit `8bca3fb8…`) armed at 18:42:00 Sat and closed clean (RUN_STATE 765 and 766). It is an uncounted smoke span (§10). Its disclosed artifacts are these:
- **The terminal runner receipt:** sha256 `0536e8e7a63b648dd47a40233bbc7cbc75306929e5fa71d0e6458966abaae7fe`.
  - rc 0, not mock, 12 of 12 legs, `MEASURED_OK`.
  - The meter was present and proven stopped, every feed was proven stopped, and no step had a nonzero rc.
  - `RECEIPT_ENV_PREFLIGHT_RC0_BEFORE_SOAK=yes`.
- **The rows:** sha256 `bc317667d87c78c2b961a744ee03eef895e358827aeee4356cf7374bdcedc101`. The span row is `S0`, not counted, close clean, with no span exclusion. 12 runs completed, with 0 exclusions.
- **The smoke gate:** `smoke_no_go` (gate rc 1).
- **The close record's integers:** `ARMED_AT=1796524920 < RECEIPT_AT=1796528592 < CHECKED_AT=1796528808`.

The span's legs ran with the meter. Their bundles and samples stay unopened by this amendment and are preserved where they are. S0 rows never enter the close manifest.

Item 766 discloses one file read, under §10 and on item 757's precedent: the magistrate read the runner's boolean record `n1-smoke-checks.json` to find the cause. That file holds:
- per-leg wait overshoot and realized sync gap;
- slot wall time and disk bytes;
- fence and submit ordering stamps.

It holds no energy, power, meter sample or request-phase duration. This amendment uses only item 766's public text.

**What the smoke showed.** §10 requires an amendment the smoke forces to name what the smoke showed. In the gate's record, `soak_pass` and `quiet_records_pass` were true, and `phase_wait_pass` and `sync1000_gap_pass` were false (item 766):
- **phase_wait:** every leg's wait overshot its target by 7.09-7.17 ms, against the 0-5 ms bar.
- **sync1000:** the four sync1000 gaps were 1012.1-1014.3 ms, against 1000 ± 5 ms.
- **Ordering:** it held on every sync leg, with no decode submission before the fence.

The cause is the harness's wait at the pin. `sleep_until` (`joulewise/adapters/n1_timing.py`) slept in one call to 3 ms before the deadline, then polled in 0.5 ms sleeps. macOS timer coalescing wakes a sleep late by a leeway that grows with the length of the request and with the thread's QoS tier. On the leg's 0.65-1 s waits that leeway was about 10 ms, so the first sleep already passed the deadline and the poll never ran. The sync gap's 1 s sleep uses the same loop. The miss is systematic at the pin. It is a code defect, not an operational fault.

**Rulings.**

1. **The wait.** The smoke bars stay as registered: `phase_wait` 0-5 ms and `sync1000` 1000 ± 5 ms. No bar is derived anew. The harness's wait changes in PR #1044 (`joulewise/adapters/n1_timing.py`) to the design that passed review in round 2:
   - **One timer per wait.** On macOS, with the real `SystemClock`, `sleep_until` arms one one-shot `EVFILT_TIMER` for the whole remaining time, in nanoseconds. The timer is flagged `NOTE_CRITICAL`, which asks the kernel for minimal coalescing of that timer.
   - **One wake-up.** It blocks once until the timer fires, so the thread wakes once per wait in the quiet window.
   - **Registration apart from the wait.** These are separate `kevent` calls:
     - the registration asks for no output events, so a timer the kernel refuses raises at once and is never retried;
     - the wait passes no changes, so a wait interrupted by a signal cannot re-arm the timer.
   - **A recheck, not a spin.** After the wait, `sleep_until` rechecks the monotonic clock. A wait that ended early waits again for the remainder. More than four waits in one call raise.
   - **Other clocks.** Any other clock sleeps the whole remainder with its own `sleep` and rechecks. `joulewise/clock.py` is unchanged.
   - **The halving design is not adopted.** The first design reviewed halved the wait on a new timer each step. Sol's executing review found that it woke the thread 10-11 times per 650 ms wait in the quiet window.
2. **The second attempt.** The second S0 attempt (`n1-edge-v1-a2/cq-n1-edge-smoke-a1` at pin `e8858b3fd`) is preserved as a NO-GO under §12, with the artifacts listed above.
   - Its cause is a code defect, so it falls under §10's "needed change" clause, and this amendment is that prospective amendment.
   - It is not the single §10 retry, just as the first attempt was not (A2 ruling 2).
   - The amended S0 is a fresh smoke, and the §10 retry slot stays unused. It is kept for a lead-dispositioned operational fault at pin `1b958d692`, with the same kit and gates.
   - Nothing from the second attempt is reused.

   **Its files stay untouched where they are:**
   - `/Users/edr/campaign-out/n1-edge-v1-a2` with everything in it;
   - the clone `/Users/edr/code/jw-wt/n1-edge-e8858b3f`;
   - the launcher job directory under the fence root.

   They are never offloaded, moved or edited. The first attempt's files stay as A2 ruling 4 says.
3. **The pin and `analysis_commit`.** The N1 pin moves to `1b958d692a1de3f6c68f6ad1b227599ba3c6767b`, the merge of PR #1044. `analysis_commit` moves to the same commit, because `48ad76d32` no longer serves:
   - `_analyse_committed` requires `git diff --quiet <analysis_commit> -- joulewise scripts/paper/partial_record_enclosure.py` in the checkout that runs the close (`joulewise/n1_edge_analysis.py:2283`);
   - PR #1044 changes `joulewise/adapters/n1_timing.py`.

   The real `_analyse_committed` at the pin, run in a scratch clone of the pin, accepted this freeze. It ran on a synthetic freeze commit holding this freeze file and a synthetic close commit, against a collection root with the five kits and the four configs. It passed every identity check, `check_registered_pins`, the `joulewise/` and enclosure diff and `_close_selection`, and it selected `cq-n1-edge-s1-a1` for S1. Only the row reader and the estimator were stubbed, because no S1 rows exist. The same run with `analysis_commit` left at `48ad76d32` refused with `commitment_git_refused`.
4. **Where the amended spans write.** The amended spans use a new collection root, `/Users/edr/campaign-out/n1-edge-v1-a3`, and a new clone, `/Users/edr/code/jw-wt/n1-edge-1b958d69`. Attempt names stay the queue's plan ids, for A2's reasons:
   - the queue authorizes attempt 1 only;
   - the close reader takes only S1 to S4;
   - every guard acts per root.

   The three S0 attempts are named by root and pin:

   | Attempt | Pin | Kit | Outcome |
   | --- | --- | --- | --- |
   | `n1-edge-v1/cq-n1-edge-smoke-a1` | `48ad76d32` | `b48fa81e…` | NO-GO at the soak |
   | `n1-edge-v1-a2/cq-n1-edge-smoke-a1` | `e8858b3fd` | `8bca3fb8…` | NO-GO on the timing bars |
   | `n1-edge-v1-a3/cq-n1-edge-smoke-a1` | `1b958d692` | `f58e87d2…` | |

**What changed in the code (PR #1044).** From pin `e8858b3fd` to pin `1b958d692`, the N1 kit's 489-path frozen map changes in one file only, `joulewise/adapters/n1_timing.py` (`77575ea6…` to `9cdc6e8d…`). These are byte-identical between the two pins:
- the registration file;
- the inputs manifest (`07cef064…`);
- the four N1 configs.

PR #1044 changes no other frozen file. Its tests (`tests/test_n1_edge_harness.py`) are not in the frozen map.

**Pins.** The five kits, the queue and the index were regenerated at `1b958d692` with the registered seed `n1-edge-v1/2026-12-04` and A2's date plan:
- S0 2026-12-05, S1 2026-12-06, S2 2026-12-06, S3 2026-12-07 and S4 2026-12-07 (not-before dates);
- queue expiry `2026-12-10T11:00:00-08:00`.

Two generations gave identical bytes. The five seed-derived schedules are unchanged.
- Kit index `ec378307de240c3ebdb250980a5a63f4e260dd92ee68f526db78c21a82212415`; queue `5951ceb9da8997f4e20c5892ba8c763745d5db421a2bc6907c718462ac8d439a`.
- S0 `f58e87d264f37363d341132e7f8404e4cc2644ff4d35171e6d8757101943db9b`
- S1 `090ed2a72abecffe1385edade1a0faadc8320426c26dcac2897503eb9cea4445`
- S2 `f2d905d94b686510dce134b8b8f63a97bec73b2bb6c4087759aee47b5fcbb4a8`
- S3 `60ea1cca1c0461187fdaf64173bd857691b0b7227dc995eab708e0a6a32a2b67`
- S4 `e022bd59cce7fe734da15ed129de2ca9285957e8357240ac1f4d39767b5a5717`

The freeze record `docs/registrations/n1_edge_v1.freeze.json` is re-recorded in the same commit as this amendment. It holds:
- `analysis_commit` and `n1_pin` both `1b958d692`;
- these kits and the same four configs;
- `part1_os_build` `25G83`.

Its file sha256 is `9141d8e6b0b59e2d9289f1084c85cee0447ed178c36ec44a012439454903b544`. Every kit and freeze at `e8858b3fd` is void for counted spans, as those at `48ad76d32` are under A2.

**Conditions for re-issuing S0.** S0 runs again as a fresh smoke under this amendment once all of these hold:
1. **The pin.** The pin contains PR #1044.
2. **The regenerated inputs.** The freeze, the five kits and the queue are regenerated at the pin, with `analysis_commit` at the pin (above).
3. **The timer check on the MBP.** Before each census, the S0 item's Preflight runs `critical_timer_check()` from the pin with the pinned `PY` on the MBP. It stops unless the check prints exactly one JSON line with `"ok": true`, `"waits": 1` and `"refused_timer": "OSError errno 22"`.
   - The check makes one real 0.65 s wait on the legs' timer. That wait must take one timer wait and end 0-5 ms late.
   - It also requires a malformed timer to be refused at registration.
   - The MBP's macOS 26.6.2 (25G83) and Python 3.13.1 were checked against the CPython `v3.13.1` and xnu `xnu-12377.121.6` sources, not by a run. This check is the run.
4. **The real-clock drive.** Before the item is posted, two drives run on a Mac, with the real joulewise clock and real sleeps in every leg. Each runs an item's own Setup, Kits, Preflight, Arm and Check blocks whole:
   - the S0 item at the pin gives `S0_GO`;
   - item 764 at `e8858b3fd` gives `S0_NO_GO`.

   The permitted stand-ins are A2 condition 3's:
   - hardware, the meter, the weights and MLX, with the GPU's time as exact timer waits;
   - the launchd bootstrap and bootout;
   - the host's process observation (the agent census and the Arm block's `ps`);
   - the host's display, screensaver and power-adapter observation in each leg (canned probe outputs, read by the real parsers);
   - the volume census;
   - Spotlight's STOP/CONT.

   The soak keeps its simulated hardware clock. The results are recorded in this PR's run report.
5. **The environment preflight.** A2 condition 4 stands: S0's GO requires the receipt's `environment_preflight` step to have rc 0, to have been admitted, and to come before `soak`.

Neither the registration file (`docs/registrations/n1_edge_v1.md`) nor the frozen analysis is edited. This file is the dated record that §12 asks for.
