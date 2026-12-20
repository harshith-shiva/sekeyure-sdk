"""
Pure risk calculation and decision engine (sekeyure/risk_engine.py).

Combines ML anomaly score, AR tempo risk, EWMA control chart risk, outlier
pattern risk, and bot heuristics into calibrated risk and explainable reasons.
Pure module: no DB or web imports.
"""

from typing import List, Dict, Any, Tuple, Optional
import numpy as np
from sekeyure.config import Config


def detect_bot(full_vector: np.ndarray, N: int, hold_cv_threshold: float = 0.02) -> Tuple[bool, Optional[str]]:
    """
    Bot detection heuristic:
    - Coefficient of variation (std / mean) of hold times < hold_cv_threshold (0.02)
    - Or all dd inter-key intervals identical (variance == 0)
    """
    if N < 2:
        return False, None

    hold = full_vector[:N]
    mean_hold = float(np.mean(hold))
    if mean_hold > 0:
        cv_hold = float(np.std(hold) / mean_hold)
        if cv_hold < hold_cv_threshold:
            return True, "automation_suspected"

    if N > 2:
        dd = full_vector[N : 2 * N - 1]
        if np.allclose(dd, dd[0], atol=1e-4):
            return True, "automation_suspected"

    return False, None


def combine_scores(score_gaussian: float, score_iforest: Optional[float], iforest_weight: float) -> float:
    """S = w * S_iforest + (1 - w) * S_gaussian. Gaussian only until a forest exists."""
    if score_iforest is None:
        return float(score_gaussian)
    w = float(np.clip(iforest_weight, 0.0, 1.0))
    return float(w * score_iforest + (1.0 - w) * score_gaussian)


def evaluate_risk(
    score: float,
    outlier_count: int,
    dim: int,
    ar_risk: float = 0.0,
    chart_risk: float = 0.0,
    bot_flag: bool = False,
    outlier_positions: List[int] = None,
    z_ar: Optional[float] = None,
    config: Config = Config(),
) -> Tuple[str, float, Dict[str, Any], List[str]]:
    """
    Pure risk evaluation per Section 9.

    Returns:
        (decision, risk, signals, reasons)
        where decision is one of: 'allow', 'step_up', 'deny'
    """
    if outlier_positions is None:
        outlier_positions = []

    model_risk = 1.0 - float(score)

    if dim > 0:
        ratio = (float(outlier_count) / float(dim)) / config.RISK_OUTLIER_NORM
        outlier_risk = float(np.clip(ratio, 0.0, 1.0))
    else:
        outlier_risk = 0.0

    raw_ar = float(ar_risk) if ar_risk is not None else 0.0
    raw_chart = float(chart_risk) if chart_risk is not None else 0.0

    # Risk combination: amplifiers can only raise risk
    contributions = {
        "model": model_risk,
        "ar": config.RISK_WEIGHT_AR * raw_ar,
        "chart": config.RISK_WEIGHT_CHART * raw_chart,
        "outlier": config.RISK_WEIGHT_OUTLIER * outlier_risk,
    }
    risk = float(np.clip(sum(contributions.values()), 0.0, 1.0))

    signals = {
        "score": round(float(score), 4),
        "model_risk": round(model_risk, 4),
        "ar_risk": round(raw_ar, 4),
        "chart_risk": round(raw_chart, 4),
        "outlier_risk": round(outlier_risk, 4),
        "outlier_count": int(outlier_count),
        "bot_flag": bool(bot_flag),
        "contributions": {k: round(v, 4) for k, v in contributions.items()},
    }

    reasons: List[str] = []

    # Check bot flag first
    if bot_flag:
        return "deny", 1.0, signals, ["automation_suspected: Keystroke intervals are unnaturally uniform"]

    # Decision by threshold
    if risk < config.RISK_ALLOW_MAX:
        decision, limit = "allow", f"below the allow limit {config.RISK_ALLOW_MAX:.2f}"
    elif risk < config.RISK_DENY_MIN:
        decision, limit = "step_up", f"between {config.RISK_ALLOW_MAX:.2f} and {config.RISK_DENY_MIN:.2f}"
    else:
        decision, limit = "deny", f"at or above the deny limit {config.RISK_DENY_MIN:.2f}"
    names = {"model": "rhythm mismatch", "ar": "unusual overall speed",
             "chart": "recent score drift", "outlier": "outlier keys"}
    top = max(contributions, key=contributions.get)
    reasons.append(f"Risk {risk:.2f} is {limit} (match score {score:.2f})")
    if decision != "allow":
        reasons.append(f"Largest contributor: {names[top]} (+{contributions[top]:.2f})")

    # Amplifying explanations
    if raw_ar > 0.3 and z_ar is not None:
        reasons.append(f"Overall speed is {round(abs(z_ar), 1)}σ off your recent trend")

    if raw_chart > 0.3:
        reasons.append("Sustained downward drift observed across recent logins")

    if outlier_positions:
        # 1-indexed human positions
        pos_display = ", ".join(str(p + 1) for p in outlier_positions[:4])
        reasons.append(f"Key-time pattern on key positions {pos_display} is unusual")

    return decision, risk, signals, reasons
