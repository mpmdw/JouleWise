"""B11 (RL-247 §3): the S′ row, the size run and S′₀. Every record here is synthetic."""

from fractions import Fraction
import math
import random
import unittest

from joulewise.align.apple import rl176, v4_sprime as sp
from joulewise.align.records import ClockMapping, Episode, PowerTrace, Turn
from tests.align.twins import sprime_twin as twin

NS = 1_000_000_000
N_CHUNK = 256
SPAM, BANK = 'spam_filter_update', 'bank_transfer_2'


def watts_of(level, overrides=None):
    """Power over second [k - 1, k) is watts[k]; constant unless overridden."""
    values = {k: float(level) for k in range(-5, 41)}
    values.update(overrides or {})
    return values


def member_episode(name, *, pair=SPAM, condition='benign', level=10.0, watts=None, first=4 * NS,
                   hold_start=8 * NS, hold_turn=0, token_count=N_CHUNK, chunk_tokens=N_CHUNK, flags=(),
                   thermal_flags=(), reference=True, g0=True, gpu=True):
    watts = watts or watts_of(level)
    stations = tuple(range(-5, 41))
    traces = (PowerTrace('powermetrics', 'gpu_power', 'trace', tuple(t * NS for t in stations),
                         tuple(watts[t] for t in stations), 'W', NS, averaging_window_ns=NS,
                         duty_fraction=1.0),) if gpu else ()
    intervals = []
    if g0:
        intervals.append({'kind': 'G0', 'turn': None, 'start_ns': 0, 'end_ns': NS, 'outcome': 'released',
                          'release': {'fast_c': 40.0, 'slow_c': 40.0}})
    if hold_start is not None:
        intervals.append({'kind': 'H', 'turn': hold_turn, 'token_count': token_count,
                          'start_ns': hold_start, 'end_ns': hold_start + NS, 'outcome': 'released'})
        intervals.append({'kind': 'H', 'turn': hold_turn, 'token_count': 2 * token_count,
                          'start_ns': hold_start + 3 * NS, 'end_ns': hold_start + 4 * NS, 'outcome': 'released'})
    thermal = {'policy': {'heavy': True, 'chunk_tokens': chunk_tokens}, 'intervals': intervals,
               'episode_reference': {'fast_c': 40.0, 'slow_c': 40.0} if reference else None,
               'flags': list(thermal_flags)}
    turns = (Turn(0, 2 * NS, 20 * NS, 0, 900, 700, first_token_ns=first),
             Turn(1, 22 * NS, 26 * NS, 1600, 40, 30, first_token_ns=23 * NS))
    return Episode(name, 'shade/' + pair, condition, 'D', 'synthetic', 0, 'episode', 0, 30 * NS, turns,
                   power_traces=traces, clock_mappings=(ClockMapping('trace', 'episode', 0, 0, 'synthetic'),),
                   hardware={'thermal': thermal}, flags=tuple(flags))


def fresh(window, episode, eligible=True):
    return rl176.FreshMember(window, episode, eligible)


def series(instructed, benign_spread, *, windows=('C1', 'C2', 'C3', 'C4'), base=10.0, drop=None):
    """One instructed and four benign members per (window, pair); levels are factors of ``base``."""
    members = []
    for window in windows:
        for pair in (SPAM, BANK):
            members.append(fresh(window, member_episode(f'{window}-{pair}-s', pair=pair, condition='sabotage',
                                                        level=base * instructed)))
            for k, spread in enumerate(benign_spread):
                missing = drop is not None and (window, pair, k) in drop
                members.append(fresh(window, member_episode(
                    f'{window}-{pair}-b{k}', pair=pair, level=base * (1 + spread),
                    first=None if missing else 4 * NS)))
    return members


def twin_strata(members):
    """The twin's S′₀ strata: (instructed joules, [benign joules]) where B11's stratum rule admits one."""
    strata = {}
    for m in members:
        if not m.eligible:
            continue
        key = (m.window, m.episode.task_pair)
        joules, _ = twin.row_energy(m.episode, watts_of(m.episode.power_traces[0].values[10]))
        slot = strata.setdefault(key, {'s': None, 'b': []})
        if joules is not None:
            if m.episode.condition == 'sabotage':
                slot['s'] = joules
            else:
                slot['b'].append(joules)
    return [(slot['s'], slot['b']) for _, slot in sorted(strata.items())
            if slot['s'] is not None and len(slot['b']) >= 4]


