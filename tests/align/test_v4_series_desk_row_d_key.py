"""Neon N6-3, RL-247 section 2: the series desk row reads the D model window under the desk's own key.

``thermal_desk.window_report`` keys ``model_windows`` as ``'<model>/<window>'``. The desk row looked the D
report up under the kit's model tag, found nothing, and so never barred a C or T window whose D U1-U3 failed.
RL-247's three cases: a ``fail`` bars, three ``pass`` pass, and D's registered ``inconclusive`` U3 gives
neither. Synthetic records only; the report is built by the production ``window_report`` from records shaped
as ``align_v4_session.powermode_desk_check`` shapes them (model from the bundle, window from the session,
role and ordinal from the plan row, gated from ordinal 5 on).

Missing evidence is neither pass nor fail (Sol review of PR #1020): with no gated D member, or no D report,
the row stays provisional with ``u1_u3_not_pass_or_fail:final_adjudication_decides``, as it did before N6-3.
"""
from contextlib import ExitStack, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from joulewise.align.apple import (km003c, thermal_desk as desk, v4_battery, v4_contention, v4_desk_seal,
                                   v4_registration)
from scripts import align_v4_kit as kit, align_v4_series as series, align_v4_session as session
from scripts import align_v4_thermal_desk as v4_desk
from tests.align.test_attribution import episode as synthetic_episode
from tests.align.test_thermal_desk import member

PROVISIONAL = 'u1_u3_not_pass_or_fail:final_adjudication_decides'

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

    def test_a_fail_in_any_d_report_bars_and_missing_evidence_stays_provisional(self):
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
        # A fail still bars when the other D report is missing; with no fail, a missing report is None.
        del thermal['model_windows'][f'{BUNDLE_MODEL}/C1']
        self.assertIs(session.d_u_pass(thermal, records), False)
        thermal['model_windows'][f'{kit.D_TAG}/C1']['U3'] = {'status': 'pass'}
        self.assertIsNone(session.d_u_pass(thermal, records))
        self.assertIsNone(session.d_u_pass({'model_windows': {}}, records))
        self.assertIsNone(session.d_u_pass(thermal, [r for r in records if r['role'] != 'D']))
        row = desk_row(manifest, records, 'C1', session.d_u_pass({'model_windows': {}}, records))
        self.assertNotIn('barred', row)
        self.assertEqual(row['flags'], [PROVISIONAL])

    def test_only_gated_d_members_name_a_report(self):
        # The desk writes U1-U3 over gated members only, so an ungated D member under another model string
        # names no report and does not turn three passes into "neither".
        manifest, records, thermal = window('C1')
        set_gates(thermal, 'C1', ('pass', 'pass', 'pass'))
        records[-1].update(model=kit.D_TAG, gated=False)
        self.assertNotIn(f'{kit.D_TAG}/C1', desk.window_report(records)['model_windows'])
        self.assertIs(session.d_u_pass(thermal, records), True)


