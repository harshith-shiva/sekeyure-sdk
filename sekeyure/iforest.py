"""
Pure Isolation Forest module with 5-fold cross-validation calibration (sekeyure/iforest.py).

Pure math module: no DB or web imports.
"""

from typing import Dict, Any, Tuple
import io
import base64
import time
import math
import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.model_selection import KFold
from sekeyure.config import Config


def fit_iforest(
    X: np.ndarray, config: Config = Config(), trained_at: float = None
) -> Dict[str, Any]:
    """
    Fits Isolation Forest on full view matrix X of shape (n, dim).
    Uses 5-fold cross-validation over the training set to obtain out-of-fold
    decision function scores for calibration anchors (s_med, s_p05).
    """
    X_arr = np.asarray(X, dtype=np.float64)
    n, dim = X_arr.shape

    if n < 5:
        raise ValueError(f"Need at least 5 samples for 5-fold CV in iforest fit, got {n}")

    n_splits = min(5, n)
    kf = KFold(n_splits=n_splits, shuffle=True, random_state=42)
    oof_scores = np.zeros(n)

    for train_idx, val_idx in kf.split(X_arr):
        clf_fold = IsolationForest(
            n_estimators=100,
            contamination="auto",
            random_state=42,
        )
        clf_fold.fit(X_arr[train_idx])
        oof_scores[val_idx] = clf_fold.decision_function(X_arr[val_idx])

    # Out-of-fold score percentiles: higher is more normal
    s_med = float(np.median(oof_scores))
    s_p05 = float(np.percentile(oof_scores, 5))
    if s_med - s_p05 < 1e-4:
        s_p05 = s_med - 1e-4

    # Fit final model on all data
    final_clf = IsolationForest(
        n_estimators=200,
        contamination="auto",
        random_state=42,
    )
    final_clf.fit(X_arr)

    # Serialize model to base64
    buf = io.BytesIO()
    joblib.dump(final_clf, buf)
    model_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    model_dict = {
        "model_blob": model_b64,
        "s_med": s_med,
        "s_p05": s_p05,
        "dim": int(dim),
        "n": int(n),
        "trained_at": float(trained_at if trained_at is not None else time.time()),
        "view": "full",
        "oof_scores": [float(s) for s in oof_scores],
    }
    return model_dict


def calibrate_iforest(raw_score: float, s_med: float, s_p05: float) -> float:
    """Monotone map: raw=s_med -> 0.90, raw=s_p05 -> 0.70, above s_med up to 1.0."""
    delta = max(s_med - s_p05, 1e-4)
    if raw_score >= s_med:
        score = 0.90 + min(0.10, 0.10 * ((raw_score - s_med) / delta))
    else:
        a = math.log(0.90 / 0.70) / delta
        score = 0.90 * math.exp(-a * (s_med - raw_score))
    return float(np.clip(score, 0.0, 1.0))


def score_iforest(
    x: np.ndarray, model_dict_or_blob: Any
) -> Tuple[float, float]:
    """
    Scores a sample vector in full view against the Isolation Forest model.

    Returns:
        (calibrated_score, raw_decision_function)
        where:
          - calibrated_score: score in [0.0, 1.0] anchored at s_med -> 0.90, s_p05 -> 0.70
          - raw_decision_function: raw float score from IsolationForest
    """
    x_arr = np.asarray(x, dtype=np.float64)
    if x_arr.ndim == 1:
        x_mat = x_arr.reshape(1, -1)
    else:
        x_mat = x_arr

    if isinstance(model_dict_or_blob, dict):
        model_b64 = model_dict_or_blob["model_blob"]
        s_med = float(model_dict_or_blob["s_med"])
        s_p05 = float(model_dict_or_blob["s_p05"])
    else:
        raise ValueError("Expected model_dict containing model_blob and calibration anchors")

    buf = io.BytesIO(base64.b64decode(model_b64.encode("utf-8")))
    clf = joblib.load(buf)

    raw_score = float(clf.decision_function(x_mat)[0])

    cal_score = calibrate_iforest(raw_score, s_med, s_p05)
    return cal_score, raw_score


def explain_iforest(x: np.ndarray, baseline: np.ndarray, model_dict: Dict[str, Any]) -> list:
    """
    Per-feature ablation: replace one timing with the user's average and re-score.
    A positive delta means that timing made the attempt look more anomalous.
    """
    clf = joblib.load(io.BytesIO(base64.b64decode(model_dict["model_blob"].encode("utf-8"))))
    batch = np.tile(np.asarray(x, dtype=np.float64), (len(x) + 1, 1))
    for j in range(len(x)):
        batch[j + 1, j] = baseline[j]
    raw = clf.decision_function(batch)
    return [float(v - raw[0]) for v in raw[1:]]