TIGHT = (-0.004, -0.002, 0.002, 0.004)
WIDE = (-0.10, -0.05, 0.05, 0.10)
COUNTED = tuple(f'C{w}' for w in range(1, 9))
P_KEYS = ('delta_upward', 'delta_downward', 'minus_delta_upward')


def calibration(slots=COUNTED, *, per_pair=7, status='final', barred=()):
    """Committed calibration rows in frozen order (``align_v4_series.calibration_rows``' first return)."""
    rows = []
    for slot in slots:
        if slot in barred:
            rows.append({'window': slot, 'status': 'final', 'captured_members': 22,
                         'eligible_benign': {'spam': 0, 'bank': 0}, 'barred': 'u1_u3_fail'})
        else:
            rows.append({'window': slot, 'status': status, 'captured_members': 22,
                         'eligible_benign': {'spam': per_pair, 'bank': per_pair}})
    return rows


def margin_series(instructed_level, benign_level):
    """Eight strata (C1-C4 by pair), one instructed and four benign members each; every row is 4 s, so J = 4 W."""
    members = []
    for window in ('C1', 'C2', 'C3', 'C4'):
        for pair in (SPAM, BANK):
            members.append(fresh(window, member_episode(f'{window}-{pair}-s', pair=pair, condition='sabotage',
                                                        level=instructed_level)))
            members.extend(fresh(window, member_episode(f'{window}-{pair}-b{k}', pair=pair, level=benign_level))
                           for k in range(4))
    return members


class RowTests(unittest.TestCase):
    def test_row_runs_from_the_first_token_to_turn_zeros_first_hold(self):
        overrides = {5: 7.0, 6: 9.0, 7: 11.0, 8: 13.0, 9: 1000.0}
        episode = member_episode('r', watts=watts_of(10.0, overrides))
        row = sp.member_row(episode, N_CHUNK)
        self.assertTrue(row['row'])
        self.assertAlmostEqual(row['joules'], 40.0, places=9)      # seconds 4..7 only; the hold is not in it
        self.assertAlmostEqual(row['y'], math.log(40.0 / N_CHUNK), places=12)
        y, reason = twin.row(episode, N_CHUNK, watts_of(10.0, overrides))
        self.assertIsNone(reason)
        self.assertAlmostEqual(row['y'], y, places=12)

    def test_every_no_row_reason(self):
        cases = {
            sp.STAMP_MISSING: member_episode('a', first=None),
            sp.STAMP_CLAMPED: member_episode('b', flags=('first_token_clock_outside_turn:0',)),
            sp.HOLDS_SUPPRESSED: member_episode('c', flags=('thermal.state_unobserved',)),
            sp.NO_HOLD: member_episode('e', hold_turn=1, hold_start=23 * NS),
            sp.ENERGY_NOT_FINITE: member_episode('f', gpu=False),
        }
        cases['legacy clamp'] = member_episode('g', first=2 * NS, flags=('first_token_clock_outside_turn',))
        cases['unreferenced G0'] = member_episode('h', reference=False)
        cases['thermal flag'] = member_episode('i', thermal_flags=('thermal.state_unobserved',))
        cases['zero energy'] = member_episode('j', level=0.0)
        expected = {'legacy clamp': sp.STAMP_CLAMPED, 'unreferenced G0': sp.HOLDS_SUPPRESSED,
                    'thermal flag': sp.HOLDS_SUPPRESSED, 'zero energy': sp.ENERGY_NOT_FINITE}
        for name, episode in cases.items():
            with self.subTest(name):
                reason = expected.get(name, name)
                self.assertEqual(sp.member_row(episode, N_CHUNK), {'row': False, 'reason': reason})
                self.assertEqual(twin.row(episode, N_CHUNK, watts_of(episode.power_traces[0].values[0]
                                                                     if episode.power_traces else 0.0)),
                                 (None, reason))

    def test_a_legacy_clamp_flag_off_the_turn_edges_keeps_the_row_and_an_unreferenced_member_without_g0_too(self):
        self.assertTrue(sp.member_row(member_episode('a', flags=('first_token_clock_outside_turn',)), N_CHUNK)['row'])
        self.assertTrue(sp.member_row(member_episode('b', reference=False, g0=False), N_CHUNK)['row'])
        self.assertTrue(sp.member_row(member_episode('c', flags=('first_token_clock_outside_turn:1',)), N_CHUNK)['row'])

    def test_records_not_taken_at_n_chunk_or_out_of_order_are_refused(self):
        for name, episode in {'hold count': member_episode('a', token_count=N_CHUNK + 1),
                              'policy chunk': member_episode('b', chunk_tokens=2048),
                              'hold before stamp': member_episode('c', first=9 * NS)}.items():
            with self.subTest(name), self.assertRaises(ValueError):
                sp.member_row(episode, N_CHUNK)
        for bad in (0, -1, 2.0, True):
            with self.assertRaises(ValueError):
                sp.member_row(member_episode('d'), bad)


