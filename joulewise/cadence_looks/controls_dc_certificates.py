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

Two operations, each writing only into an existing private directory held to the look's private-root rule
(mode 0700, owned by the caller, no ACL, on a volume that enforces ownership; an external volume mounted with
ownership ignored refuses ``LAYOUT``). The private directory and the source root may not contain each other.

- ``pins`` writes ``input-pins.json``, the look's pin list, from each span's offload manifest (its ``SHA256SUMS``)
  and the custody copy's directory entries. No custody file is hashed or opened for it.
- ``certify`` writes ``certificates/Lnnn.json`` for every dispatched leg (mode 0600) and ``dc-routing.json``: each
  leg's code, what it needs under RL-202 section 2.2, and whether DC-in keeps four hidden legs over three levels.
  When all twelve certificates read ``ok`` the disposition route is ``closed`` (RL-230 section 6.3 item 5): no
  disposition file is owed, and stage 1 refuses one.
  The kit and pin list are checked against the digests given on the command line before either is decoded.

Both check each span's pins against its Check item first, as stage 1 does, on the ``RUN_STATE.md`` text given
(take it with ``git show <checks commit>:RUN_STATE.md``). A rerun on the same inputs rewrites nothing and refuses
if any byte would differ. Standard output is one line of counts, route words and digests: no leg identifier,
per-leg code or time leaves the private directory. A refusal, a usage error included, prints one closed token and
exits 2.

Usage, from a checkout at the look's code commit::

    python3 -B -m joulewise.cadence_looks.controls_dc_certificates pins --source ROOT --run-state RUN_STATE.md \\
        --runner-commit SHA --span PILOT_SPAN CLOSE CHECK SHA256SUMS --span REMAINDER_SPAN CLOSE CHECK SHA256SUMS \\
        --out PRIVATE
    python3 -B -m joulewise.cadence_looks.controls_dc_certificates certify --source ROOT --run-state RUN_STATE.md \\
        --runner-commit SHA --kit ISSUED_KIT --kit-sha256 SHA256 --pins PRIVATE/input-pins.json \\
        --pins-sha256 SHA256 --out PRIVATE
"""

import argparse
from collections import Counter
from hashlib import sha256
import os
import re
import stat
import sys

from .controls_layout import (
    DIR_FLAGS, GateRefusal, absolute, open_directory, plain_bytes, require_private, require_private_root,
)


CERTIFICATES = "certificates"
ROUTING = "dc-routing.json"
PINS = "input-pins.json"
ROUTING_SCHEMA = "joulewise.cadence_ctl_dc_routing.v1"
REFERRED = frozenset(("boot_mismatch", "ambiguous_overlap"))
_SHA256 = re.compile(r"[0-9a-f]{64}")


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


def _disjoint(private, source):
    """Neither directory may hold the other, under any spelling: no output lands in a Checked copy."""
    (private_fd, private_ancestry), (source_fd, source_ancestry) = private, source
    _require(_identity(private_fd) not in source_ancestry and _identity(source_fd) not in private_ancestry, "LAYOUT")


def _read(path):
    try:
        return plain_bytes(absolute(os.fspath(path)))
    except FileNotFoundError as error:
        raise GateRefusal("INPUT_CHANNELS") from error
    except (OSError, ValueError) as error:
        raise GateRefusal("INPUT_BINDING") from error


def _pinned(path, expected):
    """A control file's bytes, refused before any decode unless they are the bytes named on the command line."""
    raw = _read(path)
    _require(_digest(raw) == expected)
    return raw


