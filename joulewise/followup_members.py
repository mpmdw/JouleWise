"""Visible identities for complete legacy member tables, before any primary read.

An authenticated source and isolated historical roots are still required.
Callers accepting JSON must reject duplicate keys when decoding the artifact.
"""

from collections.abc import Mapping
from typing import Any

from joulewise import calibration_ledger as ledger
from joulewise.followup_calibration import restricted_metadata, usable_identifier


def _complete_epoch(epoch: Any) -> bool:
    if not isinstance(epoch, Mapping) or set(epoch) != set(ledger.IDENTITY_EPOCH_FIELDS):
        return False
    interval = epoch["sampling_interval_ms"]
    return (type(interval) is int and interval > 0
            and all(usable_identifier(v) for k, v in epoch.items() if k != "sampling_interval_ms"))


def _check_binding(row: Any, epoch: Mapping[str, Any]) -> None:
    # Imported members can omit both inline bindings. Explicit ones must agree.
    if not isinstance(row, Mapping):
        raise ValueError
    identity = row.get("identity_epoch", epoch)
    t1 = row.get("t1_bindings", epoch)
    if (not _complete_epoch(identity) or identity != epoch
            or row.get("os_build", epoch["os_build"]) != epoch["os_build"]
            or not isinstance(t1, Mapping) or t1.get("os_build") != epoch["os_build"]
            or any(k in t1 and (type(t1[k]) is not type(v) or t1[k] != v)
                   for k, v in epoch.items())):
        raise ValueError


def matching_t1(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    """Compare only explicit bindings attached to the same record."""
    return all(type(left[k]) is type(right[k]) and left[k] == right[k]
               for k in left if k in right)


def checked_member_tables(
    artifact: Mapping[str, Any],
) -> tuple[list[Mapping[str, Any]], dict[str, Mapping[str, Any]]]:
    """Validate the whole metadata view, returning members and priors by content ID."""
    try:
        if not isinstance(artifact, Mapping) or restricted_metadata(artifact):
            raise ValueError
        epoch = artifact["identity_epoch"]
        corpus, prior = artifact["derivation_corpus"], artifact["prior_observation_set"]
        if not isinstance(corpus, Mapping) or not isinstance(prior, Mapping):
            raise ValueError
        members = corpus["members"]
        catalog, rows = prior["epoch_catalog"], prior["observations"]
        if (not _complete_epoch(epoch) or not isinstance(catalog, Mapping)
                or not isinstance(members, list) or not members or not isinstance(rows, list)
                or any(not usable_identifier(k) or not _complete_epoch(v)
                       for k, v in catalog.items())
                or sum(v == epoch for v in catalog.values()) != 1):
            raise ValueError
        _check_binding(artifact, epoch)
        registration = artifact.get("registered_generation_row", {})
        _check_binding(registration, epoch)

        # Check even excluded rows, against their own (possibly predecessor) epoch.
        by_attempt, by_content = {}, {}
        for row in rows:
            if not isinstance(row, Mapping):
                raise ValueError
            attempt, content, key = row["attempt_id"], row["content_id"], row["epoch_id"]
            if (not usable_identifier(attempt) or not ledger._is_sha256(content)
                    or attempt in by_attempt or content in by_content):
                raise ValueError
            _check_binding(row, catalog[key])
            by_attempt[attempt] = by_content[content] = row

        seen = set()
        for member in members:
            _check_binding(member, epoch)
            name = member["member_id"]
            if not usable_identifier(name) or name in seen:
                raise ValueError
            seen.add(name)
            content = ledger.content_id_from_artifact_hashes({
                "manifest.json": member["manifest_sha256"],
                "instrument_evidence.json": member["instrument_evidence_sha256"],
            })
            row = by_attempt[name]
            member_t1 = member.get("t1_bindings", {})
            if (content is None or by_content[content] is not row
                    or row["disposition"] != "valid" or catalog[row["epoch_id"]] != epoch
                    or any(not matching_t1(member_t1, other.get("t1_bindings", {}))
                           for other in (row, registration, artifact))):
                raise ValueError
        return members, by_content
    except (KeyError, TypeError, AttributeError, ValueError, RecursionError):
        raise ValueError("invalid calibration corpus identity") from None
