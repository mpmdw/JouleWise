#!/usr/bin/env python3
"""Launch and supervise the JouleWise magistrate without touching a repo tree.

The launchd process is a short tick.  When a launch is safe it forks a resident
supervisor, which retains the service lock and enforces the ruled stand-down
deadlines at ten-second resolution.  All mutable state is kept below the
configured magistrate custody root.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import datetime as dt
import fcntl
import fnmatch
import hashlib
import json
import math
import os
import plistlib
import re
import signal
import stat
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
from functools import partial
from pathlib import Path
from typing import Any, BinaryIO, Callable, Iterable, Mapping, Protocol, Sequence
from xml.parsers.expat import ExpatError


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) in sys.path:
    sys.path.remove(str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT))

from joulewise.night_gate import (  # noqa: E402
    HAZARD_PACK,
    NightPlan,
    ProbeResult,
    PLAN_MAX_AGE_S,
    PlanError,
    agent_census,
)
from joulewise.arm_retry import (  # noqa: E402
    terminal_window_release,
    terminal_zero_capture_refusal,
)
from joulewise.zero_capture_facts import zero_capture_facts  # noqa: E402
from scripts.run_night import (  # noqa: E402
    COURIER_DEADLINE_S,
    COURIER_LOCK_FRESH_S,
    deadman_epoch,
    make_probes,
)
from scripts.fixture_orphan_census import launch_observation  # noqa: E402
from scripts import quiet_interlock  # noqa: E402
from scripts.launch_align_r0 import (  # noqa: E402
    FENCE_NAME as DESK_FENCE_NAME,
    fence_lock as desk_fence_lock,
    read_fence as read_desk_fence,
)


SCHEMA = "joulewise.magistrate_watchdog_state.v1"
LOCK_SCHEMA = "joulewise.magistrate_lock.v1"
EVENT_SCHEMA = "joulewise.magistrate_event.v1"
DEFAULT_CUSTODY_ROOT = Path.home() / "night-custody" / "magistrate"
CANONICAL_REPO = Path("/Users/edr/code/JouleWise")
# An installed service has one authority, even in an alternate checkout or
# with a different HOME, rehearsal environment or --custody-root.
PRODUCTION_CUSTODY = Path("/Users/edr/night-custody/magistrate")
INSTALLED_SERVICE = Path("/Users/edr/Library/LaunchAgents/com.joulewise.magistrate.plist")
SESSION_BIN_ENV = "MAGISTRATE_SESSION_BIN"
CUSTODY_ROOT_ENV = "MAGISTRATE_WATCHDOG_CUSTODY_ROOT"
DEFAULT_SESSION_BIN = Path("/Users/edr/.local/bin/claude")
PROMPT_TEMPLATE = REPO_ROOT / "docs" / "process" / "MAGISTRATE_RELAUNCH_PROMPT.md"
RETIRED_V1_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "night_plan_v1_retired.json"
STOP_REPOSITORY = "https://github.com/mpmdw/JouleWise.git"
STOP_REF_GLOB = "refs/heads/ops/stop*"
POSITIVE_CONTROL_REF = "refs/heads/main"
DRIVER_PROBE_ARGV = ("/usr/bin/pgrep", "-lf", "[r]un_night\\.py")

# LEAD-MARGIN-01: 2b4476cb / hands-free-week file 15 introduced the resident
# fence and cooperative/TERM/KILL ladder. D-180 retained the span; D-181
# permits windows whenever the machine is quiet.
# PLAN=REQUEST at t0-180 s fences launches; the 90 s exit request is a
# courtesy. TERM at t0-90 s overrides it, then KILL at t0-60 s (PLAN2 A2,
# finding t2-12). PLAN_LEAD_S must stay >= REQUEST_LEAD_S: plan_span_active
# and relevant_standdown_plan depend on that order.
# The t0 census needs the magistrate, supervisor, and every Codex child gone.
# Real cooperative exits took 20-31 s after the request (magistrate events,
# c1/c2/d117), so REQUEST at t0-180 s leaves about 150 s of margin. The arm's
# own dwell measures contention after t0; agent-free time before t0 is not
# credited to it, which is why the lead is short.
# The 10 s resident poll fits the 90/30 s phase gaps (9/3 polls; nominal
# observation slack 80/20 s). launchd's 300 s StartInterval starts/recovers
# the supervisor and cannot guarantee these phases after supervisor failure.
# Blocked I/O or scheduling can also delay enforcement. The unchanged t0
# census refuses a surviving tree: this is the fail-closed backstop.
PLAN_LEAD_S = 180
REQUEST_LEAD_S = 180
TERM_LEAD_S = 90
KILL_LEAD_S = 60
STANDDOWN_EXIT_WITHIN_S = 90
# PLAN2 X1 launch liveness (s3-fence, interface J4): a HAZARD_PACK driver
# writes night/censuses.jsonl within seconds of launch (run_night.py, before
# the HAZARD branch). With no night/ record this long after t0 the launch is
# treated as abandoned, after the census-backed observation below.
LAUNCH_LIVENESS_S = 900
LAUNCH_ABANDONED_NAME = "launch_abandoned.json"
LAUNCH_ABANDONED_SCHEMA = "joulewise.launch_abandoned.v1"
TERMINAL_RELEASE_STATE_KEY = "released_terminal_windows"
# PLAN2 yield C: the driver's in-window alert files (joulewise/b5/driver.py
# YIELD_ALERT and YIELD_ALERT_SCHEMA; a test pins the match).
YIELD_ALERT_GLOB = "yield_alert-*.json"
YIELD_ALERT_SCHEMA = "joulewise.b5_yield_alert.v1"
YIELD_ALERT_FIELDS = ("code", "stage_id", "ordinal", "role", "planned", "present",
                      "succeeded", "min_valid", "status", "rc")
YIELD_ALERT_STATE_KEY = "queued_yield_alerts"
YIELD_ALERT_ERROR_KEY = "yield_alert_reader_errors"
# The driver writes about 400 bytes; anything far larger is queued unread.
YIELD_ALERT_MAX_BYTES = 64 * 1024
SUPERVISOR_POLL_S = 10
REMOTE_STOP_PROBE_CADENCE_S = 5 * 60
STOP_COOPERATIVE_S = 9 * 60
STOP_TERM_GRACE_S = 60
CLOCK_SKEW_LIMIT_S = 60
GENERIC_BACKOFF_S = (120, 300, 900, 1800, 3600)
USAGE_BACKOFF_S = (900, 1800, 3600, 7200, 7200)

# Keep this launch shape in one place.  The magistrate can change one tuple
# after the owed permission-prompt bench without touching supervisor logic.
SESSION_ARGV_AFTER_PROMPT = (
    "--output-format",
    "stream-json",
    "--verbose",
    "--permission-mode",
    "auto",
    "--permission-prompts",
    "none",
    "--model",
    "opus",
    "--effort",
    "high",
    "--allowedTools",
    "Read,Glob,Grep,Bash,Edit,Write,Agent,Task,Skill,ScheduleWakeup,SendMessage,ListAgents,TaskCreate,TaskUpdate,TaskList,"
    "mcp__claude_ai_Gmail__send_message,mcp__codex__codex,mcp__codex__codex-reply",
)

USAGE_EXHAUSTED_PATTERNS = (
    re.compile(r"\busage\s+limit(?:ed|\s+reached)?\b", re.IGNORECASE),
    re.compile(r"\bspend\s+limit\b", re.IGNORECASE),
    re.compile(r"\brate\s+limit(?:ed|\s+reached)?\b", re.IGNORECASE),
    re.compile(r"\brate_limit\b", re.IGNORECASE),
    re.compile(r"\bquota\s+(?:exceeded|exhausted)\b", re.IGNORECASE),
    re.compile(r"\b(?:limit|usage)\s+resets?(?:\s+(?:at|in))?\b", re.IGNORECASE),
    re.compile(r"\bhttp\s+429\b", re.IGNORECASE),
    re.compile(r"\bhit\s+(?:your|the)\s+(?:usage\s+)?limit\b", re.IGNORECASE),
)


def _load_retired_v1_keys() -> frozenset[str]:
    """Derive the retired-plan shape from the immutable golden fixture."""

    try:
        value = json.loads(RETIRED_V1_FIXTURE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"retired-v1 fixture is unavailable: {exc}") from exc
    if (
        not isinstance(value, Mapping)
        or value.get("schema") != "joulewise.night_plan.v1"
        or not all(isinstance(key, str) for key in value)
    ):
        raise RuntimeError("retired-v1 fixture is not the golden v1 object")
    return frozenset(value)


RETIRED_V1_KEYS = _load_retired_v1_keys()
# The frozen v1 producer emitted one exact required-key shape.  Keeping the
# required set tied to the same imported fixture prevents a second hand-coded
# legacy schema from drifting away from the positive identification rule.
RETIRED_V1_REQUIRED_KEYS = RETIRED_V1_KEYS


def is_retired_v1_plan(value: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    keys = set(value)
    return (
        value.get("schema") == "joulewise.night_plan.v1"
        and keys <= RETIRED_V1_KEYS
        and RETIRED_V1_REQUIRED_KEYS <= keys
    )


@dataclasses.dataclass(frozen=True)
class ProcessInfo:
    pid: int
    ppid: int
    start_time: str
    command: str


class ProcessTable(Protocol):
    def snapshot(self) -> Sequence[ProcessInfo]: ...

    def send_signal(self, pid: int, signum: int) -> None: ...


class Child(Protocol):
    pid: int

    def poll(self) -> int | None: ...


@dataclasses.dataclass(frozen=True)
class CensusObservation:
    empty: bool
    exit_code: int
    stdout: str
    stderr: str


@dataclasses.dataclass(frozen=True)
class StopObservation:
    state: str  # CLEAR, STOPPED, or NETWORK_UNCERTAIN
    detail: str


@dataclasses.dataclass(frozen=True)
class Decision:
    state: str
    reason: str
    launch: bool = False
    adopt: bool = False


@dataclasses.dataclass
class Dependencies:
    wall_now: Callable[[], dt.datetime]
    monotonic: Callable[[], float]
    census: Callable[[], CensusObservation]
    git_probe: Callable[[], StopObservation]
    processes: ProcessTable
    spawn: Callable[[Sequence[str], Path, Path, Path], Child]
    version_probe: Callable[[Path], str]
    sleep: Callable[[float], None]
    fixture_census: Callable[[], Mapping[str, Any]] | None = None
    driver_probe: Callable[[], CensusObservation] | None = None


class RealProcessTable:
    """A process table with a stable lstart token for PID-reuse protection."""

    def __init__(self, storage: Storage | None = None) -> None:
        self._storage = storage

    def snapshot(self) -> Sequence[ProcessInfo]:
        result = subprocess.run(
            ("/bin/ps", "-axo", "pid=,ppid=,lstart=,command="),
            check=False,
            capture_output=True,
            text=True,
            timeout=10,  # 2026-10-14: 1 s timed out at load average 30 to 44 and cost three relaunches
        )
        if result.returncode != 0:
            raise RuntimeError(f"ps failed: {result.stderr.strip()}")
        rows: list[ProcessInfo] = []
        for line in result.stdout.splitlines():
            parts = line.strip().split(None, 7)
            if len(parts) != 8:
                continue
            try:
                pid = int(parts[0])
                ppid = int(parts[1])
            except ValueError:
                continue
            rows.append(
                ProcessInfo(
                    pid=pid,
                    ppid=ppid,
                    start_time=" ".join(parts[2:7]),
                    command=parts[7],
                )
            )
        return rows

    def send_signal(self, pid: int, signum: int) -> None:
        try:
            _require_service(self._storage)
            os.kill(pid, signum)
        except ProcessLookupError:
            pass


class Storage:
    """Filesystem seam and the single guarded writer for watchdog custody."""

    _RESERVED_INTERLOCK_NAMES = frozenset({
        "watchdog.lock",
        "quiet-owner.log",
        "t17-s0-a1.admit",
        "t17-s0-a1.evaluate",
        "t17-s0-a1.intent",
    })

    def __init__(self, root: Path, *, dry_run: bool = False) -> None:
        self.permit: quiet_interlock.ServicePermit | None = None
        self.requested_root = root
        self.root = root.expanduser().resolve(strict=False)
        self.dry_run = dry_run
        self.would_write: list[str] = []

    def _is_deployed(self) -> bool:
        return self.permit is not None or _requires_interlock(self.root)

    @classmethod
    def _is_reserved_interlock_name(cls, name: str) -> bool:
        folded = unicodedata.normalize("NFC", name).casefold()
        if folded in cls._RESERVED_INTERLOCK_NAMES:
            return True
        if folded.startswith("quiet-") and folded.endswith(".commit"):
            return True
        if folded.startswith("t17-s0-a1."):
            return True
        dynamic = (
            quiet_interlock._LOCK,
            quiet_interlock._PEER,
            *(f"quiet-{stage}.commit" for stage in quiet_interlock._STAGES),
            *getattr(quiet_interlock, "_LEGACY", ()),
        )
        return any(folded == unicodedata.normalize("NFC", item).casefold() for item in dynamic)

    @staticmethod
    def _fd_canonical_path(descriptor: int) -> str | None:
        getpath = getattr(fcntl, "F_GETPATH", None)
        if getpath is None:
            return None
        raw = fcntl.fcntl(descriptor, getpath, b"\0" * 1024)
        return os.fsdecode(raw.split(b"\0", 1)[0])

    @staticmethod
    def _is_syntactic_canonical(path: Path) -> bool:
        text = str(path)
        return (
            path.is_absolute()
            and path.anchor == "/"
            and ".." not in path.parts
            and "." not in path.parts
            and "\\" not in text
            and "\x00" not in text
            and text == path.as_posix()
        )

    def _write_path(
        self,
        path: Path,
        *,
        abandonment: NightPlan | None = None,
        allow_root: bool = False,
    ) -> Path:
        if not isinstance(path, Path):
            raise RuntimeError("refusing write outside custody root: invalid path")
        deployed = self._is_deployed()
        candidate = path
        if not deployed and not candidate.is_absolute():
            candidate = candidate.expanduser()
        if not deployed and self.requested_root != self.root:
            try:
                rel = candidate.relative_to(self.requested_root)
            except ValueError:
                pass
            else:
                candidate = self.root / rel
        if not self._is_syntactic_canonical(candidate):
            if abandonment is not None:
                raise RuntimeError("invalid plan abandonment path")
            raise RuntimeError(f"refusing write outside custody root: {path}")
        if abandonment is not None:
            # The sole sibling write. It stays on this service's permit.
            custody = Path(abandonment.custody_root)
            expected = _night_dir(abandonment) / LAUNCH_ABANDONED_NAME
            if (
                not self._is_syntactic_canonical(custody)
                or custody.parent != self.root.parent
                or custody == self.root
                or candidate != expected
            ):
                raise RuntimeError("invalid plan abandonment path")
        else:
            try:
                relative = candidate.relative_to(self.root)
            except ValueError:
                raise RuntimeError(f"refusing write outside custody root: {candidate}") from None
            if relative == Path("."):
                if not allow_root:
                    raise RuntimeError(f"refusing write outside custody root: {candidate}")
            elif deployed and (
                unicodedata.normalize("NFC", relative.parts[0]).casefold() == ".desk-fence.lock"
                or self._is_reserved_interlock_name(relative.parts[0])
                or self._is_reserved_interlock_name(candidate.name)
            ):
                raise RuntimeError(f"refusing write outside custody root: {candidate}")
        _require_service(self)
        return candidate

    def _check_parent_on_miss(self, parent: int, target: Path, depth: int) -> None:
        # A missing leaf has no descriptor. Verify the last existing directory
        # before accepting the spelling or creating anything underneath it.
        actual = self._fd_canonical_path(parent)
        expected = Path(*target.parts[:depth - 1])
        if os.fstat(parent).st_uid != os.geteuid() or (actual is not None and actual != str(expected)):
            raise RuntimeError(f"refusing write outside custody root: {target}")

    def _open_dir_nofollow(
        self,
        scope: contextlib.ExitStack,
        target: Path,
        *,
        create_from: Path | None = None,
        deployed: bool,
    ) -> int:
        if not self._is_syntactic_canonical(target) or not target.name:
            raise RuntimeError(f"refusing write outside custody root: {target}")
        search = getattr(os, "O_SEARCH", getattr(os, "O_PATH", os.O_RDONLY))
        current = os.open("/", os.O_DIRECTORY | os.O_NOFOLLOW | search)
        scope.callback(os.close, current)
        create_depth = len(create_from.parts) if create_from is not None else None
        parts = target.parts[1:]
        for index, part in enumerate(parts):
            depth = index + 2
            is_last = index == len(parts) - 1
            at_or_below_create = create_depth is not None and depth >= create_depth
            want_rdonly = is_last or (deployed and at_or_below_create)
            flags = os.O_DIRECTORY | os.O_NOFOLLOW | (os.O_RDONLY if want_rdonly else search)
            try:
                nxt = os.open(part, flags, dir_fd=current)
            except FileNotFoundError:
                if create_depth is None or depth <= create_depth:
                    raise
                if deployed:
                    self._check_parent_on_miss(current, target, depth)
                # A search-only parent works for mkdirat, but cannot be
                # synchronized. Reopen the same directory through its handle.
                parent = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current)
                try:
                    _require_service(self)
                    try:
                        os.mkdir(part, 0o700, dir_fd=current)
                    except FileExistsError:
                        pass
                    self._fsync_dir_fd(parent)
                finally:
                    os.close(parent)
                nxt = os.open(part, flags, dir_fd=current)
            scope.callback(os.close, nxt)
            current = nxt
        info = os.fstat(current)
        if not stat.S_ISDIR(info.st_mode) or (deployed and info.st_uid != os.geteuid()):
            raise RuntimeError(f"refusing write outside custody root: {target}")
        if deployed:
            canonical = self._fd_canonical_path(current)
            if canonical is not None and canonical != str(target):
                raise RuntimeError(f"refusing write outside custody root: {target}")
        return current

    def _open_existing_dir_nofollow(
        self,
        scope: contextlib.ExitStack,
        target: Path,
        *,
        allow_missing_below: Path,
        deployed: bool,
    ) -> int | None:
        if not self._is_syntactic_canonical(target) or not target.name:
            raise RuntimeError(f"refusing write outside custody root: {target}")
        search = getattr(os, "O_SEARCH", getattr(os, "O_PATH", os.O_RDONLY))
        current = os.open("/", os.O_DIRECTORY | os.O_NOFOLLOW | search)
        scope.callback(os.close, current)
        missing_depth = len(allow_missing_below.parts)
        parts = target.parts[1:]
        for index, part in enumerate(parts):
            depth = index + 2
            is_last = index == len(parts) - 1
            flags = os.O_DIRECTORY | os.O_NOFOLLOW | (os.O_RDONLY if is_last else search)
            try:
                nxt = os.open(part, flags, dir_fd=current)
            except FileNotFoundError:
                if depth > missing_depth:
                    if deployed:
                        self._check_parent_on_miss(current, target, depth)
                    return None
                raise
            scope.callback(os.close, nxt)
            current = nxt
        info = os.fstat(current)
        if not stat.S_ISDIR(info.st_mode) or (deployed and info.st_uid != os.geteuid()):
            raise RuntimeError(f"refusing write outside custody root: {target}")
        if deployed:
            canonical = self._fd_canonical_path(current)
            if canonical is not None and canonical != str(target):
                raise RuntimeError(f"refusing write outside custody root: {target}")
        return current

    def _interlock_inodes(self, scope: contextlib.ExitStack) -> set[tuple[int, int]]:
        inodes: set[tuple[int, int]] = set()
        root_fd = self._open_dir_nofollow(scope, self.root, deployed=True)
        for name in os.listdir(root_fd):
            if not self._is_reserved_interlock_name(name):
                continue
            try:
                st = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            inodes.add((st.st_dev, st.st_ino))
        return inodes

    def _verify_abandonment_custody(
        self, scope: contextlib.ExitStack, custody: Path, *, deployed: bool
    ) -> None:
        root_parent_fd = self._open_dir_nofollow(scope, self.root.parent, deployed=deployed)
        custody_parent_fd = self._open_dir_nofollow(scope, custody.parent, deployed=deployed)
        custody_fd = self._open_dir_nofollow(scope, custody, deployed=deployed)
        if not os.path.samestat(os.fstat(root_parent_fd), os.fstat(custody_parent_fd)):
            raise RuntimeError("invalid plan abandonment path")
        root_fd = (
            self._open_dir_nofollow(scope, self.root, deployed=True)
            if deployed
            else self._open_existing_dir_nofollow(
                scope, self.root, allow_missing_below=Path("/"), deployed=False
            )
        )
        if root_fd is not None and os.path.samestat(os.fstat(custody_fd), os.fstat(root_fd)):
            raise RuntimeError("invalid plan abandonment path")

    def _open_parent_dir(
        self,
        scope: contextlib.ExitStack,
        target: Path,
        *,
        abandonment: NightPlan | None = None,
    ) -> tuple[int, set[tuple[int, int]]]:
        deployed = self._is_deployed()
        inodes = self._interlock_inodes(scope) if deployed else set()
        if abandonment is not None:
            custody = Path(abandonment.custody_root)
            self._verify_abandonment_custody(scope, custody, deployed=deployed)
            parent_fd = self._open_dir_nofollow(
                scope, target.parent, create_from=custody, deployed=deployed
            )
            return parent_fd, inodes
        create_from = self.root if deployed else Path("/")
        parent_fd = self._open_dir_nofollow(
            scope, target.parent, create_from=create_from, deployed=deployed
        )
        return parent_fd, inodes

    def _open_existing_parent_dir(
        self,
        scope: contextlib.ExitStack,
        target: Path,
        *,
        abandonment: NightPlan | None = None,
    ) -> tuple[int | None, set[tuple[int, int]]]:
        deployed = self._is_deployed()
        inodes = self._interlock_inodes(scope) if deployed else set()
        if abandonment is not None:
            custody = Path(abandonment.custody_root)
            self._verify_abandonment_custody(scope, custody, deployed=deployed)
            parent_fd = self._open_existing_dir_nofollow(
                scope, target.parent, allow_missing_below=custody, deployed=deployed
            )
            return parent_fd, inodes
        allow_missing = self.root if deployed else Path("/")
        parent_fd = self._open_existing_dir_nofollow(
            scope, target.parent, allow_missing_below=allow_missing, deployed=deployed
        )
        return parent_fd, inodes

    def _check_existing_leaf(
        self,
        parent_fd: int,
        leaf: str,
        parent_st: os.stat_result,
        *,
        deployed: bool,
        allow_existing: bool,
        interlock_inodes: set[tuple[int, int]],
    ) -> bool:
        try:
            st = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            return False
        if not allow_existing:
            raise FileExistsError(leaf)
        if (
            not stat.S_ISREG(st.st_mode)
            or st.st_nlink != 1
            or st.st_dev != parent_st.st_dev
            or (deployed and st.st_uid != os.geteuid())
            or (st.st_dev, st.st_ino) in interlock_inodes
            or (deployed and leaf not in os.listdir(parent_fd))
        ):
            raise RuntimeError(f"refusing write outside custody root: {leaf}")
        return True

    def _open_verified(
        self,
        parent_fd: int,
        leaf: str,
        expected_path: Path,
        parent_st: os.stat_result,
        flags: int,
        *,
        deployed: bool,
        interlock_inodes: set[tuple[int, int]],
    ) -> int:
        _require_service(self)
        descriptor = os.open(
            leaf, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=parent_fd
        )
        with contextlib.ExitStack() as close_on_fail:
            close_on_fail.callback(os.close, descriptor)
            fst = os.fstat(descriptor)
            lst = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
            canonical = self._fd_canonical_path(descriptor) if deployed else None
            if (
                not stat.S_ISREG(fst.st_mode)
                or fst.st_nlink != 1
                or fst.st_dev != parent_st.st_dev
                or not os.path.samestat(fst, lst)
                or (deployed and fst.st_uid != os.geteuid())
                or (fst.st_dev, fst.st_ino) in interlock_inodes
                or (canonical is not None and canonical != str(expected_path))
            ):
                raise RuntimeError(f"refusing write outside custody root: {expected_path}")
            close_on_fail.pop_all()
        return descriptor

    @contextlib.contextmanager
    def desk_mutex(self) -> Iterable[None]:
        """Join the launcher's existing fence lock without publishing anything."""
        _require_service(self)
        if self.permit is None:
            with desk_fence_lock(self.root, dry_run=self.dry_run):
                yield
            return
        with contextlib.ExitStack() as scope:
            try:
                target = self.root / ".desk-fence.lock"
                parent, inodes = self._open_existing_parent_dir(scope, target)
                if parent is None:
                    _recovery_hold(self, "missing desk directory")
                info = os.fstat(parent)
                if not self._check_existing_leaf(
                    parent, target.name, info, deployed=True, allow_existing=True,
                    interlock_inodes=inodes,
                ):
                    _recovery_hold(self, "missing desk mutex")
                fd = self._open_verified(
                    parent, target.name, target, info, os.O_RDWR, deployed=True,
                    interlock_inodes=inodes,
                )
                scope.callback(os.close, fd)
                before = os.fstat(fd)
                if before.st_mode & 0o022:
                    _recovery_hold(self, "unprotected desk mutex")
                _require_service(self)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                _require_service(self)
                current = os.stat(target.name, dir_fd=parent, follow_symlinks=False)
                if (not os.path.samestat(before, current) or current.st_nlink != 1
                        or current.st_uid != os.geteuid() or current.st_mode & 0o022
                        or target.name not in os.listdir(parent)):
                    _recovery_hold(self, "changed desk mutex")
                _require_service(self)
            except (OSError, RuntimeError, ValueError):
                _recovery_hold(self, "desk mutex unavailable")
            yield

    def validate_write_path(
        self,
        path: Path,
        *,
        abandonment: NightPlan | None = None,
        allow_existing: bool = True,
    ) -> Path:
        """Validate a destination path (including launch logs) without mutating disk."""
        target = self._write_path(path, abandonment=abandonment)
        deployed = self._is_deployed()
        with contextlib.ExitStack() as scope:
            parent_fd, inodes = self._open_existing_parent_dir(
                scope, target, abandonment=abandonment
            )
            if parent_fd is not None:
                self._check_existing_leaf(
                    parent_fd,
                    target.name,
                    os.fstat(parent_fd),
                    deployed=deployed,
                    allow_existing=allow_existing,
                    interlock_inodes=inodes,
                )
        _require_service(self)
        return target

    def open_append_file(self, path: Path) -> BinaryIO:
        """Safely open an unbuffered append-only log file inside validated custody."""
        target = self._write_path(path)
        if self.dry_run:
            raise RuntimeError(f"refusing write outside custody root: {target}")
        deployed = self._is_deployed()
        with contextlib.ExitStack() as scope:
            parent_fd, inodes = self._open_parent_dir(scope, target)
            parent_st = os.fstat(parent_fd)
            existed = self._check_existing_leaf(
                parent_fd,
                target.name,
                parent_st,
                deployed=deployed,
                allow_existing=True,
                interlock_inodes=inodes,
            )
            descriptor = self._open_verified(
                parent_fd,
                target.name,
                target,
                parent_st,
                os.O_APPEND | os.O_CREAT | os.O_WRONLY,
                deployed=deployed,
                interlock_inodes=inodes,
            )
            with contextlib.ExitStack() as close_on_fail:
                close_on_fail.callback(os.close, descriptor)
                if not existed:
                    self._fsync_dir_fd(parent_fd)
                _require_service(self)
                handle = os.fdopen(descriptor, "ab", buffering=0)
                close_on_fail.pop_all()
                return handle

    def exists(self, path: Path) -> bool:
        return path.exists() or path.is_symlink()

    def read_text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")

    def read_bytes(self, path: Path) -> bytes:
        return path.read_bytes()

    def read_bytes_bounded(self, path: Path, limit: int) -> bytes:
        """At most ``limit + 1`` bytes, so a caller can tell an oversized file."""
        with path.open("rb") as handle:
            return handle.read(limit + 1)

    def list_directory(self, path: Path) -> Sequence[Path]:
        # Unlike glob/exists, iterdir propagates unreadable-directory errors.
        return list(path.iterdir())

    def glob_plans(self) -> Sequence[Path]:
        return sorted(self.root.parent.glob("*/night_plan.json"))

    def mkdir(self, path: Path) -> None:
        target = self._write_path(path, allow_root=True)
        if self.dry_run:
            self.would_write.append(f"mkdir {target}")
            return
        deployed = self._is_deployed()
        create_from = self.root if deployed else Path("/")
        with contextlib.ExitStack() as scope:
            self._open_dir_nofollow(scope, target, create_from=create_from, deployed=deployed)

    def atomic_json(self, path: Path, value: Mapping[str, Any]) -> None:
        data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
        self.atomic_bytes(path, data)

    def _write_and_close(self, descriptor: int, data: bytes) -> None:
        try:
            view = memoryview(data)
            while view:
                _require_service(self)
                written = os.write(descriptor, view)
                if written <= 0:
                    raise OSError("service write made no progress")
                view = view[written:]
            _require_service(self)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def atomic_bytes(self, path: Path, data: bytes) -> None:
        target = self._write_path(path)
        if self.dry_run:
            self.would_write.append(f"atomic_write {target} ({len(data)} bytes)")
            return
        deployed = self._is_deployed()
        with contextlib.ExitStack() as scope:
            parent_fd, inodes = self._open_parent_dir(scope, target)
            parent_st = os.fstat(parent_fd)
            self._check_existing_leaf(
                parent_fd,
                target.name,
                parent_st,
                deployed=deployed,
                allow_existing=True,
                interlock_inodes=inodes,
            )
            tmp_name = f".{target.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
            descriptor = self._open_verified(
                parent_fd,
                tmp_name,
                target.with_name(tmp_name),
                parent_st,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                deployed=deployed,
                interlock_inodes=inodes,
            )
            self._write_and_close(descriptor, data)
            self._check_existing_leaf(
                parent_fd,
                target.name,
                parent_st,
                deployed=deployed,
                allow_existing=True,
                interlock_inodes=inodes,
            )
            _require_service(self)
            os.replace(tmp_name, target.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            self._fsync_dir_fd(parent_fd)

    def exclusive_json(self, path: Path, value: Mapping[str, Any],
                       *, abandonment: NightPlan | None = None) -> None:
        data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
        target = self._write_path(path, abandonment=abandonment)
        if self.dry_run:
            self.would_write.append(f"exclusive_write {target} ({len(data)} bytes)")
            return
        deployed = self._is_deployed()
        with contextlib.ExitStack() as scope:
            parent_fd, inodes = self._open_parent_dir(scope, target, abandonment=abandonment)
            parent_st = os.fstat(parent_fd)
            self._check_existing_leaf(
                parent_fd,
                target.name,
                parent_st,
                deployed=deployed,
                allow_existing=False,
                interlock_inodes=inodes,
            )
            descriptor = self._open_verified(
                parent_fd,
                target.name,
                target,
                parent_st,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                deployed=deployed,
                interlock_inodes=inodes,
            )
            self._write_and_close(descriptor, data)
            self._fsync_dir_fd(parent_fd)

    def append_jsonl(self, path: Path, value: Mapping[str, Any]) -> None:
        data = (json.dumps(value, sort_keys=True) + "\n").encode("utf-8")
        target = self._write_path(path)
        if self.dry_run:
            self.would_write.append(f"append {target} ({len(data)} bytes)")
            return
        deployed = self._is_deployed()
        with contextlib.ExitStack() as scope:
            parent_fd, inodes = self._open_parent_dir(scope, target)
            parent_st = os.fstat(parent_fd)
            existed = self._check_existing_leaf(
                parent_fd,
                target.name,
                parent_st,
                deployed=deployed,
                allow_existing=True,
                interlock_inodes=inodes,
            )
            descriptor = self._open_verified(
                parent_fd,
                target.name,
                target,
                parent_st,
                os.O_APPEND | os.O_CREAT | os.O_WRONLY,
                deployed=deployed,
                interlock_inodes=inodes,
            )
            self._write_and_close(descriptor, data)
            if not existed:
                self._fsync_dir_fd(parent_fd)

    def unlink(self, path: Path) -> None:
        target = self._write_path(path)
        if self.dry_run:
            self.would_write.append(f"unlink {target}")
            return
        deployed = self._is_deployed()
        with contextlib.ExitStack() as scope:
            parent_fd, inodes = self._open_existing_parent_dir(scope, target)
            if parent_fd is None:
                return
            parent_st = os.fstat(parent_fd)
            existed = self._check_existing_leaf(
                parent_fd,
                target.name,
                parent_st,
                deployed=deployed,
                allow_existing=True,
                interlock_inodes=inodes,
            )
            if not existed:
                return
            _require_service(self)
            try:
                os.unlink(target.name, dir_fd=parent_fd)
            except FileNotFoundError:
                return
            self._fsync_dir_fd(parent_fd)

    def _fsync_dir_fd(self, descriptor: int) -> None:
        _require_service(self)
        os.fsync(descriptor)

    def _fsync_dir(self, path: Path) -> None:
        deployed = self._is_deployed()
        with contextlib.ExitStack() as scope:
            descriptor = self._open_dir_nofollow(scope, path, deployed=deployed)
            self._fsync_dir_fd(descriptor)


def _probe_runner(argv: tuple[str, ...], *, storage: Storage | None = None) -> ProbeResult:
    _require_service(storage)
    started = time.monotonic_ns()
    _require_service(storage)
    try:
        result = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,  # magistrate bench 2026-09-03: 2 s produced spurious NETWORK_UNCERTAIN holds on slow links
        )
        return ProbeResult(
            argv=argv,
            exit_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
            monotonic_ns=max(started, time.monotonic_ns()),
        )
    except Exception as exc:
        return ProbeResult(
            argv=argv,
            exit_code=-1,
            stdout="",
            stderr=f"{type(exc).__name__}: {exc}",
            monotonic_ns=max(started, time.monotonic_ns()),
        )


