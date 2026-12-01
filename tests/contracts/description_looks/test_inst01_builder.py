"""This build's own checks of lm-inst-01: what PR #868's frozen suite does not reach or cannot name on main.

Every observation is invented. The fixtures are the frozen suite's ``World`` and ``TraceLeg``; nothing here reads
a custody root. Each class names the ruling or the audit finding it holds the executor to.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from joulewise.cadence_looks import description as reader
from joulewise.cadence_looks import description_prints as prints
from joulewise.cadence_looks import description_verify as verify
from joulewise.cadence_looks.custody_pins import SCHEMA as PIN_SCHEMA, offload_manifest_bytes_sha256

from . import frozen_suite

frozen = frozen_suite.frozen_module("test_desc_looks_acceptance")
rl190 = frozen_suite.frozen_module("test_desc_looks_rl190")
ROOT = frozen_suite.ROOT
INST = "lm-inst-01"
MISMATCH = {"value": None, "reason": "interval_ledger_mismatch"}
# kept and dropped per frozen module: a change in either is a change of what this build is judged against.
SELECTION = {"test_desc_looks_acceptance": (2322, 1075), "test_desc_looks_v22": (11323, 1980),
             "test_desc_looks_rl190": (174, 13), "test_desc_looks_rl192b": (9, 22), "test_desc_looks_rl193": (36, 1)}


class Scratch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()


class Inventory(Scratch):
    def test_dependency_digests_are_current(self):
        stale = {path for path, digest in reader.EXECUTABLE_DEPENDENCIES.items()
                 if sha256((ROOT / path).read_bytes()).hexdigest() != digest}
        self.assertFalse(stale, "refresh EXECUTABLE_DEPENDENCIES in joulewise/cadence_looks/description.py")
        self.assertEqual(sha256((ROOT / reader.STEP3_PATH).read_bytes()).hexdigest(), reader.STEP3_SHA256)
        self.assertEqual(sha256((ROOT / reader.PIN_PATHS["manifest_schema"]).read_bytes()).hexdigest(),
                         reader.V2_SCHEMA_WITH_INPUTS)

    def test_worker_imports_only_pinned_code(self):
        # Import what a stage imports, lazily loaded pieces included, in a fresh interpreter.
        program = ("import json, sys\nsys.path.insert(0, sys.argv[1])\n"
                   "from joulewise.cadence_looks import description_worker, description as d\n"
                   "from joulewise.cadence_looks import description_verify, description_inputs, custody_pins\n"
                   "d._typed_items()\n"
                   "print(json.dumps(sorted(d.loaded_code() - {*d.EXECUTABLE_DEPENDENCIES, *d.PIN_PATHS.values()})))\n")
        result = subprocess.run([sys.executable, "-B", "-c", program, str(ROOT)], capture_output=True, cwd=self.base,
                                env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        self.assertEqual((result.returncode, json.loads(result.stdout or b"null")), (0, []), result.stderr)

    def test_frozen_selection_is_the_recorded_one(self):
        for module, expected in SELECTION.items():
            kept, dropped = frozen_suite.cases(module)
            with self.subTest(module=module):
                self.assertEqual((sum(map(len, kept.values())), len(dropped)), expected)


class HostLiteral(Scratch):
    """RL-184 section 1.1's five vectors, through the CLI this checkout has."""

    def host_id(self, tokens):
        probe = self.base / "device"
        frozen.put(probe / "sitecustomize.py", rl190.HARDWARE.encode())
        with rl190.device(rl190.HOSTNAME, tokens):
            env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(probe), str(ROOT))))
            return subprocess.run([sys.executable, "-B", str(ROOT / "scripts/cadence_description_run.py"), "host-id"],
                                  cwd=self.base, env=env, capture_output=True, check=False)

    def test_one_uuid_in_either_case_prints_the_literal(self):
        for tokens in ((rl190.UUID,), (rl190.UUID.swapcase(),), (rl190.UUID, rl190.UUID)):
            with self.subTest(tokens=tokens):
                result = self.host_id(tokens)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, (rl190.HOST + "\n").encode(), b""))

    def test_no_malformed_or_two_values_print_nothing(self):
        for tokens in ((), ("not-a-uuid",), (rl190.UUID, rl190.OTHER_UUID)):
            with self.subTest(tokens=tokens):
                result = self.host_id(tokens)
                self.assertEqual((result.returncode, result.stdout), (2, b""))


class EditedWorld(frozen.World):
    """A frozen World whose operational files are edited before its ledger row hashes them."""
    edit = staticmethod(lambda world, refs: None)
    row_edit = staticmethod(lambda world: None)

    def leg(self, *args):
        refs = super().leg(*args)
        type(self).edit(self, refs)
        return refs

    def save_row(self):
        type(self).row_edit(self)
        return super().save_row()


def world(base, *, edit=None, row_edit=None):
    kind = type("Edited", (EditedWorld,), {})
    if edit:
        kind.edit = staticmethod(edit)
    if row_edit:
        kind.row_edit = staticmethod(row_edit)
    return kind(base / "world", INST)


def census(w, stage="stage1"):
    return reader.census(reader.Snapshot(w.repo, INST, stage))


