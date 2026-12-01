"""lm-inst-01 cases of the frozen `test_desc_looks_v22`, part 3 of 6 (see frozen_suite)."""
from .frozen_suite import selection

load_tests = selection("test_desc_looks_v22", 3, 6)
