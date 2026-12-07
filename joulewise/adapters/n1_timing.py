"""Timing witnesses for the opt-in N1 single-request MLX workload."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
import math
import random
import select
import sys
from typing import Any

from joulewise.clock import Clock, ClockStamp, SystemClock
from joulewise.interfaces import RuntimeEvent


ARMS = {"native": 0, "sync0": 0, "sync1000": 1000}
GAP_PREP_LEAD_MS = 20
PHASES = (0.0, 0.25, 0.5, 0.75)
QUIET_WAIT_S = 0.65
QUIET_RECORD_MIN = 3
# xnu <sys/event.h>: EVFILT_TIMER data in nanoseconds, and a timer that requests minimal coalescing.
_NOTE_NSECONDS = 0x00000004
_NOTE_CRITICAL = 0x00000020
# One wait normally reaches the deadline. A wait that ends early is repeated for the remainder; more
# than this many waits in one sleep_until is a timer fault, raised rather than retried.
MAX_TIMER_WAITS = 4


@dataclass(frozen=True)
class PhaseReference:
    epoch_s: float
    period_s: float
    method: str
    lower_epoch_s: float | None
    upper_epoch_s: float | None


@dataclass(frozen=True)
class EdgeOptions:
    arm: str
    phase: float
    seed: int = 0


def witness(name: str, stamp: ClockStamp, **metadata: Any) -> RuntimeEvent:
    return RuntimeEvent(stamp.epoch_s, "n1_timing", name, name, asdict(stamp) | metadata)


class TimerError(RuntimeError):
    """The kernel refused or mis-delivered the wait timer. Raised, never retried (fail closed)."""


def _timer_events(events: list[Any]) -> list[Any]:
    for event in events:
        if event.flags & select.KQ_EV_ERROR:
            raise TimerError(f"kqueue timer error, errno {event.data}")
    return events


def _critical_wait(queue: Any, seconds: float) -> None:
    """Arm one one-shot NOTE_CRITICAL timer for ``seconds`` on ``queue``, then block once until it fires.

    An ordinary sleep wakes late by its coalescing leeway, which grows with the thread's QoS tier:
    about 10 ms on the S0 leg's 0.65-1 s waits (RUN_STATE 766), and up to 150 ms under a utility QoS
    clamp. NOTE_CRITICAL requests minimal coalescing for this timer.

    Registration and waiting are separate calls. The registration asks for zero output events, so
    the kernel reports a refused timer as that call's error (an OSError, raised here) or as an
    EV_ERROR event (raised as TimerError). The wait passes no changes, so when a signal interrupts
    it, CPython's retry (PEP 475) waits again on the timer already armed and never re-arms it.
    """
    timer = select.kevent(0, select.KQ_FILTER_TIMER, select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                          _NOTE_NSECONDS | _NOTE_CRITICAL, max(1, math.ceil(seconds * 1e9)))
    _timer_events(queue.control([timer], 0, 0))
    fired = _timer_events(queue.control(None, 1, None))
    if len(fired) != 1 or fired[0].ident != 0 or fired[0].filter != select.KQ_FILTER_TIMER:
        raise TimerError(f"kqueue wait returned {fired!r}, not its one-shot timer")


def _uses_critical_timer(clock: Clock) -> bool:
    return type(clock) is SystemClock and sys.platform == "darwin"


def _timer_wait_until(clock: Clock, deadline: float) -> int:
    """Wait on one private kqueue until the monotonic ``deadline``; return the number of waits."""
    queue = select.kqueue()
    try:
        waits = 0
        while (remaining := deadline - clock.stamp().monotonic_after_s) > 0:
            if waits == MAX_TIMER_WAITS:
                raise TimerError(f"{waits} timer waits ended before the deadline")
            _critical_wait(queue, remaining)
            waits += 1
        return waits
    finally:
        queue.close()


def sleep_until(clock: Clock, deadline: float) -> None:
    """Block, without spinning, until the clock's monotonic reading reaches ``deadline``.

    On macOS the real ``SystemClock`` arms one critical kqueue timer for the whole remaining time
    and blocks once until it fires, so the thread wakes once per wait. The monotonic clock is then
    rechecked. A wait that ended early waits again for the remainder on the same queue, at most
    ``MAX_TIMER_WAITS`` waits in all. A timer the kernel refuses raises at once. Any other clock
    sleeps the whole remainder with its own ``sleep`` and rechecks. Neither path returns early.
    """
    if _uses_critical_timer(clock):
        _timer_wait_until(clock, deadline)
        return
    while (remaining := deadline - clock.stamp().monotonic_after_s) > 0:
        clock.sleep(remaining)


def critical_timer_check(seconds: float = QUIET_WAIT_S) -> dict[str, Any]:
    """Check this interpreter and kernel before the first N1 wait (for the S0 item's Preflight).

    It requires the kqueue timer API on macOS, and one real wait of ``seconds`` on the real
    ``SystemClock`` that takes exactly one timer wait and ends 0-5 ms late (the phase_wait bar). It
    also requires that a timer the kernel must refuse (two time units at once) raises at
    registration. Any failure raises ``TimerError`` or ``OSError``.
    """
    clock = SystemClock()
    if not _uses_critical_timer(clock):
        raise TimerError(f"the critical timer applies only on macOS, not {sys.platform}")
    missing = [name for name in ("kqueue", "kevent", "KQ_FILTER_TIMER", "KQ_EV_ADD", "KQ_EV_ONESHOT",
                                 "KQ_EV_ERROR") if not hasattr(select, name)]
    if missing:
        raise TimerError(f"select lacks {missing}")
    deadline = clock.stamp().monotonic_after_s + seconds
    waits = _timer_wait_until(clock, deadline)
    late_ms = (clock.stamp().monotonic_after_s - deadline) * 1000
    if waits != 1 or not 0 <= late_ms <= 5:
        raise TimerError(f"{waits} timer waits, {late_ms:.3f} ms late")
    queue = select.kqueue()
    try:
        bad = select.kevent(0, select.KQ_FILTER_TIMER, select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                            0x00000001 | _NOTE_NSECONDS | _NOTE_CRITICAL, 1_000_000)
        try:
            accepted = _timer_events(queue.control([bad], 0, 0))
        except OSError as error:
            refused = f"OSError errno {error.errno}"
        except TimerError as error:
            refused = str(error)
        else:
            raise TimerError(f"the kernel accepted a timer with two time units: {accepted!r}")
    finally:
        queue.close()
    return {"python": sys.version.split()[0], "platform": sys.platform, "waits": waits,
            "late_ms": round(late_ms, 3), "refused_timer": refused, "ok": True}


def start_phase(
    clock: Clock, options: EdgeOptions, reference: PhaseReference
) -> RuntimeEvent:
    """Sleep to the requested fraction on the projected sampler grid."""
    now = clock.stamp()
    period = reference.period_s
    # Include the fixed quiet interval and select the first grid target after it.
    earliest = now.epoch_s + QUIET_WAIT_S
    fraction = (random.Random(options.seed).random()
                if reference.method == "first_observed_record" else options.phase)
    origin = reference.epoch_s + fraction * period
    target = origin + math.ceil((earliest - origin) / period) * period
    # Convert once from epoch to monotonic so wall clock movement cannot extend
    # the requested sleep. The actual event carries a fresh paired stamp.
    deadline = now.monotonic_after_s + (target - now.epoch_s)
    sleep_until(clock, deadline)
    actual = clock.stamp()
    realized = ((actual.epoch_s - reference.epoch_s) / period) % 1.0
    return witness(
        "prefill_start", actual, arm=options.arm, commanded_fraction=options.phase,
        quiet_start_s=now.epoch_s,
        projected_grid_fraction=realized, reference=asdict(reference), target_epoch_s=target,
        wait_overshoot_ms=(actual.monotonic_after_s - deadline) * 1000,
    )


def whole_quiet_records(supports, quiet_start_s: float, prefill_start_s: float) -> int:
    """Count whole native supports once, even when the trace repeats them by rail."""
    return len({(start, end) for start, end in supports if quiet_start_s <= start < end <= prefill_start_s})


class SynchronizedSampler:
    """Fence the first lazy sample before mlx-lm 0.31.3 can enqueue decode.

    Pinned generate_step first calls sampler for the final prompt forward, then
    async_eval for that token, then constructs and submits decode lookahead.
    Using its sampler seam preserves the stock cache, loop and detokenizer.
    This depends on the selected Qwen3 forward and pinned sampler being lazy.
    """

    def __init__(
        self, sampler: Any, mx: Any, stream: Any, clock: Clock,
        gap_ms: int, emit: Callable[[RuntimeEvent], None], submissions: Callable[[], int],
    ) -> None:
        self.sampler = sampler
        self.mx = mx
        self.stream = stream
        self.clock = clock
        self.gap_ms = gap_ms
        self.emit = emit
        self.submissions = submissions
        self.calls = 0

    def __call__(self, logprobs: Any) -> Any:
        token = self.sampler(logprobs) if self.sampler is not None else self.mx.argmax(logprobs, axis=-1)
        if self.calls == 0:
            self.emit(witness("prefill_submit", self.clock.stamp()))
            self.mx.eval(token, logprobs)
            self.emit(witness("prefill_fence_enter", self.clock.stamp()))
            self.mx.synchronize(self.stream)
            completed = self.clock.stamp()
            self.emit(witness("prefill_complete", completed, method="synchronize_return"))
            self.gap_deadline = completed.monotonic_after_s + self.gap_ms / 1000
            if self.gap_ms:
                sleep_until(self.clock, self.gap_deadline - GAP_PREP_LEAD_MS / 1000)
            self.emit(witness("gap_idle_end", self.clock.stamp(), gap_ms=self.gap_ms,
                              prep_lead_ms=GAP_PREP_LEAD_MS))
        elif self.calls == 1:
            # The second graph is built here. Pinned generate_step enqueues it
            # after this callback returns. This is a host pre-submission bound.
            if self.gap_ms:
                ready = self.clock.stamp()
                self.emit(witness("decode_ready", ready,
                                  remaining_ms=(self.gap_deadline - ready.monotonic_after_s) * 1000))
                sleep_until(self.clock, self.gap_deadline)
            self.emit(witness("decode_submit", self.clock.stamp(), decode_submissions_before_fence=self.submissions()))
        self.calls += 1
        return token
