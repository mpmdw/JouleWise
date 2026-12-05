"""Neon N1-1 and N1-2 (RL-247 section 1.3, the session fix): W1 install and arm on the real launch view."""
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise.align.apple import v4_registration as reg
from scripts import align_v4_kit as kit, align_v4_session as session
from scripts import bytes_h_session as staging
from tests.align import test_v4_next_arm_packet as packet_fixture
from tests.align.v4_registration_fixtures import battery_policy, export

RUNTIME = Path('configs/align/v4/r1_runtime.json')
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
    """Neon N1-1 and N1-2 (RL-247 section 1.3, the session fix) on the launch view built by the real
    ``bytes_h_session.measurement_view``. Only host and hardware seams are stubbed."""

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
        # The view's reader refuses every linked registration path (the fault at 61a28284e).
        with self.assertRaisesRegex(ValueError, 'W1 is not registered'):
            reg.require_registration(view)
        write(self.staged / 'session.json', {'measurement_root': str(view),
                                            'source_measurement_root': str(self.source),
                                            'preparation_status': 'STAGED'})
        # Stop at the first host-state call. No host command or installer can run.
        with redirect_stderr(io.StringIO()), \
             patch('joulewise.align.apple.powermode.host_marker_path', side_effect=RuntimeError('host boundary')):
            with self.assertRaisesRegex(RuntimeError, 'host boundary'):
                session.install(self.staged)
            # RL-247 section 1.3 part 4: one changed bound byte in the source checkout is still refused.
            bound = self.source / reg.REGISTRATION / 'battery_window_policy.json'
            self.assertIn(str(bound.relative_to(self.source)), reg.ARTIFACTS)
            bound.write_bytes(bound.read_bytes() + b'\n')
            with self.assertRaisesRegex(ValueError, 'registration_receipt digest drift'):
                session.install(self.staged)

    def test_prepare_and_install_record_whether_the_script_lies_in_the_source_checkout(self):
        # RL-247 section 1.1: N1-15 is left, and each prepare and install records one realpath comparison.
        here = session.kit_root_notice(session.ROOT)
        self.assertEqual(here, {'session_script': str(Path(session.__file__).resolve()),
                                'source_measurement_root': str(session.ROOT), 'in_source_checkout': True})
        other = session.kit_root_notice(self.source)
        self.assertFalse(other['in_source_checkout'])
        # Install records it before its first host-state call (prepare records it beside its preflight).
        measurement = self.root / 'plain'
        write(measurement / kit.KIT / 'collection_plan.json', {})
        state = {'measurement_root': str(measurement), 'source_measurement_root': str(session.ROOT)}
        with redirect_stderr(io.StringIO()), patch.object(kit, 'generate'), \
             patch.object(session.pilot.h, 'read', return_value=state), \
             patch('joulewise.align.apple.powermode.host_marker_path', side_effect=RuntimeError('host boundary')):
            with self.assertRaisesRegex(RuntimeError, 'host boundary'):
                session.install(self.staged)
        self.assertEqual(state['install_kit_root'], here)

    def test_non_c1_arm_rebuilds_on_the_source_and_detects_artifact_drift(self):
        kit.generate(self.source, source_root=self.source)
        self.fixture.finish()
        packet = self.fixture.build()
        head = self.fixture.git('rev-parse', 'HEAD').strip()
        view = self.view()
        all_missing = reg.artifact_set_digest_from(lambda path: None)
        self.assertEqual(reg.artifact_set_digest(view), all_missing)
        expected = reg.artifact_set_digest(self.source)
        self.assertEqual(expected, reg.artifact_set_digest_at(self.source, head))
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
                                          ('artifact_root', 'series_bind', 'pre_dwell')})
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
                triage = record['next_arm_triage']
                self.assertEqual(triage['derived']['artifact_set_sha256'], digest)
                self.assertEqual(triage['supplied_packet_matches_rebuild'], attempt == 1)
                if attempt == 1:
                    # Git evidence and the held-window check read through the view's linked .git, as at
                    # 61a28284e; nothing else refuses there (RL-247 section 1.3: no third site).
                    self.assertEqual(Path(rebuild.call_args.args[0]), view)
                    self.assertTrue(triage['admitted'])
                    self.assertTrue(triage['derived']['record_commit_exists'] and triage['derived']['record_bound'])
                    self.assertEqual([r.split(':')[0] for r in record['reasons']], ['series_binding'])


if __name__ == '__main__':
    unittest.main()
