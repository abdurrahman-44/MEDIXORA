"""Sliding-window rate limiting dependency for authentication and sensitive endpoints."""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request, status

from app.core.config import get_settings
from app.core.exceptions import MedixoraError


class RateLimitExceededError(MedixoraError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    error_code = "RATE_LIMIT_EXCEEDED"


class InMemoryRateLimiter:
    """Thread-safe sliding window rate limiter for local and single-node operation."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise RateLimitExceededError(
                    "Too many requests. Please wait before trying again.",
                    details={"retry_after_seconds": window_seconds},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = InMemoryRateLimiter()


def rate_limit(scope: str, *, max_requests: int = 20, window_seconds: int = 60):
    """FastAPI dependency enforcing per-IP sliding window limits."""

    async def _dependency(request: Request) -> None:
        settings = get_settings()
        if settings.app_env == "test":
            return
        client_ip = request.client.host if request.client else "unknown"
        rate_limiter.check(
            f"{scope}:{client_ip}",
            limit=max_requests,
            window_seconds=window_seconds,
        )

    return _dependency
