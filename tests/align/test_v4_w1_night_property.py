"""RL-247 PR-B rounds 3 and 4: W1's public views do not move with the sealed members' time.

Each pair of synthetic W1 nights comes from the real writers (``tests/align/w1_night_fixture.py``: workload,
ThermalSession, run_clock.jsonl, L1 monitor, a supervised KM003C stream, harvest, session desk, triage, thermal
desk with the OS journal, seal). The two nights differ only in the sealed members' durations (a decode stall) and
start times (the idle gap before each), on one origin, under REALTIME-versus-MONOTONIC drift (two clock families),
with DISCLOSE-only ``battery.assist``, ``contention.unmeasured`` and ``clock.step_overlap`` flags on the benign
members and OS thermal pressure over one benign member. The pairs are four seeded ones and the round-3 executing
gate's two (fixed night ends, swapped stalls). Every public view must be byte-identical across the pair: the
session desk's stdout (the ``seal_w1_line`` rows), PILOT.json and desk.json; ``align_v4_harvest_off triage``'s
stdout and triage-record.json; the standalone thermal desk's stdout, PILOT.json, RL145_PRINTS.json and THERMAL.md.

One registered print is excepted, and the test pins why. A non-benign row's ``pm_max_gap_s`` is in the thermal
allowlist that the next-arm packet reads (``align_v4_next_arm_packet.py`` X1-X8 tabulation), so removing it
changes a non-view record. The mock telemetry writes no powermetrics samples, so here it is each member's whole
span; the test checks exactly that before it masks the value. In production it is the PM sampling gap unless
powermetrics fails on the member (round-3 report, residual R1).
"""
import json
import shutil
import re
import tempfile
import unittest
from pathlib import Path

from tests.align import w1_night_fixture as night

SEEDS = range(4)                    # two pairs in each clock family
PM_GAP = '<pm_max_gap_s of a member without PM samples>'


def thermal_rows(name, view):
    if name == 'desk/PILOT.json':
        return view['extra_checks']['thermal']['members']
    if name == 'triage-record.json':
        return view['thermal']['members']
    if name == 'thermal/PILOT.json':
        return view['members']
    return ()


