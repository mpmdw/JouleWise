"""Additional producer and receipt joins, with synthetic input only."""

import math
import unittest

from scripts import gen_current, t17_launch, t17_release, t17_structure, t17_terminal
from tests.contracts.physical_followups import test_t17_acceptance_v2 as checks
from tests.contracts.physical_followups import test_t17_launch as launch
from tests.contracts.physical_followups import test_t17_release as release
from tests.contracts.physical_followups import test_t17_structure as structure
from tests.contracts.physical_followups import test_t17_terminal as fx


class Coverage(unittest.TestCase):
    def test_clearance_contains_the_receipt_on_the_same_monotonic_clock(self):
        for edge, delta, valid in (("begin", 0, False), ("begin", -1, True),
                                   ("end", -1, False), ("end", 0, True)):
            with self.subTest(edge=edge, delta=delta):
                ctx, files = structure.structure()
                proof = ctx["clearance"]
                receipt = files[fx.RECEIPT]
                duration = proof["reservation_end"][0] - proof["reservation_begin"][0]
                if edge == "begin":
                    start = receipt["started"]["monotonic_ns"] + delta
                else:
                    start = receipt["ended"]["monotonic_ns"] + delta - duration
                proof["reservation_begin"][1] = start
                proof["reservation_end"][1] = proof["finished_at"][1] = start + duration
                fx.Probe(ctx, files).check(self, t17_structure.clean, valid,
                                           structure=True, invoked=valid)

    def test_benchmark_encloses_the_identified_request(self):
        for slot in (1, 12):
            for case in ("exact", "short", "prefill_only", "impossible"):
                with self.subTest(slot=slot, case=case):
                    ctx, files = structure.structure()
                    sidecar = files[structure.sidecar(slot)]
                    timing = sidecar["timing"]
                    # The measured call starts no later than the quiet stamp.
                    # At this fixture's uptime 1 ns exceeds all rounding errors.
                    after = timing["prefill_start"]["monotonic_after_s"]
                    end = timing["decode_end"]["monotonic_after_s"]
                    wait = sidecar["start_target_epoch_s"] - sidecar["stamps"]["quiet_start_s"]
                    minimum = end - after + wait + sidecar["phase_wait_overshoot_ms"] / 1000
                    sidecar["slot_phase_wall_s"]["benchmark"] = {
                        "exact": minimum, "short": minimum - 1e-9,
                        "prefill_only": end - timing["prefill_start"]["monotonic_before_s"],
                        "impossible": .001,
                    }[case]
                    fx.Probe(ctx, files).check(self, t17_structure.clean, case == "exact",
                                               structure=True, invoked=case == "exact")

    def test_deadline_precedes_the_prefill_stamp(self):
        # Widen the uncertainty interval as well, to isolate the timer rule.
        for valid in (True, False):
            with self.subTest(valid=valid):
                ctx, files = structure.structure()
                sc = files[structure.sidecar(2)]
                point = sc["timing"]["prefill_start"]
                end = point["monotonic_after_s"]
                deadline = end - .001
                point["monotonic_before_s"] = deadline if valid else math.nextafter(deadline, 0.)
                overshoot = (end - deadline) * 1000
                sc["phase_wait_overshoot_ms"] = overshoot
                files[structure.CHECKS]["runs"][1]["phase_wait_overshoot_ms"] = overshoot
                support = sc["realized_start_support"]
                support["same_support_lower_fraction"] -= .01
                support["same_support_upper_fraction"] += .01
                fx.Probe(ctx, files).check(self, t17_structure.clean, valid,
                                           structure=True, invoked=valid)

    def test_single_late_fallback_uses_the_first_legs_origin(self):
        for offset, valid in ((2200, True), (120, False), (2700, False)):
            with self.subTest(offset=offset):
                ctx, files = structure.structure()
                checks.fallback(files, 12, float(fx.T0 + offset))
                fx.Probe(ctx, files).check(self, t17_structure.clean, valid,
                                           structure=True, invoked=valid)

    def test_mixed_case_identity_never_crosses_a_join(self):
        boot = "AbCdE123-AaAa-4111-8111-111111111111"
        document = release.private()
        document["boot"] = boot
        self.assertIsNone(t17_release.verify(*release.inputs(document)))
        ctx = launch.ctx()
        ctx["boot"] = boot
        self.assertIsNone(t17_launch.prepared(ctx, launch.prepared(ctx)))
        probe = checks.operational_v2()
        probe.ctx["boot"] = probe.ctx["witness"]["boot"] = boot
        probe.check(self, t17_terminal.clean, False, before_read=True)

    def test_storage_rule_must_cover_the_approved_interval(self):
        fields = release.inputs()
        state = fields[1].decode()
        old = f'"expires_epoch_s": null, "issued_epoch_s": {release.AT - 3600}, "number": 810,'
        replacement = old.replace("null", str(release.AT + 1))
        self.assertEqual(state.count(old), 1)
        state = state.replace(old, replacement)
        fields[1], fields[2] = state.encode(), gen_current.render(state)
        fields[0].update(state_sha256=fx.sha(fields[1]), current_sha256=fx.sha(fields[2]))
        self.assertIsNone(t17_release.verify(*fields))
