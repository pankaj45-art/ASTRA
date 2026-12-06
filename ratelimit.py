"""Astra Agent — in-memory sliding-window rate limiter (no dependencies)."""
import asyncio
import time
from collections import deque


class RateLimiter:
    """Sliding-window limiter keyed by arbitrary strings (IP, username…)."""

    def __init__(self):
        self._hits: dict[str, deque] = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str, requests: int, window_seconds: float) -> tuple:
        """Returns (allowed: bool, retry_after_seconds: float)."""
        now = time.monotonic()
        async with self._lock:
            dq = self._hits.get(key)
            if dq is None:
                dq = deque()
                self._hits[key] = dq
            while dq and now - dq[0] > window_seconds:
                dq.popleft()
            if len(dq) >= max(1, requests):
                retry = max(1.0, window_seconds - (now - dq[0]))
                return False, retry
            dq.append(now)
            self._prune(now, window_seconds)
            return True, 0.0

    def _prune(self, now: float, window: float) -> None:
        if len(self._hits) < 20_000:
            return
        stale = [k for k, v in self._hits.items() if not v or now - v[-1] > window * 2]
        for k in stale:
            self._hits.pop(k, None)
