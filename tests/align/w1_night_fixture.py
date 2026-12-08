"""A synthetic W1 night from the real writers, and its public views (RL-247 PR-B rounds 3 and 4).

The night is written by production code end to end: each member runs the real native workload (registry,
prepare, warmup, generation, controller, reducer, writer) under the real ``ThermalSession`` G0/G1/H gates and
deadman, between the two ``collection/run_clock.jsonl`` rows ``run_campaign`` writes around every member; the
real L1 hazard monitor journals the whole night (SMC battery current, OS battery, OS thermal pressure,
contention, clock); a KM003C stream covers the night under the supervisor's custody record
(``night/hazard_result.json``); the real harvest monitor-join stage and ``FlagLedger`` write ``flags.jsonl``
(battery, thermal, contention and clock member flags, among them the DISCLOSE-only ``battery.assist``); the real
session desk, ``align_v4_harvest_off triage`` and the standalone ``align_v4_thermal_desk`` (each member with the
night's OS journal) print the public views through the real seal. Round 4 added the run clock, the meter stream,
the OS journal and OS pressure, the three things every real night has that the round-3 fixture lacked (the gate's
G1-G3).

What is not production: the mock model and telemetry adapters (``tests.align.test_apple_endpoint``), the SMC, OS
and meter devices (``tests.hazards`` fakes on the night's clocks, and the meter stream written in
``km003c_monitor``'s line format), and one augmentation: the mock telemetry records no controller clock stamps,
which the powermetrics path writes around its sampler, so ``run_member`` adds the night's own stamps at those
points in the serializer's form (``uncertainty_evidence.clock_anchor``). Only registration constants are stubbed
(``registration_seams``); W1 harvest thresholds are the public B5 test literal, never the registration values.

Clocks. The night runs on ``tests.hazards.fakes.FakeClocks`` (RAW; MONOTONIC at a fixed offset; REALTIME on its
own epoch, drifting). Two nights of a pair differ in the sealed members, which moves every later benign member
by a shift ``d``; the views must not change. The writers form floats from both clocks (seconds, and nanoseconds
back from float seconds), so the shift must be exact in every float they form, or their last bits move with it:
that is the float encoding, not the seal. Two choices make it exact, so any difference is a real leak:

- every shift is a multiple of 1/512 s (1953125 ns), which is a dyadic number of seconds;
- REALTIME's epoch sits early in 1970 (2**22 to 2**23 s), where float seconds resolve 2**-30 s and float
  nanoseconds resolve 1 ns. At a 2026 epoch one ulp is 2**-22 s (238 ns) in seconds and 256 ns in nanoseconds,
  and the benign rows' wall-time durations and energies move in their last bits with any shift that is not a
  multiple of 0.5 s (the round-3 report lists them).

Clock families (``FAMILIES``):

- ``continuous``: REALTIME drifts at 5**6 * 2**10 ntp_adjtime units (244.140625 ppm) and shifts are multiples of
  8 s: 8 s of RAW moves REALTIME by 8 s + 1953125 ns exactly (no floor remainder in ``anchor_ns``).
- ``stepped``: REALTIME does not slew within members; between members it steps by the drift accrued since the
  night began (244 ppm, in 1/512 s quanta), and shifts are any multiple of 1/512 s, so members move against the
  1 Hz SMC grid as well as the 5 s OS and 60 s gauge grids. The first sealed member's change is whole seconds and
  a half, so the benign member after it always moves half a period on the SMC grid.

In both families REALTIME minus MONOTONIC at a shifted benign member differs between the two nights.
"""
from __future__ import annotations

