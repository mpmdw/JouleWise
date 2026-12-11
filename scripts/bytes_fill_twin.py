"""Paper fill reader dependencies copied from scripts/bytes_twin.py at e44018e.

Keep the registered arithmetic identical to the source when updating the reader.
"""
from __future__ import annotations

import math
import statistics
import sys

DECODE_STEPS = 512            # decode forward passes in the measured request (Addendum 5 item 4)

ALPHA = 0.05

ROSTER = {
    "qwen3-1.7b-4bit": {"kind": "fit", "tier": True},
    "qwen3-4b-4bit": {"kind": "fit", "tier": True},
    "qwen3-8b-4bit": {"kind": "fit", "tier": True},
    "qwen3-14b-4bit": {"kind": "dense", "tier": True},
    "qwen3-32b-4bit": {"kind": "dense", "tier": True},
    "llama-3.3-70b-instruct-4bit": {"kind": "dense", "tier": False},
    "qwen3-8b-8bit": {"kind": "dense", "tier": False},
    "qwen3-30b-a3b-4bit": {"kind": "moe", "tier": True},
    "qwen3-next-80b-a3b-instruct-4bit": {"kind": "moe", "tier": False},
    "qwen3.5-122b-a10b-4bit": {"kind": "moe", "tier": False},
}

FIT_SET = tuple(name for name, spec in ROSTER.items() if spec["kind"] == "fit")

TIER = tuple(name for name, spec in ROSTER.items() if spec["tier"])


def _betacf(a: float, b: float, x: float) -> float:
    # Lentz reciprocal underflow guard: 1e-300 stays representable on inversion and is
    # hundreds of orders below any printed digit; this is not an agreement bar.
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        # Below binary64 epsilon at 1: effectively require an exactly converged
        # update, far below the four-decimal printed t digit (not an agreement bar).
        if abs(delta - 1.0) < 1e-16:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                     + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_cdf(t: float, df: float) -> float:
    x = df / (df + t * t)
    tail = 0.5 * betainc(df / 2.0, 0.5, x)
    return 1.0 - tail if t > 0 else tail


def t_quantile(p: float, df: int) -> float:
    """Inverse Student t CDF by bisection (p in (0.5, 1))."""
    if not 0.5 < p < 1.0 or df < 1:
        raise ValueError("t quantile needs 0.5 < p < 1 and df >= 1")
    lo, hi = 0.0, 10.0
    while t_cdf(hi, df) < p:
        hi *= 2.0
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        # Bisection stops within a few double ulps, eleven orders below printed t precision.
        if hi - lo < 1e-15 * max(1.0, hi):
            break
    return 0.5 * (lo + hi)


def t_two_sided(alpha: float, df: int) -> float:
    return t_quantile(1.0 - alpha / 2.0, df)


def _solve(matrix, rhs):
    n = len(matrix)
    # As bytes_analysis._inverse: n-step roundoff is n * epsilon * max|matrix entry|.
    pivot_noise = n * sys.float_info.epsilon * max(abs(v) for row in matrix for v in row)
    a = [list(map(float, row)) + [float(v)] for row, v in zip(matrix, rhs)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) <= pivot_noise:
            raise ValueError("singular design")
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(n):
            if r != col:
                f = a[r][col] / a[col][col]
                for c in range(col, n + 1):
                    a[r][c] -= f * a[col][c]
    return [a[i][n] / a[i][i] for i in range(n)]


def _inverse(matrix):
    n = len(matrix)
    return [list(col) for col in zip(*[_solve(matrix, [1.0 if i == j else 0.0 for i in range(n)])
                                       for j in range(n)])]