def _checked_pins(pins_raw, run_state_text):
    """The pin list, refused unless each span's pins chain to its Check item as stage 1 requires."""
    from .controls_manifest import BOUND_SPAN_ID_PATTERN, RosterIdentifierError, require_identifier
    from .custody_pins import PinRefusal, check_chain_problems, load_pin_list, run_state_item
    from .qualification_manifest import _decode

    try:
        for row in _decode(pins_raw)["spans"]:
            require_identifier(row["span_id"], BOUND_SPAN_ID_PATTERN)
        pins = load_pin_list(pins_raw)
    except RosterIdentifierError as error:
        raise GateRefusal("ROSTER_IDENTIFIER") from error
    except (PinRefusal, KeyError, TypeError, ValueError) as error:
        raise GateRefusal("INPUT_BINDING") from error
    _require(len(pins["spans"]) == 2 and not check_chain_problems(pins, run_state_text))
    for span in pins["spans"]:
        close = run_state_item(run_state_text, span["close_item"])
        check = run_state_item(run_state_text, span["check_item"])
        _require(close is not None and check is not None and span["span_id"] in close and span["span_id"] in check)
    return pins


def _raise(error):
    raise error


def _span_sizes(span_fd, manifest_identity):
    """Byte counts of the copy's regular files from their directory entries, walked below a no-follow descriptor.
    The offload manifest, when it sits inside the copy, is not one of its own entries. A symlink, a special file
    or an unreadable directory refuses."""
    sizes = {}
    try:
        for directory, children, files, directory_fd in os.fwalk(".", dir_fd=span_fd, follow_symlinks=False,
                                                                 onerror=_raise):
            # fwalk lists a link to a directory as a directory and then skips it without a word.
            for name in children:
                _require(stat.S_ISDIR(os.stat(name, dir_fd=directory_fd, follow_symlinks=False).st_mode))
            for name in files:
                info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                _require(stat.S_ISREG(info.st_mode))
                if (info.st_dev, info.st_ino) == manifest_identity:
                    continue
                sizes[os.path.normpath(os.path.join(directory, name))] = info.st_size
    except OSError as error:
        raise GateRefusal("INPUT_BINDING") from error
    return sizes


def build_pins(source_fd, spans, run_state_text, runner_commit):
    """The look's ``input-pins.json`` bytes for two Checked spans, pilot first, from the source root's open
    descriptor. ``spans`` is ``[(span_id, close_item, check_item, offload_manifest_path)]``."""
    from .controls_manifest import BOUND_SPAN_ID_PATTERN, canonical, require_identifier
    from .custody_pins import SCHEMA, PinRefusal, span_pins

    rows = []
    for span_id, close_item, check_item, manifest_path in spans:
        require_identifier(span_id, BOUND_SPAN_ID_PATTERN)
        manifest = _read(manifest_path)
        try:
            manifest_info = os.lstat(absolute(os.fspath(manifest_path)))
            span_fd = os.open(span_id, DIR_FLAGS, dir_fd=source_fd)
        except FileNotFoundError as error:
            raise GateRefusal("INPUT_CHANNELS") from error
        except (OSError, ValueError) as error:
            raise GateRefusal("INPUT_BINDING") from error
        try:
            sizes = _span_sizes(span_fd, (manifest_info.st_dev, manifest_info.st_ino))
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


def build_certificates(source, kit_raw, pins_raw, run_state_text, runner_commit, private, *, synthetic=False):
    """``(certificates, routing)``: each dispatched leg's certificate bytes, exactly as stage 1 derives them, and
    the canonical routing document. Reads custody only through the stage-1 builder."""
    from .controls_inputs import make_inputs

    pins = _checked_pins(pins_raw, run_state_text)
    inputs = make_inputs(absolute(os.fspath(source)), absolute(os.fspath(private)), kit_raw, pins["spans"],
                         runner_commit, synthetic=synthetic)
    provenance = dict(kit_sha256=_digest(kit_raw), pins_sha256=_digest(pins_raw),
                      run_state_sha256=_digest(run_state_text.encode("utf-8")), runner_commit=runner_commit)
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
    routes = []
    if requests:
        routes.append("research_lead_disposition")
    if referrals:
        routes.append("research_lead_referral")
    if not quorum["dc_in"]:
        routes.append("ed")
    if not all(quorum[name] for name in CHANNELS if name != "dc_in"):
        routes.append("rails_insufficient_legs")
    return canonical(dict(provenance, schema=ROUTING_SCHEMA, legs=legs, requests=requests, referrals=referrals,
                          disposition_route="closed" if closed else "open", quorum=quorum, routes=routes))


