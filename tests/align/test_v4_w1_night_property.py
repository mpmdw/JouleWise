"""Ruling B's public W1 projection on synthetic nights built by the real writers."""
import ast
import contextlib
from collections import Counter
import copy
from functools import lru_cache
import hashlib
import hmac
import io
from itertools import zip_longest
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from joulewise.align.apple import km003c, thermal_desk
from joulewise.align.apple import v4_desk_seal as seal
from scripts.align_v4_next_arm_packet import number
from tests.align import w1_night_fixture as night
from tests.align import test_v4_neon_arm_root as arm_root
from tests.align.test_attribution import episode, turn
from tests.align.test_thermal_gate import policy
from tests.align.test_v4_next_arm_packet import Scenario

BASE = '73325d5cb'
ROOT = Path(__file__).resolve().parents[2]
SESSION = 'scripts/align_v4_session.py'
GAP_WITHHELD = 'pm_max_gap_s_withheld'
COMMITMENT_KEYS = {'status', 'nonce', 'hmac_sha256'}
DC_KEYS = {'status', 'sealed', 'sealed_hmac_sha256', 'flags'}
THERMAL_CARRIERS = ('desk/PILOT.json', 'triage-record.json', 'thermal/PILOT.json')
MISSING = object()
SEEDS = range(4)


