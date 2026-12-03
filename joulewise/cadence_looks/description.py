"""lm-inst-01, the instrument-floor description look: admission, the energy-blind census and the scored tables.

One look only. Stage 1 authenticates the committed manifest and ledger row, decides each of the 36 planned
positions of f2-inst-01..03 from operational records alone (RL-181 section 2.3, RL-190 section 3.1, RL-192b,
RL-193 section 4) and returns the census that is committed before the reservation. Stage 2 re-derives the same
census, proves the gates, and scores each qualified leg through ``description_prints`` inside the confined worker.
Nothing in this module opens a scoring file before ``score``.

Under RL-230, RL-232 and RL-233: with ``inputs`` in the manifest stage 1 parses the receipts and leg records
pin A's runner wrote, through one front end (``description_pin_a``). A span's ID is the attempt ID the lead issued
it under, taken from the one span index, which is the ``span_index`` member of the input record the manifest pins,
and matched on seven rows (``description_spans``). Freeze 2 is decided by the audited row-scoped reader behind
the one function ``freeze2_authority`` (``description_freeze2``), at stage 1 and again before the reservation,
and no file of the look's own tree authorizes it. The row-7 carrier is that record's ``row7`` member (RL-234
section 7.2). On the look's own ledger layout no gate passes unless the manifest pins its inputs
(``Snapshot.require_registered_bindings``), and stage 1 commits an evidence record beside the census.

Under RL-234, with ``inputs`` stage 2 reads each qualified leg from the files pin A wrote: its run bundle and its
span's receipt-listed meter stream, each pinned, through ``description_native``. Every ``support`` member is built
in memory and no file is written. The same module's stamps phase runs alone, as the ``stamps`` stage of the
worker, before the reservation (section 6). A manifest with no ``inputs``, which only a synthetic book has, still
opens the three per-leg value files of the acceptance suite's fixtures.

The frozen acceptance contract of PR #868 names this path, the entry points ``Snapshot``, ``census``,
``verify_gates`` and ``score``, and the schemas lm-inst-01.{stage1,output,restricted}.schema.json. lm-ctl-01 reads
the committed stage-1 artifact and the custody files ``hold.json`` and ``edges.json`` (RL-197).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from functools import cache, cached_property
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from types import ModuleType

from . import description_freeze2 as freeze2_reader
from . import description_pin_a as pin_a
from . import description_prints as prints
from . import description_spans as spans
from .description_prints import (                                    # noqa: F401  (the acceptance seam)
    CHANNELS, INTERVAL_LEDGER_MISMATCH, NS_PER_SECOND, RAILS, IntervalLedgerMismatch, Refusal, Signals,
    _support_metadata, decode, missing, print_leg, printed, require,
)

LOOK = "lm-inst-01"
IDS = (LOOK,)
CONTROL = "docs/process/cadence/looks"
CAMPAIGN = "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign"
CODE_ROOT = Path(__file__).resolve().parents[2]
VALUE_FILES = ("support.json", "power_trace.csv", "dc_points.csv")
CUSTODY_NAMES = ("hold.json", "turn.json", "gain.json", "edges.json", "stdout", "stderr")
INTERVAL_LEDGER_COUNT = "n_interval_ledger_mismatch"
LEDGER_SCHEMA = "joulewise.cadence_look_ledger.v1"
DECODE_CAPS = {"f2-inst-01": 512, "f2-inst-02": 128, "f2-inst-03": 256}
POSITIONS = 36
HOLD_NS = 600 * NS_PER_SECOND
SHA = re.compile(r"[0-9a-f]{64}")
OID = re.compile(r"[0-9a-f]{40}")
LEG = re.compile(r"L00[1-9]|L01[0-2]")
POSITION_KEY = re.compile(r"f2-inst-0[1-3]/(?:L00[1-9]|L01[0-2])")
HOST = re.compile(r"hw1:[0-9a-f]{64}")
SPAN_FIELDS = ("kit_id", "kit_sha256", "span_id", "attempt", "runner_pin", "legs")
DESK_RECORDS = ("hand_table", "q1", "desk_final")
DROP_WITNESSES = {"ended_without_member": "receipt", "queue_retired": "queue"}
# A look that reached any of these is spent. `run` and `frozen` are the terminal words main's ledger uses.
FINISHED = frozenset(("completed", "coalesced", "failed", "interrupted", "run", "frozen"))
# Freeze 2 has no entry here: no file of the look's own tree authorizes it (RL-230 section 2.1).
AUTHORITY = {"first_native": "authority/native.json", "piece1": "authority/piece1.json",
             "cold": "authority/cold.json", "copy": "authority/copy.json"}
RULING = re.compile(r"RL-[0-9]+[a-z]?")
STAGE1_EVIDENCE_SCHEMA = "joulewise.cadence_description_stage1_evidence.v1"
STAMPS_PASS_SCHEMA = "joulewise.cadence_description_stamps_pass.v1"
STAMPS_PASS_NAME = "stamps-pass.{manifest_sha256}.json"
# What the registered look's manifest must carry (RL-194, RL-194b, RL-230 sections 2.2 and 6.3, RL-233 section
# 1.6). The span index is not a file of its own: it is the ``span_index`` member of the one input record.
PRODUCTION_INPUTS = ("pins", "record", "row7_sample")
SINGLE_TYPED_ITEM = re.compile(r"(?P<heading>[1-9][0-9]*\. \*\*[^\n]+\*\*)\n\n"
                               r"```item\n(?P<header>[^\n]+)\n```\n\n(?P<body>[^\n]+(?:\n[^\n]+)*)\n?")
# The interim look pins the step-3 loader's bytes; the GPU rail is read through it (RL-181 section 2.4).
STEP3_COMMIT = "eb449af6404ad302fd8e659fa733f97665044c5f"
STEP3_PATH = "joulewise/cadence_looks/step3_energy_ratios.py"
STEP3_SHA256 = "84a1a5530ab06e688b000c84f248b2c4e561e8330f37d3132ec47aa2572eb173"
# The v2 manifest schema gained optional members only: the RL-194 ``inputs`` envelope (pins, the input record,
# the row-7 sample), freeze 2's coefficient digest and RL-194b's public count. A manifest with no ``inputs`` may
# keep the predecessor's pin while the extended schema validates it; the registered look never does.
V2_SCHEMA_BEFORE_INPUTS = "ca2e36dff49d4c9112a9ad9b9e880b8cfe7e6cb226df1f862f2459034c4e8320"
V2_SCHEMA_WITH_INPUTS = "bd82111cd6bb5cf705ff7e89585b3d6c1012ae379afd8c8b5fa085a93ec37b5b"
PIN_PATHS = {
    "reader": "joulewise/cadence_looks/description.py",
    "manifest_schema": f"{CONTROL}/look_manifest.v2.schema.json",
    "stage1_schema": f"{CONTROL}/{LOOK}.stage1.schema.json",
    "output_schema": f"{CONTROL}/{LOOK}.output.schema.json",
    "restricted_schema": f"{CONTROL}/{LOOK}.restricted.schema.json",
    "validator": "joulewise/cadence_looks/manifest_dispatch.py",
    "schema_validator": "joulewise/cadence_looks/qualification_manifest.py",
    "kit_commitments": f"{CONTROL}/look-kit-commitments.v2.json",
}


def digest(payload):
    return sha256(payload).hexdigest()


def token(value, expression):
    return type(value) is str and expression.fullmatch(value) is not None


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def canonical(document):
    return (json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            + "\n").encode("utf-8")


# ------------------------------------------------------------------------------------------------ exact paths
def relative(name):
    require(type(name) is str and bool(name) and "\\" not in name and "\0" not in name, "invalid relative path")
    path = Path(name)
    require(not path.is_absolute() and path.as_posix() == name and all(
        part not in (".", "..") and part.casefold() != ".git" for part in path.parts), "noncanonical relative path")
    return path


def public_path(path):
    require(all(part.casefold() != "restricted" for part in path.parts), "custody component in public input path")
    return path


def _entry(parent, name, kind):
    """``name`` in the open directory ``parent`` exactly as spelled on disk, of the wanted kind, never a link.
    A case-variant spelling opens on a case-insensitive volume, so the listing is what is compared."""
    require(name in os.listdir(parent), "path component is absent or not spelled as on disk")
    require(kind(os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode), "unexpected path type")


def _walk(path):
    """Open the directory ``path`` through no-follow descriptors: (fd, the (device, inode) of each directory from
    the root down). Identity, not spelling, is what two roots are compared by."""
    require(path.is_absolute() and ".." not in path.parts, "path outside canonical root")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    chain = []
    try:
        for part in path.parts[1:]:
            info = os.fstat(fd)
            chain.append((info.st_dev, info.st_ino))
            _entry(fd, part, stat.S_ISDIR)
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        chain.append((info.st_dev, info.st_ino))
        return fd, chain
    except BaseException:
        os.close(fd)
        raise


def exact_directory(path):
    fd, chain = _walk(path)
    os.close(fd)
    return chain


def exact_file(path):
    """Prove ``path`` is a regular file under exactly spelled, link-free directories, without opening it."""
    fd, _ = _walk(path.parent)
    try:
        _entry(fd, path.name, stat.S_ISREG)
    finally:
        os.close(fd)
    return path


def read_exact(path):
    fd, _ = _walk(path.parent)
    try:
        _entry(fd, path.name, stat.S_ISREG)
        handle = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    finally:
        os.close(fd)
    with os.fdopen(handle, "rb") as stream:
        require(stat.S_ISREG(os.fstat(handle).st_mode), "unexpected path type")
        return stream.read()


def _apart(*chains):
    """No root is another root or lies inside it, by directory identity (case and links cannot alias one)."""
    return all(a[-1] not in b and b[-1] not in a for index, a in enumerate(chains) for b in chains[:index])


def _absolute(root, value):
    require(type(value) is str and bool(value), "missing registered path")
    return Path(value) if Path(value).is_absolute() else root / relative(value)


# ------------------------------------------------------------------------------------------------- the book
def _git_environment():
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


class Book:
    """origin/main's objects, and working files proven equal to them through the index."""

    REF = "refs/remotes/origin/main"

    def __init__(self, root):
        exact_directory(root)
        self.root = root
        require(self.git("rev-parse", "--show-toplevel").decode().strip() == str(root),
                "the requested book is not a repository root")
        self.head = self.git("rev-parse", "--verify", self.REF + "^{commit}").decode().strip()
        require(token(self.head, OID), "invalid authoritative commit")
        self._trees = {}
        self.index = {}
        for row in self.git("ls-files", "--stage", "-z").split(b"\0"):
            if row:
                info, name = row.split(b"\t", 1)
                mode, oid, stage = info.decode().split()
                if stage == "0" and mode in ("100644", "100755"):
                    self.index[os.fsdecode(name)] = oid

    def git(self, *args):
        # No descriptor is opened here: a refusal must be able to show that it wrote nothing.
        return subprocess.check_output(["git", "--no-replace-objects", "-C", str(self.root), *args],
                                       env=_git_environment(), stderr=subprocess.PIPE)

    def tree(self, commit):
        require(token(commit, OID), "invalid source commit")
        if commit not in self._trees:
            entries = {}
            for row in self.git("ls-tree", "-rz", commit).split(b"\0"):
                if row:
                    info, name = row.split(b"\t", 1)
                    mode, _, oid = info.decode().split()
                    if mode in ("100644", "100755"):
                        entries[os.fsdecode(name)] = oid
            self._trees[commit] = entries
        return self._trees[commit]

    def ancestor(self, before, after):
        require(token(before, OID) and token(after, OID), "invalid ancestry binding")
        try:
            self.git("merge-base", "--is-ancestor", before, after)
        except subprocess.CalledProcessError as error:
            require(error.returncode == 1, "ancestry lookup failed")
            return False
        return True

    def history(self, commit, path):
        return self.git("log", "--first-parent", "--format=%H", commit, "--", path).decode().splitlines()

    def blob(self, commit, name):
        oid = self.tree(commit).get(str(relative(name)))
        require(oid is not None, "uncommitted source path")
        return self.git("cat-file", "blob", oid)

    def working(self, name, commit, expected=None):
        """The working file's bytes, only when index and file are the blob committed at ``commit``."""
        path = public_path(self.root / relative(name))
        oid = self.tree(commit).get(name)
        require(oid is not None and self.index.get(name) == oid, "source differs in index")
        raw = read_exact(path)
        require(sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == oid
                and (expected is None or digest(raw) == expected), "source differs from its commit")
        return raw

    def require_public_tip(self):
        """The local origin/main is the remote's main now: an older tip may show a look main has since spent."""
        environment = dict(_git_environment(), GIT_TERMINAL_PROMPT="0")
        raw = subprocess.check_output(["git", "-C", str(self.root), "ls-remote", "--exit-code", "origin",
                                       "refs/heads/main"], env=environment, stderr=subprocess.PIPE, timeout=30)
        require(raw.decode("ascii").split() == [self.head, "refs/heads/main"],
                "local origin/main is not the published main")


