"""Blind, in-memory verification of five independently pinned history references.

The caller authenticates the roster, provenance records and one-pass readers.
Even complete byte agreement confers no custody, pin or issuing authority.
"""

from __future__ import annotations

from contextlib import suppress
from hashlib import sha256
from itertools import combinations
import json

from joulewise import calibration_ledger as ledger, followup_lineage as lineage


_SEED = 402
_VERSION = "joulewise.followup_archive.v1"
_OPEN = {"calibration_ledger_pending", "calibration_ledger_bracket_session_open"}
_FILES = frozenset(ledger.GOVERNED_ARTIFACTS)
_COORDINATES = ("at", "slot", "claim", "final")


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
        history = lineage._scan(raw, self)
        _require(history is not None and history.contains(pin), "archive_ledger")
        if seed is None:
            _require(not history.issues and history.head == pin[0] == _SEED, "archive_ledger")
        else:
            _require(set(history.issues) <= _OPEN and history.head > _SEED, "archive_ledger")
            _require(raw.startswith(seed[0]) and history.contains(seed[1]), "archive_ledger")
            _require(pin[0] in (_SEED, history.head), "archive_ledger")
        _require((history.head, history.digests[-1]) == (binding["head"], binding["tip"]),
                 "archive_reference")
        return history, pin

    def identity(self, row):
        identity = super().identity(row)
        if row.get("event") in lineage._FINALS:
            self.finals[row["sequence"]] = row
        else:
            self.reservations[identity[0]] = row
        return identity


def _links(occurrence, item):
    _fields(occurrence, *_COORDINATES, "links")
    for name in _COORDINATES:
        value = occurrence[name]
        _require(value is None or (type(value) is int and value > 0))
        _require(value == item[name], "archive_reference")
    links = occurrence["links"]
    _require(type(links) is dict and all(map(_digest, links.values())))
    _require(links.keys() == (_FILES if item["final"] is not None else set()), "archive_reference")
    return links


def _obligation(final, links, mappings, requested, max_members):
    artifacts = final["artifact_sha256"]
    _require(artifacts.keys() == _FILES, "archive_ledger")
    locator = _parts(final["custody_locator"])
    primary = {}
    for name in ledger.GOVERNED_ARTIFACTS:
        route = links[name]
        _require(route in mappings, "archive_reference")
        origin, prefix, _ = mappings[route]
        _require(locator[:len(origin)] == origin, "archive_reference")
        member = "/".join((*prefix, *locator[len(origin):], name))
        key = route, member
        obligation = locator, name, artifacts[name]
        _require(requested.setdefault(key, obligation) == obligation, "archive_reference")
        _require(len(requested) <= max_members, "archive_budget")
        if name in ledger.CONTENT_ID_ARTIFACTS:
            primary[name] = key
    return final["content_id"], primary


def _replay(seed, sources, docs, mappings, max_members):
    index = _Index()
    _, anchor = index.scan(seed, docs[0]["seed"])
    histories, reports, finals = [], [], []
    requested = {}
    for triple, doc in zip(sources, docs, strict=True):
        history, pin = index.scan(triple, doc["export"], (seed[0], anchor))
        histories.append(history)
        state = history.state(history.head)
        _require(state["intent"] is None, "archive_ledger")
        _require(len(history.attempts) == len(doc["attempts"]), "archive_reference")
        final_count = len(index.finals)
        unused = unresolved = 0
        target = False
        for item, occurrence in zip(history.attempts, doc["attempts"], strict=True):
            links = _links(occurrence, item)
            reservation = index.reservations[item["attempt"]]
            for field in ("identity_epoch", "t1_bindings"):
                build = reservation[field]["os_build"]
                _require(type(build) is str and build.strip(), "archive_ledger")
                target |= build.strip().upper() == "25G429"
            unused += item["disposition"] == "unused"
            unresolved += item["disposition"] in ("pending", "reserved", "unresolved")
            if item["final"] is not None:
                final = index.finals.pop(item["final"])
                # The shared identity tables check full epoch and T1 by canonical
                # bytes, including type differences hidden by Python equality.
                _require(final["attempt_id"] == reservation["attempt_id"]
                         and final["custody_locator"] == reservation["custody_locator"],
                         "archive_ledger")
                finals.append(_obligation(final, links, mappings, requested, max_members))
        _require(not index.finals, "archive_ledger")
        reports.append(dict(head=history.head, committed=pin[0], pin_relation=history.relation(pin),
                            attempts=len(history.attempts), finals=final_count,
                            open=state["open"], pending=state["pending"], unused=unused,
                            unresolved=unresolved, target_seen=target))

    conflicts = index.conflicts()
    _require(not conflicts["attempt_conflicts"] and not conflicts["content_conflicts"],
             "archive_ledger")
    pairs = [lineage._pair(a, b) for a, b in combinations(histories, 2)]
    _require(all(p["relation"] == "fork" for p in pairs)
             and min(p["common"] for p in pairs) == _SEED, "archive_ledger")
    _require(mappings.keys() == {key[0] for key in requested}, "archive_reference")
    report = dict(authority="unresolved", distinct_attempts=len(index.attempts),
                  distinct_contents=len(index.contents), members=len(requested), sources=reports)
    return report, requested, finals


