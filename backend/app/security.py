import math
import threading
import time


class InMemoryRateLimiter:
    """Small per-process fixed-window limiter; use a platform limiter in production."""

    def __init__(self, limit: int = 30, window_seconds: float = 60.0) -> None:
        if limit < 1 or window_seconds <= 0:
            raise ValueError("Rate limit and window must be positive.")
        self.limit = limit
        self.window_seconds = window_seconds
        self._windows: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def check(self, client_id: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            started_at, count = self._windows.get(client_id, (now, 0))
            if now - started_at >= self.window_seconds:
                started_at, count = now, 0

            if count >= self.limit:
                retry_after = max(1, math.ceil(self.window_seconds - (now - started_at)))
                return False, retry_after

            self._windows[client_id] = (started_at, count + 1)
            if len(self._windows) > 10_000:
                cutoff = now - self.window_seconds
                self._windows = {
                    key: window for key, window in self._windows.items()
                    if now - window[0] < self.window_seconds
                }
            return True, 0
