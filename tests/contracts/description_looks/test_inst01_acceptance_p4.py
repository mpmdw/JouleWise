"""lm-inst-01 cases of the frozen `test_desc_looks_acceptance`, part 4 of 4 (see frozen_suite)."""
from .frozen_suite import selection

load_tests = selection("test_desc_looks_acceptance", 4, 4)
