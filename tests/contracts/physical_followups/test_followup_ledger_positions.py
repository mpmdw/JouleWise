"""CI ledger integration only. Uses the writer's real local Git and filesystem checks."""

import unittest

from tests.contracts.physical_followups.test_followup_blind import end_early, series


class LedgerPositions(unittest.TestCase):
    def test_real_intent_and_target_positions(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tests.contracts.physical_followups.test_calibration_25g429 import (
            GOOD, SESSION, fixture, snapshot,
        )

        for n in (1, 6, 12):
            with self.subTest(n=n), TemporaryDirectory() as tmp:
                last = {} if n == 12 else dict(fill_slots=n, abort_reason="window_exhausted")
                files = fixture.build_derivation_ledger(
                    Path(tmp).resolve() / "offline", [GOOD] * 12, **last)
                state = snapshot(files)
                session = state.bracket_session_by_id[SESSION]
                seal, windows = series(1)
                w = windows[0]
                if n < 12:
                    end_early(w, n)
                offset = seal["base"][0]
                self.assertEqual(w["opening"], offset + session.capability_sequence)
                self.assertEqual(w["terminal"][0], offset + state.head_sequence)
                for item in w["rows"][:n]:
                    self.assertEqual(item["sequence"],
                                     offset + session.finalized_slots[item["slot"]].sequence)
                self.assertEqual(session.capability_sequence, 2)
                self.assertEqual(state.head_sequence, 2 + 4*n + (2 if n < 12 else 0))
                for j in range(1, n + 1):
                    self.assertEqual(session.finalized_slots[f"d{j:02d}"].sequence, 2 + 4*j)