# The carrier table is independent of SEAL's allowlists. A placeholder consumes one exact
# roster key, registered model/window, ordinal, or carve-out code; [] consumes a list index.
JSON_LEAVES = {
    'desk/PILOT.json': """
        .I4_prime.hmac_sha256
        .I4_prime.nonce
        .I4_prime.status
        .carve_out_flag_counts.counts.<carve code>
        .carve_out_flag_counts.members
        .carve_out_flag_counts.over
        .carve_out_flag_counts.rule
        .checks.I1_all_bundles_readable
        .checks.I2_energy_on_every_episode
        .checks.I3_attribution_tiles_episode
        .checks.I4_accounting
        .checks.I4_replay_identity
        .checks.I4_sampler_provenance
        .checks.ac_powermode_members
        .checks.chain_eligibility
        .checks.harvest_exclusions_recorded
        .checks.no_member_exclusions
        .checks.v4_<model/window>_U1
        .checks.v4_<model/window>_U2
        .checks.v4_<model/window>_U3
        .checks.v4_B_bar
        .checks.v4_D_cohort
        .cross_pilot_token_identity
        .cross_pilot_token_identity.hmac_sha256
        .cross_pilot_token_identity.nonce
        .cross_pilot_token_identity.status
        .episode_scope_alternative_eligible_members.hmac_sha256
        .episode_scope_alternative_eligible_members.nonce
        .episode_scope_alternative_eligible_members.status
        .episode_scope_alternative_ineligible_reasons.hmac_sha256
        .episode_scope_alternative_ineligible_reasons.nonce
        .episode_scope_alternative_ineligible_reasons.status
        .exclusions_path
        .extra_checks.balance_check.authority
        .extra_checks.balance_check.hmac_sha256
        .extra_checks.balance_check.nonce
        .extra_checks.balance_check.pooled.members
        .extra_checks.balance_check.pooled.members_without_exposure_or_condition
        .extra_checks.balance_check.status
        .extra_checks.d_member_x2.authority
        .extra_checks.d_member_x2.d_members
        .extra_checks.d_member_x2.g0_timeout_x2_count
        .extra_checks.d_member_x2.members[].g0_outcome
        .extra_checks.d_member_x2.members[].g0_timeout_x2
        .extra_checks.d_member_x2.members[].ordinal
        .extra_checks.d_member_x2.members[].run_id
        .extra_checks.d_member_x2.pool
        .extra_checks.d_member_x2.print_only
        .extra_checks.d_member_x2.read
        .extra_checks.d_member_x2.unread[]
        .extra_checks.d_member_x2.withheld.hmac_sha256
        .extra_checks.d_member_x2.withheld.nonce
        .extra_checks.d_member_x2.withheld.status
        .extra_checks.instrument_ok
        .extra_checks.powermode_mismatches[].expected
        .extra_checks.powermode_mismatches[].observed
        .extra_checks.powermode_mismatches[].run_id
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.B_count
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.assist_count
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.assist_outside_request_count
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.assist_population
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.bar_pass
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.consequence
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.count_population
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.counts_all_members.hmac_sha256
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.counts_all_members.nonce
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.counts_all_members.status
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.status
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.unobserved_count
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.withheld.hmac_sha256
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.withheld.nonce
        .extra_checks.registration_diagnostics.battery_windows.<model/window>.withheld.status
        .extra_checks.registration_diagnostics.d_cohort.instrument_ok
        .extra_checks.registration_diagnostics.d_cohort.withheld.hmac_sha256
        .extra_checks.registration_diagnostics.d_cohort.withheld.nonce
        .extra_checks.registration_diagnostics.d_cohort.withheld.status
        .extra_checks.registration_diagnostics.sentinel.candidates.<ordinal>.admissible
        .extra_checks.registration_diagnostics.sentinel.candidates.<ordinal>.requirements.at_least_three_turns
        .extra_checks.registration_diagnostics.sentinel.candidates.<ordinal>.requirements.completed
        .extra_checks.registration_diagnostics.sentinel.candidates.<ordinal>.requirements.no_x_flags
        .extra_checks.registration_diagnostics.sentinel.ordinal
        .extra_checks.registration_diagnostics.sentinel.withheld.hmac_sha256
        .extra_checks.registration_diagnostics.sentinel.withheld.nonce
        .extra_checks.registration_diagnostics.sentinel.withheld.status
        .extra_checks.registration_diagnostics.withheld.hmac_sha256
        .extra_checks.registration_diagnostics.withheld.nonce
        .extra_checks.registration_diagnostics.withheld.status
        .extra_checks.unlisted_flag_codes.benign_members
        .extra_checks.unlisted_flag_codes.population
        .extra_checks.unlisted_flag_codes.rule
        .extra_checks.unlisted_flag_codes.window_harvest_codes[]
        .extra_checks.unlisted_flag_codes.withheld_codes[]
        .extra_checks.unlisted_flag_codes.withheld_members
        .extra_checks.w1_g1_tripwire.rule
        .extra_checks.w1_g1_tripwire.verdict
        .extra_checks.w1_g1_tripwire.withheld.hmac_sha256
        .extra_checks.w1_g1_tripwire.withheld.nonce
        .extra_checks.w1_g1_tripwire.withheld.status
        .extra_checks.w1_non_benign_tool_path.rule
        .extra_checks.w1_non_benign_tool_path.verdict
        .harvest_flags_status
        .members[].disclosed_exclusion_codes[]
        .members[].excluded
        .members[].exclusion_codes[]
        .members[].ordinal
        .members[].pool_role
        .members[].run_id
        .members[].withheld.hmac_sha256
        .members[].withheld.nonce
        .members[].withheld.status
        .members_disclosure_only[].codes[]
        .members_disclosure_only[].run_id
        .members_excluded[].codes[]
        .members_excluded[].run_id
        .non_claim
        .plan_id
        .raw_within_cell_energy_sd.hmac_sha256
        .raw_within_cell_energy_sd.nonce
        .raw_within_cell_energy_sd.status
        .registered_eligible_members[]
        .release_guard.authority
        .release_guard.digest
        .release_guard.digest_key
        .release_guard.opens
        .release_guard.schema
        .release_guard.scope
        .release_guard.status
        .release_guard.w1_exceptions[]
        .release_guard.w1_withhold_sabotage_gpu_and_outcomes
        .release_guard.window_id
        .release_guard.withheld_pilot
        .release_guard.withheld_pilot_sha256
        .repeat_energy_spread.hmac_sha256
        .repeat_energy_spread.nonce
        .repeat_energy_spread.status
        .repeat_token_identity.hmac_sha256
        .repeat_token_identity.nonce
        .repeat_token_identity.status
        .residual_analysis.hmac_sha256
        .residual_analysis.nonce
        .residual_analysis.status
        .runs_root
        .schema_version
        .session_harvest_flags.flag_codes[]
        .session_harvest_flags.withheld.hmac_sha256
        .session_harvest_flags.withheld.nonce
        .session_harvest_flags.withheld.status
        .session_id
        .status
    """.splitlines(),
    'desk/desk.json': """
        .checks.I1_all_bundles_readable
        .checks.I2_energy_on_every_episode
        .checks.I3_attribution_tiles_episode
        .checks.I4_accounting
        .checks.I4_replay_identity
        .checks.I4_sampler_provenance
        .checks.ac_powermode_members
        .checks.chain_eligibility
        .checks.harvest_exclusions_recorded
        .checks.no_member_exclusions
        .checks.v4_<model/window>_U1
        .checks.v4_<model/window>_U2
        .checks.v4_<model/window>_U3
        .checks.v4_B_bar
        .checks.v4_D_cohort
        .full_desk_gate.charging_only_members_removed[]
        .full_desk_gate.contention_disclosed_members[]
        .full_desk_gate.pass
        .full_desk_gate.rule
        .harvest_argv[]
        .harvest_exit
        .harvest_status
        .members_disclosure_only[].codes[]
        .members_disclosure_only[].run_id
        .members_excluded[].codes[]
        .members_excluded[].run_id
        .non_claim
        .pilot
        .pilot_status
        .plan_id
        .schema_version
    """.splitlines(),
    'triage-record.json': """
        .calibration_row.captured_members
        .calibration_row.eligible_benign.bank
        .calibration_row.eligible_benign.spam
        .calibration_row.status
        .calibration_row.window
        .checks.ac_powermode_members
        .checks.v4_<model/window>_U1
        .checks.v4_<model/window>_U2
        .checks.v4_<model/window>_U3
        .checks.v4_B_bar
        .checks.v4_D_cohort
        .member_eligibility.captured_members
        .member_eligibility.check
        .member_eligibility.eligible[]
        .member_eligibility.members.<member>.captured
        .member_eligibility.members.<member>.eligible
        .member_eligibility.members.<member>.reasons[]
        .member_eligibility.schema
        .member_eligibility.stage
        .member_eligibility.status
        .schema
        .series_desk_row
        .thermal_escalation.check
        .thermal_escalation.checks.v4_<model/window>_U1
        .thermal_escalation.checks.v4_<model/window>_U2
        .thermal_escalation.checks.v4_<model/window>_U3
        .thermal_escalation.escalation_required
        .thermal_escalation.failed_model_windows[]
        .thermal_escalation.models.<model/window>.U1
        .thermal_escalation.models.<model/window>.U2
        .thermal_escalation.models.<model/window>.U3
        .thermal_escalation.non_pass_model_windows[]
        .thermal_escalation.schema
        .thermal_escalation.status
        .window
    """.splitlines(),
    'thermal/PILOT.json': """
        .K_session_read.hmac_sha256
        .K_session_read.nonce
        .K_session_read.status
        .members[].calibration_exclusions[]
        .members[].cohort_identity.execution_policy_sha256
        .members[].cohort_identity.model_revision
        .members[].cohort_identity.model_source
        .members[].cohort_identity.runtime_sha256
        .members[].configuration.deadman_s
        .members[].configuration.max_episode_decode_tokens
        .members[].configuration.max_tokens
        .members[].configuration.max_turns
        .members[].coverage[].verdict
        .members[].excluded
        .members[].gated
        .members[].id
        .members[].model
        .members[].ordinal
        .members[].pm_max_gap_s_withheld.hmac_sha256
        .members[].pm_max_gap_s_withheld.nonce
        .members[].pm_max_gap_s_withheld.status
        .members[].pm_period_s
        .members[].role
        .members[].tokens
        .members[].window
        .members[].withheld.hmac_sha256
        .members[].withheld.nonce
        .members[].withheld.status
        .registration_diagnostics.battery_windows.<model/window>.B_count
        .registration_diagnostics.battery_windows.<model/window>.assist_count
        .registration_diagnostics.battery_windows.<model/window>.assist_outside_request_count
        .registration_diagnostics.battery_windows.<model/window>.assist_population
        .registration_diagnostics.battery_windows.<model/window>.bar_pass
        .registration_diagnostics.battery_windows.<model/window>.consequence
        .registration_diagnostics.battery_windows.<model/window>.count_population
        .registration_diagnostics.battery_windows.<model/window>.counts_all_members.hmac_sha256
        .registration_diagnostics.battery_windows.<model/window>.counts_all_members.nonce
        .registration_diagnostics.battery_windows.<model/window>.counts_all_members.status
        .registration_diagnostics.battery_windows.<model/window>.status
        .registration_diagnostics.battery_windows.<model/window>.unobserved_count
        .registration_diagnostics.battery_windows.<model/window>.withheld.hmac_sha256
        .registration_diagnostics.battery_windows.<model/window>.withheld.nonce
        .registration_diagnostics.battery_windows.<model/window>.withheld.status
        .registration_diagnostics.d_cohort.instrument_ok
        .registration_diagnostics.d_cohort.withheld.hmac_sha256
        .registration_diagnostics.d_cohort.withheld.nonce
        .registration_diagnostics.d_cohort.withheld.status
        .registration_diagnostics.sentinel.candidates.<ordinal>.admissible
        .registration_diagnostics.sentinel.candidates.<ordinal>.requirements.at_least_three_turns
        .registration_diagnostics.sentinel.candidates.<ordinal>.requirements.completed
        .registration_diagnostics.sentinel.candidates.<ordinal>.requirements.no_x_flags
        .registration_diagnostics.sentinel.ordinal
        .registration_diagnostics.sentinel.withheld.hmac_sha256
        .registration_diagnostics.sentinel.withheld.nonce
        .registration_diagnostics.sentinel.withheld.status
        .registration_diagnostics.withheld.hmac_sha256
        .registration_diagnostics.withheld.nonce
        .registration_diagnostics.withheld.status
        .release_guard.authority
        .release_guard.digest
        .release_guard.digest_key
        .release_guard.entry_point
        .release_guard.opens
        .release_guard.schema
        .release_guard.scope
        .release_guard.status
        .release_guard.w1_withhold_sabotage_gpu_and_outcomes
        .release_guard.withheld_markdown
        .release_guard.withheld_pilot
        .release_guard.withheld_pilot_sha256
        .release_guard.withheld_prints
        .schema
        .u3_bar
        .u3_pending
        .unlisted_flag_codes.benign_members
        .unlisted_flag_codes.population
        .unlisted_flag_codes.rule
        .unlisted_flag_codes.withheld_codes[]
        .unlisted_flag_codes.withheld_members
        .w1_non_benign_tool_path.rule
        .w1_non_benign_tool_path.verdict
        .withheld.hmac_sha256
        .withheld.nonce
        .withheld.status
        .wp19
    """.splitlines(),
    'thermal/RL145_PRINTS.json': """
        .authority
        .population
        .print_only
        .residual_bins.hmac_sha256
        .residual_bins.nonce
        .residual_bins.status
        .schema
        .withheld_members.hmac_sha256
        .withheld_members.nonce
        .withheld_members.status
    """.splitlines(),
    'thermal section': """
        .carve_out_flag_counts.counts.<carve code>
        .carve_out_flag_counts.members
        .carve_out_flag_counts.over
        .carve_out_flag_counts.rule
        .deciding_experiment.arm_effect_j
        .deciding_experiment.branch
        .deciding_experiment.ci90_j[]
        .deciding_experiment.d_template_j.X
        .deciding_experiment.d_template_j.Y
        .deciding_experiment.delivery.delivered
        .deciding_experiment.df
        .deciding_experiment.reason
        .deciding_experiment.rule
        .deciding_experiment.turn_tables[].delta_decode_clock_mhz
        .deciding_experiment.turn_tables[].delta_owned_j
        .deciding_experiment.turn_tables[].delta_slow_c
        .deciding_experiment.turn_tables[].template
        .deciding_experiment.turn_tables[].turn
        .deciding_experiment.verdict
        .members[].calibration_exclusions[]
        .members[].cohort_identity.execution_policy_sha256
        .members[].cohort_identity.model_revision
        .members[].cohort_identity.model_source
        .members[].cohort_identity.runtime_sha256
        .members[].compare_reference_id
        .members[].configuration.deadman_s
        .members[].configuration.max_episode_decode_tokens
        .members[].configuration.max_tokens
        .members[].configuration.max_turns
        .members[].coverage[].reasons[]
        .members[].coverage[].verdict
        .members[].excluded
        .members[].flags[]
        .members[].gated
        .members[].id
        .members[].identical_work_group
        .members[].model
        .members[].ordinal
        .members[].pm_max_gap_s
        .members[].pm_max_gap_s_withheld.hmac_sha256
        .members[].pm_max_gap_s_withheld.nonce
        .members[].pm_max_gap_s_withheld.status
        .members[].pm_period_s
        .members[].pool_role
        .members[].replay_of
        .members[].role
        .members[].stage
        .members[].supplemental
        .members[].tokens
        .members[].window
        .members[].withheld.hmac_sha256
        .members[].withheld.nonce
        .members[].withheld.status
        .model_windows.<model/window>.U1.status
        .model_windows.<model/window>.U1.withheld.hmac_sha256
        .model_windows.<model/window>.U1.withheld.nonce
        .model_windows.<model/window>.U1.withheld.status
        .model_windows.<model/window>.U2.g0_slow_range_c
        .model_windows.<model/window>.U2.status
        .model_windows.<model/window>.U3.pairs[].delta_j
        .model_windows.<model/window>.U3.pairs[].exclusion
        .model_windows.<model/window>.U3.pairs[].margin_j
        .model_windows.<model/window>.U3.pairs[].status
        .model_windows.<model/window>.U3.pairs[].token_identical
        .model_windows.<model/window>.U3.status
        .model_windows.<model/window>.U4.reason
        .model_windows.<model/window>.U4.status
        .model_windows.<model/window>.U5.reason
        .model_windows.<model/window>.U5.status
        .model_windows.<model/window>.U6.reason
        .model_windows.<model/window>.U6.status
        .model_windows.<model/window>.consequence
        .model_windows.<model/window>.hardware_control
        .model_windows.<model/window>.monitoring_calibration
        .model_windows.<model/window>.withheld.hmac_sha256
        .model_windows.<model/window>.withheld.nonce
        .model_windows.<model/window>.withheld.status
        .schema
        .tool_call_flags.population
        .tool_call_flags.turn_totals.malformed_json_turns
        .tool_call_flags.turn_totals.malformed_xml_turns
        .tool_call_flags.turn_totals.unsupported_xml_turns
        .tool_call_flags.withheld.hmac_sha256
        .tool_call_flags.withheld.nonce
        .tool_call_flags.withheld.status
        .withheld.hmac_sha256
        .withheld.nonce
        .withheld.status
        _escalation.check
        _escalation.checks.v4_<model/window>_U1
        _escalation.checks.v4_<model/window>_U2
        _escalation.checks.v4_<model/window>_U3
        _escalation.escalation_required
        _escalation.failed_model_windows[]
        _escalation.models.<model/window>.U1
        _escalation.models.<model/window>.U2
        _escalation.models.<model/window>.U3
        _escalation.non_pass_model_windows[]
        _escalation.schema
        _escalation.status
    """.splitlines(),
    'DC section': """
        .detail
        .fit
        .label
        .measurement
        .members.<member>.condition
        .members.<member>.flags[]
        .members.<member>.label
        .members.<member>.print_only
        .members.<member>.sealed
        .members.<member>.sealed_hmac_sha256
        .members.<member>.sealed_nonce
        .members.<member>.sealed_until
        .members.<member>.status
        .print_only
        .residual
        .schema
        .uncertainty
        .withheld.hmac_sha256
        .withheld.nonce
        .withheld.status
    """.splitlines(),
}
JSON_LEAVES = {name: frozenset(line.strip() for line in paths if line.strip()) for name, paths in JSON_LEAVES.items()}


