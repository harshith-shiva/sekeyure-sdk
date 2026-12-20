"""
Milestone 2 Unit Tests (tests/unit/test_m2.py).
Tests:
- EWMA drift tracker updates and drift magnitude
- EWMA control chart in-control, out-of-control, and single outlier robustness
- AR model fitting:
  - Inactive when history < AR_MIN_HISTORY
  - AR(2) coefficient agreement with statsmodels AutoReg
  - Forecast and risk calculation
- Risk engine amplifier bounds and bot heuristic
"""

import numpy as np
import pytest
from statsmodels.tsa.ar_model import AutoReg

from sekeyure.config import Config
from sekeyure.analytics.ewma import EWMADriftTracker, EWMAControlChart
from sekeyure.analytics.ar_model import fit_ar_model, score_ar_sample
from sekeyure.risk_engine import evaluate_risk, detect_bot


# -------------------------------------------------------------
# 1. EWMA Drift Tracker
# -------------------------------------------------------------
def test_ewma_drift_tracker():
    tracker = EWMADriftTracker(alpha=0.1)
    base = np.array([100.0, 100.0, 100.0])

    # Initial update
    cur = tracker.update(None, base)
    assert np.allclose(cur, base)
    assert tracker.compute_drift_magnitude(cur, base) == 0.0

    # Slight drift
    new_vec = np.array([110.0, 105.0, 95.0])
    cur = tracker.update(cur, new_vec)
    # Expected: 0.1 * new_vec + 0.9 * base = [101, 100.5, 99.5]
    assert np.allclose(cur, [101.0, 100.5, 99.5])
    mag = tracker.compute_drift_magnitude(cur, base)
    assert mag > 0.0


# -------------------------------------------------------------
# 2. EWMA Control Chart
# -------------------------------------------------------------
def test_ewma_control_chart():
    chart = EWMAControlChart(lam=0.2, L=3.0)
    mu0 = 0.90
    sigma0 = 0.05

    # Stationary series near baseline stays in control
    stationary = [0.89, 0.91, 0.90, 0.88, 0.92, 0.90, 0.89, 0.91]
    res_stat = chart.compute_chart(stationary, mu0, sigma0)
    assert res_stat["out_of_control"] is False
    assert res_stat["chart_risk"] == pytest.approx(0.0, abs=0.15)

    # Single outlier does not trigger out-of-control
    with_outlier = stationary + [0.65]
    res_single = chart.compute_chart(with_outlier, mu0, sigma0)
    assert res_single["out_of_control"] is False

    # Sustained downward step of -0.2 (0.70 for 8 steps) trips out-of-control
    sustained = [0.70] * 8
    res_sust = chart.compute_chart(stationary + sustained, mu0, sigma0)
    assert res_sust["out_of_control"] is True
    assert res_sust["chart_risk"] > 0.5


# -------------------------------------------------------------
# 3. AR Model & statsmodels Agreement
# -------------------------------------------------------------
def test_ar_model_inactive_on_short_series():
    short_series = [5.5] * 10
    model = fit_ar_model(short_series, min_history=15)
    assert model is None
    risk, z = score_ar_sample(5.5, model)
    assert risk == 0.0
    assert z is None


def test_ar_model_vs_statsmodels():
    """
    Generate stationary AR(2) series: y_t = 0.5 + 0.4*y_{t-1} + 0.3*y_{t-2} + e_t.
    Verify numpy least-squares coefficients match statsmodels AutoReg within tolerance.
    """
    np.random.seed(42)
    n = 100
    c = 0.5
    phi1, phi2 = 0.4, 0.3
    e = np.random.normal(0, 0.05, size=n)
    y = np.zeros(n)
    y[0] = 1.0
    y[1] = 1.0
    for t in range(2, n):
        y[t] = c + phi1 * y[t - 1] + phi2 * y[t - 2] + e[t]

    series = list(y)
    custom_model = fit_ar_model(series, min_history=15, max_order=2, window=100)
    assert custom_model is not None
    assert custom_model["p"] == 2

    # Statsmodels AutoReg fit
    sm_mod = AutoReg(series, lags=2).fit()
    sm_params = sm_mod.params  # [intercept, lag1, lag2]

    custom_beta = custom_model["beta"]
    assert np.allclose(custom_beta, sm_params, atol=0.05)


# -------------------------------------------------------------
# 4. Risk Engine Behavior
# -------------------------------------------------------------
def test_risk_engine_amplifiers_and_bot():
    cfg = Config()

    # Normal score with zero amplifiers -> allow
    dec, risk, sigs, reasons = evaluate_risk(
        score=0.92, outlier_count=0, dim=13, ar_risk=0.0, chart_risk=0.0, config=cfg
    )
    assert dec == "allow"
    assert risk < cfg.RISK_ALLOW_MAX

    # Amplifiers can only raise risk, never dilute
    dec_amp, risk_amp, _, _ = evaluate_risk(
        score=0.92, outlier_count=4, dim=13, ar_risk=0.8, chart_risk=0.8, config=cfg
    )
    assert risk_amp >= risk

    # Strongly anomalous score yields deny regardless of amplifiers
    dec_bad, risk_bad, _, _ = evaluate_risk(
        score=0.20, outlier_count=0, dim=13, ar_risk=0.0, chart_risk=0.0, config=cfg
    )
    assert dec_bad == "deny"
    assert risk_bad >= cfg.RISK_DENY_MIN

    # Bot heuristic forces deny
    bot_vec = np.array([80.0, 80.0, 80.0, 80.0, 150.0, 150.0, 150.0, 150.0, 150.0, 150.0, 70.0, 70.0, 70.0])
    is_bot, bot_reason = detect_bot(bot_vec, N=4, hold_cv_threshold=0.02)
    assert is_bot is True
    dec_bot, risk_bot, _, _ = evaluate_risk(
        score=0.99, outlier_count=0, dim=13, bot_flag=True, config=cfg
    )
    assert dec_bot == "deny"
    assert risk_bot == 1.0
