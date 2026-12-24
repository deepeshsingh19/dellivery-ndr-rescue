"""Per-API-key sliding-window limiter for the sandbox's 30 rpm ceiling."""

import asyncio
import time
from collections import defaultdict, deque


class PerKeyRateLimiter:
    """Process-local limiter. Run one app worker unless backed by Redis."""

    def __init__(self, limit: int = 28, window_seconds: float = 60.0) -> None:
        if limit < 1 or window_seconds <= 0:
            raise ValueError("limit and window_seconds must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def acquire(self, key_fingerprint: str) -> None:
        """Wait until this key has capacity in the sliding window."""
        while True:
            async with self._lock:
                now = time.monotonic()
                events = self._events[key_fingerprint]
                while events and now - events[0] >= self.window_seconds:
                    events.popleft()

                if len(events) < self.limit:
                    events.append(now)
                    return

                wait_for = self.window_seconds - (now - events[0])

            # Sleep outside the lock so other API keys can make progress.
            await asyncio.sleep(max(wait_for, 0.01))
