"""
Pure Gaussian modeling module with Ledoit-Wolf shrinkage, variance flooring,
and leave-one-out (LOO) calibrated scoring (sekeyure/gaussian.py).

Pure math module: no DB or web imports.
"""

from typing import Dict, Any, List, Tuple
import time
import math
import numpy as np
from sklearn.covariance import LedoitWolf
from sekeyure.config import Config


def _compute_shrunk_cov_and_precision(
    X: np.ndarray, std_floor_ms: float = 1.5, inflation: float = 1.0
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Fits Ledoit-Wolf covariance, applies variance floor on the diagonal,
    applies inflation multiplier, and calculates precision matrix and stds.
    Returns: (mean, cov, precision, stds)
    """
    mean = np.mean(X, axis=0)
    lw = LedoitWolf()
    lw.fit(X)
    cov = lw.covariance_.copy()

    # Apply per-feature std floor on diagonal: std >= std_floor_ms
    var_floor = std_floor_ms ** 2
    for j in range(cov.shape[0]):
        if cov[j, j] < var_floor:
            cov[j, j] = var_floor

    if inflation > 1.0:
        cov = cov * inflation

    stds = np.sqrt(np.diag(cov))
    precision = np.linalg.pinv(cov)

    return mean, cov, precision, stds


def _mahalanobis_dist(x: np.ndarray, mean: np.ndarray, precision: np.ndarray) -> float:
    diff = x - mean
    d2 = float(diff.T @ precision @ diff)
    return math.sqrt(max(d2, 0.0))


def fit_gaussian(
    X: np.ndarray, config: Config = Config(), trained_at: float = None
) -> Dict[str, Any]:
    """
    Fits Gaussian model on independent view matrix X of shape (n, dim).
    Computes Leave-One-Out (LOO) distances for calibration anchors (d_med, d_p95).
    """
    X_arr = np.asarray(X, dtype=np.float64)
    n, dim = X_arr.shape

    if n < 4:
        raise ValueError(f"Need at least 4 samples to fit Gaussian profile, got {n}")

    # Determine variance inflation for early profiles (< 40 samples)
    if n < 40:
        decay = max(0.0, 1.0 - (n - config.ENROLL_SAMPLES) / 20.0)
        inflation = 1.0 + (config.ENROLL_VARIANCE_INFLATION - 1.0) * decay
    else:
        inflation = 1.0

    # Fit overall model
    mean, cov, precision, stds = _compute_shrunk_cov_and_precision(
        X_arr, std_floor_ms=config.STD_FLOOR_MS, inflation=inflation
    )

    # Compute Leave-One-Out (LOO) distances for calibration
    loo_distances: List[float] = []
    for i in range(n):
        # Samples excluding i
        X_loo = np.delete(X_arr, i, axis=0)
        loo_mean, _, loo_prec, _ = _compute_shrunk_cov_and_precision(
            X_loo, std_floor_ms=config.STD_FLOOR_MS, inflation=inflation
        )
        d_i = _mahalanobis_dist(X_arr[i], loo_mean, loo_prec)
        loo_distances.append(d_i)

    d_med = float(np.median(loo_distances))
    d_p95 = float(np.percentile(loo_distances, 95))
    if d_p95 - d_med < 1e-4:
        d_p95 = d_med + 1e-4

    model = {
        "mean": mean.tolist(),
        "precision": precision.tolist(),
        "std": stds.tolist(),
        "d_med": d_med,
        "d_p95": d_p95,
        "dim": int(dim),
        "n": int(n),
        "trained_at": float(trained_at if trained_at is not None else time.time()),
        "view": "independent",
        "inflation": float(inflation),
        "loo_distances": [float(d) for d in loo_distances],
    }
    return model


def calibrate_gaussian(d: float, d_med: float, d_p95: float) -> float:
    """Monotone map: d=0 -> 1.0, d=d_med -> 0.90, d=d_p95 -> 0.70."""
    if d <= d_med:
        score = 1.0 if d_med <= 1e-6 else 1.0 - 0.10 * (d / d_med)
    else:
        a = math.log(0.90 / 0.70) / max(d_p95 - d_med, 1e-4)
        score = 0.90 * math.exp(-a * (d - d_med))
    return float(np.clip(score, 0.0, 1.0))


def score_gaussian(
    x: np.ndarray, model: Dict[str, Any], outlier_z: float = 2.5
) -> Tuple[float, float, List[int], List[float]]:
    """
    Scores a sample vector in independent view against the fitted Gaussian model.

    Returns:
        (score, distance, outlier_positions, z_scores)
        where:
          - score: calibrated score in [0.0, 1.0]
          - distance: raw Mahalanobis distance
          - outlier_positions: indices where |z| > 2.5 (positions only, never characters)
          - z_scores: per-feature z-scores
    """
    x_arr = np.asarray(x, dtype=np.float64)
    mean = np.array(model["mean"], dtype=np.float64)
    precision = np.array(model["precision"], dtype=np.float64)
    stds = np.array(model["std"], dtype=np.float64)
    d_med = float(model["d_med"])
    d_p95 = float(model["d_p95"])

    if x_arr.shape != mean.shape:
        raise ValueError(f"Dimension mismatch: expected {mean.shape[0]}, got {x_arr.shape[0]}")

    diff = x_arr - mean
    d = _mahalanobis_dist(x_arr, mean, precision)

    # Per-feature z-scores
    z_scores = [float(diff[j] / max(stds[j], 1e-4)) for j in range(len(diff))]
    outlier_positions = [j for j, z in enumerate(z_scores) if abs(z) > outlier_z]

    score = calibrate_gaussian(d, d_med, d_p95)
    return score, d, outlier_positions, z_scores
