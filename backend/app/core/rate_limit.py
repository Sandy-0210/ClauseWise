"""
Step 8.6 — rate limits per IP address, inside the app (no Redis or other service).

WHAT A RATE LIMIT IS: "at most N requests in the last W seconds from one address". It slows down password guessing,
mass sign-ups and someone keeping the AI model busy for everybody else.

HOW (a "sliding window log"): for each (rule, address) we keep the times of the recent requests. A new request first
forgets the times older than the window; if N are left, it is refused with 429 and told how long to wait (the oldest
one then leaves the window). Simple and exact; memory stays small because old times are dropped.

LIMITATIONS (written down on purpose):
- The counts live in this process's memory. One API process (as now) is exact. With several processes each counts
  on its own, and a restart forgets everything; Phase 9 decides whether that is enough or the counts move to MySQL.
- The address is `request.client.host`. Behind a reverse proxy that is the PROXY's address unless uvicorn is told to
  trust the proxy's X-Forwarded-For (`--forwarded-allow-ips`), and the proxy must overwrite that header, never pass on
  the visitor's own (docs/deployment.md). We never read X-Forwarded-For ourselves: anyone can type it.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Request

from app.core.config import get_settings
from app.core.errors import AppError


@dataclass(frozen=True)
class Limit:
    requests: int
    seconds: int
    what: str  # for the message: "sign-in attempts", …


# Generous for a person, tight for a script. Requests are counted whether they succeed or not.
LIMITS: dict[str, Limit] = {
    "login": Limit(10, 60, "sign-in attempts"),  # + the per-email lockout (5 failures → 30 s)
    "register": Limit(5, 3600, "new accounts"),
    "refresh": Limit(30, 60, "session renewals"),  # a reload or a new tab renews once; the app every 15 min
    "upload": Limit(30, 3600, "uploads"),  # 10 files per batch in the upload page
    "ai": Limit(20, 60, "questions to the AI"),  # chat answers (normal and streamed) and "explain again", together
}


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._lock = threading.Lock()  # FastAPI runs normal endpoints in a thread pool: counts must not race
        self._calls = 0

    def hit(self, rule: str, key: str, limit: Limit) -> int:
        """Count one request. → 0 if allowed, otherwise the whole seconds to wait (at least 1)."""
        now = self._clock()
        with self._lock:
            times = self._hits.setdefault((rule, key), deque())
            while times and times[0] <= now - limit.seconds:
                times.popleft()
            if len(times) >= limit.requests:
                return max(1, math.ceil(times[0] + limit.seconds - now))
            times.append(now)
            self._calls += 1
            if self._calls % 1000 == 0:
                self._forget_idle(now)
            return 0

    def _forget_idle(self, now: float) -> None:
        """Drop addresses with no recent requests, so the dictionary doesn't grow forever."""
        longest = max(limit.seconds for limit in LIMITS.values())
        for key in [k for k, times in self._hits.items() if not times or times[-1] <= now - longest]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def rate_limit(rule: str):
    """Use as `dependencies=[rate_limit("login")]` on a route. Runs before the endpoint (and before any AI work)."""
    if rule not in LIMITS:
        raise KeyError(f"unknown rate limit {rule!r}")  # a typo fails at start-up, not on the first request

    def check(request: Request) -> None:
        if not get_settings().rate_limits_enabled:
            return
        limit = LIMITS[rule]  # looked up per request, so a test can lower it
        address = request.client.host if request.client else "unknown"
        wait = limiter.hit(rule, address, limit)
        if wait:
            raise AppError(
                429,
                "RATE_LIMITED",
                f"Too many {limit.what} from your connection. Please wait {_duration(wait)} and try again.",
                {"retry_after_seconds": wait, "limit": limit.requests, "window_seconds": limit.seconds},
                headers={"Retry-After": str(wait)},
            )

    return Depends(check)


def _duration(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    minutes = math.ceil(seconds / 60)
    return f"{minutes} minutes"
