"""
User-tunable settings: bounds, plain-language meaning and validation.
"""

from typing import Any, Dict, List

from sekeyure.config import Config

# key: (label, min, max, step, help). Integers are those with step == 1.
NUMERIC = {
    "IFOREST_WEIGHT": ("Isolation Forest weight", 0.5, 0.95, 0.05, "Share of the combined score from Isolation Forest. Gaussian gets the rest."),
    "RISK_ALLOW_MAX": ("Allow below risk", 0.05, 0.9, 0.01, "Higher lets more attempts in without a second step."),
    "RISK_DENY_MIN": ("Deny at risk", 0.1, 0.99, 0.01, "Lower denies sooner. Must be above the allow limit."),
    "IFOREST_MIN_SAMPLES": ("Samples before Isolation Forest", 20, 100, 1, "Stored samples needed before the forest joins the score."),
    "RISK_WEIGHT_AR": ("Typing speed (AR) weight", 0.0, 1.0, 0.05, "Most risk an unusual overall speed can add."),
    "AR_Z_FREE": ("Speed tolerance (z)", 0.5, 5.0, 0.25, "Speed within this many standard deviations adds nothing."),
    "AR_Z_SPAN": ("Speed ramp (z)", 0.5, 5.0, 0.25, "Extra deviations needed to reach full speed risk."),
    "RISK_WEIGHT_CHART": ("Drift chart weight", 0.0, 1.0, 0.05, "Most risk a falling score trend can add."),
    "EWMA_LAMBDA": ("Chart smoothing λ", 0.05, 1.0, 0.05, "Higher reacts faster to the latest score."),
    "CHART_L": ("Control limit width L", 1.0, 5.0, 0.25, "Higher tolerates a bigger drop before the chart trips."),
    "RISK_WEIGHT_OUTLIER": ("Outlier key weight", 0.0, 1.0, 0.05, "Most risk that odd individual keys can add."),
    "OUTLIER_Z": ("Outlier limit |z|", 1.5, 5.0, 0.25, "A timing this far from your average counts as an outlier."),
    "RISK_OUTLIER_NORM": ("Outlier share for full risk", 0.05, 1.0, 0.05, "Fraction of outlier timings that gives full outlier risk."),
    "BOT_HOLD_CV_THRESHOLD": ("Bot uniformity limit", 0.0, 0.1, 0.005, "Key holds more uniform than this are treated as automation."),
    "GAUSSIAN_STORE_THRESHOLD": ("Auto-learn score (Gaussian phase)", 0.3, 1.0, 0.01, "An allowed login is learned only at or above this score."),
    "IFOREST_STORE_THRESHOLD": ("Auto-learn score (combined phase)", 0.3, 1.0, 0.01, "Same, once both models are active."),
    "STEPUP_STORE_FLOOR": ("Code-confirmed learning floor", 0.0, 1.0, 0.05, "Attempts below this are never learned after a one-time code."),
}
CONFIRM_MODES = ("otp", "click")


def validate_settings(overrides: Dict[str, Any], base: Config):
    for key, value in overrides.items():
        if key == "CONFIRM_MODE":
            if value not in CONFIRM_MODES:
                raise ValueError("Confirmation mode must be 'otp' or 'click'")
            continue
        if key not in NUMERIC:
            raise ValueError(f"Unknown setting {key}")
        label, lo, hi, step, _ = NUMERIC[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
            raise ValueError(f"{label} must be between {lo} and {hi}")
        if step == 1 and int(value) != value:
            raise ValueError(f"{label} must be a whole number")
        if step == 1:
            overrides[key] = int(value)
    allow = overrides.get("RISK_ALLOW_MAX", base.RISK_ALLOW_MAX)
    deny = overrides.get("RISK_DENY_MIN", base.RISK_DENY_MIN)
    if allow >= deny:
        raise ValueError("The allow limit must be lower than the deny limit")


def describe_settings(current: Config, base: Config) -> List[Dict[str, Any]]:
    out = [
        {"key": k, "label": v[0], "min": v[1], "max": v[2], "step": v[3], "help": v[4],
         "value": getattr(current, k), "default": getattr(base, k)}
        for k, v in NUMERIC.items()
    ]
    out.append({"key": "CONFIRM_MODE", "label": "Confirm “it was me” by", "value": current.CONFIRM_MODE,
                "default": base.CONFIRM_MODE, "help": "One-time code, or a single click for testing."})
    return out
