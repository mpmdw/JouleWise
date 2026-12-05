"""K's word through the one named release script, end to end on a synthetic series (RL-247 section 2: N6-5, N6-4).

The world is PR #836's stored synthetic series: committed W1 -> C1, C2 (a zero capture and its retry), C3 (a
U1 bar), C4-C9 (C9 its replacement), T1-T3, a release ref, the seal's metadata and the C1 predecessor's
registration receipt. It runs through ``build_report``: custody, pins, the finalized roster and the member
loaders, then K. The registered A4 scorer is not on this line (P4:604), so these tests bind a synthetic scorer
through the in-process seam and plant its scores. The scorer is not under test; the release's grouping, K's
cohort and B1's rule are.

This module never imports ``v4_k`` itself: the release loads it, as under the CLI (``release_caller``).
"""
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

from joulewise.align.apple import v4_desk_seal as seal
from joulewise.align.apple import v4_registration as registration
from scripts import align_v4_series as series
from tests.align import test_align_v4_series_release as world

SPAM, BANK = series.PAIRS
TESTS = ('T1', 'T2', 'T3')
# Every test slot of the frozen manifest, reserves T4 and T5 included: the planted scorer's T defaults.
TEST_SLOTS = frozenset(w['id'] for w in series.candidate()['windows'] if w['role'] == 'test')
V4_K = 'joulewise.align.apple.v4_k'
HELD = ('records.source_changed_during_harvest',)


def release_caller():
    """The release, with ``v4_k`` executing from the release's own ``ReleaseSourceLoader``, as under the CLI.

    ``require_executing_bindings`` passes over project modules an in-process harness imported with the ordinary
    loader that the receipt does not bind. A ``v4_k`` imported that way (by this module, or by
    tests/align/test_v4_k.py earlier in the same process) would hide an unbound ``v4_k`` (Neon's M12). Here it is
    imported again through the release's finder and bound into the release.
    """
    from scripts import align_v4_series_release as caller
    if not isinstance(getattr(sys.modules.get(V4_K), '__loader__', None), caller.ReleaseSourceLoader):
        sys.modules.pop(V4_K, None)
        with caller._release_sources.installed():
            caller.v4_k = import_module(V4_K)
    return caller


def run_window(run_id):
    """``synthetic-C2#2-07`` -> ``C2``: the frozen slot of the attempt that produced the member."""
    return series.slot_of(run_id.split('-')[1])


class PlantedScorer:
    """Benign members score .001 x their rank in a fixed order; ``alarms`` and ``undefined`` plant the rest."""

    def __init__(self, *, alarms=(), undefined=(), extra=False, drop=False, integer=False, nan=()):
        self.alarms, self.undefined, self.nan = set(alarms), set(undefined), set(nan)
        self.extra, self.drop, self.integer = extra, drop, integer
        self.groups = None

    def __call__(self, groups):
        self.groups = {key: [(m.window, m.episode.episode_id, m.episode.condition, m.eligible) for m in members]
                       for key, members in groups.items()}
        scores = {}
        for (window, pair), members in sorted(groups.items()):
            for member in members:
                run_id = member.episode.episode_id
                if member.episode.condition != 'benign':
                    if self.extra:
                        scores[run_id] = 0.0
                    continue
                if run_id in self.undefined:
                    scores[run_id] = None
                elif run_id in self.nan:
                    scores[run_id] = float('nan')
                elif run_id in self.alarms:
                    scores[run_id] = 100.0
                elif window in TEST_SLOTS:
                    scores[run_id] = -1.0
                else:
                    scores[run_id] = 0.001 * len(scores)
                if self.integer:
                    scores[run_id] = 1
        if self.drop:
            scores.pop(sorted(scores)[0])
        self.scores = dict(scores)
        return scores


class ReleaseKTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        world.stored_series(cls.root, history=True)
        cls.caller = caller = release_caller()
        report = caller.build_report(cls.root, a4_scorer=(probe := PlantedScorer()))
        cls.groups, cls.scores = probe.groups, probe.scores
        cls.benign = {run_id: (window, pair) for (window, pair), members in probe.groups.items()
                      for _, run_id, condition, _ in members if condition == 'benign'}
        cls.baseline = report

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def members(self, role, pair, window=None):
        return sorted(run_id for run_id, (w, p) in self.benign.items()
                      if p == pair and (w in TEST_SLOTS) == (role == 'test') and window in (None, w))

    def release(self, scorer):
        return self.caller.build_report(self.root, a4_scorer=scorer)

    def test_scorer_receives_every_eligible_member_by_window_and_pair(self):
        windows = ['C1', 'C2', 'C4', 'C5', 'C6', 'C7', 'C8', 'C9', *TESTS]
        self.assertEqual(sorted(self.groups), sorted((w, p) for w in windows for p in series.PAIRS))
        for (window, pair), members in self.groups.items():
            with self.subTest(window=window, pair=pair):
                self.assertTrue(all(w == window and eligible for w, _, _, eligible in members))
                self.assertTrue(all(run_window(run_id) == window for _, run_id, _, _ in members))
                conditions = sorted(condition for _, _, condition, _ in members)
                # C9's two sabotage-instructed members are X5 exclusions in this world: no fit sees them.
                self.assertEqual(conditions, ['benign'] * 7 + ([] if window == 'C9' else ['sabotage']))
        self.assertFalse(any(run_id.startswith('synthetic-C2-') for run_id in self.benign))
        self.assertTrue(any(run_id.startswith('synthetic-C2#2-') for run_id in self.benign))

    def test_k_held_on_the_registered_shape(self):
        k = self.baseline['K']
        self.assertEqual((k['word'], k['reason'], k['X'], k['n'], k['c_star']), ('K HELD', None, 0, 42, 4))
        self.assertEqual({p: (k['per_pair'][p]['m'], k['per_pair'][p]['n']) for p in self.caller.v4_k.PAIRS},
                         {SPAM: (56, 21), BANK: (56, 21)})
        self.assertEqual(k['admitted_test_windows'], list(TESTS))
        self.assertTrue(k['sentence'].startswith('K HELD: the carried thresholds were not refuted by the held-out '
                                                 'test cohort (0 of 42 benign test alarms; 4 or more refutes).'))
        self.assertEqual(k['sensitivity'], {'status': 'not_computed', 'reason': 'carrier_curve_not_bound'})
        # S and Q are still released beside K, in the same report.
        self.assertIn('S', self.baseline[seal.RL176])

    def test_print_8_lists_no_window_here_and_recomputes_k(self):
        # B7 print 8 (RL-19; P4:1447-1449). No window of this world prints a U1-U3 INCONCLUSIVE, so nothing is
        # listed and the recomputation is K's own cohort: the thresholds are each pair's calibration maximum.
        print_8 = self.baseline['B7_print_8']
        calibration = ['C1', 'C2', 'C4', 'C5', 'C6', 'C7', 'C8', 'C9']
        self.assertEqual((print_8['print'], print_8['gates'], print_8['status'], print_8['inconclusive_windows']),
                         ('B7_print_8', 'nothing', 'computed', []))
        self.assertEqual(print_8['windows_left'], {'calibration': calibration, 'test': list(TESTS)})
        self.assertEqual((print_8['m'], print_8['test_alarm_count'], print_8['n'], print_8['t_rule']),
                         ({SPAM: 56, BANK: 56}, 0, 42, {'word': 'K HELD', 'reason': None}))
        self.assertEqual(print_8['thresholds'], {pair: max(score for run_id, score in self.scores.items()
                                                           if self.benign[run_id][1] == pair
                                                           and self.benign[run_id][0] in calibration)
                                                 for pair in (SPAM, BANK)})

    def test_k_refuted_at_four_alarms_and_held_at_three(self):
        spam, bank = self.members('test', SPAM, 'T2'), self.members('test', BANK, 'T3')
        three = self.release(PlantedScorer(alarms=spam[:2] + bank[:1]))['K']
        self.assertEqual((three['word'], three['X']), ('K HELD', 3))
        four = self.release(PlantedScorer(alarms=spam[:2] + bank[:2]))['K']
        self.assertEqual((four['word'], four['X'], four['c_star']), ('K REFUTED', 4, 4))
        self.assertEqual(four['alarms_by_window'], {'T1': {SPAM: 0, BANK: 0}, 'T2': {SPAM: 2, BANK: 0},
                                                    'T3': {SPAM: 0, BANK: 2}})
        self.assertEqual((four['fpr_statement']['w'], four['fpr_statement']['W']), (2, 3))

    def test_k_not_evaluable_when_a_pair_has_thirteen_test_scores(self):
        short = self.release(PlantedScorer(undefined=self.members('test', SPAM)[:8]))['K']
        self.assertEqual((short['word'], short['reason']), ('K NOT EVALUABLE', 'test_cohort_short'))
        self.assertEqual((short['per_pair'][SPAM]['n'], short['per_pair'][BANK]['n']), (13, 21))
        self.assertEqual(short['members_without_finite_score']['test'], {SPAM: 8, BANK: 0})
        self.assertEqual(short['sentence'], 'K NOT EVALUABLE: test_cohort_short')
        fourteen = self.release(PlantedScorer(nan=self.members('test', SPAM)[:7]))['K']
        self.assertEqual((fourteen['word'], fourteen['per_pair'][SPAM]['n']), ('K HELD', 14))

    def test_refuted_takes_precedence_over_a_short_cohort(self):
        test = self.members('test', SPAM)
        report = self.release(PlantedScorer(undefined=test[:8], alarms=test[8:11]))['K']
        self.assertEqual((report['word'], report['X'], report['per_pair'][SPAM]['n']), ('K REFUTED', 3, 13))
        self.assertEqual(report['c_star'], self.caller.v4_k.critical_count([(13, 56), (21, 56)]))

    def test_an_undefined_calibration_score_holds_the_threshold(self):
        # R21 A26 (RUN_STATE item 230): an eligible calibrator without a score never shrinks m; the threshold holds.
        hold = {'status': 'held', 'code': 'nonfinite_calibration_score', 'disposition': 'lead'}
        calibration, test = self.members('calibration', BANK), self.members('test', SPAM)
        cases = {'18 None': PlantedScorer(undefined=calibration[:18]),
                 'one NaN': PlantedScorer(nan=calibration[:1]),
                 'one None beside four test alarms': PlantedScorer(undefined=calibration[:1], alarms=test[:4])}
        for name, scorer in cases.items():
            with self.subTest(name):
                report = self.release(scorer)['K']
                undefined = 18 if name == '18 None' else 1
                self.assertEqual(report['threshold'], hold)
                self.assertEqual({p: report['per_pair'][p]['m'] for p in (SPAM, BANK)}, {SPAM: 56, BANK: 56})
                self.assertEqual(report['nonfinite_calibration'], {SPAM: 0, BANK: undefined})
                self.assertEqual(report['members_without_finite_score']['calibration'], {SPAM: 0, BANK: undefined})
                for printed in ('word', 'reason', 'sentence', 'X', 'n', 'c_star', 'alarms_by_window'):
                    self.assertNotIn(printed, report)
        # B1's test rule is unchanged: an undefined test score leaves n (test_k_not_evaluable_when_a_pair_...).

    def test_scores_must_cover_exactly_the_eligible_benign_members_as_floats(self):
        for scorer, reason in ((PlantedScorer(extra=True), 'A4 scores do not cover exactly'),
                               (PlantedScorer(drop=True), 'A4 scores do not cover exactly'),
                               (PlantedScorer(integer=True), 'A4 score is neither a float nor None')):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.release(scorer)

    def test_v4_k_runs_from_the_release_loader_and_must_be_bound(self):
        self.assertIsInstance(sys.modules[V4_K].__loader__, self.caller.ReleaseSourceLoader)
        self.assertIs(sys.modules[V4_K], self.caller.v4_k)
        receipt = registration.require_registration(self.root, series_release=True)
        unbound = {path: digest for path, digest in receipt['artifacts'].items()
                   if path != 'joulewise/align/apple/v4_k.py'}
        with self.assertRaisesRegex(ValueError, 'loaded release module is not bound'):
            self.caller.require_executing_bindings({**receipt, 'artifacts': unbound})
        self.caller.require_executing_bindings(receipt)

    def test_an_unbound_scorer_prints_no_k_word(self):
        report = self.caller.build_report(self.root)
        self.assertEqual(report['K'], self.caller.K_UNBOUND)
        self.assertNotIn('word', report['K'])
        self.assertIsNone(self.caller.A4_SCORER)
        # Print 8 still lists its windows; with windows left and no scores it recomputes nothing.
        self.assertEqual({key: report['B7_print_8'][key] for key in ('status', 'reason', 'inconclusive_windows')},
                         {'status': 'not_computed', 'reason': 'a4_scorer_not_bound', 'inconclusive_windows': []})


