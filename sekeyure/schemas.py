"""
Pydantic schemas and contracts for Sekeyure (sekeyure/schemas.py).

All capture schemas enforce extra="forbid" (Privacy Invariant P1).
Any unexpected field (such as key, code, keyCode, character) causes validation failure.
"""

from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class CaptureEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    down: float = Field(..., description="Keydown time in ms relative to first keydown (>= 0.0)")
    up: float = Field(..., description="Keyup time in ms relative to first keydown (>= down)")


class CaptureMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    n: int = Field(..., description="Number of keystroke events")
    duration_ms: float = Field(..., description="Total duration in ms")
    client_version: str = Field(default="0.1.0", description="Client SDK version")
    timer_resolution_ms: float = Field(default=0.1, description="Estimated client timer resolution")
    invalid_reasons: List[str] = Field(default_factory=list, description="Client-detected invalid reasons")


class CapturePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: List[CaptureEvent] = Field(..., description="Keystroke events ordered by keydown")
    meta: CaptureMeta = Field(..., description="Metadata and validation flags")


# Result Schemas
class EnrollResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: bool
    reject_reason: Optional[str] = None
    collected: int
    needed: int
    complete: bool


class AuthResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["allow", "step_up", "deny", "skip"]
    phase: Literal["enrolling", "gaussian", "iforest"]
    score: Optional[float] = None
    risk: Optional[float] = None
    signals: Optional[Dict[str, Any]] = None
    reasons: List[str] = Field(default_factory=list)
    stored: bool = False
    trial_id: Optional[str] = None
    skip_reason: Optional[str] = None


class StepUpResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stored: bool


class ProfileStatusResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["enrolling", "active", "locked"]
    phase: Literal["enrolling", "gaussian", "iforest"]
    collected: int
    needed: int


class ScoreHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    i: int
    score: float
    risk: float
    decision: str
    stored: bool


class ChartInsights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    center: float
    ewma: List[float]
    lcl: List[float]
    out_of_control: bool


class TempoForecast(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next: float
    lo: float
    hi: float


class TempoInsights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    series: List[float]
    forecast: Optional[TempoForecast] = None
    ar_order: Optional[int] = None


class ThresholdsInsights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store: float
    allow_max: float
    deny_min: float


class InsightsResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phase: str
    status: str
    collected: int
    needed: int
    history: List[ScoreHistoryItem]
    chart: ChartInsights
    tempo: TempoInsights
    drift_magnitude: float
    suggest_refresh: bool
    thresholds: ThresholdsInsights
