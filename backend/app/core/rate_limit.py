"""Sliding-window rate limiter for authentication and telemetry ingestion endpoints."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Request

from app.core.errors import RateLimitExceededError


class SlidingWindowRateLimiter:
    """Thread-safe / asyncio-safe per-key sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        """Record a request for `key` and raise RateLimitExceededError if limit exceeded."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._buckets[key]
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise RateLimitExceededError(
                f"Rate limit exceeded ({self.max_requests} requests per {self.window_seconds}s). Retry later."
            )
        q.append(now)

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets (for isolated tests)."""
        self._buckets.clear()


# Shared limiters
auth_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
ingestion_rate_limiter = SlidingWindowRateLimiter(max_requests=1200, window_seconds=60)


def get_client_ip(request: Request) -> str:
    """Extract client IP safely for rate-limiting keys."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
