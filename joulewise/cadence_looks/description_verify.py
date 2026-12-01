"""Hash-only verifier of a description look's pinned inputs (RL-194a section 1, confirmed for lm-inst-01 by RL-194b).

A separate process with no decoder and no look code. It reads each pinned file as opaque bytes, computes its
sha256 and keeps nothing. Its whole report is the word ``pass`` or ``fail`` and, per path, the pinned and the
observed digest: words and hashes, no size, no count, no float. It runs before stage 1 parses anything and
before the reservation, so a copy fault consumes nothing.

    python -I -B joulewise/cadence_looks/description_verify.py <copy root> [report path] < pins.json

With no report path the report goes to stdout, which is how the look's own preflight reads it.
"""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

if __package__:
    from .custody_pins import PinRefusal, PinnedCustody, load_pin_list
else:       # run with -I: neither the package nor anything it imports is loaded
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from custody_pins import PinRefusal, PinnedCustody, load_pin_list


def inventory(document):
    """{"<span id>/<path>": pin entry} for every pinned file."""
    return {f"{span['span_id']}/{entry['path']}": entry for span in document["spans"] for entry in span["files"]}


def _sha256(path):
    """sha256 and size of a regular file reached through no-follow descriptors, each name spelled as on disk."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        parent = os.open(path.anchor, flags)
        stack.callback(lambda: os.close(parent))
        for part in (*path.parts[1:-1], None):
            name = path.name if part is None else part
            if name not in os.listdir(parent):
                raise PinRefusal("pinned path spelling differs")
            if part is None:
                break
            child = os.open(part, flags, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise PinRefusal("pinned input is not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest(), info.st_size


def verification_record(root, document):
    pins = inventory(document)
    spans = [span["span_id"] for span in document["spans"]]
    passed = True
    try:
        # The copy holds exactly the pinned spans, and each span exactly its pinned files: no extra, no link.
        if sorted(os.listdir(root)) != sorted(spans):
            raise PinRefusal("pinned span inventory differs")
        layout = PinnedCustody(document, spans, lambda span: root / span)
        for span in spans:
            layout._inventory(span)
    except (OSError, PinRefusal):
        passed = False
    digests = {}
    for name, entry in pins.items():
        observed = size = None
        try:
            observed, size = _sha256(root / name)
        except (OSError, PinRefusal):
            pass
        passed = passed and observed == entry["sha256"] and size == entry["size"]
        digests[name] = {"pinned_sha256": entry["sha256"], "observed_sha256": observed}
    return {"status": "pass" if passed else "fail", "digests": digests}


def run_verifier(root, pins):
    """Run this file as the separate process and return its report bytes; a refusal raises."""
    invocation = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(root)],
                                input=pins, capture_output=True, check=False)
    if invocation.returncode != 0 or invocation.stderr:
        raise PinRefusal("hash-only input verification refused")
    return invocation.stdout


def main(argv):
    try:
        root = Path(argv[0]).absolute()
        report = verification_record(root, load_pin_list(sys.stdin.buffer.read()))
    except (IndexError, ValueError, OSError, PinRefusal):
        report = {"status": "fail", "digests": {}}
    payload = json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
    if len(argv) > 1:
        with open(argv[1], "x", encoding="utf-8") as stream:
            stream.write(payload)
    else:
        sys.stdout.write(payload)
    return 0 if report["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
