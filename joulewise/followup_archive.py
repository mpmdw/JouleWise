"""Blind, in-memory verification of five independently pinned history references.

The caller authenticates the roster, provenance records and one-pass readers.
Even complete byte agreement confers no custody, pin or issuing authority.
"""

from __future__ import annotations

from collections.abc import Mapping, MappingView, Set
from contextlib import suppress
from dataclasses import dataclass
from hashlib import sha256
from inspect import getattr_static
from itertools import combinations
import json
from typing import Literal, NoReturn
from weakref import WeakValueDictionary

from joulewise import (
    calibration_ledger as ledger,
    followup_calibration as fcal,
    followup_lineage as lineage,
)


_SEED = 402
_VERSION = "joulewise.followup_archive.v1"
_OPEN = {"calibration_ledger_pending", "calibration_ledger_bracket_session_open"}
_FILES = frozenset(ledger.GOVERNED_ARTIFACTS)
_PRIMARY = frozenset(ledger.CONTENT_ID_ARTIFACTS)
_COORDINATES = ("at", "slot", "claim", "final")
_EXCLUDED_TARGET_KEYS = frozenset({"exact_bound_lexeme_s", "custody_locator"})


@dataclass(frozen=True)
class AbortRecord:
    at: int
    reason: Literal["window_exhausted", "other"]


@dataclass(frozen=True)
class SourceAccount:
    head: int
    committed: int
    pin_relation: Literal["exact", "physical_ahead"]
    attempts: int
    finals: int
    open: tuple[int, ...]
    pending: tuple[int, ...]
    unused: int
    unresolved: int
    aborts: tuple[AbortRecord, ...]
    target_seen: bool


@dataclass(frozen=True)
class RegisterEntry:
    source: int
    at: int | None
    slot: int | None
    flag: str


@dataclass(frozen=True)
class ArchiveByteAccount:
    authority: Literal["unresolved"]
    roster: tuple[str, ...]
    distinct_attempts: int
    distinct_contents: int
    members: int
    sources: tuple[SourceAccount, ...]
    register: tuple[RegisterEntry, ...]

    def __bool__(self) -> NoReturn:
        raise TypeError("archive_account_not_boolean")


class _Refusal(Exception):
    """Private control flow. Only fixed codes cross the public boundary."""


def _require(condition, code="archive_input"):
    if not condition:
        raise _Refusal(code)


def _digest(value):
    return type(value) is str and ledger._is_sha256(value)


def _fields(obj, *keys):
    _require(type(obj) is dict and obj.keys() == set(keys))


def _document(raw):
    # Exact canonical round-trip also rejects duplicate keys and nonfinite values.
    doc = json.loads(raw.decode("utf-8"))
    _require(type(doc) is dict and ledger.canonical_json_bytes(doc) + b"\n" == raw)
    return doc


def _limits(seed, sources, references, expected, proofs, routes, streams,
            metadata, records, members, body):
    _require(all(type(n) is int and n >= 0 for n in (metadata, records, members, body)))
    for group in (sources, references, expected):
        _require(type(group) is tuple and len(group) == 5)
    for table in (proofs, routes, streams):
        _require(type(table) is dict and all(map(_digest, table)))
    _require(all(map(_digest, expected)))
    for triple in (seed, *sources):
        _require(type(triple) is tuple and len(triple) == 3)
        _require(all(type(b) is bytes and b for b in triple))
        metadata -= sum(map(len, triple))
        raw = triple[0]
        records -= raw.count(b"\n") + int(not raw.endswith(b"\n"))
    for group in (references, proofs.values(), routes.values()):
        for raw in group:
            _require(type(raw) is bytes and raw)
            metadata -= len(raw)
    _require(metadata >= 0 and records >= 0, "archive_budget")


def _parts(path, *, relative=False):
    """Preserve an absolute root as an initial empty component. Never normalize."""
    _require(type(path) is str)
    _require("\\" not in path and "\x00" not in path, "archive_reference")
    parts = tuple(path.split("/"))
    absolute = path.startswith("/")
    _require(not (relative and absolute), "archive_reference")
    _require(all(p not in ("", ".", "..") for p in parts[int(absolute):]), "archive_reference")
    return parts


