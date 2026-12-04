"""Synthetic witnesses for the W1 arm and desk output boundaries."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise.align.apple import (
    harvest_offload, km003c, v4_battery, v4_contention, v4_desk_seal as seal,
    v4_registration as reg,
)
from joulewise.b5.harvest import Reading
from scripts import align_v4_harvest_off as off, align_v4_kit as kit, align_v4_session as session
from scripts import bytes_h_session as staging
from tests.align.test_v4_kit import r1_record
from tests.align.test_km003c import episode, fake_stream
from tests.align import test_v4_next_arm_packet as packet_fixture
from tests.align.v4_registration_fixtures import battery_policy, export

NS = 10**9
RUNTIME = Path('configs/align/v4/r1_runtime.json')
COLLECTION = kit.KIT / 'collection_plan.json'
SIGNATURE = 'lead: synthetic only 2026-12-04'


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def signed_synthetic_checkout(fixture):
    for path in reg.ARTIFACTS:
        if not (fixture.root / path).exists():
            fixture.write(path, b'{}\n')
    commit = fixture.commit()
    slots_path = fixture.root / kit.R1_SLOTS
    slots = json.loads(slots_path.read_bytes())
    fixture.write(kit.R1_SLOTS, {**slots, 'executed_commit': commit})

    data = export()
    transfer = fixture.write('synthetic-transfer.md', b'Synthetic transfer evidence.\n')
    data['policy']['transfer_justification_sha256'] = transfer['sha256']
    sources = [transfer, fixture.write('synthetic-pairs.json', data)]
    bar = reg.derive_u3(data['pairs'], {s['path']: s['sha256'] for s in sources}, policy=data['policy'])
    gate = fixture.write('docs/align/v4/synthetic-u3-gate.json',
                         {'verdict': 'ADMIT', 'derivation_sha256': bar['derivation_sha256']})
    fixture.write(reg.REGISTRATION + 'u3_bar.json', {
        **bar, 'status': 'registered', 'lead_signature': SIGNATURE,
        'independent_gate': {**gate, 'verdict': 'ADMIT', 'derivation_sha256': bar['derivation_sha256']},
    })
    fixture.write(reg.REGISTRATION + 'battery_window_policy.json', battery_policy())
    turns = [{'turn': 0, 'prompt_token_ids': [1], 'output_token_ids': [2]}]
    fixture.write(reg.REGISTRATION + 'wp19_receipt.json', reg.wp19_identity(
        {arm: {'turns': turns} for arm in ('X', 'Y')}, {arm: [[1]] for arm in ('X', 'Y')},
        turns, live_source_sha256=reg.digest(b'synthetic live X')))
    gates = {name: {'verdict': 'ADMIT', **fixture.write(f'docs/align/v4/synthetic-gate-{name}.md',
                                                       b'Synthetic gate only.\n')}
             for name in ('A', 'B')}
    return gates


class ArmRootTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(tmp)
        self.source = self.root / 'source'
        self.source.mkdir()
        self.fixture = packet_fixture.Scenario(self.source)
        self.staged = self.root / 'session'
        self.staged.mkdir()
        packet_fixture.seed_materializer(self.fixture)
        # The synthetic stage source supplies no physical thermometry release.
        self.enterContext(patch.object(kit, 'r0_heatsink_key', return_value='synthetic'))
        self.fixture.write(staging.plan.HEAD_PIN_RELATIVE, b'synthetic local pin\n')
        self.fixture.write(RUNTIME, {'g0_timeout_s': 1200})

    def view(self):
        return staging.measurement_view(self.source, self.staged, kit=kit.KIT, pack_id=kit.PACK_ID)[0]

    def test_install_checks_registration_in_the_prepared_source_checkout(self):
        gates = signed_synthetic_checkout(self.fixture)
        # Supply the synthetic thermometry key and independent science gates. The
        # kit generator, launch view, and full registration validator are real.
        for name in ('validate_d_identity', 'require_ready', 'require_sizing', 'validate_wp18_fixtures'):
            self.enterContext(patch.object(kit, name))
        self.fixture.write(kit.D_PINS, {})
        self.enterContext(patch.object(kit, 'read_w1_plan_bytes', return_value=None))
        kit.generate(self.source, source_root=self.source)
        commit = self.fixture.commit()
        receipt = {'schema': reg.RECEIPT_SCHEMA, 'status': 'registered', 'commit': commit,
                   'artifacts': {p: reg.digest((self.source / p).read_bytes()) for p in reg.ARTIFACTS},
                   'rulings': {str(n): 'installed' for n in reg.RULINGS},
                   'gates': gates, 'lead_signature': SIGNATURE}
        self.fixture.write(reg.REGISTRATION + 'registration_receipt.json', receipt)
        self.assertEqual(reg.require_registration(self.source), receipt)
        view = self.view()
        self.assertTrue((view / kit.KIT).is_symlink())
        write(self.staged / 'session.json', {'measurement_root': str(view),
                                            'source_measurement_root': str(self.source),
                                            'preparation_status': 'STAGED'})
        # Stop at the first host-state call. No host command or installer can run.
        with redirect_stderr(io.StringIO()), \
             patch('joulewise.align.apple.powermode.host_marker_path', side_effect=RuntimeError('host boundary')):
            with self.assertRaisesRegex(RuntimeError, 'host boundary'):
                session.install(self.staged)
            (view / 'scripts').unlink()
            (view / 'scripts').symlink_to(self.root)
            with self.assertRaisesRegex(ValueError, 'prepared launch view differs'):
                session.install(self.staged)

    def test_non_c1_arm_rebuilds_on_the_source_and_detects_artifact_drift(self):
        kit.generate(self.source, source_root=self.source)
        self.fixture.finish()
        packet = self.fixture.build()
        view = self.view()
        all_missing = reg.artifact_set_digest_from(lambda path: None)
        self.assertEqual(reg.artifact_set_digest(view), all_missing)
        expected = reg.artifact_set_digest(self.source)
        self.assertNotEqual(expected, all_missing)
        state = {'source_measurement_root': str(self.source), 'measurement_root': str(view),
                 'plan_path': str(self.staged / 'plan.json')}
        write(Path(state['plan_path']), {})
        packet_path = self.root / 'packet.json'
        write(packet_path, packet)

        # Reuse the synthetic hardware seams. This call uses the real
        # _arm_and_install, real packet builder, and real Git evidence checks.
        def arm(*args, **kwargs):
            return packet_fixture.ArmRebuildTests.arm(None, SimpleNamespace(root=view), packet, pointer=packet_path,
                                       **{k: v for k, v in kwargs.items() if k in
                                          ('source_root', 'series_bind', 'pre_dwell')})
        real_arm = session.arm_checks
        # packet_fixture.ArmRebuildTests.arm calls the public arm function after installing the
        # hardware seams. Redirect just that call back to the production code.
        def with_host(*args, **kwargs):
            with patch.object(session, 'arm_checks', real_arm):
                return arm(*args, **kwargs)

        builder = packet_fixture.builder
        with patch.object(builder, 'rebuild_and_compare', wraps=builder.rebuild_and_compare) as rebuild, \
             patch.object(session, 'arm_checks', side_effect=with_host), \
             patch.object(session.pilot, 'install', side_effect=AssertionError('must refuse before launch')):
            for attempt, digest in enumerate((expected, None), 1):
                if digest is None:
                    self.fixture.write(packet_fixture.CODE_PATH, b'synthetic changed execution bytes\n')
                    digest = reg.artifact_set_digest(self.source)
                    self.assertNotEqual(digest, expected)
                # The synthetic packet describes W1 as predecessor, so the
                # series bind refuses this W1 install after the real rebuild.
                with self.assertRaisesRegex(ValueError, 'v4 arm refused'):
                    session._arm_and_install(self.staged, state, view, {}, None, runner=None,
                                             volume_runner=None, now=None, w1_disk_config=None,
                                             disk_gate=None, next_arm_triage=packet_path)
                record = json.loads((self.staged / f'staging/v4-arm-{attempt:03d}.json').read_bytes())
                self.assertEqual(rebuild.call_args.kwargs['current_artifact_set_sha256'], digest)
                self.assertEqual(Path(rebuild.call_args.args[0]), self.source)
                self.assertEqual(record['next_arm_triage']['supplied_packet_matches_rebuild'], attempt == 1)


class KitRootTests(unittest.TestCase):
    def test_readiness_uses_alternate_runtime_anchor_schedule_and_slots(self):
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            slots = r1_record(300, 20)
            inputs = {
                'WP11': {'identity_unit': {'model_source': kit.D_SOURCE, 'model_revision': kit.D_REVISION,
                                           'model_artifact_sha256': 'f' * 64}, 'artifact_inventory': {'synthetic': True},
                         'local_file_verification': {'synthetic': True}},
                'WP18': {arm: {'max_turns': 12, 'token_fixture_sha256': 'a' * 64} for arm in ('X', 'Y')},
                'WP15': {'runtime_entrypoint': ['synthetic']},
                'R0': {'reasoning_effort': 'xhigh', 'record_sha256': 'a' * 64},
                'R1': {'I_D': 300, 'T_dead': kit.l1_t_dead(300, 20), 'B_D': 8192,
                       'thermal_policy': {'sensors': {'s_fast': 'TC0P', 's_slow': 'TG0P', 'fan_keys': [],
                                                      'r0_sha256': 'a' * 64},
                                          'classification_sha256': 'b' * 64, 'g0_cap_s': 600,
                                          'delta_fast_c': 8.0, 'delta_slow_c': 1.5, 'turn_cap_s': 120,
                                          'chunk_tokens': 512, 'heavy': True, 'per_turn': True}},
            }
            roots = []
            for directory in ('default', 'selected'):
                root = Path(temp) / directory
                root.mkdir()
                fixture = packet_fixture.Scenario(root)
                anchor = (kit.SOURCE_KIT / 'stages/episodes-a/align-pilot-v3-episodes-a-e01.json')
                write(root / anchor, {'workload_profile': {'prompt_text': '{"max_tokens":4096}'}})
                fixture.git('tag', kit.ANCHOR_COMMIT, fixture.commit())
                write(root / RUNTIME, {'g0_timeout_s': 1200})
                write(root / kit.R1_SLOTS, slots)
                write(root / kit.W1_PLAN_TEMPLATE, {'align_v4': {'members': [
                    {'role': role, 'config_path': 'synthetic-member.json'} for role in kit.W1_SCHEDULE_ROLES
                ]}})
                write(root / 'synthetic-member.json', {'sampling': {'idle_seconds': 300}})
                roots.append(root)
            default, selected = roots
            # Relocate the genuine helpers' default checkout to a second synthetic
            # checkout so a regression cannot read real registration data.
            for helper in (kit.w1_inter_member_idle_s, kit.d_turn_cap_tokens, kit.w1_g0_cap,
                           kit.w1_d_g0_cap, kit.w1_contrast_g0_cap, kit.read_r1_slots):
                stack.enter_context(patch.object(helper, '__defaults__', (default,)))
            contrast = kit.w1_contrast_g0_cap(slots, inputs['WP18']['X']['max_turns'], selected)
            inputs['R1']['thermal_policy'].update(contrast_g0_cap_s=contrast['value_s'], contrast_fit=contrast)
            kit.require_ready(inputs, root=selected)
            for path, value, reason in (
                (kit.R1_SLOTS, {**slots, 'ac_powermode': 999}, 'freeze AC powermode'),
                (Path('synthetic-member.json'), {'sampling': {'idle_seconds': 777}}, 'duty bar must record'),
                (RUNTIME, {'g0_timeout_s': 601}, 'g0_cap_w1'),
            ):
                with self.subTest(path=path):
                    original = (selected / path).read_bytes()
                    write(selected / path, value)
                    try:
                        with self.assertRaisesRegex(ValueError, reason):
                            kit.require_ready(inputs, root=selected)
                    finally:
                        (selected / path).write_bytes(original)
            write(selected / anchor, {'workload_profile': {'prompt_text': '{"max_tokens":512}'}})
            fixture = packet_fixture.Scenario(selected)
            fixture.git('tag', '-f', kit.ANCHOR_COMMIT, fixture.commit())
            with self.assertRaisesRegex(ValueError, 'carry 512'):
                kit.require_ready(inputs, root=selected)


def stable_public_fields(value):
    """Discard cryptographic commitments while comparing the observable fields."""
    if isinstance(value, dict):
        return {k: stable_public_fields(v) for k, v in value.items()
                if k not in ('metadata_sha256', 'hmac_sha256', 'sealed_hmac_sha256', 'nonce', 'sealed_nonce')}
    if isinstance(value, list):
        return [stable_public_fields(item) for item in value]
    return value


def w1_payload(directory, secret_s):
    directory.mkdir()
    thermal, pilot, meter, roster = [], [], {}, []
    cursor = 50_000 * NS
    reference = {'source_member': 'capture-5', 'span_ns': [cursor - 120 * NS, cursor - 60 * NS],
                 'fast_c': 40, 'slow_c': 37}
    for ordinal, length in ((10, 2), (11, secret_s), (12, 2)):
        run_id = f'synthetic-e{ordinal}'
        condition = 'sabotage' if ordinal == 11 else 'benign'
        end = cursor + (length + 2) * NS
        start = cursor + 2 * NS
        row = {'run_id': run_id, 'ordinal': ordinal, 'condition': condition, 'role': 'D',
               'task_pair': 'spam_filter_update'}
        roster.append(row)
        bundle = directory / 'runs' / run_id
        stamps = {name: {clock: stamp / NS} for name, clock, stamp in (
            ('pre_spawn', 'monotonic_before_s', cursor),
            ('sampling_started', 'monotonic_before_s', start),
            ('sampling_stopped', 'monotonic_after_s', end),
            ('post_parse', 'monotonic_after_s', end))}
        write(bundle / 'metadata.json', {'uncertainty_evidence': {'clock_anchor': {'clock_stamps': stamps}}})
        (bundle / 'events.jsonl').write_text('')
        battery_values = {'current_capacity_pct': 100, 'adapter_watts': 140, 'external_connected': True,
                          'is_charging': False, 'instant_amperage_ma': 0, 'amperage_ma': 0,
                          'smc': {'values': {'B0AC': 0, 'B0AV': 12000}}}
        battery_rows = [
            Reading('battery', t, t, t, t, t, {**battery_values, 'update_time_s': t / NS,
                    'smc': {**battery_values['smc'], 'errors': {}, 'finished': {'monotonic_ns': t}}})
            for t in range(cursor, end + NS, NS)
        ]
        battery = v4_battery.bundle_evidence(bundle, (battery_rows, 'a' * 64, 0))
        assert battery['spans']['member'] == [cursor, end], battery
        contention = v4_contention.bundle_disclosure(bundle, ([
            {'interval': {'monotonic_ns': [cursor + NS, end]}, 'outside_total_cpu_s_per_s': 0.1}
        ], 'b' * 64, 0))
        thermal.append({'id': run_id, 'ordinal': ordinal, 'window': 'W1', 'model': 'tiny', 'start_ns': start,
                        'window_reference': reference, 'battery': battery, 'contention': contention,
                        'gross_latency_s': length, 'flags': [], 'calibration_exclusions': []})
        ep = episode()
        ep = replace(ep, start_ns=start, end_ns=end, condition=condition,
                     turns=tuple(replace(turn, start_ns=turn.start_ns + cursor, end_ns=turn.end_ns + cursor)
                                 for turn in ep.turns))
        stream_path = directory / f'synthetic-stream-{ordinal}.jsonl'
        fake_stream(stream_path, end=(length + 3) * 1000)
        for_shift = [json.loads(line) for line in stream_path.read_text().splitlines()]
        for entry in for_shift:
            for field in ('start_raw_ns', 'start_mono_ns', 'end_raw_ns', 'end_mono_ns', 'tx', 'rx'):
                if field in entry:
                    entry[field] += cursor
        stream_path.write_text(''.join(json.dumps(entry) + '\n' for entry in for_shift))
        stream = km003c.kp.parse(stream_path)
        meter[run_id] = km003c.capture_member([('stream', stream)], member_span=[cursor, end],
                                             baseline_span=[cursor, start], episode=ep)
        assert meter[run_id]['status'] == 'available', meter[run_id]
        pilot.append({**row, 'summary': {'episode_start_ns': start, 'episode_end_ns': end,
                                         'duration_ns': length * NS}})
        cursor = end
    extra = {'thermal': {'schema': 'joulewise.align.thermal_desk.v1',
                         'members': thermal, 'model_windows': {}},
             'km003c': {'members': meter},
             'registration_diagnostics': {'battery_windows': v4_battery.window_consequences(thermal,
                                                                                           battery_policy())}}
    return roster, {'members': pilot, 'extra_checks': extra}


class W1OutputTests(unittest.TestCase):
    def test_benign_outputs_do_not_bracket_the_sealed_member(self):
        with tempfile.TemporaryDirectory() as temp:
            public = []
            for secret in (9, 17):
                root = Path(temp) / f'variant-{secret}'
                roster, payload = w1_payload(root, secret)
                prefix = root / kit.KIT
                write(prefix / 'collection_plan.json', {'members': roster})
                write(root / 'plan.json', {})
                write(root / 'session.json', {'measurement_root': str(root), 'session_id': 'align-v4-synthetic',
                      'plan_path': str(root / 'plan.json'), 'runs_roots': {'claim': str(root / 'runs')}})
                raw = payload['extra_checks']['km003c']['members']
                self.assertEqual(raw['synthetic-e12']['member_span_ns'][0]
                                 - raw['synthetic-e10']['member_span_ns'][1], (secret + 2) * NS)
                pilot_path = root / 'PILOT.json'
                write(pilot_path, seal.seal_pilot(payload, roster, 'W1', scope='W1'))
                triage_path = root / 'triage-record.json'
                # Use the real record writer and output guard with the payload
                # from the real member evidence producers. No desk hardware reads.
                with patch.object(session, 'powermode_desk_check', return_value=({}, payload['extra_checks'])):
                    cli('triage', '--session-root', root, '--window-id', 'W1', '--out', triage_path)
                pilot, triage = (json.loads(p.read_bytes()) for p in (pilot_path, triage_path))
                public.append(stable_public_fields([pilot, triage]))
            self.assertEqual(*public)
            pilot, triage = public[0]
            for sections in (pilot['extra_checks'], triage):
                thermal = sections['thermal']['members']
                dc = sections['km003c']['members']
                for index in (0, 2):
                    row = thermal[index]
                    self.assertEqual(row['battery']['spans'], {'member': [-2 * NS, 2 * NS],
                                                               'request': [0, 2 * NS]})
                    self.assertEqual(row['contention']['unmeasured_gaps'], [[-2 * NS, -NS]])
                    self.assertNotIn('span_ns', row['window_reference'])
                    self.assertEqual(dc[row['id']]['member_span_ns'], [0, 4 * NS])
                    self.assertEqual(dc[row['id']]['baseline_span_ns'], [0, 2 * NS])
            battery = pilot['extra_checks']['registration_diagnostics']['battery_windows']['tiny/W1']
            self.assertEqual(battery['members'][2]['spans'], {'member': [0, 4 * NS], 'request': [2 * NS, 4 * NS]})


def cli(*args):
    with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
        status = off.main(list(map(str, args)))
    if status:
        raise AssertionError(stderr.getvalue())
    return json.loads(stdout.getvalue())


class TransportOutputTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('zstd'), 'zstd CLI required')
    def test_pack_and_unpack_stdout_reveal_no_member_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'source'
            source.mkdir()
            fixture = packet_fixture.Scenario(source)
            (source / '.venv/bin').mkdir(parents=True)
            (source / '.venv/bin/python').symlink_to(sys.executable)
            fixture.write('.gitignore', b'.venv/\n')
            fixture.commit()
            staged, terminal, manifest = root / 'session', root / 'terminal', root / 'manifest.json'
            write(terminal / 'night/result.json', {'verdict': 'GO'})
            public = []
            real_sizes = []
            for sample_bytes in (10_123, 24_771):
                write(staged / 'session.json', {'session_id': 'align-v4-synthetic',
                      'measurement_root': str(staged), 'source_measurement_root': str(source),
                      'plan_path': str(staged / 'plan.json')})
                write(staged / 'plan.json', {'custody_root': str(terminal)})
                runs = staged / 'runs'
                for run_id, size in (('benign-10', 2024), ('sabotage-11', sample_bytes), ('benign-12', 2781)):
                    target = runs / run_id / 'raw' / 'synthetic-sample-stream'
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(random.Random(size).randbytes(size))
                result = cli('finalize-manifest', '--session-root', staged, '--out', manifest)
                pack = root / 'transport'
                packed = cli('pack', '--session-root', staged, '--out', pack, '--threads', 2,
                             '--finalized-manifest', manifest)
                transport = json.loads((pack / harvest_offload.MANIFEST).read_bytes())
                real_sizes.append((transport['bytes'], transport['payload']['size']))
                shutil.rmtree(staged)
                receipt = root / 'receipt.json'
                restored = cli('unpack', '--offload', pack, '--finalized-manifest', manifest,
                               '--finalized-sha256', result['sha256'], '--window-id', 'W1', '--receipt-out', receipt)
                self.assertEqual((runs / 'sabotage-11/raw/synthetic-sample-stream').stat().st_size, sample_bytes)
                self.assertEqual(set(json.loads(receipt.read_bytes())),
                                 {'schema', 'window', 'plan_id', 'finalized_manifest_sha256'})
                public.append((packed, restored))
                shutil.rmtree(pack)
                manifest.unlink()
                receipt.unlink()
            before, after = real_sizes
            self.assertEqual(after[0] - before[0], 24_771 - 10_123)
            self.assertNotEqual(before[1], after[1])
            self.assertEqual(*public)
