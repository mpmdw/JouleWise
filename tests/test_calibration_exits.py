"""Cross-layer D-117 refusal inventory and public-exit witnesses."""

from __future__ import annotations

import ast
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, replace
from datetime import datetime
import errno
import fcntl
import functools
import hashlib
import io
from itertools import islice
import json
import multiprocessing
from multiprocessing.reduction import ForkingPickler
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from types import MappingProxyType
import unittest
from unittest import mock

from joulewise.uncertainty_evidence import ACTIVE_CAPTURE_ANCHOR_METHOD
from joulewise.calibration_exits import (

    REFUSAL_BY_CODE,
    REFUSAL_INVENTORY,
    RefusalCode,
    TerminalResult,
    WitnessClass,
)
import joulewise.calibration_ledger as ledger_module
from scripts import validate_powermetrics_fiducial as validation_script
from joulewise.calibration_ledger import (
    GENESIS_DIGEST,
    GOVERNED_ARTIFACTS,
    LEDGER_SCHEMA,
    CalibrationLedgerError,
    append_bracket_session_receipt,
    canonical_json_bytes,
)
from tests.owned_process_runner import (
    AuthenticatedProgress,
    OwnedProcessResult,
    OwnedPublicProcessRunner,
    PublicExecutionEvidence,
    assert_no_owned_fake_sampler_survivors,
    assert_no_owned_process_group_survivors,
    assert_no_owned_writer_survivors,
    next_execution_order,
    owned_process_group_survivors,
    owned_thread_survivors,
)
from tests.receipt_corpus import ReceiptCorpus

# Liveness-guard nominal for the shared sampler-ack driver: raised 1.0 -> 4.0
# after four hosted-runner starvation firings (runs 32578576711, 32601988870,
# 32607418551, and the e6a6520 merge-head run), then 4.0 -> 30.0 after the
# run 32683484684 red-partition: 28 of 47 recent CI failures were this deadline
# missed under hosted-runner scheduling latency, across four tests in both
# exclusive modules. 4.0 was sized from a ~2.9x hosted/bench ratio, but that
# run measured the module 4.4x slower than bench, and one case failed and then
# passed 6.5 minutes later WITHIN a single run -- so the starvation tail is far
# longer than any small multiple of the bench time.
#
# This is a LIVENESS BACKSTOP, not a semantic bound: nothing about the protocol
# under test says an acknowledgement must arrive within N seconds. It exists
# only so a wedged child fails loudly instead of hanging. Runaway is already
# bounded elsewhere -- owned_process_runner caps at 600s absolute and 120-480s
# progress-idle -- so 30.0 cannot turn a true hang into an infinite wait; it
# only stops charging scheduling latency to the test. Healthy children
# acknowledge immediately, so this adds no wall time on the good path.
_SAMPLER_ACK_TIMEOUT_S = 30.0



REPO_ROOT = Path(__file__).resolve().parents[1]
RECOVERY_SCRIPT = REPO_ROOT / "scripts" / "recover_calibration_ledger.py"
FIXTURE_ROOT = REPO_ROOT / "tests" / "calibration_exits_fixtures"
GIT_MAINTENANCE_CONTROLS = (
    ("maintenance.auto", "false"),
    ("gc.auto", "0"),
    ("maintenance.autoDetach", "false"),
    ("gc.autoDetach", "false"),
)
_PACK_OBJECTS_ARGV = ("pack-objects", "--quiet", ".git/objects/pack/loose")
_PACK_TERMINAL_EVENTS = frozenset({"atexit", "exit", "signal"})
_RACE_EXERCISED = "RACE_EXERCISED"
_NO_RACE_PRE_WRITE = "NO_RACE_PRE_WRITE"
_TRACE_INCOMPLETE = "TRACE_INCOMPLETE"
_NO_PACK_CHILD = "NO_PACK_CHILD"
_LOGICAL_WRITER_TEST_ORIGIN_S = 1_784_490_850.05
_CLEANUP_RACE_ERRNOS = frozenset({errno.ENOTEMPTY, errno.ENOENT})


@dataclass(frozen=True)
class PackTraceEvidence:
    """Complete same-domain Trace2 topology for detached loose-object packing."""

    events: tuple[dict[str, object], ...]
    detached_start: dict[str, object] | None
    maintenance_sid: str | None
    maintenance_terminal_event: dict[str, object] | None
    child_sid: str | None
    terminal_event: dict[str, object] | None
    pack_child_absent: bool
    complete: bool


def _read_complete_trace_events(
    path: Path,
) -> tuple[tuple[dict[str, object], ...], bool]:
    """Read newline-terminated Trace2 records, retaining a partial tail.

    The file is reread on each poll, so bytes after the last newline remain
    available for the next attempt instead of being parsed or discarded.
    """

    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return (), False
    final_record_incomplete = bool(raw) and not raw.endswith(b"\n")
    complete_lines = raw.split(b"\n")
    if final_record_incomplete:
        complete_lines.pop()
    elif complete_lines and complete_lines[-1] == b"":
        complete_lines.pop()
    events: list[dict[str, object]] = []
    for line in complete_lines:
        if not line:
            continue
        event = json.loads(line)
        if not isinstance(event, dict):
            raise ValueError("Trace2 record is not a JSON object")
        events.append(event)
    return tuple(events), final_record_incomplete


def _is_pack_objects_start(event: dict[str, object]) -> bool:
    argv = event.get("argv")
    return (
        event.get("event") == "start"
        and isinstance(argv, list)
        and len(argv) == len(_PACK_OBJECTS_ARGV) + 1
        and isinstance(argv[0], str)
        and Path(argv[0]).name == "git"
        and tuple(argv[1:]) == _PACK_OBJECTS_ARGV
    )


def _is_detached_maintenance_start(event: dict[str, object]) -> bool:
    argv = event.get("argv")
    return (
        event.get("event") == "child_start"
        and isinstance(argv, list)
        and len(argv) >= 3
        and Path(str(argv[0])).name == "git"
        and argv[1] == "maintenance"
        and "--detach" in argv
    )


def _is_maintenance_process_start(event: dict[str, object]) -> bool:
    argv = event.get("argv")
    return (
        event.get("event") == "start"
        and isinstance(event.get("sid"), str)
        and isinstance(argv, list)
        and len(argv) >= 2
        and Path(str(argv[0])).name == "git"
        and argv[1] == "maintenance"
        and "--detach" in argv
    )


def _pack_trace_evidence(
    events: tuple[dict[str, object], ...],
    *,
    final_record_incomplete: bool = False,
    timed_out: bool = False,
) -> PackTraceEvidence:
    detached_starts = tuple(
        event for event in events if _is_detached_maintenance_start(event)
    )
    detached_start = detached_starts[0] if len(detached_starts) == 1 else None
    child_sids = {
        event.get("sid")
        for event in events
        if _is_pack_objects_start(event) and isinstance(event.get("sid"), str)
    }
    child_sid = next(iter(child_sids)) if len(child_sids) == 1 else None
    maintenance_sids = {
        event.get("sid")
        for event in events
        if _is_maintenance_process_start(event)
        and child_sid is not None
        and child_sid.startswith(f"{event.get('sid')}/")
    }
    maintenance_sid = next(iter(maintenance_sids)) if len(maintenance_sids) == 1 else None
    maintenance_terminal_events = tuple(
        event
        for event in events
        if maintenance_sid is not None
        and event.get("sid") == maintenance_sid
        and event.get("event") in _PACK_TERMINAL_EVENTS
    )
    maintenance_terminal_event = (
        maintenance_terminal_events[-1] if maintenance_terminal_events else None
    )
    terminal_events = tuple(
        event
        for event in events
        if child_sid is not None
        and event.get("sid") == child_sid
        and event.get("event") in _PACK_TERMINAL_EVENTS
    )
    terminal_event = terminal_events[-1] if terminal_events else None
    absent_path_maintenance_sids = {
        event.get("sid")
        for event in events
        if _is_maintenance_process_start(event)
        and isinstance(event.get("sid"), str)
    }
    absent_path_maintenance_sid = (
        next(iter(absent_path_maintenance_sids))
        if len(absent_path_maintenance_sids) == 1
        else None
    )
    absent_path_has_terminal = False
    loose_objects_enters = 0
    loose_objects_leaves = 0
    loose_objects_depth = 0
    loose_objects_leave_before_enter = False
    prune_packed_start_indices: list[int] = []
    successful_child_exit_indices: list[int] = []
    if absent_path_maintenance_sid is not None:
        for index, event in enumerate(events):
            if event.get("sid") != absent_path_maintenance_sid:
                continue
            if event.get("event") in _PACK_TERMINAL_EVENTS:
                absent_path_has_terminal = True
            if (
                event.get("category") == "maintenance"
                and event.get("label") == "loose-objects"
            ):
                if event.get("event") == "region_enter":
                    loose_objects_enters += 1
                    loose_objects_depth += 1
                elif event.get("event") == "region_leave":
                    loose_objects_leaves += 1
                    if loose_objects_depth == 0:
                        loose_objects_leave_before_enter = True
                    else:
                        loose_objects_depth -= 1
            argv = event.get("argv")
            if (
                event.get("event") == "child_start"
                and isinstance(argv, list)
                and len(argv) >= 2
                and Path(str(argv[0])).name == "git"
                and argv[1] == "prune-packed"
            ):
                prune_packed_start_indices.append(index)
            elif event.get("event") == "child_exit" and event.get("code") == 0:
                successful_child_exit_indices.append(index)
    pack_child_absent = (
        detached_start is not None
        and not any(_is_pack_objects_start(event) for event in events)
        and absent_path_maintenance_sid is not None
        and absent_path_has_terminal
        and loose_objects_enters > 0
        and loose_objects_leaves > 0
        and loose_objects_enters == loose_objects_leaves
        and not loose_objects_leave_before_enter
        and any(
            start_index < exit_index
            for start_index in prune_packed_start_indices
            for exit_index in successful_child_exit_indices
        )
        and not final_record_incomplete
    )
    return PackTraceEvidence(
        events=events,
        detached_start=detached_start,
        maintenance_sid=maintenance_sid,
        maintenance_terminal_event=maintenance_terminal_event,
        child_sid=child_sid,
        terminal_event=terminal_event,
        pack_child_absent=pack_child_absent,
        complete=(
            detached_start is not None
            and maintenance_sid is not None
            and maintenance_terminal_event is not None
            and child_sid is not None
            and terminal_event is not None
            and not final_record_incomplete
            and not timed_out
        ),
    )


def _wait_for_pack_terminal(
    path: Path,
    deadline_s: float = 10.0,
    stalled_s: float = 2.0,
) -> PackTraceEvidence:
    """Wait progress-aware for pack child and detached-parent terminals."""

    deadline = time.monotonic() + deadline_s
    stalled_deadline = min(deadline, time.monotonic() + stalled_s)
    observed_records = 0
    events: tuple[dict[str, object], ...] = ()
    final_record_incomplete = False
    while True:
        events, final_record_incomplete = _read_complete_trace_events(path)
        evidence = _pack_trace_evidence(
            events,
            final_record_incomplete=final_record_incomplete,
        )
        if evidence.complete:
            return evidence
        if len(events) > observed_records:
            observed_records = len(events)
            stalled_deadline = min(deadline, time.monotonic() + stalled_s)
        remaining_s = min(deadline, stalled_deadline) - time.monotonic()
        if remaining_s <= 0:
            return _pack_trace_evidence(
                events,
                final_record_incomplete=final_record_incomplete,
                timed_out=True,
            )
        time.sleep(min(0.01, remaining_s))


def _event_timestamp(event: dict[str, object]) -> float | None:
    value = event.get("time")
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _pack_child_killed_during_prepare(
    events: tuple[dict[str, object], ...],
    child_sid: str | None,
) -> bool:
    """Detect cleanup deleting loose objects beneath prepare-pack.

    Git's unreadable-object fatal exit from an unclosed prepare-pack region means
    rmtree won the race before the child could enter write-pack-file.
    """

    if child_sid is None:
        return False
    open_prepare_regions: list[int] = []
    unreadable_object_errors: list[int] = []
    terminal_code_128_events: list[int] = []
    for index, event in enumerate(events):
        if event.get("sid") != child_sid:
            continue
        if (
            event.get("category") == "pack-objects"
            and event.get("label") == "prepare-pack"
        ):
            if event.get("event") == "region_enter":
                open_prepare_regions.append(index)
            elif event.get("event") == "region_leave" and open_prepare_regions:
                open_prepare_regions.pop()
            continue
        if (
            event.get("event") == "error"
            and event.get("fmt") == "object %s cannot be read"
        ):
            unreadable_object_errors.append(index)
        elif (
            event.get("event") in {"atexit", "exit"}
            and event.get("code") == 128
        ):
            terminal_code_128_events.append(index)
    return any(
        prepare_index < error_index < terminal_index
        for prepare_index in open_prepare_regions
        for error_index in unreadable_object_errors
        for terminal_index in terminal_code_128_events
    )


def _pack_child_failed_repository_setup(
    events: tuple[dict[str, object], ...],
    child_sid: str | None,
) -> bool:
    """Detect cleanup removing the repository between sibling children.

    A sibling child resolved the repository, then the pack child could not
    resolve it, so rmtree landed between their repository-setup attempts.
    """

    if child_sid is None:
        return False
    repository_resolved_indices: list[int] = []
    setup_error_indices: list[int] = []
    terminal_code_128_indices: list[int] = []
    pack_region_seen = False
    for index, event in enumerate(events):
        if event.get("event") == "def_repo" and isinstance(
            event.get("worktree"), str
        ):
            repository_resolved_indices.append(index)
        if event.get("sid") != child_sid:
            continue
        if event.get("category") == "pack-objects" and event.get("event") in {
            "region_enter",
            "region_leave",
        }:
            pack_region_seen = True
        if (
            event.get("event") == "error"
            and event.get("fmt")
            == "not a git repository (or any of the parent directories): %s"
        ):
            setup_error_indices.append(index)
        elif (
            event.get("event") in {"atexit", "exit"}
            and event.get("code") == 128
        ):
            terminal_code_128_indices.append(index)
    if pack_region_seen:
        return False
    return any(
        resolved_index < error_index < terminal_index
        for resolved_index in repository_resolved_indices
        for error_index in setup_error_indices
        for terminal_index in terminal_code_128_indices
    )


def _classify_pack_cleanup(
    evidence: PackTraceEvidence,
    *,
    raw_cleanup_errno: int | None,
) -> str:
    """Validate one Trace2 causal topology, then branch on cleanup outcome."""

    if evidence.pack_child_absent:
        # A raised cleanup errno is direct race evidence and outranks the pack
        # topology, which is corroboration rather than the evidence itself.
        # Without it, an absent pack child would mask a real shape-A race.
        if raw_cleanup_errno is not None:
            return _RACE_EXERCISED
        return _NO_PACK_CHILD
    if (
        not evidence.complete
        or evidence.detached_start is None
        or evidence.maintenance_sid is None
        or evidence.maintenance_terminal_event is None
        or evidence.child_sid is None
    ):
        return _TRACE_INCOMPLETE
    if evidence.terminal_event is None:
        return _TRACE_INCOMPLETE
    maintenance_starts = tuple(
        event
        for event in evidence.events
        if event.get("sid") == evidence.maintenance_sid
        and _is_maintenance_process_start(event)
    )
    pack_starts = tuple(
        event
        for event in evidence.events
        if event.get("sid") == evidence.child_sid and _is_pack_objects_start(event)
    )
    if len(maintenance_starts) != 1 or len(pack_starts) != 1:
        return _TRACE_INCOMPLETE
    topology_events = (
        evidence.detached_start,
        maintenance_starts[0],
        pack_starts[0],
        evidence.terminal_event,
        evidence.maintenance_terminal_event,
    )
    topology_times = tuple(_event_timestamp(event) for event in topology_events)
    if any(timestamp is None for timestamp in topology_times):
        return _TRACE_INCOMPLETE
    ordered_times = tuple(timestamp for timestamp in topology_times if timestamp is not None)
    if tuple(sorted(ordered_times)) != ordered_times:
        return _TRACE_INCOMPLETE
    if raw_cleanup_errno is not None:
        return _RACE_EXERCISED
    terminal_time = _event_timestamp(evidence.terminal_event)
    if terminal_time is None:
        return _TRACE_INCOMPLETE

    open_regions: list[float] = []
    intervals: list[tuple[float, float]] = []
    for event in evidence.events:
        if (
            event.get("sid") != evidence.child_sid
            or event.get("category") != "pack-objects"
            or event.get("label") != "write-pack-file"
        ):
            continue
        event_name = event.get("event")
        if event_name not in {"region_enter", "region_leave"}:
            continue
        event_time = _event_timestamp(event)
        if event_time is None:
            return _TRACE_INCOMPLETE
        if event_name == "region_enter":
            open_regions.append(event_time)
        elif not open_regions:
            return _TRACE_INCOMPLETE
        else:
            started_s = open_regions.pop()
            if event_time < started_s:
                return _TRACE_INCOMPLETE
            intervals.append((started_s, event_time))
    write_interrupted_at_terminal = bool(open_regions)
    for started_s in open_regions:
        if terminal_time < started_s:
            return _TRACE_INCOMPLETE
        intervals.append((started_s, terminal_time))
    if not intervals:
        if (
            _pack_child_killed_during_prepare(
                evidence.events,
                evidence.child_sid,
            )
            or _pack_child_failed_repository_setup(
                evidence.events,
                evidence.child_sid,
            )
        ):
            return _RACE_EXERCISED
        return _TRACE_INCOMPLETE
    pack_started_s = ordered_times[2]
    pack_finished_s = ordered_times[3]
    if any(
        started_s < pack_started_s or finished_s > pack_finished_s
        for started_s, finished_s in intervals
    ):
        return _TRACE_INCOMPLETE
    if write_interrupted_at_terminal:
        return _RACE_EXERCISED
    return _NO_RACE_PRE_WRITE


def _synthetic_pack_topology(
    *,
    include_write_pack: bool = True,
    prepare_pack_kill: bool = False,
    repository_setup_kill: bool = False,
    no_pack_child: bool = False,
) -> tuple[dict[str, object], ...]:
    initiator_sid = "initiator"
    maintenance_sid = "initiator/maintenance"
    child_sid = "initiator/maintenance/pack-child"
    prune_child_sid = "initiator/maintenance/prune-child"
    if sum(
        (
            include_write_pack,
            prepare_pack_kill,
            repository_setup_kill,
            no_pack_child,
        )
    ) > 1:
        raise ValueError("synthetic topology terminal shapes are mutually exclusive")
    events = [
        {
            "event": "child_start",
            "sid": initiator_sid,
            "time": "2026-08-11T12:00:00.050000Z",
            "argv": ["git", "maintenance", "run", "--auto", "--detach"],
        },
        {
            "event": "start",
            "sid": maintenance_sid,
            "time": "2026-08-11T12:00:00.075000Z",
            "argv": ["/usr/bin/git", "maintenance", "run", "--auto", "--detach"],
        },
    ]
    if no_pack_child:
        events.extend(
            (
                {
                    "event": "region_enter",
                    "sid": maintenance_sid,
                    "time": "2026-08-11T12:00:00.090000Z",
                    "category": "maintenance",
                    "label": "loose-objects",
                },
                {
                    "event": "child_start",
                    "sid": maintenance_sid,
                    "time": "2026-08-11T12:00:00.100000Z",
                    "child_id": 0,
                    "argv": ["git", "prune-packed", "--quiet"],
                },
                {
                    "event": "def_repo",
                    "sid": prune_child_sid,
                    "time": "2026-08-11T12:00:00.120000Z",
                    "worktree": "/tmp/joulewise-exit-witness/repo",
                },
                {
                    "event": "exit",
                    "sid": prune_child_sid,
                    "time": "2026-08-11T12:00:00.130000Z",
                    "code": 0,
                },
                {
                    "event": "child_exit",
                    "sid": maintenance_sid,
                    "time": "2026-08-11T12:00:00.140000Z",
                    "child_id": 0,
                    "code": 0,
                },
                {
                    "event": "region_leave",
                    "sid": maintenance_sid,
                    "time": "2026-08-11T12:00:00.160000Z",
                    "category": "maintenance",
                    "label": "loose-objects",
                },
                {
                    "event": "exit",
                    "sid": maintenance_sid,
                    "time": "2026-08-11T12:00:00.210000Z",
                    "code": 0,
                },
            )
        )
        return tuple(events)
    if repository_setup_kill:
        events.append(
            {
                "event": "def_repo",
                "sid": prune_child_sid,
                "time": "2026-08-11T12:00:00.090000Z",
                "worktree": "/tmp/joulewise-exit-witness/repo",
            }
        )
    events.append(
        {
            "event": "start",
            "sid": child_sid,
            "time": "2026-08-11T12:00:00.100000Z",
            "argv": ["/usr/bin/git", *_PACK_OBJECTS_ARGV],
        }
    )
    if include_write_pack:
        events.extend(
            (
                {
                    "event": "region_enter",
                    "sid": child_sid,
                    "time": "2026-08-11T12:00:00.130000Z",
                    "category": "pack-objects",
                    "label": "write-pack-file",
                },
                {
                    "event": "region_leave",
                    "sid": child_sid,
                    "time": "2026-08-11T12:00:00.170000Z",
                    "category": "pack-objects",
                    "label": "write-pack-file",
                },
            )
        )
    elif prepare_pack_kill:
        events.extend(
            (
                {
                    "event": "region_enter",
                    "sid": child_sid,
                    "time": "2026-08-11T12:00:00.130000Z",
                    "category": "pack-objects",
                    "label": "prepare-pack",
                },
                {
                    "event": "error",
                    "sid": child_sid,
                    "time": "2026-08-11T12:00:00.170000Z",
                    "msg": "object 0123456789abcdef cannot be read",
                    "fmt": "object %s cannot be read",
                },
            )
        )
    elif repository_setup_kill:
        events.append(
            {
                "event": "error",
                "sid": child_sid,
                "time": "2026-08-11T12:00:00.170000Z",
                "msg": "not a git repository (or any of the parent directories): .git",
                "fmt": "not a git repository (or any of the parent directories): %s",
            }
        )
    child_exit_code = 128 if prepare_pack_kill or repository_setup_kill else 0
    maintenance_exit_code = 1 if prepare_pack_kill or repository_setup_kill else 0
    events.extend(
        (
            {
                "event": "exit",
                "sid": child_sid,
                "time": "2026-08-11T12:00:00.200000Z",
                "code": child_exit_code,
            },
            {
                "event": "exit",
                "sid": maintenance_sid,
                "time": "2026-08-11T12:00:00.210000Z",
                "code": maintenance_exit_code,
            },
        )
    )
    return tuple(events)


def _wait_for_semantic_readiness(
    predicate: Callable[[], object | None],
    *,
    process: subprocess.Popen | None,
    description: str,
    timeout_s: float = 2.0,
    teardown: Callable[[], None] | None = None,
) -> object:
    """Wait boundedly for parseable/exact readiness from one owned process."""

    deadline = time.monotonic() + timeout_s
    try:
        while True:
            ready = predicate()
            if ready is not None:
                return ready
            returncode = process.poll() if process is not None else None
            if process is not None and returncode is not None:
                raise AssertionError(
                    f"{description} process exited before readiness: "
                    f"returncode={returncode}"
                )
            remaining_s = deadline - time.monotonic()
            if remaining_s <= 0:
                raise AssertionError(f"timed out waiting for {description}")
            time.sleep(min(0.005, remaining_s))
    except BaseException:
        if teardown is not None:
            teardown()
        raise


def _wait_for_exact_stdout_line(
    process: subprocess.Popen[str],
    expected: str,
    *,
    description: str,
    teardown: Callable[[], None],
    timeout_s: float = 2.0,
) -> str:
    """Read one exact newline-terminated marker without blocking readline()."""

    if process.stdout is None:
        raise AssertionError(f"{description} stdout is not captured")
    descriptor = process.stdout.fileno()
    buffered = bytearray()
    os.set_blocking(descriptor, False)

    def exact_line() -> str | None:
        try:
            chunk = os.read(descriptor, 4096)
        except BlockingIOError:
            return None
        if chunk:
            buffered.extend(chunk)
        if b"\n" not in buffered:
            return None
        line, remainder = bytes(buffered).split(b"\n", 1)
        if remainder:
            raise AssertionError(f"{description} emitted data after readiness marker")
        actual = line.decode("utf-8", errors="strict")
        if actual != expected:
            raise AssertionError(
                f"unexpected {description} marker: expected={expected!r} "
                f"actual={actual!r}"
            )
        return actual

    try:
        ready = _wait_for_semantic_readiness(
            exact_line,
            process=process,
            description=description,
            timeout_s=timeout_s,
            teardown=teardown,
        )
        assert isinstance(ready, str)
        return ready
    finally:
        try:
            os.set_blocking(descriptor, True)
        except OSError:
            pass


def tearDownModule() -> None:
    assert_no_owned_writer_survivors()


@dataclass(frozen=True)
class WitnessCase:
    code: RefusalCode
    constructor: str
    observer: str


@dataclass(frozen=True)
class PreservationEvidence:
    code: RefusalCode
    before_fingerprint: dict[str, tuple[object, ...]]
    after_fingerprint: dict[str, tuple[object, ...]]
    before_order: int
    public_process_start_order: int
    public_process_end_order: int
    after_order: int
    observed_code: str


@dataclass(frozen=True)
class WitnessResult:
    """Immutable evidence cached only after the witness sandbox closes."""

    code: RefusalCode
    preservation: PreservationEvidence | None
    public_executions: tuple[PublicExecutionEvidence, ...]


@dataclass(frozen=True)
class WitnessCorpus:
    """One immutable, ordered generation of public witness evidence."""

    generation_id: int
    ordered_codes: tuple[RefusalCode, ...]
    results: Mapping[RefusalCode, WitnessResult]


class WitnessCorpusOwner:
    """Sole reset/generation owner for the expensive public witness corpus."""

    def __init__(self) -> None:
        self._generation_id = 0
        self._corpus: WitnessCorpus | None = None

    def reset(self) -> None:
        self._corpus = None

    def get_or_execute(
        self,
        cases: tuple[WitnessCase, ...],
        execute: Callable[[WitnessCase], WitnessResult],
        *,
        expected_generation_id: int | None = None,
    ) -> WitnessCorpus:
        if self._corpus is None:
            self._generation_id += 1
            results: dict[RefusalCode, WitnessResult] = {}
            for case in cases:
                if case.code in results:
                    raise AssertionError(f"duplicate witness case: {case.code.value}")
                results[case.code] = execute(case)
            self._corpus = WitnessCorpus(
                generation_id=self._generation_id,
                ordered_codes=tuple(case.code for case in cases),
                results=MappingProxyType(results),
            )
        if (
            expected_generation_id is not None
            and self._corpus.generation_id != expected_generation_id
        ):
            raise AssertionError(
                "witness corpus generation changed: "
                f"expected={expected_generation_id} "
                f"actual={self._corpus.generation_id}"
            )
        return self._corpus


_WITNESS_CORPUS_OWNER = WitnessCorpusOwner()


@dataclass(frozen=True)
class CleanupDiagnostic:
    """One post-quiescence cleanup race, retained even after removal."""

    residual_path: str
    residual_snapshot: tuple[str, ...]
    writers: tuple[str, ...]


@dataclass(frozen=True)
class DetachedProcessIdentity:
    """Stable detached-fixture identity held live by an exclusive file lock."""

    pid: int
    start_token: str
    executable: str
    argv: tuple[str, ...]


