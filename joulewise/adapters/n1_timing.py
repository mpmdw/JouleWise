"""Timing witnesses for the opt-in N1 single-request MLX workload."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import os
import random
from typing import Any

from joulewise.clock import Clock, ClockStamp
from joulewise.interfaces import RuntimeEvent


ARMS = {"native": 0, "sync0": 0, "sync1000": 1000}
PHASES = (0.0, 0.25, 0.5, 0.75)
ARM_ENV = "JOULEWISE_N1_ARM"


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

    @classmethod
    def from_environment(cls) -> EdgeOptions:
        arm = os.environ[ARM_ENV]
        phase = float(os.environ["JOULEWISE_N1_START_PHASE"])
        if arm not in ARMS or phase not in PHASES:
            raise ValueError("invalid N1 arm or commanded start phase")
        return cls(arm, phase, int(os.environ.get("JOULEWISE_N1_SEED", "0")))


def witness(name: str, stamp: ClockStamp, **metadata: Any) -> RuntimeEvent:
    return RuntimeEvent(stamp.epoch_s, "n1_timing", name, name, asdict(stamp) | metadata)


def start_phase(
    clock: Clock, options: EdgeOptions, reference: PhaseReference
) -> RuntimeEvent:
    """Sleep to the requested fraction on the projected sampler grid."""
    now = clock.stamp()
    period = reference.period_s
    # Include the fixed quiet interval and select the first grid target after it.
    earliest = now.epoch_s + 0.4
    fraction = (random.Random(options.seed).random()
                if reference.method == "first_observed_record" else options.phase)
    origin = reference.epoch_s + fraction * period
    target = origin + math.ceil((earliest - origin) / period) * period
    # Convert once from epoch to monotonic so wall clock movement cannot extend
    # the requested sleep. The actual event carries a fresh paired stamp.
    deadline = now.monotonic_after_s + (target - now.epoch_s)
    clock.sleep(max(0.0, deadline - clock.stamp().monotonic_after_s))
    actual = clock.stamp()
    realized = ((actual.epoch_s - reference.epoch_s) / period) % 1.0
    return witness(
        "prefill_start", actual, arm=options.arm, commanded_fraction=options.phase,
        quiet_start_s=now.epoch_s,
        projected_realized_fraction=realized, reference=asdict(reference), target_epoch_s=target,
    )


class SynchronizedSampler:
    """Fence the first lazy sample before mlx-lm 0.31.3 can enqueue decode.

    Pinned generate_step first calls sampler for the final prompt forward, then
    async_eval for that token, then constructs and submits decode lookahead.
    Using its sampler seam preserves the stock cache, loop and detokenizer.
    This depends on the selected Qwen3 forward and pinned sampler being lazy.
    """

    def __init__(
        self, sampler: Any, mx: Any, stream: Any, clock: Clock,
        gap_ms: int, events: list[RuntimeEvent],
    ) -> None:
        self.sampler = sampler
        self.mx = mx
        self.stream = stream
        self.clock = clock
        self.gap_ms = gap_ms
        self.events = events
        self.calls = 0

    def __call__(self, logprobs: Any) -> Any:
        token = self.sampler(logprobs) if self.sampler is not None else self.mx.argmax(logprobs, axis=-1)
        if self.calls == 0:
            self.events.append(witness("prefill_submit", self.clock.stamp()))
            self.mx.eval(token, logprobs)
            self.events.append(witness("prefill_fence_enter", self.clock.stamp()))
            self.mx.synchronize(self.stream)
            completed = self.clock.stamp()
            self.events.append(witness("prefill_complete", completed, method="synchronize_return"))
            if self.gap_ms:
                deadline = completed.monotonic_after_s + self.gap_ms / 1000
                self.clock.sleep(max(0.0, deadline - self.clock.stamp().monotonic_after_s))
            self.events.append(witness("gap_end", self.clock.stamp(), gap_ms=self.gap_ms))
        elif self.calls == 1:
            # The second graph is built here. Pinned generate_step enqueues it
            # after this callback returns. This is a host pre-submission bound.
            self.events.append(witness("decode_submit", self.clock.stamp(), decode_submissions_before_fence=0))
        self.calls += 1
        return token
