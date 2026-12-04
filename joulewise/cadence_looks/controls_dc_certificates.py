"""Pre-claim blind DC-in certificates for ``lm-ctl-01`` (RL-202 sections 1.5, 1.6 and 2.2; RL-202a section 2).

A dispatched leg whose DC-in code is not ``ok`` passes the look only by the research lead's private disposition,
written before the claim, naming that leg, its code and the sha256 of its certificate. Stage 1 of the look writes
those certificates, but stage 1 needs the look's registration, the instrument's read and the execution host. This
command builds the same certificates as soon as both spans have closed and been Checked, so the codes, the
research lead's dispositions and any case that must go to Ed are known before the look is armed.

It runs the look's own stage-1 input builder, ``controls_inputs.make_inputs``, on the same pinned inputs. With the
same kit, pins, span copies and reader code, every certificate it writes is the certificate stage 1 writes for that
leg, byte for byte, and a disposition written against its sha256 is one stage 1 accepts. Stage 1 still binds its
own inputs (the Checks commit, the kit and pin digests, the close gates) and rederives every certificate; this
command decides nothing for it. The builder reads each receipt-listed meter stream through the time-only lexer
(``controls_reader.blind_stream``): header and trailer anchors, each poll's ``tx``, ``rx``, ``rt`` and ``n``, and
the device sample counters. It converts no reading, voltage, current, SMC value or energy field, and the rail
CSV's reading column is lexed, never converted.

Control inputs are taken by role before any value in them is decoded. The kit and the pin list must be the bytes
named on the command line. The pin list must then match its closed shape with no value converted, name its own
schema (every other member passed over), and only then is it projected and decoded. The kit is lexed for its
``schema`` and ``campaign_id`` alone, and the stage-1 builder decodes it only after both Checked close receipts
have been shown to name its sha256: a file of another role never reaches the JSON decoder.

The Check items are read from ``RUN_STATE.md`` at ``--checks-commit`` in the object store of ``--book``, a clone of
the public repository, and only when that commit is on the first-parent line of its ``origin/main``; never from a
caller-supplied text. Each Check item names its span's offload manifest digest, the manifest pins the span's close
receipt, and the routing document records the Checks commit and both close receipts' sha256. What stage 1 binds
beyond that (the registration's close-gate events, its authorization revision) does not exist before the claim and
is not checked here.

Layout. Each operation writes only into an existing private directory held to the look's private-root rule (mode
0700, owned by the caller, no ACL, on a volume that enforces ownership; an external volume mounted with ownership
ignored refuses ``LAYOUT``). The private directory must sit on a different volume from the source root: a rename
cannot carry it into a span copy, and a bind alias of a source directory carries the source's device. Neither
directory may contain the other. Both paths are reopened just before anything is published and must still name
the directories checked at the start, and the private directory must still pass the private-root rule. One publisher at
a time holds the private directory's lock (``BUSY``). Each file is written and synced under a fresh name in a
private staging directory, then linked into place, which never replaces an entry: an interrupted write leaves no
partial file at a published name, and the next run clears the staging directory before it compares anything.

- ``pins`` writes ``input-pins.json``, the look's pin list, from each span's offload manifest (its ``SHA256SUMS``)
  and the custody copy's directory entries. No custody file is hashed or opened for it. A manifest kept inside a
  copy leaves out only its own directory entry.
- ``certify`` writes ``certificates/Lnnn.json`` for every dispatched leg (mode 0600) and then ``dc-routing.json``:
  each leg's code, what it needs under RL-202 section 2.2, and whether DC-in keeps four hidden legs over three
  levels. Everything already in the private directory is compared first; a mismatch refuses before anything is
  created, and the routing document is published last, only beside the complete matching set. When all twelve
  certificates read ``ok`` the disposition route is ``closed`` (RL-230 section 6.3 item 5): no disposition file is
  owed, and stage 1 refuses one. When DC-in fails its quorum the case is Ed's; the eligible legs stay listed for
  review but no research-lead disposition is requested (one cannot restore the quorum).

A rerun on the same inputs rewrites nothing and refuses if any byte would differ. Standard output is one line of
counts, route words and digests: no leg identifier, per-leg code or time leaves the private directory. The rail
anchor tally reads the recorded status from the verified metadata at each dispatched position (RL-234 section 8,
RL-202 section 1.6). It counts undispatched positions as missing. A missing or invalid status on a dispatched leg
refuses the tally. If any recorded anchor is unknown, the command prints only the complete aggregate tally on
stdout and refuses certification. Refusals print one closed token on stderr and exit 2.

Usage, from a checkout at the look's code commit::

    python3 -B -m joulewise.cadence_looks.controls_dc_certificates pins --source ROOT --book CLONE \\
        --checks-commit SHA --runner-commit SHA --span PILOT_SPAN CLOSE CHECK SHA256SUMS \\
        --span REMAINDER_SPAN CLOSE CHECK SHA256SUMS --out PRIVATE
    python3 -B -m joulewise.cadence_looks.controls_dc_certificates certify --source ROOT --book CLONE \\
        --checks-commit SHA --runner-commit SHA --kit ISSUED_KIT --kit-sha256 SHA256 \\
        --pins PRIVATE/input-pins.json --pins-sha256 SHA256 --out PRIVATE
"""

