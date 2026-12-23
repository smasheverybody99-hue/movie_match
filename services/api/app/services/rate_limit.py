"""Per-minute request limits (F9a security): writes per user, failed sign-ins per address.

A sliding window kept in this process's memory. The API runs as one Render instance with
one worker (render.yaml), so one process sees every request; a restart forgets the counts,
which only ever lets someone through sooner. The assistant has its own daily cap in the
database (services/assistant.py), which this does not replace.

Limits come from settings on every call, so a test can set its own.
"""

import math
import time
from collections import defaultdict, deque

WINDOW = 60.0  # seconds

_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def _trim(window: deque[float], now: float) -> None:
    while window and window[0] <= now - WINDOW:
        window.popleft()


def retry_after(bucket: str, key: str, limit: int, now: float | None = None) -> int | None:
    """Seconds until one more request fits, or None if it fits now. Does not count it."""
    now = time.monotonic() if now is None else now
    window = _hits[(bucket, key)]
    _trim(window, now)
    if len(window) < limit:
        return None
    return max(math.ceil(window[0] + WINDOW - now), 1)


def record(bucket: str, key: str, now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    window = _hits[(bucket, key)]
    _trim(window, now)
    window.append(now)


def take(bucket: str, key: str, limit: int, now: float | None = None) -> int | None:
    """Count this request if it fits and return None; otherwise the seconds to wait."""
    wait = retry_after(bucket, key, limit, now)
    if wait is None:
        record(bucket, key, now)
    return wait


def reset() -> None:
    """Forget every count (tests)."""
    _hits.clear()