def _binding(binding, triple):
    _fields(binding, "ledger", "committed", "working", "head", "tip", "evidence")
    _require(type(binding["head"]) is int and binding["head"] > 0)
    _require(_digest(binding["tip"]) and _digest(binding["evidence"]))
    for name, raw in zip(("ledger", "committed", "working"), triple, strict=True):
        _require(_digest(binding[name]))
        _require(binding[name] == sha256(raw).hexdigest(), "archive_reference")


def _metadata(seed, sources, references, expected, proofs, routes):
    for raw, pin in zip(references, expected, strict=True):
        _require(sha256(raw).hexdigest() == pin, "archive_reference")
    for table in (proofs, routes):
        for key, raw in table.items():
            _require(sha256(raw).hexdigest() == key, "archive_reference")

    docs = [_document(raw) for raw in references]
    evidence = set()
    for i, (doc, triple) in enumerate(zip(docs, sources, strict=True), 1):
        _fields(doc, "schema", "branch", "seed", "export", "attempts")
        _require(doc["schema"] == _VERSION and type(doc["branch"]) is int)
        _require(doc["branch"] == i, "archive_reference")
        _binding(doc["seed"], seed)
        _binding(doc["export"], triple)
        _require(doc["seed"] == docs[0]["seed"], "archive_reference")
        evidence.update((doc["seed"]["evidence"], doc["export"]["evidence"]))
        _require(type(doc["attempts"]) is list)
    _require(len(evidence) == 6, "archive_reference")

    mappings = {}
    for key, raw in routes.items():
        route = _document(raw)
        _fields(route, "kind", "origin", "prefix", "evidence", "archive")
        kind, proof, archive = route["kind"], route["evidence"], route["archive"]
        _require(_digest(proof) and ((kind == "pack" and _digest(archive))
                                    or (kind == "loose" and archive is None)))
        evidence.add(proof)
        origin = _parts(route["origin"])
        prefix = () if route["prefix"] == "" else _parts(route["prefix"], relative=True)
        mappings[key] = (origin, prefix, ("end", kind, proof, archive))
    _require(proofs.keys() == evidence, "archive_reference")
    return docs, mappings


def _is_scalar(value) -> bool:
    return value is None or type(value) in (str, int, float, bool)


def _check_identity_vectors(row) -> None:
    """Reject non-scalar container values and missing/blank os_build in epoch/T1."""
    for field in ("identity_epoch", "t1_bindings"):
        mapping = row[field]
        _require(isinstance(mapping, Mapping), "archive_ledger")
        build = mapping.get("os_build")
        _require(type(build) is str and bool(build.strip()), "archive_ledger")
        for val in mapping.values():
            _require(_is_scalar(val), "archive_ledger")


def _strip_excluded(value):
    """Omit scalar locators and bound lexemes, never a slot of the same name."""
    if isinstance(value, Mapping):
        return {
            key: _strip_excluded(item)
            for key, item in value.items()
            if key not in _EXCLUDED_TARGET_KEYS or not _is_scalar(item)
        }
    if isinstance(value, (list, tuple)):
        return [_strip_excluded(item) for item in value]
    return value


def _pin_receipt_is_terminal(receipts, sessions, seq: int) -> bool:
    """A committed pin cannot land on an intent or a non-terminal session receipt."""
    if seq < 1 or seq > len(receipts):
        return False
    receipt = receipts[seq - 1]
    if receipt.get("event") == ledger.APPEND_INTENT_EVENT:
        return False
    if receipt.get("schema_version") == ledger.BRACKET_SESSION_SCHEMA:
        return any(
            s["state"] in ("finalized", "aborted") and s["terminal"] == seq
            for s in sessions
        )
    return True