def _read_detached_identity(path: Path) -> DetachedProcessIdentity | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or set(payload) != {
        "pid",
        "start_token",
        "executable",
        "argv",
    }:
        return None
    pid = payload["pid"]
    start_token = payload["start_token"]
    executable = payload["executable"]
    argv = payload["argv"]
    if (
        not isinstance(pid, int)
        or isinstance(pid, bool)
        or pid <= 0
        or not isinstance(start_token, str)
        or not start_token
        or not isinstance(executable, str)
        or not executable
        or not isinstance(argv, list)
        or not argv
        or any(not isinstance(argument, str) for argument in argv)
    ):
        return None
    return DetachedProcessIdentity(pid, start_token, executable, tuple(argv))


def _detached_identity_is_live(
    path: Path,
    identity: DetachedProcessIdentity,
) -> bool:
    """Revalidate exact metadata and the original process-held start lock."""

    if _read_detached_identity(path) != identity:
        return False
    try:
        with path.open("r+", encoding="utf-8") as stream:
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
                return False
    except OSError:
        return False


class WitnessSandbox:
    """Sole owner of one witness root and every writer created in it."""

    _CLEANUP_BACKOFF_S = (0.01, 0.05, 0.25, 1.0)

    def __init__(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="joulewise-exit-witness-")).resolve()
        self.repo = self.root / "repo"
        self.runner = OwnedPublicProcessRunner(self.root)
        self.cleanup_diagnostics: list[CleanupDiagnostic] = []
        self.closed = False

    def start_owned_writer_thread(
        self,
        target: Callable[[threading.Event], None],
        *,
        label: str,
    ) -> threading.Thread:
        """Start a thread whose stop/join lifecycle precedes root cleanup."""

        return self.runner.start_owned_thread(target, label=label)

    def _residual_snapshot(self) -> tuple[str, ...]:
        if not self.root.exists():
            return ()
        residual: list[str] = []
        try:
            for path in self.root.rglob("*"):
                try:
                    residual.append(str(path.relative_to(self.root)))
                except ValueError:
                    residual.append(str(path))
                if len(residual) >= 64:
                    residual.append("<snapshot-truncated>")
                    break
        except OSError as exc:
            residual.append(f"<snapshot-error:{type(exc).__name__}:{exc}>")
        return tuple(sorted(residual))

    def _residual_writers(self, failed_path: Path) -> tuple[str, ...]:
        """Best-effort PID/command attribution for a residual path."""

        lsof = shutil.which("lsof")
        if lsof is None:
            return ()
        try:
            completed = subprocess.run(
                [lsof, "-F", "pc", "+D", str(failed_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.0,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return ()
        writers: list[str] = []
        pid: str | None = None
        for line in completed.stdout.splitlines():
            if line.startswith("p") and line[1:].isdigit():
                pid = line[1:]
            elif line.startswith("c") and pid is not None:
                writers.append(f"pid={pid} command={line[1:] or '<unknown>'}")
        return tuple(writers)

    def _cleanup_root(self) -> None:
        first_error: OSError | None = None
        for attempt in range(len(self._CLEANUP_BACKOFF_S) + 1):
            try:
                shutil.rmtree(self.root)
                break
            except FileNotFoundError:
                break
            except OSError as exc:
                if exc.errno != errno.ENOTEMPTY or exc.filename is None:
                    raise
                reported_path = Path(exc.filename)
                failed_path = (
                    reported_path.resolve(strict=False)
                    if reported_path.is_absolute()
                    else (self.root / reported_path).resolve(strict=False)
                )
                try:
                    failed_path.relative_to(self.root)
                except ValueError:
                    raise exc
                if first_error is None:
                    first_error = exc
                self.cleanup_diagnostics.append(
                    CleanupDiagnostic(
                        residual_path=str(failed_path),
                        residual_snapshot=self._residual_snapshot(),
                        writers=self._residual_writers(failed_path),
                    )
                )
                if attempt >= len(self._CLEANUP_BACKOFF_S):
                    break
                time.sleep(self._CLEANUP_BACKOFF_S[attempt])
        if self.cleanup_diagnostics:
            diagnostic = self.cleanup_diagnostics[0]
            writer = ", ".join(diagnostic.writers) or "undetermined"
            removed = not self.root.exists()
            raise AssertionError(
                "diagnostic-fatal post-quiescence ENOTEMPTY; "
                f"residual_path={diagnostic.residual_path}; writer={writer}; "
                f"best_effort_removed={removed}; snapshots="
                f"{[item.residual_snapshot for item in self.cleanup_diagnostics]!r}"
            ) from first_error

    def close(self) -> None:
        if self.closed:
            return
        # Complete writer quiescence is proved before the only permitted retry class.
        self.runner.close()
        assert_no_owned_fake_sampler_survivors()
        try:
            self._cleanup_root()
        finally:
            self.closed = not self.root.exists()


def _witness_workers() -> int:
    """Four processes on a GitHub-hosted runner, otherwise serial."""

    override = os.environ.get("JW_CALEXITS_WORKERS")
    if override is not None:
        if override not in ("1", "2", "3", "4"):
            raise ValueError("JW_CALEXITS_WORKERS must be 1, 2, 3 or 4")
        return int(override)
    hosted = (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    )
    return min(4, os.cpu_count() or 1) if hosted else 1


def _read_only_mapping(value: dict) -> Mapping:
    return MappingProxyType(value)


def _register_evidence() -> None:
    # Only a spawned worker needs to send read-only evidence back to the owner.
    ForkingPickler.register(
        MappingProxyType, lambda value: (_read_only_mapping, (dict(value),))
    )


def _run_in_processes(
    function: Callable, items: Sequence, workers: int
) -> list:
    """Return ``function(item)`` for each item, in item order.

    Processes, not threads: sandbox teardown checks a process-wide registry.
    Nothing is queued ahead, so no item starts once a failure is seen; items
    already running finish and clean up after themselves.
    """

    waiting = iter(enumerate(items))
    results: dict[int, object] = {}
    with ProcessPoolExecutor(
        workers, mp_context=multiprocessing.get_context("spawn"), initializer=_register_evidence
    ) as pool:
        running = {
            pool.submit(function, item): index
            for index, item in islice(waiting, workers)
        }
        while running:
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                index = running.pop(future)
                try:
                    results[index] = future.result()
                except SystemExit as exc:
                    # A worker exiting with code 0 must never end the test command successfully.
                    raise RuntimeError(f"no result for {items[index]!r}: {exc!r}") from exc
                except BaseException as exc:
                    exc.add_note(f"no result for {items[index]!r}")
                    raise
            for index, item in islice(waiting, len(done)):
                running[pool.submit(function, item)] = index
    return [results[index] for index in range(len(items))]


def _execute_case_in_worker(case: WitnessCase) -> WitnessResult:
    try:
        return PublicGovernedExitWitnessTests._execute_witness_case(case)
    finally:
        # The parent's tearDownModule cannot see the worker's registries.
        try:
            assert_no_owned_fake_sampler_survivors()
            leaked = owned_thread_survivors()
            if leaked:
                raise AssertionError(f"owned writer survivors: {leaked}")
        finally:
            assert_no_owned_process_group_survivors()


def _execute_cases_in_processes(
    cases: Sequence[WitnessCase], workers: int
) -> dict[RefusalCode, WitnessResult]:
    # This case allows its lease holder two seconds to start, so it runs alone.
    alone = [c for c in cases if c.code is RefusalCode.LIVE_WRITER_CONTENTION]
    # The long cases sit late in the table; starting there leaves short ones
    # to fill the end.
    shared = [case for case in reversed(cases) if case not in alone]
    results = [
        PublicGovernedExitWitnessTests._execute_witness_case(case) for case in alone
    ]
    results += _run_in_processes(_execute_case_in_worker, shared, workers)
    return {result.code: result for result in results}


class PreservationGuard:
    """One universal pre-handler preservation span for a hard-stop witness."""

    def __init__(
        self,
        witness: "PublicGovernedExitWitnessTests",
        code: RefusalCode,
    ) -> None:
        self.witness = witness
        self.code = code
        self.before_fingerprint: dict[str, tuple[object, ...]] | None = None
        self.before_order: int | None = None

    def begin(self) -> None:
        self.before_fingerprint = self.witness._durable_fingerprint()
        self.before_order = next_execution_order()

    def finish(self, completed: OwnedProcessResult) -> None:
        after_fingerprint = self.witness._durable_fingerprint()
        after_order = next_execution_order()
        if self.before_fingerprint is None or self.before_order is None:
            raise AssertionError("preservation baseline was not captured")
        payload = self.witness._json_payload(completed)
        evidence = PreservationEvidence(
            code=self.code,
            before_fingerprint=self.before_fingerprint,
            after_fingerprint=after_fingerprint,
            before_order=self.before_order,
            public_process_start_order=completed.start_order,
            public_process_end_order=completed.end_order,
            after_order=after_order,
            observed_code=str(payload.get("code")),
        )
        self.witness.assertLess(evidence.before_order, evidence.public_process_start_order)
        self.witness.assertLess(
            evidence.public_process_start_order,
            evidence.public_process_end_order,
        )
        self.witness.assertLess(evidence.public_process_end_order, evidence.after_order)
        self.witness.assertEqual(
            evidence.before_fingerprint,
            evidence.after_fingerprint,
            f"{self.code.value} changed durable fingerprint inside refusal handler",
        )
        self.witness.assertEqual(evidence.observed_code, self.code.value)
        self.witness.preservation_evidence = evidence


INTERNAL_UNIT_CODES = frozenset(
    {
        RefusalCode.LEDGER_OFF_LEDGER_ARTIFACT,
        RefusalCode.LEDGER_BRACKET_SLOT_CLAIMED,
        RefusalCode.LEDGER_SNAPSHOT_REQUIRED,
    }
)


WITNESS_CASES = (
    WitnessCase(RefusalCode.LEDGER_CUSTODY_TIMEOUT, "_state_reservation_inputs", "reserve-execute-new"),
    WitnessCase(RefusalCode.LEDGER_MISSING, "_corrupt_missing", "audit"),
    WitnessCase(RefusalCode.LEDGER_MALFORMED, "_corrupt_malformed", "audit"),
    WitnessCase(RefusalCode.LEDGER_CHAIN_CONFLICT, "_corrupt_chain", "audit"),
    WitnessCase(RefusalCode.LEDGER_ATTEMPT_CONFLICT, "_corrupt_attempts", "audit"),
    WitnessCase(RefusalCode.LEDGER_BRACKET_SESSION_CONFLICT, "_corrupt_sessions", "audit"),
    WitnessCase(RefusalCode.LEDGER_CONTENT_CONFLICT, "_corrupt_content", "audit"),
    WitnessCase(RefusalCode.LEDGER_ROLLBACK, "_corrupt_rollback", "audit"),
    WitnessCase(RefusalCode.LEDGER_OPERATION_CONFLICT, "_corrupt_operation", "audit"),
    WitnessCase(RefusalCode.LEDGER_UNGOVERNED_BUSINESS, "_corrupt_ungoverned", "audit"),
    WitnessCase(RefusalCode.LEDGER_CUSTODY_INVALID, "_corrupt_custody", "audit"),
    WitnessCase(RefusalCode.UNSAFE_LOCK_INODE, "_corrupt_lock", "repair"),
    WitnessCase(RefusalCode.PHYSICAL_LEDGER_UNREADABLE, "_corrupt_unreadable_ledger", "inspect"),
    WitnessCase(RefusalCode.LEGACY_JOURNAL_UNREADABLE, "_corrupt_unreadable_journal", "repair"),
    WitnessCase(RefusalCode.LEGACY_JOURNAL_ARCHIVE_CONFLICT, "_corrupt_archive_conflict", "repair"),
    WitnessCase(RefusalCode.LEGACY_JOURNAL_ARCHIVE_FAILED, "_corrupt_archive_failure", "repair"),
    WitnessCase(RefusalCode.INTENT_TARGET_MALFORMED, "_corrupt_intent", "repair"),
    WitnessCase(RefusalCode.RECOVERY_NONCONVERGENT, "_corrupt_nonconvergent", "repair"),
    WitnessCase(RefusalCode.ABANDON_NOT_CLEAN, "_corrupt_abandon_io", "abandon"),
    WitnessCase(RefusalCode.ABANDON_PIN_MISMATCH, "_corrupt_abandon_pin", "abandon"),
    WitnessCase(RefusalCode.HEAD_PIN_UNREADABLE, "_corrupt_unreadable_pin", "abandon"),
    WitnessCase(RefusalCode.HEAD_PIN_MALFORMED, "_corrupt_malformed_pin", "abandon"),
    WitnessCase(RefusalCode.CUSTODY_UNREADABLE, "_corrupt_session_custody", "readiness-pre-slot"),
    WitnessCase(RefusalCode.TAIL_REQUIRES_ABANDON, "_state_tail", "repair"),
    WitnessCase(RefusalCode.CUSTODY_COMPLETE_USE_RESUME, "_state_complete_custody", "readiness-pre-slot"),
    WitnessCase(RefusalCode.CUSTODY_PARTIAL, "_state_partial_custody", "readiness-pre-slot"),
    WitnessCase(RefusalCode.LIVE_WRITER_CONTENTION, "_state_live_writer", "resume-live"),
    WitnessCase(RefusalCode.LEDGER_BRACKET_SESSION_OPEN, "_state_open_for_abort", "audit"),
    WitnessCase(RefusalCode.LEDGER_PENDING, "_state_pending", "audit"),
    WitnessCase(RefusalCode.LEDGER_HEAD_UNCOMMITTED, "_state_head_uncommitted", "audit"),
    WitnessCase(RefusalCode.LEDGER_HEAD_MISMATCH, "_state_head_mismatch", "audit"),
    WitnessCase(RefusalCode.LEDGER_RECOVERY_REQUIRED, "_state_recovery_required", "audit"),
    WitnessCase(RefusalCode.LEDGER_BASELINE_MISSING, "_state_clean", "audit-baseline"),
    WitnessCase(RefusalCode.OBSERVATION_UNCLASSIFIABLE, "_state_unclassifiable", "audit-observations"),
    WitnessCase(RefusalCode.RECOVERY_CREDENTIALS_INVALID, "_state_clean", "repair-credentials"),
    WitnessCase(RefusalCode.ABANDON_CREDENTIALS_INVALID, "_state_tail", "abandon-credentials"),
    WitnessCase(RefusalCode.ABANDON_ACTIVE_INTENT, "_state_recovery_required", "abandon"),
    WitnessCase(RefusalCode.HEAD_PIN_NOT_COMMITTED, "_state_pin_not_committed", "abandon"),
    WitnessCase(RefusalCode.RESERVATION_INPUT_INVALID, "_state_reservation_inputs", "reserve-input"),
    WitnessCase(RefusalCode.RESERVATION_HEAD_MISMATCH, "_state_head_mismatch", "reserve-execute"),
    WitnessCase(RefusalCode.RESERVATION_IDENTITY_CONFLICT, "_state_reservation_conflict", "reserve-execute"),
    WitnessCase(RefusalCode.SESSION_NOT_FOUND, "_state_missing_session", "session-status"),
    WitnessCase(RefusalCode.SESSION_NOT_OPEN, "_state_closed_session", "resume-pre"),
    WitnessCase(RefusalCode.SLOT_ORDER_CONFLICT, "_state_open_for_abort", "resume-post"),
    WitnessCase(RefusalCode.CLAIM_ID_INVALID, "_state_hostile_claim_id", "readiness-pre-slot"),
    WitnessCase(RefusalCode.FINALIZATION_BINDING_CONFLICT, "_state_writer_binding_conflict", "writer-binding-conflict"),
    WitnessCase(RefusalCode.SESSION_NOT_TERMINAL, "_state_open_for_abort", "terminal-pin"),
    WitnessCase(RefusalCode.SESSION_TERMINAL_NOT_HEAD, "_state_terminal_not_head", "terminal-pin"),
    WitnessCase(RefusalCode.PLAN_UNREADABLE, "_state_reservation_inputs", "reserve-plan-unreadable"),
    WitnessCase(RefusalCode.PLAN_HASH_MISMATCH, "_state_reservation_inputs", "reserve-plan-mismatch"),
    WitnessCase(RefusalCode.PRE_RESERVE_NOT_READY, "_state_reservation_conflict", "reserve-execute-new"),
    WitnessCase(RefusalCode.PRE_SLOT_NOT_READY, "_state_pre_slot_not_ready", "readiness-wrong-slot"),
    WitnessCase(RefusalCode.TERMINAL_NOT_READY, "_state_missing_session", "readiness-terminal"),
    WitnessCase(RefusalCode.PIN_ADVANCEMENT_NOT_NEEDED, "_state_clean", "advance-exact"),
    WitnessCase(RefusalCode.PIN_ADVANCEMENT_UNSAFE, "_state_open_for_abort", "advance-current"),
    WitnessCase(RefusalCode.PIN_CANDIDATE_MISMATCH, "_state_closed_session", "advance-wrong"),
    WitnessCase(RefusalCode.RESERVATION_JSON_INVALID, "_state_reservation_inputs", "reserve-json"),
    WitnessCase(RefusalCode.WRITER_BRACKET_ARGUMENTS, "_state_writer_protocol", "writer-bracket-args"),
    WitnessCase(RefusalCode.WRITER_BRACKET_REDERIVE_CONFLICT, "_state_writer_protocol", "writer-rederive-conflict"),
    WitnessCase(RefusalCode.FROZEN_PROTOCOL_INVALID, "_state_writer_protocol_invalid", "writer-quiet"),
    WitnessCase(RefusalCode.REDERIVE_OUTPUT_REQUIRED, "_state_writer_protocol", "writer-rederive-output"),
    WitnessCase(RefusalCode.REDERIVE_FAILED, "_state_writer_protocol", "writer-rederive-failed"),
    WitnessCase(RefusalCode.OUTPUT_REQUIRES_REDERIVE, "_state_writer_protocol", "writer-output"),
    WitnessCase(RefusalCode.QUIET_MAC_AUTH_REQUIRED, "_state_writer_protocol", "writer-quiet"),
    WitnessCase(RefusalCode.POWER_POLICY_REQUIRED, "_state_writer_protocol", "writer-power"),
    WitnessCase(
        RefusalCode.DERIVATION_ONLY_EPOCH_UNCHANGED,
        "_state_writer_protocol",
        "writer-derivation-epoch",
    ),
    WitnessCase(
        RefusalCode.DERIVATION_ONLY_SESSION_KIND_REQUIRED,
        "_state_writer_protocol",
        "writer-derivation-standalone",
    ),
    WitnessCase(
        RefusalCode.DERIVATION_SESSION_REQUIRES_DERIVATION_ONLY,
        "_state_derivation_kind_writer",
        "writer-derivation-session",
    ),
    WitnessCase(RefusalCode.RESERVED_SLOT_MISMATCH, "_state_reserved_mismatch", "validate-slot"),
    WitnessCase(RefusalCode.DISPLAY_ARM_FAILED, "_state_display_abort", "writer-display-failure"),
    WitnessCase(RefusalCode.SAMPLER_NEVER_READY, "_state_sampler_abort", "writer-sampler-failure"),
    WitnessCase(RefusalCode.ROLLOVER_GATE_TIMEOUT, "_state_rollover_abort", "writer-rollover-failure"),
    WitnessCase(RefusalCode.WINDOW_EXHAUSTED, "_state_window_exhausted_abort", "session-refusal"),
)


def _fresh_cli_env() -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _install_wall_derived_sampler_mutation(repo: Path) -> Path:
    """Install the rejected elapsed-wall fixture for the P3 mutation check."""

    mlx = repo / "mlx"
    mlx.mkdir(exist_ok=True)
    (mlx / "__init__.py").write_text("", encoding="utf-8")
    (mlx / "core.py").write_text(
        """__version__ = 'test-mlx-1'\n
class _Array:\n
    def astype(self, _dtype):\n
        return self\n
class _Random:\n
    def normal(self, _shape):\n
        return _Array()\n
random = _Random()\n
float16 = object()\n
def matmul(_left, _right):\n
    return _Array()\n
def eval(*_values):\n
    return None\n
""",
        encoding="utf-8",
    )
    fixture_root = repo / "writer-fixtures"
    fixture_root.mkdir(exist_ok=True)
    shutil.copy2(
        REPO_ROOT / "tests" / "fixtures" / "powermetrics_sample.plist",
        fixture_root / "powermetrics_sample.plist",
    )
    sampler = fixture_root / "fake_sampler.py"
    sampler.write_text(
        """#!/usr/bin/env python3
import argparse
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import plistlib
import signal
import time
from xml.sax.saxutils import escape



running = True
stop_real_time = None
def stop(_signum, _frame):
    global running, stop_real_time
    stop_real_time = time.time()
    running = False

parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('-o', required=True)
args, _unknown = parser.parse_known_args()
signal.signal(signal.SIGTERM, stop)
mode = os.environ.get('JW_FAKE_SAMPLER_MODE', 'normal')
output = Path(args.o)
if mode == 'never':
    while running:
        time.sleep(0.001)
    raise SystemExit(0)
frames = [
    plistlib.loads(raw)
    for raw in Path(__file__).with_name('powermetrics_sample.plist').read_bytes().split(b'\\0')
    if raw.strip()
]
base = frames[0]
target_interval_s = int(os.environ.get('JW_FAKE_SAMPLER_ELAPSED_NS', '100000000')) / 1_000_000_000
time_scale = float(os.environ.get('JW_FAKE_TIME_SCALE', '1'))
real_epoch_origin = float(os.environ.get('JW_FAKE_TIME_ORIGIN', str(time.time())))
virtual_interval_s = float(
    os.environ.get(
        'JW_FAKE_VIRTUAL_INTERVAL_S',
        str(max(target_interval_s / time_scale, 1 / 64)),
    )
)

def virtual_now():
    observed_real_time = time.time() if stop_real_time is None else stop_real_time
    return real_epoch_origin + ((observed_real_time - real_epoch_origin) / time_scale)

def event_rows():
    events_path = output.parent.parent / 'events.jsonl'
    try:
        event_lines = events_path.read_text().splitlines()
    except OSError:
        return []
    rows = []
    for event_line in event_lines:
        try:
            row = json.loads(event_line)
            rows.append((float(row['timestamp_s']), row.get('event_type')))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            continue
    return rows

def pulse_is_active_at(endpoint, rows):
    active = False
    for timestamp_s, event_type in rows:
        if timestamp_s > endpoint:
            continue
        if event_type in {'pulse_command_on', 'warmup_command_on'}:
            active = True
        elif event_type in {'pulse_command_off', 'warmup_command_off'}:
            active = False
    return active

def document_bytes_at(endpoint, rows):
    pulse_active = pulse_is_active_at(endpoint, rows)
    gpu_power = 30000 if pulse_active else 10000
    elapsed_ns = round(virtual_interval_s * 1_000_000_000)
    timestamp = datetime.fromtimestamp(endpoint, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>is_delta</key><true/>
<key>kern_bootargs</key><string>{escape(str(base.get('kern_bootargs', '')))}</string>
<key>kern_boottime</key><integer>{int(base.get('kern_boottime', 0))}</integer>
<key>thermal_pressure</key><string>Nominal</string>
<key>hw_model</key><string>{escape(os.environ['JW_FAKE_HW_MODEL'])}</string>
<key>kern_osversion</key><string>{escape(os.environ['JW_FAKE_OS_BUILD'])}</string>
<key>timestamp</key><date>{timestamp}</date>
<key>elapsed_ns</key><integer>{elapsed_ns}</integer>
<key>processor</key><dict>
<key>cpu_power</key><integer>10000</integer>
<key>gpu_power</key><integer>{gpu_power}</integer>
<key>ane_power</key><integer>0</integer>
<key>cpu_energy</key><real>{10000 * virtual_interval_s:.12g}</real>
<key>gpu_energy</key><real>{gpu_power * virtual_interval_s:.12g}</real>
<key>ane_energy</key><real>0.0</real>
</dict></dict></plist>'''.encode()

virtual_endpoint = virtual_now()
capture_start_endpoint = virtual_endpoint

def rewrite_complete_capture(handle):
    rows = event_rows()
    final_endpoint = virtual_now()
    handle.seek(0)
    handle.truncate()
    endpoint = capture_start_endpoint
    rewritten = 0
    while endpoint <= final_endpoint:
        if rewritten:
            handle.write(b'\\0')
        handle.write(document_bytes_at(endpoint, rows))
        rewritten += 1
        endpoint += virtual_interval_s

with output.open('wb', buffering=0) as handle:
    index = 0
    while True:
        endpoints = []
        if index == 0:
            endpoints.append(virtual_endpoint)
        else:
            target_endpoint = virtual_now()
            while (
                virtual_endpoint + virtual_interval_s <= target_endpoint
                and len(endpoints) < 2
            ):
                virtual_endpoint += virtual_interval_s
                endpoints.append(virtual_endpoint)
        rows = event_rows()
        for endpoint in endpoints:
            if index:
                handle.write(b'\\0')
            handle.write(document_bytes_at(endpoint, rows))
            index += 1
        if mode == 'one':
            while running:
                time.sleep(0.001)
            break
        if not running:
            rewrite_complete_capture(handle)
            break
        if virtual_endpoint + virtual_interval_s > virtual_now():
            time.sleep(target_interval_s)
""",
        encoding="utf-8",
    )
    sampler.chmod(0o755)
    return sampler


def _install_fake_writer_dependencies(repo: Path) -> Path:
    """Install bounded process fixtures while keeping the production CLI real."""

    # Revision 6 validation recomputes the within-window record through the
    # issuer; its prior set also cites the immutable disposition registry.
    (repo / "scripts").mkdir(exist_ok=True)
    shutil.copy2(REPO_ROOT / "scripts/issue_calibration_acceptance_generation.py",
                 repo / "scripts/issue_calibration_acceptance_generation.py")
    (repo / "configs/calibration").mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "configs/calibration/observation_dispositions.json",
                 repo / "configs/calibration/observation_dispositions.json")
    mlx = repo / "mlx"
    mlx.mkdir(exist_ok=True)
    (mlx / "__init__.py").write_text("", encoding="utf-8")
    shutil.copy2(FIXTURE_ROOT / "fake_mlx_core.py", mlx / "core.py")
    fixture_root = repo / "writer-fixtures"
    fixture_root.mkdir(exist_ok=True)
    sampler = fixture_root / "fake_sampler.py"
    shutil.copy2(FIXTURE_ROOT / "fake_sampler.py", sampler)
    sampler.chmod(0o755)
    return sampler


def _rekey_private_writer_acceptance(repo: Path) -> None:
    """Authenticate copied estimator bytes inside a private synthetic repo."""

    acceptance_path = (
        repo
        / "configs"
        / "calibration"
        / "calibration_acceptance_d079_v2_n24_25g83_r2.json"
    )
    acceptance = json.loads(acceptance_path.read_text(encoding="utf-8"))
    estimator_paths = tuple(
        acceptance["prospective_rederivation"][
            "estimator_code_sha256"
        ]
    )
    acceptance["prospective_rederivation"]["estimator_code_sha256"] = {
        relative: hashlib.sha256((repo / relative).read_bytes()).hexdigest()
        for relative in estimator_paths
    }
    acceptance_core = {
        key: value
        for key, value in acceptance.items()
        if key != "derivation_sha256"
    }
    acceptance["derivation_sha256"] = hashlib.sha256(
        json.dumps(
            acceptance_core,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    old_acceptance_sha256 = hashlib.sha256(acceptance_path.read_bytes()).hexdigest()
    acceptance_path.write_text(
        json.dumps(acceptance, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    new_acceptance_sha256 = hashlib.sha256(acceptance_path.read_bytes()).hexdigest()
    bracketing_path = repo / "joulewise" / "calibration_bracketing.py"
    bracketing_source = bracketing_path.read_text(encoding="utf-8")
    if bracketing_source.count(old_acceptance_sha256) != 1:
        raise AssertionError("issued acceptance digest pin shape changed")
    bracketing_path.write_text(
        bracketing_source.replace(
            old_acceptance_sha256,
            new_acceptance_sha256,
            1,
        ),
        encoding="utf-8",
    )


class RefusalInventoryTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        assert_no_owned_fake_sampler_survivors()

    def test_generated_contract_projection_and_runbook_anchors_are_fresh(self) -> None:
        contract = (
            REPO_ROOT / "docs" / "contracts" / "calibration_ledger_append.md"
        ).read_text(encoding="utf-8")
        begin = "<!-- BEGIN GENERATED: calibration-refusal-registry -->\n"
        end = "\n<!-- END GENERATED: calibration-refusal-registry -->"
        actual = contract.split(begin, 1)[1].split(end, 1)[0]
        rows = [
            "| Code | Witness class | Component | Phase | Exit ID | Terminal result | Night loss | Witness | Correction surface | Corrected success |",
            "|---|---|---|---|---|---|---:|---|---|---|",
            *[
                "| `{}` | `{}` | {} | {} | `{}` | `{}` | `{}` | `{}` | `{}` | `{}` |".format(
                    record.code.value,
                    record.witness_class.value,
                    record.component,
                    record.phase,
                    record.exit_id,
                    record.terminal_result.value,
                    str(record.night_loss).lower(),
                    record.witness_id,
                    record.correction_surface,
                    record.corrected_success,
                )
                for record in REFUSAL_INVENTORY
            ],
        ]
        self.assertEqual(actual, "\n".join(rows))
        runbook = (REPO_ROOT / "docs" / "phase_2" / "window_runbook.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("D-117 §5 amendment", runbook)
        self.assertIn("D-117 §6 amendment", runbook)
        self.assertIn("D-117 §10 amendment", runbook)
        section_13 = runbook.split("## 13.", 1)[1] if "## 13." in runbook else ""
        self.assertNotIn("D-117 §", section_13)
        for record in REFUSAL_INVENTORY:
            if record.witness_class is WitnessClass.INTERNAL_INVARIANT:
                self.assertEqual(record.runbook_anchor, "")
                self.assertNotIn(record.code.value, runbook.split("## 10.", 1)[1].split("## 11.", 1)[0])
            else:
                self.assertEqual(
                    record.runbook_anchor,
                    "d-117-10-calibration-ledger-refusals-and-governed-exits",
                )

    def test_enum_inventory_and_discovered_executed_witnesses_are_exact_sets_per_class(self) -> None:
        enum_codes = set(RefusalCode)
        inventory_codes = {record.code for record in REFUSAL_INVENTORY}
        self.assertEqual(enum_codes, inventory_codes)
        self.assertEqual(enum_codes, set(REFUSAL_BY_CODE))
        self.assertEqual(len(REFUSAL_INVENTORY), len(enum_codes))
        discovered = {case.code for case in WITNESS_CASES}
        self.assertEqual(len(discovered), len(WITNESS_CASES))
        corpus = PublicGovernedExitWitnessTests.witness_corpus()
        generation_id = corpus.generation_id
        for witness_class in (
            WitnessClass.OPERATIONAL,
            WitnessClass.CORRUPTION_BACKSTOP,
        ):
            expected = {
                record.code
                for record in REFUSAL_INVENTORY
                if record.witness_class is witness_class
            }
            executed = PublicGovernedExitWitnessTests.execute_cases(
                (
                    code
                    for code in discovered
                    if REFUSAL_BY_CODE[code].witness_class is witness_class
                ),
                corpus_generation_id=generation_id,
            )
            with self.subTest(witness_class=witness_class.value):
                self.assertEqual(expected, executed)
        internal = {
            record.code
            for record in REFUSAL_INVENTORY
            if record.witness_class is WitnessClass.INTERNAL_INVARIANT
        }
        self.assertEqual(internal, INTERNAL_UNIT_CODES)

    def test_registry_policy_is_complete_and_prior_crash_never_generic_stops(self) -> None:
        terminal_values = {result.value for result in TerminalResult}
        for record in REFUSAL_INVENTORY:
            with self.subTest(code=record.code.value):
                self.assertTrue(record.component)
                self.assertTrue(record.phase)
                self.assertTrue(record.retry_class)
                self.assertTrue(record.exit_id)
                self.assertTrue(record.witness_note)
                if record.exit_id == "correct-preflight":
                    self.assertTrue(record.correction_surface)
                    self.assertTrue(record.corrected_success)
                else:
                    self.assertEqual(record.correction_surface, "")
                    self.assertEqual(record.corrected_success, "")
                if record.witness_class is not WitnessClass.INTERNAL_INVARIANT:
                    self.assertTrue(record.command)
                    self.assertTrue(record.runbook_anchor)
                self.assertIn(record.terminal_result.value, terminal_values)
                if record.prior_crash_reachable:
                    self.assertNotEqual(record.exit_kind, "stop-preserved")

    def test_every_hard_stop_has_pre_handler_preservation_evidence(self) -> None:
        expected = {
            record.code
            for record in REFUSAL_INVENTORY
            if record.witness_class is not WitnessClass.INTERNAL_INVARIANT
            and record.terminal_result is TerminalResult.NIGHT_STOPPED_PRESERVED
        }
        corpus = PublicGovernedExitWitnessTests.witness_corpus()
        executed = PublicGovernedExitWitnessTests.execute_cases(
            expected,
            corpus_generation_id=corpus.generation_id,
        )
        self.assertEqual(executed, expected)
        preserved = {
            code: result.preservation
            for code, result in corpus.results.items()
            if result.preservation is not None
        }
        self.assertEqual(set(preserved), expected)
        for code, evidence in preserved.items():
            assert evidence is not None
            with self.subTest(code=code.value):
                self.assertEqual(evidence.observed_code, code.value)
                self.assertLess(evidence.before_order, evidence.public_process_start_order)
                self.assertLess(
                    evidence.public_process_start_order,
                    evidence.public_process_end_order,
                )
                self.assertLess(evidence.public_process_end_order, evidence.after_order)
                self.assertEqual(
                    evidence.before_fingerprint,
                    evidence.after_fingerprint,
                )

    def test_correct_preflight_registry_executes_every_correction_surface(self) -> None:
        expected = {
            record.code
            for record in REFUSAL_INVENTORY
            if record.exit_id == "correct-preflight"
        }
        corpus = PublicGovernedExitWitnessTests.witness_corpus()
        executed = PublicGovernedExitWitnessTests.execute_cases(
            expected,
            corpus_generation_id=corpus.generation_id,
        )
        self.assertEqual(executed, expected)
        public_results = {
            code: corpus.results[code].public_executions for code in expected
        }
        self.assertEqual(set(public_results), expected)
        rederive_codes = {
            RefusalCode.WRITER_BRACKET_REDERIVE_CONFLICT,
            RefusalCode.FROZEN_PROTOCOL_INVALID,
            RefusalCode.REDERIVE_OUTPUT_REQUIRED,
            RefusalCode.REDERIVE_FAILED,
            RefusalCode.OUTPUT_REQUIRES_REDERIVE,
        }
        for code in expected:
            with self.subTest(code=code.value):
                record = REFUSAL_BY_CODE[code]
                self.assertTrue(record.correction_surface)
                self.assertTrue(record.corrected_success)
                evidence = public_results[code]
                expected_count = 2 if code in rederive_codes else 1
                self.assertEqual(
                    len(evidence),
                    expected_count,
                    f"{code.value} missing registered writer execution",
                )
                for item in evidence:
                    self.assertEqual(item.refusal_code, code.value)
                    self.assertEqual(item.registered_surface, record.correction_surface)
                    self.assertEqual(
                        Path(item.resolved_entry_point),
                        (Path(item.cwd) / record.correction_surface).resolve(),
                    )
                    self.assertEqual(item.returncode, 0)
                    self.assertLess(item.start_order, item.end_order)
                if record.corrected_success == "reservation_execute_reserved":
                    item = evidence[-1]
                    self.assertIn("--execute", item.argv)
                    self.assertEqual(item.durable_postcondition["status"], "reserved")
                    self.assertTrue(
                        any(
                            event.get("event")
                            == "calibration_pre_reserve_authorized"
                            for event in item.structured_events
                        )
                    )
                elif record.corrected_success == "terminal_head_pin_emitted":
                    self.assertIn(
                        "terminal_head_pin",
                        evidence[-1].durable_postcondition,
                    )
                else:
                    writer = evidence[-1]
                    self.assertIn("--allow-live", writer.argv)
                    self.assertTrue(writer.durable_postcondition["slot_finalized"])
                    self.assertTrue(
                        any(
                            event.get("event")
                            == "calibration_writer_arm_authorized"
                            for event in writer.structured_events
                        )
                    )
                    if code in rederive_codes:
                        self.assertIn("--rederive-from", evidence[0].argv)
                        self.assertEqual(
                            evidence[0].durable_postcondition["status"],
                            "valid",
                        )

    def test_public_witness_ast_requires_owned_registered_executions(self) -> None:
        public_sources = (
            REPO_ROOT / "tests" / "test_calibration_exits.py",
            REPO_ROOT / "tests" / "test_calibration_writer_crash_matrix.py",
        )
        raw_public_launches: list[str] = []
        for source_path in public_sources:
            tree = ast.parse(source_path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                rendered = ast.unparse(node)
                if not (
                    isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "subprocess"
                    and node.func.attr in {"run", "Popen"}
                ):
                    continue
                if any(
                    marker in rendered
                    for marker in (
                        "writer_script",
                        "reserve_script",
                        "validate_powermetrics_fiducial.py",
                        "reserve_calibration_window_bracket.py",
                    )
                ):
                    raw_public_launches.append(
                        f"{source_path.name}:{node.lineno}:{rendered}"
                    )
        self.assertEqual(raw_public_launches, [])

        direct_evidence_construction: list[str] = []
        for source_path in (REPO_ROOT / "tests").glob("*.py"):
            if source_path.name == "owned_process_runner.py":
                continue
            tree = ast.parse(source_path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "PublicExecutionEvidence"
                ):
                    direct_evidence_construction.append(
                        f"{source_path.name}:{node.lineno}"
                    )
        self.assertEqual(direct_evidence_construction, [])

        witness_tree = ast.parse(
            (REPO_ROOT / "tests" / "test_calibration_exits.py").read_text(
                encoding="utf-8"
            )
        )
        executor = next(
            node
            for node in ast.walk(witness_tree)
            if isinstance(node, ast.FunctionDef) and node.name == "_execute_case"
        )
        forbidden_shortcuts = [
            f"{node.lineno}:{ast.unparse(node)}"
            for node in ast.walk(executor)
            if isinstance(node, ast.Call)
            and (
                (
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr == "_enforcing_readiness"
                )
                or (
                    isinstance(node.func, ast.Name)
                    and node.func.id == "calibration_readiness"
                )
            )
        ]
        self.assertEqual(forbidden_shortcuts, [])

    def test_public_explain_cli_projects_every_operator_facing_record(self) -> None:
        observed: set[RefusalCode] = set()
        for record in REFUSAL_INVENTORY:
            if record.witness_class is WitnessClass.INTERNAL_INVARIANT:
                continue
            code = record.code
            result = subprocess.run(
                [sys.executable, str(RECOVERY_SCRIPT), "explain", code.value],
                cwd=REPO_ROOT,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=_fresh_cli_env(),
                check=False,
            )
            with self.subTest(code=code.value):
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(
                    set(payload), {"code", "exit_id", "arm_blocked", "next_command"}
                )
                self.assertEqual(payload["code"], code.value)
                observed.add(RefusalCode(payload["code"]))
        self.assertEqual(
            observed,
            {
                record.code
                for record in REFUSAL_INVENTORY
                if record.witness_class is not WitnessClass.INTERNAL_INVARIANT
            },
        )

    def test_internal_snapshot_argument_guard_raise_path(self) -> None:
        from joulewise.calibration_bracketing import (
            evaluate_calibration_bracket as evaluate,
        )
        from joulewise.schemas import CalibrationBracketingPolicy
        from tests.test_calibration_bracketing import _synthetic_issued_artifact

        artifact = _synthetic_issued_artifact()
        policy = CalibrationBracketingPolicy(
            require_bracket=True,
            calibration_bracket_max_drift_s=0.010,
        )
        with mock.patch(
            "joulewise.calibration_bracketing.load_calibration_acceptance_bound",
            return_value=artifact,
        ):
            _result, reasons = evaluate(
                (),
                window_start_s=100.0,
                window_end_s=110.0,
                bindings=artifact["identity_epoch"],
                policy=policy,
                ledger_snapshot=None,
            )
        self.assertEqual(reasons, (RefusalCode.LEDGER_SNAPSHOT_REQUIRED.value,))

    def test_internal_off_ledger_candidate_guard_raise_path(self) -> None:
        from joulewise.schemas import CalibrationBracketingPolicy
        from tests.test_calibration_bracketing import (
            CalibrationBracketingTests,
            _evaluate_with_unissued_acceptance,
            _fixture_snapshot,
        )

        fixture = CalibrationBracketingTests(methodName="runTest")
        fixture.setUp()
        registered_input = [
            fixture.candidate("pre", 99.0, "0.025"),
            fixture.candidate("post", 111.0, "0.026"),
        ]
        snapshot, registered = _fixture_snapshot(registered_input)
        hostile = replace(
            fixture.candidate("hostile", 105.0, "0.0255"),
            attempt_id="off-ledger",
            content_id="f" * 64,
            ledger_receipt_digest="e" * 64,
        )
        _result, reasons = _evaluate_with_unissued_acceptance(
            [*registered, hostile],
            window_start_s=100.0,
            window_end_s=110.0,
            bindings=fixture.bindings,
            policy=CalibrationBracketingPolicy(
                require_bracket=True,
                calibration_bracket_max_drift_s=0.010,
            ),
            ledger_snapshot=snapshot,
            _allow_unissued_fixture=True,
        )
        self.assertEqual(
            reasons, (RefusalCode.LEDGER_OFF_LEDGER_ARTIFACT.value,)
        )

    def test_internal_duplicate_claim_guard_raise_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = root / "ledger.jsonl"
            pin = root / "pin.json"
            pin.write_text(
                json.dumps(
                    {
                        "sequence": 0,
                        "head_digest": GENESIS_DIGEST,
                        "ledger_schema": LEDGER_SCHEMA,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            epoch = {
                "os_build": "25F84",
                "hardware_model": "Mac15,9",
                "power_policy": "ac_high_power",
                "sampling_interval_ms": 100,
                "estimator_revision": "joint_loss_sublevel_interval_branch_v2",
                "pulse_protocol_id": "powermetrics_pulse_fiducial_v3",
            }
            t1 = {field: f"value-{field}" for field in ledger_module.T1_FIELDS}
            t1.update(epoch)
            slots = {
                role: {
                    "attempt_id": f"attempt-{role}",
                    "custody_locator": str(
                        root / "instrument_validation" / f"attempt-{role}"
                    ),
                    "identity_epoch": epoch,
                    "t1_bindings": t1,
                }
                for role in ("pre", "post")
            }
            ledger_module.append_bracket_session_receipt(
                ledger,
                session_id="session",
                window_id="window",
                plan_id="plan",
                plan_sha256="a" * 64,
                evidence_root_id="evidence",
                runs_root=root,
                slots=slots,
                head_pin_path=pin,
                require_committed_pin=False,
                repo_root=root,
            )
            ledger_module.claim_bracket_session_slot(
                ledger,
                session_id="session",
                slot="pre",
                attempt_id="attempt-pre",
            )
            receipts = ledger_module._scan_physical_ledger(ledger.read_bytes()).receipts

            def force_inner_guard(_path, build, **_kwargs):
                return build(receipts)

            with mock.patch.object(
                ledger_module, "_locked_append", side_effect=force_inner_guard
            ):
                with self.assertRaises(CalibrationLedgerError) as raised:
                    ledger_module.claim_bracket_session_slot(
                        ledger,
                        session_id="session",
                        slot="pre",
                        attempt_id="attempt-pre",
                    )
            self.assertEqual(
                raised.exception.code, RefusalCode.LEDGER_BRACKET_SLOT_CLAIMED
            )

    def test_low_level_claim_id_argument_guard_supplements_public_witness(self) -> None:
        witness = PublicGovernedExitWitnessTests(methodName="runTest")
        witness.setUp()
        try:
            witness._open_session("session-claim-guard")
            with self.assertRaises(CalibrationLedgerError) as raised:
                ledger_module.claim_bracket_session_slot(
                    witness.ledger,
                    session_id="session-claim-guard",
                    slot="pre",
                    attempt_id="session-claim-guard-pre",
                    claim_id="caller-supplied-invalid-id",
                )
            self.assertEqual(raised.exception.code, RefusalCode.CLAIM_ID_INVALID)
        finally:
            witness.tearDown()

    def test_low_level_finalization_binding_guard_supplements_writer_witness(self) -> None:
        witness = PublicGovernedExitWitnessTests(methodName="runTest")
        witness.setUp()
        try:
            witness._open_session("session-finalization-guard")
            ledger_module.claim_bracket_session_slot(
                witness.ledger,
                session_id="session-finalization-guard",
                slot="pre",
                attempt_id="session-finalization-guard-pre",
            )
            with self.assertRaises(CalibrationLedgerError) as raised:
                ledger_module.finalize_bracket_session_slot(
                    witness.ledger,
                    session_id="session-finalization-guard",
                    slot="pre",
                    disposition="abandoned",
                    custody_locator=str(witness.repo / "wrong-custody"),
                    artifact_sha256={},
                    identity_epoch=witness.epoch,
                    t1_bindings=witness.t1,
                )
            self.assertEqual(
                raised.exception.code, RefusalCode.FINALIZATION_BINDING_CONFLICT
            )
        finally:
            witness.tearDown()

    def test_operational_ast_has_no_free_form_ledger_refusals_or_substring_policy(self) -> None:
        paths = (
            REPO_ROOT / "joulewise" / "calibration_ledger.py",
            REPO_ROOT / "scripts" / "validate_powermetrics_fiducial.py",
            REPO_ROOT / "scripts" / "recover_calibration_ledger.py",
            REPO_ROOT / "scripts" / "reserve_calibration_window_bracket.py",
        )
        operational_functions = {
            "_open_ledger_lock",
            "_repair_locked",
            "inspect_calibration_ledger",
            "repair_calibration_ledger",
            "abandon_calibration_ledger_tail",
            "_locked_append",
            "_authenticated_head_pin",
            "validate_bracket_session_reservation_inputs",
            "append_bracket_session_receipt",
            "claim_bracket_session_slot",
            "finalize_bracket_session_slot",
            "abort_bracket_session",
            "terminal_head_pin_for_session",
            "calibration_session_status",
            "calibration_readiness",
            "advance_calibration_head_pin",
            "resume_finalize_bracket_session",
            "abort_calibration_session",
            "append_pending_receipt",
            "finalize_attempt_receipt",
            "_head_pin_for_valid_receipt",
            "head_pin_for_receipt",
        }
        violations: list[str] = []
        for path in paths:
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("exclusive writer " + "claim", source)
            self.assertNotIn("operation key " + "conflicts", source)
            self.assertNotIn("marker in " + "str(exc)", source)
            self.assertNotIn('print("refusing:', source)
            tree = ast.parse(source)
            parents: dict[ast.AST, ast.AST] = {}
            for parent in ast.walk(tree):
                for child in ast.iter_child_nodes(parent):
                    parents[child] = parent
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                function = node.func
                if not isinstance(function, ast.Name) or function.id != "CalibrationLedgerError":
                    continue
                owner = node
                while owner in parents and not isinstance(
                    owner, (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    owner = parents[owner]
                if (
                    path.name == "calibration_ledger.py"
                    and isinstance(owner, ast.FunctionDef)
                    and owner.name not in operational_functions
                ):
                    continue
                if node.args and isinstance(node.args[0], (ast.Constant, ast.JoinedStr)):
                    violations.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno}")
        self.assertEqual(violations, [])

    def test_calibration_tests_pass_receipt_provenance_gate(self) -> None:
        from tests.receipt_provenance_analyzer import analyze_paths

        paths = sorted((REPO_ROOT / "tests").glob("test_calibration*.py"))
        paths.append(REPO_ROOT / "tests" / "test_powermetrics_fiducial.py")
        self.assertEqual(analyze_paths(paths), [])

    def test_witness_corpus_owner_executes_once_across_reordered_consumers(self) -> None:
        owner = WitnessCorpusOwner()
        cases = WITNESS_CASES[:2]
        executed: list[RefusalCode] = []

        def execute(case: WitnessCase) -> WitnessResult:
            executed.append(case.code)
            return WitnessResult(case.code, None, ())

        first = owner.get_or_execute(cases, execute)
        self.assertEqual(executed, [case.code for case in cases])
        self.assertEqual(first.ordered_codes, tuple(executed))
        self.assertEqual(first.generation_id, 1)
        with self.assertRaises(TypeError):
            first.results[cases[0].code] = first.results[cases[0].code]  # type: ignore[index]

        reordered_consumer = owner.get_or_execute(
            tuple(reversed(cases)),
            execute,
            expected_generation_id=first.generation_id,
        )
        self.assertIs(reordered_consumer, first)
        self.assertEqual(executed, [case.code for case in cases])

        owner.reset()
        second = owner.get_or_execute(tuple(reversed(cases)), execute)
        self.assertEqual(second.generation_id, 2)
        self.assertEqual(
            executed,
            [case.code for case in cases] + [case.code for case in reversed(cases)],
        )

    def test_default_writer_origin_never_reads_the_ambient_wall_clock(self) -> None:
        witness = PublicGovernedExitWitnessTests(methodName="runTest")
        witness.writer_env_overrides = {}
        state = {
            "epoch": {
                "hardware_model": "Mac15,9",
                "os_build": "25F84",
            }
        }
        with mock.patch.object(
            time,
            "time",
            side_effect=AssertionError("logical writer read ambient wall time"),
        ) as ambient_wall_time:
            writer_env = witness._writer_env(state, mode="normal")

        ambient_wall_time.assert_not_called()
        self.assertEqual(
            writer_env["JW_FAKE_TIME_ORIGIN"],
            repr(_LOGICAL_WRITER_TEST_ORIGIN_S),
        )


class CalibrationExitReliabilityTests(unittest.TestCase):
    def _git(self, repo: Path, *args: str, env=None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=repo,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )

    def _configure_fixture_repo(self, sandbox: WitnessSandbox) -> None:
        sandbox.repo.mkdir()
        self._git(sandbox.repo, "init", "-q")
        self._git(sandbox.repo, "config", "user.email", "tests@joulewise.invalid")
        self._git(sandbox.repo, "config", "user.name", "JouleWise tests")
        for key, value in GIT_MAINTENANCE_CONTROLS:
            self._git(sandbox.repo, "config", "--local", key, value)

    def test_minimal_git_create_commit_cleanup_cycles_are_bounded(self) -> None:
        cycles = int(os.environ.get("JW_CALEXITS_GIT_CYCLES", "4"))
        self.assertGreater(cycles, 0)
        retries = 0
        longest_cleanup_s = 0.0
        for index in range(cycles):
            sandbox = WitnessSandbox()
            try:
                self._configure_fixture_repo(sandbox)
                global_config = sandbox.root / "aggressive-global.gitconfig"
                for key, value in (
                    ("maintenance.auto", "true"),
                    ("maintenance.autoDetach", "true"),
                    ("maintenance.strategy", "incremental"),
                    ("maintenance.loose-objects.auto", "1"),
                    ("gc.auto", "1"),
                    ("gc.autoDetach", "true"),
                ):
                    subprocess.run(
                        ["git", "config", "-f", str(global_config), key, value],
                        check=True,
                    )
                aggressive_env = dict(os.environ) | {
                    "GIT_CONFIG_GLOBAL": str(global_config)
                }
                (sandbox.repo / "payload").write_text(str(index), encoding="utf-8")
                self._git(sandbox.repo, "add", ".", env=aggressive_env)
                self._git(
                    sandbox.repo,
                    "commit",
                    "-qm",
                    f"cycle-{index}",
                    env=aggressive_env,
                )
            finally:
                started = time.monotonic()
                sandbox.close()
                longest_cleanup_s = max(
                    longest_cleanup_s, time.monotonic() - started
                )
                retries += len(sandbox.cleanup_diagnostics)
        self.assertEqual(retries, 0)
        print(
            f"P1_CYCLES={cycles} RAW_ENOTEMPTY=0 RETRY_EXHAUSTION=0 "
            f"MAX_CLEANUP_S={longest_cleanup_s:.6f}",
            flush=True,
        )

    def test_delayed_object_writers_never_escape_bounded_cleanup(self) -> None:
        sandbox = WitnessSandbox()
        objects = sandbox.repo / ".git" / "objects"
        leaf = objects / "aa"
        leaf.mkdir(parents=True)
        ready = threading.Event()
        stop_observed = threading.Event()
        final_write_complete = threading.Event()

        def inject_writer(stop_requested: threading.Event) -> None:
            # Register the already-scheduled final write before cleanup asks
            # the writer to stop, then finish that write before returning.
            ready.set()
            stop_requested.wait()
            stop_observed.set()
            leaf.mkdir(exist_ok=True)
            (leaf / "already-scheduled-final-write").write_bytes(b"object")
            final_write_complete.set()

        writer = sandbox.start_owned_writer_thread(
            inject_writer,
            label="delayed-git-object-writer",
        )
        self.assertTrue(ready.wait(timeout=5.0))
        self.assertIn("delayed-git-object-writer", owned_thread_survivors())
        real_rmtree = shutil.rmtree

        def rmtree_after_quiescence(path):
            self.assertTrue(
                stop_observed.is_set(),
                "rmtree began before the writer observed its stop request",
            )
            self.assertTrue(
                final_write_complete.is_set(),
                "rmtree began before the already-scheduled final write completed",
            )
            self.assertFalse(
                writer.is_alive(),
                "rmtree began before the owned delayed writer joined",
            )
            return real_rmtree(path)

        started = time.monotonic()
        with mock.patch.object(
            shutil,
            "rmtree",
            side_effect=rmtree_after_quiescence,
        ):
            sandbox.close()
        self.assertTrue(stop_observed.is_set())
        self.assertTrue(final_write_complete.is_set())
        self.assertFalse(writer.is_alive())
        self.assertEqual(owned_thread_survivors(), ())
        self.assertFalse(sandbox.root.exists())
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertEqual(sandbox.cleanup_diagnostics, [])
        print(
            "P1_DELAYED_WRITERS=1 EVENT_GATED_FINAL_WRITES=1 "
            "BOUNDED_RETRIES=0 THREAD_REGISTRY_EMPTY=1 ESCAPED=0",
            flush=True,
        )

    def test_deterministic_writer_remover_harness_covers_both_interleavings(
        self,
    ) -> None:
        def exercise(*, cleanup_before_write: bool) -> tuple[str, ...]:
            ordered: list[str] = []
            order_lock = threading.Lock()
            writer_scheduled = threading.Event()
            cleanup_started = threading.Event()
            write_complete = threading.Event()

            def record(event: str) -> None:
                with order_lock:
                    ordered.append(event)

            def writer() -> None:
                record("writer_scheduled")
                writer_scheduled.set()
                if cleanup_before_write:
                    self.assertTrue(cleanup_started.wait(timeout=2.0))
                record("write")
                write_complete.set()
                record("writer_terminal")

            def remover() -> None:
                self.assertTrue(writer_scheduled.wait(timeout=2.0))
                if not cleanup_before_write:
                    self.assertTrue(write_complete.wait(timeout=2.0))
                record("cleanup_start")
                cleanup_started.set()
                if cleanup_before_write:
                    self.assertTrue(write_complete.wait(timeout=2.0))
                record("cleanup_finish")

            threads = (
                threading.Thread(target=writer, name="injected-writer"),
                threading.Thread(target=remover, name="injected-remover"),
            )
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=2.0)
                self.assertFalse(thread.is_alive())
            return tuple(ordered)

        overlap = exercise(cleanup_before_write=True)
        pre_write = exercise(cleanup_before_write=False)
        self.assertLess(overlap.index("cleanup_start"), overlap.index("write"))
        self.assertLess(overlap.index("write"), overlap.index("cleanup_finish"))
        self.assertLess(pre_write.index("write"), pre_write.index("writer_terminal"))
        self.assertLess(pre_write.index("writer_terminal"), pre_write.index("cleanup_start"))
        self.assertEqual(
            {_RACE_EXERCISED, _NO_RACE_PRE_WRITE},
            {
                _RACE_EXERCISED
                if overlap.index("cleanup_start") < overlap.index("write")
                else _NO_RACE_PRE_WRITE,
                _RACE_EXERCISED
                if pre_write.index("cleanup_start") < pre_write.index("write")
                else _NO_RACE_PRE_WRITE,
            },
        )

    def test_pack_classifier_shape_b_complete_write_is_no_race_pre_write(
        self,
    ) -> None:
        events = _synthetic_pack_topology()
        evidence = _pack_trace_evidence(events)
        self.assertFalse(any(event.get("event") == "child_exit" for event in events))
        self.assertEqual(
            _classify_pack_cleanup(
                evidence,
                raw_cleanup_errno=None,
            ),
            _NO_RACE_PRE_WRITE,
        )

    def test_pack_classifier_shape_c_prepare_kill_is_race_exercised(
        self,
    ) -> None:
        events = _synthetic_pack_topology(
            include_write_pack=False,
            prepare_pack_kill=True,
        )
        evidence = _pack_trace_evidence(events)
        self.assertFalse(
            any(event.get("label") == "write-pack-file" for event in events)
        )
        self.assertEqual(
            _classify_pack_cleanup(
                evidence,
                raw_cleanup_errno=None,
            ),
            _RACE_EXERCISED,
        )

    def test_pack_classifier_shape_d_repository_setup_kill_is_race_exercised(
        self,
    ) -> None:
        events = _synthetic_pack_topology(
            include_write_pack=False,
            repository_setup_kill=True,
        )
        evidence = _pack_trace_evidence(events)
        self.assertFalse(
            any(
                event.get("label") in {"write-pack-file", "prepare-pack"}
                for event in events
            )
        )
        self.assertEqual(
            _classify_pack_cleanup(
                evidence,
                raw_cleanup_errno=None,
            ),
            _RACE_EXERCISED,
        )

    def test_pack_classifier_shape_e_absent_pack_child_is_no_pack_child(
        self,
    ) -> None:
        events = _synthetic_pack_topology(
            include_write_pack=False,
            no_pack_child=True,
        )
        evidence = _pack_trace_evidence(events, timed_out=True)
        self.assertTrue(evidence.pack_child_absent)
        self.assertFalse(evidence.complete)
        self.assertIsNone(evidence.child_sid)
        self.assertEqual(
            _classify_pack_cleanup(
                evidence,
                raw_cleanup_errno=None,
            ),
            _NO_PACK_CHILD,
        )

    def test_absent_pack_child_never_masks_a_raised_cleanup_errno(self) -> None:
        # A raised rmtree errno is direct shape-A race evidence.  The absent
        # pack child is the WEAKER signal, so it must not shadow the stronger
        # one: the same trace classifies NO_PACK_CHILD without an errno and
        # RACE_EXERCISED with one.
        events = _synthetic_pack_topology(
            include_write_pack=False,
            no_pack_child=True,
        )
        evidence = _pack_trace_evidence(events, timed_out=True)
        self.assertTrue(evidence.pack_child_absent)
        self.assertEqual(
            _classify_pack_cleanup(evidence, raw_cleanup_errno=None),
            _NO_PACK_CHILD,
        )
        self.assertEqual(
            _CLEANUP_RACE_ERRNOS,
            frozenset({errno.ENOTEMPTY, errno.ENOENT}),
        )
        for raised_errno in _CLEANUP_RACE_ERRNOS:
            with self.subTest(errno=raised_errno):
                self.assertEqual(
                    _classify_pack_cleanup(
                        evidence,
                        raw_cleanup_errno=raised_errno,
                    ),
                    _RACE_EXERCISED,
                )

    def test_absent_pack_child_evidence_requires_a_completed_loose_objects_task(
        self,
    ) -> None:
        events = _synthetic_pack_topology(
            include_write_pack=False,
            no_pack_child=True,
        )
        maintenance_sid = "initiator/maintenance"
        removals = (
            (
                "missing loose-objects region_leave",
                lambda event: (
                    event.get("sid") == maintenance_sid
                    and event.get("event") == "region_leave"
                    and event.get("category") == "maintenance"
                    and event.get("label") == "loose-objects"
                ),
            ),
            (
                "missing prune-packed child_exit",
                lambda event: (
                    event.get("sid") == maintenance_sid
                    and event.get("event") == "child_exit"
                    and event.get("code") == 0
                ),
            ),
            (
                "missing maintenance terminal",
                lambda event: (
                    event.get("sid") == maintenance_sid
                    and event.get("event") in _PACK_TERMINAL_EVENTS
                ),
            ),
        )
        for description, should_remove in removals:
            with self.subTest(description):
                incomplete_events = tuple(
                    event for event in events if not should_remove(event)
                )
                evidence = _pack_trace_evidence(incomplete_events)
                self.assertFalse(evidence.pack_child_absent)
                self.assertEqual(
                    _classify_pack_cleanup(
                        evidence,
                        raw_cleanup_errno=None,
                    ),
                    _TRACE_INCOMPLETE,
                )

    def test_pack_classifier_clean_without_write_or_prepare_kill_is_trace_incomplete(
        self,
    ) -> None:
        events = _synthetic_pack_topology(include_write_pack=False)
        evidence = _pack_trace_evidence(events)
        self.assertEqual(
            _classify_pack_cleanup(
                evidence,
                raw_cleanup_errno=None,
            ),
            _TRACE_INCOMPLETE,
        )

    def test_pack_child_killed_during_prepare_discriminates_terminal_shapes(
        self,
    ) -> None:
        shape_b_events = _synthetic_pack_topology()
        shape_c_events = _synthetic_pack_topology(
            include_write_pack=False,
            prepare_pack_kill=True,
        )
        negative_events = _synthetic_pack_topology(include_write_pack=False)
        child_sid = "initiator/maintenance/pack-child"
        self.assertFalse(
            _pack_child_killed_during_prepare(shape_b_events, child_sid)
        )
        self.assertTrue(
            _pack_child_killed_during_prepare(shape_c_events, child_sid)
        )
        self.assertFalse(
            _pack_child_killed_during_prepare(negative_events, child_sid)
        )

    def test_pack_child_failed_repository_setup_discriminates_terminal_shapes(
        self,
    ) -> None:
        shape_b_events = _synthetic_pack_topology()
        shape_c_events = _synthetic_pack_topology(
            include_write_pack=False,
            prepare_pack_kill=True,
        )
        shape_d_events = _synthetic_pack_topology(
            include_write_pack=False,
            repository_setup_kill=True,
        )
        negative_events = _synthetic_pack_topology(include_write_pack=False)
        child_sid = "initiator/maintenance/pack-child"
        self.assertTrue(
            _pack_child_failed_repository_setup(shape_d_events, child_sid)
        )
        self.assertFalse(
            _pack_child_failed_repository_setup(shape_b_events, child_sid)
        )
        self.assertFalse(
            _pack_child_failed_repository_setup(shape_c_events, child_sid)
        )
        self.assertFalse(
            _pack_child_failed_repository_setup(negative_events, child_sid)
        )
        self.assertFalse(
            _pack_child_killed_during_prepare(shape_d_events, child_sid)
        )

    def test_repository_setup_kill_negative_is_load_bearing(self) -> None:
        events = _synthetic_pack_topology(include_write_pack=False)
        evidence = _pack_trace_evidence(events)
        self.assertEqual(
            _classify_pack_cleanup(evidence, raw_cleanup_errno=None),
            _TRACE_INCOMPLETE,
        )
        # This proves regression #2's negative cases are load-bearing.
        with mock.patch(
            f"{__name__}._pack_child_failed_repository_setup",
            return_value=True,
        ):
            self.assertEqual(
                _classify_pack_cleanup(evidence, raw_cleanup_errno=None),
                _RACE_EXERCISED,
            )

    def test_prepare_pack_kill_negative_is_load_bearing(self) -> None:
        events = _synthetic_pack_topology(include_write_pack=False)
        evidence = _pack_trace_evidence(events)
        self.assertEqual(
            _classify_pack_cleanup(evidence, raw_cleanup_errno=None),
            _TRACE_INCOMPLETE,
        )
        # This proves the existing shape-C negative is load-bearing too.
        with mock.patch(
            f"{__name__}._pack_child_killed_during_prepare",
            return_value=True,
        ):
            self.assertEqual(
                _classify_pack_cleanup(evidence, raw_cleanup_errno=None),
                _RACE_EXERCISED,
            )

    def test_trace_reader_retries_incomplete_final_record(self) -> None:
        with tempfile.TemporaryDirectory(prefix="joulewise-trace-reader-") as root:
            trace = Path(root) / "trace.jsonl"
            first = {"event": "version", "sid": "parent"}
            second = {"event": "start", "sid": "parent/child"}
            first_record = json.dumps(first, separators=(",", ":")).encode("utf-8")
            second_record = json.dumps(second, separators=(",", ":")).encode("utf-8")
            split_at = len(second_record) // 2
            trace.write_bytes(first_record + b"\n" + second_record[:split_at])

            events, incomplete = _read_complete_trace_events(trace)
            self.assertEqual(events, (first,))
            self.assertTrue(incomplete)

            with trace.open("ab") as stream:
                stream.write(second_record[split_at:] + b"\n")
            events, incomplete = _read_complete_trace_events(trace)
            self.assertEqual(events, (first, second))
            self.assertFalse(incomplete)

    def test_pack_classifier_shape_a_cleanup_errno_is_race_exercised(
        self,
    ) -> None:
        # Keep the write-pack overlap in this shape-A input: the errno branch
        # must short-circuit to RACE_EXERCISED *before* interval analysis, and
        # a topology with no write-pack region would not exercise that.
        events = _synthetic_pack_topology()
        evidence = _pack_trace_evidence(events)
        self.assertFalse(any(event.get("event") == "child_exit" for event in events))
        self.assertEqual(
            _classify_pack_cleanup(
                evidence,
                raw_cleanup_errno=errno.ENOTEMPTY,
            ),
            _RACE_EXERCISED,
        )

    def test_cleanup_retry_is_diagnostic_fatal_after_best_effort_removal(self) -> None:
        sandbox = WitnessSandbox()
        sandbox.repo.mkdir()
        residual = sandbox.repo / ".git" / "objects" / "aa"
        residual.mkdir(parents=True)
        (residual / "object").write_bytes(b"race")
        real_rmtree = shutil.rmtree
        attempts = 0

        def injected_rmtree(path):
            nonlocal attempts
            attempts += 1
            if attempts <= len(WitnessSandbox._CLEANUP_BACKOFF_S):
                raise OSError(errno.ENOTEMPTY, "Directory not empty", residual)
            return real_rmtree(path)

        started = time.monotonic()
        with (
            mock.patch.object(shutil, "rmtree", side_effect=injected_rmtree),
            mock.patch.object(time, "sleep") as requested_sleep,
            mock.patch.object(
                sandbox,
                "_residual_writers",
                return_value=("pid=4242 command=git",),
            ),
            self.assertRaisesRegex(
                AssertionError,
                r"diagnostic-fatal.*residual_path=.*objects/aa; "
                r"writer=pid=4242 command=git; best_effort_removed=True",
            ),
        ):
            sandbox.close()
        elapsed = time.monotonic() - started
        self.assertEqual(attempts, 5)
        self.assertEqual(len(sandbox.cleanup_diagnostics), 4)
        self.assertTrue(
            all(
                "repo/.git/objects/aa/object" in diagnostic.residual_snapshot
                for diagnostic in sandbox.cleanup_diagnostics
            )
        )
        self.assertFalse(sandbox.root.exists())
        self.assertTrue(sandbox.closed)
        self.assertEqual(
            requested_sleep.call_args_list,
            [mock.call(delay) for delay in WitnessSandbox._CLEANUP_BACKOFF_S],
        )
        self.assertEqual(requested_sleep.call_count, 4)
        print(
            f"P1_RETRY_ATTEMPTS={attempts} "
            f"BACKOFF_REQUESTS={tuple(call.args[0] for call in requested_sleep.call_args_list)} "
            f"ELAPSED_S={elapsed:.6f} DIAGNOSTIC_FATAL=1",
            flush=True,
        )

        outside = WitnessSandbox()
        outside.repo.mkdir()
        with mock.patch.object(
            shutil,
            "rmtree",
            side_effect=OSError(errno.ENOTEMPTY, "Directory not empty", "/tmp/not-owned"),
        ) as refused_retry:
            with self.assertRaises(OSError):
                outside.close()
        refused_retry.assert_called_once()
        real_rmtree(outside.root)

    def test_forced_auto_maintenance_mutation_reproduces_cleanup_race(self) -> None:
        sandbox = WitnessSandbox()
        raw_enotempty: OSError | None = None
        cleanup_diagnostic: AssertionError | None = None
        classifications = {
            _RACE_EXERCISED: 0,
            _NO_RACE_PRE_WRITE: 0,
            _TRACE_INCOMPLETE: 0,
            _NO_PACK_CHILD: 0,
        }

        def report_classifications() -> None:
            print(
                f"RACE_EXERCISED={classifications[_RACE_EXERCISED]} "
                f"NO_RACE_PRE_WRITE={classifications[_NO_RACE_PRE_WRITE]} "
                f"TRACE_INCOMPLETE={classifications[_TRACE_INCOMPLETE]} "
                f"NO_PACK_CHILD={classifications[_NO_PACK_CHILD]}",
                flush=True,
            )

        self.addCleanup(report_classifications)
        try:
            self._configure_fixture_repo(sandbox)
            global_config = sandbox.root / "aggressive-global.gitconfig"
            for key, value in (
                ("maintenance.auto", "true"),
                ("maintenance.autoDetach", "true"),
                ("maintenance.strategy", "incremental"),
                ("maintenance.gc.enabled", "false"),
                ("maintenance.loose-objects.enabled", "true"),
                ("maintenance.incremental-repack.enabled", "true"),
                ("maintenance.loose-objects.auto", "1"),
                ("gc.auto", "1"),
                ("gc.autoDetach", "true"),
            ):
                subprocess.run(
                    ["git", "config", "-f", str(global_config), key, value],
                    check=True,
                )
            execution_env = dict(os.environ)
            execution_env["GIT_CONFIG_GLOBAL"] = str(global_config)

            for index in range(1500):
                (sandbox.repo / f"controlled-{index}").write_text(
                    str(index), encoding="utf-8"
                )
            controlled_trace = sandbox.root / "controlled-trace.jsonl"
            controlled_env = execution_env | {"GIT_TRACE2_EVENT": str(controlled_trace)}
            self._git(sandbox.repo, "add", ".", env=controlled_env)
            self._git(
                sandbox.repo,
                "commit",
                "-qm",
                "maintenance-controlled",
                env=controlled_env,
            )
            controlled_events = [
                json.loads(line)
                for line in controlled_trace.read_text(encoding="utf-8").splitlines()
            ]
            self.assertFalse(
                any(
                    event.get("event") == "child_start"
                    and "maintenance" in event.get("argv", ())
                    for event in controlled_events
                )
            )

            # Required mutation: remove exactly the local controls.  The same
            # aggressive global settings must now launch detached maintenance.
            for key, _value in GIT_MAINTENANCE_CONTROLS:
                self._git(sandbox.repo, "config", "--local", "--unset-all", key)
            (sandbox.repo / "mutation").write_text("race", encoding="utf-8")
            with tempfile.TemporaryDirectory(
                prefix="joulewise-maintenance-trace-"
            ) as trace_tmp:
                mutation_trace = Path(trace_tmp) / "mutation-trace.jsonl"
                mutation_env = execution_env | {
                    "GIT_TRACE2_EVENT": str(mutation_trace)
                }
                self._git(sandbox.repo, "add", ".", env=mutation_env)
                self._git(
                    sandbox.repo,
                    "commit",
                    "-qm",
                    "maintenance-control-removal-mutation",
                    env=mutation_env,
                )
                # The target mutation is the immediate raw teardown attempted
                # as soon as the commit returns, before trace parsing adds
                # enough delay for the detached object writer to disappear.
                try:
                    shutil.rmtree(sandbox.root)
                except OSError as exc:
                    raw_enotempty = exc
                pack_evidence = _wait_for_pack_terminal(mutation_trace)
                mutation_events = pack_evidence.events
                if not pack_evidence.pack_child_absent:
                    self.assertTrue(
                        pack_evidence.complete,
                        mutation_events[-20:],
                    )
                    self.assertIsNotNone(pack_evidence.maintenance_sid)
                    self.assertIsNotNone(pack_evidence.maintenance_terminal_event)
                    self.assertIsNotNone(pack_evidence.child_sid)
                    self.assertIsNotNone(pack_evidence.terminal_event)
            detached_starts = [
                event
                for event in mutation_events
                if event.get("event") == "child_start"
                and event.get("argv", ())[:2] == ["git", "maintenance"]
                and "--detach" in event.get("argv", ())
            ]
            self.assertTrue(detached_starts, mutation_events[-20:])
        finally:
            if sandbox.root.exists():
                try:
                    sandbox.close()
                except AssertionError as exc:
                    cleanup_diagnostic = exc
                    if sandbox.root.exists():
                        raise
            else:
                sandbox.closed = True
        if raw_enotempty is not None:
            # Detached Git maintenance can remove an object-store child after
            # rmtree has enumerated it.  Python 3.11 reports that stale child
            # lookup as ENOENT; the same teardown race can instead leave a
            # child behind and report ENOTEMPTY.  This holds whether or not the
            # pack child was ever spawned, so it is never skipped.
            self.assertIn(raw_enotempty.errno, _CLEANUP_RACE_ERRNOS)
        elif not pack_evidence.pack_child_absent:
            self.assertTrue(
                any(
                    event.get("sid") == pack_evidence.child_sid
                    and event.get("event") == "region_enter"
                    and event.get("category") == "pack-objects"
                    and event.get("label") == "write-pack-file"
                    for event in mutation_events
                )
                or _pack_child_killed_during_prepare(
                    mutation_events,
                    pack_evidence.child_sid,
                )
                or _pack_child_failed_repository_setup(
                    mutation_events,
                    pack_evidence.child_sid,
                ),
                mutation_events[-20:],
            )
        classification = _classify_pack_cleanup(
            pack_evidence,
            raw_cleanup_errno=(
                raw_enotempty.errno if raw_enotempty is not None else None
            ),
        )
        classifications[classification] += 1
        self.assertEqual(sum(classifications.values()), 1)
        self.assertEqual(
            classifications[_TRACE_INCOMPLETE],
            0,
            mutation_events[-20:],
        )
        self.assertEqual(
            classifications[_RACE_EXERCISED]
            + classifications[_NO_RACE_PRE_WRITE]
            + classifications[_NO_PACK_CHILD],
            1,
        )
        self.assertFalse(sandbox.root.exists())
        print(
            f"RAW_CLEANUP_ERRNO={getattr(raw_enotempty, 'errno', 0)} "
            f"FATAL_RETRY_DIAGNOSTIC={int(cleanup_diagnostic is not None)} "
            f"CONTROLS_MUTATION={classification}",
            flush=True,
        )

    def test_process_ownership_cycles_reach_esrch_and_empty_registry(self) -> None:
        cycles = int(os.environ.get("JW_CALEXITS_OWNERSHIP_CYCLES", "4"))
        self.assertGreater(cycles, 0)
        timeout_cycles = 0
        exception_cycles = 0
        for index in range(cycles):
            sandbox = WitnessSandbox()
            sandbox.repo.mkdir()
            ready = sandbox.root / "ready.json"
            entry_point = sandbox.repo / "ownership_cycle.py"
            entry_point.write_text(
                "\n".join(
                    (
                        "import json, os, signal, subprocess, sys, time",
                        "from pathlib import Path",
                        "child = subprocess.Popen([sys.executable, '-c', "
                        "'import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(60)'])",
                        f"ready = Path({str(ready)!r})",
                        "temporary = ready.with_name(f'.{ready.name}.{os.getpid()}.tmp')",
                        "with temporary.open('w', encoding='utf-8') as stream:",
                        "    stream.write(json.dumps({'parent': os.getpid(), 'child': child.pid}, sort_keys=True))",
                        "    stream.flush()",
                        "    os.fsync(stream.fileno())",
                        "os.replace(temporary, ready)",
                        "print('READY', flush=True)",
                        "time.sleep(60)",
                    )
                )
                + "\n",
                encoding="utf-8",
            )
            process = sandbox.runner.start_owned(
                [sys.executable, entry_point],
                cwd=sandbox.repo,
                env=_fresh_cli_env(),
                label=f"ownership-cycle-{index}",
            )

            def ready_identities() -> dict[str, int] | None:
                try:
                    payload = json.loads(ready.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    return None
                if (
                    not isinstance(payload, dict)
                    or set(payload) != {"parent", "child"}
                    or any(
                        not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0
                        for pid in payload.values()
                    )
                ):
                    return None
                return payload

            identities = _wait_for_semantic_readiness(
                ready_identities,
                process=process,
                description="parseable ownership identity",
                teardown=sandbox.close,
            )
            assert isinstance(identities, dict)
            if index % 2 == 0:
                try:
                    with self.assertRaises(subprocess.TimeoutExpired):
                        process.wait(timeout=0.05)
                    timeout_cycles += 1
                finally:
                    sandbox.close()
            else:
                _wait_for_exact_stdout_line(
                    process,
                    "READY",
                    description="ownership holder",
                    teardown=sandbox.close,
                )
                try:
                    raise RuntimeError("injected owner exception")
                except RuntimeError:
                    exception_cycles += 1
                finally:
                    sandbox.close()
            sandbox.close()
            self.assertIsNotNone(process.poll())
        self.assertEqual(owned_process_group_survivors(), ())
        print(
            f"P2_OWNERSHIP_CYCLES={cycles} TIMEOUTS={timeout_cycles} "
            f"EXCEPTIONS={exception_cycles} DIRECT_REAPED={cycles} REGISTRY_EMPTY=1"
        )

    def _run_event_fixture(self, stop_s: float) -> dict:
        sandbox = WitnessSandbox()
        try:
            custody = sandbox.root / "capture"
            (custody / "raw").mkdir(parents=True)
            origin = 1700000000.0
            events = (
                (origin + 2.0, "sampling_started"),
                (origin + 3.0, "pulse_command_on"),
                (origin + 4.0, "pulse_command_off"),
                (origin + 5.5, "pulse_command_on"),
                (origin + 6.5, "pulse_command_off"),
                (origin + 8.0, "sampling_stopped"),
            )
            events_path = custody / "events.jsonl"

            def event_record(sequence: int, event: tuple[float, str]) -> str:
                timestamp, event_type = event
                return (
                    json.dumps(
                        {
                            "timestamp_s": timestamp,
                            "event_type": event_type,
                            "test_protocol_sequence": sequence,
                        },
                        sort_keys=True,
                    )
                    + "\n"
                )

            events_path.write_text(
                "".join(
                    event_record(sequence, event)
                    for sequence, event in enumerate(events[:-1], start=1)
                ),
                encoding="utf-8",
            )
            capture = custody / "raw" / "powermetrics.plist"
            result_path = sandbox.root / "result.json"
            ack_path = sandbox.root / "sampler-progress.jsonl"
            env = _fresh_cli_env() | {
                "JW_FAKE_SAMPLER_MODE": "normal",
                "JW_FAKE_HW_MODEL": "Mac15,9",
                "JW_FAKE_OS_BUILD": "25F84",
                "JW_FAKE_TIME_ORIGIN": str(origin),
                "JW_FAKE_TIME_SCALE": "1",
                "JW_FAKE_INITIAL_ENDPOINT": str(origin),
                "JW_FAKE_SAMPLER_RESULT_PATH": str(result_path),
                "JW_FAKE_SAMPLER_ACK_PATH": str(ack_path),
            }
            process = sandbox.runner.start_owned(
                [sys.executable, FIXTURE_ROOT / "fake_sampler.py", "-o", capture],
                cwd=sandbox.root,
                env=env,
                label=f"event-fixture-stop-{stop_s}",
            )

            def complete_capture_records() -> int | None:
                try:
                    raw = capture.read_bytes()
                except OSError:
                    return None
                if not raw.startswith(b'<?xml version="1.0"') or b"\0" not in raw:
                    return None
                return len(raw.split(b"\0"))

            _wait_for_semantic_readiness(
                complete_capture_records,
                process=process,
                description="event fixture complete capture records",
                teardown=sandbox.close,
            )

            def acknowledged(sequence: int) -> Callable[[], int | None]:
                def predicate() -> int | None:
                    try:
                        lines = ack_path.read_text(encoding="utf-8").splitlines()
                    except OSError:
                        return None
                    try:
                        records = [json.loads(line) for line in lines]
                    except json.JSONDecodeError:
                        return None
                    return (
                        sequence
                        if any(
                            record.get("sequence") == sequence
                            for record in records
                            if isinstance(record, dict)
                        )
                        else None
                    )

                return predicate

            _wait_for_semantic_readiness(
                acknowledged(len(events) - 1),
                process=process,
                description="event fixture initial progress acknowledgement",
                teardown=sandbox.close,
            )
            if stop_s:
                os.killpg(process.pid, signal.SIGSTOP)
                time.sleep(stop_s)
                os.killpg(process.pid, signal.SIGCONT)
            with events_path.open("a", encoding="utf-8") as stream:
                stream.write(event_record(len(events), events[-1]))
                stream.flush()
                os.fsync(stream.fileno())
            _wait_for_semantic_readiness(
                acknowledged(len(events)),
                process=process,
                description="event fixture resumed progress acknowledgement",
                teardown=sandbox.close,
            )
            os.killpg(process.pid, signal.SIGTERM)
            process.communicate(timeout=2.0)
            # The process exited normally; runner close drops its ESRCH entry.
            sandbox.runner.close()
            payload = json.loads(result_path.read_text(encoding="utf-8"))
            self.assertLessEqual(payload["record_count"], 2 + 96 * 4)
            self.assertLess(payload["capture_bytes"], 5_000_000)
            return payload
        finally:
            sandbox.close()

    def test_event_fixture_is_sigstop_invariant_and_wall_mutation_fails(self) -> None:
        durations = tuple(
            float(value)
            for value in os.environ.get(
                "JW_CALEXITS_SIGSTOP_SECONDS", "0,0.01,0.03"
            ).split(",")
        )
        results = [self._run_event_fixture(duration) for duration in durations]
        identities = {
            (
                result["record_count"],
                result["capture_sha256"],
                result["capture_bytes"],
                result["result"],
            )
            for result in results
        }
        self.assertEqual(len(identities), 1)

        # The rejected wall-derived generator is retained only as a mutation:
        # suspension changes its horizon, so the identity predicate fails.
        mutation_payloads = []
        for suspension in (0.0, 0.05):
            sandbox = WitnessSandbox()
            try:
                sandbox.repo.mkdir()
                sampler = _install_wall_derived_sampler_mutation(sandbox.repo)
                custody = sandbox.repo / "mutation" / "attempt"
                (custody / "raw").mkdir(parents=True)
                (custody / "events.jsonl").write_text("", encoding="utf-8")
                capture = custody / "raw" / "powermetrics.plist"
                env = _fresh_cli_env() | {
                    "JW_FAKE_SAMPLER_MODE": "normal",
                    "JW_FAKE_HW_MODEL": "Mac15,9",
                    "JW_FAKE_OS_BUILD": "25F84",
                    "JW_FAKE_TIME_ORIGIN": str(1700000000.0),
                    "JW_FAKE_TIME_SCALE": "0.025",
                    "JW_FAKE_SAMPLER_ELAPSED_NS": "200000",
                }
                process = sandbox.runner.start_owned(
                    [sampler, "-o", capture],
                    cwd=sandbox.repo,
                    env=env,
                    label="wall-derived-mutation",
                )

                def capture_record_count() -> int | None:
                    try:
                        raw = capture.read_bytes()
                    except OSError:
                        return None
                    if not raw.startswith(b'<?xml version="1.0"'):
                        return None
                    return len(raw.split(b"\0"))

                initial_count = _wait_for_semantic_readiness(
                    capture_record_count,
                    process=process,
                    description="wall mutation initial capture progress",
                    teardown=sandbox.close,
                )
                assert isinstance(initial_count, int)
                if suspension:
                    os.killpg(process.pid, signal.SIGSTOP)
                    time.sleep(suspension)
                    os.killpg(process.pid, signal.SIGCONT)
                _wait_for_semantic_readiness(
                    lambda: (
                        count
                        if (
                            (count := capture_record_count()) is not None
                            and count > initial_count
                        )
                        else None
                    ),
                    process=process,
                    description="wall mutation resumed capture progress",
                    teardown=sandbox.close,
                )
                os.killpg(process.pid, signal.SIGTERM)
                process.communicate(timeout=5.0)
                raw = capture.read_bytes()
                mutation_payloads.append(
                    (len(raw.split(b"\0")), hashlib.sha256(raw).hexdigest())
                )
            finally:
                sandbox.close()
        self.assertNotEqual(mutation_payloads[0], mutation_payloads[1])
        print(
            f"P3_SIGSTOP_RUNS={len(durations)} IDENTITY=PASS "
            "WALL_MUTATION=FAILS_IDENTITY",
            flush=True,
        )

    @staticmethod
    def _acknowledged_sequences(ack_path: Path) -> frozenset[int]:
        """Sequences the fixture has acknowledged so far, torn tail tolerated."""

        try:
            lines = ack_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return frozenset()
        sequences: set[int] = set()
        for line in lines:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                # A partially written trailing ack; the next poll re-reads the
                # whole file, exactly as the production ack reader does.
                continue
            sequence = row.get("sequence") if isinstance(row, dict) else None
            if isinstance(sequence, int) and not isinstance(sequence, bool):
                sequences.add(sequence)
        return frozenset(sequences)

    def _start_acknowledging_fixture(
        self,
        sandbox: WitnessSandbox,
        *,
        label: str,
        read_observation_path: Path | None = None,
    ) -> tuple[subprocess.Popen[str], Path, Path, float]:
        """Start the event-driven fixture on an empty event file, past ready."""

        custody = sandbox.root / label
        (custody / "raw").mkdir(parents=True)
        events_path = custody / "events.jsonl"
        events_path.write_text("", encoding="utf-8")
        capture = custody / "raw" / "powermetrics.plist"
        ack_path = sandbox.root / f"{label}-acks.jsonl"
        origin = 1700000000.0
        env = _fresh_cli_env() | {
            "JW_FAKE_SAMPLER_MODE": "normal",
            "JW_FAKE_HW_MODEL": "Mac15,9",
            "JW_FAKE_OS_BUILD": "25F84",
            "JW_FAKE_TIME_ORIGIN": str(origin),
            "JW_FAKE_TIME_SCALE": "1",
            "JW_FAKE_INITIAL_ENDPOINT": str(origin),
            "JW_FAKE_SAMPLER_ACK_PATH": str(ack_path),
        }
        if read_observation_path is not None:
            env["JW_FAKE_SAMPLER_READ_OBSERVATION_PATH"] = str(read_observation_path)
        process = sandbox.runner.start_owned(
            [sys.executable, FIXTURE_ROOT / "fake_sampler.py", "-o", capture],
            cwd=sandbox.root,
            env=env,
            label=label,
        )
        _wait_for_semantic_readiness(
            lambda: True if 0 in self._acknowledged_sequences(ack_path) else None,
            process=process,
            description=f"{label} sampler_ready acknowledgement",
            timeout_s=30.0,
            teardown=sandbox.close,
        )
        return process, events_path, ack_path, origin

    def test_torn_event_line_keeps_its_acknowledgement(self) -> None:
        """A line appended in two halves must still be seen exactly once.

        The event file is written by one process and read by another, so a
        read can land mid-line.  The fixture used to consume that fragment
        with text-mode ``readline()``: the prefix failed to parse, the suffix
        failed to parse, and the event's acknowledgement was never written --
        wedging the writer's ``await_acknowledgement`` until its stall
        deadline.  Tearing one line deterministically reproduces that loss.
        """

        sandbox = WitnessSandbox()
        try:
            read_observation = sandbox.root / "torn-prefix-read.bin"
            process, events_path, ack_path, origin = (
                self._start_acknowledging_fixture(
                    sandbox, label="torn-event-line",
                    read_observation_path=read_observation,
                )
            )
            line = (
                json.dumps(
                    {
                        "timestamp_s": origin + 2.0,
                        "event_type": "sampling_started",
                        "test_protocol_sequence": 1,
                    },
                    sort_keys=True,
                )
                + "\n"
            ).encode("utf-8")
            split_at = len(line) // 2
            self.assertGreater(split_at, 0)
            with events_path.open("ab", buffering=0) as stream:
                stream.write(line[:split_at])
                os.fsync(stream.fileno())
                # Wait for proof the drain retained this exact torn prefix;
                # a slow host must not make the negative assertion vacuous.
                _wait_for_semantic_readiness(
                    lambda: (
                        True if read_observation.exists()
                        and read_observation.read_bytes() == line[:split_at]
                        else None
                    ),
                    process=process,
                    description="torn event prefix retained after drain",
                    timeout_s=30.0,
                    teardown=sandbox.close,
                )
                self.assertNotIn(
                    1,
                    self._acknowledged_sequences(ack_path),
                    "an incomplete event line must never be acknowledged",
                )
                stream.write(line[split_at:])
                os.fsync(stream.fileno())
            _wait_for_semantic_readiness(
                lambda: True if 1 in self._acknowledged_sequences(ack_path) else None,
                process=process,
                description="torn event line acknowledgement",
                timeout_s=30.0,
                teardown=sandbox.close,
            )
            os.killpg(process.pid, signal.SIGTERM)
            process.communicate(timeout=5.0)
            sandbox.runner.close()
            print("P4_TORN_EVENT_LINE=ACKNOWLEDGED", flush=True)
        finally:
            sandbox.close()

    def test_complete_unparseable_event_line_fails_the_fixture_loudly(self) -> None:
        """A whole line that will not parse is a defect, not a dropped byte."""

        sandbox = WitnessSandbox()
        try:
            process, events_path, _ack_path, _origin = (
                self._start_acknowledging_fixture(
                    sandbox, label="unparseable-event-line"
                )
            )
            with events_path.open("ab", buffering=0) as stream:
                stream.write(b'{"event_type": "sampling_started"\n')
                os.fsync(stream.fileno())
            stdout, stderr = process.communicate(timeout=30.0)
            self.assertNotEqual(
                process.returncode,
                0,
                f"fixture survived an unparseable event line: {stdout}",
            )
            self.assertIn("could not parse a complete event line", stderr)
            sandbox.runner.close()
            print("P4_UNPARSEABLE_EVENT_LINE=FAILS_LOUDLY", flush=True)
        finally:
            sandbox.close()


class SamplerLifecycleHardeningTests(unittest.TestCase):
    def _deterministic_success_capture(self, *, hardened: bool) -> bytes:
        with tempfile.TemporaryDirectory() as tmp:
            custody = Path(tmp) / "attempt"
            (custody / "raw").mkdir(parents=True)
            origin = 1700000000.0
            rows = (
                (origin + 2.0, "sampling_started"),
                (origin + 3.0, "pulse_command_on"),
                (origin + 4.0, "pulse_command_off"),
                (origin + 5.5, "pulse_command_on"),
                (origin + 6.5, "pulse_command_off"),
                (origin + 8.0, "sampling_stopped"),
            )
            (custody / "events.jsonl").write_text(
                "".join(
                    json.dumps({"timestamp_s": stamp, "event_type": event}, sort_keys=True)
                    + "\n"
                    for stamp, event in rows
                ),
                encoding="utf-8",
            )
            capture = custody / "raw" / "powermetrics.plist"
            command = [sys.executable, str(FIXTURE_ROOT / "fake_sampler.py"), "-o", str(capture)]
            env = _fresh_cli_env() | {
                "JW_FAKE_SAMPLER_MODE": "normal",
                "JW_FAKE_HW_MODEL": "Mac15,9",
                "JW_FAKE_OS_BUILD": "25F84",
                "JW_FAKE_TIME_ORIGIN": str(origin),
                "JW_FAKE_TIME_SCALE": "1",
                "JW_FAKE_INITIAL_ENDPOINT": str(origin),
            }

            def wait_for_complete_capture() -> None:
                deadline = time.monotonic() + 2.0
                while True:
                    try:
                        records = len(capture.read_bytes().split(b"\0"))
                    except OSError:
                        records = 0
                    if records >= 258:
                        return
                    if time.monotonic() >= deadline:
                        self.fail(f"deterministic capture stalled at {records} records")
                    time.sleep(0.001)

            if hardened:
                with mock.patch.dict(os.environ, env, clear=True):
                    with validation_script._sampler_lifetime(command) as process:
                        wait_for_complete_capture()
                        validation_script._terminate_powermetrics(process)
            else:
                process = subprocess.Popen(
                    command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    env=env,
                )
                wait_for_complete_capture()
                process.terminate()
                process.communicate(timeout=2.0)
            return capture.read_bytes()

    def test_success_capture_is_byte_identical_to_legacy_termination(self) -> None:
        legacy = self._deterministic_success_capture(hardened=False)
        hardened = self._deterministic_success_capture(hardened=True)
        self.assertEqual(hardened, legacy)
        print(
            f"F4_SUCCESS_CAPTURE_BYTES={len(hardened)} "
            f"SHA256={hashlib.sha256(hardened).hexdigest()} BYTE_IDENTICAL=1",
            flush=True,
        )

    def test_stubborn_direct_child_is_killed_and_reaped_on_every_exit_path(self) -> None:
        exit_paths = ("normal", "return", "exception")
        for exit_path in exit_paths:
            with self.subTest(exit_path=exit_path):
                with tempfile.TemporaryDirectory() as tmp:
                    ready_path = Path(tmp) / "ready"
                    command = [
                        sys.executable,
                        "-c",
                        (
                            "import os,signal,sys,time; from pathlib import Path; "
                            "signal.signal(signal.SIGTERM,signal.SIG_IGN); "
                            "ready=Path(sys.argv[1]); temporary=ready.with_name('.ready.tmp'); "
                            "stream=temporary.open('w'); stream.write('ready'); "
                            "stream.flush(); os.fsync(stream.fileno()); stream.close(); "
                            "os.replace(temporary,ready); "
                            "time.sleep(60)"
                        ),
                        str(ready_path),
                    ]
                    process = None
                    raised = False

                    def exercise_exit_path() -> subprocess.Popen:
                        nonlocal process
                        with validation_script._sampler_lifetime(command) as process:
                            def exact_ready_marker() -> str | None:
                                try:
                                    content = ready_path.read_text(encoding="utf-8")
                                except OSError:
                                    return None
                                return content if content == "ready" else None

                            _wait_for_semantic_readiness(
                                exact_ready_marker,
                                process=process,
                                description="stubborn direct-child marker",
                                teardown=lambda: validation_script._terminate_powermetrics(
                                    process
                                ),
                            )
                            if exit_path == "return":
                                return process
                            if exit_path == "exception":
                                raise RuntimeError("injected after sampler Popen")
                        return process

                    try:
                        with mock.patch.object(
                            validation_script,
                            "SAMPLER_TERMINATE_TIMEOUT_S",
                            0.05,
                        ):
                            process = exercise_exit_path()
                    except RuntimeError as exc:
                        if str(exc) != "injected after sampler Popen":
                            raise
                        raised = True
                    self.assertEqual(raised, exit_path == "exception")
                    assert process is not None
                    self.assertEqual(process.returncode, -signal.SIGKILL)
                    self.assertIsNotNone(process.poll())
        print(
            "F4_STUBBORN_EXIT_PATHS=3 DIRECT_SIGKILL=3 DIRECT_REAPED=3",
            flush=True,
        )

    def test_detached_grandchild_is_reported_by_post_teardown_census(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity_path = root / "sampler.identity.json"
            detached_sampler = root / "powermetrics_detached_sampler.py"
            detached_sampler.write_text(
                "import fcntl,json,os,signal,sys,time\n"
                "from pathlib import Path\n"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN)\n"
                "identity_path=Path(sys.argv[1])\n"
                "stream=identity_path.open('x+',encoding='utf-8')\n"
                "fcntl.flock(stream.fileno(),fcntl.LOCK_EX)\n"
                "identity={\n"
                " 'pid':os.getpid(),\n"
                " 'start_token':f'{time.monotonic_ns()}-{os.getpid()}',\n"
                " 'executable':str(Path(sys.executable).resolve()),\n"
                " 'argv':sys.argv,\n"
                "}\n"
                "stream.write(json.dumps(identity,sort_keys=True)+'\\n')\n"
                "stream.flush(); os.fsync(stream.fileno())\n"
                "time.sleep(60)\n",
                encoding="utf-8",
            )
            command = [
                sys.executable,
                "-c",
                (
                    "import signal,subprocess,sys,time; "
                    "signal.signal(signal.SIGTERM,signal.SIG_IGN); "
                    "subprocess.Popen([sys.executable,sys.argv[1],sys.argv[2]],"
                    "start_new_session=True); "
                    "time.sleep(60)"
                ),
                str(detached_sampler),
                str(identity_path),
            ]
            process = None
            detached_identity: DetachedProcessIdentity | None = None
            reported_events: list[tuple[str, dict]] = []
            stderr = io.StringIO()

            def mocked_census(args, **_kwargs):
                assert detached_identity is not None
                return subprocess.CompletedProcess(
                    args,
                    0,
                    stdout=(
                        f"{detached_identity.pid} Python "
                        f"{detached_identity.executable} "
                        f"{' '.join(detached_identity.argv)}\n"
                    ),
                )

            try:
                with mock.patch.object(
                    validation_script,
                    "SAMPLER_TERMINATE_TIMEOUT_S",
                    0.05,
                ), mock.patch.object(
                    validation_script.subprocess,
                    "run",
                    side_effect=mocked_census,
                ), mock.patch.object(validation_script.sys, "stderr", stderr):
                    with validation_script._sampler_lifetime(
                        command,
                        event_reporter=lambda event, metadata: reported_events.append(
                            (event, metadata)
                        ),
                    ) as process:
                        ready = _wait_for_semantic_readiness(
                            lambda: _read_detached_identity(identity_path),
                            process=process,
                            description="detached sampler stable identity",
                            teardown=lambda: validation_script._terminate_powermetrics(
                                process
                            ),
                        )
                        assert isinstance(ready, DetachedProcessIdentity)
                        detached_identity = ready
                        self.assertEqual(
                            detached_identity.executable,
                            str(Path(sys.executable).resolve()),
                        )
                        self.assertEqual(
                            detached_identity.argv,
                            (str(detached_sampler), str(identity_path)),
                        )
                        self.assertTrue(
                            _detached_identity_is_live(
                                identity_path,
                                detached_identity,
                            )
                        )
                assert process is not None
                self.assertEqual(process.returncode, -signal.SIGKILL)
                self.assertIsNotNone(process.poll())
                self.assertEqual(
                    [event for event, _metadata in reported_events],
                    [validation_script.SAMPLER_CENSUS_DIAGNOSTIC],
                )
                findings = reported_events[0][1]["findings"]
                self.assertIn(
                    detached_identity.pid,
                    [finding["pid"] for finding in findings],
                )
                self.assertIn(
                    validation_script.SAMPLER_CENSUS_DIAGNOSTIC,
                    stderr.getvalue(),
                )
            finally:
                if detached_identity is not None and _detached_identity_is_live(
                    identity_path,
                    detached_identity,
                ):
                    try:
                        os.kill(detached_identity.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                if detached_identity is not None:
                    _wait_for_semantic_readiness(
                        lambda: (
                            True
                            if not _detached_identity_is_live(
                                identity_path,
                                detached_identity,
                            )
                            else None
                        ),
                        process=None,
                        description="detached sampler identity gone",
                        timeout_s=2.0,
                    )
        print(
            "F3_DETACHED_TOPOLOGY DIRECT_CHILD_REAPED=1 "
            "DETACHED_GRANDCHILD_CENSUS_REPORTED=1 IDENTITY_GONE=1",
            flush=True,
        )


class PublicGovernedExitWitnessTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        assert_no_owned_fake_sampler_survivors()

    def setUp(self) -> None:
        self.sandbox = WitnessSandbox()
        self.addCleanup(self.sandbox.close)
        self.repo = self.sandbox.repo
        self.public_runner = self.sandbox.runner
        self.preservation_evidence: PreservationEvidence | None = None
        self.public_execution_evidence: list[PublicExecutionEvidence] = []
        self.writer_env_overrides: dict[str, str] = {}
        shutil.copytree(REPO_ROOT / "joulewise", self.repo / "joulewise")
        (self.repo / "scripts").mkdir()
        for name in (
            "recover_calibration_ledger.py",
            "validate_powermetrics_fiducial.py",
            "reserve_calibration_window_bracket.py",
        ):
            shutil.copy2(REPO_ROOT / "scripts" / name, self.repo / "scripts" / name)
        protocol = (
            self.repo
            / "configs"
            / "calibration"
            / "powermetrics_fiducial"
            / "protocol_v3.json"
        )
        protocol.parent.mkdir(parents=True)
        for protocol_name in ("protocol_v2.json", "protocol_v3.json"):
            shutil.copy2(
                REPO_ROOT
                / "configs"
                / "calibration"
                / "powermetrics_fiducial"
                / protocol_name,
                protocol.with_name(protocol_name),
            )
        shutil.copy2(
            REPO_ROOT
            / "configs"
            / "calibration"
            / "calibration_acceptance_d079_v2_n24_25g83_r2.json",
            self.repo
            / "configs"
            / "calibration"
            / "calibration_acceptance_d079_v2_n24_25g83_r2.json",
        )
        _rekey_private_writer_acceptance(self.repo)
        self.pin = self.repo / "configs" / "calibration" / "calibration_ledger_head.json"
        self.pin.parent.mkdir(parents=True, exist_ok=True)
        self.pin.write_text(
            json.dumps(
                {
                    "sequence": 0,
                    "head_digest": GENESIS_DIGEST,
                    "ledger_schema": LEDGER_SCHEMA,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        self.ledger = self.repo / "runs" / "calibration_observation_ledger.jsonl"
        self.ledger.parent.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "config", "user.email", "tests@joulewise.invalid"],
            cwd=self.repo,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "JouleWise tests"],
            cwd=self.repo,
            check=True,
        )
        for key, value in GIT_MAINTENANCE_CONTROLS:
            subprocess.run(
                ["git", "config", "--local", key, value],
                cwd=self.repo,
                check=True,
            )
        # Copied bytecode stays on disk but need not be hashed into every commit.
        exclude = self.repo / ".git" / "info" / "exclude"
        exclude.parent.mkdir(exist_ok=True)
        with exclude.open("a", encoding="utf-8") as stream:
            stream.write("__pycache__/\n")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(["git", "commit", "-qm", "fixture"], cwd=self.repo, check=True)
        self.script = self.repo / "scripts" / "recover_calibration_ledger.py"
        self.reserve_script = (
            self.repo / "scripts" / "reserve_calibration_window_bracket.py"
        )
        self.writer_script = (
            self.repo / "scripts" / "validate_powermetrics_fiducial.py"
        )
        self.fake_sampler = _install_fake_writer_dependencies(self.repo)
        self.epoch = {
            "os_build": "25G83",
            "hardware_model": "Mac15,9",
            "power_policy": "ac_high_power",
            "sampling_interval_ms": 100,
            "estimator_revision": "joint_loss_sublevel_interval_branch_v2",
            "pulse_protocol_id": "powermetrics_pulse_fiducial_v3",
        }
        from joulewise.calibration_ledger import T1_FIELDS

        self.t1 = {field: f"value-{field}" for field in T1_FIELDS}
        self.t1.update(self.epoch)

    @classmethod
    def _execute_witness_case(cls, case: WitnessCase) -> WitnessResult:
        print(f"CASE START {case.code.value}", flush=True)
        witness = cls(methodName="runTest")
        setup_complete = False
        try:
            witness.setUp()
            setup_complete = True
            witness._execute_case(case)
        finally:
            if setup_complete:
                witness.tearDown()
            witness.doCleanups()
        result = WitnessResult(
            code=case.code,
            preservation=witness.preservation_evidence,
            public_executions=tuple(witness.public_execution_evidence),
        )
        print(f"CASE PASS {case.code.value}", flush=True)
        return result

    @classmethod
    def witness_corpus(
        cls,
        *,
        generation_id: int | None = None,
    ) -> WitnessCorpus:
        execute = cls._execute_witness_case
        workers = _witness_workers()
        if workers > 1:
            # The owner still asks case by case; the first request runs them all.
            run_all = functools.cache(
                lambda: _execute_cases_in_processes(WITNESS_CASES, workers)
            )
            execute = lambda case: run_all()[case.code]  # noqa: E731
        return _WITNESS_CORPUS_OWNER.get_or_execute(
            WITNESS_CASES,
            execute,
            expected_generation_id=generation_id,
        )

    @classmethod
    def execute_cases(
        cls,
        codes,
        *,
        corpus_generation_id: int | None = None,
    ) -> set[RefusalCode]:
        selected = set(codes)
        corpus = cls.witness_corpus(generation_id=corpus_generation_id)
        return selected & set(corpus.results)

    def tearDown(self) -> None:
        self.sandbox.close()

    def _start_holder(self, holder_code: str) -> subprocess.Popen[str]:
        return self.public_runner.start_owned(
            [sys.executable, "-c", holder_code],
            cwd=self.repo,
            env=_fresh_cli_env(),
            label="calibration-writer-holder",
        )

    def _terminate_and_reap_holder(
        self,
        holder: subprocess.Popen[str],
        *,
        timeout_s: float = 10.0,
    ) -> None:
        self.public_runner.terminate_owned(holder, timeout_s=timeout_s)
        self.assertIsNotNone(holder.poll())

    def _run(self, *args: str) -> OwnedProcessResult:
        return self.public_runner.run(
            [
                sys.executable,
                str(self.script),
                "--ledger",
                str(self.ledger),
                "--head-pin",
                str(self.pin),
                *args,
            ],
            cwd=self.repo,
            env=_fresh_cli_env(),
        )

    def _run_script(
        self,
        script: Path,
        *args: str,
        env: dict[str, str] | None = None,
        crash_stage: str | None = None,
        authorize_crash: bool = False,
        refusal_code: str | None = None,
        registered_surface: str | None = None,
        durable_postcondition=None,
        progress_probe=None,
        progress_reporter=None,
    ) -> OwnedProcessResult:
        return self.public_runner.run(
            [sys.executable, str(script), *args],
            cwd=self.repo,
            env=env or _fresh_cli_env(),
            crash_stage=crash_stage,
            authorize_crash=authorize_crash,
            refusal_code=refusal_code,
            registered_surface=registered_surface,
            durable_postcondition=durable_postcondition,
            progress_probe=progress_probe,
            progress_reporter=progress_reporter,
        )

    def _run_corrected_script(
        self,
        code: RefusalCode,
        script: Path,
        *args: str,
        env: dict[str, str] | None = None,
        durable_postcondition=None,
        progress_probe=None,
        progress_reporter=None,
    ) -> OwnedProcessResult:
        record = REFUSAL_BY_CODE[code]
        completed = self._run_script(
            script,
            *args,
            env=env,
            refusal_code=code.value,
            registered_surface=record.correction_surface,
            durable_postcondition=durable_postcondition,
            progress_probe=progress_probe,
            progress_reporter=progress_reporter,
        )
        evidence = completed.public_evidence
        self.assertIsNotNone(evidence)
        assert evidence is not None
        self.public_execution_evidence.append(evidence)
        return completed

    def _writer_progress_probe(self, state: dict):
        custody = Path(state["custody_locator"])
        known_events = {
            "sampling_started",
            "warmup_command_on",
            "warmup_command_off",
            "pulse_command_on",
            "pulse_command_off",
            "sampling_stopped",
        }

        def probe() -> AuthenticatedProgress:
            ordinal = 0
            stage = "writer-launched"
            if custody.is_dir():
                ordinal = 1
                stage = "custody-created"
            capture = custody / "raw" / "powermetrics.plist"
            try:
                capture_ready = capture.stat().st_size > 0
            except OSError:
                capture_ready = False
            if capture_ready:
                ordinal = 2
                stage = "sampler-ready"
            events_path = custody / "events.jsonl"
            authenticated_events: list[str] = []
            try:
                for line in events_path.read_text(encoding="utf-8").splitlines():
                    row = json.loads(line)
                    event_type = row.get("event_type")
                    if (
                        event_type in known_events
                        and row.get("phase") == "instrument_validation"
                        and row.get("message") == event_type
                        and isinstance(row.get("timestamp_s"), int | float)
                    ):
                        authenticated_events.append(str(event_type))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                pass
            if authenticated_events:
                ordinal = 100 + len(authenticated_events)
                stage = f"event-{authenticated_events[-1]}-{len(authenticated_events)}"
            if (custody / "instrument_evidence.json").is_file():
                ordinal = 1000
                stage = "instrument-evidence-written"
            if (custody / "manifest.json").is_file():
                ordinal = 1001
                stage = "manifest-written"
            return AuthenticatedProgress(ordinal=ordinal, stage=stage)

        return probe

    def _session_status_postcondition(self, state: dict) -> dict[str, object]:
        completed = self._run(
            "session-status",
            "--session-id",
            state["session_id"],
            "--plan",
            str(state["plan"]),
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout)
        slot = state["slot"]
        return {
            "status_surface": "session-status",
            "session_state": payload["session_state"],
            "abort_reason": payload["abort_reason"],
            "slot": slot,
            "slot_finalized": payload["slots"][slot]["finalized"],
        }

    def _reservation_postcondition(self, state: dict) -> dict[str, object]:
        payload = ledger_module.calibration_session_status(
            self.ledger,
            self.pin,
            session_id=state["session_id"],
            plan_path=state["plan"],
            require_committed_pin=True,
            repo_root=self.repo,
        )
        self.assertEqual(payload["session_state"], "open")
        self.assertFalse(payload["slots"]["pre"]["finalized"])
        return {
            "status": "reserved",
            "session_state": payload["session_state"],
            "pre_finalized": payload["slots"]["pre"]["finalized"],
        }

    def _writer_detector_diagnostic(self, state: dict) -> dict[str, object]:
        evidence_path = Path(state["custody_locator"]) / "instrument_evidence.json"
        try:
            payload = json.loads(evidence_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return {"instrument_evidence": "unavailable"}
        pulses = payload.get("pulses")
        undetected = []
        if isinstance(pulses, list):
            undetected = [
                {
                    "pulse_index": pulse.get("pulse_index"),
                    "reasons": pulse.get("reasons"),
                }
                for pulse in pulses
                if isinstance(pulse, dict) and pulse.get("detected") is not True
            ]
        anchor = payload.get("clock_anchor")
        return {
            "status": payload.get("status"),
            "b_fiducial_s": payload.get("b_fiducial_s"),
            "reasons": payload.get("reasons"),
            "clock_anchor_status": (
                anchor.get("status") if isinstance(anchor, dict) else None
            ),
            "undetected_pulses": undetected,
        }

    def _execute_valid_writer(
        self,
        code: RefusalCode,
        state: dict,
    ) -> OwnedProcessResult:
        completed = self._run_corrected_script(
            code,
            self.writer_script,
            *self._writer_capture_args(state),
            env=self._writer_env(state, mode="normal"),
            durable_postcondition=lambda: self._session_status_postcondition(state),
            progress_probe=self._writer_progress_probe(state),
            progress_reporter=lambda update: print(
                f"CASE STAGE {code.value} {update.ordinal} {update.stage}",
                flush=True,
            ),
        )
        self.assertEqual(
            completed.returncode,
            0,
            f"correction={code.value}\n{completed.stdout}{completed.stderr}\n"
            f"detector={json.dumps(self._writer_detector_diagnostic(state), sort_keys=True)}",
        )
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], "valid")
        evidence = completed.public_evidence
        assert evidence is not None
        self.assertEqual(
            evidence.durable_postcondition["session_state"],
            "open",
            evidence.durable_postcondition,
        )
        self.assertTrue(
            any(
                event.get("event") == "calibration_writer_arm_authorized"
                for event in evidence.structured_events
            )
        )
        self.assertTrue(evidence.durable_postcondition["slot_finalized"])
        return completed

    def _json_payload(
        self, completed: subprocess.CompletedProcess[str] | OwnedProcessResult
    ) -> dict:
        objects = [
            json.loads(line)
            for line in (completed.stdout + "\n" + completed.stderr).splitlines()
            if line.strip().startswith("{")
        ]
        payloads = [
            value
            for value in objects
            if isinstance(value, dict) and ("status" in value or "code" in value)
        ]
        self.assertEqual(
            len(payloads),
            1,
            "expected one refusal/authorization payload; "
            f"found {len(payloads)} in {objects!r}",
        )
        return payloads[0]

    def _ensure_preservation_lock(self) -> Path:
        lock = ledger_module._ledger_lock_path(self.ledger)
        try:
            lock.lstat()
        except FileNotFoundError:
            descriptor = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
            os.close(descriptor)
        return lock

    def _durable_fingerprint(self) -> dict[str, tuple[object, ...]]:
        lock = self._ensure_preservation_lock()
        legacy = self.ledger.with_name(f"{self.ledger.name}.append-journal")
        candidates = {
            self.ledger,
            self.pin,
            lock,
            legacy,
            self.ledger.parent,
            self.pin.parent,
            self.repo / "runs",
            self.repo / "custody",
        }
        candidates.update(self.ledger.parent.glob(f"{self.ledger.name}.append-journal*"))
        for root in (self.repo / "runs", self.repo / "custody"):
            if root.exists():
                candidates.update(root.rglob("*"))
        fingerprints: dict[str, tuple[object, ...]] = {}
        for path in sorted(candidates, key=lambda item: str(item)):
            try:
                status = path.lstat()
            except FileNotFoundError:
                fingerprint: tuple[object, ...] = ("absent",)
            else:
                if path.is_symlink():
                    content_digest = hashlib.sha256(
                        os.readlink(path).encode()
                    ).hexdigest()
                elif path.is_file():
                    try:
                        content_digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    except OSError:
                        content_digest = "unreadable"
                elif path.is_dir():
                    try:
                        entries = "\0".join(sorted(entry.name for entry in path.iterdir()))
                        content_digest = hashlib.sha256(entries.encode()).hexdigest()
                    except OSError:
                        content_digest = "unreadable"
                else:
                    content_digest = "special"
                fingerprint = (
                    "present",
                    stat.S_IFMT(status.st_mode),
                    status.st_dev,
                    status.st_ino,
                    status.st_nlink,
                    status.st_size,
                    content_digest,
                )
            try:
                label = str(path.relative_to(self.repo))
            except ValueError:
                label = str(path)
            fingerprints[label] = fingerprint
        return fingerprints

    def _writer_env(self, state: dict, *, mode: str) -> dict[str, str]:
        return {
            **_fresh_cli_env(),
            "JW_FAKE_SAMPLER_MODE": mode,
            "JW_FAKE_HW_MODEL": state["epoch"]["hardware_model"],
            "JW_FAKE_OS_BUILD": state["epoch"]["os_build"],
            "JW_FAKE_TIME_SCALE": "0.025",
            "JW_FAKE_TIME_ORIGIN": repr(_LOGICAL_WRITER_TEST_ORIGIN_S),
            **self.writer_env_overrides,
        }

    def _write_valid_rederive_source(self, source: Path) -> None:
        from tests.test_reduce import self_consistent_calibration

        if source.exists():
            shutil.rmtree(source)
        (source / "raw").mkdir(parents=True)
        evidence, raw, events = self_consistent_calibration()
        stored_only = max(
            abs(float(pulse[field]))
            for pulse in evidence["pulses"]
            for field in (
                "onset_residual_lower_s",
                "onset_residual_upper_s",
                "offset_residual_lower_s",
                "offset_residual_upper_s",
            )
        )
        evidence["b_fiducial_s"] = stored_only
        (source / "raw" / "powermetrics.plist").write_bytes(raw)
        (source / "events.jsonl").write_bytes(events)
        evidence_raw = json.dumps(evidence, indent=2, sort_keys=True).encode() + b"\n"
        (source / "instrument_evidence.json").write_bytes(evidence_raw)
        (source / "manifest.json").write_text(
            json.dumps(
                {
                    "artifacts": {
                        "raw/powermetrics.plist": hashlib.sha256(raw).hexdigest(),
                        "events.jsonl": hashlib.sha256(events).hexdigest(),
                        "instrument_evidence.json": hashlib.sha256(
                            evidence_raw
                        ).hexdigest(),
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )

    def _commit_fixture(self, message: str) -> None:
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "commit", "-qm", message], cwd=self.repo, check=True
        )

    def _write_pin_for_receipts(
        self, receipts: list[dict], *, commit: bool = True
    ) -> None:
        self.pin.write_text(
            json.dumps(
                {
                    "sequence": len(receipts),
                    "head_digest": (
                        next(
                            row
                            for row in receipts
                            if row.get("sequence") == len(receipts)
                        )["receipt_digest"]
                        if receipts
                        else GENESIS_DIGEST
                    ),
                    "ledger_schema": LEDGER_SCHEMA,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        if commit:
            self._commit_fixture("durable witness state")

    def _write_receipts(self, receipts: list[dict], *, pin: bool = True) -> None:
        self.ledger.write_bytes(
            b"".join(canonical_json_bytes(receipt) + b"\n" for receipt in receipts)
        )
        if pin:
            self._write_pin_for_receipts(receipts)

    def _ordinary(
        self,
        receipts: list[dict],
        *,
        event: str,
        attempt_id: str,
        disposition: str,
        artifacts: dict[str, str] | None = None,
        epoch: dict | None = None,
    ) -> dict:
        artifacts = artifacts or {}
        content_id = (
            None
            if event == "reservation"
            else ledger_module.content_id_from_artifact_hashes(artifacts)
        )
        return ledger_module._new_receipt(
            sequence=len(receipts) + 1,
            predecessor_digest=(
                next(reversed(receipts))["receipt_digest"] if receipts else GENESIS_DIGEST
            ),
            event=event,
            attempt_id=attempt_id,
            content_id=content_id,
            artifacts=artifacts,
            identity_epoch=epoch or self.epoch,
            t1_bindings=self.t1,
            capture_wall_time_s=("1.0" if disposition == "valid" else None),
            exact_bound_lexeme_s=("0.01" if disposition == "valid" else None),
            disposition=disposition,
            custody_locator=str(self.repo / "custody" / attempt_id),
        )

    def _session_record(
        self, receipts: list[dict], *, session_id: str = "session-corrupt"
    ) -> dict:
        identity = {
            "session_id": session_id,
            "window_id": "window-corrupt",
            "plan_id": "plan-corrupt",
            "plan_sha256": "a" * 64,
            "evidence_root_id": "evidence-corrupt",
            "runs_root": str(self.repo / "runs"),
        }
        slots = {
            role: {
                "attempt_id": f"{session_id}-{role}",
                "custody_locator": str(self.repo / "custody" / f"{session_id}-{role}"),
                "identity_epoch": self.epoch,
                "t1_bindings": self.t1,
                "expected_time_role": role,
            }
            for role in ("pre", "post")
        }
        return ledger_module._new_bracket_session_record(
            sequence=len(receipts) + 1,
            predecessor_digest=(
                next(reversed(receipts))["receipt_digest"] if receipts else GENESIS_DIGEST
            ),
            event=ledger_module.BRACKET_SESSION_OPEN_EVENT,
            session_identity=identity,
            fields={"slots": slots},
        )

    def _state_clean(self) -> dict:
        return {}

    def _complete_ordinary_attempt(self, attempt_id: str = "ordinary") -> None:
        custody = str(self.repo / "custody" / attempt_id)
        ledger_module.append_pending_receipt(
            self.ledger,
            attempt_id=attempt_id,
            custody_locator=custody,
            identity_epoch=self.epoch,
            t1_bindings=self.t1,
            head_pin_path=self.pin,
            require_committed_pin=False,
            repo_root=self.repo,
        )
        ledger_module.finalize_attempt_receipt(
            self.ledger,
            attempt_id=attempt_id,
            disposition="abandoned",
            custody_locator=custody,
            artifact_sha256={},
            identity_epoch=self.epoch,
            t1_bindings=self.t1,
        )

    def _state_open_for_abort(self) -> dict:
        plan = self._open_session("session-open")
        return {
            "plan": plan,
            "session_id": "session-open",
            "slot": "pre",
            "attempt_id": "session-open-pre",
        }

    def _state_pending(self) -> dict:
        ledger_module.append_pending_receipt(
            self.ledger,
            attempt_id="pending",
            custody_locator=str(self.repo / "custody" / "pending"),
            identity_epoch=self.epoch,
            t1_bindings=self.t1,
            head_pin_path=self.pin,
            require_committed_pin=False,
            repo_root=self.repo,
        )
        return {}

    def _state_unclassifiable(self) -> dict:
        self._complete_ordinary_attempt("unclassifiable")
        receipts = ReceiptCorpus(
            ledger_module._scan_physical_ledger(self.ledger.read_bytes()).receipts
        )
        self._write_pin_for_receipts(receipts)
        return {"baseline_sequence": 0, "baseline_digest": GENESIS_DIGEST}

    def _state_head_mismatch(self) -> dict:
        self._complete_ordinary_attempt("ahead")
        return self._state_reservation_inputs()

    def _state_head_uncommitted(self) -> dict:
        self._complete_ordinary_attempt("uncommitted")
        receipts = ReceiptCorpus(
            ledger_module._scan_physical_ledger(self.ledger.read_bytes()).receipts
        )
        self._write_pin_for_receipts(receipts, commit=False)
        return {}

    def _state_recovery_required(self) -> dict:
        # Exercise a real kernel-enforced writer crash: the append intent fits
        # beneath RLIMIT_FSIZE, while its target crosses the limit. No function
        # or process hook is patched.
        child = "\n".join(
            (
                "import resource",
                "from pathlib import Path",
                "from joulewise.calibration_ledger import append_pending_receipt",
                "resource.setrlimit(resource.RLIMIT_FSIZE, (2500, 2500))",
                "append_pending_receipt(",
                f"    Path({str(self.ledger)!r}),",
                "    attempt_id='crashed',",
                f"    custody_locator={str(self.repo / 'custody' / 'crashed')!r},",
                f"    identity_epoch={self.epoch!r},",
                f"    t1_bindings={self.t1!r},",
                f"    head_pin_path=Path({str(self.pin)!r}),",
                "    require_committed_pin=False,",
                f"    repo_root=Path({str(self.repo)!r}),",
                ")",
            )
        )
        crashed = subprocess.run(
            [sys.executable, "-c", child],
            cwd=self.repo,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_fresh_cli_env(),
            check=False,
        )
        self.assertNotEqual(crashed.returncode, 0, crashed.stdout + crashed.stderr)
        inspection = ledger_module.inspect_calibration_ledger(self.ledger)
        self.assertIsNotNone(inspection.active_operation_id)
        return {}

    def _state_pin_not_committed(self) -> dict:
        self.pin.write_text(
            json.dumps(
                {
                    "sequence": 0,
                    "head_digest": GENESIS_DIGEST,
                    "ledger_schema": LEDGER_SCHEMA,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        return {}

    def _state_closed_session(self) -> dict:
        state = self._state_open_for_abort()
        ledger_module.abort_bracket_session(
            self.ledger, session_id=state["session_id"], reason="witness closure"
        )
        return state

    def _state_terminal_not_head(self) -> dict:
        state = self._state_closed_session()
        receipts = ReceiptCorpus(
            ledger_module._scan_physical_ledger(self.ledger.read_bytes()).receipts
        )
        self._write_pin_for_receipts(receipts, commit=False)
        self._complete_ordinary_attempt("after-terminal")
        return state

    def _state_missing_session(self) -> dict:
        plan = self.repo / "plans" / "missing.json"
        plan.parent.mkdir(parents=True)
        plan.write_text(
            json.dumps({"plan_id": "plan-missing", "session_id": "missing"}) + "\n",
            encoding="utf-8",
        )
        return {"plan": plan, "session_id": "missing"}

    def _state_reservation_inputs(self) -> dict:
        root = self.repo / "reservation-inputs"
        root.mkdir(exist_ok=True)
        plan = root / "plan.json"
        plan.write_text(
            json.dumps({"plan_id": "plan-new", "session_id": "session-new"}) + "\n",
            encoding="utf-8",
        )
        epoch = root / "epoch.json"
        epoch.write_text(json.dumps(self.epoch) + "\n", encoding="utf-8")
        t1 = root / "t1.json"
        t1.write_text(json.dumps(self.t1) + "\n", encoding="utf-8")
        return {
            "plan": plan,
            "plan_sha": hashlib.sha256(plan.read_bytes()).hexdigest(),
            "epoch_path": epoch,
            "t1_path": t1,
            "session_id": "session-new",
            "slot": "pre",
            "attempt_id": "session-new-pre",
        }

    def _state_reservation_conflict(self) -> dict:
        open_state = self._state_open_for_abort()
        reserve = self._state_reservation_inputs()
        return {**reserve, "open_state": open_state}

    def _state_writer_protocol(self) -> dict:
        source = self.repo / "rederive-source"
        source.mkdir()
        state = self._state_real_writer("session-writer-correction")
        return state | {
            "source": source,
            "output": self.repo / "rederived.json",
        }

    def _state_writer_protocol_invalid(self) -> dict:
        state = self._state_writer_protocol()
        (
            self.repo
            / "configs"
            / "calibration"
            / "powermetrics_fiducial"
            / "protocol_v3.json"
        ).write_bytes(b"{}\n")
        return state

    def _state_reserved_mismatch(self) -> dict:
        state = self._state_open_for_abort()
        root = self.repo / "slot-validation-inputs"
        root.mkdir()
        state["epoch_path"] = root / "epoch.json"
        state["t1_path"] = root / "t1.json"
        state["epoch_path"].write_text(json.dumps(self.epoch) + "\n", encoding="utf-8")
        state["t1_path"].write_text(json.dumps(self.t1) + "\n", encoding="utf-8")
        state["custody_locator"] = str(self.repo / "wrong-custody-location")
        return state

    def _actual_writer_bindings(self) -> tuple[dict, dict]:
        epoch = {
            "os_build": "25G83",
            "hardware_model": "Mac15,9",
            "power_policy": "ac_high_power",
            "sampling_interval_ms": 100,
            "estimator_revision": "joint_loss_sublevel_interval_branch_v2",
            "pulse_protocol_id": "powermetrics_pulse_fiducial_v3",
        }
        t1 = {
            **epoch,
            "powermetrics_sha256": hashlib.sha256(
                self.fake_sampler.read_bytes()
            ).hexdigest(),
            "anchor_method_version": ACTIVE_CAPTURE_ANCHOR_METHOD,
            "mlx_version": "test-mlx-1",
            "protocol_sha256": hashlib.sha256(
                (
                    self.repo
                    / "configs"
                    / "calibration"
                    / "powermetrics_fiducial"
                    / "protocol_v3.json"
                ).read_bytes()
            ).hexdigest(),
        }
        return epoch, t1

    def _state_real_writer(self, session_id: str) -> dict:
        epoch, t1 = self._actual_writer_bindings()
        plan = self._open_session(session_id, epoch=epoch, t1=t1)
        custody = (
            self.repo
            / "runs"
            / session_id
            / "instrument_validation"
            / f"{session_id}-pre"
        )
        identity_path = self.repo / "writer-fixtures" / f"{session_id}-identity.json"
        identity_path.write_text(json.dumps(epoch) + "\n", encoding="utf-8")
        return {
            "plan": plan,
            "session_id": session_id,
            "slot": "pre",
            "attempt_id": f"{session_id}-pre",
            "custody_locator": str(custody),
            "output_root": custody.parent,
            "epoch": epoch,
            "t1": t1,
            "identity_path": identity_path,
        }

    def _state_derivation_kind_writer(self) -> dict:
        """One DERIVATION-kind session on the epoch the acceptance binds.

        The epoch deliberately MATCHES the active artifact, because that is the
        only state in which the ordinary writer gets past its own epoch
        preflight and reaches the slot -- which is exactly the reachable defect:
        an operator who opened a derivation session by mistake and ran the
        ordinary tool at it would have the capture judged by a screen that does
        not apply to a derivation row.
        """

        epoch, t1 = self._actual_writer_bindings()
        session_id = "session-derivation-kind"
        slots = ledger_module.derivation_session_slots(2)
        plan = self._open_session(
            session_id,
            epoch=epoch,
            t1=t1,
            session_kind=ledger_module.SESSION_KIND_DERIVATION,
            slots=slots,
        )
        custody = (
            self.repo
            / "runs"
            / session_id
            / "instrument_validation"
            / f"{session_id}-{slots[0]}"
        )
        identity_path = self.repo / "writer-fixtures" / f"{session_id}-identity.json"
        identity_path.parent.mkdir(parents=True, exist_ok=True)
        identity_path.write_text(json.dumps(epoch) + "\n", encoding="utf-8")
        return {
            "plan": plan,
            "session_id": session_id,
            "slot": slots[0],
            "attempt_id": f"{session_id}-{slots[0]}",
            "custody_locator": str(custody),
            "output_root": custody.parent,
            "epoch": epoch,
            "t1": t1,
            "identity_path": identity_path,
        }

    def _writer_capture_args(self, state: dict) -> list[str]:
        return [
            "--allow-live",
            "--power-policy",
            "ac_high_power",
            "--ledger",
            str(self.ledger),
            "--head-pin",
            str(self.pin),
            "--session-id",
            state["session_id"],
            "--slot",
            state["slot"],
            "--attempt-id",
            state["attempt_id"],
            "--output-root",
            str(state["output_root"]),
            "--sampler-binary",
            str(self.fake_sampler),
            "--sampler-direct-for-test",
            "--time-scale-for-test",
            "0.025",
            "--battery-probe-fixture-for-test",
            str(REPO_ROOT / "tests/fixtures/battery_float/float.ioreg"),
            "--identity-epoch-json-for-test",
            str(state["identity_path"]),
            "--sampler-ready-timeout-s",
            str(_SAMPLER_ACK_TIMEOUT_S),
            "--rollover-timeout-s",
            "1.5",
        ]

    def _state_hostile_claim_id(self) -> dict:
        state = self._state_open_for_abort()
        receipts = ReceiptCorpus(
            ledger_module._scan_physical_ledger(self.ledger.read_bytes()).receipts
        )
        open_receipt = receipts.one(
            event=ledger_module.BRACKET_SESSION_OPEN_EVENT
        )
        hostile = ledger_module._new_bracket_session_record(
            sequence=len(receipts) + 1,
            predecessor_digest=receipts.one(sequence=len(receipts))[
                "receipt_digest"
            ],
            event=ledger_module.BRACKET_SESSION_SLOT_CLAIM_EVENT,
            session_identity={
                field: open_receipt[field]
                for field in ledger_module._SESSION_IDENTITY_KEYS
            },
            fields={
                "slot": "pre",
                "attempt_id": state["attempt_id"],
                "claim_id": "authenticated-but-not-the-policy-claim-id",
            },
        )
        intent = ledger_module._new_append_intent(
            receipts=tuple(receipts),
            byte_offset=len(self.ledger.read_bytes()),
            target_core=ledger_module._target_core(hostile),
            operation_key=ledger_module._operation_key_for_core(
                ledger_module._target_core(hostile)
            ),
        )
        target = ledger_module._intent_target_receipt(
            intent,
            sequence=len(receipts) + 2,
            predecessor_digest=intent["receipt_digest"],
        )
        with self.ledger.open("ab") as handle:
            handle.write(canonical_json_bytes(intent) + b"\n")
            handle.write(canonical_json_bytes(target) + b"\n")
        return state

    def _state_writer_binding_conflict(self) -> dict:
        return self._state_real_writer("session-binding-conflict")

    def _state_display_abort(self) -> dict:
        return self._state_real_writer("session-display-abort")

    def _state_sampler_abort(self) -> dict:
        return self._state_real_writer("session-sampler-abort")

    def _state_rollover_abort(self) -> dict:
        return self._state_real_writer("session-rollover-abort")

    def _state_window_exhausted_abort(self) -> dict:
        session_id = "session-window-exhausted"
        plan = self._open_session(
            session_id,
            session_kind=ledger_module.SESSION_KIND_DERIVATION,
            slots=ledger_module.derivation_session_slots(2),
        )
        aborted = self._run(
            "abort-session",
            "--session-id",
            session_id,
            "--plan",
            str(plan),
            "--reason",
            "window_exhausted",
        )
        self.assertEqual(aborted.returncode, 0, aborted.stdout + aborted.stderr)
        return {"session_id": session_id, "plan": plan}

    def _state_pre_slot_not_ready(self) -> dict:
        return self._state_real_writer("session-pre-slot-not-ready")

    def _reservation_args(
        self, state: dict, *, session_id: str | None = None, execute: bool = False
    ) -> list[str]:
        session = session_id or state["session_id"]
        args = [
            "--ledger",
            str(self.ledger),
            "--head-pin",
            str(self.pin),
            "--session-id",
            session,
            "--window-id",
            f"window-{session}",
            "--plan-id",
            "plan-new",
            "--plan-sha256",
            state["plan_sha"],
            "--plan",
            str(state["plan"]),
            "--evidence-root-id",
            f"evidence-{session}",
            "--runs-root",
            str(self.repo / "runs" / session),
            "--pre-attempt-id",
            f"{session}-pre",
            "--post-attempt-id",
            f"{session}-post",
            "--pre-custody-locator",
            str(self.repo / "runs" / session / "instrument_validation" / f"{session}-pre"),
            "--post-custody-locator",
            str(self.repo / "runs" / session / "instrument_validation" / f"{session}-post"),
            "--identity-epoch-json",
            str(state["epoch_path"]),
            "--t1-bindings-json",
            str(state["t1_path"]),
        ]
        if execute:
            args.append("--execute")
        return args

    def _corrupt_missing(self) -> dict:
        self.pin.write_text(
            json.dumps(
                {
                    "sequence": 1,
                    "head_digest": "a" * 64,
                    "ledger_schema": LEDGER_SCHEMA,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        self._commit_fixture("missing ledger witness")
        return {}

    def _corrupt_malformed(self) -> dict:
        self.ledger.write_bytes(b"{malformed}\n")
        self._commit_fixture("malformed ledger witness")
        return {}

    def _corrupt_chain(self) -> dict:
        receipt = ledger_module._new_receipt(
            sequence=1,
            predecessor_digest="f" * 64,
            event="reservation",
            attempt_id="chain",
            content_id=None,
            artifacts={},
            identity_epoch=self.epoch,
            t1_bindings=self.t1,
            capture_wall_time_s=None,
            exact_bound_lexeme_s=None,
            disposition="pending",
            custody_locator=str(self.repo / "custody" / "chain"),
        )
        self.ledger.write_bytes(canonical_json_bytes(receipt) + b"\n")
        self._commit_fixture("chain witness")
        return {}

    def _corrupt_attempts(self) -> dict:
        receipts: list[dict] = []
        receipts.append(
            self._ordinary(
                receipts, event="reservation", attempt_id="duplicate", disposition="pending"
            )
        )
        receipts.append(
            self._ordinary(
                receipts, event="reservation", attempt_id="duplicate", disposition="pending"
            )
        )
        self._write_receipts(receipts)
        return {}

    def _corrupt_sessions(self) -> dict:
        receipts: list[dict] = []
        receipts.append(self._session_record(receipts))
        receipts.append(self._session_record(receipts))
        self._write_receipts(receipts)
        return {}

    def _corrupt_content(self) -> dict:
        artifacts = {
            name: hashlib.sha256(f"same:{name}".encode()).hexdigest()
            for name in GOVERNED_ARTIFACTS
        }
        receipts: list[dict] = []
        for attempt, disposition in (("a", "valid"), ("b", "abandoned")):
            receipts.append(
                self._ordinary(
                    receipts,
                    event="reservation",
                    attempt_id=attempt,
                    disposition="pending",
                )
            )
            receipts.append(
                self._ordinary(
                    receipts,
                    event="finalization",
                    attempt_id=attempt,
                    disposition=disposition,
                    artifacts=artifacts,
                )
            )
            custody = self.repo / "custody" / attempt
            for name in GOVERNED_ARTIFACTS:
                path = custody / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(f"same:{name}".encode())
        self._write_receipts(receipts)
        return {}

    def _corrupt_rollback(self) -> dict:
        ledger_module.append_pending_receipt(
            self.ledger,
            attempt_id="rollback",
            custody_locator=str(self.repo / "custody" / "rollback"),
            identity_epoch=self.epoch,
            t1_bindings=self.t1,
            head_pin_path=self.pin,
            require_committed_pin=False,
            repo_root=self.repo,
        )
        receipts = ReceiptCorpus(
            ledger_module._scan_physical_ledger(self.ledger.read_bytes()).receipts
        )
        self._write_pin_for_receipts(receipts)
        self.ledger.write_bytes(b"")
        return {}

    def _intent_for_core(self, target_core: dict) -> dict:
        return ledger_module._new_append_intent(
            receipts=[],
            byte_offset=0,
            target_core=target_core,
            operation_key=ledger_module._operation_key_for_core(target_core),
        )

    def _corrupt_operation(self) -> dict:
        target_a = self._ordinary(
            [], event="reservation", attempt_id="expected", disposition="pending"
        )
        intent = self._intent_for_core(ledger_module._target_core(target_a))
        target_b = ledger_module._new_receipt(
            sequence=2,
            predecessor_digest=intent["receipt_digest"],
            event="reservation",
            attempt_id="foreign",
            content_id=None,
            artifacts={},
            identity_epoch=self.epoch,
            t1_bindings=self.t1,
            capture_wall_time_s=None,
            exact_bound_lexeme_s=None,
            disposition="pending",
            custody_locator=str(self.repo / "custody" / "foreign"),
        )
        self.ledger.write_bytes(
            canonical_json_bytes(intent)
            + b"\n"
            + canonical_json_bytes(target_b)
            + b"\n"
        )
        self._commit_fixture("operation conflict witness")
        return {}

    def _corrupt_ungoverned(self) -> dict:
        target = self._ordinary(
            [], event="reservation", attempt_id="governed", disposition="pending"
        )
        intent = self._intent_for_core(ledger_module._target_core(target))
        committed = ledger_module._intent_target_receipt(
            intent, sequence=2, predecessor_digest=intent["receipt_digest"]
        )
        bare = ledger_module._new_receipt(
            sequence=3,
            predecessor_digest=committed["receipt_digest"],
            event="reservation",
            attempt_id="bare",
            content_id=None,
            artifacts={},
            identity_epoch=self.epoch,
            t1_bindings=self.t1,
            capture_wall_time_s=None,
            exact_bound_lexeme_s=None,
            disposition="pending",
            custody_locator=str(self.repo / "custody" / "bare"),
        )
        self.ledger.write_bytes(
            b"".join(
                canonical_json_bytes(row) + b"\n"
                for row in (intent, committed, bare)
            )
        )
        self._commit_fixture("ungoverned witness")
        return {}

    def _corrupt_custody(self) -> dict:
        artifacts = {
            name: hashlib.sha256(f"absent:{name}".encode()).hexdigest()
            for name in GOVERNED_ARTIFACTS
        }
        receipts: list[dict] = []
        receipts.append(
            self._ordinary(
                receipts, event="reservation", attempt_id="custody", disposition="pending"
            )
        )
        receipts.append(
            self._ordinary(
                receipts,
                event="finalization",
                attempt_id="custody",
                disposition="valid",
                artifacts=artifacts,
            )
        )
        self._write_receipts(receipts)
        return {}

    def _corrupt_lock(self) -> dict:
        target = self.repo / "foreign-lock"
        target.write_text("foreign", encoding="utf-8")
        ledger_module._ledger_lock_path(self.ledger).symlink_to(target)
        return {}

    def _corrupt_unreadable_ledger(self) -> dict:
        self.ledger.write_text("", encoding="utf-8")
        self.ledger.chmod(0)
        return {"restore": lambda: self.ledger.chmod(0o600)}

    def _journal(self) -> Path:
        if not self.ledger.exists():
            self.ledger.write_bytes(b"")
        journal = ledger_module._legacy_append_journal_path(self.ledger)
        journal.write_bytes(b"legacy journal bytes")
        return journal

    def _corrupt_unreadable_journal(self) -> dict:
        journal = self._journal()
        journal.chmod(0)
        return {"restore": lambda: journal.chmod(0o600)}

    def _corrupt_archive_conflict(self) -> dict:
        journal = self._journal()
        digest = hashlib.sha256(journal.read_bytes()).hexdigest()
        journal.with_name(f"{journal.name}.archived-{digest[:16]}").write_bytes(b"conflict")
        return {}

    def _corrupt_archive_failure(self) -> dict:
        self.ledger.write_bytes(b"")
        ledger_module._ledger_lock_path(self.ledger).write_bytes(b"")
        self._journal()
        self.ledger.parent.chmod(0o555)
        return {"restore": lambda: self.ledger.parent.chmod(0o755)}

    def _corrupt_intent(self) -> dict:
        intent = self._intent_for_core(
            {"schema_version": "hostile.invalid.v1", "event": "invalid", "attempt_id": "x"}
        )
        self.ledger.write_bytes(canonical_json_bytes(intent) + b"\n")
        return {}

    def _corrupt_nonconvergent(self) -> dict:
        intent = self._intent_for_core(
            {
                "schema_version": ledger_module.CONTROL_SCHEMA,
                "event": ledger_module.APPEND_INTENT_EVENT,
                "attempt_id": "nested",
            }
        )
        self.ledger.write_bytes(canonical_json_bytes(intent) + b"\n")
        return {}

    def _corrupt_abandon_io(self) -> dict:
        self.ledger.write_bytes(b"operator residue\n")
        self.ledger.chmod(0o400)
        return {"restore": lambda: self.ledger.chmod(0o600)}

    def _corrupt_abandon_pin(self) -> dict:
        pinned = self._ordinary(
            [], event="reservation", attempt_id="pinned", disposition="pending"
        )
        sibling = self._ordinary(
            [], event="reservation", attempt_id="sibling", disposition="pending"
        )
        self.ledger.write_bytes(canonical_json_bytes(sibling) + b"\nresidue")
        self.pin.write_text(
            json.dumps(
                {
                    "sequence": 1,
                    "head_digest": pinned["receipt_digest"],
                    "ledger_schema": LEDGER_SCHEMA,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        self._commit_fixture("abandon pin mismatch witness")
        return {}

    def _corrupt_unreadable_pin(self) -> dict:
        self.pin.chmod(0)
        return {"restore": lambda: self.pin.chmod(0o600)}

    def _corrupt_malformed_pin(self) -> dict:
        self.pin.write_bytes(b"{}\n")
        return {}

    def _corrupt_session_custody(self) -> dict:
        plan = self._open_session("session-unreadable")
        custody = (
            self.repo
            / "runs"
            / "session-unreadable"
            / "instrument_validation"
            / "session-unreadable-pre"
        )
        custody.parent.mkdir(parents=True, exist_ok=True)
        custody.write_bytes(b"not a directory")
        return {
            "plan": plan,
            "session_id": "session-unreadable",
            "slot": "pre",
            "attempt_id": "session-unreadable-pre",
        }

    def _state_tail(self) -> dict:
        self.ledger.write_bytes(b'{"orphan":true}\n')
        return {}

    def _state_complete_custody(self) -> dict:
        plan = self._open_session("session-resume")
        self._complete_custody("session-resume", "pre")
        return {
            "plan": plan,
            "session_id": "session-resume",
            "slot": "pre",
            "attempt_id": "session-resume-pre",
        }

    def _state_partial_custody(self) -> dict:
        plan = self._open_session("session-partial")
        partial = (
            self.repo
            / "runs"
            / "session-partial"
            / "instrument_validation"
            / "session-partial-pre"
        )
        (partial / "raw").mkdir(parents=True)
        (partial / "raw" / "powermetrics.plist").write_bytes(b"partial")
        return {
            "plan": plan,
            "session_id": "session-partial",
            "slot": "pre",
            "attempt_id": "session-partial-pre",
        }

    def _state_live_writer(self) -> dict:
        state = self._state_complete_custody()
        holder_code = (
            "import time; from pathlib import Path; "
            "from joulewise.calibration_ledger import CalibrationWriterLease, claim_bracket_session_slot; "
            f"lease=CalibrationWriterLease(Path({str(self.ledger)!r})); lease.acquire(); "
            f"claim_bracket_session_slot(Path({str(self.ledger)!r}), session_id='session-resume', slot='pre', attempt_id='session-resume-pre'); "
            "print('LEASED', flush=True); time.sleep(60)"
        )
        holder = self._start_holder(holder_code)
        _wait_for_exact_stdout_line(
            holder,
            "LEASED",
            description="live writer lease holder",
            teardown=lambda: self._terminate_and_reap_holder(holder),
        )
        state["holder"] = holder
        return state

    def _open_session(
        self,
        session_id: str = "session-witness",
        *,
        epoch: dict | None = None,
        t1: dict | None = None,
        session_kind: str | None = None,
        slots: tuple[str, ...] = ("pre", "post"),
    ) -> Path:
        epoch = epoch or self.epoch
        t1 = t1 or self.t1
        plan = self.repo / "plans" / f"{session_id}.json"
        plan.parent.mkdir(exist_ok=True)
        plan.write_text(
            json.dumps({"plan_id": f"plan-{session_id}", "session_id": session_id})
            + "\n",
            encoding="utf-8",
        )
        plan_sha = hashlib.sha256(plan.read_bytes()).hexdigest()
        runs_root = self.repo / "runs" / session_id
        append_bracket_session_receipt(
            self.ledger,
            session_id=session_id,
            window_id=f"window-{session_id}",
            plan_id=f"plan-{session_id}",
            plan_sha256=plan_sha,
            evidence_root_id=f"evidence-{session_id}",
            runs_root=runs_root,
            slots={
                slot: {
                    "attempt_id": f"{session_id}-{slot}",
                    "custody_locator": str(
                        runs_root / "instrument_validation" / f"{session_id}-{slot}"
                    ),
                    "identity_epoch": epoch,
                    "t1_bindings": t1,
                }
                for slot in slots
            },
            head_pin_path=self.pin,
            require_committed_pin=False,
            repo_root=self.repo,
            **(
                {}
                if session_kind is None
                else {"session_kind": session_kind, "declared_slots": slots}
            ),
        )
        return plan

    def _complete_custody(self, session_id: str, slot: str) -> Path:
        root = (
            self.repo
            / "runs"
            / session_id
            / "instrument_validation"
            / f"{session_id}-{slot}"
        )
        (root / "raw").mkdir(parents=True)
        payloads = {
            "raw/powermetrics.plist": b"synthetic raw\n",
            "events.jsonl": b'{"event_type":"synthetic"}\n',
            "power_trace.csv": b"timestamp_s,power_w\n1,2\n",
        }
        for relative, raw in payloads.items():
            (root / relative).write_bytes(raw)
        evidence = {
            "validation_id": f"{session_id}-{slot}",
            "status": "valid",
            "b_fiducial_s": 0.025,
            "capture_wall_time_s": 99.0,
            "bindings": self.t1,
            "artifact_sha256": {
                name: hashlib.sha256(raw).hexdigest()
                for name, raw in payloads.items()
            },
        }
        evidence_raw = json.dumps(evidence, sort_keys=True).encode() + b"\n"
        (root / "instrument_evidence.json").write_bytes(evidence_raw)
        manifest_artifacts = {
            name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in GOVERNED_ARTIFACTS
            if name != "manifest.json"
        }
        (root / "manifest.json").write_text(
            json.dumps(
                {
                    "validation_id": f"{session_id}-{slot}",
                    "artifacts": manifest_artifacts,
                },
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        return root

    def _execute_case(self, case: WitnessCase) -> OwnedProcessResult:
        state = getattr(self, case.constructor)()
        holder = state.get("holder")
        record = REFUSAL_BY_CODE[case.code]
        if case.code is RefusalCode.FINALIZATION_BINDING_CONFLICT:
            construction_env = self._writer_env(state, mode="normal")
            construction_env["JW_FAKE_HW_MODEL"] = "corrupted-device-metadata"
            construction = self._run_script(
                self.writer_script,
                *self._writer_capture_args(state),
                env=construction_env,
                crash_stage="artifacts-complete-before-finalization",
                authorize_crash=True,
            )
            self.assertEqual(
                construction.returncode,
                -signal.SIGKILL,
                construction.stdout + construction.stderr,
            )
            self.assertNotIn(case.code.value, construction.stdout + construction.stderr)
        preservation_guard = (
            PreservationGuard(self, case.code)
            if record.terminal_result is TerminalResult.NIGHT_STOPPED_PRESERVED
            else None
        )
        if preservation_guard is not None:
            preservation_guard.begin()
        try:
            if case.observer in {"audit", "inspect", "repair"}:
                refused = self._run(case.observer)
            elif case.observer == "audit-baseline":
                refused = self._run(
                    "audit",
                    "--baseline-sequence",
                    "1",
                    "--baseline-digest",
                    "a" * 64,
                )
            elif case.observer == "audit-observations":
                refused = self._run(
                    "audit-observations",
                    "--baseline-sequence",
                    str(state["baseline_sequence"]),
                    "--baseline-digest",
                    state["baseline_digest"],
                )
            elif case.observer == "repair-credentials":
                refused = self._run("repair", "--engine-identity", "")
            elif case.observer == "abandon":
                refused = self._run(
                    "abandon-tail",
                    "--operator-identity",
                    "witness-operator",
                    "--attestation-reason",
                    "executed durable witness",
                )
            elif case.observer == "abandon-credentials":
                refused = self._run(
                    "abandon-tail",
                    "--operator-identity",
                    "",
                    "--attestation-reason",
                    "witness",
                )
            elif case.observer == "readiness-pre-slot":
                refused = self._run(
                    "readiness",
                    "--phase",
                    "pre-slot",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    state["slot"],
                    "--attempt-id",
                    state["attempt_id"],
                    "--plan",
                    str(state["plan"]),
                )
            elif case.observer == "resume-live":
                refused = self._run(
                    "resume-finalize",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    state["slot"],
                    "--plan",
                    str(state["plan"]),
                )
            elif case.observer.startswith("reserve-"):
                args = self._reservation_args(
                    state,
                    session_id=(
                        "session-open"
                        if case.observer == "reserve-execute"
                        and case.code is RefusalCode.RESERVATION_IDENTITY_CONFLICT
                        else None
                    ),
                    execute=case.observer in {
                        "reserve-execute",
                        "reserve-execute-new",
                    },
                )
                if case.code is RefusalCode.RESERVATION_IDENTITY_CONFLICT:
                    open_plan = state["open_state"]["plan"]
                    args[args.index("--plan-id") + 1] = "plan-session-open"
                    args[args.index("--plan-sha256") + 1] = hashlib.sha256(
                        open_plan.read_bytes()
                    ).hexdigest()
                    args[args.index("--plan") + 1] = str(open_plan)
                    args[args.index("--window-id") + 1] = "conflicting-window"
                if case.observer == "reserve-input":
                    plan_index = args.index("--plan")
                    del args[plan_index : plan_index + 2]
                    sha_index = args.index("--plan-sha256") + 1
                    args[sha_index] = "not-a-sha"
                elif case.observer == "reserve-json":
                    state["epoch_path"].write_bytes(b"not-json\n")
                elif case.observer == "reserve-plan-unreadable":
                    plan_index = args.index("--plan") + 1
                    args[plan_index] = str(self.repo / "missing-plan.json")
                elif case.observer == "reserve-plan-mismatch":
                    sha_index = args.index("--plan-sha256") + 1
                    args[sha_index] = "f" * 64
                if case.code is RefusalCode.LEDGER_CUSTODY_TIMEOUT:
                    args += ["--custody-budget-s", "0.000000001"]
                refused = self._run_script(self.reserve_script, *args)
            elif case.observer == "session-status":
                refused = self._run(
                    "session-status",
                    "--session-id",
                    state["session_id"],
                    "--plan",
                    str(state["plan"]),
                )
            elif case.observer == "session-refusal":
                refused = self._run(
                    "session-refusal",
                    "--session-id",
                    state["session_id"],
                    "--plan",
                    str(state["plan"]),
                )
            elif case.observer == "validate-slot":
                refused = self._run(
                    "validate-slot",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    state["slot"],
                    "--attempt-id",
                    state["attempt_id"],
                    "--custody-locator",
                    state["custody_locator"],
                    "--identity-epoch-json",
                    str(state["epoch_path"]),
                    "--t1-bindings-json",
                    str(state["t1_path"]),
                )
            elif case.observer == "abort-session":
                refused = self._run(
                    "abort-session",
                    "--session-id",
                    state["session_id"],
                    "--plan",
                    str(state["plan"]),
                    "--reason",
                    "second abort witness",
                )
            elif case.observer in {"resume-post", "resume-pre"}:
                refused = self._run(
                    "resume-finalize",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    "post" if case.observer == "resume-post" else "pre",
                    "--plan",
                    str(state["plan"]),
                )
            elif case.observer == "terminal-pin":
                refused = self._run(
                    "terminal-pin", "--session-id", state["session_id"]
                )
            elif case.observer == "readiness-wrong-slot":
                refused = self._run(
                    "readiness",
                    "--phase",
                    "pre-slot",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    "post",
                    "--attempt-id",
                    f"{state['session_id']}-post",
                    "--plan",
                    str(state["plan"]),
                )
            elif case.observer == "readiness-terminal":
                refused = self._run(
                    "readiness",
                    "--phase",
                    "terminal",
                    "--session-id",
                    state["session_id"],
                )
            elif case.observer.startswith("advance-"):
                inspection = ledger_module.inspect_calibration_ledger(self.ledger)
                expected_sequence = inspection.head_sequence
                expected_digest = inspection.head_digest
                if case.observer == "advance-wrong":
                    expected_digest = "f" * 64
                advance_args = [
                    "advance-head-pin",
                    "--expected-sequence",
                    str(expected_sequence),
                    "--expected-digest",
                    expected_digest,
                    "--operator-identity",
                    "witness-operator",
                    "--attestation-reason",
                    "executed pin witness",
                    "--execute",
                ]
                if case.observer == "advance-wrong":
                    advance_args[1:1] = ["--session-id", state["session_id"]]
                refused = self._run(*advance_args)
            elif case.observer == "writer-binding-conflict":
                refused = self._run(
                    "resume-finalize",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    state["slot"],
                    "--plan",
                    str(state["plan"]),
                )
            elif case.observer.startswith("writer-"):
                writer_args: list[str]
                if case.observer == "writer-bracket-args":
                    writer_args = ["--session-id", "session"]
                elif case.observer == "writer-rederive-conflict":
                    writer_args = [
                        "--session-id",
                        "session",
                        "--slot",
                        "pre",
                        "--attempt-id",
                        "attempt",
                        "--output",
                        str(state["output"]),
                    ]
                elif case.observer == "writer-rederive-output":
                    writer_args = ["--rederive-from", str(state["source"])]
                elif case.observer == "writer-rederive-failed":
                    writer_args = [
                        "--rederive-from",
                        str(state["source"]),
                        "--output",
                        str(state["output"]),
                    ]
                elif case.observer == "writer-output":
                    writer_args = ["--output", str(state["output"])]
                elif case.observer == "writer-power":
                    writer_args = ["--allow-live"]
                elif case.observer in {
                    "writer-derivation-epoch",
                    "writer-derivation-standalone",
                }:
                    # An EXACT set, not a startswith prefix: the sibling
                    # observer writer-derivation-session must NOT be captured
                    # here, because it runs the ordinary tuple deliberately.
                    # Both derivation-only preflight refusals fire before any
                    # ledger, sampler, or hardware work, so the executed
                    # witness needs only the epoch the artifact itself binds
                    # (matching -> the mode is a bypass) or one field of it
                    # perturbed (differing -> the mode needs a session slot).
                    acceptance = json.loads(
                        (
                            self.repo
                            / "configs"
                            / "calibration"
                            / "calibration_acceptance_d079_v2_n24_25g83_r2.json"
                        ).read_text(encoding="utf-8")
                    )
                    epoch = dict(acceptance["identity_epoch"])
                    if case.observer == "writer-derivation-standalone":
                        epoch["os_build"] = f"not-{epoch['os_build']}"
                    identity = self.repo / f"{case.observer}-identity.json"
                    identity.write_text(
                        json.dumps(epoch) + "\n", encoding="utf-8"
                    )
                    writer_args = [
                        "--allow-live",
                        "--power-policy",
                        epoch["power_policy"],
                        "--derivation-only",
                        "--identity-epoch-json-for-test",
                        str(identity),
                        "--sampler-direct-for-test",
                    ]
                elif case.observer == "writer-derivation-session":
                    # The ORDINARY writer tuple -- no --derivation-only -- run
                    # at a declared derivation-kind slot.  The refusal lands
                    # before the writer lease, so the sampler never starts.
                    writer_args = self._writer_capture_args(state)
                elif case.observer == "writer-display-failure":
                    writer_args = [
                        *self._writer_capture_args(state),
                        "--sleep-display-before-capture",
                        "--display-arm-binary",
                        str(self.repo / "missing-display-arm-command"),
                    ]
                elif case.observer == "writer-sampler-failure":
                    writer_args = self._writer_capture_args(state)
                elif case.observer == "writer-rollover-failure":
                    writer_args = [
                        *self._writer_capture_args(state),
                        "--sampler-ready-timeout-s",
                        str(_SAMPLER_ACK_TIMEOUT_S),
                    ]
                else:
                    writer_args = []
                if case.observer in {
                    "writer-display-failure",
                    "writer-derivation-session",
                }:
                    writer_env = self._writer_env(state, mode="normal")
                elif case.observer == "writer-sampler-failure":
                    writer_env = self._writer_env(state, mode="never-stubborn")
                elif case.observer == "writer-rollover-failure":
                    writer_env = self._writer_env(state, mode="one-stubborn")
                else:
                    writer_env = state.get("env")
                refused = self._run_script(
                    self.writer_script,
                    *writer_args,
                    env=writer_env,
                )
            else:  # pragma: no cover - the table is closed by the exact-set gate
                raise AssertionError(f"unknown observer {case.observer}")
            if preservation_guard is not None:
                preservation_guard.finish(refused)
            self.assertEqual(
                refused.returncode,
                REFUSAL_BY_CODE[case.code].process_exit,
                refused.stdout + refused.stderr,
            )
            payload = self._json_payload(refused)
            self.assertEqual(payload["code"], case.code.value)
            if case.observer == "session-refusal":
                self.assertEqual(payload["terminal_result"], "session_aborted")
            elif record.terminal_result is not TerminalResult.NIGHT_STOPPED_PRESERVED:
                self.assertNotIn(
                    "terminal_result",
                    payload,
                    f"{case.code.value} projected an unexecuted terminal result",
                )

            # The observation subprocess is gone here. Invoke the registered
            # public exit from a fresh process and assert its terminal state.
            if record.terminal_result is TerminalResult.NIGHT_STOPPED_PRESERVED:
                exited = refused
                exit_payload = payload
                self.assertEqual(exit_payload["exit_id"], record.exit_id)
                self.assertEqual(
                    exit_payload["terminal_result"],
                    TerminalResult.NIGHT_STOPPED_PRESERVED.value,
                )
                terminal = exit_payload["terminal_result"]
            elif case.code in {
                RefusalCode.TAIL_REQUIRES_ABANDON,
                RefusalCode.INTENT_TARGET_MALFORMED,
            }:
                if case.code is RefusalCode.INTENT_TARGET_MALFORMED:
                    quarantined = ledger_module.inspect_calibration_ledger(
                        self.ledger
                    )
                    self.assertEqual(quarantined.state, "intent")
                    before_rows = ReceiptCorpus(
                        ledger_module._scan_physical_ledger(
                            self.ledger.read_bytes()
                        ).receipts
                    )
                    self.assertEqual(
                        before_rows.one(event=ledger_module.APPEND_INTENT_EVENT)[
                            "event"
                        ],
                        ledger_module.APPEND_INTENT_EVENT,
                    )
                exited = self._run(
                    "abandon-tail",
                    "--operator-identity",
                    "witness-operator",
                    "--attestation-reason",
                    "executed orphaned-tail exit",
                )
                self.assertEqual(exited.returncode, 0, exited.stdout + exited.stderr)
                self.assertEqual(json.loads(exited.stdout)["inspection"]["state"], "clean")
                repaired = self._run("repair")
                self.assertEqual(
                    repaired.returncode, 0, repaired.stdout + repaired.stderr
                )
                repaired_payload = json.loads(repaired.stdout)
                self.assertEqual(repaired_payload["inspection"]["state"], "clean")
                if case.code is RefusalCode.INTENT_TARGET_MALFORMED:
                    after_rows = ReceiptCorpus(
                        ledger_module._scan_physical_ledger(
                            self.ledger.read_bytes()
                        ).receipts
                    )
                    self.assertEqual(
                        after_rows.one(event=ledger_module.ABANDONMENT_EVENT)[
                            "event"
                        ],
                        ledger_module.ABANDONMENT_EVENT,
                    )
                    self.assertFalse(
                        any(
                            row.get("schema_version") == "hostile.invalid.v1"
                            for row in after_rows
                        )
                    )
                terminal = repaired_payload["terminal_result"]
            elif case.code is RefusalCode.CUSTODY_COMPLETE_USE_RESUME:
                exited = self._run(
                    "resume-finalize",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    state["slot"],
                    "--plan",
                    str(state["plan"]),
                )
                self.assertEqual(exited.returncode, 0, exited.stdout + exited.stderr)
                terminal = json.loads(exited.stdout)["terminal_result"]
            elif case.code is RefusalCode.CUSTODY_PARTIAL:
                exited = self._run(
                    "abort-session",
                    "--session-id",
                    state["session_id"],
                    "--plan",
                    str(state["plan"]),
                    "--reason",
                    "executed partial-custody exit",
                )
                self.assertEqual(exited.returncode, 0, exited.stdout + exited.stderr)
                terminal = json.loads(exited.stdout)["terminal_result"]
            elif case.code is RefusalCode.LIVE_WRITER_CONTENTION:
                assert holder is not None
                self._terminate_and_reap_holder(holder)
                exited = self._run(
                    "resume-finalize",
                    "--session-id",
                    state["session_id"],
                    "--slot",
                    state["slot"],
                    "--plan",
                    str(state["plan"]),
                )
                self.assertEqual(exited.returncode, 0, exited.stdout + exited.stderr)
                terminal = json.loads(exited.stdout)["terminal_result"]
            elif case.code is RefusalCode.LEDGER_RECOVERY_REQUIRED:
                exited = self._run("repair")
                self.assertEqual(exited.returncode, 0, exited.stdout + exited.stderr)
                terminal = json.loads(exited.stdout)["terminal_result"]
            elif record.terminal_result is TerminalResult.SESSION_ABORTED:
                if case.code in {
                    RefusalCode.DISPLAY_ARM_FAILED,
                    RefusalCode.SAMPLER_NEVER_READY,
                    RefusalCode.ROLLOVER_GATE_TIMEOUT,
                    RefusalCode.WINDOW_EXHAUSTED,
                }:
                    status = self._run(
                        "session-status",
                        "--session-id",
                        state["session_id"],
                        "--plan",
                        str(state["plan"]),
                    )
                    self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
                    durable = json.loads(status.stdout)
                    self.assertEqual(durable["session_state"], "aborted")
                    self.assertEqual(
                        durable["abort_reason"],
                        {
                            RefusalCode.DISPLAY_ARM_FAILED: "display_arm_failed",
                            RefusalCode.SAMPLER_NEVER_READY: "powermetrics_never_ready",
                            RefusalCode.ROLLOVER_GATE_TIMEOUT: (
                                "pulse_calibration_rollover_gate_timeout"
                            ),
                            RefusalCode.WINDOW_EXHAUSTED: "window_exhausted",
                        }[case.code],
                    )
                    fresh = self._run(
                        "session-refusal",
                        "--session-id",
                        state["session_id"],
                        "--plan",
                        str(state["plan"]),
                    )
                    self.assertEqual(fresh.returncode, record.process_exit)
                    terminal = self._json_payload(fresh)["terminal_result"]
                else:
                    exit_state = state.get("open_state", state)
                    exited = self._run(
                        "abort-session",
                        "--session-id",
                        exit_state["session_id"],
                        "--plan",
                        str(exit_state["plan"]),
                        "--reason",
                        f"executed {case.code.value} exit",
                    )
                    self.assertEqual(exited.returncode, 0, exited.stdout + exited.stderr)
                    terminal = json.loads(exited.stdout)["terminal_result"]
            elif record.terminal_result is TerminalResult.READY_TO_ARM:
                reservation_corrections = {
                    RefusalCode.RESERVATION_INPUT_INVALID,
                    RefusalCode.RESERVATION_JSON_INVALID,
                    RefusalCode.PLAN_UNREADABLE,
                    RefusalCode.PLAN_HASH_MISMATCH,
                }
                rederive_corrections = {
                    RefusalCode.WRITER_BRACKET_REDERIVE_CONFLICT,
                    RefusalCode.FROZEN_PROTOCOL_INVALID,
                    RefusalCode.REDERIVE_OUTPUT_REQUIRED,
                    RefusalCode.REDERIVE_FAILED,
                    RefusalCode.OUTPUT_REQUIRES_REDERIVE,
                }
                if case.code in reservation_corrections:
                    if case.code is RefusalCode.RESERVATION_JSON_INVALID:
                        state["epoch_path"].write_text(
                            json.dumps(self.epoch) + "\n", encoding="utf-8"
                        )
                    corrected = self._run_corrected_script(
                        case.code,
                        self.reserve_script,
                        *self._reservation_args(state, execute=True),
                        durable_postcondition=lambda: self._reservation_postcondition(
                            state
                        ),
                    )
                    self.assertEqual(
                        corrected.returncode,
                        0,
                        corrected.stdout + corrected.stderr,
                    )
                    self.assertEqual(
                        json.loads(corrected.stdout)["status"],
                        "reserved",
                    )
                    evidence = corrected.public_evidence
                    assert evidence is not None
                    self.assertTrue(
                        any(
                            event.get("event")
                            == "calibration_pre_reserve_authorized"
                            for event in evidence.structured_events
                        )
                    )
                    terminal = TerminalResult.READY_TO_ARM.value
                elif case.code is RefusalCode.PRE_SLOT_NOT_READY:
                    self._execute_valid_writer(case.code, state)
                    terminal = TerminalResult.READY_TO_ARM.value
                elif case.code is RefusalCode.PRE_RESERVE_NOT_READY:
                    open_state = state["open_state"]
                    aborted = self._run(
                        "abort-session",
                        "--session-id",
                        open_state["session_id"],
                        "--plan",
                        str(open_state["plan"]),
                        "--reason",
                        "correct pre-reserve state",
                    )
                    self.assertEqual(aborted.returncode, 0, aborted.stdout + aborted.stderr)
                    inspection = ledger_module.inspect_calibration_ledger(self.ledger)
                    advanced = self._run(
                        "advance-head-pin",
                        "--session-id",
                        open_state["session_id"],
                        "--expected-sequence",
                        str(inspection.head_sequence),
                        "--expected-digest",
                        inspection.head_digest,
                        "--operator-identity",
                        "witness-operator",
                        "--attestation-reason",
                        "correct pre-reserve state",
                        "--execute",
                    )
                    self.assertEqual(advanced.returncode, 0, advanced.stdout + advanced.stderr)
                    self._commit_fixture("commit corrected head pin")
                    corrected = self._run_corrected_script(
                        case.code,
                        self.reserve_script,
                        *self._reservation_args(state, execute=True),
                        durable_postcondition=lambda: self._reservation_postcondition(
                            state
                        ),
                    )
                    self.assertEqual(
                        corrected.returncode,
                        0,
                        corrected.stdout + corrected.stderr,
                    )
                    self.assertEqual(json.loads(corrected.stdout)["status"], "reserved")
                    evidence = corrected.public_evidence
                    assert evidence is not None
                    self.assertTrue(
                        any(
                            event.get("event")
                            == "calibration_pre_reserve_authorized"
                            for event in evidence.structured_events
                        )
                    )
                    terminal = TerminalResult.READY_TO_ARM.value
                elif case.code is RefusalCode.TERMINAL_NOT_READY:
                    corrected_plan = self._open_session("session-terminal-corrected")
                    aborted = self._run(
                        "abort-session",
                        "--session-id",
                        "session-terminal-corrected",
                        "--plan",
                        str(corrected_plan),
                        "--reason",
                        "restore terminal state",
                    )
                    self.assertEqual(aborted.returncode, 0, aborted.stdout + aborted.stderr)
                    self.assertTrue(corrected_plan.is_file())
                    corrected = self._run_corrected_script(
                        case.code,
                        self.script,
                        "--ledger",
                        str(self.ledger),
                        "--head-pin",
                        str(self.pin),
                        "terminal-pin",
                        "--session-id",
                        "session-terminal-corrected",
                        durable_postcondition=lambda: {
                            "terminal_head_pin": dict(
                                ledger_module.terminal_head_pin_for_session(
                                    self.ledger,
                                    session_id="session-terminal-corrected",
                                )
                            )
                        },
                    )
                    self.assertEqual(
                        corrected.returncode,
                        0,
                        corrected.stdout + corrected.stderr,
                    )
                    terminal_pin = json.loads(corrected.stdout)
                    self.assertEqual(
                        terminal_pin,
                        dict(
                            corrected.public_evidence.durable_postcondition[
                                "terminal_head_pin"
                            ]
                        ),
                    )
                    terminal = TerminalResult.READY_TO_ARM.value
                elif case.code in rederive_corrections:
                    if case.code is RefusalCode.FROZEN_PROTOCOL_INVALID:
                        shutil.copy2(
                            REPO_ROOT
                            / "configs"
                            / "calibration"
                            / "powermetrics_fiducial"
                            / "protocol_v3.json",
                            self.repo
                            / "configs"
                            / "calibration"
                            / "powermetrics_fiducial"
                            / "protocol_v3.json",
                        )
                    self._write_valid_rederive_source(state["source"])
                    corrected = self._run_corrected_script(
                        case.code,
                        self.writer_script,
                        "--rederive-from",
                        str(state["source"]),
                        "--output",
                        str(state["output"]),
                        durable_postcondition=lambda: {
                            "status": "valid",
                            "output_sha256": hashlib.sha256(
                                state["output"].read_bytes()
                            ).hexdigest(),
                        },
                    )
                    self.assertEqual(
                        corrected.returncode,
                        0,
                        corrected.stdout + corrected.stderr,
                    )
                    self.assertTrue(state["output"].is_file())
                    self.assertEqual(json.loads(corrected.stdout)["status"], "valid")
                    self._execute_valid_writer(case.code, state)
                    terminal = TerminalResult.READY_TO_ARM.value
                else:
                    # Correct the writer tuple, lead authorization, or power
                    # policy named by the registry row, then run the exact
                    # under-lease gate that the live writer consumes.
                    self.assertIn(
                        case.code,
                        {
                            RefusalCode.WRITER_BRACKET_ARGUMENTS,
                            RefusalCode.QUIET_MAC_AUTH_REQUIRED,
                            RefusalCode.POWER_POLICY_REQUIRED,
                            # The registered correction for both
                            # derivation-only refusals is the ORDINARY writer
                            # tuple: on a matching epoch the operator drops
                            # --derivation-only and captures normally, and
                            # without a derivation-kind slot the ordinary
                            # bracket slot is the one that was actually
                            # reserved.  Both registry rows name
                            # writer_capture_valid_slot_finalized as their
                            # corrected success, which is exactly what
                            # _execute_valid_writer executes below.  The
                            # derivation-side correction -- opening a
                            # derivation-kind session and filling its declared
                            # slot -- is exercised end to end in
                            # tests/test_validate_powermetrics_fiducial_derivation_only.py.
                            RefusalCode.DERIVATION_ONLY_EPOCH_UNCHANGED,
                            RefusalCode.DERIVATION_ONLY_SESSION_KIND_REQUIRED,
                        },
                    )
                    self._execute_valid_writer(case.code, state)
                    terminal = TerminalResult.READY_TO_ARM.value
            else:  # pragma: no cover - every non-hard-stop row is explicit
                raise AssertionError(f"no terminal exit for {case.code.value}")
            self.assertEqual(terminal, record.terminal_result.value)
        finally:
            restore = state.get("restore")
            if restore is not None:
                restore()
            if holder is not None:
                self._terminate_and_reap_holder(holder)
        return refused

    def test_parameterized_durable_public_cli_witnesses(self) -> None:
        expected = {case.code for case in WITNESS_CASES}
        corpus = self.witness_corpus()
        executed = self.execute_cases(
            expected,
            corpus_generation_id=corpus.generation_id,
        )
        self.assertEqual(executed, expected)
        self.assertEqual(set(corpus.results), expected)
        self.assertEqual(
            corpus.ordered_codes,
            tuple(case.code for case in WITNESS_CASES),
        )
        self.assertTrue(
            all(result.code is code for code, result in corpus.results.items())
        )

    def test_logical_producer_delay_preserves_exact_evidence_bytes(self) -> None:
        # The logical writer is intentionally independent of discovery time.
        # A wall-clock-derived origin makes every governed byte a function of
        # how long earlier modules took, even though elapsed host time is not
        # part of this suspension-immunity contract.
        origin = _LOGICAL_WRITER_TEST_ORIGIN_S
        census_pid = os.getpid()
        census_command = (
            "Python /fixture/validate_powermetrics_fiducial.py "
            "--exit-case logical-producer-delay-immunity"
        )

        def capture(delay_s: float | None) -> tuple[bytes, bytes, bytes, bytes]:
            witness = type(self)(methodName="runTest")
            setup_complete = False
            try:
                witness.setUp()
                setup_complete = True
                marker = witness.repo / "writer-fixtures" / "producer-delay.json"
                fake_bin = witness.repo / "fake-bin"
                fake_bin.mkdir()
                fake_ps = fake_bin / "ps"
                fake_ps.write_text(
                    "#!/usr/bin/env python3\n"
                    "import os\n"
                    "print(os.environ['JW_FAKE_PS_OUTPUT'])\n",
                    encoding="utf-8",
                )
                fake_ps.chmod(0o755)
                witness.writer_env_overrides = {
                    "JW_FAKE_TIME_ORIGIN": repr(origin),
                    "PATH": os.pathsep.join(
                        (str(fake_bin), _fresh_cli_env()["PATH"])
                    ),
                    "JW_FAKE_PS_OUTPUT": f"{census_pid} {census_command}",
                }
                if delay_s is not None:
                    witness.writer_env_overrides.update(
                        {
                            "JW_FAKE_MLX_DELAY_ON_FENCE": "4",
                            "JW_FAKE_MLX_DELAY_S": repr(delay_s),
                            "JW_FAKE_MLX_DELAY_RESULT_PATH": str(marker),
                        }
                    )
                state = witness._state_real_writer(
                    "logical-producer-delay-immunity"
                )
                witness._execute_valid_writer(
                    RefusalCode.QUIET_MAC_AUTH_REQUIRED,
                    state,
                )
                custody = Path(state["custody_locator"])
                if delay_s is None:
                    self.assertFalse(marker.exists())
                else:
                    self.assertEqual(
                        json.loads(marker.read_text(encoding="utf-8")),
                        {"delay_s": delay_s, "fence": 4},
                    )
                self.assertFalse((custody / ".test-sampler-acks.jsonl").exists())
                events_bytes = (custody / "events.jsonl").read_bytes()
                census_rows = [
                    json.loads(line)
                    for line in events_bytes.splitlines()
                    if json.loads(line).get("event_type")
                    == validation_script.SAMPLER_CENSUS_DIAGNOSTIC
                ]
                self.assertEqual(
                    [row["metadata"]["findings"] for row in census_rows],
                    [[{"pid": census_pid, "command": census_command}]],
                    "the byte-exactness fixture must select one fixed census case",
                )
                return (
                    (custody / "instrument_evidence.json").read_bytes(),
                    events_bytes,
                    (custody / "raw" / "powermetrics.plist").read_bytes(),
                    (custody / "power_trace.csv").read_bytes(),
                )
            finally:
                if setup_complete:
                    witness.tearDown()
                witness.doCleanups()

        baseline = capture(None)
        delayed = capture(0.12)
        for artifact, delayed_bytes, baseline_bytes in zip(
            (
                "instrument_evidence.json",
                "events.jsonl",
                "raw/powermetrics.plist",
                "power_trace.csv",
            ),
            delayed,
            baseline,
            strict=True,
        ):
            with self.subTest(artifact=artifact):
                self.assertEqual(
                    delayed_bytes,
                    baseline_bytes,
                    (
                        f"{artifact} changed under logical producer delay: "
                        f"delayed_sha256={hashlib.sha256(delayed_bytes).hexdigest()} "
                        f"baseline_sha256={hashlib.sha256(baseline_bytes).hexdigest()}"
                    ),
                )

    def test_session_refusal_reports_window_exhausted_derivation_abort(self) -> None:
        state = self._state_window_exhausted_abort()
        refused = self._run(
            "session-refusal",
            "--session-id",
            state["session_id"],
            "--plan",
            str(state["plan"]),
        )
        payload = self._json_payload(refused)
        self.assertEqual(payload["code"], RefusalCode.WINDOW_EXHAUSTED.value)
        self.assertEqual(payload["terminal_result"], "session_aborted")
        self.assertEqual(
            refused.returncode,
            REFUSAL_BY_CODE[RefusalCode.WINDOW_EXHAUSTED].process_exit,
        )
        self.assertEqual(
            payload["context"]["durable_session_status"]["abort_reason"],
            "window_exhausted",
        )

    def test_abort_witness_payload_survives_nonowned_sampler_census_decoy(self) -> None:
        decoy_capture = self.repo / "powermetrics-decoy.plist"
        decoy = subprocess.Popen(
            [sys.executable, str(self.fake_sampler), "-o", str(decoy_capture)],
            cwd=self.repo,
            env=_fresh_cli_env() | {"JW_FAKE_SAMPLER_MODE": "never"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        fake_bin = self.repo / "fake-bin"
        fake_bin.mkdir()
        fake_ps = fake_bin / "ps"
        fake_ps.write_text(
            "#!/usr/bin/env python3\n"
            "import os\n"
            "print(os.environ['JW_FAKE_PS_OUTPUT'])\n",
            encoding="utf-8",
        )
        fake_ps.chmod(0o755)
        self.writer_env_overrides = {
            "PATH": os.pathsep.join((str(fake_bin), _fresh_cli_env()["PATH"])),
            "JW_FAKE_PS_OUTPUT": (
                f"{decoy.pid} Python {sys.executable} {self.fake_sampler} "
                f"-o {decoy_capture}"
            ),
        }
        try:
            case = next(
                item
                for item in WITNESS_CASES
                if item.code is RefusalCode.SAMPLER_NEVER_READY
            )
            refused = self._execute_case(case)
            payload = self._json_payload(refused)
            self.assertEqual(payload["code"], RefusalCode.SAMPLER_NEVER_READY.value)
            self.assertTrue(self.public_runner.observed_fake_sampler_pids)
            self.assertNotIn(decoy.pid, self.public_runner.observed_fake_sampler_pids)
            assert_no_owned_fake_sampler_survivors()
            census_events = [
                json.loads(line)
                for line in refused.stderr.splitlines()
                if line.startswith("{")
                and json.loads(line).get("event")
                == validation_script.SAMPLER_CENSUS_DIAGNOSTIC
            ]
            self.assertEqual(len(census_events), 1, refused.stderr)
            self.assertIn(
                decoy.pid,
                [finding["pid"] for finding in census_events[0]["findings"]],
            )
        finally:
            decoy.terminate()
            try:
                decoy.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                decoy.kill()
                decoy.wait(timeout=2.0)

    def test_diagnostic_routes_never_emit_ready_to_arm_under_live_lease(self) -> None:
        holder_code = (
            "import time; from pathlib import Path; "
            "from joulewise.calibration_ledger import CalibrationWriterLease; "
            f"lease=CalibrationWriterLease(Path({str(self.ledger)!r})); "
            "lease.acquire(); print('LEASED', flush=True); time.sleep(60)"
        )
        holder = self._start_holder(holder_code)
        try:
            _wait_for_exact_stdout_line(
                holder,
                "LEASED",
                description="diagnostic lease holder",
                teardown=lambda: self._terminate_and_reap_holder(holder),
            )
            audit = self._run("audit")
            observations = self._run(
                "audit-observations",
                "--baseline-sequence",
                "0",
                "--baseline-digest",
                GENESIS_DIGEST,
            )
            for completed, expected_status in (
                (audit, "audit_clean"),
                (observations, "observations_classified"),
            ):
                self.assertEqual(
                    completed.returncode, 0, completed.stdout + completed.stderr
                )
                payload = json.loads(completed.stdout)
                self.assertEqual(payload["status"], expected_status)
                self.assertNotIn("terminal_result", payload)
                self.assertNotIn("ready_to_arm", completed.stdout)
        finally:
            self._terminate_and_reap_holder(holder)

        state = self._state_reserved_mismatch()
        state["custody_locator"] = str(
            self.repo
            / "runs"
            / state["session_id"]
            / "instrument_validation"
            / state["attempt_id"]
        )
        validated = self._run(
            "validate-slot",
            "--session-id",
            state["session_id"],
            "--slot",
            state["slot"],
            "--attempt-id",
            state["attempt_id"],
            "--custody-locator",
            state["custody_locator"],
            "--identity-epoch-json",
            str(state["epoch_path"]),
            "--t1-bindings-json",
            str(state["t1_path"]),
        )
        self.assertEqual(validated.returncode, 0, validated.stdout + validated.stderr)
        self.assertEqual(json.loads(validated.stdout)["status"], "slot_validated")
        self.assertNotIn("terminal_result", json.loads(validated.stdout))
        self.assertNotIn("ready_to_arm", validated.stdout)

    def test_live_writer_state_uses_bounded_exact_lease_marker(self) -> None:
        state = self._state_live_writer()
        holder = state["holder"]
        try:
            self.assertIsNone(holder.poll())
        finally:
            self._terminate_and_reap_holder(holder)
        self.assertIsNotNone(holder.poll())


def run_valid_writer_load_proof(cycles: int) -> None:
    """Run representative public writers under CPU and filesystem contention."""

    if cycles < 1:
        raise ValueError("cycles must be positive")
    load = WitnessSandbox()
    load.repo.mkdir()
    worker_count = (os.cpu_count() or 2) + 1
    churn_path = load.root / "filesystem-churn"
    load_code = (
        "import os,subprocess,sys; from pathlib import Path; "
        f"workers={worker_count}; root=Path({str(churn_path)!r}); root.mkdir(); "
        "[subprocess.Popen([sys.executable,'-c','while True: pass']) for _ in range(workers)]; "
        "print('LOAD_READY',flush=True); i=0; "
        "exec(\"while True:\\n p=root/f'{i%8}'\\n p.write_text(str(i))\\n i+=1\")"
    )
    load_process = load.runner.start_owned(
        [sys.executable, "-c", load_code],
        cwd=load.repo,
        env=_fresh_cli_env(),
        label="cpu-filesystem-oversubscription",
    )
    _wait_for_exact_stdout_line(
        load_process,
        "LOAD_READY",
        description="load injector",
        teardown=load.close,
    )
    retries = 0
    started = time.monotonic()
    try:
        for index in range(cycles):
            witness = PublicGovernedExitWitnessTests(methodName="runTest")
            setup_complete = False
            try:
                witness.setUp()
                setup_complete = True
                state = witness._state_real_writer(f"load-proof-{index}")
                completed = witness._execute_valid_writer(
                    RefusalCode.QUIET_MAC_AUTH_REQUIRED,
                    state,
                )
                if completed.returncode != 0:
                    raise AssertionError(completed.stdout + completed.stderr)
            finally:
                if setup_complete:
                    witness.tearDown()
                    retries += len(witness.sandbox.cleanup_diagnostics)
                witness.doCleanups()
    finally:
        load.runner.terminate_owned(load_process)
        load.close()
    elapsed = time.monotonic() - started
    if owned_process_group_survivors():
        raise AssertionError(owned_process_group_survivors())
    print(
        f"P4_VALID_WRITER_LOOPS={cycles} CPU_WORKERS={worker_count} "
        f"TIMEOUTS=0 SURVIVORS=0 TEARDOWN_RETRIES={retries} "
        f"ELAPSED_S={elapsed:.3f}",
        flush=True,
    )


def run_hung_stage_watchdog_proof() -> None:
    """Prove a silent authenticated stage is killed within watchdog + 5 s."""

    sandbox = WitnessSandbox()
    sandbox.repo.mkdir()
    script = sandbox.repo / "hung_writer_stage.py"
    script.write_text("import time\ntime.sleep(600)\n", encoding="utf-8")
    started = time.monotonic()
    try:
        try:
            sandbox.runner.run(
                [sys.executable, script],
                cwd=sandbox.repo,
                env=_fresh_cli_env(),
                timeout=600.0,
                progress_probe=lambda: AuthenticatedProgress(0, "injected-hung-stage"),
                stage_idle_timeout_s=120.0,
            )
        except subprocess.TimeoutExpired:
            pass
        else:
            raise AssertionError("hung writer stage unexpectedly completed")
        elapsed = time.monotonic() - started
        if elapsed > 125.0:
            raise AssertionError(f"watchdog exceeded +5 s bound: {elapsed:.3f}")
    finally:
        sandbox.close()
    print(
        f"P4_HUNG_WATCHDOG_S=120.0 KILLED_S={elapsed:.3f} "
        "SURVIVORS=0 REGISTRY_EMPTY=1",
        flush=True,
    )


def _probe(item: tuple[str, float, str | None]) -> tuple[str, Mapping]:
    """Act as one small synthetic case inside a worker."""

    action, delay_s, marker = item
    time.sleep(delay_s)
    if action == "fail":
        raise RuntimeError("probe failure")
    if action == "die":
        os._exit(3)
    if action == "exit":
        raise SystemExit(0)
    if marker is not None:
        Path(marker).touch()
    return action, MappingProxyType({"pid": os.getpid()})


class WitnessProcessTests(unittest.TestCase):
    def test_results_keep_item_order_and_stay_read_only(self) -> None:
        results = _run_in_processes(
            _probe, [("slow", 0.5, None), ("fast", 0.0, None)], 2
        )
        self.assertEqual([action for action, _ in results], ["slow", "fast"])
        for _, evidence in results:
            self.assertNotEqual(evidence["pid"], os.getpid())
            with self.assertRaises(TypeError):
                evidence["pid"] = 0  # type: ignore[index]

    def test_failed_or_dead_worker_fails_and_starts_nothing_more(self) -> None:
        for action, error in (
            ("fail", RuntimeError), ("die", BrokenProcessPool), ("exit", RuntimeError)
        ):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as root:
                later = Path(root) / "later"
                # Whichever worker finishes first must fail, regardless of startup jitter.
                items = [
                    (action, 0.0, None),
                    (action, 0.0, None),
                    ("later", 0.0, str(later)),
                ]
                with self.assertRaises(error) as caught:
                    _run_in_processes(_probe, items, 2)
                if action == "exit":
                    self.assertIn("no result for", str(caught.exception))
                    self.assertIsInstance(caught.exception.__cause__, SystemExit)
                else:
                    self.assertIn("no result for", caught.exception.__notes__[-1])
                self.assertFalse(later.exists())

    def test_worker_checks_its_registries_even_if_the_case_raises(self) -> None:
        with (
            mock.patch.object(
                PublicGovernedExitWitnessTests, "_execute_witness_case", side_effect=ValueError("case")
            ),
            mock.patch(f"{__name__}.assert_no_owned_fake_sampler_survivors") as samplers,
            mock.patch(f"{__name__}.assert_no_owned_process_group_survivors") as groups,
            mock.patch(f"{__name__}.owned_thread_survivors", return_value=()) as threads,
        ):
            with self.assertRaisesRegex(ValueError, "case"):
                _execute_case_in_worker(WITNESS_CASES[0])
            for check in (samplers, groups, threads):
                check.assert_called_once_with()
            samplers.side_effect = AssertionError("sampler survived")
            with self.assertRaisesRegex(AssertionError, "sampler survived"):
                _execute_case_in_worker(WITNESS_CASES[0])
            self.assertEqual(groups.call_count, 2)

    def test_worker_reports_a_writer_its_case_left_running(self) -> None:
        sandbox = WitnessSandbox()
        self.addCleanup(sandbox.close)

        def leak(_case: WitnessCase) -> None:
            sandbox.start_owned_writer_thread(lambda stop: stop.wait(), label="left")

        with mock.patch.object(
            PublicGovernedExitWitnessTests, "_execute_witness_case", leak
        ):
            with self.assertRaisesRegex(AssertionError, "survivors: .*left"):
                _execute_case_in_worker(WITNESS_CASES[0])

    def test_only_hosted_runners_use_processes_by_default(self) -> None:
        hosted = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}
        for env, expected in (
            ({}, 1),
            (hosted, 4),
            (hosted | {"RUNNER_ENVIRONMENT": "self-hosted"}, 1),
            (hosted | {"JW_CALEXITS_WORKERS": "1"}, 1),
            ({"JW_CALEXITS_WORKERS": "2"}, 2),
        ):
            with (
                self.subTest(env=env),
                mock.patch.dict(os.environ, env, clear=True),
                mock.patch.object(os, "cpu_count", return_value=8),
            ):
                self.assertEqual(_witness_workers(), expected)
        for cpus, expected in ((2, 2), (None, 1)):
            with (
                self.subTest(cpus=cpus),
                mock.patch.dict(os.environ, hosted, clear=True),
                mock.patch.object(os, "cpu_count", return_value=cpus),
            ):
                self.assertEqual(_witness_workers(), expected)
        for invalid in ("0", "-1", "5", "", "many"):
            with (
                self.subTest(invalid=invalid),
                mock.patch.dict(os.environ, {"JW_CALEXITS_WORKERS": invalid}, clear=True),
                self.assertRaisesRegex(ValueError, "JW_CALEXITS_WORKERS"),
            ):
                _witness_workers()


class ResumeFinalizeAcceptanceUnderivableTests(unittest.TestCase):
    """CH-1 hardening: a None acceptance comparator refuses by name.

    When the authenticated acceptance artifact is missing or unauthenticatable
    at import time, ``PREFLIGHT_SYSTEMATIC_SCREEN_S`` is ``None``; the
    resume-finalize command must refuse with a named reason before touching
    any ledger path, never reach the comparison site and crash with a
    ``TypeError``.
    """

    def test_resume_finalize_refuses_when_comparator_underivable(self):
        import contextlib

        import scripts.recover_calibration_ledger as recover_mod
        import scripts.validate_powermetrics_fiducial as writer_mod

        stdout = io.StringIO()
        with mock.patch.object(
            writer_mod, "PREFLIGHT_SYSTEMATIC_SCREEN_S", None
        ):
            with contextlib.redirect_stdout(stdout):
                rc = recover_mod.main(
                    [
                        "--ledger",
                        "/nonexistent/joulewise-test/ledger.jsonl",
                        "--head-pin",
                        "/nonexistent/joulewise-test/head-pin.json",
                        "resume-finalize",
                        "--session-id",
                        "never-used",
                        "--slot",
                        "post",
                        "--plan",
                        "/nonexistent/joulewise-test/plan.json",
                    ]
                )
        self.assertNotEqual(rc, 0)
        payload = json.loads(stdout.getvalue().strip().splitlines()[-1])
        self.assertEqual(payload["status"], "refused")
        self.assertEqual(
            payload["code"], "calibration_frozen_protocol_invalid"
        )
        self.assertEqual(
            payload["context"]["reason"], "acceptance_artifact_underivable"
        )


if __name__ == "__main__":
    unittest.main()