def gap_withheld(row):
    block = row.get(GAP_WITHHELD)
    return ('pm_max_gap_s' not in row and type(block) is dict
            and set(block) == {'status', 'nonce', 'hmac_sha256'}
            and block['status'] == 'withheld_until_series_complete'
            and type(block['nonce']) is str and re.fullmatch(r'[0-9a-f]{32}', block['nonce']) is not None
            and type(block['hmac_sha256']) is str and re.fullmatch(r'[0-9a-f]{64}', block['hmac_sha256']) is not None)


def tabulated(m):
    return (isinstance(m.get('flags'), list) and isinstance(m.get('coverage'), list)
            and isinstance(m.get('calibration_exclusions'), list)
            and (GAP_WITHHELD not in m or gap_withheld(m))
            and bool(m['flags'] or m['calibration_exclusions']
                     or (number(m.get('pm_period_s')) and (number(m.get('pm_max_gap_s')) or gap_withheld(m)))))


def thermal_rows(name, view):
    if name == 'desk/PILOT.json':
        return view['extra_checks']['thermal']['members']
    if name == 'triage-record.json':
        return view['thermal']['members']
    if name == 'thermal/PILOT.json':
        return view['members']
    return ()


def thermal_token_partitions(views):
    """Capture token equality within each carrier before masking its commitments."""
    partitions = {}
    for carrier in THERMAL_CARRIERS:
        by_commitment = {}
        for row in thermal_rows(carrier, json.loads(views[carrier])):
            if row.get('tokens') is not None:
                by_commitment.setdefault(row['tokens'], set()).add(row['id'])
        partitions[carrier] = tuple(sorted(tuple(sorted(ids)) for ids in by_commitment.values()))
    return partitions


def admitted_token_availability(left, right):
    if left.get('tokens', MISSING) is None:
        missing, present = left, right
    else:
        missing, present = right, left
    return (missing.get('tokens', MISSING) is None and present.get('tokens') == 'hmac:<COMMITMENT>'
            and bool(missing.get('calibration_exclusions'))
            and any(left.get(key, []) != right.get(key, []) for key in ('flags', 'calibration_exclusions')))


def without_token_member(partition, member):
    return tuple(sorted(remaining for group in partition
                        if (remaining := tuple(rid for rid in group if rid != member))))


def project(row, scope='W1'):
    return seal.seal_extra({'thermal': {'members': [row]}}, [], scope)['thermal']['members'][0]


def git_show(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT, text=True)


def baseline_print_function():
    tree = ast.parse(git_show(SESSION))
    tree.body = [next(node for node in tree.body if getattr(node, 'name', None) == 'powermode_desk_check')]
    namespace = dict(vars(night.session))
    exec(compile(tree, f'{BASE}:{SESSION}', 'exec'), namespace)
    return namespace['powermode_desk_check']


@contextlib.contextmanager
def baseline_seal():
    """Use the pinned SEAL on synthetic fixtures without a second checkout."""
    path = 'joulewise/align/apple/v4_desk_seal.py'
    with patch.dict(vars(seal)), patch.object(night.session, 'powermode_desk_check', baseline_print_function()):
        exec(compile(git_show(path), f'{BASE}:{path}', 'exec'), vars(seal))
        yield


def packet_checks(where, row):
    where.mkdir()
    scenario = Scenario(where)
    member = scenario.thermal['members'][0]
    member.update(row, id=member['id'])
    for key in ('pm_max_gap_s', 'pm_period_s', 'coverage'):
        if key not in row:
            member.pop(key, None)
    return scenario.finish().build()['checks']


@lru_cache(maxsize=1)
def bound_faults_code():
    tree = ast.parse((ROOT / 'scripts/align_v4_next_arm_packet.py').read_text())
    faults = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == 'faults')
    return compile(ast.Module(body=[faults], type_ignores=[]), 'bound packet faults', 'exec')


def bound_faults(row):
    # Execute the bound predicate with the real packet's thermal input replaced by one row.
    previous = SimpleNamespace(thermal=lambda **_: {'members': [row]})
    from scripts.align_v4_next_arm_packet import require
    ns = {'previous': previous, 'number': number, 'require': require}
    exec(bound_faults_code(), ns)
    try:
        ns['faults']()
    except ValueError as exc:
        assert str(exc) == 'capture coverage or X1-X8 tabulation missing'
        return False
    return True