def _sessions_are_serial(receipts, sessions) -> bool:
    """One live session. From an accepted opening through its terminal receipt,
    only that session's own receipts and append controls may appear."""
    terminal = {s["at"]: s["terminal"] for s in sessions if s["state"] != "rejected"}
    opening = end = None
    for receipt in receipts:
        if receipt.get("schema_version") == ledger.CONTROL_SCHEMA:
            continue
        sequence = receipt["sequence"]
        if opening is None:
            if sequence in terminal:
                opening, end = receipt, terminal[sequence]
            continue
        if (receipt.get("schema_version") != ledger.BRACKET_SESSION_SCHEMA
                or receipt.get("event") == ledger.BRACKET_SESSION_OPEN_EVENT
                or not ledger._session_identity_matches(receipt, opening)):
            return False
        if sequence == end:
            opening = None
    return True


def _register_sort_key(entry: RegisterEntry):
    return (
        entry.source,
        entry.at is not None,
        entry.at if entry.at is not None else -1,
        entry.slot is not None,
        entry.slot if entry.slot is not None else -1,
        entry.flag,
    )


class _Index(lineage._Identities):
    """Retain this source's actual rows as the lineage scanner interns identities.

    The scanner visits every reservation (including slot fields) and every
    finalization, even for open sessions. Cross-source identity tables persist.
    """

    def scan(self, triple, binding, seed=None):
        self.reservations, self.finals = {}, {}
        raw, committed, working = triple
        pin = lineage._pin(committed)
        _require(working == committed and pin is not None, "archive_ledger")
        # Strict replay only (default inventory=False).
        history = lineage._scan(raw, self)
        _require(history is not None and history.contains(pin), "archive_ledger")
        physical = ledger._scan_physical_ledger(raw)
        _require(len(physical.receipts) == history.head, "archive_ledger")
        # Whole physical history, including sessions that later closed.
        _require(_sessions_are_serial(physical.receipts, history.sessions), "archive_ledger")
        if seed is None:
            _require(not history.issues and history.head == pin[0] == _SEED, "archive_ledger")
            _require(_pin_receipt_is_terminal(physical.receipts, history.sessions, pin[0]),
                     "archive_ledger")
        else:
            seed_raw, seed_committed, seed_pin = seed
            _require(set(history.issues) <= _OPEN and history.head > _SEED, "archive_ledger")
            _require(raw.startswith(seed_raw) and history.contains(seed_pin), "archive_ledger")
            relation = history.relation(pin)
            if relation == "exact":
                # No exact pin while a session is open, even on a trailing control.
                _require(not history.state(history.head)["open"], "archive_ledger")
                _require(_pin_receipt_is_terminal(physical.receipts, history.sessions, pin[0]),
                         "archive_ledger")
            elif relation == "physical_ahead":
                _require(committed == seed_committed and pin[0] == _SEED, "archive_ledger")
            else:
                _require(False, "archive_ledger")
        _require((history.head, history.digests[-1]) == (binding["head"], binding["tip"]),
                 "archive_reference")
        return history, pin, physical.receipts

    def identity(self, row):
        identity = super().identity(row)
        if row.get("event") in lineage._FINALS:
            self.finals[row["sequence"]] = row
        else:
            self.reservations[identity[0]] = row
        return identity


def _links(occurrence, item, owed_names):
    _fields(occurrence, *_COORDINATES, "links")
    for name in _COORDINATES:
        value = occurrence[name]
        _require(value is None or (type(value) is int and value > 0))
        _require(value == item[name], "archive_reference")
    links = occurrence["links"]
    _require(type(links) is dict and all(map(_digest, links.values())))
    _require(links.keys() == owed_names, "archive_reference")
    return links