def ols(rows, y):
    """OLS of y on [1, *row] for each row; returns coefficients, covariance and residual stats."""
    n, p = len(rows), len(rows[0]) + 1
    if n < p:
        raise ValueError("fewer points than coefficients")
    design = [[1.0, *map(float, row)] for row in rows]
    xtx = [[math.fsum(design[i][a] * design[i][b] for i in range(n)) for b in range(p)] for a in range(p)]
    xty = [math.fsum(design[i][a] * y[i] for i in range(n)) for a in range(p)]
    coef = _solve(xtx, xty)
    fitted = [math.fsum(c * v for c, v in zip(coef, row)) for row in design]
    resid = [yi - fi for yi, fi in zip(y, fitted)]
    df = n - p
    rss = math.fsum(r * r for r in resid)
    s2 = rss / df if df > 0 else None
    inv = _inverse(xtx)
    cov = [[(s2 * inv[a][b]) if s2 is not None else None for b in range(p)] for a in range(p)]
    # HC3 (Addendum 7 D1): (X'X)^-1 X' diag(e_i^2 / (1 - h_ii)^2) X (X'X)^-1
    leverage = [math.fsum(design[i][a] * inv[a][b] * design[i][b] for a in range(p) for b in range(p)) for i in range(n)]
    weights = [(e / (1.0 - h)) ** 2 if h < 1.0 else float("inf") for e, h in zip(resid, leverage)]
    meat = [[math.fsum(design[i][a] * weights[i] * design[i][b] for i in range(n)) for b in range(p)] for a in range(p)]
    half = [[math.fsum(inv[a][c] * meat[c][b] for c in range(p)) for b in range(p)] for a in range(p)]
    cov_hc3 = [[math.fsum(half[a][c] * inv[c][b] for c in range(p)) for b in range(p)] for a in range(p)]
    # Addendum 9 item 3: A = (X'X)^-1 X' maps the points to the coefficients (beta = A y); row j of A
    # is coefficient j's weights over the n points.
    a_matrix = [[math.fsum(inv[a][c] * design[i][c] for c in range(p)) for i in range(n)] for a in range(p)]
    return {"coef": coef, "cov": cov, "cov_hc3": cov_hc3, "leverages": leverage,
            "xtx_inv": inv, "A": a_matrix, "s2": s2, "df": df, "n": n, "p": p, "rss": rss,
            "fitted": fitted, "residuals": resid}


def ols_predict(fit, row):
    """Prediction at row: OLS and HC3 standard errors of the mean and of a new observation.

    Under HC3 the coefficient part is x' V_HC3 x; the new observation's own error variance is the
    residual mean square s2, as in the OLS prediction interval (HC3 is a covariance of the
    coefficients and defines no other estimate of the error variance; B3 agreement round, replacing
    the twin's earlier mean of the HC3-weighted squared residuals).
    """
    x = [1.0, *map(float, row)]
    p = len(x)
    yhat = math.fsum(c * v for c, v in zip(fit["coef"], x))
    lever = math.fsum(x[a] * fit["xtx_inv"][a][b] * x[b] for a in range(p) for b in range(p))
    var_hc3 = math.fsum(x[a] * fit["cov_hc3"][a][b] * x[b] for a in range(p) for b in range(p))
    s2 = fit["s2"]
    return {"yhat": yhat, "leverage": lever,
            "se_mean": math.sqrt(s2 * lever) if s2 is not None else None,
            "se_pred": math.sqrt(s2 * (1.0 + lever)) if s2 is not None else None,
            "se_mean_hc3": math.sqrt(max(var_hc3, 0.0)),
            "se_pred_hc3": math.sqrt(max(var_hc3, 0.0) + (s2 or 0.0))}


def coef_interval(fit, index, alpha):
    """Addendum 7 D1: HC3 is the primary interval; the OLS interval is printed beside, labelled."""
    value = fit["coef"][index]
    out = {"value": value, "df": fit["df"], "se_method": "HC3"}
    if fit["df"] < 1 or fit["cov"][index][index] is None:
        out.update({"half_width": None, "lower": None, "upper": None, "ols": None})
        return out
    t = t_two_sided(alpha, fit["df"])
    half = t * math.sqrt(max(fit["cov_hc3"][index][index], 0.0))
    half_ols = t * math.sqrt(max(fit["cov"][index][index], 0.0))
    out.update({"half_width": half, "lower": value - half, "upper": value + half,
                "ols": {"se_method": "OLS", "half_width": half_ols, "lower": value - half_ols, "upper": value + half_ols}})
    return out

