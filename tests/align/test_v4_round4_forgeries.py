"""Neon's round-3 forgery cases, with the research lead's round-4 outcomes (PR #1039).

All report/record bytes are synthetic. Scratch-only, zero custody access.
"""
import copy
import unittest

from scripts import align_v4_next_arm_packet as builder
from scripts import align_v4_series as series
from tests.align import test_v4_d_u3_inconclusive_pool as fixture
from tests.align.test_v4_next_arm_packet import Scenario, evaluate


def registered_attempt(scenario, u):
    """Like fixture.registered, but supports retry attempt ids such as C1#2 (slot C1)."""
    attempt = scenario.window
    slot = series.slot_of(attempt)
    pack = series.pack_id(slot)
    template = scenario.thermal['members'][0]
    plan, thermal = [], []
    for a in fixture.frozen(slot):
        anchor = a['pool'] == 'anchor'
        run_id = f"align-pilot-v3-episodes-a-e{a['ordinal']:02}" if anchor else f"{pack}-e{a['ordinal']:02}"
        row = {'ordinal': a['ordinal'], 'run_id': run_id, 'role': 'anchor' if anchor else 'D', 'pool_role': a['pool'],
               'task_pair': a['pair'], 'condition': a['condition'], 'model_id': a['model_id']}
        plan.append(row)
        thermal.append({**template, 'id': run_id, 'model': a['model_id'], 'gated': a['ordinal'] >= 5,
                        **{k: row[k] for k in ('ordinal', 'role', 'pool_role', 'condition', 'task_pair')}})
    scenario.members[:] = plan
    scenario.thermal['members'] = thermal
    scenario.thermal['model_windows'] = {f'{fixture.d_model(slot)}/{attempt}': {
        **{k: {'status': status, **({'reason': 'synthetic: R1 D screen missing'} if status == 'inconclusive' else {})}
           for k, status in u.items()},
        'U4': {'status': 'inconclusive'}, 'U5': {'status': 'inconclusive'}}}
    scenario.sources['pilot']['extra_checks']['km003c'] = {
        'members': {m['id']: {'status': 'available', 'flags': []} for m in thermal}}
    scenario.sources['pilot']['extra_checks']['series_desk_row'] = series.desk_row(
        fixture.MANIFEST, slot, [{'run_id': m['id'], 'captured': True, 'excluded': False} for m in thermal],
        fixture.session.d_u_pass(scenario.thermal, thermal))
    return scenario