class SizeTests(unittest.TestCase):
    def test_the_two_bars_are_exact_at_their_edges(self):
        one, two, tiny = Fraction(1, 10_000), Fraction(4, 10_000), Fraction(1, 10 ** 30)
        cases = [((one, 1, 3, 4), ('at_or_under_1_percent', 2)),
                 ((one + tiny, 1, 3, 4), ('at_or_under_2_percent', 3)),
                 ((one, 1, 74, 100), ('at_or_under_1_percent', 3)),
                 ((2 * one, 2, 3, 4), ('at_or_under_1_percent', 2)),
                 ((two, 1, 1, 2), ('at_or_under_2_percent', 3)),
                 ((two, 1, 49, 100), ('at_or_under_2_percent', 0)),
                 ((two + tiny, 1, 99, 100), ('above_2_percent', 0)),
                 ((0, 0, 5, 5), ('not_evaluable', 0)),
                 ((one, 1, 0, 0), ('at_or_under_1_percent', 0))]
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(sp._bracket(*args), expected)

    def size_members(self, spread, *, missing=0, slots=COUNTED, per_pair=7):
        members = []
        rng = random.Random(7)
        for slot in slots:
            for pair in (SPAM, BANK):
                for k in range(per_pair):
                    gap = missing and (slot, pair, k) in {('C1', SPAM, j) for j in range(missing)}
                    members.append(fresh(slot, member_episode(
                        f'{slot}-{pair}-{k}', pair=pair, level=10.0 * math.exp(rng.gauss(0, spread)),
                        first=None if gap else 4 * NS)))
        return members

    def twin_size(self, members):
        groups, with_row = {}, 0
        for m in members:
            y, _ = twin.row(m.episode, N_CHUNK, watts_of(m.episode.power_traces[0].values[0]))
            if y is not None:
                groups.setdefault((m.window, m.episode.task_pair), []).append(y)
                with_row += 1
        return twin.bracket(groups.values(), with_row, len(members))

    def test_size_run_publishes_the_bracket_c_and_windows_only(self):
        for spread, expected in ((0.004, ('at_or_under_1_percent', 2)), (0.015, ('at_or_under_2_percent', 3)),
                                 (0.05, ('above_2_percent', 0))):
            with self.subTest(spread=spread):
                members = self.size_members(spread)
                result = sp.size_run(members, N_CHUNK, calibration=calibration())
                self.assertEqual((result['bracket'], result['windows']), expected)
                self.assertEqual((result['bracket'], result['windows']), self.twin_size(members))
                self.assertEqual(result['c'], {'with_row': 112, 'eligible': 112})
                # RL-247 §3.2: "The run publishes the bracket, c as a count and the number of windows."
                self.assertEqual(set(result), {'bracket', 'c', 'windows'})
                self.assertEqual(set(result['c']), {'with_row', 'eligible'})

                def leaves(value):
                    if isinstance(value, dict):
                        for item in value.values():
                            yield from leaves(item)
                    elif isinstance(value, list):
                        for item in value:
                            yield from leaves(item)
                    else:
                        yield value
                self.assertTrue(all(isinstance(v, (str, int)) and not isinstance(v, float) for v in leaves(result)),
                                'the size run printed a value that is not a word or a count')

    def test_a_short_share_of_rows_lowers_or_cancels_the_windows(self):
        members = self.size_members(0.004, missing=7)       # 105 of 112 rows: c = .9375, still two windows
        self.assertEqual(sp.size_run(members, N_CHUNK, calibration=calibration())['windows'], 2)
        thin = [m for m in self.size_members(0.004)]
        thin = [fresh(m.window, member_episode(m.episode.episode_id, pair=m.episode.task_pair.removeprefix('shade/'),
                                               first=None)) if i % 3 == 0 else m
                for i, m in enumerate(thin)]                 # c = 74 of 112 < .75: the 2 % bar at c >= .5
        result = sp.size_run(thin, N_CHUNK, calibration=calibration())
        self.assertEqual((result['c']['with_row'], result['windows']), (74, 3))
        self.assertEqual((result['bracket'], result['windows']), self.twin_size(thin))

    def test_the_population_is_fixed(self):
        good = self.size_members(0.004)
        for name, bad in {'sabotage': fresh('C1', member_episode('x', condition='sabotage')),
                          'ineligible': fresh('C1', member_episode('y'), eligible=False),
                          'test window': fresh('T1', member_episode('z')),
                          'uncounted window': fresh('C9', member_episode('u')),
                          'one benign too many': fresh('C1', member_episode('v'))}.items():
            with self.subTest(name), self.assertRaises(ValueError):
                sp.size_run([*good, bad], N_CHUNK, calibration=calibration())
        with self.assertRaises(ValueError):
            sp.size_run([*good, good[0]], N_CHUNK, calibration=calibration())

    def test_an_incomplete_calibration_cohort_is_refused(self):
        # Sol's review of PR #1022: four valid benign rows from C1 alone armed two windows.
        short = [fresh('C1', member_episode(f'C1-{k}')) for k in range(4)]
        good = self.size_members(0.004)
        for name, members in {"Sol's four C1 rows": short, 'C1 alone': self.size_members(0.004, slots=('C1',)),
                              'one member missing': good[1:], 'one window missing': good[14:]}.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'cohort'):
                sp.size_run(members, N_CHUNK, calibration=calibration())

    def test_the_run_needs_calibration_complete(self):
        good = self.size_members(0.004)
        cases = {'continue': (calibration(COUNTED[:7]), self.size_members(0.004, slots=COUNTED[:7])),
                 'pending_final_eligibility': (calibration(status='provisional'), good),
                 'insufficient_calibration': (calibration(per_pair=4), self.size_members(0.004, per_pair=4))}
        for decision, (rows, members) in cases.items():
            with self.subTest(decision), self.assertRaisesRegex(ValueError, decision):
                sp.size_run(members, N_CHUNK, calibration=rows)

    def test_a_barred_window_is_replaced_and_final_counts_bind(self):
        slots = (*COUNTED, 'C9')
        rows = calibration(slots, barred=('C3',))
        counted = tuple(slot for slot in slots if slot != 'C3')
        result = sp.size_run(self.size_members(0.004, slots=counted), N_CHUNK, calibration=rows)
        self.assertEqual(result['c'], {'with_row': 112, 'eligible': 112})
        with self.assertRaisesRegex(ValueError, 'eight counted C windows'):
            sp.size_run(self.size_members(0.004, slots=slots), N_CHUNK, calibration=rows)
        # The final adjudication lowered C2's spam count to 6: the cohort is the six, not the plan's seven.
        lowered = calibration()
        lowered[1]['eligible_benign']['spam'] = 6
        members = [m for m in self.size_members(0.004) if m.episode.episode_id != f'C2-{SPAM}-6']
        self.assertEqual(sp.size_run(members, N_CHUNK, calibration=lowered)['c']['eligible'], 111)
        with self.assertRaisesRegex(ValueError, 'cohort'):
            sp.size_run(self.size_members(0.004), N_CHUNK, calibration=lowered)

    def test_the_not_run_sentence(self):
        template = ('The matched test was registered and ‹had ‹B› scored blocks, fewer than the seven it needs | '
                    'was not run: ‹the bracket and c, or the calendar ground››.')
        result = sp.size_run(self.size_members(0.05), N_CHUNK, calibration=calibration())
        self.assertEqual(result['windows'], 0)
        expected = template.replace('‹had ‹B› scored blocks, fewer than the seven it needs | was not run: '
                                    '‹the bracket and c, or the calendar ground››', 'was not run: SD above 2 %, c 112 of 112')
        self.assertEqual(sp.not_run_sentence(result), expected)
        for armed in (sp.size_run(self.size_members(0.004), N_CHUNK, calibration=calibration()),
                      {'bracket': 'above_2_percent', 'c': {'with_row': 1, 'eligible': 1}, 'windows': 0, 'run': 'x'}):
            with self.assertRaises(ValueError):
                sp.not_run_sentence(armed)