def _obligation(final, owed_names, links, mappings, requested, max_members):
    artifacts = final["artifact_sha256"]
    if not owed_names:
        return None
    locator = _parts(final["custody_locator"])
    primary = {}
    for name in ledger.GOVERNED_ARTIFACTS:
        if name not in owed_names:
            continue
        route = links[name]
        _require(route in mappings, "archive_reference")
        origin, prefix, _ = mappings[route]
        _require(locator[:len(origin)] == origin, "archive_reference")
        member = "/".join((*prefix, *locator[len(origin):], name))
        key = route, member
        obligation = locator, name, artifacts[name]
        _require(requested.setdefault(key, obligation) == obligation, "archive_reference")
        _require(len(requested) <= max_members, "archive_budget")
        if name in _PRIMARY:
            primary[name] = key
    if primary.keys() == _PRIMARY:
        return final["content_id"], primary
    return None


def _bind_reservation(index, receipts, item, seen):
    """Compare declarations by identity. Receipt positions can differ across forks."""
    reservation = index.reservations[item["attempt"]]
    _check_identity_vectors(reservation)
    aid = reservation["attempt_id"]
    role = None
    slot = item["slot"]
    if slot is not None:
        opening = receipts[item["at"] - 1]
        name = ledger.declared_slots_of_open_receipt(opening)[slot - 1]
        role = (index.session(opening), ledger.session_kind_of_open_receipt(opening),
                slot, name, reservation["expected_time_role"])
    signature = ledger.canonical_json_bytes({
        "origin": index.origin(reservation),
        "locator": reservation["custody_locator"],
        "epoch": reservation["identity_epoch"],
        "bindings": reservation["t1_bindings"],
        "import": reservation.get("historical_import_input_sha256"),
        "role": role,
    })
    _require(seen.setdefault(aid, signature) == signature, "archive_ledger")
    return reservation


def _final_signature(final) -> bytes:
    # Only chronology and byte identity. The embedded bound stays blind.
    return ledger.canonical_json_bytes({
        field: final[field] for field in
        ("disposition", "content_id", "artifact_sha256", "capture_wall_time_s")
        if field in final
    })


def _record_seed_attempts(index, seed_history, receipts, attempt_res_state, attempt_fin_state):
    """Validate identity vectors and record cross-source baselines from the seed."""
    for item in seed_history.attempts:
        reservation = _bind_reservation(index, receipts, item, attempt_res_state)
        aid = reservation["attempt_id"]
        if item["final"] is not None:
            final = index.finals.pop(item["final"])
            _check_identity_vectors(final)
            _require(final["attempt_id"] == aid
                     and final["custody_locator"] == reservation["custody_locator"]
                     and index.origin(final) == index.origin(reservation),
                     "archive_ledger")
            artifacts = final["artifact_sha256"]
            _require(set(artifacts) <= _FILES, "archive_ledger")
            if final["disposition"] != "abandoned":
                _require(set(artifacts) == _FILES, "archive_ledger")
            fin_sig = _final_signature(final)
            _require(attempt_fin_state.setdefault(aid, fin_sig) == fin_sig, "archive_ledger")
    _require(not index.finals, "archive_ledger")