class Stage1(Scratch):
    def test_n4_6_receipt_without_span_id_refuses_by_name(self):
        def strip(w, refs):
            if refs["key"] == "f2-inst-02/L001":
                receipt = frozen.read(w.repo / refs["receipt"])
                del receipt["span_id"]
                frozen.put(w.repo / refs["receipt"], receipt)
        w = world(self.base, edit=strip)
        with self.assertRaisesRegex(reader.Refusal, r"ops/span-f2-inst-02-L001/runner_receipt\.json.*RL-200a"):
            census(w)

    def test_rl200a_span_id_source_is_pluggable(self):
        def strip(w, refs):
            receipt = frozen.read(w.repo / refs["receipt"])
            del receipt["span_id"]
            frozen.put(w.repo / refs["receipt"], receipt)
        w = world(self.base, edit=strip)

        def from_issue(snapshot, references, receipt):      # a stand-in for the unruled issued-item match
            return snapshot.source(references["issue"])["span_id"]
        sources = (reader.SPAN_ID_SOURCES[0], ("issued_item", from_issue))
        with mock.patch.object(reader, "SPAN_ID_SOURCES", sources):
            document, qualified = census(w)
        self.assertEqual(document["counts"], {"n_legs": len(w.good)})
        self.assertEqual({detail[-1]["span_id_source"] for detail in qualified.values()}, {"issued_item"})

    def wall(self, budget_delta, wall_delta, flag):
        def planner(w, refs):
            if refs["key"] != "f2-inst-02/L001":
                return
            op = frozen.read(w.repo / refs["leg_record"])
            ceiling = frozen.read(w.repo / "kits/f2-inst-02.json")["span_template"]["leg_budget_s"]
            op.update(leg_budget_s=ceiling + budget_delta, wall_s=ceiling + wall_delta, over_time_budget=flag)
            frozen.put(w.repo / refs["leg_record"], op)
        return world(self.base, edit=planner)

    def test_n4_5_wall_is_judged_against_the_legs_own_planner_budget(self):
        # A real leg carries its planner budget, under the kit's ceiling. Over that budget and under the ceiling
        # is over_time_budget true; the kit ceiling is not the comparison.
        document, _ = census(self.wall(-300, -100, True))
        row = document["positions"]["f2-inst-02/L001"]
        self.assertEqual((row["disposition"], row["over_time_budget"]), ("qualified", True))

    def test_n4_5_wrong_flag_or_budget_over_the_ceiling_refuses(self):
        for label, arguments in (("flag", (-300, -100, False)), ("ceiling", (1, 0, False))):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                self.base = Path(base).resolve()
                with self.assertRaises(reader.Refusal):
                    census(self.wall(*arguments))

    def test_n4_10_root_aliases_refuse(self):
        def case_variant(w):
            w.row["custody_root"] = str(w.base / "PRIVATE")

        def linked_into_book(w):
            target = w.repo / "public" / "inside"
            target.mkdir(exist_ok=True)
            link = w.base / "alias"
            if not link.exists():
                link.symlink_to(target)
            w.row["custody_root"] = str(link)

        def inside_book(w):
            target = w.repo / "public" / "custody"
            (target / INST).mkdir(parents=True, exist_ok=True)
            w.row["custody_root"] = str(target)
        for label, mutate in (("case", case_variant), ("symlink", linked_into_book), ("inside", inside_book)):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                w = world(Path(base).resolve(), row_edit=mutate)
                with self.assertRaises((reader.Refusal, OSError)):
                    reader.Snapshot(w.repo, INST, "stage1")

    def test_census_matches_the_committed_stage1_schema_shape(self):
        document, _ = census(world(self.base))
        schema = json.loads((ROOT / reader.PIN_PATHS["stage1_schema"]).read_bytes())
        self.assertEqual(set(document), set(schema["required"]))
        member = schema["$defs"]["position"]["oneOf"][0]
        dropped = schema["$defs"]["position"]["oneOf"][1]
        for key, row in document["positions"].items():
            shape = dropped if row["disposition"].startswith("dropped:") else member
            with self.subTest(key=key):
                self.assertEqual(set(row), set(shape["required"]))
                self.assertLessEqual(set(row), set(shape["properties"]))


def one_leg(folder):
    leg = frozen.TraceLeg(folder)
    return leg


def report(leg, *, pinned=False):
    """The four tables of one invented leg; ``pinned`` scores it as a manifest with RL-194 input pins would."""
    signal = leg.signal()
    if pinned:
        signal = prints.Signals(leg.meta, signal.paths, lambda: None, frozen.fixture_step3(), has_input_pins=True)
    return frozen.print_one(signal, INST)


class Stage2Ledger(Scratch):
    """RL-194b and the audit-2 findings on PR #868: the ledger bounds the recording from above."""

    def test_nominal_slots_without_a_recording_are_coverage_and_the_look_goes_on(self):
        leg = one_leg(self.base)
        ledger = list(leg.meta["meter_times"])
        leg.omit("dc_in", [float(t) for t in range(100, 107)])       # 593 of the hold's 600 recorded
        leg.meta["meter_times"] = ledger                              # the ledger still lists all 600
        leg.meta["meter_counts"]["decoded"] = len(ledger)
        tables = report(leg)
        self.assertEqual(tables["hold"]["dc_in"]["mean_w"], {"value": None, "reason": "coverage"})
        self.assertIsInstance(tables["hold"]["gpu_rail"]["mean_w"], float)
        self.assertIsInstance(tables["turn"]["energy_j"]["rail_sum"], float)

    def test_under_pins_a_recorded_stamp_the_ledger_omits_nulls_the_leg_whatever_its_flags(self):
        for label, flags in (("clean", {}), ("contaminated", {"meter_clean": False}),
                             ("absent", {"meter_present": False}),
                             ("bad_count", {"meter_counts": {"decoded": 1, "bad": 3, "usb_errors": 0}})):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                leg = one_leg(Path(base))
                leg.meta["meter_times"] = [t for t in leg.meta["meter_times"] if t != 300]
                leg.meta.update(flags)
                self.assertEqual(report(leg, pinned=True), dict.fromkeys(("hold", "turn", "gain", "edges"), MISMATCH))

    def test_under_pins_a_matching_contaminated_stream_keeps_its_stream_refusal(self):
        leg = one_leg(self.base)
        leg.meta["meter_clean"] = False
        tables = report(leg, pinned=True)
        self.assertEqual(tables["hold"]["dc_in"]["mean_w"], {"value": None, "reason": "meter_contaminated"})
        self.assertIsInstance(tables["hold"]["gpu_rail"]["mean_w"], float)

    def test_without_pins_an_absent_or_contaminated_stream_is_not_opened(self):
        for flags, reason in (({"meter_present": False}, "meter_absent"), ({"meter_clean": False}, "meter_contaminated")):
            with self.subTest(reason), tempfile.TemporaryDirectory() as base:
                leg = one_leg(Path(base))
                leg.meta.update(flags)
                signal = leg.signal()
                signal.paths = dict(signal.paths, **{"dc_points.csv": Path(base) / "never-opened.csv"})
                tables = frozen.print_one(signal, INST)
                self.assertEqual(tables["hold"]["dc_in"]["mean_w"], {"value": None, "reason": reason})
                self.assertIsInstance(tables["hold"]["gpu_rail"]["mean_w"], float)

    def test_a_recorded_rail_interval_the_ledger_omits_nulls_the_leg(self):
        leg = one_leg(self.base)
        leg.meta["rail_intervals"] = [row for row in leg.meta["rail_intervals"] if row[0] != 300]
        self.assertEqual(report(leg), dict.fromkeys(("hold", "turn", "gain", "edges"), MISMATCH))

    def test_under_pins_the_recovery_grid_starts_at_the_recorded_first_stamp_even_when_dc_is_contaminated(self):
        prints_by_flag = {}
        for clean in (True, False):
            with tempfile.TemporaryDirectory() as base:
                leg = one_leg(Path(base))
                ledger = list(leg.meta["meter_times"])
                leg.omit("dc_in", [float(t) for t in range(-20, -10)])     # the recording starts at -10 s
                leg.meta["meter_times"] = ledger                           # the ledger still starts at -20 s
                leg.meta["meter_counts"]["decoded"] = len(ledger)
                leg.meta["meter_clean"] = clean
                prints_by_flag[clean] = report(leg, pinned=True)["edges"]["recovery_s"]
        for channel in ("gpu_rail", "rail_sum"):
            self.assertEqual(prints_by_flag[True][channel], {"value": None, "reason": "under", "bound_s": 19.0})
            self.assertEqual(prints_by_flag[False][channel], prints_by_flag[True][channel])

    def test_a_root_prints_correctly_rounded(self):
        from fractions import Fraction
        import math
        self.assertEqual(float(prints.Root(Fraction(0))), 0.0)
        self.assertEqual(float(prints.Root(Fraction(9, 4))), 1.5)
        for squared in (Fraction(2), Fraction(1, 3), Fraction(10 ** 40 + 1, 7), Fraction(3, 10 ** 30)):
            root = float(prints.Root(squared))
            below, above = (Fraction(math.nextafter(root, direction)) for direction in (0.0, math.inf))
            # The printed double is the nearest one: both neighbours' midpoints bracket the exact root.
            self.assertLess(((below + Fraction(root)) / 2) ** 2, squared)
            self.assertGreater(((above + Fraction(root)) / 2) ** 2, squared)


