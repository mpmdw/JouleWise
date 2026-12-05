"""K's numeric held-out rule (P4 B1; RL-247 section 2, N6-5): registered numbers, words, prints and an oracle."""
from fractions import Fraction
from itertools import combinations, product
from math import comb
import unittest

from joulewise.align.apple import v4_k as k

SPAM, BANK = k.PAIRS


def rank_oracle(n, m):
    """P(x >= c) for c = 0 .. n + 1 by enumerating every rank layout of m calibration and n test scores.

    Under exchangeability every set of m positions among the m + n ranks is equally likely for the calibration
    scores. x counts the test scores ranked above the highest calibration score. This shares no code or formula
    with the module's C(n, x) / C(m + n, x).
    """
    counts = [0] * (n + 2)
    for calibration in combinations(range(m + n), m):          # rank 0 is the lowest score
        top = max(calibration)
        counts[(m + n - 1) - top] += 1                          # every rank above ``top`` is a test score
    total = comb(m + n, m)
    return [Fraction(sum(counts[c:]), total) for c in range(n + 2)]


def convolution_oracle(tails_a, tails_b):
    """P(X >= c) for the sum of two independent counts, by brute force over their joint values."""
    pmf_a = [tails_a[i] - tails_a[i + 1] for i in range(len(tails_a) - 1)]
    pmf_b = [tails_b[i] - tails_b[i + 1] for i in range(len(tails_b) - 1)]
    size = len(pmf_a) + len(pmf_b) - 1
    return [sum((a * b for (i, a), (j, b) in product(enumerate(pmf_a), enumerate(pmf_b)) if i + j >= c),
                Fraction(0)) for c in range(size + 1)]


def scores(count, start=0.0):
    return [start + i / 1000 for i in range(count)]


def cohort(m=(56, 56), n=(21, 21), alarms=(0, 0), windows=('T1', 'T2', 'T3')):
    """Calibration of m_p scores in [0, .056); test scores round-robin over ``windows``: x_p at 5 and above, the rest -1."""
    calibration = {SPAM: scores(m[0]), BANK: scores(m[1])}
    test = {w: {SPAM: [], BANK: []} for w in windows}
    for pair, size, hot in zip(k.PAIRS, n, alarms):
        for i in range(size):
            test[windows[i % len(windows)]][pair].append(5.0 + i if i < hot else -1.0)
    return calibration, test


class RegisteredNumbers(unittest.TestCase):
    def test_c_star_is_four_at_the_registered_shape_for_every_m(self):
        for m in range(k.MIN_CALIBRATION, k.MAX_CALIBRATION + 1):
            with self.subTest(m=m):
                self.assertEqual(k.critical_count([(21, m), (21, m)]), 4)

    def test_registered_tails(self):
        for m, at_least_4, at_least_3 in ((39, '.048', '.120'), (56, '.019', '.060')):
            tails = k.null_tail([(21, m), (21, m)])
            self.assertEqual(f'{float(tails[4]):.3f}'.lstrip('0'), at_least_4)
            self.assertEqual(f'{float(tails[3]):.3f}'.lstrip('0'), at_least_3)

    def test_short_cohorts(self):
        for m in range(k.MIN_CALIBRATION, k.MAX_CALIBRATION + 1):
            with self.subTest(m=m):
                self.assertEqual(k.critical_count([(21, m), (14, m)]), 4 if m <= 51 else 3)
                self.assertEqual(k.critical_count([(14, m), (14, m)]), 4 if m <= 40 else 3)
                self.assertEqual(k.critical_count([(7, m), (7, m)]), 3 if m <= 42 else 2)

    def test_clopper_pearson_registered_bounds(self):
        for (x, n), percent in {(0, 42): '6.9', (1, 42): '10.8', (0, 21): '13.3', (0, 3): '63.2'}.items():
            self.assertEqual(f'{100 * k.clopper_pearson_upper(x, n):.1f}', percent)
        self.assertIsNone(k.clopper_pearson_upper(0, 0))
        self.assertEqual(k.clopper_pearson_upper(3, 3), 1.0)

    def test_clopper_pearson_is_the_exact_root(self):
        for x, n in ((0, 42), (1, 42), (2, 21), (0, 3), (5, 14)):
            bound = k.clopper_pearson_upper(x, n)
            cdf = sum(comb(n, i) * bound ** i * (1 - bound) ** (n - i) for i in range(x + 1))
            self.assertAlmostEqual(cdf, .05, places=12)


