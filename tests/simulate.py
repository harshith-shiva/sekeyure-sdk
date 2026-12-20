"""
Synthetic user generator for simulation and benchmark (tests/simulate.py).

Features:
- Per-user base hold and flight rhythms
- Log-normal right-skewed noise
- Slow tempo drift (~ +-8% over 100 logins)
- 'Bad day' slowdown steps (+15% for 3 logins)
- Impostor generation:
  (a) different rhythm
  (b) same mean tempo but different per-key idiosyncrasy
  (c) constant-timing bots
"""

from typing import List, Tuple, Dict, Any, Optional
import math
import numpy as np

from sekeyure.schemas import CaptureEvent, CaptureMeta, CapturePayload


class SyntheticUser:

    def __init__(
        self,
        user_id: str,
        password_length: int = 8,
        seed: Optional[int] = None,
    ):
        self.user_id = user_id
        self.password_length = password_length
        rng = np.random.RandomState(seed)

        # Baseline per-key idiosyncrasies (ms)
        self.base_hold = rng.uniform(65.0, 125.0, size=password_length)
        self.base_flight = rng.uniform(110.0, 220.0, size=password_length - 1)

    def generate_capture(
        self,
        login_index: int = 0,
        is_bad_day: bool = False,
        noise_level: float = 0.06,
        rng: Optional[np.random.RandomState] = None,
    ) -> CapturePayload:
        if rng is None:
            rng = np.random.RandomState()

        # 1. Slow tempo drift (~ +-8% over 100 logins)
        drift = 1.0 + 0.08 * math.sin(2.0 * math.pi * login_index / 100.0)

        # 2. Bad day step (+15% slowdown)
        bad_day_mult = 1.15 if is_bad_day else 1.0

        scale = drift * bad_day_mult

        # 3. Log-normal right-skewed noise: exp(N(0, sigma))
        hold_noise = np.exp(rng.normal(0.0, noise_level, size=self.password_length))
        flight_noise = np.exp(rng.normal(0.0, noise_level, size=self.password_length - 1))

        holds = self.base_hold * scale * hold_noise
        flights = self.base_flight * scale * flight_noise

        # Clamp holds to physical bounds [10, 1400]
        holds = np.clip(holds, 10.0, 1400.0)
        flights = np.clip(flights, 20.0, 5000.0)

        # Construct events: relative to first keydown = 0.0
        downs = [0.0]
        ups = [float(holds[0])]

        current_down = 0.0
        for i in range(self.password_length - 1):
            current_down += float(flights[i])
            downs.append(current_down)
            ups.append(current_down + float(holds[i + 1]))

        events = [CaptureEvent(down=round(d, 1), up=round(u, 1)) for d, u in zip(downs, ups)]
        duration_ms = max(e.up for e in events)

        return CapturePayload(
            events=events,
            meta=CaptureMeta(
                n=len(events),
                duration_ms=round(duration_ms, 1),
                client_version="0.1.0-sim",
                timer_resolution_ms=0.1,
                invalid_reasons=[],
            ),
        )

    def generate_impostor_b(
        self, rng: Optional[np.random.RandomState] = None
    ) -> CapturePayload:
        """
        Type (b) impostor: same mean tempo as this user, but different per-key distribution.
        The hard impostor case.
        """
        if rng is None:
            rng = np.random.RandomState()

        # Permute or randomize the per-key timing structure while preserving total sum
        perm_holds = rng.permutation(self.base_hold) * np.exp(rng.normal(0, 0.08, size=self.password_length))
        perm_flights = rng.permutation(self.base_flight) * np.exp(rng.normal(0, 0.08, size=self.password_length - 1))

        downs = [0.0]
        ups = [float(perm_holds[0])]
        current_down = 0.0
        for i in range(self.password_length - 1):
            current_down += float(perm_flights[i])
            downs.append(current_down)
            ups.append(current_down + float(perm_holds[i + 1]))

        events = [CaptureEvent(down=round(d, 1), up=round(u, 1)) for d, u in zip(downs, ups)]
        dur = max(e.up for e in events)

        return CapturePayload(
            events=events,
            meta=CaptureMeta(
                n=len(events),
                duration_ms=round(dur, 1),
                client_version="0.1.0-sim-b",
                timer_resolution_ms=0.1,
                invalid_reasons=[],
            ),
        )


def generate_bot_payload(password_length: int = 8, hold_ms: float = 80.0, dd_ms: float = 150.0) -> CapturePayload:
    """Type (c) impostor: automated bot with perfectly constant timings."""
    downs = [float(i * dd_ms) for i in range(password_length)]
    ups = [float(d + hold_ms) for d in downs]
    events = [CaptureEvent(down=round(d, 1), up=round(u, 1)) for d, u in zip(downs, ups)]
    dur = max(e.up for e in events)

    return CapturePayload(
        events=events,
        meta=CaptureMeta(
            n=len(events),
            duration_ms=round(dur, 1),
            client_version="0.1.0-bot",
            timer_resolution_ms=0.1,
            invalid_reasons=[],
        ),
    )