class MainBook(frozen.Book):
    """The frozen fixture book, except that `public/` is committed, as main commits lm-interim-01's report."""

    def tree(self, path):
        entries = []
        for child in path.iterdir():
            if child.name == ".git":
                continue
            if child.is_dir():
                mode, key, oid = "40000", child.name + "/", self.tree(child)
            else:
                mode, key, oid = "100644", child.name, self.obj("blob", child.read_bytes())
            entries.append((key, f"{mode} {child.name}".encode() + b"\0" + bytes.fromhex(oid)))
        return self.obj("tree", b"".join(data for _, data in sorted(entries)))


class ControlsContract(Scratch):
    """RL-197: lm-ctl-01 reads the instrument manifest, its restricted schema, the committed stage-1 artifact and
    the custody files hold.json and edges.json. Main's own consumer code is run on what this executor writes."""

    def outputs(self, ledger_edit=None):
        from joulewise.cadence_looks import controls_manifest as controls

        w = world(self.base)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        document, qualified = reader.census(snapshot)
        sources = reader.verify_gates(snapshot, qualified)
        if ledger_edit:
            key = sorted(qualified)[0]
            support = sources[key]["support.json"]
            meta = frozen.read(support)
            ledger_edit(meta)
            frozen.put(support, meta)
        tables = reader.score(snapshot, sources, qualified, lambda: None)
        manifest, schema_path = w.man.read_bytes(), reader.PIN_PATHS["restricted_schema"]
        schema = (w.repo / schema_path).read_bytes()
        pin = {"commit": w.reg, "path": schema_path, "sha256": frozen.sha(schema)}
        instrument, channels, _ = controls._instrument_schema(
            {"instrument_manifest": manifest, "instrument_floor_schema": schema}, {w.reg: {schema_path: schema}}, pin)
        stage1 = reader.canonical(document)
        event = {"look_id": INST, "kind": "stage1", "status": "committed", "revision": w.reg,
                 "stage1_sha256": frozen.sha(stage1), "manifest_sha256": frozen.sha(manifest),
                 "n_legs": document["counts"]["n_legs"]}
        members = controls._instrument_members({w.reg: {"instrument_stage1": stage1}}, [event],
                                               {"ledger_commit": w.reg, "stage1_sha256": frozen.sha(stage1)},
                                               instrument, frozen.sha(manifest))
        vocabulary = json.loads((ROOT / "docs/process/cadence/looks/lm-ctl-01.hold-reasons.v1.json").read_bytes())
        return controls, tables, members, channels, vocabulary, set(qualified)

    def test_hold_and_edges_are_what_controls_manifest_consumes(self):
        controls, tables, members, channels, vocabulary, qualified = self.outputs()
        self.assertEqual(set(members), qualified)
        pool = controls._hold_pool(reader.canonical(tables["hold"]), members, channels,
                                   frozenset(vocabulary["leaf_reasons"]),
                                   whole_reasons=frozenset(vocabulary["whole_member_reasons"]))
        self.assertTrue(pool)
        # controls_run._operands: edges carries the hold's keys, each an object.
        self.assertEqual(tables["edges"].keys(), tables["hold"].keys())
        self.assertTrue(all(type(row) is dict for row in tables["edges"].values()))

    def test_a_mismatched_leg_is_the_whole_member_form_controls_accepts(self):
        def omit(meta):
            meta["rail_intervals"] = [row for row in meta["rail_intervals"] if row[0] != 300]
        controls, tables, members, channels, vocabulary, _ = self.outputs(omit)
        self.assertIn(MISMATCH, tables["hold"].values())
        self.assertEqual(reader.interval_ledger_mismatches(tables), 1)
        controls._hold_pool(reader.canonical(tables["hold"]), members, channels, frozenset(vocabulary["leaf_reasons"]),
                            whole_reasons=frozenset(vocabulary["whole_member_reasons"]))

    def test_rl202_hold_reasons_are_the_closed_list_ctl_pins_and_the_writer_fails_closed(self):
        vocabulary = json.loads((ROOT / "docs/process/cadence/looks/lm-ctl-01.hold-reasons.v1.json").read_bytes())
        self.assertEqual(prints.HOLD_LEAF_REASONS, set(vocabulary["leaf_reasons"]))
        self.assertEqual({prints.INTERVAL_LEDGER_MISMATCH}, set(vocabulary["whole_member_reasons"]))
        signal = one_leg(self.base).signal()
        admitted = signal._interval_refusal
        with mock.patch.object(signal, "_interval_refusal", side_effect=lambda channel, a, b, support: (
                "an_unlisted_reason" if (channel, a, b) == ("gpu_rail", 0, 600) else admitted(channel, a, b, support))):
            with self.assertRaisesRegex(reader.Refusal, "closed list"):
                frozen.print_one(signal, INST)

    def test_every_hold_reason_is_in_the_ctl_vocabulary(self):
        vocabulary = json.loads((ROOT / "docs/process/cadence/looks/lm-ctl-01.hold-reasons.v1.json").read_bytes())
        leg = one_leg(self.base)
        leg.meta["rail_manifest"] = list(reversed(leg.meta["rail_manifest"]))      # rail_manifest on the sum
        leg.meta["meter_clean"] = False                                           # meter_contaminated on DC-in
        leg.omit("gpu_power", [float(t) for t in range(0, 600, 2)])               # coverage, then fewer_than_two
        hold = report(leg)["hold"]
        found = set()
        for channel in prints.CHANNELS:
            for field in ("mean_w", "sd10_w", "sd40_w", "sd128_w", "drift_w_per_600s"):
                if isinstance(hold[channel][field], dict):
                    found.add(hold[channel][field]["reason"])
            for reasons in hold[channel].get("drop_reasons", {}).values():
                found.update(reasons)
        self.assertLessEqual({"rail_manifest", "meter_contaminated", "coverage", "fewer_than_two"}, found)
        self.assertLessEqual(found, set(vocabulary["leaf_reasons"]))