class NullAgainstTheRankOracle(unittest.TestCase):
    def test_pair_tail_equals_rank_enumeration(self):
        for n, m in ((1, 1), (3, 2), (4, 5), (6, 7), (2, 9), (7, 6)):
            with self.subTest(n=n, m=m):
                self.assertEqual([k.pair_tail(n, m, x) for x in range(n + 2)], rank_oracle(n, m))

    def test_two_pair_null_equals_brute_convolution(self):
        for (n1, m1), (n2, m2) in (((3, 4), (2, 5)), ((5, 6), (4, 3)), ((0, 4), (6, 5))):
            with self.subTest(a=(n1, m1), b=(n2, m2)):
                expected = convolution_oracle(rank_oracle(n1, m1), rank_oracle(n2, m2))
                self.assertEqual(k.null_tail([(n1, m1), (n2, m2)]), expected)

    def test_critical_count_is_the_smallest_c_at_or_under_five_percent(self):
        for (n1, m1), (n2, m2) in (((3, 4), (2, 5)), ((5, 6), (4, 3)), ((6, 7), (6, 7))):
            tails = convolution_oracle(rank_oracle(n1, m1), rank_oracle(n2, m2))
            expected = min(c for c in range(1, len(tails)) if tails[c] <= Fraction(1, 20))
            self.assertEqual(k.critical_count([(n1, m1), (n2, m2)]), expected)

    def test_a_tail_of_exactly_five_percent_meets_the_level(self):
        # P(x >= 1) = n / (m + n) = 1/20 at n = 1, m = 19: c* = 1, since the level is "<= .05".
        self.assertEqual(k.null_tail([(1, 19), (0, 39)])[1], Fraction(1, 20))
        self.assertEqual(k.critical_count([(1, 19), (0, 39)]), 1)
        self.assertEqual(k.critical_count([(1, 18), (0, 39)]), 2)


class Words(unittest.TestCase):
    def test_registered_shape_three_alarms_hold_and_four_refute(self):
        held = k.decide(*cohort(alarms=(2, 1)))
        self.assertEqual((held['word'], held['X'], held['n'], held['c_star']), (k.HELD, 3, 42, 4))
        refuted = k.decide(*cohort(alarms=(2, 2)))
        self.assertEqual((refuted['word'], refuted['X'], refuted['c_star']), (k.REFUTED, 4, 4))
        self.assertIsNone(refuted['reason'])

    def test_refuted_takes_precedence_over_a_short_cohort(self):
        report = k.decide(*cohort(n=(7, 7), alarms=(3, 0)))
        self.assertEqual((report['word'], report['c_star'], report['X']), (k.REFUTED, 2, 3))

    def test_fourteen_per_pair_holds_and_thirteen_is_short(self):
        for n, word, reason in (((14, 14), k.HELD, None), ((13, 21), k.NOT_EVALUABLE, k.TEST_COHORT_SHORT),
                                ((21, 13), k.NOT_EVALUABLE, k.TEST_COHORT_SHORT),
                                ((14, 21), k.HELD, None)):
            with self.subTest(n=n):
                report = k.decide(*cohort(n=n))
                self.assertEqual((report['word'], report['reason']), (word, reason))
                self.assertEqual(report['n'], sum(n))

    def test_calibration_under_39_in_either_pair_is_not_evaluable(self):
        for m in ((38, 56), (56, 38)):
            report = k.decide(*cohort(m=m, alarms=(5, 5)))
            self.assertEqual((report['word'], report['reason']), (k.NOT_EVALUABLE, 'calibration insufficient'))
            self.assertNotIn('X', report)
        self.assertEqual(k.decide(*cohort(m=(39, 39)))['word'], k.HELD)

    def test_no_admitted_test_window(self):
        calibration, _ = cohort()
        report = k.decide(calibration, {})
        self.assertEqual((report['word'], report['reason']), (k.NOT_EVALUABLE, 'no admitted test window'))
        self.assertEqual(report['sentence'], 'K NOT EVALUABLE: no admitted test window')

    def test_alarm_is_strictly_above_the_calibration_maximum(self):
        calibration, test = cohort()
        top = max(calibration[SPAM])
        test['T1'][SPAM] = [top] * 7 + test['T1'][SPAM][7:]
        self.assertEqual(k.decide(calibration, test)['X'], 0)
        test['T1'][SPAM][0] = top + 1e-12
        self.assertEqual(k.decide(calibration, test)['X'], 1)

    def test_thresholds_are_per_pair(self):
        calibration, test = cohort()
        calibration[BANK] = [10.0 + s for s in calibration[BANK]]
        test['T1'][SPAM] = [9.0] * 7
        test['T1'][BANK] = [9.0] * 7
        report = k.decide(calibration, test)
        self.assertEqual((report['per_pair'][SPAM]['x'], report['per_pair'][BANK]['x']), (7, 0))


