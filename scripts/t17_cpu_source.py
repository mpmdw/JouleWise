"""Pure replay of one T17 S0 Darwin CPU boundary observation.

Import only. Replays authenticated KERN_PROC_ALL tables, direct /bin/ps
KERN_PROC_PID child evidence, wait status and stdout into one scripts.t17_cpu
snapshot dict, returning None silently on any defect. No host, clock or I/O
access. See docs/design/physical-followups-t17-cpu-source.md.
"""

from __future__ import annotations

import hashlib
import json
import re

from scripts import t17_cpu as cpu
from scripts import t17_pidreader as pidreader


__all__ = ("snapshot",)

SCHEMA = "joulewise.t17.s0.a1.cpu_source.v1"
_ARGV = ["/bin/ps", "-Ao", "pid=,ppid=,uid=,time=,pcpu="]
_ENV = {"LC_ALL": "C", "PATH": "/usr/bin:/bin"}
_MAX_STDOUT_BYTES = 10_000_000
_BYTE_FIELDS = ("before", "after", "child", "stdout", "stderr")
_STAMP_FIELDS = ("started", "spawn_before", "spawn_after", "identified", "reaped", "finished")
_RECORD_KEYS = frozenset((
    "boot_before", "boot_after", *_STAMP_FIELDS, *_BYTE_FIELDS,
    "argv", "env", "pid", "waited",
))
_ROW_RE = re.compile(
    rb"(0|[1-9][0-9]{0,9}) +"
    rb"(0|[1-9][0-9]{0,9}) +"
    rb"(-2|0|[1-9][0-9]{0,9}) +"
    rb"([0-9]{1,9}):([0-5][0-9])\.([0-9]{2}) +"
    rb"([0-9]{1,62}\.[0-9])\Z"
)


def _exact_bytes(value, *, min_len: int = 0, max_len: int) -> bytes:
    cpu._require(type(value) is bytes and min_len <= len(value) <= max_len)
    return value


def _parse_stdout(stdout: bytes, kernel_rows: dict[int, pidreader._Row]) -> list[dict]:
    cpu._require(stdout.endswith(b"\n"))
    max_lines = len(kernel_rows)
    seen: set[int] = set()
    processes: list[dict] = []
    pos = 0
    end = len(stdout)
    while pos < end:
        cpu._require(len(seen) < max_lines)
        nl = stdout.find(b"\n", pos)
        cpu._require(nl > pos)
        line = stdout[pos:nl].strip(b" ")
        pos = nl + 1
        match = _ROW_RE.fullmatch(line)
        cpu._require(match is not None)
        pid_b, ppid_b, uid_b, min_b, sec_b, cs_b, pcpu_b = match.groups()
        cpu._require(len(pcpu_b) <= 64)
        pid = int(pid_b)
        ppid = int(ppid_b)
        cpu._require(pid <= cpu.INT32_MAX and ppid <= cpu.INT32_MAX)
        if uid_b == b"-2":
            uid = cpu.NOBODY_UID
        else:
            uid = int(uid_b)
            cpu._require(uid <= cpu.UID_MAX)
        cpu._require(pid not in seen)
        seen.add(pid)

        krow = kernel_rows.get(pid)
        cpu._require(krow is not None and ppid == krow.ppid and uid == krow.euid)
        if pid == 0:
            cpu._require(ppid == 0 and uid == 0)

        cpu_ns = (int(min_b) * 60 + int(sec_b)) * cpu.NS + int(cs_b) * cpu.QUANTUM_NS
        cpu._require(0 <= cpu_ns <= cpu.INT64_MAX)
        processes.append(dict(
            pid=pid,
            birth_us=krow.birth_us,
            ppid=krow.ppid,
            uid=krow.euid,
            pcpu=pcpu_b.decode("ascii"),
            cpu_ns=cpu_ns,
        ))

    expected_positive = {pid for pid in kernel_rows if pid > 0}
    cpu._require(seen - {0} == expected_positive)
    return processes