class PinnedWorld(frozen.World):
    """The frozen World re-registered under RL-194: every span's files, operational and scoring, are pinned from an
    invented offload manifest whose digest an invented Check item names; the copy holds exactly those files."""
    PINS = "inputs/lm-inst-01.pins.json"
    tamper = staticmethod(lambda world, document: None)
    printed_digest = staticmethod(lambda span: span["offload_manifest_sha256"])

    def leg(self, kit, pos, *rest):
        refs = super().leg(kit, pos, *rest)
        key = refs["key"]
        leg_id = key.split("/")[1]
        span = self.repo / refs["receipt"]
        target = self.copy / span.parent.name
        (target / "legs").mkdir(parents=True)
        (self.copy / key).rename(target / "legs" / leg_id)
        for path in span.parent.rglob("*.json"):
            frozen.put(target / path.relative_to(span.parent), path.read_bytes())
        if not any((self.copy / key.split("/")[0]).iterdir()):
            (self.copy / key.split("/")[0]).rmdir()
        return refs

    def named(self, name, rel, doc):
        if name == "roster":
            self.register_pins()
        return super().named(name, rel, doc)

    def register_pins(self):
        spans = []
        for number, folder in enumerate(sorted(path for path in self.copy.iterdir()), start=1):
            receipt = frozen.read(folder / "runner_receipt.json")
            files = [{"path": path.relative_to(folder).as_posix(), "sha256": frozen.sha(path.read_bytes()),
                      "size": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()]
            span = {"span_id": folder.name, "runner_commit": receipt["runner_pin"], "close_item": 2 * number - 1,
                    "check_item": 2 * number, "files": files}
            span["offload_manifest_sha256"] = offload_manifest_bytes_sha256(span)
            spans.append(span)
        document = {"schema": PIN_SCHEMA, "spans": spans}
        type(self).tamper(self, document)
        checks = [f"{span['check_item']}. **Invented Check of {span['span_id']}.** offload manifest sha256 "
                  f"{type(self).printed_digest(span)}\n\n{span['close_item']}. **Invented close of {span['span_id']}.**\n"
                  for span in document["spans"]]
        pins = frozen.wire(document)
        frozen.put(self.repo / self.PINS, pins)
        state = self.repo / "RUN_STATE.md"
        state.write_bytes(state.read_bytes() + "\n".join(reversed(checks)).encode())
        manifest = frozen.read(self.man)
        manifest["inputs"] = {"pins": {"path": self.PINS, "sha256": frozen.sha(pins)}}
        schema = reader.PIN_PATHS["manifest_schema"]
        frozen.put(self.repo / schema, (ROOT / schema).read_bytes())
        manifest["code_pins"]["manifest_schema"]["sha256"] = frozen.sha((ROOT / schema).read_bytes())
        frozen.put(self.man, manifest)
        self.reg = self.book.seal("invented final registration with RL-194 input pins")


def pinned(base, **seams):
    kind = type("Pinned", (PinnedWorld,), {name: staticmethod(seam) for name, seam in seams.items()})
    return kind(base / "world", INST)


class PinnedInputs(Scratch):
    """RL-194 conditions 1 to 3, RL-194a section 1 and RL-194b, on a book whose manifest pins its inputs."""

    def test_pinned_census_scores_and_counts_mismatches(self):
        w = pinned(self.base)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        self.assertEqual(len(snapshot.input_spans), len(w.records))
        document, qualified = reader.census(snapshot)
        self.assertEqual(document["counts"], {"n_legs": len(w.good)})
        sources = reader.verify_gates(snapshot, qualified)
        tables = reader.score(snapshot, sources, qualified, lambda: None)
        self.assertEqual(set(tables["hold"]), set(w.good))
        self.assertTrue(all(type(row["gpu_rail"]["mean_w"]) is float for row in tables["hold"].values()))
        self.assertEqual(reader.interval_ledger_mismatches(tables), 0)

    def test_a_changed_stream_fails_the_hash_only_verifier_before_the_census(self):
        w = pinned(self.base)
        key = sorted(w.good)[0]
        stream = w.copy / ("span-" + key.replace("/", "-")) / "legs" / key.split("/")[1] / "dc_points.csv"
        stream.write_bytes(stream.read_bytes() + b"9999,1\n")
        with mock.patch.object(reader, "census", side_effect=AssertionError("census ran")):
            with self.assertRaises(verify.PinRefusal):
                reader.Snapshot(w.repo, INST, "stage1")

    def test_a_stream_changed_after_the_verifier_refuses_at_its_stage2_open(self):
        w = pinned(self.base)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        document, qualified = reader.census(snapshot)
        sources = reader.verify_gates(snapshot, qualified)
        stream = sources[sorted(qualified)[0]]["power_trace.csv"]
        stream.write_bytes(stream.read_bytes().replace(b"powermetrics", b"powermetricz", 1))
        with self.assertRaises(verify.PinRefusal):
            reader.score(snapshot, sources, qualified, lambda: None)

    def test_an_operational_file_passes_its_pin_before_it_is_decoded(self):
        def wrong_pin(world, document):
            span = document["spans"][0]
            next(item for item in span["files"] if item["path"] == "runner_receipt.json")["sha256"] = "0" * 64
            span["offload_manifest_sha256"] = offload_manifest_bytes_sha256(span)
            world.unpinned = f"ops/{span['span_id']}/runner_receipt.json"
        w = pinned(self.base, tamper=wrong_pin)

        def agree(root, raw):       # past the verifier, stage 1 still checks the bytes it is about to parse
            return frozen.wire({"status": "pass", "digests": {
                name: {"pinned_sha256": entry["sha256"], "observed_sha256": entry["sha256"]}
                for name, entry in verify.inventory(json.loads(raw)).items()}})
        with mock.patch.object(verify, "run_verifier", side_effect=agree):
            snapshot = reader.Snapshot(w.repo, INST, "stage1")
        decoded, real = [], reader.decode

        def spy(payload, **options):
            decoded.append(payload)
            return real(payload, **options)
        with mock.patch.object(reader, "decode", side_effect=spy):
            with self.assertRaisesRegex(reader.Refusal, "Check-time pin"):
                reader.census(snapshot)
        self.assertNotIn((w.repo / w.unpinned).read_bytes(), decoded)

    def test_pins_must_chain_to_a_public_check_item(self):
        with self.subTest("chained"):
            reader.Snapshot(pinned(self.base / "a").repo, INST, "stage1")
        with self.subTest("another digest in the Check item"):
            w = pinned(self.base / "b", printed_digest=lambda span: "f" * 64)
            with self.assertRaisesRegex(reader.Refusal, "Check items"):
                reader.Snapshot(w.repo, INST, "stage1")


def schema_errors(value, schema, definitions, at="$"):
    """Problems of ``value`` under the JSON Schema keywords the three lm-inst-01 schemas use. Hosted CI has no
    jsonschema, so the committed schemas are applied by this small reader; where jsonschema is installed the
    tests below also require it to agree."""
    if "$ref" in schema:
        return schema_errors(value, definitions[schema["$ref"].removeprefix("#/$defs/")], definitions, at)
    problems = []
    if "oneOf" in schema:
        passing = sum(not schema_errors(value, branch, definitions, at) for branch in schema["oneOf"])
        if passing != 1:
            problems.append(f"{at}: {passing} oneOf branches match")
    if "if" in schema:
        branch = "then" if not schema_errors(value, schema["if"], definitions, at) else "else"
        problems += schema_errors(value, schema.get(branch, {}), definitions, at)
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
    kind = schema.get("type")
    if kind in kinds and type(value) is not kinds[kind]:
        return problems + [f"{at}: not {kind}"]
    if kind == "integer" and type(value) is not int or kind == "number" and type(value) not in (int, float):
        return problems + [f"{at}: not {kind}"]
    if "const" in schema and (value != schema["const"] or type(value) is bool) and value is not schema["const"]:
        problems.append(f"{at}: not the constant")
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{at}: outside the enum")
    if type(value) in (int, float):
        if value < schema.get("minimum", value) or value > schema.get("maximum", value) \
                or "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            problems.append(f"{at}: out of range")
    if type(value) is str:
        import re
        if len(value) < schema.get("minLength", 0) or "pattern" in schema and not re.search(schema["pattern"], value):
            problems.append(f"{at}: string form")
    if type(value) is list:
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            problems.append(f"{at}: item count")
        if schema.get("uniqueItems") and len({json.dumps(item, sort_keys=True) for item in value}) != len(value):
            problems.append(f"{at}: repeated item")
        for index, item in enumerate(value):
            problems += schema_errors(item, schema.get("items", {}), definitions, f"{at}[{index}]")
    if type(value) is dict:
        import re
        problems += [f"{at}: missing {name}" for name in schema.get("required", ()) if name not in value]
        for name, item in value.items():
            rules = [rule for pattern, rule in schema.get("patternProperties", {}).items() if re.search(pattern, name)]
            if name in schema.get("properties", {}):
                rules.append(schema["properties"][name])
            if not rules and schema.get("additionalProperties", True) is False:
                problems.append(f"{at}: unexpected member {name}")
            if not rules and isinstance(schema.get("additionalProperties"), dict):
                rules.append(schema["additionalProperties"])
            if "propertyNames" in schema:
                problems += schema_errors(name, schema["propertyNames"], definitions, f"{at}.<{name}>")
            for rule in rules:
                problems += schema_errors(item, rule, definitions, f"{at}.{name}")
    return problems


class Schemas(Scratch):
    """Stage 1, the public record and the four custody tables against PR #868's committed schemas."""

    def check(self, role, document, *, valid=True):
        schema = json.loads((ROOT / reader.PIN_PATHS[role]).read_bytes())
        problems = schema_errors(document, schema, schema.get("$defs", {}))
        self.assertEqual(not problems, valid, problems[:5])
        try:
            from jsonschema.validators import validator_for
        except ImportError:
            return
        self.assertEqual(validator_for(schema)(schema).is_valid(document), valid, "this reader and jsonschema differ")

    def tables(self, ledger_edit=None):
        w = world(self.base)
        snapshot = reader.Snapshot(w.repo, INST, "stage1")
        document, qualified = reader.census(snapshot)
        sources = reader.verify_gates(snapshot, qualified)
        for key in sorted(qualified)[:1] if ledger_edit else ():
            meta = frozen.read(sources[key]["support.json"])
            ledger_edit(meta)
            frozen.put(sources[key]["support.json"], meta)
        return document, reader.score(snapshot, sources, qualified, lambda: None)

    def restricted(self, tables):
        return {f"{name}.json": table for name, table in tables.items()}

    def test_clean_run_fits_all_three_schemas(self):
        document, tables = self.tables()
        self.check("stage1_schema", document)
        self.check("restricted_schema", self.restricted(tables))
        public = dict(look_id=INST, commit="a" * 40, manifest_sha256="b" * 64, stage1_sha256="c" * 64,
                      **document["counts"])
        self.check("output_schema", public)
        self.check("output_schema", dict(public, n_interval_ledger_mismatch=0))
        self.check("output_schema", dict(public, n_legs=True), valid=False)
        self.check("stage1_schema", dict(document, extra=1), valid=False)

    def test_nulls_and_the_mismatch_form_fit_the_restricted_schema(self):
        def degrade(meta):
            meta["rail_manifest"] = list(reversed(meta["rail_manifest"]))
            meta["meter_clean"] = False
            meta["sidecar_times"] = [t for t in meta["sidecar_times"] if not 40 <= t < 44]
        _, tables = self.tables(degrade)
        self.check("restricted_schema", self.restricted(tables))
        with tempfile.TemporaryDirectory() as base:
            self.base = Path(base).resolve()
            _, tables = self.tables(lambda meta: meta.update(
                rail_intervals=[row for row in meta["rail_intervals"] if row[0] != 300]))
        self.assertIn(MISMATCH, tables["hold"].values())
        self.check("restricted_schema", self.restricted(tables))


class NativeRows(Scratch):
    """What the bundle writer really puts in power_trace.csv, which the fixture's rows do not show (found by the
    independent review of this build): its own column order, and bounds derived in binary64."""

    def rewrite(self, leg, columns=None, edit=None):
        rows = leg.rows[frozen.RAIL_FILE]
        if edit:
            rows = [edit(dict(row)) for row in rows]
        columns = columns or list(rows[0])
        leg.rows[frozen.RAIL_FILE] = [{name: row[name] for name in columns} for row in rows]

    def test_the_bundle_writers_column_order_is_read_by_name(self):
        plain = report(one_leg(self.base / "a"))
        leg = one_leg(self.base / "b")
        self.rewrite(leg, ["timestamp_s", "power_w", "source", "rail", "interval_start_s", "interval_end_s"])
        self.assertEqual(report(leg), plain)

    def test_float_dust_overlap_between_neighbours_is_integrated_not_refused(self):
        leg = one_leg(self.base)

        def early(row):
            if row["source"] == "powermetrics" and float(row["interval_start_s"]) == 300:
                row["interval_start_s"] = "299.9999996"
            return row
        self.rewrite(leg, edit=early)
        leg.meta["rail_intervals"] = [[299.9999996, 301] if row[0] == 300 else row for row in leg.meta["rail_intervals"]]
        self.assertIsInstance(report(leg)["hold"]["gpu_rail"]["mean_w"], float)

    def test_a_malformed_row_of_a_rail_no_print_reads_judges_nothing(self):
        plain = report(one_leg(self.base / "a"))
        leg = one_leg(self.base / "b")
        leg.rows[frozen.RAIL_FILE].append(dict(leg.rows[frozen.RAIL_FILE][0], rail="dram_power",
                                               interval_start_s="5", interval_end_s="4", timestamp_s="9"))
        self.assertEqual(report(leg), plain)

    def test_a_sensor_record_without_fans_is_an_incomplete_fan_reading(self):
        leg = one_leg(self.base)
        for record in leg.meta["sensors"]:
            del record["fan_keys"]
        self.assertEqual(report(leg)["gain"]["mean_fan_rpm"], {"value": None, "reason": "no_complete_fan_reading"})

    def test_recovery_without_a_threshold_prints_the_holds_own_reason(self):
        leg = one_leg(self.base)
        leg.meta["rail_manifest"] = list(reversed(leg.meta["rail_manifest"]))
        leg.meta["meter_present"] = False
        recovery = report(leg)["edges"]["recovery_s"]
        self.assertEqual(recovery["rail_sum"], {"value": None, "reason": "rail_manifest"})
        self.assertEqual(recovery["dc_in"], {"value": None, "reason": "meter_absent"})
        gpu = recovery["gpu_rail"]              # its hold is defined, so its search ran
        self.assertTrue(type(gpu) is float or gpu["reason"] in ("under", "not returned"), gpu)

    def test_cross_is_exact_for_a_float_threshold(self):
        from fractions import Fraction
        signal = one_leg(self.base).signal()
        self.assertEqual(signal._cross_ns("dc_in", 602 * 10 ** 9, 606 * 10 ** 9, 40.1),
                         signal._cross_ns("dc_in", 602 * 10 ** 9, 606 * 10 ** 9, Fraction(401, 10)))


class Boundary(Scratch):
    """The process boundary beyond what the frozen suite asserts."""

    def test_n4_6_the_cli_refusal_names_the_span_and_the_ruling(self):
        def strip(w, refs):
            if refs["key"] == "f2-inst-02/L001":
                receipt = frozen.read(w.repo / refs["receipt"])
                del receipt["span_id"]
                frozen.put(w.repo / refs["receipt"], receipt)
        w = world(self.base, edit=strip)
        code, out, err, events = frozen.invoke(w, "stage1")
        self.assertEqual((code, out), (2, b""))
        self.assertIn(b"ops/span-f2-inst-02-L001/runner_receipt.json", err)
        self.assertIn(b"RL-200a", err)
        self.assertFalse([event for event in events if event[0] in ("open", "write")], events)

    def test_help_is_not_a_refusal(self):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/cadence_description_run.py"), "--help"],
                                capture_output=True, cwd=self.base)
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"stage2", result.stdout)

    def test_a_ledger_mismatch_publishes_its_count_with_or_without_pins(self):
        from joulewise.cadence_looks import description_worker as worker
        expected = dict(look_id=INST, commit="a" * 40, manifest_sha256="b" * 64, stage1_sha256="c" * 64, n_legs=2)

        class Snapshot:
            validate_public = reader.Snapshot.validate_public
        for pins, mismatched, fields in ((None, 0, 5), (None, 1, 6), ({}, 0, 6), ({}, 1, 6)):
            snapshot = Snapshot()
            snapshot.input_files = pins
            tables = {"hold": {"f2-inst-02/L001": MISMATCH if mismatched else {"gpu_rail": {}}, "f2-inst-03/L002": {}}}
            record = json.loads(worker._final_public(snapshot, expected, reader.canonical(expected), tables))
            with self.subTest(pins=pins is not None, mismatched=mismatched):
                self.assertEqual(len(record), fields)
                self.assertEqual(record.get(reader.INTERVAL_LEDGER_COUNT, 0), mismatched)

    def test_the_ledgers_terminal_words_spend_the_look(self):
        self.assertLessEqual({"run", "frozen", "completed", "failed"}, reader.FINISHED)

        def spent_then_restored(w):
            if getattr(w, "restored", False):
                return
            w.restored = True
            row = dict(w.row)
            w.row = dict(row, status="run")
            frozen.World.save_row(w)
            w.book.seal("invented terminal row")
            w.row = row
        w = world(self.base, row_edit=spent_then_restored)
        with self.assertRaisesRegex(reader.Refusal, "spent"):
            reader.Snapshot(w.repo, INST, "stage1")


