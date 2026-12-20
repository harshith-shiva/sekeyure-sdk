"""
Configuration settings for the Sekeyure SDK (sekeyure/config.py).

All values can be overridden via environment variables prefixed with SEKEYURE_.
For example, SEKEYURE_ENROLL_SAMPLES=25 overrides ENROLL_SAMPLES.
"""

from dataclasses import dataclass, field
import os
from typing import Any, get_type_hints


@dataclass
class Config:
    # Enrollment and phase thresholds
    ENROLL_SAMPLES: int = 20
    IFOREST_MIN_SAMPLES: int = 30
    # Share of the combined score taken from Isolation Forest (Gaussian gets the rest)
    IFOREST_WEIGHT: float = 0.65
    GAUSSIAN_STORE_THRESHOLD: float = 0.70
    IFOREST_STORE_THRESHOLD: float = 0.80
    STEPUP_STORE_FLOOR: float = 0.40

    # Risk policy thresholds
    RISK_ALLOW_MAX: float = 0.35
    RISK_DENY_MIN: float = 0.65

    # Retraining and sliding windows
    SLIDING_WINDOW: int = 100
    IFOREST_RETRAIN_EVERY: int = 10
    ENROLL_VARIANCE_INFLATION: float = 1.3
    STD_FLOOR_MS: float = 1.5

    # EWMA & Control Chart
    EWMA_LAMBDA: float = 0.2
    CHART_L: float = 3.0
    EWMA_VECTOR_ALPHA: float = 0.1

    # AR Model on Typing Tempo
    AR_MIN_HISTORY: int = 15
    AR_MAX_ORDER: int = 3
    AR_WINDOW: int = 60

    # Risk Engine weights
    RISK_WEIGHT_AR: float = 0.25
    RISK_WEIGHT_CHART: float = 0.25
    RISK_WEIGHT_OUTLIER: float = 0.15
    RISK_OUTLIER_NORM: float = 0.25
    BOT_HOLD_CV_THRESHOLD: float = 0.02
    OUTLIER_Z: float = 2.5
    AR_Z_FREE: float = 2.0
    AR_Z_SPAN: float = 2.0

    # App & Demo settings
    # How a user confirms "this was me": "otp" or "click" (click needs demo mode)
    CONFIRM_MODE: str = "otp"
    PENDING_SAMPLE_TTL_SEC: float = 1800.0  # 30 minutes
    DEV_MODE: bool = False

    def __post_init__(self):
        """Allow SEKEYURE_<NAME> environment variables to override defaults."""
        type_hints = get_type_hints(Config)
        for name, field_type in type_hints.items():
            env_var = f"SEKEYURE_{name.upper()}"
            if env_var in os.environ:
                raw_val = os.environ[env_var]
                if field_type == bool:
                    val = raw_val.strip().lower() in ("1", "true", "yes", "on")
                elif field_type == int:
                    val = int(raw_val)
                elif field_type == float:
                    val = float(raw_val)
                else:
                    val = raw_val
                setattr(self, name, val)
