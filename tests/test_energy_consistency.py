"""Small reported tables, with counts and explicit rounding uncertainty."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal, localcontext
from fractions import Fraction as F
import unittest

from joulewise._power_value import Reading, Watts, exact_watts
from joulewise.energy_consistency import (
    Count, EnergyRange, Reported, check_energy_consistency,
)


SCOPE = "batch 12, GPU 0, request window, gross joules pooled"


def val(low, high=None, scope=SCOPE):
    return Reported(low, low if high is None else high, scope)


def count(n, scope=SCOPE):
    return Count(n, scope)


def examine(**record):
    return check_energy_consistency(scope=SCOPE, **record)


def base():
    return dict(
        energy_j=val(Decimal("4799.95"), Decimal("4800.05")),
        mean_w=val(Decimal("39.995"), Decimal("40.005")),
        elapsed_s=val(Decimal("119.995"), Decimal("120.005")),
        j_per_token=val(Decimal(".49995"), Decimal(".50005")), tokens=count(9600),
        j_per_response=val(Decimal("74.9995"), Decimal("75.0005")), responses=count(64),
    )


class EnergyConsistencyTests(unittest.TestCase):
    def test_complete_table(self):
        record = base()
        result = examine(**record)
        self.assertEqual(result.scope, SCOPE)
        self.assertEqual(result.status, "compatible")
        self.assertEqual(result.feasible, EnergyRange(F("4799.968"), F("4800.032"), True))
        self.assertEqual(tuple(name for name, bounds in result.rows),
                         ("energy", "power", "tokens", "responses"))
        self.assertFalse(result.skipped)
        self.assertIsNone(result.conflict)
        w = result.witness
        self.assertEqual(w.energy_j, result.feasible.high_j)
        self.assertEqual(w.mean_w * w.elapsed_s, w.energy_j)
        self.assertEqual(w.j_per_token * 9600, w.energy_j)
        self.assertEqual(w.j_per_response * 64, w.energy_j)
        for key in ("energy_j", "mean_w", "elapsed_s", "j_per_token", "j_per_response"):
            z = getattr(w, key)
            self.assertIs(type(z), F)
            self.assertLessEqual(F(record[key].low), z)
            self.assertLessEqual(z, F(record[key].high))
        with self.assertRaises(FrozenInstanceError):
            result.status = "other"

    def test_pair_of_conflicting_ratios_when_energy_would_pass_each(self):
        record = base()
        record.update(j_per_response=val(Decimal("85.7135"), Decimal("85.7145")))
        for energy in (val(4500, 5500), None):
            result = examine(**{**record, "energy_j": energy})
            self.assertEqual(result.status, "incompatible")
            self.assertIsNone(result.feasible)
            self.assertIsNone(result.witness)
            self.assertEqual(result.conflict, ("responses", "tokens"))
            a, b = result.conflict
            rows = dict(result.rows)
            self.assertEqual(rows[a].low_j, F("5485.664"))
            self.assertEqual(rows[b].high_j, F("4800.48"))

    def test_duration_can_be_tiny_but_must_be_positive(self):
        tiny = F(1, 10**160)
        for lo in (1, tiny):
            record = dict(mean_w=val(lo, 2), elapsed_s=val(0, 1))
            result = examine(energy_j=val(0), **record)
            self.assertEqual(result.status, "incompatible")
            self.assertEqual(result.conflict, ("power", "energy"))
            self.assertEqual(dict(result.rows)["power"], EnergyRange(F(0), F(2), False))
            result = examine(energy_j=val(0, tiny), **record)
            self.assertEqual(result.feasible, EnergyRange(F(0), tiny, False))
            self.assertGreater(result.witness.elapsed_s, 0)
            self.assertEqual(result.witness.mean_w * result.witness.elapsed_s, tiny)

    def test_zero_energy_with_allowed_zero_power(self):
        for lo in (0, F(1, 2)):
            r = examine(energy_j=val(0), mean_w=val(0, 1), elapsed_s=val(lo, 3))
            self.assertEqual(r.status, "compatible")
            self.assertEqual(r.feasible, EnergyRange(F(0), F(0), True))
            self.assertGreater(r.witness.elapsed_s, 0)
            self.assertEqual(r.witness.mean_w, 0)

    def test_zero_only_power_and_counted_zero_energy(self):
        for target, fields in (
            ("tokens", dict(j_per_token=val(0), tokens=count(17))),
            ("responses", dict(j_per_response=val(0), responses=count(5))),
        ):
            with self.subTest(target=target):
                r = examine(mean_w=val(1), elapsed_s=val(0, 1), **fields)
                self.assertEqual(r.conflict, ("power", target))
                r = examine(mean_w=val(0), elapsed_s=val(0, 1), **fields)
                self.assertEqual(r.feasible, EnergyRange(F(0), F(0), True))
                self.assertEqual((r.witness.mean_w, r.witness.elapsed_s), (0, 1))

    def test_conflict_ties_follow_row_order(self):
        for high, low, expected in ((2, 1, ("energy", "tokens")),
                                    (1, 2, ("tokens", "energy"))):
            r = examine(energy_j=val(high), mean_w=val(high), elapsed_s=val(1),
                        j_per_token=val(low), tokens=count(1),
                        j_per_response=val(low), responses=count(1))
            self.assertEqual(r.conflict, expected)

    def test_witness_uses_largest_feasible_duration(self):
        r = examine(energy_j=val(6), mean_w=val(3, 5), elapsed_s=val(1, 10))
        self.assertEqual((r.witness.mean_w, r.witness.elapsed_s), (3, 2))
        self.assertIsNone(r.witness.j_per_token)
        self.assertIsNone(r.witness.j_per_response)

    def test_touching_closed_bounds_and_zero_width(self):
        r = examine(mean_w=val(1, 4), elapsed_s=val(2, 7), j_per_token=val(0, 1), tokens=count(2))
        self.assertEqual(r.feasible, EnergyRange(F(2), F(2), True))
        self.assertEqual((r.witness.mean_w, r.witness.elapsed_s), (1, 2))
        self.assertIsNone(r.witness.j_per_response)
        self.assertEqual(examine(energy_j=val(2), mean_w=val(2), elapsed_s=val(0, 1)).status,
                         "compatible")

    def test_zero_at_printed_precision(self):
        for n, status in ((1_000_000, "compatible"), (100, "incompatible")):
            self.assertEqual(examine(energy_j=val(4800), j_per_token=val(0, F(1, 200)),
                                     tokens=count(n)).status, status)

    def test_set_aside_unusable_rows(self):
        r = examine(mean_w=val(20), j_per_token=val(0), tokens=count(0),
                    j_per_response=val(99), responses=count(0))
        self.assertEqual(r.status, "insufficient")
        self.assertEqual(r.skipped, (("energy", "missing"), ("power", "incomplete"),
                                     ("tokens", "zero denominator"), ("responses", "zero denominator")))
        self.assertEqual(r.rows, ())
        self.assertIsNone(r.conflict)
        self.assertIsNone(r.witness)
        self.assertIsNone(r.feasible)
        for record in ({}, {"energy_j": val(3)}, {"mean_w": val(3), "elapsed_s": val(2)}):
            self.assertEqual(examine(**record).status, "insufficient")

    def test_zero_only_duration_rejected_before_skipping(self):
        for record in (
            dict(scope=SCOPE, elapsed_s=val(0)),
            dict(scope=None, elapsed_s=val(-0.0, Decimal("-0"), None), mean_w=val(0)),
            dict(scope=SCOPE, elapsed_s=val(0, scope="other"), mean_w=val(1)),
            dict(scope=SCOPE, **{**base(), "elapsed_s": val(0)}),
        ):
            with self.subTest(record=record), self.assertRaisesRegex(ValueError, "elapsed_s.*positive"):
                check_energy_consistency(**record)

    def test_printed_zero_duration_with_known_rounding(self):
        fields = dict(mean_w=val(40), elapsed_s=val(0, Decimal("0.005")))
        r = examine(energy_j=val(F(1, 5)), **fields)
        self.assertEqual(r.witness.elapsed_s, F(1, 200))
        self.assertEqual(examine(energy_j=val(0), **fields).conflict, ("power", "energy"))
        self.assertEqual(examine(energy_j=val(1), **fields).conflict, ("energy", "power"))

    def test_single_usable_row_preserved_and_skip_precedence(self):
        r = examine(mean_w=val(2, 4), elapsed_s=val(0, 3),
                    tokens=count(0, "other"), j_per_response=val(0), responses=count(0, "other"))
        self.assertEqual(r.status, "insufficient")
        self.assertEqual(r.rows, (("power", EnergyRange(F(0), F(12), False)),))
        self.assertEqual(r.skipped, (("energy", "missing"), ("tokens", "incomplete"),
                                     ("responses", "scope")))
        self.assertIsNone(r.feasible)
        self.assertIsNone(r.witness)
        self.assertIsNone(r.conflict)

    def test_zero_counts_do_not_constrain_positive_energy(self):
        r = examine(energy_j=val(10), mean_w=val(5), elapsed_s=val(2),
                    j_per_token=val(999), tokens=count(0), j_per_response=val(1), responses=count(0))
        self.assertEqual(r.status, "compatible")
        self.assertEqual(r.skipped, (("tokens", "zero denominator"), ("responses", "zero denominator")))
        self.assertIsNone(r.witness.j_per_token)
        self.assertIsNone(r.witness.j_per_response)

    def test_unknown_scope_never_matches_unknown(self):
        unknown = {key: replace(value, scope=None) for key, value in base().items()}
        r = check_energy_consistency(scope=None, **unknown)
        self.assertEqual(r.status, "insufficient")
        self.assertEqual(r.rows, ())
        self.assertEqual(r.skipped, (("energy", "scope"), ("power", "scope"),
                                     ("tokens", "scope"), ("responses", "scope")))

    def test_mixed_scope_cannot_decide(self):
        for other in (None, "mean of run ratios", SCOPE.upper(), SCOPE + " "):
            for field in base():
                record = base()
                record[field] = count(999999, other) if field in ("tokens", "responses") else val(1, 2, other)
                result = examine(**record)
                self.assertEqual(result.status, "compatible")
                self.assertEqual(len(result.rows), 3)
                self.assertEqual(len(result.skipped), 1)
                self.assertEqual(result.skipped[0][1], "scope")
            r = examine(energy_j=val(100), j_per_response=val(20, scope=other), responses=count(4))
            self.assertEqual(r.status, "insufficient")
        self.assertEqual(check_energy_consistency(scope=None, **base()).status, "insufficient")

    def test_missing_rows_do_not_erase_conflicts(self):
        r = examine(energy_j=val(100), j_per_response=val(20), responses=count(4), mean_w=val(20))
        self.assertEqual((r.status, r.conflict), ("incompatible", ("energy", "responses")))
        self.assertEqual(dict(r.skipped), {"power": "incomplete", "tokens": "missing"})

    def test_exact_quotients(self):
        with localcontext() as context:
            context.prec = 1
            for trap in context.traps:
                context.traps[trap] = True
            self.assertEqual(examine(**base()).status, "compatible")
            for x, status in ((4800 / 27, "incompatible"), (F(4800, 27), "compatible")):
                r = examine(energy_j=val(4800), j_per_response=val(x), responses=count(27))
                self.assertEqual(r.status, status)
            self.assertEqual(examine(energy_j=val(Decimal("-0")), j_per_token=val(0),
                                     tokens=count(1)).status, "compatible")

    def test_counts_are_exact_nonnegative_integers(self):
        for n in (-1, True, 2.0, F(2), Decimal("2"), "2", None):
            with self.assertRaises(ValueError):
                examine(responses=count(n))
        for n in (1, 2**1000):
            r = examine(energy_j=val(n), j_per_token=val(1), tokens=count(n))
            self.assertEqual(r.witness.j_per_token, 1)

    def test_decimal_boundaries_and_binary_float_order(self):
        with localcontext() as context:
            context.prec, context.Emin, context.Emax = 1, -1, 1
            for trap in context.traps:
                context.traps[trap] = True
            r = examine(energy_j=val(1), mean_w=val(Decimal("1e10000")),
                        elapsed_s=val(Decimal("1e-10000")))
            self.assertEqual(r.witness.elapsed_s, F(1, 10**10000))
            self.assertEqual(r.witness.mean_w, F(10**10000))
            z = examine(energy_j=val(-0.0, Decimal("-0")), mean_w=val(0), elapsed_s=val(1))
            self.assertEqual(z.witness.energy_j, F(0))
            r = examine(energy_j=val(Decimal("0.1"), 0.1))
            self.assertEqual(r.rows, (("energy", EnergyRange(F(1, 10), F(0.1), True)),))
            with self.assertRaisesRegex(ValueError, "reversed"):
                examine(energy_j=val(0.1, Decimal("0.1")))
            with self.assertRaisesRegex(ValueError, "mean_w high.*exponent"):
                examine(mean_w=val(0, Decimal("1e10001")))
            with self.assertRaisesRegex(ValueError, "j_per_response low.*exponent"):
                examine(j_per_response=val(Decimal("-0e-10001")), responses=count(0))

    def test_scope_is_required_and_arguments_are_keyword_only(self):
        with self.assertRaises(TypeError):
            check_energy_consistency()
        with self.assertRaises(TypeError):
            check_energy_consistency(SCOPE)
        with self.assertRaises(TypeError):
            check_energy_consistency(scope=SCOPE, watts=val(1))

    def test_reject_subclasses_even_in_skipped_fields(self):
        for cls in (int, float, Decimal, F):
            fake = type("Subclass", (cls,), {})(1)
            with self.subTest(cls=cls), self.assertRaises(ValueError):
                examine(j_per_response=val(fake, scope="other"), responses=count(0))
        for key, bad in (
            ("tokens", count(type("Integer", (int,), {})(2))),
            ("responses", type("Counter", (Count,), {})(1, SCOPE)),
            ("elapsed_s", type("Interval", (Reported,), {})(1, 2, SCOPE)),
            ("energy_j", val(1, scope=type("Label", (str,), {})(SCOPE))),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_energy_consistency(scope=None, **{key: bad})

    def test_unrelated_objects_are_rejected_before_comparison(self):
        class Unrelated:
            def strip(self):
                raise AssertionError("unexpected string conversion")

            def __ge__(self, other):
                raise AssertionError("unexpected reading comparison")

            def __lt__(self, other):
                raise AssertionError("unexpected count comparison")

        bad = Unrelated()
        for field in (dict(tokens=count(bad)), dict(mean_w=val(bad)), dict(energy_j=val(1, scope=bad))):
            with self.assertRaises(ValueError):
                examine(**field)

    def test_watts_conversion_contract(self):
        self.assertEqual(Watts, Reading)
        self.assertEqual(Watts, int | float | Decimal | F)
        for x in (42, 0.1, Decimal("0.1"), F(1, 3)):
            self.assertEqual(exact_watts(power=x, field="meter record 1"), F(x))
        with self.assertRaisesRegex(ValueError, "^meter record 1 needs finite nonnegative watts$"):
            exact_watts(True, "meter record 1")
        with self.assertRaisesRegex(ValueError, "^meter record 1 needs a Decimal exponent between -10000 and 10000$"):
            exact_watts(Decimal("0e-10001"), "meter record 1")

    def test_reject_bad_inputs_even_if_skipped(self):
        class Fake(int):
            pass
        for item in (True, Fake(1), -1, float("inf"), float("nan"), Decimal("sNaN"),
                     Decimal("1e10001"), Decimal("0e-10001"), "1", None):
            for low, high in ((item, 4), (0, item), (4, 2)):
                with self.assertRaises(ValueError):
                    examine(mean_w=Reported(low, high, None))
        for s in ("", " ", "\t\n\u00a0", 3, False):
            with self.assertRaises(ValueError):
                check_energy_consistency(scope=s)
            with self.assertRaises(ValueError):
                examine(energy_j=val(1, scope=s))
            with self.assertRaises(ValueError):
                examine(tokens=count(1, s))
        for key, bad in (("tokens", val(1)), ("mean_w", 1), ("energy_j", count(2)),
                         ("responses", 2), ("j_per_token", [])):
            with self.assertRaises(ValueError):
                examine(**{key: bad})