def production_census(*, storage: Storage | None = None) -> CensusObservation:
    probes = _observe(storage, make_probes)
    result, refusal = _observe(storage, lambda: agent_census(probes))
    return CensusObservation(
        empty=refusal is None,
        exit_code=result.exit_code,
        stdout=result.stdout,
        stderr=result.stderr,
    )


def production_driver_probe(*, storage: Storage | None = None) -> CensusObservation:
    run = _probe_runner if storage is None else partial(_probe_runner, storage=storage)
    result = _observe(storage, lambda: run(DRIVER_PROBE_ARGV))
    return CensusObservation(
        empty=result.exit_code == 1,
        exit_code=result.exit_code,
        stdout=result.stdout,
        stderr=result.stderr,
    )


def remote_stop_probe(*, probe_allowed: Callable[[], bool] | None = None,
                      storage: Storage | None = None) -> StopObservation:
    argv = (
        "/usr/bin/git",
        "-c",
        "credential.helper=",
        "-c",
        "credential.helper=!false",
        "ls-remote",
        "--exit-code",
        STOP_REPOSITORY,
        POSITIVE_CONTROL_REF,
        STOP_REF_GLOB,
    )
    environment = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1")
    skipped = StopObservation("NOT_PROBED", "remote stop probe skipped during plan span")
    try:
        if probe_allowed is not None and not probe_allowed():
            return skipped
        _require_service(storage)
        result = subprocess.run(
            argv, check=False, capture_output=True, text=True, timeout=10, env=environment,
        )
        # A completed transport may have straddled the fence. Keep the prior
        # observation in that case, as for any other suppressed refresh.
        if probe_allowed is not None and not probe_allowed():
            return skipped
    except Exception as exc:
        return StopObservation("NETWORK_UNCERTAIN", f"stop probe exception: {exc}")
    if result.returncode != 0:
        return StopObservation("NETWORK_UNCERTAIN", f"stop probe rc={result.returncode}: {result.stderr.strip()}")

    main = False
    stops = []
    for line in result.stdout.splitlines():
        oid, _, ref = line.partition("\t")
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid):
            return StopObservation("NETWORK_UNCERTAIN", "malformed stop probe row")
        if ref == POSITIVE_CONTROL_REF:
            main = True
        elif fnmatch.fnmatchcase(ref, STOP_REF_GLOB):
            stops.append(line)
        else:
            return StopObservation("NETWORK_UNCERTAIN", "unexpected ref in stop probe")
    if not main:
        return StopObservation("NETWORK_UNCERTAIN", "positive control missing from stop probe")
    if stops:
        return StopObservation("STOPPED", "\n".join(stops))
    return StopObservation("CLEAR", "stop branch absent; positive control present")