def _read(iterable):
    """Exhaust once. On early refusal, keep a failing close out of stderr."""
    try:
        iterator = iter(iterable)
        while True:
            try:
                item = next(iterator)
            except StopIteration:
                return
            try:
                yield item
            except GeneratorExit:
                # Only during unwinding. A normal reader failure must refuse.
                with suppress(Exception):
                    close = getattr(iterator, "close", None)
                    if close is not None:
                        close()
                return
    except Exception:
        raise _Refusal("archive_unavailable") from None


def _member(size, chunks, remaining, expected):
    _require(type(size) is int and size >= 0)
    _require(size <= remaining, "archive_budget")
    digest = sha256()
    for chunk in _read(chunks):
        _require(type(chunk) is bytes and chunk)
        remaining -= len(chunk)
        size -= len(chunk)
        _require(remaining >= 0, "archive_budget")
        _require(size >= 0, "archive_mismatch")
        digest.update(chunk)
    observed = digest.hexdigest()
    _require(size == 0 and observed == expected, "archive_mismatch")
    return observed, remaining


def _streams(streams, mappings, requested, finals, remaining):
    _require(mappings.keys() <= streams.keys(), "archive_unavailable")
    _require(streams.keys() == mappings.keys(), "archive_reference")
    observed = {}
    for route, events in streams.items():
        ended = False
        for event in _read(events):
            _require(not ended, "archive_unavailable")
            _require(type(event) is tuple and len(event) == 4 and type(event[0]) is str)
            if event[0] == "end":
                _, kind, proof, archive = event
                _require(type(kind) is str and _digest(proof)
                         and (archive is None or _digest(archive)))
                _require(event == mappings[route][2], "archive_reference")
                ended = True
                continue
            _require(event[0] == "member")
            _, path, size, chunks = event
            _parts(path, relative=True)
            key = route, path
            _require(key in requested and key not in observed, "archive_reference")
            observed[key], remaining = _member(size, chunks, remaining, requested[key][2])
        _require(ended, "archive_unavailable")
    _require(observed.keys() == requested.keys(), "archive_unavailable")
    for content, primary in finals:
        hashes = {name: observed[key] for name, key in primary.items()}
        _require(ledger.content_id_from_artifact_hashes(hashes) == content, "archive_mismatch")


def verify_references(*, seed, sources, references, expected_sha256, proofs, routes, streams,
                      max_metadata, max_records, max_members, max_body_bytes):
    """Verify supplied references and read all requested members before returning counts."""
    code = "archive_input"
    try:
        _limits(seed, sources, references, expected_sha256, proofs, routes, streams,
                max_metadata, max_records, max_members, max_body_bytes)
        docs, mappings = _metadata(seed, sources, references, expected_sha256, proofs, routes)
        code = "archive_ledger"
        report, requested, finals = _replay(seed, sources, docs, mappings, max_members)
        code = "archive_unavailable"
        _streams(streams.copy(), mappings, requested, finals, max_body_bytes)
        return report
    except _Refusal as error:
        code = error.args[0]
    except (TypeError, ValueError, LookupError, OverflowError, RecursionError):
        pass
    # Outside the handlers so even __context__ contains no private reader details.
    raise ValueError(code) from None