def snapshot(ctx, record) -> dict | None:
    """Replay one authenticated boundary observation into a scripts.t17_cpu snapshot."""
    try:
        _scope, boot, scope_uid, begin, done, off, pre_tick, _allowed, (owner_pid, owner_birth) = (
            cpu._validate_ctx(ctx)
        )
        cpu._mapping(record, _RECORD_KEYS)
        cpu._require(type(record["boot_before"]) is str and record["boot_before"] == boot)
        cpu._require(type(record["boot_after"]) is str and record["boot_after"] == boot)

        stamps = tuple(cpu._triple(record[name]) for name in _STAMP_FIELDS)
        started, spawn_before, spawn_after, _identified, _reaped, finished = stamps
        for prev, curr in zip(stamps, stamps[1:]):
            cpu._require(prev[0] <= curr[0] and prev[1] <= curr[1] and prev[2] <= curr[2])
        offsets = tuple(s[2] - s[1] for s in stamps)
        cpu._require(max(offsets) - min(offsets) <= cpu.SLEEP_CAP_NS)

        cpu._require(done[0] <= started[0] and done[1] <= started[1])
        cpu._require(off[0] + cpu.OFF_SETTLE_NS <= started[0]
                     and off[1] + cpu.OFF_SETTLE_NS <= started[1])
        cpu._require(pre_tick < started[1])
        cpu._require(finished[0] - begin[0] <= cpu.PREFLIGHT_MAX_NS
                     and finished[1] - begin[1] <= cpu.PREFLIGHT_MAX_NS)

        argv = cpu._seq(record["argv"], len(_ARGV))
        cpu._require(all(type(x) is str for x in argv) and argv == _ARGV)
        env = record["env"]
        cpu._require(type(env) is dict
                     and all(type(k) is str and type(v) is str for k, v in env.items())
                     and env == _ENV)

        child_pid = cpu._int(record["pid"], 2, cpu.INT32_MAX)
        waited = cpu._seq(record["waited"], 2)
        cpu._require(type(waited[0]) is int and waited[0] == child_pid
                     and type(waited[1]) is int and waited[1] == 0)

        before_raw = _exact_bytes(record["before"], min_len=pidreader.KINFO_PROC_SIZE,
                                  max_len=pidreader._MAX_TABLE_BYTES - 1)
        after_raw = _exact_bytes(record["after"], min_len=pidreader.KINFO_PROC_SIZE,
                                 max_len=pidreader._MAX_TABLE_BYTES - 1)
        child_raw = _exact_bytes(record["child"], min_len=pidreader.KINFO_PROC_SIZE,
                                 max_len=pidreader.KINFO_PROC_SIZE)
        stdout = _exact_bytes(record["stdout"], min_len=1, max_len=_MAX_STDOUT_BYTES - 1)
        stderr = _exact_bytes(record["stderr"], min_len=0, max_len=0)

        _, before_by_pid = pidreader._parse_table(before_raw)
        _, after_by_pid = pidreader._parse_table(after_raw)
        cpu._require(before_by_pid == after_by_pid)
        spawn_before_us = spawn_before[0] // 1000
        for row in before_by_pid.values():
            cpu._require(row.birth_us <= spawn_before_us)

        owner_row = before_by_pid.get(owner_pid)
        cpu._require(owner_row is not None and owner_row.birth_us == owner_birth
                     and owner_row.euid == scope_uid and owner_row.ruid == scope_uid
                     and owner_row.svuid == scope_uid)
        cpu._require(child_pid not in before_by_pid)

        child_row = pidreader._decode_row(child_raw, 0)
        cpu._require(child_row.exec_flag is True and child_row.pid == child_pid
                     and child_row.ppid == owner_pid and child_row.ruid == scope_uid
                     and child_row.euid == 0 and child_row.svuid == 0)
        cpu._require(spawn_before_us <= child_row.birth_us <= spawn_after[0] // 1000)

        kernel_rows = dict(before_by_pid)
        kernel_rows[child_pid] = child_row
        processes = _parse_stdout(stdout, kernel_rows)

        encoded = dict(record)
        for key, blob in (("before", before_raw), ("after", after_raw),
                          ("child", child_raw), ("stdout", stdout), ("stderr", stderr)):
            encoded[key] = hashlib.sha256(blob).hexdigest()
        wire = json.dumps([SCHEMA, ctx, encoded], sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False).encode("ascii")
        source_sha256 = hashlib.sha256(wire).hexdigest()

        return dict(
            boot=boot,
            started=list(started),
            finished=list(finished),
            processes=processes,
            source_sha256=source_sha256,
            diagnostics=None,
        )
    except (Exception, SystemExit):
        return None