def real_spawn(argv: Sequence[str], cwd: Path, stdout_path: Path, stderr_path: Path,
               *, storage: Storage | None = None) -> Child:
    # These are three separate effects. Close earlier logs on any loss.
    def open_log(path: Path) -> BinaryIO:
        _require_service(storage)
        if storage is not None:
            return storage.open_append_file(path)
        return path.open("ab", buffering=0)

    with open_log(stdout_path) as stdout_handle:
        with open_log(stderr_path) as stderr_handle:
            command = list(argv)
            _require_service(storage)
            return subprocess.Popen(
                command,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=stdout_handle,
                stderr=stderr_handle,
                start_new_session=True,
                close_fds=True,
            )


def version_probe(binary: Path, *, storage: Storage | None = None) -> str:
    _require_service(storage)
    result = subprocess.run(
        (str(binary), "--version"),
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"session binary --version failed rc={result.returncode}")
    return result.stdout.strip()


def real_dependencies(storage: Storage | None = None) -> Dependencies:
    return Dependencies(
        wall_now=lambda: dt.datetime.now().astimezone(),
        monotonic=time.monotonic,
        census=partial(production_census, storage=storage),
        driver_probe=partial(production_driver_probe, storage=storage),
        git_probe=remote_stop_probe,
        processes=RealProcessTable(storage),
        spawn=real_spawn,
        version_probe=partial(version_probe, storage=storage),
        sleep=time.sleep,
        fixture_census=lambda: _observe(storage, launch_observation),
    )


def current_boot_id(*, storage: Storage | None = None) -> str:
    """Return a stable identifier for this boot without writing machine state."""

    _require_service(storage)
    try:
        result = subprocess.run(
            ("/usr/sbin/sysctl", "-n", "kern.boottime"),
            check=False,
            capture_output=True,
            text=True,
            timeout=1,
        )
    except Exception:
        result = None
    if result is not None and result.returncode == 0 and result.stdout.strip():
        return "kern.boottime:" + result.stdout.strip()
    # time.monotonic() is boot-relative on the deployment Mac.  Quantizing the
    # derived wall origin absorbs scheduler jitter while still changing after a
    # reboot even when sysctl is unavailable.
    boot_origin_minute = round((time.time() - time.monotonic()) / 60.0) * 60
    return f"monotonic-origin-minute:{boot_origin_minute:.0f}"


def initial_state() -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "state": "BOOT",
        "transition_seq": 0,
        "activation_id": None,
        "activation_spawn_epoch_s": None,
        "resident_session": None,
        "attempt": 0,
        "backoff_index": 0,
        "usage_backoff_index": 0,
        "generic_backoff_index": 0,
        "next_eligible_monotonic": 0.0,
        "next_eligible_epoch_s": 0.0,
        "backoff_boot_id": None,
        "notice_pending": [],
        "last_clock": None,
        "clock_sane_samples": 0,
        "clock_drain": False,
        "resident_hold_drain": None,
        "standdown_phase": None,
    }


def load_state(storage: Storage) -> dict[str, Any]:
    path = storage.root / "state.json"
    if not storage.exists(path):
        return initial_state()
    try:
        value = json.loads(storage.read_text(path))
    except (OSError, ValueError):
        value = initial_state()
        value["state_error"] = "state.json unreadable; launch held until rewritten"
        value["state"] = "HOLD_UNSAFE"
        return value
    if not isinstance(value, dict) or value.get("schema") != SCHEMA:
        value = initial_state()
        value["state_error"] = "state.json schema invalid; launch held until rewritten"
        value["state"] = "HOLD_UNSAFE"
    return value


@dataclasses.dataclass(frozen=True)
class PlanDiagnostic:
    kind: str
    reason: str | None
    path: Path
    detail: str


@dataclasses.dataclass(frozen=True)
class PlanSnapshot:
    plans: tuple[NightPlan, ...]
    errors: tuple[str, ...]
    diagnostics: tuple[PlanDiagnostic, ...]


def _activation_spawn_epoch_s(state: Mapping[str, Any]) -> float | None:
    value = state.get("activation_spawn_epoch_s")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _plan_event_key(
    activation_id: str,
    activation_spawn_epoch_s: float | None,
    plan_dir: str,
    kind: str,
    detail: str,
) -> tuple[str, float | None, str, str, str]:
    digest = hashlib.sha256(detail.encode("utf-8")).hexdigest()
    return activation_id, activation_spawn_epoch_s, plan_dir, kind, digest


def recorded_plan_event_keys(
    storage: Storage,
    activation_id: str,
    activation_spawn_epoch_s: float | None = None,
) -> set[tuple[str, float | None, str, str, str]]:
    keys: set[tuple[str, float | None, str, str, str]] = set()
    path = storage.root / "events.jsonl"
    if not storage.exists(path):
        return keys
    try:
        lines = storage.read_text(path).splitlines()
    except OSError:
        return keys
    for line in lines:
        try:
            event = json.loads(line)
        except (TypeError, ValueError):
            continue
        if (
            not isinstance(event, Mapping)
            or event.get("activation_id") != activation_id
            or event.get("activation_spawn_epoch_s") != activation_spawn_epoch_s
        ):
            continue
        plan_dir = event.get("plan_dir")
        kind = event.get("kind")
        digest = event.get("detail_sha256")
        if all(isinstance(item, str) for item in (plan_dir, kind, digest)):
            keys.add(
                (
                    activation_id,
                    activation_spawn_epoch_s,
                    plan_dir,
                    kind,
                    digest,
                )
            )
    return keys


def record_plan_diagnostics(
    storage: Storage,
    diagnostics: Iterable[PlanDiagnostic],
    *,
    activation_id: str,
    activation_spawn_epoch_s: float | None = None,
) -> None:
    seen = recorded_plan_event_keys(
        storage, activation_id, activation_spawn_epoch_s
    )
    for diagnostic in diagnostics:
        plan_dir = str(diagnostic.path.parent.resolve(strict=False))
        detail = diagnostic.detail[:4000]
        key = _plan_event_key(
            activation_id,
            activation_spawn_epoch_s,
            plan_dir,
            diagnostic.kind,
            detail,
        )
        if key in seen:
            continue
        storage.append_jsonl(
            storage.root / "events.jsonl",
            {
                "schema": EVENT_SCHEMA,
                "kind": diagnostic.kind,
                "reason": diagnostic.reason,
                "activation_id": activation_id,
                "activation_spawn_epoch_s": activation_spawn_epoch_s,
                "plan_dir": plan_dir,
                "plan_path": str(diagnostic.path.resolve(strict=False)),
                "detail": detail,
                "detail_sha256": key[-1],
                "epoch_s": time.time(),
            },
        )
        seen.add(key)


def load_plans(storage: Storage, *, now_epoch_s: float | None = None) -> PlanSnapshot:
    """Combine scanned and installed plans, deduplicated by resolved identity."""

    plans: list[NightPlan] = []
    errors: list[str] = []
    diagnostics: list[PlanDiagnostic] = []
    seen: set[tuple[str, Path]] = set()
    observed_now = time.time() if now_epoch_s is None else now_epoch_s
    for path in storage.glob_plans():
        try:
            text = storage.read_text(path)
        except OSError as exc:
            detail = f"{type(exc).__name__}: {exc}"
            diagnostics.append(
                PlanDiagnostic("plan_unreadable", "night_plan_unreadable", path, detail)
            )
            errors.append(f"night_plan_unreadable {path}: {detail}")
            continue
        try:
            raw: object = json.loads(text)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            diagnostics.append(
                PlanDiagnostic("plan_unreadable", "night_plan_unreadable", path, detail)
            )
            errors.append(f"night_plan_unreadable {path}: {detail}")
            continue
        if is_retired_v1_plan(raw):
            diagnostics.append(
                PlanDiagnostic(
                    "plan_retired_v1",
                    None,
                    path,
                    "positively identified retired schema joulewise.night_plan.v1",
                )
            )
            continue
        try:
            plan = NightPlan.from_mapping(raw)  # type: ignore[arg-type]
            if plan.authored_epoch_s > observed_now:
                raise PlanError(
                    "night_plan_malformed", "plan authored_epoch_s is in the future"
                )
            deadman_epoch(plan)
        except (PlanError, OverflowError, ValueError) as exc:
            detail = f"{type(exc).__name__}: {exc}"
            diagnostics.append(
                PlanDiagnostic("plan_malformed", "night_plan_malformed", path, detail)
            )
            errors.append(f"night_plan_malformed {path}: {exc}")
            continue
        key = (plan.plan_id, path.resolve(strict=False))
        if key not in seen:
            seen.add(key)
            plans.append(plan)
    try:
        plans.extend(_installed_agent_plans(
            dt.datetime.fromtimestamp(observed_now, tz=dt.timezone.utc), storage, seen=seen, errors=errors))
    except (OSError, ValueError, OverflowError) as exc:
        errors.append(f"installed_agent_fence: {exc}")
    return PlanSnapshot(tuple(plans), tuple(errors), tuple(diagnostics))


def _installed_agent_plans(
    now: dt.datetime, storage: Storage, *, launch_agents_dir: Path | None = None,
    seen: set[tuple[str, Path]] | None = None,
    errors: list[str] | None = None,
) -> list[NightPlan]:
    """Read installed agents independently of custody discovery; fail closed."""
    directory = launch_agents_dir or Path.home() / "Library" / "LaunchAgents"
    try:
        entries = set(storage.list_directory(directory))
    except FileNotFoundError:
        # No LaunchAgents directory means no installed plist; a dangling
        # directory symlink is unreadable and must still fail closed.
        if storage.exists(directory):
            raise ValueError(f"unreadable LaunchAgents directory: {directory}")
        return []
    plans = []
    seen = set() if seen is None else seen
    for label in ("com.joulewise.night", "com.joulewise.night.deadman"):
        plist = directory / f"{label}.plist"
        if plist not in entries:
            continue
        try:
            document = plistlib.loads(storage.read_bytes(plist))
            argv = document["ProgramArguments"]
            if not isinstance(argv, list) or not all(isinstance(arg, str) for arg in argv):
                raise ValueError("ProgramArguments must be a string array")
            if argv.count("--plan") != 1:
                raise ValueError("ProgramArguments must contain exactly one --plan")
            plan_path = Path(argv[argv.index("--plan") + 1])
            if not plan_path.is_absolute():
                raise ValueError("installed --plan must be absolute")
            plan = NightPlan.from_mapping(json.loads(storage.read_text(plan_path)))
            if plan.authored_epoch_s > now.timestamp():
                raise ValueError("installed plan authored_epoch_s is in the future")
            deadman_epoch(plan)
            # Validate every installed plist even when its plan was already
            # scanned, or the night and deadman plists name the same plan.
            key = (plan.plan_id, plan_path.resolve(strict=False))
            if key not in seen:
                seen.add(key)
                plans.append(plan)
        except Exception as exc:  # any content fault (e.g. a malformed <date> raises
            # AttributeError, deep nesting RecursionError) must hold and drain, never escape.
            if errors is None:
                raise ValueError(f"unreadable installed agent {plist}: {exc}") from exc
            # Keep readable siblings for their absolute drain deadlines, while
            # the snapshot error still holds launches and drains the resident.
            errors.append(f"installed_agent_fence: unreadable installed agent {plist}: {exc}")
    return plans


def installed_agent_fence(
    now: dt.datetime, storage: Storage, *, launch_agents_dir: Path | None = None,
    state: Mapping[str, Any] | None = None,
) -> str | None:
    plans = _installed_agent_plans(now, storage, launch_agents_dir=launch_agents_dir)
    return "; ".join(f"installed_plan:{plan.plan_id}" for plan in plans
                     if plan_span_active(plan, now.timestamp(), storage, state)) or None


def plan_completion_epoch(plan: NightPlan) -> float:
    return plan.t0_epoch_s + plan.window_max_s + COURIER_DEADLINE_S


def _terminal_refusal_result(night: Path, storage: Storage) -> Mapping[str, Any] | None:
    try:
        result = json.loads(storage.read_text(night / "result.json"))
    except (OSError, ValueError, TypeError):
        return None
    return result if isinstance(result, dict) and result.get("verdict") == "REFUSED" else None


def _delivered_zero_capture_refusal(
    plan: NightPlan, now_epoch_s: float, storage: Storage
) -> bool:
    night = Path(plan.custody_root) / "night"
    if not storage.exists(night / "courier.sent") or storage.exists(night / "chain.started"):
        return False
    result = _terminal_refusal_result(night, storage)
    if result is None or result.get("plan_id") != plan.plan_id:
        return False
    ended = result.get("ended_epoch_s")
    if (not isinstance(ended, (int, float)) or isinstance(ended, bool)
            or not math.isfinite(ended) or ended > now_epoch_s):
        return False
    try:
        receipt = json.loads(storage.read_text(night / "receipt.json"))
    except (OSError, ValueError, TypeError):
        return False
    return (terminal_zero_capture_refusal(result, receipt).allowed
            and zero_capture_facts(plan).clean)


def _release_key(plan: NightPlan, storage: Storage) -> str | None:
    try:
        digest = hashlib.sha256(storage.read_bytes(
            Path(plan.custody_root) / "night" / "result.json")).hexdigest()
    except OSError:
        return None
    return f"{plan.plan_id}:{plan.custody_root}:{digest}"


def _watchdog_state(
    plan: NightPlan, storage: Storage, state: Mapping[str, Any] | None
) -> Mapping[str, Any]:
    if state is not None:
        return state
    # evidence_night passes Storage(plan custody root); the watchdog state
    # is a sibling under the same night-custody parent.
    custody = Path(plan.custody_root).expanduser().resolve(strict=False)
    state_storage = (Storage(custody.parent / "magistrate")
                     if storage.root == custody else storage)
    return load_state(state_storage)


def _release_observed(
    plan: NightPlan, storage: Storage, state: Mapping[str, Any] | None
) -> bool:
    state = _watchdog_state(plan, storage, state)
    released = state.get("released_zero_capture_refusals", [])
    key = _release_key(plan, storage)
    return key is not None and isinstance(released, list) and key in released


# ---------------------------------------------------------------------------
# PLAN2 X1: terminal-window and launch-liveness early release.
#
# Both reuse the zero-capture release shape: the custody files only make a
# plan a release *candidate*; decide() records the release, one way, only on
# a tick where the agent census is empty, the driver probe is empty and no
# live process names the plan's custody root. They are latched under their
# own state key, so evidence_night's D-182 successor check, which reads
# released_zero_capture_refusals, is unchanged.


def _night_dir(plan: NightPlan) -> Path:
    return Path(plan.custody_root) / "night"


def _terminal_window_kind(
    plan: NightPlan, now_epoch_s: float, storage: Storage
) -> str | None:
    """The allowed terminal shape for this plan's custody files, or None."""

    night = _night_dir(plan)
    try:
        result: object = json.loads(storage.read_text(night / "result.json"))
    except (OSError, ValueError, TypeError):
        return None
    decision = terminal_window_release(
        result, plan_id=plan.plan_id, receipt_class=plan.receipt_class,
        now_epoch_s=now_epoch_s,
        chain_started=storage.exists(night / "chain.started"),
        chain_exited=storage.exists(night / "chain.exited"),
        courier_sent=storage.exists(night / "courier.sent"))
    return decision.reason if decision.allowed else None


def _night_records(plan: NightPlan, storage: Storage) -> list[str] | None:
    """Names in night/ other than the watchdog's own marker; None if unreadable."""

    night = _night_dir(plan)
    try:
        entries = storage.list_directory(night)
    except FileNotFoundError:
        if storage.exists(night):
            return None
        return []
    except OSError:
        return None
    return sorted(entry.name for entry in entries if entry.name != LAUNCH_ABANDONED_NAME)


def _launch_marker_honored(
    plan: NightPlan, storage: Storage, *, launch_agents_dir: Path | None = None
) -> bool:
    """J4 gate: a late driver for this plan must refuse on launch_abandoned.json.

    The driver lane (P2-DRV) makes run_night's ``_existing_record`` treat the
    marker as a night record. Until the driver this plan would run carries
    that reader, a late launchd fire could pass its existing-record check and
    measure under a released span, so the liveness release stays off (Sol
    review R2). The driver is the run_night.py named by an installed
    com.joulewise.night plist for this plan, else this checkout's own copy.
    """

    plan_path = (Path(plan.custody_root) / "night_plan.json").resolve(strict=False)
    directory = launch_agents_dir or Path.home() / "Library" / "LaunchAgents"
    plist = directory / "com.joulewise.night.plist"
    drivers: list[Path] = []
    try:
        if storage.exists(plist):
            argv = plistlib.loads(storage.read_bytes(plist))["ProgramArguments"]
            if (isinstance(argv, list) and argv.count("--plan") == 1
                    and Path(argv[argv.index("--plan") + 1]).resolve(strict=False) == plan_path):
                drivers.append(Path(argv[1]))
        if not drivers:
            drivers.append(REPO_ROOT / "scripts" / "run_night.py")
        return all(f'"{LAUNCH_ABANDONED_NAME}"'.encode("utf-8") in storage.read_bytes(path)
                   for path in drivers)
    except (OSError, ValueError, TypeError, KeyError, IndexError,
            plistlib.InvalidFileException, ExpatError):
        return False


def _launch_liveness_candidate(
    plan: NightPlan, now_epoch_s: float, storage: Storage
) -> bool:
    """A HAZARD_PACK plan whose driver left no night/ record by t0 + 900 s."""

    if plan.receipt_class != HAZARD_PACK:
        return False
    if not (plan.t0_epoch_s + LAUNCH_LIVENESS_S < now_epoch_s
            <= deadman_epoch(plan) + COURIER_LOCK_FRESH_S):
        return False
    return _night_records(plan, storage) == [] and _launch_marker_honored(plan, storage)


def _launch_abandoned_key(plan: NightPlan, storage: Storage) -> str | None:
    path = _night_dir(plan) / LAUNCH_ABANDONED_NAME
    try:
        raw = storage.read_bytes(path)
        marker = json.loads(raw)
    except (OSError, ValueError, TypeError):
        return None
    if (not isinstance(marker, dict) or marker.get("schema") != LAUNCH_ABANDONED_SCHEMA
            or marker.get("plan_id") != plan.plan_id):
        return None
    return (f"{plan.plan_id}:{plan.custody_root}:{LAUNCH_ABANDONED_NAME}:"
            f"{hashlib.sha256(raw).hexdigest()}")


