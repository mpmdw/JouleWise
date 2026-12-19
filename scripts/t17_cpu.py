"""Pure T17 S0 3x60 s CPU admission projection. No host, clock or I/O access.

Import only. The trusted local adapter authenticates inputs, retains private raw
evidence and enforces live controls. See docs/design/physical-followups-t17-cpu.md.
"""

from __future__ import annotations

from fractions import Fraction
import math
import re
from uuid import UUID

from scripts import t17_terminal as terminal


SCHEMA = "joulewise.t17.s0.a1.cpu_census.v1"
NS = 1_000_000_000
FIXED_WINDOW_NS = 60 * NS
QUANTUM_NS = 10_000_000  # 0.01 s Darwin ps TIME hundredths quantum
SLEEP_CAP_NS = 100_000_000  # RUN_STATE.md item 19 (0.1 s)
PREFLIGHT_MAX_NS = 3600 * NS
CENSUS_BEGIN_MAX_NS = (3600 - 180) * NS
OFF_SETTLE_NS = 600 * NS
INT32_MAX = (1 << 31) - 1
INT64_MAX = (1 << 63) - 1
UID_MAX = 2_147_483_647
NOBODY_UID = 0xFFFFFFFE  # Darwin uid_t(-2)
THIRTY = Fraction(30, 1)

_HEX64 = re.compile(r"[0-9a-f]{64}")
_DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_CTX_KEYS = frozenset(("scope", "preflight_begin", "preflight_done", "network_off_ns",
                       "storage_pre_tick_ns", "allowed_t0", "owner"))
_SCOPE_KEYS = frozenset(("attempt", "boot", "uid", "release_sha256", "reservation_sha256"))
_OWNER_KEYS = frozenset(("pid", "birth_us"))
_SNAP_KEYS = frozenset(("boot", "started", "finished", "processes", "source_sha256", "diagnostics"))
_PROC_KEYS = frozenset(("pid", "birth_us", "ppid", "uid", "pcpu", "cpu_ns"))
_DIAG_MAX_DEPTH = 16
_DIAG_MAX_NODES = 4096
_DIAG_MAX_STR_BYTES = 4096
_DIAG_MAX_KEY_BYTES = 256


def _require(ok: bool) -> None:
    if not ok:
        raise ValueError


def _mapping(obj, keys: frozenset[str]) -> dict:
    _require(type(obj) is dict and all(type(k) is str for k in obj) and obj.keys() == keys)
    return obj


def _seq(obj, length: int | None = None) -> list:
    _require(type(obj) is list and (length is None or len(obj) == length))
    return obj


def _int(value, low: int, high: int) -> int:
    _require(type(value) is int and low <= value <= high)
    return value


def _uid(value) -> int:
    _require(type(value) is int and (0 <= value <= UID_MAX or value == NOBODY_UID))
    return value


def _boot(value) -> str:
    _require(type(value) is str)
    parsed = UUID(value)
    _require(parsed.int != 0 and str(parsed) == value)
    return value


def _digest(value) -> str:
    _require(type(value) is str and _HEX64.fullmatch(value) is not None and int(value, 16) != 0)
    return value


def _pair(value) -> tuple[int, int]:
    wall, mono = _seq(value, 2)
    return _int(wall, 1, INT64_MAX), _int(mono, 1, INT64_MAX)


def _triple(value) -> tuple[int, int, int]:
    wall, mono, raw = _seq(value, 3)
    return _int(wall, 1, INT64_MAX), _int(mono, 1, INT64_MAX), _int(raw, 1, INT64_MAX)


def _pcpu(value) -> Fraction:
    _require(type(value) is str and value.isascii() and len(value) <= 64
             and _DECIMAL.fullmatch(value) is not None)
    return Fraction(value)


def _ceil_float(value: Fraction) -> float:
    f = float(value)
    _require(math.isfinite(f))
    if Fraction(f) < value:
        f = math.nextafter(f, math.inf)
        _require(math.isfinite(f))
    return f


def _valid_diagnostics(value) -> None:
    """Validate bounded ordinary JSON-like diagnostics without coercion or recursion."""
    if value is None:
        return
    _require(type(value) is dict)
    budget = _DIAG_MAX_NODES - 1
    active: set[int] = set()
    # Stack items: (node, depth, entering)
    stack: list[tuple[object, int, bool]] = [(value, 0, True)]
    while stack:
        node, depth, entering = stack.pop()
        if not entering:
            active.remove(id(node))
            continue
        _require(depth <= _DIAG_MAX_DEPTH)
        t = type(node)
        if t is dict or t is list:
            # Reserve the entire fanout before allocating any stack entries.
            budget -= len(node)
            _require(budget >= 0)
        if t is dict:
            nid = id(node)
            _require(nid not in active)
            active.add(nid)
            stack.append((node, depth, False))
            for k, v in node.items():
                _require(type(k) is str and len(k) <= _DIAG_MAX_KEY_BYTES)
                kb = k.encode("utf-8")
                _require(len(kb) <= _DIAG_MAX_KEY_BYTES)
                stack.append((v, depth + 1, True))
        elif t is list:
            nid = id(node)
            _require(nid not in active)
            active.add(nid)
            stack.append((node, depth, False))
            for item in node:
                stack.append((item, depth + 1, True))
        elif t is str:
            _require(len(node) <= _DIAG_MAX_STR_BYTES and len(node.encode("utf-8")) <= _DIAG_MAX_STR_BYTES)
        elif t is float:
            _require(math.isfinite(node))
        elif t is int:
            _require(-(1 << 63) <= node < (1 << 64))
        else:
            _require(node is None or t is bool)


