"""
Autoregressive AR(p) model on typing tempo using NumPy least squares (sekeyure/analytics/ar_model.py).

Pure math module: no statsmodels dependency at runtime.
Order p in [1, AR_MAX_ORDER] chosen by Akaike Information Criterion (AIC).
"""

from typing import List, Dict, Any, Tuple, Optional
import math
import numpy as np


def fit_ar_model(
    series: List[float],
    min_history: int = 15,
    max_order: int = 3,
    window: int = 60,
) -> Optional[Dict[str, Any]]:
    """
    Fits an AR(p) model with intercept on the tempo series via least squares.
    Returns None if len(series) < min_history.
    """
    if len(series) < min_history:
        return None

    # Use newest window points
    y = np.array(series[-window:], dtype=np.float64)
    T = len(y)

    best_aic = float("inf")
    best_p = 1
    best_beta = None
    best_sigma_r = 0.05

    for p in range(1, min(max_order, T // 3) + 1):
        N_obs = T - p
        if N_obs <= p + 1:
            continue

        # Build design matrix X: [1, y_{t-1}, ..., y_{t-p}]
        X = np.ones((N_obs, p + 1), dtype=np.float64)
        for j in range(1, p + 1):
            X[:, j] = y[p - j : T - j]

        Y = y[p:]

        beta, residuals, rank, s = np.linalg.lstsq(X, Y, rcond=None)
        preds = X @ beta
        res = Y - preds
        sse = float(np.sum(res ** 2))
        sigma2_mle = max(sse / N_obs, 1e-8)

        k = p + 1  # parameters including intercept
        aic = 2 * k + N_obs * math.log(sigma2_mle)

        if aic < best_aic:
            best_aic = aic
            best_p = p
            best_beta = beta
            dof = max(N_obs - k, 1)
            best_sigma_r = max(math.sqrt(sse / dof), 0.02)

    if best_beta is None:
        return None

    # Next-step forecast
    last_p = y[-best_p:][::-1]
    x_next = np.concatenate([[1.0], last_p])
    y_hat = float(x_next @ best_beta)

    return {
        "p": int(best_p),
        "beta": [float(b) for b in best_beta],
        "sigma_r": float(best_sigma_r),
        "forecast_next": float(round(y_hat, 4)),
        "forecast_lo": float(round(y_hat - 1.96 * best_sigma_r, 4)),
        "forecast_hi": float(round(y_hat + 1.96 * best_sigma_r, 4)),
    }


def score_ar_sample(
    y_observed: float,
    ar_model: Optional[Dict[str, Any]],
    z_free: float = 2.0,
    z_span: float = 2.0,
) -> Tuple[float, Optional[float]]:
    """
    Computes AR tempo anomaly risk and z-score for a new observed tempo.

    Returns:
        (ar_risk, z_ar)
        where ar_risk is in [0.0, 1.0], or 0.0 if ar_model is None.
    """
    if ar_model is None:
        return 0.0, None

    y_hat = float(ar_model["forecast_next"])
    sigma_r = max(float(ar_model["sigma_r"]), 0.02)

    z_ar = (float(y_observed) - y_hat) / sigma_r
    # ar_risk = clip((|z_ar| - z_free) / z_span, 0, 1)
    ar_risk = float(np.clip((abs(z_ar) - z_free) / z_span, 0.0, 1.0))
    return round(ar_risk, 4), round(z_ar, 4)
