"""Blind reference contract. All receipts, sidecars and streamed bytes are synthetic.

No reader, archive decoder, repository discovery, hardware or network is needed.
Run from a test root with the pinned JouleWise sources on the import path.
"""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
import unittest
from unittest.mock import patch

from joulewise import calibration_ledger as ledger
from joulewise.followup_lineage import inventory_lineage
from tests.contracts.physical_followups import test_followup_lineage as fx

try:
    from joulewise.followup_archive import verify_references
except ModuleNotFoundError as error:
    if error.name != "joulewise.followup_archive":
        raise
    verify_references = None


NAMES = ("raw/powermetrics.plist", "events.jsonl", "power_trace.csv",
         "instrument_evidence.json", "manifest.json")
PRIMARY = ("instrument_evidence.json", "manifest.json")
LIMITS = dict(max_metadata=12_000_000, max_records=4_000,
              max_members=2_000, max_body_bytes=1_000_000)
VERSION = "joulewise.followup_archive.v1"


def H(data):
    return sha256(data).hexdigest()


def wire(document):
    # An independent spelling of the canonical *reference* wire format.
    return json.dumps(document, allow_nan=False, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8") + b"\n"


def payload(tag, name):
    # None of these files is parseable as its nominal format. Only hash it.
    return b"\xff\x00private-payload/" + tag.encode() + b"/" + name.encode()


def table(tag):
    return {name: H(payload(tag, name)) for name in NAMES}


def primary_id(tag):
    return H(wire({name: table(tag)[name] for name in PRIMARY})[:-1])


def capture(rows, label, tag, **fields):
    with patch.object(fx, "hashes", side_effect=table):
        return fx.capture(rows, attempt="private-" + label, locator="vault/" + label,
                          tag=tag, **fields)


def bracket(seed, label, end):
    """Synthetic intent and target controls for an unfinished bracket."""
    with patch.object(fx, "hashes", side_effect=lambda t: table(label + "-" + t)):
        template = fx.night(kind="bracket", end=end)
    rows = list(seed)
    for row in template:
        row = json.loads(wire(row).replace(b"private-", ("private-" + label + "-").encode()))
        if "slots" in row:
            for slot, role in row["slots"].items():
                role["custody_locator"] = "vault/" + label + "-" + slot
        if "custody_locator" in row:
            row["custody_locator"] = "vault/" + label + "-" + row["slot"]
        rows = fx.append_operation(rows, row)
    return rows


def event(name, raw):
    return ("member", name, len(raw), (raw[:2], raw[2:]))


class Packet:
    """Manufacture input only. Attempt coordinates come from fixture construction."""

    def __init__(self):
        self.proofs, self.routes, self.streams = {}, {}, {}
        self.loose = self.route("loose", "")
        self.packed = self.route("pack", "packed/root")
        seed, prefix = [], []
        for index in range(201):
            label = f"history-{index}"
            seed = capture(seed, label, label, historical=True,
                           status="systematic-invalid" if not index else "valid")
            prefix.append(self.attempt(2 * index + 1, 2 * index + 2, label, label, self.loose))
        self.seed = fx.export(seed)
        seed_record = self.binding(self.seed, seed, self.proof("seed"))
        self.rows = [
            capture(seed, "left", "copy"),
            capture(seed, "right", "copy"),
            capture(seed, "invalid", "bad", status="ordinary-invalid"),
            bracket(seed, "open", "open"),
            bracket(seed, "closed", "finalized"),
        ]
        self.sources = [fx.export(rows) for rows in self.rows[:3]]
        self.sources += [(fx.encode(rows), fx.pin(seed), fx.pin(seed)) for rows in self.rows[3:]]
        tails = [
            [self.attempt(403, 404, "left", "copy", self.loose)],
            [self.attempt(403, 404, "right", "copy", self.packed)],
            [self.attempt(403, 404, "invalid", "bad", self.packed)],
            [self.attempt(404, 408, "open-pre", "open-first", self.packed, 1, 406),
             dict(at=404, slot=2, claim=None, final=None, links={})],
            [self.attempt(404, 408, "closed-pre", "closed-first", self.loose, 1, 406),
             self.attempt(404, 412, "closed-post", "closed-b", self.loose, 2, 410)],
        ]
        self.docs = [
            dict(schema=VERSION, branch=i + 1, seed=deepcopy(seed_record),
                 export=self.binding(source, self.rows[i], self.proof("export-" + str(i))),
                 attempts=deepcopy(prefix) + tails[i])
            for i, source in enumerate(self.sources)
        ]
        for key, raw in self.routes.items():
            route = json.loads(raw)
            self.streams[key].append(("end", route["kind"], route["evidence"], route["archive"]))

    def proof(self, name):
        raw = b"private-opaque-attestation/" + name.encode()
        self.proofs[H(raw)] = raw
        return H(raw)

    def route(self, kind, prefix):
        raw = wire(dict(kind=kind, origin="vault", prefix=prefix,
                        evidence=self.proof(kind),
                        archive=H(b"synthetic-container") if kind == "pack" else None))
        self.routes[H(raw)] = raw
        self.streams[H(raw)] = []
        return H(raw)

    def attempt(self, at, final, label, tag, route, slot=None, claim=None):
        prefix = "" if route == self.loose else "packed/root/"
        for name in NAMES:
            self.streams[route].append(event(prefix + label + "/" + name, payload(tag, name)))
        return dict(at=at, slot=slot, claim=claim, final=final,
                    links={name: route for name in NAMES})

    @staticmethod
    def binding(source, rows, evidence):
        raw, committed, working = source
        return dict(ledger=H(raw), committed=H(committed), working=H(working),
                    head=len(rows), tip=fx.head(rows), evidence=evidence)

    def replace_export(self, i, source=None):
        rows = self.rows[i]
        self.sources[i] = source or fx.export(rows)
        doc = self.docs[i]
        doc["export"] = self.binding(self.sources[i], rows, doc["export"]["evidence"])

    def reroute(self, old, **changes):
        # Re-pin a synthetic route and references to isolate semantic checks.
        raw = wire({**json.loads(self.routes.pop(old)), **changes})
        new = H(raw)
        self.routes[new] = raw
        self.streams[new] = self.streams.pop(old)
        for doc in self.docs:
            for attempt in doc["attempts"]:
                for name, key in attempt["links"].items():
                    if key == old:
                        attempt["links"][name] = new
        return new

    def inputs(self, **changes):
        refs = tuple(map(wire, self.docs))
        return {**dict(seed=self.seed, sources=tuple(self.sources), references=refs,
                       expected_sha256=tuple(map(H, refs)), proofs=self.proofs,
                       routes=self.routes, streams=self.streams), **LIMITS, **changes}


class ExistingControls(unittest.TestCase):
    """These checks must already pass before any verifier is implemented."""

    @classmethod
    def setUpClass(cls):
        cls.p = Packet()

    def test_ledger_identity_and_opaque_bytes(self):
        self.assertEqual(ledger.GOVERNED_ARTIFACTS, NAMES)
        self.assertEqual(ledger.CONTENT_ID_ARTIFACTS, PRIMARY)
        base = table("copy")
        self.assertEqual(ledger.content_id_from_artifact_hashes(base), primary_id("copy"))
        for name in NAMES:
            changed = {**base, name: H(b"changed")}
            self.assertEqual(ledger.content_id_from_artifact_hashes(changed) != primary_id("copy"),
                             name in PRIMARY)

    def test_actual_receipt_coordinates_and_no_assumed_tip(self):
        p = self.p
        report = inventory_lineage(p.sources, baseline=p.seed[1], max_bytes=LIMITS["max_metadata"],
                                   max_records=LIMITS["max_records"], max_pairs=10)
        self.assertEqual([s["head"] for s in report["sources"]], [404, 404, 404, 408, 412])
        self.assertEqual([s["pin_relation"] for s in report["sources"]],
                         ["exact"] * 3 + ["physical_ahead"] * 2)
        self.assertEqual([s["issues"] for s in report["sources"]],
                         [[], [], [], ["calibration_ledger_bracket_session_open"], []])
        self.assertEqual([(pair["common"], pair["relation"]) for pair in report["pairs"]],
                         [(402, "fork")] * 10)
        self.assertFalse(report["attempt_conflicts"] or report["content_conflicts"])
        self.assertEqual(len(report["copies"]), 1)
        for doc, item in zip(p.docs, report["sources"], strict=True):
            self.assertEqual([{k: a[k] for k in ("at", "slot", "claim", "final")}
                              for a in item["attempts"]],
                             [{k: v for k, v in a.items() if k != "links"} for a in doc["attempts"]])

    def test_existing_store_sees_open_final_but_cannot_represent_copies(self):
        p = self.p
        observations, sessions, _ = ledger._attempts_and_observations(p.rows[3])
        self.assertEqual(len(observations), 201)
        self.assertEqual(len(ledger._custody_observations(observations, sessions)), 202)
        duplicate = capture(p.rows[0], "copied", "copy")
        observations, _, reasons = ledger._attempts_and_observations(duplicate)
        self.assertFalse(reasons)
        self.assertIsNone(ledger._custody_store_manifest_projection(
            ledger_schema=ledger.LEDGER_SCHEMA, head_sequence=len(duplicate),
            head_digest=fx.head(duplicate), observations=observations))

    def test_fixture_counts_and_distinct_member_routes(self):
        p = self.p
        physical = [e for seq in p.streams.values() for e in seq if e[0] == "member"]
        attempts = {r["attempt_id"] for source in p.rows for r in source if "attempt_id" in r}
        for source in p.rows:
            for row in source:
                attempts.update(slot["attempt_id"] for slot in row.get("slots", {}).values())
        contents = {r["content_id"] for source in p.rows for r in source if r.get("content_id")}
        self.assertEqual((len(attempts), len(contents), len(physical)), (208, 206, 1035))
        self.assertTrue(all(len({e[1] for e in seq[:-1]}) == len(seq)-1 for seq in p.streams.values()))
        self.assertEqual(len({H(b"".join(e[3])) for e in physical}), 206 * 5)

    def test_ledger_admits_two_hashes_and_a_standalone_locator_change(self):
        # Two independent gaps for the archive verifier to close.
        for mode in ("pair", "locator"):
            rows = deepcopy(self.p.rows[0])
            if mode == "pair":
                rows[-1]["artifact_sha256"] = {k: table("copy")[k] for k in PRIMARY}
            else:
                rows[-1]["custody_locator"] = "vault/elsewhere"
            rows[-1]["receipt_digest"] = ledger._receipt_digest(rows[-1])
            physical = ledger._scan_physical_ledger(fx.encode(rows))
            self.assertFalse(physical.reasons)
            self.assertFalse(ledger._attempts_and_observations(physical.receipts)[2])


class ReferenceContract(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.base = Packet()

    def setUp(self):
        self.assertIsNotNone(verify_references, "followup_archive verifier is not implemented")
        self.p = deepcopy(self.base)

    def check(self, **changes):
        return verify_references(**self.p.inputs(**changes))

    def refuse(self, code=None, **changes):
        pattern = code or "archive_(input|budget|ledger|reference|unavailable|mismatch)"
        with self.assertRaisesRegex(ValueError, "^" + pattern + "$"):
            self.check(**changes)

    def test_exact_blind_census_and_two_pin_disagreements(self):
        result = self.check()
        from dataclasses import asdict

        self.assertEqual(result.authority, "unresolved")
        self.assertEqual(result.roster, self.p.inputs()["expected_sha256"])
        self.assertEqual((result.distinct_attempts, result.distinct_contents, result.members),
                         (208, 206, 1035))
        self.assertEqual([asdict(item) for item in result.sources], [
            dict(head=head, committed=head if i < 3 else 402,
                 pin_relation="exact" if i < 3 else "physical_ahead",
                 attempts=202 + int(i >= 3), finals=202 + int(i == 4),
                 open=(404,) if i == 3 else (), pending=(), unused=0, aborts=(),
                 unresolved=int(i == 3), target_seen=False)
            for i, head in enumerate((404, 404, 404, 408, 412))
        ])
        self.assertNotRegex(repr((result.sources, result.register)),
                            r"private-|[a-f0-9]{32}|locator|lexeme|bound")

    def test_no_path_or_process_access_and_no_output(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("external access")

        out = io.StringIO()
        with ExitStack() as stack:
            for target in ("builtins.open", "pathlib.Path.open", "os.open", "os.system",
                           "subprocess.Popen", "socket.socket",
                           "joulewise.calibration_ledger.read_authentication_input",
                           "joulewise.calibration_ledger.load_calibration_ledger_snapshot"):
                stack.enter_context(patch(target, forbidden))
            stack.enter_context(redirect_stdout(out))
            stack.enter_context(redirect_stderr(out))
            self.assertEqual(self.check().authority, "unresolved")
        self.assertEqual(out.getvalue(), "")

    def test_only_opaque_bytes_and_single_use_iterators_are_needed(self):
        streams = {}
        for k, events in self.p.streams.items():
            streams[k] = iter([(*e[:3], iter(e[3])) if e[0] == "member" else e for e in events])
        self.assertEqual(self.check(streams=streams).members, 1035)
        self.refuse(streams=streams)

    def test_routes_can_be_mixed_within_an_attempt_and_delivered_in_any_order(self):
        p = self.p
        p.docs[1]["attempts"][-1]["links"][NAMES[0]] = p.loose
        _, _, n, chunks = p.streams[p.packed].pop(0)
        p.streams[p.loose].insert(0, ("member", "right/" + NAMES[0], n, chunks))
        for events in p.streams.values():
            events[:-1] = events[-2::-1]
        self.assertEqual(self.check().members, 1035)

    def test_two_branches_can_share_later_receipts_without_becoming_copies(self):
        p = self.p
        shared = capture(p.rows[0][:402], "shared", "shared")
        end = p.streams[p.loose].pop()
        added = p.attempt(403, 404, "shared", "shared", p.loose)
        p.streams[p.loose].append(end)
        for i, name in enumerate(("left", "right")):
            p.rows[i] = capture(shared, name, "copy")
            p.replace_export(i)
            entries = p.docs[i]["attempts"]
            entries[-1].update(at=405, final=406)
            entries.insert(-1, deepcopy(added))
        report = self.check()
        self.assertEqual((report.members, report.distinct_attempts,
                          report.distinct_contents), (1040, 209, 207))

    def test_blind_lexeme_change_has_no_visible_effect(self):
        p = self.p
        first = self.check()
        p.rows[0] = capture(p.rows[0][:402], "left", "copy", bound="private-other-lexeme")
        p.replace_export(0)
        # Whole-file commitments change. The blind projection must not.
        from dataclasses import replace
        after = self.check()
        self.assertNotEqual(first.roster, after.roster)
        self.assertEqual(replace(after, roster=first.roster), first)

    def test_all_five_required_even_when_remaining_three_have_exact_pins(self):
        data = self.p.inputs()
        for n in (0, 3, 4, 6):
            changes = {k: (data[k] + data[k][:1])[:n]
                       for k in ("sources", "references", "expected_sha256")}
            self.refuse(**changes)

    def test_five_different_exports_not_a_prefix_or_duplicate(self):
        p = self.p
        for i in (0, 3):
            p.rows[i] = p.rows[1]
            p.replace_export(i)
            p.docs[i]["attempts"] = deepcopy(p.docs[1]["attempts"])
            route, prefix = ((p.loose, "left/") if i == 0 else (p.packed, "packed/root/open-pre/"))
            p.streams[route] = [e for e in p.streams[route] if not e[1].startswith(prefix)]
            self.refuse()
            self.p = p = deepcopy(self.base)
        p.rows[0] = p.rows[4][:408]
        p.replace_export(0)
        p.docs[0]["attempts"] = deepcopy(p.docs[4]["attempts"])
        p.docs[0]["attempts"][-1].update(claim=None, final=None, links={})
        p.streams[p.loose] = [e for e in p.streams[p.loose] if not e[1].startswith("left/")]
        self.refuse()

    def test_independent_pin_and_export_binding_before_any_stream_use(self):
        p = self.p
        trusted = p.inputs()["expected_sha256"]
        p.docs[0]["export"]["evidence"] = p.proof("different")
        del p.proofs[H(b"private-opaque-attestation/export-0")]

        def untouched():
            self.fail("stream consumed before pins were checked")
            yield

        self.refuse("archive_reference", expected_sha256=trusted,
                    streams={key: untouched() for key in p.streams})
        self.p = deepcopy(self.base)
        a = self.p.inputs()
        for key in ("sources", "references", "expected_sha256"):
            self.refuse(**{key: a[key][::-1]})

    def test_seed_must_be_bound_and_exactly_402(self):
        p = self.p
        shorter = p.rows[0][:400]
        p.seed = fx.export(shorter)
        for doc in p.docs:
            doc["seed"] = p.binding(p.seed, shorter, doc["seed"]["evidence"])
        self.refuse()
        self.p = p = deepcopy(self.base)
        alien = capture(p.rows[0][:400], "other", "other")
        p.seed = fx.export(alien)
        for doc in p.docs:
            doc["seed"] = p.binding(p.seed, alien, doc["seed"]["evidence"])
        self.refuse()

    def test_pin_and_physical_bytes_independently_checked_even_if_repinned(self):
        for mode in ("sibling", "ahead", "working", "trailing", "duplicate", "garbage", "tip"):
            with self.subTest(mode=mode):
                self.p = p = deepcopy(self.base)
                raw, committed, working = p.sources[0]
                if mode == "sibling":
                    committed = working = p.sources[1][1]
                if mode == "ahead":
                    committed = working = fx.pin(p.rows[4])
                if mode == "working":
                    working += b"\n"
                if mode == "trailing":
                    raw += b"R"
                if mode == "duplicate":
                    committed = working = committed.replace(b'"sequence":', b'"sequence":404,"sequence":')
                if mode == "garbage":
                    raw = raw.replace(b'"sequence":1,', b'"sequence":1, "sequence":1,', 1)
                    self.assertNotEqual(raw, p.sources[0][0])
                p.replace_export(0, (raw, committed, working))
                if mode == "tip":
                    p.docs[0]["export"]["tip"] = p.docs[1]["export"]["tip"]
                self.refuse()

    def test_reference_strict_shape_and_exact_types(self):
        original = self.p.inputs()["references"]
        malformed = [original[0].rstrip(),
                     original[0].replace(b'"branch":1', b'"branch":1,"branch":1'),
                     original[0].replace(b'"branch":1', b'"branch":true'),
                     original[0].replace(b'"branch":1', b'"branch":NaN'),
                     wire({**self.p.docs[0], "approved": True})]
        for raw in malformed:
            self.assertNotEqual(raw, original[0])
            refs = (raw,) + original[1:]
            self.refuse(references=refs, expected_sha256=tuple(map(H, refs)))

    def test_no_omission_or_invention_even_in_shared_prefix_and_open_session(self):
        p = self.p
        for index, position in ((0, 0), (1, -1), (2, -1), (3, -2), (3, -1), (4, -1)):
            rows = p.docs[index]["attempts"]
            original = list(rows)
            del rows[position]
            self.refuse()
            rows[:] = original
            rows.append(deepcopy(rows[position]))
            self.refuse()
            rows[:] = original
        open_tail = p.docs[3]["attempts"][-2:]
        open_tail[1]["links"] = open_tail[0]["links"]
        self.refuse()

    def test_reservation_slot_claim_final_and_proof_bindings(self):
        target = self.p.docs[3]["attempts"][-2]
        for name, wrong in (("at", 403), ("slot", True), ("claim", 405), ("final", 407)):
            original = target[name]
            target[name] = wrong
            self.refuse()
            target[name] = original
        for raw in (self.p.docs[0]["seed"], self.p.docs[4]["export"],
                    json.loads(self.p.routes[self.p.packed])):
            key = raw["evidence"]
            prior = self.p.proofs[key]
            self.p.proofs[key] = prior + b"!"
            self.refuse()
            self.p.proofs[key] = prior

    def test_all_five_required_in_the_ledger_and_each_reference(self):
        p = self.p
        links = p.docs[0]["attempts"][-1]["links"]
        for name in NAMES:
            saved = links.pop(name)
            self.refuse()
            links[name] = saved
        links["extra.json"] = p.loose
        self.refuse()
        del links["extra.json"]
        final = p.rows[0][-1]
        final["artifact_sha256"] = {name: table("copy")[name] for name in PRIMARY}
        final["receipt_digest"] = ledger._receipt_digest(final)
        p.replace_export(0)
        for name in set(NAMES) - set(PRIMARY):
            del links[name]
        p.streams[p.loose] = [e for e in p.streams[p.loose] if not e[1].startswith("left/")
                              or e[1][5:] in PRIMARY]
        self.refuse()

    def test_wrong_content_or_reservation_locator_even_with_new_receipt_digest(self):
        for key, wrong in (("custody_locator", "vault/other"),
                           ("content_id", primary_id("other"))):
            self.p = p = deepcopy(self.base)
            final = p.rows[0][-1]
            final[key] = wrong
            final["receipt_digest"] = ledger._receipt_digest(final)
            p.replace_export(0)
            if key == "custody_locator":
                p.streams[p.loose] = [(e[0], e[1].replace("left/", "other/"), *e[2:])
                                      for e in p.streams[p.loose]]
            self.refuse()

    def test_target_seen_in_open_reservation_does_not_disappear(self):
        p = self.p
        old = p.rows[3]
        seed = old[:402]
        rows = seed
        for target in old[403::2]:
            if target["event"] == ledger.BRACKET_SESSION_OPEN_EVENT:
                target["slots"]["post"]["t1_bindings"]["os_build"] = "25G429"
            rows = fx.append_operation(rows, target)
        p.rows[3] = rows
        p.replace_export(3, (fx.encode(rows), p.seed[1], p.seed[2]))
        result = self.check()
        self.assertTrue(result.sources[3].target_seen)
        self.assertEqual(result.authority, "unresolved")

    def test_pending_unused_and_abandoned_remain_distinct(self):
        p = self.p
        rows = capture(p.rows[0], "pending", "pending")[:-1]
        p.rows[0] = rows
        p.replace_export(0)
        p.docs[0]["attempts"].append(dict(at=405, slot=None, claim=None, final=None, links={}))
        p.rows[2] = capture(rows[:402], "invalid", "bad", status="abandoned")
        p.replace_export(2)
        p.rows[3] = bracket(rows[:402], "open", "aborted")
        p.replace_export(3, (fx.encode(p.rows[3]), p.seed[1], p.seed[2]))
        sources = self.check().sources
        self.assertEqual((sources[0].pending, sources[0].unresolved), ((405,), 1))
        self.assertEqual((sources[2].finals, sources[2].unresolved), (202, 1))
        self.assertEqual((sources[3].open, sources[3].unused, sources[3].unresolved),
                         ((), 1, 0))

    def test_same_content_across_sources_cannot_change_classification(self):
        p = self.p
        p.rows[1] = capture(p.rows[1][:402], "right", "copy", status="ordinary-invalid")
        p.replace_export(1)
        self.refuse("archive_ledger")

    def test_no_downgrade_to_uncommitted_or_unlinked_bytes(self):
        p = self.p
        for key in ("proofs", "routes"):
            table_in = getattr(p, key)
            first = next(iter(table_in))
            self.refuse(**{key: {k: v for k, v in table_in.items() if k != first}})
            self.refuse(**{key: {**table_in, H(b"unexpected"): b"unexpected"}})
        self.refuse(routes={**p.routes, p.packed: p.routes[p.packed] + b" "})
        self.refuse(streams={**p.streams, H(b"unexpected"): []})

    def test_mapping_root_and_relative_member_prefix_are_independently_checked(self):
        for change in (dict(origin="vau"), dict(prefix="../unsafe"), dict(prefix="/root"),
                       dict(prefix="packed//root"), dict(prefix="packed/./root")):
            self.p = p = deepcopy(self.base)
            new = p.reroute(p.packed, **change)
            if "prefix" in change:
                p.streams[new] = [(e[0], e[1].replace("packed/root", change["prefix"]), *e[2:])
                                  for e in p.streams[new]]
            self.refuse()

    def test_ordinary_invalid_and_open_pre_and_shared_prefix_are_checked(self):
        for route, starts in ((self.p.packed, "packed/root/invalid/"),
                              (self.p.packed, "packed/root/open-pre/"),
                              (self.p.loose, "history-0/")):
            events = self.p.streams[route]
            idx = next(i for i, e in enumerate(events) if e[1].startswith(starts))
            record = events.pop(idx)
            self.refuse("archive_unavailable")
            events.insert(idx, record)

    def test_correct_container_and_all_other_members_cannot_mask_a_bad_member(self):
        events = self.p.streams[self.p.packed]
        for i, name in enumerate(NAMES):
            previous = events[i]
            self.assertEqual(previous[1], "packed/root/right/" + name)
            events[i] = event(previous[1], payload("copy", name)[:-1] + b"X")
            self.refuse("archive_mismatch")
            events[i] = previous

    def test_same_content_under_another_route_is_no_substitute(self):
        p = self.p
        p.docs[1]["attempts"][-1]["links"][NAMES[0]] = p.loose
        self.refuse()

    def test_unsafe_names_duplicates_ambiguity_and_unexpected_members(self):
        events = self.p.streams[self.p.packed]
        original = events[0]
        for bad in ("../entry", "/abs", "a//b", "a/./b", "a/../b", "a\\b", "a\x00b", "other"):
            events[0] = ("member", bad, *original[2:])
            self.refuse()
        events[0] = original
        events.insert(-1, original)
        self.refuse()
        events.pop(-2)
        events[0] = ("link", original[1], 0, ())
        self.refuse()

    def test_reader_must_reach_one_authenticated_end_and_eof(self):
        p = self.p
        events = p.streams[p.packed]
        end = events.pop()
        self.refuse("archive_unavailable")
        for bad in ((end, end), (end, events[0]), (("end", "loose", end[2], None),),
                    (("end", "pack", end[2], H(b"different")),),
                    (("end", "pack", H(b"other-sidecar"), end[3]),)):
            self.refuse(streams={**p.streams, p.packed: [*events, *bad]})

    def test_unreadable_and_unsupported_are_never_downgraded_to_loose(self):
        p = self.p

        def broken():
            yield from p.streams[p.packed][:-1]
            raise OSError("private-device-error")

        self.refuse("archive_unavailable", streams={**p.streams, p.packed: broken()})
        self.refuse("archive_unavailable", streams={p.loose: p.streams[p.loose]})
        self.refuse(streams={**p.streams, p.packed: [("unsupported",)]})

    def test_reader_error_after_final_member_or_end_cannot_look_like_eof(self):
        p = self.p

        def broken():
            yield from p.streams[p.packed]
            raise OSError("private-reader-failed-close")

        def chunks():
            yield payload("copy", NAMES[0])
            raise OSError("private-member-failed-close")

        self.refuse("archive_unavailable", streams={**p.streams, p.packed: broken()})
        events = p.streams[p.packed]
        events[0] = (*events[0][:3], chunks())
        self.refuse("archive_unavailable")

    def test_declared_size_and_chunk_type(self):
        events = self.p.streams[self.p.packed]
        _, path, n, chunks = events[0]
        for size, body in ((True, chunks), (n + 1, chunks), (n - 1, chunks), (n, (b"",)),
                           (n, (bytearray(b"unsafe"),)), (n, (table("copy")[NAMES[0]],))):
            events[0] = ("member", path, size, body)
            self.refuse()

    def test_exact_budgets_and_disallowed_bools(self):
        a = self.p.inputs()
        files = [e for entries in a["streams"].values() for e in entries if e[0] == "member"]
        fixed = [a["seed"], *a["sources"]]
        limits = dict(max_metadata=sum(len(value) for triple in fixed for value in triple)
                      + sum(map(len, a["references"])) + sum(map(len, a["proofs"].values()))
                      + sum(map(len, a["routes"].values())),
                      max_records=sum(triple[0].count(b"\n") for triple in fixed),
                      max_members=len(files), max_body_bytes=sum(e[2] for e in files))
        self.assertEqual(self.check(**limits).distinct_contents, 206)
        for key, cap in limits.items():
            self.refuse("archive_budget", **{key: cap - 1})
            self.refuse("archive_input", **{key: True})


if __name__ == "__main__":
    unittest.main()