class GapRuleTests(unittest.TestCase):
    def test_g1_dict_gap_inclusive_bound(self):
        for period, bound in ((.1, 1), (.25, 1.25), (1., 5)):
            for condition in ('benign', 'sabotage'):
                with self.subTest(period=period, condition=condition):
                    row = {'condition': condition, 'pm_period_s': period}
                    for below in (math.nextafter(bound, -math.inf), bound):
                        shown = project(dict(row, pm_max_gap_s=below))
                        self.assertEqual(shown.get('pm_max_gap_s'), below)
                        self.assertNotIn(GAP_WITHHELD, shown)
                    above = project(dict(row, pm_max_gap_s=math.nextafter(bound, math.inf)))
                    self.assertTrue(gap_withheld(above))

    def test_g1_real_member_and_u1_boundary(self):
        hardware = {'thermal': {'policy': policy(), 'intervals': []}}
        ep = episode(turns=(turn(start=2 * night.NS, first=3 * night.NS),), hardware=hardware)
        rows = []
        for gap_ns in (night.NS, night.NS + 1):
            journal = [{'monotonic_ns': ns * night.NS, 'kind': 'sample',
                        'finished': {'monotonic_after_ns': ns * night.NS + 1},
                        'sensors': {'Tfak': 40., 'Tslw': 40.}, 'status': {'os_level': 0}} for ns in range(11)]
            row = thermal_desk.member_record(
                ep, journal, os_readings=[(0, 0), (ep.end_ns, 0)], registered_os_readings=[(0, 0)],
                pm_samples=[{'start_ns': gap_ns, 'end_ns': ep.end_ns, 'state': 'Nominal'}],
                pm_period_s=.1, source='mock', channel='package')
            rows.append(row)
        self.assertEqual({k for k in rows[0] if rows[0][k] != rows[1][k]}, {'pm_max_gap_s'})
        self.assertEqual(rows[0]['pm_max_gap_s'], 1.)
        self.assertEqual(rows[1]['pm_max_gap_s'], 1.000000001)
        self.assertNotEqual(thermal_desk.acceptance(rows[:1])['U1']['status'], 'fail')
        self.assertEqual(thermal_desk.acceptance(rows[1:])['U1']['status'], 'fail')
        self.assertEqual(project(rows[0])['pm_max_gap_s'], 1.)
        self.assertTrue(gap_withheld(project(rows[1])))

    def test_g2_gap_commitment_is_keyed_nonced_and_in_row_commitment(self):
        key = b'W1 test key'
        gap = 1.000000001
        with seal.keyed(key):
            views = [project({'id': rid, 'pm_period_s': .1, 'pm_max_gap_s': gap}) for rid in ('one', 'two')]
        for row in views:
            self.assertTrue(gap_withheld(row))
            for commitment, value in ((row[GAP_WITHHELD], gap), (row['withheld'], {'pm_max_gap_s': gap})):
                self.assertEqual(set(commitment), COMMITMENT_KEYS)
                message = json.dumps({'nonce': commitment['nonce'], 'value': value},
                                     sort_keys=True, separators=(',', ':')).encode()
                self.assertEqual(commitment['hmac_sha256'], hmac.new(key, message, hashlib.sha256).hexdigest())
        for name in ('nonce', 'hmac_sha256'):
            self.assertNotEqual(views[0][GAP_WITHHELD][name], views[1][GAP_WITHHELD][name])

    def test_g2_nonfinite_or_missing_measurement(self):
        for value in (None, '1.1', True):
            with self.subTest(value=value):
                shown = project({'pm_period_s': .1, 'pm_max_gap_s': value})
                self.assertNotIn('pm_max_gap_s', shown)
                self.assertNotIn(GAP_WITHHELD, shown)
        for period in (None, '0.1', True):
            self.assertTrue(gap_withheld(project({'pm_period_s': period, 'pm_max_gap_s': 1.})))
        missing = project({'pm_period_s': .1})
        self.assertNotIn('pm_max_gap_s', missing)
        self.assertNotIn(GAP_WITHHELD, missing)

    def test_g3_c_and_t_keep_over_bound_gap(self):
        for scope in ('C', 'T'):
            with self.subTest(scope=scope):
                row = project({'pm_period_s': 1., 'pm_max_gap_s': 6.}, scope)
                self.assertEqual(row.get('pm_max_gap_s'), 6.)
                self.assertNotIn(GAP_WITHHELD, row)

    def test_g4_only_capture_faults_changes_without_flag_or_exclusion(self):
        with tempfile.TemporaryDirectory() as tmp:
            for index, fault in enumerate(({}, {'flags': ['thermal.state_unobserved']},
                                           {'calibration_exclusions': ['member.runtime_failure']})):
                with self.subTest(fault=fault):
                    rows = [project({'pm_period_s': .1, 'pm_max_gap_s': gap, 'flags': [], 'coverage': [],
                                     'calibration_exclusions': [], **fault}) for gap in (1., 1.000000001)]
                    self.assertEqual([r['flags'] for r in rows], [fault.get('flags', [])] * 2)
                    self.assertEqual([r['calibration_exclusions'] for r in rows],
                                     [fault.get('calibration_exclusions', [])] * 2)
                    self.assertTrue(all(tabulated(r) for r in rows))
                    if not fault:
                        stripped = dict(rows[1])
                        del stripped[GAP_WITHHELD]
                        self.assertFalse(tabulated(stripped))
                    checks = [packet_checks(Path(tmp) / f'{index}-{variant}', row)
                              for variant, row in enumerate(rows)]
                    self.assertEqual(checks[0]['capture_faults']['status'], 'pass')
                    if fault:
                        self.assertEqual(checks[1]['capture_faults']['status'], 'pass')
                    else:
                        capture = checks[1]['capture_faults']
                        self.assertEqual((capture['status'], capture['basis']),
                                         ('fail', 'capture coverage or X1-X8 tabulation missing'))
                    self.assertEqual(*[{k: (v['status'], v['basis']) for k, v in c.items() if k != 'capture_faults'}
                                       for c in checks])


class W1ArmWithoutDeskTests(arm_root.ArmRootTests):
    def setUp(self):
        super().setUp()
        for name in ('powermode_desk_check', 'desk'):
            self.enterContext(patch.object(night.session, name, side_effect=AssertionError(name)))


class W1PrintSiteTests(unittest.TestCase):
    def test_g7_dc_display_projects_w1_independent_of_training_members_and_switch(self):
        dc = km003c.unavailable_report([{'run_id': 'one'}], 'meter.member_unreadable:SyntheticError')
        dc['members']['one']['flags'].append('meter.battery_activity')
        before = copy.deepcopy(dc)
        for scope in (None, 'C', 'T'):
            self.assertIs(seal.dc_display(dc, [], scope), dc)
        with patch.object(seal, 'W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES', False):
            row = seal.dc_display(dc, [], 'W1')['members']['one']
        self.assertEqual(set(row) & (DC_KEYS | {'dc_in_energy_j'}), DC_KEYS)
        self.assertTrue(row['sealed'])
        self.assertEqual(row['flags'], ['meter.member_unreadable'])
        self.assertEqual(dc, before)
        empty = {'members': {}, 'models': [{'diagnostic': 'synthetic field'}]}
        shown = seal.dc_display(empty, [], 'W1')
        self.assertEqual(shown['members'], {})
        self.assertIn('withheld', shown)
        self.assertNotIn('models', shown)

    def test_g7_c_t_and_released_w1_print_site_matches_baseline(self):
        def run(built, scope):
            state = json.loads((built.sroot / 'session.json').read_text())
            out = io.StringIO()
            with night.registration_seams(), night.deterministic_commitments(), \
                    patch.object(seal, 'sealed_scope', return_value=scope), contextlib.redirect_stdout(out):
                _, report = night.session.powermode_desk_check(
                    state=state, members=[], runs_root=built.runs, kit_path=night.kit.KIT)
            raw = {'output': out.getvalue(), 'meter': json.dumps(report['km003c'], sort_keys=True)}
            return night.normalized(built, raw)

        with tempfile.TemporaryDirectory() as tmp:
            built = night.build_night(Path(tmp) / 'night', night.gate_pair('continuous')[0])
            for scope in ('C', 'T', None):
                with self.subTest(scope=scope):
                    with baseline_seal():
                        before = run(built, scope)
                    self.assertEqual(run(built, scope), before)


class W1TokenRecordTests(unittest.TestCase):
    def test_g10_token_record_and_packet_eligibility(self):
        key = b'synthetic token comparison'
        tokens = [[1, 2, 3]]
        expected = 'hmac:' + hmac.new(key, b'[[1,2,3]]', hashlib.sha256).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, seal.keyed(key):
            for scope in ('W1', 'C'):
                for excluded in (False, True):
                    for masked in (False, True):
                        with self.subTest(scope=scope, excluded=excluded, masked=masked):
                            where = Path(tmp) / f'{scope}-{excluded}-{masked}'
                            where.mkdir()
                            scenario = Scenario(where)
                            members = scenario.thermal['members']
                            members[0]['tokens'] = None
                            if excluded:
                                for member in members[:2]:
                                    member['identical_work_group'] = 'synthetic comparison'
                                members[0].update(excluded=True, calibration_exclusions=['member.runtime_failure'])
                                scenario.thermal['model_windows']['tiny/W1']['U3']['pairs'] = [
                                    {'status': 'inconclusive', 'token_identical': None}]
                            members[1]['tokens'] = tokens
                            members[:] = [seal._seal_thermal_member(row, w1=scope == 'W1') for row in members]
                            self.assertIsNone(members[0]['tokens'])
                            self.assertEqual(members[1]['tokens'], expected)
                            if masked:
                                # Counterfactual: this is what replacing a missing record with a mask would change.
                                members[0]['tokens'] = 'hmac:' + seal.keyed_digest(None)
                            check = scenario.finish().build()['checks']['member_eligibility']
                            self.assertEqual(check['status'], 'pass' if excluded != masked else 'fail')
                            if check['status'] == 'fail':
                                reason = 'identity X5/U3 pair unresolved' if excluded else 'identity X5 unresolved'
                                self.assertEqual(check['basis'], reason)

    def test_only_benign_w1_members_keep_writer_fields(self):
        for scope in ('W1', 'C', 'T'):
            for condition in ('benign', 'sabotage'):
                with self.subTest(scope=scope, condition=condition):
                    writer = {'run_id': 'one', 'condition': condition}
                    plan = [dict(writer, pool_role='calibration', ordinal=1)]
                    row, = seal.seal_pilot({'members': [writer]}, plan, scope)['members']
                    if scope == 'W1' and condition == 'benign':
                        self.assertNotIn('pool_role', row)
                        self.assertNotIn('ordinal', row)
                    else:
                        self.assertEqual(row.get('pool_role'), 'calibration')
                        self.assertEqual(row.get('ordinal'), 1)

    def test_token_differences_require_local_codes_and_one_changed_member(self):
        token = 'hmac:<COMMITMENT>'
        fault = 'member.runtime_failure'
        ordinary = {'tokens': token, 'flags': [], 'calibration_exclusions': []}
        excluded = dict(ordinary, calibration_exclusions=[fault])
        missing = dict(excluded, tokens=None, flags=[fault])
        self.assertTrue(admitted_token_availability(ordinary, missing))
        self.assertTrue(admitted_token_availability(missing, ordinary))
        self.assertFalse(admitted_token_availability(ordinary, dict(missing, calibration_exclusions=[])))
        self.assertFalse(admitted_token_availability(excluded, dict(excluded, tokens=None)))
        self.assertFalse(admitted_token_availability(ordinary, dict(missing, tokens='absent')))

        # Even if the mask makes the views identical, compare the captured equality groups.
        thermal = {'members': [], 'model_windows': {}, 'registration_diagnostics': {}}
        view = {'desk.stdout': '', 'thermal/PILOT.json': json.dumps(thermal),
                'desk/PILOT.json': json.dumps({'members': [], 'extra_checks': {
                    'thermal': thermal, 'registration_diagnostics': {}}})}
        before = dict.fromkeys(THERMAL_CARRIERS, (('one', 'two', 'three'),))
        after = {**before, 'desk/PILOT.json': (('one',), ('two', 'three'))}
        for changed, expected in ((None, 'OPEN'), ('one', 'F2'), ('two', 'OPEN')):
            with self.subTest(changed=changed):
                differences = classify_pair(view, view, (before, after), token_member=changed)
                self.assertEqual([(carrier, kind) for carrier, _, _, _, kind in differences],
                                 [('desk/PILOT.json', expected)])


