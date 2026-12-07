#!/usr/bin/env python3
"""Detached seat launcher and independent local Air poll. Uses only the standard library."""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
import ctypes
from dataclasses import dataclass
from enum import Enum, auto
import errno
import fcntl
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import select
import sqlite3
import stat
import subprocess
import sys
import time
from uuid import uuid4

STATE_DIR = Path.home() / "Library/Application Support/JouleWise/pipeline-watch"
DATABASE = "seat-events.sqlite3"
STARTUP_S = 3
EXIT_CODE = re.compile(rb"^rc=([0-9]{1,3})(?: |\r?\n)")


class ExitState(Enum):
    UNKNOWN = auto()
    ABSENT = auto()
    COMPLETE = auto()


@dataclass(frozen=True)
class ExitObservation:
    state: ExitState
    code: int | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS launches (
    seat TEXT, generation TEXT, pid INTEGER, started TEXT, volume TEXT,
    misses INTEGER NOT NULL DEFAULT 0, exit_code INTEGER,
    PRIMARY KEY (seat, generation)
);
CREATE TABLE IF NOT EXISTS exit_cursors (
    seat TEXT, generation TEXT, log_path TEXT, marker_offset INTEGER, end_offset INTEGER,
    PRIMARY KEY (seat, generation)
);
CREATE TABLE IF NOT EXISTS seat_completions (
    seat TEXT, generation TEXT, ts REAL,
    PRIMARY KEY (seat, generation)
);
CREATE TABLE IF NOT EXISTS events (
    kind TEXT, subject TEXT, generation TEXT, ts REAL,
    PRIMARY KEY (kind, subject, generation)
);
CREATE TABLE IF NOT EXISTS seen_items (item TEXT PRIMARY KEY);
"""


@contextmanager
def transaction(state_dir):
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(state_dir / DATABASE, timeout=5)) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db


def event(db, kind, subject, generation, now):
    db.execute("INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?)", (kind, subject, generation, now))


def record_items(state_dir, items, now):
    """Baseline the first fresh snapshot, then log previously unseen non-lead item numbers."""
    with transaction(state_dir) as db:
        seen = {label for (label,) in db.execute("SELECT item FROM seen_items")}
        had_baseline = bool(seen)
        for item in items:
            if item.label in seen:
                continue
            db.execute("INSERT INTO seen_items VALUES (?)", (item.label,))
            seen.add(item.label)
            if had_baseline and item.author != "lead":
                event(db, "RUN_STATE_ITEM", item.label, "", now)
        # An empty snapshot establishes no baseline.


class ProcBSDInfo(ctypes.Structure):
    # Darwin's struct proc_bsdinfo from <sys/proc_info.h>.
    _fields_ = [("id_fields", ctypes.c_uint32 * 12), ("pbi_comm", ctypes.c_char * 16),
                ("pbi_name", ctypes.c_char * 32), ("tty_fields", ctypes.c_uint32 * 6),
                ("pbi_start_tvsec", ctypes.c_uint64), ("pbi_start_tvusec", ctypes.c_uint64)]


@lru_cache(maxsize=1)
def darwin_pidinfo():
    info = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True).proc_pidinfo
    info.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int)
    info.restype = ctypes.c_int
    return info


def process_start(pid):
    """Return the start identity, an empty string for absence, or None for uncertainty."""
    try:
        if sys.platform == "darwin":
            data = ProcBSDInfo()
            info = darwin_pidinfo()
            ctypes.set_errno(0)
            size = ctypes.sizeof(data)
            result = info(pid, 3, 0, ctypes.byref(data), size)  # PROC_PIDTBSDINFO
            if result == size:
                return f"{data.pbi_start_tvsec}.{data.pbi_start_tvusec:06d}"
            return "" if ctypes.get_errno() == errno.ESRCH else None
        if sys.platform == "linux":
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            return fields[19]  # Field 22, process start ticks. The suffix starts at field 3.
    except FileNotFoundError:
        return ""
    except (OSError, IndexError, ValueError):
        return None
    return None


def volume_mounted(path):
    """Look at mount identity, independent of the checkout and ledger paths."""
    try:
        root = path.stat()
        parent = path.parent.stat()
    except FileNotFoundError:
        return False
    except OSError:
        return None
    return root.st_dev != parent.st_dev or root.st_ino == parent.st_ino


def poll(state_dir, now, mounted=volume_mounted, start=process_start):
    """Persist transitions and their event rows together, with no process side effects."""
    with transaction(state_dir) as db:
        # Earlier builds could store a numeric EXIT without superseding a DEAD.
        rows = db.execute(
            "SELECT l.seat, l.generation, l.pid, l.started, l.volume, l.misses, "
            "c.log_path, c.marker_offset, c.end_offset, l.exit_code "
            "FROM launches l LEFT JOIN exit_cursors c USING (seat, generation) "
            "LEFT JOIN seat_completions done USING (seat, generation) "
            "WHERE done.generation IS NULL AND (l.exit_code IS NULL OR EXISTS ("
            "SELECT 1 FROM events e WHERE e.kind = 'DEAD' AND e.subject = l.seat "
            "AND e.generation = l.generation))"
        ).fetchall()
        mounts = {volume: mounted(Path(volume)) for volume in {row[4] for row in rows}}
        for seat, generation, pid, started, volume, misses, log_path, offset, end_offset, old_exit in rows:
            mounted_now = mounts[volume]
            next_misses = 0
            if mounted_now is False and old_exit is None:
                event(db, "PAUSED", seat, generation, now)
            elif mounted_now is True and log_path is not None:
                exit_status = observed_exit(Path(log_path), generation, offset, end_offset)
                if exit_status.state is ExitState.COMPLETE:
                    mark_exit(db, seat, generation, exit_status.code, now)
                    continue
                if exit_status.state is ExitState.ABSENT and old_exit is None:
                    observed = start(pid)
                    if observed is not None and observed != started:
                        next_misses = min(misses + 1, 2)
                        if next_misses == 2:
                            event(db, "DEAD", seat, generation, now)
            if next_misses != misses:
                db.execute("UPDATE launches SET misses = ? WHERE seat = ? AND generation = ?",
                           (next_misses, seat, generation))


def start_record(state_dir, seat, generation, pid, started, volume, log_path=None, marker_offset=None):
    with transaction(state_dir) as db:
        db.execute("INSERT INTO launches (seat, generation, pid, started, volume) VALUES (?, ?, ?, ?, ?)",
                   (seat, generation, pid, started, str(volume)))
        if log_path is not None:
            # Close the previous generation's scan range before this child can append.
            db.execute("UPDATE exit_cursors SET end_offset = ? WHERE log_path = ? AND end_offset IS NULL",
                       (marker_offset, str(log_path)))
            db.execute("INSERT INTO exit_cursors VALUES (?, ?, ?, ?, NULL)",
                       (seat, generation, str(log_path), marker_offset))


def mark_exit(db, seat, generation, rc, now):
    db.execute("UPDATE launches SET exit_code = ?, misses = 0 WHERE seat = ? AND generation = ?",
               (rc, seat, generation))
    db.execute("INSERT OR IGNORE INTO seat_completions VALUES (?, ?, ?)", (seat, generation, now))
    dead = db.execute("SELECT 1 FROM events WHERE kind = 'DEAD' AND subject = ? AND generation = ?",
                      (seat, generation)).fetchone()
    event(db, "RECOVERED" if dead else "CLOSED", seat, generation, now)


def fail_launch(state_dir, seat, generation, message, rc=2):
    with transaction(state_dir) as db:
        event(db, "LAUNCH_FAILED", seat, generation, time.time())
        db.execute("UPDATE launches SET exit_code = ?, misses = 0 WHERE seat = ? AND generation = ?",
                   (rc, seat, generation))
    print(message, file=sys.stderr, flush=True)
    return rc


def generation_marker(generation):
    return f"WATCH_GENERATION {generation}\n".encode("ascii")


def mark_launch(path, generation):
    """Anchor the generation to its status log across remounts and supervisor loss."""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "ab", buffering=0) as log:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("seat.log is not a regular file")
        marker = b"\n" + generation_marker(generation)
        offset = log.seek(0, os.SEEK_END)
        if log.write(marker) != len(marker):
            raise OSError("incomplete seat generation marker")
        os.fsync(fd)
    return offset + 1


def observed_exit(path, generation, offset, end_offset=None):
    """Inspect structural prefixes and keep non-status text out of the parser."""
    marker = generation_marker(generation)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb", buffering=0) as log:
            info = os.fstat(log.fileno())
            if not stat.S_ISREG(info.st_mode):
                return ExitObservation(ExitState.UNKNOWN)
            log.seek(offset)
            if log.read(len(marker)) != marker:
                return ExitObservation(ExitState.UNKNOWN)
            if end_offset is not None and info.st_size < end_offset:
                return ExitObservation(ExitState.UNKNOWN)
            end = info.st_size if end_offset is None else end_offset
            return scan_exit_lines(log, end)
    except OSError:
        return ExitObservation(ExitState.UNKNOWN)


def scan_exit_lines(log, end):
    """Only materialize an EXIT prefix and optional numeric code, skipping other bytes."""
    remaining = end - log.tell()
    if remaining < 0:
        return ExitObservation(ExitState.UNKNOWN)
    while remaining:
        first = log.read(1)
        remaining -= 1
        if first == b"\n":
            continue
        if not first:
            return ExitObservation(ExitState.UNKNOWN)
        prefix = log.readline(min(4, remaining)) if first == b"E" else b""
        remaining -= len(prefix)
        if prefix == b"XIT\n":
            return ExitObservation(ExitState.COMPLETE)
        if prefix.endswith(b"\n"):
            continue
        if prefix == b"XIT\r" and remaining:
            remaining -= 1
            if log.read(1) == b"\n":
                return ExitObservation(ExitState.COMPLETE)
        ending = b""
        code = None
        if prefix == b"XIT ":
            ending = log.readline(min(7, remaining))
            remaining -= len(ending)
            match = EXIT_CODE.match(ending)
            if match:
                code = int(match[1])
        # A non-status line or an EXIT reason can contain free text. Consume
        # its delimiter without collecting or interpreting the payload.
        if not ending.endswith(b"\n"):
            while remaining:
                char = log.read(1)
                remaining -= 1
                if char == b"\n":
                    break
                if not char:
                    return ExitObservation(ExitState.UNKNOWN)
            else:
                return ExitObservation(ExitState.UNKNOWN)
        if prefix == b"XIT ":
            return ExitObservation(ExitState.COMPLETE, code)
    return ExitObservation(ExitState.ABSENT)


def supervise(args):
    # Legacy seats append to one seat.log. Serializing launches in that directory
    # lets the cursor associate appended EXIT lines with exactly one generation.
    directory_key = hashlib.sha256(os.fsencode(args.seat_dir)).hexdigest()
    with (args.state_dir / f"seat-{directory_key}.lock").open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return fail_launch(args.state_dir, args.seat_dir.name, args.generation,
                               "LAUNCH REFUSED: this seat directory already has an active launcher.")
        return supervise_child(args, lock.fileno())


def supervise_child(args, lock_fd):
    seat, generation = args.seat_dir.name, args.generation
    status_log = args.seat_dir / "seat.log"
    try:
        args.seat_dir.mkdir(parents=True, exist_ok=True)
        marker_offset = mark_launch(status_log, generation)
        # The child keeps its PID across exec. Nothing in the target runs until
        # its identity and generation have been committed to the internal disk.
        target = [str(args.launcher), str(args.seat_dir), *args.rest]
        command = [sys.executable, "-B", str(Path(__file__).resolve()), "_exec", *target]
        with (args.seat_dir / "launch.out").open("wb") as log:
            child = subprocess.Popen(command, cwd=args.cwd, stdin=subprocess.PIPE,
                                     stdout=log, stderr=subprocess.STDOUT, pass_fds=(lock_fd,))
    except OSError:
        return fail_launch(args.state_dir, seat, generation, "LAUNCH REFUSED: could not start the launcher.")
    try:
        with child.stdin:
            started = process_start(child.pid)
            if not started:
                return fail_launch(args.state_dir, seat, generation, "LAUNCH FAILED: process identity unavailable.", rc=3)
            start_record(args.state_dir, seat, generation, child.pid, started, args.volume,
                         status_log, marker_offset)
            child.stdin.write(b"1")
    except BrokenPipeError:
        return fail_launch(args.state_dir, seat, generation, "LAUNCH DIED before exec.", rc=3)
    started_up = False
    try:
        child.wait(timeout=STARTUP_S)
    except subprocess.TimeoutExpired:
        started_up = True
        try:
            print(f"LAUNCHED seat={seat} generation={generation} pid={child.pid}", flush=True)
        except BrokenPipeError:
            pass  # The explicit caller may have left. The seat still owns the directory lock.
        child.wait()
    if not started_up:
        print("LAUNCH DIED within 3 s.", file=sys.stderr, flush=True)
        return 3
    return 0


def launch(args):
    generation = uuid4().hex
    seat = args.seat_dir.name
    if not args.launcher.is_file() or not os.access(args.launcher, os.X_OK):
        return fail_launch(args.state_dir, seat, generation,
                           f"LAUNCH REFUSED: launcher is not an executable file: {args.launcher}")
    state_dir = args.state_dir.resolve()
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    command = [sys.executable, "-B", str(Path(__file__).resolve()), "--state-dir", str(state_dir),
               "_supervise", generation, str(args.volume.resolve()), str(Path.cwd()), str(args.launcher.resolve()),
               str(args.seat_dir.resolve()), *args.rest]
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, cwd=state_dir, start_new_session=True, text=True)
    with child.stdout:
        ready, _, _ = select.select([child.stdout], [], [], STARTUP_S + 12)
        if ready:
            line = child.stdout.readline()
            if line:
                print(line.rstrip(), flush=True)
                if line.startswith("LAUNCHED "):
                    return 0
            return child.wait()
    print(f"LAUNCH STATUS UNKNOWN: seat={seat} generation={generation}", file=sys.stderr)
    return 3


def print_events(state_dir):
    path = state_dir / DATABASE
    if not path.exists():
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        rows = db.execute("SELECT * FROM events ORDER BY rowid").fetchall()
    for kind, subject, generation, ts in rows:
        row = {"event": kind, "subject": subject, "generation": generation, "ts": ts}
        if kind == "RECOVERED":
            row["supersedes"] = "DEAD"
        print(json.dumps(row))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "_exec":
        if sys.stdin.buffer.read(1) != b"1":
            return 3
        with open(os.devnull) as devnull:
            os.dup2(devnull.fileno(), 0)
        os.execv(argv[1], argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=STATE_DIR)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("poll")
    commands.add_parser("events")
    for name in ("launch", "_supervise"):
        command = commands.add_parser(name)
        if name == "launch":
            command.add_argument("--volume", type=Path, required=True)
        else:
            command.add_argument("generation")
            command.add_argument("volume", type=Path)
            command.add_argument("cwd", type=Path)
        command.add_argument("launcher", type=Path)
        command.add_argument("seat_dir", type=Path)
        command.add_argument("rest", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.mode == "poll":
        poll(args.state_dir, time.time())
    elif args.mode == "events":
        print_events(args.state_dir)
    elif args.mode == "launch":
        return launch(args)
    else:
        return supervise(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
