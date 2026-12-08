"""U1–U6 and the deciding rule, derived entirely from synthetic records."""
from copy import deepcopy
from dataclasses import replace
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from joulewise.align.apple import thermal_desk as desk
from tests.align.test_attribution import episode, turn, NS
from tests.align.test_attribution_holds import gate
from tests.align.test_thermal_gate import policy


def member(name='one', energy=1000, slow=40.):
    return {'id': name, 'model': 'synthetic', 'pair': 'spam', 'condition': 'benign', 'gated': True,
            'start_ns': 0, 'flags': [], 'coverage': [{'sample_fraction': 1., 'gaps_ns': [], 'max_interval_ns': 0}],
            'registered_os_observed': True,
            'turn_observation': [{'os_nominal': True, 'pm_nominal': True, 'pm_max_gap_s': 0}],
            'pm_period_s': .1, 'turn_admissions': 1, 'intervals': [],
            'releases': [{'journal_verified': True}], 'g0_slow_c': slow,
            'tokens': [[1, 2, 3]], 'turn_owned_j': energy, 'turn_owned_half_width_j': 1.,
            'gross_episode_half_width_j': 1., 'decode_clocks_mhz': [1000.], 'decode_clock_mhz': 1000.}


def contrast(effect=12, noise=0):
    slots = [('X', 'G', 6), ('Y', 'S', 8), ('X', 'S', 10), ('Y', 'G', 11),
             ('Y', 'G', 13), ('X', 'S', 14), ('Y', 'S', 16), ('X', 'G', 18)]
    runs = []
    for i, (t, arm, position) in enumerate(slots):
        r = member(str(i), 1000 + (100 if t == 'Y' else 0) + (effect if arm == 'S' else 0) + position*.3 + (-1)**i*noise)
        r.update(template=t, arm=arm, start_ns=position*3600*NS, pilot7_token_identical=True)
        runs.append(r)
    return runs