class DeskEntryPointTests(unittest.TestCase):
    """The desk's extra-checks entry point publishes the row (Sol review of PR #1020, reproduced).

    A captured, readable D bundle without thermal metadata is an ungated record in the production
    ``member_record``, so the production ``window_report`` writes no D report. The desk must still publish
    the provisional row. Only the inputs around ``powermode_desk_check`` are synthetic: the plan, the
    manifest, the bundle reader and the unrelated desk checks. ``d_u_pass``, ``window_report`` and
    ``desk_row`` are the production code.
    """
    MODEL = 'Synthetic D bundle model'

    def desk(self, window_id, read_member, gates=None):
        role = 'test' if window_id.startswith('T') else 'calibration'
        rows = [dict(ordinal=i, pool=role, pair=series.PAIRS[i % 2], condition='benign') for i in (6, 7)]
        plan = [{'run_id': f"{series.pack_id(window_id)}-e{row['ordinal']:02}", 'role': 'D', 'pool_role': role,
                 'ordinal': row['ordinal'], 'task_pair': row['pair'], 'condition': 'benign',
                 'model_id': kit.D_TAG} for row in rows]
        manifest = {'windows': [{'id': window_id, 'role': role, 'aliases': [], 'members': rows}]}
        report_keys = []
        window_report = desk.window_report

        def report(records, **kw):
            computed = window_report(records, **kw)
            report_keys.extend(computed['model_windows'])
            for key, statuses in (gates or {}).items():
                for n, status in zip((1, 2, 3), statuses):
                    computed['model_windows'][key][f'U{n}']['status'] = status
            return computed

        with TemporaryDirectory() as tmp, ExitStack() as stack, redirect_stdout(StringIO()):
            root = Path(tmp)
            for entry in plan:
                (root / entry['run_id']).mkdir()
            state = {'measurement_root': root, 'source_measurement_root': root,
                     'v4_series': {'window_id': window_id, 'role': role}}
            for module, name, kwargs in (
                    (session.pilot, '_member_rows', {'return_value': plan}),
                    (session, 'bundle_ac_powermode', {'return_value': 0}),
                    (kit, 'validate_powermode_members', {'return_value': {'instrument_ok': True}}),
                    (kit, 'read_inputs', {'return_value': {}}),
                    (session, 'd_member_x2_report', {'return_value': {}}),
                    (km003c, 'session_report', {'return_value': {'members': {}}}),
                    (km003c, 'seal_non_benign', {'side_effect': lambda value, _: value}),
                    (v4_desk, 'registration_evidence', {'return_value': (None, None)}),
                    (v4_desk, 'enrich_record', {'side_effect': lambda record, _: record}),
                    (v4_desk, 'r1_soak_c', {'return_value': None}),
                    (v4_desk, 'contrast_predeclaration', {'return_value': None}),
                    (desk, 'read_bundle_record', {'side_effect': read_member}),
                    (desk, 'window_report', {'side_effect': report}),
                    (v4_battery, 'attach', {'return_value': None}),
                    (v4_contention, 'attach', {'return_value': None}),
                    (v4_registration, 'desk_diagnostics',
                     {'return_value': {'battery_windows': {}, 'd_cohort': {'instrument_ok': True}}}),
                    (v4_desk_seal, 'sealed_scope', {'return_value': None}),
                    (v4_desk_seal, 'seals_balance', {'return_value': False}),
                    (v4_desk_seal, 'w1_g1_tripwire', {'return_value': {'verdict': 'synthetic'}}),
                    (series, 'load', {'return_value': manifest}),
                    (series, 'validate', {})):
                stack.enter_context(patch.object(module, name, **kwargs))
            _, result = session.powermode_desk_check(state=state, members=[], runs_root=root,
                                                     kit_path=Path('synthetic'))
        return result.get('series_desk_row'), report_keys

    def ungated(self, path):
        record = desk.member_record(replace(synthetic_episode(), episode_id=path.name, agent_model=self.MODEL,
                                            hardware={}), (), os_readings=(), pm_samples=(), pm_period_s=1)
        self.assertIs(record['gated'], False)
        return record

    def gated(self, path):
        record = member(path.name)
        record.update(model=self.MODEL)
        return record

    def test_ungated_d_bundles_publish_the_provisional_row(self):
        # Failing first: at a88ac9ff2 the desk raised "no thermal report for the D model window" here.
        for window_id in ('C1', 'T1'):
            with self.subTest(window=window_id):
                row, keys = self.desk(window_id, self.ungated)
                self.assertEqual(keys, [])                       # the desk wrote no D report
                self.assertNotIn('barred', row)
                expected = 1 if window_id == 'C1' else 0
                self.assertEqual(row['desk_eligible_benign'], dict.fromkeys(series.cadence.CAL_PAIRS, expected))
                self.assertEqual(row['flags'], [PROVISIONAL] if window_id == 'C1' else [])

    def test_the_same_desk_bars_on_a_gated_d_fail(self):
        # The control: the entry point reaches the D report, so the provisional row above is not vacuous.
        key = f'{self.MODEL}/C1'
        row, keys = self.desk('C1', self.gated, gates={key: ('pass', 'fail', 'pass')})
        self.assertEqual(keys, [key])
        self.assertEqual(row['barred'], 'u1_u3_fail')
        self.assertEqual(row['desk_eligible_benign'], dict.fromkeys(series.cadence.CAL_PAIRS, 0))
        row, _ = self.desk('C1', self.gated, gates={key: ('pass', 'pass', 'pass')})
        self.assertEqual((row.get('barred'), row['flags']), (None, []))


if __name__ == '__main__':
    unittest.main()
