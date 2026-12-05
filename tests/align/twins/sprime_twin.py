"""Independent fixture oracle for B11's S′ row, size run and S′₀ (RL-247 §3).

It imports neither ``v4_sprime`` nor ``rl176``. Energy is a per-second sum on
constant-per-second synthetic traces (the convention of ``rl176_twin.q_by_second``),
the pooled variance is a sum of squared deviations in exact rationals, and the
stratified rank law is enumerated assignment by assignment. S′₀'s shifts are
taken on the joules as rationals: ln(J / N) − ln(49/48) against ln(J_b / N) orders
as J · 48/49 against J_b, so a tie at the margin stays a tie.
"""

from fractions import Fraction
from itertools import product
from math import exp, isfinite, lcm, log

NS = 1_000_000_000


def row(episode, n_chunk, watts):
    """``(y, None)`` or ``(None, reason)``; ``watts[k]`` is the power over second [k - 1, k)."""
    joules, reason = row_energy(episode, watts)
    # After the finite-row rule a total is finite and positive, so its score is finite (the scorer's second
    # check on y cannot fire); a total that underflows J / N to zero raises in both.
    return (None, reason) if joules is None else (log(joules / n_chunk), None)


def row_energy(episode, watts):
    """``(joules, None)`` or ``(None, reason)``: the row's GPU joules, before the score's log."""
    turn = episode.turns[0]
    first = turn.first_token_ns
    if first is None:
        return None, 'first_token_stamp_missing'
    marks = [f for f in episode.flags if f.startswith('first_token_clock_outside_turn')]
    if 'first_token_clock_outside_turn:0' in marks or (
            marks == ['first_token_clock_outside_turn'] and first in (turn.start_ns, turn.end_ns)):
        return None, 'first_token_stamp_clamped'
    thermal = episode.hardware.get('thermal') or {}
    if 'thermal.state_unobserved' in list(episode.flags) + list(thermal.get('flags') or []):
        return None, 'holds_suppressed'
    rows = list(thermal.get('intervals') or [])
    if any(r['kind'] == 'G0' for r in rows) and thermal.get('episode_reference') is None:
        return None, 'holds_suppressed'
    starts = sorted(r['start_ns'] for r in rows if r['kind'] == 'H' and r['turn'] == 0)
    if not starts:
        return None, 'turn0_ended_before_hold'
    joules = sum(watts[t // NS + 1] for t in range(first, starts[0], NS))
    if not isfinite(joules) or joules <= 0:          # B11's finite-row rule, as the scorer applies it
        return None, 'energy_not_finite'
    return joules, None


def bracket(groups, with_row, eligible):
    """``(bracket word, number of windows)`` from per-(window, pair) lists of y."""
    ss, df = Fraction(0), 0
    for values in groups:
        if len(values) > 1:
            exact = [Fraction(v) for v in values]
            centre = sum(exact) / len(exact)
            ss += sum((v - centre) * (v - centre) for v in exact)
            df += len(exact) - 1
    if not df:
        return 'not_evaluable', 0
    variance = ss / df
    word = ('at_or_under_1_percent' if variance <= Fraction(1, 10_000) else
            'at_or_under_2_percent' if variance <= Fraction(4, 10_000) else 'above_2_percent')
    share = Fraction(with_row, eligible)
    windows = (2 if variance <= Fraction(1, 10_000) and share >= Fraction(3, 4) else
               3 if variance <= Fraction(4, 10_000) and share >= Fraction(1, 2) else 0)
    return word, windows


def _half_wins(value, others):
    return sum(2 if value > o else 1 if value == o else 0 for o in others)


def tails(strata):
    """Exact (upper, lower) tails of the sum over strata of the instructed member's rank share."""
    scale = lcm(*(2 * len(benign) for _, benign in strata))
    options, observed = [], 0
    for value, benign in strata:
        everyone = [value, *benign]
        unit = scale // (2 * len(benign))
        shares = [_half_wins(v, everyone[:i] + everyone[i + 1:]) * unit for i, v in enumerate(everyone)]
        options.append(shares)
        observed += shares[0]
    sums = [sum(choice) for choice in product(*options)]
    return (Fraction(sum(s >= observed for s in sums), len(sums)),
            Fraction(sum(s <= observed for s in sums), len(sums)))


def s_prime_zero(strata):
    """``strata``: ``[(instructed joules, [benign joules, ...]), ...]``, each with at least four benign rows."""
    if len(strata) < 8:
        return 'S′₀ NOT EVALUABLE', None
    exact = [(Fraction(j), [Fraction(b) for b in benign]) for j, benign in strata]
    up_delta, down_delta = tails([(j * Fraction(48, 49), b) for j, b in exact])     # instructed y − δ
    up_minus, _ = tails([(j * Fraction(49, 48), b) for j, b in exact])              # instructed y + δ
    alpha = Fraction(1, 20)
    word = ('S′₀ EXCEEDS' if up_delta <= alpha else
            'S′₀ EQUIVALENT' if down_delta <= alpha and up_minus <= alpha else 'S′₀ INCONCLUSIVE')
    mean_d = sum(log(j) - sum(map(log, b)) / len(b) for j, b in strata) / len(strata)
    return word, {'delta_upward': up_delta, 'delta_downward': down_delta, 'minus_delta_upward': up_minus,
                  'estimate_percent': 100 * (exp(mean_d) - 1)}
