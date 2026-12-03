"""Dedicated process and publication boundary of lm-inst-01.

``stage1`` writes the energy-blind census for the lead to commit, and beside it, on the registered route, the
evidence record of its freeze-2 read and span sources. ``stage2`` re-derives both, proves every gate, binds the
public record, reads freeze 2 once more, then makes the one-use ``RESTRICTED`` reservation, confines its own
stdout and stderr there, scores, and publishes ``PUBLIC.json`` by one exclusive link. ``validate-public`` checks a candidate public record
against the committed sources and reserves nothing. ``host-id`` prints RL-184's literal for this machine.

``stamps`` is RL-234 section 6's stamps-only pass, as amended by RL-236. After the hash-only verifier, it derives
the stage-1 census and runs stage 2's own stamps phase on every qualified leg from the pinned bytes, before the
cold pass and stage 1. It writes one private record per manifest beside the reservation's place. It converts
no value member and reserves nothing. It exits 0 when every leg is readable and 2 when a leg returns to the
research lead. Both outcomes write the record and print a notice with its counts and bindings.

Exit 0 is success. Exit 2 is a refusal before any scoring input was read: nothing is consumed unless the
reservation directory already exists, and the notice says why (a refusal's text names records and paths, never a
value, because nothing was read). Exit 1 is a failure after the first read: the look's id is spent (RL-180 row 4)
and the notice carries a type name only.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import os
from pathlib import Path
import stat
import sys
import tempfile
import traceback
import warnings

from . import description as reader
from .custody_pins import PinRefusal
from .manifest_dispatch import PRE_READ_REFUSAL, exit_with_failure, finish_notice, save_public_stderr
from .transfer_release import POST_READ_FAILURE, _failure_type, _redirect, _sync_directory

STAGES = ("stage1", "stamps", "stage2", "validate-public")


def _arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0], allow_abbrev=False)
    commands = parser.add_subparsers(dest="stage", required=True)
    commands.add_parser("host-id", allow_abbrev=False)
    for stage in STAGES:
        command = commands.add_parser(stage, allow_abbrev=False)
        command.add_argument("--repo", required=True, type=Path)
        command.add_argument("--look-id", required=True, choices=reader.IDS)
        if stage == "validate-public":
            command.add_argument("--candidate", required=True, type=Path)
    return parser.parse_args(argv)


def _write(stream, payload):
    stream.write(payload)
    stream.flush()
    os.fsync(stream.fileno())


def _write_private(path, payload):
    with path.open("xb") as stream:
        os.fchmod(stream.fileno(), stat.S_IRUSR | stat.S_IWUSR)
        _write(stream, payload)


def _place(destination, payload):
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".stage1-", delete=False) as stream:
        pending = Path(stream.name)
        try:
            _write(stream, payload)
            os.link(pending, destination, follow_symlinks=False)
        finally:
            pending.unlink()


def _commit_stage1(snapshot, document):
    """The census appears under its registered name complete or not at all; an existing artifact refuses. On the
    registered route the evidence record (freeze 2's five values, each span's ID source) is placed first, so a
    census never stands without it."""
    destination = snapshot.book.root / snapshot.stage_name
    files = [(destination, reader.canonical(document))]
    if snapshot.native:
        files.insert(0, (snapshot.book.root / snapshot.evidence_name,
                         reader.canonical(snapshot.stage1_evidence(document))))
    reader.require(not any(os.path.lexists(path) for path, _ in files), "stage 1 already exists")
    reader.exact_directory(destination.parent.parent)
    with suppress(FileExistsError):
        destination.parent.mkdir()
    reader.exact_directory(destination.parent)
    for path, payload in files:
        _place(path, payload)
    _sync_directory(destination.parent)


def _stamps_pass(snapshot, qualified):
    """RL-234 section 6. The gates of the reservation are not this pass's: stamps may be projected with no wait
    on freeze 2 (RL-202 section 1.6). What it stands on is the hash-only verifier (the snapshot ran it), the
    census, and each file's line in the copy attestation and its Check-time pin."""
    if snapshot.native:
        snapshot.require_registered_bindings()
    destination = snapshot.restricted.with_name(reader.STAMPS_PASS_NAME.format(manifest_sha256=snapshot.row["sha256"]))
    reader.require(not os.path.lexists(destination), "a stamps-only pass record already exists")
    record = reader.stamps_pass(snapshot, reader.scoring_sources(snapshot, qualified), qualified)
    payload = reader.canonical(record)
    _write_private(destination, payload)
    _sync_directory(destination.parent)
    notice = {name: record[name] for name in (
        "look_id", "manifest_sha256", "input_record_sha256", "positions_sha256", "counts")}
    notice["record_sha256"] = reader.digest(payload)
    status = finish_notice(0, stdout=reader.canonical(notice).decode("utf-8"))
    counts = record["counts"]
    reader.require(counts["readable"] == counts["legs"], f"stamps-only pass: {counts['legs'] - counts['readable']} "
                   f"of {counts['legs']} legs return before the reservation (RL-234 section 6.4)")
    if status:
        raise OSError("the stamps-only notice could not be written")


