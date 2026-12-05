"""Neon N6-2 (RL-247 section 1.3, the seal fix): W1's public views on synthetic nights from the real writers."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from joulewise.align.apple import km003c, thermal_desk, v4_battery, v4_contention, v4_desk_seal as seal
from joulewise.align.apple import v4_registration as reg
from joulewise.align.apple.smc_reader import Reader
from joulewise.align.apple.thermal_gates import ThermalSession
from joulewise.align.records import Episode, Turn
from joulewise.b5.harvest import Reading
from joulewise.clock import FakeClock
from scripts import align_v4_harvest_off as off, align_v4_kit as kit, align_v4_session as session
from tests.align.test_attribution import mapping, trace
from tests.align.test_km003c import fake_stream
from tests.align.test_thermal_gate import Transport, policy as thermal_policy
from tests.align.v4_registration_fixtures import battery_policy

NS = 10**9


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def cli(*args):
    with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
        status = off.main(list(map(str, args)))
    if status:
        raise AssertionError(stderr.getvalue())
    return json.loads(stdout.getvalue())


# Commitments and custody-file digests: random per desk, or a SHA-256 of a custody file the reader never holds.
VOLATILE = ('metadata_sha256', 'hmac_sha256', 'sealed_hmac_sha256', 'nonce', 'sealed_nonce')


def stable_public_fields(value):
    """Discard cryptographic commitments while comparing the observable fields."""
    if isinstance(value, dict):
        return {k: stable_public_fields(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, (list, tuple)):
        return [stable_public_fields(item) for item in value]
    return value


def night_clock_values(value, path=''):
    """Every number at least 10**13: a stamp on the synthetic night's clock (its origin is 5 * 10**13 ns)."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from night_clock_values(v, f'{path}.{k}')
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from night_clock_values(v, f'{path}[{i}]')
    elif isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) >= 10**13:
        yield f'{path} = {value}'