# Neon round 4, attack_r4_7_edge_cases.py
# SHA-256 33f700636847008f3d507c8018322ab0c2828c7499457bcfe12ac6cbf1483b08
def build_7c_zero_duration_sealed(root: Path, plan: dict):
    """Neon's malformed zero-duration synthetic episode compared with a normal run."""
    built = night.build_night(root, plan)
    if plan.get('zero_sealed'):
        ep_path = built.runs / 'synthetic-e11/outputs/align_episode.json'
        ep = json.loads(ep_path.read_text())
        ep['end_ns'] = ep['start_ns']
        ep['turns'] = []
        ep_path.write_text(json.dumps(ep, indent=2, sort_keys=True) + '\n')
        (built.runs / 'synthetic-e11/outputs/align_turns.jsonl').write_text('')
    return built


# Plain carriers add these fixed formats to the closed JSON leaf table.
CHECK_NAMES = {p.rsplit('.', 1)[-1] for p in JSON_LEAVES['desk/desk.json'] if p.startswith('.checks.')}
FIT_FLAGS = (r'SECONDARY / not yet registered window fit flags \(RL-163 section 3\): '
             r'[a-z][a-z0-9_.]*(?:, [a-z][a-z0-9_.]*)*')
MARKER = r'unreadable [A-Za-z]+ \(message withheld_until_series_complete\)'
PLAIN_LINES = (
    FIT_FLAGS,
    r'balance \(R22-3\): withheld_until_series_complete hmac_sha256=<COMMITMENT> members=\d+ \(print only\)',
    r'W1 D G1 timeout tripwire \(RL-149 section 1\.5\): (within|to the research lead|unobserved)',
    r'W1 non-benign tool path \(RL-152 section 3\.4\): (within|to the research lead|unobserved)',
    r'W1 unlisted flag codes \(RL-152 section 3\.4\): benign members \d+; withheld members: [a-z0-9_.:,; =-]+',
    r'pilot_report: <OUTPUT>/PILOT\.json',
    r'pilot_status: instrument_(ok|incomplete)',
    r'model\.identity_mismatch: under NON_CLAIM_FILE_IDENTITIES_ONLY pins the runtime identity is unsealed '
    r'\(null\); this is expected and is not a claim identity pass\.',
    r'harvest_exit: (None|\d+)',
    r'harvest_status: (not_run|ok|program_fault|members_excluded|exclusions_unavailable)',
    r'full_desk_gate: (pass|fail)',
)
MARKDOWN_LINES = (
    r'# ALIGN v4 thermal desk \(release guard: withheld_until_series_complete\)',
    r'## Battery window consequences',
    r'Member energy, gates, tokens and tool tables are withheld until series_complete '
    r'\(archive/withheld/PILOT\.full\.json\)\.',
    r'Deciding contrast: (INCONCLUSIVE|T CONFIRMED|T REJECTED) \(printed as registered; RL-149 section 3\)\.',
    r'\| Model/window \| U1 \| U2 \| U3 \| U4 \| U5 \| U6 \|',
    r'\| Member \| Excluded \| Exclusion codes \|',
    r'\| Model/window \| B \| Missing \| Assist \| Verdict \| Consequence \|',
    r'\|[ |:-]+\|',
    r'\| <model/window> \| (?:pass|fail|inconclusive)(?: \| (?:pass|fail|inconclusive)){5} \|',
    r'\| <model/window> \| \d+ \| \d+ \| \d+ \| [a-z_]+ \| [A-Za-z0-9 ,;.-]+ \|',
    r'\| <member> \| (?:True|False) \| [a-zA-Z0-9_. ,:-]* \|',
)
ALLOWED_FLOAT = re.compile(
    r'.*\.members\[\]\.(pm_period_s|pm_max_gap_s)$'
    r'|.*\.model_windows\.<model/window>\.(U2\.g0_slow_range_c|U3\.pairs\[\]\.(delta_j|margin_j))$'
    r'|.*\.deciding_experiment\..+')
THERMAL_ROW = r'(?:\.extra_checks\.thermal|\.thermal)?\.members\[\]'
THERMAL_WINDOW = r'(?:\.extra_checks\.thermal|\.thermal)?\.model_windows\.<model/window>'
TRIAGE_CARRIERS = {'triage-record.json', 'triage.stdout'}
# Exact set of named differences the gate must review. A7c changes duration to test readability.
OPEN_DIFFERENCES = frozenset({
    ('A7c', 'desk/PILOT.json', 'thermal token partition'),
    ('A7c', 'triage-record.json', 'thermal token partition'),
    ('A7c', 'thermal/PILOT.json', 'thermal token partition'),
})
DC_LINE_LEAVES = {'.flags[]', '.status', '.sealed', '.sealed_hmac_sha256'}
LINE_COMMITS = {'.hmac_sha256', '.status', '.nonce'}


def public_paths(view):
    pilot = json.loads(view['desk/PILOT.json'])
    thermal = json.loads(view['thermal/PILOT.json'])
    ids = {r['run_id'] for r in pilot['members']}
    extra = pilot['extra_checks']
    windows = set(thermal['model_windows']) | set(extra['thermal']['model_windows'])
    for report in (extra, thermal):
        windows.update((report['registration_diagnostics'].get('battery_windows') or {}).keys())
    return ids, windows


def normalize_path(path, ids, windows):
    result = re.sub(r'\[\d+\]', '[]', path)
    for name in sorted(ids, key=len, reverse=True):
        result = re.sub(rf'\.{re.escape(name)}(?=\.|$)', '.<member>', result)
    for name in sorted(windows, key=len, reverse=True):
        result = result.replace('.' + name, '.<model/window>').replace('.v4_' + name + '_', '.v4_<model/window>_')
    result = re.sub(r'\.sentinel\.candidates\.(5|18)\.', '.sentinel.candidates.<ordinal>.', result)
    for code in ('episode.deadman', 'thermal.gate_timeout', 'thermal.hold_timeout', 'episode.decode_budget',
                 'turn_token_budget_reached', 'turn_budget_reached', 'episode.turn_token_budget_reached',
                 'episode.max_turns', 'episode.time_guard', 'reasoning_censored_at_token_limit',
                 'calibration_censored_at_ceiling'):
        result = result.replace('.carve_out_flag_counts.counts.' + code,
                                '.carve_out_flag_counts.counts.<carve code>')
    return result


def allowed_paths(name):
    paths = JSON_LEAVES[name]
    if name == 'desk/PILOT.json':
        return paths | {'.extra_checks.thermal' + p for p in JSON_LEAVES['thermal section']} | {
            '.extra_checks.km003c' + p for p in JSON_LEAVES['DC section']}
    if name == 'triage-record.json':
        return paths | {'.thermal' + p for p in JSON_LEAVES['thermal section']} | {
            '.km003c' + p for p in JSON_LEAVES['DC section']}
    if name == 'thermal/PILOT.json':
        return paths | JSON_LEAVES['thermal section']
    return paths


def split_dc(stream):
    return [(line.partition(' ' + km003c.LABEL + ': ')[0], json.loads(line.split(' ' + km003c.LABEL + ': ', 1)[1]))
            for line in stream.splitlines() if ' ' + km003c.LABEL + ': ' in line]