import argparse
from collections import Counter
import fcntl
from hashlib import sha256
import os
import re
import secrets
import stat
import subprocess
import sys

from .controls_layout import (
    DIR_FLAGS, FILE_FLAGS, GateRefusal, _entry, absolute, open_directory, require_private, require_private_root,
    write_exclusive,
)
from .controls_time_fields import (
    INTEGER, OPAQUE_INTEGER, OPAQUE_STRING, STRING, RequiredRecordFields, TimeFieldError, project_json,
)


CERTIFICATES = "certificates"
ROUTING = "dc-routing.json"
PINS = "input-pins.json"
# Each file is written and synced here under a fresh name, then linked into place with no replacement; a rerun
# under the lock clears what an interrupted publication left.
STAGING = ".dc-staging"
ROUTING_SCHEMA = "joulewise.cadence_ctl_dc_routing.v1"
KIT_SCHEMA = "joulewise.cadence_campaign_kit.ctl.v1"
REFERRED = frozenset(("boot_mismatch", "ambiguous_overlap"))
_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_ITEM = re.compile(r"[1-9][0-9]{0,8}")
# The kit's role, lexed with every other member passed over unconverted.
_KIT_ROLE = {"schema": STRING, "campaign_id": STRING}


def _pin_list_fields(string, integer):
    return RequiredRecordFields(schema=string, spans=[RequiredRecordFields(
        span_id=string, runner_commit=string, close_item=integer, check_item=integer, offload_manifest_sha256=string,
        files=[RequiredRecordFields(path=string, sha256=string, size=integer)],
    )])


# The pin list's closed schema (custody_pins.pin_list_problems), first as an opaque shape that converts nothing,
# then its role (the schema alone, every other member passed over), and only then its values.
_PINS_SHAPE = _pin_list_fields(OPAQUE_STRING, OPAQUE_INTEGER)
_PINS_ROLE = {"schema": STRING}
_PINS_FIELDS = _pin_list_fields(STRING, INTEGER)


def _require(condition, token="INPUT_BINDING"):
    if not condition:
        raise GateRefusal(token)


def _digest(raw):
    return sha256(raw).hexdigest()


def _token(error):
    return error.notice.split()[-1]


def _identity(fd):
    info = os.fstat(fd)
    return info.st_dev, info.st_ino


def _directory(path):
    """``(fd, ancestry)`` for an absolute path opened one no-follow component at a time."""
    try:
        return open_directory(absolute(os.fspath(path)))
    except FileNotFoundError as error:
        raise GateRefusal("INPUT_CHANNELS") from error
    except (OSError, ValueError) as error:
        raise GateRefusal("LAYOUT") from error