def _terminal_release_keys(plan: NightPlan, storage: Storage) -> set[str]:
    keys = {_release_key(plan, storage), _launch_abandoned_key(plan, storage)}
    return {key for key in keys if key is not None}


def _terminal_release_observed(
    plan: NightPlan, now_epoch_s: float, storage: Storage,
    state: Mapping[str, Any] | None,
) -> bool:
    """True once decide() latched a release whose custody evidence still holds.

    The caller has already ruled out an open chain (chain.started without
    chain.exited); an open chain always holds the span, latch or not.
    """

    state = _watchdog_state(plan, storage, state)
    released = state.get(TERMINAL_RELEASE_STATE_KEY, [])
    if not isinstance(released, list):
        return False
    if _terminal_window_kind(plan, now_epoch_s, storage) is not None:
        key = _release_key(plan, storage)
        if key is not None and key in released:
            return True
    # Launch liveness: valid only while night/ still holds no driver record. A
    # late driver that slipped past the marker re-fences the span with its
    # first record, before its arm (Sol review R3); the census latch itself
    # stays one way.
    key = _launch_abandoned_key(plan, storage)
    return key is not None and key in released and _night_records(plan, storage) == []


def _window_processes(plan: NightPlan, snapshot: Sequence[ProcessInfo]) -> list[ProcessInfo]:
    """Live processes whose command line names this plan's custody root.

    The night driver (--plan <custody>/night_plan.json), the hazard monitor
    (--config <custody>/hazards/...), the arm collectors (--custody <custody>)
    and G10 (<custody>/night) all carry it, so this is the plan-scoped
    complement of the global driver probe.
    """

    roots = {str(Path(plan.custody_root)).rstrip("/"),
             str(Path(plan.custody_root).expanduser().resolve(strict=False)).rstrip("/")}
    # The root as a whole argument (--custody <root>, --custody=<root>,
    # quoted) or as a path prefix (<root>/...), never a sibling sharing a
    # prefix (<root>0/...) (Sol review R4).
    pattern = re.compile(r"(?:^|[\s=\"'])(?:" + "|".join(map(re.escape, sorted(roots)))
                         + r")(?=$|[/\s\"'])")
    return [row for row in snapshot
            if "<defunct>" not in row.command.casefold()
            and pattern.search(row.command) is not None]


def _write_launch_abandoned(
    plan: NightPlan, storage: Storage, now: dt.datetime
) -> None:
    """Create night/launch_abandoned.json once (interface J4; P2-DRV reads it)."""

    path = _night_dir(plan) / LAUNCH_ABANDONED_NAME
    if storage.exists(path):
        return
    try:
        storage.exclusive_json(path, {
            "schema": LAUNCH_ABANDONED_SCHEMA,
            "plan_id": plan.plan_id,
            "receipt_class": plan.receipt_class,
            "t0_epoch_s": plan.t0_epoch_s,
            "observed_epoch_s": now.timestamp(),
            "liveness_s": LAUNCH_LIVENESS_S,
            "writer": "scripts/magistrate_watchdog.py",
            "detail": ("no night/ record from the driver after t0 + liveness_s; agent census, "
                       "driver probe and plan-scoped process table were empty on one tick. "
                       "Contract (J4): a driver treats this marker as an existing night "
                       "record and measures nothing; after writing its first night record it "
                       "re-checks for this marker and refuses before the arm if present. The "
                       "watchdog writes this marker first and then re-checks for driver "
                       "records, and the release lapses once any driver record appears."),
        }, abandonment=plan)
    except quiet_interlock.Hold:
        raise
    except (OSError, RuntimeError):
        # FileExistsError: another tick wrote it. Anything else: no marker,
        # so no key and no release on this tick.
        return


# ---------------------------------------------------------------------------
# PLAN2 yield C (P2-DRV F5): in-window yield alerts.
#
# The HAZARD_PACK driver's yield tripwire writes night/yield_alert-<ordinal>.json
# once per stage counted ZERO or LOW (joulewise/b5/driver.py YieldTripwire).
# The driver runs no subprocess in the window to report it; the watchdog's own
# tick reads those files (no subprocess) and queues each alert once into
# notice_pending, so the magistrate tells Ed at its next activation. Reading
# never changes a fence, a release or a launch decision.


def _yield_alert_window(plan: NightPlan, now_epoch_s: float) -> bool:
    """A HAZARD_PACK plan from its stand-down lead to its dead-man tail."""

    if plan.receipt_class != HAZARD_PACK:
        return False
    try:
        return (plan.t0_epoch_s - PLAN_LEAD_S <= now_epoch_s
                <= _yield_alert_expiry(plan))
    except (OverflowError, ValueError):
        return False


def _yield_alert_expiry(plan: NightPlan) -> float:
    return deadman_epoch(plan) + COURIER_LOCK_FRESH_S


def _yield_alert_prefix(plan: NightPlan) -> str:
    return f"{plan.plan_id}:{plan.custody_root}:"


def _yield_alert_reason(plan: NightPlan, name: str, alert: object) -> tuple[str, dict[str, Any] | None]:
    if (not isinstance(alert, dict) or alert.get("schema") != YIELD_ALERT_SCHEMA
            or alert.get("plan_id") != plan.plan_id
            or any(key not in alert for key in YIELD_ALERT_FIELDS)):
        return (f"plan {plan.plan_id}: unrecognized yield alert record night/{name}; "
                "read it in custody"), None
    facts = {key: alert[key] for key in YIELD_ALERT_FIELDS}
    return (f"plan {plan.plan_id}: stage {facts['stage_id']} ({facts['role']}) yield "
            f"{facts['status']}: {facts['succeeded']} of {facts['planned']} planned members "
            f"succeeded, {facts['present']} bundles present, minimum {facts['min_valid']}, "
            f"stage rc {facts['rc']}; collection continues"), facts


def _note_yield_alert_errors(
    storage: Storage, state: dict[str, Any], errors: Sequence[str], now_epoch_s: float,
) -> None:
    """Record reader failures once per distinct set, so a failing reader is never silent."""

    if not errors:
        state.pop(YIELD_ALERT_ERROR_KEY, None)
        return
    distinct = sorted(set(errors))
    if state.get(YIELD_ALERT_ERROR_KEY) == distinct:
        return
    state[YIELD_ALERT_ERROR_KEY] = distinct
    storage.append_jsonl(storage.root / "events.jsonl", {
        "schema": EVENT_SCHEMA, "kind": "yield_alert_reader_error", "errors": distinct,
        "epoch_s": now_epoch_s,
    })


def queue_yield_alerts(
    plans: Sequence[NightPlan], storage: Storage, state: dict[str, Any], now: dt.datetime,
) -> list[str]:
    """Queue each new night/yield_alert-*.json into notice_pending once.

    An alert is identified by plan, custody root and file name, kept under its
    own state key (with the plan's dead-man tail as its expiry) so a notice
    acknowledgement, or a plan briefly missing from discovery, never re-queues
    it. A file that does not parse or cannot be read yet is retried on the next
    tick (the driver may be mid write); once the window's result.json exists it
    is queued as unreadable. A file above YIELD_ALERT_MAX_BYTES is queued
    unread. Read failures are recorded as a yield_alert_reader_error event.
    Returns the queued keys.
    """

    now_epoch_s = now.timestamp()
    in_window = [plan for plan in plans if _yield_alert_window(plan, now_epoch_s)]
    recorded = state.get(YIELD_ALERT_STATE_KEY, {})
    if not isinstance(recorded, dict):
        recorded = {}
    seen: dict[str, float] = {
        key: expiry for key, expiry in recorded.items()
        if isinstance(key, str) and isinstance(expiry, (int, float))
        and not isinstance(expiry, bool) and expiry >= now_epoch_s
    }
    queued: list[str] = []
    errors: list[str] = []
    for plan in in_window:
        night = _night_dir(plan)
        try:
            names = sorted(entry.name for entry in storage.list_directory(night)
                           if fnmatch.fnmatchcase(entry.name, YIELD_ALERT_GLOB))
        except FileNotFoundError:
            continue
        except OSError as exc:
            errors.append(f"{night}: {type(exc).__name__}: {exc}")
            continue
        for name in names:
            key = _yield_alert_prefix(plan) + name
            if key in seen:
                continue
            path = night / name
            raw: bytes | None
            try:
                raw = storage.read_bytes_bounded(path, YIELD_ALERT_MAX_BYTES)
            except OSError as exc:
                if not storage.exists(night / "result.json"):
                    errors.append(f"{path}: {type(exc).__name__}: {exc}")
                    continue
                raw = None
            alert: object = None
            if raw is not None and len(raw) <= YIELD_ALERT_MAX_BYTES:
                try:
                    alert = json.loads(raw)
                except ValueError:
                    if not storage.exists(night / "result.json"):
                        continue
            reason, facts = _yield_alert_reason(plan, name, alert)
            notice_id = f"yield-alert-{key}"
            notices = state.setdefault("notice_pending", [])
            if not any(isinstance(item, dict) and item.get("id") == notice_id for item in notices):
                notices.append({
                    "id": notice_id, "kind": "yield_alert", "epoch_s": now_epoch_s,
                    "reason": reason, "plan_id": plan.plan_id, "path": str(path),
                    "sha256": (hashlib.sha256(raw).hexdigest()
                               if raw is not None and len(raw) <= YIELD_ALERT_MAX_BYTES else None),
                    "alert": facts,
                })
            storage.append_jsonl(storage.root / "events.jsonl", {
                "schema": EVENT_SCHEMA, "kind": "yield_alert_queued", "plan_id": plan.plan_id,
                "key": key, "alert": facts, "epoch_s": now_epoch_s,
            })
            seen[key] = _yield_alert_expiry(plan)
            queued.append(key)
    # Legacy plans never add the key: their state.json stays as it was.
    if seen or YIELD_ALERT_STATE_KEY in state:
        state[YIELD_ALERT_STATE_KEY] = dict(sorted(seen.items()))
    _note_yield_alert_errors(storage, state, errors, now_epoch_s)
    return queued


def plan_released(
    plan: NightPlan, now_epoch_s: float, storage: Storage,
    state: Mapping[str, Any] | None = None,
) -> bool:
    """Either early release (zero-capture refusal or PLAN2 X1) is latched."""

    return ((_delivered_zero_capture_refusal(plan, now_epoch_s, storage)
             and _release_observed(plan, storage, state))
            or _terminal_release_observed(plan, now_epoch_s, storage, state))


def plan_span_active(
    plan: NightPlan, now_epoch_s: float, storage: Storage,
    state: Mapping[str, Any] | None = None,
) -> bool:
    """File 15 row 3, including completion, courier, dead-man, and chain rules."""

    if now_epoch_s < plan.t0_epoch_s - PLAN_LEAD_S:
        return False
    night = Path(plan.custody_root) / "night"
    chain_open = storage.exists(night / "chain.started") and not storage.exists(
        night / "chain.exited"
    )
    if chain_open:
        return True
    if plan_released(plan, now_epoch_s, storage, state):
        return False
    if now_epoch_s <= plan_completion_epoch(plan):
        return True
    if storage.exists(night / "courier.sent"):
        return False
    return now_epoch_s <= deadman_epoch(plan) + COURIER_LOCK_FRESH_S


def plan_is_armed(
    plan: NightPlan, now_epoch_s: float, storage: Storage,
    state: Mapping[str, Any] | None = None,
) -> bool:
    """An authored plan remains armed until its durable completion or final bound."""

    if plan.authored_epoch_s > now_epoch_s:
        return False
    night = Path(plan.custody_root) / "night"
    started = storage.exists(night / "chain.started")
    if started and not storage.exists(night / "chain.exited"):
        return True
    if _terminal_release_observed(plan, now_epoch_s, storage, state):
        return False
    if started:
        if _terminal_refusal_result(night, storage) is not None:
            return (now_epoch_s <= plan_completion_epoch(plan)
                    or (not storage.exists(night / "courier.sent")
                        and now_epoch_s <= deadman_epoch(plan) + COURIER_LOCK_FRESH_S))
    if _delivered_zero_capture_refusal(plan, now_epoch_s, storage):
        return (now_epoch_s <= plan_completion_epoch(plan)
                and not _release_observed(plan, storage, state))
    if storage.exists(night / "courier.sent"):
        return False
    return now_epoch_s <= deadman_epoch(plan) + COURIER_LOCK_FRESH_S


def armed_plans(
    plans: Iterable[NightPlan], now_epoch_s: float, storage: Storage,
    state: Mapping[str, Any] | None = None,
) -> list[NightPlan]:
    return sorted(
        (plan for plan in plans if plan_is_armed(plan, now_epoch_s, storage, state)),
        key=lambda plan: (plan.plan_id, plan.measurement_root, plan.measurement_head),
    )


def _canonical_measurement_root(plan: NightPlan) -> str:
    return str(Path(plan.measurement_root).expanduser().resolve(strict=False))


def plan_conflicts(plans: Sequence[NightPlan]) -> list[str]:
    """Return deterministic armed-plan conflicts that make relaunch unsafe."""

    conflicts: set[str] = set()
    heads_by_root: dict[str, set[str]] = {}
    for plan in plans:
        heads_by_root.setdefault(_canonical_measurement_root(plan), set()).add(
            plan.measurement_head
        )
    for root, heads in heads_by_root.items():
        if len(heads) > 1:
            conflicts.add(
                f"one measurement_root has multiple heads: root={root!r} heads={sorted(heads)!r}"
            )

    for index, left in enumerate(plans):
        left_start = left.t0_epoch_s - PLAN_LEAD_S
        left_end = deadman_epoch(left) + COURIER_LOCK_FRESH_S
        for right in plans[index + 1 :]:
            if _canonical_measurement_root(left) == _canonical_measurement_root(right):
                continue
            right_start = right.t0_epoch_s - PLAN_LEAD_S
            right_end = deadman_epoch(right) + COURIER_LOCK_FRESH_S
            if max(left_start, right_start) <= min(left_end, right_end):
                conflicts.add(
                    "overlapping spans use different measurement roots: "
                    f"{left.plan_id}={_canonical_measurement_root(left)!r}, "
                    f"{right.plan_id}={_canonical_measurement_root(right)!r}"
                )
    return sorted(conflicts)


def fenced_checkout_rows(plans: Sequence[NightPlan]) -> list[list[str | None]]:
    """Return the deterministic prompt payload for all frozen checkouts."""

    rows: list[list[str | None]] = [
        ["__canonical_repo__", str(CANONICAL_REPO), None]
    ]
    rows.extend(
        [plan.plan_id, _canonical_measurement_root(plan), plan.measurement_head]
        for plan in plans
    )
    return rows


def relevant_standdown_plan(
    plans: Iterable[NightPlan], now_epoch_s: float, storage: Storage,
    state: Mapping[str, Any] | None = None,
) -> NightPlan | None:
    candidates = [
        plan
        for plan in plans
        if now_epoch_s >= plan.t0_epoch_s - REQUEST_LEAD_S
        and plan_span_active(plan, now_epoch_s, storage, state)
    ]
    return min(candidates, key=lambda plan: plan.t0_epoch_s, default=None)


def standdown_phase(plan: NightPlan, now_epoch_s: float) -> str | None:
    if now_epoch_s >= plan.t0_epoch_s - KILL_LEAD_S:
        return "KILL"
    if now_epoch_s >= plan.t0_epoch_s - TERM_LEAD_S:
        return "TERM"
    if now_epoch_s >= plan.t0_epoch_s - REQUEST_LEAD_S:
        return "REQUEST"
    return None


def read_lock(storage: Storage) -> dict[str, Any] | None:
    path = storage.root / "magistrate.lock"
    if storage.permit is not None:
        _require_service(storage)
        try:
            info = path.lstat()
        except FileNotFoundError:
            _require_service(storage)
            return None
        except OSError:
            _recovery_hold(storage, "unreadable launch marker")
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            _recovery_hold(storage, "ambiguous launch marker")
        try:
            value = json.loads(storage.read_text(path))
        except (OSError, ValueError, RecursionError):
            _recovery_hold(storage, "incomplete launch marker")
        _require_service(storage)
        # STARTING identifies the supervisor. Its disappearance says nothing
        # about a possibly live child. Never adopt, drain or retry from it.
        if not valid_lock_pair(value) or value.get("status") != "ACTIVE":
            _recovery_hold(storage, "unresolved launch marker")
        return value
    if not storage.exists(path):
        return None
    try:
        value = json.loads(storage.read_text(path))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def process_by_pid(processes: Sequence[ProcessInfo], pid: int) -> ProcessInfo | None:
    return next(
        (
            item
            for item in processes
            if item.pid == pid and "<defunct>" not in item.command.casefold()
        ),
        None,
    )


def owned_process(lock: Mapping[str, Any] | None, processes: Sequence[ProcessInfo]) -> ProcessInfo | None:
    if not lock or lock.get("schema") != LOCK_SCHEMA:
        return None
    pid = lock.get("pid")
    start_time = lock.get("start_time")
    if isinstance(pid, bool) or not isinstance(pid, int) or not isinstance(start_time, str):
        return None
    process = process_by_pid(processes, pid)
    if process is None or process.start_time != start_time:
        return None
    return process


def _claude_command_suffix(command: str) -> str | None:
    match = re.search(r"(?:^|[/\s])claude(?:/versions/\d+\.\d+\.\d+)?(?:\s|$)", command, re.IGNORECASE)
    return command[match.end() :].lstrip().casefold() if match is not None else None


def _is_interactive_claude(command: str) -> bool:
    suffix = _claude_command_suffix(command)
    if suffix is None:
        return False
    tokens = suffix.split()
    role = tokens[0] if tokens else ""
    if role in {"daemon", "bg-pty-host", "--bg-pty-host", "bg-spare", "--bg-spare"}:
        return False
    return not any(token == "-p" or token.startswith("--print") for token in tokens)


def _is_bg_pty_host(command: str) -> bool:
    suffix = _claude_command_suffix(command)
    role = suffix.split(None, 1)[0] if suffix else ""
    return role in {"bg-pty-host", "--bg-pty-host"}


def handoff_process_role(command: str) -> str | None:
    """Recognize background resume machinery, independently of its PPID."""
    suffix = _claude_command_suffix(command)
    tokens = suffix.split() if suffix is not None else []
    if tokens[:2] == ["daemon", "run"]:
        return "daemon"
    if tokens and tokens[0] in {"bg-spare", "--bg-spare"}:
        return "bg_spare"
    if _is_bg_pty_host(command):
        return "bg_pty_host"
    if _is_interactive_claude(command) and "--reply-on-resume" in tokens and any(
        token == "--resume" or token.startswith("--resume=") for token in tokens
    ):
        return "resumed_twin"
    return None