def _replay(seed, sources, docs, expected, mappings, max_members):
    index = _Index()
    seed_history, anchor, seed_receipts = index.scan(seed, docs[0]["seed"])
    attempt_res_state: dict[str, bytes] = {}
    attempt_fin_state: dict[str, bytes] = {}
    _record_seed_attempts(index, seed_history, seed_receipts, attempt_res_state, attempt_fin_state)

    histories, source_accounts, finals = [], [], []
    register_entries: list[RegisterEntry] = []
    requested = {}
    for source_idx, (triple, doc) in enumerate(zip(sources, docs, strict=True)):
        history, pin, receipts = index.scan(triple, doc["export"], (seed[0], seed[1], anchor))
        histories.append(history)
        state = history.state(history.head)
        _require(state["intent"] is None, "archive_ledger")
        _require(len(history.attempts) == len(doc["attempts"]), "archive_reference")
        pin_relation = history.relation(pin)
        if pin_relation == "physical_ahead":
            register_entries.append(RegisterEntry(source_idx, None, None, "pin_physical_ahead"))

        session_by_open = {s["at"]: s for s in history.sessions}
        final_count = len(index.finals)
        unused = unresolved = 0
        for item, occurrence in zip(history.attempts, doc["attempts"], strict=True):
            at, slot, claim, final_seq = item["at"], item["slot"], item["claim"], item["final"]
            if slot is None:
                _require(claim is None, "archive_ledger")
            else:
                _require(at in session_by_open, "archive_ledger")
            reservation = _bind_reservation(index, receipts, item, attempt_res_state)
            aid = reservation["attempt_id"]
            res_origin = index.origin(reservation)

            if pin_relation == "physical_ahead" and (
                at > pin[0] or (final_seq is not None and final_seq > pin[0])
            ):
                register_entries.append(RegisterEntry(source_idx, at, slot, "uncommitted_suffix"))

            if final_seq is not None:
                final = index.finals.pop(final_seq)
                _check_identity_vectors(final)
                # The shared identity tables check full epoch and T1 by canonical
                # bytes, including type differences hidden by Python equality.
                _require(final["attempt_id"] == aid
                         and final["custody_locator"] == reservation["custody_locator"]
                         and index.origin(final) == res_origin,
                         "archive_ledger")
                artifacts = final["artifact_sha256"]
                _require(set(artifacts) <= _FILES, "archive_ledger")
                if final["disposition"] == "abandoned":
                    owed_names = frozenset(artifacts)
                    unresolved += 1
                    register_entries.append(RegisterEntry(source_idx, at, slot, "abandoned"))
                else:
                    _require(set(artifacts) == _FILES, "archive_ledger")
                    owed_names = _FILES
                fin_sig = _final_signature(final)
                _require(attempt_fin_state.setdefault(aid, fin_sig) == fin_sig, "archive_ledger")
                links = _links(occurrence, item, owed_names)
                check_item = _obligation(final, owed_names, links, mappings, requested, max_members)
                if check_item is not None:
                    finals.append(check_item)
                if slot is not None and session_by_open[at]["state"] == "open":
                    register_entries.append(RegisterEntry(source_idx, at, slot, "session_open"))
            else:
                _links(occurrence, item, frozenset())
                if slot is None:
                    _require(item["disposition"] == "pending", "archive_ledger")
                    unresolved += 1
                    register_entries.append(RegisterEntry(source_idx, at, None, "pending"))
                else:
                    sess_state = session_by_open[at]["state"]
                    if sess_state == "open":
                        unresolved += 1
                        flag = "open_claimed" if claim is not None else "open_reserved"
                        register_entries.append(RegisterEntry(source_idx, at, slot, flag))
                    elif sess_state == "aborted":
                        if claim is not None:
                            unresolved += 1
                            register_entries.append(
                                RegisterEntry(source_idx, at, slot, "aborted_claimed")
                            )
                        else:
                            unused += 1
                    else:
                        _require(False, "archive_ledger")
        _require(not index.finals, "archive_ledger")

        aborts = tuple(
            AbortRecord(
                at=int(row["sequence"]),
                reason="window_exhausted" if row["reason"] == "window_exhausted" else "other",
            )
            for row in receipts
            if row.get("event") == ledger.BRACKET_SESSION_ABORT_EVENT
        )
        target = any(fcal.restricted_metadata(_strip_excluded(row)) for row in receipts)
        source_accounts.append(
            SourceAccount(
                head=history.head,
                committed=pin[0],
                pin_relation=pin_relation,
                attempts=len(history.attempts),
                finals=final_count,
                open=tuple(state["open"]),
                pending=tuple(state["pending"]),
                unused=unused,
                unresolved=unresolved,
                aborts=aborts,
                target_seen=target,
            )
        )

    conflicts = index.conflicts()
    _require(not conflicts["attempt_conflicts"] and not conflicts["content_conflicts"],
             "archive_ledger")
    pairs = [lineage._pair(a, b) for a, b in combinations(histories, 2)]
    _require(all(p["relation"] == "fork" for p in pairs)
             and min(p["common"] for p in pairs) == _SEED, "archive_ledger")
    _require(mappings.keys() == {key[0] for key in requested}, "archive_reference")
    register = tuple(sorted(set(register_entries), key=_register_sort_key))
    account = ArchiveByteAccount(
        authority="unresolved",
        roster=expected,
        distinct_attempts=len(index.attempts),
        distinct_contents=len(index.contents),
        members=len(requested),
        sources=tuple(source_accounts),
        register=register,
    )
    return account, requested, finals


