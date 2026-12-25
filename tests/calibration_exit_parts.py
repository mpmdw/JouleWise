"""Run one exclusive exit-test partition on its own hosted runner."""

import sys
import unittest

from tests import host_command_guard

# With python -m tests.calibration_exit_parts the package installed the
# command guard before unittest was loaded. Install its per-test hook too.
host_command_guard.install()

from tests import test_calibration_exits as exits  # noqa: E402


def partition(role: str) -> unittest.TestSuite:
    # These tests use their own fixtures. The remainder owns the complete
    # 73-case corpus and all four checks that must observe the same generation.
    separate = {
        exits.PublicGovernedExitWitnessTests.test_logical_producer_delay_preserves_exact_evidence_bytes,
        exits.PublicGovernedExitWitnessTests.test_abort_witness_payload_survives_nonowned_sampler_census_decoy,
        exits.RefusalInventoryTests.test_public_explain_cli_projects_every_operator_facing_record,
        exits.RefusalInventoryTests.test_public_witness_ast_requires_owned_registered_executions,
    }
    groups = {"independent": unittest.TestSuite(), "corpus": unittest.TestSuite()}
    tests = unittest.defaultTestLoader.loadTestsFromModule(exits)
    remaining = separate.copy()
    for group in tests:
        for test in group:
            method = getattr(type(test), test._testMethodName)
            if method in separate:
                remaining.remove(method)
                groups["independent"].addTest(test)
            else:
                groups["corpus"].addTest(test)
    if remaining or not groups["corpus"].countTestCases():
        raise ValueError(f"incomplete exit test partition: {remaining}")
    return groups[role]


def main(role: str) -> int:
    suite = partition(role)
    count = suite.countTestCases()
    result = unittest.TextTestRunner(verbosity=2, durations=0).run(suite)
    if result.testsRun != count or result.skipped or result.expectedFailures or not result.wasSuccessful():
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