INTERVAL_SCOPE = "statistical; conditional on the mapped meter energies"            # Addendum 9 item 2

OFFSET_SCOPE = "coherent meter label offset delta >= 0, a labelled alternative; regressors as observed"

OFFSET_DELTA_BOUND_MS = (22, 25)

OFFSET_DISCLOSURE = ("The meter-to-host label offset delta has not been measured (block-6 M13); its structural "
                     "bound is one sample period plus the poll round trip, "
                     f"{OFFSET_DELTA_BOUND_MS[0]} to {OFFSET_DELTA_BOUND_MS[1]} ms on the recorded 50 SPS streams. "
                     "d_beta_d_delta_per_ms is the sensitivity of each coefficient to delta, so a later "
                     "measurement of delta applies without a new rule.")


def zero_sign_decision(lower, upper):
    """The zero/sign statement an interval makes: positive, negative, or contains zero."""
    if lower is None or upper is None:
        return None
    if lower > 0.0:
        return "positive"
    if upper < 0.0:
        return "negative"
    return "contains zero"


def offset_alternative(fit, index, interval, points_offset, unit):
    """Addendum 9 item 3: beta_j +/- (t SE_j + C_j), C_j = sum_i |A_ji| x bound_w_i, where bound_w_i is the
    point's coherent-offset bound in watts (pass-averaged joules over the point's mean decode time, the
    same ratio of means as its power; cold disposition M1), and item 4: dbeta_j/ddelta = sum_i A_ji x
    sens_w_i / T_i per second, printed per ms.  points_offset: per point (in the fit's row order)
    {"bound_w", "sensitivity_w", "T", "bound_flag", "sensitivity_flag"}.  A non-finite or missing
    bound gives the systematics flag and keeps the registered interval (L1/L2); a non-finite
    sensitivity gives the sensitivity flag; neither refuses."""
    weights = fit["A"][index]
    out = {"coefficient_C": None, "offset_lower": None, "offset_upper": None, "offset_decision": None,
           "offset_ols_lower": None, "offset_ols_upper": None, "offset_ols_decision": None,
           "d_beta_d_delta_per_ms": None, "sensitivity_units": (unit + " per ms").strip(),
           "coefficient_decision": zero_sign_decision(interval.get("lower"), interval.get("upper")),
           "systematics_flag": None, "sensitivity_flag": None}
    bound_flags = [p["bound_flag"] for p in points_offset if p.get("bound_flag")]
    if bound_flags:
        out["systematics_flag"] = "; ".join(sorted(set(bound_flags)))
    elif any(not is_number(p.get("bound_w")) or p["bound_w"] < 0 for p in points_offset):
        out["systematics_flag"] = "meter offset bound missing or invalid for a point"
    elif interval.get("half_width") is not None:
        c = math.fsum(abs(w) * p["bound_w"] for w, p in zip(weights, points_offset))
        value = interval["value"]
        out.update({"coefficient_C": c,
                    "offset_lower": value - (interval["half_width"] + c), "offset_upper": value + (interval["half_width"] + c),
                    "offset_ols_lower": value - (interval["ols"]["half_width"] + c),
                    "offset_ols_upper": value + (interval["ols"]["half_width"] + c)})
        out["offset_decision"] = zero_sign_decision(out["offset_lower"], out["offset_upper"])
        out["offset_ols_decision"] = zero_sign_decision(out["offset_ols_lower"], out["offset_ols_upper"])
    sens_flags = [p["sensitivity_flag"] for p in points_offset if p.get("sensitivity_flag")]
    if sens_flags:
        out["sensitivity_flag"] = "; ".join(sorted(set(sens_flags)))
    elif any(not is_number(p.get("sensitivity_w")) or not is_number(p.get("T")) or p["T"] <= 0 for p in points_offset):
        out["sensitivity_flag"] = "meter offset sensitivity missing or non-finite for a point"
    else:
        out["d_beta_d_delta_per_ms"] = math.fsum(w * p["sensitivity_w"] / p["T"] for w, p in zip(weights, points_offset)) / 1000.0
    return out


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def resident_adds_nothing(lower, upper, value):
    """R5: "resident adds nothing" when rho's interval contains 0 or rho <= 0."""
    return bool(lower is None or lower <= 0.0 <= upper or value <= 0)


