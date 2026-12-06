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
PHASES = (0.0, 0.25, 0.5, 0.75)
QUIET_WAIT_S = 0.65
QUIET_RECORD_MIN = 3
# sleep_until's last sleep is at most this long, which bounds its overshoot by that sleep's leeway.
HALVING_FLOOR_S = 0.001
# <sys/event.h> on macOS: EVFILT_TIMER data in nanoseconds, and a timer the kernel does not coalesce.
_NOTE_NSECONDS = 0x00000004
_NOTE_CRITICAL = 0x00000020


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


def _critical_sleep(seconds: float) -> None:
    """Block on a one-shot macOS kqueue timer marked NOTE_CRITICAL.

    The kernel fires such a timer without coalescing leeway. An ordinary sleep wakes late by its
    leeway, which grows with the thread's QoS tier. That is about 10 ms on the S0 leg's 0.65-1 s
    waits (RUN_STATE 766), and up to 150 ms under a utility QoS clamp on the Air.
    """
    queue = select.kqueue()
    try:
        timer = select.kevent(0, select.KQ_FILTER_TIMER, select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                              _NOTE_NSECONDS | _NOTE_CRITICAL, max(1, math.ceil(seconds * 1e9)))
        queue.control([timer], 1, None)
    finally:
        queue.close()


def sleep_until(clock: Clock, deadline: float) -> None:
    """Block, without spinning, until the clock's monotonic reading reaches ``deadline``.

    Each sleep asks for half the remaining time until at most ``HALVING_FLOOR_S`` remains, then
    for the rest. A halving sleep that wakes late by less than its own request cannot pass the
    deadline. Only the last sleep can, by that sleep's leeway on a request of at most 1 ms. Every
    request is longer than zero, and the loop rechecks the clock after each sleep, so it never
    returns early. On macOS the real ``SystemClock`` sleeps on an uncoalesced timer
    (``_critical_sleep``). Any other clock uses its own ``sleep``.
    """
    sleep = _critical_sleep if type(clock) is SystemClock and sys.platform == "darwin" else clock.sleep
    while (remaining := deadline - clock.stamp().monotonic_after_s) > 0:
        sleep(remaining / 2 if remaining > HALVING_FLOOR_S else remaining)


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
            if self.gap_ms:
                deadline = completed.monotonic_after_s + self.gap_ms / 1000
                sleep_until(self.clock, deadline)
            self.emit(witness("gap_end", self.clock.stamp(), gap_ms=self.gap_ms))
        elif self.calls == 1:
            # The second graph is built here. Pinned generate_step enqueues it
            # after this callback returns. This is a host pre-submission bound.
            self.emit(witness("decode_submit", self.clock.stamp(), decode_submissions_before_fence=self.submissions()))
        self.calls += 1
        return token
