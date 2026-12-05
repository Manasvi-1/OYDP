"""Process-local abuse throttle for sensitive API routes.

This is NOT distributed, multi-worker, or production-grade edge protection.
Each process keeps its own buckets, so N workers allow about N times the
configured budget. See docs/engineering/phases/phase2/RATE_LIMIT_AND_INCIDENTS.md.
Disable with OYDP_RATE_LIMIT=0. Tune with OYDP_RATE_LIMIT_WINDOW_SECONDS and
OYDP_RATE_LIMIT_MAX (requests per window per caller key).
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import Header, HTTPException, Request

_DEFAULT_WINDOW = 60
_DEFAULT_MAX = 120


class ProcessLocalLimiter:
    """Sliding window stored in this process only.

    A second instance does not observe this instance's buckets. That is the
    multi-worker gap: two API workers are two instances.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def allow(self, key: str, *, now: float, window: int, limit: int) -> bool:
        with self._lock:
            bucket = self._buckets[key]
            while bucket and now - bucket[0] >= window:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True


_limiter = ProcessLocalLimiter()


def rate_limit_enabled() -> bool:
    return os.getenv('OYDP_RATE_LIMIT', '1') != '0'


def _window_seconds() -> int:
    raw = os.getenv('OYDP_RATE_LIMIT_WINDOW_SECONDS', str(_DEFAULT_WINDOW)).strip()
    try:
        value = int(raw, 10)
    except ValueError as exc:
        raise HTTPException(503, 'Invalid rate limit configuration') from exc
    if value < 1:
        raise HTTPException(503, 'Invalid rate limit configuration')
    return value


def _max_requests() -> int:
    raw = os.getenv('OYDP_RATE_LIMIT_MAX', str(_DEFAULT_MAX)).strip()
    try:
        value = int(raw, 10)
    except ValueError as exc:
        raise HTTPException(503, 'Invalid rate limit configuration') from exc
    if value < 1:
        raise HTTPException(503, 'Invalid rate limit configuration')
    return value


def _caller_key(request: Request, authorization: str | None) -> str:
    if authorization and authorization.strip():
        digest = hashlib.sha256(authorization.strip().encode('utf-8')).hexdigest()[:32]
        return f'token:{digest}'
    host = request.client.host if request.client else 'unknown'
    return f'ip:{host}'


def reset_rate_limit_state() -> None:
    """Test helper: clear the process-local buckets used by the API."""
    _limiter.reset()


def enforce_rate_limit(
    request: Request,
    authorization: str | None = Header(default=None),
) -> bool:
    """Reject with 429 when the caller exceeds the configured window budget."""
    if not rate_limit_enabled():
        return True
    window = _window_seconds()
    limit = _max_requests()
    now = time.monotonic()
    key = f'{_caller_key(request, authorization)}|{request.method}|{request.url.path}'
    if not _limiter.allow(key, now=now, window=window, limit=limit):
        raise HTTPException(429, 'Too many requests')
    return True
