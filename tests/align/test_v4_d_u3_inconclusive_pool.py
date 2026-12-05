"""D's registered U3 INCONCLUSIVE leaves eligibility unchanged, and only a U1-U3 FAIL bars (RL-227 §4, RL-20 V4-05).

RL-218 §11.1 and RL-219 §1 sign D's U3 INCONCLUSIVE on a record-side reason. RL-227 §4 states the cost: "D's U3 is
INCONCLUSIVE in W1 and in every C and T window ... An INCONCLUSIVE uses its slot, enters the pool and bars nothing.
K, Q, S's prints and eligibility do not change." RL-20 V4-05 says the same of U1 and U2: "An INCONCLUSIVE U1, U2 or
U3 uses its slot, enters the pool and triggers nothing."

A committed synthetic series W1, C1, ..., C8 in one Git repository. Each C window carries the frozen manifest's 22
ordinary members as the series' collection plan names them (seven benign calibration members per pair, two
sentinels, two known-H, four 30B anchors), U1 and U2 pass and D's U3 is INCONCLUSIVE. The desk's committed ceiling is
the production ``series.desk_row`` on the production ``session.d_u_pass``. The production next-arm builder counts the
history for the T1 arm, the arm's own triage judges the rebuilt packet, and the frozen series validator re-reads the
history. A FAIL of U1, U2 or U3 bars its window and its members.

The window desks keep the harness's planted checks. The production desk also records ``v4_<model>/<window>_U<k>`` as
``status == 'pass'`` (``light_triage.u_checks``) and fails its full desk gate on them; that path is not this test's
(see the PR body). Synthetic Git records only: no custody, measurement or registered value.
"""
from collections import Counter
import tempfile
import unittest

from joulewise.align.apple import v4_cadence as cad
from scripts import align_v4_next_arm_packet as builder
from scripts import align_v4_series as series
from scripts import align_v4_session as session
from tests.align.test_v4_next_arm_packet import Base, Scenario, evaluate

MANIFEST = series.candidate()
COUNTED = tuple(f'C{i}' for i in range(1, series.CALIBRATION_WINDOWS + 1))
REGISTERED = {'U1': 'pass', 'U2': 'pass', 'U3': 'inconclusive'}       # RL-227 §4: D's U3 in every C and T window
ZERO = dict.fromkeys(cad.CAL_PAIRS, 0)


def frozen(window):
    return series.selected(MANIFEST, window)['members']


def calibrators(window):
    """The registered roster's calibrators: benign members of the frozen calibration pool, per pair."""
    counts = Counter(series.PAIR_KEYS[a['pair']] for a in frozen(window)
                     if a['pool'] == 'calibration' and a['condition'] == 'benign')
    return {pair: counts[pair] for pair in cad.CAL_PAIRS}


def d_model(window):
    (model,) = {a['model_id'] for a in frozen(window) if a['pool'] == 'calibration'}
    return model


def registered(scenario, u):
    """Put the frozen window's 22 ordinary members on ``scenario``; the D model window's U1-U3 read ``u``."""
    window = scenario.window
    pack = series.pack_id(window)
    template = scenario.thermal['members'][0]
    plan, thermal = [], []
    for a in frozen(window):
        anchor = a['pool'] == 'anchor'
        # As the series plan writes them: anchors keep their v3 ids and role; every other member is role D.
        run_id = f"align-pilot-v3-episodes-a-e{a['ordinal']:02}" if anchor else f"{pack}-e{a['ordinal']:02}"
        row = {'ordinal': a['ordinal'], 'run_id': run_id, 'role': 'anchor' if anchor else 'D', 'pool_role': a['pool'],
               'task_pair': a['pair'], 'condition': a['condition'], 'model_id': a['model_id']}
        plan.append(row)
        thermal.append({**template, 'id': run_id, 'model': a['model_id'], 'gated': a['ordinal'] >= 5,
                        **{k: row[k] for k in ('ordinal', 'role', 'pool_role', 'condition', 'task_pair')}})
    scenario.members[:] = plan                       # the collection plan's list
    scenario.thermal['members'] = thermal
    scenario.thermal['model_windows'] = {f'{d_model(window)}/{window}': {
        **{k: {'status': status, **({'reason': 'synthetic: R1 D screen missing'} if status == 'inconclusive' else {})}
           for k, status in u.items()},
        'U4': {'status': 'inconclusive'}, 'U5': {'status': 'inconclusive'}}}
    scenario.sources['pilot']['extra_checks']['km003c'] = {
        'members': {m['id']: {'status': 'available', 'flags': []} for m in thermal}}
    # The desk's committed ceiling, by the production desk row on the production D report reader (PR #1020).
    scenario.sources['pilot']['extra_checks']['series_desk_row'] = series.desk_row(
        MANIFEST, window, [{'run_id': m['id'], 'captured': True, 'excluded': False} for m in thermal],
        session.d_u_pass(scenario.thermal, thermal))
    return scenario