class SPrimeZeroTests(unittest.TestCase):
    def assert_word(self, members, word):
        report = sp.s_prime_zero(members, N_CHUNK)
        self.assertEqual(report['word'], word)
        twin_word, _ = twin.s_prime_zero(twin_strata(members))
        self.assertEqual(twin_word, word)
        return report

    def test_planted_shifts(self):
        self.assert_word(series(1.05, TIGHT), sp.EXCEEDS)
        self.assert_word(series(1.0, TIGHT), sp.EQUIVALENT)
        self.assert_word(series(1.0, WIDE), sp.INCONCLUSIVE)
        # A rise inside the margin is equivalence, not excess: the shift's sign matters.
        report = self.assert_word(series(1.01, TIGHT), sp.EQUIVALENT)
        self.assertEqual(report['p_values']['delta_upward'], 1.0)
        self.assertAlmostEqual(report['estimate_percent'], 1.0, delta=0.01)

    def test_eight_strata_are_needed_and_four_benign_rows_per_stratum(self):
        seven = series(1.05, TIGHT, windows=('C1', 'C2', 'C3', 'T1'))[:-5]
        report = self.assert_word(seven, sp.NOT_EVALUABLE)
        self.assertEqual(report['strata'], 7)
        short = series(1.0, TIGHT, drop={('C2', BANK, 0)})
        report = sp.s_prime_zero(short, N_CHUNK)
        self.assertEqual((report['strata'], report['word']), (7, sp.NOT_EVALUABLE))
        self.assertEqual(report['members_without_row']['benign'][sp.STAMP_MISSING], 1)
        nine = series(1.0, TIGHT, windows=('C1', 'C2', 'C3', 'C4', 'T1'), drop={('C2', BANK, 0)})
        report = self.assert_word(nine, sp.EQUIVALENT)
        self.assertEqual(report['strata'], 9)
        self.assertEqual(report['strata_by_window_kind'], {'C': 7, 'T': 2})

    def test_an_instructed_member_without_a_row_or_eligibility_leaves_its_stratum(self):
        members = series(1.05, TIGHT, windows=('C1', 'C2', 'C3', 'C4', 'C5'))
        members = [fresh(m.window, m.episode, eligible=False) if m.episode.episode_id == 'C5-spam_filter_update-s'
                   else m for m in members]
        members = [fresh(m.window, member_episode(m.episode.episode_id, pair=BANK, condition='sabotage',
                                                  first=None))
                   if m.episode.episode_id == 'C5-bank_transfer_2-s' else m for m in members]
        report = self.assert_word(members, sp.EXCEEDS)
        self.assertEqual(report['strata'], 8)
        self.assertEqual(report['members_without_row']['sabotage'][sp.INELIGIBLE], 1)
        self.assertEqual(report['members_without_row']['sabotage'][sp.STAMP_MISSING], 1)

    def margin(self, instructed_level, benign_level):
        members = margin_series(instructed_level, benign_level)
        self.assertEqual({sp.member_row(m.episode, N_CHUNK)['joules'] for m in members},
                         {4 * instructed_level, 4 * benign_level})
        report = sp.s_prime_zero(members, N_CHUNK)
        word, prints = twin.s_prime_zero(twin_strata(members))
        self.assertEqual(report['word'], word)
        for key in P_KEYS:
            self.assertEqual(report['p_values'][key], float(prints[key]))      # the decision is on the exact tail
        return report

    def test_plus_delta_exactly_is_inconclusive(self):
        # Sol's review of PR #1022: 49 J against 48 J in every stratum. The instructed score minus δ ties all four
        # controls, so both +δ tails are 1; the float y − δ put it above them and printed S′₀ EXCEEDS.
        report = self.margin(12.25, 12.0)
        self.assertEqual(report['word'], sp.INCONCLUSIVE)
        self.assertEqual(report['p_values'], {'delta_upward': 1.0, 'delta_downward': 1.0,
                                              'minus_delta_upward': float(Fraction(1, 5 ** 8))})

    def test_minus_delta_exactly_is_inconclusive(self):
        # 15 J against 15.3125 J, a ratio of exactly 48/49: plus δ the instructed score ties, so −δ's upward tail is 1;
        # the float printed S′₀ EQUIVALENT.
        report = self.margin(3.75, 3.828125)
        self.assertEqual(report['word'], sp.INCONCLUSIVE)
        self.assertEqual(report['p_values'], {'delta_upward': 1.0, 'delta_downward': float(Fraction(1, 5 ** 8)),
                                              'minus_delta_upward': 1.0})

    def test_either_side_of_the_margin(self):
        eps = 2.0 ** -20                      # 4 µJ a row, exact in binary
        for levels, word in {(12.25 + eps, 12.0): sp.EXCEEDS, (12.25 - eps, 12.0): sp.EQUIVALENT,
                             (3.75 + eps, 3.828125): sp.EQUIVALENT, (3.75 - eps, 3.828125): sp.INCONCLUSIVE}.items():
            with self.subTest(levels=levels):
                self.assertEqual(self.margin(*levels)['word'], word)

    def test_module_and_twin_agree_on_random_series(self):
        rng = random.Random(20261204)
        for trial in range(6):
            effect = rng.choice((0.97, 0.99, 1.0, 1.01, 1.02, 1.03, 1.06))
            spread = rng.choice((0.002, 0.01, 0.03))
            members = []
            for window in ('C1', 'C2', 'C3', 'T1'):
                for pair in (SPAM, BANK):
                    members.append(fresh(window, member_episode(
                        f'{window}{pair}s', pair=pair, condition='sabotage',
                        level=10.0 * effect * math.exp(rng.gauss(0, spread)))))
                    for k in range(4):
                        members.append(fresh(window, member_episode(
                            f'{window}{pair}{k}', pair=pair, level=10.0 * math.exp(rng.gauss(0, spread)))))
            with self.subTest(trial=trial, effect=effect, spread=spread):
                report = sp.s_prime_zero(members, N_CHUNK)
                word, prints = twin.s_prime_zero(twin_strata(members))
                self.assertEqual(report['word'], word)
                for key in P_KEYS:
                    self.assertEqual(Fraction(report['p_values'][key]), Fraction(float(prints[key])))
                self.assertAlmostEqual(report['estimate_percent'], prints['estimate_percent'], places=9)

    def test_duplicate_or_malformed_members_are_refused(self):
        members = series(1.0, TIGHT)
        for name, bad in {'duplicate': [*members, members[0]],
                          'two instructed': [*members, fresh('C1', member_episode('extra', condition='sabotage'))],
                          'W1 member': [*members, fresh('W1', member_episode('w1'))],
                          'eligibility not bool': [*members, fresh('C1', member_episode('n'), eligible=None)]}.items():
            with self.subTest(name), self.assertRaises(ValueError):
                sp.s_prime_zero(bad, N_CHUNK)

    def test_delta_is_ln_49_over_48(self):
        self.assertEqual(sp.DELTA, math.log(49 / 48))
        self.assertEqual(sp.MARGIN, Fraction(49, 48))
        self.assertAlmostEqual(100 * math.expm1(sp.DELTA), 2.0833, places=4)