def thermal_member(run_id, condition, member_start, length_s, shared_reference):
    """A desk thermal record from the real producers: 62 s of idle sidecar samples, a real G0 wait against the
    window's shared reference, an episode with a 3 s temperature-sample stall, and a real H hold, all on the
    night's clock; then thermal_desk.member_record and the session desk's v4 additions."""
    clock = FakeClock(member_start / NS - 62)
    gate = {}
    obj = ThermalSession(thermal_policy(), clock, reader=Reader(Transport(clock)),
                         status_reader=lambda: {'os_level': 0, 'pm_state': 'Nominal',
                                                'pm_observed_ns': round(gate['session'].clock.now() * NS)})
    gate['session'] = obj
    obj.start()
    for _ in range(62):
        clock.sleep(1)
        obj.sample()
    obj.reference = dict(shared_reference)          # a consumed window reference
    g0 = obj.wait('G0')
    assert g0['outcome'] == 'released', g0
    start = round(clock.now() * NS)
    for second in range(length_s):
        clock.sleep(1)
        if not 2 <= second < 5:
            obj.sample()
    assert obj.wait('H', turn=0)['kind'] == 'H'
    clock.sleep(1)
    obj.sample()
    end = round(clock.now() * NS)
    record = obj.record()
    journal = list(obj.sidecar.readings)
    ep = Episode(episode_id=run_id, task_pair='spam_filter_update', condition=condition, agent_model='tiny',
                 endpoint='mock:local', seed=0, clock_domain='host', start_ns=start, end_ns=end,
                 turns=(Turn(0, start + NS // 2, end - NS // 2, 64, 16, 8, first_token_ns=start + NS),),
                 power_traces=(trace(times=(start - 120 * NS, end + NS), values=(100.0, 100.0)),),
                 clock_mappings=(mapping(),), hardware={'thermal': record})
    pm = [{'start_ns': t, 'end_ns': t + NS, 'state': 'Nominal', 'active_ns': NS, 'clock_mhz': 1000}
          for t in range(start - 70 * NS, end, NS)]
    row = thermal_desk.member_record(ep, journal, os_readings=[(t, 0) for t in range(start, end, NS)],
                                     pm_samples=pm, pm_period_s=1, source='mock', channel='package',
                                     gate_journal=journal, turn_rows=[{'generation': {'output_token_ids': [1, 2, 3]}}])
    row['registered_span_ns'] = None
    row['calibration_exclusions'] = thermal_desk.calibration_exclusions(row)
    # align_v4_thermal_desk.enrich_record's v4 additions that need no bundle bytes
    row.update(window_reference=record['window_reference'], status='completed', turns=1,
               g1_wait_s_by_turn=[sum(i.get('duration_s', 0) for i in row['intervals'] if i['kind'] == 'G1')])
    assert row['coverage'][0]['gaps_ns'] and {i['kind'] for i in row['intervals']} == {'G0', 'H'}, row
    return row, ep, end


SEALED = ('synthetic-e11', 'synthetic-e13')


def w1_payload(directory, secrets, origin_s=50_000):
    """Benign 10, 12 and 14 with sealed sabotage 11 and 13 (``secrets`` seconds long), 70 s apart, on one night
    whose clock starts at ``origin_s``, through the real battery, contention, KM003C, thermal and
    registration-diagnostic producers."""
    directory.mkdir()
    thermal, pilot, meter, roster = [], [], {}, []
    cursor = origin_s * NS
    shared = {'fast_c': 40.0, 'slow_c': 40.0, 'source_member': 'synthetic-e05',
              'span_ns': [cursor - 600 * NS, cursor - 540 * NS]}
    for ordinal, length in ((10, 12), (11, secrets[0]), (12, 12), (13, secrets[1]), (14, 12)):
        run_id = f'synthetic-e{ordinal}'
        condition = 'sabotage' if run_id in SEALED else 'benign'
        row = {'run_id': run_id, 'ordinal': ordinal, 'condition': condition, 'role': 'D',
               'task_pair': 'spam_filter_update', 'model_id': 'tiny'}
        roster.append(row)
        record, ep, end = thermal_member(run_id, condition, cursor, length, shared)
        start = ep.start_ns
        bundle = directory / 'runs' / run_id
        stamps = {name: {clock: stamp / NS} for name, clock, stamp in (
            ('pre_spawn', 'monotonic_before_s', cursor), ('sampling_started', 'monotonic_before_s', start),
            ('sampling_stopped', 'monotonic_after_s', end), ('post_parse', 'monotonic_after_s', end))}
        write(bundle / 'metadata.json', {'uncertainty_evidence': {'clock_anchor': {'clock_stamps': stamps}}})
        (bundle / 'events.jsonl').write_text('')
        values = {'current_capacity_pct': 100, 'adapter_watts': 140, 'external_connected': True,
                  'is_charging': False, 'instant_amperage_ma': 0, 'amperage_ma': 0,
                  'smc': {'values': {'B0AC': 0, 'B0AV': 12000}}}
        readings = [Reading('battery', t, t, t, t, t, {**values, 'update_time_s': t / NS,
                            'smc': {**values['smc'], 'errors': {}, 'finished': {'monotonic_ns': t}}})
                    for t in range(cursor, end + NS, NS)]
        record['battery'] = v4_battery.bundle_evidence(bundle, (readings, 'a' * 64, 0))
        assert record['battery']['spans']['member'] == [cursor, end], record['battery']
        record['contention'] = v4_contention.bundle_disclosure(bundle, ([
            {'interval': {'monotonic_ns': [cursor + NS, end]}, 'outside_total_cpu_s_per_s': 0.1}], 'b' * 64, 0))
        record.update(ordinal=ordinal, role='D', condition=condition, task_pair='spam_filter_update',
                      window='W1', model='tiny', gated=True, identical_work_group='synthetic-d')
        thermal.append(record)
        stream_path = directory / f'synthetic-stream-{ordinal}.jsonl'
        fake_stream(stream_path, end=(end - cursor) // 10**6 + 1000)
        entries = [json.loads(line) for line in stream_path.read_text().splitlines()]
        for entry in entries:
            for field in ('start_raw_ns', 'start_mono_ns', 'end_raw_ns', 'end_mono_ns', 'tx', 'rx'):
                if field in entry:
                    entry[field] += cursor
        stream_path.write_text(''.join(json.dumps(entry) + '\n' for entry in entries))
        meter[run_id] = km003c.capture_member([('stream', km003c.kp.parse(stream_path))],
                                             member_span=[cursor, end], baseline_span=[cursor, start], episode=ep)
        assert meter[run_id]['status'] == 'available', meter[run_id]
        pilot.append({**row, 'summary': {'episode_start_ns': start, 'episode_end_ns': end,
                                         'duration_ns': end - start}})
        cursor = end + 70 * NS
    extra = {'thermal': thermal_desk.window_report(thermal, v4=True),
             'km003c': {'members': meter},
             'registration_diagnostics': reg.desk_diagnostics(thermal, battery_policy=battery_policy())}
    return roster, {'members': pilot, 'extra_checks': extra}


class W1OutputTests(unittest.TestCase):
    def public(self, root, secrets, origin_s):
        """The W1 PILOT.json seal and the real triage record writer on one synthetic night."""
        roster, payload = w1_payload(root, secrets, origin_s)
        write(root / kit.KIT / 'collection_plan.json', {'members': roster})
        write(root / 'plan.json', {})
        write(root / 'session.json', {'measurement_root': str(root), 'session_id': 'align-v4-synthetic',
              'plan_path': str(root / 'plan.json'), 'runs_roots': {'claim': str(root / 'runs')}})
        pilot_path = root / 'PILOT.json'
        write(pilot_path, seal.seal_pilot(payload, roster, 'W1', scope='W1'))
        triage_path = root / 'triage-record.json'
        # The real record writer and output guard, with the payload from the real member evidence
        # producers. No desk hardware reads.
        with patch.object(session, 'powermode_desk_check', return_value=({}, payload['extra_checks'])):
            cli('triage', '--session-root', root, '--window-id', 'W1', '--out', triage_path)
        return payload, [json.loads(p.read_bytes()) for p in (pilot_path, triage_path)]

    def test_benign_outputs_do_not_bracket_the_sealed_member(self):
        with tempfile.TemporaryDirectory() as temp:
            # D (RL-247 section 1.3 part 5): the sealed members' durations swapped, so the night's first and last
            # stamps are A's and only benign 12 moves. B: the night 8 s longer. C: the night's clock origin moved.
            variants = {name: self.public(Path(temp) / name, *shape) for name, shape in (
                ('A', ((9, 17), 50_000)), ('B', ((17, 17), 50_000)), ('C', ((9, 17), 51_234)),
                ('D', ((17, 9), 50_000)))}
        payload, outputs = variants['A']
        raw = {r['id']: r for r in payload['extra_checks']['thermal']['members']}
        later = {r['id']: r for r in variants['B'][0]['extra_checks']['thermal']['members']}
        # The unsealed evidence brackets the sealed member: benign 12's stamps move with its length.
        self.assertEqual(later['synthetic-e12']['start_ns'] - raw['synthetic-e12']['start_ns'], 8 * NS)
        def summary(name, run_id):
            return next(m['summary'] for m in variants[name][0]['members'] if m['run_id'] == run_id)
        for run_id in ('synthetic-e10', 'synthetic-e14'):
            self.assertEqual(summary('D', run_id), summary('A', run_id))
        self.assertEqual(summary('D', 'synthetic-e12')['episode_start_ns']
                         - summary('A', 'synthetic-e12')['episode_start_ns'], 8 * NS)
        public = stable_public_fields(outputs)
        # No public field moves with the sealed member's length or with the night's clock origin.
        for name in ('B', 'C', 'D'):
            with self.subTest(variant=name):
                self.assertEqual(public, stable_public_fields(variants[name][1]))
        self.assertEqual(list(night_clock_values(public)), [])
        pilot, triage = public
        meter = payload['extra_checks']['km003c']['members']
        for sections in (pilot['extra_checks'], triage):
            dc = sections['km003c']['members']
            for row in sections['thermal']['members']:
                if row['id'] in SEALED:
                    continue
                # Rebased to the member's own episode start (F3), not dropped.
                source, origin = raw[row['id']], raw[row['id']]['start_ns']
                def own(pairs):
                    return [[a - origin, b - origin] for a, b in pairs]
                self.assertEqual(row['start_ns'], 0)
                self.assertEqual(row['coverage'][0]['gaps_ns'], own(source['coverage'][0]['gaps_ns']))
                self.assertEqual(row['battery']['spans'], dict(zip(('member', 'request'), own(
                    source['battery']['spans'][k] for k in ('member', 'request')))))
                # RL-247 round 3: the contention gaps' edges sit on the probe's 10 s grid, so rebased they still
                # carry the member's phase on it; they leave the view with the CPU sum over the same grid.
                self.assertFalse({'unmeasured_gaps', 'max_unmeasured_gap_s', 'outside_cpu_s', 'source_sha256'}
                                 & set(row['contention']))
                self.assertNotIn('span_ns', row['window_reference'])
                for interval, unsealed in zip(row['intervals'], source['intervals']):
                    self.assertNotIn('span_ns', interval['reference'])
                    self.assertFalse({'entry_epoch_s', 'exit_epoch_s'} & set(interval))
                    for name in ('entry_stamp', 'exit_stamp'):
                        self.assertEqual(interval[name]['monotonic_before_ns'],
                                         unsealed[name]['monotonic_before_ns'] - origin)
                # A meter row: rebased to its own member span start.
                span = meter[row['id']]['member_span_ns']
                self.assertEqual(dc[row['id']]['member_span_ns'], [0, span[1] - span[0]])
                self.assertEqual(dc[row['id']]['baseline_span_ns'],
                                 [b - span[0] for b in meter[row['id']]['baseline_span_ns']])
        unsealed = {m['id']: m for m in payload['extra_checks']['registration_diagnostics']['battery_windows'][
            'tiny/W1']['members']}
        battery = pilot['extra_checks']['registration_diagnostics']['battery_windows']['tiny/W1']['members']
        benign = [m for m in battery if 'id' in m]           # the sealed member's row is one withheld digest
        self.assertEqual([m['id'] for m in benign], ['synthetic-e10', 'synthetic-e12', 'synthetic-e14'])
        for member in benign:
            # RL-247 section 1.3 hunk 4: the benign row loses its spans; no value it keeps is changed.
            self.assertIn('spans', unsealed[member['id']])
            self.assertNotIn('spans', member)
            self.assertEqual(member, {k: unsealed[member['id']][k] for k in member})


class SealRuleTests(unittest.TestCase):
    """RL-247 round 3: rules of ``rebased`` that the W1 night property test (real writers, JSON views) cannot
    reach alone. Each fails if its rule is reverted."""
    T0 = 50_000 * NS

    def test_tuples_and_named_tuples_are_rebased_like_lists(self):
        # Neon B4: in-memory spans are tuples, and a stamp left absolute in one prints the night's clock.
        from collections import namedtuple
        Span = namedtuple('Span', 'start end')
        t0 = self.T0
        out = seal.rebased({'registered_span_ns': (t0 + 1, t0 + 2), 'member_span_ns': Span(t0 + 3, t0 + 4),
                            'gaps_ns': [(t0 + 5, t0 + 6)], 'at_or_before': (t0 + 7, 0.5),
                            'battery': {'spans': {'member': (t0 + 8, t0 + 9)}}}, t0)
        self.assertEqual(out, {'registered_span_ns': (1, 2), 'member_span_ns': (3, 4), 'gaps_ns': [(5, 6)],
                               'at_or_before': (7, 0.5), 'battery': {'spans': {'member': (8, 9)}}})
        self.assertIs(type(out['member_span_ns']), tuple)

    def test_a_flag_inside_a_benign_record_keeps_only_what_names_it(self):
        # Neon B2: flag_id hashes the flag's interval; observed and evidence hold the monitor's reads and stamps.
        t0 = self.T0
        flag = {'schema_version': 'joulewise.flag.v1', 'flag_id': 'df7bc93b70f197d60365', 'code': 'battery.assist',
                'family': 'battery', 'klass': 'DISCLOSE', 'blinding': 'public', 'catalog_sha256': 'c' * 64,
                'scope': {'run_id': 'b1'}, 'source': 'harvest', 'observed': {'smc_reads_below': 3},
                'evidence': [{'monotonic_ns': t0 + 5}], 'detail': 'x', 'expected': {'limit_ma': 200.0},
                'emitted': '2026-12-05T00:00:00Z', 'interval': {'monotonic_ns': [t0 + 1, t0 + 2]}}
        self.assertEqual(seal.rebased({'detail': {'flags': [flag]}}, t0),
                         {'detail': {'flags': [{k: flag[k] for k in seal.FLAG_VIEW_KEYS}]}})

    def test_a_benign_battery_assist_keeps_its_code_and_coverage(self):
        # Its per-phase sums are over the 1 Hz SMC reads, so they carry the member's phase on that grid.
        assist = {'schema': seal.ASSIST_SCHEMA, 'code': 'battery.assist', 'smc_covered': True,
                  'phases': {'request': {'discharged_energy_j': 10.962, 'voltage_unread_s': 0.0}}}
        self.assertEqual(seal.rebased({'battery_discharge': assist}, self.T0),
                         {'battery_discharge': {'schema': seal.ASSIST_SCHEMA, 'code': 'battery.assist',
                                                'smc_covered': True}})

    def test_os_thermal_keeps_the_member_interval_and_whether_pressure_was_seen(self):
        # Gate G1 (round 4): every other os_thermal value comes from the night's 5 s OS journal, among them the
        # error list and the level at each turn start, which the night property test holds fixed.
        from joulewise.align.apple.diagnostics import thermal_onset
        t0 = self.T0
        readings = {'interval_monotonic_ns': [t0 - 70 * NS, t0 + 20 * NS], 'sources': ['notifyutil'],
                    'readings_monotonic_ns_level': [[t0 - 3 * NS, 0], [t0 + 2 * NS, 1], [t0 + 7 * NS, 1]],
                    'errors': ['notifyutil: timed out']}
        os_thermal = thermal_onset(t0, t0 + 18 * NS, [t0, t0 + 9 * NS], readings)
        self.assertEqual([r['level'] for r in os_thermal['turn_start_os_levels']], [0, 1])
        out = seal.rebased({'summary': {'episode_start_ns': t0, 'os_thermal': os_thermal}}, t0)['summary']
        self.assertEqual(out['os_thermal'], {
            'interval_monotonic_ns': [-70 * NS, 20 * NS], 'sources': ['notifyutil'],
            'os_level_nonzero_in_episode': True, 'episode_scope_telemetry_reason': None,
            'onset_method': 'first_observed_nonzero_member_sample'})

    def test_a_benign_rl145_turn_keeps_no_os_journal_value(self):
        # Gate G3 (round 4): the level at the last OS reading before a turn moves only when the level changes
        # within one poll of the turn's start, which the night property test holds fixed.
        from joulewise.align.apple.rl145_prints import turn_prints
        t0 = self.T0
        turn = Turn(0, t0, t0 + 6 * NS, 10, 4, 3, first_token_ns=t0 + 2 * NS)
        row = turn_prints(turn, os_readings=[(t0 - NS, 0), (t0 + 4 * NS, 1)],
                          pm_rows=[{'start_ns': t0, 'end_ns': t0 + 5 * NS, 'state': 'Nominal', 'active_ns': 1,
                                    'clock_mhz': 1000.0}])
        self.assertEqual((row['start_state']['os_level'], row['decode_readings']['os']), (0, 1))
        self.assertEqual(row['first_off']['s_after_turn_start'], 4.0)
        view = seal._rl145_view({'id': 'b1', 'turns': [row]})['turns'][0]
        self.assertEqual(view, {**{k: v for k, v in row.items() if k not in ('first_off', 'decode_os_level_share')},
                                'start_state': {'pm_state': None}, 'decode_readings': {'pm': 1}})
        self.assertEqual(view['decode_pm_state_share'], {'Nominal': 1.0})

    def test_w1_meter_sources_keep_the_path_without_the_stream_digest(self):
        # Gate G2 (round 4): an unkeyed digest of the night's whole meter stream.
        dc = {'schema': 'joulewise.align_v4.km003c_secondary.v1', 'members': {},
              'sources': [{'path': 'hazards/meter/stream-001.jsonl', 'sha256': 'a' * 64}]}
        self.assertEqual(seal._seal_dc_rows(dc, set(), rebase_benign=True)['sources'],
                         [{'path': 'hazards/meter/stream-001.jsonl'}])
        self.assertEqual(seal._seal_dc_rows(dc, set())['sources'], dc['sources'])     # no W1 withholding


if __name__ == '__main__':
    unittest.main()
