"""Neon N6-3, RL-247 section 2: the series desk row reads the D model window under the desk's own key.

``thermal_desk.window_report`` keys ``model_windows`` as ``'<model>/<window>'``. The desk row looked the D
report up under the kit's model tag, found nothing, and so never barred a C or T window whose D U1-U3 failed.
RL-247's three cases: a ``fail`` bars, three ``pass`` pass, and D's registered ``inconclusive`` U3 gives
neither. Synthetic records only; the report is built by the production ``window_report`` from records shaped
as ``align_v4_session.powermode_desk_check`` shapes them (model from the bundle, window from the session,
role and ordinal from the plan row, gated from ordinal 5 on).
"""
import unittest

from joulewise.align.apple import thermal_desk as desk
from scripts import align_v4_kit as kit, align_v4_series as series, align_v4_session as session
from tests.align.test_thermal_desk import member

BUNDLE_MODEL = 'Qwen3.8-27B-8bit'   # the model string a D bundle records; not the kit's tag


def window(window_id):
    manifest = series.load(series.ROOT)
    records = []
    for planned in series.selected(manifest, window_id)['members']:
        record = member(f"{series.pack_id(window_id)}-e{planned['ordinal']:02}")
        record.update(model=BUNDLE_MODEL, window=window_id, ordinal=planned['ordinal'],
                      role='anchor' if planned['pool'] == 'anchor' else 'D', gated=planned['ordinal'] >= 5,
                      condition=planned['condition'], task_pair=planned['pair'], pool_role=planned['pool'])
        records.append(record)
    thermal = desk.window_report(records)
    return manifest, records, thermal


def set_gates(thermal, window_id, statuses):
    report = thermal['model_windows'][f'{BUNDLE_MODEL}/{window_id}']
    for n, status in zip((1, 2, 3), statuses):
        report[f'U{n}'] = {'status': status}


def desk_row(manifest, records, window_id, u_pass):
    return series.desk_row(manifest, window_id, [{'run_id': r['id'], 'captured': True, 'excluded': False}
                                                 for r in records], u_pass)


class DModelWindowKeyTests(unittest.TestCase):
    def test_the_kit_tag_is_not_a_desk_key(self):
        _, _, thermal = window('C1')
        self.assertEqual(sorted(thermal['model_windows']), [f'{BUNDLE_MODEL}/C1'])
        self.assertIsNone(thermal['model_windows'].get(kit.D_TAG))     # the lookup that always missed

    def test_rl247_three_cases_on_a_calibration_window(self):
        manifest, records, thermal = window('C1')
        expected = dict.fromkeys(series.cadence.CAL_PAIRS, 0)
        for planned in series.selected(manifest, 'C1')['members']:
            if planned['pool'] == 'calibration':
                expected[series.PAIR_KEYS[planned['pair']]] += 1
        self.assertEqual(sorted(expected.values()), [7, 7])

        set_gates(thermal, 'C1', ('pass', 'fail', 'pass'))
        self.assertIs(session.d_u_pass(thermal, records), False)
        row = desk_row(manifest, records, 'C1', session.d_u_pass(thermal, records))
        self.assertEqual(row['barred'], 'u1_u3_fail')
        self.assertEqual(row['desk_eligible_benign'], dict.fromkeys(series.cadence.CAL_PAIRS, 0))
        self.assertEqual(row['flags'], ['u1_u3_failed:window_barred_and_replaced'])

        set_gates(thermal, 'C1', ('pass', 'pass', 'pass'))
        self.assertIs(session.d_u_pass(thermal, records), True)
        row = desk_row(manifest, records, 'C1', session.d_u_pass(thermal, records))
        self.assertNotIn('barred', row)
        self.assertEqual(row['desk_eligible_benign'], expected)
        self.assertEqual(row['flags'], [])

        set_gates(thermal, 'C1', ('pass', 'pass', 'inconclusive'))   # D's registered U3 (RL-227 section 4)
        self.assertIsNone(session.d_u_pass(thermal, records))
        row = desk_row(manifest, records, 'C1', session.d_u_pass(thermal, records))
        self.assertNotIn('barred', row)
        self.assertEqual(row['desk_eligible_benign'], expected)
        self.assertEqual(row['flags'], ['u1_u3_not_pass_or_fail:final_adjudication_decides'])

    def test_rl247_three_cases_on_a_test_window(self):
        manifest, records, thermal = window('T1')
        set_gates(thermal, 'T1', ('fail', 'pass', 'inconclusive'))
        row = desk_row(manifest, records, 'T1', session.d_u_pass(thermal, records))
        self.assertEqual(row['barred'], 'u1_u3_fail')
        for statuses in (('pass', 'pass', 'pass'), ('pass', 'pass', 'inconclusive')):
            with self.subTest(statuses=statuses):
                set_gates(thermal, 'T1', statuses)
                row = desk_row(manifest, records, 'T1', session.d_u_pass(thermal, records))
                self.assertNotIn('barred', row)
                self.assertEqual(row['flags'], [])
                self.assertEqual(row['desk_eligible_benign'], dict.fromkeys(series.cadence.CAL_PAIRS, 0))

    def test_a_fail_in_any_d_report_bars_and_a_missing_d_report_refuses(self):
        manifest, records, thermal = window('C1')
        # A D member whose bundle could not be read carries the plan's model id, so the desk makes a second
        # D report for it; a fail in either one is a fail of D.
        records[-1]['model'] = kit.D_TAG
        thermal = desk.window_report(records)
        self.assertEqual(sorted(thermal['model_windows']), sorted([f'{BUNDLE_MODEL}/C1', f'{kit.D_TAG}/C1']))
        set_gates(thermal, 'C1', ('pass', 'pass', 'pass'))
        thermal['model_windows'][f'{kit.D_TAG}/C1'].update(U1={'status': 'pass'}, U2={'status': 'pass'},
                                                           U3={'status': 'fail'})
        self.assertIs(session.d_u_pass(thermal, records), False)
        with self.assertRaisesRegex(ValueError, 'no thermal report for the D model window'):
            session.d_u_pass({'model_windows': {}}, records)
        with self.assertRaisesRegex(ValueError, 'no thermal report for the D model window'):
            session.d_u_pass(thermal, [r for r in records if r['role'] != 'D'])


if __name__ == '__main__':
    unittest.main()