class UndefinedCalibrationScores(unittest.TestCase):
    """R21 A26 (RUN_STATE item 230): an undefined calibration score never shrinks m; the threshold holds."""

    HOLD = {'status': 'held', 'code': 'nonfinite_calibration_score', 'disposition': 'lead'}

    def test_an_undefined_calibration_score_holds_the_threshold(self):
        for undefined in (None, float('nan'), float('inf'), float('-inf')):
            for alarms in ((0, 0), (2, 2)):                  # a word that would hold, and one that would refute
                with self.subTest(undefined=undefined, alarms=alarms):
                    calibration, test = cohort(alarms=alarms)
                    calibration[BANK][-1] = undefined
                    report = k.decide(calibration, test)
                    self.assertEqual(report['threshold'], self.HOLD)
                    self.assertEqual(report['nonfinite_calibration'], {SPAM: 0, BANK: 1})
                    self.assertEqual(report['per_pair'], {SPAM: {'m': 56}, BANK: {'m': 56}})
                    self.assertEqual(report['admitted_test_windows'], ['T1', 'T2', 'T3'])
                    for printed in ('word', 'reason', 'sentence', 'X', 'n', 'c_star', 'alarms_by_window'):
                        self.assertNotIn(printed, report)

    def test_undefined_scores_never_shrink_m(self):
        calibration, test = cohort(m=(39, 56))
        calibration[SPAM][0] = None                          # dropping it would leave 38: calibration insufficient
        report = k.decide(calibration, test)
        self.assertEqual((report['per_pair'][SPAM]['m'], report['threshold']['code']), (39, 'nonfinite_calibration_score'))
        self.assertNotIn('reason', report)

    def test_words_that_do_not_read_the_threshold_stand(self):
        calibration, test = cohort(m=(38, 56))
        calibration[SPAM][0] = None
        short = k.decide(calibration, test)
        self.assertEqual((short['word'], short['reason'], short['per_pair'][SPAM]['m']),
                         (k.NOT_EVALUABLE, 'calibration insufficient', 38))
        calibration, _ = cohort()
        calibration[BANK][3] = float('nan')
        none = k.decide(calibration, {})
        self.assertEqual((none['word'], none['reason']), (k.NOT_EVALUABLE, 'no admitted test window'))
        self.assertNotIn('threshold', short)
        self.assertNotIn('threshold', none)
        # Neon, PR #1027 round 2 (a non-blocking note): the two early words carry the undefined count too.
        self.assertEqual((short['nonfinite_calibration'], none['nonfinite_calibration']),
                         ({SPAM: 1, BANK: 0}, {SPAM: 0, BANK: 1}))
        calibration, test = cohort(m=(38, 56))
        self.assertNotIn('nonfinite_calibration', k.decide(calibration, test))
        self.assertNotIn('nonfinite_calibration', k.decide(*cohort()))

    def test_test_scores_keep_the_finite_rule(self):
        calibration, test = cohort()
        for undefined in (None, float('nan')):
            test['T1'][SPAM][0] = undefined
            with self.subTest(undefined=undefined), self.assertRaises(ValueError):
                k.decide(calibration, test)


