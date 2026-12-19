"""Fallback free bytes above every 64-bit memory size.

The pin itself returns exactly 100.0 for 2**64 free bytes against hw.memsize
2**64 - 1, because the quotient rounds to 1.0. Refusing it is the exact form of
the adopted range rule "free share <= 100", not a statement about the parser.
"""

import unittest

from scripts import t17_terminal as terminal
from tests.contracts.physical_followups import test_t17_acceptance_v2 as v2

PAGE = 16384


class FreeBytes(unittest.TestCase):
    def verdict(self, pages, share, accepted):
        c, files, snap = v2.vm_fallback()
        snap["memory"]["pages_free"] = pages
        snap.update(memory_free_percent=share, memory_pressure_percent=100.0 - share)
        with self.subTest(pages=pages, share=share):
            v2.resealed(c, files).check(self, terminal.clean, accepted)

    def test_the_pin_rounds_this_quotient_to_one(self):
        self.assertEqual((2**50 * PAGE / (2**64 - 1)) * 100.0, 100.0)

    def test_free_bytes_fit_one_64_bit_memory_size(self):
        self.verdict(786432, 100.0, True)
        self.verdict(2**50 - 1, 100.0, True)
        self.verdict(2**50, 100.0, False)
        self.verdict(2**50 + 1, 100.0, False)


if __name__ == "__main__":
    unittest.main()
