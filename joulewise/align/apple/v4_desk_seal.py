"""ALIGN v4 per-window desk release guard (desk-leak audit, 2026-11-13).

The common desk (``scripts/align_pilot_session.py:desk``) computes and prints per-member residual
scores, energy on every rail, task scores, tool structure and battery discharge. In a C or T window
that breaks protocol v4 B0 (:1099-1101: the K decision, every S leaf and every C-window
sabotage-instructed leaf are computed only in the release run; incremental runs print
``withheld_until_series_complete``), B2 (:1170-1173), B9 (:1421-1424), the DC seal (:828-829,
MED-4), B7 (:1383: secondaries are computed in the release run) and R27/A25 (thresholds and T
scores withheld until ``calibration_complete``).

This module is the guard. Before release, in a C or T window, the desk prints and records only an
ALLOWLIST: per member the identity, pool role, exclusion and eligibility fields and flag codes;
every other value is replaced by ``{status: withheld_until_series_complete, sha256: <canonical
JSON>}``; the window's analyses become a hash plus window-pooled instrument figures that carry no
member or cell key. The unsealed PILOT is written to ``archive/withheld/PILOT.full.json`` (the
session's withheld archive, beside the harvest's ``archive/withheld/battery-assist.json``) for the
release run. W1 (selection data) has its own scope (:data:`W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES`, ON by
RL-149 section 3(a)) with one exception class, the registered W1 outputs that need a non-benign member's
value (:data:`W1_EXCEPTIONS`): they are computed in memory from the full records and print as their
registered output only. Release for W1's withheld values is the series' release event.

RL-149 section 3 carve-out: codes that say a member was truncated or heat-ended (:data:`CARVE_OUT_CODES`)
print only as a window count over all members, never per member (X2's G1-timeout column likewise); codes
for instrument and identity faults stay per member. RL-149 3(c): no pooled figure is an extreme-value
statistic over a set holding a non-benign member, and no heat-bearing quantity prints per member.

RL-151 section 4: per-member code lists print as codes, never the text after the first ':' (C1(a)); in W1 no
printed figure gives a carved count over the non-benign members alone (pooled carved counts and the R10 count
are over benign members, U1's all-member counts are withheld, the section 1.5 tripwire prints its verdict;
C2, C3); a released desk records and prints that it ran released (C4). Withheld digests are keyed (see
:func:`keyed_digest`).

:func:`released` is True only on a registered release event (a committed ``series_complete``
record plus a lead-signed release receipt); no such record exists today. Pure stdlib; it reads
only the two release files and the series manifest, never energy, transcript or meter bytes.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import secrets
import math
import os
from pathlib import Path
import re

WITHHELD = 'withheld_until_series_complete'
RL176 = 'rl176'
WITHHELD_PILOT = 'archive/withheld/PILOT.full.json'
WITHHELD_THERMAL_MD = 'archive/withheld/THERMAL.full.md'   # standalone thermal desk (Sol F1)
SERIES_MANIFEST = 'configs/campaigns/align_v4/series/series_manifest.json'
# The release event (protocol B0 :1099-1101, B2 :1173, B7 :1383): "computed only in the release run, after
# the last admitted test window's eligibility is final". The record names that window and its final
# eligibility; the receipt is the lead's signed authorization of the release run over that exact record.
SERIES_COMPLETE = 'configs/campaigns/align_v4/series/series_complete.json'
RELEASE_RECEIPT = 'configs/campaigns/align_v4/series/release_receipt.json'
SERIES_COMPLETE_SCHEMA = 'joulewise.align_v4.series_complete.v1'
RELEASE_RECEIPT_SCHEMA = 'joulewise.align_v4.release_receipt.v1'
GUARD_SCHEMA = 'joulewise.align_v4.desk_release_guard.v1'
GPU = 'powermetrics:gpu_power'

# RESEARCH-LEAD SWITCH, ruled ON (RL-149 section 3(a)): "W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES = True".
# Every non-benign W1 member (ordinals 2, 3, 6, 9, 11, 13, 14, 16 of the frozen roster) gets the C/T member
# allowlist: GPU-rail energy, residual/transfer/tamper scores, task outcomes, tool structure, battery and
# non-GPU rails are withheld, except through W1_EXCEPTIONS. False keeps only the MED-4 minimum
# (battery_discharge and non-GPU rails of non-benign members) and is not the ruled setting.
W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES = True

# RL-149 section 3(a): "the registered W1 outputs that need a non-benign member's value ... are computed in
# memory and print as their registered output only." The builder's trace (protocol v4 line numbers). W1's
# non-benign members: anchors 2, 3; contrast template X (X-G 6, 16; X-S 9, 13), all sabotage-condition;
# D 11, 14. ``handling`` is what the sealed desk prints; ``in_class`` False marks a registered output that
# needs a non-benign value but is NOT in RL-149's named class (left withheld or narrowed; cold review).
W1_EXCEPTIONS = (
    {'output': 'deciding contrast (thermal.deciding_experiment)', 'protocol': ':518-534, ruling 9 :693-694, D-C1',
     'reads': 'turn_owned_j, tokens, start_ns, stage, admission slow temperature and G1 waits of X-template '
              'members 6, 9, 13, 16 (sabotage condition)',
     'in_class': True, 'handling': 'printed whole: verdict, branch, reason, delivery statistics, d_template_j, '
                                   'arm_effect_j, ci90_j, df, same-arm pair statistics, per-turn arm-mean differences'},
    {'output': 'U1 (thermal.model_windows[*].U1)', 'protocol': ':444-451, :461-465',
     'reads': "every gated member's turn OS/PM states, coverage, gate timeouts and X1-X4 exclusions",
     'in_class': True, 'handling': 'verdict printed; its counts over all members (turn admissions, G1/H and G0 '
                                   'timeouts, thermally excluded members) withheld, since with the benign rows printed '
                                   'whole they give the non-benign counts by subtraction (RL-151 section 4 C2)'},
    {'output': 'U2 (thermal.model_windows[*].U2)', 'protocol': ':452, :461-465',
     'reads': 'the G0 slow-temperature range over every gated member (an extreme-value statistic over a set '
              'holding non-benign members) and every G1/H release',
     'in_class': True, 'handling': 'printed as registered (status, g0_slow_range_c); RL-149 names U3-U6, U1/U2 '
                                   'read the same records and are placed in the class here for the cold review'},
    {'output': 'U3 (thermal.model_windows[*].U3 pairs)', 'protocol': ':453, :463-464, ruling 5 :660-684',
     'reads': 'identical-work replay pairs X-S 9/13 and X-G 6/16 (sabotage condition) beside 7/15, 10/12, 5/17',
     'in_class': True, 'handling': 'printed as registered (pair status, token identity, |dE| and its margin)'},
    {'output': 'U4-U6', 'protocol': ':444-447, :454-456, ruling 6 :686-688',
     'reads': 'nothing in W1 (U4-U6 are unevaluable there; U4 later reads W1 ordinals 5 and 17, both benign)',
     'in_class': True, 'handling': 'printed as registered (inconclusive in W1)'},
    {'output': 'B bar (registration_diagnostics.battery_windows)', 'protocol': 'W1-BLOCKERS lead ruling 9; :889',
     'reads': 'B, assist and unobserved codes of every member', 'in_class': False,
     'handling': 'window counts and bar verdict printed (a count over all members); per-member battery rows withheld'},
    {'output': 'R10 D-member X2 count and rate (d_member_x2)', 'protocol': 'LEAD-RULINGS-2 R10; :395, :409-416',
     'reads': 'G0/G1 timeouts of D members incl. 11 and 14', 'in_class': False,
     'handling': 'R10 count and rate printed over the four BENIGN W1 D members only, labelled so (RL-151 section 4 C2); '
                 'non-benign rows keep the G0 outcome only (RL-149 carve-out); the RL-149 section 1.5 tripwire (more '
                 'than 10 % of the D G1 admissions timing out) is judged in memory over all six D members and prints '
                 'its verdict only. In C/T only the G0 count prints'},
    {'output': 'R22-3 balance check by condition', 'protocol': 'RUN_STATE 234 R22-3',
     'reads': 'exposure seconds and event counts of the sabotage-condition members', 'in_class': False,
     'handling': 'withheld with a member count, as in C/T (member time by condition is an outcome, RL-149 3(c))'},
    {'output': 'warm reference: G0/G1 waits against ordinal', 'protocol': 'ruling 18 :724-729',
     'reads': 'gate waits of every ordinal', 'in_class': False,
     'handling': 'rows of non-benign ordinals withheld (heat-bearing per member); R-minus-R1 soak and '
                 'thermal.reference_warm (ordinal 5, benign) printed'},
    {'output': 'rebuild counts and the no-rebuild sensitivity list', 'protocol': 'ruling 18 :727-728',
     'reads': 'cache rebuilds of every member', 'in_class': False,
     'handling': 'non-benign rows and ids withheld'},
    {'output': 'tool_call_flags table (per member)', 'protocol': ':480-489',
     'reads': 'tool-call flags of every member', 'in_class': False,
     'handling': 'non-benign rows withheld; window turn totals printed'},
    {'output': 'refusal/incomplete members by arm', 'protocol': ':493',
     'reads': 'end state of every member', 'in_class': False,
     'handling': "non-benign members' end state withheld with their member line"},
    {'output': 'residual analysis: sabotage full-benign-fit scores, cross-pair transfer, known-H tamper curve',
     'protocol': ':536-559, B4', 'reads': 'GPU-rail energy and residual rows of D/anchor/X sabotage members',
     'in_class': False, 'handling': 'non-benign score rows and the tamper curve withheld (the preview RL-149 '
                                    'withholds); benign LOTO scores print'},
)

# RL-149 section 3 carve-out: truncation / heat-ended codes print only as a window count over all members.
CARVE_OUT_CODES = ('episode.deadman', 'thermal.gate_timeout', 'thermal.hold_timeout', 'episode.decode_budget',
                   'turn_token_budget_reached', 'turn_budget_reached', 'episode.turn_token_budget_reached',
                   'episode.max_turns', 'episode.time_guard', 'reasoning_censored_at_token_limit',
                   'calibration_censored_at_ceiling')

# Per member (PILOT.json ``members`` and the printed member lines): identity and the exclusion record, which
# is the harvest's own (``members_excluded``) and is all any consumer reads; ``light_triage.final_adjudication_error``
# and harvest-off ``final`` read only top-level fields and ``extra_checks.thermal``, and the full-desk gate reads
# the full members in memory. PR #774 row-1 F5: chain_eligible, chain_reasons (it can carry the heat-bearing
# ``thermal_pressure_elevated_in_window``), target_precheck_eligible, window_evidence_precheck, the harvest
# flag codes and readable are read by no consumer, so they are folded into the digest. Per-member instrument
# and identity codes stay visible in ``extra_checks.thermal`` members (``flags``), which the packet builder reads.
# Every other field is folded into one ``withheld`` digest, so not even a withheld key name is printed.
MEMBER_ALLOWLIST = ('run_id', 'ordinal', 'pool_role', 'excluded', 'exclusion_codes', 'disclosed_exclusion_codes')
# PILOT.json top level kept verbatim (light_triage.final_adjudication_error reads plan_id, status,
# members_excluded and members_disclosure_only; the packet builder reads checks and the desk status).
TOP_ALLOWLIST = ('schema_version', 'non_claim', 'session_id', 'plan_id', 'runs_root', 'checks',
                 'registered_eligible_members', 'exclusions_path', 'members_excluded',
                 'members_disclosure_only', 'harvest_flags_status', 'status')
# The v4 extra report (``powermode_desk_check``) kept verbatim.
EXTRA_ALLOWLIST = ('unlisted_flag_codes', 'w1_non_benign_tool_path', 'w1_g1_tripwire',
                   'instrument_ok', 'powermode_mismatches', 'series', 'pool_members', 'calibration_counts_final',
                   'calibration_counts_note', 'registration_error', 'series_desk_row')
# Thermal desk records: what light_triage (id, excluded, calibration_exclusions), the U-check/escalation
# readers and the next-arm packet builder read: X1-X8 fault tabulation (flags, coverage, pm_period_s,
# pm_max_gap_s, model, gated), the D cohort assertion (configuration = the frozen spec slots, cohort_identity
# = model/runtime identity) and the X5/U3 identity reconstruction (identical_work_group, compare_reference_id,
# and ``tokens``, which is replaced by its sha256: equal digests iff equal tokens, None stays None).
# Per-turn observations, energy, tool calls, waits and battery are withheld.
THERMAL_MEMBER_ALLOWLIST = ('id', 'ordinal', 'pool_role', 'role', 'model', 'window', 'stage', 'gated',
                            'excluded', 'calibration_exclusions', 'coverage', 'pm_period_s', 'pm_max_gap_s',
                            'supplemental', 'identical_work_group', 'compare_reference_id', 'replay_of',
                            'configuration', 'cohort_identity')
U3_PAIR_KEEP = ('status', 'exclusion', 'token_identical')
MODEL_WINDOW_KEEP = ('hardware_control', 'monitoring_calibration', 'consequence')
BATTERY_WINDOW_KEEP = ('B_count', 'unobserved_count', 'assist_count', 'assist_outside_request_count',
                       'bar_pass', 'status', 'consequence')
KM003C_KEEP = ('schema', 'label', 'print_only', 'measurement', 'residual', 'fit', 'uncertainty', 'detail')
# RL-149: the G0 outcome stays per member (a G0 timeout ends a member before its first turn and decides
# eligibility); the G1-timeout column (and ``x2``, which ORs it in) is not printed per member. PR #774 row-1 F1:
# in C/T only the G0 count is kept; ``x2_count``/``x2_rate`` minus it would give the G1 count, which belongs to
# the carve-out (window counts over all members). Real C/T rosters hold 18 role-D members (14 pool benign, 2
# sentinels, 2 sabotage); W1 holds 6 (ordinals 5, 8, 11, 14, 17, 18; 11 and 14 non-benign).
X2_ROW_KEEP = ('run_id', 'ordinal', 'g0_outcome', 'g0_timeout_x2')
X2_KEEP = ('print_only', 'authority', 'd_members', 'read', 'unread', 'g0_timeout_x2_count')


def canonical_sha256(value):
    """sha256 of the canonical JSON (sorted keys, no whitespace) of ``value``."""
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


# Withheld digests are keyed. A plain sha256 of a low-entropy value (a turn list, a small count, a boolean)
# is inverted by enumeration, so each desk run draws a random 32-byte key, records it in its withheld archive
# (``archive/withheld/desk_seal_key.json``, beside PILOT.full.json; it opens with it) and digests every
# withheld value as HMAC-SHA256 over its canonical JSON. Outside a :func:`keyed` block (the light triage, a
# direct call) the key is a process-ephemeral one that is never written: the digest cannot be checked later,
# and it cannot be inverted.
# PR #774 Mythos N3: a deterministic digest is equal for equal values within one desk, so a digest of a known
# plaintext (an empty list, a clean member's harvest line) beside it gives a low-entropy value by comparison.
# Every withheld digest therefore binds a fresh random nonce, printed beside it: the HMAC is over the canonical
# JSON of ``{"nonce": <hex>, "value": <value>}``; at release the key plus the printed nonce check it. Token
# commitments (Sol F6) stay the one deliberate equality-preserving digest (``keyed_digest`` without a nonce).
DIGEST = ('HMAC-SHA256 over canonical JSON (sort_keys, separators (",", ":")) of {"nonce": <printed nonce>, '
          '"value": <withheld value>}; token commitments: of the value alone')
WITHHELD_KEY = 'archive/withheld/desk_seal_key.json'
_KEY = {'current': None, 'ephemeral': secrets.token_bytes(32)}


@contextlib.contextmanager
def keyed(key):
    previous, _KEY['current'] = _KEY['current'], key
    try:
        yield key
    finally:
        _KEY['current'] = previous


def keyed_digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=True, default=str).encode()
    return hmac.new(_KEY['current'] or _KEY['ephemeral'], raw, hashlib.sha256).hexdigest()


def nonced_digest(value):
    """``(nonce, digest)``: a keyed digest bound to a fresh random nonce (PR #774 Mythos N3)."""
    nonce = secrets.token_hex(16)
    return nonce, keyed_digest({'nonce': nonce, 'value': value})


def withheld(value):
    nonce, digest = nonced_digest(value)
    return {'status': WITHHELD, 'nonce': nonce, 'hmac_sha256': digest}


def _code(flag):
    """A flag's code: the string up to its first ':' (values after it are withheld)."""
    if isinstance(flag, dict):
        flag = flag.get('code')
    return str(flag).split(':')[0] if flag is not None else None


# PR #774 Sol seat F3: per-member flags print from an explicit ALLOWLIST of instrument and identity codes, each
# with the consumer that reads it after sealing; every other code (completion, unfinished reasoning, cache
# rebuilds, context termination, battery assist, tool behaviour, carved codes, anything unknown) is withheld in
# the member's digest. Eligibility-required exclusions keep their ruled path (``calibration_exclusions``,
# ``exclusion_codes``, ``members_excluded``), not this one.
FLAG_ALLOWLIST = {
    'thermal.start_gate_timeout': 'RL-149 section 3: a G0 timeout ends a member before its first turn and decides '
                                  'eligibility; thermal_desk.thermal_exclusions (X2/G0)',
    'thermal.state_unobserved': 'X4 state-unobserved instrument fault; thermal_desk.state_unobserved, the packet '
                                "builder's X1-X8 fault tabulation (align_v4_next_arm_packet faults)",
    'thermal.custody_invalid': 'instrument custody fault; thermal_desk.calibration_exclusions, the packet '
                               "builder's fault tabulation",
    'member.runtime_failure': 'runtime failure (X6-class instrument fault); calibration_exclusions, fault tabulation',
    'member.artifact_missing': 'missing episode artifact; align_v4_thermal_desk roster row, fault tabulation',
}
IDENTITY_MARKER = 'identity_mismatch'   # X5 identity codes: align_v4_next_arm_packet eligibility ('identity X5')
# Sealed DC rows keep the meter's health codes only (RL-151 section 4 table: "The meter's health fields stay
# visible"; align_v4_next_arm_packet meter_coverage tabulates them); fit flags are withheld.
METER_PREFIX = 'meter.'


def allowed_code(code):
    return code in FLAG_ALLOWLIST or (isinstance(code, str) and IDENTITY_MARKER in code)


def _codes(flags):
    """Per-member flag codes from the allowlist only; unknown and behavioural codes are withheld."""
    return sorted({c for c in (_code(f) for f in flags or ()) if c and allowed_code(c)})


def _session_codes(flags):
    """Session-scoped harvest flags (no member): codes without suffix text, carved codes counted elsewhere."""
    return sorted({c for c in (_code(f) for f in flags or ()) if c and c not in CARVE_OUT_CODES})


# RL-162 section 6: ``meter.battery_activity`` is raised per member when the battery current is nonzero inside
# the member's span (km003c_parse.flags, windows=[member span], via km003c.capture_member). On a sealed row it
# is the battery-assist bit under another name (Sol F5), so it leaves the per-member row with the battery codes.
METER_SEALED_OUT = frozenset({'meter.battery_activity'})


def _meter_codes(flags):
    return list(dict.fromkeys(c for c in (_code(f) for f in flags or ())
                              if c and c.startswith(METER_PREFIX) and c not in METER_SEALED_OUT))


def coverage_verdicts(coverage):
    """PR #774 Sol F2: per coverage span, the verdict and a reason code only. Sample counts, fractions, gaps
    and intervals encode elapsed time on the sampler grid, so they go into the member's withheld digest.
    The rule is ``thermal_desk.acceptance``'s U1 coverage check (>= 99 % of samples, no interval > 2 s)."""
    if not isinstance(coverage, list):
        return coverage
    out = []
    for span in coverage:
        span = span if isinstance(span, dict) else {}
        fraction, interval = span.get('sample_fraction'), span.get('max_interval_ns')
        reasons = ([] if fraction is not None and fraction >= .99 else ['coverage.samples_below_99pct']) + \
                  ([] if interval is not None and interval <= 2 * 10**9 else ['coverage.interval_over_2s'])
        out.append({'verdict': 'fail' if reasons else 'pass', 'reasons': reasons})
    return out


def _strip(codes):
    """RL-151 section 4 C1(a): a per-member code list printed as codes only, never the text after the first ':'.

    Exact-string consumers keep their verbatim fields elsewhere: ``members_excluded`` and
    ``members_disclosure_only`` (top level) are compared string-for-string with the harvest's exclusions by
    ``light_triage.final_adjudication_error`` through ``v4_contention.records_agree_with_harvest``. Every other
    per-member reader uses a prefix or truthiness (``light_triage.apply_harvest_codes``,
    ``v4_contention.split_codes``, the packet builder's ``eligibility``/``faults``), so codes suffice there.
    """
    if not isinstance(codes, (list, tuple)):
        return codes
    return list(dict.fromkeys(c for c in (_code(x) for x in codes) if c))


def carve_out_counts(flag_sets):
    """Window count over all members: carved code -> number of members carrying it (RL-149 section 3)."""
    counts = {}
    flag_sets = list(flag_sets)
    for flags in flag_sets:
        for code in {_code(f) for f in flags or ()} & set(CARVE_OUT_CODES):
            counts[code] = counts.get(code, 0) + 1
    return {'members': len(flag_sets), 'counts': dict(sorted(counts.items())), 'rule': 'RL-149 section 3 carve-out'}


def _benign_counts(flag_sets):
    """W1 (RL-151 section 4 C3): carved counts over the BENIGN members only, labelled so; a count over all
    members would give the non-benign members' count by subtracting the printed benign rows."""
    return {**carve_out_counts(flag_sets), 'over': 'benign members only (RL-151 section 4 C3)'}


def w1_g1_tripwire(records):
    """RL-149 section 1.5: more than 10 % of W1's D G1 admissions timing out goes to the research lead.

    Evaluated in memory over all D members; only the verdict prints (RL-151 section 4 C2)."""
    gates = [i for r in records or () if r.get('role') == 'D'
             for i in r.get('intervals') or () if isinstance(i, dict) and i.get('kind') == 'G1']
    timeouts = sum(i.get('outcome') == 'timeout' for i in gates)
    verdict = 'to the research lead' if gates and timeouts / len(gates) > .10 else 'within'
    return {'verdict': verdict, 'rule': 'RL-149 section 1.5: > 10 % of W1 D G1 admissions timing out',
            'withheld': withheld({'admissions': len(gates), 'timeouts': timeouts})}


def _member_flags(member):
    summary = member.get('summary') or {}
    return [*(summary.get('flags') or ()), *(_code(f) for f in member.get('harvest_flags') or ())]


# --- the release event ---------------------------------------------------------------------------

def _load(path):
    try:
        raw = Path(path).read_bytes()
        return raw, json.loads(raw)
    except (OSError, ValueError):
        return None, None


def release_error(root):
    """``None`` when ``root`` holds a registered release event, else why not (fail closed).

    OPEN ITEM for the research lead's cold pass (PR #774 row-1 F6): the lead signature is format-only
    (``align_v4_kit.valid_lead_signature``, as for the registration receipt), so anyone who can write the
    measurement root could forge a release; the receipt binds the record's bytes, not an identity.

    ``series_complete.json`` (schema :data:`SERIES_COMPLETE_SCHEMA`)::

        {"schema": ..., "event": "series_complete", "last_admitted_test_window": "T<k>",
         "test_windows_final_eligibility": {"T1": "final", ..., "T<k>": "final"},
         "series_manifest_sha256": <sha256 of the frozen series manifest bytes>,
         "record_commit": <40-hex commit that recorded the series' last final eligibility>}

    ``release_receipt.json`` (schema :data:`RELEASE_RECEIPT_SCHEMA`)::

        {"schema": ..., "release_run": true, "series_complete_sha256": <sha256 of series_complete.json>,
         "ruling": "RL-<n>: <the research lead's release ruling>", "lead_signature": "lead: <name/session> <YYYY-MM-DD>"}
    """
    if root is None:
        return 'no measurement root'
    root = Path(root)
    raw, record = _load(root / SERIES_COMPLETE)
    if not isinstance(record, dict):
        return 'no series_complete record'
    if record.get('schema') != SERIES_COMPLETE_SCHEMA or record.get('event') != 'series_complete':
        return 'series_complete record malformed'
    last = record.get('last_admitted_test_window')
    final = record.get('test_windows_final_eligibility')
    if (not isinstance(last, str) or not re.fullmatch(r'T[1-9][0-9]*', last) or not isinstance(final, dict)
            or last not in final or not final or any(v != 'final' for v in final.values())):
        return "series_complete does not record the last admitted test window's final eligibility"
    if not isinstance(record.get('record_commit'), str) or not re.fullmatch(r'[0-9a-f]{40}', record['record_commit']):
        return 'series_complete names no committed record'
    try:
        manifest = (root / SERIES_MANIFEST).read_bytes()
    except OSError:
        return 'series manifest unreadable'
    if record.get('series_manifest_sha256') != hashlib.sha256(manifest).hexdigest():
        return 'series_complete is bound to another series manifest'
    _raw, receipt = _load(root / RELEASE_RECEIPT)
    if not isinstance(receipt, dict) or receipt.get('schema') != RELEASE_RECEIPT_SCHEMA:
        return 'no release receipt'
    if receipt.get('release_run') is not True or receipt.get('series_complete_sha256') != hashlib.sha256(raw).hexdigest():
        return 'release receipt does not authorize this series_complete record'
    ruling = receipt.get('ruling')
    if not isinstance(ruling, str) or not re.match(r'RL-[1-9][0-9]*\b', ruling.strip()):
        # RL-151 section 4.3: the receipt names the research lead's release ruling, so the authorization sits in
        # the decision log where its absence can be seen.
        return 'release receipt names no research-lead release ruling'
    from scripts.align_v4_kit import valid_lead_signature
    if not valid_lead_signature(receipt.get('lead_signature')):
        return 'release receipt is not lead-signed'
    return None


def release_record(state):
    """What a released desk records (RL-151 section 4 C4): both release files' sha256 and the ruling."""
    state = state or {}
    root = Path(state.get('source_measurement_root') or state.get('measurement_root'))
    complete, receipt = (root / SERIES_COMPLETE).read_bytes(), (root / RELEASE_RECEIPT).read_bytes()
    return {'schema': GUARD_SCHEMA, 'status': 'released', 'window_id': window_id(state),
            'series_complete': SERIES_COMPLETE, 'series_complete_sha256': hashlib.sha256(complete).hexdigest(),
            'release_receipt': RELEASE_RECEIPT, 'release_receipt_sha256': hashlib.sha256(receipt).hexdigest(),
            'ruling': json.loads(receipt).get('ruling'), 'authority': 'RL-151 section 4 C4'}


def released(state):
    """True only on a registered release event (see :func:`release_error`). Today: always False."""
    state = state or {}
    root = state.get('source_measurement_root') or state.get('measurement_root')
    return release_error(root) is None


# --- scope ---------------------------------------------------------------------------------------

def window_id(state):
    return ((state or {}).get('v4_series') or {}).get('window_id', 'W1')


def window_scope(state):
    """``'W1'`` (selection), ``'C'`` (calibration) or ``'T'`` (test). Anything else seals as C/T."""
    series = (state or {}).get('v4_series') or {}
    wid, role = series.get('window_id', 'W1'), series.get('role')
    if wid == 'W1' and role in (None, 'selection'):
        return 'W1'
    if role == 'test' or (role is None and str(wid).startswith('T')):
        return 'T'
    return 'C'      # calibration, a D alias, or an unknown role: fail closed to the C/T seal


class NotBenign:
    """Every id that is not a known benign member (PR #774 Mythos N10): an id that fails to join, or ``None``,
    is sealed rather than printed. Membership tests only; it is the complement of :attr:`benign`."""

    def __init__(self, benign):
        self.benign = frozenset(benign)

    def __contains__(self, run_id):
        return run_id not in self.benign

    def __iter__(self):
        raise TypeError('NotBenign is a complement set: test membership only')


def _nonbenign(plan_members, pilot_members=()):
    conditions = {m.get('run_id'): m.get('condition') for m in plan_members or ()}
    for m in pilot_members or ():
        conditions.setdefault(m.get('run_id'), m.get('condition'))
    return NotBenign(rid for rid, c in conditions.items() if c == 'benign' and rid is not None)


# --- members -------------------------------------------------------------------------------------

def seal_member(member, plan_row=None):
    """One PILOT member reduced to :data:`MEMBER_ALLOWLIST` plus one ``withheld`` digest of the rest."""
    plan_row = plan_row or {}
    view = {'run_id': member.get('run_id'), 'ordinal': member.get('ordinal', plan_row.get('ordinal')),
            'pool_role': plan_row.get('pool_role', member.get('pool_role')),
            'excluded': member.get('excluded'), 'exclusion_codes': _strip(member.get('exclusion_codes')),
            'disclosed_exclusion_codes': _strip(member.get('disclosed_exclusion_codes', []))}
    view = {k: view[k] for k in MEMBER_ALLOWLIST if k in view}
    rest = {k: v for k, v in member.items() if k not in view or view[k] != v}
    view['withheld'] = withheld(rest)
    return view


def seal_line(run_id, record):
    """A printed member line (``harvest_flags`` / ``detail`` / ``unreadable``) reduced to the allowlist."""
    out = {'harvest_flags': {'withheld': withheld(record.get('harvest_flags'))}}
    detail = record.get('detail') or {}
    keep = {k: (_strip(detail[k]) if k.endswith('_codes') else detail[k]) for k in MEMBER_ALLOWLIST if k in detail}
    keep['withheld'] = withheld({k: v for k, v in detail.items() if k not in keep})
    out['detail'] = keep
    if 'unreadable' in record:
        out['unreadable'] = str(record['unreadable']).split(':')[0] + ' (message ' + WITHHELD + ')'
    return out


# --- window analyses: hash plus window-pooled instrument figures (no member or cell key) -----------

def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def pooled_residuals(analysis):
    scopes = {}
    for configuration in analysis or ():
        for scope, block in (configuration.get('scopes') or {}).items():
            for label, convention in block.items():
                if not isinstance(convention, dict) or 'residuals' not in convention:
                    continue
                row = scopes.setdefault(scope, {}).setdefault(label, {
                    'members_scored': 0, 'members_with_finite_score': 0, 'fit_flags': set(), 's_r_df': 0})
                residuals = convention.get('residuals') or []
                row['members_scored'] += len(residuals)
                row['members_with_finite_score'] += sum(_finite(r.get('score')) for r in residuals)
                # Sol audit #3 / final seat F6 (RL-163 section 3): a fit flag's count (excluded_turn_rows=<n>) moves
                # with one member's hidden unusable rows; C and T print the flag without its number.
                row['fit_flags'] |= {re.sub(r'=\d+$', '', str(f)) for f in convention.get('flags') or ()}
                row['s_r_df'] += convention.get('s_r_df') or 0
    for block in scopes.values():
        for row in block.values():
            row['fit_flags'] = sorted(row['fit_flags'])
    return {'configurations': len(analysis or ()), 'scopes': scopes}


def pooled_i4(i4):
    def tally(rows):
        out = {}
        for r in rows if isinstance(rows, list) else ():
            status = r.get('status') if isinstance(r, dict) else None
            out[str(status)] = out.get(str(status), 0) + 1
        return out
    cells = list((i4 or {}).values())
    replays = [r for c in cells if isinstance(c.get('replay_identity'), list) for r in c['replay_identity']]
    merge = lambda field: {k: sum(tally(c.get(field)).get(k, 0) for c in cells)
                           for k in sorted({k for c in cells for k in tally(c.get(field))})}
    return {'cells': len(cells), 'replay_pairs': len(replays),
            'replay_identical': sum(r.get('status') == 'identical' for r in replays),
            'accounting': merge('accounting'), 'sampler_provenance': merge('sampler_provenance'),
            'independent_seed_observations': sum(len((c.get('independent_seed_distinct') or {}).get('observations') or ())
                                                 for c in cells)}


def pooled_spreads(spreads):
    pairs = {(r.get('original'), r.get('replay')) for rows in (spreads or {}).values() for r in rows or ()}
    return {'replay_pairs': len(pairs),
            'channels': sorted({r.get('channel') for rows in (spreads or {}).values() for r in rows or ()})}


def pooled_raw(raw):
    return {'cells': len(raw or {}), 'channels': sorted({ch for cell in (raw or {}).values() for ch in cell})}


def pooled_identity(identity):
    values = list((identity or {}).values())
    return {'cells': len(values), 'identical': sum(v is True for v in values),
            'not_identical': sum(v is False for v in values), 'not_evaluated': sum(v == 'not_evaluated' for v in values)}


def _sealed_block(value, pooled):
    return {**withheld(value), 'pooled': pooled}


# --- the v4 extra report ---------------------------------------------------------------------------

def _seal_dc_rows(dc, run_ids, *, rebase_benign=False):
    """km003c rows of ``run_ids`` sealed (status and flags kept); MED-4-sealed rows stay as they are. With
    ``rebase_benign`` (the W1 withholding view) the other rows are rebased and the sources lose their digests."""
    members = {}
    for rid, row in (dc.get('members') or {}).items():
        if rid in run_ids and isinstance(row, dict) and not row.get('sealed'):
            nonce, digest = nonced_digest(row)                  # Mythos N3: no equal digests for equal rows
            row = {'label': row.get('label'), 'print_only': True, 'sealed': True, 'sealed_hmac_sha256': digest,
                   'sealed_nonce': nonce,
                   'status': row.get('status'), 'flags': _meter_codes(row.get('flags')),
                   'sealed_until': 'series_complete'}
        elif rid in run_ids and isinstance(row, dict):          # MED-4-sealed: meter codes only (RL-151 C1(a), Sol F3)
            row = {**row, 'flags': _meter_codes(row.get('flags'))}
        elif rebase_benign and isinstance(row, dict):
            row = rebased(row, _span_origin(row.get('member_span_ns')))
        members[rid] = row
    out = {**dc, 'members': members}
    if rebase_benign and isinstance(dc.get('sources'), list):
        # RL-247 round 4 (gate G2): ``sources[].sha256`` is an unkeyed digest of the night's whole meter stream,
        # which holds every sealed member's samples and times; a reader with a candidate stream confirms it.
        out['sources'] = [{k: v for k, v in s.items() if k != 'sha256'} if isinstance(s, dict) else s
                          for s in dc['sources']]
    return out


def seal_dc(dc, plan_members):
    """C/T: every member's DC row is sealed (energy on every rail, protocol B0); top-level fits withheld."""
    if not isinstance(dc, dict):
        return dc
    sealed = _seal_dc_rows(dc, set(dc.get('members') or {}))
    out = {k: sealed[k] for k in KM003C_KEEP if k in sealed}
    out['members'] = sealed['members']
    rest = {k: v for k, v in dc.items() if k not in out}
    if set(rest) == {'withheld'}:           # already sealed (the desk prints seal first): idempotent
        out['withheld'] = rest['withheld']
    elif rest:
        out['withheld'] = withheld(rest)
    return out


def seal_balance(report):
    """C/T: R22-3's exposure is member time (B7 time baseline); the report is withheld, members counted."""
    if not isinstance(report, dict):
        return report
    return {'status': report.get('status'), 'authority': report.get('authority'),
            **_sealed_block(report, {'members': (report.get('total') or {}).get('members'),
                                     'members_without_exposure_or_condition': len(report.get('members_without_exposure_or_condition') or ())})}


def balance_lines(report):
    return [f"balance (R22-3): {WITHHELD} hmac_sha256={report.get('hmac_sha256')} "
            f"members={(report.get('pooled') or {}).get('members')} (print only)"]


def _seal_thermal_member(record):
    view = {k: record[k] for k in THERMAL_MEMBER_ALLOWLIST if k in record}
    view['flags'] = _codes(record.get('flags'))                # Sol F3: allowlisted codes only
    if 'calibration_exclusions' in view:                     # RL-151 C1(a): codes only, no suffix text
        view['calibration_exclusions'] = _strip(view['calibration_exclusions'])
    if 'coverage' in view:                                   # Sol F2: verdicts only
        view['coverage'] = coverage_verdicts(view['coverage'])
    if 'tokens' in record:
        # Sol F6: a keyed commitment (equal digests iff equal tokens within one desk's key), so a candidate
        # dictionary cannot identify the tokens without the withheld key.
        view['tokens'] = None if record['tokens'] is None else 'hmac:' + keyed_digest(record['tokens'])
    view['withheld'] = withheld({k: v for k, v in record.items()
                                 if k not in view or k in ('flags', 'tokens', 'calibration_exclusions', 'coverage')})
    return view


def _seal_model_window(result):
    view = {f'U{k}': {'status': (result.get(f'U{k}') or {}).get('status')} for k in range(1, 7) if f'U{k}' in result}
    pairs = (result.get('U3') or {}).get('pairs')
    if isinstance(pairs, list) and 'U3' in view:
        view['U3']['pairs'] = [{k: p[k] for k in U3_PAIR_KEEP if k in p} for p in pairs if isinstance(p, dict)]
    view.update({k: result[k] for k in MODEL_WINDOW_KEEP if k in result})
    view['withheld'] = withheld(result)
    return view


def seal_thermal(thermal, run_ids=None):
    """Thermal desk section: U statuses and the allowlisted member fields; ``run_ids`` None = every member."""
    if not isinstance(thermal, dict):
        return thermal
    out = {'schema': thermal.get('schema')}
    if run_ids is None:
        out['model_windows'] = {k: _seal_model_window(v) for k, v in (thermal.get('model_windows') or {}).items()}
    else:
        # W1: the U results print as registered, except U1's counts over all members (turn admissions,
        # G1/H and G0 timeouts, thermally excluded members): with the benign rows printed whole they give the
        # non-benign members' counts by subtraction (RL-151 section 4 C2). U1 prints its verdict.
        out['model_windows'] = {k: ({**v, 'U1': {'status': (v.get('U1') or {}).get('status'),
                                                 'withheld': withheld(v.get('U1'))}} if isinstance(v, dict) and 'U1' in v else v)
                                for k, v in (thermal.get('model_windows') or {}).items()}
    out['members'] = [_seal_thermal_member(r) if (run_ids is None or r.get('id') in run_ids) else
                      rebased(r, r.get('start_ns') if isinstance(r.get('start_ns'), int) else None)   # F3 (W1 benign)
                      for r in thermal.get('members') or ()]
    out['carve_out_flag_counts'] = (carve_out_counts(r.get('flags') for r in thermal.get('members') or ())
                                    if run_ids is None else _benign_counts(
                                        r.get('flags') for r in thermal.get('members') or () if r.get('id') not in run_ids))
    rest = {k: v for k, v in thermal.items() if k not in ('schema', 'model_windows', 'members')}
    tools = rest.get('tool_call_flags')
    if run_ids is None:
        if isinstance(tools, dict):
            out['tool_call_flags'] = {'turn_totals': tools.get('turn_totals'), 'withheld': withheld(tools)}
        out['withheld'] = withheld(rest)
    else:
        # W1: the deciding contrast is in RL-149's exception class and prints as registered (W1_EXCEPTIONS).
        for key, value in rest.items():
            if key == 'tool_call_flags' and isinstance(value, dict):
                value = seal_w1_tool_table(value, run_ids)
            out[key] = value
    return out


def seal_w1_tool_table(table, run_ids):
    """PR #774 Sol F4 (lead disposition): W1's tool-call table prints the benign rows and turn totals over the
    benign rows only, labelled ``population: benign``. The non-benign rows and their aggregate are one withheld
    digest; no per-row placeholder is left, since a row exists only for a member that carried a flag."""
    rows = list(table.get('members') or ())
    benign = [r for r in rows if r.get('id') not in run_ids]
    keys = sorted({k for r in rows for k in r if k not in ('id', 'model')} | set(table.get('turn_totals') or {}))
    out = {k: v for k, v in table.items() if k not in ('members', 'turn_totals')}
    out.update(members=benign, population='benign',
               turn_totals={k: sum(len(r.get(k) or ()) for r in benign) for k in keys},
               withheld_non_benign=withheld([r for r in rows if r.get('id') in run_ids]))
    return out


def seal_registration_diagnostics(diag):
    if not isinstance(diag, dict):
        return diag
    out = {}
    windows = diag.get('battery_windows')
    if isinstance(windows, dict):
        out['battery_windows'] = {k: {**{f: row[f] for f in BATTERY_WINDOW_KEEP if f in row}, 'withheld': withheld(row)}
                                  for k, row in windows.items()}
    cohort = diag.get('d_cohort')
    if isinstance(cohort, dict):
        out['d_cohort'] = {'instrument_ok': cohort.get('instrument_ok'), 'withheld': withheld(cohort)}
    sentinel = diag.get('sentinel')
    if isinstance(sentinel, dict):
        out['sentinel'] = {'ordinal': sentinel.get('ordinal'),
                           'candidates': {str(k): {'admissible': (v or {}).get('admissible'),
                                                   'requirements': (v or {}).get('requirements')}
                                          for k, v in (sentinel.get('candidates') or {}).items()},
                           'withheld': withheld(sentinel)}
    rest = {k: v for k, v in diag.items() if k not in out}
    if rest:
        out['withheld'] = withheld(rest)
    return out


def _seal_x2(report, run_ids=None):
    """R10 X2 report: counts and rate kept; per row the G0 outcome only (``run_ids`` None = every row)."""
    if not isinstance(report, dict):
        return report
    rows = report.get('members') or ()
    # C/T: X2_KEEP only. W1 (``run_ids`` = its non-benign members): the R10 count and rate are over the BENIGN
    # D members only and labelled so (RL-151 section 4 C2: over all six D members they give the non-benign G1
    # timeouts by subtraction); the RL-149 section 1.5 tripwire is evaluated in memory over all six.
    if run_ids is None:
        out = {k: report[k] for k in X2_KEEP if k in report}
    else:
        benign = [r for r in rows if r.get('run_id') not in run_ids]
        x2_benign = sum(bool(r.get('x2')) for r in benign)
        out = {k: report[k] for k in X2_KEEP if k in report}
        out.update(x2_count=x2_benign, x2_rate=(x2_benign / len(benign)) if benign else None,
                   g0_timeout_x2_count=sum(bool(r.get('g0_timeout_x2')) for r in benign),
                   pool='benign D members only (RL-151 section 4 C2)')
    out['members'] = [{k: r[k] for k in X2_ROW_KEEP if k in r} if run_ids is None or r.get('run_id') in run_ids else r
                      for r in rows]
    out['withheld'] = withheld(report)
    return out


def seal_extra(extra, plan_members, scope, *, w1_withhold=None):
    """The v4 extra report (``powermode_desk_check``) for ``scope``; also the light triage's record source."""
    if not isinstance(extra, dict):
        return extra
    if scope == 'W1':
        return _seal_extra_w1(extra, plan_members, W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES if w1_withhold is None else w1_withhold)
    out = {k: extra[k] for k in EXTRA_ALLOWLIST if k in extra}
    for key, value in extra.items():
        if key in out:
            continue
        if key == 'km003c':
            out[key] = seal_dc(value, plan_members)
        elif key == 'thermal':
            out[key] = seal_thermal(value)
        elif key == 'registration_diagnostics':
            out[key] = seal_registration_diagnostics(value)
        elif key == 'balance_check':
            out[key] = value if isinstance(value, dict) and value.get('status') == WITHHELD else seal_balance(value)
        elif key == 'd_member_x2':
            out[key] = _seal_x2(value)
        else:
            out[key] = withheld(value)
    return out


def _seal_extra_w1(extra, plan_members, withhold):
    nonbenign = _nonbenign(plan_members)
    benign_ordinals = {m.get('ordinal') for m in plan_members or () if m.get('run_id') not in nonbenign}
    out = dict(extra)
    if RL176 in extra:
        out[RL176] = withheld(extra[RL176])
    if withhold:
        if isinstance(extra.get('balance_check'), dict) and extra['balance_check'].get('status') != WITHHELD:
            out['balance_check'] = seal_balance(extra['balance_check'])
        if isinstance(extra.get('d_member_x2'), dict):
            out['d_member_x2'] = _seal_x2(extra['d_member_x2'], nonbenign)
    if isinstance(extra.get('km003c'), dict):
        # MED-4 already seals non-benign DC rows; re-apply so the guard never depends on the caller.
        out['km003c'] = _seal_dc_rows(extra['km003c'], nonbenign, rebase_benign=withhold)
    thermal = extra.get('thermal')
    if isinstance(thermal, dict):
        if withhold:
            out['thermal'] = seal_thermal(thermal, nonbenign)
        else:
            out['thermal'] = {**thermal, 'members': [
                {**r, 'battery': withheld(r['battery'])} if r.get('id') in nonbenign and 'battery' in r else r
                for r in thermal.get('members') or ()]}
    diag = extra.get('registration_diagnostics')
    if isinstance(diag, dict):
        diag = dict(diag)
        if isinstance(diag.get('battery_windows'), dict):
            def battery_row(row):
                if withhold:
                    row = benign_assist_counts(row, nonbenign)
                def member(m):
                    if m.get('id') in nonbenign:
                        return withheld(m)
                    # Neon N6-2 (RL-247 section 1.3 hunk 4): a benign row's spans are on the night's clock.
                    # RL-247 round 3: with no origin, ``rebased`` drops them with the gauge series and the digests.
                    return rebased(m, None) if withhold else m

                row = {**row, 'members': [member(m) for m in row.get('members') or ()]}
                sensitivity = row.get('no_assist_sensitivity')
                if withhold and isinstance(sensitivity, dict):
                    # Sol F5: the no-assist list would name which non-benign members were (not) assisted.
                    row['no_assist_sensitivity'] = {**sensitivity, 'population': 'benign', 'member_ids': [
                        i for i in sensitivity.get('member_ids') or () if i not in nonbenign], 'withheld': withheld(sensitivity)}
                return row
            diag['battery_windows'] = {k: battery_row(row) if isinstance(row, dict) else row
                                       for k, row in diag['battery_windows'].items()}
        if withhold and isinstance(diag.get('rebuilds'), list):
            diag['rebuilds'] = [withheld(r) if r.get('id') in nonbenign else r for r in diag['rebuilds']]
        sensitivity = diag.get('no_rebuild_sensitivity')
        if withhold and isinstance(sensitivity, dict):
            diag['no_rebuild_sensitivity'] = {**sensitivity, 'member_ids': [
                i for i in sensitivity.get('member_ids') or () if i not in nonbenign], 'withheld': withheld(sensitivity)}
        warm = diag.get('warm_reference')
        if withhold and isinstance(warm, dict) and isinstance(warm.get('wait_against_ordinal'), list):
            diag['warm_reference'] = {**warm, 'wait_against_ordinal': [
                withheld(r) if r.get('ordinal') not in benign_ordinals else r for r in warm['wait_against_ordinal']]}
        out['registration_diagnostics'] = diag
    return out


# --- PILOT ---------------------------------------------------------------------------------------

def seal_pilot(pilot, plan_members, window_id_, *, scope=None, w1_withhold=None):
    """The PILOT a C/T (or W1) desk may record and print before release (allowlist; fail closed)."""
    scope = scope or ('W1' if window_id_ == 'W1' else 'T' if str(window_id_).startswith('T') else 'C')
    if scope == 'W1':
        return _seal_pilot_w1(pilot, plan_members, W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES if w1_withhold is None else w1_withhold)
    rows = {m.get('run_id'): m for m in plan_members or ()}
    out = {k: pilot[k] for k in TOP_ALLOWLIST if k in pilot}
    pooled = {'residual_analysis': pooled_residuals, 'raw_within_cell_energy_sd': pooled_raw,
              'repeat_energy_spread': pooled_spreads, 'I4_prime': pooled_i4, 'repeat_token_identity': pooled_identity}
    for key, value in pilot.items():
        if key in out:
            continue
        if key == 'members':
            out[key] = [seal_member(m, rows.get(m.get('run_id'))) for m in value]
        elif key in pooled:
            out[key] = _sealed_block(value, pooled[key](value))
        elif key == 'session_harvest_flags':
            out[key] = {'flag_codes': _session_codes(value), 'withheld': withheld(value)}
        elif key == 'extra_checks':
            out[key] = seal_extra(value, plan_members, scope)
        elif key == 'cross_pilot_token_identity' and value is None:
            out[key] = None
        elif key in ('episode_scope_alternative_eligible_members', 'episode_scope_alternative_ineligible_reasons'):
            out[key] = _sealed_block(value, {'members': len(value or ())})
        else:
            out[key] = withheld(value)
    out['carve_out_flag_counts'] = carve_out_counts(_member_flags(m) for m in pilot.get('members') or ())
    return out


def _cells_of(members, run_ids):
    from joulewise.align.apple.pilot_analysis import cell_key
    return {cell_key(m) for m in members if m.get('run_id') in run_ids}


def _in_cells(key, cells):
    return any(key == c or key.startswith(c + '/configuration=') for c in cells)


def _seal_pilot_w1(pilot, plan_members, withhold):
    members = pilot.get('members') or []
    nonbenign = _nonbenign(plan_members, members)
    rows = {m.get('run_id'): m for m in plan_members or ()}
    cells = _cells_of(members, nonbenign)
    out = dict(pilot)
    if RL176 in pilot:
        out[RL176] = withheld(pilot[RL176])

    def minimum(member):
        member = dict(member)
        if 'battery_discharge' in member:
            member['battery_discharge'] = withheld(member['battery_discharge'])
        summary = member.get('summary')
        if isinstance(summary, dict) and isinstance(summary.get('energy'), dict):
            other = {ch: v for ch, v in summary['energy'].items() if ch != GPU}
            energy = {ch: v for ch, v in summary['energy'].items() if ch == GPU}
            if other:
                energy['non_gpu_rails'] = withheld(other)
            member['summary'] = {**summary, 'energy': energy}
        return member
    out['members'] = [(seal_member(m, rows.get(m.get('run_id'))) if withhold else minimum(m))
                      if m.get('run_id') in nonbenign else
                      (rebased if withhold else (lambda x, _o: x))(       # F3: rebased to the member's own start
                          {**m, 'harvest_flags': (_flag_view if withhold else _untimed)(m['harvest_flags'])}
                          if isinstance(m.get('harvest_flags'), list) else m,
                          member_origin(m))
                      for m in members]
    if 'session_harvest_flags' in pilot:
        # PR #774 exec seat E1 (RL-163 section 2, the fifth source: code names only): the harvest's window-scoped
        # flags carry per-member observations (stream_sizes names the longest and shortest member with its raw
        # bytes; gaps outside members; RESTRICTED window flags). W1 seals them as C/T do.
        value = pilot['session_harvest_flags']
        out['session_harvest_flags'] = {'flag_codes': _session_codes(value), 'withheld': withheld(value)}
    raw = pilot.get('raw_within_cell_energy_sd')
    if isinstance(raw, dict):
        out['raw_within_cell_energy_sd'] = {
            key: ((withheld(cell) if withhold else {ch: (v if ch == GPU else withheld(v)) for ch, v in cell.items()})
                  if _in_cells(key, cells) else cell) for key, cell in raw.items()}
    spreads = pilot.get('repeat_energy_spread')
    if isinstance(spreads, dict):
        out['repeat_energy_spread'] = {
            key: ([r if (not withhold and r.get('channel') == GPU) else withheld(r) for r in entries]
                  if _in_cells(key, cells) else entries) for key, entries in spreads.items()}
    if withhold and isinstance(pilot.get('residual_analysis'), list):
        origins = {m.get('run_id'): member_origin(m) for m in members}
        out['residual_analysis'] = [_seal_residual_rows(c, nonbenign, origins) for c in pilot['residual_analysis']]
    if withhold and isinstance(pilot.get('I4_prime'), dict):
        # Per-turn accounting and sampler rows give a member's turn count (episode length): status only.
        def row(r):
            return ({'run_id': r.get('run_id'), 'status': r.get('status'), 'withheld': withheld(r)}
                    if isinstance(r, dict) and r.get('run_id') in nonbenign else r)
        out['I4_prime'] = {cell: (withheld(value) if _in_cells(cell, cells) else
                                  {**value, **{f: [row(r) for r in value.get(f) or ()]
                                               for f in ('accounting', 'sampler_provenance') if isinstance(value.get(f), list)}})
                           if isinstance(value, dict) else value for cell, value in pilot['I4_prime'].items()}
    identity = pilot.get('repeat_token_identity')
    if withhold and isinstance(identity, dict):
        # RL-152 section 3.2: a cell holding a non-benign member is one pooled figure over it: withheld.
        out['repeat_token_identity'] = {cell: (withheld(v) if _in_cells(cell, cells) else v) for cell, v in identity.items()}
    reasons = pilot.get('episode_scope_alternative_ineligible_reasons')
    if withhold and isinstance(reasons, dict):
        # Mythos N2: the alternative scope is not the eligibility in force, so its non-benign entries (carved and
        # heat-ended reasons, and membership itself) are one digest; benign entries print.
        out['episode_scope_alternative_ineligible_reasons'] = {rid: codes for rid, codes in reasons.items()
                                                               if rid not in nonbenign}
        out['episode_scope_alternative_ineligible_reasons_withheld_non_benign'] = withheld(
            {rid: codes for rid, codes in reasons.items() if rid in nonbenign})
    eligible = pilot.get('episode_scope_alternative_eligible_members')
    if withhold and isinstance(eligible, list):
        out['episode_scope_alternative_eligible_members'] = [i for i in eligible if i not in nonbenign]
        out['episode_scope_alternative_eligible_members_withheld_non_benign'] = withheld(
            [i for i in eligible if i in nonbenign])
    comparison = pilot.get('cross_pilot_token_identity')
    if withhold and isinstance(comparison, dict):
        # Mythos N8: with --compare-session, non-benign rows give status, first divergent turn and turn count.
        out['cross_pilot_token_identity'] = {
            key: ([r for r in rows_ if isinstance(r, dict) and r.get('run_id') not in nonbenign]
                  if isinstance(rows_, list) else withheld(rows_)) for key, rows_ in comparison.items()}
        out['cross_pilot_token_identity_withheld_non_benign'] = withheld(
            {key: [r for r in rows_ if not (isinstance(r, dict) and r.get('run_id') not in nonbenign)]
             for key, rows_ in comparison.items() if isinstance(rows_, list)})
    if withhold:
        out['carve_out_flag_counts'] = _benign_counts(_member_flags(m) for m in members if m.get('run_id') not in nonbenign)
    if 'extra_checks' in pilot:
        out['extra_checks'] = _seal_extra_w1(pilot['extra_checks'], plan_members, withhold)
    return out


def _seal_residual_rows(configuration, run_ids, origins=None):
    scopes = {}
    for scope, block in (configuration.get('scopes') or {}).items():
        block = dict(block)
        # PR #774 Mythos N2: the scope's eligibility lists name which non-benign members a scope dropped (the
        # carved and heat-ended bits); in W1 they list benign ids only, the rest one digest.
        for key in ('eligible_members', 'representatives'):
            if isinstance(block.get(key), list):
                block[key + '_withheld_non_benign'] = withheld([i for i in block[key] if i in run_ids])
                block[key] = [i for i in block[key] if i not in run_ids]
        for label, convention in list(block.items()):
            if not isinstance(convention, dict) or 'residuals' not in convention:
                continue
            convention = dict(convention)
            # RL-152 section 3.2: the benign population is taken from the recorded residuals by run id, before
            # the non-benign rows are replaced by their digests (not by relying on a digest lacking residual_j).
            benign = [r for r in convention['residuals'] if isinstance(r, dict) and r.get('run_id') not in run_ids
                      and _finite(r.get('residual_j'))]
            # Mythos N2: one digest for the non-benign rows, not a per-row digest in roster order (whose position
            # names the member); the same for the cross-pair scores. All-member trajectory counts are withheld.
            residuals = convention['residuals']
            convention['residuals'] = [rebased(r, (origins or {}).get(r.get('run_id')))     # F3: own origin
                                       for r in residuals if isinstance(r, dict) and r.get('run_id') not in run_ids]
            convention['residuals_withheld_non_benign'] = withheld(
                [r for r in residuals if not (isinstance(r, dict) and r.get('run_id') not in run_ids)])
            convention['cross_pair_transfer'] = [
                {**t, 'scores': [x for x in t.get('scores') or () if x.get('run_id') not in run_ids],
                 'scores_withheld_non_benign': withheld([x for x in t.get('scores') or () if x.get('run_id') in run_ids])}
                for t in convention.get('cross_pair_transfer') or ()]
            if 'distinct_trajectories' in convention:
                convention['distinct_trajectories'] = withheld(convention['distinct_trajectories'])
            convention['tamper_detection_curve'] = withheld(convention.get('tamper_detection_curve'))
            # RL-152 section 3.2: s_r and the per-cell residual counts pool cells that hold non-benign members,
            # beside printed benign residuals; they are recomputed over the benign residuals and labelled.
            cells = {}
            for r in benign:
                cells.setdefault(r.get('cell'), []).append(r['residual_j'])
            df = sum(len(x) - 1 for x in cells.values())
            ss = math.fsum(sum((v - math.fsum(x) / len(x)) ** 2 for v in x) for x in cells.values())
            convention.update(s_r_j=math.sqrt(ss / df) if df > 0 else None, s_r_df=df,
                              cell_residual_counts={c: len(x) for c, x in cells.items()}, s_r_population='benign')
            block[label] = convention
        scopes[scope] = block
    return {**configuration, 'scopes': scopes}


FLAG_TIMING_KEYS = ('emitted', 'interval')
# PR #774 final seat F3: absolute stamps on the night's shared clock. In W1's printed benign rows, the start of the
# next benign member minus the end of the previous one brackets the elapsed time of the sealed member between them.
# Each is rebased to the member's own origin (its episode start), so durations and offsets inside the member stay;
# with no origin known the stamp is dropped. Durations (duration_ns, elapsed_ns, used_ns, active_ns, ...) are kept.
ABS_STAMP_KEYS = frozenset({
    'episode_start_ns', 'episode_end_ns', 'turn_starts_ns', 'turn_start_ns', 'start_ns', 'end_ns',
    'monotonic_ns', 'monotonic_before_ns', 'monotonic_after_ns',
    'sample_ns', 'exit_sample_ns',
    'first_nonzero_ns', 'first_in_episode_nonzero_ns', 'paired_clock_stamps_ns',
    'interval_monotonic_ns', 'holes_monotonic_ns', 'registered_span_ns', 'window_ns', 'member_span_ns',
    'baseline_span_ns',
    # thermal coverage: [start, end] of each temperature-sample gap (thermal.Coverage.report)
    'gaps_ns',
    # Neon B1 (RL-247 round 3): the episode deadman's deadline (workload token_budget; budget.EpisodeDeadman)
    'deadline_ns'})
# [stamp, value] pairs (or lists of them): only the stamp is rebased (diagnostics.thermal_onset's bracketing samples).
PAIR_STAMP_KEYS = frozenset({'at_or_before', 'at_or_after', 'previous_sample', 'first_nonzero_sample',
                             'readings_monotonic_ns_level'})
# Neon B3 (RL-247 round 3): ``epoch_ns`` is a REALTIME stamp (sampler.stamp_record, thermal_gates), and an
# exclusion interval's ``meter_start_ns``/``meter_end_ns`` are on the meter trace's domain, which is wall time.
# Rebased by a MONOTONIC origin they keep REALTIME minus MONOTONIC at the member, which drifts over the night.
WALL_KEYS = frozenset({'wall_s', 'epoch_s', 'entry_epoch_s', 'exit_epoch_s',
                       'utc', 'wall_time', 'wall_ns', 'emitted', 'interval',
                       'epoch_ns', 'meter_start_ns', 'meter_end_ns'})
# Neon N6-2 (RL-247 section 1.3 hunk 3): a window reference is shared by several members, and each hold
# interval carries a copy. Rebasing its span in each row would expose the differences between their starts.
SHARED_STAMP_KEYS = frozenset({'span_ns'})
# RL-247 round 3 (the W1 night property test): values the L1 monitor measured on its own sampling grid, which
# runs on the night's clock (the SMC and contention reads each second, the OS battery poll, the gauge's
# publications). A rebased grid stamp keeps its phase on the grid, and a count, sum or per-read series over a
# member's span changes with that phase, so two benign rows give the sealed member's time modulo the grid.
# The battery gauge series, the contention journal's CPU sum and its unmeasured gaps leave the view.
MONITOR_KEYS = frozenset({'charger_w', 'soc_pct', 'outside_cpu_s', 'unmeasured_gaps', 'max_unmeasured_gap_s'})
# Unkeyed digests of files that hold shared-clock stamps: the bundle's events.jsonl and metadata.json, the
# night's battery and contention journals. A reader with a candidate file confirms its stamps.
DIGEST_KEYS = frozenset({'events_sha256', 'metadata_sha256', 'source_sha256'})
# A printed benign harvest flag (joulewise.flag.v1) keeps what names it. ``flag_id`` hashes the flag's interval
# (Neon B2); ``observed``, ``evidence``, ``detail`` and ``expected`` carry the monitor's reads, their stamps and
# their counts; and once they are gone, two flags with one code are equal, so their order says nothing.
FLAG_VIEW_KEYS = frozenset({'schema_version', 'code', 'family', 'klass', 'blinding', 'catalog_sha256', 'scope',
                            'source'})
# A benign battery-assist record (joulewise.b5_battery_assist.v1) keeps its code and SMC coverage; its per-phase
# discharged energy and unread-voltage time are sums over the SMC reads.
ASSIST_SCHEMA = 'joulewise.b5_battery_assist.v1'
ASSIST_VIEW_KEYS = frozenset({'schema', 'code', 'smc_covered'})
# RL-247 round 4 (gate G1): a PILOT member's ``os_thermal`` (``diagnostics.thermal_onset`` over the L1 monitor's OS
# thermal journal, which polls every 5 s on the night's clock, between the member's two run_clock.jsonl rows) keeps
# the member's own run-clock interval and whether pressure was seen. Its readings, bracketing samples, onset stamps
# and offsets, throttled fraction, turn-start sample stamps and ages, and error list move with the member's phase
# on that grid.
OS_THERMAL_VIEW_KEYS = frozenset({'interval_monotonic_ns', 'sources', 'os_level_nonzero_in_episode',
                                  'episode_scope_telemetry_reason', 'onset_method'})


def _span_origin(span):
    return span[0] if isinstance(span, (list, tuple)) and len(span) == 2 and type(span[0]) is int else None


def _same(value, items):
    """A list stays a list; any tuple (a named one included) becomes a plain tuple, which prints alike."""
    return list(items) if isinstance(value, list) else tuple(items)


def _shift(value, origin):
    # Neon B4: tuples (in-memory spans) and mappings of stamps shift like lists.
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value - origin
    if isinstance(value, (list, tuple)):
        return _same(value, (_shift(v, origin) for v in value))
    if isinstance(value, dict):
        return {k: _shift(v, origin) for k, v in value.items()}
    return value


def _shift_pairs(value, origin):
    if (isinstance(value, (list, tuple)) and len(value) == 2 and isinstance(value[0], int)
            and not isinstance(value[0], bool)):
        return _same(value, (value[0] - origin, value[1]))
    if isinstance(value, (list, tuple)):
        return _same(value, (_shift_pairs(v, origin) for v in value))
    if isinstance(value, dict):
        return {k: _shift_pairs(v, origin) for k, v in value.items()}
    return value


def _is_flag(value):
    return 'flag_id' in value and 'code' in value


def rebased(value, origin):
    """``value`` with every absolute stamp rebased to ``origin`` (dropped when ``origin`` is None), and wall-clock
    fields, monitor-grid values, stamped-file digests, flag evidence and the OS-journal part of ``os_thermal``
    dropped, recursively (PR #774 final seat F3; RL-247 rounds 3 and 4)."""
    if isinstance(value, dict):
        keep = (FLAG_VIEW_KEYS if _is_flag(value) else
                ASSIST_VIEW_KEYS if value.get('schema') == ASSIST_SCHEMA else None)
        out = {}
        for k, v in value.items():
            if (k in WALL_KEYS or k in SHARED_STAMP_KEYS or k in MONITOR_KEYS or k in DIGEST_KEYS
                    or (keep is not None and k not in keep)):
                continue
            if k == 'os_thermal' and isinstance(v, dict):
                v = {name: v[name] for name in OS_THERMAL_VIEW_KEYS if name in v}
            if k == 'spans' and isinstance(v, dict):
                # Battery evidence contains two intervals on the controller clock.
                if isinstance(origin, int):
                    out[k] = {name: _shift(span, origin) for name, span in v.items()}
            elif k in ABS_STAMP_KEYS or k in PAIR_STAMP_KEYS:
                if origin is None or not isinstance(origin, int):
                    continue
                out[k] = _shift(v, origin) if k in ABS_STAMP_KEYS else _shift_pairs(v, origin)
            else:
                out[k] = rebased(v, origin)
        return out
    if isinstance(value, (list, tuple)):
        return _same(value, (rebased(v, origin) for v in value))
    return value


# RL-247 round 4 (gate G3): with a manifest ``os_journal`` the RL-145 turn prints read the L1 monitor's OS journal
# (5 s polls on the night's clock). How many of its readings fall in a turn's decode, their level shares, the level
# at the last reading before the turn and the first off reading (OS or powermetrics, whichever comes first) move
# with the turn's phase on that grid. A benign turn print keeps the rest: its own powermetrics and token prints.
RL145_OS_TURN_KEYS = frozenset({'decode_os_level_share', 'first_off'})
RL145_OS_TURN_SUBKEYS = (('start_state', 'os_level'), ('decode_readings', 'os'))


def _rl145_view(row):
    turns = row.get('turns') if isinstance(row, dict) else None
    if not isinstance(turns, list):
        return row
    out = []
    for turn in turns:
        if isinstance(turn, dict):
            turn = {k: v for k, v in turn.items() if k not in RL145_OS_TURN_KEYS}
            for key, sub in RL145_OS_TURN_SUBKEYS:
                if isinstance(turn.get(key), dict):
                    turn[key] = {k: v for k, v in turn[key].items() if k != sub}
        out.append(turn)
    return {**row, 'turns': out}


def member_origin(member):
    """A PILOT member's own origin: its episode start on the shared clock (None when unreadable)."""
    summary = member.get('summary') if isinstance(member, dict) else None
    origin = summary.get('episode_start_ns') if isinstance(summary, dict) else None
    return origin if isinstance(origin, int) and not isinstance(origin, bool) else None


def _untimed(flags):
    """PR #774 exec seat E5: a printed harvest flag without its emission stamp or interval. Per-member harvest
    stages emit in roster order, so two benign stamps bracket the stage time of the member between them."""
    if not isinstance(flags, list):
        return flags
    return [{k: v for k, v in f.items() if k not in FLAG_TIMING_KEYS} if isinstance(f, dict) else f for f in flags]


def _flag_view(flags):
    """RL-247 round 3: a printed benign harvest flag keeps what names it (:data:`FLAG_VIEW_KEYS`), whatever its
    shape; ``rebased`` also reduces any ``joulewise.flag.v1`` row it meets."""
    if not isinstance(flags, list):
        return flags
    return [{k: v for k, v in f.items() if k in FLAG_VIEW_KEYS} if isinstance(f, dict) else f for f in flags]


def seal_w1_line(run_id, record, nonbenign, withhold, origin=None):
    if run_id not in nonbenign:
        flags = record.get('harvest_flags')
        if isinstance(flags, dict) and isinstance(flags.get('flags'), list):
            record = {**record, 'harvest_flags': {**flags, 'flags': (_flag_view if withhold else _untimed)(flags['flags'])}}
        return rebased(record, origin) if withhold else record          # F3
    if withhold:
        return seal_line(run_id, record)
    flags = dict(record.get('harvest_flags') or {})
    if 'battery_discharge' in flags:
        flags['battery_discharge'] = withheld(flags['battery_discharge'])
    return {**record, 'harvest_flags': flags}


# --- the desk hook -------------------------------------------------------------------------------

def _write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n'
    temporary = path.with_name('.' + path.name + '.tmp')
    temporary.write_text(raw)
    os.replace(temporary, path)
    return hashlib.sha256(raw.encode()).hexdigest()


class DeskSeal:
    """``print_policy`` for ``align_pilot_session.desk``: (pilot, member lines) -> what may be recorded/printed.

    Writes the unsealed PILOT to ``<output>/archive/withheld/PILOT.full.json`` (``output`` is the session
    for a harvested desk, its inspection directory for ``--no-harvest``) and keeps it in ``full`` for the
    caller's in-memory gates (the v4 full-desk gate re-derives exclusion checks from the full members).
    """

    def __init__(self, plan_members, window_id_, scope, *, w1_withhold=None):
        # A list, or a zero-argument callable read when the desk applies the policy (the roster read stays
        # where the common desk reads it).
        self._plan_members = plan_members
        self.window_id = window_id_
        self.scope = scope
        self.w1_withhold = W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES if w1_withhold is None else w1_withhold
        self.full = None
        self.key = secrets.token_bytes(32)          # the caller runs the desk inside ``keyed(self.key)``

    @property
    def plan_members(self):
        members = self._plan_members() if callable(self._plan_members) else self._plan_members
        return list(members or ())

    def __call__(self, pilot, lines, *, output):
        self.full = pilot
        self._plan_members = self.plan_members      # resolve once
        digest = _write_json(Path(output) / WITHHELD_PILOT, pilot)
        _write_json(Path(output) / WITHHELD_KEY, {'schema': GUARD_SCHEMA + '.key', 'algorithm': DIGEST,
                                                  'key_hex': self.key.hex()})
        with keyed(self.key):
            return self._seal(pilot, lines, digest)

    def _seal(self, pilot, lines, digest):
        sealed = seal_pilot(pilot, self.plan_members, self.window_id, scope=self.scope, w1_withhold=self.w1_withhold)
        if self.scope == 'W1':
            nonbenign = _nonbenign(self.plan_members, pilot.get('members'))
            origins = {m.get('run_id'): member_origin(m) for m in pilot.get('members') or ()}
            lines = [(rid, seal_w1_line(rid, record, nonbenign, self.w1_withhold, origins.get(rid)))
                     for rid, record in lines]
        else:
            lines = [(rid, seal_line(rid, record)) for rid, record in lines]
        sealed['release_guard'] = {
            'schema': GUARD_SCHEMA, 'status': WITHHELD, 'window_id': self.window_id, 'scope': self.scope,
            'w1_withhold_sabotage_gpu_and_outcomes': self.w1_withhold if self.scope == 'W1' else None,
            'w1_exceptions': [e['output'] for e in W1_EXCEPTIONS if e['in_class']] if self.scope == 'W1' else None,
            'authority': 'desk-leak audit 2026-11-13; RL-149 section 3',
            'withheld_pilot': WITHHELD_PILOT, 'withheld_pilot_sha256': digest,
            'digest': DIGEST, 'digest_key': WITHHELD_KEY,
            'opens': 'release run (registered series_complete record plus lead-signed release receipt)'}
        return sealed, lines


class ReleasedDesk:
    """``print_policy`` after the registered release event: every field opens, and the desk records and prints
    that it ran released (RL-151 section 4 C4), so a forged or early release cannot pass for an ordinary desk."""

    def __init__(self, state):
        self.record = release_record(state)
        self.full = None

    def __call__(self, pilot, lines, *, output):
        self.full = pilot
        print('release_guard: released ' + json.dumps({k: self.record[k] for k in
              ('window_id', 'ruling', 'series_complete_sha256', 'release_receipt_sha256')}, sort_keys=True))
        return {**pilot, 'release_guard': self.record}, lines


def desk_policy(state, plan_members, *, w1_withhold=None):
    """The v4 desk's ``print_policy`` for ``state``: the seal, or :class:`ReleasedDesk` once released."""
    if released(state):
        return ReleasedDesk(state)
    return DeskSeal(plan_members, window_id(state), window_scope(state), w1_withhold=w1_withhold)


def benign_assist_counts(row, nonbenign):
    """W1 (PR #774 Sol F5, the C2 invariant applied to battery): with the benign battery rows printed whole, a
    window assist count over all members gives the non-benign members' assist count by subtraction, so the
    assist counts are over the benign members only and labelled so. B and unobserved counts decide eligibility
    (exclusion codes, per member already) and the bar verdict is registered, so they stay."""
    if not isinstance(row, dict):
        return row
    benign = [m for m in row.get('members') or () if isinstance(m, dict) and m.get('id') not in nonbenign]
    def count(code):
        return sum(code in (m.get('flags') or ()) for m in benign)
    from joulewise.align.apple.v4_battery import EXCLUDE, MISSING
    def any_of(codes):
        return sum(bool(set(m.get('flags') or ()) & set(codes)) or (m.get('status') not in (None, 'observed') and codes is MISSING)
                   for m in benign)
    # RL-152 section 3.2: every count beside the printed benign rows is over the benign rows; the bar verdict
    # (bar_pass, status, consequence) is computed in memory over all members and prints as a verdict.
    return {**row, 'assist_count': count('battery.assist'),
            'assist_outside_request_count': count('battery.assist_outside_request'),
            'B_count': any_of(EXCLUDE), 'unobserved_count': any_of(MISSING),
            'assist_population': 'benign', 'count_population': 'benign', 'counts_all_members': withheld(
                {k: row.get(k) for k in ('assist_count', 'assist_outside_request_count', 'B_count', 'unobserved_count')})}


def battery_print_row(state, row, plan_members):
    """The row the desk prints for a battery window: W1 under the switch prints benign-only assist counts."""
    if sealed_scope(state) == 'W1' and W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES:
        return benign_assist_counts(row, _nonbenign(plan_members))
    return row


# RL-152 section 3.4, tripwire 2, as ruled in RL-162 section 2: on a withheld member the line counts a code when
# (1) the member's own generation cannot move it and (2) it is not already printed for that member. A code on no
# list is counted, so the lists below are the codes NOT counted. Behaviour, end state and duration codes of the
# episode loop and the runner (prefixes):
KNOWN_WITHHELD_PREFIXES = (
    'episode.end_task', 'episode.max_turns', 'episode.time_guard', 'episode.deadman', 'episode.decode_budget',
    'episode.context_limit', 'episode.malformed_tool_call', 'episode.unsupported_tool_call_format',
    'episode.turn_token_budget_reached', 'turn_token_budget_reached', 'turn_budget_reached',
    'reasoning_censored_at_token_limit', 'calibration_censored_at_ceiling', 'ended_in_unclosed_reasoning',
    'cache.rebuilt_untrimmable', 'repetition.',
    'thermal.gate_timeout', 'thermal.hold_timeout', 'thermal.os_level_nonzero', 'thermal.powermetrics_non_nominal',
    # PR #774 Mythos N7: the runner's behaviour codes (a tool call's error or coerced result, a scoring error).
    # Runtime faults (episode_error, episode.interrupted, episode.g0_unreleased) are counted (RL-162 section 2).
    'tool_error', 'tool_result_coerced', 'task_scoring_error')
# RL-162 section 2's table, exact codes: battery draw, heat, waits, end state and duration, energy value, and
# routine by registration. ``battery.`` and ``contention.`` are no longer prefixes: as prefixes they hid
# ``battery.unmeasured`` and ``contention.unmeasured``, which are instrument faults and are counted.
NOT_COUNTED_CODES = frozenset({
    'battery.assist', 'battery.assist_outside_request', 'battery.member_span', 'battery.accumulator_excursion',
    'battery.accumulator_activity', 'battery.capture_pair_assist', 'meter.battery_activity',
    'thermal.stage_battery_rise',
    'thermal.os_level_nonzero', 'thermal.powermetrics_pressure_elevated', 'thermal.powermetrics_non_nominal',
    'thermal.gate_timeout', 'thermal.hold_timeout', 'contention.kernel_task_share', 'member.cooldown_cap_hit',
    'idle.waited', 'idle.wait_cap_skip', 'idle.wait_budget_skip', 'idle.wait_budget_exhausted',
    'idle.busy_fraction_exceeded',
    'member.timeout', 'member.status_not_succeeded', 'member.admission_aborted', 'member.retried',
    'segment.shorter_than_period',
    'member.anchor_energy_envelope_exceeded', 'energy.negative',
    # RL-163 section 3: member.anchor_not_bounded is counted (clock-anchor status); member.token_count_mismatch
    # is not (early end of generation moves the realized counts); calibration.refit_cache_miss is routine by
    # construction ("a record of time spent", on every member of every B6 span).
    'member.token_count_mismatch', 'calibration.refit_cache_miss',
    'contention.request_overlap',
    # PR #774 Mythos re-attack 2 M3: the runner stamps every episode with these bookkeeping codes
    # (workload.py: the summary-field and episode-interval notes, and the trace-join note the reader strips);
    # routine by registration, so a clean member counts nothing.
    'single_request_summary_fields_not_episode_metrics', 'episode_interval_excludes_scoring_and_serialization_tail',
    'power_trace_join_in_run_bundle'})
# RL-162 section 2 check 2 (the builder's placement of the non-``meter.`` DC row flags, km003c.capture_member and
# _predict via joulewise/align/energy_residual.py; to the research lead):
#   not counted, member-movable (the member's own tokens and design row): unidentified_column_used,
#     variance_roundoff_clamped, negative_prediction_variance, nonfinite_prediction (multiple_episode_ids is a
#     join fault, counted: RL-163 section 3);
#   not counted, routine by registration: uncertainty.kind_unknown (km003c always scores with
#     uncertainty_kind='diagnostic_equal_weights', so every available row carries it), uncertainty.bound_read_as_sd;
#   not counted, window-level fit flags identical on every row (the benign training fit, carried onto each row by
#     predict_episode): excluded_turn_rows=<n>, unidentified_column, zero_training_uncertainty,
#     zero_half_width_limit, variance_iteration_limit, insufficient_turns, rank_deficient_design,
#     invalid_model_shape, nonfinite_model;
#   counted (records): invalid_token_count, nonfinite_input, invalid_duration, negative_half_width,
#     missing_turn_energy. The episode flags a DC row carries are placed as above.
NOT_COUNTED_DC_CODES = frozenset({
    'unidentified_column_used', 'variance_roundoff_clamped', 'negative_prediction_variance',   # RL-163 3: multiple_episode_ids counted
    'nonfinite_prediction', 'uncertainty.kind_unknown', 'uncertainty.bound_read_as_sd', 'unidentified_column',
    'zero_training_uncertainty', 'zero_half_width_limit', 'variance_iteration_limit', 'insufficient_turns',
    'rank_deficient_design', 'invalid_model_shape', 'nonfinite_model'})
NOT_COUNTED_DC_PREFIXES = ('excluded_turn_rows=',)


def not_counted(code):
    return (code in NOT_COUNTED_CODES or code in NOT_COUNTED_DC_CODES
            or code.startswith(KNOWN_WITHHELD_PREFIXES) or code.startswith(NOT_COUNTED_DC_PREFIXES))


TOOL_PATH_CODES = ('episode.unsupported_tool_call_format', 'episode.malformed_tool_call.json')


def unlisted_codes(flags):
    """Codes counted by tripwire 2 (RL-162 section 2), before removing what is printed for the member."""
    return sorted({c for c in (_code(f) for f in flags or ()) if c and not allowed_code(c) and not not_counted(c)})


def member_counted_codes(record, source=None):
    """RL-162 section 2: one member's counted codes from its four sources (the thermal record's ``flags``, its
    ``energy_flags``, the member-scoped harvest flags and the non-``meter.`` flags of its DC row), less the codes
    already printed for it (exclusion codes, and ``meter.`` codes on its DC row; allowlisted flags are never
    counted). ``source``: ``{'harvest_flags', 'dc_flags', 'exclusion_codes'}`` (any may be missing)."""
    source = source or {}
    dc = list(source.get('dc_flags') or ())
    printed = ({_code(c) for c in (*(source.get('exclusion_codes') or ()), *(record.get('calibration_exclusions') or ()))}
               | set(_meter_codes(dc)))
    flags = [*(record.get('flags') or ()), *(record.get('energy_flags') or ()),
             *(source.get('harvest_flags') or ()), *(f for f in dc if not str(_code(f)).startswith(METER_PREFIX))]
    return [c for c in unlisted_codes(flags) if c not in printed]


def _admitted_turns(record):
    turns = record.get('turns')
    return turns if isinstance(turns, int) and turns >= 0 else len(record.get('turn_observation') or ())


def _tool_path_turns(record):
    return {int(t) for t in (str(f).rsplit(':', 1)[1] for f in record.get('flags') or ()
                             if str(f).startswith(tuple(c + ':' for c in TOOL_PATH_CODES))) if t.isdigit()}


def tool_path_fires(record):
    """RL-152 section 3.4 tripwire 1, one member, as amended by RL-162 section 1: (a) an unsupported XML or
    malformed JSON tool call on at least half of its admitted turns and on at least two; or (b) the episode ENDS
    on a refused or malformed call (the flag on its last admitted turn; turn indices are 0-based) with fewer than
    three admitted turns. On the XML path a refused call ends the episode (no tool calls, the loop breaks;
    ``workload.py``), so (a) cannot fire there (PR #774 Mythos N4)."""
    turns = _tool_path_turns(record)
    admitted = _admitted_turns(record)
    ruled = len(turns) >= 2 and 2 * len(turns) >= admitted
    ends_early = bool(turns) and admitted < 3 and max(turns) >= admitted - 1
    return ruled or ends_early


def tripwires(records, scope, nonbenign, roles=None, sources=None, *, window_harvest_flags=()):
    """RL-152 section 3.4: the two instrument-health lines, computed in memory; each prints one fact, no count
    of a withheld member. Returns (report, printed lines). ``roles`` maps id -> plan role (else the record's).

    Tool path (W1, RL-162 section 1): (a) and (b) of :func:`tool_path_fires` on any non-benign member, or (c)
    every non-benign D member with at least one admitted turn carries a tool-path flag, and there is at least
    one such member (a D member that ended at G0 has no turn and no flag, so it is not counted)."""
    report, lines = {}, []
    window_codes = unlisted_codes(window_harvest_flags)

    def counted(record):
        return member_counted_codes(record, (sources or {}).get(record.get('id')))
    if scope == 'W1':
        held = [r for r in records if r.get('id') in nonbenign]
        role = (lambda r: (roles or {}).get(r.get('id'), r.get('role')))
        d_members = [r for r in held if role(r) == 'D' and _admitted_turns(r) >= 1]
        fires = (any(tool_path_fires(r) for r in held)
                 or (len(d_members) >= 1 and all(_tool_path_turns(r) for r in d_members)))
        report['w1_non_benign_tool_path'] = {'verdict': 'to the research lead' if fires else 'within',
                                             'rule': 'RL-152 section 3.4 (chair ruling 2(d), :484-489)'}
        lines.append('W1 non-benign tool path (RL-152 section 3.4): ' + report['w1_non_benign_tool_path']['verdict'])
        benign = sum(len(counted(r)) for r in records if r.get('id') not in nonbenign)
        # RL-162 section 2: the deduplicated code names over the withheld members, no member id, no count.
        names = sorted({c for r in records if r.get('id') in nonbenign for c in counted(r)})
        verdict = 'present, to the research lead: ' + ', '.join(names) if names else 'none'
        report['unlisted_flag_codes'] = {'benign_members': benign, 'population': 'benign',
                                         'withheld_members': verdict, 'withheld_codes': names,
                                         'rule': 'RL-152 section 3.4, RL-162 section 2'}
        lines.append(f'W1 unlisted flag codes (RL-152 section 3.4): benign members {benign}; withheld members: '
                     + verdict)
    else:
        total = sum(len(counted(r)) for r in records)
        names = sorted({c for r in records for c in counted(r)})
        report['unlisted_flag_codes'] = {'all_members': total, 'population': 'all', 'codes': names,
                                         'rule': 'RL-152 section 3.4, RL-162 section 2'}
        lines.append(f'unlisted flag codes (RL-152 section 3.4): all members {total}; codes: '
                     + (', '.join(names) or 'none'))
    # RL-163 §2: window-scoped harvest faults name no member and never augment a member tally.
    report['unlisted_flag_codes']['window_harvest_codes'] = window_codes
    if window_codes:
        lines[-1] += '; window harvest codes: ' + ', '.join(window_codes)
    return report, lines


def seals_balance(state):
    """Whether the R22-3 balance print is withheld now: C/T, and W1 with the switch on (RL-149 3)."""
    scope = sealed_scope(state)
    return scope in ('C', 'T') or (scope == 'W1' and W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES)


def sealed_scope(state):
    """The scope whose extra report and prints are sealed now, or ``None`` once released."""
    return None if released(state) else window_scope(state)


# --- the shared output boundary (PR #774 Sol seat F1) ---------------------------------------------

def is_v4_session(state):
    """Whether the STORED session/registration identity is ALIGN v4 (never the entry point or its kit argument).

    Any one of: a frozen series window; a v4 session id (``align-v4-`` prefix); a registration or pack path
    under an ``align_v4`` kit; a v4 registration receipt in the session's registration directory.
    """
    state = state or {}
    if state.get('v4_series'):
        return True
    if str(state.get('session_id', '')).startswith('align-v4'):
        return True
    paths = [state.get('registration_dir'), (state.get('inputs') or {}).get('pack_root')]
    for path in paths:
        if path and any(p == 'align_v4' or p.startswith(('align_v4_', 'align-v4')) for p in Path(str(path)).parts):
            return True
    registration = state.get('registration_dir')
    if registration:
        try:
            receipt = json.loads((Path(registration) / 'registration_receipt.json').read_bytes())
        except (OSError, ValueError):
            receipt = None
        if isinstance(receipt, dict) and str(receipt.get('schema', '')).startswith('joulewise.align_v4'):
            return True
    return False


DESK_OUTPUTS = ('desk.json', 'PILOT.json', 'exclusions.json', WITHHELD_PILOT, WITHHELD_KEY)


RESTORE_STEP = ('restore the window afresh from its offload pack into a new session directory (runbook section 2: '
                'unpack against the committed finalized-manifest digest) and run the desk there once')


class SessionLock:
    """Sol audit #5: an exclusive lock on the session directory itself, held across E6's check, the harvest and
    every write, so two concurrent desks cannot both pass the check and the later one overwrite the completed
    record and key. A second desk refuses at once (``flock(LOCK_EX | LOCK_NB)`` on the directory's descriptor:
    nothing is written for the lock). It is released when the desk returns or its process dies."""

    def __init__(self, session):
        import errno
        import fcntl
        self._fd = None
        try:
            self._fd = os.open(str(session), os.O_RDONLY)
        except OSError as exc:
            raise ValueError('ALIGN v4 desk refused: could not open the session directory for locking '
                             f'(errno {exc.errno}: {exc.strerror}). Nothing was written.') from None
        try:
            fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.release()
            if exc.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                raise ValueError('ALIGN v4 desk refused: another desk holds this session. Nothing was written. Wait '
                                 'for it; a session gets one guarded harvest desk.') from None
            raise ValueError('ALIGN v4 desk refused: could not lock the session directory '
                             f'(errno {exc.errno}: {exc.strerror}). Nothing was written.') from None

    def release(self):
        if self._fd is not None:
            os.close(self._fd)              # closing the descriptor releases the flock
            self._fd = None

    def __del__(self):
        self.release()


def refuse_rerun(output):
    """PR #774 exec seat E6 and final seat F2: a guarded harvest desk runs once, on a fresh restore. It never
    overwrites an earlier run's record (desk.json, PILOT*.json, the committed exclusions source or the key that
    checks its digests), and it never starts on a session that already has an ``archive/`` (a copied sweep receipt,
    a sweep or reduce run first, or a killed harvest): the harvest would refuse ``archive_root_exists`` and spend
    the run on a program_fault record. Refused before anything is written, with the recovery step stated."""
    present = [name for name in DESK_OUTPUTS if (Path(output) / name).exists()]
    if present:
        raise ValueError('ALIGN v4 desk rerun refused: the session already holds ' + ', '.join(present)
                         + '. Recovery: ' + RESTORE_STEP + '. (--no-harvest into inspection/ stays available.)')
    if (Path(output) / 'archive').exists():
        raise ValueError('ALIGN v4 desk refused: the session already has archive/ before its harvest (a copied sweep '
                         'receipt, sweep or reduce run first, or a killed harvest). Nothing was written. Recovery: '
                         + RESTORE_STEP + '.')


def committed_exclusions(full, raw):
    """PR #774 exec seat E2: the v4 record's exclusions source. The harvest's ``exclusions.json`` carries
    ``flag_counts`` over ALL members; beside W1's printed benign harvest lines that gives the non-benign members'
    counts by subtraction (RL-151 C2/C3, RL-152 section 3.2). The committed source keeps every other field (the
    finality readers use ``members_excluded``, ``reasons`` and ``claim_usable``), withholds ``flag_counts`` and
    binds the full file by its sha256 (the full file is restricted)."""
    out = {k: v for k, v in full.items() if k != 'flag_counts'}
    out.update(flag_counts={'status': WITHHELD, 'path': 'archive/derived/exclusions.json'},
               # PR #774 final seat F1: a plain sha256 of the full file is a test for any guess of flag_counts (every
               # other byte is in this file and the harvest writes canonical JSON). The binding is the desk's keyed,
               # nonced digest of that sha256; it checks at release with the key in the withheld archive.
               committed_from={'path': 'archive/derived/exclusions.json',
                               **withheld(hashlib.sha256(raw).hexdigest()),
                               'binds': 'sha256 of the full file, under the desk key (archive/withheld/desk_seal_key.json)',
                               'rule': 'PR #774 E2, F1: flag_counts withheld before release'})
    return out


def require_guard(policy):
    """The old desk's own check (PR #774 Mythos N9): a v4 session runs only under the installed guard."""
    if not isinstance(policy, (DeskSeal, ReleasedDesk)):
        raise ValueError('ALIGN v4 session (stored identity): the desk runs only under the release guard '
                         '(joulewise.align.apple.v4_desk_seal); call align_pilot_session.desk, not _desk')
    return policy


def enforce(state, policy, plan_members):
    """The policy a v4 desk must run under: the given guard, or the guard installed now. An explicit ``None``
    installs it (it never disables protection); any other policy is refused."""
    if isinstance(policy, (DeskSeal, ReleasedDesk)):
        return policy
    if policy is None:
        return desk_policy(state, plan_members)
    raise ValueError('ALIGN v4 session (stored identity): the desk runs only under the release guard '
                     '(joulewise.align.apple.v4_desk_seal); a custom print_policy is refused')


def _thermal_desk_state(registration_dir):
    """The release-event root for the standalone thermal desk: the checkout holding its registration dir."""
    path = Path(registration_dir).resolve()
    parts = path.parts
    if len(parts) >= 4 and parts[-4:-1] == ('configs', 'campaigns', parts[-2]) and parts[-1] == 'registration':
        return {'measurement_root': str(path.parents[3])}
    return {'measurement_root': str(Path(__file__).resolve().parents[3])}


def stored_scope(tag_lists):
    """PR #774 Mythos re-attack 2 M5: the window scope from each bundle's STORED pack tag (``config.json``
    ``run_metadata.tags``: ``align-v4`` for a W1 member, ``align-v4-<window>`` for a series member;
    ``align_v4_kit.py`` and ``align_v4_series.py`` write them). Pilot and reference bundles carry pilot tags and
    say nothing. T anywhere seals as T, C or D as C; W1 only when the only v4 tag present is W1's; no readable v4
    tag at all is C (fail closed)."""
    windows = set()
    for tags in tag_lists or ():
        for tag in tags or ():
            tag = str(tag)
            if tag == 'align-v4':
                windows.add('W1')
            elif re.fullmatch(r'align-v4-[a-z]+[0-9]+', tag):
                windows.add(tag.rsplit('-', 1)[1].upper())
    if any(re.fullmatch(r'T[1-9][0-9]*', w) for w in windows):
        return 'T'
    if windows == {'W1'}:
        return 'W1'
    return 'C'


def guard_thermal_desk(result, prints, records, registration_dir, output, stored_tags=None):
    """``align_v4_thermal_desk`` output boundary (Sol F1): (PILOT, RL145_PRINTS, sealed?) to write.

    Before release the full PILOT and RL-145 prints go to ``<output>/archive/withheld/`` with the desk key; the
    written PILOT carries the C/T or W1 seal (scope from the members' windows; conditions from the records,
    an unknown condition counting as non-benign) and ``release_guard``. After release both open, with the
    released ``release_guard`` record.
    """
    state = _thermal_desk_state(registration_dir)
    if released(state):
        record = release_record(state)
        print('release_guard: released ' + json.dumps({k: record[k] for k in
              ('ruling', 'series_complete_sha256', 'release_receipt_sha256')}, sort_keys=True))
        return {**result, 'release_guard': record}, prints, False
    # PR #774 Mythos N5: W1 only when EVERY member is tagged W1; a T tag anywhere seals as T; anything else
    # (untagged, mixed, unknown) fails closed to the C seal, as window_scope does for sessions.
    windows = [None if r.get('window') is None else str(r.get('window')) for r in records]
    manifest = ('T' if any(w and re.match(r'T[1-9]', w) for w in windows) else
                'C' if any(w and re.match(r'[CD][1-9]', w) for w in windows) else None)
    # Mythos re-attack 2 M5: the bundles' stored pack tags decide; a manifest window tag can only narrow W1 to C/T.
    scope = stored_scope(stored_tags)
    if scope == 'W1' and manifest is not None:
        scope = manifest
    plan = [{'run_id': r.get('id'), 'condition': r.get('condition'), 'ordinal': r.get('ordinal')} for r in records]
    nonbenign = _nonbenign(plan)
    key = secrets.token_bytes(32)
    output = Path(output)
    digest = _write_json(output / WITHHELD_PILOT, result)
    _write_json(output / 'archive/withheld/RL145_PRINTS.full.json', prints)
    _write_json(output / WITHHELD_KEY, {'schema': GUARD_SCHEMA + '.key', 'algorithm': DIGEST, 'key_hex': key.hex()})
    thermal_keys = ('schema', 'model_windows', 'deciding_experiment', 'members', 'tool_call_flags')
    with keyed(key):
        extra = seal_extra({'thermal': {k: result[k] for k in thermal_keys if k in result},
                            'registration_diagnostics': result.get('registration_diagnostics')}, plan, scope)
        sealed = {**extra['thermal'], 'registration_diagnostics': extra['registration_diagnostics'],
                  'u3_bar': result.get('u3_bar'), 'u3_pending': result.get('u3_pending'), 'wp19': result.get('wp19'),
                  'K_session_read': withheld(result.get('K_session_read'))}
        for key_name, value in result.items():
            if key_name not in sealed and key_name not in thermal_keys:
                sealed[key_name] = withheld(value)
        rows = prints.get('members') or [] if isinstance(prints, dict) else []
        sealed_prints = {k: prints[k] for k in ('schema', 'authority', 'print_only') if k in prints}
        if scope == 'W1' and not W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES:
            sealed_prints['members'] = rows
        else:
            visible = [] if scope in ('C', 'T') else [_rl145_view(rebased(r, None)) for r in rows
                                                      if r.get('id') not in nonbenign]
            sealed_prints.update(members=visible, population='benign' if scope == 'W1' else None,
                                 withheld_members=withheld([r for r in rows if scope in ('C', 'T') or r.get('id') in nonbenign]))
        bins = {k: prints.get(k) for k in ('residual_by_decode_bin', 'residual_by_load_bin')}
        sealed_prints['residual_bins'] = withheld(bins)
    trip, lines = tripwires(records, scope, nonbenign)            # RL-152 section 3.4 (roles from the manifest)
    sealed.update(trip)
    for line in lines:
        print(line)
    sealed['release_guard'] = {
        'schema': GUARD_SCHEMA, 'status': WITHHELD, 'entry_point': 'scripts/align_v4_thermal_desk.py',
        'scope': scope, 'w1_withhold_sabotage_gpu_and_outcomes': W1_WITHHOLD_SABOTAGE_GPU_AND_OUTCOMES if scope == 'W1' else None,
        'authority': 'desk-leak audit 2026-11-13; RL-149 section 3; RL-151 section 4; PR #774 Sol F1',
        'withheld_pilot': WITHHELD_PILOT, 'withheld_pilot_sha256': digest,
        'withheld_prints': 'archive/withheld/RL145_PRINTS.full.json', 'withheld_markdown': WITHHELD_THERMAL_MD, 'digest': DIGEST, 'digest_key': WITHHELD_KEY,
        'opens': 'release run (registered series_complete record plus lead-signed release receipt)'}
    return sealed, sealed_prints, True


def sealed_markdown(sealed):
    """THERMAL.md for a sealed thermal desk: the U verdicts, the contrast verdict where it prints (W1), and each
    member's exclusion codes; every value is in PILOT.json's allowlist or withheld."""
    rows = ['# ALIGN v4 thermal desk (release guard: ' + WITHHELD + ')', '',
            '| Model/window | U1 | U2 | U3 | U4 | U5 | U6 |', '|---|---|---|---|---|---|---|']
    for key, result in (sealed.get('model_windows') or {}).items():
        rows.append('| ' + key + ' | ' + ' | '.join(str((result.get(f'U{k}') or {}).get('status')) for k in range(1, 7)) + ' |')
    contrast = sealed.get('deciding_experiment')
    if isinstance(contrast, dict) and 'verdict' in contrast:
        rows.extend(['', 'Deciding contrast: ' + str(contrast.get('verdict')) + ' (printed as registered; RL-149 section 3).'])
    rows.extend(['', '| Member | Excluded | Exclusion codes |', '|---|---|---|'])
    for member in sealed.get('members') or ():
        rows.append('| ' + str(member.get('id')) + ' | ' + str(member.get('excluded')) + ' | ' +
                    ', '.join(_strip(member.get('calibration_exclusions') or [])) + ' |')
    rows.extend(['', 'Member energy, gates, tokens and tool tables are withheld until series_complete '
                     '(archive/withheld/PILOT.full.json).', ''])
    return '\n'.join(rows)
