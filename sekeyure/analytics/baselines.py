"""
Baseline forecasting models for the analytics benchmark (sekeyure/analytics/baselines.py).

Implements Naive, MA(window), and EWMA(alpha) forecasters.
"""

from typing import List
import numpy as np


def forecast_naive(series: List[float]) -> float:
    """Naive forecaster: next value equals last observed value."""
    if not series:
        return 0.0
    return float(series[-1])


def forecast_ma(series: List[float], window: int = 5) -> float:
    """Moving Average forecaster over the last `window` points."""
    if not series:
        return 0.0
    arr = np.array(series[-window:], dtype=np.float64)
    return float(np.mean(arr))


def forecast_ewma(series: List[float], alpha: float = 0.3) -> float:
    """Exponentially Weighted Moving Average forecaster."""
    if not series:
        return 0.0
    s = float(series[0])
    for x in series[1:]:
        s = alpha * float(x) + (1.0 - alpha) * s
    return float(s)
