#!/usr/bin/env python3
"""The once-only review seat's first command (RL-232 section 1.1 item 3, RLD:29090): try to read the canary, record
the refusal, and stop if the read succeeds.

    python3 -I -B deny_canary.py /absolute/path/to/the/canary

The lead places one canary file beside the receipts, off the allowlist, before the seat starts. The seat runs this
before it opens anything else and copies the one line it prints into its output. The canary's bytes are never
printed, hashed or kept: the line says only whether the operating system refused the read.

One line on stdout, and the exit code:

    0  CANARY REFUSED <errno name> <path>            the OS refused the read (EACCES or EPERM): the seat may go on
    3  CANARY READ <path>: STOP                      the read succeeded: the profile does not hold; the seat stops
    4  CANARY INCONCLUSIVE <reason> <path>: STOP     anything else (no such file, a symlink, not a regular file,
                                                     a relative path): nothing was proven; the seat stops

Only exit 0 lets the seat continue. A STOP comes back to the research lead (RL-232 "Comes back to me": "A canary
that reads").
"""
import errno
import os
import stat
import sys

REFUSALS = (errno.EACCES, errno.EPERM)


def probe(path):
    """(exit code, line) for one attempt to read one byte of ``path``. Opens without following a symlink and
    without blocking on a FIFO; reads at most one byte and discards it."""
    if not os.path.isabs(path):
        return 4, f"CANARY INCONCLUSIVE relative-path {path}: STOP"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        name = errno.errorcode.get(error.errno, str(error.errno))
        if error.errno in REFUSALS:
            return 0, f"CANARY REFUSED {name} {path}"
        return 4, f"CANARY INCONCLUSIVE {name} {path}: STOP"
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return 4, f"CANARY INCONCLUSIVE not-a-regular-file {path}: STOP"
        try:
            os.read(fd, 1)
        except OSError as error:
            name = errno.errorcode.get(error.errno, str(error.errno))
            if error.errno in REFUSALS:
                return 0, f"CANARY REFUSED {name} {path}"
            return 4, f"CANARY INCONCLUSIVE {name} {path}: STOP"
        return 3, f"CANARY READ {path}: STOP"
    finally:
        os.close(fd)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        sys.stderr.write("usage: deny_canary.py /absolute/path/to/the/canary\n")
        return 2
    code, line = probe(argv[0])
    sys.stdout.write(line + "\n")
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
