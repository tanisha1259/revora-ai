"""Process-local operational rate limits.

These limits protect expensive endpoints from accidental abuse. They are not
subscription entitlements and are intentionally not persisted: a multi-instance
deployment must add a shared store (for example Redis) to enforce one global
budget. Each worker enforces its own budget, which still bounds concurrent work.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.core.errors import AppError

_LOCK = threading.Lock()
_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limits() -> None:
    with _LOCK:
        _BUCKETS.clear()


def enforce_rate_limit(scope: str, key: str, limit: int, window_seconds: int) -> None:
    if limit <= 0:
        return
    now = time.monotonic()
    bucket_key = f"{scope}:{key}"
    with _LOCK:
        bucket = _BUCKETS[bucket_key]
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
            raise AppError(
                "Too many requests. Retry after the indicated delay.",
                code="rate_limited",
                status_code=429,
                details={"scope": scope, "retry_after_seconds": retry_after},
            )
        bucket.append(now)
