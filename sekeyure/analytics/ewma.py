"""
EWMA vector drift tracker and EWMA score control chart (sekeyure/analytics/ewma.py).

Pure math module: operates on NumPy arrays and score lists.
"""

from typing import Dict, Any, List, Tuple, Optional
import math
import numpy as np


class EWMADriftTracker:
    """
    Tracks drift of the feature vector relative to enrollment baseline.
    EWMA with alpha = 0.1 over stored samples.
    """

    def __init__(self, alpha: float = 0.1):
        self.alpha = alpha

    def update(
        self, current_ewma: Optional[np.ndarray], new_vector: np.ndarray
    ) -> np.ndarray:
        new_vec = np.asarray(new_vector, dtype=np.float64)
        if current_ewma is None:
            return new_vec.copy()
        return (self.alpha * new_vec) + ((1.0 - self.alpha) * np.asarray(current_ewma, dtype=np.float64))

    def compute_drift_magnitude(
        self, current_ewma: np.ndarray, baseline_mean: np.ndarray
    ) -> float:
        """
        Normalized Euclidean distance between current EWMA mean and enrollment mean.
        """
        cur = np.asarray(current_ewma, dtype=np.float64)
        base = np.asarray(baseline_mean, dtype=np.float64)
        if len(cur) != len(base):
            min_l = min(len(cur), len(base))
            cur = cur[:min_l]
            base = base[:min_l]
        diff_norm = float(np.linalg.norm(cur - base))
        base_norm = float(np.linalg.norm(base)) + 1e-6
        return float(round(diff_norm / base_norm, 4))


class EWMAControlChart:
    """
    EWMA control chart on calibrated scores.
    Monitors sustained downward degradation (drift or credential theft).
    """

    def __init__(self, lam: float = 0.2, L: float = 3.0):
        self.lam = lam
        self.L = L

    def compute_chart(
        self,
        scores: List[float],
        mu0: float,
        sigma0: float,
    ) -> Dict[str, Any]:
        """
        Computes the EWMA statistic series and LCL series for a sequence of scores.
        """
        sigma0 = max(float(sigma0), 0.03)
        mu0 = float(mu0)

        z_series: List[float] = []
        lcl_series: List[float] = []
        z_t = mu0

        factor = math.sqrt(self.lam / (2.0 - self.lam))

        for t, s in enumerate(scores, start=1):
            s = float(s)
            z_t = self.lam * s + (1.0 - self.lam) * z_t
            decay = 1.0 - ((1.0 - self.lam) ** (2 * t))
            sigma_zt = sigma0 * factor * math.sqrt(max(decay, 0.0))
            lcl_t = mu0 - self.L * sigma_zt

            z_series.append(round(z_t, 4))
            lcl_series.append(round(lcl_t, 4))

        out_of_control = False
        chart_risk = 0.0
        if z_series:
            last_z = z_series[-1]
            last_lcl = lcl_series[-1]
            out_of_control = bool(last_z < last_lcl)
            denom = max(mu0 - last_lcl, 1e-4)
            chart_risk = float(np.clip((mu0 - last_z) / denom, 0.0, 1.0))

        return {
            "center": round(mu0, 4),
            "ewma": z_series,
            "lcl": lcl_series,
            "out_of_control": out_of_control,
            "chart_risk": round(chart_risk, 4),
        }
