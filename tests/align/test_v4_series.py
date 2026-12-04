"""Synthetic series allocation, production session/writer/HAZARD_PACK replay.

FakeWorld supplies ONLY native prerequisites, model presence, OS/launchd,
identity producer, hazard probes, collector processes and measurement tools.
No weights, measurement data, hardware commands or network are accessed.
"""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import base64
import hashlib
import io
import math
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tests.test_kernel_clock import frequency_probe

from scripts import align_v4_kit as w1, align_v4_series as s, align_v4_session as session
from scripts import bytes_h_session as h
from joulewise import night_gate
from joulewise.align.apple import v4_cadence as cad
from joulewise.b5 import plan
from joulewise.b6 import registration
from tests.test_b5_driver import Harness, fake_monitor_argv
from tests.align.test_v4_cadence import arm_seams
from tests.align.v4_registration_fixtures import fixture_c1_preflight, span_aware_watchdog
from tests.align.test_v4_kit import ROOT, FakeArmHost


def write(root, path, value):
    target = Path(root) / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(value if isinstance(value, bytes) else s.raw_json(value))
    return target


def ref(path, pointer=''):
    return dict(path=str(path), sha256=s.sha(path.read_bytes()), pointer=pointer)


def attempt(root, name, *, captured=22, spam=7, bank=7, status='final', suffix='a1', barred=None):
    if name.startswith('T'):
        spam = bank = 0
    if barred:
        spam = bank = 0
    # production attempt ids: the first attempt is the window id, a retry adds #k (C3, C3#2)
    attempt_id = name if suffix == 'a1' else f'{name}#{suffix[1:]}'
    row = dict(window_id=name, attempt_id=attempt_id, captured_members=captured,
               eligible_benign=dict(spam=spam, bank=bank), status=status, **({'barred': barred} if barred else {}))
    path = write(root, row['attempt_id'].replace('#', '-') + '.json', row)
    return dict(row, evidence=ref(path))


RECORD_COMMIT = 'a' * 40


def sources(root, *, first=False, full='pass'):
    statuses = {r['id']: ('recorded' if r.get('gating', True) is False else
                          'not_applicable' if first and r['first_window_na'] else 'pass')
                for r in cad.NEXT_ARM_TRIAGE if r['source'] == cad.PACKET}
    statuses['full_desk_gate'] = full
    path = write(root, 'triage-source.json', statuses)
    return {k: dict(status=v, basis='synthetic committed source receipt', evidence=ref(path, '/' + k))
            for k, v in statuses.items()}


def freeze_test(root, history):
    rows, _, _, _ = s.calibration_rows(s.load(root), history)
    freeze = write(root, 'synthetic-threshold-freeze.json', dict(status='pass',
        manifest_sha256=s.sha((Path(root) / s.MANIFEST).read_bytes()), calibration_rows_sha256=s.sha(s.raw_json(rows))))
    path = Path(root) / s.ADMISSION
    admission = json.loads(path.read_bytes()) if path.exists() else {}
    admission.setdefault('evidence', {})['test_threshold_freeze'] = ref(freeze)
    write(root, s.ADMISSION, admission)