def _close_quiet(resource) -> None:
    # Only on an active refusal or cancellation. Preserve that exception
    # even if looking up the close method itself fails.
    with suppress(BaseException):
        close = getattr(resource, "close", None)
        if callable(close):
            close()


def _close_normal(resource) -> None:
    try:
        try:
            close = resource.close
        except AttributeError:
            # getattr(..., default) masks a declared descriptor's failure.
            missing = object()
            if getattr_static(resource, "close", missing) is missing:
                return
            raise
        close()
    except BaseException:
        raise _Refusal("archive_unavailable") from None


def _retire_pair(resource, iterator, *, normal: bool) -> None:
    """Retire a transferred resource and any distinct acquired iterator once."""
    if normal:
        if iterator is not None and iterator is not resource:
            try:
                _close_normal(iterator)
            except BaseException:
                _close_quiet(resource)
                raise
        _close_normal(resource)
    else:
        if iterator is not None and iterator is not resource:
            _close_quiet(iterator)
        _close_quiet(resource)


def _retire_remaining(resources, retired_ids: set[int]) -> None:
    """Quietly retire each remaining distinct route reader by object identity."""
    for resource in resources:
        rid = id(resource)
        if rid not in retired_ids:
            retired_ids.add(rid)
            _close_quiet(resource)


def _transferred_body(event):
    """Identify body ownership transferred at index 3 of exact tuple/list member events."""
    if (
        (type(event) is tuple or type(event) is list)
        and len(event) >= 4
        and type(event[0]) is str
        and event[0] == "member"
    ):
        return True, event[3]
    return False, None


_BARE_STREAM = (str, bytes, bytearray, memoryview, Mapping, MappingView, Set)


class _Readers:
    """Remember transfers by identity without invoking reader hash or equality."""

    def __init__(self):
        self._weak = WeakValueDictionary()
        self._held = {}

    def claim(self, reader) -> bool:
        if type(reader) is tuple and not reader:
            return True
        key = id(reader)
        if key in self._weak or key in self._held:
            return False
        # IDs can be recycled as soon as the last reference goes away.
        # Keep only a weak reference to ordinary streaming reader objects.
        try:
            self._weak[key] = reader
        except TypeError:
            self._held[key] = reader
        return True


def _validate_reader(reader) -> None:
    try:
        bare = isinstance(reader, _BARE_STREAM)
    except BaseException:
        raise _Refusal("archive_unavailable") from None
    _require(not bare)


def _member(size, chunks, remaining, expected, readers):
    iterator = None
    retired = False
    try:
        _require(type(size) is int and size >= 0)
        _validate_reader(chunks)
        _require(size <= remaining, "archive_budget")
        try:
            iterator = iter(chunks)
        except BaseException:
            raise _Refusal("archive_unavailable") from None
        if iterator is not chunks:
            if not readers.claim(iterator):
                iterator = None
                raise _Refusal("archive_input")
            _validate_reader(iterator)
        digest = sha256()
        while True:
            try:
                chunk = next(iterator)
            except StopIteration:
                break
            except BaseException:
                raise _Refusal("archive_unavailable") from None
            _require(type(chunk) is bytes and chunk)
            remaining -= len(chunk)
            size -= len(chunk)
            _require(remaining >= 0, "archive_budget")
            _require(size >= 0, "archive_mismatch")
            digest.update(chunk)
        observed = digest.hexdigest()
        _require(size == 0 and observed == expected, "archive_mismatch")
        retired = True
        _retire_pair(chunks, iterator, normal=True)
    except BaseException:
        if not retired:
            _retire_pair(chunks, iterator, normal=False)
        raise
    return observed, remaining