def handoff_daemons(processes: Sequence[ProcessInfo]) -> list[ProcessInfo]:
    return [row for row in processes if "<defunct>" not in row.command.casefold()
            and handoff_process_role(row.command) in {"daemon", "bg_spare", "bg_pty_host"}]


def valid_lock_pair(record: Any) -> bool:
    """An ownership record must identify a real PID and a nonempty start token."""
    return (isinstance(record, Mapping) and record.get("schema") == LOCK_SCHEMA
            and type(record.get("pid")) is int and record["pid"] > 0
            and isinstance(record.get("start_time"), str)
            and bool(record["start_time"].strip()))


def corrupt_lock_refusal(state: Mapping[str, Any], processes: Sequence[ProcessInfo]) -> str | None:
    """Bind recovery to durable ownership, never to a command-shaped inventory.

    None proves the recorded pair absent from this snapshot and no live resume
    machinery present. Even an observed defunct pair is not proof of absence.
    """
    record = state.get("resident_session")
    if (not valid_lock_pair(record)
            or not isinstance(record.get("activation_id"), str)
            or not record["activation_id"].strip()):
        return "corrupt_lock_no_record"
    if any(row.pid == record["pid"] and row.start_time == record["start_time"]
           for row in processes):
        return f"corrupt_lock_resident_live: pid={record['pid']}"
    twins = [row.pid for row in processes if "<defunct>" not in row.command.casefold()
             and handoff_process_role(row.command) == "resumed_twin"]
    if twins:
        return f"corrupt_lock_resumed_twin: pids={twins}"
    daemons = handoff_daemons(processes)
    if daemons:
        return f"corrupt_lock_daemon_live: pids={[row.pid for row in daemons]}"
    return None


def handoff_refusals(
    owned: Sequence[Mapping[str, Any]], processes: Sequence[ProcessInfo]
) -> list[str]:
    pairs = {(row["pid"], row["start_time"]) for row in owned}
    refusals = []
    for row in processes:
        if "<defunct>" in row.command.casefold():
            continue
        role = handoff_process_role(row.command)
        if role in {"daemon", "bg_spare", "bg_pty_host"}:
            refusals.append(f"handoff_daemon_not_retired: {role} pid={row.pid}")
        elif role == "resumed_twin" and (row.pid, row.start_time) not in pairs:
            refusals.append(f"handoff_unowned_resumed_twin: pid={row.pid}")
    return refusals


def handoff_census(
    owned: Sequence[Mapping[str, Any]],
    lock: Mapping[str, Any] | None,
    processes: Sequence[ProcessInfo],
) -> CensusObservation:
    """Handoff ownership only; never substitute this for the night agent census."""
    pairs = {(row["pid"], row["start_time"]) for row in owned}
    if lock is not None:
        if (lock.get("schema") != LOCK_SCHEMA or type(lock.get("pid")) is not int
                or not isinstance(lock.get("start_time"), str) or not lock["start_time"]):
            return CensusObservation(False, 3, "", "handoff_lock_invalid")
        pairs.add((lock["pid"], lock["start_time"]))
    # Even a defunct recorded pair must disappear from ps before the receipt passes.
    survivors = [row for row in processes if (row.pid, row.start_time) in pairs]
    return CensusObservation(not survivors, 0, "\n".join(
        f"{row.pid} {row.start_time} {row.command}" for row in survivors
    ), "")


