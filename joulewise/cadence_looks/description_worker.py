"""Dedicated process and publication boundary of lm-inst-01.

``stage1`` writes the energy-blind census for the lead to commit. ``stage2`` re-derives it, proves every gate,
binds the public record, then makes the one-use ``RESTRICTED`` reservation, confines its own stdout and stderr
there, scores, and publishes ``PUBLIC.json`` by one rename. ``validate-public`` checks a candidate public record
against the committed sources and reserves nothing. ``host-id`` prints RL-184's literal for this machine.

Exit 0 is success. Exit 2 is a refusal before any scoring input was read: nothing is consumed unless the
reservation directory already exists. Exit 1 is a failure after the first read: the look's id is spent
(RL-180 row 4) and the notice carries a type name only.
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
from .manifest_dispatch import PRE_READ_REFUSAL, exit_with_failure, finish_notice, save_public_stderr
from .transfer_release import POST_READ_FAILURE, _failure_type, _redirect, _sync_directory

STAGES = ("stage1", "stage2", "validate-public")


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


def _commit_stage1(snapshot, document):
    """The census appears under its registered name complete or not at all; an existing artifact refuses."""
    destination = snapshot.book.root / snapshot.stage_name
    reader.require(not os.path.lexists(destination), "stage 1 already exists")
    reader.exact_directory(destination.parent.parent)
    with suppress(FileExistsError):
        destination.parent.mkdir()
    reader.exact_directory(destination.parent)
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".stage1-", delete=False) as stream:
        pending = Path(stream.name)
        try:
            _write(stream, reader.canonical(document))
            os.link(pending, destination, follow_symlinks=False)
        finally:
            pending.unlink()
    _sync_directory(destination.parent)


def _candidate(snapshot, path):
    """A candidate public record from outside the scoring copy and the custody root, by directory identity."""
    path = reader.public_path(path.absolute())
    above = reader.exact_directory(path.parent)
    roots = [reader.exact_directory(directory)[-1] for directory in
             (snapshot.copy_root, snapshot.restricted.parent.parent)]
    reader.require(not any(root in above for root in roots), "candidate path lies in the scoring or custody root")
    return reader.decode(reader.read_exact(path))


def _final_public(snapshot, expected, prebound, tables):
    """RL-194b: a manifest that pins its inputs publishes the count of legs with ``interval_ledger_mismatch``."""
    mismatched = reader.interval_ledger_mismatches(tables)
    if snapshot.input_files is None:
        reader.require(mismatched == 0, "interval mismatch requires the RL-194 public count")
        return prebound
    final = dict(expected, **{reader.INTERVAL_LEDGER_COUNT: mismatched})
    return snapshot.validate_public(final, final)


def _notice(error, read_started, confined):
    if confined:
        with suppress(BaseException):
            traceback.print_exception(error)        # into RESTRICTED/stderr, never to the caller
    return f"stage2_error\n{_failure_type(error)}\n" if read_started else "REFUSE description look before read\n"


def main(argv=None):
    saved = None
    read_started = confined = False

    def mark_read():
        nonlocal read_started
        read_started = True

    try:
        arguments = _arguments(argv)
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
        sources = reader.verify_gates(snapshot, qualified)
        if arguments.stage == "stage1":
            _commit_stage1(snapshot, document)
            os._exit(0)

        snapshot.check_stage1(document)
        expected = snapshot.public_record(document)
        if arguments.stage == "validate-public":
            reader.require(snapshot.input_files is None, "the mismatch count requires confined scoring")
            snapshot.validate_public(_candidate(snapshot, arguments.candidate), expected)
            os._exit(0)
        public_bytes = snapshot.validate_public(expected, expected)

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
        pending.chmod(0o644)                            # public by contract once renamed
        if finish_notice(0, flush_streams=True):
            raise OSError("worker streams could not be flushed")
        reader.exact_directory(snapshot.public.parent)
        reader.require(not os.path.lexists(snapshot.public), "look already published")
        pending.rename(snapshot.public)
    except BaseException as error:
        status = POST_READ_FAILURE if read_started else PRE_READ_REFUSAL
        exit_with_failure(status, lambda: _notice(error, read_started, confined), stderr_fd=saved,
                          flush_streams=confined)
    os._exit(0)