class Round4ForgeryTests(fixture.ProductionDeskBase):
    ALL_PASS = dict.fromkeys(('U1', 'U2', 'U3'), 'pass')

    def w1(self, status='inconclusive', *, light=True):
        return fixture.production_desk(fixture.w1_with_u3(self.root(), status), light=light)

    def attempt_window(self, root, attempt, previous, u=fixture.REGISTERED, *, light=True, **kwargs):
        return fixture.production_desk(
            registered_attempt(Scenario(root, attempt, previous=previous, **kwargs), u),
            light=light,
        )

    # ------------------------------------------------------------------
    # Forgery 1: PILOT from another attempt of the same window
    # ------------------------------------------------------------------
    def test_f1a_pilot_from_attempt1_swapped_into_attempt2_refuses(self):
        """C1 (zero-capture attempt 1) -> C1#2 (attempt 2, U3 FAIL); swap C1's PILOT into C1#2."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1_a1 = self.attempt_window(root, 'C1', w1, u=fixture.REGISTERED)
        c1_a1.absent_captures = {m['run_id'] for m in c1_a1.members}
        for m in c1_a1.thermal['members']:
            m['excluded'] = True
        c1_a1 = fixture.production_desk(c1_a1).finish()

        c1_a2 = self.attempt_window(root, 'C1#2', c1_a1, u={**fixture.REGISTERED, 'U3': 'fail'}, provisional=True).finish()
        # Keep the plan and desk check metadata of attempt 2 to isolate the wrong thermal attempt.
        swapped = copy.deepcopy(c1_a1.sources['pilot'])
        swapped.update(plan_id=c1_a2.final_sources['pilot']['plan_id'],
                       checks=c1_a2.final_sources['pilot']['checks'])
        c1_a2.final_sources['pilot'] = swapped
        c2 = self.window(root, 'C2', c1_a2, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(c1_a2.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        self.assert_refused(packet, judged, unbound='U1-U5 must cover every gated model/window')

    def test_f1b_pilot_from_different_plan_same_attempt_id_refuses(self):
        """Two distinct attempts of C1#2 (different plan_id): earlier INCONCLUSIVE PILOT into later FAIL."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1_a1 = self.attempt_window(root, 'C1', w1, u=fixture.REGISTERED)
        c1_a1.absent_captures = {m['run_id'] for m in c1_a1.members}
        for m in c1_a1.thermal['members']:
            m['excluded'] = True
        c1_a1 = fixture.production_desk(c1_a1).finish()

        c1_a2 = self.attempt_window(root, 'C1#2', c1_a1, u={**fixture.REGISTERED, 'U3': 'fail'}, provisional=True)
        c1_a2.sources['plan']['plan_id'] = 'plan-c1-attempt2-real'
        c1_a2.sources['desk']['plan_id'] = 'plan-c1-attempt2-real'
        c1_a2.sources['pilot']['plan_id'] = 'plan-c1-attempt2-real'
        c1_a2.sources['result']['plan_id'] = 'plan-c1-attempt2-real'
        c1_a2.finish()

        stale = self.attempt_window(root, 'C1#2', c1_a1, u=fixture.REGISTERED)
        stale.sources['pilot']['plan_id'] = 'plan-c1-attempt2-stale'
        c1_a2.final_sources['pilot'] = copy.deepcopy(stale.sources['pilot'])
        c2 = self.window(root, 'C2', c1_a2, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(c1_a2.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        self.assert_refused(packet, judged, unbound="the desk and PILOT.json are not bound to this window's plan")

    def test_f1c_same_plan_other_pilot_alters_u4_and_drops_supplemental_sentinels(self):
        """A swapped same-plan PILOT matching U1-U3 & desk.checks flips U4 inconclusive->pass and drops R20 sentinels."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root))
        w1.thermal['model_windows']['tiny/W1']['U4'] = {'status': 'inconclusive'}
        fixture.production_desk(w1)
        self.assertEqual(w1.sources['light_triage']['thermal']['model_windows']['tiny/W1']['U4']['status'], 'inconclusive')
        # Drop the 2 supplemental sentinels from next_plan (ordinals 23, 24) -> ONLY 22 ordinary members!
        w1.next_plan['members'] = [m for m in w1.next_plan['members'] if m.get('ordinal', 0) <= 22]
        w1.series['sentinel_ids'] = [m['run_id'] for m in w1.next_plan['members'] if m.get('role') == 'sentinel']
        self.assertEqual(len(w1.series['sentinel_ids']), 2)
        # Build swapped PILOT: identical plan/checks/status/exclusions/U1-U3, only U4 flipped to pass!
        swapped_pilot = copy.deepcopy(w1.sources['pilot'])
        swapped_pilot['extra_checks']['thermal']['model_windows']['tiny/W1']['U4'] = {'status': 'pass'}
        w1.sources['pilot'] = swapped_pilot
        w1.finish()
        packet, judged = self.arm(w1, 'C1')
        self.assert_refused(packet, judged, unbound='U1-U5 statuses differ')
        self.assertIn('U1-U5 statuses differ', packet['checks']['sentinel_roster']['basis'])

    def test_f1d_same_plan_other_pilot_clears_calibration_exclusion_from_light_triage(self):
        """A swapped same-plan PILOT matching U1-U3 & desk.checks drops a light_triage calibration exclusion."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, u=fixture.REGISTERED, provisional=True)
        cal_member = next(m for m in c1.thermal['members']
                          if m.get('pool_role') == 'calibration' and m.get('condition') == 'benign')
        cal_id = cal_member['id']
        cal_member['calibration_exclusions'] = ['X1_thermal_fault']
        cal_member['excluded'] = True
        fixture.production_desk(c1)
        c1.finish()
        lt_m = next(m for m in c1.sources['light_triage']['thermal']['members'] if m['id'] == cal_id)
        self.assertEqual(lt_m['calibration_exclusions'], ['X1_thermal_fault'])
        self.assertTrue(lt_m['excluded'])
        forged_pilot = copy.deepcopy(c1.final_sources['pilot'])
        for m in forged_pilot['extra_checks']['thermal']['members']:
            if m['id'] == cal_id:
                m['calibration_exclusions'] = []
                m['excluded'] = False
        c1.final_sources['pilot'] = forged_pilot
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(c1.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        reason = 'restores a member excluded in light triage: ' + cal_id
        self.assert_refused(packet, judged, unbound=reason)
        self.assertIn(reason, packet['calibration_error'])

    # ------------------------------------------------------------------
    # Forgery 2: Reordered previous_final chain
    # ------------------------------------------------------------------
    def test_f2a_previous_final_skips_a_hop_refuses(self):
        """W1 -> C1 (prov) -> C2 (prov, no prev_final) -> C3 (prev_final naming C1)."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, provisional=True).finish()
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=False).finish()
        c3 = self.window(root, 'C3', c2, provisional=True, previous_final=False)
        c3.record['previous_final'] = {
            'record_sha256': c1.link['sha256'],
            'sources': {k: c3.write(f'{c3.dir}/previous-final/{k}.json', v)
                        for k, v in c1.final_sources.items()},
        }
        c3.finish()
        c3.series['last_passed_record'] = {**c1.link, 'final_record': dict(c3.link)}
        packet, judged = self.arm(c3, 'C4')
        self.assertFalse(judged['admitted'])
        self.assertEqual(packet['checks']['full_desk_gate']['status'], 'fail')

    def test_f2b_all_pass_off_chain_final_record_refuses(self):
        """The ledger's all-PASS final_record is off the authenticated chain."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        all_pass = self.ALL_PASS
        c1 = self.window(root, 'C1', w1, u=all_pass, provisional=True).finish()
        aside = self.window(root, 'C2', c1, u=all_pass, provisional=True, previous_final=True).finish()
        c1.final_sources['desk']['checks']['synthetic_check'] = False
        c1.final_sources['desk']['full_desk_gate']['pass'] = False
        c1.final_sources['desk']['pilot_status'] = 'instrument_incomplete'
        c1.final_sources['pilot']['checks']['synthetic_check'] = False
        c1.final_sources['pilot']['status'] = 'instrument_incomplete'
        c2 = self.window(root, 'C2', c1, u=all_pass, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = {**c1.link, 'final_record': dict(aside.link)}
        packet, judged = self.arm(c2, 'C3')
        self.assert_refused(packet, judged, unbound='not its newest committed final along the hash chain')

    def test_f2c_previous_final_overwrites_already_final_c1_erasing_fail_without_light_triage(self):
        """C1 committed final with U3=FAIL (no light_triage); C2's previous_final overwrites C1 with U3=INCONCLUSIVE; last_passed=W1."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1 = fixture.production_desk(
            fixture.registered(Scenario(root, 'C1', previous=w1), {**fixture.REGISTERED, 'U3': 'fail'}),
            light=False,
        ).finish()
        forged_c1 = fixture.production_desk(
            fixture.registered(Scenario(root, 'C1', previous=w1), fixture.REGISTERED),
            light=False,
        )
        c1.final_sources = {
            'pilot': copy.deepcopy(forged_c1.sources['pilot']),
            'desk': copy.deepcopy(forged_c1.sources['desk']),
            'exclusions': copy.deepcopy(forged_c1.sources['exclusions']),
            'unpack_receipt': c1.sources['unpack_receipt'],
        }
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(w1.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        self.assertFalse(judged['admitted'], judged['reasons'])
        self.assertIn('previous_final cannot replace an already final record: C1', packet['calibration_error'])

    def test_f2d_previous_final_overwrites_already_final_c1_with_light_triage_dropping_harvest_exclusions(self):
        """Even WITH light_triage, C2's previous_final overwrites C1's already-committed final desk & harvest exclusions!"""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, u=fixture.REGISTERED)
        cal_id = next(m['id'] for m in c1.thermal['members']
                      if m.get('pool_role') == 'calibration' and m.get('condition') == 'benign')
        c1.sources['exclusions'] = {'members_excluded': [{'run_id': cal_id, 'codes': ['harvest.real_fault']}]}
        c1.sources['desk']['harvest_status'] = 'members_excluded'
        c1.sources['desk']['members_excluded'] = [{'run_id': cal_id, 'codes': ['harvest.real_fault']}]
        c1.sources['desk']['checks']['ac_powermode_members'] = False
        c1.sources['pilot']['members_excluded'] = [{'run_id': cal_id, 'codes': ['harvest.real_fault']}]
        c1.sources['pilot']['checks']['ac_powermode_members'] = False
        for m in c1.thermal['members']:
            if m['id'] == cal_id:
                m['excluded'] = True
        c1.finish()
        clean_c1 = self.window(root, 'C1', w1, u=fixture.REGISTERED)
        c1.final_sources = {
            'pilot': copy.deepcopy(clean_c1.sources['pilot']),
            'desk': copy.deepcopy(clean_c1.sources['desk']),
            'exclusions': copy.deepcopy(clean_c1.sources['exclusions']),
            'unpack_receipt': c1.sources['unpack_receipt'],
        }
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(c1.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        reason = 'previous_final cannot replace an already final record: C1'
        self.assert_refused(packet, judged, unbound=reason)
        self.assertIn(reason, packet['calibration_error'])

    def test_f2e_provisional_c1_without_light_triage_finalized_by_c2_when_last_passed_is_w1(self):
        """Provisional C1 with NO light_triage finalized by C2's previous_final, while last_passed_record=W1."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1 = fixture.production_desk(
            fixture.registered(Scenario(root, 'C1', previous=w1, provisional=True), fixture.REGISTERED),
            light=False,
        )
        c1.finish()
        rec = copy.deepcopy(c1.record)
        rec['sources'].pop('light_triage', None)
        c1.record = rec
        c1.link = {**c1.write(c1.record_path, rec), 'commit': None}
        c1.record_commit = c1.commit()
        c1.link['commit'] = c1.record_commit
        c2 = self.window(root, 'C2', c1, provisional=True, previous_final=True).finish()
        c2.series['last_passed_record'] = dict(w1.passed_ref)
        packet, judged = self.arm(c2, 'C3')
        self.assertFalse(judged['admitted'], judged['reasons'])
        self.assertIn('no light triage witness for C1', packet['calibration_error'])

    def test_f2f_stale_own_final_behind_previous_final_refuses_including_all_pass(self):
        """C1 has passing own final, C2 has failing previous_final; last_passed=C1 (no final_record)."""
        for label, u in (('U3 inconclusive', fixture.REGISTERED), ('all PASS', self.ALL_PASS)):
            with self.subTest(label):
                root = self.root()
                w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
                c1 = self.window(root, 'C1', w1, u=u).finish()
                bad_c1 = fixture.production_desk(
                    fixture.registered(Scenario(root, 'C1', previous=w1), u), synthetic_check=False)
                c1.final_sources = {
                    'pilot': copy.deepcopy(bad_c1.sources['pilot']),
                    'desk': copy.deepcopy(bad_c1.sources['desk']),
                    'exclusions': copy.deepcopy(bad_c1.sources['exclusions']),
                    'unpack_receipt': c1.sources['unpack_receipt'],
                }
                c2 = self.window(root, 'C2', c1, u=u, provisional=True, previous_final=True).finish()
                # Point last_passed_record at C1's OLD own sources (no final_record)!
                c2.series['last_passed_record'] = dict(c1.link)
                packet, judged = self.arm(c2, 'C3')
                self.assert_refused(packet, judged, unbound='previous_final cannot replace an already final record: C1')

    # ------------------------------------------------------------------
    # Forgery 3: Recommitted identical PILOT under a new descriptor
    # ------------------------------------------------------------------
    def test_f3a_recommitted_identical_pilot_new_descriptor_same_window(self):
        """Identical PILOT bytes recommitted at a new path with matching sha256 in the same record."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root))
        write = w1.write

        def move_pilot(path, value):
            if str(path).endswith('/evidence/pilot.json'):
                return write(str(path).replace('/evidence/pilot.json', '/evidence/pilot-recommitted.json'), value)
            return write(path, value)

        w1.write = move_pilot
        packet, judged = self.arm(w1.finish(), 'C1')
        self.assertTrue(judged['admitted'], judged['reasons'])

    def test_f3b_recommitted_identical_pilot_different_window_refuses(self):
        """Identical W1 PILOT bytes recommitted under a new descriptor for C1 refuses."""
        root = self.root()
        w1 = fixture.production_desk(fixture.w1_with_u3(root)).finish()
        c1 = self.window(root, 'C1', w1, u=fixture.REGISTERED)
        c1.sources['pilot'] = copy.deepcopy(w1.sources['pilot'])
        packet, judged = self.arm(c1.finish(), 'C2')
        self.assertFalse(judged['admitted'])

    # ------------------------------------------------------------------
    # Forgery 4: A desk that names a PILOT digest it did not read
    # ------------------------------------------------------------------
    def test_f4a_desk_with_wrong_pilot_sha256_refuses(self):
        """The optional digest must match the exact committed PILOT."""
        w1 = self.w1('inconclusive')
        w1.sources['desk']['pilot_sha256'] = 'f' * 64
        packet, judged = self.arm(w1.finish(), 'C1')
        self.assert_refused(packet, judged, unbound='pilot_sha256 does not match committed PILOT.json')

    def test_f4b_desk_claims_all_true_pass_while_pilot_and_light_say_fail_with_w1_ladder(self):
        """Desk claims v4_tiny/W1_U3=True & pass=True while PILOT/light_triage say U3=fail (+ ladder recorded)."""
        w1 = self.w1('fail')
        w1.sources['desk']['checks']['v4_tiny/W1_U3'] = True
        w1.sources['desk']['pilot_status'] = 'instrument_ok'
        w1.sources['desk']['full_desk_gate']['pass'] = True
        w1.finish()
        w1.next_plan['thermal_policy']['idle_s'] = 450
        w1.next_plan.update(window='C1', role='calibration')
        w1.retarget_next_members()
        w1.series['next_plan'] = w1.write(f'{w1.dir}/series/next_plan.json', w1.next_plan)
        w1.series['escalations'] = [{'window': 'W1', 'next_plan_sha256': w1.series['next_plan']['sha256'],
                                     'ruling_id': 'synthetic-escalation-1'}]
        w1.series['pool_members'] = []
        w1.write(w1.series_path, w1.series)
        w1.series_commit = w1.commit()
        packet = w1.build()
        judged = evaluate(w1, packet)
        self.assertEqual(packet['checks']['thermal_escalation']['status'], 'pass')
        self.assert_refused(packet, judged, unbound='desk.json checks is not the PILOT.json checks')

    # ------------------------------------------------------------------
    # W1 record procedure compatibility check
    # ------------------------------------------------------------------
    def test_w1_record_procedure_omits_light_triage_and_breaks_c1_arm(self):
        """The new template includes the witness and an older W1 record without it refuses."""
        tmpl = builder.template()
        self.assertEqual(tmpl['record']['window'], 'W1')
        self.assertEqual(tmpl['record']['sources']['light_triage'], {'path': 'REPLACE', 'sha256': 'REPLACE'})
        w1 = self.w1('inconclusive', light=False).finish()
        packet, judged = self.arm(w1, 'C1')
        self.assertFalse(judged['admitted'])
        self.assertEqual(packet['checks']['full_desk_gate']['status'], 'fail')
        self.assertIn('no light triage witness for W1', packet['checks']['full_desk_gate']['basis'])
        self.assertIsNone(packet['last_desk_passed_artifact_set_sha256'])

    def test_later_arm_rechecks_the_witness_of_an_older_w1(self):
        for mode, reason in (('agrees', None), ('missing', 'no light triage witness for W1'),
                             ('U4 mismatch', 'U1-U5 statuses differ')):
            with self.subTest(mode=mode):
                w1 = self.w1('pass', light=mode != 'missing')
                if mode == 'U4 mismatch':
                    light = w1.sources['light_triage']['thermal']['model_windows']['tiny/W1']
                    light['U4']['status'] = 'pass'
                w1.finish()
                first_packet, first_arm = self.arm(w1, 'C1')
                c1 = self.window(w1.root, 'C1', w1, u=self.ALL_PASS).finish()
                later_packet, later_arm = self.arm(c1, 'C2')
                self.assertEqual(later_packet['checks']['full_desk_gate']['status'], 'pass')
                if reason is None:
                    self.assertTrue(first_arm['admitted'], first_arm['reasons'])
                    self.assertTrue(later_arm['admitted'], later_arm['reasons'])
                else:
                    self.assert_refused(first_packet, first_arm, unbound=reason)
                    self.assertFalse(later_arm['admitted'], later_arm['reasons'])
                    self.assertIn(reason, later_packet['calibration_error'])

    def test_later_arm_binds_an_r1_last_pass_to_its_pilot(self):
        for mode, reason in (('matching pass', None), ('contradiction', 'desk.json checks'),
                             ('matching failure', 'no passing desk')):
            with self.subTest(mode=mode):
                r1 = Scenario(self.root(), 'R1')
                r1.next_plan.update(window='W1', role='development')
                del r1.thermal['model_windows']  # R1's coverage-only adapter.
                desk, pilot = r1.sources['desk'], r1.sources['pilot']
                pilot['checks'] = dict(desk['checks'])
                if mode != 'matching pass':
                    pilot['status'] = 'instrument_incomplete'
                    pilot['checks']['synthetic_check'] = False
                if mode == 'matching failure':
                    desk.update(pilot_status=pilot['status'], checks=dict(pilot['checks']))
                r1.finish()
                w1 = fixture.production_desk(Scenario(r1.root, 'W1', previous=r1)).finish()
                c1 = self.window(r1.root, 'C1', w1, provisional=True).finish()
                c1.series['last_passed_record'] = dict(r1.link)
                packet, judged = self.arm(c1, 'C2')
                if reason is None:
                    self.assertEqual(packet['checks']['full_desk_gate']['status'], 'deferred')
                    self.assertTrue(judged['admitted'], judged['reasons'])
                else:
                    self.assert_refused(packet, judged, unbound=reason)

    def test_r1_legacy_desk_adapter_is_specific_to_the_first_w1_arm(self):
        r1 = Scenario(self.root(), 'R1')
        r1.sources['pilot']['checks']['synthetic_check'] = False
        r1.finish()
        packet, judged = self.arm(r1, 'C1')
        self.assert_refused(packet, judged, unbound='desk.json checks')

    def test_successor_final_desk_binds_the_committed_pilot_digest(self):
        for matches in (True, False):
            with self.subTest(matches=matches):
                w1 = self.w1().finish()
                c1 = self.window(w1.root, 'C1', w1, provisional=True).finish()
                final = c1.final_sources
                pilot = c1.write(f'{c1.dir}/digest-control/pilot.json', final['pilot'])
                final['desk']['pilot_sha256'] = pilot['sha256'] if matches else 'f' * 64
                c2 = self.window(w1.root, 'C2', c1, provisional=True, previous_final=True).finish()
                c2.series['last_passed_record'] = dict(c1.passed_ref)
                packet, judged = self.arm(c2, 'C3')
                if matches:
                    self.assertEqual(packet['checks']['full_desk_gate']['status'], 'deferred')
                    self.assertTrue(judged['admitted'], judged['reasons'])
                else:
                    self.assert_refused(packet, judged, unbound='pilot_sha256 does not match committed PILOT.json')

    def test_final_desk_field_presence_distinguishes_missing_from_null(self):
        for field in ('members_disclosure_only', 'members_excluded'):
            for mode in ('both absent', 'only desk null', 'only PILOT null'):
                with self.subTest(field=field, mode=mode):
                    w1 = self.w1('pass')
                    w1.sources['desk'].pop(field)
                    w1.sources['pilot'].pop(field)
                    if mode != 'both absent':
                        w1.sources['desk' if mode == 'only desk null' else 'pilot'][field] = None
                    packet, judged = self.arm(w1.finish(), 'C1')
                    if mode == 'both absent':
                        self.assertTrue(judged['admitted'], judged['reasons'])
                    else:
                        self.assert_refused(packet, judged, unbound=f'desk.json {field} is not the PILOT.json')

    def test_zero_capture_light_finality_cannot_be_replaced(self):
        w1 = self.w1().finish()
        c1 = self.window(w1.root, 'C1', w1, provisional=True)
        c1.absent_captures = {m['run_id'] for m in c1.members}
        c1.finish()
        c2 = self.window(w1.root, 'C2', c1, provisional=True, previous_final=True).finish()
        evidence = builder.GitEvidence(w1.root)
        prior = builder.WindowRecord(evidence, c1.record_commit, c1.record_path)
        later = builder.WindowRecord(evidence, c2.record_commit, c2.record_path)
        self.assertTrue(prior.is_final())
        self.assertFalse(prior.has_final_sources())
        with self.assertRaisesRegex(ValueError, 'already final record: C1'):
            prior.bind_final(later)

    def test_all_pass_thermal_requires_the_witness_even_for_fault_tabulation(self):
        for mode in ('absent', 'U5 mismatch', 'missing member', 'dropped code', 'added exclusion'):
            with self.subTest(mode=mode):
                w1 = self.w1('pass', light=mode != 'absent')
                members = w1.thermal['members']
                if mode == 'U5 mismatch':
                    w1.thermal['model_windows']['tiny/W1']['U5']['status'] = 'pass'
                elif mode == 'missing member':
                    w1.sources['light_triage']['thermal']['members'].pop()
                elif mode == 'dropped code':
                    members[0].update(excluded=True, calibration_exclusions=['X1_thermal_fault'])
                    w1.sources['light_triage']['thermal']['members'][0].update(
                        excluded=True, calibration_exclusions=['X1_thermal_fault', 'X6_runtime_failure'])
                elif mode == 'added exclusion':
                    members[0].update(excluded=True, calibration_exclusions=['X1_thermal_fault'])
                w1.finish()
                record = builder.WindowRecord(builder.GitEvidence(w1.root), w1.record_commit, w1.record_path)
                reasons = {'absent': 'no light triage witness', 'U5 mismatch': 'U1-U5 statuses differ',
                           'missing member': 'thermal roster differs',
                           'dropped code': 'drops light triage calibration exclusions'}
                for validate_reports in (True, False):
                    if mode == 'added exclusion':
                        self.assertTrue(record.thermal(validate_reports=validate_reports)['members'][0]['excluded'])
                    else:
                        with self.assertRaisesRegex(ValueError, reasons[mode]):
                            record.thermal(validate_reports=validate_reports)

    def check_current_desk(self, edit, reason=None):
        w1 = self.w1('pass').finish()
        c1 = self.window(w1.root, 'C1', w1, u=self.ALL_PASS)
        edit(c1)
        c1.finish()
        c1.series['last_passed_record'] = dict(w1.passed_ref)
        packet, judged = self.arm(c1, 'C2')
        if reason is None:
            self.assertTrue(judged['admitted'], judged['reasons'])
        else:
            self.assert_refused(packet, judged, unbound=reason)

    def test_current_desk_accepts_a_matching_committed_pilot_digest(self):
        def edit(c1):
            pilot = c1.write(f'{c1.dir}/evidence/pilot.json', c1.sources['pilot'])
            c1.sources['desk']['pilot_sha256'] = pilot['sha256']
        self.check_current_desk(edit)

    def test_current_desk_refuses_an_explicit_null_pilot_digest(self):
        self.check_current_desk(lambda c1: c1.sources['desk'].update(pilot_sha256=None),
                                'pilot_sha256 does not match')

    def test_all_pass_current_desk_checks_must_match_the_pilot(self):
        self.check_current_desk(lambda c1: c1.sources['pilot']['checks'].update(synthetic_check=False),
                                'desk.json checks')

    def test_all_pass_current_desk_status_must_match_the_pilot(self):
        self.check_current_desk(lambda c1: c1.sources['pilot'].update(status='instrument_incomplete'),
                                'desk.json pilot_status')

    def test_all_pass_current_desk_exclusions_must_match_the_pilot(self):
        self.check_current_desk(lambda c1: c1.sources['pilot'].pop('members_excluded'),
                                'desk.json members_excluded')

    def test_all_pass_current_desk_disclosures_must_match_the_pilot(self):
        self.check_current_desk(lambda c1: c1.sources['pilot'].pop('members_disclosure_only'),
                                'desk.json members_disclosure_only')

    def test_all_pass_current_desk_booleans_must_match_the_witnessed_statuses(self):
        def edit(c1):
            # Both check maps say all PASS. The thermal reports agree on a FAIL.
            key = f'{fixture.d_model("C1")}/C1'
            for thermal in (c1.thermal, c1.sources['light_triage']['thermal']):
                thermal['model_windows'][key]['U1']['status'] = 'fail'
        self.check_current_desk(edit, "the desk's U1-U3 checks")


if __name__ == '__main__':
    unittest.main(verbosity=2)