class Prints(unittest.TestCase):
    def test_prints_hold_every_registered_field(self):
        report = k.decide(*cohort(m=(39, 56), alarms=(2, 1)))
        self.assertEqual(report['alarms_by_window'], {'T1': {SPAM: 1, BANK: 1}, 'T2': {SPAM: 1, BANK: 0},
                                                      'T3': {SPAM: 0, BANK: 0}})
        tails = k.null_tail([(21, 39), (21, 56)])
        self.assertEqual(report['p0_at_least_observed']['exact'], f'{tails[3].numerator}/{tails[3].denominator}')
        self.assertEqual(report['per_pair'][SPAM]['tail_print_only']['exact'],
                         str(Fraction(comb(21, 2), comb(60, 2))))
        self.assertEqual(report['per_pair'][BANK]['m'], 56)
        self.assertEqual(report['fpr_statement']['w'], 2)
        self.assertEqual(report['fpr_statement']['W'], 3)
        self.assertEqual(report['positive_control'], 'k_positive_control_pending')

    def test_held_sentence_fills_the_registered_fpr_statement(self):
        report = k.decide(*cohort(m=(39, 56)))
        self.assertEqual(report['sentence'], (
            'K HELD: the carried thresholds were not refuted by the held-out test cohort (0 of 42 benign test '
            'alarms; 4 or more refutes). Per pair, the alarm threshold has a nominal marginal false-positive rate '
            'of 2.5 % (at most 1/(m+1) for exchangeable scores; m = 39, 56), 4-5 % under the registered stress '
            'simulations, and is empirically bounded at 6.9 % by the test cohort. X is a reference bound for '
            'independent members. Assuming only independent windows, the bound is 63.2 % (0 of 3 admitted test '
            'windows had any benign alarm). The physical positive control is reported separately '
            '(B10: k_positive_control_pending).'))

    def test_refuted_sentence(self):
        report = k.decide(*cohort(alarms=(4, 0)))
        self.assertTrue(report['sentence'].startswith(
            'K REFUTED: 4 of 42 benign test alarms (4 or more refutes); the calibrated thresholds do not transfer'))

    def test_an_admitted_window_without_scores_counts_in_w_denominator(self):
        calibration, test = cohort(windows=('T1', 'T2'))
        test['T4'] = {SPAM: [], BANK: []}
        report = k.decide(calibration, test)
        self.assertEqual(report['admitted_test_windows'], ['T1', 'T2', 'T4'])
        self.assertEqual(report['fpr_statement']['W'], 3)


class Refusals(unittest.TestCase):
    def test_malformed_inputs_refuse(self):
        calibration, test = cohort()
        bad = [
            ({SPAM: calibration[SPAM]}, test),
            ({**calibration, 'other': []}, test),
            ({**calibration, SPAM: [True] + calibration[SPAM][1:]}, test),
            ({**calibration, SPAM: ['0.5'] + calibration[SPAM][1:]}, test),
            ({**calibration, SPAM: [None] * 57}, test),
            ({**calibration, SPAM: scores(57)}, test),
            (calibration, {'C1': test['T1']}),
            (calibration, {'T1': {SPAM: []}}),
            (calibration, {'T1': {SPAM: [float('inf')], BANK: []}}),
        ]
        for case in bad:
            with self.assertRaises(ValueError):
                k.decide(*case)


if __name__ == '__main__':
    unittest.main()
