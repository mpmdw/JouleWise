#!/usr/bin/env python3
"""Desk tools for the D-079 calibration epoch: watch it, record a window's
battery-float verdict at harvest, and prepare a candidate.

No subcommand authorizes a capture or issues anything.  Only
`battery-verdict` writes under `configs/calibration/`: one new file,
`battery_float_verdicts/<session_id>.json`, created exclusively (never
overwritten) for the operator to commit with the ledger head pin.  It prints
one status line and no count, value or slot.

`check` is READ-ONLY. It authenticates the ACTIVE issued acceptance artifact and
the ledger, then prints how the machine's identity today compares with the epoch
that artifact binds; it does not evaluate a trigger observation and does not
change the D-102 prior-artifact rule. Given `--session-ids`, it additionally
prints a REGISTRATION DRY RUN: for each named ledger session, its kind, its
state and whether that state is terminal, how many slots it declared and how
many are filled and valid, and how many captures are excluded under each named mechanism;
then how many prior-set prefix rows are pending or unresolved, and whether the
registration would be admissible. Every field is a count, a state name or a
mechanism name. The dry run reports no measured value of any kind, because the
pre-registration forbids examining one before the registration's last session is
terminal, and this is the tool one runs BETWEEN capture nights.

For Revision 6, `prepare-candidate` first writes the blind campaign R9 record
at CLOSE and refuses until those bytes are committed; a second invocation can
read B and write the candidate. The cap-rule text and roster locators are required.
For historical revisions `prepare-candidate` writes one file, named with
`--out`; there is no default destination, so this tool cannot write into
`configs/calibration/` by omission. That file is a CANDIDATE, marked
`candidate_not_issued: true`, which the production acceptance loader refuses.
Issuing it is the act of the D-138 transaction -- the single reviewed commit
that swaps the live acceptance and every pin that names it -- and happens only
after the COLD SCIENCE GATE, the fresh-eyes review of the exclusions and the
per-night diagnostics that no one involved in the capture may sit on.

The command derives the successor acceptance from the ledger: it selects corpus
members by the registration (the ledger sessions the capture nights were
reserved under), computes the Decimal statistics, and sets the OPERATIVES --
the three numbers the acceptance actually governs measurement with. They are
the BRACKET SCREEN, the drift below which a measurement window passes without
spending any of its error budget; the BUDGET CEILING, the largest drift the
generation will ever budget for; and the LEVEL SCREEN, the absolute bound above
which a single capture is refused before a window opens. Two more inputs are
named on the command line. The PRIOR-SET PREFIX is the run of ledger rows at or
below the cutoff, which the candidate must account for exactly. The QUANTILE
PROOF is the record showing that the Student-t quantile for this corpus's
realized degrees of freedom was computed correctly, checked two independent
ways, before any threshold derived from it was written down. The quantiles
themselves are computed in 80-digit decimal, but the two-draw PREDICTIONS the
operatives rest on are then evaluated in BINARY64 and recorded as the shortest
decimal that reads back as the same double -- r6's sealed rule string, kept
verbatim so this generation's arithmetic is the predecessor's arithmetic.

Decision ids appear in the artifact and in refusals: D-102 is the acceptance
artifact's own contract (how a generation is derived and what may judge it);
D-109 is the raw-physics and artifact-hash verification the member table rests
on; D-125 fixes the envelope rule that carries operatives from one generation to
the next; D-126 fixes the minimum corpus size and the historical strict screen-below-ceiling
rule. Revision 5 permits zero headroom for its exact epoch. A TRIGGER OBSERVATION is a later capture whose result would oblige the
generation to be re-derived; the candidate lists the conditions, and this tool
never evaluates one.

`prepare-candidate` REFUSES, printing its reason and writing nothing, when: any
registration session is not yet terminal; the `--d125-ruling` reference is
absent; the retained corpus is below its registered floor; a prior-set row is
pending or unresolved; an undisposed valid same-epoch observation lies outside the registration;
a member's stored bytes disagree with its ledger row; or the realized degrees
of freedom fail the quantile proof. Historical registrations allow only n=17
with --ed-ruling and retain the strict bracket-screen-below-budget ceiling
and predecessor screen-challenge refusals. The exact
25G83/v3 Revision 5 epoch requires sealed launch-context pins, 12 retained
members, and the registered W1/W2/W3 count-only stops.
"""

from __future__ import annotations

import argparse
import dataclasses
from decimal import Decimal, ROUND_HALF_EVEN, getcontext, localcontext
import hashlib
import importlib
import json
import math
from pathlib import Path
import re
import stat
import statistics as std_statistics
import subprocess
import sys
import time
import types
from typing import Any, Iterable, Mapping, Sequence

sys.dont_write_bytecode = True
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from joulewise import battery_float, network_time_off  # noqa: E402
from joulewise.calibration_bracketing import (  # noqa: E402
    ACTIVE_ACCEPTANCE_ID,
    ENVELOPE_MINIMUM_CORPUS_N,
    ACCEPTANCE_BOUND_SCHEMA,
    BRACKET_SCREEN_QUANTUM_S,
    D125_SCREEN_FLOOR_S,
    DEFAULT_ACCEPTANCE_BOUND_PATH,
    ESTIMATOR_CODE_PATHS,
    PREFLIGHT_LEVEL_SCREEN_QUANTUM_S,
    PROTOCOL_ID,
    REGISTERED_CORPUS_EXCLUSION_REASONS,
    REVISION_FIVE_EPOCH,
    SCREEN_RULE_FLOORED_RANGE_ENVELOPE,
    load_calibration_acceptance_bound,
    protocol_sha256,
)
from joulewise.calibration_bracketing import _canonical_sha256  # noqa: E402
from joulewise.calibration_dispositions import (  # noqa: E402
    DISPOSITION_REGISTRY_PATH, DISPOSITION_DECISION_ID,
    DISPOSITION_REGISTRY_SHA256, DISPOSITION_MECHANISM,
    DispositionRegistryError, parse_disposition_registry,
)
from joulewise.powermetrics_fiducial import PLATEAU_INSET_S  # noqa: E402
from joulewise.followup_members import checked_member_tables, matching_t1  # noqa: E402
from joulewise.followup_calibration import (  # noqa: E402
    restricted_build,
    restricted_metadata,
    restricted_observation,
    restricted_session_objects,
    restricted_sessions,
    usable_identifier,
)
from joulewise.calibration_ledger import (  # noqa: E402
    BRACKET_SESSION_OPEN_EVENT,
    DEFAULT_HEAD_PIN_PATH,
    DEFAULT_LEDGER_PATH,
    IDENTITY_EPOCH_FIELDS,
    LedgerObservation,
    SESSION_KIND_DERIVATION,
    artifact_hashes,
    content_id_from_artifact_hashes,
    load_calibration_ledger_snapshot,
)
from joulewise.uncertainty_evidence import (  # noqa: E402
    CLOCK_ANCHOR_UNRESOLVED,
    CLOCK_METHOD_V3,
)
from joulewise.adapters.powermetrics import parse_powermetrics_records  # noqa: E402
from joulewise.authentication_io import _read_nofollow_bytes  # noqa: E402


WATCH_FIELDS = ("os_build", "hardware_model", "powermetrics_sha256", "mlx_version")
POWERMETRICS_PATH = Path("/usr/bin/powermetrics")
# Absolute, like every other governed invocation: a PATH-resolved probe could
# report an identity this machine does not have.
SYSCTL_PATH = Path("/usr/sbin/sysctl")


def observe_machine() -> dict[str, str | None]:
    """Read identity only: the sampler binary is hashed, never executed."""
    observed: dict[str, str | None] = {}
    for field, key in (("os_build", "kern.osversion"), ("hardware_model", "hw.model")):
        try:
            observed[field] = subprocess.run(
                [str(SYSCTL_PATH), "-n", key], check=True, capture_output=True,
                text=True, timeout=10,
            ).stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            observed[field] = None
    try:
        observed["powermetrics_sha256"] = hashlib.sha256(
            POWERMETRICS_PATH.read_bytes()
        ).hexdigest()
    except OSError:
        observed["powermetrics_sha256"] = None
    try:
        # Use the same module/version surface as the live writer's T1 vector.
        version = getattr(importlib.import_module("mlx.core"), "__version__", None)
        observed["mlx_version"] = version if isinstance(version, str) and version else None
    except Exception:
        # Optional native dependency: import/link/initialization failure means
        # unavailable, never an assertion that the registered version matches.
        observed["mlx_version"] = None
    return observed


def mismatched_fields(
    expected: Mapping[str, Any], observed: Mapping[str, Any],
) -> tuple[str, ...]:
    """Unknown on either side is a mismatch, including unknown == unknown."""
    return tuple(
        field for field in WATCH_FIELDS
        if not isinstance(expected.get(field), str) or not expected[field]
        or not isinstance(observed.get(field), str) or not observed[field]
        or expected[field] != observed[field]
    )


DRY_RUN_HEADER = "Registration dry run (counts and states only; no measured value)"
# Exit code for `check` when a named registration is NOT admissible.  Distinct
# from the epoch watch's 3 so a caller can tell "the machine has drifted" from
# "the registration is not ready".
DRY_RUN_INADMISSIBLE_EXIT = 5


def refuse_restricted_sessions(snapshot: Any, session_ids: Sequence[str] | None = None) -> None:
    if restricted_sessions(snapshot, session_ids):
        raise PrepareRefusal("no registration authorized for 25G429")


def _refuse_restricted_target_epoch(target_epoch: Any) -> None:
    if (not _complete_epoch(target_epoch)
            or restricted_build(target_epoch, target_epoch)
            or restricted_metadata(target_epoch)):
        raise PrepareRefusal("no registration authorized for 25G429")


def _refuse_restricted_declaration(declaration: Any, *, require_epoch: bool = True) -> None:
    if not isinstance(declaration, Mapping) or restricted_metadata(declaration):
        raise PrepareRefusal("no registration authorized for 25G429")
    if require_epoch or "identity_epoch" in declaration:
        _refuse_restricted_target_epoch(declaration.get("identity_epoch"))


def _refuse_restricted_session_objects(sessions: Any) -> tuple[Any, ...]:
    if (isinstance(sessions, (str, bytes, bytearray, memoryview, Mapping))
            or not isinstance(sessions, Iterable)):
        raise PrepareRefusal("no registration authorized for 25G429")
    materialized = tuple(sessions)
    if restricted_session_objects(materialized):
        raise PrepareRefusal("no registration authorized for 25G429")
    return materialized


def _refuse_restricted_observation(observation: Any) -> None:
    if restricted_observation(observation):
        raise PrepareRefusal("no registration authorized for 25G429")


def _refuse_restricted_member_metadata(member: Any) -> None:
    """Inspect a member mapping's metadata without reading its b_fiducial_s bound."""
    if not isinstance(member, Mapping):
        raise PrepareRefusal("no registration authorized for 25G429")
    if "os_build" in member and restricted_build(member, member):
        raise PrepareRefusal("no registration authorized for 25G429")
    try:
        for key in member:
            if key == "b_fiducial_s":
                continue
            if restricted_metadata(member[key]):
                raise PrepareRefusal("no registration authorized for 25G429")
    except PrepareRefusal:
        raise
    except (AttributeError, KeyError, TypeError, RecursionError) as error:
        raise PrepareRefusal("no registration authorized for 25G429") from error


def registration_dry_run(
    snapshot: Any, session_ids: Sequence[str], *, repo_root: Path | None = None,
    preregistration_sha256: str | None = None, confounded_ids: Sequence[str] = (),
) -> tuple[int, list[str]]:
    """Report whether a registration WOULD be admissible, naming no value.

    CG46 V5 defines `check` as the desk epoch watch AND a registration dry run.
    Blindness binds here exactly as it binds `prepare-candidate`, because this
    is the tool one runs BETWEEN capture nights: every line below is a count, a
    state name or a mechanism name, and no line can carry a bound, a screen, a
    statistic or a member's value.  The slot counts come from the session
    record's own `declared_slots` and `finalized_slots` -- the LENGTH of each,
    never the slot objects -- so an open session reports its progress without
    anything reading a captured value.

    A Revision 5 registration's battery lines come from the shared collector
    (`authenticate_battery_epoch`, through `authenticate_committed_verdict`)
    and the shared decision (`battery_epoch_policy`), read from the checkout
    that holds the ledger (``repo_root``, by default the ledger's ``runs/``
    parent).  ``confounded_ids`` is `prepare-candidate`'s
    `--battery-confounded-session-id` declaration, with the issuer's meaning.

    The parity promise (consumer-drift final texts v1.1 §3.11).  List A,
    mirrored: the dry run says "no" wherever `prepare-candidate` refuses on
    one of these, and the answer agrees on both tools: (1) the ledger refusal
    (`refuse_ledger`); (2) a named session absent, not derivation-kind, or not
    terminal; (3) repeated ids, and a session named both as registration and
    confounded; (4) the registration digest missing on a Revision 5
    registration; (5) the battery gate for every computed window (custody,
    record, disagreement), through the seam; (6) the confounded declaration's
    exact-set check and the one-replacement bound; (7) A-7 foreign rows;
    (8) pending or unresolved prior-set rows.  List B, not mirrored (issuer
    only): the predecessor acceptance; the registration-text pins (`os_build`,
    `powermetrics`, Revision 5 launch-context pins); the corpus floor; the
    night count and W1/W2/W3 order; the slot count; W1 futility; the W3 rule;
    member custody, plateau inset and screens.  Every list B refusal is a
    written-ruling, re-naming or restore matter; none is cured by a capture.
    """

    lines = ["", DRY_RUN_HEADER]
    try:
        refuse_restricted_sessions(snapshot)
        refuse_restricted_sessions(snapshot, session_ids)
        refuse_restricted_sessions(snapshot, confounded_ids)
    except PrepareRefusal as refusal:
        return DRY_RUN_INADMISSIBLE_EXIT, [
            *lines, "registration admissible for prepare-candidate: no", f"  blocker: {refusal.reason}",
        ]
    blockers: list[str] = []
    by_id = snapshot.bracket_session_by_id
    root = Path(snapshot.ledger_path).resolve().parent.parent if repo_root is None else Path(repo_root)
    battery_gate_blocked = False
    for refuse in (lambda: refuse_ledger(snapshot),
                   lambda: refuse_repeated_sessions(session_ids),
                   lambda: refuse_repeated_sessions(confounded_ids),
                   lambda: refuse_named_both(session_ids, confounded_ids)):
        try:
            refuse()
        except PrepareRefusal as refusal:
            blockers.append(refusal.reason)
            battery_gate_blocked = True
    eligible_named = [session_id for session_id in session_ids
                      if _battery_eligible(by_id.get(session_id))]
    target_epoch: dict[str, Any] | None = None
    if eligible_named:
        try:
            target_epoch = registration_target_epoch(snapshot, eligible_named)
        except PrepareRefusal as refusal:
            blockers.append(refusal.reason)
            battery_gate_blocked = True
    epoch: AuthenticatedBatteryEpoch | None = None
    if not battery_gate_blocked and target_epoch is not None:
        if target_epoch != REVISION_FIVE_EPOCH:
            epoch = unauthenticated_battery_epoch(snapshot, session_ids, target_epoch)
        elif preregistration_sha256 is None:
            for session_id in eligible_named:
                blockers.append(f"session {session_id}: --preregistration and "
                                "--preregistration-sha256 are required")
            battery_gate_blocked = True
        else:
            try:
                epoch = authenticate_battery_epoch(
                    snapshot, session_ids, repo_root=root, target_epoch=target_epoch,
                    preregistration_sha256=preregistration_sha256,
                )
            except battery_float.BatteryVerdictRefusal as refusal:
                blockers.append(_dry_run_refusal_line(refusal, session_ids))
                battery_gate_blocked = True
            except PrepareRefusal as refusal:
                blockers.append(refusal.reason)
                battery_gate_blocked = True
    verdicts = {verdict.session_id: verdict for verdict in (epoch.verdicts if epoch else ())}
    for session_id in session_ids:
        session = by_id.get(session_id)
        if session is None:
            blockers.append(f"session {session_id} is not in the ledger")
            lines.append(f"{session_id}: absent")
            continue
        terminal = session.state in TERMINAL_SESSION_STATES
        if session.session_kind != SESSION_KIND_DERIVATION:
            blockers.append(
                f"session {session_id} is kind {session.session_kind!r}, not derivation"
            )
        if not terminal:
            blockers.append(f"session {session_id} is {session.state!r}, not terminal")
        excluded: dict[str, int] = {}
        # The bundle reads that classify exclusions live ONLY inside this
        # branch.  Not because reading is itself a leak -- nothing read here is
        # printed -- but because a gate that no path can go around is a
        # guarantee, while a reviewed one is a promise.  `finalized_slots` is
        # non-empty for an open session too, so removing this `if` really does
        # open bundles mid-campaign.
        if terminal:
            if battery_gate_blocked:
                # No member is read while the battery gate is blocked.
                continue
            verdict = verdicts.get(session_id)
            if verdict is not None:
                label = verdict.status.removeprefix("battery_float_")
                lines.append(f"{session_id}: battery={label} recorded={label}")
                if verdict.status != "pass":
                    lines.append(
                        f"{session_id}: kind={session.session_kind} state={session.state} "
                        f"terminal=yes declared={len(session.declared_slots)} "
                        f"filled={len(session.finalized_slots)} valid=0 excluded=battery_{label}"
                    )
                    blockers.append(f"session {session_id}: battery={label}")
                    continue
            for observation in session.finalized_slots.values():
                if observation.classification_disposition != "valid":
                    continue
                try:
                    evidence, _ = _read_member_evidence(observation)
                except PrepareRefusal as refusal:
                    blockers.append(refusal.reason)
                    continue
                resolved, detail = anchor_v3_replay_outcome(evidence)
                if not resolved:
                    mechanism = detail or "unknown"
                    excluded[mechanism] = excluded.get(mechanism, 0) + 1
                    if detail not in REGISTERED_CORPUS_EXCLUSION_REASONS:
                        blockers.append(
                            f"session {session_id}: unregistered exclusion "
                            f"mechanism {detail!r}"
                        )
        valid_count = sum(
            row.classification_disposition == "valid"
            for row in session.finalized_slots.values()
        )
        lines.append(
            f"{session_id}: kind={session.session_kind} state={session.state} "
            f"terminal={'yes' if terminal else 'no'} "
            f"declared={len(session.declared_slots)} "
            f"filled={len(session.finalized_slots)} valid={valid_count} "
            f"excluded={_excluded_summary(excluded)}"
        )
    if confounded_ids:
        lines.append("battery-confounded declared: " + ", ".join(confounded_ids))
    unresolved = sum(
        1
        for observation in snapshot.observations
        if observation.content_id is None
        or observation.classification_disposition not in PRIOR_SET_DISPOSITIONS
    )
    if epoch is not None and not battery_gate_blocked:
        blockers.extend(dry_run_battery_blockers(
            battery_epoch_policy(epoch, declared=frozenset(confounded_ids))))
    # A COUNT, not the attempt ids: naming rows invites reading them, and the
    # count is all a desk decision needs.
    lines.append(f"prefix pending or unresolved rows: {unresolved}")
    if unresolved:
        blockers.append("prior set holds pending or unresolved attempts")
    lines.append(
        "registration admissible for prepare-candidate: "
        + ("yes" if not blockers else "no")
    )
    for blocker in blockers:
        lines.append(f"  blocker: {blocker}")
    return (0 if not blockers else DRY_RUN_INADMISSIBLE_EXIT), lines


# The dry run's rendering of the seam's four refusal codes (§3.3).
DRY_RUN_TEXT = {
    "custody_failure": "battery custody failure: {detail}",
    "record_unauthenticated": "battery harvest verdict missing or uncommitted ({detail})",
    "verdict_mismatch": "battery harvest verdict cannot be re-established ({detail})",
    "registration_digest_required": "--preregistration and --preregistration-sha256 are required",
}


def _dry_run_refusal_line(refusal: Any, session_ids: Sequence[str]) -> str:
    template = DRY_RUN_TEXT.get(refusal.code)
    text = (template.format(detail=refusal.detail) if template is not None
            else f"battery verdict refused ({refusal.code}): {refusal}")
    named = "session" if refusal.session_id in session_ids else "computed session"
    return f"{named} {refusal.session_id}: {text}"


def _excluded_summary(excluded: Mapping[str, int]) -> str:
    """Exclusion mechanisms and their counts, in a fixed order."""

    if not excluded:
        return "none"
    return ",".join(f"{name}:{count}" for name, count in sorted(excluded.items()))


