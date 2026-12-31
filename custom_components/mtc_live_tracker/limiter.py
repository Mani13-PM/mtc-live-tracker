"""Keeps one installation well inside Reclaim's request limits."""

import time
from collections import deque
from collections.abc import Callable

MAX_REQUESTS = 30
WINDOW_SECONDS = 60
FIRST_WAIT_SECONDS = 60
LONGEST_WAIT_SECONDS = 15 * 60


class RequestLimiter:
    """Decides whether a request may be sent now."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start with a full allowance."""
        self._clock = clock
        self._sent: deque[float] = deque()
        self._blocked_until = float("-inf")
        self._next_wait = FIRST_WAIT_SECONDS

    @property
    def is_backing_off(self) -> bool:
        """Return whether an earlier failure still blocks requests."""
        return self._clock() < self._blocked_until

    def try_acquire(self) -> bool:
        """Count a request and return True, or return False if it must wait."""
        if self.is_backing_off:
            return False
        now = self._clock()
        while self._sent and now - self._sent[0] >= WINDOW_SECONDS:
            self._sent.popleft()
        if len(self._sent) >= MAX_REQUESTS:
            return False
        self._sent.append(now)
        return True

    def back_off(self, retry_after: int | None = None) -> None:
        """Stop sending for as long as Reclaim asks, or for a growing wait."""
        if retry_after is None:
            retry_after = self._next_wait
            self._next_wait = min(self._next_wait * 2, LONGEST_WAIT_SECONDS)
        self._blocked_until = self._clock() + retry_after

    def reset(self) -> None:
        """Forget earlier failures after a successful request."""
        self._next_wait = FIRST_WAIT_SECONDS
