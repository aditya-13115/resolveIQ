"""Network discipline for the eval: replay blocks every call; live paces them.

Live runs share the user's Groq quota, so every network call goes through one
CallBudget: a minimum interval between calls, a hard cap on the number of
calls, and Retry-After waits on rate limits (never blind retries).
"""
from __future__ import annotations

import time


class OfflineCallBlocked(RuntimeError):
    """A replay-mode run tried to reach the network."""


class BudgetExhausted(RuntimeError):
    """The live run reached --max-calls."""


class CacheMiss(RuntimeError):
    """Replay mode needed an LLM answer that no frozen cache holds."""


def block_network(*_args, **_kwargs):
    raise OfflineCallBlocked("network call attempted in replay mode")


def rate_limit_wait(exc: Exception) -> float | None:
    """Seconds to wait if `exc` is a provider rate limit, else None."""
    try:
        import groq
        if isinstance(exc, groq.RateLimitError):
            header = None
            if getattr(exc, "response", None) is not None:
                header = exc.response.headers.get("retry-after")
            try:
                return float(header) if header else 20.0
            except ValueError:
                return 20.0
    except ImportError:  # pragma: no cover
        pass
    text = str(exc).lower()
    if "429" in text or "rate limit" in text or "rate_limit" in text:
        return 20.0
    return None


class CallBudget:
    def __init__(self, max_calls: int, min_interval_s: float, max_rate_limit_waits: int = 4):
        self.max_calls = max_calls
        self.min_interval_s = min_interval_s
        self.max_rate_limit_waits = max_rate_limit_waits
        self.calls = 0
        self.rate_limited = 0
        self.exhausted = False
        self.waited_s = 0.0  # pacing + rate-limit sleeps, excluded from latency
        self._last = 0.0

    def _sleep(self, seconds: float) -> None:
        self.waited_s += seconds
        time.sleep(seconds)

    def _before_call(self) -> None:
        if self.calls >= self.max_calls:
            self.exhausted = True
            raise BudgetExhausted(f"reached --max-calls={self.max_calls}")
        wait = self.min_interval_s - (time.monotonic() - self._last)
        if wait > 0:
            self._sleep(wait)
        self._last = time.monotonic()
        self.calls += 1

    def paced(self, fn):
        """Wrap a function that makes exactly one network call."""
        def wrapper(*args, **kwargs):
            for attempt in range(self.max_rate_limit_waits + 1):
                self._before_call()
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    wait = rate_limit_wait(exc)
                    if wait is None or attempt == self.max_rate_limit_waits:
                        raise
                    self.rate_limited += 1
                    # Slow down for the rest of the run, then honour Retry-After.
                    self.min_interval_s = min(self.min_interval_s * 2, 30.0)
                    self._sleep(min(max(wait, 5.0), 120.0))
            raise AssertionError("unreachable")
        return wrapper
