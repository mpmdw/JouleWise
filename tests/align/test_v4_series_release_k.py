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
                elif window in TESTS:
                    scores[run_id] = -1.0
                else:
                    scores[run_id] = 0.001 * len(scores)
                if self.integer:
                    scores[run_id] = 1
        if self.drop:
            scores.pop(sorted(scores)[0])
        return scores


class ReleaseKTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        world.stored_series(cls.root, history=True)
        cls.caller = caller = release_caller()
        report = caller.build_report(cls.root, a4_scorer=(probe := PlantedScorer()))
        cls.groups = probe.groups
        cls.benign = {run_id: (window, pair) for (window, pair), members in probe.groups.items()
                      for _, run_id, condition, _ in members if condition == 'benign'}
        cls.baseline = report

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def members(self, role, pair, window=None):
        return sorted(run_id for run_id, (w, p) in self.benign.items()
                      if p == pair and (w in TESTS) == (role == 'test') and window in (None, w))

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


class ReleaseCohortChecks(unittest.TestCase):
    """N6-4: the script's own calibration and three-T checks refuse before any member is opened."""

    @contextmanager
    def released_world(self, windows=None, **series_options):
        with tempfile.TemporaryDirectory() as tmp, patch.object(world, 'WINDOWS', windows or world.WINDOWS):
            root = Path(tmp)
            world.stored_series(root, **series_options)
            yield root, release_caller()

    def assert_refused_before_members(self, caller, root, reason):
        with patch.object(caller.ReleasedInputs, 'load_members', side_effect=AssertionError('members opened')), \
                self.assertRaisesRegex(ValueError, reason):
            caller.build_report(root, a4_scorer=PlantedScorer())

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
        # hold was dropped, and K ran on a reduced n. T5, the last window, has no next arm to hold it.
        cases = {'16: T5 held, T3 and T4 barred': (('T3', 'T4'), ('T5',)),
                 '17: T1 held, T2 and T3 barred': (('T2', 'T3'), ('T1',)),
                 '18: T1 and T2 held, T3 and T4 barred': (('T3', 'T4'), ('T1', 'T2'))}
        for name, (barred, held) in cases.items():
            with self.subTest(name), \
                    self.released_world(self.FIVE_T, barred_windows=barred, held=held) as (root, caller):
                for window in held:
                    record = json.loads((root / f'records/{window}/exclusions.json').read_bytes())
                    self.assertEqual((record['reasons'], record['claim_usable']), (list(HELD), False))
                self.assert_refused_before_members(caller, root, 'a counted test window is held from the release')

    def test_structurally_barred_test_windows_still_release(self):
        # The control: T3 and T4 barred, T5 admitted, nothing held. K runs on the three admitted T windows.
        with self.released_world(self.FIVE_T, barred_windows=('T3', 'T4')) as (root, caller):
            report = caller.build_report(root, a4_scorer=PlantedScorer())
        self.assertEqual((report['K']['admitted_test_windows'], report['K']['n']), (['T1', 'T2', 'T5'], 42))
        self.assertIn('word', report['K'])

    def test_a_test_window_barred_by_a_second_zero_capture_still_releases(self):
        # The other control: T1 and its retry capture nothing, so T1 is barred and T4 runs (B6). A zero-capture
        # attempt counts no T window, so K runs on T2-T4.
        windows = self.FIVE_T[:-1]
        with self.released_world(windows, zero_attempts=('T1', 'T1#2')) as (root, caller):
            report = caller.build_report(root, a4_scorer=PlantedScorer())
        self.assertEqual((report['K']['admitted_test_windows'], report['K']['n']), (['T2', 'T3', 'T4'], 42))
        self.assertIn('word', report['K'])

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


if __name__ == '__main__':
    unittest.main()