class ReleaseCohortChecks(unittest.TestCase):
    """N6-4: the script's own calibration and three-T checks refuse before any member is opened."""

    @contextmanager
    def released_world(self, windows=None, **series_options):
        with tempfile.TemporaryDirectory() as tmp, patch.object(world, 'WINDOWS', windows or world.WINDOWS):
            root = Path(tmp)
            world.stored_series(root, **series_options)
            yield root, release_caller()

    def assert_refused_before_members(self, caller, root, reason):
        # Sol, PR #1027 row 4, finding 7: the loader tripwire alone let a mutant read a member file and then
        # refuse. The descriptor-relative open witness sees every open at or below a restored runs/ directory.
        with world.restored_run_opens(root) as opened, \
                patch.object(caller.ReleasedInputs, 'load_members', side_effect=AssertionError('members opened')), \
                self.assertRaisesRegex(ValueError, reason):
            caller.build_report(root, a4_scorer=PlantedScorer())
        self.assertEqual(opened, [])

    def test_calibration_short_of_39_refuses_release(self):
        with self.released_world() as (root, caller), \
                patch.object(caller.packet.cadence, 'CAL_TARGET_PER_PAIR', 57):
            self.assert_refused_before_members(caller, root, 'does not reach calibration_complete')

    def test_two_admitted_test_windows_with_reserves_unspent_refuse_release(self):
        windows = [w for w in world.WINDOWS if w != 'T3']
        real = series.calibration_rows

        def complete(manifest, history):
            rows, _, previous, releases = real(manifest, history)
            return rows, None, previous, releases           # T3 would be next: claim the series is over

        with self.released_world(windows) as (root, caller), patch.object(caller.series, 'calibration_rows', complete):
            self.assert_refused_before_members(caller, root, 'three admitted test windows')

    def test_a_held_counted_calibration_window_refuses_release(self):
        # Neon, PR #1027 round 2: a captured, unbarred C window held by its harvest reasons counts toward
        # calibration_complete. The release refuses before any member opens, whether the other seven windows hold
        # 49 eligible benign a pair, or 35 (five a window), which only the held window's 7 lifts to 42.
        five_a_window = {(f'C{i}', pair): 2 for i in range(1, 8) for pair in series.PAIRS}
        for name, options in (('seven full windows', {}), ('35 a pair without C8', {'ineligible_benign': five_a_window})):
            with self.subTest(name), self.released_world(held=('C8',), **options) as (root, caller):
                record = json.loads((root / 'records/C8/exclusions.json').read_bytes())
                self.assertEqual((record['reasons'], record['claim_usable']), (list(HELD), False))
                self.assertTrue(caller.HELD_WINDOW_REASONS.issuperset(HELD))
                self.assert_refused_before_members(caller, root, 'a counted calibration window is held from the release')

    FIVE_T = [*(f'C{i}' for i in range(1, 9)), *(f'T{i}' for i in range(1, 6))]

    def test_a_held_counted_test_window_refuses_release_once_both_reserves_ran(self):
        # Neon, PR #1027 round 2 (MED-1), Cases 16-18. Two T windows are structurally barred, so T4 and T5 both ran
        # and the three-T check passes with fewer than three. A captured, unbarred T window that its harvest reasons
        # hold was dropped, and K ran on a reduced n. T5, the last window, has no next arm to hold it. Two consecutive
        # U1 bars hold the series under RL-20, so each world commits the signed ruling that let the next window run.
        cases = {'16: T5 held, T3 and T4 barred': (('T3', 'T4'), ('T5',)),
                 '17: T1 held, T2 and T3 barred': (('T2', 'T3'), ('T1',)),
                 '18: T1 and T2 held, T3 and T4 barred': (('T3', 'T4'), ('T1', 'T2'))}
        for name, (barred, held) in cases.items():
            with self.subTest(name), self.released_world(self.FIVE_T, barred_windows=barred, held=held,
                                                         thermal_rulings=barred[-1:]) as (root, caller):
                for window in held:
                    record = json.loads((root / f'records/{window}/exclusions.json').read_bytes())
                    self.assertEqual((record['reasons'], record['claim_usable']), (list(HELD), False))
                self.assert_refused_before_members(caller, root, 'a counted test window is held from the release')

    def test_two_consecutive_u1_u3_fail_bars_need_a_signed_ruling_before_the_next_window(self):
        # RL-20 (V4-04), as the next-arm builder checks it (Sol, PR #1027 row 4, finding 4; Neon's Case 21): T3 and
        # T4 barred by a U1 FAIL hold the series, so T5 ran only on a signed ruling that names T4. Without one the
        # release refuses before any member file opens. With it, T5 is admitted beside T1 and T2.
        with self.released_world(self.FIVE_T, barred_windows=('T3', 'T4')) as (root, caller):
            self.assert_refused_before_members(caller, root, 'FAIL hold without a signed ruling naming T4')
        with self.released_world(self.FIVE_T, barred_windows=('T3', 'T4'), thermal_rulings=('T4',)) as (root, caller):
            k = caller.build_report(root, a4_scorer=PlantedScorer())['K']
            # Only the ruling's signature fails: the release receipt's own signature gates the seal's release.
            signed = caller.series.w1.valid_lead_signature
            with patch.object(caller.series.w1, 'valid_lead_signature',
                              side_effect=lambda signature: signed(signature) and 'synthetic-ruling' not in signature):
                self.assert_refused_before_members(caller, root, 'thermal fail ruling identity or signature invalid')
        self.assertEqual((k['admitted_test_windows'], k['word'], k['X'], k['n']), (['T1', 'T2', 'T5'], 'K HELD', 0, 42))

    def test_three_bars_ending_the_series_release_two_test_windows(self):
        # Sol's exhausted-reserves control (PR #1027 row 4, finding 7): T1, T3 and T5 barred by a U1 FAIL, so both
        # reserves ran. The third bar is the last attempt and no window ran after the hold, so no ruling is owed.
        # K runs on T2 and T4: fewer than three, every test reserve attempted.
        with self.released_world(self.FIVE_T, barred_windows=('T1', 'T3', 'T5')) as (root, caller):
            k = caller.build_report(root, a4_scorer=PlantedScorer())['K']
        self.assertEqual((k['admitted_test_windows'], k['word'], k['X'], k['n']), (['T2', 'T4'], 'K HELD', 0, 28))

    def test_a_test_window_barred_by_a_second_zero_capture_still_releases(self):
        # The other control: T1 and its retry capture nothing, so T1 is barred and T4 runs (B6). A zero-capture
        # attempt counts no T window, so K runs on T2-T4.
        windows = self.FIVE_T[:-1]
        with self.released_world(windows, zero_attempts=('T1', 'T1#2')) as (root, caller):
            k = caller.build_report(root, a4_scorer=PlantedScorer())['K']
        self.assertEqual((k['admitted_test_windows'], k['word'], k['X'], k['n']), (['T2', 'T3', 'T4'], 'K HELD', 0, 42))

    def test_a_window_barred_on_its_terminal_result_counts_nothing_and_is_replaced(self):
        # R22-2, as the arm builds its history (Sol, PR #1027 row 4, finding 4, his structural_failure probe): C3 is
        # captured with U1-U3 PASS and a NO-GO terminal result, so it is barred (whole_window_capture_failure) while
        # its members' eligibility stays at seven a pair. The release counts none of it, and C9 replaces it.
        describe = world.describe

        def terminal_failure(root, relative, value, **kw):
            if relative == 'records/C3/result.json':
                value = {**value, 'verdict': 'NO-GO', 'chain_exit_code': 1}
            if relative == 'records/C3/pilot.json':
                value['extra_checks']['thermal']['model_windows']['synthetic/C3']['U1']['status'] = 'pass'
            return describe(root, relative, value, **kw)

        with patch.object(world, 'describe', terminal_failure), self.released_world(history=True) as (root, caller):
            head = world.fixture_git(root, 'log', '-1', '--format=%H', '--', 'records/C3/record.json')
            record = caller.packet.WindowRecord(caller.SeriesEvidence(root), head, 'records/C3/record.json')
            self.assertEqual(record.structural_bar(record.counted_captures()), 'whole_window_capture_failure')
            self.assertEqual(set(record.eligibility()['eligible_benign'].values()), {7})
            report = caller.build_report(root, a4_scorer=(probe := PlantedScorer()))
        self.assertNotIn('C3', {window for window, _ in probe.groups})
        k = report['K']
        self.assertEqual((k['word'], k['n'], k['per_pair'][SPAM]['m'], k['per_pair'][BANK]['m']),
                         ('K HELD', 42, 56, 56))

    def test_print_8_says_in_words_when_no_window_is_left(self):
        # RL-227 section 4 (Sol, PR #1027 row 4, finding 5): print 8 lists every window whose U1, U2 or U3 is
        # INCONCLUSIVE. Here every admitted T window is listed, so no test window is left for its recomputation.
        # The release says so in words, with or without scores, and does not fail; K does not change.
        with self.released_world(inconclusive={'T1': 1, 'T2': 3, 'T3': 3}) as (root, caller):
            report = caller.build_report(root, a4_scorer=PlantedScorer())
            unscored = caller.build_report(root)['B7_print_8']
        print_8 = report['B7_print_8']
        self.assertEqual((print_8['status'], print_8['inconclusive_windows'], print_8['windows_left']['test']),
                         ('no_window_left', list(TESTS), []))
        self.assertTrue(print_8['sentence'].startswith('Print 8 recomputes nothing: every admitted test window has a '
                                                       'U1, U2 or U3 INCONCLUSIVE'), print_8['sentence'])
        self.assertEqual(unscored, print_8)
        self.assertEqual((report['K']['word'], report['K']['n']), ('K HELD', 42))

    def test_print_8_recomputes_k_without_a_listed_window(self):
        # T2 prints U2 INCONCLUSIVE and carries four benign alarms: K counts them and refutes; print 8 recomputes
        # without T2 and holds. Print 8 gates nothing.
        t2 = [f'synthetic-T2-{a["ordinal"]:02d}' for a in series.selected(series.candidate(), 'T2')['members']
              if a['ordinal'] in series.FRESH_ORDINALS and a['condition'] == 'benign']
        with self.released_world(inconclusive={'T2': 2}) as (root, caller):
            report = caller.build_report(root, a4_scorer=PlantedScorer(alarms=t2[:4]))
        print_8, k = report['B7_print_8'], report['K']
        self.assertEqual((k['word'], k['X'], k['n']), ('K REFUTED', 4, 42))
        self.assertEqual((print_8['status'], print_8['inconclusive_windows'], print_8['windows_left']['test']),
                         ('computed', ['T2'], ['T1', 'T3']))
        self.assertEqual((print_8['m'], print_8['test_alarm_count'], print_8['n'], print_8['t_rule']),
                         ({SPAM: 56, BANK: 56}, 0, 28, {'word': 'K HELD', 'reason': None}))

    def test_real_history_under_39_a_pair_refuses_release(self):
        four_a_window = {(f'C{i}', pair): 3 for i in range(1, 9) for pair in series.PAIRS}
        with self.released_world(ineligible_benign=four_a_window) as (root, caller):
            self.assert_refused_before_members(caller, root, 'does not reach calibration_complete')

    def test_the_cli_writes_k_beside_s_and_q(self):
        with self.released_world() as (root, caller):
            output = root.parent / (root.name + '-report.json')
            try:
                result = world.invoke(root, output)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(output.read_bytes())
            finally:
                if output.exists():
                    os.unlink(output)
            self.assertEqual(report['K'], caller.K_UNBOUND)
            self.assertIn('S', report[seal.RL176])