def reap_handoff(
    inventory: Mapping[str, Any],
    processes: ProcessTable,
    lock_reader: Callable[[], Mapping[str, Any] | None],
    *,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Reap only recorded pairs, retaining each immediate pre-signal observation."""
    # This legacy installer mutates process state without the service mutex.
    # It is not the inventory command, and cannot run on a deployed host.
    _require_service(None)
    owned = inventory["owned"]
    expected = {row["pid"]: row["start_time"] for row in owned}
    root = inventory["interactive_pid"]
    if root not in expected or len(expected) != len(owned):
        raise ValueError("handoff_inventory_invalid: missing root or duplicate pid")
    ordered = [pid for pid in expected if pid != root] + [root]
    outcomes = {str(pid): "recorded" for pid in ordered}
    before_signal: dict[str, dict[str, str | None]] = {"term": {}, "kill": {}}

    def snapshot() -> dict[int, str]:
        return {row.pid: row.start_time for row in processes.snapshot()}

    initial = processes.snapshot()
    refusals = list(inventory.get("handoff_refusals", []))
    refusals.extend(handoff_refusals(owned, initial))
    after_term: dict[int, str] = {}
    after_kill: dict[int, str] = {}
    if not refusals:
        for phase, signum in (("term", signal.SIGTERM), ("kill", signal.SIGKILL)):
            for pid in ordered:
                observed = snapshot().get(pid)
                before_signal[phase][str(pid)] = observed
                previous = outcomes[str(pid)]
                if observed != expected[pid]:
                    # A later snapshot must not overwrite evidence that TERM was sent.
                    if previous in {"term_sent", "term_exited"}:
                        outcomes[str(pid)] = "term_exited"
                    elif previous == "reused_skipped":
                        outcomes[str(pid)] = "reused_skipped"
                    else:
                        outcomes[str(pid)] = "already_gone" if observed is None else "reused_skipped"
                    continue
                try:
                    _require_service(None)
                    processes.send_signal(pid, signum)
                except ProcessLookupError:
                    # It existed immediately before this signal, so it was not already gone.
                    outcomes[str(pid)] = f"{phase}_exited"
                else:
                    outcomes[str(pid)] = f"{phase}_sent"
            if phase == "term":
                after_term = snapshot()
                sleep(STOP_COOPERATIVE_S)
            else:
                after_kill = snapshot()

    deadline = monotonic() + 30
    while True:
        lock = lock_reader()
        final = processes.snapshot()
        live_pairs = {(row.pid, row.start_time) for row in final}
        survivors = [pid for pid, start in expected.items() if (pid, start) in live_pairs]
        if refusals or not survivors or monotonic() >= deadline:
            break
        sleep(1)
    for pid in expected:
        if pid in survivors:
            outcomes[str(pid)] = "survivor"
        elif outcomes[str(pid)] in {"term_sent", "kill_sent"}:
            outcomes[str(pid)] = outcomes[str(pid)].replace("_sent", "_exited")
    refusals.extend(handoff_refusals(owned, final))
    census = handoff_census(owned, lock, final)
    return {
        "schema": "joulewise.magistrate_handoff_receipt.v1",
        "owned": owned,
        "outcomes": outcomes,
        "before_signal": before_signal,
        "after_term": {str(pid): after_term.get(pid) for pid in expected},
        "after_kill": {str(pid): after_kill.get(pid) for pid in expected},
        "survivors": survivors,
        "census": dataclasses.asdict(census),
        "refusals": sorted(set(refusals)),
        "verdict": "pass" if not survivors and census.empty and not refusals else "fail",
    }


def _snapshot_descendants(rows: Sequence[ProcessInfo], roots: Iterable[int]) -> set[int]:
    selected = set(roots)
    changed = True
    while changed:
        changed = False
        for process in rows:
            if process.ppid in selected and process.pid not in selected:
                selected.add(process.pid)
                changed = True
    return selected


def handoff_inventory(
    processes: Sequence[ProcessInfo],
    caller_pid: int,
    *,
    adoptions: Sequence[tuple[int, str]] = (),
) -> dict[str, Any]:
    """Classify owned and unowned handoff rows without signalling anything."""

    rows = [
        process
        for process in processes
        if "<defunct>" not in process.command.casefold()
    ]
    by_pid = {process.pid: process for process in rows}
    ancestry: list[ProcessInfo] = []
    seen: set[int] = set()
    cursor = caller_pid
    while cursor > 1 and cursor not in seen:
        seen.add(cursor)
        process = by_pid.get(cursor)
        if process is None:
            break
        ancestry.append(process)
        cursor = process.ppid
    candidates = [process for process in ancestry if _is_interactive_claude(process.command)]
    if not candidates:
        raise RuntimeError(
            "handoff-inventory must be run by the Terminal-hosted interactive magistrate"
        )
    interactive = candidates[-1]
    inventory_call_chain = {
        process.pid for process in ancestry if process.pid != interactive.pid
    }
    tree_pids = _snapshot_descendants(rows, (interactive.pid,))
    tree_pids.difference_update(inventory_call_chain)
    orphan_roots = {
        process.pid
        for process in rows
        if handoff_process_role(process.command) is not None
        or (process.ppid == 1 and "/.claude/shell-snapshots/" in process.command.casefold())
    }
    candidate_pids = _snapshot_descendants(rows, orphan_roots)
    candidate_pids.difference_update(tree_pids | inventory_call_chain)

    adopted_roots: set[int] = set()
    for pid, start_time in adoptions:
        process = by_pid.get(pid)
        if process is None:
            raise RuntimeError(f"adopted pid is absent: {pid}")
        if pid not in candidate_pids:
            raise RuntimeError(f"adopted pid is not an unclassified candidate: {pid}")
        if process.start_time != start_time:
            raise RuntimeError(
                f"adopted pid/start mismatch: pid={pid} expected={start_time!r} "
                f"observed={process.start_time!r}"
            )
        adopted_roots.add(pid)

    adopted_pids = _snapshot_descendants(rows, adopted_roots)
    adopted_pids.intersection_update(candidate_pids)
    owned_pids = tree_pids | adopted_pids
    remaining_candidates = candidate_pids - adopted_pids

    def record(process: ProcessInfo, provenance: str) -> dict[str, Any]:
        return {**dataclasses.asdict(process), "provenance": provenance,
                "role": handoff_process_role(process.command)}

    owned_rows = [process for process in rows if process.pid in owned_pids]
    owned_rows.sort(key=lambda process: process.pid)
    candidate_rows = [process for process in rows if process.pid in remaining_candidates]
    candidate_rows.sort(key=lambda process: process.pid)
    return {
        "schema": "joulewise.magistrate_handoff_inventory.v2",
        "interactive_pid": interactive.pid,
        "handoff_refusals": handoff_refusals(
            [dataclasses.asdict(process) for process in owned_rows], rows
        ),
        "owned": [
            record(
                process,
                "explicit_adoption"
                if process.pid in adopted_roots
                else "adopted_descendant"
                if process.pid in adopted_pids
                else "interactive_ancestry",
            )
            for process in owned_rows
        ],
        "unclassified_candidates": [
            record(process, "command_shape_only") for process in candidate_rows
        ],
        "explicit_adoptions": [
            {"pid": pid, "start_time": start_time}
            for pid, start_time in sorted(adoptions)
        ],
    }


def clock_uncertain(state: dict[str, Any], wall: dt.datetime, monotonic: float) -> bool:
    previous = state.get("last_clock")
    uncertain = False
    if isinstance(previous, Mapping):
        try:
            wall_delta = wall.timestamp() - float(previous["epoch_s"])
            mono_delta = monotonic - float(previous["monotonic"])
            uncertain = (
                wall_delta < 0
                or mono_delta < 0
                or abs(wall_delta - mono_delta) > CLOCK_SKEW_LIMIT_S
            )
        except (KeyError, TypeError, ValueError):
            uncertain = True
    state["last_clock"] = {"epoch_s": wall.timestamp(), "monotonic": monotonic}
    if uncertain:
        state["clock_sane_samples"] = 0
        return True
    state["clock_sane_samples"] = int(state.get("clock_sane_samples", 0)) + 1
    if state.get("state") == "CLOCK_UNCERTAIN" and state["clock_sane_samples"] < 2:
        return True
    return False


def transition(
    storage: Storage,
    state: dict[str, Any],
    new_state: str,
    reason: str,
    now: dt.datetime,
    *,
    notice: str | None = None,
) -> None:
    old_state = str(state.get("state", "BOOT"))
    if old_state == new_state:
        return
    sequence = int(state.get("transition_seq", 0)) + 1
    state["state"] = new_state
    state["transition_seq"] = sequence
    state["reason"] = reason
    state["transition_epoch_s"] = now.timestamp()
    event = {
        "schema": EVENT_SCHEMA,
        "kind": "transition",
        "sequence": sequence,
        "from": old_state,
        "to": new_state,
        "reason": reason,
        "epoch_s": now.timestamp(),
    }
    storage.append_jsonl(storage.root / "events.jsonl", event)
    if notice is not None:
        pending = state.setdefault("notice_pending", [])
        notice_id = f"transition-{sequence}-{notice}"
        if not any(item.get("id") == notice_id for item in pending if isinstance(item, dict)):
            pending.append(
                {
                    "id": notice_id,
                    "kind": notice,
                    "epoch_s": now.timestamp(),
                    "reason": reason,
                }
            )


def append_census_event(
    storage: Storage, state: Mapping[str, Any], now: dt.datetime, census: CensusObservation,
    driver: CensusObservation | None = None,
) -> None:
    storage.append_jsonl(
        storage.root / "events.jsonl",
        {
            "schema": EVENT_SCHEMA,
            "kind": "census",
            "sequence": state.get("transition_seq", 0),
            "epoch_s": now.timestamp(),
            "exit_code": census.exit_code,
            "empty": census.empty,
            "stdout": census.stdout[:4000],
            "stderr": census.stderr[:1000],
            **({"driver_probe": dataclasses.asdict(driver)} if driver is not None else {}),
        },
    )


def consume_notice_ack(storage: Storage, state: dict[str, Any], now: dt.datetime) -> bool:
    path = storage.root / "notice.ack"
    if not storage.exists(path):
        return False
    try:
        value = json.loads(storage.read_text(path))
        activation_id = value["activation_id"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if activation_id != state.get("activation_id"):
        return False
    acknowledged = list(state.get("notice_pending", []))
    state["notice_pending"] = []
    storage.atomic_json(storage.root / "state.json", state)
    storage.append_jsonl(
        storage.root / "events.jsonl",
        {
            "schema": EVENT_SCHEMA,
            "kind": "notice_acknowledged",
            "activation_id": activation_id,
            "epoch_s": now.timestamp(),
            "notice_ids": [
                item.get("id") for item in acknowledged if isinstance(item, Mapping)
            ],
        },
    )
    storage.unlink(path)
    return True


def jitter_for_activation(activation_id: str) -> int:
    return int(hashlib.sha256(activation_id.encode("utf-8")).hexdigest()[:8], 16) % 121


def classify_exit(exit_code: int, output: str) -> str:
    if exit_code == 0:
        return "clean"
    if any(pattern.search(output) for pattern in USAGE_EXHAUSTED_PATTERNS):
        return "usage_exhausted"
    return "generic_error"


def apply_backoff(
    storage: Storage,
    state: dict[str, Any],
    now: dt.datetime,
    monotonic: float,
    exit_class: str,
    detail: str,
) -> None:
    usage = exit_class == "usage_exhausted"
    index_key = "usage_backoff_index" if usage else "generic_backoff_index"
    index = int(state.get(index_key, state.get("backoff_index", 0)))
    ladder = USAGE_BACKOFF_S if usage else GENERIC_BACKOFF_S
    delay = ladder[min(index, len(ladder) - 1)]
    activation_id = str(state.get("activation_id") or "unassigned")
    if usage:
        delay += jitter_for_activation(activation_id)
    state[index_key] = min(index + 1, len(ladder) - 1)
    state["backoff_index"] = min(index + 1, len(ladder) - 1)
    state["next_eligible_monotonic"] = monotonic + delay
    state["next_eligible_epoch_s"] = now.timestamp() + delay
    state["backoff_boot_id"] = _observe(storage, lambda: current_boot_id(storage=storage))
    state["last_exit_class"] = exit_class
    transition(
        storage,
        state,
        "BACKOFF_USAGE" if usage else "BACKOFF",
        detail,
        now,
        notice="usage_backoff" if usage else "launch_failure",
    )


def reset_backoff_after_reboot(
    storage: Storage,
    state: dict[str, Any],
    now: dt.datetime,
) -> None:
    """Discard a persisted deadline that belongs to a different boot."""

    try:
        monotonic_deadline = float(state.get("next_eligible_monotonic", 0.0))
        epoch_deadline = float(state.get("next_eligible_epoch_s", 0.0))
    except (TypeError, ValueError):
        monotonic_deadline = 0.0
        epoch_deadline = 0.0
    if monotonic_deadline <= 0.0 and epoch_deadline <= 0.0:
        return
    observed_boot_id = _observe(storage, lambda: current_boot_id(storage=storage))
    stored_boot_id = state.get("backoff_boot_id")
    if stored_boot_id == observed_boot_id:
        return
    state["next_eligible_monotonic"] = 0.0
    state["next_eligible_epoch_s"] = 0.0
    state["backoff_boot_id"] = observed_boot_id
    storage.append_jsonl(
        storage.root / "events.jsonl",
        {
            "schema": EVENT_SCHEMA,
            "kind": "backoff_reset_after_reboot",
            "epoch_s": now.timestamp(),
            "stored_boot_id": stored_boot_id,
            "observed_boot_id": observed_boot_id,
        },
    )


def desk_fence_active(
    storage: Storage,
    deps: Dependencies,
    now_epoch_s: float,
    state: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """A bounded desk job fences relaunches without exempting any agent census.

    No fence means no extra process-table call, lock file, or state mutation.
    A malformed/unreadable fence fails closed through the callers' unsafe hold.
    Stale removal shares a lock with the magistrate/LaunchAgent PID handoff.

    Only decide() passes ``state``: it alone removes a stale fence, records the
    removal and queues a notice. The launcher clears its own fence on every
    trapped exit path, so a fence the watchdog must remove means launcher
    cleanup did not finish (SIGKILL, crash or a failed Spotlight resume) and
    corespotlightd/spotlightknowledged may still be SIGSTOPped. Boundary
    rechecks treat a stale fence as inactive without removing it; the next
    tick's decide() removes it and queues the notice.
    """
    path = storage.root / DESK_FENCE_NAME
    if not _observe(storage, lambda: storage.exists(path)):
        return None
    with storage.desk_mutex():
        record = _observe(storage, lambda: read_desk_fence(storage.root))
        if record is None:
            return None
        why = "deadline passed"
        if record["deadline"] > now_epoch_s:
            try:
                rows = _observe(storage, deps.processes.snapshot)
            except quiet_interlock.Hold:
                raise
            except Exception as exc:
                raise RuntimeError(f"desk process table unavailable: {exc}") from exc
            if any(row.pid == record["pid"] and "<defunct>" not in row.command.casefold()
                   for row in rows):
                return record
            why = "owner pid dead before deadline"
        if state is None:
            return None
        storage.unlink(path)
        storage.append_jsonl(storage.root / "events.jsonl", {
            "schema": EVENT_SCHEMA, "kind": "desk_fence_stale_removed", "why": why,
            "fence": dict(record), "epoch_s": now_epoch_s,
        })
        notices = state.setdefault("notice_pending", [])
        notice_id = f"desk-fence-stale-{record['purpose']}-{record['pid']}"
        if not any(isinstance(item, dict) and item.get("id") == notice_id for item in notices):
            notices.append({
                "id": notice_id, "kind": "desk_fence_stale", "epoch_s": now_epoch_s,
                "reason": (f"desk fence {record['purpose']} (pid {record['pid']}) removed by the "
                           f"watchdog: {why}. Launcher cleanup did not finish; check that "
                           "corespotlightd/spotlightknowledged are not stopped (ps -o stat=) and "
                           "read r0-launches/<id>/spotlight-stopped and stderr.log under custody."),
            })
    return None


def _requires_interlock(root: Path) -> bool:
    if root == PRODUCTION_CUSTODY or REPO_ROOT == CANONICAL_REPO:
        return True
    try:
        if root.expanduser().resolve(strict=False) == PRODUCTION_CUSTODY:
            return True
    except (OSError, RuntimeError, ValueError):
        return True
    for path in (PRODUCTION_CUSTODY, CANONICAL_REPO, INSTALLED_SERVICE):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return True
        return True
    return False


def _quiet_hold(storage: Storage) -> bool:
    permit = storage.permit
    if permit is None:
        return _requires_interlock(storage.root)
    if type(permit) is not quiet_interlock.ServicePermit:
        return True
    if storage.root != PRODUCTION_CUSTODY or storage.root != storage.requested_root:
        permit.revoke()
        return True
    return not permit.valid(storage.root)


def _require_service(storage: Storage | None) -> None:
    held = _requires_interlock(REPO_ROOT) if storage is None else _quiet_hold(storage)
    if held:
        raise quiet_interlock.Hold("service interlock before effect")


def _recovery_hold(storage: Storage, reason: str) -> None:
    if storage.permit is not None:
        storage.permit.revoke()
    raise quiet_interlock.Hold(reason)


def _observe(storage: Storage | None, read: Callable[[], Any]) -> Any:
    """Guard a blocking service observation and discard its result on loss."""
    _require_service(storage)
    try:
        return read()
    except quiet_interlock.Hold:
        if storage is not None and storage.permit is not None:
            storage.permit.revoke()
        raise
    finally:
        _require_service(storage)


def _remote_probe_allowed(storage: Storage, deps: Dependencies, state: Mapping[str, Any]) -> bool:
    if _quiet_hold(storage):
        return False
    now = deps.wall_now().astimezone()
    if desk_fence_active(storage, deps, now.timestamp()):
        return False
    snapshot = load_plans(storage, now_epoch_s=now.timestamp())
    if snapshot.errors:
        raise ValueError("; ".join(snapshot.errors))
    # Evaluate the combined snapshot with a fresh clock after all file reads.
    now = deps.wall_now().astimezone()
    return not any(
        plan_span_active(plan, now.timestamp(), storage, state)
        for plan in snapshot.plans
    ) and not _quiet_hold(storage)


def _probe_remote_stop(storage: Storage, deps: Dependencies, state: Mapping[str, Any]) -> StopObservation:
    _require_service(storage)
    if deps.git_probe is remote_stop_probe:
        observation = remote_stop_probe(
            storage=storage, probe_allowed=lambda: _remote_probe_allowed(storage, deps, state),
        )
        _require_service(storage)
        return observation
    return _observe(storage, deps.git_probe)


def _launch_fence(storage: Storage, deps: Dependencies, state: Mapping[str, Any]) -> Decision | None:
    """Refresh plan and desk fence sources at each launch boundary."""
    if _quiet_hold(storage):
        return Decision("FENCED", "service interlock")
    try:
        now = deps.wall_now().astimezone()
        if desk_fence_active(storage, deps, now.timestamp()):
            return Decision("FENCED", "desk fence active at launch boundary")
        snapshot = load_plans(storage, now_epoch_s=now.timestamp())
        if snapshot.errors:
            return Decision("HOLD_UNSAFE", "; ".join(snapshot.errors))
        now = deps.wall_now().astimezone()
        if any(plan_span_active(plan, now.timestamp(), storage, state) for plan in snapshot.plans):
            return Decision("FENCED", "plan span active at launch boundary")
    except quiet_interlock.Hold:
        raise
    except (OSError, ValueError, OverflowError, RuntimeError) as exc:
        return Decision("HOLD_UNSAFE", f"launch_fence: {exc}")
    finally:
        _require_service(storage)
    return None


def decide(
    storage: Storage,
    deps: Dependencies,
    state: dict[str, Any],
    *,
    plan_snapshot: PlanSnapshot | None = None,
) -> Decision:
    return _observe(storage, lambda: _decide(storage, deps, state, plan_snapshot))


def _decide(storage: Storage, deps: Dependencies, state: dict[str, Any],
            plan_snapshot: PlanSnapshot | None) -> Decision:
    lock = read_lock(storage) if storage.permit is not None else None
    wall = _observe(storage, deps.wall_now).astimezone()
    monotonic = _observe(storage, deps.monotonic)
    reset_backoff_after_reboot(storage, state, wall)
    if clock_uncertain(state, wall, monotonic):
        return Decision("CLOCK_UNCERTAIN", "wall and monotonic deltas disagree")

    snapshot = plan_snapshot or load_plans(storage, now_epoch_s=wall.timestamp())
    plans = list(snapshot.plans)
    # PLAN2 yield C: file reads only; never changes the decision below.
    try:
        queue_yield_alerts(plans, storage, state, wall)
    except quiet_interlock.Hold:
        raise
    except Exception as exc:  # noqa: BLE001 - an alert is a notice, never a hold
        with contextlib.suppress(Exception):
            _note_yield_alert_errors(
                storage, state, [f"reader: {type(exc).__name__}: {exc}"], wall.timestamp())
    _require_service(storage)
    if snapshot.errors:
        return Decision("HOLD_UNSAFE", "; ".join(snapshot.errors))
    try:
        desk = desk_fence_active(storage, deps, wall.timestamp(), state)
    except quiet_interlock.Hold:
        raise
    except (OSError, ValueError, OverflowError, RuntimeError) as exc:
        return Decision("HOLD_UNSAFE", f"desk_fence: {exc}")
    # Delivery is only a candidate for release. The courier and driver can
    # both outlive courier.sent; each has its own process-table observation.
    try:
        # Capture the span before a zero-capture refusal can release it. That
        # release still permits fast retry on this tick, without a remote probe.
        probe_span_active = any(
            plan_span_active(plan, wall.timestamp(), storage, state) for plan in plans
        )
        release_candidates = [
            plan for plan in plans
            if plan.t0_epoch_s - PLAN_LEAD_S <= wall.timestamp() <= plan_completion_epoch(plan)
            and _delivered_zero_capture_refusal(plan, wall.timestamp(), storage)
        ]
        # PLAN2 X1: a terminal window (collected, chain-stopped, or a
        # HAZARD_PACK NULL refusal) once its courier was delivered.
        terminal_candidates = [
            plan for plan in plans
            if plan.t0_epoch_s - PLAN_LEAD_S <= wall.timestamp() <= plan_completion_epoch(plan)
            and _terminal_window_kind(plan, wall.timestamp(), storage) is not None
        ]
        liveness_candidates = [
            plan for plan in plans if _launch_liveness_candidate(plan, wall.timestamp(), storage)
        ]
    except (OverflowError, ValueError) as exc:
        return Decision("HOLD_UNSAFE", f"night_plan_malformed: t0_epoch_s/window_max_s: {exc}")
    # The release is one-way. Once an empty census has been observed after
    # delivery, the next magistrate is itself a census match, so a later
    # non-empty census must not re-arm the plan and re-fence the checkout.
    released = state.get("released_zero_capture_refusals", [])
    if not isinstance(released, list):
        released = []
    loaded = {_release_key(plan, storage) for plan in plans}
    released = sorted({key for key in released if isinstance(key, str) and key in loaded})
    pending = [(plan, key) for plan in release_candidates
               if (key := _release_key(plan, storage)) is not None and key not in released]
    terminal_released = state.get(TERMINAL_RELEASE_STATE_KEY, [])
    if not isinstance(terminal_released, list):
        terminal_released = []
    terminal_loaded = set().union(*(_terminal_release_keys(plan, storage) for plan in plans))
    terminal_released = sorted({key for key in terminal_released
                                if isinstance(key, str) and key in terminal_loaded})
    pending_terminal = [(plan, key) for plan in terminal_candidates
                        if (key := _release_key(plan, storage)) is not None
                        and key not in terminal_released]
    pending_liveness = [plan for plan in liveness_candidates
                        if _launch_abandoned_key(plan, storage) not in terminal_released]
    release_census: CensusObservation | None = None
    release_driver: CensusObservation | None = None
    release_held = False
    if pending or pending_terminal or pending_liveness:
        release_census = _observe(storage, deps.census)
        release_driver = (_observe(storage, deps.driver_probe) if deps.driver_probe is not None else
                          CensusObservation(False, -1, "", "driver probe unavailable"))
        append_census_event(storage, state, wall, release_census, release_driver)
        release_held = not (release_census.empty and release_driver.empty)
        if not release_held:
            released = sorted(set(released) | {key for _plan, key in pending})
        if not release_held and (pending_terminal or pending_liveness):
            try:
                process_rows: Sequence[ProcessInfo] | None = _observe(storage, deps.processes.snapshot)
            except quiet_interlock.Hold:
                raise
            except Exception:  # noqa: BLE001 - an unreadable table never releases
                process_rows = None
            newly: list[tuple[NightPlan, str, str]] = []
            for plan, key in pending_terminal:
                live = None if process_rows is None else _window_processes(plan, process_rows)
                if live is None or live:
                    release_held = True
                    continue
                kind = _terminal_window_kind(plan, wall.timestamp(), storage)
                if kind is not None and _release_key(plan, storage) == key:
                    newly.append((plan, key, kind))
            for plan in pending_liveness:
                live = None if process_rows is None else _window_processes(plan, process_rows)
                if live is None or live:
                    release_held = True
                    continue
                _write_launch_abandoned(plan, storage, wall)
                # A driver record that appeared meanwhile cancels the release.
                key = _launch_abandoned_key(plan, storage)
                if key is not None and _night_records(plan, storage) == []:
                    newly.append((plan, key, "launch_abandoned"))
            for plan, key, kind in newly:
                terminal_released = sorted(set(terminal_released) | {key})
                storage.append_jsonl(storage.root / "events.jsonl", {
                    "schema": EVENT_SCHEMA, "kind": "terminal_release", "release_kind": kind,
                    "plan_id": plan.plan_id, "key": key, "epoch_s": wall.timestamp(),
                })
                if kind == "launch_abandoned":
                    notices = state.setdefault("notice_pending", [])
                    notice_id = f"launch-abandoned-{key}"
                    if not any(isinstance(item, dict) and item.get("id") == notice_id
                               for item in notices):
                        notices.append({
                            "id": notice_id, "kind": "launch_failure", "epoch_s": wall.timestamp(),
                            "reason": (f"plan {plan.plan_id}: no night driver record by t0 + "
                                       f"{LAUNCH_LIVENESS_S} s; launch abandoned and span released"),
                        })
    state["released_zero_capture_refusals"] = released
    state[TERMINAL_RELEASE_STATE_KEY] = terminal_released
    try:
        armed = armed_plans(plans, wall.timestamp(), storage, state)
        conflicts = plan_conflicts(armed)
    except (OverflowError, ValueError) as exc:
        return Decision("HOLD_UNSAFE", f"night_plan_malformed: t0_epoch_s/window_max_s: {exc}")
    state["fenced_checkouts"] = fenced_checkout_rows(armed)
    if conflicts:
        return Decision("HOLD_UNSAFE", "plan_conflict: " + "; ".join(conflicts))

    if storage.permit is None:
        lock = read_lock(storage)
    owner: ProcessInfo | None = None
    if lock is not None:
        try:
            process_snapshot = _observe(storage, deps.processes.snapshot)
        except quiet_interlock.Hold:
            raise
        except Exception as exc:
            return Decision("HOLD_UNSAFE", f"process table unavailable: {exc}")
        if not valid_lock_pair(lock):
            refusal = corrupt_lock_refusal(state, process_snapshot)
            if refusal is not None:
                return Decision("HOLD_UNSAFE", refusal)
            storage.unlink(storage.root / "magistrate.lock")
            lock = None
        else:
            owner = owned_process(lock, process_snapshot)
        if lock is not None and owner is None:
            twins = [row.pid for row in process_snapshot
                     if "<defunct>" not in row.command.casefold()
                     and handoff_process_role(row.command) == "resumed_twin"]
            if twins:
                return Decision("HOLD_UNSAFE", f"dead_lock_resumed_twin: pids={twins}")
            storage.unlink(storage.root / "magistrate.lock")
            lock = None

    active_plans = [plan for plan in plans if plan_span_active(plan, wall.timestamp(), storage, state)]
    if probe_span_active or desk:
        stop = StopObservation("NOT_PROBED", "remote stop probe skipped during "
                               + ("plan span" if probe_span_active else "desk span"))
    else:
        try:
            stop = _probe_remote_stop(storage, deps, state)
        except quiet_interlock.Hold:
            raise
        except Exception as exc:
            stop = StopObservation("NETWORK_UNCERTAIN", f"git probe exception: {exc}")
    state["remote_stop"] = {
        "state": stop.state,
        "detail": stop.detail,
        "observed_monotonic": monotonic,
    }
    if storage.exists(storage.root / "STOP"):
        stop = StopObservation("STOPPED", "local STOP file present")
    if active_plans:
        census = release_census or _observe(storage, deps.census)
        if release_census is None:
            append_census_event(storage, state, wall, census)
        if release_census is not None and release_held:
            return Decision("HOLD_CENSUS", "agent census, driver probe or plan process table non-empty "
                            "after delivered refusal or terminal window",
                            adopt=owner is not None)
        if owner is not None:
            phase = standdown_phase(min(active_plans, key=lambda item: item.t0_epoch_s), wall.timestamp())
            return Decision(
                f"STANDDOWN_{phase}",
                f"owned session; plan span; phase={phase}",
                adopt=True,
            )
        if not census.empty:
            return Decision("HOLD_CENSUS", "production census non-empty inside plan span")
        return Decision("FENCED", "plan span active and census empty")
    if desk:
        return Decision("FENCED", f"desk fence active: {desk['purpose']}", adopt=owner is not None)
    if stop.state == "STOPPED":
        return Decision("STOPPED", stop.detail, adopt=owner is not None)
    if stop.state not in {"CLEAR", "NOT_PROBED"}:
        return Decision("NETWORK_UNCERTAIN", stop.detail, adopt=owner is not None)
    if owner is not None:
        return Decision("ACTIVE", f"owned pid {owner.pid} is live", adopt=True)
    if wall.timestamp() < float(state.get("next_eligible_epoch_s", 0.0)):
        waiting_state = (
            "BACKOFF_USAGE"
            if state.get("last_exit_class") == "usage_exhausted"
            else "BACKOFF"
        )
        return Decision(waiting_state, "backoff has not expired")
    if lock is not None:
        return Decision("HOLD_UNSAFE", "magistrate.lock could not be cleared")
    return _launch_fence(storage, deps, state) or Decision("LAUNCHING", "all launch predicates clear", launch=True)


def resolve_session_binary(path: Path) -> Path:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise RuntimeError(f"session binary symlink unavailable: {path}: {exc}") from exc
    if not stat.S_ISLNK(metadata.st_mode):
        raise RuntimeError(f"session binary must be a symlink: {path}")
    try:
        target = path.resolve(strict=True)
        target_metadata = target.stat()
    except OSError as exc:
        raise RuntimeError(f"session binary symlink is dangling: {path}: {exc}") from exc
    if not stat.S_ISREG(target_metadata.st_mode) or not os.access(target, os.X_OK):
        raise RuntimeError(f"session binary target is not an executable regular file: {path}")
    return path


def render_prompt(storage: Storage, state: Mapping[str, Any], now: dt.datetime) -> str:
    text = PROMPT_TEMPLATE.read_text(encoding="utf-8")
    replacements = {
        "@@ACTIVATION_ID@@": str(state.get("activation_id")),
        "@@CUSTODY_ROOT@@": str(storage.root),
        "@@LAUNCH_ISO@@": now.isoformat(),
        "@@NOTICE_PENDING@@": json.dumps(state.get("notice_pending", []), sort_keys=True),
        "@@FENCED_CHECKOUTS@@": json.dumps(
            state.get("fenced_checkouts", fenced_checkout_rows(())),
            sort_keys=True,
            separators=(",", ":"),
        ),
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def session_argv(binary: Path, prompt: str, activation_id: str) -> tuple[str, ...]:
    return (
        str(binary),
        "-p",
        prompt,
        *SESSION_ARGV_AFTER_PROMPT,
        "--name",
        f"joulewise-magistrate-{activation_id[:12]}",
    )


def stable_descendants(processes: ProcessTable, root_pid: int,
                       *, storage: Storage | None = None) -> list[int]:
    """Walk ppid edges repeatedly; process groups are deliberately irrelevant."""

    seen = {root_pid}
    unchanged = 0
    for _ in range(8):
        snapshot = [
            process
            for process in _observe(storage, processes.snapshot)
            if "<defunct>" not in process.command.casefold()
        ]
        before = set(seen)
        changed = True
        while changed:
            changed = False
            for process in snapshot:
                if process.ppid in seen and process.pid not in seen:
                    seen.add(process.pid)
                    changed = True
        if seen == before:
            unchanged += 1
            if unchanged >= 2:
                break
        else:
            unchanged = 0
    return sorted(seen, reverse=True)


def signal_owned_tree(processes: ProcessTable, root_pid: int, signum: int,
                      *, storage: Storage | None = None) -> list[int]:
    pids = stable_descendants(processes, root_pid, storage=storage)
    # Descendants are signalled before the root so they cannot be orphaned first.
    for pid in [item for item in pids if item != root_pid] + [root_pid]:
        _require_service(storage)
        processes.send_signal(pid, signum)
    return pids


class AdoptedChild:
    """Read-only Popen substitute for a child whose prior supervisor exited."""

    def __init__(self, processes: ProcessTable, lock_record: Mapping[str, Any]) -> None:
        self.pid = int(lock_record["pid"])
        self._processes = processes
        self._lock_record = lock_record

    def poll(self) -> int | None:
        return (
            None
            if owned_process(self._lock_record, self._processes.snapshot()) is not None
            else 0
        )


class ResidentSupervisor:
    def __init__(
        self,
        storage: Storage,
        deps: Dependencies,
        state: dict[str, Any],
        child: Child,
        lock_record: dict[str, Any],
        stdout_path: Path,
        stderr_path: Path,
    ) -> None:
        self.storage = storage
        self.deps = deps
        self.state = state
        self.child = child
        self.lock_record = lock_record
        self.stdout_path = stdout_path
        self.stderr_path = stderr_path
        cached_stop = state.get("remote_stop")
        if isinstance(cached_stop, Mapping):
            cached_state = str(cached_stop.get("state", "NETWORK_UNCERTAIN"))
            cached_detail = str(cached_stop.get("detail", "remote stop has not been probed"))
            try:
                cached_monotonic = float(cached_stop.get("observed_monotonic", float("-inf")))
            except (TypeError, ValueError):
                cached_monotonic = float("-inf")
        else:
            cached_state = "NETWORK_UNCERTAIN"
            cached_detail = "remote stop has not been probed"
            cached_monotonic = float("-inf")
        self._remote_stop = StopObservation(cached_state, cached_detail)
        self._remote_stop_observed_monotonic = cached_monotonic
        self._remote_probe_started_monotonic = cached_monotonic
        self._remote_probe_thread: threading.Thread | None = None
        self._remote_probe_lock = threading.Lock()

    def _run_remote_probe(self) -> None:
        try:
            observation = _probe_remote_stop(self.storage, self.deps, self.state)
        except quiet_interlock.Hold:
            return
        except Exception as exc:
            observation = StopObservation("NETWORK_UNCERTAIN", f"git probe exception: {exc}")
        observed_monotonic = self.deps.monotonic()
        with self._remote_probe_lock:
            if _quiet_hold(self.storage):
                return
            if observation.state == "NOT_PROBED":
                # Record the abandoned refresh without replacing the last
                # completed remote observation or its freshness timestamp.
                self.state["remote_stop"] = {
                    "state": observation.state,
                    "detail": observation.detail,
                    "observed_monotonic": observed_monotonic,
                }
                return
            self._remote_stop = observation
            self._remote_stop_observed_monotonic = observed_monotonic

    def _cached_remote_stop(self, monotonic: float) -> StopObservation:
        """Return immediately; refresh the remote switch only on a daemon thread."""

        with self._remote_probe_lock:
            thread = self._remote_probe_thread
            if thread is not None and not thread.is_alive():
                self._remote_probe_thread = None
                thread = None
            due = monotonic - self._remote_probe_started_monotonic >= REMOTE_STOP_PROBE_CADENCE_S
            try:
                allowed = _remote_probe_allowed(self.storage, self.deps, self.state)
            except quiet_interlock.Hold:
                raise
            except Exception as exc:
                allowed = False
                # An unreadable fence suppresses transport but keeps the cached
                # observation, so state and notices stay as at baseline (review F4).
                observation = self._remote_stop
            else:
                observation = (self._remote_stop if allowed else
                               StopObservation("NOT_PROBED", "remote stop probe skipped during plan span"))
            _require_service(self.storage)
            if thread is None and due and allowed:
                self._remote_probe_started_monotonic = monotonic
                thread = threading.Thread(
                    target=self._run_remote_probe,
                    name="magistrate-remote-stop-probe",
                    daemon=True,
                )
                _require_service(self.storage)
                thread.start()
                self._remote_probe_thread = thread
            observed_monotonic = self._remote_stop_observed_monotonic
            self.state["remote_stop"] = {
                "state": observation.state,
                "detail": observation.detail,
                "observed_monotonic": monotonic if observation.state == "NOT_PROBED" else observed_monotonic,
            }
        return observation

    def _output_tail(self) -> str:
        pieces: list[str] = []
        for path in (self.stdout_path, self.stderr_path):
            try:
                pieces.append(self.storage.read_text(path)[-4096:])
            except OSError:
                pass
        return "\n".join(pieces)

    def _finish_child(self, exit_code: int, now: dt.datetime) -> bool:
        requested = self.storage.exists(self.storage.root / "standdown.request")
        self.storage.unlink(self.storage.root / "magistrate.lock")
        self.state["resident_session"] = None
        self.state["clock_drain"] = False
        self.state["resident_hold_drain"] = None
        if requested:
            self.storage.unlink(self.storage.root / "standdown.request")
            self.state["standdown_phase"] = "COMPLETE"
            self.state["backoff_index"] = 0
            transition(
                self.storage,
                self.state,
                "FENCED",
                f"cooperative stand-down exit={exit_code}",
                now,
            )
        else:
            exit_class = classify_exit(exit_code, self._output_tail())
            if exit_class == "clean":
                self.state["backoff_index"] = 0
                self.state["usage_backoff_index"] = 0
                self.state["generic_backoff_index"] = 0
                self.state["next_eligible_monotonic"] = self.deps.monotonic() + 300
                self.state["next_eligible_epoch_s"] = now.timestamp() + 300
                self.state["backoff_boot_id"] = _observe(
                    self.storage, lambda: current_boot_id(storage=self.storage))
                transition(self.storage, self.state, "IDLE", "clean activation exit", now)
            else:
                apply_backoff(
                    self.storage,
                    self.state,
                    now,
                    self.deps.monotonic(),
                    exit_class,
                    f"session exit={exit_code} class={exit_class}",
                )
        self.storage.atomic_json(self.storage.root / "state.json", self.state)
        return False

    def _write_request(self, plan: NightPlan | None, now: dt.datetime, *, reason: str) -> None:
        path = self.storage.root / "standdown.request"
        if self.storage.exists(path):
            return
        value: dict[str, Any] = {
            "reason": reason,
            "requested_epoch_s": now.timestamp(),
            "requested_monotonic": self.deps.monotonic(),
            # Courtesy only: a plan's absolute TERM/KILL deadlines still win.
            "exit_within_s": STANDDOWN_EXIT_WITHIN_S,
        }
        if plan is not None:
            value.update(
                {
                    "plan_id": plan.plan_id,
                    "t0_epoch_s": plan.t0_epoch_s,
                    "term_epoch_s": plan.t0_epoch_s - TERM_LEAD_S,
                    "kill_epoch_s": plan.t0_epoch_s - KILL_LEAD_S,
                }
            )
        self.storage.atomic_json(path, value)

    def _record_signal(self, now: dt.datetime, signum: int, pids: Sequence[int]) -> None:
        self.storage.append_jsonl(
            self.storage.root / "events.jsonl",
            {
                "schema": EVENT_SCHEMA,
                "kind": "signal",
                "activation_id": self.state.get("activation_id"),
                "epoch_s": now.timestamp(),
                "signal": signal.Signals(signum).name,
                "pids": list(pids),
            },
        )

    def _forced_hold(self, now: dt.datetime) -> bool:
        owner_gone = False
        for _ in range(SUPERVISOR_POLL_S):
            if _observe(self.storage, self.child.poll) is not None:
                owner_gone = True
                break
            if owned_process(self.lock_record, _observe(self.storage, self.deps.processes.snapshot)) is None:
                owner_gone = True
                break
            self.deps.sleep(1)
        census = _observe(self.storage, self.deps.census)
        append_census_event(self.storage, self.state, now, census)
        if owner_gone:
            self.storage.unlink(self.storage.root / "magistrate.lock")
            self.state["resident_session"] = None
            self.state["clock_drain"] = False
            self.state["resident_hold_drain"] = None
        self.storage.unlink(self.storage.root / "standdown.request")
        self.state["standdown_phase"] = "COMPLETE"
        held = not census.empty or not owner_gone
        transition(
            self.storage,
            self.state,
            "HOLD_CENSUS" if held else "FENCED",
            (
                "owned process survived forced stand-down"
                if not owner_gone
                else "post-kill census non-empty"
                if not census.empty
                else "forced stand-down complete"
            ),
            now,
            notice="forced_standdown",
        )
        self.storage.atomic_json(self.storage.root / "state.json", self.state)
        return False

    def _enforce_plan(self, plan: NightPlan, now: dt.datetime) -> bool:
        phase = standdown_phase(plan, now.timestamp())
        self._write_request(plan, now, reason=f"plan {plan.plan_id} stand-down")
        if phase == "REQUEST":
            transition(
                self.storage,
                self.state,
                "STANDDOWN_REQUESTED",
                f"plan={plan.plan_id}; t0={plan.t0_epoch_s}",
                now,
            )
        elif phase == "TERM":
            if self.state.get("standdown_phase") != "TERM":
                owner = owned_process(self.lock_record, _observe(self.storage, self.deps.processes.snapshot))
                if owner is None:
                    return self._forced_hold(now)
                pids = signal_owned_tree(self.deps.processes, owner.pid, signal.SIGTERM, storage=self.storage)
                self._record_signal(now, signal.SIGTERM, pids)
                self.state["standdown_phase"] = "TERM"
            transition(
                self.storage,
                self.state,
                "STANDDOWN_TERM",
                f"plan={plan.plan_id}; t0={plan.t0_epoch_s}",
                now,
            )
        elif phase == "KILL":
            owner = owned_process(self.lock_record, _observe(self.storage, self.deps.processes.snapshot))
            if owner is None:
                return self._forced_hold(now)
            pids = signal_owned_tree(self.deps.processes, owner.pid, signal.SIGKILL, storage=self.storage)
            self._record_signal(now, signal.SIGKILL, pids)
            return self._forced_hold(now)
        self.storage.atomic_json(self.storage.root / "state.json", self.state)
        return True

    def _enforce_drain(
        self,
        now: dt.datetime,
        monotonic: float,
        *,
        reason: str,
        state_name: str,
        plan: NightPlan | None,
        notice: str | None = None,
        record_resident_start: bool = False,
    ) -> bool:
        self._write_request(plan, now, reason=reason)
        resident_hold = self.state.get("resident_hold_drain")
        drain_state = dict(resident_hold) if isinstance(resident_hold, Mapping) else None
        if record_resident_start:
            self.storage.append_jsonl(
                self.storage.root / "events.jsonl",
                {
                    "schema": EVENT_SCHEMA,
                    "kind": "resident_drain_started",
                    "activation_id": self.state.get("activation_id"),
                    "activation_spawn_epoch_s": _activation_spawn_epoch_s(self.state),
                    "epoch_s": now.timestamp(),
                    "reason": reason,
                },
            )
            if drain_state is not None:
                drain_state["started"] = True
        requested = json.loads(self.storage.read_text(self.storage.root / "standdown.request"))
        try:
            requested_monotonic = float(requested["requested_monotonic"])
            elapsed = max(0.0, monotonic - requested_monotonic)
        except (KeyError, TypeError, ValueError):
            elapsed = max(0.0, now.timestamp() - float(requested["requested_epoch_s"]))
        plan_phase = standdown_phase(plan, now.timestamp()) if plan is not None else None
        kill_due = (
            elapsed >= STOP_COOPERATIVE_S + STOP_TERM_GRACE_S
            or plan_phase == "KILL"
        )
        term_due = elapsed >= STOP_COOPERATIVE_S or plan_phase in {"TERM", "KILL"}
        if kill_due:
            if (
                plan_phase == "KILL"
                and isinstance(self.child, AdoptedChild)
                and self.state.get("standdown_phase") != "TERM"
                and (drain_state is None or drain_state.get("stage") != "TERM")
            ):
                owner = owned_process(self.lock_record, _observe(self.storage, self.deps.processes.snapshot))
                if owner is None:
                    return self._forced_hold(now)
                term_pids = signal_owned_tree(
                    self.deps.processes, owner.pid, signal.SIGTERM, storage=self.storage
                )
                self._record_signal(now, signal.SIGTERM, term_pids)
                self.state["standdown_phase"] = "TERM"
            if drain_state is not None:
                drain_state["stage"] = "KILL"
                self.state["resident_hold_drain"] = drain_state
            owner = owned_process(self.lock_record, _observe(self.storage, self.deps.processes.snapshot))
            if owner is None:
                return self._forced_hold(now)
            pids = signal_owned_tree(self.deps.processes, owner.pid, signal.SIGKILL, storage=self.storage)
            self._record_signal(now, signal.SIGKILL, pids)
            return self._forced_hold(now)
        if (
            term_due
            and self.state.get("standdown_phase") != "TERM"
            and (drain_state is None or drain_state.get("stage") != "TERM")
        ):
            owner = owned_process(self.lock_record, _observe(self.storage, self.deps.processes.snapshot))
            if owner is None:
                return self._forced_hold(now)
            pids = signal_owned_tree(self.deps.processes, owner.pid, signal.SIGTERM, storage=self.storage)
            self._record_signal(now, signal.SIGTERM, pids)
            self.state["standdown_phase"] = "TERM"
            if drain_state is not None:
                drain_state["stage"] = "TERM"
        elif drain_state is not None and drain_state.get("stage") not in {"TERM", "KILL"}:
            drain_state["stage"] = "REQUEST"
        if drain_state is not None:
            self.state["resident_hold_drain"] = drain_state
        transition(self.storage, self.state, state_name, reason, now, notice=notice)
        self.storage.atomic_json(self.storage.root / "state.json", self.state)
        return True

    def step(self) -> bool:
        _require_service(self.storage)
        now = self.deps.wall_now().astimezone()
        monotonic = self.deps.monotonic()
        # The email acknowledgement is durable evidence and must win even if
        # the child exits between resident polls.
        consume_notice_ack(self.storage, self.state, now)
        exit_code = _observe(self.storage, self.child.poll)
        if exit_code is not None:
            return self._finish_child(exit_code, now)

        uncertain = clock_uncertain(self.state, now, monotonic)
        if uncertain:
            self.state["clock_drain"] = True
        snapshot = load_plans(self.storage, now_epoch_s=now.timestamp())
        record_plan_diagnostics(
            self.storage,
            snapshot.diagnostics,
            activation_id=str(self.state.get("activation_id") or "pre-activation"),
            activation_spawn_epoch_s=_activation_spawn_epoch_s(self.state),
        )
        plans = list(snapshot.plans)
        armed = armed_plans(plans, now.timestamp(), self.storage)
        self.state["fenced_checkouts"] = fenced_checkout_rows(armed)
        conflicts = plan_conflicts(armed)
        plan = relevant_standdown_plan(plans, now.timestamp(), self.storage)
        if self.state.get("clock_drain"):
            return self._enforce_drain(
                now,
                monotonic,
                reason="wall and monotonic deltas disagree; conservative resident drain",
                state_name="CLOCK_UNCERTAIN",
                plan=plan,
                notice="clock_uncertain",
            )
        resident_hold = self.state.get("resident_hold_drain")
        if isinstance(resident_hold, Mapping):
            return self._enforce_drain(
                now,
                monotonic,
                reason=str(resident_hold.get("reason", "durable unsafe-plan hold")),
                state_name="HOLD_UNSAFE",
                plan=plan,
                notice=(
                    str(resident_hold["notice"])
                    if resident_hold.get("notice") is not None
                    else None
                ),
                record_resident_start=not bool(resident_hold.get("started")),
            )
        if snapshot.errors or conflicts:
            reason = (
                "; ".join(snapshot.errors)
                if snapshot.errors
                else "plan_conflict: " + "; ".join(conflicts)
            )
            notice = "plan_conflict" if conflicts else None
            self.state["resident_hold_drain"] = {
                "reason": reason,
                "notice": notice,
                "stage": None,
                "started": False,
            }
            return self._enforce_drain(
                now,
                monotonic,
                reason=reason,
                state_name="HOLD_UNSAFE",
                plan=plan,
                notice=notice,
                record_resident_start=True,
            )

        # Physical stand-down deadlines are resolved before consulting even a
        # cached remote result.  An in-flight network probe runs independently
        # and can never delay this path.
        if plan is not None:
            return self._enforce_plan(plan, now)

        if self.storage.exists(self.storage.root / "STOP"):
            stop = StopObservation("STOPPED", "local STOP file present")
        else:
            stop = self._cached_remote_stop(monotonic)
        if stop.state == "STOPPED":
            return self._enforce_drain(
                now,
                monotonic,
                reason=stop.detail,
                state_name="STOP_REQUESTED",
                plan=plan,
            )
        if stop.state not in {"CLEAR", "NOT_PROBED"}:
            transition(
                self.storage,
                self.state,
                "NETWORK_UNCERTAIN",
                stop.detail,
                now,
                notice="network_uncertain",
            )
            self.storage.atomic_json(self.storage.root / "state.json", self.state)
            return True

        transition(self.storage, self.state, "ACTIVE", "owned session running", now)
        self.storage.atomic_json(self.storage.root / "state.json", self.state)
        return True

    def run(self) -> None:
        try:
            while True:
                started = self.deps.monotonic()
                if not self.step():
                    return
                elapsed = max(0.0, self.deps.monotonic() - started)
                _require_service(self.storage)
                self.deps.sleep(max(0.0, SUPERVISOR_POLL_S - elapsed))
        finally:
            # Do not drop the inherited mutex underneath an outstanding read.
            # Join outside the cache lock so its worker can finish publishing.
            if self.storage.permit is not None and self._remote_probe_thread is not None:
                self._remote_probe_thread.join()


@contextlib.contextmanager
def _publishing_session(storage: Storage) -> Iterable[None]:
    """Revocation must precede even the supervisor's outer failure handler."""
    try:
        yield
        _require_service(storage)
    except BaseException:
        if storage.permit is not None:
            storage.permit.revoke()
        raise


def start_session(
    storage: Storage,
    deps: Dependencies,
    state: dict[str, Any],
    *,
    binary_path: Path | None = None,
) -> ResidentSupervisor | None:
    if _quiet_hold(storage):
        return None
    if storage.permit is not None and read_lock(storage) is not None:
        _recovery_hold(storage, "existing session at direct start")
    now = deps.wall_now().astimezone()
    activation_id = str(uuid.uuid4())
    activation_spawn_epoch_s = now.timestamp()
    state["activation_id"] = activation_id
    state["activation_spawn_epoch_s"] = activation_spawn_epoch_s
    state["resident_hold_drain"] = None
    state["attempt"] = int(state.get("attempt", 0)) + 1
    if deps.fixture_census is not None:
        # Observational only: no change to agent census or launch predicates.
        storage.append_jsonl(storage.root / "events.jsonl", {
            "schema": EVENT_SCHEMA,
            "kind": "fixture_orphan_census",
            "activation_id": activation_id,
            "epoch_s": now.timestamp(),
            "fixture_orphans": dict(_observe(storage, deps.fixture_census)),
        })
    requested_binary = binary_path or Path(
        os.environ.get(SESSION_BIN_ENV, str(DEFAULT_SESSION_BIN))
    )
    binary = resolve_session_binary(requested_binary)
    if _quiet_hold(storage):
        return None
    binary_version = _observe(storage, lambda: deps.version_probe(binary))
    prompt = render_prompt(storage, state, now)
    attempt_dir = storage.root / "attempts" / activation_id
    storage.mkdir(attempt_dir)
    prompt_path = attempt_dir / "prompt.md"
    stdout_path = attempt_dir / f"attempt-{state['attempt']}.stream.jsonl"
    stderr_path = attempt_dir / f"attempt-{state['attempt']}.stderr.log"
    storage.atomic_bytes(prompt_path, prompt.encode("utf-8"))
    argv = session_argv(binary, prompt, activation_id)
    supervisor_process = process_by_pid(_observe(storage, deps.processes.snapshot), os.getpid())
    starting_lock = {
        "schema": LOCK_SCHEMA,
        "activation_id": activation_id,
        "activation_spawn_epoch_s": activation_spawn_epoch_s,
        "pid": os.getpid(),
        "start_time": (
            supervisor_process.start_time if supervisor_process is not None else "unobserved"
        ),
        "supervisor_pid": os.getpid(),
        "launch_epoch_s": now.timestamp(),
        "binary_symlink": str(binary),
        "binary_version": binary_version,
        "status": "STARTING",
    }
    # Recheck the desk after interpreter/version/prompt work, just before
    # spawn. With no desk file, the existing plan path does no extra work.
    try:
        desk = desk_fence_active(storage, deps, deps.wall_now().timestamp())
    except quiet_interlock.Hold:
        raise
    except (OSError, ValueError, OverflowError, RuntimeError) as exc:
        fence = Decision("HOLD_UNSAFE", f"desk_fence: {exc}")
    else:
        fence = Decision("FENCED", "desk fence active before spawn") if desk else None
    if fence is not None:
        transition(storage, state, fence.state, fence.reason, deps.wall_now().astimezone())
        storage.atomic_json(storage.root / "state.json", state)
        return None
    with _publishing_session(storage):
        storage.exclusive_json(storage.root / "magistrate.lock", starting_lock)
        try:
            _require_service(storage)
            spawn = deps.spawn
            if spawn is real_spawn:
                spawn = partial(real_spawn, storage=storage)
            child = _observe(storage, lambda: spawn(argv, CANONICAL_REPO, stdout_path, stderr_path))
        except Exception:
            if storage.permit is not None:
                _recovery_hold(storage, "unconfirmed child start")
            storage.unlink(storage.root / "magistrate.lock")
            raise

        process: ProcessInfo | None = None
        for _ in range(20):
            process = process_by_pid(_observe(storage, deps.processes.snapshot), child.pid)
            if process is not None:
                break
            deps.sleep(0.1)
        if process is None:
            raise RuntimeError(f"spawned pid {child.pid} absent from process table")
        lock_record = {
            "schema": LOCK_SCHEMA,
            "activation_id": activation_id,
            "activation_spawn_epoch_s": activation_spawn_epoch_s,
            "pid": child.pid,
            "start_time": process.start_time,
            "supervisor_pid": os.getpid(),
            "launch_epoch_s": now.timestamp(),
            "binary_symlink": str(binary),
            "binary_version": binary_version,
            "status": "ACTIVE",
        }
        storage.atomic_json(storage.root / "magistrate.lock", lock_record)
        state["resident_session"] = lock_record
        state["standdown_phase"] = None
        state["clock_drain"] = False
        transition(storage, state, "ACTIVE", f"spawned activation {activation_id}", now)
        storage.atomic_json(storage.root / "state.json", state)
        return ResidentSupervisor(
            storage,
            deps,
            state,
            child,
            lock_record,
            stdout_path,
            stderr_path,
        )


def start_session_guarded(
    storage: Storage,
    deps: Dependencies,
    state: dict[str, Any],
    *,
    binary_path: Path | None = None,
) -> ResidentSupervisor | None:
    try:
        return start_session(storage, deps, state, binary_path=binary_path)
    except Exception as exc:
        if isinstance(exc, quiet_interlock.Hold) and storage.permit is not None:
            storage.permit.revoke()
        if _quiet_hold(storage):
            return None
        now = deps.wall_now().astimezone()
        apply_backoff(
            storage,
            state,
            now,
            deps.monotonic(),
            "generic_error",
            f"supervisor start failed: {type(exc).__name__}: {exc}",
        )
        storage.atomic_json(storage.root / "state.json", state)
        return None


def adopt_session(
    storage: Storage, deps: Dependencies, state: dict[str, Any]
) -> ResidentSupervisor:
    _require_service(storage)
    lock_record = read_lock(storage)
    process_snapshot = _observe(storage, deps.processes.snapshot)
    owner = owned_process(lock_record, process_snapshot)
    if lock_record is None or owner is None:
        raise RuntimeError("owned session disappeared before supervisor adoption")
    activation_id = str(lock_record["activation_id"])
    state["activation_id"] = activation_id
    launch_epoch_s = lock_record.get(
        "activation_spawn_epoch_s", lock_record.get("launch_epoch_s")
    )
    if isinstance(launch_epoch_s, (int, float)) and not isinstance(launch_epoch_s, bool):
        state["activation_spawn_epoch_s"] = float(launch_epoch_s)
    state["resident_session"] = dict(lock_record)
    attempt = int(state.get("attempt", 1) or 1)
    attempt_dir = storage.root / "attempts" / activation_id
    storage.append_jsonl(
        storage.root / "events.jsonl",
        {
            "schema": EVENT_SCHEMA,
            "kind": "supervisor_adopted",
            "activation_id": activation_id,
            "pid": owner.pid,
            "epoch_s": deps.wall_now().astimezone().timestamp(),
        },
    )
    return ResidentSupervisor(
        storage,
        deps,
        state,
        AdoptedChild(deps.processes, lock_record),
        dict(lock_record),
        attempt_dir / f"attempt-{attempt}.stream.jsonl",
        attempt_dir / f"attempt-{attempt}.stderr.log",
    )


def adopt_recorded_session_for_drain(
    storage: Storage,
    deps: Dependencies,
    state: dict[str, Any],
    *,
    reason: str,
    notice: str | None,
) -> ResidentSupervisor | None:
    """Adopt one state-recorded child for a single durable drain step."""

    _require_service(storage)
    current_lock = read_lock(storage)
    if current_lock is not None and not valid_lock_pair(current_lock):
        # A corrupt-lock refusal must retain the durable recovery record, even
        # when an earlier plan hold took precedence in decide().
        return None
    recorded = state.get("resident_session")
    if not isinstance(recorded, Mapping) or recorded.get("schema") != LOCK_SCHEMA:
        return None
    lock_record = dict(recorded)
    pid = lock_record.get("pid")
    start_time = lock_record.get("start_time")
    activation = str(lock_record.get("activation_id") or state.get("activation_id"))
    owner = owned_process(lock_record, _observe(storage, deps.processes.snapshot))
    now = deps.wall_now().astimezone()
    if owner is None:
        if any(handoff_process_role(row.command) == "resumed_twin"
               and "<defunct>" not in row.command.casefold()
               for row in _observe(storage, deps.processes.snapshot)):
            # Preserve the ownership evidence even when a plan hold takes precedence
            # over the named dead-lock refusal in decide().
            return None
        storage.append_jsonl(
            storage.root / "events.jsonl",
            {
                "schema": EVENT_SCHEMA,
                "kind": "already_gone",
                "pid": pid,
                "start_time": start_time,
                "activation": activation,
                "epoch_s": now.timestamp(),
            },
        )
        state["resident_session"] = None
        state["resident_hold_drain"] = {
            "reason": reason,
            "notice": notice,
            "stage": "already_gone",
            "started": False,
        }
        current_lock = read_lock(storage)
        if current_lock == lock_record:
            storage.unlink(storage.root / "magistrate.lock")
        storage.atomic_json(storage.root / "state.json", state)
        return None

    state["activation_id"] = activation
    launch_epoch_s = lock_record.get(
        "activation_spawn_epoch_s", lock_record.get("launch_epoch_s")
    )
    if isinstance(launch_epoch_s, (int, float)) and not isinstance(launch_epoch_s, bool):
        state["activation_spawn_epoch_s"] = float(launch_epoch_s)
    resident_hold = state.get("resident_hold_drain")
    if not isinstance(resident_hold, Mapping) or resident_hold.get("stage") == "already_gone":
        state["resident_hold_drain"] = {
            "reason": reason,
            "notice": notice,
            "stage": None,
            "started": False,
        }
    storage.append_jsonl(
        storage.root / "events.jsonl",
        {
            "schema": EVENT_SCHEMA,
            "kind": "resident_adopted",
            "pid": owner.pid,
            "start_time": owner.start_time,
            "activation": activation,
            "activation_id": activation,
            "epoch_s": now.timestamp(),
        },
    )
    attempt = int(state.get("attempt", 1) or 1)
    attempt_dir = storage.root / "attempts" / activation
    return ResidentSupervisor(
        storage,
        deps,
        state,
        AdoptedChild(deps.processes, lock_record),
        lock_record,
        attempt_dir / f"attempt-{attempt}.stream.jsonl",
        attempt_dir / f"attempt-{attempt}.stderr.log",
    )


@contextlib.contextmanager
def service_lock(storage: Storage) -> Iterable[int | None]:
    if storage.permit is not None or _requires_interlock(storage.root):
        raise quiet_interlock.Hold("rehearsal lock unavailable on deployed host")
    storage.mkdir(storage.root)
    path = storage._write_path(storage.root / "watchdog.lock")
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
            return
        yield descriptor
    finally:
        os.close(descriptor)


def tick(storage: Storage, deps: Dependencies, *, dry_run: bool = False) -> Decision:
    _require_service(storage)
    if storage.permit is not None:
        read_lock(storage)  # Refuse before even plan diagnostics can write.
    state = load_state(storage)
    observed_wall = deps.wall_now().astimezone()
    snapshot = load_plans(storage, now_epoch_s=observed_wall.timestamp())
    record_plan_diagnostics(
        storage,
        snapshot.diagnostics,
        activation_id=str(state.get("activation_id") or "pre-activation"),
        activation_spawn_epoch_s=_activation_spawn_epoch_s(state),
    )
    decision = decide(storage, deps, state, plan_snapshot=snapshot)
    now = deps.wall_now().astimezone()
    notice = None
    if decision.state in {"CLOCK_UNCERTAIN", "NETWORK_UNCERTAIN", "HOLD_CENSUS"}:
        notice = decision.state.lower()
    elif decision.reason.startswith("plan_conflict:"):
        notice = "plan_conflict"
    elif decision.reason.startswith("corrupt_lock_"):
        notice = decision.reason.split(":", 1)[0]
        # Keep event dedupe independent of notice acknowledgements, and reset
        # it for each activation. Include the full reason so changed PID lists
        # receive distinct IDs at both enqueue and acknowledgement boundaries.
        activation = str(state.get("activation_id") or "pre-activation")
        digest = hashlib.sha256(decision.reason.encode("utf-8")).hexdigest()
        notice_id = f"corrupt-lock-{activation}-{digest}"
        seen = state.setdefault("corrupt_lock_refusals", {})
        if seen.get("activation_id") != activation:
            seen = {"activation_id": activation, "ids": []}
            state["corrupt_lock_refusals"] = seen
        if notice_id not in seen["ids"]:
            storage.append_jsonl(storage.root / "events.jsonl", {
                "schema": EVENT_SCHEMA,
                "kind": "corrupt_lock_refusal",
                "reason": decision.reason,
                "epoch_s": now.timestamp(),
            })
            pending = state.setdefault("notice_pending", [])
            if not any(isinstance(item, dict) and item.get("id") == notice_id
                       for item in pending):
                pending.append({"id": notice_id, "kind": notice,
                                "reason": decision.reason, "epoch_s": now.timestamp()})
            seen["ids"].append(notice_id)
        # The refusal already has an event and a notice, so avoid a duplicate
        # notice when this tick also changes state.
        notice = None
    transition(storage, state, decision.state, decision.reason, now, notice=notice)
    storage.atomic_json(storage.root / "state.json", state)
    if dry_run:
        return decision
    _require_service(storage)
    if decision.state == "HOLD_UNSAFE":
        supervisor = adopt_recorded_session_for_drain(
            storage,
            deps,
            state,
            reason=decision.reason,
            notice=notice,
        )
        if supervisor is not None:
            supervisor.step()
        return decision
    if not decision.launch and not decision.adopt:
        return decision

    if decision.launch:
        fence = _launch_fence(storage, deps, state)
        if fence is not None:
            now = deps.wall_now().astimezone()
            transition(storage, state, fence.state, fence.reason, now)
            storage.atomic_json(storage.root / "state.json", state)
            return fence
    _require_service(storage)
    pid = os.fork()
    if pid:
        return decision
    try:
        _require_service(storage)
        os.setsid()
        _require_service(storage)
        supervisor = (
            start_session_guarded(storage, deps, state)
            if decision.launch
            else adopt_session(storage, deps, state)
        )
        if supervisor is not None:
            supervisor.run()
    except BaseException as exc:
        if not _quiet_hold(storage):
            failed_now = deps.wall_now().astimezone()
            apply_backoff(
                storage,
                state,
                failed_now,
                deps.monotonic(),
                "generic_error",
                f"supervisor start failed: {type(exc).__name__}: {exc}",
            )
            storage.atomic_json(storage.root / "state.json", state)
    finally:
        # Never fall through into the original tick after fork, even if
        # inspection itself is interrupted. An exit does not clear custody.
        status = 3
        try:
            if not _quiet_hold(storage):
                status = 0
        finally:
            os._exit(status)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        nargs="?",
        choices=("tick", "handoff-inventory", "handoff-daemons"),
        default="tick",
        help="run one watchdog tick or print the read-only install-handoff PID inventory",
    )
    parser.add_argument("--dry-run", action="store_true", help="print decisions and suppress writes/spawn")
    parser.add_argument(
        "--custody-root",
        type=Path,
        default=Path(os.environ.get(CUSTODY_ROOT_ENV, str(DEFAULT_CUSTODY_ROOT))),
    )
    parser.add_argument(
        "--adopt-pid",
        action="append",
        type=int,
        default=[],
        help="handoff-inventory only: explicitly adopt one candidate PID",
    )
    parser.add_argument(
        "--start",
        action="append",
        default=[],
        help="handoff-inventory only: exact start token paired with --adopt-pid",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "handoff-daemons":
        try:
            daemons = handoff_daemons(RealProcessTable().snapshot())
        except Exception as exc:
            print(f"handoff_daemon_check_failed: {exc}", file=sys.stderr)
            return 3
        print(json.dumps([dataclasses.asdict(row) | {"role": handoff_process_role(row.command)}
                          for row in daemons], sort_keys=True, indent=2))
        return 3 if daemons else 0
    if args.command == "handoff-inventory":
        if len(args.adopt_pid) != len(args.start):
            print(
                "handoff-inventory failed: each --adopt-pid requires one --start",
                file=sys.stderr,
            )
            return 3
        try:
            inventory = handoff_inventory(
                RealProcessTable().snapshot(),
                os.getpid(),
                adoptions=tuple(zip(args.adopt_pid, args.start)),
            )
        except Exception as exc:
            print(f"handoff-inventory failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 3
        print(json.dumps(inventory, sort_keys=True, indent=2))
        return 3 if inventory["handoff_refusals"] else 0
    if args.adopt_pid or args.start:
        print("--adopt-pid/--start require handoff-inventory", file=sys.stderr)
        return 3
    if _requires_interlock(args.custody_root):
        if args.custody_root != PRODUCTION_CUSTODY:
            print("service interlock: noncanonical root", file=sys.stderr)
            return 3
        try:
            with quiet_interlock.service(PRODUCTION_CUSTODY) as permit:
                storage = Storage(PRODUCTION_CUSTODY, dry_run=args.dry_run)
                storage.permit = permit
                return _run_tick(storage)
        except quiet_interlock.Occupied as exc:
            if args.dry_run:
                print(f"decision=FENCED reason={exc}\nWOULD_SPAWN none")
            return 0
        except quiet_interlock.Hold as exc:
            print(f"service interlock: {exc}", file=sys.stderr)
            return 3
    return _run_tick(Storage(args.custody_root, dry_run=args.dry_run))


def _run_tick(storage: Storage) -> int:
    deps = real_dependencies(storage)
    if storage.dry_run:
        storage.mkdir(storage.root)
        storage.would_write.append(f"open_and_flock {storage.root / 'watchdog.lock'}")
        decision = tick(storage, deps, dry_run=True)
        _require_service(storage)
        print(f"decision={decision.state} reason={decision.reason}")
        for action in storage.would_write:
            print(f"WOULD_WRITE {action}")
        if decision.launch:
            print(f"WOULD_WRITE mkdir {storage.root / 'attempts' / '<activation-id>'}")
            print("WOULD_WRITE prompt, stream, stderr, and exclusive magistrate.lock under that attempt")
            print("WOULD_SPAWN resident supervisor; child spawn suppressed")
        elif decision.adopt:
            print("WOULD_ADOPT owned session; supervisor adoption suppressed")
        else:
            print("WOULD_SPAWN none")
        return 0
    if storage.permit is not None:
        # The production permit already holds watchdog.lock. The supervisor
        # inherits it through fork. Never open a second file description here.
        tick(storage, deps)
        _require_service(storage)
        return 0
    with service_lock(storage) as descriptor:
        if descriptor is None:
            return 0
        tick(storage, deps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