def _validate_ctx(ctx) -> tuple:
    _mapping(ctx, _CTX_KEYS)
    scope = _mapping(ctx["scope"], _SCOPE_KEYS)
    _require(type(scope["attempt"]) is str and scope["attempt"] == terminal.ATTEMPT)
    boot = _boot(scope["boot"])
    uid = _int(scope["uid"], 1, UID_MAX)
    _digest(scope["release_sha256"])
    _digest(scope["reservation_sha256"])
    begin = _pair(ctx["preflight_begin"])
    done = _pair(ctx["preflight_done"])
    _require(begin[0] <= done[0] and begin[1] <= done[1])
    off = _pair(ctx["network_off_ns"])
    pre_tick = _int(ctx["storage_pre_tick_ns"], 1, INT64_MAX)
    lo, hi = _seq(ctx["allowed_t0"], 2)
    lo = _int(lo, 1, INT64_MAX // NS)
    hi = _int(hi, lo, INT64_MAX // NS)
    owner = _mapping(ctx["owner"], _OWNER_KEYS)
    owner_pid = _int(owner["pid"], 2, INT32_MAX)
    owner_birth = _int(owner["birth_us"], 1, INT64_MAX // 1000)
    _require(owner_birth * 1000 <= begin[0])
    return dict(scope), boot, uid, begin, done, off, pre_tick, (lo, hi), (owner_pid, owner_birth)


def _validate_snapshot(snap, boot: str, scope_uid: int, owner: tuple[int, int]) -> tuple:
    _mapping(snap, _SNAP_KEYS)
    _require(type(snap["boot"]) is str and snap["boot"] == boot)
    started = _triple(snap["started"])
    finished = _triple(snap["finished"])
    for k in (0, 1, 2):
        _require(started[k] <= finished[k])
    source = _digest(snap["source_sha256"])
    _valid_diagnostics(snap["diagnostics"])

    rows = _seq(snap["processes"])
    _require(bool(rows))
    by_pid: dict[int, tuple[int, int, int, Fraction, int]] = {}
    children: dict[int, list[int]] = {}
    userspace = 0
    for item in rows:
        _mapping(item, _PROC_KEYS)
        pid = _int(item["pid"], 0, INT32_MAX)
        _require(pid not in by_pid)
        ppid = _int(item["ppid"], 0, INT32_MAX)
        uid = _uid(item["uid"])
        birth = _int(item["birth_us"], 0 if pid == 0 else 1, INT64_MAX // 1000)
        _require(birth * 1000 <= finished[0])
        pcpu = _pcpu(item["pcpu"])
        cpu_ns = _int(item["cpu_ns"], 0, INT64_MAX)
        if pid == 0:
            _require(ppid == 0 and uid == 0)
        else:
            userspace += 1
            _require((pid == 1) == (ppid == 0))
            if pid == 1:
                _require(uid == 0)
            else:
                children.setdefault(ppid, []).append(pid)
        by_pid[pid] = (birth, ppid, uid, pcpu, cpu_ns)

    _require(1 in by_pid)
    # Iterative tree traversal from PID 1 checks full acyclic coverage and parent birth order.
    pending = [1]
    visited = 0
    while pending:
        parent = pending.pop()
        visited += 1
        parent_birth = by_pid[parent][0]
        for child in children.get(parent, ()):
            _require(parent_birth <= by_pid[child][0])
            pending.append(child)
    _require(visited == userspace)

    owner_pid, owner_birth = owner
    _require(owner_pid in by_pid and by_pid[owner_pid][0] == owner_birth and by_pid[owner_pid][2] == scope_uid)
    return started, finished, source, by_pid


def project(ctx, snapshots) -> dict | None:
    """Validate and project contiguous 3x60 s CPU snapshots for T17 S0 launch."""
    try:
        scope, boot, scope_uid, begin, done, off, pre_tick, allowed_t0, owner = _validate_ctx(ctx)
        snaps = _seq(snapshots)
        _require(len(snaps) >= 4)

        seen_sources: set[str] = set()
        departed: set[tuple[int, int]] = set()
        last_birth: dict[int, int] = {}
        prev_started = prev_finished = None
        prev_by_pid: dict[int, tuple[int, int, int, Fraction, int]] | None = None
        prev_offenders: set[tuple[int, int]] = set()
        first_off = min_off = max_off = None
        init_birth: int | None = None
        has_pid0: bool | None = None
        pid0_birth: int | None = None
        intervals: list[dict] = []

        for idx, snap in enumerate(snaps):
            started, finished, source, by_pid = _validate_snapshot(snap, boot, scope_uid, owner)
            _require(source not in seen_sources)
            seen_sources.add(source)

            for stamp in (started, finished):
                offset = stamp[2] - stamp[1]
                if first_off is None:
                    first_off = min_off = max_off = offset
                else:
                    if offset < min_off:
                        min_off = offset
                    if offset > max_off:
                        max_off = offset
                    _require(abs(offset - first_off) <= SLEEP_CAP_NS)
                    _require(max_off - min_off <= SLEEP_CAP_NS)

            if idx == 0:
                _require(done[0] <= started[0] and done[1] <= started[1])
                _require(off[0] + OFF_SETTLE_NS <= started[0] and off[1] + OFF_SETTLE_NS <= started[1])
                _require(pre_tick < started[1])
                init_birth = by_pid[1][0]
                has_pid0 = 0 in by_pid
                pid0_birth = by_pid[0][0] if has_pid0 else None
                for pid, row in by_pid.items():
                    last_birth[pid] = row[0]
                    if row[3] >= THIRTY or _ceil_float(row[3]) >= 30.0:
                        prev_offenders.add((pid, row[0]))
            else:
                for k in (0, 1, 2):
                    _require(started[k] > prev_finished[k])
                _require(started[0] - prev_finished[0] >= FIXED_WINDOW_NS)
                _require(started[1] - prev_finished[1] >= FIXED_WINDOW_NS)
                _require(by_pid[1][0] == init_birth)
                _require((0 in by_pid) == has_pid0)
                if has_pid0:
                    _require(by_pid[0][0] == pid0_birth)
                _require(finished[0] - begin[0] <= PREFLIGHT_MAX_NS
                         and finished[1] - begin[1] <= PREFLIGHT_MAX_NS)

                # Track departures from previous snapshot (including same-PID reuse).
                curr_ids = {(pid, row[0]) for pid, row in by_pid.items()}
                for pid, prow in prev_by_pid.items():
                    if (pid, prow[0]) not in curr_ids:
                        departed.add((pid, prow[0]))

                endpoint_max = Fraction(0, 1)
                delta_max = Fraction(0, 1)
                offenders_now: set[tuple[int, int]] = set()
                for pid, (birth, _ppid, uid, pcpu, cpu_ns) in by_pid.items():
                    ident = (pid, birth)
                    _require(ident not in departed)
                    prow = prev_by_pid.get(pid)
                    if prow is not None and prow[0] == birth:
                        _require(uid == prow[2] and cpu_ns >= prow[4])
                        delta_ns = cpu_ns - prow[4]
                    else:
                        _require(pid != 0)
                        if pid in last_birth:
                            _require(birth > last_birth[pid])
                        _require(birth * 1000 + 1000 > prev_started[0])
                        delta_ns = cpu_ns
                    last_birth[pid] = birth

                    if pcpu > endpoint_max:
                        endpoint_max = pcpu
                    rate = Fraction(100 * (delta_ns + QUANTUM_NS), FIXED_WINDOW_NS)
                    if rate > delta_max:
                        delta_max = rate
                    if pcpu >= THIRTY or _ceil_float(pcpu) >= 30.0 or rate >= THIRTY or _ceil_float(rate) >= 30.0:
                        offenders_now.add(ident)

                observed = endpoint_max if endpoint_max >= delta_max else delta_max
                top = _ceil_float(observed)
                carried_over = any(ident not in curr_ids for ident in prev_offenders)
                qualifies = (not carried_over) and observed < THIRTY and 0.0 <= top < 30.0
                intervals.append(dict(start=[prev_finished[0], prev_finished[1]],
                                      end=[finished[0], finished[1]],
                                      top_foreign_pct=top, qualifies=qualifies))
                prev_offenders = offenders_now

            prev_started, prev_finished, prev_by_pid = started, finished, by_pid

        m = len(intervals)
        trailing = intervals[-3:]
        _require(all(item["qualifies"] is True for item in trailing))
        t0 = prev_finished[0] // NS
        _require(begin[0] // NS < t0)
        _require(allowed_t0[0] <= t0 <= allowed_t0[1])
        _require(terminal.FIRST <= t0 < terminal.EXPIRES and terminal._legal_plan(t0))
        census_begin_ns = trailing[0]["start"][1]
        _require(census_begin_ns - begin[1] <= CENSUS_BEGIN_MAX_NS)
        census = [dict(start=item["start"].copy(), end=item["end"].copy(),
                       top_foreign_pct=item["top_foreign_pct"]) for item in trailing]
        return dict(schema=SCHEMA, scope=scope, t0=t0, census_begin_ns=census_begin_ns,
                    census=census, qualifying_indices=[m - 3, m - 2, m - 1], intervals=intervals)
    except (Exception, SystemExit):
        return None
