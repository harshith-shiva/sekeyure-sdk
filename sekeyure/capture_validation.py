"""
Server-side validation for capture payloads (sekeyure/capture_validation.py).

Validates physical timing bounds and re-checks client-reported conditions.
"""

from typing import List
from sekeyure.schemas import CapturePayload


def validate_capture(payload: CapturePayload) -> List[str]:
    """
    Validates a capture payload according to Section 5 requirements.
    Returns a list of invalid reason strings (empty if valid).
    """
    reasons: List[str] = []

    # Check client-reported flags
    if payload.meta.invalid_reasons:
        for r in payload.meta.invalid_reasons:
            if r not in reasons:
                reasons.append(r)

    events = payload.events
    n = len(events)

    # 4 <= N <= 64
    if n < 4:
        if "too_short" not in reasons:
            reasons.append("too_short")
    elif n > 64:
        if "too_long" not in reasons:
            reasons.append("too_long")

    if n == 0:
        return reasons

    # Total duration check: total_entry_ms >= 20 ms
    total_entry_ms = max(e.up for e in events) - min(e.down for e in events)
    if total_entry_ms < 20.0:
        if "autofill_speed" not in reasons:
            reasons.append("autofill_speed")

    # Keystroke checks
    prev_down = -1.0
    for i, e in enumerate(events):
        # Order check
        if e.down < prev_down:
            if "unordered_events" not in reasons:
                reasons.append("unordered_events")
        prev_down = e.down

        # Up >= Down
        if e.up < e.down:
            if "invalid_durations" not in reasons:
                reasons.append("invalid_durations")

        hold = e.up - e.down
        # Hold between 5 ms and 1500 ms
        if hold < 5.0 or hold > 1500.0:
            if "hold_out_of_range" not in reasons:
                reasons.append("hold_out_of_range")

        # Inter-key gap check: no inter-key gap > 10s (10,000 ms)
        if i < n - 1:
            next_e = events[i + 1]
            gap = next_e.down - e.down
            if gap > 10000.0:
                if "idle_gap" not in reasons:
                    reasons.append("idle_gap")

    return reasons
