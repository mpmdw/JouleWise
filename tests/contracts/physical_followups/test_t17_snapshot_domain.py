"""Host value ranges for the S0 snapshot. Needs a ruling before adoption.

The pinned parsers impose none of these bounds. Each follows from what the
probed quantity means on a running host, not from collector arithmetic.
Kept apart from test_t17_snapshot_coherence.py so it can be struck whole.
"""

import unittest

from scripts import t17_terminal as terminal
from tests.contracts.physical_followups import test_t17_acceptance_v2 as v2

GIB = 2**30


class Domain(unittest.TestCase):
    def verdict(self, fixture, edit, accepted):
        c, files, snap = fixture()
        edit(snap)
        v2.resealed(c, files).check(self, terminal.clean, accepted)

    def test_logical_cpu_count_is_positive(self):
        for count, accepted in ((1, True), (16, True), (0, False), (-1, False), (-4, False)):
            with self.subTest(count=count):
                self.verdict(v2.snapshot_fixture, lambda s: s.update(logical_cpu_count=count), accepted)

    def test_battery_percentage_is_at_most_one_hundred(self):
        for percent, accepted in ((0, True), (100, True), (101, False), (5000, False)):
            with self.subTest(percent=percent):
                self.verdict(v2.snapshot_fixture, lambda s: s.update(battery_percent=percent), accepted)

    def test_free_share_is_at_most_one_hundred(self):
        def direct(free):
            return lambda s: s.update(memory_free_percent=free, memory_pressure_percent=100.0 - free)
        for free, accepted in ((100.0, True), (100.5, False), (250.0, False)):
            with self.subTest(free=free):
                self.verdict(v2.snapshot_fixture, direct(free), accepted)

        def fallback(pages, memsize):
            free = (pages * 16384 / memsize) * 100.0
            def edit(s):
                s["memory"]["pages_free"] = pages
                s.update(memory_free_percent=free, memory_pressure_percent=100.0 - free)
            return edit
        self.verdict(v2.vm_fallback, fallback(1048576, 16 * GIB), True)    # every byte free
        self.verdict(v2.vm_fallback, fallback(1572864, 16 * GIB), False)   # 150 percent

    def test_page_size_is_positive(self):
        def edit(s):
            s["memory"].update(page_size_bytes=0, compressor_bytes=0)
        self.verdict(v2.snapshot_fixture, edit, False)


if __name__ == "__main__":
    unittest.main()