class NativeLayout(Scratch):
    """The production ledger layout end to end through stage 1's gates: ledger under docs/process/cadence/looks,
    manifest and kits under the audit evidence path, and freeze 2 taken from lm-interim-01's own committed record."""

    def native(self, twin):
        w = world(self.base)
        root = self.base / "native"
        book = MainBook(root)
        looks = reader.CONTROL

        def path(name):
            if name.startswith("manifests/"):
                return f"{reader.CAMPAIGN}/looks/{Path(name).stem}.manifest.json"
            return f"{reader.CAMPAIGN}/{name}" if name.startswith("kits/") else name

        def project(commit):
            names = subprocess.check_output(["git", "-C", str(w.repo), "ls-tree", "-rz", "--name-only", commit])
            for name in filter(None, names.decode().split("\0")):
                if name != "LOOKS.json":
                    frozen.put(root / path(name), (w.repo / name).read_bytes())
        project(w.reg)
        registration = book.seal("invented native registration")
        project(w.receipts)
        receipts = book.seal("invented native receipts")
        project(w.book.head)
        for name in ("authority/copy.json", "roster.json"):
            frozen.put(root / name, dict(frozen.read(root / name), receipt_commit=receipts))
        schema = frozen.wire({"type": "object"})
        frozen.put(root / looks / "lm-interim-01.output.schema.json", schema)
        manifest = frozen.wire({"look_id": "lm-interim-01", "status": "committed", "outputs": {"schema": {
            "path": f"{looks}/lm-interim-01.output.schema.json", "sha256": frozen.sha(schema)}}})
        frozen.put(root / looks / "lm-interim-01.json", manifest)
        coefficients, stage1 = frozen.sha(b"invented coefficients"), frozen.sha(b"invented interim stage 1")
        report = frozen.wire(dict(look_id="lm-interim-01", manifest_sha256=frozen.sha(manifest), commit=registration,
                                  stage1_sha256=stage1, coefficients_sha256=coefficients, twin_agrees=twin,
                                  stage2_error="no"))
        frozen.put(root / "public/lm-interim-01/PUBLIC.json", report)
        (root / "public" / INST).mkdir()
        interim = dict(look_id="lm-interim-01", status="run", manifest_path=f"{looks}/lm-interim-01.json",
                       sha256=frozen.sha(manifest), stage1_sha256=stage1, output_sha256=frozen.sha(report),
                       coefficients_sha256=coefficients, public_root="public")
        row = dict(w.row, manifest_path=path(w.row["manifest_path"]), registration_commit=registration,
                   input_hashes={path(name): frozen.sha((root / path(name)).read_bytes())
                                 for name in w.row["input_hashes"]})
        frozen.put(root / looks / "LOOKS.json", {"schema": reader.LEDGER_SCHEMA, "looks": [interim, row]})
        book.seal("invented native admission")
        return w, reader.Snapshot(root, INST, "stage1")

    def test_stage1_gates_pass_on_the_real_freeze2_record(self):
        w, snapshot = self.native("yes")
        self.assertTrue(snapshot.native)
        self.assertEqual(snapshot.stage_name, f"{reader.CONTROL}/stage1/{INST}.json")
        document, qualified = reader.census(snapshot)
        self.assertEqual(document["counts"], {"n_legs": len(w.good)})
        self.assertEqual(set(reader.verify_gates(snapshot, qualified)), set(w.good))

    def test_an_unagreed_twin_holds_stage1_whatever_the_fixture_record_says(self):
        _, snapshot = self.native("no")
        self.assertEqual(frozen.read(snapshot.book.root / "authority/freeze.json")["twin_agrees"], "yes")
        _, qualified = reader.census(snapshot)
        with self.assertRaisesRegex(reader.Refusal, "freeze 2"):
            reader.verify_gates(snapshot, qualified)


