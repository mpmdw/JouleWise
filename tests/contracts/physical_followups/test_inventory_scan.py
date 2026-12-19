"""The prefix inventory is a diagnostic. Ordinary consumers retain their rules."""

from unittest import TestCase
from unittest.mock import patch

from joulewise import calibration_ledger as ledger, followup_lineage as comparison
from tests.contracts.physical_followups.test_followup_lineage import capture, encode
from tests.contracts.physical_followups.test_followup_lineage_complete import (
    bridge_with_residue, standalone_res,
)


class InventoryScan(TestCase):
    def test_corrupt_input_cannot_displace_a_prefix_or_its_offsets(self):
        prefix = capture()
        row = standalone_res(prefix, "bad")[-1]
        raw = encode(prefix)
        for tail in ({"event": []}, {"disposition": {}}, {"event": {}}):
            with self.subTest(field=tail):
                bad = encode([{**row, **tail}])
                result = ledger._scan_physical_ledger(raw + bad, inventory=True)
                self.assertEqual(result.receipts, prefix)
                self.assertEqual(result.offsets, [0, len(encode(prefix[:1]))])
                self.assertEqual(result.residue, bad)
                self.assertIn("calibration_ledger_recovery_required", result.reasons)

    def test_bridge_needs_all_original_bytes(self):
        prefix = capture()
        residue = b'{"n":' + b"9" * 5400 + b"}\n"
        raw, rows = bridge_with_residue(prefix, residue)
        self.assertEqual(ledger._scan_physical_ledger(raw, inventory=True).receipts, rows)
        changed = raw.replace(b"9" * 5400, b"8" * 5400)
        scan = ledger._scan_physical_ledger(changed, inventory=True)
        self.assertEqual(scan.receipts, prefix)
        self.assertTrue(scan.reasons)

    def test_default_reader_never_gets_inventory_only_bridge_credit(self):
        prefix = capture()
        raw, _ = bridge_with_residue(prefix, b"unparseable\n")
        read = ledger._decode_line

        def unusual_line(body, start, end):
            if start == len(encode(prefix)):
                raise ValueError("injected data error")
            return read(body, start, end)

        with patch.object(ledger, "_decode_line", side_effect=unusual_line):
            self.assertEqual(len(ledger._scan_physical_ledger(raw, inventory=True).receipts), 3)
            # Other consumers (including reference verification) still fail closed.
            self.assertIsNone(comparison._scan(raw, comparison._Identities()))

    def test_clean_histories_are_identical_in_both_modes(self):
        raw = encode(capture())
        self.assertEqual(ledger._scan_physical_ledger(raw),
                         ledger._scan_physical_ledger(raw, inventory=True))