def _private_directory(path):
    """The output directory, held to the look's own private-root rule: no symlinked component, mode 0700, owned
    by the caller, no ACL, on a volume that enforces ownership."""
    fd, ancestry = _directory(path)
    try:
        require_private_root(fd)
    except (OSError, ValueError) as error:
        os.close(fd)
        raise GateRefusal("LAYOUT") from error
    return fd, ancestry


def _volumes(private_fd, source_fd):
    """The output sits on another volume than the source: no rename can carry it into a span copy, and a bind
    alias of a source directory carries the source's device."""
    _require(os.fstat(private_fd).st_dev != os.fstat(source_fd).st_dev, "LAYOUT")


def _disjoint(private, source):
    """Neither directory may hold the other, under any spelling, and they sit on different volumes: no output
    lands in a Checked copy."""
    (private_fd, private_ancestry), (source_fd, source_ancestry) = private, source
    _require(_identity(private_fd) not in source_ancestry and _identity(source_fd) not in private_ancestry, "LAYOUT")
    _volumes(private_fd, source_fd)


def _recheck(out, source_path, private, source):
    """Just before publishing: both paths still open, no-follow, to the directories checked at the start, and
    those directories, seen from their current ancestry, still do not overlap."""
    _still_private(private[0])
    fresh = []
    for path, (fd, _) in ((out, private), (source_path, source)):
        try:
            again, ancestry = open_directory(absolute(os.fspath(path)))
        except (OSError, ValueError) as error:
            raise GateRefusal("LAYOUT") from error
        try:
            same = _identity(again) == _identity(fd)
        finally:
            os.close(again)
        _require(same, "LAYOUT")
        fresh.append((fd, ancestry))
    _disjoint(*fresh)


def _still_private(private_fd):
    """The private-root rule again on the held descriptor: a mode, owner or ACL change after the first check
    (which keeps the directory's identity) refuses before anything is published."""
    try:
        require_private_root(private_fd)
    except (OSError, ValueError) as error:
        raise GateRefusal("LAYOUT") from error