def check(args: argparse.Namespace) -> int:
    errors: list[str] = []
    expected: dict[str, Any] = {}
    acceptance = load_calibration_acceptance_bound(args.acceptance)
    if (
        acceptance is None or acceptance.get("artifact_role") != "issued"
        or acceptance.get("acceptance_id") != ACTIVE_ACCEPTANCE_ID
        or not isinstance(acceptance.get("identity_epoch"), Mapping)
    ):
        errors.append("acceptance: invalid or not ACTIVE issued acceptance")
    else:
        epoch = acceptance["identity_epoch"]
        expected.update({field: epoch.get(field) for field in WATCH_FIELDS[:2]})

    # The desk watch compares IDENTITY fields; it never reads a capture bundle,
    # so it must not require the custody directories to exist.  A watch that
    # did would pass only on the machine that captured the corpus (whose
    # absolute custody paths the fixture ledger records) and refuse everywhere
    # else, including CI and a freshly cut measurement clone.  `prepare-candidate`
    # loads the same way and authenticates each member's bytes itself.
    snapshot = load_calibration_ledger_snapshot(
        args.ledger, args.head_pin, require_committed_pin=True,
        verify_custody=False, mode="read_replay", repo_root=args.repo_root,
    )
    if snapshot.refusal_reasons:
        errors.append("ledger: " + ", ".join(snapshot.refusal_reasons))
    elif not snapshot.receipts:
        errors.append("ledger: no last row with T1 bindings")
    else:
        # Do not silently substitute an older row if the physical last row
        # lacks T1 (e.g. an abort/control receipt); report unavailable instead.
        t1 = snapshot.receipts[-1].get("t1_bindings")
        if not isinstance(t1, Mapping):
            errors.append("ledger: last row has no T1 bindings")
        else:
            expected.update({field: t1.get(field) for field in WATCH_FIELDS[2:]})

    observed = observe_machine()
    mismatches = mismatched_fields(expected, observed)
    preregistration_lines: list[str] = []
    # The comparison's verdict travels ONLY in the appended block and its own
    # rc flag: putting it into `errors` would print it in the middle of the
    # watch table on a mismatch and break the byte-identity of the watch's own
    # output, which is the property the flag must never touch.
    preregistration_failed = False
    preregistration_target_error: str | None = None
    target_pins = None
    text = ""
    if args.preregistration is not None:
        try:
            preregistration_bytes = Path(args.preregistration).read_bytes()
            text = preregistration_bytes.decode("utf-8")
            target_pins = legacy_registration_target(text)
            _, registered_powermetrics = target_pins
        except (OSError, UnicodeDecodeError, PrepareRefusal) as error:
            preregistration_lines.append(f"pre-registration: unusable ({error})")
            preregistration_failed = True
            preregistration_target_error = str(error)
        else:
            agrees = observed.get("powermetrics_sha256") == registered_powermetrics
            preregistration_lines.append(
                f"pre-registered powermetrics sha256 {registered_powermetrics}: "
                + ("match" if agrees else "MISMATCH — the registration is void")
            )
            if not agrees:
                preregistration_failed = True
            if (args.preregistration_sha256 is not None
                    and hashlib.sha256(preregistration_bytes).hexdigest()
                    != args.preregistration_sha256):
                preregistration_lines.append("pre-registration sha256: MISMATCH")
                preregistration_failed = True
    print("Desk epoch watch (identity comparison only; no capture authorization)")
    print(f"ACTIVE acceptance: {ACTIVE_ACCEPTANCE_ID}")
    print(f"{'field':<22} {'expected':<64} {'observed':<64} status")
    for field in WATCH_FIELDS:
        baseline = expected.get(field) or "unavailable"
        current = observed.get(field) or "unavailable"
        status = "MISMATCH" if field in mismatches else "match"
        print(f"{field:<22} {baseline:<64} {current:<64} {status}")
    for error in errors:
        print(error)
    if mismatches:
        print("mismatched fields: " + ", ".join(mismatches))
    # Appended only when --preregistration is given, so the watch's own output
    # stays byte-identical without it.
    for line in preregistration_lines:
        print(line)
    # The epoch-watch output above is byte-identical whether or not a
    # registration was named; the dry run only ever APPENDS.
    # An empty `--session-ids` value leaves the historical watch unchanged.
    # A named Revision 6 registration also authenticates its prospective
    # zero-session state before the first window.
    try:
        named = list(_session_names(args.session_ids, watch=True))
        confounded = list(_session_names(getattr(args, "battery_confounded_session_id", ())))
    except PrepareRefusal as refusal:
        print(f"  blocker: {refusal.reason}")
        return DRY_RUN_INADMISSIBLE_EXIT
    if not named and not (args.preregistration is not None and "# Revision 6 (" in text):
        return 3 if errors or mismatches or preregistration_failed else 0
    digest = (args.preregistration_sha256 if args.preregistration is not None
              and not any(line.startswith("pre-registration: unusable")
                          or "sha256: MISMATCH" in line for line in preregistration_lines)
              else None)
    if target_pins is not None:
        try:
            refuse_restricted_sessions(snapshot)
            require_registration_pins(snapshot, named + confounded, target_pins)
        except PrepareRefusal as refusal:
            preregistration_target_error = refusal.reason
    if preregistration_target_error is not None:
        if "# Revision 6 (" in text:
            dry_run_code, lines = DRY_RUN_INADMISSIBLE_EXIT, [
                "", "Revision 6 blind count rule", f"  blocker: {preregistration_target_error}",
            ]
        else:
            dry_run_code, lines = DRY_RUN_INADMISSIBLE_EXIT, [
                "", DRY_RUN_HEADER, "registration admissible for prepare-candidate: no",
                f"  blocker: {preregistration_target_error}",
            ]
    elif args.preregistration is not None and "# Revision 6 (" in text:
        try:
            if digest is None:
                raise PrepareRefusal("Revision 6 requires authenticated preregistration")
            declaration = revision_six_declaration(text)
            dry_run_code, lines = revision_six_dry_run(snapshot, named, declaration,
                getattr(args, "harvest_record", ()), repo_root=Path(args.repo_root),
                preregistration_sha256=digest,
                confounded_ids=confounded)
        except PrepareRefusal as refusal:
            dry_run_code, lines = DRY_RUN_INADMISSIBLE_EXIT, [f"  blocker: {refusal}"]
    else:
        dry_run_code, lines = registration_dry_run(
            snapshot, named, repo_root=args.repo_root, preregistration_sha256=digest,
            confounded_ids=confounded)
    for line in lines:
        print(line)
    if preregistration_failed and digest is None and dry_run_code == 0:
        print("  blocker: pre-registration sha256 mismatch")
        return DRY_RUN_INADMISSIBLE_EXIT
    # When a registration is named, the ANSWER is the registration's: the epoch
    # watch above still prints in full, but an epoch that has drifted is the
    # whole reason a new corpus is being captured, so it must not mask the
    # question the caller actually asked.
    return dry_run_code


# ---------------------------------------------------------------------------
# prepare-candidate (ruling 46 R-a A3 / R-b V5 / V7; addendum A-2, A-3, A-4, A-7)
# ---------------------------------------------------------------------------
# The pre-registration's operative rules.  The screen floor, the two quanta and
# the screen-rule NAME are imported from `joulewise.calibration_bracketing`,
# which is their ONE home: the issuer that emits a row and the validator that
# admits it must not carry two copies of the same number.
#
# The predecessor's maximum plus its range: the second recorded diagnostic, a
# RULED literal (CG46 addendum A-4 corrected the last digits), so it is stated
# here rather than derived -- and then checked at run time against the
# predecessor's own statistics, so the literal cannot outlive the artifact it
# describes.  The level-screen threshold is NOT restated: it is read from the
# authenticated predecessor, which is its one home.
R6_MAXIMUM_PLUS_RANGE_S = Decimal("0.04262208300415633")
SCREEN_CHALLENGE_MEMBER_LIMIT = 2
# D-126 cl.2's SUCCESSOR_MINIMUM_CORPUS_SIZE, a corpus-SIZE floor (addendum A-2).
SUCCESSOR_MINIMUM_CORPUS_SIZE = 19
REVISION_FIVE_MINIMUM_CORPUS_SIZE = 12
DISPOSITION_REGISTRY = DISPOSITION_REGISTRY_PATH
# The dispositions an ISSUED artifact's prior set may carry (the validator's
# `allowed_prior_dispositions` for role `issued`).
PRIOR_SET_DISPOSITIONS = ("valid", "systematic-invalid", "ordinary-invalid")
# The one alternative floor the pre-registration and CG46 A-2 name, and the only
# value `--ed-ruling` licenses.
# ONE home: the validator's hard bound for envelope rows IS the only ruled
# departure below 19 (CG46 addendum A-2), so the issuer imports it rather than
# restating the digit -- two homes for one ruled number could drift apart.
RULED_ALTERNATIVE_CORPUS_SIZE = ENVELOPE_MINIMUM_CORPUS_N
# The pre-registered schedule: three agent-free nights of twelve declared slots.
PREREGISTERED_NIGHT_COUNT = 3
PREREGISTERED_SLOTS_PER_NIGHT = 12
# What the emitted bytes authorize, said in words rather than as a boolean.
CANDIDATE_LICENCE = (
    "These bytes license nothing: no measurement window, no claim, no "
    "threshold. No tool may load them as authority; the production loader "
    "refuses them by artifact_role."
)
PRESENTATION_QUANTUM_S = Decimal("0.000000000000000001")
DECIMAL_WORK_PRECISION = 80
# The screen rule this generation is DERIVED under is a property of the RULE,
# not of which arm of the `max` happened to win: every generation derived under
# the pre-registration's D-125 envelope
# `S = max(range quantized 1e-6 ROUND_HALF_EVEN, D125_SCREEN_FLOOR_S)` registers
# `SCREEN_RULE_FLOORED_RANGE_ENVELOPE`, whether the range or the floor won.
# Naming the rule by the realized branch would make the registered rule a
# function of the data, which is exactly what a pre-registration forbids -- and
# it would put the ordinary case in the wrong bucket, because a corpus at the
# n = 19 floor has a range just BELOW D125_SCREEN_FLOOR_S and takes the floor arm.
# 100 significant digits of pi, used only by the Student-t quantile's Beta
# normalizer for ODD degrees of freedom (Gamma(1/2) = sqrt(pi) cancels for even
# df and does not for odd).  The digits beyond `DECIMAL_WORK_PRECISION` are
# INERT, not spare accuracy: Decimal rounds this literal into the working
# context the first time it takes part in an operation, so 80 of them are used
# and the rest are guard digits that keep the constant correct if the working
# precision is ever raised.  They are kept for that reason and for none other.
# The proof route computes pi by Machin's formula instead of reading this
# constant, so a mistyped digit here surfaces as a quantile-proof failure.
_PI = Decimal(
    "3.14159265358979323846264338327950288419716939937510"
    "58209749445923078164062862089986280348253421170680"
)
QUANTILE_METHOD = (
    "regularized incomplete beta (Lentz continued fraction) inverted by "
    "bisection in 80-digit decimal; exact for both even and odd degrees of "
    "freedom"
)
# Copied verbatim from r6's artifact: this string sits inside the sealed
# derivation set, so a paraphrase would change the digest of an identical
# derivation.
TWO_DRAW_PREDICTION_RULE = (
    "prediction_p_two_draw_s = t(p, n-1) * sample_sd_presentation_s * sqrt(2), "
    "evaluated in binary64 and recorded as its shortest round-tripping decimal"
)
WITHIN_WINDOW_TWO_DRAW_PREDICTION_RULE = (
    "prediction_p_within_window_two_draw_s = t(p, n-K) * "
    "s_within_presentation_s * sqrt(2), evaluated in binary64 and "
    "recorded as its shortest round-tripping decimal"
)
# Canonical sha256 of the sealed E1 declaration's policy objects (listed at
# revision_six_declaration). Pins vary at seal; registered rules do not. An
# unsupported sealed amendment refuses instead of executing a different rule.
REVISION_SIX_POLICY_SHA256 = "dfa1ec736de6a9a8cab71a7d2e0bd0732df3ad733af8a2908fa58e4ceb0bfeff"
REVISION_SIX_SESSION_ID_PATTERN = r"^d079-epoch-25g83-r6-[0-9]{8}T[0-9]{4}Z$"
# The pre-registration (`~:131-134`) forbids issuing on a df whose quantile is
# not PROVEN in the artifact's own record.  Two independent bounds, both
# checked for the realized df before anything is written.
QUANTILE_PROOF_MINIMUM_AGREEMENT_DIGITS = 30
QUANTILE_PROOF_MAXIMUM_FORWARD_RESIDUAL = Decimal(1).scaleb(-30)
QUANTILE_PROOF_PROBABILITIES = ("0.975", "0.995")


# Result memo for the two quantile routes (speed only; b5 under-90 lane).
# `build_quantile_proof(df)` and `student_t_quantile(p, df)` are pure functions
# of their arguments, of the module bindings they read and of the CALLER's
# Decimal context (each copies it through `localcontext`, and the proof
# quantizes, rounds and formats in it).  Validating an issued revision-6
# acceptance artifact recomputes both for its realized df, about two seconds
# per validation, and the block-5 analysis validates the same artifact many
# times per process.  A memo entry is keyed by the exact typed arguments, the
# caller's complete Decimal context (precision, rounding, exponent limits,
# capitals, clamp and enabled traps) and the current objects of every module
# binding either route reads, so a patched helper or bound is a different key.
# Only returned values are kept (a refusal or error is recomputed every time),
# a hit returns a deep copy, and a hit raises in the caller's context exactly
# the flags the computation raised there.  Like `_machin_pi`'s per-precision
# cache it changes no value.
_DECIMAL_MEMO_BINDINGS = (
    "DECIMAL_WORK_PRECISION", "QUANTILE_PROOF_MINIMUM_AGREEMENT_DIGITS",
    "QUANTILE_PROOF_MAXIMUM_FORWARD_RESIDUAL", "QUANTILE_PROOF_PROBABILITIES", "_PI",
    "_half_integer_gamma", "_half_integer_beta", "_beta_continued_fraction",
    "regularized_incomplete_beta", "student_t_survival", "student_t_quantile",
    "_decimal_arctan", "_machin_pi", "student_t_absolute_cdf_closed_form",
    "student_t_quantile_closed_form", "_agreement_digits",
)


def _decimal_context_key(context: Any) -> tuple:
    return (
        context.prec, context.rounding, context.Emin, context.Emax, context.capitals, context.clamp,
        tuple(sorted(signal.__name__ for signal, enabled in context.traps.items() if enabled)),
    )


def _decimal_memo(function: Any) -> Any:
    import copy
    import functools

    entries: dict[tuple, tuple[Any, frozenset]] = {}

    @functools.wraps(function)
    def memoized(*args: Any) -> Any:
        context = getcontext()
        namespace = globals()
        key = (
            tuple((type(argument), argument) for argument in args),
            _decimal_context_key(context),
            tuple(namespace.get(name) for name in _DECIMAL_MEMO_BINDINGS),
        )
        try:
            entry = entries.get(key)
        except TypeError:  # an unhashable argument: never memoized
            return function(*args)
        if entry is None:
            before = [signal for signal, raised in context.flags.items() if raised]
            context.clear_flags()
            try:
                value = function(*args)
            finally:
                raised = frozenset(signal for signal, flag in context.flags.items() if flag)
                for signal in before:
                    context.flags[signal] = True
            entry = entries[key] = (value, raised)
        else:
            for signal in entry[1]:
                context.flags[signal] = True
        return copy.deepcopy(entry[0])

    memoized.cache_entries = entries
    return memoized


