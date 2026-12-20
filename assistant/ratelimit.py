"""Limiteur de débit simple par adresse IP (fenêtre glissante d'une minute)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_per_minute: int, window: float = 60.0):
        self.max = max_per_minute
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.max:
                return False
            hits.append(now)
            if len(self._hits) > 5000:  # évite de grossir sans fin
                for stale in [k for k, v in self._hits.items() if not v]:
                    del self._hits[stale]
            return True
