"""
Feature extraction and view transformations (sekeyure/features.py).

Pure module converting raw timing events into feature vectors and views.
"""

from typing import List, Tuple, Union
import math
import numpy as np
from sekeyure.schemas import CaptureEvent, CapturePayload


def extract_features(
    events_or_payload: Union[CapturePayload, List[CaptureEvent], List[dict]]
) -> Tuple[np.ndarray, float, int]:
    """
    Extracts canonical full feature vector, tempo, and key count N.

    Returns:
        (full_vector, tempo, N)
        where:
          - full_vector: np.ndarray of shape (4N - 3,) [hold | dd | uu | ud]
          - tempo: ln(total_entry_ms)
          - N: key count
    """
    if isinstance(events_or_payload, CapturePayload):
        raw_events = events_or_payload.events
    else:
        raw_events = events_or_payload

    if not raw_events:
        raise ValueError("Cannot extract features from empty events list")

    # Extract down and up times
    if isinstance(raw_events[0], CaptureEvent):
        downs = [float(e.down) for e in raw_events]
        ups = [float(e.up) for e in raw_events]
    elif isinstance(raw_events[0], dict):
        downs = [float(e["down"]) for e in raw_events]
        ups = [float(e["up"]) for e in raw_events]
    else:
        raise TypeError(f"Unsupported event type: {type(raw_events[0])}")

    N = len(downs)
    if N < 2:
        raise ValueError(f"Need at least 2 events for feature extraction, got {N}")

    down_arr = np.array(downs, dtype=np.float64)
    up_arr = np.array(ups, dtype=np.float64)

    # hold[i] = up[i] - down[i] (N values)
    hold = up_arr - down_arr

    # dd[i] = down[i+1] - down[i] (N-1 values)
    dd = down_arr[1:] - down_arr[:-1]

    # uu[i] = up[i+1] - up[i] (N-1 values)
    uu = up_arr[1:] - up_arr[:-1]

    # ud[i] = down[i+1] - up[i] (N-1 values)
    ud = down_arr[1:] - up_arr[:-1]

    full_vector = np.concatenate([hold, dd, uu, ud]).astype(np.float64)

    total_entry_ms = float(np.max(up_arr) - np.min(down_arr))
    # tempo = ln(total_entry_ms)
    tempo = float(math.log(max(total_entry_ms, 1e-3)))

    return full_vector, tempo, N


def to_independent_view(full: np.ndarray) -> np.ndarray:
    """
    Extracts the independent view [hold | ud] (length 2N - 1) from the canonical full vector (length 4N - 3).
    Supports either 1D array of shape (4N - 3,) or 2D array of shape (samples, 4N - 3).
    """
    arr = np.asarray(full, dtype=np.float64)
    if arr.ndim == 1:
        L = arr.shape[0]
        N = (L + 3) // 4
        if 4 * N - 3 != L:
            raise ValueError(f"Invalid full vector length {L}")
        hold = arr[:N]
        ud = arr[3 * N - 2 :]
        return np.concatenate([hold, ud])
    elif arr.ndim == 2:
        S, L = arr.shape
        N = (L + 3) // 4
        if 4 * N - 3 != L:
            raise ValueError(f"Invalid full vector length {L}")
        hold = arr[:, :N]
        ud = arr[:, 3 * N - 2 :]
        return np.hstack([hold, ud])
    else:
        raise ValueError(f"Expected 1D or 2D array, got ndim={arr.ndim}")


def get_vector_dim(N: int, view: str = "full") -> int:
    """Returns the dimension for N keystrokes given view."""
    if view == "independent":
        return 2 * N - 1
    return 4 * N - 3
