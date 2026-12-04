"""Run from the pinned PR #986 source tree with the ctl checkout's test path.

The ctl checkout supplies controls_book.py and the hold-reason list. The
imports of controls_book.py resolve in the pinned executor tree.
"""

from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path.cwd()))
from tests.contracts.description_looks import test_inst01_registered as executor


CTL_ROOT = Path(__file__).resolve().parents[3]
spec = spec_from_file_location("joulewise.cadence_looks.ctl_under_test",
                              CTL_ROOT / "joulewise/cadence_looks/controls_book.py")
ctl = module_from_spec(spec)
spec.loader.exec_module(ctl)


class InstrumentLedger(executor.builder.Scratch):
    controls_book = ctl
    main_ledger = executor.ControlsLedger.main_ledger

    def read_ctl(self, book, *, origin=ctl.ORIGIN):
        # A minimal ctl registration. Its own manifest validation is covered by
        # the look-path suite. Keep the real git history and ledger reader here.
        manifest = b'{"execution": {}}\n'
        ledger = executor.frozen.read(book.path / ctl.LOOKS)
        ledger["looks"].append({"look_id": ctl.LOOK_ID, "manifest_path": ctl.MANIFEST,
                                "sha256": sha256(manifest).hexdigest(), "status": "registered"})
        executor.frozen.put(book.path / ctl.MANIFEST, manifest)
        executor.frozen.put(book.path / ctl.LOOKS, ledger)
        book.seal("invented ctl registration")
        with patch.object(ctl, "ORIGIN", origin), patch.object(ctl, "validate_manifest", side_effect=ctl._decode):
            return ctl.Authority(ctl.Book(book.path))

    def test_ctl_accepts_the_executor_stage1_transition(self):
        fixture = executor.registered(self.base)
        registration = fixture.book.head
        snapshot, census = executor.stage1_committed(fixture)
        bound = executor.bind(fixture, event=True)
        final, _, _, _ = executor.gates(fixture.repo, "stage2")
        final.check_stage1(census)
        final.check_stage1_evidence(census)

        authority = self.read_ctl(fixture.book, origin=str(fixture.repo))
        self.assertEqual(authority.instrument_revision, registration)
        self.assertEqual(authority.instrument_row, fixture.row)
        self.assertEqual(authority.instrument_row["stage1_evidence_sha256"],
                         sha256(fixture.evidence.read_bytes()).hexdigest())
        event, = final.ledger["events"]
        self.assertEqual(authority.history, (dict(event, revision=bound, status="committed"),))
        self.assertEqual(snapshot.row["status"], "committed")

    def test_ctl_accepts_the_executor_as_run_stage1_event_above_twelve(self):
        world = executor.rl190.AsRun(self.base / "as-run", executor.INST)
        census, _ = executor.builder.census(world)
        count = census["counts"]["n_legs"]
        self.assertGreater(count, 12)
        executor.frozen.put(world.stage, executor.reader.canonical(census))
        world.bind()
        snapshot = executor.reader.Snapshot(world.repo, executor.INST, "stage2")
        snapshot.check_stage1(census)
        event = {"kind": "stage1", "look_id": executor.INST, "n_legs": count,
                 "manifest_sha256": world.row["sha256"], "stage1_sha256": world.row["stage1_sha256"]}
        book, _ = self.main_ledger("count", [None, ledger(world.row, events=[event])],
                                   executor.reader.canonical(census))

        authority = self.read_ctl(book)
        self.assertEqual(authority.history[0]["n_legs"], count)

    def test_ctl_refuses_removed_rows_identity_edits_and_backward_status(self):
        fixture = executor.registered(self.base)
        executor.stage1_committed(fixture)
        executor.bind(fixture)
        row = fixture.row
        edits = {
            "removed": ledger(),
            "renamed": ledger(dict(row, look_id="invented-other-look")),
            "path": ledger(dict(row, manifest_path="invented-other-manifest.json")),
            "digest": ledger(dict(row, sha256="d" * 64)),
            "regression": ledger(dict(row, status="committed")),
            "unknown status": ledger(dict(row, status="invented")),
            "non-string status": ledger(dict(row, status=[])),
        }
        histories = {name: [ledger(row), edit, ledger(row)] for name, edit in edits.items()}
        histories["spent to another spent status"] = [ledger(dict(row, status="run")),
                                                       ledger(dict(row, status="frozen"))]
        histories["malformed initial digest"] = [ledger(dict(row, sha256="d" * 63))]
        for name, steps in histories.items():
            with self.subTest(change=name):
                book, _ = self.main_ledger(name, steps, b"")
                with self.assertRaises(ctl.GateRefusal):
                    self.read_ctl(book)

    def test_ctl_refuses_a_deleted_and_restored_ledger(self):
        fixture = executor.registered(self.base)
        path = fixture.ledger
        initial = path.read_bytes()
        path.unlink()
        fixture.book.seal("invented ledger removal before ctl registration")
        executor.frozen.put(path, initial)
        fixture.book.seal("invented ledger restoration")
        with self.assertRaises(ctl.GateRefusal):
            self.read_ctl(fixture.book, origin=str(fixture.repo))

    def test_ctl_admits_spent_instrument_status_and_extra_fields(self):
        fixture = executor.registered(self.base)
        executor.stage1_committed(fixture)
        executor.bind(fixture)
        fields = {"extra": {"format": "invented"}}
        for status in sorted(executor.reader.FINISHED):
            with self.subTest(status=status):
                row = dict(fixture.row, status=status, **fields)
                book, _ = self.main_ledger(status, [ledger(fixture.row), ledger(row)], b"")
                self.assertEqual(self.read_ctl(book).instrument_row, row)

    def test_stage1_count_bounds_are_per_look(self):
        event = {"kind": "stage1", "stage1_sha256": "a" * 64, "manifest_sha256": "b" * 64}
        for look, limit in ((ctl.INSTRUMENT_ID, 36), (ctl.LOOK_ID, 12)):
            with self.subTest(look=look):
                for count in (0, limit):
                    ctl._event(dict(event, look_id=look, n_legs=count))
                for count in (-1, limit + 1, True):
                    with self.assertRaises(ctl.GateRefusal):
                        ctl._event(dict(event, look_id=look, n_legs=count))

    def test_hold_reason_inventory_matches_the_pinned_writer(self):
        path = CTL_ROOT / ctl.LOOK_DIR / "lm-ctl-01.hold-reasons.v1.json"
        vocab = executor.frozen.read(path)
        writer = Path(executor.prints.__file__)
        self.assertEqual(writer, Path.cwd() / vocab["writer"]["path"])
        self.assertEqual(sha256(writer.read_bytes()).hexdigest(), vocab["writer"]["sha256"])
        self.assertEqual(set(vocab["leaf_reasons"]), executor.prints.HOLD_LEAF_REASONS)
        self.assertEqual(vocab["whole_member_reasons"], [executor.prints.INTERVAL_LEDGER_MISMATCH])


def ledger(*rows, events=()):
    return {"schema": executor.reader.LEDGER_SCHEMA, "looks": list(rows), "events": list(events)}


if __name__ == "__main__":
    unittest.main()