def _streams(streams, mappings, requested, finals, remaining, retired_routes: set[int]):
    _require(mappings.keys() <= streams.keys(), "archive_unavailable")
    _require(streams.keys() == mappings.keys(), "archive_reference")
    # Check identities without hashing readers or looking up a close method
    # before retirement. Reusing an empty tuple still means missing events.
    readers = _Readers()
    for events in streams.values():
        _validate_reader(events)
        _require(readers.claim(events))
    observed = {}
    for route, events in streams.items():
        ended = False
        rid = id(events)
        iterator = None
        route_retired = False
        try:
            try:
                iterator = iter(events)
            except BaseException:
                raise _Refusal("archive_unavailable") from None
            if iterator is not events:
                if not readers.claim(iterator):
                    iterator = None
                    raise _Refusal("archive_input")
                _validate_reader(iterator)
            while True:
                try:
                    event = next(iterator)
                except StopIteration:
                    break
                except BaseException:
                    raise _Refusal("archive_unavailable") from None
                has_body, body = _transferred_body(event)
                if has_body:
                    body_retired = False
                    try:
                        if not readers.claim(body):
                            body_retired = True
                            raise _Refusal("archive_input")
                        _require(not ended, "archive_unavailable")
                        _require(type(event) is tuple and len(event) == 4)
                        _, path, size, chunks = event
                        _parts(path, relative=True)
                        key = route, path
                        _require(key in requested and key not in observed, "archive_reference")
                        body_retired = True
                        observed[key], remaining = _member(
                            size, chunks, remaining, requested[key][2], readers
                        )
                    except BaseException:
                        if not body_retired:
                            _close_quiet(body)
                        raise
                    continue
                _require(not ended, "archive_unavailable")
                _require(type(event) is tuple and len(event) == 4 and type(event[0]) is str)
                _require(event[0] == "end")
                _, kind, proof, archive = event
                _require(type(kind) is str and _digest(proof)
                         and (archive is None or _digest(archive)))
                _require(event == mappings[route][2], "archive_reference")
                ended = True
            _require(ended, "archive_unavailable")
            route_retired = True
            retired_routes.add(rid)
            _retire_pair(events, iterator, normal=True)
        except BaseException:
            if not route_retired:
                retired_routes.add(rid)
                _retire_pair(events, iterator, normal=False)
            raise
    _require(observed.keys() == requested.keys(), "archive_unavailable")
    for content, primary in finals:
        hashes = {name: observed[key] for name, key in primary.items()}
        _require(ledger.content_id_from_artifact_hashes(hashes) == content, "archive_mismatch")


def verify_references(*, seed, sources, references, expected_sha256, proofs, routes, streams,
                      max_metadata, max_records, max_members, max_body_bytes) -> ArchiveByteAccount:
    """Verify supplied references and read all requested members before returning an account."""
    code = "archive_input"
    # The caller keeps the exact dict stable during verification. Take
    # responsibility for its values now, before copying or comparing keys.
    transferred = streams if type(streams) is dict else None
    retired_routes: set[int] = set()
    try:
        _limits(seed, sources, references, expected_sha256, proofs, routes, streams,
                max_metadata, max_records, max_members, max_body_bytes)
        transferred = streams.copy()  # All keys have now passed exact digest validation.
        docs, mappings = _metadata(seed, sources, references, expected_sha256, proofs, routes)
        code = "archive_ledger"
        account, requested, finals = _replay(
            seed, sources, docs, expected_sha256, mappings, max_members
        )
        code = "archive_unavailable"
        _streams(transferred, mappings, requested, finals, max_body_bytes, retired_routes)
        return account
    except _Refusal as error:
        code = error.args[0]
    except (TypeError, ValueError, LookupError, OverflowError, RecursionError):
        pass
    finally:
        if transferred is not None:
            _retire_remaining(transferred.values(), retired_routes)
    # Outside the handlers so even __context__ contains no private reader details.
    raise ValueError(code) from None