import contextlib
import io
import json
import random
import re
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from joulewise.align.apple import v4_desk_seal as seal
from joulewise.align.apple.smc_reader import Reader
from joulewise.align.apple.thermal_gates import ThermalSession
from joulewise.b5 import driver as b5_driver, harvest as h
from joulewise.b6 import sleep_guard
from joulewise.clock import ClockStamp, FakeClock
from joulewise.external import km003c_parse as kp
from joulewise.hazards import base, contention, monitor, thermal as os_thermal
from joulewise.uncertainty_evidence import stamp_to_dict
from scripts import align_v4_harvest_off as off, align_v4_kit as kit, align_v4_session as session
from scripts import align_v4_thermal_desk as v4_thermal, run_campaign
import tests.align.test_apple_endpoint as endpoint
from tests.align.test_thermal_gate import Transport, policy as thermal_policy
from tests.align.v4_registration_fixtures import battery_policy
from tests.hazards.fakes import FakeClocks, FakeProcessTable, FakeSmc, FrequencyReader, completed
from tests.hazards.test_monitor import DRIVER, FakeMac
from tests.test_harvest_b5_window import REGISTERED_HARVEST_THRESHOLDS

NS = 10**9
QUANTUM_NS = 1_953_125                     # 1/512 s
FAMILIES = {
    'continuous': {'drift_word': 5**6 * 2**10, 'quantum_ns': 8 * NS, 'slew_ppm': 0},
    'stepped': {'drift_word': 0, 'quantum_ns': QUANTUM_NS, 'slew_ppm': 244},
}
LAYOUT = ((10, 'benign'), (11, 'sabotage'), (12, 'benign'), (13, 'sabotage'), (14, 'benign'))
SEALED = tuple(o for o, c in LAYOUT if c != 'benign')
ROLL_S = 400                                # idle before the first and after the last member
OS_PRESSURE_ORDINAL = 12                    # the benign member under OS thermal pressure (build_night)


def night_clocks(*, mono_s, wall_s, drift_word, steps=()):
    clocks = FakeClocks(wall_s=wall_s, drift_word=drift_word, read_cost_ns=0)
    clocks.mono_offset_ns = mono_s * NS - clocks.raw_ns
    clocks.steps = list(steps)
    return clocks


class NightClock(FakeClock):
    """The night's clocks behind ``joulewise.clock``'s interface, as ``SystemClock`` reads them: ``now`` is
    REALTIME and ``stamp`` brackets it with MONOTONIC. While a member's ThermalSession runs, its sidecar samples
    once a monotonic second (``NativeIntegrationTests.held_run``)."""

    def __init__(self, *, mono_s, wall_s, drift_word):
        super().__init__(wall_s)
        self.fc = night_clocks(mono_s=mono_s, wall_s=wall_s, drift_word=drift_word)
        self.sidecar = self.next_tick = None
        self._first = self.stamp()

    def mono_ns(self):
        return self.fc.raw_ns + self.fc.mono_offset_ns

    def wall_ns(self):
        return self.fc.raw_ns + self.fc.anchor_ns(self.fc.raw_ns)

    def now(self):
        return self.wall_ns() / NS

    def stamp(self):
        mono = self.mono_ns() / NS
        return ClockStamp(epoch_s=self.wall_ns() / NS, monotonic_before_s=mono, monotonic_after_s=mono,
                          wall_resolution_s=1e-6, monotonic_resolution_s=1e-9)

    def info(self):
        end = self.stamp()
        return {'kind': 'system', 'monotonic_minus_wall_s': end.monotonic_after_s - end.epoch_s,
                'wall_resolution_s': 1e-6, 'monotonic_resolution_s': 1e-9,
                'wall_minus_monotonic_start_s': self._first.epoch_s - self._first.monotonic_after_s,
                'wall_minus_monotonic_end_s': end.epoch_s - end.monotonic_after_s}

    def sleep(self, seconds):
        self.sleep_ns(round(seconds * NS))

    def sleep_ns(self, ns):
        end = self.mono_ns() + ns
        while self.sidecar is not None and self.next_tick <= end:
            self.fc.raw_ns += max(0, self.next_tick - self.mono_ns())
            self.sidecar.sample()
            self.next_tick += NS
        self.fc.raw_ns += max(0, end - self.mono_ns())

    def step(self, step_ns):
        """REALTIME steps now (a slew applied between members)."""
        self.fc.steps.append((self.fc.raw_ns, step_ns))


