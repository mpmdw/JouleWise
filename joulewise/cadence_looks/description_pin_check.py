"""Check description input pins using opaque bytes and the shared Check chain.

``run_verifier`` starts this file as an isolated child interpreter before any
decoder. It imports neither the ``joulewise`` package nor a decoder:
it loads ``custody_pins`` and main's ``description_inputs`` reader from this
directory under a private package name, so the child hashes with the same
verified-byte reader that stage 2 and the ctl look use.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if __package__:
    from .custody_pins import PinRefusal, PinnedCustody, load_pin_list
    from .description_inputs import _regular_file
else:
    import types

    _package = types.ModuleType("_description_pin_check")
    _package.__path__ = [str(Path(__file__).resolve().parent)]
    sys.modules[_package.__name__] = _package
    from _description_pin_check.custody_pins import PinRefusal, PinnedCustody, load_pin_list
    from _description_pin_check.description_inputs import _regular_file


def pin_inventory(document):
    return {f"{span['span_id']}/{entry['path']}": entry
            for span in document["spans"] for entry in span["files"]}


def verification_record(root, document):
    pins = pin_inventory(document)
    spans = [span["span_id"] for span in document["spans"]]
    layout = PinnedCustody(document, spans, lambda span: root / span)
    passed = True
    try:
        if {child.name for child in root.iterdir()} != set(spans):
            raise PinRefusal("pinned span inventory differs")
        for span in spans:
            layout._inventory(span)
    except (OSError, PinRefusal):
        passed = False
    digests = {}
    for name, entry in pins.items():
        observed = None
        size_matches = False
        try:
            with _regular_file(root / name) as stream:
                size_matches = os.fstat(stream.fileno()).st_size == entry["size"]
                observed = hashlib.file_digest(stream, "sha256").hexdigest()
        except (OSError, PinRefusal):
            pass
        if not size_matches or observed != entry["sha256"]:
            passed = False
        digests[name] = {"pinned_sha256": entry["sha256"], "observed_sha256": observed}
    return {"status": "pass" if passed else "fail", "digests": digests}


def run_verifier(root, pins):
    with tempfile.TemporaryDirectory(prefix="description-pin-check-") as temporary:
        report = Path(temporary) / "verification.json"
        invocation = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(root), str(report)],
            input=pins, capture_output=True, check=False,
        )
        if (invocation.returncode, invocation.stdout, invocation.stderr) != (0, b"", b""):
            raise PinRefusal("hash-only input verification refused")
        return report.read_bytes()


def main():
    try:
        root = Path(sys.argv[1])
        document = load_pin_list(sys.stdin.buffer.read())
        report = verification_record(root, document)
    except (IndexError, ValueError, OSError, PinRefusal):
        report = {"status": "fail", "digests": {}}
    with Path(sys.argv[2]).open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, separators=(",", ":"))
        stream.write("\n")
    return 0 if report["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