class DeskTests(unittest.TestCase):
    def synthetic_registration(self, root):
        from joulewise.align.apple.v4_registration import derive_u3, wp19_identity
        bar = derive_u3([dict(session='synthetic', ordinals=[i, i+3], token_identical=True,
                             energies_j=[1000, 1000+i]) for i in (1, 2, 3)], {'synthetic': 'a'*64})
        fixture = {'turns': [{'turn': 0, 'prompt_token_ids': [1], 'output_token_ids': [2]}]}
        wp19 = wp19_identity({'X': fixture, 'Y': fixture}, {'X': [[1]], 'Y': [[1]]},
                            fixture['turns'], live_source_sha256='b'*64)
        (root/'u3_bar.json').write_text(json.dumps(bar))
        (root/'wp19_receipt.json').write_text(json.dumps(wp19))
        (root/'inputs.json').write_text(json.dumps({'R1': {'thermal_policy': {}}}))
        return ['--registration-dir', str(root)]
    def test_dead_collector_counts_as_x4_even_with_runtime_failure(self):
        reasons = desk.calibration_exclusions({
            'flags': ['episode_error:RuntimeError:thermal.collector_thread_dead'],
            'turn_observation': [],
        })
        self.assertIn('thermal.state_unobserved', reasons)
        self.assertIn('member.runtime_failure', reasons)

    def test_dead_collector_member_counts_toward_u1_and_supplies_no_coverage(self):
        # X2 (G0 timeout) plus X4 (collector lost, member failed fast) is two
        # thermal exclusions, so U1(b) fails, as FINAL-DESIGN counts X1-X4.
        g0 = member('g0')
        g0['flags'] = ['thermal.start_gate_timeout']
        dead = member('dead')
        dead['flags'] = ['episode_error:ThermalFault:thermal.collector_failed: OSError']
        dead['coverage'] = [{'sample_fraction': .2, 'gaps_ns': [], 'max_interval_ns': 60*NS}]
        result = desk.acceptance([member('a'), member('b'), g0, dead])
        self.assertEqual(result['U1']['thermal_excluded_members'], 2)
        self.assertEqual(result['U1']['status'], 'fail')
        # Alone, the dead member is one exclusion; its broken coverage is not
        # an observed-member check (it is X4, like thermal.state_unobserved).
        alone = desk.acceptance([member('a'), member('b'), dead])
        self.assertEqual(alone['U1']['thermal_excluded_members'], 1)
        self.assertEqual(alone['U1']['status'], 'pass')

    def test_u4_requires_both_sentinel_equivalence_and_anchor_moments(self):
        anchors = {str(i): {str(j): 1000+100*j for j in range(4)} for i in range(3)}
        windows = {str(i): [1000] for i in range(3)}
        self.assertEqual(desk.cross_window(windows, 1000, anchor_sessions=anchors)['status'], 'pass')
        self.assertEqual(desk.cross_window({str(i): [1010] for i in range(3)}, 1000,
                                           anchor_sessions=anchors)['status'], 'fail')
        self.assertEqual(desk.cross_window(windows, 1000)['status'], 'inconclusive')
        self.assertEqual(desk.cross_window({}, None, anchor_sessions=anchors)['status'], 'inconclusive')
        result = desk.acceptance([member()], u4={'status': 'pass'})
        self.assertEqual(result['U4']['status'], 'inconclusive')

    def test_energy_quality_refuses_unmapped_uncovered_and_unbounded_evidence(self):
        for flag in ('clock.mapping_missing', 'clock.uncertainty_missing', 'clock.mapping_ambiguous',
                     'clock.episode_domain_mismatch', 'duty.uncovered'):
            runs = contrast()
            runs[0]['energy_flags'] = [flag]
            with self.subTest(flag=flag):
                self.assertEqual(desk.deciding_experiment(runs)['verdict'], 'INCONCLUSIVE')
                self.assertEqual(desk.identical_pair(runs[0], runs[0])['status'], 'inconclusive')
        for width in (None, math.inf, math.nan):
            runs = contrast()
            runs[0]['turn_owned_half_width_j'] = width
            with self.subTest(width=width):
                self.assertEqual(desk.deciding_experiment(runs)['verdict'], 'INCONCLUSIVE')
                self.assertEqual(desk.identical_pair(runs[0], runs[0])['status'], 'inconclusive')

    def test_missing_clock_mapping_and_nonfinite_uncertainty_are_derived(self):
        ep = episode(turns=(turn(),))
        # Exercise attribution's defensive missing-mapping path. Normal
        # Episode construction already refuses this malformed legacy object.
        object.__setattr__(ep, 'clock_mappings', ())
        record = desk.member_record(ep, [], os_readings=[], pm_samples=[], pm_period_s=1,
                                   source='mock', channel='package')
        self.assertIn('clock.mapping_missing', record['energy_flags'])
        self.assertEqual(desk.identical_pair(record, record)['status'], 'inconclusive')
        object.__setattr__(ep, 'power_traces', ())
        record = desk.member_record(ep, [], os_readings=[], pm_samples=[], pm_period_s=1,
                                   source='mock', channel='package')
        self.assertIsNone(record['turn_owned_half_width_j'])
        self.assertIsNone(record['gross_episode_half_width_j'])
        self.assertEqual(desk.identical_pair(record, record)['status'], 'inconclusive')
        json.dumps(record, allow_nan=False)

    def test_external_journal_phase_cannot_replace_gate_decision_evidence(self):
        from tests.align.test_thermal_gate import NativeIntegrationTests
        helper = NativeIntegrationTests('test_real_workload_endpoint_budget_and_held_stream_keep_exact_tokens')
        with tempfile.TemporaryDirectory() as d:
            bundle, _, _ = helper.held_run(Path(d))
            sidecar = [json.loads(line) for line in (bundle/'outputs/align_thermal.jsonl').read_text().splitlines()]
            sidecar = desk.normalize_journal(sidecar)
            monitor = [{'module': 'temperature', 'kind': 'reading',
                        'started': {'monotonic_ns': r['monotonic_ns'] + NS//5},
                        'finished': {'monotonic_ns': r['monotonic_ns'] + NS//5},
                        'values': {'sensors': r['sensors'], 'errors': {}}}
                       for r in sidecar if r['kind'] == 'sample']
            record = desk.read_bundle_record(bundle, temperature_journal=monitor)
            self.assertTrue(record['releases'])
            self.assertTrue(all(r['journal_verified'] is True for r in record['releases']))
            # Missing decision evidence is unavailable, not a measured violation.
            (bundle/'outputs/align_thermal.jsonl').write_text('')
            record = desk.read_bundle_record(bundle, temperature_journal=monitor)
            self.assertTrue(all(r['journal_verified'] is None for r in record['releases']))
            self.assertEqual(desk.acceptance([record])['U2']['status'], 'inconclusive')

    def test_x5_pairs_are_printed_but_do_not_fail_u3(self):
        a, b = member(), member('divergent')
        b['tokens'] = [[4]]
        pair = desk.identical_pair(a, b)
        self.assertEqual(pair['status'], 'excluded')
        self.assertEqual(pair['exclusion'], 'X5')
        result = desk.acceptance([a], pairs=[(a, b), (a, a)])['U3']
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['pairs'][0], pair)
        self.assertEqual(desk.acceptance([a], pairs=[(a, b)])['U3']['status'], 'inconclusive')

    def test_tolerated_thermal_exclusion_does_not_fail_included_turns_or_release_range(self):
        valid = [member(str(i)) for i in range(3)]
        for flag in ('thermal.os_level_nonzero', 'thermal.start_gate_timeout',
                     'thermal.powermetrics_non_nominal'):
            bad = member('excluded', slow=44.)
            bad['flags'] = [flag]
            if flag == 'thermal.os_level_nonzero':
                bad['turn_observation'][0]['os_nominal'] = False
                bad['registered_os_nonzero'] = True
            elif flag == 'thermal.powermetrics_non_nominal':
                bad['turn_observation'][0]['pm_nominal'] = False
            else:
                bad['intervals'] = [{'kind': 'G0', 'outcome': 'timeout'}]
            with self.subTest(flag=flag):
                result = desk.acceptance(valid + [bad])
                self.assertEqual(result['U1']['thermal_excluded_members'], 1)
                self.assertEqual(result['U1']['status'], 'pass')
                self.assertEqual(result['U2']['status'], 'pass')
                self.assertEqual(result['U2']['g0_slow_range_c'], 0)
                self.assertEqual(desk.acceptance(valid + [bad, deepcopy(bad)])['U1']['status'], 'fail')

    def test_student_t90_critical_values_are_not_normal_intervals(self):
        for df, expected in ((1, 6.3137515148), (2, 2.9199855804), (4, 2.1318467863), (30, 1.6972608866)):
            self.assertAlmostEqual(desk.t90(df), expected, places=8)

    def test_contrast_all_three_branches_and_four_df(self):
        result = desk.deciding_experiment(contrast())
        self.assertEqual(result['verdict'], 'T CONFIRMED')
        self.assertAlmostEqual(result['arm_effect_j'], 12)
        self.assertEqual(result['df'], 4)
        for value in result['d_template_j'].values():
            self.assertAlmostEqual(value, 12.)
        self.assertEqual(desk.deciding_experiment(contrast(0))['verdict'], 'T REJECTED')
        self.assertEqual(desk.deciding_experiment(contrast(8))['verdict'], 'INCONCLUSIVE')
        self.assertEqual(desk.deciding_experiment(contrast()[:-1])['verdict'], 'INCONCLUSIVE')
        runs = contrast()
        runs[0]['pilot7_token_identical'] = False
        self.assertEqual(desk.deciding_experiment(runs)['verdict'], 'INCONCLUSIVE')

    def test_u1_exact_boundaries_and_mutations(self):
        m = member()
        result = desk.acceptance([m], pairs=[(m, m)])
        self.assertEqual([result[k]['status'] for k in ('U1', 'U2', 'U3')], ['pass']*3)
        cases = [('coverage', [{'sample_fraction': .989, 'gaps_ns': []}]),
                 ('coverage', [{'sample_fraction': .99, 'gaps_ns': [], 'max_interval_ns': 2*NS+1}]),
                 ('coverage', [{'sample_fraction': 1., 'gaps_ns': []}]),
                 ('turn_observation', [{'os_nominal': True, 'pm_nominal': True, 'pm_max_gap_s': 1.001}])]
        for key, value in cases:
            changed = deepcopy(m)
            changed[key] = value
            with self.subTest(key=key):
                self.assertEqual(desk.acceptance([changed])['U1']['status'], 'fail')
        m['coverage'] = [{'sample_fraction': .99, 'gaps_ns': [[0, 2*NS]], 'max_interval_ns': 2*NS}]
        self.assertEqual(desk.acceptance([m])['U1']['status'], 'pass')
        m['intervals'] = [{'kind': 'H', 'outcome': 'timeout'}]
        m['turn_admissions'] = 50
        self.assertEqual(desk.acceptance([m])['U1']['status'], 'pass')
        m['turn_admissions'] = 49
        self.assertEqual(desk.acceptance([m])['U1']['status'], 'fail')

    def test_unobserved_is_not_pass_and_exclusions_count_members_once(self):
        m = member()
        m['flags'] = ['thermal.state_unobserved', 'thermal.start_gate_timeout']
        result = desk.acceptance([m])
        self.assertEqual(result['U1']['status'], 'inconclusive')
        self.assertEqual(result['U1']['thermal_excluded_members'], 1)
        self.assertEqual(result['U2']['status'], 'inconclusive')
        self.assertEqual(desk.acceptance([m, deepcopy(m)])['U1']['status'], 'fail')

    def test_u2_range_and_u3_energy_clock_token_bars(self):
        a, b = member(), member('two', slow=43)
        self.assertEqual(desk.acceptance([a, b])['U2']['status'], 'pass')
        b['g0_slow_c'] = 43.001
        self.assertEqual(desk.acceptance([a, b])['U2']['status'], 'fail')
        b = member('two', energy=1008.91)
        self.assertEqual(desk.identical_pair(a, b)['status'], 'pass')
        b['turn_owned_j'] = 1009
        self.assertEqual(desk.identical_pair(a, b)['status'], 'fail')
        b = member('two')
        b['decode_clocks_mhz'] = [1006.]
        b['decode_clock_mhz'] = 1006.
        self.assertEqual(desk.identical_pair(a, b)['status'], 'fail')
        b['tokens'] = [[1, 2, 4]]
        self.assertEqual(desk.identical_pair(a, b)['exclusion'], 'X5')

    def test_u4_windows_are_clusters_and_inconclusive_is_distinct(self):
        anchors_ok = {str(i): {str(j): 1000+j*100 for j in range(4)} for i in range(3)}
        result = desk.cross_window({'a': [1000, 1000], 'b': [1001], 'c': [999]}, 1000, anchor_sessions=anchors_ok)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['sentinels']['df'], 2)
        self.assertEqual(desk.cross_window({'a': [1000], 'b': [1000]}, 1000)['status'], 'inconclusive')
        self.assertEqual(desk.cross_window({'a': [960], 'b': [1000], 'c': [1040]}, 1000)['status'], 'inconclusive')
        self.assertEqual(desk.cross_window({'a': [1003], 'b': [1003], 'c': [1003]}, 1000)['status'], 'fail')
        def anchors(offsets):
            return {str(i): {str(j): 1000+j*100+v for j in range(4)} for i, v in enumerate(offsets)}
        self.assertEqual(desk.cross_window({'a': [1000], 'b': [1000], 'c': [1000]}, 1000, anchor_sessions=anchors([-6, 0, 6]))['status'], 'pass')
        self.assertEqual(desk.cross_window({'a': [1000], 'b': [1000], 'c': [1000]}, 1000, anchor_sessions=anchors([-7, 0, 7]))['status'], 'fail')

    def test_u5_light_bound_scaling_and_heavy_pairs_only(self):
        light = desk.state_sensitivity(heavy=False, smaller_pair_sr_j=400, mean_energy_j=2000,
                                      mean_30b_energy_j=1000, contrast=desk.deciding_experiment(contrast(12)))
        self.assertEqual(light['status'], 'pass')
        self.assertAlmostEqual(light['point_shift_j'], 24)
        failed = desk.state_sensitivity(heavy=False, smaller_pair_sr_j=100, mean_energy_j=2000,
                                       mean_30b_energy_j=1000,
                                       contrast=desk.deciding_experiment(contrast(12)))
        self.assertEqual(failed['status'], 'fail')
        pairs = [(member('a', 1000, 40), member('b', 1002, 41)),
                 (member('c', 1000, 40), member('d', 1004, 42)),
                 (member('e', 1000, 40), member('f', 1006, 43))]
        heavy = desk.state_sensitivity(heavy=True, smaller_pair_sr_j=100, mean_energy_j=1000,
                                      pairs=pairs, release_range_c=3)
        self.assertEqual(heavy['status'], 'pass')
        self.assertAlmostEqual(heavy['beta_j_per_c'], 2)
        self.assertAlmostEqual(heavy['upper90_shift_j'], 6)
        for a, b in pairs:
            b['tokens'] = None
        self.assertEqual(desk.state_sensitivity(heavy=True, smaller_pair_sr_j=100, mean_energy_j=1000,
                                               pairs=pairs, release_range_c=3)['status'], 'inconclusive')

    def test_u6_margins_and_diagnostics_do_not_decide(self):
        benign = [{'pair': p, 'start_ns': i, 'residual_j': [0., 0., 0.],
                   'release_slow_c': i, 'mean_clock_mhz': i} for p in ('spam', 'bank') for i in range(6)]
        kw = {'mean_turn_j': 100, 'mean_30b_turn_j': 100, 'mean_episode_j': 3000,
              'split_rule': 'within_pair_episode_order'}
        self.assertEqual(desk.monitoring_stability(benign, **kw)['status'], 'pass')
        self.assertEqual(desk.monitoring_stability(benign[:-1], **kw)['status'], 'inconclusive')
        for r in benign:
            r['residual_j'] = [0, 2, 4]
        self.assertEqual(desk.monitoring_stability(benign, **kw)['status'], 'fail')
        for r in benign:
            r['residual_j'] = [100 if r['start_ns'] >= 3 else 0]*3
        self.assertEqual(desk.monitoring_stability(benign, **kw)['status'], 'fail')

    def test_v4_u6_uses_half_sr_clustered_margin_without_slope_or_mean_margin(self):
        def benign(per_episode):
            return [{'pair': p, 'start_ns': i, 'trajectory': f'{p}-{i}', 'residual_j': per_episode(i)}
                    for p in ('spam', 'bank') for i in range(6)]
        kw = {'split_rule': 'within_pair_episode_order', 'mean_turn_j': 100, 'mean_30b_turn_j': 100,
              'mean_episode_j': 3000}
        stable = benign(lambda i: [0., 100., 200.])    # the old slope gate failed this
        self.assertEqual(desk.monitoring_stability_v4(stable, cell_residual_sd=10, **kw)['status'], 'pass')
        result = desk.monitoring_stability_v4(stable, **kw)
        self.assertEqual(result['status'], 'inconclusive')
        shifted = benign(lambda i: [0., 0., 0.] if i < 3 else [2., 2., 2.])
        self.assertEqual(desk.monitoring_stability_v4(shifted, cell_residual_sd=10, **kw)['status'], 'pass')
        failed = desk.monitoring_stability_v4(shifted, cell_residual_sd=2, **kw)
        self.assertEqual((failed['status'], failed['margin_j']), ('fail', 1.0))
        self.assertEqual(failed['se_kind'], 'trajectory_clustered')
        self.assertEqual(desk.monitoring_stability_v4(shifted, cell_residual_sd=2, split_rule=None)['status'],
                         'inconclusive')
        self.assertEqual(desk.monitoring_stability_v4(
            [{k: v for k, v in r.items() if k != 'trajectory'} for r in shifted],
            cell_residual_sd=10, **kw)['status'], 'inconclusive')
        # Imprecise intervals are labelled and never pass.
        noisy = benign(lambda i: [0., 50.*(-1)**i, 90.*(-1)**(i//2)])
        wide = desk.monitoring_stability_v4(noisy, cell_residual_sd=1, **kw)
        self.assertNotEqual(wide['status'], 'pass')
        self.assertEqual(sorted(wide['turn_position_residual_means']['means_j']), [0, 1, 2])
        # A pre-computed legacy-rule U6 cannot be accepted by the v4 acceptance.
        legacy = desk.monitoring_stability(stable, **kw)
        self.assertEqual(desk.acceptance([member()], u6=legacy, v4=True)['U6']['status'], 'inconclusive')

    def test_journal_release_verification_and_energy_are_recomputed(self):
        p = policy()
        intervals = [gate('G0', -10*NS, 0), gate('H', 4*NS, 6*NS)]
        intervals[0]['exit_sample_ns'] = 0
        intervals[1]['exit_sample_ns'] = 6*NS
        ep = episode(turns=(turn(),), hardware={'thermal': {'policy': p, 'intervals': intervals}})
        journal = [{'kind': 'sample', 'monotonic_ns': i*NS, 'finished': {'monotonic_after_ns': i*NS},
                    'sensors': {'Tfak': 40., 'Tslw': 40.}, 'errors': {}} for i in range(-10, 11)]
        pm = [{'start_ns': i*NS, 'end_ns': (i+1)*NS, 'state': 'Nominal', 'active_ns': NS, 'clock_mhz': 1000}
              for i in range(-10, 10)]
        def read():
            return desk.member_record(ep, journal, os_readings=[(i*NS, 0) for i in range(11)],
                                      registered_os_readings=[(i*NS, 0) for i in range(11)],
                                      pm_samples=pm, pm_period_s=1, source='mock', channel='package',
                                      turn_rows=[{'generation': {'output_token_ids': [1, 2, 3]}}])
        record = read()
        self.assertEqual(record['gross_episode_j'], 1000)
        self.assertEqual(record['turn_owned_j'], 600)
        self.assertEqual(record['exclusion_intervals'][1]['entry_stamp']['epoch_ns'], 127*NS)
        self.assertTrue(all(r['journal_verified'] for r in record['releases']))
        self.assertEqual(desk.acceptance([record])['U1']['status'], 'pass')
        journal[16]['sensors']['Tslw'] = 42
        self.assertEqual(desk.acceptance([read()])['U2']['status'], 'fail')
        # A claimed previous-release reference cannot legitimize ratcheting.
        journal[16]['sensors']['Tslw'] = 40
        intervals[1]['reference'] = {'fast_c': 41., 'slow_c': 41.}
        self.assertEqual(desk.acceptance([read()])['U2']['status'], 'fail')

    def test_missing_registered_span_and_unfrozen_u6_are_inconclusive(self):
        m = member()
        del m['registered_os_observed']
        self.assertEqual(desk.acceptance([m])['U1']['status'], 'inconclusive')
        self.assertEqual(desk.monitoring_stability([], mean_turn_j=100, mean_30b_turn_j=100,
                                                   mean_episode_j=1000)['status'], 'inconclusive')

    def test_w1_report_cannot_claim_u4_u6_control_and_prints_exact_rule(self):
        runs = contrast(12)
        for i, run in enumerate(runs):
            run['window'] = 'W1'
            run['identical_work_group'] = run['template']+run['arm']
            run['per_turn'] = [{'owned_j': run['turn_owned_j'], 'decode_clock_mhz': 1000, 'slow_c': 40}]
        report = desk.window_report(runs, cross_windows={'synthetic': {'status': 'pass'}},
                                    sensitivity={'synthetic': {'status': 'pass'}}, monitoring={'synthetic': {'status': 'pass'}})
        for k in (4, 5, 6):
            self.assertEqual(report['model_windows']['synthetic/W1'][f'U{k}']['status'], 'inconclusive')
        text = desk.markdown_report(report)
        self.assertIn('T CONFIRMED', text)
        self.assertIn('same sign', text)
        self.assertIn('df=4', text)
        self.assertIn('Δdecode MHz', text)

    @patch('scripts.align_v4_thermal_desk.bundle_pack_tags', return_value=['align-v4'])   # stands in for a W1 member
    @patch('joulewise.align.apple.v4_registration.validate_u3')
    def test_cli_reads_synthetic_bundle_and_writes_reviewable_tables(self, _unruled_u3, _w1_pack_tag):
        # Isolate table rendering from R11's deliberate pending registration gate.
        from tests.align.test_thermal_gate import NativeIntegrationTests
        from scripts.align_v4_thermal_desk import main
        helper = NativeIntegrationTests('test_real_workload_endpoint_budget_and_held_stream_keep_exact_tokens')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bundle, status, _ = helper.held_run(root/'fake-member')
            self.assertEqual(status.status.value, 'succeeded')
            manifest = root/'manifest.json'
            manifest.write_text(json.dumps({'members': [{'bundle': str(bundle), 'window': 'W1',
                                                        'turn_owned_j': 123456}]}))
            output = root/'desk'
            self.assertEqual(main(['--manifest', str(manifest), '--output', str(output)]+
                                  self.synthetic_registration(root)), 0)
            report = json.loads((output/'PILOT.json').read_text())
            self.assertNotIn('turn_owned_j', report['members'][0])
            self.assertNotIn('energy_flags', report['members'][0])
            full = json.loads((output / 'archive/withheld/PILOT.full.json').read_text())
            self.assertNotEqual(full['members'][0]['turn_owned_j'], 123456)
            self.assertIn('trace.missing', full['members'][0]['energy_flags'])
            self.assertNotEqual(next(iter(report['model_windows'].values()))['U1']['status'], 'pass')
            # PR #774 Sol F1: before release the standalone desk writes the sealed THERMAL.md; the reviewable
            # full tables go to the withheld archive and open with it.
            self.assertEqual(report['release_guard']['status'], 'withheld_until_series_complete')
            self.assertNotIn('Exact exclusion intervals', (output/'THERMAL.md').read_text())
            self.assertIn('Exact exclusion intervals', (output/'archive/withheld/THERMAL.full.md').read_text())

    @patch('joulewise.align.apple.v4_registration.validate_u3')
    def test_cli_keeps_a_member_without_artifact_and_refuses_unresolved_references(self, _unruled_u3):
        # Synthetic rendering only; the real U3 refusal is tested in test_v4_r11.
        from tests.align.test_thermal_gate import NativeIntegrationTests
        from scripts.align_v4_thermal_desk import main
        helper = NativeIntegrationTests('test_real_workload_endpoint_budget_and_held_stream_keep_exact_tokens')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bundle, status, _ = helper.held_run(root/'fake-member')
            self.assertEqual(status.status.value, 'succeeded')
            present = {'bundle': str(bundle), 'window': 'W1'}
            missing = {'bundle': str(root/'never-written'), 'id': 'failed-member', 'window': 'W1',
                       'model': 'qwen3-30b-a3b'}
            manifest = root/'manifest.json'
            manifest.write_text(json.dumps({'members': [present, missing]}))
            reg_args = self.synthetic_registration(root)
            self.assertEqual(main(['--manifest', str(manifest), '--output', str(root/'desk')]+reg_args), 0)
            rows = {m['id']: m for m in json.loads((root/'desk'/'PILOT.json').read_text())['members']}
            self.assertIn('member.artifact_missing', rows['failed-member']['flags'])
            self.assertTrue(rows['failed-member']['excluded'])
            self.assertEqual(len(rows), 2)
            for key in ('pilot7_reference_id', 'compare_reference_id'):
                manifest.write_text(json.dumps({'members': [{**present, key: 'nobody'}]}))
                with self.assertRaisesRegex(ValueError, f'unresolved {key}: nobody'):
                    main(['--manifest', str(manifest), '--output', str(root/f'desk-{key}')]+reg_args)

    def test_k_session_reader_u4_pass_fail_and_inconclusive(self):
        def write(root, index, offset=0, complete=True):
            evidence = {'session_id': f's{index}',
                        'anchors': {str(j): 1000 + 100*j + offset for j in range(4)},
                        'sentinel_energies_j': {'synthetic': [1000]},
                        'sentinel_reference_j': 1000}
            if not complete:
                evidence.pop('anchors')
            path = root/f'p{index}.json'
            path.write_text(json.dumps({'session_id': f's{index}', 'v4_desk_evidence': evidence}))
            return path
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            good = [write(root, i, offset) for i, offset in enumerate((-6, 0, 6))]
            result = desk.session_desk_evidence(good)
            self.assertEqual(result['cross_windows']['synthetic']['status'], 'pass')
            bad = [write(root, i, offset) for i, offset in enumerate((-7, 0, 7))]
            self.assertEqual(desk.session_desk_evidence(bad)['cross_windows']['synthetic']['status'], 'fail')
            incomplete = [write(root, i, complete=False) for i in range(3)]
            self.assertEqual(desk.session_desk_evidence(incomplete)['cross_windows']['synthetic']['status'],
                             'inconclusive')
            empty = root/'empty.json'
            empty.write_text('{}')
            self.assertEqual(desk.session_desk_evidence([empty])['status'], 'inconclusive')

    def test_k_session_adapter_is_explicit_and_carries_u5_u6(self):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i in range(3):
                path = Path(d)/f'{i}.json'
                path.write_text('{}')
                paths.append(path)
            u5 = {'synthetic': {'status': 'fail'}}
            u6 = {'synthetic': {'status': 'inconclusive'}}
            def adapter(_pilots):
                return {'anchors': {str(i): {str(j): 1000+100*j for j in range(4)} for i in range(3)},
                        'sentinels': {'synthetic': {str(i): [1000] for i in range(3)}},
                        'sentinel_reference_j': 1000, 'u5': u5, 'u6': u6}
            result = desk.session_desk_evidence(paths, adapter=adapter)
            self.assertEqual(result['adapter'], 'external')
            self.assertEqual(result['sensitivity'], u5)
            self.assertEqual(result['monitoring'], u6)

    def test_session_reader_computes_u5_u6_from_portable_inputs(self):
        benign = [{'pair': pair, 'start_ns': i, 'trajectory': f'{pair}-{i}', 'residual_j': [0., 0., 0.]}
                  for pair in ('spam', 'bank') for i in range(6)]
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for i in range(3):
                part = {'session_id': str(i), 'anchors': {str(j): 1000+100*j for j in range(4)},
                        'sentinel_energies_j': {'synthetic': [1000]}, 'sentinel_reference_j': 1000}
                if i == 0:
                    part['u5_inputs'] = {'synthetic': {'heavy': False, 'smaller_pair_sr_j': 400,
                        'mean_energy_j': 2000, 'mean_30b_energy_j': 1000,
                        'contrast': desk.deciding_experiment(contrast(12))}}
                    part['u6_inputs'] = {'synthetic': {'benign': benign, 'cell_residual_sd': 10,
                        'split_rule': 'within_pair_episode_order'}}
                path = Path(d)/f'{i}.json'
                path.write_text(json.dumps({'v4_desk_evidence': part}))
                paths.append(path)
            result = desk.session_desk_evidence(paths)
            self.assertEqual(result['sensitivity']['synthetic']['status'], 'pass')
            self.assertEqual(result['monitoring']['synthetic']['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