def run_member(work, clock, *, run_id, condition, stall_ns=0, mode='think'):
    """One member through the real workload and the real ThermalSession gates on the night's clocks
    (``NativeIntegrationTests.held_run``); ``stall_ns`` holds its first decode chunk that long."""
    original_init, original_start = ThermalSession.__init__, ThermalSession.start

    def init(obj, p, c, context=None, **kwargs):
        original_init(obj, p, c, context, reader=Reader(Transport(c)),
                      status_reader=lambda: {'os_level': 0, 'pm_state': 'Nominal', 'pm_observed_ns': c.mono_ns()})

    def start(obj):
        if not isinstance(obj.clock, FakeClock):
            return
        original_start(obj)
        for _ in range(60):
            obj.clock.sleep(1)
            obj.sample()
        obj.clock.sidecar, obj.clock.next_tick = obj, obj.clock.mono_ns() + NS
    stall = {'ns': stall_ns}

    def drain(stream):
        clock.sleep(.09)
        ns, stall['ns'] = stall['ns'], 0
        clock.sleep_ns(ns)
    benchmark = endpoint.run_benchmark

    def tagged(config, runs, c):
        # align_v4_kit's stored pack tag for a W1 member (what the standalone thermal desk scopes by)
        return benchmark(replace(config, run_id=run_id, run_metadata=replace(config.run_metadata, tags=[kit.PACK_ID])),
                         runs, c)
    stamps = {'pre_spawn': clock.stamp()}
    clock.sleep(0.25)
    stamps['first_parse'] = clock.stamp()
    clock.sleep(0.25)
    stamps['sampling_started'] = clock.stamp()
    with patch.object(ThermalSession, '__init__', init), patch.object(ThermalSession, 'start', start), \
            patch('joulewise.align.apple.thermal_gates.drain_decode', drain), \
            patch.object(endpoint, 'run_benchmark', tagged):
        bundle, status, _ = endpoint.run_native_review(work, mode, clock, spec_updates={
            'thermal': thermal_policy(heavy=True), 'warmup_condition': 'benign', 'condition': condition,
            'max_episode_decode_tokens': 181, 'deadman_s': 1000})
    clock.sidecar = None
    stamps['sampling_stopped'] = clock.stamp()
    clock.sleep(0.25)
    stamps['post_parse'] = clock.stamp()
    expected_status = 'failed' if mode == 'raise' else 'succeeded'
    if status.status.value != expected_status:
        raise AssertionError(f'{run_id}: {status}')
    # The one augmentation (module docstring): the controller's clock stamps, in its serializer's form.
    metadata = json.loads((bundle / 'metadata.json').read_text())
    evidence = metadata.setdefault('uncertainty_evidence', {})
    evidence['clock_anchor'] = {**(evidence.get('clock_anchor') or {}),
                                'clock_stamps': {k: stamp_to_dict(v) for k, v in stamps.items()}}
    (bundle / 'metadata.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    return bundle


def run_clock(custody, clock, event, run_id):
    """One ``collection/run_clock.jsonl`` row through ``run_campaign``'s writer, as every W1 night records each
    member's start and end; ``joulewise.b6.sleep_guard`` reads the night's clocks (no sleep: UPTIME_RAW is RAW)."""
    def gettime(clock_id):
        return clock.fc.raw_ns
    night_time = SimpleNamespace(CLOCK_UPTIME_RAW='uptime_raw', CLOCK_MONOTONIC_RAW='monotonic_raw',
                                 clock_gettime_ns=gettime, monotonic_ns=clock.mono_ns, time=clock.now)
    with patch.object(sleep_guard, 'time', night_time), \
            patch.object(sleep_guard.read_sleep_offset, '__defaults__', (gettime,)):
        run_campaign._hazard_run_clock(SimpleNamespace(custody_root=custody), event, [Path(run_id)],
                                       stage_dir=Path('stages') / run_id, unit_key=None, unit_run_ids=None)


METER_STEP_NS, METER_BATCH = 20_000_000, 5          # 50 SPS (rate index 2), five samples a 100 ms poll


def night_meter(custody, fc, start_mono_ns, end_mono_ns, amps):
    """The night's KM003C stream, in ``scripts/km003c_monitor.py``'s line format on the night's RAW clock (the
    device is not production), and the supervisor's custody record of it (``joulewise.b5.driver.meter_streams``,
    as ``night/hazard_result.json`` lists it). ``amps`` gives the bus current at 28 V by MONOTONIC ns."""
    raw0 = start_mono_ns - fc.mono_offset_ns
    lines = [json.dumps({'k': 'h', 'schema': 'joulewise.km003c_stream.v1', 'status': 'streaming', 'reason': None,
                         'rate_idx': 2, 'sps': 50, 'poll_s': 0.1, 'start_raw_ns': raw0,
                         'start_mono_ns': start_mono_ns, 'start_real_ns': raw0 + fc.anchor_ns(raw0)}, sort_keys=True)]
    count = (end_mono_ns - start_mono_ns) // METER_STEP_NS // METER_BATCH * METER_BATCH
    for first in range(0, count, METER_BATCH):
        payload = b''.join(kp.SAMPLE.pack(k * METER_STEP_NS // 10**6 % kp.WRAP, 0, 28_000_000,
                                          amps(start_mono_ns + k * METER_STEP_NS) * 1_000_000, 0, 0, 0, 0)
                           for k in range(first, first + METER_BATCH))
        rx = raw0 + (first + METER_BATCH - 1) * METER_STEP_NS
        lines.append('{"k":"b","tx":%d,"rx":%d,"rt":%d,"n":%d,"p":"%s","smc":{"B0AC":0,"B0AV":12000}}'
                     % (rx - 1_000_000, rx, rx + fc.anchor_ns(rx), METER_BATCH, payload.hex()))
    end_raw = raw0 + count * METER_STEP_NS
    lines.append(json.dumps({'k': 't', 'polls': count // METER_BATCH, 'empties': 0, 'bad': 0, 'usb_errors': 0,
                             'end_raw_ns': end_raw, 'end_mono_ns': end_raw + fc.mono_offset_ns,
                             'stop_reason': 'signal 15'}, sort_keys=True))
    stream = custody.joinpath(*b5_driver.METER_STREAM_DIR, 'stream-001.jsonl')
    stream.parent.mkdir(parents=True, exist_ok=True)
    stream.write_text('\n'.join(lines) + '\n')
    (custody / 'night').mkdir(parents=True, exist_ok=True)
    (custody / 'night/hazard_result.json').write_text(json.dumps(
        {'meter': {'streams': b5_driver.meter_streams(custody, digests=True)}}))


def night_monitor(custody, clocks_params, steps, start_mono_ns, end_mono_ns, current, ps_fails,
                  os_level=lambda mono_ns: 0):
    """The real L1 monitor over the night on the night's clocks (a replay of the same timeline). ``current``
    gives the SMC battery current, ``ps_fails`` the contention probe's failures and ``os_level`` the OS thermal
    pressure level, by MONOTONIC ns."""
    clocks = night_clocks(**clocks_params, steps=steps)
    clocks.raw_ns += start_mono_ns - (clocks.raw_ns + clocks.mono_offset_ns)
    mac = FakeMac(custody)
    mac.clocks = clocks
    mac.table = FakeProcessTable(clocks, driver_pid=DRIVER)

    def ps(argv):
        if ps_fails(clocks.raw_ns + clocks.mono_offset_ns):
            return base.Completed(tuple(argv), 1, b'', b'ps: injected failure')
        return mac.table.ps(argv)
    mac.runner.handlers[contention.PS_ARGV] = ps
    mac.runner.handlers[os_thermal.NOTIFYUTIL_ARGV] = lambda argv: completed(argv, (
        f'com.apple.system.thermalpressurelevel {os_level(clocks.raw_ns + clocks.mono_offset_ns)}\n').encode())
    mac.first_publication = int(clocks.wall_s) - 30
    origin = clocks.raw_ns + clocks.mono_offset_ns
    mac.smc = FakeSmc(clocks, current=lambda t: current(origin + round(t * NS)))
    config = monitor.build_config(custody_dir=custody, tree_roots=[DRIVER],
                                  disk_targets=[{'path': '/runs', 'copies': 1}], cadence={})
    instance = monitor.Monitor(config, ctx=base.Context(run=mac.runner, clocks=clocks),
                               frequency_reader=FrequencyReader(clocks), statvfs=mac.statvfs, stat=mac.stat,
                               host_reader=mac.table.host_cpu, battery_reader=mac.registry, smc_reader=mac.smc)
    instance.open_session(['w1-night'])
    instance.run(max_seconds=(end_mono_ns - start_mono_ns) / NS)
    instance.close_session('night end')


def night_harvest(archive, custody, roster, runs, clock):
    """The real harvest monitor-join stage and flag ledger over the night's journals and bundles."""
    harvest = object.__new__(h._Harvest)
    harvest.inputs = SimpleNamespace(monitor_dir=monitor.monitor_dir(custody),
                                     thresholds=dict(REGISTERED_HARVEST_THRESHOLDS))
    harvest.flags = h.FlagLedger(plan_id='align-v4-w1', attempt=1, catalog=h.Catalog.load(None),
                                 boot_session_uuid='night-boot', now=clock.now, monotonic_ns=clock.mono_ns)
    harvest.roster = {'members': [{'run_id': r['run_id'], 'stage_id': r.get('stage_id')} for r in roster]}
    harvest.spans = {}
    for row in roster:
        bundle = runs / row['run_id']
        metadata = json.loads((bundle / 'metadata.json').read_text())
        events = [json.loads(line) for line in (bundle / 'events.jsonl').read_text().splitlines() if line.strip()]
        harvest.spans[row['run_id']] = h.member_spans(metadata, events)
    harvest.withheld, harvest.derived = archive / 'withheld', archive / 'derived'
    harvest.battery_assist = {'members': {}, 'captures': {}}
    harvest.pair_missing, harvest.pair_current_only, harvest.capture_assessments = {}, {}, {}
    harvest.bytes_pass_two, harvest.hazards = False, {}
    harvest.collector_errors, harvest.error_details, harvest.faults = [], [], []
    harvest.monitor_joins()
    flags = sorted(harvest.flags.records, key=lambda row: (row['scope']['level'], row['scope'].get('run_id') or '',
                                                           row['code'], row['flag_id']))
    h.write_jsonl_once(archive / 'derived/flags.jsonl', flags)
    return flags


def build_night(root, plan):
    """plan: ``clocks`` (mono_s, wall_s, drift_word), ``slew_ppm``, ``gaps_ns`` and ``stalls_ns`` per ordinal."""
    root.mkdir(parents=True)
    clock = NightClock(**plan['clocks'])
    night_start, slewed = clock.mono_ns(), 0
    clock.sleep(ROLL_S)
    runs, work, custody = root / 'runs', root / 'work', root / 'custody'
    roster, offsets = [], {}
    for ordinal, condition in LAYOUT:
        if plan['slew_ppm']:
            accrued = (clock.mono_ns() - night_start) * plan['slew_ppm'] // 10**6
            target = accrued - accrued % QUANTUM_NS
            if target != slewed:
                clock.step(target - slewed)
                slewed = target
        clock.sleep_ns(plan['gaps_ns'][ordinal])
        run_id = f'synthetic-e{ordinal}'
        offsets[run_id] = clock.wall_ns() - clock.mono_ns()
        run_clock(custody, clock, 'start', run_id)
        bundle = run_member(work / run_id, clock, run_id=run_id, condition=condition,
                            stall_ns=plan['stalls_ns'].get(ordinal, 0),
                            mode=plan.get('member_modes', {}).get(ordinal, 'think'))
        run_clock(custody, clock, 'end', run_id)
        shutil.copytree(bundle, runs / run_id)
        roster.append({'run_id': run_id, 'ordinal': ordinal, 'condition': condition, 'role': 'D', 'repeat': 1,
                       'task_pair': 'spam_filter_update', 'model_id': 'tiny', 'block': 'A', 'pool_role': 'calibration'})
    clock.sleep(ROLL_S)
    night_end = clock.mono_ns()
    spans = {}
    for row in roster:
        metadata = json.loads((runs / row['run_id'] / 'metadata.json').read_text())
        spans[row['run_id']] = h.member_spans(metadata, [])
    benign = [spans[r['run_id']]['request'] for r in roster if r['condition'] == 'benign']

    def current(mono_ns):
        # DISCLOSE-only battery assist: a 2.5 s discharge inside each benign member's request, so the number of
        # 1 Hz SMC reads below the limit (and their sums) depends on the member's phase on the SMC grid
        return -300 if any(lo + 2_500_000_000 <= mono_ns < lo + 5 * NS for lo, _hi in benign) else 0

    def ps_fails(mono_ns):
        # R22-1: the contention probe (10 s cadence) fails for 10.5 s inside each benign request, so every
        # benign member has an unmeasured gap whose edges sit on the probe's grid
        return any(lo + 6_250_000_000 <= mono_ns < lo + 16_750_000_000 for lo, _hi in benign)

    pressured = spans[f'synthetic-e{OS_PRESSURE_ORDINAL}']['request'][0]

    def os_level(mono_ns):
        # OS thermal pressure 1 over most of one benign member, from its ThermalSession soak into its last turn's
        # decode: every OS-grid value of that member (turn levels, first off, shares, counts) is then exercised,
        # while each edge is far from the member's own boundaries, so which flags it raises stays fixed
        return 1 if pressured + 20 * NS <= mono_ns < pressured + 87_500_000_000 else 0
    sealed_spans = []
    for row in roster:
        if row['condition'] != 'benign':
            bundle = runs / row['run_id']
            events = [json.loads(line) for line in (bundle / 'events.jsonl').read_text().splitlines() if line.strip()]
            sealed_spans.append(h.member_spans(json.loads((bundle / 'metadata.json').read_text()), events)['member'])

    def amps(mono_ns):
        # 28 W, and 56 W over each sealed member: the stream's bytes depend on the sealed members, while every
        # sample in a benign member's windows reads 28 W, so its energies are exact (the meter's own grid phase
        # inside a benign window is residual R4)
        return plan.get('sealed_current', 2) if any(lo <= mono_ns <= hi for lo, hi in sealed_spans) else 1
    night_monitor(custody, plan['clocks'], clock.fc.steps, night_start, night_end, current, ps_fails, os_level)
    night_meter(custody, clock.fc, night_start, night_end, amps)
    measurement = root / 'measurement'
    registration = measurement / kit.KIT / 'registration'
    registration.mkdir(parents=True)
    (registration.parent / 'collection_plan.json').write_text(json.dumps({'members': roster}))
    (registration / 'battery_window_policy.json').write_text(json.dumps(battery_policy()))
    (registration / 'inputs.json').write_text(json.dumps({'R1': {'thermal_policy': {}}}))
    (custody / 'night').mkdir(parents=True, exist_ok=True)
    (custody / 'night/result.json').write_text('{}')
    (root / 'plan.json').write_text(json.dumps({'custody_root': str(custody)}))
    sroot = root / 'session'
    archive = sroot / 'archive'
    flags = night_harvest(archive, custody, roster, runs, clock)
    (archive / 'derived/exclusions.json').write_text(json.dumps({'members_excluded': []}))
    state = {'session_id': 'align-v4-w1', 'plan_path': str(root / 'plan.json'),
             'measurement_root': str(measurement), 'source_measurement_root': str(measurement),
             'registration_dir': str(registration), 'runs_roots': {'claim': str(runs)},
             'inputs': {'custody_root': str(custody)}}
    (sroot / 'session.json').write_text(json.dumps(state))
    journals = monitor.monitor_dir(custody).relative_to(root)
    (root / 'thermal-manifest.json').write_text(json.dumps({
        'battery_journal': str(journals / 'battery.jsonl'),
        'members': [{'bundle': f'runs/{r["run_id"]}', 'ordinal': r['ordinal'], 'role': r['role'], 'window': 'W1',
                     'os_journal': str(journals / 'thermal.jsonl')} for r in roster]}))
    return SimpleNamespace(root=root, sroot=sroot, roster=roster, flags=flags, runs=runs, custody=custody,
                           registration=registration, offsets=offsets, spans=spans)


def night_pair(seed):
    """Two plans that differ only in the sealed members' durations (a decode stall) and start times (the idle
    gap before each), on one origin and clock family; every difference a multiple of the family's quantum."""
    rng = random.Random(seed)
    family = ('continuous', 'stepped')[seed % 2]
    spec = FAMILIES[family]
    quantum = spec['quantum_ns']
    clocks = {'mono_s': rng.randrange(33_000, 60_000), 'wall_s': rng.randrange(4_300_000, 8_200_000),
              'drift_word': spec['drift_word']}
    base_gaps = {o: rng.randrange(5 * NS, 40 * NS) for o, _ in LAYOUT}

    def sealed(limit_ns):
        return {o: rng.randrange(0, limit_ns // quantum + 1) * quantum for o in SEALED}
    plans = []
    while len(plans) < 2:
        stalls, extra = sealed(16 * NS), sealed(40 * NS)
        if plans and family == 'stepped':
            # The first sealed member changes by whole seconds and a half, so the benign member after it moves half
            # a period on the 1 Hz SMC grid: that always changes how many reads fall in its 2.5 s discharge.
            first, o = plans[0], SEALED[0]
            moved = stalls[o] + extra[o] - first['stalls_ns'][o] - (first['gaps_ns'][o] - base_gaps[o])
            extra[o] += (NS // 2 - moved) % NS
        plan = {'family': family, 'clocks': clocks, 'slew_ppm': spec['slew_ppm'], 'stalls_ns': stalls,
                'gaps_ns': {o: base_gaps[o] + extra.get(o, 0) for o, _ in LAYOUT}}
        if not plans or (plan['stalls_ns'], plan['gaps_ns']) != (plans[0]['stalls_ns'], plans[0]['gaps_ns']):
            plans.append(plan)
    return plans


# The executing gate's pairs (RL-247 round 3 gate, its tmp/gate_r3_own_nights.py): every gap 10 s and the two
# sealed members' stalls swapped, so the night's ends stay fixed and only the middle benign member moves (8 s).
GATE_STALLS_NS = {'stepped': (2_500_000_000, 10_500_000_000), 'continuous': (0, 8 * NS)}


def gate_pair(family):
    spec = FAMILIES[family]
    clocks = {'mono_s': 45_000, 'wall_s': 5_000_000, 'drift_word': spec['drift_word']}
    first, second = GATE_STALLS_NS[family]
    return [{'family': family, 'clocks': clocks, 'slew_ppm': spec['slew_ppm'],
             'stalls_ns': dict(zip(SEALED, stalls)), 'gaps_ns': {o: 10 * NS for o, _ in LAYOUT}}
            for stalls in ((first, second), (second, first))]


@contextlib.contextmanager
def registration_seams():
    """Registration constants only (no night data): the U3 bar, WP19, R1 soak, the kit's inputs, AC powermode."""
    with patch.object(v4_thermal, 'registration_evidence', return_value=({'policy': {}}, {})), \
            patch.object(v4_thermal, 'r1_soak_c', return_value={}), \
            patch.object(v4_thermal, 'contrast_predeclaration', return_value=None), \
            patch.object(kit, 'read_inputs', return_value={}), \
            patch.object(session, 'bundle_ac_powermode', return_value=0):
        yield


@contextlib.contextmanager
def deterministic_commitments():
    """The seal's fresh nonces and desk key, made reproducible so two nights' commitments compare."""
    counter = {'n': 0}

    def token_hex(n=16):
        counter['n'] += 1
        return f'{counter["n"]:0{2 * n}x}'
    with patch.object(seal.secrets, 'token_hex', token_hex), \
            patch.object(seal.secrets, 'token_bytes', lambda n=32: b'k' * n), \
            patch.dict(seal._KEY, {'ephemeral': b'e' * 32}):
        yield


def public_views(night, *, capture_dc=None, desk_only=False):
    """Every public view of the night: the session desk (stdout with the seal_w1_line rows, PILOT.json,
    desk.json), ``align_v4_harvest_off triage`` (stdout, triage-record.json) and the standalone thermal desk
    (stdout and its released files); the withheld archives stay out."""
    views = {}
    with deterministic_commitments(), registration_seams():
        stdout, stderr = io.StringIO(), io.StringIO()
        write_json = seal._write_json

        def observe_write(path, value):
            if capture_dc is not None and Path(path).name == Path(seal.WITHHELD_PILOT).name:
                capture_dc.update(value['extra_checks']['km003c']['members'])
            return write_json(path, value)

        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                patch.object(seal, '_write_json', side_effect=observe_write):
            status = session.desk(night.sroot, harvest=False)
        output = Path(status['pilot']).parent
        views['desk.stdout'] = (stdout.getvalue(), output)
        views['desk.stderr'] = (stderr.getvalue(), output)
        for path in sorted(output.iterdir()):
            if path.is_file():
                views[f'desk/{path.name}'] = (path.read_text(), output)
        if desk_only:
            return {name: text.replace(str(out), '<OUTPUT>') for name, (text, out) in views.items()}
        triage = night.root / 'triage-record.json'
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = off.main(['triage', '--session-root', str(night.sroot), '--window-id', 'W1', '--out', str(triage)])
        if code != 0:
            raise AssertionError(stderr.getvalue())
        views['triage.stdout'] = (stdout.getvalue(), None)
        views['triage.stderr'] = (stderr.getvalue(), None)
        views['triage-record.json'] = (triage.read_text(), None)
    with deterministic_commitments():
        thermal = night.root / 'thermal-desk'
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), patch.object(
                v4_thermal, 'registration_evidence', return_value=({'policy': {}}, {})):
            v4_thermal.main(['--manifest', str(night.root / 'thermal-manifest.json'), '--output', str(thermal),
                             '--registration-dir', str(night.registration)])
        views['thermal.stdout'] = (stdout.getvalue(), thermal)
        views['thermal.stderr'] = (stderr.getvalue(), thermal)
        for path in sorted(thermal.iterdir()):
            if path.is_file():
                views[f'thermal/{path.name}'] = (path.read_text(), thermal)
    return {name: text.replace(str(out), '<OUTPUT>') if out else text for name, (text, out) in views.items()}


# Commitments to withheld content: a keyed HMAC (fresh desk key and nonce) or the digest of the whole withheld
# file. They differ exactly when the withheld content differs, which the sealed members' differences require.
COMMITMENT = re.compile(r'("(?:sealed_)?hmac_sha256": "|hmac_sha256=|"withheld_pilot_sha256": "|'
                        r'"withheld_sha256": "|"full_sha256": "|"hmac:)[0-9a-f]{64}')
NONCE = re.compile(r'("(?:sealed_)?nonce": ")[0-9a-f]{32}')


def normalized(night, views):
    return {name: NONCE.sub(r'\1<NONCE>', COMMITMENT.sub(r'\1<COMMITMENT>', text.replace(str(night.root), '<NIGHT>')))
            for name, text in views.items()}


def json_paths(value, path=''):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from json_paths(v, f'{path}.{k}')
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from json_paths(v, f'{path}[{i}]')
    else:
        yield path, value


def differences(a, b):
    """(view, path or line, a, b) for every difference between two nights' normalized views."""
    out = []
    for name in sorted(set(a) | set(b)):
        x, y = a.get(name), b.get(name)
        if x == y:
            continue
        if x is None or y is None:
            out.append((name, 'view', x is not None, y is not None))
        elif name.endswith('.json'):
            pa, pb = dict(json_paths(json.loads(x))), dict(json_paths(json.loads(y)))
            out.extend((name, k, pa.get(k, '<absent>'), pb.get(k, '<absent>'))
                       for k in sorted(set(pa) | set(pb)) if pa.get(k, '<absent>') != pb.get(k, '<absent>'))
        else:
            la, lb = x.splitlines(), y.splitlines()
            out.extend((name, f'line {i}', p, q) for i, (p, q) in enumerate(zip(la, lb)) if p != q)
            if len(la) != len(lb):
                out.append((name, 'line count', len(la), len(lb)))
    return out