def h2_fits(points, alpha, *, rails_power=None, offset_terms_apply=False):
    """points: {model: {"P", "BW", "R_over_tau", "P_half_width", "T", "offset": {...}}}; alpha the
    Bonferroni level.  offset_terms_apply: Addendum 9's labelled alternative beside every coefficient
    (DC input and rest; rails has no C term)."""
    names = sorted(n for n in points if points[n].get("status", "ok") == "ok")
    out = {"models": names, "n": len(names), "alpha": alpha, "se_method": "HC3 primary, OLS beside",
           "one_pass_models": sorted(n for n in names if points[n].get("one_pass_after_refusal")),
           "interval_scope": INTERVAL_SCOPE}
    if offset_terms_apply:
        out.update({"offset_scope": OFFSET_SCOPE, "offset_disclosure": OFFSET_DISCLOSURE,
                    "offset_delta_structural_bound_ms": list(OFFSET_DELTA_BOUND_MS)})
    # Addendum 7 D9 (b): a fit is printed as primary only when n - p >= 2.
    if len(names) < 4:
        out["status"] = "refused_n_minus_p_below_2"
        return out

    def interval(fit, index, fit_names, unit):
        """coef_interval plus, at DC input and rest, Addendum 9's alternative and both decisions."""
        iv = coef_interval(fit, index, alpha)
        iv["decision"] = zero_sign_decision(iv.get("lower"), iv.get("upper"))
        if offset_terms_apply:
            iv["offset"] = offset_alternative(fit, index, iv, [points[n]["offset"] for n in fit_names], unit)
        return iv
    def details(fit, fit_names):
        # Intermediate fit outputs let the agreement suite audit the entire printed fit,
        # including covariances and labelled OLS errors, not only selected coefficients.
        return {"n": fit["n"], "p": fit["p"], "df": fit["df"], "se_method": "HC3",
                "coefficients": fit["coef"], "covariance": fit["cov_hc3"], "ols_covariance": fit["cov"],
                "standard_errors": [math.sqrt(max(0, fit["cov_hc3"][i][i])) for i in range(fit["p"])],
                "ols_standard_errors": [math.sqrt(max(0, fit["cov"][i][i])) for i in range(fit["p"])],
                "mse": fit["s2"], "critical": t_two_sided(alpha, fit["df"]),
                "family_size": round(ALPHA / alpha), "models": fit_names}
    y = [points[n]["P"] for n in names]
    bw = [points[n]["BW"] for n in names]
    rt = [points[n]["R_over_tau"] for n in names]
    simple = ols([[b] for b in bw], y)
    out["simple"] = {"P0_w": simple["coef"][0], "P0": interval(simple, 0, names, "W"),
                     "details": details(simple, names),
                     "epsilon_j_per_GB": interval(simple, 1, names, "J/GB"),
                     "df": simple["df"], "s2": simple["s2"], "residuals": dict(zip(names, simple["residuals"]))}
    if len(names) >= 5:
        ext = ols([[b, r] for b, r in zip(bw, rt)], y)
        rho = interval(ext, 2, names, "J/GB")
        out["resident_extended"] = {"P0_w": ext["coef"][0], "P0": interval(ext, 0, names, "W"),
                                    "details": details(ext, names),
                                    "epsilon_j_per_GB": interval(ext, 1, names, "J/GB"),
                                    "rho_j_per_GB": rho, "df": ext["df"], "s2": ext["s2"],
                                    "resident_adds_nothing": resident_adds_nothing(rho["lower"], rho["upper"], rho["value"])}
        if offset_terms_apply:
            # Addendum 9 item 3: "resident adds nothing" is also decided under the offset interval.
            o = rho["offset"]
            out["resident_extended"]["resident_adds_nothing_offset"] = (
                None if o["coefficient_C"] is None else resident_adds_nothing(o["offset_lower"], o["offset_upper"], rho["value"]))
    tier = [n for n in names if n in TIER]
    if len(tier) >= 5:
        tfit = ols([[points[n]["BW"], points[n]["R_over_tau"]] for n in tier], [points[n]["P"] for n in tier])
        deviations = {}
        for n in names:
            if n in TIER:
                continue
            pred = ols_predict(tfit, [points[n]["BW"], points[n]["R_over_tau"]])
            t = t_two_sided(alpha, tfit["df"])
            half = t * pred["se_pred_hc3"] + points[n]["P_half_width"]
            half_ols = (t * pred["se_pred"] if pred["se_pred"] is not None else 0.0) + points[n]["P_half_width"]
            dev = points[n]["P"] - pred["yhat"]
            deviations[n] = {"deviation_w": dev, "predicted_w": pred["yhat"], "measured_w": points[n]["P"],
                             "half_width_w": half, "lower_w": dev - half, "upper_w": dev + half,
                             "se_method": "HC3", "se_pred_hc3_w": pred["se_pred_hc3"],
                             "ols": {"se_method": "OLS", "half_width_w": half_ols, "lower_w": dev - half_ols,
                                     "upper_w": dev + half_ols, "se_pred_w": pred["se_pred"]},
                             "measured_half_width_w": points[n]["P_half_width"],
                             "sign": "+" if dev > 0 else "-" if dev < 0 else "0"}
        out["tier"] = {"models": tier, "P0_w": tfit["coef"][0], "P0": interval(tfit, 0, tier, "W"),
                       "details": details(tfit, tier),
                       "epsilon_j_per_GB": interval(tfit, 1, tier, "J/GB"),
                       "rho_j_per_GB": interval(tfit, 2, tier, "J/GB"), "df": tfit["df"], "s2": tfit["s2"],
                       "deviations": deviations}
    loo = {}
    for n in names:
        rest = [m for m in names if m != n]
        if len(rest) < 3:
            continue
        fit = ols([[points[m]["BW"]] for m in rest], [points[m]["P"] for m in rest])
        pred = ols_predict(fit, [points[n]["BW"]])
        loo[n] = {"predicted_w": pred["yhat"], "measured_w": points[n]["P"], "residual_w": points[n]["P"] - pred["yhat"]}
    out["leave_one_out"] = loo
    if rails_power is not None and len(names) >= 5:
        pr = [rails_power[n] for n in names]
        if all(is_number(v) for v in pr):
            lam = ols([[b, p] for b, p in zip(bw, pr)], y)
            out["rest_model"] = {"c_w": lam["coef"][0], "c": interval(lam, 0, names, "W"),
                                 "details": details(lam, names), "correlation_r": statistics.correlation(bw, pr),
                                 "epsilon_rest_j_per_GB": interval(lam, 1, names, "J/GB"),
                                 "lambda": interval(lam, 2, names, ""), "df": lam["df"], "s2": lam["s2"],
                                 "vif_BW_and_P_rails": vif(bw, pr), "word_drawn": None}
    out["status"] = "ok"
    return out


def vif(xs, zs):
    """Variance inflation factor of two regressors (the same for both): 1 / (1 - R^2 of x on z)."""
    fit = ols([[z] for z in zs], xs)
    mean = statistics.fmean(xs)
    tss = math.fsum((x - mean) ** 2 for x in xs)
    if tss <= 0:
        return None
    r2 = 1.0 - fit["rss"] / tss
    return float("inf") if r2 >= 1.0 else 1.0 / (1.0 - r2)


def h2_primary_count(points, boundary):
    """k: the H2 intervals printed as primary for one boundary (CHOICES.md)."""
    names = [n for n in points if points[n].get("status", "ok") == "ok"]
    if len(names) < 4:
        return 0
    k = 1                                             # simple epsilon
    if len(names) >= 5:
        k += 2                                        # extended epsilon, rho
    tier = [n for n in names if n in TIER]
    if len(tier) >= 5:
        k += 2 + len([n for n in names if n not in TIER])   # tier epsilon, rho, and each deviation
    if boundary == "rest" and len(names) >= 5:
        k += 2                                        # epsilon_rest, lambda
    return k
