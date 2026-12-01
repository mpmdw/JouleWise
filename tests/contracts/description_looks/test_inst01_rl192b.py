"""lm-inst-01 cases of the frozen `test_desc_looks_rl192b` (see frozen_suite)."""
from .frozen_suite import selection

load_tests = selection("test_desc_looks_rl192b")
