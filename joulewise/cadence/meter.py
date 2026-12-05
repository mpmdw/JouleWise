"""Pin-A KM003C readiness seam for cadence spans.

The liveness implementation comes from 2d347f721's B5 driver. Main retains
the common supervisor and monitor base, so cadence supplies the meter seam.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Callable

from joulewise.b5.driver import (
    MONITOR_LIVENESS_CHECK_S,
    MONITOR_OUTAGE_S,
    MONITOR_READY_POLL_S,
    MONITOR_READY_TIMEOUT_S,
    MonitorLiveness,
    MonitorSupervisor,
    _error_text,
)


class MeterLiveness(MonitorLiveness):
    """DC-in sample liveness using the monitor's 600 s bound and 10 s cadence.

    Incrementally read every create-once stream, including restarts. Only a
    nonempty, correctly sized sample batch under a streaming header counts;
    USB errors, empty polls, partial/malformed lines and unreadable streams
    never refresh liveness. A streaming header is required; fresh paired
    RAW/monotonic clocks date the last complete batch, including after sleep,
    so reading a backlog cannot turn old samples into current evidence.
    """

    def __init__(self, directory: Path, *, clock: Callable[[], float] = time.monotonic,
                 raw_clock: Callable[[], int] | None = None) -> None:
        super().__init__(directory, clock=clock)
        self.raw_clock = raw_clock or (lambda: time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW))
        self.offsets, self.partial, self.anchors = {}, {}, {}
        self.last_good = {"meter": clock()}
        self.last_sample = None
        self.outage: dict[str, Any] | None = None

    def check(self) -> dict[str, Any] | None:
        now = self.clock()
        if now < self.next_check:
            return None
        self.next_check = now + MONITOR_LIVENESS_CHECK_S
        try:
            for path in sorted(self.directory.glob("stream-*.jsonl")):
                try:
                    self._read_stream(path, now)
                except Exception as error:  # noqa: BLE001 - unreadable is not sampling
                    if len(self.errors) < 20:
                        self.errors.append(f"{path.name}: {_error_text(error)}")
        except Exception as error:  # noqa: BLE001 - directory loss also counts as silence
            if len(self.errors) < 20:
                self.errors.append(_error_text(error))
        self.outage = self.outage or self.silent(now)
        return self.outage

    def _read_stream(self, path: Path, now: float) -> None:
        name, size = path.name, path.stat().st_size
        offset = self.offsets.get(name, 0)
        if size < offset:
            offset = 0
            self.partial.pop(name, None)
            self.anchors.pop(name, None)
        if size == offset:
            return
        with path.open("rb") as handle:
            handle.seek(offset)
            data = handle.read(size - offset)
        self.offsets[name] = offset + len(data)
        lines = (self.partial.get(name, b"") + data).split(b"\n")
        self.partial[name] = lines.pop()
        # Locate headers and the final complete non-empty batch without decoding
        # every sample payload. An invalid last non-empty batch is not
        # replaced by an earlier (potentially stale) one.
        last_batch = None
        for raw in lines:
            kind = re.search(rb'"k"\s*:\s*"([hbet])"', raw)
            if kind is None:
                continue
            if kind[1] == b'b':
                # Empty polls carry no samples; the preceding batch's own rx
                # still determines freshness. Malformed batches remain fail-closed.
                count = re.search(rb'"n"\s*:\s*(0)(?=\s*[,}])', raw)
                if count is None:
                    last_batch = raw
                continue
            if kind[1] != b'h':
                continue
            try:
                row = json.loads(raw)
                if not isinstance(row, dict):
                    continue
                if row.get("k") == "h":
                    last_batch = None
                    self.anchors.pop(name, None)
                    if (row.get("status") == "streaming"
                            and all(type(row.get(k)) is int for k in ("start_raw_ns", "start_mono_ns"))):
                        self.anchors[name] = row["start_raw_ns"] - row["start_mono_ns"]
            except (ValueError, TypeError):
                continue
        if last_batch is not None and name in self.anchors:
            try:
                row = json.loads(last_batch)
                if row.get("k") == "b":
                    n, payload, rx = row.get("n"), row.get("p"), row.get("rx")
                    if (type(n) is int and n > 0 and isinstance(payload, str) and len(payload) == 40 * n
                            and len(bytes.fromhex(payload)) == 20 * n and type(rx) is int):
                        # RAW advances through sleep on macOS; monotonic may
                        # pause. Re-project using the current paired clocks.
                        raw_now = self.raw_clock()
                        if rx > raw_now:
                            return
                        seen = now - (raw_now - rx) / 1e9
                        self.last_sample = max(seen, self.last_sample if self.last_sample is not None else seen)
                        if self.last_good["meter"] < seen <= now:
                            gap = seen - self.last_good["meter"]
                            if gap >= MONITOR_OUTAGE_S and self.outage is None:
                                self.outage = {"silent_s": {"meter": round(gap, 1)},
                                               "outage_s": MONITOR_OUTAGE_S, "recovered": True}
                            self.last_good["meter"] = seen
            except (ValueError, TypeError):
                pass


def await_meter_ready(meter: "MonitorSupervisor", liveness: MeterLiveness) -> dict[str, Any]:
    """Require an actual fresh batch within the existing readiness timeout."""
    deadline = time.monotonic() + MONITOR_READY_TIMEOUT_S
    while True:
        meter.poll()
        liveness.next_check = 0
        liveness.check()
        now = time.monotonic()
        if (liveness.last_sample is not None and now - liveness.last_sample < MONITOR_READY_TIMEOUT_S
                and meter.process is not None and meter.process.poll() is None):
            return {"ready": True, "last_sample_monotonic_s": liveness.last_sample}
        if now >= deadline:
            return {"ready": False, "errors": liveness.errors}
        time.sleep(MONITOR_READY_POLL_S)