class RegisteredDU3(Base):
    def committed(self, windows, next_window):
        """W1, then one committed record per ``(window, u)`` on the registered roster; the ledger arms ``next_window``."""
        temp = tempfile.TemporaryDirectory(prefix='jw-d-u3-')
        self.addCleanup(temp.cleanup)
        s = Scenario(temp.name, 'W1').finish()
        for window, u in windows:
            s = registered(Scenario(temp.name, window, previous=s), u).finish()
        s.next_plan.update(window=next_window, role='test' if next_window.startswith('T') else 'calibration')
        s.retarget_next_members()
        s.series['next_plan'] = s.write(f'{s.dir}/series/next_plan.json', s.next_plan)
        s.write(s.series_path, s.series)
        s.series_commit = s.commit()
        return s

    def record(self, s):
        return builder.WindowRecord(builder.GitEvidence(s.root), s.record_commit, s.record_path)

    def test_registered_u3_counts_every_calibrator_through_the_t1_arm(self):
        s = self.committed([(w, REGISTERED) for w in COUNTED], 'T1')
        packet = s.build()
        rows = packet['calibration_windows']
        self.assertEqual([row['window'] for row in rows], list(COUNTED))
        for row in rows:
            with self.subTest(window=row['window']):
                expected = calibrators(row['window'])
                self.assertTrue(all(expected.values()), expected)
                self.assertEqual(row['eligible_benign'], expected)
                self.assertEqual((row['status'], row['captured_members']), ('final', len(frozen(row['window']))))
                self.assertNotIn('barred', row)
        for entry in packet['series_history']:
            with self.subTest(history=entry['window_id']):
                # The final count equals the desk's ceiling (R15: it may lower it, never raise it).
                self.assertEqual(entry['eligible_benign'], entry['desk_eligible_benign'])
        total = {pair: sum(calibrators(w)[pair] for w in COUNTED) for pair in cad.CAL_PAIRS}
        decision = packet['calibration_decision']
        self.assertEqual((decision['decision'], decision['attempted'], decision['eligible_by_pair']),
                         ('calibration_complete', series.CALIBRATION_WINDOWS, total))
        self.assertEqual(packet['checks']['member_eligibility']['counts']['eligible_benign'], calibrators('C8'))
        for name in ('thermal_escalation', 'cohort_pool_rules', 'member_eligibility'):
            self.assertEqual(packet['checks'][name]['status'], 'pass', packet['checks'][name])
        # The arm's own judgement of its rebuild: a test arm needs calibration_complete.
        judged = evaluate(s, packet)
        self.assertEqual(judged['checks']['calibration_stop']['status'], 'pass', judged['checks']['calibration_stop'])
        self.assertTrue(judged['admitted'], judged['reasons'])
        # The frozen series validator on the same committed history.
        validated, next_window, previous, _ = series.calibration_rows(MANIFEST, packet['series_history'])
        self.assertEqual((next_window, previous), ('T1', 'C8'))
        self.assertEqual(cad.calibration_stop(validated)['decision'], 'calibration_complete')

    def test_the_desk_ceiling_flags_the_registered_u3_and_keeps_its_counts(self):
        w1 = self.scenario().finish()
        row = registered(Scenario(w1.root, 'C1', previous=w1), REGISTERED).sources['pilot']['extra_checks']['series_desk_row']
        self.assertEqual(row['desk_eligible_benign'], calibrators('C1'))
        self.assertEqual(row['flags'], ['u1_u3_not_pass_or_fail:final_adjudication_decides'])
        self.assertNotIn('barred', row)

    def test_an_inconclusive_u1_u2_or_u3_counts_and_a_fail_bars(self):
        for k in (1, 2, 3):
            for status in ('inconclusive', 'fail'):
                with self.subTest(u=f'U{k}', status=status):
                    s = self.committed([('C1', {**REGISTERED, f'U{k}': status})], 'C2')
                    record = self.record(s)
                    counts = record.eligibility()['eligible_benign']
                    bar = record.structural_bar(record.counted_captures())
                    row = s.build()['calibration_windows'][0]
                    if status == 'fail':
                        # The predicate bars the members as well as the window (R22-2), and the desk agrees.
                        self.assertEqual((counts, bar), (ZERO, 'u1_u3_fail'))
                        self.assertEqual((row['eligible_benign'], row['barred']), (ZERO, 'u1_u3_fail'))
                        self.assertEqual(s.sources['pilot']['extra_checks']['series_desk_row']['barred'], 'u1_u3_fail')
                    else:
                        self.assertEqual((counts, bar), (calibrators('C1'), None))
                        self.assertEqual(row['eligible_benign'], calibrators('C1'))
                        self.assertNotIn('barred', row)

    def test_a_fail_among_the_eight_bars_its_window_and_owes_a_replacement(self):
        windows = [(w, {**REGISTERED, 'U1': 'fail'} if w == 'C3' else REGISTERED) for w in COUNTED]
        s = self.committed(windows, 'T1')
        packet = s.build()
        barred = [row['window'] for row in packet['calibration_windows'] if row.get('barred') == 'u1_u3_fail']
        self.assertEqual(barred, ['C3'])
        self.assertEqual(packet['calibration_windows'][2]['eligible_benign'], ZERO)
        decision = packet['calibration_decision']
        self.assertEqual((decision['decision'], decision['attempted']), ('continue', series.CALIBRATION_WINDOWS - 1))
        judged = evaluate(s, packet)
        self.assertFalse(judged['admitted'])
        self.assertEqual(judged['checks']['calibration_stop']['status'], 'fail')
        self.assertEqual(series.calibration_rows(MANIFEST, packet['series_history'])[1], 'C9')

    def test_w1_counts_in_the_c1_packet_enter_no_calibration_window(self):
        # W1's kit roster has no pool metadata: the older benign-D reading counts its two benign D members.
        s = self.scenario()
        s.thermal['model_windows']['tiny/W1']['U3'] = {'status': 'inconclusive', 'reason': 'synthetic'}
        packet = s.finish().build()
        self.assertEqual(packet['checks']['member_eligibility']['counts']['eligible_benign'],
                         dict.fromkeys(cad.CAL_PAIRS, 1))
        self.assertEqual((packet['calibration_windows'], packet['series_history']), ([], []))
        self.assertEqual(packet['calibration_decision']['eligible_by_pair'], ZERO)


if __name__ == '__main__':
    unittest.main()