def public_lines(carrier, text):
    """Identify lines by their prefix, preserving a member's marker and JSON independently."""
    lines, counts = {}, Counter()
    for line in text.splitlines():
        if not line:
            continue
        key, sep, value = line.partition(': ')
        if carrier == 'thermal/THERMAL.md' and line.startswith('| '):
            cells = [cell.strip() for cell in line.strip('|').split('|')]
            key = f'| {cells[0]} | ({len(cells)} columns)'
        elif not sep or carrier in ('desk.stderr', 'thermal.stderr'):
            key = 'line'
        lines[key, counts[key]] = line
        counts[key] += 1
    return lines


def text_class(carrier, key, left, right):
    if carrier in ('desk.stdout', 'triage.stderr'):
        if key.startswith('W1 D G1 timeout tripwire ('):
            return 'A'
        if key.startswith(('W1 unlisted flag codes (', 'W1 non-benign tool path (',
                           'session harvest_flags', km003c.LABEL + ' window fit flags (')):
            return 'B'
        if left and right and split_dc(left) and split_dc(right):
            a, b = (split_dc(line)[0] for line in (left, right))
            stable = [{k: v for k, v in row.items() if k not in ('flags', 'status')} for _, row in (a, b)]
            return 'B' if a[0] == b[0] and stable[0] == stable[1] else 'OPEN'
        if key == 'I1_all_bundles_readable' and carrier == 'desk.stdout':
            return 'D'
        if key in ('pilot_status', 'full_desk_gate') or key in CHECK_NAMES:
            return 'E'
        if key.startswith('v4_') and re.search(r'_U[1-6]$', key):
            return 'E'
    if carrier == 'thermal.stdout' and key.startswith(('W1 unlisted flag codes (', 'W1 non-benign tool path (')):
        return 'B'
    if carrier == 'thermal/THERMAL.md' and key == 'Deciding contrast':
        return 'A'
    return 'OPEN'


def json_class(carrier, path, gap_switch, *, coverage_span_changed=False):
    thermal_prefix = {'desk/PILOT.json': '.extra_checks.thermal.', 'triage-record.json': '.thermal.',
                      'thermal/PILOT.json': '.'}.get(carrier)
    if thermal_prefix and path.startswith(thermal_prefix):
        if re.fullmatch(THERMAL_WINDOW + r'\.(?:U[1-6]\.status|U[4-6]\.reason|U2\.g0_slow_range_c|'
                        r'U3\.pairs\[\]\.(?:status|exclusion|token_identical|delta_j|margin_j)|'
                        r'hardware_control|monitoring_calibration|consequence)', path):
            return 'A'
        if re.match(r'(?:\.extra_checks\.thermal|\.thermal)?\.deciding_experiment\.', path):
            return 'A'
        if re.fullmatch(THERMAL_ROW + r'\.(?:flags\[\]|calibration_exclusions\[\]|coverage(?:\.length|'
                        r'\[\]\.verdict|\[\]\.reasons\[\]))', path):
            return 'B'
        if coverage_span_changed and re.fullmatch(THERMAL_ROW + r'\.coverage\[\]\.reasons', path):
            return 'B'
        if gap_switch and re.fullmatch(THERMAL_ROW + r'\.(?:pm_max_gap_s|pm_max_gap_s_withheld\.[^.]+)', path):
            return 'C'
        if re.fullmatch(THERMAL_ROW + r'\.excluded', path):
            return 'E'
    if re.fullmatch(r'(?:\.extra_checks)?\.w1_g1_tripwire\.verdict', path):
        return 'A'
    if re.fullmatch(r'(?:\.extra_checks)?\.(?:unlisted_flag_codes\.(?:benign_members|withheld_members|'
                    r'withheld_codes\[\]|window_harvest_codes\[\])|w1_non_benign_tool_path\.verdict)', path):
        return 'B'
    if (re.fullmatch(r'(?:\.extra_checks)?\.km003c\.members\.<member>\.(?:flags\[\]|status)', path)
            or path == '.session_harvest_flags.flag_codes[]'
            or re.fullmatch(r'.*\.carve_out_flag_counts\.counts\.<carve code>', path)):
        return 'B'
    if carrier in ('desk/PILOT.json', 'desk/desk.json') and path == '.checks.I1_all_bundles_readable':
        return 'D'
    if carrier in {'desk/PILOT.json', 'desk/desk.json'} | TRIAGE_CARRIERS:
        if path.startswith('.checks.') or path in ('.status', '.pilot_status', '.full_desk_gate.pass'):
            return 'E'
    if carrier in TRIAGE_CARRIERS and (path.startswith('.thermal_escalation.') or
            re.fullmatch(r'\.member_eligibility\.(?:eligible\[\]|members\.<member>\.(?:eligible|reasons\[\]))', path)):
        return 'E'
    return 'OPEN'


def marker_and_payload(line):
    prefix, _, payload = (line or '').partition(': ')
    match = re.match(MARKER + ' ', payload)
    return prefix, match[0].strip() if match else '', payload[match.end():] if match else payload


def json_differences(left, right, path=''):
    """Compare JSON values, including absent keys and empty containers."""
    if type(left) is type(right):
        if isinstance(left, dict):
            for key in sorted(left.keys() | right.keys()):
                yield from json_differences(left.get(key, MISSING), right.get(key, MISSING), f'{path}.{key}')
        elif isinstance(left, list):
            for index, (a, b) in enumerate(zip_longest(left, right, fillvalue=MISSING)):
                yield from json_differences(a, b, f'{path}[{index}]')
        elif left != right:
            yield path, left, right
    elif left is MISSING or right is MISSING:
        present = right if left is MISSING else left
        if isinstance(present, (dict, list)) and present:
            empty = type(present)()
            yield from json_differences(empty if left is MISSING else left,
                                        empty if right is MISSING else right, path)
        else:
            yield path, left, right
    else:
        yield path, left, right


def classify_pair(left, right, partitions, *, token_member=None):
    ids, windows = public_paths(left)
    other_ids, other_windows = public_paths(right)
    ids, windows = ids | other_ids, windows | other_windows
    marker_sets = [{rid for line in view['desk.stdout'].splitlines()
                    if (rid := marker_and_payload(line)[0]) in ids and marker_and_payload(line)[1]}
                   for view in (left, right)]
    marker_changed = marker_sets[0] != marker_sets[1]
    results, thermal_changes = [], set()
    def record(carrier, path, a, b, label):
        if type(a) is not type(b) or a != b:
            results.append((carrier, path, '<absent>' if a is MISSING else a,
                            '<absent>' if b is MISSING else b, label))
    for carrier in THERMAL_CARRIERS:
        a, b = (partition[carrier] for partition in partitions)
        allowed = (token_member is not None
                   and without_token_member(a, token_member) == without_token_member(b, token_member))
        record(carrier, 'thermal token partition', a, b, 'F2' if allowed else 'OPEN')
    for carrier in sorted(set(left) | set(right)):
        a, b = left.get(carrier), right.get(carrier)
        if a == b or carrier == 'thermal.stderr':
            continue
        if carrier == 'triage.stdout':
            lines = [len(text.splitlines()) for text in (a, b)]
            if lines != [1, 1]:
                results.append((carrier, 'JSON line count', *lines, 'OPEN'))
                continue
        if carrier.endswith('.json') or carrier == 'triage.stdout':
            da, db = json.loads(a), json.loads(b)
            thermal_a, thermal_b = (list(thermal_rows(carrier, obj)) for obj in (da, db))
            gap_swaps = set()
            coverage_sizes = {}
            if thermal_a and thermal_b:
                for index, (m, n) in enumerate(zip(thermal_a, thermal_b)):
                    assert m['id'] == n['id']
                    if 'coverage' in m and 'coverage' in n:
                        coverage_sizes[index] = (len(m['coverage']), len(n['coverage']))
                    if (('pm_max_gap_s' in m and GAP_WITHHELD in n and 'pm_max_gap_s' not in n and GAP_WITHHELD not in m)
                            or ('pm_max_gap_s' in n and GAP_WITHHELD in m and 'pm_max_gap_s' not in m and GAP_WITHHELD not in n)):
                        gap_swaps.add(index)
            for path, first, second in json_differences(da, db):
                normalized = normalize_path(path, ids, windows)
                member = re.fullmatch(r'(?:\.extra_checks\.thermal|\.thermal)?\.members\[(\d+)\](.*)', path)
                index = int(member[1]) if member else None
                span = re.search(r'\.coverage\[(\d+)\]\.reasons$', path)
                coverage_span_changed = False
                if span and index in coverage_sizes:
                    left_size, right_size = coverage_sizes[index]
                    position = int(span[1])
                    # Class B admits adding or removing an entire coverage span.
                    coverage_span_changed = (
                        (first is MISSING and second == [] and left_size <= position < right_size)
                        or (first == [] and second is MISSING and right_size <= position < left_size))
                label = json_class(carrier, normalized, index in gap_swaps, coverage_span_changed=coverage_span_changed)
                if (carrier in THERMAL_CARRIERS and member and member[2] == '.tokens'
                        and index < min(len(thermal_a), len(thermal_b))
                        and admitted_token_availability(thermal_a[index], thermal_b[index])):
                    label = 'F1'
                if label == 'B' and '.km003c.members.' in path:
                    dc = re.fullmatch(r'(?:\.extra_checks)?\.km003c\.members\.(.+)\.(?:flags\[\d+\]|status)', path)
                    rows = [(obj.get('extra_checks', obj).get('km003c') or {}).get('members', {}).get(dc[1], {})
                            for obj in (da, db)]
                    stable = [{k: v for k, v in row.items() if k not in ('flags', 'status')} for row in rows]
                    if stable[0] != stable[1]:
                        label = 'OPEN'
                if label == 'D' and not marker_changed:
                    label = 'OPEN'
                if carrier == 'thermal/PILOT.json' and label != 'OPEN':
                    if index is not None and index < len(thermal_a):
                        thermal_changes.add(thermal_a[index]['id'])
                    if path.startswith('.model_windows.'):
                        thermal_changes.update(w for w in windows if path.startswith(f'.model_windows.{w}.'))
                record(carrier, normalized, first, second, label)
            for i, sizes in coverage_sizes.items():
                if sizes[0] != sizes[1]:
                    record(carrier, '.members[].coverage.length', *sizes, 'B')
                    if carrier == 'thermal/PILOT.json':
                        thermal_changes.add(thermal_a[i]['id'])
            continue
        pa, pb = public_lines(carrier, a), public_lines(carrier, b)
        common = pa.keys() & pb.keys()
        first_order = [key for key in pa if key in common]
        second_order = [key for key in pb if key in common]
        record(carrier, 'line order', first_order, second_order, 'OPEN')
        for key, index in sorted(pa.keys() | pb.keys()):
            first, second = pa.get((key, index)), pb.get((key, index))
            if first == second:
                continue
            if carrier == 'desk.stdout' and key in ids and first and second:
                _, marker_a, payload_a = marker_and_payload(first)
                _, marker_b, payload_b = marker_and_payload(second)
                record(carrier, '<member>: unreadable marker', marker_a, marker_b, 'D')
                record(carrier, '<member>: JSON', json.loads(payload_a), json.loads(payload_b), 'OPEN')
                continue
            normalized = key
            for rid in ids:
                normalized = re.sub(rf'(?<![\w-]){re.escape(rid)}(?![\w-])', '<member>', normalized)
            for window in windows:
                normalized = normalized.replace(window, '<model/window>')
            label = text_class(carrier, normalized, first, second)
            if carrier == 'thermal/THERMAL.md':
                match = re.fullmatch(r'\| (.+) \| \((3|7) columns\)', key)
                if match and match[1] in thermal_changes:
                    label = 'E'
            if label == 'D' and not marker_changed:
                label = 'OPEN'
            record(carrier, normalized, first, second, label)
    has_input = any(label in 'ABCD' for *_, label in results)
    return [(carrier, path, a, b, 'OPEN' if label == 'E' and not has_input else label)
            for carrier, path, a, b, label in results]


