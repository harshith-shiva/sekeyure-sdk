"""
Developer-only local keyboard capture tool (tools/dev_listener.py).

NOTE: This hooks system-wide key events and is intended strictly for local development
and exploratory data collection. It must NEVER be used in production (violates P5).
"""

import time
from typing import Dict, List, Optional, Set, Any


class DevListener:
    """
    Fixed pynput capture tool with:
    - Key pairing via key identifier (supports rollover)
    - Auto-repeat suppression
    - Millisecond relative timings
    """

    def __init__(self):
        self.events: List[Dict[str, float]] = []
        self.active_downs: Dict[Any, float] = {}
        self.pressed_keys: Set[Any] = set()
        self.first_keydown_ts: Optional[float] = None
        self.listener = None
        self.incomplete_pairs = False

    def start(self) -> Dict[str, Any]:
        from pynput import keyboard

        self.events = []
        self.active_downs = {}
        self.pressed_keys = set()
        self.first_keydown_ts = None
        self.incomplete_pairs = False

        self.listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self.listener.start()
        self.listener.join()

        return self.get_payload()

    def stop(self) -> Dict[str, Any]:
        if self.listener:
            self.listener.stop()
        return self.get_payload()

    def _on_press(self, key):
        from pynput import keyboard

        if key == keyboard.Key.enter:
            if self.active_downs:
                self.incomplete_pairs = True
            if self.listener:
                self.listener.stop()
            return

        # Ignore modifier keys
        if isinstance(key, keyboard.Key):
            return

        # Suppress auto-repeat
        if key in self.pressed_keys:
            return

        ts = time.perf_counter() * 1000.0  # ms
        if self.first_keydown_ts is None:
            self.first_keydown_ts = ts

        rel_down = ts - self.first_keydown_ts
        self.pressed_keys.add(key)
        self.active_downs[key] = rel_down

    def _on_release(self, key):
        from pynput import keyboard

        if isinstance(key, keyboard.Key):
            return

        if key in self.pressed_keys:
            self.pressed_keys.remove(key)

        if key in self.active_downs:
            rel_down = self.active_downs.pop(key)
            ts = time.perf_counter() * 1000.0
            assert self.first_keydown_ts is not None
            rel_up = ts - self.first_keydown_ts
            self.events.append({
                "down": float(rel_down),
                "up": float(rel_up),
            })
        else:
            self.incomplete_pairs = True

    def get_payload(self) -> Dict[str, Any]:
        # Sort by keydown
        sorted_events = sorted(self.events, key=lambda e: e["down"])
        duration = 0.0
        if sorted_events:
            duration = max(e["up"] for e in sorted_events)

        invalid_reasons = []
        if self.incomplete_pairs:
            invalid_reasons.append("incomplete_pairs")

        return {
            "events": sorted_events,
            "meta": {
                "n": len(sorted_events),
                "duration_ms": duration,
                "client_version": "0.1.0-dev",
                "timer_resolution_ms": 0.1,
                "invalid_reasons": invalid_reasons,
            },
        }


if __name__ == "__main__":
    print("Press Enter to finish typing...")
    l = DevListener()
    data = l.start()
    print("Captured payload:", data)