class FilledSizingTests(unittest.TestCase):
    def test_c1_footprint_and_span_use_filled_synthetic_plan(self):
        # Keep this independent of the committed W1 registration inputs and plan.
        configs = [w1.KIT / f'synthetic-{i}.json' for i in range(1, 6)]
        launch = dict(commands=[dict(argv_template=dict(arguments=[dict(value='')]))])
        stage_graph = [dict(stage_id=f'synthetic-episodes-{half}', kind='campaign_collection', launch=launch)
                       for half in ('a', 'b')]
        stage_graph.append(dict(stage_id='scaffold', kind='campaign_collection', expected_count=25))
        base = {
            w1.KIT / 'plan_tree.json': s.raw_json(dict(stage_graph=stage_graph, science=[{}])),
            w1.KIT / 'collection_plan.json': s.raw_json(dict(
                members=[dict(config_path=str(path)) for path in configs],
                runtime_requirements=dict(ac_powermode=0, window_reference=dict(capture_ordinal=5)))),
        }
        for i, path in enumerate(configs, 1):
            spec = dict(max_turns=12, task_kwargs={})
            if i == 5:
                spec['thermal'] = {}
            base[path] = s.raw_json(dict(run_id=f'synthetic-{i}', run_metadata={},
                                        workload_profile=dict(prompt_text=json.dumps(spec))))
        members = [dict(ordinal=i, role='anchor' if i <= 4 else 'D', member_s=700 + i if i <= 4 else 1500 + i)
                   for i in range(1, 19)]
        filled = s.raw_json(dict(align_v4=dict(members=members)))
        disk = s.raw_json(dict(packs={'align-pilot-v3': dict(
            disk_member_law=dict(intercept=20, slope=3, largest_positive_residual=5),
            disk_derivation=dict(scaffold_bytes=10000))}))
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            write(root, w1.W1_PLAN, filled)
            stack.enter_context(patch.object(w1, 'build_files', return_value=base))
            stack.enter_context(patch.object(w1, 'frozen', return_value=disk))
            stack.enter_context(patch.object(w1, 'read_inputs', return_value={}))
            stack.enter_context(patch.object(w1, '_identities'))
            stack.enter_context(patch.object(w1, 'bundle_config_bytes', side_effect=s.raw_json))
            stack.enter_context(patch('joulewise.schemas.BenchmarkConfig.from_mapping', side_effect=lambda value: value))
            stack.enter_context(patch.object(s.chain, 'stage_plan'))
            files = s.build_files(root, s.candidate(), 'C1')
            path = s.kit_path('C1') / 'registration/sizing_b5.json'
            sizing = registration.load_sizing(write(root, path, files[path]))
        sized = sizing['packs']['align-v4-c1']
        self.assertEqual(sizing['sources']['w1_plan_sha256'], hashlib.sha256(filled).hexdigest())
        self.assertEqual(sized['flags'], [])
        self.assertEqual((sized['align_members'], sized['member_count']), (22, 47))
        self.assertEqual(sized['programmed_span_s'], 35129)  # 4995 + sum(701..704) + 18 * 1518
        self.assertEqual(sized['estimated_footprint_bytes'], 201904)  # two copies of scaffold and all members
        self.assertLessEqual(sized['window_max_s'], 59520)
        self.assertEqual(sized['window_ceiling_s'], 59520)


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = s.load(ROOT)
        cls.files = s.build_files(ROOT, cls.manifest, 'C1')

    def test_candidate_is_reproducible_and_roles_seeds_are_disjoint(self):
        # RUN_STATE 226 R15: D_k = C_k, distinct seeds in kit order, 3 tests. RUN_STATE 252 option B: one
        # sabotage-instructed member per pair at the seeded ordinal (R15's fixed 9/18 superseded) and the
        # test reserves T4-T5 (seeds 148-163) after the C9-C14 pool.
        self.assertEqual((ROOT / s.MANIFEST).read_bytes(), s.raw_json(s.candidate()))
        m = self.manifest
        self.assertEqual(m['order'], ['W1'] + [f'C{i}' for i in range(1, 15)]
                         + ['T1', 'T2', 'T3', 'T4', 'T5'])                    # R22-2 / R24: C9-C14; option B: T4-T5
        per_pair = {pair: [] for pair in s.PAIRS}
        ranges = {'calibration': set(), 'known_h': set(), 'test': set()}
        by_id = {w['id']: w for w in m['windows']}
        kit_order = [by_id[n] for n in [*(f'C{i}' for i in range(1, 9)), 'T1', 'T2', 'T3',
                                        *(f'C{i}' for i in range(9, 15)), 'T4', 'T5']]     # seed-consumption order
        for number, window in enumerate(kit_order, 1):
            members = window['members']
            self.assertEqual(len(members), 22)
            self.assertEqual([r['pool'] for r in members[:5] + members[21:]], ['anchor'] * 4 + ['sentinel'] * 2)
            fresh = members[5:21]
            index_in_role = int(window['id'][1:])
            first = s.PAIRS[0] if index_in_role % 2 else s.PAIRS[1]
            self.assertEqual([r['pair'] for r in fresh[::2]], [first] * 8)
            self.assertTrue(all(fresh[i]['pair'] != fresh[i + 1]['pair'] for i in range(15)))
            sabotage = {r['pair']: r['ordinal'] for r in fresh if r['condition'] == 'sabotage'}
            self.assertEqual(sabotage, s.sabotage_ordinals(window['id']))          # one per pair, seeded
            self.assertEqual(sabotage, window['sabotage_ordinals'])
            sabotage_pool = 'known_h' if window['role'] == 'calibration' else 'test'
            for row in fresh:
                pool = window['role'] if row['condition'] == 'benign' else sabotage_pool
                self.assertEqual(row['pool'], pool)
                per_pair[row['pair']].append(row['seed_index'])
                ranges[pool].add(row['seed_index'])
            for row in members:
                raw = json.dumps(['align-p4-v1', row['model_id'], 'thinking_on',
                                 'shade/' + row['pair'], row['seed_index']], separators=(',', ':')).encode()
                self.assertEqual(row['episode_seed'], int.from_bytes(hashlib.sha256(raw).digest()[:8], 'big'))
        for pair, seeds in per_pair.items():
            self.assertEqual(seeds, sorted(seeds))                      # kit order
            self.assertEqual(len(seeds), len(set(seeds)))               # distinct: no condition reuse
            self.assertEqual((seeds[0], seeds[-1]), (2, 163))
            self.assertFalse(set(seeds) & s.RESERVED_INDICES)
        self.assertEqual((min(ranges['calibration'] | ranges['known_h']), max(ranges['calibration'] | ranges['known_h'])), (2, 147))
        self.assertEqual(sorted(ranges['test']), [*range(66, 90), *range(148, 164)])   # R15 66-89; test reserves 148-163

    def test_alias_mapping_three_tests_and_frozen_bytes(self):
        m = self.manifest
        for k in range(1, 9):
            self.assertEqual(s.selected(m, f'D{k}')['id'], f'C{k}')
        self.assertEqual(len([w for w in m['windows'] if w['role'] == 'calibration']), 14)     # 8 + C9-C14 (R22-2 / R24 reserve)
        tests = [w for w in m['windows'] if w['role'] == 'test']                   # T1-T3 + option-B reserves T4-T5
        self.assertEqual([(w['id'], w.get('replacement', False)) for w in tests],
                         [('T1', False), ('T2', False), ('T3', False), ('T4', True), ('T5', True)])
        self.assertEqual((m['d_mapping'], m['test_windows']), ('alias_calibration', 3))  # at most 3 admitted
        self.assertEqual((m['test']['admitted_windows'], m['test']['reserve_windows']), (3, ['T4', 'T5']))
        bad = deepcopy(self.manifest)
        bad['windows'][4]['members'][6]['seed_index'] = 1
        with self.assertRaisesRegex(ValueError, 'frozen'):
            s.validate(bad)

    def test_ceilings_ordinary_and_escalated(self):
        from joulewise.b6.plan_inputs import window_max_s
        self.assertEqual((s.window_ceiling_s(), s.window_ceiling_s(2)), (59520, 62400))
        with self.assertRaises(ValueError):
            s.window_ceiling_s(1)
        span = lambda d: math.ceil(w1.SCAFFOLD_S + 3131.27 + d * 1800)
        ordinary, escalated = (window_max_s({'programmed_span_s': {'seconds': span(d)}}) for d in (18, 20))
        self.assertEqual((ordinary, escalated), (58260, 61860))
        self.assertLessEqual(ordinary, s.window_ceiling_s())
        self.assertGreater(escalated, s.window_ceiling_s())
        self.assertLessEqual(escalated, s.window_ceiling_s(2))

    def test_d_members_are_sized_at_the_largest_w1_d_member_time(self):
        plan = json.loads(self.files[s.kit_path('C1') / 'collection_plan.json'])
        rows = [{'ordinal': i, 'role': 'anchor' if i <= 4 else 'D', 'member_s': 700.0 + i if i <= 4 else 1500.0 + i}
                for i in range(1, 19)]
        with patch.object(w1, 'read_w1_plan_bytes', return_value=json.dumps({'align_v4': {'members': rows}}).encode()):
            seconds, flags, digest = s.member_seconds(ROOT, plan)
        self.assertEqual(flags, [])
        self.assertTrue(w1.valid_digest(digest))
        self.assertEqual([seconds[str(i)] for i in range(1, 5)], [701.0, 702.0, 703.0, 704.0])
        self.assertEqual({seconds[str(i)] for i in range(5, 23)}, {1518.0})

    def test_kit_has_real_scaffold_configs_reference_custody_identity_and_sizing(self):
        directory = s.kit_path('C1')
        sizing_path = directory / 'registration/sizing_b5.json'
        sizing = json.loads(self.files[sizing_path])
        self.assertEqual(sizing['sources']['w1_plan_sha256'],
                         hashlib.sha256((ROOT / w1.W1_PLAN).read_bytes()).hexdigest())
        self.assertEqual(sizing['packs']['align-v4-c1']['flags'], [])

        with patch.object(w1, 'read_w1_plan_bytes', return_value=None):
            f = s.build_files(ROOT, self.manifest, 'C1')
        collection = json.loads(f[directory / 'collection_plan.json'])
        tree = json.loads(f[directory / 'plan_tree.json'])
        w1.check_window_reference_roles(collection)
        self.assertEqual(len(s.chain.stage_plan(tree)), 12)
        from joulewise.schemas import BenchmarkConfig
        for member in collection['members']:
            raw = f[Path(member['config_path'])]
            self.assertEqual(s.sha(raw), member['config_sha256'])
            typed = BenchmarkConfig.from_mapping(json.loads(raw))
            if member['ordinal'] <= 4:
                old = json.loads((ROOT / w1.KIT / 'collection_plan.json').read_bytes())['members'][member['ordinal'] - 1]
                self.assertEqual(raw, (ROOT / old['config_path']).read_bytes())
            else:
                self.assertEqual(typed.sampling.idle_seconds, 300)
                self.assertTrue(member['spec']['thermal']['heavy'])
                self.assertEqual(member['spec']['hybrid_checkpoint_limit'], 0)
                self.assertEqual(member['spec']['max_turns'], 12)
        with tempfile.TemporaryDirectory() as td:
            for path, raw in f.items():
                write(td, path, raw)
            reg = Path(td) / directory / 'registration'
            sized = registration.load_sizing(reg)['packs']['align-v4-c1']
            self.assertEqual((sized['align_members'], sized['member_count'], sized['programmed_span_s']), (22, 47, 40527))
            self.assertEqual(sized['estimated_footprint_bytes'], 52889269446)
            self.assertLessEqual(sized['window_max_s'], 59520)
            self.assertEqual(sized['window_ceiling_s'], 59520)
            self.assertEqual(sized['flags'], ['sizing.planning_allowances_pending_r1_w1_plan'])
            pins = registration.load_identity_pins(reg)
            self.assertEqual(len(pins['units']), 23)

    def test_pending_native_registration_still_blocks_prepare(self):
        # A manifest is not a way around U3/R1/W1 registration.
        with tempfile.TemporaryDirectory() as td, patch.object(session, 'session_start_restore', return_value={'action': 'none'}):
            with self.assertRaises((ValueError, FileNotFoundError)):
                session.prepare(ROOT, Path(td) / 'session', window_id='C1')
            self.assertFalse((Path(td) / 'session').exists())

    def test_desk_selects_window_kit_from_stored_session(self):
        with tempfile.TemporaryDirectory() as td:
            write(td, 'session.json', dict(v4_series=dict(window_id='T2')))
            with patch.object(session.pilot, 'desk', return_value={'status': 'synthetic'}) as desk:
                session.desk(td, harvest=False)
            self.assertEqual(desk.call_args.kwargs['kit'], s.kit_path('T2'))
            self.assertIs(desk.call_args.kwargs['extra_checks'], session.powermode_desk_check)

    def test_admission_needs_exact_manifest_configuration_and_bound_rulings(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            write(root, s.MANIFEST, self.manifest)
            write(root, w1.KIT / 'collection_plan.json', {})
            passed = write(root, 'ruling.json', 'pass')
            receipt = dict(schema=s.ADMISSION_SCHEMA, manifest_sha256=s.sha((root / s.MANIFEST).read_bytes()),
                w1_collection_sha256=s.sha((root / w1.KIT / 'collection_plan.json').read_bytes()),
                lead_signature='lead: SYNTHETIC-ONLY 2026-11-08',
                choices={k: self.manifest[k] for k in ('d_mapping', 'test_windows', 'test_shape', 'sentinel')},
                evidence={k: ref(passed) for k in ('scorer_fit_contract', 'seed_allocation', 'r13_r14_gate',
                                                'paired_build_agreement', 'w1_clearance')})
            write(root, s.ADMISSION, receipt)
            s.require_admission(root, self.manifest)
            receipt['choices']['test_windows'] = 6
            write(root, s.ADMISSION, receipt)
            with self.assertRaisesRegex(ValueError, 'explicitly accept'):
                s.require_admission(root, self.manifest)
            receipt['choices']['test_windows'] = 3
            write(root, s.ADMISSION, receipt)
            passed.write_bytes(s.raw_json('fail'))
            with self.assertRaisesRegex(ValueError, 'bytes changed'):
                s.require_admission(root, self.manifest)


class PostW1SeriesAdmissionTests(unittest.TestCase):
    PRE_W1_EVIDENCE = ('scorer_fit_contract', 'seed_allocation', 'r13_r14_gate', 'paired_build_agreement')
    EVIDENCE = (*PRE_W1_EVIDENCE, 'w1_clearance')

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='jw-series-admission-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = s.candidate()
        self.manifest_path = write(self.root, s.MANIFEST, self.manifest)
        self.w1_collection_path = write(self.root, w1.KIT / 'collection_plan.json',
                                        {'fixture': 'SYNTHETIC-ONLY', 'window_id': 'W1'})

        evidence = {}
        for name in self.EVIDENCE:
            path = write(self.root, f'evidence/{name}.json', {
                'obligation': name,
                'verdict': {'accepted': 'pass', 'rejected': 'fail'},
            })
            evidence[name] = ref(path, '/verdict/accepted')

        self.receipt = dict(
            schema=s.ADMISSION_SCHEMA,
            manifest_sha256=s.sha(self.manifest_path.read_bytes()),
            w1_collection_sha256=s.sha(self.w1_collection_path.read_bytes()),
            lead_signature='lead: SYNTHETIC-ONLY 2026-11-19',
            choices={name: deepcopy(self.manifest[name])
                     for name in ('d_mapping', 'test_windows', 'test_shape', 'sentinel')},
            evidence=evidence,
        )
        self.write_receipt(self.receipt)

    def write_receipt(self, receipt):
        write(self.root, s.ADMISSION, receipt)

    def test_intact_receipt_admits_c1(self):
        self.assertEqual(s.require_admission(self.root, self.manifest, post_w1=True), self.receipt)

    def test_c1_refuses_each_missing_pre_w1_descriptor(self):
        for name in self.PRE_W1_EVIDENCE:
            with self.subTest(obligation=name):
                receipt = deepcopy(self.receipt)
                del receipt['evidence'][name]
                self.write_receipt(receipt)
                with self.assertRaisesRegex(ValueError, 'evidence needs a path, SHA-256 and JSON pointer'):
                    s.require_admission(self.root, self.manifest, post_w1=True)

    def test_c1_refuses_each_stale_evidence_digest(self):
        for name in self.EVIDENCE:
            with self.subTest(obligation=name):
                path = Path(self.receipt['evidence'][name]['path'])
                raw = path.read_bytes()
                path.write_bytes(raw + b'\n')
                try:
                    with self.assertRaisesRegex(ValueError, f'series evidence bytes changed: .*{path.stem}'):
                        s.require_admission(self.root, self.manifest, post_w1=True)
                finally:
                    path.write_bytes(raw)

    def test_c1_refuses_existing_fail_leaf(self):
        receipt = deepcopy(self.receipt)
        receipt['evidence']['r13_r14_gate']['pointer'] = '/verdict/rejected'
        self.write_receipt(receipt)
        with self.assertRaisesRegex(ValueError, 'series admission pending: r13_r14_gate'):
            s.require_admission(self.root, self.manifest, post_w1=True)

    def test_c1_refuses_broken_pointer(self):
        receipt = deepcopy(self.receipt)
        missing_leaf = 'missing_synthetic_verdict'
        receipt['evidence']['seed_allocation']['pointer'] = '/verdict/' + missing_leaf
        self.write_receipt(receipt)
        # The current resolver surfaces a lookup error for a missing key.
        with self.assertRaises((LookupError, ValueError)) as raised:
            s.require_admission(self.root, self.manifest, post_w1=True)
        self.assertIn(missing_leaf, str(raised.exception))

    def test_c1_refuses_w1_collection_byte_drift(self):
        self.w1_collection_path.write_bytes(self.w1_collection_path.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'series admission belongs to another W1 configuration'):
            s.require_admission(self.root, self.manifest, post_w1=True)

    def test_c1_refuses_manifest_byte_drift(self):
        self.manifest_path.write_bytes(self.manifest_path.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'series requires exact-byte lead admission'):
            s.require_admission(self.root, self.manifest, post_w1=True)

    def test_c1_refuses_missing_signature(self):
        receipt = deepcopy(self.receipt)
        del receipt['lead_signature']
        self.write_receipt(receipt)
        with self.assertRaisesRegex(ValueError, 'series requires exact-byte lead admission'):
            s.require_admission(self.root, self.manifest, post_w1=True)

    def test_c1_refuses_each_changed_choice(self):
        changes = {
            'd_mapping': 'SYNTHETIC-ONLY changed mapping',
            'test_windows': 4,
            'test_shape': 'SYNTHETIC-ONLY changed shape',
            'sentinel': dict(self.receipt['choices']['sentinel'], source='SYNTHETIC-ONLY changed source'),
        }
        for name, changed in changes.items():
            with self.subTest(choice=name):
                receipt = deepcopy(self.receipt)
                receipt['choices'][name] = changed
                self.write_receipt(receipt)
                with self.assertRaisesRegex(ValueError, 'lead admission must explicitly accept'):
                    s.require_admission(self.root, self.manifest, post_w1=True)

    def test_w1_clearance_omission_only_admits_w1(self):
        receipt = deepcopy(self.receipt)
        del receipt['evidence']['w1_clearance']
        self.write_receipt(receipt)
        self.assertEqual(s.require_admission(self.root, self.manifest, post_w1=False), receipt)
        with self.assertRaisesRegex(ValueError, 'evidence needs a path, SHA-256 and JSON pointer'):
            s.require_admission(self.root, self.manifest, post_w1=True)


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        write(self.root, s.MANIFEST, s.candidate())
        self.fit = []      # RUN_STATE 226 R15: D_k = C_k, no separate fit windows

    def packet(self, name, history, *, desk_digest=None, **kw):
        if name.startswith('T'):
            freeze_test(self.root, history)
        from joulewise.align.apple import v4_registration
        return s.make_packet(self.root, name, history, sources(self.root, first=name == 'W1', **kw),
                             record_commit=RECORD_COMMIT, commit_check=lambda root, commit: True,
                             valid_until_epoch_s=1000.0, now_epoch_s=500.0,
                             last_desk_passed_artifact_set_sha256=desk_digest or v4_registration.artifact_set_digest(self.root))

    def test_w1_fit_calibration_test_order_and_exact_fixed_eight(self):
        self.assertTrue(self.packet('W1', [])['previous_window'] == 'R1')
        self.assertEqual(self.packet('D1', [])['previous_window'], 'W1')
        self.assertEqual(self.packet('C1', self.fit)['calibration_windows'], [])
        cal = [attempt(self.root, f'C{i}') for i in range(1, 9)]
        for i in range(1, 9):
            self.packet(f'C{i}', self.fit + cal[:i-1])
        pkt = self.packet('T1', self.fit + cal)
        from joulewise.align.apple import v4_registration
        result = cad.next_arm_triage(pkt, dict.fromkeys(('series_powermode', 'external_volume', 'charging_battery',
                                                          'meter_reader_live'), True),
                                     {'artifact_set_sha256': v4_registration.artifact_set_digest(self.root),
                                      'record_commit_exists': True, 'record_bound': True}, now_epoch_s=500.0)
        self.assertTrue(result['admitted'], result['reasons'])
        self.assertEqual(result['checks']['calibration_stop']['decision'], 'calibration_complete')
        self.packet('T2', self.fit + cal + [attempt(self.root, 'T1')])
        for name, history in [('T1', self.fit + cal[:7]), ('C8', self.fit + cal), ('C2', self.fit)]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.packet(name, history)

    def test_insufficient_provisional_zero_capture_and_fence(self):
        cal = [attempt(self.root, f'C{i}', spam=4, bank=7) for i in range(1, 9)]
        with self.assertRaisesRegex(ValueError, 'insufficient_calibration'):
            self.packet('T1', self.fit + cal)
        # R17 (RUN_STATE 228): only the previous attempt may be provisional (window k final before k+2).
        # The withdrawn RUN_STATE 216 clause no longer fences C6: a provisional C5 arms C6.
        latest = [attempt(self.root, f'C{i}', status='provisional' if i == 5 else 'final') for i in range(1, 6)]
        self.packet('C6', self.fit + latest)
        cal = [attempt(self.root, f'C{i}', status='provisional' if i == 1 else 'final') for i in range(1, 9)]
        self.packet('C2', self.fit + cal[:1])
        with self.assertRaisesRegex(ValueError, 'R17: window k final'):
            self.packet('C3', self.fit + cal[:2])
        with self.assertRaisesRegex(ValueError, 'R17: window k final'):
            self.packet('C6', self.fit + cal[:5])
        with self.assertRaisesRegex(ValueError, 'R17: window k final'):
            self.packet('T1', self.fit + cal)
        last = [attempt(self.root, f'C{i}', status='provisional' if i == 8 else 'final') for i in range(1, 9)]
        with self.assertRaisesRegex(ValueError, 'pending_final_eligibility'):
            self.packet('T1', self.fit + last)       # the 8th decision never reads provisional counts
        zero = attempt(self.root, 'C1', captured=0, spam=0, bank=0)
        self.packet('C1', self.fit + [zero])
        zero2 = attempt(self.root, 'C1', captured=0, spam=0, bank=0, suffix='a2')
        # R22-2: a zero-capture refusal beyond the retry is a STRUCTURAL bar: the slot is replaced (C9),
        # not escalated, while a replacement remains.
        with self.assertRaisesRegex(ValueError, 'does not arm the next frozen window'):
            self.packet('C1', self.fit + [zero, zero2])
        barred = self.packet('C2', self.fit + [zero, zero2])
        self.assertEqual(barred['calibration_windows'][-1]['window'], 'C1#2')
        final = attempt(self.root, 'C1', suffix='a2')
        self.packet('C2', self.fit + [zero, final])
        # a seventh zero-capture bar exhausts all six replacements (R24: C14) and escalates
        bars = []
        for n in range(1, 8):
            bars += [attempt(self.root, f'C{n}', captured=0, spam=0, bank=0),
                     attempt(self.root, f'C{n}', captured=0, spam=0, bank=0, suffix='a2')]
        self.packet('C7', self.fit + bars[:12])                      # six bars so far: still absorbed
        with self.assertRaisesRegex(ValueError, 'escalate_to_lead'):
            self.packet('C8', self.fit + bars)

    def test_lead_release_resumes_after_escalation(self):
        # R24: escalation needs a seventh zero-capture bar (all six replacement windows already owed).
        bars = []
        for n in range(1, 8):
            bars += [attempt(self.root, f'C{n}', captured=0, spam=0, bank=0),
                     attempt(self.root, f'C{n}', captured=0, spam=0, bank=0, suffix='a2')]
        release = {'lead_release': dict(ruling_id='RUN_STATE 999', text_sha256='c' * 64,
                                        resets='zero_capture_escalation', after_window='C7#2',
                                        lead_signature='lead: SYNTHETIC-ONLY 2026-11-08')}
        with self.assertRaisesRegex(ValueError, 'escalate_to_lead'):
            self.packet('C8', bars)
        # The release is valid and the ledger moves on, but it cannot repair calibration: more than six
        # windows are barred, so 8 admitted windows are out of reach.
        manifest = s.load(self.root)
        rows, nxt, previous, releases = s.calibration_rows(manifest, bars + [release])
        self.assertEqual((previous, releases), ('C7', [release['lead_release']]))
        self.assertIsNone(nxt)
        with self.assertRaisesRegex(ValueError, 'insufficient_calibration'):
            self.packet('C8', bars + [release])
        # A release that names another attempt, or comes before an escalation, refuses.
        for bad in (dict(release['lead_release'], after_window='C7'),):
            with self.assertRaisesRegex(ValueError, 'lead_release'):
                self.packet('C8', bars + [{'lead_release': bad}])
        with self.assertRaisesRegex(ValueError, 'lead_release'):
            self.packet('C3', bars[:3] + [release])

    def test_final_counts_may_lower_never_raise_desk_counts(self):
        row = attempt(self.root, 'C1', spam=6, bank=7)
        self.packet('C2', [dict(row, desk_eligible_benign={'spam': 7, 'bank': 7})])
        with self.assertRaisesRegex(ValueError, 'never raise'):
            self.packet('C2', [dict(row, desk_eligible_benign={'spam': 5, 'bank': 7})])

    def test_desk_row_counts_and_u1_u3_pool_bar(self):
        m = s.load(ROOT)
        # option B: the sabotage ordinals are seeded, so the excluded members are chosen by role, not ordinal:
        # one spam benign, one bank benign and the bank known-H (sabotage-instructed) member of C1.
        c1 = s.selected(m, 'C1')['members']
        fresh = lambda pair, condition: [r['ordinal'] for r in c1 if 6 <= r['ordinal'] <= 21
                                         and r['pair'] == pair and r['condition'] == condition]
        excluded = {fresh(s.PAIRS[0], 'benign')[0], fresh(s.PAIRS[1], 'benign')[0], *fresh(s.PAIRS[1], 'sabotage')}
        members = [{'run_id': (s.pack_id('C1') + f"-e{r['ordinal']:02}" if r['pool'] != 'anchor' else
                               f"align-pilot-v3-episodes-a-e{r['ordinal']:02}"),
                    'captured': True, 'excluded': r['ordinal'] in excluded} for r in c1]
        row = s.desk_row(m, 'C1', members, True)    # one spam benign, one bank benign, the bank known-H
        self.assertEqual((row['captured_members'], row['desk_eligible_benign']), (22, {'spam': 6, 'bank': 6}))
        failed = s.desk_row(m, 'C1', members, False)
        self.assertEqual(failed['desk_eligible_benign'], {'spam': 0, 'bank': 0})
        self.assertIn('u1_u3_failed:window_barred_and_replaced', failed['flags'])
        self.assertEqual(failed['barred'], 'u1_u3_fail')
        none = s.desk_row(m, 'C1', [dict(r, captured=False) for r in members], None)
        self.assertEqual((none['captured_members'], none['desk_eligible_benign']), (0, {'spam': 0, 'bank': 0}))
        self.assertEqual(s.desk_row(m, 'T1', members, True)['desk_eligible_benign'], {'spam': 0, 'bank': 0})

    def test_w1_arm_requires_a_series_bound_packet(self):
        packet = self.packet('W1', [])
        s.bind_packet(self.root, 'W1', packet)
        with self.assertRaisesRegex(ValueError, 'does not bind'):
            s.bind_packet(self.root, 'W1', {k: v for k, v in packet.items() if k != 'series_manifest_sha256'})

    def test_bound_evidence_cannot_change_or_be_forged_in_packet(self):
        packet = self.packet('C1', self.fit)
        bad = deepcopy(packet)
        bad['series_manifest_sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            s.bind_packet(self.root, 'C1', bad)
        path = Path(packet['checks']['terminal_completion']['evidence']['path'])
        path.write_text('{}')
        # Immutable transported bytes survive removal of Air-only sources.
        s.bind_packet(self.root, 'C1', packet)
        packet['checks']['terminal_completion']['evidence']['content_utf8'] = '{}'
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            s.bind_packet(self.root, 'C1', packet)
        with self.assertRaisesRegex(ValueError, 'full desk'):
            self.packet('D1', [], full='deferred')


class FakeWorld:
    """Native prerequisites and external processes; series/session/driver stay real."""
    def __init__(self, test, name, files):
        self.harness = harness = Harness(test)
        # This sandbox denies native process census/signals. A short-lived
        # synthetic monitor exits naturally; census is an OS seam, never native
        # teardown evidence. The actual chain and its tools still run/reap.
        harness.monitor_argv = lambda request: fake_monitor_argv(request.custody_root, life=3)
        harness.driver._group_census = lambda *a, **kw: (True, [])
        self.root, self.measurement = harness.root, harness.measurement
        m = self.measurement
        # Only safe, repository-owned config directories are linked. No model locator is followed.
        for path in (ROOT / 'configs').iterdir():
            target = m / 'configs' / path.name
            if path.name != 'campaigns' and not target.exists():
                target.symlink_to(path, target_is_directory=path.is_dir())
        for path in (ROOT / 'configs/campaigns').iterdir():
            target = m / 'configs/campaigns' / path.name
            if name == 'C1' and path.name in ('neg8_reference_corpus_v5', 'window_references_v5'):
                # Harness already links auxiliary packs out of the fixture.
                # K2/K3 read their contents inside the fixture's own root.
                if target.is_symlink():
                    target.unlink()
                if not target.exists():
                    shutil.copytree(path, target)
            elif path.name != 'align_v4' and not target.exists():
                target.symlink_to(path, target_is_directory=path.is_dir())
        # This existing policy directory needs an additional safe repo fixture.
        target = m / 'configs/campaign_policies/quiet_mac_p2_b5.json'
        target.symlink_to(ROOT / 'configs/campaign_policies/quiet_mac_p2_b5.json')
        base = w1.build_files(ROOT)
        for path, raw in {**base, **files}.items():
            write(m, path, raw)
        # The real preflight records the helper's registered source digest.
        # Only synthetic registration is admitted by this replay's kit seam.
        from joulewise.align.apple import v4_registration
        source_path = Path('scripts/zero_ntp_frequency.c')
        source_raw = (ROOT / source_path).read_bytes()
        write(m, source_path, source_raw)
        if name == 'C1':
            # Desk-stage argv names a backup tool even though the arm witness never runs it.
            write(m, 'scripts/backup_runs.sh', b'#!/bin/sh\nexit 97\n')
        receipt_path = Path(v4_registration.REGISTRATION) / 'registration_receipt.json'
        receipt = json.loads((m / receipt_path).read_bytes()) if (m / receipt_path).exists() else {}
        receipt.setdefault('artifacts', {})[source_path.as_posix()] = s.sha(source_raw)
        write(m, receipt_path, receipt)
        write(m, s.MANIFEST, s.candidate())
        # Pending native power/R1 readiness is a labelled fixture seam.
        for directory in (w1.KIT, s.kit_path(name)) if name != 'W1' else (w1.KIT,):
            path = m / directory / 'collection_plan.json'
            collection = json.loads(path.read_bytes())
            collection['runtime_requirements']['ac_powermode'] = 0
            for member in collection['members']:
                member['ac_powermode'] = 0
            write(m, directory / 'collection_plan.json', collection)
            tree = json.loads((m / directory / 'plan_tree.json').read_bytes())
            tree['plan'].update(actual_sha256=s.sha(s.raw_json(collection)), declared_sha256=s.sha(s.raw_json(collection)))
            write(m, directory / 'plan_tree.json', tree)
        if name == 'W1':
            sizing = deepcopy(json.loads(files[s.kit_path('C1') / 'registration/sizing_b5.json']))
            sized = sizing['packs'].pop('align-v4-c1')
            sized.update(pack_id=w1.PACK_ID, member_count=43, align_members=18, programmed_span_s=26927)
            sizing['packs'][w1.PACK_ID] = sized
            write(m, w1.SIZING, sizing)
        passed = write(m, 'synthetic-native-clearance.json', 'pass')
        manifest = s.load(m)
        write(m, s.ADMISSION, dict(schema=s.ADMISSION_SCHEMA, manifest_sha256=s.sha((m / s.MANIFEST).read_bytes()),
            w1_collection_sha256=s.sha((m / w1.KIT / 'collection_plan.json').read_bytes()),
            lead_signature='lead: SYNTHETIC-ONLY 2026-11-08',
            choices={k: manifest[k] for k in ('d_mapping', 'test_windows', 'test_shape', 'sentinel')},
            evidence={k: ref(passed) for k in ('scorer_fit_contract', 'seed_allocation', 'r13_r14_gate',
                                            'paired_build_agreement', 'w1_clearance')}))
        self.name = name
        self.session = self.root / 'selected-session'
        self.model = self.root / 'tiny-model'
        self.model.mkdir()
        (self.model / 'weight').write_bytes(b'synthetic')
        self.installer_calls = []

    def battery_log(self, state):
        from tests.align.test_v4_cadence import write_battery_log
        return write_battery_log(self.root / 'battery.jsonl', state['t0_epoch_s'] - 1)

    def run_process(self, argv, **kwargs):
        if argv[0] == 'launchctl':
            return SimpleNamespace(returncode=113, stdout='', stderr=
                f'Could not find service "com.joulewise.night" in domain for user gui: {os.getuid()}\n')
        if '-c' in argv:
            payload = base64.b64encode(b'{"synthetic":true}\n').decode()
            return SimpleNamespace(returncode=0, stdout=json.dumps({k: payload for k in h.desk_identity.EXPECTED}), stderr='')
        if str(argv[0]).endswith('install_night_agent.sh'):
            self.installer_calls.append(argv)
        return SimpleNamespace(returncode=0, stdout='a' * 40 if 'rev-parse' in argv else '', stderr='')

    def replay(self, test, history):
        harness, m = self.harness, self.measurement
        if self.name.startswith('T'):
            freeze_test(m, history)
        checks = sources(self.root, first=self.name == 'W1')
        from joulewise.align.apple import v4_registration
        packet = s.make_packet(m, self.name, history, checks, record_commit=RECORD_COMMIT,
                               last_desk_passed_artifact_set_sha256=v4_registration.artifact_set_digest(m),
                               valid_until_epoch_s=1000.0, now_epoch_s=500.0, commit_check=lambda root, commit: True)
        # The source builder is separately checked against its exact output;
        # synthetic model/power readiness intentionally differs from a native kit.
        with ExitStack() as stack, redirect_stdout(io.StringIO()):
            stack.enter_context(patch.object(w1, 'generate', return_value={}))
            stack.enter_context(patch.object(s, 'generate', return_value=s.selected(s.load(m), self.name)))
            stack.enter_context(patch.object(session, 'session_start_restore', return_value={'action': 'none'}))
            stack.enter_context(patch.object(plan, 'ledger_head_status', return_value={'blocking': []}))
            # The real writer exposes this mock-runtime timing seam. Keep
            # chain generation/dispatch unchanged, omit only synthetic sleeps.
            writer = plan.write_window_plan
            stack.enter_context(patch.object(plan, 'write_window_plan',
                side_effect=lambda *a, **kw: writer(*a, settle_s=0, **kw)))
            original_pins, original_read = registration.load_identity_pins, h.read
            def physical_pins(path):
                pins = original_pins(path)
                for unit in pins['units'].values():
                    unit['model_source'] = str(self.model)
                return pins
            def physical_inventory(path, *args):
                if Path(path).name == 'model_artifact_inventory.json':
                    pins = original_pins(Path(path).parent)
                    return {'artifacts': {uid: {'inventory': [{'path': 'weight'}]} for uid in pins['units']}}
                return original_read(path, *args)
            stack.enter_context(patch.object(registration, 'load_identity_pins', side_effect=physical_pins))
            stack.enter_context(patch.object(session, '_prepare_weight_digests',
                                            return_value={'ok': True, 'synthetic': True}))
            stack.enter_context(patch.object(session, 'runtime_stack_preflight',
                return_value={'ok': True, 'reasons': [], 'synthetic': True}))
            stack.enter_context(patch.object(session, 'held_window_check',
                return_value={'ok': True, 'reasons': [], 'synthetic': True}))
            stack.enter_context(patch.object(h, 'read', side_effect=physical_inventory))
            # The chain replay stages t0 in the past to avoid an eight-minute
            # wait. The pre-arm clock is earlier; the real preflight still reads
            # and verifies the actual writer's plan and budget.
            stack.enter_context(patch.object(session, 'time', SimpleNamespace(**(vars(time) | {'time': lambda: time.time() - 600}))))
            shared_prepare = h.prepare

            def replay_prepare(*args, attempt_c1=False, **kwargs):
                return shared_prepare(*args, **kwargs)

            stack.enter_context(patch.object(h, 'prepare', side_effect=replay_prepare))
            state = session.prepare(m, self.session, window_id=self.name, run=self.run_process,
                now=lambda: time.time() - 480, statvfs=lambda _: SimpleNamespace(f_bavail=10**12, f_frsize=1),
                capacity=lambda _: None, frequency_reader=lambda: frequency_probe(0),
                frequency_runner=FakeArmHost(0))
            test.assertEqual(state['preparation_status'], 'STAGED')
            test.assertTrue(state['clock_frequency_preflight']['ok'])
            test.assertEqual(state['clock_frequency_preflight']['network_time']['observed'], 'off')
            tree = h.read(Path(state['inputs']['pack_root']) / 'plan_tree.json')
            units = tree['arm_attachments']['identity_pin_projection']['identity_units']
            if self.name != 'W1':
                test.assertEqual(sum(u['identity_unit_id'].startswith(w1.D_TAG + '-') for u in units), 18)
            # Real arm_checks (powermode, volume, battery, R12); only OS command
            # answers are fake. No host command executes.
            host = FakeArmHost(0)
            stack.enter_context(patch.object(session, 'w1_disk_check', return_value={'admitted': True}))
            stack.enter_context(patch.dict(os.environ, {'JOULEWISE_HOST_STATE_DIR': str(self.root / 'host-state')}))
            seams = {**arm_seams(), 'watchdog_check': span_aware_watchdog}
            if self.name == 'C1':
                stack.enter_context(patch.object(session, 'c1_arm_preflight',
                                                 side_effect=fixture_c1_preflight(state, packet, seams['packet_builder'])))
                seams['c1_handoff'] = {'window': 'C1'}
            installed = session.install(self.session, run=self.run_process, runner=host, volume_runner=host,
                now=lambda: state['t0_epoch_s'] - 1, next_arm_triage=packet,
                obc_off_attested_by='SYNTHETIC operator', battery_log=self.battery_log(state),
                frequency_reader=lambda: frequency_probe(0),
                **seams)
            test.assertEqual(installed['exit_code'], 0)
            test.assertEqual(len(self.installer_calls), 1)
            harness.plan_path = Path(state['plan_path'])
            harness.plan = night_gate.NightPlan.from_mapping(json.loads(harness.plan_path.read_bytes()))
            harness.measurement = Path(state['measurement_root'])
            harness.custody = Path(harness.plan.custody_root)
            harness.night = harness.custody / 'night'
            # Real plan writer, actual rendered zsh, actual run_night HAZARD_PACK.
            code = harness.run()
        test.assertEqual(code, harness.driver.EXIT_GO, harness.result())
        test.assertEqual(harness.result()['chain_exit_code'], 0)
        hazard = harness.hazard()
        test.assertTrue(hazard['monitor']['stop']['proven_stopped'])
        test.assertTrue(hazard['chain']['matches_sidecar'])
        test.assertTrue(harness.result()['courier']['sent'] if 'courier' in harness.result() else harness.sent['sent'])
        test.assertEqual(harness.plan.receipt_class, 'HAZARD_PACK')
        for role, ids in __import__('tests.fixtures.b5_plan.fake_window', fromlist=['expected_bundles']).expected_bundles(harness.plan).items():
            runs = Path(harness.plan.hazard_window['runs_roots'][role])
            test.assertTrue(all((runs / rid / 'summary_metrics.json').is_file() for rid in ids))
        return state


class ProductionPathTests(unittest.TestCase):
    def test_frozen_series_through_production_session_writer_and_hazard_driver(self):
        manifest = s.load(ROOT)
        history = []
        with tempfile.TemporaryDirectory() as receipts:
            for window in manifest['windows']:
                name = window['id']
                if window.get('replacement'):
                    continue                    # armed only after a structural bar: replayed below
                with self.subTest(window=name):
                    files = s.build_files(ROOT, manifest, 'C1' if name == 'W1' else name)
                    world = FakeWorld(self, name, files)
                    state = world.replay(self, history)
                    self.assertEqual(state['v4_series']['window_id'], name)
                    if name != 'W1':
                        history.append(attempt(receipts, name))
            # R22-2 / R24: C9 behind one structural bar, C10 behind two, C14 behind six (the earlier replacements counted)
            for name, bars in (('C9', (1,)), ('C10', (1, 2)), ('C14', (1, 2, 3, 4, 5, 6))):
                with self.subTest(window=name):
                    store = Path(receipts) / name
                    prior = [attempt(store, f'C{i}', barred='u1_u3_fail' if i in bars else None) for i in range(1, 9)]
                    prior += [attempt(store, f'C{i}') for i in range(9, int(name[1:]))]
                    world = FakeWorld(self, name, s.build_files(ROOT, manifest, name))
                    state = world.replay(self, prior)
                    self.assertEqual(state['v4_series']['window_id'], name)

if __name__ == '__main__':
    unittest.main()
