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

The first tests keep the harness's planted passing desks. ``ProductionDeskGateTests`` writes each desk as the
production desk writes it: ``light_triage.u_checks`` records ``v4_<model>/<window>_U<k>`` as ``status == 'pass'``, so
D's registered U3 is a false check, and ``session.full_desk_gate_pass`` fails on it. LEAD DECISION (a) (2026-12-05,
under RL-227 §4 and RL-20 V4-05; Mythos confirms): the builder reads the U status behind each false check from the
committed thermal report and excuses only an INCONCLUSIVE. A FAIL, a false check with no readable status and any
other false check still refuse. ``BoundStatusTests`` (round 3, Sol review of PR #1039) binds that status to the desk run
that consumed it and keeps the recorded verdict honest. Synthetic Git records only: no custody, measurement or
registered value.
"""
from collections import Counter
import copy
import tempfile
import unittest

from joulewise.align.apple import light_triage, thermal_desk
from joulewise.align.apple import v4_cadence as cad
from scripts import align_v4_next_arm_packet as builder
from scripts import align_v4_series as series
from scripts import align_v4_session as session
from tests.align.test_thermal_desk import member as thermal_member
from tests.align.test_v4_next_arm_packet import Base, Scenario, evaluate
from tests.align.test_w1bm_sol2 import adopted
from tests.align.v4_registration_fixtures import export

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


GATE_RULE = 'all desk checks except v4_B_bar; charging-only exclusions removed (ruling 9)'


def light_triage_source(scenario):
    """The record's own light triage as ``Scenario.finish`` writes it for an R17 record: the same thermal section."""
    thermal = copy.deepcopy(scenario.thermal)
    for m in thermal['members']:
        m['excluded'] = bool(m['calibration_exclusions'])
    return {'schema': builder.LIGHT_TRIAGE_SCHEMA, 'window': scenario.window, 'thermal': thermal,
            'checks': {'v4_B_bar': scenario.sources['desk']['checks']['v4_B_bar']},
            'km003c': scenario.sources['pilot']['extra_checks']['km003c'],
            'series_desk_row': scenario.sources['pilot']['extra_checks'].get('series_desk_row')}


def production_desk(scenario, *, light=True, **other_checks):
    """Write ``scenario``'s desk and PILOT as ``align_v4_session.desk`` writes them, and its light triage.

    The common desk's checks (the harness's, plus ``other_checks``), the production ``light_triage.u_checks`` of the
    window's own thermal report, PILOT ``status`` by ``align_pilot_session``'s rule, the desk's copies of the PILOT's
    exclusion record, and ``full_desk_gate`` by the production ``session.full_desk_gate_pass`` (no member is excluded,
    so the recorded checks stand). ``light``: the record also carries its own light triage (the MBP runs it for every
    window; an R17 record always carries it, and ``Scenario.finish`` rewrites it there). Call it after the thermal
    report is final and before ``finish``, so an R17 record's final sources carry it.
    """
    checks = {**scenario.sources['desk']['checks'], **other_checks, **light_triage.u_checks(scenario.thermal)}
    status = 'instrument_ok' if all(v is True for v in checks.values()) else 'instrument_incomplete'
    recorded = {'members_excluded': [], 'members_disclosure_only': {}}
    scenario.sources['pilot'].update(checks=dict(checks), status=status, **copy.deepcopy(recorded))
    scenario.sources['desk'].update(checks=dict(checks), pilot_status=status, **copy.deepcopy(recorded),
                                    full_desk_gate={'pass': session.full_desk_gate_pass(checks),
                                                    'charging_only_members_removed': [],
                                                    'contention_disclosed_members': [], 'rule': GATE_RULE})
    if light:
        scenario.sources['light_triage'] = light_triage_source(scenario)
    return scenario


def w1_with_u3(root, status='inconclusive'):
    """W1 whose model window carries D's registered U3 (or ``status``)."""
    s = Scenario(root, 'W1')
    s.thermal['model_windows']['tiny/W1']['U3'] = {'status': status, 'reason': 'synthetic: R1 D screen missing'}
    return s


def u_check(model, window, k=3):
    return f'v4_{model}/{window}_U{k}'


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


class ProductionDeskBase(Base):
    """Committed records whose desks are written as the production desk writes them."""

    def root(self):
        temp = tempfile.TemporaryDirectory(prefix='jw-d-u3-desk-')
        self.addCleanup(temp.cleanup)
        return temp.name

    def arm(self, s, next_window):
        """Point ``s``'s ledger at ``next_window``, rebuild the packet and judge it as the arm does."""
        s.next_plan.update(window=next_window, role='test' if next_window.startswith('T') else 'calibration')
        s.retarget_next_members()
        s.series['next_plan'] = s.write(f'{s.dir}/series/next_plan.json', s.next_plan)
        s.write(s.series_path, s.series)
        s.series_commit = s.commit()
        packet = s.build()
        return packet, evaluate(s, packet)

    def window(self, root, window, previous, u=REGISTERED, **kwargs):
        return production_desk(registered(Scenario(root, window, previous=previous, **kwargs), u))

    def assert_refused(self, packet, judged, *, unbound=None):
        # The refused desk is the last desk-passed state's own (the previous window is not provisional).
        full = packet['checks']['full_desk_gate']
        self.assertEqual(full['status'], 'fail', full)
        self.assertIn('last desk-passed state has no passing desk', full['basis'])
        if unbound is not None:
            self.assertIn('U1-U3 INCONCLUSIVE not excused: ' + unbound, full['basis'])
        self.assertNotIn('u1_u3_inconclusive_not_failing', full)
        self.assertFalse(judged['admitted'])
        self.assertIn('triage full_desk_gate failed', judged['reasons'])


class ProductionDeskGateTests(ProductionDeskBase):
    """Arms after desks written as the production desk writes them (LEAD DECISION (a))."""

    def test_production_desks_admit_every_arm_from_w1_to_t1(self):
        root = self.root()
        s = production_desk(w1_with_u3(root))
        self.assertFalse(s.sources['desk']['full_desk_gate']['pass'])          # the desk's own verdict
        self.assertEqual(s.sources['desk']['pilot_status'], 'instrument_incomplete')
        s.finish()
        excused = [u_check('tiny', 'W1')]
        for next_window in (*COUNTED, 'T1'):
            packet, judged = self.arm(s, next_window)
            with self.subTest(arm=next_window, previous=s.window):
                full = packet['checks']['full_desk_gate']
                self.assertEqual(full['status'], 'pass', full)
                self.assertEqual(full['u1_u3_inconclusive_not_failing'], excused)
                self.assertTrue(judged['admitted'], judged['reasons'])
            if next_window == 'T1':
                break
            s = self.window(root, next_window, s).finish()
            self.assertEqual(s.sources['desk']['checks'][u_check(d_model(next_window), next_window)], False)
            excused = [u_check(d_model(next_window), next_window)]
        self.assertEqual(judged['checks']['calibration_stop']['status'], 'pass', judged['checks']['calibration_stop'])
        self.assertEqual(packet['calibration_decision']['decision'], 'calibration_complete')

    def test_production_desks_admit_the_r17_provisional_route(self):
        root = self.root()
        w1 = production_desk(w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, provisional=True).finish()
        packet, judged = self.arm(c1, 'C2')
        # The last desk-passed state is W1's production desk; C1's own full desk is still running off the MBP.
        self.assertEqual(packet['checks']['full_desk_gate']['status'], 'deferred')
        self.assertIn('R17 provisional', packet['checks']['member_eligibility']['basis'])
        self.assertTrue(judged['admitted'], judged['reasons'])
        # C2 carries C1's final sources; C1's production desk, read through that successor, is the last passed.
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(c1.passed_ref)
        self.assertIn('final_record', c2.series['last_passed_record'])
        packet, judged = self.arm(c2, 'C3')
        self.assertEqual(packet['checks']['full_desk_gate']['status'], 'deferred')
        self.assertEqual([row['status'] for row in packet['calibration_windows']], ['final', 'provisional'])
        self.assertTrue(judged['admitted'], judged['reasons'])

    def test_a_u_fail_still_fails_the_full_desk(self):
        root = self.root()
        w1 = w1_with_u3(root)
        w1.thermal['model_windows']['tiny/W1']['U1'] = {'status': 'fail'}
        packet, judged = self.arm(production_desk(w1).finish(), 'C1')
        self.assert_refused(packet, judged)
        # A C window whose D U1 FAILs beside the registered U3 INCONCLUSIVE: its desk is not excused either.
        w1 = production_desk(w1_with_u3(self.root())).finish()
        c1 = self.window(w1.root, 'C1', w1, u={**REGISTERED, 'U1': 'fail'}).finish()
        packet, judged = self.arm(c1, 'C2')
        self.assert_refused(packet, judged)

    def test_another_false_gate_check_still_fails_the_full_desk(self):
        packet, judged = self.arm(production_desk(w1_with_u3(self.root()), synthetic_check=False).finish(), 'C1')
        self.assert_refused(packet, judged)
        w1 = production_desk(w1_with_u3(self.root())).finish()
        c1 = production_desk(registered(Scenario(w1.root, 'C1', previous=w1), REGISTERED),
                             ac_powermode_members=False).finish()
        packet, judged = self.arm(c1, 'C2')
        self.assert_refused(packet, judged)

    def test_a_false_u_check_with_no_committed_status_still_fails_the_full_desk(self):
        w1 = production_desk(w1_with_u3(self.root()))
        # The desk recorded a U check that the committed thermal report gives no status for.
        for source in ('pilot', 'desk'):
            w1.sources[source]['checks'][u_check('other', 'W1')] = False
        packet, judged = self.arm(w1.finish(), 'C1')
        self.assert_refused(packet, judged)


def with_descriptor_digest(scenario, suffix, value):
    """``scenario`` writes its source descriptors ending in ``suffix`` with ``sha256`` = ``value`` (Sol's probe)."""
    write = scenario.write

    def writer(path, content):
        descriptor = write(path, content)
        return {**descriptor, 'sha256': value} if str(path).endswith(suffix) else descriptor
    scenario.write = writer
    return scenario


class BoundStatusTests(ProductionDeskBase):
    """Round 3 (Sol review of PR #1039, CHANGES_REQUIRED): the excuse reads only a status bound to the desk.

    HIGH-1: the status must be the one the desk consumed, by every committed binding (finality, one desk run, window
    and roster, the record's own light triage, the newest final along the chain). MED-2: a source descriptor without
    a digest refuses. MED-3: a recorded pass beside a false check refuses. LOW-5: the light triage reads U1-U3 as the
    arm does. Each refusal has its admitted (or differently refused) control beside it.
    """

    WITNESS = "final PILOT.json U1-U3 statuses differ from the record's own light triage"
    NO_LIGHT = 'the record carries no light triage to witness its U1-U3 statuses'

    def substituted(self, swapped):
        """Sol's R17 chain: C1's light triage and desk say U3 FAIL; C2 carries C1's finals; the ledger arms C3 on C1."""
        root = self.root()
        w1 = production_desk(w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, u={**REGISTERED, 'U3': 'fail'}, provisional=True).finish()
        key = f"{d_model('C1')}/C1"
        self.assertEqual(c1.sources['light_triage']['thermal']['model_windows'][key]['U3']['status'], 'fail')
        if swapped:
            # An earlier same-plan C1 desk run whose U3 read INCONCLUSIVE: the same plan, check names and booleans.
            stale = self.window(root, 'C1', w1)
            c1.final_sources['pilot'] = stale.sources['pilot']
            self.assertEqual(c1.final_sources['desk']['checks'], c1.final_sources['pilot']['checks'])
            self.assertEqual(c1.final_sources['desk']['pilot_status'], c1.final_sources['pilot']['status'])
            self.assertEqual(c1.final_sources['pilot']['plan_id'], c1.sources['plan']['plan_id'])
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(c1.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        # C1 as the history reads it: its final sources bound from C2's previous_final.
        evidence = builder.GitEvidence(root)
        record = builder.WindowRecord(evidence, c1.record_commit, c1.record_path)
        record.bind_final(builder.WindowRecord(evidence, c2.record_commit, c2.record_path))
        return packet, judged, record

    def test_a_stale_same_plan_pilot_cannot_excuse_a_fail(self):
        packet, judged, c1 = self.substituted(swapped=False)
        self.assert_refused(packet, judged)                   # the bound FAIL is read and not excused
        self.assertNotIn('not excused', packet['checks']['full_desk_gate']['basis'])
        self.assertEqual(c1.structural_bar(c1.counted_captures()), 'u1_u3_fail')
        self.assertEqual(c1.eligibility()['eligible_benign'], ZERO)
        self.assertIn('R17: final eligibility of C2', packet['calibration_error'])
        packet, judged, c1 = self.substituted(swapped=True)
        self.assert_refused(packet, judged, unbound=self.WITNESS)
        # The same witness guards the other readers of C1's final statuses: its bar and counts cannot drop.
        self.assertEqual(packet['calibration_error'], self.WITNESS)
        for reader in (lambda: c1.structural_bar(c1.counted_captures()), c1.eligibility, c1.thermal):
            with self.assertRaisesRegex(ValueError, self.WITNESS):
                reader()

    def test_an_excuse_needs_the_records_own_light_triage(self):
        packet, judged = self.arm(production_desk(w1_with_u3(self.root()), light=False).finish(), 'C1')
        self.assert_refused(packet, judged, unbound=self.NO_LIGHT)
        # The previous window's own full desk read: a co-committed C1 desk after the ledger's last pass on W1.
        for light, admitted in ((True, True), (False, False)):
            with self.subTest(light=light):
                w1 = production_desk(w1_with_u3(self.root())).finish()
                c1 = production_desk(registered(Scenario(w1.root, 'C1', previous=w1), REGISTERED), light=light).finish()
                c1.series['last_passed_record'] = dict(w1.passed_ref)
                packet, judged = self.arm(c1, 'C2')
                full = packet['checks']['full_desk_gate']
                self.assertIs(judged['admitted'], admitted, judged['reasons'])
                if admitted:
                    self.assertEqual(full['u1_u3_inconclusive_not_failing'], [u_check(d_model('C1'), 'C1')])
                else:
                    self.assertEqual(full['status'], 'fail', full)
                    self.assertIn('full desk has not passed (U1-U3 INCONCLUSIVE not excused: ' + self.NO_LIGHT,
                                  full['basis'])

    def test_a_light_triage_that_disagrees_refuses_every_reader(self):
        w1 = production_desk(w1_with_u3(self.root()))
        w1.sources['light_triage']['thermal']['model_windows']['tiny/W1']['U3'] = {'status': 'fail'}
        packet, judged = self.arm(w1.finish(), 'C1')
        self.assert_refused(packet, judged, unbound=self.WITNESS)
        self.assertEqual(packet['checks']['thermal_escalation']['status'], 'fail')
        self.assertIn(self.WITNESS, packet['checks']['thermal_escalation']['basis'])

    def test_desk_and_pilot_of_different_desk_runs_refuse(self):
        def run(edit):
            s = production_desk(w1_with_u3(self.root()))
            edit(s)
            return self.arm(s.finish(), 'C1')
        packet, judged = run(lambda s: None)
        self.assertTrue(judged['admitted'], judged['reasons'])                  # control
        name = u_check('tiny', 'W1')

        def sol_contradiction(s):
            # Sol's probe: the desk read U3 FAIL; the PILOT says INCONCLUSIVE and its own U3 check is true.
            s.sources['pilot']['extra_checks']['thermal']['model_windows']['tiny/W1']['U3']['status'] = 'inconclusive'
            s.sources['pilot']['checks'][name] = True
        cases = (
            ('PILOT checks', lambda s: s.sources['pilot']['checks'].update(synthetic_check=False),
             'desk.json checks is not the PILOT.json checks'),
            ('PILOT status', lambda s: s.sources['pilot'].update(status='instrument_ok'),
             'desk.json pilot_status is not the PILOT.json status'),
            ('disclosure record', lambda s: s.sources['desk'].pop('members_disclosure_only'),
             'desk.json members_disclosure_only is not the PILOT.json members_disclosure_only'),
            ('Sol contradiction', sol_contradiction, 'desk.json checks is not the PILOT.json checks'))
        for label, edit, why in cases:
            with self.subTest(label):
                if label == 'Sol contradiction':
                    s = w1_with_u3(self.root(), 'fail')
                    production_desk(s)
                    edit(s)
                    packet, judged = self.arm(s.finish(), 'C1')
                else:
                    packet, judged = run(edit)
                self.assert_refused(packet, judged, unbound=why)

    def test_an_excuse_needs_a_final_adjudication(self):
        # The previous window's own desk read: a PILOT.json of another plan is no final adjudication of this window,
        # and its statuses excuse nothing (the ledger's last pass stays on W1).
        for plan, admitted in ((None, True), ('synthetic-another-plan', False)):
            with self.subTest(pilot_plan=plan):
                w1 = production_desk(w1_with_u3(self.root())).finish()
                c1 = production_desk(registered(Scenario(w1.root, 'C1', previous=w1), REGISTERED))
                if plan is not None:
                    c1.sources['pilot']['plan_id'] = plan
                c1.finish()
                c1.series['last_passed_record'] = dict(w1.passed_ref)
                packet, judged = self.arm(c1, 'C2')
                self.assertIs(judged['admitted'], admitted, judged['reasons'])
                if not admitted:
                    self.assertIn("full desk has not passed (U1-U3 INCONCLUSIVE not excused: no final adjudication: "
                                  "the desk and PILOT.json are not bound to this window's plan",
                                  packet['checks']['full_desk_gate']['basis'])

    def test_the_desks_u_checks_must_be_the_pilots_statuses(self):
        s = w1_with_u3(self.root())
        s.thermal['model_windows']['tiny/W1']['U1'] = {'status': 'fail'}
        production_desk(s)
        for source in ('pilot', 'desk'):
            s.sources[source]['checks'][u_check('tiny', 'W1', 1)] = True        # booleans that hide U1's FAIL
        packet, judged = self.arm(s.finish(), 'C1')
        self.assert_refused(packet, judged, unbound="the desk's U1-U3 checks are not the PILOT.json statuses")

    def test_the_final_read_must_be_the_newest_along_the_chain(self):
        root = self.root()
        w1 = production_desk(w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, provisional=True).finish()
        aside = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()    # never linked
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()
        off_chain = self.window(root, 'C1', w1).finish()                                       # never linked
        self.assertNotEqual((aside.link['commit'], aside.link['sha256']), (c2.link['commit'], c2.link['sha256']))
        cases = (('the chain successor', {**c1.link, 'final_record': dict(c2.link)}, None),
                 ('an off-chain successor', {**c1.link, 'final_record': dict(aside.link)},
                  'the final sources read for C1 are not its newest committed final along the hash chain (in C2)'),
                 ('an off-chain record', dict(off_chain.link),
                  'the last desk-passed record is not on the hash chain of the previous record'))
        for label, last_passed, why in cases:
            with self.subTest(label):
                c2.series['last_passed_record'] = last_passed
                packet, judged = self.arm(c2, 'C3')
                if why is None:
                    self.assertEqual(packet['checks']['full_desk_gate']['status'], 'deferred')
                    self.assertTrue(judged['admitted'], judged['reasons'])
                else:
                    self.assert_refused(packet, judged, unbound=why)

    def test_a_source_descriptor_needs_a_digest(self):
        w1 = production_desk(w1_with_u3(self.root())).finish()
        good = builder.decode(builder.GitEvidence(w1.root).read(w1.record_commit, w1.record_path))['sources']['pilot']
        self.assertEqual(builder.GitEvidence(w1.root).source(w1.record_commit, good)['plan_id'],
                         w1.sources['plan']['plan_id'])
        for bad in (None, '', good['sha256'].upper(), good['sha256'][:-1], good['sha256'] + '0', 0):
            with self.subTest(sha256=bad), self.assertRaisesRegex(
                    ValueError, 'source sha256 must be a lowercase SHA-256 digest: w-W1/evidence/pilot.json'):
                builder.GitEvidence(w1.root).source(w1.record_commit, {**good, 'sha256': bad})
        # Sol's null PILOT digest, on the record's own sources: refused (the same desk with its digest is admitted).
        w1 = with_descriptor_digest(production_desk(w1_with_u3(self.root())), '/evidence/pilot.json', None)
        packet, judged = self.arm(w1.finish(), 'C1')
        self.assertFalse(judged['admitted'])
        self.assertIn('source sha256 must be a lowercase SHA-256 digest', packet['checks']['full_desk_gate']['basis'])
        self.assertEqual(packet['checks']['record_committed']['status'], 'fail')
        # ... and in a successor's previous_final (the R17 route).
        root = self.root()
        w1 = production_desk(w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, provisional=True).finish()
        c2 = with_descriptor_digest(self.window(root, 'C2', c1, provisional=True, previous_final=True),
                                    '/previous-final/pilot.json', None).finish()
        c2.series['last_passed_record'] = dict(c1.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        self.assertFalse(judged['admitted'])
        self.assertIn('final sources unreadable: source sha256 must be a lowercase SHA-256 digest',
                      packet['checks']['full_desk_gate']['basis'])

    def test_a_recorded_pass_beside_a_false_check_refuses(self):
        # Sol's probe: the native verdict says pass, its own checks say otherwise.
        for label, status, other in (('U3 FAIL', 'fail', {}), ('another check', 'inconclusive', {'synthetic_check': False}),
                                     ('U3 INCONCLUSIVE', 'inconclusive', {})):
            with self.subTest(label):
                s = production_desk(w1_with_u3(self.root(), status), **other)
                s.sources['desk']['full_desk_gate']['pass'] = True
                packet, judged = self.arm(s.finish(), 'C1')
                self.assert_refused(packet, judged)

    def test_the_light_triage_reads_u1_u3_as_the_arm_does(self):
        s = production_desk(w1_with_u3(self.root()))
        light = light_triage.thermal_escalation(s.thermal)
        self.assertEqual((light['status'], light['escalation_required'], light['failed_model_windows']),
                         ('pass', False, []))
        self.assertEqual(light['non_pass_model_windows'], ['tiny/W1'])          # disclosed, gating nothing
        self.assertEqual(light['checks'], light_triage.u_checks(s.thermal))     # the desk booleans are unchanged
        packet, judged = self.arm(s.finish(), 'C1')
        self.assertEqual(packet['checks']['thermal_escalation']['status'], 'pass')
        self.assertTrue(judged['admitted'], judged['reasons'])
        for k in (1, 2, 3):
            failed = copy.deepcopy(s.thermal)
            failed['model_windows']['tiny/W1'][f'U{k}'] = {'status': 'fail'}
            with self.subTest(fail=f'U{k}'):
                row = light_triage.thermal_escalation(failed)
                self.assertEqual((row['status'], row['escalation_required'], row['failed_model_windows']),
                                 ('fail', True, ['tiny/W1']))
                self.assertEqual(light_triage.thermal_escalation(failed, ladder_recorded=True)['status'], 'pass')


class DeskGateUnitTests(unittest.TestCase):
    """``desk_passes`` on desks from a real ``thermal_desk.window_report`` with D's U3 INCONCLUSIVE."""

    @classmethod
    def setUpClass(cls):
        data = export()
        data['pairs'].pop()                                   # the R1 D screen is missing (test_w1bm_sol2)
        a, b = thermal_member('a', energy=30000), thermal_member('b', energy=30000)
        for row in (a, b):
            row.update(role='D', window='W1', identical_work_group='D-pair', u3_configuration_sha256='b' * 64)
        cls.report = thermal_desk.window_report([a, b], v4=True, u3_bar=adopted(data))
        cls.pilot = {'extra_checks': {'thermal': cls.report}}

    def desk(self, report=None, **checks):
        checks = {'chain_eligibility': True, 'no_member_exclusions': True, 'v4_B_bar': True,
                  **light_triage.u_checks(report or self.report), **checks}
        return {'plan_id': 'p', 'harvest_status': 'ok', 'checks': checks,
                'pilot_status': 'instrument_ok' if all(v is True for v in checks.values()) else 'instrument_incomplete',
                'full_desk_gate': {'pass': session.full_desk_gate_pass(checks), 'rule': GATE_RULE}}

    def statuses(self, report=None):
        return builder.desk_u_statuses({'extra_checks': {'thermal': report or self.report}})

    def with_u(self, k, status):
        report = copy.deepcopy(self.report)
        report['model_windows']['synthetic/W1'][f'U{k}'] = {'status': status}
        return report

    def test_the_statuses_name_exactly_the_desks_u_checks(self):
        self.assertEqual(self.report['model_windows']['synthetic/W1']['U3']['status'], 'inconclusive')
        self.assertEqual(set(self.statuses()), set(light_triage.u_checks(self.report)))
        self.assertEqual(self.statuses()[u_check('synthetic', 'W1')], 'inconclusive')

    def test_an_inconclusive_u3_alone_passes_and_the_boolean_alone_does_not(self):
        desk = self.desk()
        self.assertFalse(desk['full_desk_gate']['pass'])
        self.assertTrue(builder.desk_passes(desk, self.statuses()))
        self.assertFalse(builder.desk_passes(desk))                       # no status read: the boolean stands
        self.assertEqual(builder.u_inconclusive_checks(desk['checks'], self.statuses()),
                         {u_check('synthetic', 'W1')})
        self.assertTrue(builder.desk_passes(self.desk(v4_B_bar=False), self.statuses()))    # B stays exempt

    def test_each_u1_u3_inconclusive_passes_and_a_fail_refuses(self):
        for k in (1, 2):
            for status, passes in (('inconclusive', True), ('fail', False)):
                with self.subTest(u=k, status=status):
                    report = self.with_u(k, status)
                    self.assertIs(builder.desk_passes(self.desk(report), self.statuses(report)), passes)

    def test_a_missing_or_unreadable_status_refuses(self):
        name = u_check('synthetic', 'W1')
        statuses = self.statuses()
        for label, value in (('absent', None), ('pass', 'pass'), ('fail', 'fail'), ('other', 'INCONCLUSIVE')):
            with self.subTest(status=label):
                changed = {k: v for k, v in statuses.items() if k != name}
                if value is not None:
                    changed[name] = value
                self.assertFalse(builder.desk_passes(self.desk(), changed))
        broken = copy.deepcopy(self.report)
        del broken['model_windows']['synthetic/W1']['U3']['status']
        self.assertNotIn(name, self.statuses(broken))
        self.assertFalse(builder.desk_passes(self.desk(), self.statuses(broken)))
        for pilot in (None, {}, {'extra_checks': {}}, {'extra_checks': {'thermal': {'model_windows': []}}}):
            with self.subTest(pilot=pilot):
                self.assertEqual(builder.desk_u_statuses(pilot), {})
                self.assertFalse(builder.desk_passes(self.desk(), builder.desk_u_statuses(pilot)))

    def test_any_other_false_check_or_a_bad_harvest_still_refuses(self):
        for other in ({'chain_eligibility': False}, {'v4_D_cohort': False}, {'I4_replay_identity': 'not_evaluated'}):
            with self.subTest(other=other):
                self.assertFalse(builder.desk_passes(self.desk(**other), self.statuses()))
        for harvest in ('members_excluded', 'program_fault', None):
            with self.subTest(harvest=harvest):
                self.assertFalse(builder.desk_passes({**self.desk(), 'harvest_status': harvest}, self.statuses()))
        # A check value other than False (here None) is not excused even under an INCONCLUSIVE status.
        name = u_check('synthetic', 'W1')
        self.assertFalse(builder.desk_passes(self.desk(**{name: None}), self.statuses()))

    def test_a_desk_without_a_recorded_gate_reads_its_checks_the_same_way(self):
        desk = {k: v for k, v in self.desk().items() if k != 'full_desk_gate'}
        self.assertTrue(builder.desk_passes(desk, self.statuses()))
        self.assertFalse(builder.desk_passes(desk))
        self.assertFalse(builder.desk_passes({**desk, 'pilot_status': None}, self.statuses()))
        other = {k: v for k, v in self.desk(chain_eligibility=False).items() if k != 'full_desk_gate'}
        self.assertFalse(builder.desk_passes(other, self.statuses()))

    def test_a_recorded_pass_stands_only_with_its_checks(self):
        # MED-3 (Sol review of PR #1039): the native verdict is reconciled with its components.
        name = u_check('synthetic', 'W1')
        passing = self.desk(**{name: True})
        self.assertTrue(passing['full_desk_gate']['pass'])
        self.assertTrue(builder.desk_passes(passing))
        b_only = self.desk(**{name: True, 'v4_B_bar': False})                   # ruling 9: B stays exempt
        self.assertTrue(b_only['full_desk_gate']['pass'])
        self.assertTrue(builder.desk_passes(b_only))
        for other in ({'chain_eligibility': False}, {'no_member_exclusions': False}, {name: False},
                      {'I4_replay_identity': 'not_evaluated'}):
            with self.subTest(other=other):
                forged = self.desk(**{name: True, **other})
                forged['full_desk_gate']['pass'] = True
                self.assertFalse(builder.desk_passes(forged, self.statuses()))
        self.assertFalse(builder.desk_passes({**passing, 'checks': None}))
        self.assertFalse(builder.desk_passes({**passing, 'checks': {'v4_B_bar': True}}))
        # A recorded fail with nothing excused stands, even beside all-true checks (the desk also fails on an
        # unreadable member list, which desk.json does not record: the LOW-4 residual).
        unread = {**passing, 'full_desk_gate': {**passing['full_desk_gate'], 'pass': False}}
        self.assertFalse(builder.desk_passes(unread, self.statuses()))
        # The accounted exclusions, exactly as before: an old contention-only desk whose evidence-aware verdict
        # passed refuses on its harvest status until effective_desk reconciles it, and then passes.
        contention = [{'run_id': 'a', 'codes': ['contention.request_overlap']}]
        old = {**self.desk(**{name: True, 'no_member_exclusions': False, 'chain_eligibility': False}),
               'harvest_status': 'members_excluded', 'members_excluded': contention}
        old['full_desk_gate'] = {**old['full_desk_gate'], 'pass': True}
        self.assertFalse(builder.desk_passes(old))
        effective = builder.effective_desk(old, {'members_excluded': contention})
        self.assertEqual(effective['harvest_status'], 'ok')
        self.assertTrue(builder.desk_passes(effective))

    def test_a_contention_only_desk_with_the_inconclusive_u3_is_reconciled_and_passes(self):
        contention = [{'run_id': 'a', 'codes': ['contention.request_overlap']}]
        stale = {**self.desk(no_member_exclusions=False, chain_eligibility=False),
                 'harvest_status': 'members_excluded', 'members_excluded': contention}
        effective = builder.effective_desk(stale, {'members_excluded': contention})
        self.assertFalse(effective['full_desk_gate']['pass'])
        self.assertTrue(builder.desk_passes(effective, self.statuses()))
        self.assertFalse(builder.desk_passes(effective))


if __name__ == '__main__':
    unittest.main()