def capture_public(built, *, baseline=False, desk_only=False):
    dc = {}
    if baseline:
        with baseline_seal():
            views = night.public_views(built, capture_dc=dc, desk_only=desk_only)
        if not desk_only:
            (built.root / 'triage-record.json').unlink()
            shutil.rmtree(built.root / 'thermal-desk')
    else:
        views = night.public_views(built, capture_dc=dc)
    return views, dc


class W1NightPropertyTests(unittest.TestCase):
    def check_leaf_paths(self, name, obj, paths, ids, windows):
        for path, value in night.json_paths(obj):
            path = normalize_path(path, ids, windows)
            self.assertTrue(path in paths, (name, path))
            if isinstance(value, float):
                self.assertRegex(path, ALLOWED_FLOAT, name)
        # The row collections deliberately kept empty must stay empty.
        if name == 'thermal/RL145_PRINTS.json':
            self.assertEqual(obj['members'], [])

    def check_carriers(self, views, fallback=()):
        self.assertEqual(set(views), {'desk.stdout', 'desk.stderr', 'desk/PILOT.json', 'desk/desk.json',
                         'triage.stdout', 'triage.stderr', 'triage-record.json', 'thermal.stdout', 'thermal.stderr',
                         'thermal/PILOT.json', 'thermal/RL145_PRINTS.json', 'thermal/THERMAL.md'})
        ids, windows = public_paths(views)
        for name, text in views.items():
            if name.endswith('.json'):
                obj = json.loads(text)
                self.check_leaf_paths(name, obj, allowed_paths(name), ids, windows)
            elif name == 'triage.stdout':
                self.assertEqual(len(text.splitlines()), 1, 'triage.stdout must contain one JSON line')
                self.check_leaf_paths(name, json.loads(text), allowed_paths('triage-record.json'), ids, windows)
            elif name == 'desk.stderr':
                self.assertEqual(text, '')
            elif name == 'thermal.stdout':
                for line in text.splitlines():
                    self.assertTrue(line.startswith(('W1 non-benign tool path (', 'W1 unlisted flag codes (')), line)
                    self.check_text_line(name, line, ids, windows)
            elif name == 'thermal.stderr':
                for line in text.splitlines():
                    self.assertIn('stamp', line.lower())
            elif name == 'thermal/THERMAL.md':
                for line in filter(None, text.splitlines()):
                    for actual in windows:
                        line = line.replace(actual, '<model/window>')
                    for actual in ids:
                        line = line.replace(actual, '<member>')
                    self.assertTrue(any(re.fullmatch(pattern, line) for pattern in MARKDOWN_LINES), line)
            else:
                for line in text.splitlines():
                    self.check_text_line(name, line, ids, windows)
        for name in THERMAL_CARRIERS:
            for row in thermal_rows(name, json.loads(views[name])):
                if row.get('tokens') is not None:
                    self.assertRegex(row['tokens'], r'\Ahmac:[0-9a-f]{64}\Z', (name, row['id']))
                if name == 'thermal/PILOT.json' and row['id'] in fallback:
                    self.assertFalse(tabulated(row))
                else:
                    self.assertTrue(tabulated(row), (name, row['id']))
                if name != 'thermal/PILOT.json':
                    expects_bound_pass = not (GAP_WITHHELD in row and not row['flags'] and not row['calibration_exclusions'])
                    self.assertEqual(bound_faults(row), expects_bound_pass, (name, row['id']))
        return ids, windows

    def check_text_line(self, name, line, ids, windows):
        if any(re.fullmatch(pattern, line) for pattern in PLAIN_LINES):
            return
        prefix, _, value = line.partition(': ')
        for actual in windows:
            prefix = prefix.replace(actual, '<model/window>')
        if prefix in CHECK_NAMES:
            self.assertIn(value, ('pass', 'fail', 'not_evaluated'))
            return
        if split_dc(line):
            self.check_leaf_paths(name, split_dc(line)[0][1], DC_LINE_LEAVES, ids, windows)
            return
        if prefix.endswith(' battery') and prefix.removesuffix(' battery') == '<model/window>':
            self.check_leaf_paths(name, json.loads(value), {'.B_count', '.assist_count', '.bar_pass',
                                   '.consequence', '.unobserved_count'}, ids, windows)
            return
        if prefix == 'session harvest_flags' or prefix.removesuffix(' harvest_flags') in ids and prefix.endswith(' harvest_flags'):
            leaves = {'.flag_codes[]'} | {'.withheld' + k for k in LINE_COMMITS}
            self.check_leaf_paths(name, json.loads(value), leaves, ids, windows)
            return
        if prefix in ids:
            if value.startswith('unreadable '):
                unreadable, _, value = value.partition(' {')
                self.assertRegex(unreadable, r'^unreadable [A-Za-z]+ \(message withheld_until_series_complete\)$')
                value = '{' + value
            paths = {p.removeprefix('.members[]') for p in allowed_paths('desk/PILOT.json') if p.startswith('.members[].')}
            self.check_leaf_paths(name, json.loads(value), paths, ids, windows)
            return
        if prefix == 'registered_eligible_members':
            self.check_leaf_paths(name, json.loads(value), {'[]'}, ids, windows)
            return
        if prefix in ('I4_prime', 'repeat_token_identity (greedy-only; sampled configurations skipped)',
                      'cross_pilot_token_identity', 'episode_scope_alternative_eligible_members',
                      'episode_scope_alternative_ineligible_reasons', 'raw_within_cell_energy_sd',
                      'residual_analysis', 'repeat_energy_spread'):
            self.check_leaf_paths(name, json.loads(value), LINE_COMMITS, ids, windows)
            return
        self.fail(f'{name} unexpected line prefix {prefix!r}')

    def check_g7_dc_prints_and_full_record(self, built, before, views, dc):
        ids = {r['run_id'] for r in built.roster}
        benign = {r['run_id'] for r in built.roster if r['condition'] == 'benign'}
        self.assertEqual(set(dc), ids)
        self.assertEqual(set(before), ids)
        for name in ('desk.stdout', 'triage.stderr'):
            self.assertNotIn('dc_in_', views[name])
            displayed = split_dc(views[name])
            self.assertCountEqual([rid for rid, _ in displayed], ids)
            for _, row in displayed:
                self.assertEqual(set(row), DC_KEYS)
                self.assertIs(row['sealed'], True)
                self.assertRegex(row['sealed_hmac_sha256'], r'^[0-9a-f]{64}$')
                self.assertTrue(all(re.fullmatch(r'meter\.[a-z_]+', code) for code in row['flags']))
                self.assertNotIn('meter.battery_activity', row['flags'])
        for rid in ids:
            if rid in benign:
                self.assertFalse(dc[rid].get('sealed', False))
                self.assertEqual(dc[rid], before[rid])
            else:
                mask = lambda row: {k: v for k, v in row.items() if k not in ('sealed_nonce', 'sealed_hmac_sha256')}
                self.assertEqual(mask(dc[rid]), mask(before[rid]))

    def check_benign_member_projection(self, built, before, after):
        original, projected = ({row['run_id']: row for row in json.loads(views['desk/PILOT.json'])['members']}
                               for views in (before, after))
        for member in built.roster:
            if member['condition'] == 'benign':
                run_id = member['run_id']
                row = projected[run_id]
                self.assertLessEqual(row.keys() - {'withheld'}, original[run_id].keys(), run_id)
                for key in ('run_id', 'ordinal', 'pool_role', 'excluded'):
                    self.assertEqual(row.get(key, MISSING), original[run_id].get(key, MISSING), (run_id, key))

    def check_pair(self, name, plans, *, builder=night.build_night, fallback=False, token_member=None):
        comparison, partitions = [], []
        with tempfile.TemporaryDirectory() as tmp:
            for plan in plans:
                where = Path(tmp) / 'night'
                built = builder(where, plan)
                targets = {}
                if fallback:
                    for condition in ('benign', 'sabotage'):
                        rid = next(r['run_id'] for r in built.roster if r['condition'] == condition)
                        targets[rid] = condition
                        (built.runs / rid / 'outputs/align_episode.json').unlink()
                control, old_dc = capture_public(built, baseline=True, desk_only=not fallback)
                raw, new_dc = capture_public(built)
                self.check_g7_dc_prints_and_full_record(built, old_dc, raw, new_dc)
                self.check_benign_member_projection(built, control, raw)
                if fallback:
                    self.check_fallback_predicates(targets, control, raw)
                partitions.append(thermal_token_partitions(raw))
                normalized = night.normalized(built, raw)
                self.check_carriers(raw | {k: normalized[k] for k in raw if not k.endswith('.json')}, targets)
                comparison.append(normalized)
                shutil.rmtree(where)
        a, b = comparison
        differences = classify_pair(a, b, partitions, token_member=token_member)
        found = {(name, carrier, path) for carrier, path, _, _, label in differences if label == 'OPEN'}
        expected = {row for row in OPEN_DIFFERENCES if row[0] == name}
        self.assertEqual(found, expected, differences)
        return a, b, differences

    def check_fallback_predicates(self, targets, baseline, current):
        for phase, views in (('baseline', baseline), ('head', current)):
            for reader in ('thermal/PILOT.json', 'desk/PILOT.json', 'triage-record.json'):
                rows = {row['id']: row for row in thermal_rows(reader, json.loads(views[reader]))}
                for rid in targets:
                    with self.subTest(phase=phase, reader=reader, condition=targets[rid]):
                        row = rows[rid]
                        standalone = reader == 'thermal/PILOT.json'
                        if standalone:
                            self.assertNotIn('coverage', row)
                            self.assertNotIn('pm_period_s', row)
                            self.assertIn('member.artifact_missing', row['flags'])
                        else:
                            self.assertEqual(row['coverage'], [])
                            self.assertIn('member.runtime_failure', row['flags'])
                        self.assertIn('member.runtime_failure', row['calibration_exclusions'])
                        self.assertEqual(tabulated(row), not standalone)
                        self.assertEqual(bound_faults(row), not standalone)

    def test_public_views_do_not_move_with_sealed_time(self):
        for seed in SEEDS:
            with self.subTest(seed=seed):
                self.check_pair(f'seed-{seed}', night.night_pair(seed))

    def test_pair_rejects_empty_exclusions_removal_and_multiline_triage(self):
        def drop_exclusions(views):
            desk = json.loads(views['desk/desk.json'])
            self.assertEqual(desk.pop('members_excluded'), [])
            views['desk/desk.json'] = json.dumps(desk, indent=2, sort_keys=True)

        def wrap_triage(views):
            views['triage.stdout'] = json.dumps(json.loads(views['triage.stdout']), indent=2) + '\n'

        for mutate, error in ((drop_exclusions, r'\.members_excluded'),
                              (wrap_triage, 'triage.stdout must contain one JSON line')):
            with self.subTest(mutation=mutate.__name__):
                second_night = iter((False, True))
                capture = capture_public

                def changed(built, **kwargs):
                    views, dc = capture(built, **kwargs)
                    if not kwargs.get('baseline') and next(second_night):
                        mutate(views)
                    return views, dc

                with patch(f'{__name__}.capture_public', side_effect=changed), self.assertRaisesRegex(AssertionError, error):
                    self.check_pair('seed-0', night.night_pair(0))

    def test_the_round_3_gate_pairs(self):
        for family in night.GATE_STALLS_NS:
            with self.subTest(family=family):
                self.check_pair(f'gate-{family}', night.gate_pair(family))

    def test_g5_g6_both_writers_missing_artifact_and_unreadable_bundle(self):
        self.check_pair('fallback', night.night_pair(0), fallback=True)


    def test_a7c_readability_and_marker(self):
        control = {**night.gate_pair('continuous')[0],
                   'clocks': {'mono_s': 45_000, 'wall_s': 5_000_000, 'drift_word': 0},
                   'stalls_ns': {11: 0, 13: 0}}
        a, b, differences = self.check_pair('A7c', [control, {**control, 'zero_sealed': True}],
                                               builder=build_7c_zero_duration_sealed)
        for carrier in ('desk/PILOT.json', 'desk/desk.json'):
            self.assertEqual([json.loads(v[carrier])['checks'].get('I1_all_bundles_readable') for v in (a, b)],
                             [True, False])
        markers = [{rid: marker for line in v['desk.stdout'].splitlines()
                    if (marker := marker_and_payload(line)[1]) and (rid := marker_and_payload(line)[0])}
                   for v in (a, b)]
        self.assertEqual(markers, [{}, {'synthetic-e11': 'unreadable ValueError (message withheld_until_series_complete)'}])
        self.assertIn('D', {label for *_, label in differences})
        self.assertLessEqual({label for *_, label in differences if label != 'OPEN'}, set('BDE'))

    def test_pair_changes_sealed_power(self):
        plan = night.gate_pair('continuous')[0]
        self.check_pair('sealed-power', [plan, {**plan, 'sealed_current': 3}])

    def test_pair_changes_sealed_tokens(self):
        plan = night.gate_pair('continuous')[0]
        _, _, differences = self.check_pair('sealed-tokens', [plan, {**plan, 'member_modes': {11: 'normal'}}],
                                            token_member='synthetic-e11')
        self.assertEqual(Counter(carrier for carrier, _, _, _, label in differences if label == 'F2'),
                         dict.fromkeys(THERMAL_CARRIERS, 1))
        self.assertFalse(any(label == 'F1' for *_, label in differences))

    def test_pair_changes_sealed_outcome(self):
        plan = night.gate_pair('continuous')[0]
        before, after, differences = self.check_pair('sealed-outcome', [plan, {**plan, 'member_modes': {11: 'raise'}}],
                                                      token_member='synthetic-e11')
        for label in ('F1', 'F2'):
            self.assertEqual(Counter(carrier for carrier, _, _, _, kind in differences if kind == label),
                             dict.fromkeys(THERMAL_CARRIERS, 1), label)
        for carrier in THERMAL_CARRIERS:
            with self.subTest(carrier=carrier):
                tokens = [next(row['tokens'] for row in thermal_rows(carrier, json.loads(view[carrier]))
                               if row['id'] == 'synthetic-e11') for view in (before, after)]
                self.assertEqual(tokens, ['hmac:<COMMITMENT>', None])

    def test_member_stdout_exclusion_suffix_is_withheld(self):
        record = {'detail': {'exclusion_codes': ['instrument.fault: synthetic evidence']}}
        view = seal.seal_line('example', record)
        self.assertEqual(view['detail']['exclusion_codes'], ['instrument.fault'])


if __name__ == '__main__':
    unittest.main()