class W1NightPropertyTests(unittest.TestCase):
    def build(self, where, plan):
        built = night.build_night(where, plan)
        # Round 4: the artifacts every real night has (gate G1-G3) are there.
        clocks = [json.loads(line) for line in (built.custody / 'collection/run_clock.jsonl').read_text().splitlines()]
        self.assertEqual(sorted((row['run_id'], row['event']) for row in clocks),
                         sorted((r['run_id'], e) for r in built.roster for e in ('start', 'end')))
        meter = json.loads((built.custody / 'night/hazard_result.json').read_text())['meter']['streams']
        self.assertEqual([row['path'] for row in meter], ['hazards/meter/stream-001.jsonl'])
        manifest = json.loads((built.root / 'thermal-manifest.json').read_text())
        self.assertTrue(all('os_journal' in m for m in manifest['members']))
        views = night.normalized(built, night.public_views(built))
        episodes = {r['run_id']: json.loads((built.runs / r['run_id'] / 'outputs/align_episode.json').read_text())
                    for r in built.roster}
        return built, views, episodes

    def mask_pm_gap(self, views, episodes, sealed):
        """The one exception (module docstring): pinned to the no-PM case, then masked."""
        out = dict(views)
        for name, text in views.items():
            if not name.endswith('.json'):
                continue
            view = json.loads(text)
            rows = thermal_rows(name, view)
            for row in rows:
                if row.get('id') in sealed and 'pm_max_gap_s' in row:
                    episode = episodes[row['id']]
                    self.assertEqual(row['pm_max_gap_s'], (episode['end_ns'] - episode['start_ns']) / 1e9,
                                     f'{name} {row["id"]}: pm_max_gap_s is not the no-PM span')
                    row['pm_max_gap_s'] = PM_GAP
            if rows:
                out[name] = json.dumps(view, indent=2, sort_keys=True)
        return out

    def check_pair(self, plans, *, half_second=True):
        sealed = {f'synthetic-e{o}' for o in night.SEALED}
        nights = []
        with tempfile.TemporaryDirectory() as tmp:
            for plan in plans:
                where = Path(tmp) / 'night'         # one path: bundle digests over paths stay equal
                built, views, episodes = self.build(where, plan)
                nights.append((built, self.mask_pm_gap(views, episodes, sealed), episodes))
                shutil.rmtree(where)
        (a, va, ea), (b, vb, eb) = nights
        benign = [r['run_id'] for r in a.roster if r['run_id'] not in sealed]

        # The pair is what the property is about, and not vacuous.
        self.assertTrue(any(ea[s]['end_ns'] - ea[s]['start_ns'] != eb[s]['end_ns'] - eb[s]['start_ns']
                            or ea[s]['start_ns'] != eb[s]['start_ns'] for s in sealed))
        shifted = [r for r in benign if ea[r]['start_ns'] != eb[r]['start_ns']]
        self.assertTrue(shifted, 'no benign member moved')
        for r in benign:
            self.assertEqual(ea[r]['end_ns'] - ea[r]['start_ns'], eb[r]['end_ns'] - eb[r]['start_ns'])
        self.assertTrue(any(a.offsets[r] != b.offsets[r] for r in shifted), 'REALTIME-MONOTONIC did not drift')
        for built in (a, b):
            codes = {(f['scope'].get('run_id'), f['code']) for f in built.flags}
            for r in benign:
                self.assertIn((r, 'battery.assist'), codes)            # DISCLOSE-only
                self.assertIn((r, 'contention.unmeasured'), codes)     # R22-1 disclosure
        pressured = f'synthetic-e{night.OS_PRESSURE_ORDINAL}'
        pilot_a = json.loads(va['desk/PILOT.json'])
        for m in pilot_a['members']:
            if m['run_id'] in benign:
                self.assertEqual(m['summary']['os_thermal']['os_level_nonzero_in_episode'], m['run_id'] == pressured)
        meter_rows = pilot_a['extra_checks']['km003c']['members']
        self.assertTrue(all(meter_rows[r]['status'] == 'available' and meter_rows[r]['turn_rows'] for r in benign))
        prints = {m['id']: m for m in json.loads(va['thermal/RL145_PRINTS.json'])['members']}
        self.assertEqual(set(prints), set(benign))
        for r in benign:                                   # the thermal desk read the OS journal
            self.assertEqual({t['desk_os_nominal'] for t in prints[r]['turns']}, {r != pressured})
        if plans[0]['family'] == 'stepped' and half_second:
            # A benign member moved half a period on the SMC grid: the full record's assist evidence differs.
            reads = [{f['scope']['run_id']: f['observed']['phases']['request']['smc_reads_below']
                      for f in built.flags if f['code'] == 'battery.assist'} for built in (a, b)]
            self.assertNotEqual(reads[0], reads[1])
        self.assertEqual(set(va), {'desk.stdout', 'desk/PILOT.json', 'desk/desk.json', 'triage.stdout',
                                   'triage-record.json', 'thermal.stdout', 'thermal/PILOT.json',
                                   'thermal/RL145_PRINTS.json', 'thermal/THERMAL.md'})
        for r in benign:
            self.assertRegex(va['desk.stdout'], re.escape(r) + ' harvest_flags: ')
        pilot = json.loads(va['desk/PILOT.json'])
        self.assertEqual({m['run_id'] for m in pilot['members'] if 'summary' in m}, set(benign))

        found = night.differences(va, vb)
        self.assertEqual(found, [], '\n'.join(f'{n} {k}: {x!r} | {y!r}'[:400] for n, k, x, y in found[:40]))

    def test_public_views_do_not_move_with_sealed_time(self):
        for seed in SEEDS:
            with self.subTest(seed=seed, family=night.night_pair(seed)[0]['family']):
                self.check_pair(night.night_pair(seed))

    def test_the_round_3_gate_pairs(self):
        for family in night.GATE_STALLS_NS:
            with self.subTest(family=family):
                self.check_pair(night.gate_pair(family), half_second=False)    # the gate's shift is 8 s


if __name__ == '__main__':
    unittest.main()