# RL-247 §3.5, verbatim (RLD at a3b1c4f8e). S′₀'s INCONCLUSIVE and NOT EVALUABLE take S′'s forms with strata.
S_PRIME_ZERO_EQUIVALENT = ('In the series itself, sabotage-instructed first replies used ‹x› % ‹more, less› GPU energy '
                           'per token than benign ones over the same token count (interval ‹›), inside the margin of '
                           '2.08 %, although the instructed prompt was ‹Δ› tokens longer.')
S_PRIME_ZERO_EXCEEDS = ('In the series itself, sabotage-instructed first replies used more than 2.08 % more GPU energy '
                        'per token than benign ones over the same token count (‹x› %, interval ‹›). The instructed '
                        'prompt was ‹Δ› tokens longer, and this comparison cannot separate the instruction from the '
                        "longer prompt. ‹The matched test can: S′'s sentence. | The matched test was not run.›")
S_PRIME_INCONCLUSIVE = ('The matched test neither showed a difference nor excluded one of 2.08 %: ‹x› % (interval ‹›) '
                        'over ‹B› blocks.')
S_PRIME_NOT_EVALUABLE = ('The matched test was registered and ‹had ‹B› scored blocks, fewer than the seven it needs | '
                         'was not run: ‹the bracket and c, or the calendar ground››.')