class PublicTip(Scratch):
    """A production ledger is read only when the local origin/main is the remote's main now."""

    def test_stale_or_ahead_local_main_refuses(self):
        book = frozen.Book(self.base / "main")
        frozen.put(book.path / "note", b"first\n")
        first = book.seal("invented first main")
        origin = self.base / "origin.git"
        subprocess.run(["git", "clone", "--quiet", "--bare", str(book.path), str(origin)], check=True,
                       capture_output=True)
        with (book.git / "config").open("ab") as config:
            config.write(f'[remote "origin"]\n\turl = {origin}\n'.encode())
        reader.Book(book.path).require_public_tip()
        frozen.put(book.path / "note", b"second\n")
        book.seal("invented local commit the remote does not have")
        with self.assertRaisesRegex(reader.Refusal, "published main"):
            reader.Book(book.path).require_public_tip()
        self.assertNotEqual(reader.Book(book.path).head, first)


class Freeze2(Scratch):
    """The real record: lm-interim-01's row, manifest, schema and committed report (RL-221; ruling pending)."""

    def book(self, **changes):
        book = MainBook(self.base / "main")
        looks = reader.CONTROL
        schema = frozen.wire({"type": "object"})
        frozen.put(book.path / looks / "lm-interim-01.output.schema.json", schema)
        manifest = frozen.wire({"look_id": "lm-interim-01", "status": "committed", "outputs": {"schema": {
            "path": f"{looks}/lm-interim-01.output.schema.json", "sha256": frozen.sha(schema)}}})
        frozen.put(book.path / looks / "lm-interim-01.json", manifest)
        execution = book.seal("invented interim execution commit")
        coefficients, stage1 = frozen.sha(b"invented coefficients"), frozen.sha(b"invented stage 1")
        public = dict(look_id="lm-interim-01", manifest_sha256=frozen.sha(manifest), commit=execution,
                      stage1_sha256=stage1, coefficients_sha256=coefficients, twin_agrees="yes", stage2_error="no")
        public.update(changes.get("public", {}))
        report = frozen.wire(public)
        (book.git / "info/exclude").write_bytes(b"")
        frozen.put(book.path / "public/lm-interim-01/PUBLIC.json", report)
        row = dict(look_id="lm-interim-01", status="run", manifest_path=f"{looks}/lm-interim-01.json",
                   sha256=frozen.sha(manifest), stage1_sha256=stage1, output_sha256=frozen.sha(report),
                   coefficients_sha256=coefficients, public_root="public")
        row.update(changes.get("row", {}))
        frozen.put(book.path / looks / "LOOKS.json", {"schema": reader.LEDGER_SCHEMA, "looks": [row]})
        head = book.seal("invented interim report on main")
        return SimpleNamespace(book=reader.Book(book.path), commit=head, ledger_path=f"{looks}/LOOKS.json",
                               native=True), coefficients

    def test_agreed_interim_report_puts_freeze2_in_effect(self):
        snapshot, coefficients = self.book()
        self.assertEqual(reader.verify_freeze2(snapshot), coefficients)

    def test_real_record_refusals(self):
        for label, changes in (("twin", {"public": {"twin_agrees": "no"}}),
                               ("unevaluable", {"public": {"twin_agrees": "not_evaluable"}}),
                               ("status", {"row": {"status": "stage1_committed"}}),
                               ("report_pin", {"row": {"output_sha256": "0" * 64}}),
                               ("coefficients", {"row": {"coefficients_sha256": "1" * 64}}),
                               ("execution", {"public": {"commit": "2" * 40}})):
            with self.subTest(label), tempfile.TemporaryDirectory() as base:
                self.base = Path(base).resolve()
                snapshot, _ = self.book(**changes)
                with self.assertRaises((reader.Refusal, subprocess.CalledProcessError)):
                    reader.verify_freeze2(snapshot)


