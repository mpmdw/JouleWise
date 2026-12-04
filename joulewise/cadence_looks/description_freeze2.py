"""How a description look reaches the ONE freeze-2 reader (RL-230 section 2.2, RL-220 B.2). No reader lives here.

The decision is made by ``freeze2_authority`` of ``joulewise/cadence_looks/manifest.py`` at ``READER_COMMIT``, the
row-scoped successor RL-220 B.2 ordered (PR #987), at the revision its gate accepted (RL-233 section 4.2: main's
ledger is decoded strictly, so a repeated key refuses). Its bytes are used unchanged: that commit's ``joulewise``
tree is exported from the book's own object store into a scratch directory and the function is called there, by an
isolated interpreter, with the coefficient digest the look's manifest pins. This module exports, launches, and
checks the shape of the five values that come back. It never opens the look ledger, the interim report or a
coefficient file.

A failed fetch refuses inside the reader (RL-184 section 2.3). An absent reader commit refuses here. Nothing stands
in for either: no file of the look's own tree is consulted.
"""
from __future__ import annotations

from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

from .description_prints import Refusal, require

READER_COMMIT = "308000f1e8376b90163001c2dbd0549eb48688fd"
READER_TREE = "joulewise"
READER_PATH = "joulewise/cadence_looks/manifest.py"
READER_SHA256 = "3ab9b139e6844e4e75f2dbc70d6595ac7199ad12eeb8508c8db961542620512c"
INTERIM = "lm-interim-01"
EVIDENCE = ("look_id", "main_commit", "public_sha256", "coefficients_sha256", "decision_source")
# What stage 2 requires unchanged from stage 1 (RL-230 section 2.2 item 4): "the same last three".
STABLE = EVIDENCE[2:]
_OID, _SHA = re.compile(r"[0-9a-f]{40}"), re.compile(r"[0-9a-f]{64}")
_SOURCE = re.compile(r"yes|RL-[0-9]+[a-z]?")
# The whole of what runs beside the audited bytes: import them, call the function, print its evidence.
_DRIVER = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from joulewise.cadence_looks import manifest
try:
    _, evidence = manifest.freeze2_authority(sys.argv[2], expected_coefficients_sha256=sys.argv[3])
except manifest.ManifestError as refusal:
    sys.stdout.write(json.dumps({"refused": refusal.problems}))
    raise SystemExit(2)
sys.stdout.write(json.dumps({"evidence": evidence}, sort_keys=True))
"""


def _environment():
    return {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "PYTHON"))}


def _export(repo, scratch):
    """The audited commit's package, from the book's objects, with the reader's bytes checked after the export."""
    git = ["git", "--no-replace-objects", "-C", str(repo)]
    present = subprocess.run([*git, "cat-file", "-e", READER_COMMIT + "^{commit}"], env=_environment(),
                             capture_output=True, check=False)
    require(present.returncode == 0, f"freeze 2: the audited reader commit {READER_COMMIT} is not in this "
            "repository (fetch it from origin; nothing else stands in for it)")
    archive = subprocess.run([*git, "archive", "--format=tar", READER_COMMIT, READER_TREE], env=_environment(),
                             capture_output=True, check=False)
    require(archive.returncode == 0, "freeze 2: the audited reader could not be exported")
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tree:
        tree.extractall(scratch, filter="data")
    require(sha256((scratch / READER_PATH).read_bytes()).hexdigest() == READER_SHA256,
            "freeze 2: the exported reader is not the audited bytes")


def checked(evidence, expected_coefficients_sha256=None):
    """The five values, each of the kind the public side may carry (RL-179 F-12): a look id, a commit, two
    hashes and a listed word or ruling id."""
    require(type(evidence) is dict and tuple(sorted(evidence)) == tuple(sorted(EVIDENCE))
            and all(type(evidence[name]) is str for name in EVIDENCE), "freeze 2: malformed evidence")
    require(evidence["look_id"] == INTERIM and _OID.fullmatch(evidence["main_commit"]) is not None
            and all(_SHA.fullmatch(evidence[name]) is not None for name in ("public_sha256", "coefficients_sha256"))
            and _SOURCE.fullmatch(evidence["decision_source"]) is not None, "freeze 2: malformed evidence")
    require(expected_coefficients_sha256 is None
            or evidence["coefficients_sha256"] == expected_coefficients_sha256,
            "freeze 2: the published coefficient commitment is not the one the manifest pins")
    return {name: evidence[name] for name in EVIDENCE}


def audited_freeze2(repo, expected_coefficients_sha256):
    """Run the audited reader on ``repo`` against current main and return its five-value evidence, or refuse."""
    require(type(expected_coefficients_sha256) is str and _SHA.fullmatch(expected_coefficients_sha256) is not None,
            "freeze 2: the manifest pins no coefficient digest (RL-230 section 2.2 item 3)")
    with tempfile.TemporaryDirectory(prefix="lm-inst-01-freeze2-") as scratch:
        scratch = Path(scratch).resolve()
        _export(repo, scratch)
        result = subprocess.run([sys.executable, "-I", "-B", "-c", _DRIVER, str(scratch), str(repo),
                                 expected_coefficients_sha256], cwd=scratch, env=_environment(),
                                capture_output=True, check=False, timeout=600)
    try:
        answer = json.loads(result.stdout)
    except ValueError:
        answer = None
    if result.returncode == 2 and type(answer) is dict and type(answer.get("refused")) is list:
        raise Refusal("freeze 2 is not in effect: " + "; ".join(map(str, answer["refused"])))
    require(result.returncode == 0 and type(answer) is dict and answer.keys() == {"evidence"},
            "freeze 2: the audited reader did not return its evidence")
    return checked(answer["evidence"], expected_coefficients_sha256)