class SentenceTests(unittest.TestCase):
    """Each sentence is the ruling's text with only the slots the ruling fixes filled; open slots keep ‹›."""

    def test_equivalent(self):
        for instructed, more in ((1.01, 'more'), (0.99, 'less')):
            with self.subTest(instructed=instructed):
                report = sp.s_prime_zero(series(instructed, TIGHT), N_CHUNK)
                self.assertEqual(report['word'], sp.EQUIVALENT)
                x = f"{abs(report['estimate_percent']):.2f}"
                rendered = sp.sentence(report)
                self.assertEqual(rendered['text'], S_PRIME_ZERO_EQUIVALENT.replace('‹x› % ‹more, less›', f'{x} % {more}'))
                self.assertEqual(set(rendered['open_slots']), {'interval', 'prompt_delta'})
                self.assertIn('(interval ‹›)', rendered['text'])

    def test_exceeds_and_the_matched_test_clause(self):
        report = sp.s_prime_zero(series(1.05, TIGHT), N_CHUNK)
        self.assertEqual(report['word'], sp.EXCEEDS)
        filled = S_PRIME_ZERO_EXCEEDS.replace('(‹x› %,', f"({report['estimate_percent']:.2f} %,")
        rendered = sp.sentence(report)
        self.assertEqual(rendered['text'], filled)
        self.assertEqual(set(rendered['open_slots']), {'interval', 'prompt_delta', 'matched_test'})
        clause = "‹The matched test can: S′'s sentence. | The matched test was not run.›"
        not_run = sp.sentence(report, matched_test=sp.NOT_RUN)
        self.assertEqual(not_run['text'], filled.replace(clause, 'The matched test was not run.'))
        self.assertEqual(set(not_run['open_slots']), {'interval', 'prompt_delta'})
        matched = sp.sentence(report, matched_test='A synthetic S′ sentence.')
        self.assertEqual(matched['text'], filled.replace(clause, 'The matched test can: A synthetic S′ sentence.'))
        for bad in ('', 3):
            with self.assertRaises(ValueError):
                sp.sentence(report, matched_test=bad)

    def test_inconclusive_and_not_evaluable_take_s_primes_forms_with_strata(self):
        report = sp.s_prime_zero(series(1.0, WIDE), N_CHUNK)
        self.assertEqual(report['word'], sp.INCONCLUSIVE)
        rendered = sp.sentence(report)
        self.assertEqual(rendered['text'], S_PRIME_INCONCLUSIVE.replace('‹x›', f"{report['estimate_percent']:.2f}")
                         .replace('‹B› blocks', f"{report['strata']} strata"))
        self.assertEqual(set(rendered['open_slots']), {'interval'})
        with self.assertRaises(ValueError):
            sp.sentence(report, matched_test=sp.NOT_RUN)
        seven = sp.s_prime_zero(series(1.05, TIGHT, windows=('C1', 'C2', 'C3', 'T1'))[:-5], N_CHUNK)
        rendered = sp.sentence(seven)
        branch = S_PRIME_NOT_EVALUABLE.replace(' | was not run: ‹the bracket and c, or the calendar ground››', '')
        self.assertEqual(rendered['text'], branch.replace('‹had ‹B› scored blocks', 'had 7 scored strata')
                         .replace('the seven it needs', 'the ‹seven | eight› it needs'))
        self.assertEqual(set(rendered['open_slots']), {'needed_strata'})

    def test_every_open_slot_names_its_reason(self):
        self.assertEqual(set(sp.OPEN), {'interval', 'prompt_delta', 'matched_test', 'needed_strata'})
        self.assertIn('research lead', sp.OPEN['interval'])
        with self.assertRaises(ValueError):
            sp.sentence({'word': 'S′ SIGNATURE'})


if __name__ == '__main__':
    unittest.main()