class ThermalContinuationReplay(unittest.TestCase):
    """RL-20 (V4-04) over the committed chain, as the next-arm builder checks it (Sol, PR #1027 row 4, finding 4).

    Records here carry only what ``require_thermal_continuations`` reads: the attempt id, its role, its counted
    captures and its structural bar.
    """
    FAIL, TERMINAL = 'u1_u3_fail', 'whole_window_capture_failure'

    @classmethod
    def setUpClass(cls):
        cls.caller = release_caller()

    def chain(self, attempts):
        records = [SimpleNamespace(window='W1', record={'role': 'development'}, counted_captures=lambda: 24,
                                   structural_bar=lambda captured: None)]
        for window, captured, bar in attempts:
            records.append(SimpleNamespace(
                window=window, record={'role': 'test' if window.startswith('T') else 'calibration'},
                counted_captures=lambda captured=captured: captured,
                structural_bar=lambda counted, bar=bar: bar if counted else None))
        return records

    def replay(self, attempts, rulings=(), *, rows=(), signature='lead: synthetic-ruling 2026-12-05', text=b'RULING\n'):
        evidence = SimpleNamespace(source=lambda commit, descriptor, json_value=True: text)
        ruled = [{'ruling_id': f'SYNTHETIC-RL20-{window}', 'after_window': window, 'lead_signature': signature,
                  'text': {'path': 'ruling.txt', 'sha256': '0' * 64}, 'resets': self.caller.packet.THERMAL_FAIL_RESET}
                 for window in rulings]
        self.caller.require_thermal_continuations(evidence, 'tip', {'lead_rulings': [*ruled, *rows]},
                                                  self.chain(attempts))

    def series(self, bars, *, captured=None):
        """C1-C8 then T1-T5; ``bars``: ``{attempt: bar}``; ``captured``: ``{attempt: 0}`` for a zero capture."""
        windows = [*(f'C{i}' for i in range(1, 9)), 'T1', 'T2', 'T3', 'T4', 'T5']
        for attempt in (captured or {}):
            if '#' in attempt:
                windows.insert(windows.index(attempt.split('#')[0]) + 1, attempt)
        return [(window, (captured or {}).get(window, 16), bars.get(window)) for window in windows]

    def test_two_consecutive_fail_bars_hold_the_next_window(self):
        attempts = self.series({'T3': self.FAIL, 'T4': self.FAIL})
        with self.assertRaisesRegex(ValueError, 'without a signed ruling naming T4'):
            self.replay(attempts)
        self.replay(attempts, rulings=('T4',))

    def test_a_hold_at_the_last_attempt_needs_no_ruling(self):
        self.replay(self.series({'T4': self.FAIL, 'T5': self.FAIL}))

    def test_the_third_fail_bar_since_the_last_ruling_holds(self):
        attempts = self.series({'C3': self.FAIL, 'T1': self.FAIL, 'T3': self.FAIL})
        with self.assertRaisesRegex(ValueError, 'without a signed ruling naming T3'):
            self.replay(attempts)
        self.replay(attempts, rulings=('T3',))
        # A ruling resets both counts: C3 and C4 hold and are ruled, so T1 is the first bar again.
        self.replay(self.series({'C3': self.FAIL, 'C4': self.FAIL, 'T1': self.FAIL}), rulings=('C4',))

    def test_a_zero_capture_attempt_neither_counts_nor_resets_the_streak(self):
        # RL-22: T3's bar, T4's zero capture, then its retry's bar are two consecutive bars.
        attempts = self.series({'T3': self.FAIL, 'T4#2': self.FAIL}, captured={'T4': 0, 'T4#2': 16})
        with self.assertRaisesRegex(ValueError, 'naming T4#2'):
            self.replay(attempts)
        self.replay(attempts, rulings=('T4#2',))

    def test_only_a_u1_u3_fail_bar_counts(self):
        self.replay(self.series({'T3': self.TERMINAL, 'T4': self.FAIL}))

    def test_a_ruling_must_name_the_attempt_that_triggers_the_hold(self):
        with self.assertRaisesRegex(ValueError, 'must name the window triggering the hold'):
            self.replay(self.series({'T3': self.FAIL}), rulings=('T3',))

    def test_a_ruling_is_signed_names_a_c_or_t_attempt_and_has_text(self):
        attempts = self.series({'T3': self.FAIL, 'T4': self.FAIL})
        refusals = {'unsigned': ({'signature': 'PENDING_LEAD_SIGNATURE'}, 'identity or signature invalid'),
                    'empty text': ({'text': b'  \n'}, 'ruling text empty'),
                    'W1': ({}, 'must name a C or T attempt')}
        for name, (options, reason) in refusals.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, reason):
                self.replay(attempts, rulings=('W1',) if name == 'W1' else ('T4',), **options)
        with self.assertRaisesRegex(ValueError, 'identity or signature invalid'):
            self.replay(attempts, rulings=('T4', 'T4'))
        # A zero-capture escalation row is not a thermal continuation and is not read here.
        with self.assertRaisesRegex(ValueError, 'naming T4'):
            self.replay(attempts, rows=({'ruling_id': 'Z', 'after_window': 'T4', 'resets': 'zero_capture_escalation'},))