def _half_integer_gamma(twice_argument: int) -> tuple[Decimal, int]:
    """Gamma(twice_argument / 2) as (rational factor, power of sqrt(pi)).

    Splitting the sqrt(pi) out keeps the Beta normalizer exact: for even df the
    powers cancel to zero and no transcendental enters at all, and for odd df
    exactly one factor of pi survives.
    """

    if twice_argument <= 0:
        raise ValueError("gamma argument must be positive")
    if twice_argument % 2 == 0:
        return Decimal(math.factorial(twice_argument // 2 - 1)), 0
    half = (twice_argument - 1) // 2
    numerator = Decimal(math.factorial(2 * half))
    denominator = Decimal(4) ** half * Decimal(math.factorial(half))
    return numerator / denominator, 1


def _half_integer_beta(twice_a: int, twice_b: int) -> Decimal:
    """B(twice_a/2, twice_b/2) for half-integer arguments."""

    gamma_a, power_a = _half_integer_gamma(twice_a)
    gamma_b, power_b = _half_integer_gamma(twice_b)
    gamma_ab, power_ab = _half_integer_gamma(twice_a + twice_b)
    power = power_a + power_b - power_ab
    value = gamma_a * gamma_b / gamma_ab
    if power == 0:
        return value
    if power == 1:
        return value * _PI.sqrt()
    if power == 2:
        return value * _PI
    raise ValueError(f"unsupported sqrt(pi) power {power}")


def _beta_continued_fraction(x: Decimal, a: Decimal, b: Decimal) -> Decimal:
    """Lentz evaluation of the incomplete-beta continued fraction."""

    tiny = Decimal(1).scaleb(-60)
    tolerance = Decimal(1).scaleb(-55)
    qab, qap, qam = a + b, a + 1, a - 1
    c = Decimal(1)
    d = 1 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1 / d
    result = d
    for step in range(1, 500):
        step_d = Decimal(step)
        step2 = 2 * step_d
        numerator = step_d * (b - step_d) * x / ((qam + step2) * (a + step2))
        d = 1 + numerator * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + numerator / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        result *= d * c
        numerator = -(a + step_d) * (qab + step_d) * x / ((a + step2) * (qap + step2))
        d = 1 + numerator * d
        if abs(d) < tiny:
            d = tiny
        c = 1 + numerator / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        result *= delta
        if abs(delta - 1) < tolerance:
            return result
    raise ArithmeticError("incomplete beta continued fraction did not converge")


def regularized_incomplete_beta(x: Decimal, twice_a: int, twice_b: int) -> Decimal:
    """I_x(twice_a/2, twice_b/2) for half-integer parameters."""

    if x <= 0:
        return Decimal(0)
    if x >= 1:
        return Decimal(1)
    a = Decimal(twice_a) / 2
    b = Decimal(twice_b) / 2
    front = (a * x.ln() + b * (1 - x).ln()).exp() / _half_integer_beta(twice_a, twice_b)
    if x < (a + 1) / (a + b + 2):
        return front * _beta_continued_fraction(x, a, b) / a
    return 1 - front * _beta_continued_fraction(1 - x, b, a) / b


def student_t_survival(t: Decimal, degrees_of_freedom: int) -> Decimal:
    """P(T > t) for Student's t with the given (even OR odd) df, t >= 0."""

    df = Decimal(degrees_of_freedom)
    return regularized_incomplete_beta(df / (df + t * t), degrees_of_freedom, 1) / 2


@_decimal_memo
def student_t_quantile(probability: str, degrees_of_freedom: int) -> Decimal:
    """The two-sided upper quantile t(p, df), bisected to full precision.

    r6's recorded quantiles came from an EVEN-degree-of-freedom closed form
    (Abramowitz & Stegun 26.7.4).  A successor corpus of retained n = 20 has
    df = 19, so that path cannot be reused; this one is exercised on both
    parities by the tests and reproduces r6's df = 16 pins to 20 places.
    """

    if degrees_of_freedom < 1:
        raise ValueError("degrees of freedom must be at least 1")
    # The accuracy of a claim-bearing quantile must not follow whatever Decimal
    # context the CALLER happens to be in: a bare call at the interpreter
    # default (prec 28) silently loses the last digits.  Pin it here.
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        target = Decimal(1) - Decimal(probability)
        low, high = Decimal(0), Decimal(100)
        for _ in range(300):
            middle = (low + high) / 2
            if student_t_survival(middle, degrees_of_freedom) > target:
                low = middle
            else:
                high = middle
        return +((low + high) / 2)


def _decimal_arctan(x: Decimal) -> Decimal:
    """arctan(x) by Euler's series, which converges for every real x.

    Euler's form `sum_n (2^2n (n!)^2 / (2n+1)!) * x^(2n+1) / (1+x^2)^(n+1)` is
    used instead of the Gregory series precisely because it does not diverge
    for |x| > 1, and the quantile bisection walks t over (0, 100).
    """

    # Euler's terms decay like (x^2/(1+x^2))^n, which crawls for large |x|
    # (at x = 22 the ratio is 0.998).  Reflect into |x| <= 1 first, where the
    # ratio is at most 1/2, so the series is fast for every argument the
    # quantile bisection produces.  `_machin_pi` only ever asks for arctan(1/5)
    # and arctan(1/239), so this branch cannot recurse into it.
    if x < 0:
        return -_decimal_arctan(-x)
    if x > 1:
        return _machin_pi() / 2 - _decimal_arctan(1 / x)
    x_squared = x * x
    denominator = 1 + x_squared
    term = x / denominator
    total = term
    tolerance = Decimal(1).scaleb(-(DECIMAL_WORK_PRECISION + 10))
    for n in range(1, 4000):
        term *= Decimal(2 * n) * x_squared / (Decimal(2 * n + 1) * denominator)
        total += term
        if abs(term) < tolerance:
            return total
    raise ArithmeticError("arctan series did not converge")


_MACHIN_PI_BY_PRECISION: dict[int, Decimal] = {}


def _machin_pi() -> Decimal:
    """pi = 16 arctan(1/5) - 4 arctan(1/239), computed, never transcribed.

    The proof route must share NOTHING with the quantile route, and the
    quantile's Beta normalizer uses the transcribed `_PI`.  Computing pi here
    means a mistyped digit in that constant shows up as a proof failure.
    """

    precision = getcontext().prec
    cached = _MACHIN_PI_BY_PRECISION.get(precision)
    if cached is None:
        cached = 16 * _decimal_arctan(Decimal(1) / 5) - 4 * _decimal_arctan(
            Decimal(1) / 239
        )
        _MACHIN_PI_BY_PRECISION[precision] = cached
    return cached


def student_t_absolute_cdf_closed_form(t: Decimal, degrees_of_freedom: int) -> Decimal:
    """P(|T| <= t) by the exact Abramowitz & Stegun finite forms.

    26.7.3 (odd df) and 26.7.4 (even df) are FINITE sums, exact for every
    integer df, and they share no code with the incomplete-beta continued
    fraction that `student_t_quantile` inverts.  `theta = arctan(t / sqrt(df))`,
    so `cos^2(theta) = df / (df + t^2)` and `sin(theta) = t / sqrt(df + t^2)`
    are algebraic; only the odd-df `theta` term needs a transcendental.
    """

    df = degrees_of_freedom
    df_decimal = Decimal(df)
    cos_squared = df_decimal / (df_decimal + t * t)
    cos_theta = cos_squared.sqrt()
    sin_theta = t / (df_decimal + t * t).sqrt()
    if df % 2 == 0:
        # 26.7.4: sin(theta) * [1 + (1/2)cos^2 + (1*3)/(2*4) cos^4 + ...]
        total = Decimal(1)
        coefficient = Decimal(1)
        power = Decimal(1)
        for k in range(1, df // 2):
            coefficient *= Decimal(2 * k - 1) / Decimal(2 * k)
            power *= cos_squared
            total += coefficient * power
        return sin_theta * total
    theta = _decimal_arctan(t / df_decimal.sqrt())
    if df == 1:
        return 2 * theta / _machin_pi()
    # 26.7.3: (2/pi) * [theta + sin(theta) * (cos + (2/3)cos^3 + ...)]
    coefficient = Decimal(1)
    power = cos_theta
    inner = power
    for k in range(1, (df - 1) // 2):
        coefficient *= Decimal(2 * k) / Decimal(2 * k + 1)
        power *= cos_squared
        inner += coefficient * power
    return 2 * (theta + sin_theta * inner) / _machin_pi()


def student_t_quantile_closed_form(probability: str, degrees_of_freedom: int) -> Decimal:
    """The same quantile, inverted from the A&S closed form instead."""

    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        target = 2 * Decimal(probability) - 1
        low, high = Decimal(0), Decimal(100)
        for _ in range(300):
            middle = (low + high) / 2
            if student_t_absolute_cdf_closed_form(middle, degrees_of_freedom) < target:
                low = middle
            else:
                high = middle
        return +((low + high) / 2)


def _agreement_digits(left: Decimal, right: Decimal) -> int:
    """Significant decimal digits on which two positive values agree."""

    if left == right:
        return DECIMAL_WORK_PRECISION
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        relative = abs(left - right) / abs(left)
        return int(-relative.log10())


@_decimal_memo
def build_quantile_proof(degrees_of_freedom: int) -> dict[str, Any]:
    """Prove the REALIZED df's quantiles two ways, or refuse (pre-registration).

    (i) forward check: the survival function evaluated AT the returned quantile
    reproduces `1 - p`; (ii) independent route: the A&S closed form, inverted by
    its own bisection, agrees with the continued-fraction quantile.  Neither
    check can pass on a quantile the other route would not produce.
    """

    quantiles: dict[str, str] = {}
    residuals: dict[str, str] = {}
    agreement: dict[str, int] = {}
    for probability in QUANTILE_PROOF_PROBABILITIES:
        value = student_t_quantile(probability, degrees_of_freedom)
        with localcontext() as context:
            context.prec = DECIMAL_WORK_PRECISION
            residual = abs(
                student_t_survival(value, degrees_of_freedom)
                - (Decimal(1) - Decimal(probability))
            )
        independent = student_t_quantile_closed_form(probability, degrees_of_freedom)
        digits = _agreement_digits(value, independent)
        if residual > QUANTILE_PROOF_MAXIMUM_FORWARD_RESIDUAL:
            raise PrepareRefusal(
                f"quantile_proof_failed: df {degrees_of_freedom} p {probability} "
                f"forward residual {residual} exceeds "
                f"{QUANTILE_PROOF_MAXIMUM_FORWARD_RESIDUAL}"
            )
        if digits < QUANTILE_PROOF_MINIMUM_AGREEMENT_DIGITS:
            raise PrepareRefusal(
                f"quantile_proof_failed: df {degrees_of_freedom} p {probability} "
                f"closed-form agreement {digits} digits is below "
                f"{QUANTILE_PROOF_MINIMUM_AGREEMENT_DIGITS}"
            )
        quantiles[probability] = str(
            +value.quantize(Decimal(1).scaleb(-20), rounding=ROUND_HALF_EVEN)
        )
        residuals[probability] = f"{residual:.3E}"
        agreement[probability] = digits
    return {
        "degrees_of_freedom": degrees_of_freedom,
        "probabilities": list(QUANTILE_PROOF_PROBABILITIES),
        "quantiles": quantiles,
        "forward_residuals": residuals,
        "forward_residual_bound": str(QUANTILE_PROOF_MAXIMUM_FORWARD_RESIDUAL),
        "closed_form_agreement_digits": agreement,
        "closed_form_agreement_bound": QUANTILE_PROOF_MINIMUM_AGREEMENT_DIGITS,
        "closed_form_method": (
            "Abramowitz & Stegun 26.7.3 (odd df) / 26.7.4 (even df) finite "
            "closed form, inverted by bisection; pi by Machin's formula"
        ),
        "precision": DECIMAL_WORK_PRECISION,
        "bounds_origin": (
            "issuer-declared bounds, stated in the pre-registration's "
            "quantile-proof clause and recorded here in the candidate: a "
            "forward residual of at most 1e-30 and agreement of at least 30 "
            "significant digits between the two routes, each chosen tighter "
            "than the 20 published digits the artifact records and looser than "
            "the agreement the implementation realizes"
        ),
    }


def two_draw_prediction_lexeme(quantile: Decimal, sample_sd_lexeme: str) -> str:
    """r6's rule verbatim: the binary64 product's shortest round-tripping decimal.

    Python's `repr` of a float IS that shortest round-tripping decimal; the
    sealed rule string states the property, and this docstring must not drift
    from it.
    """

    return repr(float(quantile) * float(sample_sd_lexeme) * math.sqrt(2))


def _repo_relative_custody(custody_locator: str, attempt_id: str, repo_root: Path) -> str:
    """The member's evidence directory as r6 stores it: relative to the repo.

    Both consumers join it back with `repo_root / member["source_directory"]`
    (`tests/verify_calibration_acceptance_corpus.py`,
    `scripts/reissue_calibration_acceptance.py`), and `pathlib` DISCARDS the
    root when the right operand is absolute -- so an absolute path here would
    verify on this machine and on no other, silently.
    """

    try:
        return Path(custody_locator).resolve().relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError as error:
        raise PrepareRefusal(
            f"member {attempt_id}: custody {custody_locator} lies outside the "
            "repository, so no repo-relative source_directory exists"
        ) from error


def _canonical_relative_parts(value: str, label: str) -> tuple[str, ...]:
    """Check a stored POSIX name before pathlib can normalize its spelling."""

    if (not isinstance(value, str) or not value or value.startswith("/")
            or "\\" in value or any(part in ("", ".", "..") for part in value.split("/"))):
        raise PrepareRefusal(f"{label}: noncanonical relative custody path {value!r}")
    return tuple(value.split("/"))


def _corpus_relative_custody(
    custody_locator: str, attempt_id: str, session_id: str, corpus_root: Path,
    *, night_plan_id: str | None = None,
) -> str:
    """Name a canonical capture beneath its session in the declared corpus.

    Revision 5 custody directories are named by session id. Revision 6 custody
    directories are named by the night plan id (run_night.py's PLAN_ID), which
    the caller takes from the session's authenticated harvest record and passes
    as ``night_plan_id``; it then replaces the session id as the first part.
    """

    label = f"member {attempt_id}: custody {custody_locator}"
    try:
        if not Path(corpus_root).is_dir():
            raise ValueError("declared corpus root is missing or not a directory")
        root = Path(corpus_root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("declared corpus root is not a directory")
        if (not isinstance(custody_locator, str) or not custody_locator.startswith("/")
                or custody_locator.startswith("//") or "\\" in custody_locator
                or any(part in ("", ".", "..") for part in custody_locator[1:].split("/"))):
            raise ValueError("recorded locator is not a canonical absolute POSIX path")
        path = Path(custody_locator)
        if not path.is_dir() or path.resolve(strict=True) != path:
            raise ValueError("recorded locator is missing, non-directory, or follows a symlink")
        try:
            relative = path.relative_to(root)
        except ValueError as error:
            raise ValueError("lies outside the declared corpus root") from error
        parts = relative.parts
        if len(parts) != 4:
            raise ValueError("custody path must have exactly four parts")
        if night_plan_id is None:
            if parts[0] != session_id:
                raise ValueError("first path part does not equal the session id")
        elif not isinstance(night_plan_id, str) or not night_plan_id or parts[0] != night_plan_id:
            raise ValueError("first path part does not equal the session's night plan id")
        if parts[1:3] != ("runs", "instrument_validation"):
            raise ValueError("custody path must pass through runs/instrument_validation")
        if parts[3] != attempt_id:
            raise ValueError("last path part does not equal the capture id")
        for name in ("manifest.json", "instrument_evidence.json"):
            primary = path / name
            if not stat.S_ISREG(primary.lstat().st_mode) or primary.resolve(strict=True) != primary:
                raise ValueError(f"primary file {name} is not a canonical regular file")
        return relative.as_posix()
    except (OSError, ValueError) as error:
        raise PrepareRefusal(f"{label}: {error}") from error


def _plain(value: Decimal) -> str:
    """A Decimal in plain notation; `str` would give "1E-15" for a quantum."""

    return format(value, "f")


def envelope_screen(quantized_range: Decimal, floor: Decimal) -> Decimal:
    """D-125's screen arm: `S = max(quantized range, floor)`.

    A pure function so BOTH operands can be exercised: with the real corpus the
    floor arm is the norm, and a collapse to either operand alone is a screen
    that either falls below the D-125 floor or ignores the corpus entirely.
    """

    return max(quantized_range, floor)


def envelope_ceiling(predecessor_ceiling: Decimal, own_q99: Decimal) -> Decimal:
    """D-125 cl.2's ceiling arm: `C = max(predecessor ceiling, own Q99)`.

    Pure for the same reason, and here it is the only way to exercise the
    predecessor arm at all: r6's ceiling (0.010164834757777545) sits below the
    D125_SCREEN_FLOOR_S screen floor, so through the CLI the predecessor can never win the
    max without failing strict `S < C` first.  A successor generation's
    predecessor will not have that property.
    """

    return max(predecessor_ceiling, own_q99)


# The pre-registration states the two machine facts a change to which VOIDS the
# registration.  They are parsed out of the file the caller names, by strict
# patterns, so the campaign's own text is the authority rather than a constant
# restated here.  Exactly one match each: absent or ambiguous refuses.
# Keep one canonical prose declaration in the historical registration.
# Additional assignments in Markdown or JSON cannot contradict that pin.
_PIN_START = r"(?<![\w./-])"
_PIN_END = r"(?=$|[\s,;)}\]]|\.(?=\s|$))"
_BUILD_TOKEN = r"[A-Za-z0-9._-]+"
_PREREGISTRATION_OS_BUILD = re.compile(
    _PIN_START + r"os_build:[ \t]*(" + _BUILD_TOKEN + ")" + _PIN_END
)
_SAMPLER_KEY = "/usr/bin/powermetrics sha256 in force is"
_PREREGISTRATION_POWERMETRICS = re.compile(
    _PIN_START + re.escape(_SAMPLER_KEY) + r"\s+([0-9a-f]{64})" + _PIN_END
)
_BUILD_ASSIGNMENT = re.compile(
    _PIN_START + r"([\"'\x60]?)os_build\1[ \t]*[:=][ \t]*"
)
_BUILD_VALUE = re.compile(
    r"([\"'\x60]?)(" + _BUILD_TOKEN + r")\1" + _PIN_END
)


def preregistration_epoch_pins(text: str) -> tuple[str, str]:
    """The `os_build` and `powermetrics` sha256 the campaign is registered under."""

    pins: list[str] = []
    for label, pattern in (
        ("os_build", _PREREGISTRATION_OS_BUILD),
        ("powermetrics sha256", _PREREGISTRATION_POWERMETRICS),
    ):
        found = set(pattern.findall(text))
        if len(found) != 1:
            raise PrepareRefusal(
                f"pre-registration: {label} is "
                + ("absent" if not found else f"ambiguous ({len(found)} values)")
                + "; the registration's machine identity cannot be established"
            )
        pins.append(found.pop())
    for assignment in _BUILD_ASSIGNMENT.finditer(text):
        value = _BUILD_VALUE.match(text, assignment.end())
        if value is None or value.group(2) != pins[0]:
            raise PrepareRefusal("pre-registration: ambiguous or malformed os_build pin")
    if text.count(_SAMPLER_KEY) != len(_PREREGISTRATION_POWERMETRICS.findall(text)):
        raise PrepareRefusal("pre-registration: malformed sampler pin")
    return pins[0], pins[1]


def _session_names(values: Any, *, watch: bool = False) -> tuple[str, ...]:
    if (not isinstance(values, Sequence)
            or isinstance(values, (str, bytes, bytearray, memoryview))):
        raise PrepareRefusal("registration requires a sequence of session identifiers")
    names = tuple(values)
    if watch and names == ("",):
        return ()
    if not all(usable_identifier(name) for name in names):
        raise PrepareRefusal("registration requires usable session identifiers")
    refuse_repeated_sessions(names)
    return names


def require_registration_pins(
    snapshot: Any, session_ids: Sequence[str], pins: tuple[str, str],
) -> None:
    """Reconcile the explicit target with named rows, including unused slots."""
    build, sampler = pins

    def check(epoch, t1):
        if (not isinstance(epoch, Mapping) or not isinstance(t1, Mapping)
                or epoch.get("os_build") != build or t1.get("os_build") != build):
            raise PrepareRefusal(
                f"registration os_build is not the pre-registered {build!r}; the registration is void"
            )
        if t1.get("powermetrics_sha256") != sampler:
            raise PrepareRefusal(
                f"registration powermetrics sha256 is not the pre-registered {sampler}; "
                "the registration is void"
            )

    names = set(session_ids)
    for receipt in snapshot.receipts:
        if (receipt.get("session_id") in names
                and receipt.get("event") == BRACKET_SESSION_OPEN_EVENT):
            for reservation in receipt["slots"].values():
                check(reservation["identity_epoch"], reservation["t1_bindings"])
    for name in names:
        session = snapshot.bracket_session_by_id.get(name)
        if session is not None:
            for row in session.finalized_slots.values():
                check(row.identity_epoch, row.t1_bindings)


def legacy_registration_target(text: str) -> tuple[str, str]:
    """Authenticate an explicit registration file's target build and sampler pins."""
    if not isinstance(text, str):
        raise PrepareRefusal("pre-registration text must be a string")
    registered_os_build, registered_powermetrics = preregistration_epoch_pins(text)
    if restricted_build({"os_build": registered_os_build}, {"os_build": registered_os_build}):
        raise PrepareRefusal("no registration authorized for 25G429")
    if "# Revision 6 (" in text:
        declaration = revision_six_declaration(text)
        declared_build = declaration["identity_epoch"]["os_build"]
        if registered_os_build.strip() != declared_build:
            raise PrepareRefusal(
                "pre-registration: os_build pin disagrees with Revision 6 declaration"
            )
    return registered_os_build, registered_powermetrics


def rederivation_triggers(corpus_doubling_trigger: str) -> set[str]:
    """The trigger set the production validator demands for a given row.

    One home for the rule, so the artifact's list and the validator's expected
    set cannot drift: `calibration_bracketing._valid_acceptance_bound` builds
    the same five names around the registered row's own
    `corpus_doubling_trigger`.
    """

    return {
        "identity_field_change",
        "protocol_or_estimator_byte_change",
        "new_valid_same_identity_capture_expands_observed_range",
        corpus_doubling_trigger,
        "new_systematic_failure_challenges_preflight_screen",
    }


def default_acceptance_id(corpus_n: int, identity_epoch: Mapping[str, Any]) -> str:
    """Name the artifact after the corpus and the REALIZED epoch.

    Interpolating the corpus size while hardcoding the OS build would mislabel
    every run under any other epoch, which is the one fact the artifact exists
    to bind.
    """

    os_build = identity_epoch.get("os_build")
    if not isinstance(os_build, str) or not os_build:
        raise PrepareRefusal("identity epoch carries no os_build to name the artifact")
    return f"d079_calibration_acceptance_v2_n{corpus_n}_{os_build.lower()}_r1"


# The generation-row fields the registry stores as TUPLES.  JSON has no tuple,
# so the emitted artifact serialises them as arrays; anything that hands the row
# to `_registered_generation_row_is_complete` -- the future registration in
# `_D102_GENERATION_DERIVATIONS`, and the tests -- must convert first, or S3's
# `isinstance(..., tuple)` fences refuse the row silently.  This function is
# that conversion's ONE home, on the emitting side, so the transaction seat
# inherits it instead of reinventing it.
GENERATION_ROW_TUPLE_FIELDS = ("epoch_catalog_ids", "registration_session_ids")


def generation_row_for_registry(row: Mapping[str, Any]) -> dict[str, Any]:
    """The emitted row in the exact shape `_D102_GENERATION_DERIVATIONS` takes."""

    converted = dict(row)
    for field in GENERATION_ROW_TUPLE_FIELDS:
        converted[field] = tuple(converted[field])
    return converted


class PrepareRefusal(Exception):
    """A fail-closed refusal: nothing is written and the reason is printed."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def revision_six_declaration(text: str) -> Mapping[str, Any]:
    """Read the sealed declaration; never supply missing pin values."""
    sections = re.split(r"(?m)^# Revision 6 \(", text)
    if len(sections) != 2:
        raise PrepareRefusal("Revision 6 requires exactly one registration section")
    section = sections[1]
    if "TO BE PINNED AT SEAL" in section:
        raise PrepareRefusal("Revision 6 registration has unfilled seal pins")
    blocks = re.findall(r"(?m)^```json\s*\n(.*?)^```\s*$", section, re.DOTALL)
    if len(blocks) != 1:
        raise PrepareRefusal("Revision 6 requires exactly one JSON declaration")
    try:
        declaration = _revision_six_json(blocks[0].encode("utf-8"), "declaration")
        if restricted_metadata(declaration):
            raise PrepareRefusal("no registration authorized for 25G429")
        if declaration["schema"] != "joulewise-registration-windows/v1":
            raise ValueError("unrecognized schema")
        if declaration["registration"] != "D-079 epoch 25G83 Revision 6":
            raise ValueError("unrecognized registration")
        if declaration["identity_epoch"] != REVISION_FIVE_EPOCH:
            raise ValueError("identity epoch disagrees with Revision 6")
        sessions = declaration["sessions"]
        if (sessions["session_id_pattern"] != REVISION_SIX_SESSION_ID_PATTERN
                or sessions["session_kind"] != SESSION_KIND_DERIVATION
                or sessions["order"] != "ledger_capability_sequence"
                or sessions["declared_slots_per_session"] != 12):
            raise ValueError("session declaration disagrees with Revision 6")
        if not section.startswith("sealed "):
            raise ValueError("Revision 6 registration is not sealed")
        rule = declaration["count_rule"]
        if (rule["max_counting_windows"], rule["max_battery_replacement_windows"], rule["max_windows_total"],
                rule["issuable_outcome"]) != (3, 1, 4, "CLOSE_AND_DERIVE"):
            raise ValueError("count rule disagrees with Revision 6")
        if [row["clause"] for row in rule["decision_order"]] != list(range(7)):
            raise ValueError("count rule clause order disagrees with Revision 6")
        if (rule["decision_order"][3]["if"] != "counted_total >= 24 and members_total >= 12"
                or rule["decision_order"][4]["if"] != "counting_windows_done < 3"
                or rule["decision_order"][5]["if"] != "counted_total < 24"
                or [row.get("then", row.get("else")) for row in rule["decision_order"]]
                   != ["NEXT_WINDOW", "STOP_TO_REVIEW", "NEXT_WINDOW", "CLOSE_AND_DERIVE",
                       "NEXT_WINDOW", "R9_COUNT_NOT_REACHED_TO_REVIEW", "MEMBERS_SHORT_TO_REVIEW"]):
            raise ValueError("count rule decisions disagree with Revision 6")
        if [line["id"] for line in declaration["stop_lines"]] != [
                "STOP-CADENCE", "STOP-FUTILITY", "STOP-R9-CELL", "STOP-R9-DEADLINE", "STOP-R9-RATIO",
                "STOP-R9-FRAME", "STOP-BATTERY-SECOND", "STOP-NULL-REPEAT"]:
            raise ValueError("stop lines disagree with Revision 6")
        if (declaration["predecessor"]["acceptance_id"] != "d079_calibration_acceptance_v2_n17_r8"
                or declaration["successor_acceptance_id_pattern"] != "d079_calibration_acceptance_v2_n<N>_25g83_r2"
                or declaration["disposing_decision_ids_required"] != [
                    "D-126-disposition-25G83-v3-2026-09-25", "CAP-COUNCIL-25G83-01-E1-set-aside-W1W2-2026-09-29"]):
            raise ValueError("Revision 6 predecessor, successor or disposing decisions disagree")
        policy = {key: declaration[key] for key in (
            "sessions", "start_state_conditions", "start_condition_evidence", "definitions",
            "count_rule", "stop_lines", "sampling_dependence")}
        if _canonical_sha256(policy) != REVISION_SIX_POLICY_SHA256:
            raise ValueError("unsupported Revision 6 policy or sealed amendment")
        pins = declaration["pins"]
        digests = [pins[key] for key in (
            "chain_sha256", "validator_sha256", "prewindow_check_sha256",
            "harness_sha256", "cap_rule_text_sha256", "roster_sha256",
        )]
        digests.extend(pins["estimator_code_sha256"][key] for key in ESTIMATOR_CODE_PATHS)
        digests.extend(pins["launch_template_sha256"])
        digests.extend(declaration["predecessor"][key] for key in (
            "file_sha256", "derivation_sha256",
        ))
        digests.append(declaration["disposition_registry_sha256"])
        head = pins["ledger_head_pin_at_first_window"]
        digests.append(head["digest"])
        if any(not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
               for digest in digests):
            raise ValueError("malformed digest pin")
        for value, lower in ((head["sequence"], 0), (pins["cap_cells"], 1)):
            if type(value) is not int or value < lower:
                raise ValueError("malformed integer pin")
    except (KeyError, TypeError, ValueError) as error:
        raise PrepareRefusal(f"Revision 6 declaration malformed: {error}") from error
    return declaration


def revision_six_sessions(
    snapshot: Any, session_ids: Sequence[str], declaration: Mapping[str, Any],
    *, allow_empty: bool = False,
) -> tuple[Any, ...]:
    """Bind every prospective session to the pinned ledger prefix, blind."""
    _refuse_restricted_declaration(declaration)
    refuse_restricted_sessions(snapshot)
    refuse_restricted_sessions(snapshot, session_ids)
    head = declaration["pins"]["ledger_head_pin_at_first_window"]
    sequence = head["sequence"]
    if (sequence > len(snapshot.receipts)
            or head["digest"] != (snapshot.receipts[sequence - 1]["receipt_digest"]
                                  if sequence else "0" * 64)):
        raise PrepareRefusal("Revision 6 first-window ledger head pin disagrees with ledger")
    ordered = tuple(sorted((session for session in snapshot.bracket_sessions
                            if session.session_kind == SESSION_KIND_DERIVATION
                            and session.capability_sequence > sequence),
                           key=lambda session: session.capability_sequence))
    if any(not re.fullmatch(declaration["sessions"]["session_id_pattern"], session.session_id)
           for session in ordered):
        raise PrepareRefusal("Revision 6 session-id pattern mismatch or Revision 5/6 mixture")
    refuse_repeated_sessions(session_ids)
    if set(session_ids) != {session.session_id for session in ordered} or (not ordered and not allow_empty):
        raise PrepareRefusal("Revision 6 requires every session after the first-window ledger head pin")
    for session in ordered:
        if session.state not in TERMINAL_SESSION_STATES:
            raise PrepareRefusal(f"Revision 6 session {session.session_id} is not terminal")
        if len(session.declared_slots) != declaration["sessions"]["declared_slots_per_session"]:
            raise PrepareRefusal(f"Revision 6 session {session.session_id} must declare 12 slots")
    return ordered



def _revision_six_json(raw: bytes, label: str) -> Mapping[str, Any]:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        if not isinstance(record, dict):
            raise ValueError("not an object")
        return record
    except (UnicodeError, ValueError, TypeError, RecursionError) as error:
        raise PrepareRefusal(f"Revision 6 {label}: malformed JSON: {error}") from error


def _revision_six_bytes(root: Path, reference: Mapping[str, Any]) -> tuple[Path, bytes]:
    try:
        parts = _canonical_relative_parts(reference["path"], "Revision 6 evidence path")
        path = root.joinpath(*parts)
        if any(root.joinpath(*parts[:i]).is_symlink() for i in range(1, len(parts) + 1)):
            raise ValueError("symlink evidence path")
        raw = path.read_bytes()
        digest = reference["sha256"]
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("malformed sha256")
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("sha256 disagreement")
        return path, raw
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise PrepareRefusal(f"Revision 6 evidence authentication failed: {error}") from error


def _revision_six_committed(path: Path, raw: bytes, repo_root: Path, label: str = "R9") -> str:
    """R9 must be committed before any member value is consulted."""
    try:
        # Custody may be off-checkout. The exact record bytes must occur in
        # HEAD's tree; the custody locator need not be the commit's pathname.
        # Its authenticated session id prevents reuse as another window.
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
        result = subprocess.run(["git", "-C", str(repo_root), "ls-tree", "-r", "-z", "HEAD"],
                                capture_output=True, check=False)
        matches = []
        for entry in result.stdout.split(b"\0"):
            if not entry:
                continue
            header, relative = entry.split(b"\t", 1)
            if header.split()[-1].decode("ascii") == blob:
                matches.append(relative.decode("utf-8"))
        if result.returncode or not matches:
            raise ValueError(f"{label} bytes are not committed at HEAD")
        commit = subprocess.run(["git", "-C", str(repo_root), "log", "-1", "--format=%H", "--", matches[0]],
                                capture_output=True, text=True, check=False)
        if commit.returncode or not re.fullmatch(r"[0-9a-f]{40}\n?", commit.stdout):
            raise ValueError(f"{label} commit unavailable")
        return commit.stdout.strip()
    except (OSError, ValueError) as error:
        raise PrepareRefusal(f"Revision 6 {error}") from error


def revision_six_records(harvest_paths: Sequence[Path], sessions: Sequence[Any],
                         declaration: Mapping[str, Any], *, repo_root: Path,
                         require_committed: bool = True) -> dict[str, Mapping[str, Any]]:
    """Locate fixed interface paths through each automated harvest record.

    The interface fixes the record paths and hashes, not the enclosing harvest
    key names. Find the unique path/hash references, preserving that distinction.
    """
    sessions = _refuse_restricted_session_objects(sessions)
    _refuse_restricted_declaration(
        declaration,
        require_epoch=any(session.finalized_slots for session in sessions),
    )
    records = {}
    by_id = {session.session_id: session for session in sessions}
    def references(value, wanted):
        found = []
        if isinstance(value, dict):
            if value.get("path") == wanted:
                found.append(value)
            for child in value.values():
                found.extend(references(child, wanted))
        elif isinstance(value, list):
            for child in value:
                found.extend(references(child, wanted))
        return found
    for locator in harvest_paths:
        try:
            harvest = _revision_six_json(Path(locator).read_bytes(), "harvest")
            if restricted_metadata(harvest):
                raise PrepareRefusal("no registration authorized for 25G429")
            if harvest.get("schema") != "joulewise.harvest_window.v1":
                raise ValueError("unrecognized harvest schema")
            root = Path(harvest["custody_root"])
            if not root.is_absolute() or root.is_symlink():
                raise ValueError("custody root must be an absolute nonsymlink path")
            r9_refs = references(harvest, "harvest/r9_window.json")
            start_refs = references(harvest, "night/start_conditions.json")
            if len(r9_refs) != 1 or len(start_refs) > 1:
                raise ValueError("harvest must uniquely name the per-window records")
            path, raw = _revision_six_bytes(root, r9_refs[0])
            r9 = _revision_six_json(raw, "R9 record")
            if restricted_metadata(r9):
                raise PrepareRefusal("no registration authorized for 25G429")
            sid = r9["session_id"]
            if sid not in by_id or sid in records:
                raise ValueError("R9 session missing, foreign or repeated")
            if r9.get("schema") != "joulewise.revision6.r9_window.v1":
                raise ValueError("unrecognized R9 schema")
            start = None
            start_commit = None
            timing = None
            if start_refs:
                start_path, start_raw = _revision_six_bytes(root, start_refs[0])
                start = _revision_six_json(start_raw, "start-condition record")
                if restricted_metadata(start):
                    raise PrepareRefusal("no registration authorized for 25G429")
                # run_night.py writes the night plan's id; the ledger session
                # carries the calibration plan's id, which the harvest bound to
                # this night plan when it wrote the record.
                if (start.get("schema") != "joulewise.revision6.start_conditions.v1"
                        or start.get("session_id") != sid or start.get("plan_id") != harvest.get("plan_id")
                        or start.get("result") not in {"admitted", "refused"}):
                    raise ValueError("start-condition identity or result disagreement")
            if by_id[sid].finalized_slots:
                if start is None or start["result"] != "admitted" or start.get("refusal_reason") is not None:
                    raise ValueError("counting/adverse window requires admitted start conditions")
                revision_six_start_conditions(start, root, declaration)
                timing = _revision_six_window_timing(start, harvest, root)
                if require_committed:
                    start_commit = _revision_six_committed(start_path, start_raw, repo_root, "start-condition")
            commit = _revision_six_committed(path, raw, repo_root) if require_committed else None
            records[sid] = {"r9": r9, "start": start, "timing": timing, "r9_sha256": r9_refs[0]["sha256"],
                            "r9_commit": commit,
                            "start_condition_sha256": start_refs[0]["sha256"] if start_refs else None,
                            "start_condition_commit": start_commit, "harvest_path": str(locator),
                            "plan_id": harvest.get("plan_id"),
                            "harvest_sha256": hashlib.sha256(Path(locator).read_bytes()).hexdigest(),
                            "custody_root": str(root)}
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise PrepareRefusal(f"Revision 6 harvest record refused: {error}") from error
    if set(records) != set(by_id):
        raise PrepareRefusal("Revision 6 harvest/R9 records must cover exactly every named session")
    previous = None
    previous_timing = None
    for session in sessions:
        entry = records[session.session_id]
        if session.finalized_slots:
            start = entry["start"]
            root = Path(entry["custody_root"])
            _, raw = _revision_six_bytes(root, next(value for key, value in start["evidence"].items() if key.startswith("a_")))
            manifest = _revision_six_json(raw, "prior-session manifest")
            prior = manifest.get("prior_revision6_session")
            if isinstance(prior, Mapping):
                prior = prior.get("session_id")
            if "prior_revision6_session" not in manifest or prior != previous:
                raise PrepareRefusal("Revision 6 start-condition prior-session manifest disagrees with ledger order")
            if previous is None and not manifest.get("reason"):
                raise PrepareRefusal("Revision 6 first-session manifest requires a reason for no prior session")
            timing = entry["timing"]
            timing["previous_window_session_id"] = previous_timing[0] if previous_timing else None
            timing["start_to_start_interval"] = (_revision_six_elapsed(
                previous_timing[1]["start"], timing["start"], "start-to-start interval")
                if previous_timing else None)
            timing["inter_window_gap"] = (_revision_six_elapsed(
                previous_timing[1]["end"], timing["start"], "inter-window gap")
                if previous_timing else None)
            previous_timing = (session.session_id, timing)
        previous = session.session_id
    return {session.session_id: records[session.session_id] for session in sessions}


def _revision_six_clock(value: Any, boot_id: Any, label: str) -> dict[str, Any]:
    if (not isinstance(value, Mapping) or not isinstance(boot_id, str)
            or not boot_id or boot_id != boot_id.strip().lower()):
        raise PrepareRefusal(f"Revision 6 {label}: missing or malformed timing/boot id")
    clock = {"boot_id": boot_id}
    for name in ("epoch_s", "monotonic_s"):
        number = value.get(name)
        try:
            finite = type(number) in (int, float) and math.isfinite(number)
        except OverflowError:
            finite = False
        if not finite:
            raise PrepareRefusal(f"Revision 6 {label}: missing or malformed {name}")
        clock[name] = number
    return clock


def _revision_six_elapsed(earlier: Mapping[str, Any], later: Mapping[str, Any],
                          label: str) -> dict[str, Any]:
    same_boot = earlier["boot_id"] == later["boot_id"]
    wall = later["epoch_s"] - earlier["epoch_s"]
    monotonic = later["monotonic_s"] - earlier["monotonic_s"] if same_boot else None
    if (not math.isfinite(wall) or wall < 0 or
            (same_boot and (not math.isfinite(monotonic) or monotonic < 0))):
        raise PrepareRefusal(f"Revision 6 {label}: timing is reversed or nonfinite")
    return {"wall_s": wall, "monotonic_s": monotonic,
            "wall_minus_monotonic_s": wall - monotonic if same_boot else None,
            "clock_basis": "wall_and_monotonic" if same_boot else "wall_only_across_reboot",
            "note": ("Same boot: both clocks compared." if same_boot else
                     "Across a reboot: wall clock used; monotonic clocks are incomparable.")}


def _revision_six_window_timing(start: Mapping[str, Any], harvest: Mapping[str, Any],
                                root: Path) -> dict[str, Any]:
    admitted = _revision_six_clock(start.get("chain_start_admitted"), start.get("boot_id"), "chain start")
    window_end = harvest.get("window_end")
    end = _revision_six_clock(window_end, harvest.get("boot_id"), "window end")
    source = window_end.get("source")
    if not isinstance(source, Mapping) or source.get("path") != "night/chain.exited":
        raise PrepareRefusal("Revision 6 window end must name night/chain.exited")
    _, raw = _revision_six_bytes(root, source)
    exited = _revision_six_json(raw, "chain exit")
    # The existing driver records monotonic nanoseconds, while amendment T
    # exposes seconds in the harvest record. Authenticate bytes before reading.
    ns = exited.get("monotonic_ns")
    epoch = exited.get("epoch_s")
    try:
        agrees = (type(ns) is int and type(epoch) in (int, float)
                  and math.isfinite(epoch) and end["epoch_s"] == epoch
                  and end["monotonic_s"] == ns / 1_000_000_000)
    except OverflowError:
        agrees = False
    if not agrees:
        raise PrepareRefusal("Revision 6 window end disagrees with authenticated chain exit clocks")
    return {"start": admitted, "end": end, "end_source": dict(source),
            "duration": _revision_six_elapsed(admitted, end, "window duration")}


def revision_six_start_conditions(record: Mapping[str, Any], root: Path,
                                  declaration: Mapping[str, Any]) -> None:
    _refuse_restricted_declaration(declaration)
    if not isinstance(record, Mapping) or restricted_metadata(record):
        raise PrepareRefusal("no registration authorized for 25G429")
    try:
        admitted = _revision_six_clock(record.get("chain_start_admitted"), record.get("boot_id"), "chain start")
        evidence = record["evidence"]
        # The interface's sample names are illustrative; its precedence rule
        # maps evidence to the sealed a-g conditions. Authenticate by letter,
        # and identify the OFF receipt by its fixed custody path and schema.
        entries = {}
        for letter in "abcdefg":
            matches = [entry for name, entry in evidence.items() if name.startswith(letter + "_")]
            if len(matches) != 1:
                raise ValueError(f"start condition {letter} must have exactly one entry")
            entries[letter] = matches[0]
        raw = {letter: _revision_six_bytes(root, entry)[1] for letter, entry in entries.items()}
        blind = _revision_six_json(raw["b"], "blind count decision evidence")
        prior = blind.get("prior_revision6_session")
        if prior is not None:
            if not isinstance(prior, Mapping):
                raise ValueError("prior blind count decision manifest malformed")
            if entries["b"].get("decision_sha256") != prior.get("decision_sha256"):
                raise ValueError("prior blind count decision digest disagreement")
            harvest_path = Path(prior["harvest_file"])
            harvest_raw = harvest_path.read_bytes()
            if hashlib.sha256(harvest_raw).hexdigest() != prior["harvest_sha256"]:
                raise ValueError("prior harvest digest disagreement")
            harvest = _revision_six_json(harvest_raw, "prior harvest")
            decision = harvest["next_window"]
            decision_raw = (json.dumps(decision, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
            if (not isinstance(decision, Mapping) or decision.get("verdict") != "NEXT_WINDOW" or hashlib.sha256(decision_raw).hexdigest() != prior["decision_sha256"]
                    or harvest.get("next_window_sha256") != prior["decision_sha256"]):
                raise ValueError("prior count decision does not allow NEXT_WINDOW")
        elif blind.get("reason") is None:
            raise ValueError("first blind count decision requires not-applicable reason")
        dwell = entries["g"]
        if dwell["script_sha256"] != declaration["pins"]["prewindow_check_sha256"] or type(dwell["exit"]) is not int or dwell["exit"] != 0:
            raise ValueError("clean dwell script pin or exit disagreement")
        # passed/deadline are admission instants, not the clean interval. The
        # pinned script's complete output records its uninterrupted dwell.
        intervals = re.findall(r"continuous clean dwell (\d+)/600s", raw["g"].decode("utf-8"))
        if not intervals or int(intervals[-1]) < 600:
            raise ValueError("clean dwell is below 600 seconds")
        for value in (dwell["passed_epoch_s"], dwell["deadline_epoch_s"],
                      record["written_epoch_s"], record["written_monotonic_s"]):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("malformed start-condition clock")
        if dwell["passed_epoch_s"] > dwell["deadline_epoch_s"]:
            raise ValueError("clean dwell passed after deadline")
        if dwell["passed_epoch_s"] > admitted["epoch_s"]:
            raise ValueError("chain start admitted before clean dwell passed")
        off_entries = [(letter, entry) for letter, entry in entries.items()
                       if entry["path"] == "night/network_time_off.json"]
        if len(off_entries) != 1:
            raise ValueError("start conditions must name exactly one network-time OFF receipt")
        letter, off_entry = off_entries[0]
        off = _revision_six_json(raw[letter], "network-time OFF")
        settled = network_time_off.seconds_since_receipt(dict(off), admitted)
        age = off_entry.get("settled_seconds", settled)
        if (off["plan_id"] != record["plan_id"] or type(age) not in (int, float)
                or not math.isfinite(age) or not 600 <= age <= settled):
            raise ValueError("network-time OFF binding or settle disagreement")

    except (OSError, ValueError, KeyError, TypeError, UnicodeError) as error:
        raise PrepareRefusal(f"Revision 6 start conditions refused: {error}") from error



def _revision_six_anchor_outcome(row):
    # Blind projection: no caller receives or accesses a B field. The file
    # digest is checked before its stored anchor outcome is interpreted.
    _refuse_restricted_observation(row)
    raw = _read_nofollow_bytes(Path(row.custody_locator), "instrument_evidence.json")
    if hashlib.sha256(raw).hexdigest() != row.artifact_sha256.get("instrument_evidence.json"):
        raise PrepareRefusal("Revision 6 stored anchor evidence digest disagreement")
    record = _revision_six_json(raw, "stored anchor evidence")
    anchor = {key: record[key] for key in ("clock_anchor", "clock_anchor_resolved") if key in record}
    return anchor_v3_replay_outcome(anchor)

def revision_six_count_replay(sessions: Sequence[Any], records: Mapping[str, Any],
                              declaration: Mapping[str, Any], adverse_ids: set[str]) -> dict[str, Any]:
    """Replay all eight stop predicates and the first-applicable count clause.

    Only ledger dispositions, authenticated stored anchor outcomes, and R9's
    blind fields are used. Never access a bound lexeme here.
    """
    sessions = _refuse_restricted_session_objects(sessions)
    _refuse_restricted_declaration(declaration)
    if not isinstance(records, Mapping) or restricted_metadata(records):
        raise PrepareRefusal("no registration authorized for 25G429")
    if any(session.state not in TERMINAL_SESSION_STATES for session in sessions):
        raise PrepareRefusal("Revision 6 count replay requires terminal sessions; B stays unread")
    if (isinstance(adverse_ids, (str, bytes, bytearray, memoryview, Mapping))
            or not isinstance(adverse_ids, Iterable)):
        raise PrepareRefusal("Revision 6 adverse_ids must be an iterable of session identifiers")
    adverse_set: set[str] = set()
    for name in adverse_ids:
        if not usable_identifier(name):
            raise PrepareRefusal("Revision 6 adverse_ids contains an unusable session identifier")
        adverse_set.add(name)
    seen_sessions: set[str] = set()
    seen_attempts: set[str] = set()
    r9_by_session: dict[str, Mapping[str, Any]] = {}
    declared_index_by_session: dict[str, dict[Any, int]] = {}
    for session in sessions:
        sid = getattr(session, "session_id", None)
        if not usable_identifier(sid) or sid in seen_sessions:
            raise PrepareRefusal("Revision 6 count replay requires unique usable session identifiers")
        seen_sessions.add(sid)
        entry = records.get(sid)
        r9 = entry.get("r9") if isinstance(entry, Mapping) else None
        if not isinstance(r9, Mapping):
            raise PrepareRefusal("Revision 6 R9 record missing or malformed")
        if "session_id" in r9 and (not usable_identifier(r9["session_id"]) or r9["session_id"] != sid):
            raise PrepareRefusal("Revision 6 R9 record session_id disagrees with session")
        r9_by_session[sid] = r9
        declared = getattr(session, "declared_slots", None)
        if (isinstance(declared, (str, bytes, bytearray, memoryview, Mapping))
                or not isinstance(declared, Sequence)):
            raise PrepareRefusal("Revision 6 session declared_slots malformed")
        declared_slots = tuple(declared)
        try:
            declared_index = {slot: idx for idx, slot in enumerate(declared_slots, 1)}
        except TypeError as error:
            raise PrepareRefusal("Revision 6 session declared_slots malformed") from error
        if len(declared_index) != len(declared_slots):
            raise PrepareRefusal("Revision 6 session declared_slots contains duplicates")
        declared_index_by_session[sid] = declared_index
        for slot, row in session.finalized_slots.items():
            try:
                in_declared = slot in declared_index
            except TypeError as error:
                raise PrepareRefusal("Revision 6 finalized slot is malformed") from error
            if not in_declared:
                raise PrepareRefusal("Revision 6 finalized slot is not declared on session")
            attempt_id = getattr(row, "attempt_id", None)
            if not usable_identifier(attempt_id) or attempt_id in seen_attempts:
                raise PrepareRefusal("Revision 6 count replay requires unique usable attempt identifiers")
            seen_attempts.add(attempt_id)
            if (getattr(row, "bracket_session_id", None) != sid
                    or getattr(row, "bracket_slot", None) != slot):
                raise PrepareRefusal("Revision 6 finalized row session or slot disagrees with session")
    counted_total = members_total = valid_total = counting_windows = adverse_windows = windows = 0
    previous_null = False
    decision = "NEXT_WINDOW"
    history, member_ids, excluded = [], set(), []
    for session in sessions:
        if decision != "NEXT_WINDOW":
            raise PrepareRefusal(f"Revision 6 session exists after {decision}")
        r9 = r9_by_session[session.session_id]
        try:
            if (type(r9["slots"]) is not int or r9["slots"] != 12
                    or r9["harness_sha256"] != declaration["pins"]["harness_sha256"]
                    or r9["rule_ref"] != "CAP-COUNCIL-25G83-01 R9 as amended; Revision 6 §4"):
                raise ValueError("R9 slots, harness pin or rule reference disagreement")
            captures = r9["captures"]
            if not isinstance(captures, list):
                raise ValueError("captures must be a list")
            null = not session.finalized_slots
            stops = []
            counted = valid = members = 0
            adverse = session.session_id in adverse_set
            if null:
                if captures or r9.get("abort_reason") != session.abort_reason or session.state not in TERMINAL_SESSION_STATES:
                    raise ValueError("null session must list its ledger abort reason and no slots")
                if previous_null:
                    stops.append("STOP-NULL-REPEAT")
                decision = "STOP_TO_REVIEW" if stops else "NEXT_WINDOW"
            else:
                windows += 1
                adverse_windows += int(adverse)
                counting_windows += int(not adverse)
                slot_numbers = declared_index_by_session[session.session_id]
                expected = {slot_numbers[slot]: row
                            for slot, row in session.finalized_slots.items()}
                seen, frames = set(), []
                for capture in captures:
                    slot = capture["slot"]
                    if type(slot) is not int or slot in seen or slot not in expected:
                        raise ValueError("R9 slot coverage disagreement")
                    seen.add(slot)
                    row = expected[slot]
                    if (capture["capture_id"] != row.attempt_id or capture["content_id"] != row.content_id
                            or capture["disposition"] != row.classification_disposition):
                        raise ValueError("R9 capture identity or disposition disagrees with ledger")
                    recording = bool(row.artifact_sha256.get("raw/powermetrics.plist"))
                    if type(capture["has_recording"]) is not bool or capture["has_recording"] != recording:
                        raise ValueError("R9 recording flag disagrees with ledger")
                    if not recording:
                        if (any(capture[key] is not None for key in ("cells", "ratio", "median_frame_ms", "cap_trigger"))
                                or capture["median_frame_reported"] is not False or capture["counted"] is not False
                                or not capture.get("ledger_reason")):
                            raise ValueError("no-recording slot must carry null work fields and its ledger reason")
                        valid += int(row.classification_disposition == "valid" and not adverse)
                        continue
                    trigger = capture["cap_trigger"]
                    if trigger == "evaluated_cell_budget":
                        stops.append("STOP-R9-CELL")
                    elif trigger == "wall_deadline":
                        stops.append("STOP-R9-DEADLINE")
                    elif trigger is not None:
                        raise ValueError("unrecognized R9 cap trigger")
                    cells = capture["cells"]
                    if cells is None and capture["median_frame_reported"] is False:
                        if capture["ratio"] is not None or capture["median_frame_ms"] is not None or capture["counted"] is not False:
                            raise ValueError("unreported R9 work fields malformed")
                        stops.append("STOP-R9-FRAME")
                        valid += int(row.classification_disposition == "valid" and not adverse)
                        continue
                    if type(cells) is not int or cells < 0:
                        raise ValueError("R9 cells malformed")
                    ratio = capture["ratio"]
                    if type(ratio) not in (int, float) or not math.isfinite(ratio) or ratio != cells / declaration["pins"]["cap_cells"]:
                        raise ValueError("R9 ratio disagrees with cells/cap")
                    if cells and ratio > .5:
                        stops.append("STOP-R9-RATIO")
                    reported = capture["median_frame_reported"]
                    frame = capture["median_frame_ms"]
                    if type(reported) is not bool:
                        raise ValueError("R9 frame flag malformed")
                    if not reported:
                        if recording:
                            stops.append("STOP-R9-FRAME")
                        if frame is not None:
                            raise ValueError("unreported R9 frame must be null")
                        covered = False
                    else:
                        if type(frame) not in (int, float) or not math.isfinite(frame) or frame <= 0:
                            raise ValueError("R9 median frame malformed")
                        frames.append(frame)
                        covered = 100 <= frame <= 150
                    is_counted = not adverse and cells >= 1 and covered
                    if type(capture["counted"]) is not bool or capture["counted"] != is_counted:
                        raise ValueError("R9 per-capture counted disagreement")
                    counted += int(is_counted)
                    is_valid = row.classification_disposition == "valid"
                    valid += int(is_valid and not adverse)
                    if is_valid:
                        if adverse or not covered:
                            excluded.append({"member_id": row.attempt_id,
                                "manifest_sha256": row.artifact_sha256["manifest.json"],
                                "instrument_evidence_sha256": row.artifact_sha256["instrument_evidence.json"],
                                "reason": "adverse_window" if adverse else "frame_out_of_covered_range"})
                        else:
                            resolved, _ = _revision_six_anchor_outcome(row)
                            if resolved:
                                members += 1
                                member_ids.add(row.attempt_id)
                if seen != set(expected):
                    raise ValueError("R9 captures do not cover finalized ledger rows")
                if not adverse and frames and std_statistics.median(frames) > 150:
                    stops.append("STOP-CADENCE")
                if not adverse and counting_windows == 1 and valid < 6:
                    stops.append("STOP-FUTILITY")
                if adverse_windows > 1:
                    stops.append("STOP-BATTERY-SECOND")
                counted_total += counted
                valid_total += valid
                members_total += members
                if stops:
                    decision = "STOP_TO_REVIEW"
                elif adverse:
                    decision = "NEXT_WINDOW"
                elif counted_total >= 24 and members_total >= 12:
                    decision = "CLOSE_AND_DERIVE"
                elif counting_windows < 3:
                    decision = "NEXT_WINDOW"
                elif counted_total < 24:
                    decision = "R9_COUNT_NOT_REACHED_TO_REVIEW"
                else:
                    decision = "MEMBERS_SHORT_TO_REVIEW"
            if type(r9["counted"]) is not int or type(r9["valid"]) is not int or (r9["counted"], r9["valid"]) != (counted, valid):
                raise ValueError("R9 aggregate counted/valid disagreement")
            if windows > 4 or counting_windows > 3:
                raise ValueError("Revision 6 window limit exceeded")
            history.append({"session_id": session.session_id, "window_label": None if null else f"C{windows}",
                            "null": null, "adverse": adverse, "counted": counted, "valid": valid,
                            "members": members, "counted_total": counted_total, "valid_total": valid_total,
                            "members_total": members_total, "decision": decision, "stops": sorted(set(stops)),
                            "campaign_void": bool(set(stops) & {"STOP-R9-CELL", "STOP-R9-DEADLINE", "STOP-R9-RATIO"})})
            previous_null = null
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise PrepareRefusal(f"Revision 6 R9 record refused: {error}") from error
    return {"decision": decision, "sessions": history, "member_ids": member_ids,
            "excluded": excluded, "counted": counted_total, "members": members_total}


def revision_six_campaign_record(sessions, records, declaration, replay):
    """The single sealed §4 record, assembled without consulting any B."""
    sessions = _refuse_restricted_session_objects(sessions)
    _refuse_restricted_declaration(declaration)
    if not isinstance(records, Mapping) or restricted_metadata(records):
        raise PrepareRefusal("no registration authorized for 25G429")
    windows, clock_refusals = [], []
    captures = []
    for session in sessions:
        r9 = records[session.session_id]["r9"]
        listed = {capture["slot"]: dict(capture) for capture in r9["captures"]}
        slots = []
        if session.finalized_slots:
            for number, slot in enumerate(session.declared_slots, 1):
                if number in listed:
                    capture = listed[number]
                    slots.append(capture)
                    captures.append(capture)
                    row = session.finalized_slots[slot]
                    resolved, detail = _revision_six_anchor_outcome(row)
                    if not resolved:
                        clock_refusals.append({"session_id": session.session_id, "slot": number,
                                               "capture_id": row.attempt_id, "reason": detail})
                else:
                    slots.append({"slot": number, "unused": True, "ledger_reason": session.abort_reason,
                                  "cells": None, "median_frame_ms": None, "ratio": None, "counted": False})
        windows.append({"session_id": session.session_id, "abort_reason": session.abort_reason,
                        "null": not session.finalized_slots, "slots": slots,
                        "counted": r9["counted"], "valid": r9["valid"],
                        "r9_window_sha256": records[session.session_id]["r9_sha256"]})
    clauses = {
        "counted_at_least_24": replay["counted"] >= 24,
        "zero_cell_stops": all(c["cap_trigger"] != "evaluated_cell_budget" for c in captures),
        "zero_deadline_stops": all(c["cap_trigger"] != "wall_deadline" for c in captures),
        "every_search_ratio_at_most_half": all(not c["cells"] or c["ratio"] <= .5 for c in captures),
        "every_recording_frame_reported": all(not c["has_recording"] or c["median_frame_reported"] for c in captures),
    }
    return {"schema": "joulewise.revision6.r9_campaign.v1", "sessions": windows,
            "counted": replay["counted"], "valid": sum(window["valid"] for window in windows),
            "members": replay["members"], "clauses": clauses,
            "clock_movement_or_empty_fit_refusals": clock_refusals,
            "harness_sha256": declaration["pins"]["harness_sha256"],
            "cap_rule_text_sha256": declaration["pins"]["cap_rule_text_sha256"]}


def revision_six_close_record(args, sessions, records, declaration, replay):
    """Publish blind CLOSE evidence, then require its commit before reading B."""
    sessions = _refuse_restricted_session_objects(sessions)
    _refuse_restricted_declaration(declaration)
    if not isinstance(records, Mapping) or restricted_metadata(records):
        raise PrepareRefusal("no registration authorized for 25G429")
    root = Path(args.repo_root)
    paths = {"chain": root / "scripts/night_chains/calibration_derivation_only.zsh",
             "validator": root / "scripts/validate_powermetrics_fiducial.py",
             "cap_rule_text": getattr(args, "cap_rule_text", None),
             "roster": getattr(args, "roster", None)}
    files = {}
    for name, locator in paths.items():
        if locator is None:
            raise PrepareRefusal(f"Revision 6 requires recorded {name} file")
        path = Path(locator)
        try:
            if path.is_symlink():
                raise OSError("symlink pin file")
            raw = path.read_bytes()
        except OSError as error:
            raise PrepareRefusal(f"Revision 6 {name} pin file unreadable") from error
        digest = hashlib.sha256(raw).hexdigest()
        if digest != declaration["pins"][name + "_sha256"]:
            raise PrepareRefusal(f"Revision 6 {name} file digest disagrees with seal")
        files[name] = {"path": str(path.resolve()), "sha256": digest}
    record = revision_six_campaign_record(sessions, records, declaration, replay)
    record["pinned_files"] = files
    raw = (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    path = Path(args.r9_record) if getattr(args, "r9_record", None) else Path(args.out).with_name("r9_campaign.json")
    if path.resolve() == Path(args.out).resolve() or path.is_symlink():
        raise PrepareRefusal("Revision 6 R9 record path overlaps candidate or is a symlink")
    if path.exists():
        if path.read_bytes() != raw:
            raise PrepareRefusal("Revision 6 campaign R9 record differs; refusing overwrite")
    else:
        with path.open("xb") as handle:
            handle.write(raw)
    commit = _revision_six_committed(path, raw, root, "campaign R9")
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(raw).hexdigest(), "commit": commit}


def revision_six_dry_run(snapshot, session_ids, declaration, harvest_paths, *, repo_root,
                         preregistration_sha256, confounded_ids=()):
    lines = ["", "Revision 6 blind count rule"]
    try:
        refuse_ledger(snapshot)
        _refuse_restricted_declaration(declaration)
        refuse_restricted_sessions(snapshot)
        refuse_restricted_sessions(snapshot, session_ids)
        refuse_restricted_sessions(snapshot, confounded_ids)
        refuse_named_both(session_ids, confounded_ids)
        sessions = revision_six_sessions(snapshot, (*session_ids, *confounded_ids), declaration,
                                         allow_empty=True)
        records = revision_six_records(harvest_paths, sessions, declaration, repo_root=repo_root)
        window_ids = [session.session_id for session in sessions if session.finalized_slots]
        epoch = authenticate_battery_epoch(snapshot, window_ids, repo_root=repo_root,
            target_epoch=declaration["identity_epoch"], preregistration_sha256=preregistration_sha256)
        if set(confounded_ids) != set(epoch.non_pass_ids):
            raise PrepareRefusal("Revision 6 battery-confounded set mismatch")
        replay = revision_six_count_replay(sessions, records, declaration, set(epoch.non_pass_ids))
        for row in replay["sessions"]:
            lines.append(f"{row['session_id']}: window={row['window_label']} null={row['null']} "
                         f"adverse={row['adverse']} counted={row['counted']} valid={row['valid']} "
                         f"members={row['members']} decision={row['decision']} stops={','.join(row['stops'])}")
        if epoch.foreign_rows:
            raise PrepareRefusal("Revision 6 foreign valid same-epoch rows outside registration")
        if any(row.content_id is None or row.classification_disposition not in PRIOR_SET_DISPOSITIONS
               for row in snapshot.observations):
            raise PrepareRefusal("prior set holds pending or unresolved attempts")
        lines.append(f"counted_total={replay['counted']} members_total={replay['members']} decision={replay['decision']}")
        return (0 if replay["decision"] in {"NEXT_WINDOW", "CLOSE_AND_DERIVE"}
                else DRY_RUN_INADMISSIBLE_EXIT), lines
    except (PrepareRefusal, battery_float.BatteryVerdictRefusal) as refusal:
        return DRY_RUN_INADMISSIBLE_EXIT, [*lines, f"  blocker: {refusal}"]

def _read_member_evidence(observation: LedgerObservation) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    """Read a member's primary bytes and authenticate them against its row.

    The ledger row is the custody authority: its `artifact_sha256` was written
    at finalization, so a bundle whose bytes moved afterwards refuses here
    rather than becoming a corpus member.
    """

    _refuse_restricted_observation(observation)
    custody = Path(observation.custody_locator)
    try:
        observed = artifact_hashes(custody)
    except OSError as error:
        raise PrepareRefusal(
            f"member {observation.attempt_id}: custody unreadable ({error})"
        ) from error
    registered = dict(observation.artifact_sha256)
    for name in ("manifest.json", "instrument_evidence.json"):
        if name not in registered or observed.get(name) != registered.get(name):
            raise PrepareRefusal(
                f"member {observation.attempt_id}: {name} does not match the ledger row"
            )
    try:
        evidence = json.loads(
            (custody / "instrument_evidence.json").read_text(encoding="utf-8"),
            parse_float=str,
            parse_int=str,
        )
        manifest = json.loads(
            (custody / "manifest.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as error:
        raise PrepareRefusal(
            f"member {observation.attempt_id}: primary bytes unparseable ({error})"
        ) from error
    if not isinstance(evidence, Mapping) or not isinstance(manifest, Mapping):
        raise PrepareRefusal(
            f"member {observation.attempt_id}: primary bytes are not JSON objects"
        )
    return evidence, manifest


def anchor_v3_replay_outcome(evidence: Mapping[str, Any]) -> tuple[bool, str | None]:
    """Whether the recorded anchor-v3 replay RESOLVED, and its refusal detail.

    A derivation-only capture stores its own anchor-v3 record in the hashed
    `instrument_evidence.json` (ruling 46 R-d: a fresh v3 capture stores its own
    value), so the replay outcome is read from primary bytes rather than
    recomputed from the trace.  An anchor recorded under any other method is not
    an anchor-v3 replay at all and refuses rather than counting as resolved.
    """

    anchor = evidence.get("clock_anchor")
    if not isinstance(anchor, Mapping) or anchor.get("method") != CLOCK_METHOD_V3:
        return False, "anchor_method_not_v3"
    if anchor.get("reason") == CLOCK_ANCHOR_UNRESOLVED or anchor.get("status") == "unknown":
        detail = anchor.get("detail")
        return False, detail if isinstance(detail, str) else "clock_anchor_unresolved"
    if evidence.get("clock_anchor_resolved") is not True:
        return False, "clock_anchor_not_marked_resolved"
    return True, None



def _authenticated_predecessor(path: Path) -> Mapping[str, Any]:
    """Load r6 through the production exact-byte loader, or refuse."""

    acceptance = load_calibration_acceptance_bound(path)
    if acceptance is None or acceptance.get("artifact_role") != "issued":
        raise PrepareRefusal(f"predecessor: {path} is not an authenticated issued acceptance")
    operatives = acceptance.get("decimal_derivation", {}).get("ratified_operatives")
    if not isinstance(operatives, Mapping) or not isinstance(
        operatives.get("maximum_budgetable_drift_s"), str
    ):
        raise PrepareRefusal("predecessor: no ratified maximum_budgetable_drift_s")
    return acceptance


# A ledger session is TERMINAL when no further slot can be filled: its last
# declared slot finalized, or an explicit abort closed it.  While a session is
# open the corpus is still being captured, and the pre-registration forbids
# examining any member value, screen or statistic until every session of the
# registration is terminal.
TERMINAL_SESSION_STATES = frozenset({"finalized", "aborted"})


def refuse_repeated_sessions(session_ids: Sequence[str]) -> None:
    """A registration naming the same night twice is MALFORMED.

    It is also how the three-nights fence would be walked past if that fence
    counted flag repetitions: `--registration-session-id A` given three times
    looks like three nights.  The repetition is refused on its own terms rather
    than quietly deduplicated, because the caller who typed it meant something
    the ledger cannot supply -- and the fence counts DISTINCT ids as well, so
    neither check depends on the other having run.
    """

    repeated = sorted(
        {
            session_id
            for session_id in session_ids
            if list(session_ids).count(session_id) > 1
        }
    )
    if repeated:
        raise PrepareRefusal(
            "registration names a session more than once: "
            + ", ".join(repeated)
            + "; not issued"
        )


def refuse_ledger(snapshot: Any) -> None:
    """The issuer's ledger refusal, the ONE home of that text."""
    if snapshot.refusal_reasons:
        raise PrepareRefusal("ledger: " + ", ".join(snapshot.refusal_reasons))


def refuse_named_both(session_ids: Sequence[str], confounded_ids: Sequence[str]) -> None:
    if set(session_ids) & set(confounded_ids):
        raise PrepareRefusal("session named both as registration and battery-confounded")


def refuse_open_registration(snapshot: Any, session_ids: Sequence[str]) -> None:
    """BLINDNESS: refuse while any registration session is still open.

    This runs BEFORE the generic ledger-refusal check and before any row is
    read, because an open derivation session is exactly the mid-campaign state
    every snapshot consumer tolerates as the physical/pin gap (CG46 A7) -- so
    without this gate the tool would happily compute and PRINT the corpus size,
    the screen and the ceiling between capture nights, and the remaining nights
    could no longer honestly be said to have run "regardless of interim values".
    Reporting the open session by name also beats the ledger's opaque
    `calibration_ledger_bracket_session_open`, which is why it precedes it.
    """

    for session_id in session_ids:
        session = snapshot.bracket_session_by_id.get(session_id)
        if session is not None and session.state not in TERMINAL_SESSION_STATES:
            raise PrepareRefusal(
                f"registration: session {session_id} is {session.state!r}, not "
                "terminal; nothing is computed or reported before every session "
                "of the registration is terminal (pre-registration, Blindness)"
            )


def _registration_observations(
    snapshot: Any, session_ids: Sequence[str]
) -> tuple[LedgerObservation, ...]:
    """Every observation of the registration's derivation-kind sessions."""

    if not session_ids:
        raise PrepareRefusal("registration: no --registration-session-id given")
    by_id = snapshot.bracket_session_by_id
    for session_id in session_ids:
        session = by_id.get(session_id)
        if session is None:
            raise PrepareRefusal(f"registration: session {session_id} is not in the ledger")
        if session.session_kind != SESSION_KIND_DERIVATION:
            raise PrepareRefusal(
                f"registration: session {session_id} is kind {session.session_kind!r}, "
                "not a derivation session"
            )
    registration = set(session_ids)
    return tuple(
        observation
        for observation in snapshot.observations
        if observation.bracket_session_id in registration
    )


def _select_members(
    observations: Iterable[LedgerObservation],
    repo_root: Path,
    level_screen_threshold: Decimal,
    corpus_root: Path | None = None,
    night_plan_ids: Mapping[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[dict[str, Any]]]:
    """Split the registration's VALID rows into members and named exclusions.

    Membership turns on the replay outcome and nothing else: no value is
    consulted, so the corpus cannot be fitted to the screen it will set.
    """

    members: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    comparisons: list[dict[str, Any]] = []
    ordered = sorted(observations, key=lambda row: row.sequence)
    for row in ordered:
        _refuse_restricted_observation(row)
    corpus_paths = {}
    if corpus_root is not None:
        # Check every valid row's path before opening any member evidence.
        for row in ordered:
            if row.classification_disposition != "valid":
                continue
            if row.attempt_id in corpus_paths:
                raise PrepareRefusal(f"duplicate valid attempt id {row.attempt_id}")
            corpus_paths[row.attempt_id] = _corpus_relative_custody(
                row.custody_locator, row.attempt_id, row.bracket_session_id, corpus_root,
                # A missing plan id refuses ("" never names a path part); it
                # never falls back to the Revision 5 session-id rule.
                **({} if night_plan_ids is None else {
                    "night_plan_id": night_plan_ids.get(row.bracket_session_id) or ""}),
            )
    for observation in ordered:
        if observation.classification_disposition != "valid":
            continue
        evidence, _manifest = _read_member_evidence(observation)
        resolved, detail = anchor_v3_replay_outcome(evidence)
        entry = {
            "member_id": observation.attempt_id,
            "manifest_sha256": observation.artifact_sha256["manifest.json"],
            "instrument_evidence_sha256": observation.artifact_sha256[
                "instrument_evidence.json"
            ],
        }
        if not resolved:
            if detail not in REGISTERED_CORPUS_EXCLUSION_REASONS:
                raise PrepareRefusal(
                    f"member {observation.attempt_id}: unregistered exclusion "
                    f"mechanism {detail!r}"
                )
            excluded.append({**entry, "reason": detail})
            continue
        lexeme = evidence.get("b_fiducial_s")
        if not isinstance(lexeme, str) or observation.exact_bound_lexeme_s != lexeme:
            raise PrepareRefusal(
                f"member {observation.attempt_id}: primary b_fiducial_s does not "
                "match the ledger row's exact bound lexeme"
            )
        members.append({**entry, "b_fiducial_s": lexeme,
                        "source_directory": corpus_paths[observation.attempt_id]
                        if corpus_root is not None else _repo_relative_custody(
                            observation.custody_locator, observation.attempt_id,
                            repo_root,
                        ),
                        "content_id": observation.content_id})
        comparisons.append(
            {
                "member_id": observation.attempt_id,
                "b_fiducial_s": lexeme,
                "exceeds_prior_level_screen": Decimal(lexeme)
                > level_screen_threshold,
            }
        )
    return members, excluded, comparisons


def _registered_dispositions(path: Path | None = None) -> dict[str, str]:
    """Read the dated, content-addressed A-7 exemptions fail closed."""
    path = DISPOSITION_REGISTRY if path is None else path
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise PrepareRefusal(f"observation disposition registry unreadable: {error}") from error
    try:
        return parse_disposition_registry(raw, expected_sha256=DISPOSITION_REGISTRY_SHA256)
    except DispositionRegistryError as error:
        raise PrepareRefusal(f"observation disposition {error}; not issued") from error


def _battery_computed_set(
    snapshot: Any, registration_ids: set[str], target_epoch: Mapping[str, Any],
    dispositions: Mapping[str, str],
) -> set[str]:
    """Every session whose battery verdict the epoch must account for (§4.4 step 2).

    The registration's sessions, the owners of an undisposed foreign valid
    row (A-7), and S: every terminal derivation session owning a finalized
    target-epoch row, except (i) a session owning a row the pinned registry
    disposes and (ii) a session captured before A-R5b (no ``battery_float``
    key in any authenticating evidence).  Exemption (ii) never applies to a
    registration session.
    """

    # predates_battery_float opens the primary evidence. Even its input
    # selection must wait until we know the complete history is permissible.
    _refuse_restricted_target_epoch(target_epoch)
    if (not isinstance(registration_ids, (set, frozenset))
            or any(not usable_identifier(session_id) for session_id in registration_ids)):
        raise PrepareRefusal("no registration authorized for 25G429")
    refuse_restricted_sessions(snapshot)
    foreign_owners = {
        observation.bracket_session_id
        for observation in snapshot.observations
        if observation.classification_disposition == "valid"
        and observation.bracket_session_id not in registration_ids
        and dict(observation.identity_epoch) == target_epoch
        and observation.content_id not in dispositions
    }
    epoch_sessions = {
        session.session_id
        for session in snapshot.bracket_sessions
        if session.session_kind == SESSION_KIND_DERIVATION
        and session.state in TERMINAL_SESSION_STATES
        and any(dict(row.identity_epoch) == target_epoch for row in session.finalized_slots.values())
        and not any(row.content_id in dispositions for row in session.finalized_slots.values())
        and (session.session_id in registration_ids
             or not battery_float.predates_battery_float(session))
    }
    return set(registration_ids) | foreign_owners | epoch_sessions


def _battery_eligible(session: Any) -> bool:
    """Present, derivation-kind and terminal: a session whose verdict can be authenticated."""
    return (session is not None and session.session_kind == SESSION_KIND_DERIVATION
            and session.state in TERMINAL_SESSION_STATES)


def registration_target_epoch(snapshot: Any, session_ids: Sequence[str]) -> dict[str, Any]:
    """The registration's own epoch: the unanimous identity_epoch of the finalized rows of its
    named sessions that are present and terminal.  Refuses 'registration: its sessions hold no
    observations' when there are none and 'registration: rows disagree on the identity epoch'
    when they differ.  Both texts are the issuer's existing ones."""
    refuse_restricted_sessions(snapshot, session_ids)
    by_id = snapshot.bracket_session_by_id
    sessions = {session_id for session_id in session_ids
                if by_id.get(session_id) is not None
                and by_id[session_id].state in TERMINAL_SESSION_STATES}
    epochs = [dict(observation.identity_epoch) for observation in snapshot.observations
              if observation.bracket_session_id in sessions]
    if not epochs:
        raise PrepareRefusal("registration: its sessions hold no observations")
    if any(epoch != epochs[0] for epoch in epochs):
        raise PrepareRefusal("registration: rows disagree on the identity epoch")
    _refuse_restricted_target_epoch(epochs[0])
    return epochs[0]


@dataclasses.dataclass(frozen=True, slots=True)
class AuthenticatedBatteryEpoch:
    target_epoch: Mapping[str, Any]              # types.MappingProxyType of the registration's own epoch
    computed_ids: frozenset[str]                 # R ∪ F ∪ S from _battery_computed_set
    eligible_ids: frozenset[str]                 # computed_ids that are present, derivation-kind and terminal
    verdicts: tuple[battery_float.AuthenticatedVerdict, ...]   # one per eligible id, sorted by id
    non_pass_ids: frozenset[str]                 # {v.session_id for v in verdicts if v.status != "pass"}
    foreign_rows: tuple[tuple[str, str], ...]    # A-7: (attempt_id, owner session id), sorted by attempt id


def _foreign_rows(
    snapshot: Any, excluded_owners: set[str], target_epoch: Mapping[str, Any],
    dispositions: Mapping[str, str],
) -> tuple[tuple[str, str], ...]:
    """Addendum A-7: valid undisposed target-epoch rows owned outside the registration."""
    return tuple(sorted(
        (observation.attempt_id, observation.bracket_session_id)
        for observation in snapshot.observations
        if observation.classification_disposition == "valid"
        and observation.bracket_session_id not in excluded_owners
        and dict(observation.identity_epoch) == target_epoch
        and observation.content_id not in dispositions
    ))


def authenticate_battery_epoch(
    snapshot: Any, registration_ids: Sequence[str], *, repo_root: Path,
    target_epoch: Mapping[str, Any], preregistration_sha256: str,
) -> AuthenticatedBatteryEpoch:
    """Authenticate every window the epoch must account for (obligations v1.1 §4.4).

    The ONE walk of a Revision 5 epoch, shared by `prepare-candidate` and the
    `check` dry run.  Named windows are authenticated first, so no unnamed
    session's evidence is opened (``predates_battery_float``) behind a named
    window without an authentic verdict.  Any refusal propagates: there is no
    partial collection.
    """
    refuse_ledger(snapshot)
    by_id = snapshot.bracket_session_by_id
    _refuse_restricted_target_epoch(target_epoch)
    refuse_restricted_sessions(snapshot)
    refuse_restricted_sessions(snapshot, registration_ids)
    registration = set(registration_ids)
    verdicts: dict[str, battery_float.AuthenticatedVerdict] = {}

    def authenticate(session_ids: Iterable[str]) -> None:
        for session_id in sorted(session_ids, key=str):
            verdicts[session_id] = battery_float.authenticate_committed_verdict(
                repo_root, session=by_id[session_id],
                preregistration_sha256=preregistration_sha256,
            )

    authenticate({session_id for session_id in registration if _battery_eligible(by_id.get(session_id))})
    dispositions = _registered_dispositions()
    computed = _battery_computed_set(snapshot, registration, target_epoch, dispositions)
    eligible = {session_id for session_id in computed if _battery_eligible(by_id.get(session_id))}
    authenticate(eligible - set(verdicts))
    ordered = tuple(verdicts[session_id] for session_id in sorted(verdicts, key=str))
    non_pass = frozenset(verdict.session_id for verdict in ordered if verdict.status != "pass")
    return AuthenticatedBatteryEpoch(
        target_epoch=types.MappingProxyType(dict(target_epoch)),
        computed_ids=frozenset(computed),
        eligible_ids=frozenset(eligible),
        verdicts=ordered,
        non_pass_ids=non_pass,
        foreign_rows=_foreign_rows(snapshot, registration | non_pass, target_epoch, dispositions),
    )


def unauthenticated_battery_epoch(
    snapshot: Any, registration_ids: Sequence[str], target_epoch: Mapping[str, Any],
) -> AuthenticatedBatteryEpoch:
    """A generation without the battery obligation: no verdict, and A-7 over no registry."""
    _refuse_restricted_target_epoch(target_epoch)
    refuse_restricted_sessions(snapshot)
    refuse_restricted_sessions(snapshot, registration_ids)
    return AuthenticatedBatteryEpoch(
        target_epoch=types.MappingProxyType(dict(target_epoch)),
        computed_ids=frozenset(), eligible_ids=frozenset(), verdicts=(), non_pass_ids=frozenset(),
        foreign_rows=_foreign_rows(snapshot, set(registration_ids), target_epoch, {}),
    )


@dataclasses.dataclass(frozen=True, slots=True)
class BatteryEpochPolicy:
    clean_declared: tuple[str, ...]   # declared ∩ {v.session_id} − non_pass_ids
    not_computed: tuple[str, ...]     # declared − {v.session_id}
    omitted: tuple[str, ...]          # non_pass_ids − declared
    over_bound: tuple[str, ...]       # sorted(non_pass_ids) if len(non_pass_ids) > 1 else ()
    foreign_rows: tuple[tuple[str, str], ...]   # epoch.foreign_rows


def battery_epoch_policy(epoch: AuthenticatedBatteryEpoch, *, declared: frozenset[str]) -> BatteryEpochPolicy:
    """The one decision over an authenticated epoch; rendered by the issuer and the dry run."""
    authenticated = {verdict.session_id for verdict in epoch.verdicts}
    return BatteryEpochPolicy(
        clean_declared=tuple(sorted((declared & authenticated) - epoch.non_pass_ids)),
        not_computed=tuple(sorted(declared - authenticated)),
        omitted=tuple(sorted(epoch.non_pass_ids - declared)),
        over_bound=tuple(sorted(epoch.non_pass_ids)) if len(epoch.non_pass_ids) > 1 else (),
        foreign_rows=epoch.foreign_rows,
    )


def refuse_battery_policy(policy: BatteryEpochPolicy) -> None:
    """The issuer's rendering: its unchanged refusal texts, in its order.

    A-7 is not raised here: the issuer raises it at its own place, after
    member selection, from ``epoch.foreign_rows``.
    """
    if policy.clean_declared or policy.not_computed or policy.omitted:
        raise PrepareRefusal(
            "battery-confounded set mismatch: "
            + "; ".join(
                part for part in (
                    "clean session declared confounded: " + ", ".join(policy.clean_declared)
                    if policy.clean_declared else "",
                    "declared session is not a terminal derivation session of this registration "
                    "or an A-7 foreign-row owner: " + ", ".join(policy.not_computed)
                    if policy.not_computed else "",
                    "computed non-pass session omitted: " + ", ".join(policy.omitted)
                    if policy.omitted else "",
                ) if part
            )
        )
    # A-R5b "Replacement": at most one replacement window per epoch; any
    # further window with either verdict stops the epoch.
    if policy.over_bound:
        raise PrepareRefusal(
            "more than one battery-float non-pass window in this epoch: "
            + ", ".join(policy.over_bound) + "; the epoch stops and returns to council"
        )


def dry_run_battery_blockers(policy: BatteryEpochPolicy) -> list[str]:
    """The dry run's rendering: counts and session ids only, never attempt ids."""
    blockers = [f"clean session declared confounded: {session_id}"
                for session_id in policy.clean_declared]
    blockers.extend("declared session is not a terminal derivation session of this registration "
                    f"or an A-7 foreign-row owner: {session_id}" for session_id in policy.not_computed)
    blockers.extend(f"computed non-pass session omitted: {session_id}" for session_id in policy.omitted)
    if policy.over_bound:
        blockers.append("more than one battery-float non-pass window in this epoch: "
                        + ", ".join(policy.over_bound))
    if policy.foreign_rows:
        owners = sorted({owner for _, owner in policy.foreign_rows}, key=str)
        blockers.append(f"valid same-epoch observations outside this registration: "
                        f"{len(policy.foreign_rows)} rows owned by {', '.join(owners)} "
                        "(ruling 46 addendum A-7)")
    return blockers


def _derivation_frame_cadence(
    members: Sequence[Mapping[str, Any]], observations: Sequence[LedgerObservation],
) -> dict[str, float]:
    """Summarize authenticated native frames of retained derivation members."""
    if restricted_metadata(members):
        raise PrepareRefusal("no registration authorized for 25G429")
    for row in observations:
        _refuse_restricted_observation(row)
    by_id = {row.attempt_id: row for row in observations}
    lengths: list[float] = []
    for member in members:
        observation = by_id[member["member_id"]]
        raw_path = Path(observation.custody_locator) / "raw/powermetrics.plist"
        try:
            raw = raw_path.read_bytes()
        except OSError as error:
            raise PrepareRefusal(f"member {observation.attempt_id}: native frames unreadable: {error}") from error
        if hashlib.sha256(raw).hexdigest() != observation.artifact_sha256.get("raw/powermetrics.plist"):
            raise PrepareRefusal(f"member {observation.attempt_id}: native frames disagree with ledger hash")
        try:
            lengths.extend(record.elapsed_ns / 1_000_000_000 for record in parse_powermetrics_records(raw)[1:])
        except (ValueError, TypeError) as error:
            raise PrepareRefusal(f"member {observation.attempt_id}: native frames unparseable: {error}") from error
    if not lengths:
        raise PrepareRefusal("derivation corpus has no native frames")
    return {"median_s": std_statistics.median(lengths), "max_s": max(lengths)}


def _corpus_statistics(members: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Decimal statistics exactly as r6, at an explicit working precision."""

    values = [Decimal(member["b_fiducial_s"]) for member in members]
    ids = [member["member_id"] for member in members]
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        count = Decimal(len(values))
        mean = sum(values, Decimal(0)) / count
        sample_sd = (
            sum((value - mean) ** 2 for value in values) / (count - 1)
        ).sqrt()
        return {
            "minimum_s": str(min(values)),
            "minimum_member_id": ids[values.index(min(values))],
            "maximum_s": str(max(values)),
            "maximum_member_id": ids[values.index(max(values))],
            "range_s": str(max(values) - min(values)),
            "mean_presentation_s": {
                "value": str(mean.quantize(PRESENTATION_QUANTUM_S, rounding=ROUND_HALF_EVEN)),
                "label": "rounded_presentation",
                "rounding_rule": "ROUND_HALF_EVEN to quantum 0.000000000000000001 s",
            },
            "sample_sd_presentation_s": {
                "value": str(sample_sd.quantize(PRESENTATION_QUANTUM_S, rounding=ROUND_HALF_EVEN)),
                "label": "rounded_presentation",
                "rounding_rule": "ROUND_HALF_EVEN to quantum 0.000000000000000001 s",
            },
        }


def within_window_prediction(
    members: Sequence[Mapping[str, Any]], member_session_ids: Mapping[str, str],
) -> dict[str, Any]:
    """Revision 6 arithmetic on already-selected members, with df n minus K.

    Session membership is explicit, never inferred from an operator's paths.
    The caller must have completed the blind campaign gates before calling.
    """
    ids = [member["member_id"] for member in members]
    if len(set(ids)) != len(ids) or set(ids) != set(member_session_ids):
        raise PrepareRefusal("within-window prediction requires one session binding per member")
    windows: dict[str, list[Decimal]] = {}
    for member in members:
        session_id = member_session_ids[member["member_id"]]
        if not isinstance(session_id, str) or not session_id:
            raise PrepareRefusal("within-window prediction has an absent session binding")
        value = Decimal(member["b_fiducial_s"])
        if not value.is_finite():
            raise PrepareRefusal("within-window prediction has a non-finite member")
        windows.setdefault(session_id, []).append(value)
    n, k = len(members), len(windows)
    df = n - k
    if df < 1:
        raise PrepareRefusal("within-window prediction requires positive n-K degrees of freedom")
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        ssw = Decimal(0)
        for values in windows.values():
            mean = sum(values, Decimal(0)) / Decimal(len(values))
            ssw += sum((value - mean) ** 2 for value in values)
        sd = (ssw / Decimal(df)).sqrt().quantize(
            PRESENTATION_QUANTUM_S, rounding=ROUND_HALF_EVEN,
        )
    proof = build_quantile_proof(df)
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        t995 = student_t_quantile("0.995", df)
    return {
        "n": n,
        "K": k,
        "degrees_of_freedom": df,
        "s_within_presentation_s": {
            "value": str(sd), "label": "rounded_presentation",
            "rounding_rule": "ROUND_HALF_EVEN to quantum 0.000000000000000001 s",
        },
        "prediction_99_within_window_two_draw_s": two_draw_prediction_lexeme(t995, str(sd)),
        "rule": WITHIN_WINDOW_TWO_DRAW_PREDICTION_RULE,
        "quantile_method": QUANTILE_METHOD,
        "quantile_proof": proof,
    }



def revision_six_dependence(members, observations, records, screen, within, ceiling_terms):
    """Report-only window and adjacent-slot diagnostics from the fixed corpus."""
    if (isinstance(members, (str, bytes, bytearray, memoryview, Mapping))
            or not isinstance(members, Iterable)
            or isinstance(observations, (str, bytes, bytearray, memoryview, Mapping))
            or not isinstance(observations, Iterable)
            or not isinstance(records, Mapping)
            or not isinstance(within, Mapping)
            or not isinstance(ceiling_terms, Mapping)):
        raise PrepareRefusal("revision_six_dependence requires sequence inputs and mapping records")
    member_list = tuple(members)
    observation_list = tuple(observations)
    if (restricted_metadata(records) or restricted_metadata(within)
            or restricted_metadata(ceiling_terms)):
        raise PrepareRefusal("no registration authorized for 25G429")
    if not member_list:
        raise PrepareRefusal("revision_six_dependence requires at least one member")
    for sid, rec in records.items():
        if not usable_identifier(sid) or not isinstance(rec, Mapping):
            raise PrepareRefusal("revision_six_dependence: malformed window record")
        if "timing" not in rec or (rec["timing"] is not None and not isinstance(rec["timing"], Mapping)):
            raise PrepareRefusal("revision_six_dependence: malformed window timing")
    by_id: dict[str, Any] = {}
    seen_slots: set[tuple[str, str]] = set()
    for row in observation_list:
        _refuse_restricted_observation(row)
        attempt_id = getattr(row, "attempt_id", None)
        if not usable_identifier(attempt_id) or attempt_id in by_id:
            raise PrepareRefusal("revision_six_dependence: invalid or duplicate observation attempt_id")
        if (row.identity_epoch["os_build"].strip() != row.t1_bindings["os_build"].strip()
                or not matching_t1(row.identity_epoch, row.t1_bindings)):
            raise PrepareRefusal("revision_six_dependence: conflicting observation build identity")
        row_sid = getattr(row, "bracket_session_id", None)
        if row_sid is not None:
            row_slot = getattr(row, "bracket_slot", None)
            if not usable_identifier(row_sid) or not usable_identifier(row_slot):
                raise PrepareRefusal("revision_six_dependence: malformed observation session or slot")
            slot_key = (row_sid, row_slot)
            if slot_key in seen_slots:
                raise PrepareRefusal("revision_six_dependence: duplicate observation session and slot")
            seen_slots.add(slot_key)
        by_id[attempt_id] = row
    resolved_members: list[tuple[Mapping[str, Any], Any]] = []
    seen_members: set[str] = set()
    member_builds: set[str] = set()
    for member in member_list:
        _refuse_restricted_member_metadata(member)
        member_id = member.get("member_id")
        if not usable_identifier(member_id) or member_id in seen_members or member_id not in by_id:
            raise PrepareRefusal("revision_six_dependence: invalid, duplicate or missing member_id")
        seen_members.add(member_id)
        row = by_id[member_id]
        if (not usable_identifier(getattr(row, "bracket_session_id", None))
                or not usable_identifier(getattr(row, "bracket_slot", None))):
            raise PrepareRefusal("revision_six_dependence: observation lacks session or slot binding")
        if row.bracket_session_id not in records or records[row.bracket_session_id]["timing"] is None:
            raise PrepareRefusal("revision_six_dependence: selected member window lacks timing record")
        row_build = row.identity_epoch["os_build"].strip()
        if "os_build" in member and member["os_build"].strip() != row_build:
            raise PrepareRefusal("revision_six_dependence: member os_build disagrees with observation")
        for field in ("identity_epoch", "t1_bindings"):
            if field in member:
                binding = member[field]
                if (restricted_build(binding, binding)
                        or binding["os_build"].strip() != row_build
                        or not matching_t1(binding, getattr(row, field))):
                    raise PrepareRefusal(f"revision_six_dependence: member {field} disagrees with observation")
        member_builds.add(row_build)
        resolved_members.append((member, row))
    if len(member_builds) != 1:
        raise PrepareRefusal("revision_six_dependence: conflicting member build identities")
    grouped = {}
    for member, row in resolved_members:
        grouped.setdefault(row.bracket_session_id, []).append((row, Decimal(member["b_fiducial_s"])))
    diagnostics, medians, pairs = [], [], []
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        n, k = len(member_list), len(grouped)
        mean = sum((value for group in grouped.values() for _, value in group), Decimal(0)) / n
        ssb = Decimal(0)
        for sid in records:
            group = grouped.get(sid, [])
            timing = records[sid]["timing"]
            if timing is None:
                continue
            window_timing = {"window_start": timing["start"], "window_end": timing["end"],
                "previous_window_session_id": timing["previous_window_session_id"],
                "start_to_start_interval": timing["start_to_start_interval"],
                "inter_window_gap": timing["inter_window_gap"]}
            if not group:
                diagnostics.append({"session_id": sid, "member_count": 0, "median_s": None,
                    "mean_s": None, "sample_sd_s": None, **window_timing})
                continue
            values = [value for _, value in group]
            window_mean = sum(values, Decimal(0)) / len(values)
            median = std_statistics.median(values)
            medians.append(median)
            ssb += len(values) * (window_mean - mean) ** 2
            sd = ((sum((v - window_mean) ** 2 for v in values) / (len(values) - 1)).sqrt()
                  if len(values) > 1 else None)
            diagnostics.append({"session_id": sid, "member_count": len(values),
                "median_s": str(median), "mean_s": str(window_mean),
                "sample_sd_s": str(sd) if sd is not None else None,
                **window_timing})
            slots = {row.bracket_slot: value for row, value in group}
            # Fixed derivation slots are s01 ... s12; never bridge a gap.
            for slot in range(1, 12):
                left, right = f"d{slot:02d}", f"d{slot + 1:02d}"
                if left in slots and right in slots:
                    pairs.append((slots[left], slots[right]))
        icc = None
        if k >= 2:
            msb = ssb / (k - 1)
            ssw = sum((sum((v - sum((x for _, x in group), Decimal(0)) / len(group)) ** 2
                            for _, v in group) for group in grouped.values()), Decimal(0))
            msw = ssw / (n - k)
            n0 = (Decimal(n) - sum(Decimal(len(g)) ** 2 for g in grouped.values()) / n) / (k - 1)
            denominator = msb + (n0 - 1) * msw
            if denominator:
                icc = str(max(Decimal(0), (msb - msw) / denominator))
        rho = None
        if len(pairs) >= 3:
            def ranks(values):
                ordered = sorted(values)
                return [Decimal(ordered.index(v) + 1 + len(ordered) - ordered[::-1].index(v)) / 2 for v in values]
            left, right = ranks([p[0] for p in pairs]), ranks([p[1] for p in pairs])
            lm, rm = sum(left) / len(left), sum(right) / len(right)
            denominator = (sum((v-lm)**2 for v in left) * sum((v-rm)**2 for v in right)).sqrt()
            if denominator:
                rho = str(sum((a-lm)*(b-rm) for a, b in zip(left, right)) / denominator)
        ceiling = max(ceiling_terms.values())
        return {"windows": diagnostics, "window_median_range_divided_by_S": str((max(medians)-min(medians))/screen),
                "ICC": icc, "rho1": rho, "rho1_pairs": len(pairs),
                "Q99": str(ceiling_terms["Q99"]), "Q99_within": within["prediction_99_within_window_two_draw_s"],
                "ceiling_set_by": [name for name, value in ceiling_terms.items() if value == ceiling]}

def battery_verdict(args: argparse.Namespace) -> int:
    """Write one window's battery-float harvest verdict (obligations v1.1 §4.2).

    Runs at harvest, after the session is terminal and before any B value or
    disposition is read; the operator commits the file with the head pin.
    Prints one status line and never a count, a value or a slot.
    """

    try:
        path = _battery_verdict(args)
    except PrepareRefusal as refusal:
        print(f"REFUSED: {refusal.reason}")
        return 3
    status = json.loads(path.read_text(encoding="utf-8"))["status"]
    print(f"{args.session_id}: battery={status.removeprefix('battery_float_')}")
    return 0


def _battery_verdict(args: argparse.Namespace) -> Path:
    repo_root = Path(args.repo_root)
    try:
        preregistration_bytes = Path(args.preregistration).read_bytes()
    except OSError as error:
        raise PrepareRefusal(f"pre-registration unreadable: {error}") from error
    preregistration_sha256 = hashlib.sha256(preregistration_bytes).hexdigest()
    if preregistration_sha256 != args.preregistration_sha256:
        raise PrepareRefusal(
            f"pre-registration sha256 {preregistration_sha256} does not match the "
            f"pinned {args.preregistration_sha256}"
        )
    try:
        preregistration_text = preregistration_bytes.decode("utf-8")
    except UnicodeDecodeError as error:
        raise PrepareRefusal(f"pre-registration is not valid UTF-8: {error}") from error
    target_pins = legacy_registration_target(preregistration_text)
    snapshot = load_calibration_ledger_snapshot(
        args.ledger, args.head_pin, require_committed_pin=False,
        verify_custody=False, mode="read_replay", repo_root=repo_root,
    )
    if Path(args.head_pin).resolve() != (repo_root / battery_float.LEDGER_HEAD_PIN).resolve():
        raise PrepareRefusal("head pin must be configs/calibration/calibration_ledger_head.json")
    refuse_ledger(snapshot)
    refuse_restricted_sessions(snapshot)
    session = snapshot.bracket_session_by_id.get(args.session_id)
    if session is None:
        raise PrepareRefusal(f"session {args.session_id} is not in the ledger")
    if session.session_kind != SESSION_KIND_DERIVATION:
        raise PrepareRefusal(f"session {args.session_id} is kind {session.session_kind!r}, not derivation")
    if session.state not in TERMINAL_SESSION_STATES:
        raise PrepareRefusal(f"session {args.session_id} is {session.state!r}, not terminal")
    if not session.finalized_slots:
        raise PrepareRefusal("no finalized slot; nothing to record")
    if not any(dict(row.identity_epoch) == REVISION_FIVE_EPOCH
               for row in session.finalized_slots.values()):
        raise PrepareRefusal(f"session {args.session_id} holds no Revision 5 epoch row")
    refuse_restricted_sessions(snapshot, (args.session_id,))
    require_registration_pins(snapshot, (args.session_id,), target_pins)
    if battery_float.predates_battery_float(session):
        raise PrepareRefusal("pre-A-R5b session")
    try:
        relative = battery_float.verdict_relative_path(args.session_id)
    except ValueError as error:
        raise PrepareRefusal(str(error)) from error
    path = repo_root / relative
    if path.exists():
        raise PrepareRefusal("record exists")
    try:
        module_sha256 = hashlib.sha256(
            (repo_root / "joulewise" / "battery_float.py").read_bytes()).hexdigest()
    except OSError as error:
        raise PrepareRefusal(f"joulewise/battery_float.py unreadable under --repo-root: {error}") from error
    # Read-only: the tool never commits; the operator does (§4.9 step iv).
    try:
        tool_commit = subprocess.run(
            ("git", "-C", str(repo_root), "rev-parse", "HEAD"),
            check=False, capture_output=True, text=True,
        ).stdout.strip()
    except OSError:
        tool_commit = ""
    if not re.fullmatch(r"[0-9a-f]{40}", tool_commit):
        raise PrepareRefusal("--repo-root has no readable Git HEAD")
    try:
        record = battery_float.verdict_record(
            session, snapshot=snapshot, preregistration_sha256=preregistration_sha256,
            tool_commit=tool_commit, module_sha256=module_sha256,
            wall_time_s=time.time(),
        )
    except battery_float.CustodyFailure as failure:
        raise PrepareRefusal(
            f"custody failure: {failure.detail}; restore the custody bytes byte-exact "
            "from the harvest archive"
        ) from failure
    except ValueError as error:
        raise PrepareRefusal(str(error)) from error
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "xb") as handle:
            handle.write(battery_float.render_verdict(record))
    except FileExistsError as error:
        raise PrepareRefusal("record exists") from error
    return path


def prepare_candidate(args: argparse.Namespace) -> int:
    try:
        payload = _prepare_candidate(args)
    except PrepareRefusal as refusal:
        print(f"REFUSED: {refusal.reason}")
        return 3
    out = Path(args.out)
    out.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(f"candidate written (NOT ISSUED): {out}")
    print(f"corpus n: {payload['derivation_corpus']['n']}")
    print(f"screen_rule: {payload['registered_generation_row']['screen_rule']}")
    return 0


def _prepare_candidate(args: argparse.Namespace) -> dict[str, Any]:
    # The D-125 reference is a PRE-condition, not a field to backfill: without
    # it the successor derivation would settle D-125 implicitly (ruling 46 V7).
    if not args.d125_ruling:
        raise PrepareRefusal("d125_ruling reference absent; refusing to emit (ruling 46 V7)")
    preregistration = Path(args.preregistration)
    try:
        preregistration_bytes = preregistration.read_bytes()
    except OSError as error:
        raise PrepareRefusal(f"pre-registration unreadable: {error}") from error
    try:
        preregistration_text = preregistration_bytes.decode("utf-8")
    except UnicodeDecodeError as error:
        raise PrepareRefusal("pre-registration is not valid UTF-8") from error
    preregistration_sha256 = hashlib.sha256(preregistration_bytes).hexdigest()
    # B-3: the arm materials carry the digest of the text the campaign was armed
    # under.  Without this pin the tool would derive against whatever the file
    # says TODAY, which is exactly the edit a pre-registration exists to forbid.
    if preregistration_sha256 != args.preregistration_sha256:
        raise PrepareRefusal(
            f"pre-registration sha256 {preregistration_sha256} does not match the "
            f"pinned {args.preregistration_sha256}; not issued"
        )
    registered_os_build, registered_powermetrics = legacy_registration_target(preregistration_text)

    snapshot = load_calibration_ledger_snapshot(
        args.ledger,
        args.head_pin,
        require_committed_pin=True,
        verify_custody=False,
        mode="read_replay",
        repo_root=Path(args.repo_root),
    )
    session_ids = _session_names(args.registration_session_id)
    named_confounded = _session_names(getattr(args, "battery_confounded_session_id", ()))
    refuse_named_both(session_ids, named_confounded)
    refuse_restricted_sessions(snapshot)
    refuse_restricted_sessions(snapshot, session_ids)
    refuse_restricted_sessions(snapshot, named_confounded)
    refuse_open_registration(snapshot, session_ids)
    refuse_open_registration(snapshot, named_confounded)
    refuse_ledger(snapshot)
    require_registration_pins(
        snapshot, session_ids + named_confounded, (registered_os_build, registered_powermetrics),
    )
    revision_six = "# Revision 6 (" in preregistration_text
    declaration = None
    rev6_records = rev6_replay = None
    all_revision_six_ids = ()
    if revision_six:
        declaration = revision_six_declaration(preregistration_text)
        ordered = revision_six_sessions(snapshot, (*session_ids, *named_confounded), declaration)
        all_revision_six_ids = tuple(session.session_id for session in ordered)
        if any(getattr(args, field, None) for field in ("ed_ruling", "nights_ruling", "slot_count_ruling")):
            raise PrepareRefusal("Revision 6 accepts no command-line ruling; a sealed amendment is required")
        rev6_records = revision_six_records(getattr(args, "harvest_record", ()), ordered, declaration,
                                           repo_root=Path(args.repo_root))
        all_rows = _registration_observations(snapshot, all_revision_six_ids)
        if any(dict(row.identity_epoch) != declaration["identity_epoch"] or row.t1_bindings.get("mlx_version") != "0.31.2"
               for row in all_rows):
            raise PrepareRefusal("Revision 6 row identity epoch or MLX pin disagrees with registration")
        window_ids = tuple(session.session_id for session in ordered if session.finalized_slots)
        epoch = authenticate_battery_epoch(snapshot, window_ids, repo_root=Path(args.repo_root),
            target_epoch=declaration["identity_epoch"], preregistration_sha256=args.preregistration_sha256)
        if set(named_confounded) != set(epoch.non_pass_ids):
            raise PrepareRefusal("Revision 6 battery-confounded set mismatch")
        rev6_replay = revision_six_count_replay(ordered, rev6_records, declaration, set(epoch.non_pass_ids))
        if rev6_replay["decision"] != "CLOSE_AND_DERIVE":
            stops = sorted({stop for item in rev6_replay["sessions"] for stop in item["stops"]})
            raise PrepareRefusal("Revision 6 " + rev6_replay["decision"] + ": " + ", ".join(stops) + "; B stays unread")
        campaign_r9 = revision_six_close_record(args, ordered, rev6_records, declaration, rev6_replay)
        session_ids = tuple(sid for sid in window_ids if sid not in epoch.non_pass_ids)
        if hashlib.sha256(Path(args.predecessor_acceptance).read_bytes()).hexdigest() != declaration["predecessor"]["file_sha256"]:
            raise PrepareRefusal("Revision 6 requires pinned P8 predecessor file digest")
    predecessor = _authenticated_predecessor(Path(args.predecessor_acceptance))
    if revision_six and (predecessor["acceptance_id"] != declaration["predecessor"]["acceptance_id"]
            or predecessor["acceptance_id"] != "d079_calibration_acceptance_v2_n17_r8"
            or predecessor.get("derivation_sha256") != declaration["predecessor"]["derivation_sha256"]
            or predecessor["prospective_rederivation"]["estimator_code_sha256"] != declaration["pins"]["estimator_code_sha256"]):
        raise PrepareRefusal("Revision 6 requires pinned P8 predecessor identity, derivation and estimator pins")
    predecessor_statistics = predecessor["decimal_derivation"]["source_statistics"]
    level_screen_threshold = Decimal(
        predecessor["decimal_derivation"]["ratified_operatives"][
            "preflight_level_screen_s"
        ]
    )
    # The A-4 literal describes THIS predecessor's corpus; if it ever stops
    # doing so, the diagnostic it feeds is meaningless and the run refuses
    # rather than reporting against a number from another generation.
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        recomputed = Decimal(predecessor_statistics["maximum_s"]) + Decimal(
            predecessor_statistics["range_s"]
        )
    if recomputed != R6_MAXIMUM_PLUS_RANGE_S:
        raise PrepareRefusal(
            f"predecessor maximum plus range {recomputed} does not equal the "
            f"ruled diagnostic {R6_MAXIMUM_PLUS_RANGE_S} (CG46 addendum A-4); "
            "not issued"
        )

    observations = _registration_observations(snapshot, session_ids)
    # The TARGET epoch is the registration's own, read from its rows before any
    # value is looked at, and it must be unanimous.
    if not observations:
        raise PrepareRefusal("registration: its sessions hold no observations")
    target_epoch = registration_target_epoch(snapshot, session_ids)
    revision_five = target_epoch == REVISION_FIVE_EPOCH and not revision_six
    if revision_five:
        if predecessor["acceptance_id"] != "d079_calibration_acceptance_v2_n17_r7":
            raise PrepareRefusal(
                "registration Revision 5 requires historical predecessor d079_calibration_acceptance_v2_n17_r7"
            )
        if "# Revision 5 (" not in preregistration_text:
            raise PrepareRefusal("25G83/v3 identity requires registration Revision 5")
        if re.search(r"<PR-L-MERGE-SHA>|<TEMPLATE-SHA256:[^>]+>", preregistration_text):
            raise PrepareRefusal("registration Revision 5 launch-context pins are unsealed placeholders")
        if not re.search(r"template at commit [0-9a-f]{40}\b", preregistration_text) or not re.search(
            r"template digests [0-9a-f]{64} and [0-9a-f]{64}\b",
            preregistration_text,
        ):
            raise PrepareRefusal("registration Revision 5 launch-context pins are malformed")
    # A-R5b battery float (final texts v1.1 §5.5; obligations v1.1 §4.4),
    # before the positional checks and before any B value is read.  Only the
    # Revision 5 registration carries the obligation; every other generation
    # keeps its behaviour byte for byte.  The committed harvest verdict is the
    # window verdict (A-R5b-1); the recomputation here is its custody check.
    if revision_five:
        try:
            epoch = authenticate_battery_epoch(
                snapshot, session_ids, repo_root=Path(args.repo_root), target_epoch=target_epoch,
                preregistration_sha256=args.preregistration_sha256,
            )
        except battery_float.BatteryVerdictRefusal as refusal:
            raise PrepareRefusal(f"{refusal}; not issued") from refusal
    elif not revision_six:
        epoch = unauthenticated_battery_epoch(snapshot, session_ids, target_epoch)
    refuse_battery_policy(battery_epoch_policy(epoch, declared=frozenset(named_confounded)))
    computed_confounded = set(epoch.non_pass_ids)
    session_ids = tuple(session_id for session_id in session_ids if session_id not in computed_confounded)
    observations = _registration_observations(snapshot, session_ids)
    if not observations:
        raise PrepareRefusal("registration: its sessions hold no observations")
    required_minimum = REVISION_FIVE_MINIMUM_CORPUS_SIZE if revision_five or revision_six else SUCCESSOR_MINIMUM_CORPUS_SIZE
    minimum = required_minimum if args.minimum_corpus_size is None else args.minimum_corpus_size
    if minimum != required_minimum:
        if revision_five or revision_six or minimum != RULED_ALTERNATIVE_CORPUS_SIZE:
            raise PrepareRefusal(f"--minimum-corpus-size {minimum} is not a ruled floor for this epoch; required {required_minimum}")
        if not args.ed_ruling:
            raise PrepareRefusal(f"corpus-size floor departure to {minimum} requires --ed-ruling")
    for observation in observations:
        if dict(observation.identity_epoch) != target_epoch:
            raise PrepareRefusal("registration: rows disagree on the identity epoch")
    # B-2: the corpus is bound to the pre-registered SHAPE -- three nights of
    # twelve declared slots -- because a corpus assembled from a different
    # schedule is a different experiment, whatever its statistics say.
    distinct_nights = len(set(session_ids))
    permitted_nights = {2, 3} if revision_five else {PREREGISTERED_NIGHT_COUNT}
    if not revision_six and distinct_nights not in permitted_nights and not args.nights_ruling:
        raise PrepareRefusal(
            f"registration names {distinct_nights} sessions, not the "
            f"pre-registered {sorted(permitted_nights) if revision_five else PREREGISTERED_NIGHT_COUNT}; --nights-ruling must "
            "name a written ruling to depart"
        )
    if revision_five and list(session_ids) != sorted(
        session_ids,
        key=lambda session_id: snapshot.bracket_session_by_id[session_id].capability_sequence,
    ):
        raise PrepareRefusal("Revision 5 sessions must be named in W1/W2/W3 ledger order")
    if not args.slot_count_ruling:
        for session_id in session_ids:
            declared = len(snapshot.bracket_session_by_id[session_id].declared_slots)
            if declared != PREREGISTERED_SLOTS_PER_NIGHT:
                raise PrepareRefusal(
                    f"session {session_id} declared {declared} slots, not the "
                    f"pre-registered {PREREGISTERED_SLOTS_PER_NIGHT}; "
                    "--slot-count-ruling must name a written ruling to depart"
                )
    if revision_five and len(session_ids) >= 2:
        w1_valid = sum(
            row.bracket_session_id == session_ids[0] and row.classification_disposition == "valid"
            for row in observations
        )
        if w1_valid < 6:
            raise PrepareRefusal(f"W1 futility procedure violation: W2 present with {w1_valid}/12 valid, below 6")
    # B-1: a change to either machine fact VOIDS the registration, so the rows
    # this corpus is built from must carry the identity the campaign was
    # registered under -- read from the text, not from a constant here.
    observed_powermetrics = {
        observation.t1_bindings.get("powermetrics_sha256")
        for observation in observations
    }
    if target_epoch.get("os_build") != registered_os_build:
        raise PrepareRefusal(
            f"registration os_build {target_epoch.get('os_build')!r} is not the "
            f"pre-registered {registered_os_build!r}; the registration is void"
        )
    if observed_powermetrics != {registered_powermetrics}:
        raise PrepareRefusal(
            "registration powermetrics sha256 "
            + ", ".join(sorted(str(item) for item in observed_powermetrics))
            + f" is not the pre-registered {registered_powermetrics}; the "
            "registration is void"
        )
    member_observations = observations
    frame_excluded = []
    if revision_six:
        frame_excluded = rev6_replay["excluded"]
        frame_ids = {entry["member_id"] for entry in frame_excluded}
        member_observations = tuple(row for row in observations if row.attempt_id not in frame_ids)
    members, excluded, comparisons = _select_members(
        member_observations, Path(args.repo_root), level_screen_threshold, args.corpus_root,
        {sid: record["plan_id"] for sid, record in rev6_records.items()} if revision_six else None,
    )
    if revision_six:
        excluded.extend(frame_excluded)
        if {row["member_id"] for row in members} != rev6_replay["member_ids"]:
            raise PrepareRefusal("Revision 6 member selection disagrees with blind count replay")
    n = len(members)
    if revision_five and len(session_ids) == 3:
        first_two = set(session_ids[:2])
        valid_first_two = sum(
            row.bracket_session_id in first_two and row.classification_disposition == "valid"
            for row in observations
        )
        if valid_first_two >= 12:
            raise PrepareRefusal("W3 was opened despite at least 12 valid observations after W2")
    # Addendum A-7: a valid row carrying the TARGET epoch that belongs to no
    # session of this registration is not silently left out of the corpus --
    # issuance refuses, because absorbing it would enlarge the corpus past the
    # pre-registration and ignoring it would hide a capture the successor's own
    # epoch produced.  Either way it is Ed's call, not the issuer's.
    foreign = [attempt for attempt, _ in epoch.foreign_rows]
    if foreign:
        raise PrepareRefusal(
            "valid same-epoch observations outside this registration: "
            + ", ".join(sorted(foreign))
            + "; not issued (ruling 46 addendum A-7)"
        )
    excursion_count = sum(Decimal(row["b_fiducial_s"]) > Decimal("0.075") for row in members)
    if revision_five or revision_six:
        over_inset = [row["member_id"] for row in members if Decimal(row["b_fiducial_s"]) > Decimal(str(PLATEAU_INSET_S))]
        if over_inset:
            raise PrepareRefusal(f"member B exceeds PLATEAU_INSET_S = {PLATEAU_INSET_S} s: " + ", ".join(over_inset))
    if n < minimum:
        raise PrepareRefusal(
            f"retained corpus n = {n} is below the required floor {minimum}; not issued"
        )

    challenged = [row for row in comparisons if row["exceeds_prior_level_screen"]]
    statistics = _corpus_statistics(members)
    if not (revision_five or revision_six) and len(challenged) >= SCREEN_CHALLENGE_MEMBER_LIMIT:
        raise PrepareRefusal(
            f"screen challenge: {len(challenged)} retained members exceed "
            f"{level_screen_threshold}; not issued, Ed rules in writing"
        )

    degrees_of_freedom = n - 1
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
    # The pre-registration refuses to issue on a df whose quantile is not
    # proven in the artifact's own record, so the proof is computed BEFORE the
    # predictions that depend on it, and its failure is a refusal.
    quantile_proof = build_quantile_proof(degrees_of_freedom)
    with localcontext() as context:
        context.prec = DECIMAL_WORK_PRECISION
        t975 = student_t_quantile("0.975", degrees_of_freedom)
        t995 = student_t_quantile("0.995", degrees_of_freedom)
    sample_sd_lexeme = statistics["sample_sd_presentation_s"]["value"]
    prediction_95 = two_draw_prediction_lexeme(t975, sample_sd_lexeme)
    prediction_99 = two_draw_prediction_lexeme(t995, sample_sd_lexeme)

    quantized_range = Decimal(statistics["range_s"]).quantize(
        BRACKET_SCREEN_QUANTUM_S, rounding=ROUND_HALF_EVEN
    )
    screen = envelope_screen(quantized_range, D125_SCREEN_FLOOR_S)
    floor_bound = screen != quantized_range
    # The NAME is the pre-registered rule, not the arm of the `max` that won.
    screen_rule = SCREEN_RULE_FLOORED_RANGE_ENVELOPE
    predecessor_operatives = predecessor["decimal_derivation"]["ratified_operatives"]
    predecessor_ceiling = Decimal(predecessor_operatives["maximum_budgetable_drift_s"])
    ceiling = envelope_ceiling(predecessor_ceiling, Decimal(prediction_99))
    # D-125 / D-126 cl.3: the screen must sit STRICTLY below the ceiling, and
    # the refusal is never cured by lowering the screen (the floor binds it).
    within = None
    if revision_six:
        within = within_window_prediction(members, {row.attempt_id: row.bracket_session_id
            for row in observations if row.attempt_id in rev6_replay["member_ids"]})
        ceiling = max(ceiling, screen, Decimal(within["prediction_99_within_window_two_draw_s"]))
    if revision_five:
        ceiling = max(ceiling, screen)
    if not (revision_five or revision_six) and not screen < ceiling:
        raise PrepareRefusal(
            "successor_screen_exceeds_budget_ceiling: screen "
            f"{screen} is not strictly below the budget ceiling {ceiling}; "
            "not issued, Ed rules in writing"
        )
    level_screen = Decimal(statistics["maximum_s"]).quantize(
        PREFLIGHT_LEVEL_SCREEN_QUANTUM_S, rounding=ROUND_HALF_EVEN
    )
    operatives = {
        "bracket_screen_s": str(screen),
        "preflight_level_screen_s": str(level_screen),
        "max_budgetable_excess_s": str(ceiling - screen),
        "maximum_budgetable_drift_s": str(ceiling),
    }

    identity_epoch = target_epoch
    predecessor_epoch = dict(predecessor["identity_epoch"])
    if predecessor_epoch == identity_epoch:
        raise PrepareRefusal(
            "registration: the target epoch equals the predecessor's; a successor "
            "generation would be a re-derivation, not an epoch bootstrap"
        )
    predecessor_catalog_id = next(
        (
            key
            for key, epoch in predecessor["prior_observation_set"]["epoch_catalog"].items()
            if dict(epoch) == predecessor_epoch
        ),
        None,
    )
    if predecessor_catalog_id is None:
        raise PrepareRefusal("predecessor: its epoch is not in its own catalog")
    target_catalog_id = args.epoch_catalog_id
    epoch_catalog = {
        predecessor_catalog_id: predecessor_epoch,
        target_catalog_id: identity_epoch,
    }
    if len(epoch_catalog) != 2:
        raise PrepareRefusal("epoch catalog: the target id collides with the predecessor's")

    # The pre-registration says a pending or unresolved attempt in the prefix
    # REFUSES issuance.  Dropping it instead would present a prior set that
    # silently disagrees with the ledger it claims to be the complete history
    # of, and hand the transaction an opaque validator refusal later.
    unresolved = [
        observation.attempt_id
        for observation in snapshot.observations
        if observation.content_id is None
        or observation.classification_disposition not in PRIOR_SET_DISPOSITIONS
    ]
    if unresolved:
        raise PrepareRefusal(
            "prior set holds pending or unresolved attempts: "
            + ", ".join(sorted(unresolved))
            + "; not issued (pre-registration, Prospective use)"
        )
    # The catalog has exactly two entries, so `epoch_id` is a two-way choice --
    # and a two-way choice made with `else` silently LABELS anything it does not
    # recognise.  A row captured under a third identity epoch (a further OS
    # update mid-campaign, or a corrupted row) would enter the prior set wearing
    # the predecessor's catalog id, and every downstream check would agree with
    # the lie.  Refuse instead, before the labelling happens.
    foreign_epoch = [
        observation.attempt_id
        for observation in snapshot.observations
        if observation.content_id is not None
        and dict(observation.identity_epoch) not in (identity_epoch, predecessor_epoch)
    ]
    if foreign_epoch:
        raise PrepareRefusal(
            "prior set: attempt "
            + ", ".join(sorted(foreign_epoch))
            + " carries an identity epoch that is neither the target's nor the "
            "predecessor's; not issued"
        )
    prior_observations = [
        {
            "content_id": observation.content_id,
            "epoch_id": (
                target_catalog_id
                if dict(observation.identity_epoch) == identity_epoch
                else predecessor_catalog_id
            ),
            "disposition": observation.classification_disposition,
            "attempt_id": observation.attempt_id,
            "session_id": observation.bracket_session_id,
        }
        for observation in snapshot.observations
        if observation.content_id is not None
    ]
    # The pinned registry again, for the prior-set inventory only; A-7 was
    # decided from the authenticated epoch above.
    dispositions = _registered_dispositions() if revision_five or revision_six else {}
    if revision_five or revision_six:
        absent_disposed = set(dispositions) - {
            row["content_id"] for row in prior_observations
        }
        if absent_disposed:
            raise PrepareRefusal(
                "registered dispositions absent from the successor prior set: "
                + ", ".join(sorted(absent_disposed))
            )
    disposed_prior_ids = sorted({
        dispositions[row["content_id"]] for row in prior_observations
        if row["content_id"] in dispositions
    }) if revision_five or revision_six else []
    if revision_six and (set(disposed_prior_ids) != set(declaration["disposing_decision_ids_required"])
            or declaration["disposition_registry_sha256"] != DISPOSITION_REGISTRY_SHA256):
        raise PrepareRefusal("Revision 6 requires both disposing decisions and the pinned registry")
    # The production validator recomputes this inventory over the WHOLE prior
    # set, one entry per admissible disposition INCLUDING the zeros, and
    # compares for equality; a count over the registration alone, or with the
    # empty dispositions omitted, refuses.
    inventory = {
        disposition: sum(
            row["disposition"] == disposition for row in prior_observations
        )
        for disposition in sorted(PRIOR_SET_DISPOSITIONS)
    }
    cutoff = {
        "sequence": snapshot.head_sequence,
        "head_digest": snapshot.head_digest,
        "ledger_schema": snapshot.ledger_schema,
        "role": "issued_acceptance_baseline",
    }
    # The validator demands `member_ids == sorted(member_ids)`.
    member_table = [
        {
            "member_id": member["member_id"],
            "source_directory": member["source_directory"],
            "b_fiducial_s": member["b_fiducial_s"],
            "manifest_sha256": member["manifest_sha256"],
            "instrument_evidence_sha256": member["instrument_evidence_sha256"],
        }
        for member in sorted(members, key=lambda item: item["member_id"])
    ]
    generation_row = {
        "corpus_n": n,
        "corpus_doubling_trigger": f"corpus_doubles_from_{n}_to_{2 * n}",
        "prediction_95_two_draw_s": prediction_95,
        "prediction_99_two_draw_s": prediction_99,
        "operatives": operatives,
        "epoch_catalog_ids": sorted(epoch_catalog),
        "prior_prefix_mode": "import_plus_live",
        "prior_observation_count": len(prior_observations),
        "cutoff_sequence": snapshot.head_sequence,
        "screen_rule": screen_rule,
        "predecessor_ceiling_s": str(predecessor_ceiling),
        "predecessor_acceptance_id": predecessor["acceptance_id"],
        "registration_session_ids": list(all_revision_six_ids if revision_six else session_ids),
        "d125_ruling": args.d125_ruling,
        **({"registration_revision": 5} if revision_five else {}),
        **({"registration_revision": 6, "prediction_99_within_window_two_draw_s": within["prediction_99_within_window_two_draw_s"]} if revision_six else {}),
    }
    decimal_derivation = {
        "numeric_semantics": "decimal_source_lexemes",
        "source_statistics": {
            **statistics,
            "prediction_95_two_draw_s": prediction_95,
            "prediction_99_two_draw_s": prediction_99,
            **({"prediction_99_within_window_two_draw_s": within["prediction_99_within_window_two_draw_s"]} if revision_six else {}),
        },
        "rounding": {
            "mode": "ROUND_HALF_EVEN",
            "operative_bracket_screen": {
                "source": "decimal_derivation.source_statistics.range_s",
                # Plain decimal notation, not Decimal's scientific `str`:
                # the validator compares these against literal strings, and
                # `str(Decimal("0.000000000000001"))` is "1E-15".
                "quantum_s": _plain(BRACKET_SCREEN_QUANTUM_S),
                "value_s": operatives["bracket_screen_s"],
                "numeric_role": "operative_comparator",
                "floor_s": _plain(D125_SCREEN_FLOOR_S),
                "floor_bound": floor_bound,
            },
            "preflight_level_screen": {
                "source": "decimal_derivation.source_statistics.maximum_s",
                "quantum_s": _plain(PREFLIGHT_LEVEL_SCREEN_QUANTUM_S),
                "value_s": operatives["preflight_level_screen_s"],
                "numeric_role": "operative_comparator",
            },
        },
        "two_draw_prediction_derivation": {
            "rule": TWO_DRAW_PREDICTION_RULE,
            "degrees_of_freedom": degrees_of_freedom,
            "t_975_quantile": str(+t975.quantize(Decimal(1).scaleb(-20), rounding=ROUND_HALF_EVEN)),
            "t_995_quantile": str(+t995.quantize(Decimal(1).scaleb(-20), rounding=ROUND_HALF_EVEN)),
            "quantile_method": QUANTILE_METHOD,
        },
        "quantile_proof": quantile_proof,
        **({"within_window_prediction_derivation": within} if revision_six else {}),
        "ratified_operatives": {
            **operatives,
            "allowance_rule": "max(observed_drift_s,bracket_screen_s)",
            "operative_bound_rule": (
                "max(pre_b_fiducial_s,post_b_fiducial_s)+calibration_drift_allowance_s"
            ),
            "embedding_count": 1,
        },
    }
    derivation_notes = {
        **({"member_custody": (
            "Stored member paths are relative to the directory holding one directory "
            "per session. Verify with issue_calibration_acceptance_generation.py "
            "verify-members --artifact <file> --corpus-root <dir>."
        ) if not revision_six else (
            "Stored member paths are relative to the directory holding one directory "
            "per Revision 6 night plan, named by the plan_id of the session's harvest "
            "record (revision6_records). Verify with "
            "issue_calibration_acceptance_generation.py "
            "verify-members --artifact <file> --corpus-root <dir>."
        )} if args.corpus_root is not None else {}),
        **({"battery_confounded_sessions": [
            {"session_id": verdict.session_id, "status": verdict.status,
             "verdict_file_sha256": verdict.file_sha256,
             "verdict_commit": verdict.commit,
             "slots": [{key: list(slot[key]) if key == "reasons" else slot[key] for key in (
                 "slot", "attempt_id", "reasons", "pre_raw_sha256", "post_raw_sha256"
             )} for slot in map(dataclasses.asdict, verdict.slots) if slot["verdict"] != "pass"]}
            for verdict in epoch.verdicts if verdict.session_id in computed_confounded
        ], "battery_verdict_records": [
            {"session_id": verdict.session_id, "status": verdict.status,
             "verdict_file_sha256": verdict.file_sha256, "verdict_commit": verdict.commit}
            for verdict in epoch.verdicts
        ]} if revision_five or revision_six else {}),
        **({"revision6_campaign_r9": campaign_r9, "revision6_count_replay": {key: value for key, value in rev6_replay.items() if key not in {"member_ids", "excluded"}},
            "revision6_records": {sid: {key: value for key, value in record.items() if key not in {"r9", "start"}}
                                  for sid, record in rev6_records.items()},
            "sampling_dependence": revision_six_dependence(members, observations, rev6_records, screen, within,
                {"predecessor_C": predecessor_ceiling, "Q99": Decimal(prediction_99),
                 "Q99_within": Decimal(within["prediction_99_within_window_two_draw_s"]), "S": screen})}
           if revision_six else {}),
        "generation": (
            "D-079 epoch bootstrap: the first generation derived from live "
            "derivation-only captures under a new identity epoch."
        ),
        "predecessor": {
            "acceptance_id": predecessor["acceptance_id"],
            "relative_path": str(Path(args.predecessor_acceptance)),
            # Restated so the note identifies the predecessor by its BYTES, not
            # by a path that means nothing on another checkout.
            "file_sha256": hashlib.sha256(
                Path(args.predecessor_acceptance).read_bytes()
            ).hexdigest(),
            "derivation_sha256": predecessor.get("derivation_sha256"),
            "maximum_budgetable_drift_s": str(predecessor_ceiling),
            "relationship": (
                "envelope predecessor under D-125 cl.2: the successor ceiling is "
                "max(predecessor ceiling, own Q99) and can never fall"
            ),
        },
        "excluded_members": excluded,
        "prior_screen_comparison": comparisons,
        **({"native_frame_cadence_s": _derivation_frame_cadence(members, observations)} if revision_five else {}),
        **({"limitation_label": "excursion_limited"} if (revision_five or revision_six) and excursion_count >= 2 else {}),
        "rule_outcomes": {
            "d125_ruling": args.d125_ruling,
            "ed_ruling": args.ed_ruling,
            "minimum_corpus_size": minimum,
            "retained_n": n,
            "quantized_range_s": str(quantized_range),
            "screen_floor_bound": floor_bound,
            "screen_rule": screen_rule,
            **({
                "headroom_status": "zero_headroom" if ceiling == screen else "positive_headroom",
                "excursion_member_count": excursion_count,
                "excursion_label": "excursion_limited" if excursion_count >= 2 else None,
            } if revision_five or revision_six else {}),
            "screen_challenge_member_count": len(challenged),
            "screen_challenge_threshold_s": str(level_screen_threshold),
            "new_maximum_exceeds_prior_maximum_plus_range": (
                Decimal(statistics["maximum_s"]) > R6_MAXIMUM_PLUS_RANGE_S
            ),
            "prior_maximum_plus_range_s": str(R6_MAXIMUM_PLUS_RANGE_S),
        },
        "preregistration": {
            "relative_path": str(preregistration),
            "file_sha256": preregistration_sha256,
        },
    }
    acceptance_id = args.acceptance_id or (f"d079_calibration_acceptance_v2_n{n}_25g83_r2" if revision_six else default_acceptance_id(n, identity_epoch))
    if revision_six and (not re.fullmatch(declaration["successor_acceptance_id_pattern"].replace("<N>", str(n)), acceptance_id)
                         or acceptance_id in declaration["retired_acceptance_ids"]):
        raise PrepareRefusal("Revision 6 successor identifier violates approved pattern or reuses retired r1")
    payload: dict[str, Any] = {
        "schema_version": ACCEPTANCE_BOUND_SCHEMA,
        "acceptance_id": acceptance_id,
        # The production validator demands exactly this pair; the D-079,
        # D-125 and D-126 provenance travels in `derivation_notes` and in the
        # row's `d125_ruling`, where it is machine-checked rather than decorative.
        "decision_ids": ["D-102", "D-109"],
        # NOT an issued artifact: the exact-byte production loader authenticates
        # `artifact_role` and a registry pin, so these bytes can never be loaded
        # as authority.  The flag says so in words as well.
        "candidate_not_issued": True,
        "artifact_role": "candidate",
        "issuance": {
            "status": "candidate_not_issued",
            "claim_eligible": False,
            "reason": (
                "prepared by scripts/issue_calibration_acceptance_generation.py "
                "prepare-candidate; issuance is the D-138 transaction's, after the "
                "cold science gate"
            ),
            # A reader must be able to act on the label without knowing which
            # boolean means what.  `licence` is a CANDIDATE-LABEL field: the
            # D-138 transaction rewrites the whole `issuance` block when it
            # issues, so this sentence cannot survive into an issued artifact
            # and quietly contradict it.
            "licence": CANDIDATE_LICENCE,
        },
        "ledger_cutoff": cutoff,
        "identity_epoch": identity_epoch,
        "prospective_rederivation": {
            "calendar_expiry": None,
            "trigger_observation_rule": "judge_under_prior_artifact_never_self_fit",
            # DERIVED from this generation's own row, never copied: the
            # corpus-doubling trigger is corpus-indexed, and a copied one names
            # the predecessor's corpus while the row names this one -- which the
            # production validator refuses on set equality, and which is a
            # self-contradictory scientific record besides.
            "triggers": sorted(
                rederivation_triggers(generation_row["corpus_doubling_trigger"])
            ),
            "protocol_sha256": protocol_sha256(PROTOCOL_ID),
            "estimator_code_sha256": {
                path: hashlib.sha256((REPO_ROOT / path).read_bytes()).hexdigest()
                for path in ESTIMATOR_CODE_PATHS
            },
        },
        "derivation_corpus": {
            "selection": (
                "every observation of the registration's derivation-kind "
                "sessions whose ledger disposition is valid and whose stored "
                "anchor-v3 record, read from primary evidence bytes "
                "authenticated against its ledger row, reports a RESOLVED "
                "clock anchor; the member value is that bundle's own "
                "b_fiducial_s lexeme, cross-checked against the row's exact "
                "bound lexeme, and no value is re-derived here"
            ),
            "n": n,
            "members": member_table,
        },
        "prior_observation_set": {
            "cutoff": {key: cutoff[key] for key in ("sequence", "head_digest", "ledger_schema")},
            "content_identity_method": (
                "sha256(canonical_json({instrument_evidence.json,manifest.json} "
                "byte sha256s))"
            ),
            "epoch_catalog": epoch_catalog,
            "observations": prior_observations,
            **({"disposing_decision_ids": disposed_prior_ids} if revision_five or revision_six else {}),
        },
        "decimal_derivation": decimal_derivation,
        "backfill_candidate": {
            "status": "candidate_not_issued",
            "candidate_inventory": inventory,
            "production_issuance_blocked": True,
            "required_verification": (
                "pending: cold science gate over exclusions, per-night "
                "diagnostics, the screen-challenge outcome and the D-125 default"
            ),
        },
        "derivation_notes": derivation_notes,
        "registered_generation_row": generation_row,
    }
    # Order matters: the input seal is part of the artifact, so it must be
    # present before the whole-artifact digest closes over it.
    payload["derivation_input_sha256"] = derivation_input_sha256(payload)
    payload["derivation_sha256"] = derivation_sha256(payload)
    return payload


def derivation_sha256(payload: Mapping[str, Any]) -> str:
    """The PRODUCTION recipe: canonical sha256 of the artifact minus this key.

    `calibration_bracketing._valid_acceptance_bound` builds the same `core`
    mapping and compares it through `_canonical_sha256`, so a curated digest of
    a chosen subset could never authenticate however sensible the subset.  The curated seal that IS
    useful -- stable under prose and label edits, moving on every derivation
    input -- is `derivation_input_sha256` below, emitted alongside it.
    """

    core = {key: item for key, item in payload.items() if key != "derivation_sha256"}
    return _canonical_sha256(core)


def derivation_input_sha256(payload: Mapping[str, Any]) -> str:
    """Digest every INPUT the derivation depends on, and nothing else.

    Prose, file paths and the candidate label stay out, so two preparations of
    the same corpus under the same rules digest equal.  Everything the
    derivation actually consumed stays IN -- the member lexemes, the statistics,
    the rounding rules, the quantile proof, the identity epoch, the ledger
    cutoff, the predecessor's identity and ceiling, and the D-125 reference --
    because the point of the digest is that a replay from different inputs
    cannot present itself as the same derivation.
    """

    derivation = payload["decimal_derivation"]
    row = payload["registered_generation_row"]
    sealed = {
        "acceptance_id": payload["acceptance_id"],
        "identity_epoch": payload["identity_epoch"],
        "ledger_cutoff": {
            "sequence": payload["ledger_cutoff"]["sequence"],
            "head_digest": payload["ledger_cutoff"]["head_digest"],
            "ledger_schema": payload["ledger_cutoff"]["ledger_schema"],
        },
        "corpus_member_values": [
            [member["member_id"], member["b_fiducial_s"]]
            for member in payload["derivation_corpus"]["members"]
        ],
        "source_statistics": derivation["source_statistics"],
        "rounding": derivation["rounding"],
        "two_draw_prediction_derivation": derivation["two_draw_prediction_derivation"],
        "quantile_proof": derivation["quantile_proof"],
        "ratified_operatives": derivation["ratified_operatives"],
        "screen_rule": row["screen_rule"],
        "predecessor_acceptance_id": row["predecessor_acceptance_id"],
        "predecessor_ceiling_s": row["predecessor_ceiling_s"],
        "d125_ruling": row["d125_ruling"],
    }
    if row.get("registration_revision") == 6:
        notes = payload["derivation_notes"]
        sealed["revision6"] = {
            "registration_session_ids": row["registration_session_ids"],
            "preregistration_sha256": notes["preregistration"]["file_sha256"],
            "within_window_prediction_derivation": derivation["within_window_prediction_derivation"],
            "records": {sid: {key: entry[key] for key in (
                "harvest_sha256", "r9_sha256", "start_condition_sha256")}
                for sid, entry in notes["revision6_records"].items()},
            "count_replay": notes["revision6_count_replay"],
        }
    return hashlib.sha256(
        json.dumps(sealed, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


def _verify_corpus_member(
    member: Mapping[str, Any], prior_rows: list[Any], corpus_root: Path,
    night_plan_ids: Mapping[str, Any] | None = None,
) -> bool:
    """Authenticate primary bytes and their session-bound prior-set identity.

    ``night_plan_ids`` (Revision 6 artifacts only) maps each session to the
    night plan id its harvest record carried; the custody directory is named
    by that id instead of the session id.
    """

    if (not isinstance(member, Mapping) or restricted_metadata(member)
            or restricted_metadata(prior_rows)):
        return False
    member_id = member.get("member_id")
    stored = member.get("source_directory")
    if not usable_identifier(member_id) or not isinstance(stored, str):
        return False
    try:
        parts = _canonical_relative_parts(stored, f"member {member_id}")
        expected = {
            "manifest.json": member.get("manifest_sha256"),
            "instrument_evidence.json": member.get("instrument_evidence_sha256"),
        }
        content_id = content_id_from_artifact_hashes(expected)
        matches = [row for row in prior_rows if isinstance(row, Mapping)
                   and row.get("content_id") == content_id
                   and row.get("attempt_id") == member_id
                   and row.get("disposition") == "valid"]
        if content_id is None or len(matches) != 1:
            return False
        session_id = matches[0].get("session_id")
        if not isinstance(session_id, str):
            return False
        first = session_id if night_plan_ids is None else night_plan_ids.get(session_id)
        if (not isinstance(first, str) or not first or len(parts) != 4
                or parts[0] != first
                or parts[1:3] != ("runs", "instrument_validation")
                or parts[3] != member_id):
            return False
        root = Path(corpus_root).resolve(strict=True)
        canonical = _corpus_relative_custody(
            str(root.joinpath(*parts)), member_id, session_id, root,
            **({} if night_plan_ids is None else {"night_plan_id": first}),
        )
        if canonical != stored:
            return False
        evidence_raw = b""
        for name, digest in expected.items():
            raw = _read_nofollow_bytes(root, f"{stored}/{name}")
            if hashlib.sha256(raw).hexdigest() != digest:
                return False
            if name == "instrument_evidence.json":
                evidence_raw = raw
        evidence = json.loads(evidence_raw, parse_float=str, parse_int=str)
        if not isinstance(evidence, Mapping) or evidence.get("b_fiducial_s") != member.get(
            "b_fiducial_s"
        ):
            return False
        return True
    except (OSError, ValueError, PrepareRefusal):
        return False


def _complete_epoch(epoch: Any) -> bool:
    if not isinstance(epoch, Mapping) or set(epoch) != set(IDENTITY_EPOCH_FIELDS):
        return False
    interval = epoch["sampling_interval_ms"]
    return (type(interval) is int and interval > 0
            and all(isinstance(value, str) and value.strip()
                    for key, value in epoch.items() if key != "sampling_interval_ms"))


def _check_corpus_identities(
    artifact: Mapping[str, Any], members: list[Any], prior_rows: list[Any],
) -> None:
    """Check all visible member identities before opening the first primary file."""
    if (not isinstance(artifact, Mapping)
            or not isinstance(members, Sequence)
            or isinstance(members, (str, bytes, bytearray, memoryview))
            or not members
            or not isinstance(prior_rows, Sequence)
            or isinstance(prior_rows, (str, bytes, bytearray, memoryview))):
        raise ValueError("malformed corpus tables")
    epoch = artifact["identity_epoch"]
    catalog = artifact["prior_observation_set"]["epoch_catalog"]
    if (not isinstance(catalog, Mapping) or not _complete_epoch(epoch)
            or restricted_build(epoch, epoch)
            or restricted_metadata(artifact)
            or restricted_metadata(members)
            or restricted_metadata(prior_rows)):
        raise ValueError("unsupported corpus identity")

    def check_binding(record: Any) -> None:
        if not isinstance(record, Mapping):
            raise ValueError("invalid corpus record")
        other = record.get("identity_epoch", epoch)
        t1 = record.get("t1_bindings", epoch)
        if (not _complete_epoch(other) or other != epoch or not isinstance(t1, Mapping)
                or t1.get("os_build") != epoch["os_build"]):
            raise ValueError("inconsistent corpus identity")

    check_binding(artifact)
    check_binding(artifact.get("registered_generation_row", {}))
    for member in members:
        check_binding(member)
        member_id = member.get("member_id")
        if not usable_identifier(member_id):
            raise ValueError("missing or malformed member identifier")
        matches = [row for row in prior_rows if isinstance(row, Mapping)
                   and isinstance(row.get("attempt_id"), str)
                   and row.get("attempt_id") == member_id]
        if len(matches) != 1 or matches[0].get("disposition") != "valid":
            raise ValueError("missing or ambiguous prior observation")
        check_binding(matches[0])
        epoch_id = matches[0].get("epoch_id")
        if not usable_identifier(epoch_id) or epoch_id not in catalog:
            raise ValueError("missing or malformed member epoch id")
        selected = catalog[epoch_id]
        if not _complete_epoch(selected) or selected != epoch:
            raise ValueError("inconsistent member epoch")


def verify_members(args: argparse.Namespace) -> int:
    """Read-only primary-file verification; this does not issue an artifact."""

    try:
        artifact = _revision_six_json(Path(args.artifact).read_bytes(), "member artifact")
        members, _ = checked_member_tables(artifact)
        prior_rows = artifact["prior_observation_set"]["observations"]
        _check_corpus_identities(artifact, members, prior_rows)
        night_plan_ids = None
        row = artifact.get("registered_generation_row")
        if isinstance(row, Mapping) and row.get("registration_revision") == 6:
            records = artifact["derivation_notes"]["revision6_records"]
            if not isinstance(records, Mapping):
                raise ValueError("malformed Revision 6 records")
            night_plan_ids = {sid: record.get("plan_id") for sid, record in records.items()
                              if isinstance(record, Mapping)}
    except (OSError, ValueError, KeyError, TypeError, PrepareRefusal, RecursionError) as error:
        print(f"REFUSED: artifact unreadable or malformed ({type(error).__name__})")
        return 3
    member_ids = [member.get("member_id") if isinstance(member, Mapping) else None
                  for member in members]
    sources = [member.get("source_directory") if isinstance(member, Mapping) else None
               for member in members]
    all_pass = True
    for member in members:
        member_id = member.get("member_id") if isinstance(member, Mapping) else None
        source = member.get("source_directory") if isinstance(member, Mapping) else None
        unique = member_ids.count(member_id) == 1 and sources.count(source) == 1
        passed = unique and isinstance(member, Mapping) and _verify_corpus_member(
            member, prior_rows, args.corpus_root, night_plan_ids,
        )
        print(f"member {json.dumps(member_id)}: {'PASS' if passed else 'FAIL'}")
        all_pass &= passed
    return 0 if all_pass else 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    watch = commands.add_parser(
        "check",
        help=(
            "read-only desk epoch watch, plus a blind registration dry run when "
            "--session-ids names one"
        ),
    )
    watch.add_argument(
        "--ledger", type=Path, default=DEFAULT_LEDGER_PATH,
        help="the append-only calibration observation ledger to read",
    )
    watch.add_argument(
        "--head-pin", type=Path, default=DEFAULT_HEAD_PIN_PATH,
        help=(
            "the committed file naming the ledger row count and last digest "
            "consumers trust; it must match both Git and the physical ledger"
        ),
    )
    watch.add_argument(
        "--acceptance", type=Path, default=DEFAULT_ACCEPTANCE_BOUND_PATH,
        help="the ACTIVE issued acceptance artifact whose epoch is compared",
    )
    watch.add_argument(
        "--repo-root", type=Path, default=REPO_ROOT,
        help="checkout authenticating the committed ledger head pin and harvest verdicts",
    )
    watch.add_argument(
        "--preregistration", type=Path, default=None,
        help=(
            "compare the machine's observed powermetrics sha256 against the one "
            "this pre-registration is registered under; omitted, the watch "
            "output is unchanged"
        ),
    )
    watch.add_argument(
        "--preregistration-sha256", default=None,
        help="arm-notice digest of the pre-registration; required with --preregistration for Revision 5",
    )
    watch.add_argument(
        "--session-ids", action="append", default=[],
        help=(
            "a derivation-kind ledger session to dry-run (repeatable); reports "
            "kinds, states and counts only, never a measured value"
        ),
    )
    watch.add_argument("--harvest-record", type=Path, action="append", default=[],
                       help="automated harvest record for each Revision 6 session (repeatable)")
    watch.add_argument(
        "--battery-confounded-session-id", action="append", default=[],
        help="excluded battery-confounded derivation session (repeatable; issuer verifies the exact set)",
    )
    verdict = commands.add_parser(
        "battery-verdict",
        help=(
            "write one terminal Revision 5 window's battery-float harvest verdict "
            "under configs/calibration/battery_float_verdicts/ for the operator to "
            "commit with the ledger head pin"
        ),
    )
    verdict.add_argument("--ledger", type=Path, required=True,
                         help="the append-only calibration observation ledger")
    verdict.add_argument("--head-pin", type=Path, required=True,
                         help="the committed ledger head pin")
    verdict.add_argument("--repo-root", type=Path, required=True,
                         help="the measurement checkout the verdict file is written under")
    verdict.add_argument("--session-id", required=True,
                         help="the terminal derivation session to record")
    verdict.add_argument("--preregistration", type=Path, required=True,
                         help="the pre-registration the window was armed under")
    verdict.add_argument("--preregistration-sha256", required=True,
                         help="the registration digest the arm notice pinned")
    prepare = commands.add_parser(
        "prepare-candidate",
        help="derive a NOT-ISSUED successor acceptance candidate from the ledger",
    )
    prepare.add_argument(
        "--ledger", type=Path, default=DEFAULT_LEDGER_PATH,
        help="the append-only calibration observation ledger to derive from",
    )
    prepare.add_argument(
        "--head-pin", type=Path, default=DEFAULT_HEAD_PIN_PATH,
        help=(
            "the committed head pin; the whole history through it becomes the "
            "candidate's prior set, and its head becomes the ledger cutoff"
        ),
    )
    prepare.add_argument(
        "--repo-root", type=Path, default=REPO_ROOT,
        help=(
            "the run checkout holding the ledger, head pin, and battery verdicts; "
            "member paths are relative to it unless --corpus-root names a custody parent"
        ),
    )
    prepare.add_argument(
        "--corpus-root", type=Path, default=None,
        help="custody parent of session directories; only member paths use it",
    )
    prepare.add_argument(
        "--preregistration", type=Path, required=True,
        help="the pre-registration this corpus was captured under",
    )
    prepare.add_argument(
        "--predecessor-acceptance", type=Path, default=DEFAULT_ACCEPTANCE_BOUND_PATH,
        help="the predecessor issued acceptance whose ceiling the successor inherits",
    )
    prepare.add_argument(
        "--registration-session-id", action="append", default=[],
        help="a derivation-kind ledger session of this registration (repeatable)",
    )
    prepare.add_argument("--cap-rule-text", type=Path, help="sealed cap-rule text file, verified by digest")
    prepare.add_argument("--roster", type=Path, help="sealed roster file, verified by digest")
    prepare.add_argument("--r9-record", type=Path, help="campaign R9 output; default: r9_campaign.json beside --out")
    prepare.add_argument("--harvest-record", type=Path, action="append", default=[],
                         help="automated harvest record for each Revision 6 session (repeatable)")
    prepare.add_argument(
        "--battery-confounded-session-id", action="append", default=[],
        help="excluded battery-confounded derivation session (repeatable; issuer verifies the exact set)",
    )
    # Deliberately NOT `required=True`: an absent D-125 reference must produce
    # the ruled REFUSAL with its reason, not an argparse usage error.
    prepare.add_argument(
        "--d125-ruling", default=None,
        help=(
            "reference to the ruling that fixes the D-125 envelope rule for "
            "this generation; without it the derivation would settle D-125 by "
            "accident, so the command refuses"
        ),
    )
    prepare.add_argument(
        "--ed-ruling", default=None,
        help=(
            "reference to Ed's written ruling that a 17-member corpus is "
            f"acceptable; required with --minimum-corpus-size "
            f"{RULED_ALTERNATIVE_CORPUS_SIZE}, and licenses no other value"
        ),
    )
    prepare.add_argument(
        "--minimum-corpus-size", type=int, default=None,
        help=(
            "registered floor: 12 for exact 25G83/v3 Revision 5, "
            "19 historically, or historical 17 with --ed-ruling"
        ),
    )
    prepare.add_argument(
        "--preregistration-sha256", required=True,
        help=(
            "the sha256 of the pre-registration text the campaign was ARMED "
            "under; the run refuses if the file has changed since"
        ),
    )
    prepare.add_argument(
        "--nights-ruling", default=None,
        help=(
            "reference to a written ruling departing from the pre-registered "
            f"{PREREGISTERED_NIGHT_COUNT} capture nights"
        ),
    )
    prepare.add_argument(
        "--slot-count-ruling", default=None,
        help=(
            "reference to a written ruling departing from the pre-registered "
            f"{PREREGISTERED_SLOTS_PER_NIGHT} declared slots per night"
        ),
    )
    prepare.add_argument(
        "--epoch-catalog-id", default="d079_epoch_25g83",
        help=(
            "the name the candidate's epoch catalog gives the NEW identity "
            "epoch; it must not collide with the predecessor's entry"
        ),
    )
    prepare.add_argument(
        "--acceptance-id", default=None,
        help=(
            "override the artifact's id; the default names the corpus size and "
            "the realized OS build"
        ),
    )
    # No default: writing into configs/calibration is the D-138 transaction's
    # act, never this tool's, so the caller always names the destination.
    prepare.add_argument(
        "--out", type=Path, required=True,
        help=(
            "where to write the single candidate file; REQUIRED and without a "
            "default, so this tool cannot write into configs/calibration by "
            "omission"
        ),
    )
    verify = commands.add_parser(
        "verify-members", help="read-only authentication of a candidate's corpus members",
    )
    verify.add_argument("--artifact", type=Path, required=True,
                        help="candidate or acceptance JSON file to check")
    verify.add_argument("--corpus-root", type=Path, required=True,
                        help="directory holding one custody directory per session")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "prepare-candidate":
        return prepare_candidate(args)
    if args.command == "verify-members":
        return verify_members(args)
    if args.command == "battery-verdict":
        return battery_verdict(args)
    return check(args)


if __name__ == "__main__":
    raise SystemExit(main())