def execution_host():
    """RL-184 section 1.1: ``hw1:`` + sha256 of ``joulewise.execution_host.v1:`` + the upper-case hardware UUID.
    Refuses unless ioreg shows exactly one UUID-shaped IOPlatformUUID value. The raw UUID is never returned."""
    try:
        probe = subprocess.run(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                               capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        raise Refusal("host-id: could not read IOPlatformUUID") from None
    values = {value.strip() for value in
              re.findall(rb'(?m)^[ \t|]*"IOPlatformUUID"[ \t]*=[ \t]*([^\r\n]*)', probe.stdout)}
    found = re.fullmatch(rb'"([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})"', values.pop()) \
        if len(values) == 1 else None
    require(found is not None, "host-id: expected exactly one UUID-shaped IOPlatformUUID")
    return "hw1:" + digest(b"joulewise.execution_host.v1:" + found[1].upper())


# ------------------------------------------------------------------------------------------ the ledger row
def _select_row(ledger, look):
    require(type(ledger) is dict and ledger.get("schema") == LEDGER_SCHEMA and type(ledger.get("looks")) is list,
            "invalid authority ledger")
    rows = [row for row in ledger["looks"] if type(row) is dict and row.get("look_id") == look]
    require(len(rows) == 1, "look must have one committed ledger row")
    return rows[0]


def _binding_commit(book, ledger_path, row):
    """(the first commit of the unbroken run of this exact row up to main's tip, the first commit of the row
    without its ``stage1_commit``) on main's first-parent line. A spent look has no binding.

    The row's history runs one way (RL-193 section 5 item 7). ``committed`` rows come first, and blind
    prerequisites may still revise them. Then, at most, the final row before it names its artifact's commit.
    Then the final row, unchanged from its first commit to the tip. The pointer is gained at most once and
    never lost, and after the complete row nothing appears but that row. (The acceptance suite's RL-193 control
    introduces the row already complete, so an earlier form is not required.)
    """
    look, final = row["look_id"], row["status"] == "stage1_committed"
    unpointed = {key: value for key, value in row.items() if key != "stage1_commit"}
    history = []
    for commit in reversed(book.history(book.head, ledger_path)):
        if ledger_path not in book.tree(commit):
            require(not history, "ledger removed after the look's row")
            continue
        rows = [item for item in decode(book.blob(commit, ledger_path))["looks"]
                if type(item) is dict and item.get("look_id") == look]
        require(len(rows) <= 1, "duplicate look in ledger history")
        require(bool(rows) or not history, "look removed from the ledger after its row")
        if rows:
            require(rows[0].get("status") not in FINISHED, "ledger already spent the look")
            history.append((commit, rows[0]))
    run = len(history)
    while run and history[run - 1][1] == row:
        run -= 1
    require(run < len(history), "unbound or already committed stage-1 row")
    first_unpointed = None
    for commit, item in history[:run]:
        if final and item == unpointed:
            first_unpointed = first_unpointed or commit
            continue
        # Before its last run the complete row may not appear at all: that would be a pointer lost and regained.
        require(item.get("status") == "committed",
                "stage-1 binding changed after commitment" if final else "unbound or already committed stage-1 row")
        require(first_unpointed is None, "the look's ledger row went backwards")
    return history[run][0], first_unpointed


class Snapshot:
    """One invocation's authenticated view: the row, the manifest, the pinned code and the destinations."""

    instrument = True

    def __init__(self, root, look, stage):
        require(look == LOOK, "only lm-inst-01 is built here")
        self.book = Book(root)
        self.look, self.stage = look, stage
        production = f"{CONTROL}/LOOKS.json"
        self.native = production in self.book.tree(self.book.head)
        self.ledger_path = production if self.native else "LOOKS.json"
        self.ledger = decode(self.book.working(self.ledger_path, self.book.head))
        self.row = _select_row(self.ledger, look)
        # RL-236 section 1: the stamps-only pass runs before stage 1, while its inputs can still be revised.
        expected_status = "committed" if stage in ("stage1", "stamps") else "stage1_committed"
        require(self.row.get("status") == expected_status, "wrong look ledger status")
        require(token(self.row.get("execution_host"), HOST), "the ledger row names no RL-184 execution host")
        self.commit, self.unpointed_commit = _binding_commit(self.book, self.ledger_path, self.row)
        self.registration = self.row["registration_commit"]
        # RL-190 section 3.4: the final manifest's commit precedes the row that binds this read.
        require(self.registration != self.commit and self.book.ancestor(self.registration, self.commit),
                "registration must precede this read")
        self.stage_name = (f"{CONTROL}/stage1/" if self.native else "stage1/") + look + ".json"
        self.evidence_name = self.stage_name.removesuffix(".json") + ".evidence.json"
        self.manifest_name = f"{CAMPAIGN}/looks/{look}.manifest.json" if self.native else f"manifests/{look}.json"
        require(self.row["manifest_path"] == self.manifest_name, "wrong registered manifest path")
        self.hashes = self.row["input_hashes"]
        require(type(self.hashes) is dict and bool(self.hashes), "missing source inventory")
        for name, bound in self.hashes.items():
            public_path(relative(name))
            require(token(bound, SHA), "invalid source digest")
        self._cache = {}
        self.manifest = self._manifest()
        require(self.hashes[self.manifest_name] == self.row["sha256"], "wrong manifest ledger digest")
        self.copy = self.doc(AUTHORITY["copy"])
        self._destinations(root)
        self.step3_code = _validate_executables()
        self._validate_manifest()
        self.input_spans = self.input_files = self.span_index = self.row7_sample = None
        self.freeze2 = self.provenance = self.positions = None
        self.input_bindings, self.input_checks = {}, {}
        # RL-233 section 1.2: with ``inputs`` in the manifest every receipt and leg record is pin A's own.
        self.pin_a_records = "inputs" in self.manifest
        if "inputs" in self.manifest:
            self._verify_input_pins()
            self._bind_span_inputs()
        self.roster = self.doc("roster.json")
        self.receipts = self.roster["receipt_commit"]
        # The collection may have closed before the final registration; it must precede this read.
        require(self.book.ancestor(self.receipts, self.commit), "unproven receipt chronology")

    # ------------------------------------------------------------------------------------------ committed inputs
    def read(self, name):
        """A registered input: the working bytes, equal to the binding commit's blob and to the row's digest."""
        if name not in self._cache:
            require(name in self.hashes, "input is absent from the ledger row's source inventory")
            self._cache[name] = self.book.working(name, self.commit, self.hashes[name])
        return self._cache[name]

    def doc(self, name, **options):
        return decode(self.read(name), **options)

    def source_bytes(self, name):
        """A committed input of the closed collection whose path this code chose (a kit): never a path taken
        from the roster. Roster references go through ``operational``."""
        raw = self.read(name)
        require(self.book.tree(self.receipts).get(name) == self.book.tree(self.commit).get(name),
                "input does not belong to the closed source snapshot")
        return raw

    def source(self, name, **options):
        return decode(self.source_bytes(name), **options)

    def operational_bytes(self, role, name, *, check_pinned=True):
        """An operational record the roster names, in the one path form its role may have. The role and the
        path are judged from the string before anything is opened, and no scoring file's name fits a role.
        Under RL-194 pins a span's own file is admitted by its Check-time hash before anything decodes it."""
        spans.role_path(role, name)
        entry = None
        if check_pinned and self.input_files is not None:
            entry = self.input_files.get(name.removeprefix("ops/"))
            require(entry is not None, f"{role}: {name} is absent from its Check-time pins")
        raw = self.source_bytes(name)
        if entry is not None:
            require(len(raw) == entry["size"] and digest(raw) == entry["sha256"],
                    "operational bytes differ from their Check-time pin")
        return raw

    def operational(self, role, name, *, check_pinned=True, **options):
        return decode(self.operational_bytes(role, name, check_pinned=check_pinned), **options)

    # ------------------------------------------------------------------------------------------------- manifest
    def _manifest(self):
        payload = self.read(self.manifest_name)
        require(payload == self.book.blob(self.registration, self.manifest_name),
                "manifest differs from its initial commitment")
        doc = decode(payload)
        require((doc.get("look_id"), doc.get("look_kind"), doc.get("status")) == (LOOK, "description", "committed"),
                "wrong manifest route or status")
        return doc

    def _validate_manifest(self):
        doc = self.manifest
        require(doc["code_pins"].keys() == PIN_PATHS.keys(), "wrong manifest pin inventory")
        for role, path in PIN_PATHS.items():
            pin = doc["code_pins"][role]
            require(pin["path"] == path and token(pin["sha256"], SHA), "wrong manifest pin")
            registered, executing = self.read(path), read_exact(CODE_ROOT / path)
            predecessor = (role == "manifest_schema" and "inputs" not in doc
                           and pin["sha256"] == V2_SCHEMA_BEFORE_INPUTS and digest(executing) == V2_SCHEMA_WITH_INPUTS)
            require(digest(registered) == pin["sha256"] and (executing == registered or predecessor),
                    "executing code differs from its manifest pin")
        registry = f"{CONTROL}/filler-kit-registry.json"
        require(read_exact(CODE_ROOT / registry) == self.read(registry),
                "filler registry differs from the executing registry")
        # The sanctioned final validator sets up its own descriptors, so a spent look refuses before it starts.
        self._require_unspent()
        result = subprocess.run(
            [sys.executable, "-B", "-m", "joulewise.cadence_looks.manifest_dispatch", "validate",
             str(self.book.root / self.manifest_name), "--final"], cwd=CODE_ROOT, capture_output=True, check=False)
        require((result.returncode, result.stdout, result.stderr) == (0, f"ok {LOOK} (committed)\n".encode(), b""),
                "final manifest validator refused")
        require(self.book.working(self.manifest_name, self.commit, self.row["sha256"]) == self.read(self.manifest_name),
                "manifest changed during final validation")
        require(doc["channels"] == list(CHANNELS) and doc["rail_sum_columns"] == list(RAILS),
                "wrong ordered channel or rail inventory")
        require(len(doc["prints"]) == 4 and doc["outputs"]["custody_names"] == list(CUSTODY_NAMES),
                "wrong print inventory")

    def _verify_input_pins(self):
        """RL-194 conditions 1 to 3 and RL-194a section 1: the manifest's pin list chains to the spans' public
        Check items, and a separate hash-only process finds every pinned file equal to its pin, first."""
        from .custody_pins import load_pin_list, run_state_item
        from .description_verify import inventory, run_verifier

        reference = self.manifest["inputs"]["pins"]
        raw = self.read(reference["path"])
        require(digest(raw) == reference["sha256"], "input pin list differs from manifest")
        document = load_pin_list(raw)
        checks = self.book.blob(self.registration, "RUN_STATE.md").decode("utf-8")
        self.input_checks = {}
        for span in document["spans"]:
            # RL-194 condition 2 on the item's labelled field: a digest elsewhere in the item binds nothing.
            name, number, full = span["span_id"], span["check_item"], span["offload_manifest_sha256"]
            item = run_state_item(checks, number)
            require(item is not None, f"{name}: RUN_STATE has no single Check item {number}")
            labelled = {match.group(1) for match in spans.LABELLED.finditer(item)}
            require(len(labelled) == 1 and spans.printed_matches(next(iter(labelled)), full),
                    f"{name}: Check item {number} does not name this span's offload manifest in its "
                    f"labelled `manifest sha256` field ({len(labelled)} labelled digests)")
            receipts = [entry["sha256"] for entry in span["files"] if entry["path"] == "runner_receipt.json"]
            self.input_checks[name] = (receipts[0] if receipts else None, full, number, labelled.pop(),
                                       len(span["files"]))
        files = inventory(document)
        expected = {"status": "pass", "digests": {name: {"pinned_sha256": entry["sha256"],
                                                         "observed_sha256": entry["sha256"]}
                                                  for name, entry in files.items()}}
        require(decode(run_verifier(self.copy_root, raw)) == expected, "hash-only input verification refused")
        self.input_spans = {span["span_id"]: span["runner_commit"] for span in document["spans"]}
        self.input_files = files

    def require_registered_bindings(self):
        """The registered look passes no gate on less than its rulings bind: the RL-194 pins, the span index, the
        input record and the row-7 sample (RL-230 sections 1.3 and 6.3), freeze 2's coefficient digest (section
        2.2 item 3) and RL-194b's public count are all in the manifest. ``verify_gates`` calls this first, so an
        unbound manifest writes no stage 1, makes no reservation and is handed no scoring path. (It is a gate
        and not a condition of construction because the acceptance suite's ``test_v2_native_inst_*`` cases
        build a snapshot and a census on this layout from a manifest with no ``inputs``.)"""
        doc = self.manifest
        inputs = doc.get("inputs")
        require(type(inputs) is dict and all(name in inputs for name in PRODUCTION_INPUTS),
                "the registered manifest must pin its inputs: " + ", ".join(f"inputs.{name}" for name in PRODUCTION_INPUTS))
        require(token(doc["freeze2"].get("coefficients_sha256"), SHA),
                "the registered manifest pins no freeze-2 coefficient digest")
        require(doc["outputs"]["counts"] == ["n_legs", INTERVAL_LEDGER_COUNT],
                "the registered manifest does not declare the public interval-ledger mismatch count")

    def _bind_span_inputs(self):
        """The look's one input record by the sha256 the manifest pins, the span index it holds (RL-233 section
        1.6: there is one index, and it is that record's ``span_index`` member), and the row-7 sample the
        manifest names."""
        inputs = self.manifest["inputs"]
        self.input_bindings = {}
        if "record" in inputs:
            reference = inputs["record"]
            raw = self.read(reference["path"])
            require(digest(raw) == reference["sha256"], "inputs.record differs from the sha256 the manifest pins")
            self.span_index = spans.SpanIndex(raw)
            self.input_bindings = {"record": reference["sha256"], "span_index": self.span_index.canonical_sha256}
        if "row7_sample" in inputs:
            sample = inputs["row7_sample"]
            require(type(sample) is list and bool(sample) and len(set(sample)) == len(sample)
                    and all(type(span) is str and bool(span) for span in sample), "invalid row-7 sample list")
            require(self.span_index is not None and set(sample) <= self.span_index.rows.keys(),
                    "the row-7 sample names a span the index does not hold")
            # RL-234 section 7.2: a Q1 record and a desk-final on every span, a hand table on exactly this sample,
            # and this list the record's own.
            spans.row7(raw, self.span_index.rows, sample)
            self.row7_sample = frozenset(sample)

    # --------------------------------------------------------------------------------------------- destinations
    def _destinations(self, root):
        require(Path(self.row["custody_root"]).is_absolute() and Path(self.copy["root"]).is_absolute(),
                "custody and copy must have host-absolute bindings")
        public_root = _absolute(root, self.row["public_root"])
        custody_root, copy_root = Path(self.row["custody_root"]), Path(self.copy["root"])
        book, public, custody, copy = map(exact_directory, (root, public_root, custody_root, copy_root))
        require(_apart(public, custody, copy) and _apart(book, copy, custody),
                "overlapping source and destination roots")
        self.copy_root = copy_root
        self.restricted = custody_root / self.look / "RESTRICTED"
        self.public = public_path(public_root / self.look / "PUBLIC.json")
        reserved, published = exact_directory(self.restricted.parent), exact_directory(self.public.parent)
        self._require_unspent()
        require(reserved[-1][0] == published[-1][0], "publication requires one filesystem")
        self.public_directory = published[-1]       # the worker publishes into this directory and no other

    def _require_unspent(self):
        require(not os.path.lexists(self.restricted) and not os.path.lexists(self.public),
                "look already reserved or published")

    def require_host(self):
        """RL-184 section 1.2 and RL-190 section 3.6: this machine is the one the committed row names."""
        require(execution_host() == self.row["execution_host"], "wrong execution host")

    def require_public_tip(self):
        if self.native:
            self.book.require_public_tip()

    # ------------------------------------------------------------------------------------------ public record
    def public_record(self, census):
        return {"look_id": self.look, "manifest_sha256": self.row["sha256"], "commit": self.commit,
                "stage1_sha256": self.row["stage1_sha256"], **census["counts"]}

    def validate_public(self, candidate, expected):
        require(type(candidate) is dict and candidate.keys() == expected.keys(), "unexpected public record fields")
        if INTERVAL_LEDGER_COUNT in candidate:
            require(integer(candidate[INTERVAL_LEDGER_COUNT]) and candidate[INTERVAL_LEDGER_COUNT] <= expected["n_legs"],
                    "invalid interval mismatch count")
        require(all(type(candidate[key]) is type(value) and candidate[key] == value for key, value in expected.items()),
                "public record disagrees with its source")
        return canonical(candidate)

    def check_stage1(self, census):
        """RL-190 section 3.4: manifest commit before the stage-1 artifact, the artifact before the row that
        binds the reservation, and the committed bytes are this census. On the registered route the stage-1
        evidence record committed beside it is checked too."""
        artifact = self.row.get("stage1_commit")
        require(self.row.get("stage1_path") == self.stage_name and token(self.row.get("stage1_sha256"), SHA)
                and token(artifact, OID), "invalid stage-1 binding")
        require(artifact not in (self.registration, self.commit) and self.book.ancestor(self.registration, artifact)
                and self.book.ancestor(artifact, self.commit), "stage-1 artifact is out of order")
        # The row may say `stage1_committed` before it names the artifact's commit, never before that commit.
        require(self.unpointed_commit is None or self.book.ancestor(artifact, self.unpointed_commit),
                "the ledger called stage 1 committed before its artifact was")
        require(self.stage_name not in self.book.tree(self.registration),
                "stage 1 already exists at manifest registration")
        raw = self.book.working(self.stage_name, self.commit, self.row["stage1_sha256"])
        require(self.book.blob(artifact, self.stage_name) == raw, "wrong stage-1 artifact bytes")
        require(raw == canonical(census), "stage 1 disagrees with its source snapshot")
        self._check_stage1_event(census)

    def _check_stage1_event(self, census):
        """lm-ctl-01's reader takes the instrument's stage 1 from a ``stage1`` event of the ledger. Where the
        ledger carries one for this look it is the only one, and it says what the row and the census say."""
        events = self.ledger.get("events", [])
        require(type(events) is list, "invalid ledger event list")
        mine = [event for event in events if type(event) is dict and event.get("look_id") == self.look
                and event.get("kind") == "stage1"]
        require(len(mine) <= 1 and all(event == {
            "kind": "stage1", "look_id": self.look, "stage1_sha256": self.row["stage1_sha256"],
            "n_legs": census["counts"]["n_legs"], "manifest_sha256": self.row["sha256"]} for event in mine),
            "the ledger's stage1 event disagrees with the row or the census")

    def stage1_evidence(self, census):
        """What stage 1 commits beside the census (RL-230 sections 1.3 and 2.2 item 4): the five values the
        freeze-2 reader returned, and each span's ID source. Hashes, ids, listed words and item numbers only."""
        require(self.freeze2 is not None and self.provenance is not None, "stage-1 evidence precedes its gates")
        return {"schema": STAGE1_EVIDENCE_SCHEMA, "look_id": self.look, "manifest_sha256": self.row["sha256"],
                "stage1_sha256": digest(canonical(census)), "freeze2": self.freeze2,
                "span_index_sha256": self.input_bindings.get("span_index"),          # the rows, canonically
                "input_record_sha256": self.input_bindings.get("record"), "spans": self.provenance}

    def check_stage1_evidence(self, census):
        """On the registered route, after the gates and before the reservation: the evidence record stage 1
        committed beside the census is the one the ledger row binds. Stage 2 requires its last three freeze-2
        values unchanged and its ``main_commit`` to be stage 1's or a descendant (RL-230 section 2.2 item 4);
        every other member is re-derived and must be equal."""
        artifact, bound = self.row.get("stage1_commit"), self.row.get("stage1_evidence_sha256")
        require(token(bound, SHA), "the ledger row does not bind the stage-1 evidence record")
        raw = self.book.working(self.evidence_name, self.commit, bound)
        require(self.book.blob(artifact, self.evidence_name) == raw, "wrong stage-1 evidence bytes")
        recorded, expected = decode(raw), self.stage1_evidence(census)
        require(type(recorded) is dict and recorded.keys() == expected.keys() and raw == canonical(recorded),
                "malformed stage-1 evidence record")
        then = freeze2_reader.checked(recorded["freeze2"])
        require(all(recorded[name] == expected[name] for name in expected if name != "freeze2"),
                "stage-1 evidence disagrees with its source snapshot")
        require(all(then[name] == self.freeze2[name] for name in freeze2_reader.STABLE),
                "freeze 2 changed after stage 1")
        require(self.book.ancestor(then["main_commit"], self.freeze2["main_commit"]),
                "freeze 2 was read at stage 1 on a main that is not in this main's history")

    @cached_property
    def drop_authorizations(self):
        return _drop_authorizations(self)


# -------------------------------------------------------------------------------------------- pinned code
def _step3_code():
    source = read_exact(CODE_ROOT / STEP3_PATH)
    require(digest(source) == STEP3_SHA256, "pinned step-3 reader has different bytes")
    return compile(source, STEP3_PATH, "exec")


def _load_step3(code):
    module = ModuleType("_lm_inst_01_pinned_step3")
    exec(code, module.__dict__)
    return module


def step3_reader():
    return _load_step3(_step3_code())


def _validate_executables():
    """The manifest pins this file; this file pins the rest of what executes."""
    for path, expected in EXECUTABLE_DEPENDENCIES.items():
        require(digest(read_exact(CODE_ROOT / path)) == expected, "executing dependency differs from its reader inventory")
    return _step3_code()


def loaded_code():
    """Repository files behind the modules this process has imported."""
    paths = set()
    for module in tuple(sys.modules.values()):
        origin = getattr(module, "__file__", None)
        origin = Path(origin).resolve() if origin else None
        if origin is not None and origin.is_file() and origin.is_relative_to(CODE_ROOT):
            paths.add(origin.relative_to(CODE_ROOT).as_posix())
    return paths


def require_pinned_modules():
    """Worker boundary: nothing from this checkout is imported that neither the manifest nor the inventory pins."""
    require(loaded_code() <= {*EXECUTABLE_DEPENDENCIES, *PIN_PATHS.values(), STEP3_PATH},
            "an imported module is outside the pinned inventory")


@cache
def _typed_items():
    """main's typed RUN_STATE item parser, executed from the bytes this file pins."""
    package = "_lm_inst_01_run_state"
    for name in ("gen_current", "run_state_items"):
        path = f"scripts/{name}.py"
        source = read_exact(CODE_ROOT / path)
        require(digest(source) == EXECUTABLE_DEPENDENCIES[path], "typed item parser differs from its pin")
        module = ModuleType(f"{package}.{name}")
        module.__file__, module.__package__ = str(CODE_ROOT / path), package
        sys.modules[module.__name__] = module
        exec(compile(source, path, "exec"), module.__dict__)
    return module


# ------------------------------------------------------------------------------------------------ stage 1: kits
def _kits(snapshot):
    """The three instrument kits, by id and digest, as the manifest, the published commitments and the filler
    registry all name them."""
    required = snapshot.doc(f"{CONTROL}/look-kit-commitments.v2.json")[LOOK]["kit_sha256_by_id"]
    named = snapshot.manifest["kits"]
    require(type(named) is list and all(type(row) is dict and row.keys() == {"kit_id", "sha256"} for row in named)
            and len({row["kit_id"] for row in named}) == len(named)
            and {row["kit_id"]: row["sha256"] for row in named} == required and required.keys() == DECODE_CAPS.keys(),
            "wrong description population")
    registry = snapshot.doc(f"{CONTROL}/filler-kit-registry.json")["kit_sha256_by_id"]
    kits = {}
    for kit_id, bound in required.items():
        require(registry.get(kit_id) == bound, "kit does not match the filler registry")
        path = _kit_path(snapshot, kit_id)
        require(snapshot.hashes.get(path) == bound, "wrong kit bytes")
        kit = snapshot.source(path)
        require(kit["campaign_id"] == kit_id and token(kit["frozen"]["commit"], OID), "wrong kit identity")
        legs = kit["legs"]
        require([leg["leg_id"] for leg in legs] == [f"L{i:03}" for i in range(1, 13)]
                and all(leg["prefill_tokens"] in (256, 2000, 19458) and leg["decode_tokens"] == DECODE_CAPS[kit_id]
                        and (leg["start_band"], leg["g0_shape"]) == ("q600", "own") for leg in legs),
                "wrong nominal kit cells")
        rules = [rule["text"] for rule in kit["inclusion_rules"] if rule["id"] == "block_power_mode"]
        require(len(rules) == 1 and "Automatic (pmset powermode 0)" in rules[0],
                "kit does not require Automatic power mode")
        kits[kit_id] = (kit, bound)
    return kits


def _kit_path(snapshot, kit_id):
    if not snapshot.native:
        return f"kits/{kit_id}.json"
    names = [name for name in snapshot.hashes if name.startswith(f"{CAMPAIGN}/") and Path(name).stem.split(".")[0] == kit_id
             and Path(name).suffix == ".json" and "/looks/" not in name]
    require(len(names) == 1, "native kit path was not uniquely committed")
    return names[0]


# --------------------------------------------------------------------------------------- stage 1: positions
def eligibility_reasons(op, receipt, cap):
    """The seven stage-1 predicates of RL-181 section 2.3, failed ones in RL-193 section 4's lifecycle order.
    A loaded leg is not qualified on the flag alone (RL-192b). Wall time is not one of them (RL-190 section 3.2)."""
    checks = (("incomplete", op["leg_status"] == "complete"),
              ("wrong_mode", receipt["power_mode"] == "Automatic"),
              ("unreleased", op["g0_outcome"] == "released"),
              ("short_hold", any(end - start >= HOLD_NS for start, end in op["quiet_spans_ns"])),
              ("loaded", not op["loaded_flag"]),
              ("short", op["decode_tokens"] == cap),
              ("cap_not_reached", op["decode_cap_reached"]))
    return [reason for reason, passed in checks if not passed]


def _typed_receipt(snapshot, receipt_path, raw):
    """The typed receipt of the bytes ``raw``. A pin-A span receipt (RL-233 section 1) is projected by
    ``description_pin_a`` with the attempt of its index row; with ``inputs`` in the manifest nothing else is
    admitted. A manifest with no ``inputs``, which only a synthetic book has, holds the typed record itself."""
    record = decode(raw, parse_float=Decimal)
    require(type(record) is dict, "malformed operational record")
    if not snapshot.pin_a_records and record.get("schema") != pin_a.RECEIPT_SCHEMA:
        return record
    require(snapshot.span_index is not None, f"{receipt_path}: a pin-A receipt takes its attempt from the span "
            "index, and the manifest pins no input record that holds one (RL-233 section 1.6)")
    span = snapshot.span_index.for_directory(relative(receipt_path).parent.name)["attempt_id"]
    typed = pin_a.receipt(record, span=span, attempt=spans.attempt_number(span))
    # RL-233 section 1.3: with no fresh soak the span refuses, whether the census reads it as a member's
    # receipt, a drop witness, or an empty close from the index.
    require(typed["fresh_soak"] is True, f"{span}: pin-A record member steps soak, soak_reference: no fresh soak "
            "for the issued span (RL-233 section 1.3)")
    return typed


def _span_identity(snapshot, receipt_path, receipt, raw, kit, kit_sha):
    """(span ID, its source, the attempt) of the span whose receipt is at ``receipt_path``.

    With the span index of the input record (RL-230 section 1.3, RL-233 section 1.6: the only source on the
    registered route) the span ID is the attempt ID of the one index row this receipt meets on all seven rows of
    the match; ``issued_item`` is the source. A receipt that carries its own ``span_id`` must then carry that same
    ID. With no index, which only a synthetic book of the acceptance suite has, the receipt's own field answers.
    A span no source answers is refused by name: order, path or the nearest item in time never stands in
    (RL-200a section 2).
    """
    directory = relative(receipt_path).parent.name
    own = receipt.get("span_id")
    require(own is None or (type(own) is str and bool(own)), f"{receipt_path}: invalid receipt span ID")
    if snapshot.span_index is None:
        require(own is not None, f"{receipt_path}: no admitted source gives this span an ID (RL-230 section 1.3: "
                "the receipt has no span_id and the manifest pins no span index)")
        return own, spans.SOURCE_RECEIPT, receipt.get("attempt")
    row = snapshot.span_index.for_directory(directory)
    span_id, attempt = spans.match_span(
        row, directory=directory, receipt=receipt, kit_sha256=kit_sha, kit_pin=kit["frozen"]["commit"],
        receipt_sha256=digest(raw), pinned=snapshot.input_checks.get(directory))
    require(own in (None, span_id) and receipt.get("attempt", attempt) == attempt,
            f"{span_id}: the receipt carries another span ID or attempt than the item that issued it")
    return span_id, spans.SOURCE_INDEX, attempt


def _span_provenance(snapshot, span_id, span_source, path, raw, receipt, sampled):
    """One span's row of the stage-1 evidence: the receipt stage 1 authenticated, by path and digest, with its
    issued roster. With a span index it also names the two items of the index row the receipt matched and the
    receipt's batch windows, which is what the lead compares with the input record's projection span by span
    (RL-233 section 1.6)."""
    provenance = {"span_id_source": span_source, "receipt": path, "receipt_sha256": digest(raw),
                  "legs": list(receipt["legs"]), "row7_sample": sampled}
    if snapshot.span_index is not None:
        row = snapshot.span_index.rows[span_id]
        require(all(type(window) is str and pin_a.WINDOW.fullmatch(window) for window in receipt["batch_windows"]),
                f"{span_id}: a batch window is not HH:MM-HH:MM")
        provenance.update(issue_item=row["issue_item"]["number"], check_item=row["check_item"]["number"],
                          batch_windows=list(receipt["batch_windows"]))
    return provenance


def _wall(op, kit):
    """RL-190 section 3.2: ``over_time_budget`` is the leg's wall time against its own planner allowance, which
    the kit's ``leg_budget_s`` bounds from above. It is recorded and judges nothing."""
    require({"wall_s", "leg_budget_s", "over_time_budget"} <= op.keys(), "missing operational wall evidence")
    wall, budget, ceiling = op["wall_s"], op["leg_budget_s"], kit["span_template"]["leg_budget_s"]
    require((type(wall) is int or (type(wall) is Decimal and wall.is_finite())) and wall >= 0,
            "invalid operational wall time")
    require(integer(ceiling, 1) and integer(budget, 1) and budget <= ceiling, "invalid operational leg budget")
    require(op["over_time_budget"] is (wall > budget), "incorrect operational over-time flag")
    return wall > budget


def _member(snapshot, references, kit, kit_sha):
    """A position with a member bundle: never dropped, never re-run (RL-169a); its disposition and its detail.

    Every reference's role and path is settled before the first record is opened: the paths follow from the
    receipt's own, so a reference cannot bring a file of another kind into an operational role.
    """
    indexed = snapshot.span_index is not None
    key = references["key"]
    kit_id, leg_id = key.split("/")
    require(type(references.get("receipt")) is str, "invalid position source inventory")
    prefix = relative(spans.role_path("receipt", references["receipt"])).parent.as_posix()
    directory = prefix.removeprefix("ops/")
    desk, sampled = DESK_RECORDS, False
    if snapshot.pin_a_records:
        # RL-234 section 7.2: under ``inputs`` the row-7 carrier is the input record's ``row7`` member, checked
        # once where the snapshot binds it. The ``ops/<dir>/<role>.json`` projections are not on this route:
        # nothing writes them. The evidence still says which spans the sample names.
        require(indexed and snapshot.row7_sample is not None,
                "inputs name no row-7 sample: the input record's row7 member cannot be checked (RL-234 section 7.2)")
        desk = ()
        sampled = snapshot.span_index.for_directory(directory)["attempt_id"] in snapshot.row7_sample
    expected = {"leg_record": f"{prefix}/legs/{leg_id}/leg_record.json", **{role: f"{prefix}/{role}.json" for role in desk}}
    if not indexed:
        expected["issue"] = f"{prefix}/issue.json"      # with an index, its row is the typed issue record
    require(references.keys() == {"key", "receipt", *expected}, "invalid position source inventory")
    for role, path in expected.items():
        require(references[role] == spans.role_path(role, path), f"{role}: position is not physically bound to its receipt")

    raw = snapshot.operational_bytes("receipt", references["receipt"])
    receipt = _typed_receipt(snapshot, references["receipt"], raw)
    span_id, span_source, attempt = _span_identity(snapshot, references["receipt"], receipt, raw, kit, kit_sha)
    op = snapshot.operational("leg_record", references["leg_record"], parse_float=Decimal)
    require(type(op) is dict, "malformed operational record")
    native = "leg_rows" in receipt
    if native:
        # Pin A reads the power mode per leg, at the episode's start, so the typed receipt a leg is judged
        # against carries that leg's own (RL-233 section 1.3).
        op = pin_a.leg(op, receipt["leg_rows"].get(leg_id), leg_id, span=span_id)
        receipt = dict(receipt, power_mode=op["power_mode"])
    roster = receipt.get("legs")
    # RL-190 section 3.4 test 1: the receipt asserts its kit's sha256, and that digest is the manifest's.
    require(receipt.get("closed") is True and receipt.get("kit_id") == kit_id and receipt.get("kit_sha256") == kit_sha
            and integer(attempt, 1) and receipt.get("runner_pin") == kit["frozen"]["commit"]
            and type(roster) is list and 1 <= len(roster) <= 3 and all(token(leg, LEG) for leg in roster)
            and len(set(roster)) == len(roster) and leg_id in roster, "receipt does not close its issued roster")
    if not indexed:
        require(snapshot.operational("issue", references["issue"])
                == {**{field: receipt.get(field) for field in SPAN_FIELDS}, "span_id": span_id},
                "receipt does not close its issued roster")
        require(snapshot.input_spans is None or prefix == f"ops/{span_id}",
                "operational projection has the wrong pinned span path")
    require(receipt.get("fresh_soak") is True, "no fresh soak for the issued span")
    require(op.get("leg_id") == leg_id, "position is not physically bound to its issue")
    for role in desk:
        # A desk record is the lead's projection of row-7 evidence, never a file of the span's offload.
        evidence = snapshot.operational(role, references[role], check_pinned=not indexed)
        require(type(evidence) is dict and evidence.get("span_id") == span_id and type(evidence.get("attempt")) is int
                and evidence["attempt"] == attempt and evidence.get("record") == role and evidence.get("passed") is True,
                "desk evidence does not prove this attempt")
    require(type(op["decode_cap_reached"]) is bool and type(op["loaded_flag"]) is bool and integer(op["decode_tokens"])
            and (op["prefill_tokens"] is None or integer(op["prefill_tokens"])) and type(op["quiet_spans_ns"]) is list
            and all(type(span) is list and len(span) == 2 and all(integer(t) for t in span) and span[0] <= span[1]
                    for span in op["quiet_spans_ns"]), "malformed operational count or stamp")
    require(type(op["leg_status"]) is str and type(op["g0_outcome"]) is str and type(receipt["power_mode"]) is str,
            "invalid operational disposition input")
    plan = kit["legs"][int(leg_id[1:]) - 1]
    reasons = eligibility_reasons(op, receipt, plan["decode_tokens"])
    # RL-233 section 1.4: a leg this table qualifies that the runner's own summary did not admit is a
    # contradiction between two records of one leg. The span refuses, and no leg of it gets a disposition.
    require(not native or reasons or op["runner_admitted"] is True,
            f"{span_id}: pin-A record member {leg_id} summary.admitted: not true on a leg the table qualifies")
    # RL-200a section 1: the index is the leg's place in the receipt's ordered roster, whose first leg captured
    # the span's reference.
    require(op.get("reference_source_leg_id", roster[0]) == roster[0], "reference differs from the issued span order")
    position = {"disposition": f"not_qualified:{reasons[0]}" if reasons else "qualified", "reasons": reasons,
                "loaded_flag": op["loaded_flag"], "receipt": references["receipt"], "span_id": span_id,
                "attempt": attempt, "span_leg_index": roster.index(leg_id), "over_time_budget": _wall(op, kit)}
    provenance = _span_provenance(snapshot, span_id, span_source, references["receipt"], raw, receipt, sampled)
    # RL-233 section 1.5: a leg that is not complete realised a decode of 0, whatever count its record carries.
    # The copied count stays in ``op``, where the predicates above read it.
    realised = op["decode_tokens"] if op["leg_status"] == "complete" else 0
    row = {"nominal_prefill_tokens": plan["prefill_tokens"], "realised_decode_tokens": realised,
           "span_id_source": span_source, "span_directory": directory, "provenance": provenance}
    return position, (op, receipt, None, None, row)


def _drop_authorizations(snapshot):
    """Per active typed lead item of RUN_STATE.md at the binding commit: the prose lines it carries."""
    items = _typed_items()
    text = snapshot.read("RUN_STATE.md").decode("utf-8")
    if single := SINGLE_TYPED_ITEM.fullmatch(text):
        # A projected single item: the same heading, typed header and declaration as in the full document.
        number = int(single["heading"].split(".", 1)[0])
        header = items.canonical(decode(single["header"].encode("utf-8")))
        text = (f"{items.TOP_MARKER_PREFIX} projected item -->\n{single['heading']}\n\n```item\n{header}\n```\n\n"
                f"{single['body']}\n<!-- RUN_STATE LEGACY ITEMS below: prose, not typed; cutover {number} -->\n")
    parsed = items.parse(text)
    require(not items.validate(parsed), "invalid typed drop item document")
    as_of = int(snapshot.book.git("show", "-s", "--format=%ct", snapshot.commit))
    status = items.derive(parsed, as_of)
    active = {item.line: item.number for item in parsed.items
              if item.header["owner"] == "lead" and item.header["issued_epoch_s"] <= as_of
              and status[item.number] in ("ISSUED", "CLOSED")}
    statements, current = defaultdict(set), None
    for line in items._scan(text):
        if line.kind == "legacy":
            break
        if line.kind == "heading":
            current = active.get(line.number)
        elif current is not None and line.kind == "prose":
            statements[current].add(line.text)
    return statements


def _drop_witness(snapshot, key, role, path, kit_id, kit, kit_sha):
    payload = snapshot.operational_bytes(f"drop_{role}", path, check_pinned=role == "receipt")
    if role == "receipt":
        witness = _typed_receipt(snapshot, path, payload)
    else:
        witness = decode(payload, parse_float=Decimal)
        require(type(witness) is dict, "invalid terminal drop witness")
    unrun = witness.get("unrun")
    require(type(unrun) is list and all(token(item, POSITION_KEY) for item in unrun) and len(set(unrun)) == len(unrun)
            and key in unrun, "drop witness does not establish this position as unrun")
    members = None
    if role == "receipt":
        members = witness.get("member_legs")
        require(witness.get("closed") is True and witness.get("kit_id") == kit_id and witness.get("kit_sha256") == kit_sha
                and type(members) is list and all(token(leg, LEG) for leg in members) and len(set(members)) == len(members)
                and all(item.startswith(kit_id + "/") and item.rsplit("/", 1)[1] not in members for item in unrun),
                "drop witness is not a closed span for the committed kit")
        span_id, _, _ = _span_identity(snapshot, path, witness, payload, kit, kit_sha)
        witness = dict(witness, span_id=span_id)
        if snapshot.input_spans is not None:
            require(witness.get("runner_pin") == kit["frozen"]["commit"]
                    and path == f"ops/{relative(path).parent.name}/runner_receipt.json"
                    and (snapshot.span_index is not None or relative(path).parent.name == span_id),
                    "closed span drop witness is not the pinned span's receipt")
    else:
        require(witness.get("final") is True and type(witness.get("queue_id")) is str and bool(witness["queue_id"]),
                "drop witness is not a final queue record")
    # Only the frozen fixture route takes an empty close from a drop witness. The registered route has an index.
    empty_close = (path, witness) if snapshot.span_index is None and role == "receipt" and not members else None
    return digest(payload), empty_close


def _dropped(snapshot, row, kit_id, kit, kit_sha):
    """RL-190 section 3.1: no member bundle exists and none will. The lead's typed item names the position and
    each witness (the receipt of the span that ended without it, or the final queue record showing it unrun).
    The declaration's path, and each witness's, is one its role may have before any of them is opened."""
    require(row.keys() == {"key", "drop"} and row["drop"] == f"drops/{row['key']}.json",
            "invalid terminal drop roster row")
    declaration = snapshot.doc(spans.role_path("drop", row["drop"]))
    require(type(declaration) is dict, "invalid terminal drop declaration")
    reason = declaration.get("reason")
    primary = DROP_WITNESSES.get(reason) if type(reason) is str else None
    fields = {"key", "status", "reason", "authority", "typed_item_ref"}
    roles = declaration.keys() - fields
    require(fields <= declaration.keys() and primary in roles and roles <= set(DROP_WITNESSES.values())
            and declaration["key"] == row["key"] and declaration["status"] == "dropped"
            and declaration["authority"] == "lead", "unproven terminal drop")
    require(len({declaration[role] for role in roles}) == len(roles), "repeated drop witness")
    for role in roles:
        spans.role_path(f"drop_{role}", declaration[role])
    reference = declaration["typed_item_ref"]
    require(type(reference) is dict and reference.keys() == {"path", "number"} and reference["path"] == "RUN_STATE.md"
            and integer(reference["number"], 1), "invalid terminal drop item reference")
    authorized = snapshot.drop_authorizations.get(reference["number"], ())
    disposition, empty_close = f"dropped:{reason}", None
    for role in sorted(roles):
        sha, closed = _drop_witness(snapshot, row["key"], role, declaration[role], kit_id, kit, kit_sha)
        require(f"The lead declares {row['key']} {disposition}. No member exists or will exist. "
                f"Evidence {declaration[role]} sha256={sha}." in authorized,
                "typed lead item does not authorize this exact drop and witness")
        empty_close = closed or empty_close
    return {"disposition": disposition, "loaded_flag": None, "drop": row["drop"]}, empty_close


def _account_unrun(positions, unrun):
    """Every issued position a span's receipt has no row for is terminal through an authorized drop.

    ``unrun`` is, per span, the position keys of the roster legs its receipt has no row for. Such a leg
    has no record to read as a member, so its position can only have reached ``positions`` as a drop the lead's
    typed item authorizes; this states that, by span and position, where the bundle is reconciled."""
    for span_id, keys in unrun.items():
        for key in keys:
            require(key in positions and positions[key]["disposition"].startswith("dropped:"),
                    f"{span_id}: issued position {key} has no receipt row and no authorized drop")


def _indexed_empty_closes(snapshot, kits, issued, positions):
    """Resolve the pinned receipts of indexed spans that have no roster member.

    RL-190 section 3.1 lets a final queue witness every drop in a span. Its empty receipt still owes a
    fresh soak, the RL-230 index match and a row of RL-233 stage-1 evidence.
    """
    member_paths = {path for _, path, _ in issued.values()}
    empty_closes = {}
    for directory in snapshot.input_checks:
        path = f"ops/{directory}/runner_receipt.json"
        if path in member_paths:
            continue
        row = next((row for attempt, row in snapshot.span_index.rows.items()
                    if spans.directory_fits(directory, attempt)), None)
        if row is None:
            continue  # Reconciliation still rejects unindexed bundles of an admitted kit.
        raw = snapshot.operational_bytes("receipt", path)
        receipt = _typed_receipt(snapshot, path, raw)
        kit, kit_sha = kits[row["kit_id"]]
        span, source, _ = _span_identity(snapshot, path, receipt, raw, kit, kit_sha)
        require(receipt["closed"] and not receipt["member_legs"], f"{span}: indexed receipt is not an empty close")
        _account_unrun(positions, {span: receipt["unrun"]})
        sampled = snapshot.row7_sample is not None and span in snapshot.row7_sample
        provenance = _span_provenance(snapshot, span, source, path, raw, receipt, sampled)
        empty_closes[path] = dict(receipt, span_id=span, provenance=provenance)
    return empty_closes


def _reconcile_bundles(snapshot, kits, issued, empty_closes):
    """The closed operational tree against the roster: a bundle the roster does not name, for one of the three
    kits, is a concealed member or a second attempt, and refuses. With a span index its rows and the tree's
    receipts are one to one (RL-230 section 1.3): no row without its receipt, no receipt without its row."""
    indexed = snapshot.span_index is not None
    identity_files = ("runner_receipt.json",) if indexed else ("issue.json", "runner_receipt.json")
    receipts = {path: members for _, path, members in issued.values()}
    bundles = defaultdict(set)
    for name in snapshot.book.tree(snapshot.receipts):
        parts = name.split("/")
        if parts[0] != "ops":
            continue
        if len(parts) >= 3 and parts[-1] in ("issue.json", "runner_receipt.json"):
            bundles["/".join(parts[:-1])].add(parts[-1])
        if len(parts) >= 5 and parts[-3] == "legs" and parts[-1] == "leg_record.json":
            bundles["/".join(parts[:-3])].add("/".join(parts[-3:]))
    for prefix, entries in bundles.items():
        receipt = f"{prefix}/runner_receipt.json"
        if receipt in receipts:
            require(receipt not in empty_closes, "member receipt also claims an empty span")
            require(entries == {*identity_files, *(f"legs/{leg}/leg_record.json" for leg in receipts[receipt])},
                    "operational bundle differs from its issued roster")
        elif receipt in empty_closes:
            require(entries <= set(identity_files), "closed empty span has a concealed member")
            if "issue.json" in entries:
                issue = snapshot.operational("issue", f"{prefix}/issue.json")
                require(all(issue[field] == empty_closes[receipt][field] for field in ("kit_id", "kit_sha256", "span_id")),
                        "empty span close differs from its issue")
        else:
            identities = [entry for entry in ("issue.json", "runner_receipt.json") if entry in entries]
            require(bool(identities), "operational member bundle has no source identity")
            for entry in identities:
                # Under pins the identity passes its Check-time hash before it is decoded, like a roster file.
                role = "issue" if entry == "issue.json" else "receipt"
                identity = (snapshot.operational(role, f"{prefix}/{entry}") if snapshot.input_files is not None
                            else decode(snapshot.book.blob(snapshot.receipts, spans.role_path(role, f"{prefix}/{entry}"))))
                named = (pin_a.kit_id(identity, span=prefix) if role == "receipt" and snapshot.pin_a_records
                         else identity["kit_id"])
                require(named not in kits, "unlisted operational bundle for admitted kit")
    if indexed:
        matched = {span_id for _, span_id in issued} | {witness["span_id"] for witness in empty_closes.values()}
        absent = sorted(snapshot.span_index.rows.keys() - matched)
        require(not absent, f"{absent[0] if absent else ''}: span index row has no receipt in the closed collection "
                f"({len(absent)} such rows)")


def census(snapshot):
    """(the stage-1 document, {key: detail} of the qualified legs). Energy-blind: operational records only."""
    rows = snapshot.roster["rows"]
    require(type(rows) is list and all(type(row) is dict and type(row.get("key")) is str for row in rows),
            "malformed commitment roster")
    kits = _kits(snapshot)
    indexed = snapshot.span_index is not None
    positions, details, issued, legs_of, empty_closes, unrun = {}, {}, {}, defaultdict(set), {}, {}
    by_kit = {kit_id: {"qualified": 0, "not_qualified": 0, "dropped": 0, "reasons": {"not_qualified": {}, "dropped": {}}}
              for kit_id in kits}
    for row in sorted(rows, key=lambda entry: entry["key"]):
        key = row["key"]
        require(key not in positions and token(key, POSITION_KEY), "duplicate, malformed or unregistered position")
        kit_id, leg_id = key.split("/")
        kit, kit_sha = kits[kit_id]
        if "drop" in row:
            position, empty_close = _dropped(snapshot, row, kit_id, kit, kit_sha)
            if empty_close is not None:
                empty_closes[empty_close[0]] = empty_close[1]
        else:
            # RL-230 section 1.3: stage 1 refuses a roster leg with no index row.
            require(not indexed or (kit_id, leg_id) in snapshot.span_index.legs,
                    f"{key}: the roster leg has no span index row")
            position, details[key] = _member(snapshot, row, kit, kit_sha)
            identity, receipt = (kit_id, position["span_id"]), details[key][1]
            # Pin A can close a span between legs: its receipt then has a row for each leg that ran and none
            # for the rest of its roster. The snapshot's members and the span's bundle are reconciled against
            # the legs that have a row; the rest are accounted for below. The roster itself stays whole, in the
            # receipt and in the evidence, and gives each leg its index (RL-200a section 1).
            native = "leg_rows" in receipt
            binding = (position["attempt"], position["receipt"],
                       tuple(receipt["member_legs"] if native else receipt["legs"]))
            require(issued.setdefault(identity, binding) == binding, "conflicting span attempts")
            legs_of[identity].add(leg_id)
            unrun[position["span_id"]] = receipt["unrun"] if native else ()
        positions[key] = position
        category, _, reason = position["disposition"].partition(":")
        by_kit[kit_id][category] += 1
        if reason:
            by_kit[kit_id]["reasons"][category][reason] = by_kit[kit_id]["reasons"][category].get(reason, 0) + 1
    if indexed:
        empty_closes = _indexed_empty_closes(snapshot, kits, issued, positions)
    # RL-190 section 3.1 and register row 3: all 36 positions are terminal; none is pending or silently absent.
    require(len(positions) == POSITIONS, "instrument population is not terminal")
    require(all(legs_of[identity] == set(binding[2]) for identity, binding in issued.items()),
            "receipt names positions absent from the snapshot")
    _account_unrun(positions, unrun)
    _reconcile_bundles(snapshot, kits, issued, empty_closes)
    if snapshot.input_spans is not None:
        # The Check-time pins are the spans of this roster, each on its own runner: by receipt directory.
        runners = {}
        for path, receipt in (*((detail[4]["provenance"]["receipt"], detail[1]) for detail in details.values()),
                              *empty_closes.items()):
            directory = relative(path).parent.name
            require(runners.setdefault(directory, receipt["runner_pin"]) == receipt["runner_pin"],
                    "conflicting Check-time runner for one span")
        require(runners == snapshot.input_spans, "Check-time pins differ from the issued span roster")
    provenance = {}
    for key, detail in details.items():
        span = positions[key]["span_id"]
        require(provenance.setdefault(span, detail[4]["provenance"]) == detail[4]["provenance"],
                "one span has two receipts")
    require(snapshot.row7_sample is None or snapshot.row7_sample <= provenance.keys(),
            "the row-7 sample names a span with no member on the roster")
    if indexed:
        # RL-233 section 1.6: the lead compares this evidence with the input record's projection span by span,
        # so it has a row for every receipt the census authenticated: a span that closed with no member too.
        for witness in empty_closes.values():
            require(provenance.setdefault(witness["span_id"], witness["provenance"]) == witness["provenance"],
                    "one span has two receipts")
        require(provenance.keys() == snapshot.span_index.rows.keys(),
                "stage-1 evidence does not cover the span index, row for row")
    snapshot.provenance, snapshot.positions = dict(sorted(provenance.items())), positions
    qualified = {key: detail for key, detail in details.items() if positions[key]["disposition"] == "qualified"}
    document = {"look_id": snapshot.look,
                "source_snapshot": {"receipt_commit": snapshot.receipts,
                                    "input_hashes_sha256": digest(canonical(snapshot.hashes))},
                "counts": {"n_legs": len(qualified)}, "positions": positions, "by_kit": by_kit}
    return document, qualified


# ------------------------------------------------------------------------------------------------------ gates
def freeze2_authority(snapshot):
    """The ONE freeze-2 read (RL-230 section 2.2): the audited row-scoped reader, run unchanged from a clean
    export of its pinned commit against current main, with the coefficient digest this look's manifest pins.
    Returns the reader's five values. Tests replace this function, never the path that calls it, as RL-184 ruled
    for the host. There is no second reader and no fallback: no file of the look's own tree is consulted."""
    return freeze2_reader.audited_freeze2(snapshot.book.root, snapshot.manifest["freeze2"].get("coefficients_sha256"))


def verify_freeze2(snapshot):
    """Freeze 2 is in effect on the main this book authenticated; stage 1 and the reservation each call this
    (RL-190 section 3.5). The five returned values are kept for stage 1's evidence and stage 2's comparison."""
    require(snapshot.manifest["freeze2"]["look_id"] == freeze2_reader.INTERIM, "wrong freeze-2 look")
    evidence = freeze2_reader.checked(freeze2_authority(snapshot),
                                      snapshot.manifest["freeze2"].get("coefficients_sha256"))
    # An older or a newer main than the one whose ledger row this run read is another book: start again.
    require(evidence["main_commit"] == snapshot.book.head, "freeze 2 was read on a main this run did not authenticate")
    require(snapshot.freeze2 in (None, evidence), "freeze 2 changed during this run")
    snapshot.freeze2 = evidence
    return evidence


def _verify_cold_pass(snapshot, positions):
    """RL-190 sections 3.1 and 3.5: one named ruling passes this exact manifest and lists the dropped and the
    not-qualified positions separately, by id and reason. The census must be the population that ruling passed."""
    cold = snapshot.doc(AUTHORITY["cold"])
    require(cold["look_id"] == snapshot.look and cold["manifest_sha256"] == snapshot.row["sha256"]
            and cold["passed"] is True, "missing exact-manifest cold pass")
    lists = {"dropped": {}, "not_qualified": {}}
    for key, position in positions.items():
        category, _, reason = position["disposition"].partition(":")
        if category != "qualified":
            lists[category][key] = reason
    for name, expected in lists.items():
        if name in cold or snapshot.native:
            require(type(cold.get(name)) is dict and cold[name] == expected,
                    f"the cold pass lists other {name} positions than this census")
    if snapshot.native:
        bindings = cold.get("bindings")
        require(token(cold.get("ruling"), RULING), "the cold pass names no ruling")
        require(type(bindings) is dict and bindings.get("manifest_sha256") == snapshot.row["sha256"]
                and bindings.get("input_record_sha256") == snapshot.input_bindings["record"],
                "the cold pass does not bind this manifest and its input record")


def verify_gates(snapshot, qualified):
    """Every gate that governs the reservation; returns each qualified leg's scoring paths, unopened."""
    if snapshot.native:
        snapshot.require_registered_bindings()
    positions = snapshot.positions if snapshot.positions is not None else census(snapshot)[0]["positions"]
    _verify_cold_pass(snapshot, positions)
    verify_freeze2(snapshot)
    for name in ("first_native", "piece1"):
        gate = snapshot.doc(AUTHORITY[name])
        require(gate["gate"] == ("native" if name == "first_native" else name) and gate["passed"] is True,
                "hand-read gate pending")
    return scoring_sources(snapshot, qualified)


def scoring_sources(snapshot, qualified):
    """Each qualified leg's scoring paths, unopened: every one is a line of the copy attestation, and under
    ``inputs`` equal to its Check-time pin.

    Under ``inputs`` (RL-234 section 2) a leg's files are pin A's: the members of its run bundle, below its span's
    directory, and the meter streams its span's receipt lists, each by the sha256 the receipt gives it. With no
    ``inputs`` they are the three value files of the acceptance suite's fixtures."""
    attestation = snapshot.copy
    require(attestation["verified"] is True and attestation["receipt_commit"] == snapshot.receipts
            and attestation["execution_host"] == snapshot.row["execution_host"],
            "copy verification does not bind this snapshot and host")
    entries = attestation["files"]
    for name, sha in entries.items():
        relative(name)
        require(token(sha, SHA), "malformed copy attestation entry")

    def attested(name, receipt_sha=None):
        require(name in entries, f"copy verification omits a per-leg input: {name}")
        if snapshot.input_files is not None:
            pin = snapshot.input_files.get(name)
            require(pin is not None and pin["sha256"] == entries[name],
                    "copy verification differs from the Check-time input pin")
            require(receipt_sha in (None, pin["sha256"]), "a meter stream differs from the sha256 its receipt lists")
        return exact_file(snapshot.copy_root / relative(name))

    sources = {}
    for key, detail in qualified.items():
        if not snapshot.pin_a_records:
            sources[key] = {filename: attested(f"{key}/{filename}") for filename in VALUE_FILES}
            continue
        # The span's directory is the one the census took from the receipt's own path.
        directory = detail[4]["span_directory"]
        bundle = f"{directory}/{pin_a.bundle_directory(detail[0], key)}"
        streams = pin_a.meter_streams(detail[1], span=directory)
        sources[key] = {"bundle": {member: attested(f"{bundle}/{member}") for member in pin_a.BUNDLE_MEMBERS},
                        "streams": {path: attested(f"{directory}/{path}", sha) for path, sha in streams}}
    return sources


def native_intake():
    """The native intake and the pinned-input reader, imported where a stage needs them: stage 1 parses no value
    file and loads neither. The worker calls this and then checks its imports against the inventory before any
    file of a leg is opened."""
    from . import description_native as native
    from .description_inputs import PinnedInput
    return native, PinnedInput


def native_legs(snapshot, sources, qualified):
    """Under ``inputs``: the qualified legs as native intake objects, span by span, over inputs that serve only
    the bytes their pins verify (RL-194a item 5). A span's streams are shared by its legs. Nothing is opened."""
    native, PinnedInput = native_intake()

    def pinned(path):
        return PinnedInput(path, snapshot.input_files[path.relative_to(snapshot.copy_root).as_posix()])

    by_span = {}
    for key, detail in qualified.items():
        legs, streams = by_span.setdefault(detail[4]["span_directory"], ([], {}))
        for name, path in sources[key]["streams"].items():
            if name not in streams:
                streams[name] = native.Stream(name, pinned(path))
        legs.append(native.Leg(key, detail, {member: pinned(path) for member, path in sources[key]["bundle"].items()},
                               [streams[name] for name in sources[key]["streams"]]))
    return [legs for legs, _ in by_span.values()]


# ---------------------------------------------------------------------------------------------------- stage 2
def score(snapshot, sources, qualified, mark_read):
    """The four custody tables, keyed by position. The only function that opens a scoring file."""
    tables = {name.removesuffix(".json"): {} for name in CUSTODY_NAMES if name.endswith(".json")}
    pinned = _load_step3(snapshot.step3_code) if qualified else None
    if snapshot.pin_a_records:
        for legs in native_legs(snapshot, sources, qualified):
            mark_read()
            # RL-234 section 4: every leg of the span has its ledger, from stamps alone, before any value of the
            # span's shared stream is converted.
            for leg in legs:
                leg.stamps()
            for leg in legs:
                for name, value in leg.values(mark_read, pinned).items():
                    tables[name][leg.key] = value
        return printed({name: {key: table[key] for key in qualified} for name, table in tables.items()})
    for key, detail in qualified.items():
        paths = sources[key]
        mark_read()
        with paths["support.json"].open("rb") as stream:
            support, sensors = _support_metadata(stream)
            signal = Signals(support, paths, mark_read, pinned, sensor_source=(stream, sensors) if sensors else None)
            for name, value in prints.leg_values(signal, detail).items():
                tables[name][key] = value
    return printed(tables)


def stamps_pass(snapshot, sources, qualified):
    """RL-234 section 6: stage 2's own stamps phase, the same functions on the same pinned bytes, on every leg
    stage 1 qualifies, before the reservation. Returns the one private record: per leg ``readable`` or the first
    refusal's site, ``meter_present`` and ``meter_clean``, and the anchor's ``status`` and
    ``trace_fallback_method``. It carries no stamp and no sample count, and stage 2 does not read it."""
    require(snapshot.pin_a_records, "the stamps-only pass reads pin A's files, and the manifest pins no inputs")
    require("record" in snapshot.input_bindings, "the stamps-only pass requires a pinned input record")
    native, _ = native_intake()
    legs, sites = {}, {}
    for span in native_legs(snapshot, sources, qualified):
        for leg in span:
            site = None
            try:
                leg.stamps()
                if leg.ledger_mismatch:
                    site = "consumer.ledger_mismatch"       # section 4: a count above zero comes back
            except native.NativeRefusal as refusal:
                site = refusal.site
            legs[leg.key] = {"readable": site is None, "site": site, **leg.facts}
            if site is not None:
                sites[site] = sites.get(site, 0) + 1
    counts = {"legs": len(legs), "readable": len(legs) - sum(sites.values()), "sites": dict(sorted(sites.items()))}
    for fact in ("meter_present", "meter_clean", "anchor_status", "trace_fallback_method"):
        # JSON object keys are strings. Use the JSON literals for booleans and unavailable facts.
        values = (entry[fact] for entry in legs.values())
        counts[fact] = dict(Counter(value if type(value) is str else json.dumps(value) for value in values))
    return {"schema": STAMPS_PASS_SCHEMA, "look_id": snapshot.look, "manifest_sha256": snapshot.row["sha256"],
            "input_record_sha256": snapshot.input_bindings["record"],
            "positions_sha256": digest(canonical(snapshot.positions)),
            "counts": counts, "legs": {key: legs[key] for key in qualified}}


def interval_ledger_mismatches(tables):
    return sum(row == missing(INTERVAL_LEDGER_MISMATCH) for row in tables["hold"].values())


# What executes besides the manifest's eight code pins and the step-3 loader. `tests/contracts/description_looks`
# checks every digest and that a worker process imports nothing else from this checkout.
EXECUTABLE_DEPENDENCIES = {
    "joulewise/__init__.py":
        "df98d6ea46fd21ec24bb8fc4c208e4e01f5167e6c7f2af36490781779d5710cc",
    "joulewise/adapters/__init__.py":
        "ccc3710fba6346c4e61e7610cab91de92de68c74d09d66b590ff51aa7a3a9db5",
    "joulewise/adapters/local_transport.py":
        "e371c9cc048eaa85b4b6d9d1f17347afe14aee66933ad506ccaab90b7f28560a",
    "joulewise/adapters/mock_runtime.py":
        "2180340a78dd6869521d7808c2fb57886408ee46f751ce29fe8604af0b78f3f1",
    "joulewise/adapters/mock_spec_runtime.py":
        "0b7dd1ffa6c0038ae4197d5ab9f62f117b0cd909fe6bab81f5fa1a460ae9dd04",
    "joulewise/adapters/mock_telemetry.py":
        "647e58b8397068887051244f31b5427f27f420c69950da47826bd3294590262a",
    "joulewise/adapters/powermetrics.py":
        "70f47086b2445e88d0cb25ed2d47751dfd99843d0cf1e149f2fe630c5116e5e4",
    "joulewise/adapters/suite_control.py":
        "7beb52f73346bdc1614227c7bb2e89f96846bd58c6a1f90e1831157e4157064b",
    "joulewise/aggregate.py":
        "16cbe1a91a4b9e6cf85dd324ff49eabbc46887d8704b23f270be44e9a3a95d7e",
    "joulewise/align/__init__.py":
        "f3294b63711afd38e8835adc151743e9a79e9789a316405e7bdabe7832b0f5a2",
    "joulewise/align/apple/__init__.py":
        "f3a57f373cf1112684248c0335b71a4eb62a5c11a751e06e7c38d297b686eb4f",
    "joulewise/align/apple/sampler.py":
        "988e335f81613f19de904c29a83a073ebbfdaf2a4f213f05f218fa3ff2a4a233",
    "joulewise/align/records.py":
        "d5b8f8583716ba5419c0c84710ffec30735128a31b056830767dca6d13cccf93",
    "joulewise/analysis_run_cache.py":
        "6eb99fe2f621fc4741ebd5e8063d9444499ec315b88d74c8bc716dec2ba60de7",
    "joulewise/arm_readiness.py":
        "235ea8d0e970deacda44a081a917e1e874007ef0e68d5ec31c1b94a228f3496a",
    "joulewise/authentication_io.py":
        "5a959cfe09b932bb043945b95e939cac56b23febf519cc9f08dce780f336c492",
    "joulewise/axi_decode_config.py":
        "fab53ea66a636458bb8c36f0c5f5f3f014478db8351e246746c9b6bc7c62dd93",
    "joulewise/bundle.py":
        "871d71c71082fc01da6534c82095ce8932a1caa31202c82fd72837be0d9ef1d8",
    "joulewise/bundle_read.py":
        "8eeae4f575d59447d372ac7184362365cce3b118125791465069ae1a14218403",
    "joulewise/cadence_looks/controls_time_fields.py":
        "c83a9f3aaff34b70b4464ff4f0b5bb395cedb9b5671eba9763fdb1a7218bbb67",
    "joulewise/cadence_looks/custody_pins.py":
        "7996c6dd262ca961ed46ffe36fff8ddc26fc3d4fb3d826de38bb6bda16742d82",
    "joulewise/cadence_looks/description_freeze2.py":
        "07654115e5212aef1fa96f9368feea6c2744e047b5de170147b18930f5c66446",
    "joulewise/cadence_looks/description_inputs.py":
        "2982fb746d8df9d391e333b57f266c1833d4832e2117da563f2423c906ca69ed",
    "joulewise/cadence_looks/description_native.py":
        "780a45afd1559af6eee2d636788e104e5d0fd4e82259b9f03fa3b6a5602fab01",
    "joulewise/cadence_looks/description_pin_a.py":
        "a56f2542677a6ec39129f6f19e0c0853b899cc018eadbb141750d96801fe7f4b",
    "joulewise/cadence_looks/description_prints.py":
        "fc6814f3ed3fa64bb00e3be67152edb1f46a12a4e3f6b75dc99621a4c9f97112",
    "joulewise/cadence_looks/description_spans.py":
        "dd352dd034cd93d7eb2c5939d1d92707062065eb31311179785cd49538f5212f",
    "joulewise/cadence_looks/description_verify.py":
        "4a601d6ad12e911d638974b263d9dbb3da70b5e9f423673c08588a5bbbe33fbd",
    "joulewise/cadence_looks/description_worker.py":
        "bb1446e7499adea8927f818fc85c3464522db9bb04d5603ab1d449266112ae6a",
    "joulewise/cadence_looks/transfer_release.py":
        "9f826ee253b4f4039d5172c3e3535b6003e9499593bf3166907bb15d4776d953",
    "joulewise/clock.py":
        "410d75dbc2d9b3ef50f02dde79a1feb9645c9705faf0f17217bdb11416f85734",
    "joulewise/clock_reference.py":
        "d727c22ea9331f38dea38942c54c06b35b37eee111331aa3ad9069ef4bcdb3b5",
    "joulewise/cooldown_anchor.py":
        "fbcc30dcfd3e31b2785927fc5cbee8ed9a1e2abf817a10d5b960ed283b64783d",
    "joulewise/external/__init__.py":
        "368cf26e48aa87f2bf0816009947df03bfaa75276c58e30e2cdbc84e3f14835c",
    "joulewise/external/km003c_parse.py":
        "1c909f80a1ff14e76bd15f36251cf4302ee3198d727edb70d0a881851b5f6fc9",
    "joulewise/hazards/__init__.py":
        "e958d609c38580148c62901e2ad118b8091ca6c580b12aead901c63534e4581a",
    "joulewise/hazards/smc.py":
        "c1896f0c4fd8510ab4a2273927d4d71d8cc7a1a6940928117ba50d8441f70351",
    "joulewise/identity_pins.py":
        "a102a7712559d62294db46836da9f900ee5281701ae366bf08c69287cc99e109",
    "joulewise/idle_admission.py":
        "9dc6b5d45c1dc138a13195b64cd1ca23eac0427c864063f26e274775b5a5a79e",
    "joulewise/interfaces.py":
        "461097c71ee0ebb999d32ef063f50b5d573255b5769d1f5904f4645d9d209cdf",
    "joulewise/kernel_clock.py":
        "306753287372d799f96ec49936a837789acb7f1e16a87cdc1eeb3806c570c6f0",
    "joulewise/network_time_off.py":
        "64001994e8d0eb37c917da92c2d04b1e261c59f2d4ed7474f50400c541d201d3",
    "joulewise/provenance.py":
        "d9323ee6e902b8aea09db2a04276b5260c3865989b146a09f00d68fc857bc67f",
    "joulewise/schemas.py":
        "f47fbf68c2c4a931854995d1258425b476c4bc8a686dfccf011d9caef092cc3b",
    "joulewise/suite.py":
        "c4067f04098a3fa0dfe93a6253064c0bf5060c41d824dadb532876331cf2b34d",
    "joulewise/uncertainty_evidence.py":
        "b583f35affb33394532424295ac70261b895e1b6f2faa6ec87ee89c79cd94ae8",
    "joulewise/validation.py":
        "82bb03f3aed626446298d186e845b7fe75b3371ca6cbabd7160946bd8e7bfcfd",
    "scripts/cadence_description_run.py":
        "2d057f8caea3918aa77ce0f4a12762024ab416a06c9d5418f8678876b7f3faa7",
    "scripts/gen_current.py":
        "c7875023aadfc102bb461f11826fef795750cdd03c6fece53230a462340540fb",
    "scripts/run_state_items.py":
        "5f5b21cd0993bb1c6f5917384db56122c79a12cc935c040f2a696ab7cdccd125",
}