def _candidate(snapshot, path):
    """A candidate public record from outside the scoring copy and the custody root, by directory identity."""
    path = reader.public_path(path.absolute())
    above = reader.exact_directory(path.parent)
    roots = [reader.exact_directory(directory)[-1] for directory in
             (snapshot.copy_root, snapshot.restricted.parent.parent)]
    reader.require(not any(root in above for root in roots), "candidate path lies in the scoring or custody root")
    return reader.decode(reader.read_exact(path))


def _final_public(snapshot, expected, prebound, tables):
    """RL-194b: the look continues and publishes, and the public file prints the count of legs with
    ``interval_ledger_mismatch``. A manifest that pins its inputs always carries the count. One that does not
    keeps the five-field record unless a leg did mismatch: then the count is published too, since the
    alternative is to spend the look with nothing in custody."""
    mismatched = reader.interval_ledger_mismatches(tables)
    if snapshot.input_files is None and mismatched == 0:
        return prebound
    final = dict(expected, **{reader.INTERVAL_LEDGER_COUNT: mismatched})
    return snapshot.validate_public(final, final)


def _publish(snapshot, pending):
    """One complete public record appears, exclusively, in the directory admitted before the reservation."""
    reader.require(reader.exact_directory(snapshot.public.parent)[-1] == snapshot.public_directory,
                   "public directory changed after admission")
    os.link(pending, snapshot.public, follow_symlinks=False)        # refuses an existing record; never replaces
    pending.unlink()
    _sync_directory(snapshot.public.parent)
    _sync_directory(snapshot.restricted)


def _notice(error, read_started, confined):
    if confined:
        with suppress(BaseException):
            traceback.print_exception(error)        # into RESTRICTED/stderr, never to the caller
    if read_started:
        return f"stage2_error\n{_failure_type(error)}\n"
    # RL-200a section 2 wants a refusal that names the span and the failed row. Before the first read a
    # refusal's own text is energy-blind; any other exception keeps the fixed line.
    reason = f": {error}" if isinstance(error, (reader.Refusal, PinRefusal)) else ""
    return f"REFUSE description look before read{reason}\n"


def main(argv=None):
    saved = None
    read_started = confined = False

    def mark_read():
        nonlocal read_started
        read_started = True

    try:
        try:
            arguments = _arguments(argv)
        except SystemExit as leaving:
            if not leaving.code:        # --help has printed and is not a refusal
                sys.stdout.flush()
                os._exit(0)
            raise
        warnings.simplefilter("ignore")
        sys.warnoptions = []
        saved = save_public_stderr()
        if finish_notice(0, flush_streams=True):
            raise OSError("worker streams could not be flushed")
        if arguments.stage == "host-id":
            sys.stdout.write(reader.execution_host() + "\n")
            sys.stdout.flush()
            os._exit(0)
        reader.require_pinned_modules()
        snapshot = reader.Snapshot(arguments.repo.absolute(), arguments.look_id, arguments.stage)
        snapshot.require_host()
        snapshot.require_public_tip()
        document, qualified = reader.census(snapshot)
        if snapshot.pin_a_records and arguments.stage in ("stamps", "stage2"):
            reader.native_intake()                      # stage 2's intake, loaded here and held to the inventory
            reader.require_pinned_modules()             # before a gate passes or a file of a leg is opened
        if arguments.stage == "stamps":
            _stamps_pass(snapshot, qualified)
            os._exit(0)
        sources = reader.verify_gates(snapshot, qualified)
        if arguments.stage == "stage1":
            _commit_stage1(snapshot, document)
            os._exit(0)

        snapshot.check_stage1(document)
        if snapshot.native:
            snapshot.check_stage1_evidence(document)
        expected = snapshot.public_record(document)
        if arguments.stage == "validate-public":
            reader.require(snapshot.input_files is None, "the mismatch count requires confined scoring")
            snapshot.validate_public(_candidate(snapshot, arguments.candidate), expected)
            os._exit(0)
        public_bytes = snapshot.validate_public(expected, expected)

        reader.verify_freeze2(snapshot)                 # again, on current main, as the last act before the reservation
        snapshot.restricted.mkdir(mode=0o700)           # the one-use reservation: exclusive, never removed
        _redirect(snapshot.restricted)
        confined = True
        _sync_directory(snapshot.restricted.parent)
        tables = reader.score(snapshot, sources, qualified, mark_read)
        public_bytes = _final_public(snapshot, expected, public_bytes, tables)
        for name, table in tables.items():
            _write_private(snapshot.restricted / f"{name}.json", reader.canonical(table))
        reader.require({path.name for path in snapshot.restricted.iterdir()} == set(reader.CUSTODY_NAMES),
                       "wrong custody inventory")
        pending = snapshot.restricted / ".publication"
        _write_private(pending, public_bytes)
        pending.chmod(0o644)                            # public by contract once published
        if finish_notice(0, flush_streams=True):
            raise OSError("worker streams could not be flushed")
        _publish(snapshot, pending)
    except BaseException as error:
        status = POST_READ_FAILURE if read_started else PRE_READ_REFUSAL
        exit_with_failure(status, lambda: _notice(error, read_started, confined), stderr_fd=saved,
                          flush_streams=confined)
    os._exit(0)