def _write(fd, name, data):
    from .controls_inputs import write_or_compare

    write_or_compare(fd, name, data)


def write_certificates(private_fd, certificates, routing_raw):
    """Write each certificate and the routing document once; an existing file must hold the same bytes."""
    try:
        os.mkdir(CERTIFICATES, mode=0o700, dir_fd=private_fd)
        os.fsync(private_fd)
    except FileExistsError:
        pass
    fd = os.open(CERTIFICATES, DIR_FLAGS, dir_fd=private_fd)
    try:
        require_private(fd, directory=True)
        _require(set(os.listdir(fd)) <= {leg + ".json" for leg in certificates})
        for leg, raw in sorted(certificates.items()):
            _write(fd, leg + ".json", raw)
    finally:
        os.close(fd)
    _write(private_fd, ROUTING, routing_raw)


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
               f"routes={','.join(document['routes']) or 'none'}", f"routing_sha256={_digest(routing_raw)}"]
    return "DC-IN CERTIFICATES " + " ".join(fields) + "\n"


class _Parser(argparse.ArgumentParser):
    """A usage error is a closed refusal; argparse would otherwise echo the arguments."""

    def error(self, message):
        raise GateRefusal("USAGE")


def _sha256_argument(value):
    if not _SHA256.fullmatch(value):
        raise GateRefusal("USAGE")
    return value


def _parser():
    parser = _Parser(prog="controls_dc_certificates", description=__doc__.split("\n", 1)[0])
    operations = parser.add_subparsers(dest="operation", required=True, parser_class=_Parser)
    for name in ("pins", "certify"):
        command = operations.add_parser(name)
        command.add_argument("--source", required=True, help="absolute root holding one directory per span copy")
        command.add_argument("--run-state", required=True, help="RUN_STATE.md at the Checks' commit")
        command.add_argument("--runner-commit", required=True, help="the issued kit's frozen runner commit")
        command.add_argument("--out", required=True,
                             help="existing private directory (0700) on a volume that enforces ownership")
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


def run(argv, *, synthetic=False):
    arguments = _parser().parse_args(argv)
    try:
        run_state = _read(arguments.run_state).decode("utf-8")
    except UnicodeDecodeError as error:
        raise GateRefusal("INPUT_BINDING") from error
    private = _private_directory(arguments.out)
    try:
        source = _directory(arguments.source)
        try:
            _disjoint(private, source)
            if arguments.operation == "pins":
                _require(len(arguments.span) == 2, "USAGE")
                spans = []
                for span_id, close_item, check_item, manifest in arguments.span:
                    _require(close_item.isdecimal() and check_item.isdecimal(), "USAGE")
                    spans.append((span_id, int(close_item), int(check_item), manifest))
                raw = build_pins(source[0], spans, run_state, arguments.runner_commit)
                _write(private[0], PINS, raw)
                return f"INPUT PINS spans=2 input_pins_sha256={_digest(raw)}\n"
            kit_raw = _pinned(arguments.kit, arguments.kit_sha256)
            pins_raw = _pinned(arguments.pins, arguments.pins_sha256)
            certificates, routing_raw = build_certificates(arguments.source, kit_raw, pins_raw, run_state,
                                                           arguments.runner_commit, arguments.out,
                                                           synthetic=synthetic)
            write_certificates(private[0], certificates, routing_raw)
            return summary(routing_raw)
        finally:
            os.close(source[0])
    finally:
        os.close(private[0])


def main(argv=None, *, synthetic=False):
    """Exit 0 with one summary line, or 2 with one closed refusal token and nothing read back from custody."""
    from .controls_manifest import RosterIdentifierError

    try:
        line = run(sys.argv[1:] if argv is None else argv, synthetic=synthetic)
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