def _lock(private_fd):
    """One publisher at a time: an exclusive lock on the private directory, held until it is closed."""
    try:
        fcntl.flock(private_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise GateRefusal("BUSY") from error
    except OSError as error:
        raise GateRefusal("LAYOUT") from error


def _open_entry(path):
    """``(fd, directory identity, name)`` for a regular file opened no-follow below a no-follow directory walk."""
    path = absolute(os.fspath(path))
    parent, _ = open_directory(path.parent)
    try:
        fd = _entry(parent, path.name, FILE_FLAGS)
        directory = _identity(parent)
    finally:
        os.close(parent)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("not a regular file")
    return fd, directory, path.name


def _read(path):
    try:
        fd, _, _ = _open_entry(path)
        with os.fdopen(fd, "rb") as stream:
            return stream.read()
    except FileNotFoundError as error:
        raise GateRefusal("INPUT_CHANNELS") from error
    except (OSError, ValueError) as error:
        raise GateRefusal("INPUT_BINDING") from error


def _manifest(path):
    """An offload manifest's bytes, read from one no-follow descriptor, and the directory entry they came from:
    ``(raw, (directory identity, name, file identity))``."""
    try:
        fd, directory, name = _open_entry(path)
        with os.fdopen(fd, "rb") as stream:
            return stream.read(), (directory, name, _identity(fd))
    except FileNotFoundError as error:
        raise GateRefusal("INPUT_CHANNELS") from error
    except (OSError, ValueError) as error:
        raise GateRefusal("INPUT_BINDING") from error


def _pinned(path, expected):
    """A control file's bytes, refused before any decode unless they are the bytes named on the command line."""
    raw = _read(path)
    _require(_digest(raw) == expected)
    return raw


def _checks(book, checks_commit):
    """``RUN_STATE.md`` at the Checks commit, from the object store of a clone of the public repository, and only
    when that commit is on the first-parent line of its ``origin/main``."""
    from .controls_book import Book

    try:
        return Book(absolute(os.fspath(book))).blob(checks_commit, "RUN_STATE.md").decode("utf-8")
    except (GateRefusal, OSError, ValueError, subprocess.SubprocessError) as error:
        raise GateRefusal("INPUT_BINDING") from error


def _kit_role(kit_raw):
    """The kit's role, from its ``schema`` and ``campaign_id`` alone: no other member is converted, and a file of
    another role is refused before the stage-1 builder decodes it."""
    from .controls_print import KIT_ID

    try:
        role = project_json(kit_raw, _KIT_ROLE, strict=True)
    except TimeFieldError as error:
        raise GateRefusal("INPUT_BINDING") from error
    _require(type(role) is dict and role.get("schema") == KIT_SCHEMA and role.get("campaign_id") == KIT_ID)


def _checked_pins(pins_raw, run_state_text):
    """The pin list, refused unless each span's pins chain to its Check item by the rule stage 1 applies
    (``custody_pins.checked_span_problems``). The bytes pass the closed pin-list projection before the decoder
    sees them."""
    from .controls_manifest import BOUND_SPAN_ID_PATTERN, RosterIdentifierError, require_identifier
    from .custody_pins import SCHEMA, PinRefusal, checked_span_problems, load_pin_list

    try:
        project_json(pins_raw, _PINS_SHAPE, strict=True)
        _require(project_json(pins_raw, _PINS_ROLE, strict=True).get("schema") == SCHEMA)
        projected = project_json(pins_raw, _PINS_FIELDS, strict=True)
        for row in projected["spans"]:
            require_identifier(row["span_id"], BOUND_SPAN_ID_PATTERN)
        pins = load_pin_list(pins_raw)
    except RosterIdentifierError as error:
        raise GateRefusal("ROSTER_IDENTIFIER") from error
    except (PinRefusal, TimeFieldError, KeyError, TypeError, ValueError) as error:
        raise GateRefusal("INPUT_BINDING") from error
    _require(len(pins["spans"]) == 2 and not checked_span_problems(pins, run_state_text))
    return pins


def _raise(error):
    raise error


def _span_sizes(span_fd, manifest_entry):
    """Byte counts of the copy's regular files from their directory entries, walked below a no-follow descriptor.
    When the offload manifest sits inside the copy, its own directory entry (and no other link to the same file) is
    not one of the copy's files. A symlink, a special file or an unreadable directory refuses."""
    sizes = {}
    try:
        for directory, children, files, directory_fd in os.fwalk(".", dir_fd=span_fd, follow_symlinks=False,
                                                                 onerror=_raise):
            here = _identity(directory_fd)
            # fwalk lists a link to a directory as a directory and then skips it without a word.
            for name in children:
                _require(stat.S_ISDIR(os.stat(name, dir_fd=directory_fd, follow_symlinks=False).st_mode))
            for name in files:
                info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                _require(stat.S_ISREG(info.st_mode))
                if (here, name, (info.st_dev, info.st_ino)) == manifest_entry:
                    continue
                sizes[os.path.normpath(os.path.join(directory, name))] = info.st_size
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error
    return sizes


def _span_rows(spans):
    """Both span rows, checked together before any input is opened: two bound span identifiers that differ, and
    Check and Close items that are distinct positive integers, as stage 1's ``make_inputs`` requires them."""
    from .controls_manifest import BOUND_SPAN_ID_PATTERN, require_identifier

    _require(len(spans) == 2)
    for span_id, close_item, check_item, _ in spans:
        require_identifier(span_id, BOUND_SPAN_ID_PATTERN)
        _require(all(type(item) is int and item > 0 for item in (close_item, check_item)))
    _require(len({row[0].casefold() for row in spans}) == 2 and len({row[1] for row in spans}) == 2
             and len({row[2] for row in spans}) == 2)


def build_pins(source_fd, spans, run_state_text, runner_commit):
    """The look's ``input-pins.json`` bytes for two Checked spans, pilot first, from the source root's open
    descriptor. ``spans`` is ``[(span_id, close_item, check_item, offload_manifest_path)]``."""
    from .controls_manifest import canonical
    from .custody_pins import SCHEMA, PinRefusal, span_pins

    _span_rows(spans)
    rows = []
    for span_id, close_item, check_item, manifest_path in spans:
        manifest, entry = _manifest(manifest_path)
        try:
            span_fd = os.open(span_id, DIR_FLAGS, dir_fd=source_fd)
        except FileNotFoundError as error:
            raise GateRefusal("INPUT_CHANNELS") from error
        except OSError as error:
            raise GateRefusal("INPUT_BINDING") from error
        try:
            sizes = _span_sizes(span_fd, entry)
        finally:
            os.close(span_fd)
        try:
            rows.append(span_pins(span_id, manifest, sizes, runner_commit=runner_commit,
                                  close_item=close_item, check_item=check_item))
        except PinRefusal as error:
            raise GateRefusal("INPUT_BINDING") from error
    raw = canonical(dict(schema=SCHEMA, spans=rows))
    _checked_pins(raw, run_state_text)
    return raw


def build_certificates(source, kit_raw, pins_raw, run_state_text, runner_commit, private, *, checks_commit=None,
                       synthetic=False):
    """``(certificates, routing)``: each dispatched leg's certificate bytes, exactly as stage 1 derives them, and
    the canonical routing document. Reads custody only through the stage-1 builder."""
    from .controls_inputs import make_inputs

    _kit_role(kit_raw)
    pins = _checked_pins(pins_raw, run_state_text)
    rail_anchor_tally = dict(bounded=0, unknown=0, not_bounded=0, missing=0)
    inputs = make_inputs(absolute(os.fspath(source)), absolute(os.fspath(private)), kit_raw, pins["spans"],
                         runner_commit, synthetic=synthetic, rail_anchor_tally=rail_anchor_tally)
    spans = sorted(inputs.sources.spans.values(), key=lambda span: span["layout_index"])
    provenance = dict(kit_sha256=_digest(kit_raw), pins_sha256=_digest(pins_raw), checks_commit=checks_commit,
                      run_state_sha256=_digest(run_state_text.encode("utf-8")), runner_commit=runner_commit,
                      close_receipt_sha256=[span["close_receipt"]["sha256"] for span in spans],
                      rail_anchor_tally=rail_anchor_tally)
    return dict(inputs.sources.certificates), routing(inputs, provenance)


def routing(inputs, provenance):
    """What each leg needs before the claim (RL-202 section 2.2, RL-202a section 2 item 5), from its certificate,
    and the hidden-dose quorum each channel keeps under the blind admission stage 1 commits."""
    from .controls_analysis import ScriptKind, has_dose_quorum
    from .controls_inputs import ELIGIBLE, IDS, load_canonical
    from .controls_manifest import canonical
    from .controls_print import CHANNELS

    sources = inputs.sources
    legs, requests, referrals = [], [], []
    for leg_id in IDS:
        position = sources.positions[leg_id]
        raw = sources.certificates.get(leg_id)
        row = dict(leg_id=leg_id, span_id=position["span_id"], dc_code=None, H_ns=None, certificate_sha256=None)
        if raw is None:
            _require(not position["g0_released"])
            row["class"] = "not_dispatched"
        else:
            certificate = load_canonical(raw)
            code = certificate["dc_code"]
            pin = _digest(raw)
            row.update(dc_code=code, H_ns=certificate["H_ns"], certificate_sha256=pin)
            if code == "ok":
                row["class"] = "ok"
            elif code in REFERRED:
                row["class"] = "referral"
                referrals.append(dict(leg_id=leg_id, code=code, certificate_sha256=pin))
            else:
                _require(code in ELIGIBLE)
                row["class"] = "disposition"
                requests.append(dict(leg_id=leg_id, code=code, certificate_sha256=pin))
        legs.append(row)
    quorum = {}
    for name in CHANNELS:
        doses = (leg.hidden_dose for leg in inputs.projection.legs
                 if leg.kind is ScriptKind.HIDDEN and name in inputs.admissions[IDS[leg.index]].fit_channels)
        quorum[name] = has_dose_quorum(doses)
    # RL-230 section 6.3 item 5: with every one of the twelve certificates ok the disposition route is closed for
    # this look, and stage 1 refuses any disposition file; a certificate that is not ok reopens RL-202 section 2.2.
    closed = len(sources.certificates) == len(IDS) and all(row["class"] == "ok" for row in legs)
    # RL-202 section 2.2: a disposition only excludes legs, so none can restore a DC-in fit that has lost its
    # quorum, and that case is Ed's. The eligible legs stay listed for review, but no disposition is asked for.
    actionable = bool(requests) and quorum["dc_in"]
    routes = []
    if actionable:
        routes.append("research_lead_disposition")
    if referrals:
        routes.append("research_lead_referral")
    if not quorum["dc_in"]:
        routes.append("ed")
    if not all(quorum[name] for name in CHANNELS if name != "dc_in"):
        routes.append("rails_insufficient_legs")
    return canonical(dict(provenance, schema=ROUTING_SCHEMA, legs=legs, requests=requests, referrals=referrals,
                          disposition_route="closed" if closed else "open", disposition_actionable=actionable,
                          quorum=quorum, routes=routes))


def _existing(fd, name):
    """A private file's bytes, or None when the entry is absent."""
    try:
        handle = os.open(name, FILE_FLAGS, dir_fd=fd)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error
    with os.fdopen(handle, "rb") as stream:
        try:
            require_private(handle, directory=False)
        except ValueError as error:
            raise GateRefusal("INPUT_BINDING") from error
        return stream.read()


def _staging(private_fd, *, create):
    """The staging directory's descriptor (made on first use), or None when it does not exist."""
    try:
        try:
            fd = os.open(STAGING, DIR_FLAGS, dir_fd=private_fd)
        except FileNotFoundError:
            if not create:
                return None
            os.mkdir(STAGING, mode=0o700, dir_fd=private_fd)
            os.fsync(private_fd)
            fd = os.open(STAGING, DIR_FLAGS, dir_fd=private_fd)
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error
    try:
        require_private(fd, directory=True)
    except ValueError as error:
        os.close(fd)
        raise GateRefusal("INPUT_BINDING") from error
    return fd


def _clear_staging(private_fd):
    """Under the lock, before anything is compared: drop every file an interrupted publication left staged. A
    staged name never was a published one, so dropping it loses nothing, and a file linked into place but not yet
    unstaged is left with its one published link."""
    fd = _staging(private_fd, create=False)
    if fd is None:
        return
    try:
        for name in os.listdir(fd):
            _require(not stat.S_ISDIR(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode))
            os.unlink(name, dir_fd=fd)
        os.fsync(fd)
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error
    finally:
        os.close(fd)
    _drop_staging(private_fd)


def _drop_staging(private_fd):
    try:
        os.rmdir(STAGING, dir_fd=private_fd)
        os.fsync(private_fd)
    except FileNotFoundError:
        pass
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error


def _publish(private_fd, fd, name, data):
    """Accept the identical file already at ``name``, or publish it whole: written and synced under a fresh staged
    name, then linked into place, which never replaces an entry, and unstaged. An interrupted write leaves nothing
    at ``name``."""
    present = _existing(fd, name)
    if present is not None:
        _require(present == data)
        return
    _still_private(private_fd)
    staging = _staging(private_fd, create=True)
    try:
        staged = secrets.token_hex(16)
        write_exclusive(staging, staged, data)
        os.link(staged, name, src_dir_fd=staging, dst_dir_fd=fd, follow_symlinks=False)
        os.unlink(staged, dir_fd=staging)
        os.fsync(fd)
        os.fsync(staging)
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error
    finally:
        os.close(staging)


def _certificate_directory(private_fd):
    """The certificate directory's descriptor, or None when it does not exist yet."""
    try:
        fd = os.open(CERTIFICATES, DIR_FLAGS, dir_fd=private_fd)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error
    try:
        require_private(fd, directory=True)
    except ValueError as error:
        os.close(fd)
        raise GateRefusal("INPUT_BINDING") from error
    return fd


def write_certificates(private_fd, certificates, routing_raw):
    """Publish the certificates and then the routing document. Everything already present is compared first, and
    a difference refuses before anything is created; the routing document is written last, beside the complete,
    matching set, so a refused or interrupted run never leaves it describing other certificates."""
    expected = {leg + ".json": raw for leg, raw in certificates.items()}
    present_routing = _existing(private_fd, ROUTING)
    _require(present_routing in (None, routing_raw))
    fd = _certificate_directory(private_fd)
    try:
        names = set(os.listdir(fd)) if fd is not None else set()
        _require(names <= set(expected))
        _require(present_routing is None or names == set(expected))
        for name in sorted(names):
            _require(_existing(fd, name) == expected[name])
        if fd is None:
            try:
                os.mkdir(CERTIFICATES, mode=0o700, dir_fd=private_fd)
                os.fsync(private_fd)
            except OSError as error:
                raise GateRefusal("INPUT_BINDING") from error
            fd = _certificate_directory(private_fd)
            _require(fd is not None and not os.listdir(fd))
        for name, raw in sorted(expected.items()):
            _publish(private_fd, fd, name, raw)
    finally:
        if fd is not None:
            os.close(fd)
    _publish(private_fd, private_fd, ROUTING, routing_raw)
    _drop_staging(private_fd)


def _rail_anchor_fields(tally):
    return [f"rail_anchor.bounded={tally['bounded']}", f"rail_anchor.unknown={tally['unknown']}",
            f"rail_anchor_not_bounded={tally['not_bounded']}", f"rail_anchor_missing={tally['missing']}"]


def summary(routing_raw):
    """One line of counts, route words and digests: no leg identifier and no per-leg value."""
    from .controls_inputs import load_canonical

    document = load_canonical(routing_raw)
    classes = Counter(row["class"] for row in document["legs"])
    codes = Counter(row["dc_code"] for row in document["legs"] if row["dc_code"] is not None)
    fields = [f"{name}={classes.get(name, 0)}" for name in ("ok", "disposition", "referral", "not_dispatched")]
    fields += [f"code.{code}={count}" for code, count in sorted(codes.items())]
    fields += [f"disposition_route={document['disposition_route']}",
               f"dc_in_quorum={'yes' if document['quorum']['dc_in'] else 'no'}",
               f"routes={','.join(document['routes']) or 'none'}"]
    fields += _rail_anchor_fields(document["rail_anchor_tally"])
    fields.append(f"routing_sha256={_digest(routing_raw)}")
    return "DC-IN CERTIFICATES " + " ".join(fields) + "\n"


class _Parser(argparse.ArgumentParser):
    """A usage error is a closed refusal; argparse would otherwise echo the arguments."""

    def error(self, message):
        raise GateRefusal("USAGE")


def _sha256_argument(value):
    if not _SHA256.fullmatch(value):
        raise GateRefusal("USAGE")
    return value


def _commit_argument(value):
    if not _COMMIT.fullmatch(value):
        raise GateRefusal("USAGE")
    return value


def _parser():
    # A literal, not the module docstring: ``python3 -OO`` drops docstrings.
    parser = _Parser(prog="controls_dc_certificates", description="Pre-claim blind DC-in certificates for lm-ctl-01.")
    operations = parser.add_subparsers(dest="operation", required=True, parser_class=_Parser)
    for name in ("pins", "certify"):
        command = operations.add_parser(name)
        command.add_argument("--source", required=True, help="absolute root holding one directory per span copy")
        command.add_argument("--book", required=True, help="a clone of the public repository (origin, origin/main)")
        command.add_argument("--checks-commit", required=True, type=_commit_argument,
                             help="the main commit whose RUN_STATE.md holds both Check items")
        command.add_argument("--runner-commit", required=True, type=_commit_argument,
                             help="the issued kit's frozen runner commit")
        command.add_argument("--out", required=True,
                             help="existing private directory (0700) on another volume that enforces ownership")
        if name == "pins":
            command.add_argument("--span", nargs=4, action="append", required=True,
                                 metavar=("SPAN_ID", "CLOSE_ITEM", "CHECK_ITEM", "SHA256SUMS"),
                                 help="once for the pilot span, then once for the remainder span")
        else:
            command.add_argument("--kit", required=True, help="the issued cl-ctl-01 kit")
            command.add_argument("--kit-sha256", required=True, type=_sha256_argument)
            command.add_argument("--pins", required=True, help="the look's input-pins.json")
            command.add_argument("--pins-sha256", required=True, type=_sha256_argument)
    return parser


def _span_arguments(rows):
    """Both ``--span`` rows, checked together before any input is opened."""
    from .controls_manifest import BOUND_SPAN_ID_PATTERN, require_identifier

    _require(len(rows) == 2, "USAGE")
    for span_id, close_item, check_item, _ in rows:
        require_identifier(span_id, BOUND_SPAN_ID_PATTERN)
        _require(_ITEM.fullmatch(close_item) and _ITEM.fullmatch(check_item), "USAGE")
    spans = [(span_id, int(close_item), int(check_item), manifest)
             for span_id, close_item, check_item, manifest in rows]
    _span_rows(spans)
    return spans


def run(argv, *, synthetic=False):
    arguments = _parser().parse_args(argv)
    spans = _span_arguments(arguments.span) if arguments.operation == "pins" else None
    private = _private_directory(arguments.out)
    try:
        source = _directory(arguments.source)
        try:
            _disjoint(private, source)
            _lock(private[0])
            _clear_staging(private[0])
            run_state = _checks(arguments.book, arguments.checks_commit)
            if spans is not None:
                raw = build_pins(source[0], spans, run_state, arguments.runner_commit)
                _recheck(arguments.out, arguments.source, private, source)
                _publish(private[0], private[0], PINS, raw)
                _drop_staging(private[0])
                return f"INPUT PINS spans=2 input_pins_sha256={_digest(raw)}\n"
            kit_raw = _pinned(arguments.kit, arguments.kit_sha256)
            pins_raw = _pinned(arguments.pins, arguments.pins_sha256)
            certificates, routing_raw = build_certificates(arguments.source, kit_raw, pins_raw, run_state,
                                                           arguments.runner_commit, arguments.out,
                                                           checks_commit=arguments.checks_commit,
                                                           synthetic=synthetic)
            _recheck(arguments.out, arguments.source, private, source)
            write_certificates(private[0], certificates, routing_raw)
            return summary(routing_raw)
        finally:
            os.close(source[0])
    finally:
        os.close(private[0])


def main(argv=None, *, synthetic=False):
    """Print the routing summary on success or a closed token and, for unresolved anchors, the tally on refusal."""
    from .controls_inputs import RailAnchorRefusal
    from .controls_manifest import RosterIdentifierError

    try:
        line = run(sys.argv[1:] if argv is None else argv, synthetic=synthetic)
    except RailAnchorRefusal as error:
        line = "RAIL ANCHORS " + " ".join(_rail_anchor_fields(error.tally)) + "\n"
        os.write(1, line.encode("ascii"))
        os.write(2, f"REFUSE DC-CERT {_token(error)}\n".encode("ascii"))
        return 2
    except GateRefusal as error:
        os.write(2, f"REFUSE DC-CERT {_token(error)}\n".encode("ascii"))
        return 2
    except RosterIdentifierError:
        os.write(2, b"REFUSE DC-CERT ROSTER_IDENTIFIER\n")
        return 2
    except Exception:
        # Never echo an exception: its text could quote a custody byte.
        os.write(2, b"REFUSE DC-CERT INTERNAL\n")
        return 2
    os.write(1, line.encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