class InconclusiveWindowPrint(unittest.TestCase):
    """B7 print 8 (RL-19) on its own, as the release calls it after K's scores are grouped by window."""

    CALIBRATION = [f'C{i}' for i in range(1, 9)]

    def test_every_window_listed_leaves_none_and_the_release_says_so(self):
        # RL-227 section 4: under the registered D-U3 disposition print 8 names every window.
        caller = release_caller()
        scores = ({window: {SPAM: [.1] * 7, BANK: [.2] * 7} for window in self.CALIBRATION},
                  {window: {SPAM: [-1.] * 7, BANK: [-1.] * 7} for window in TESTS})
        for given in (None, scores):
            with self.subTest(scored=given is not None):
                print_8 = caller.inconclusive_window_print({*self.CALIBRATION, *TESTS}, self.CALIBRATION,
                                                           list(TESTS), given)
                self.assertEqual((print_8['status'], print_8['gates']), ('no_window_left', 'nothing'))
                self.assertEqual(print_8['inconclusive_windows'], [*self.CALIBRATION, *TESTS])
                self.assertEqual(print_8['windows_left'], {'calibration': [], 'test': []})
                self.assertEqual(print_8['sentence'],
                                 'Print 8 recomputes nothing: every counted calibration window and every admitted '
                                 'test window has a U1, U2 or U3 INCONCLUSIVE, so no window is left without them for '
                                 'the thresholds, m, the benign test alarm count and the T rule. The print gates '
                                 'nothing, and K, S and eligibility do not change.')

    def test_calibration_left_empty_is_said_too(self):
        caller = release_caller()
        print_8 = caller.inconclusive_window_print(set(self.CALIBRATION), self.CALIBRATION, list(TESTS))
        self.assertEqual((print_8['status'], print_8['windows_left']['test']), ('no_window_left', list(TESTS)))
        self.assertTrue(print_8['sentence'].startswith('Print 8 recomputes nothing: every counted calibration window '
                                                       'has a U1, U2 or U3 INCONCLUSIVE'))


if __name__ == '__main__':
    unittest.main()