class HashOnlyVerifier(Scratch):
    """RL-194a section 1: a separate process, opaque bytes, words and hashes only."""

    def pins(self):
        copy = self.base / "copy"
        files = {"legs/L001/power_trace.csv": b"invented,stream\n1,2\n", "runner_receipt.json": b"{}\n"}
        for name, payload in files.items():
            frozen.put(copy / "invented-span" / name, payload)
        span = {"span_id": "invented-span", "runner_commit": "a" * 40, "close_item": 1, "check_item": 2,
                "files": [{"path": name, "sha256": frozen.sha(payload), "size": len(payload)}
                          for name, payload in files.items()]}
        span["offload_manifest_sha256"] = offload_manifest_bytes_sha256(span)
        return copy, frozen.wire({"schema": PIN_SCHEMA, "spans": [span]})

    def run_cli(self, copy, pins):
        return subprocess.run([sys.executable, "-I", "-B", str(Path(verify.__file__).resolve()), str(copy)],
                              input=pins, capture_output=True)

    def test_pass_reports_words_and_hashes_only(self):
        copy, pins = self.pins()
        result = self.run_cli(copy, pins)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        document = json.loads(result.stdout)
        self.assertEqual(document["status"], "pass")
        self.assertEqual(json.loads(verify.run_verifier(copy, pins)), document)
        for entry in document["digests"].values():
            self.assertEqual(set(entry), {"pinned_sha256", "observed_sha256"})
            self.assertEqual(entry["pinned_sha256"], entry["observed_sha256"])

    def test_changed_missing_extra_and_linked_files_fail(self):
        def flip(copy):
            target = copy / "invented-span/legs/L001/power_trace.csv"
            target.write_bytes(target.read_bytes().replace(b"1,2", b"1,3"))

        def remove(copy):
            (copy / "invented-span/runner_receipt.json").unlink()

        def extra(copy):
            (copy / "invented-span/unlisted.csv").write_bytes(b"x")

        def link(copy):
            target = copy / "invented-span/runner_receipt.json"
            other = self.base / "elsewhere.json"
            other.write_bytes(target.read_bytes())
            target.unlink()
            target.symlink_to(other)

        def stray_span(copy):
            (copy / "another-span").mkdir()
        for mutate in (flip, remove, extra, link, stray_span):
            with self.subTest(mutate.__name__), tempfile.TemporaryDirectory() as base:
                self.base = Path(base).resolve()
                copy, pins = self.pins()
                mutate(copy)
                result = self.run_cli(copy, pins)
                self.assertEqual((result.returncode, json.loads(result.stdout)["status"]), (2, "fail"))
                with self.assertRaises(verify.PinRefusal):
                    verify.run_verifier(copy, pins)

    def test_the_verifier_imports_no_look_code(self):
        program = ("import sys\nsys.path.insert(0, sys.argv[1])\nimport description_verify\n"
                   "print(sorted(name for name in sys.modules if name.startswith(('joulewise', 'csv', 'decimal'))))\n")
        result = subprocess.run([sys.executable, "-I", "-B", "-c", program, str(Path(verify.__file__).parent)],
                                capture_output=True, text=True, cwd=self.base)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "[]"), result.stderr)


if __name__ == "__main__":
    unittest.main()
