"""Tests for the request limiter."""

from custom_components.mtc_live_tracker.limiter import MAX_REQUESTS, RequestLimiter


class Clock:
    """A clock that moves only when told to."""

    def __init__(self) -> None:
        """Start at zero."""
        self.seconds = 0.0

    def __call__(self) -> float:
        """Return the current time."""
        return self.seconds


def test_stops_at_the_cap_and_recovers_after_a_minute() -> None:
    """Request 31 waits until the first one is a minute old."""
    clock = Clock()
    limiter = RequestLimiter(clock)

    assert all(limiter.try_acquire() for _ in range(MAX_REQUESTS))
    assert not limiter.try_acquire()
    clock.seconds = 59
    assert not limiter.try_acquire()
    clock.seconds = 60
    assert limiter.try_acquire()


def test_ten_busy_stops_never_exceed_the_cap() -> None:
    """Ten stops asking every second stay under the cap in every minute."""
    clock = Clock()
    limiter = RequestLimiter(clock)
    sent = []
    for second in range(300):
        clock.seconds = second
        sent += [second for _ in range(10) if limiter.try_acquire()]

    for start in range(300):
        assert sum(start <= second < start + 60 for second in sent) <= MAX_REQUESTS


def test_waits_as_long_as_reclaim_asks() -> None:
    """A Retry-After time is followed exactly."""
    clock = Clock()
    limiter = RequestLimiter(clock)
    limiter.back_off(90)

    clock.seconds = 89
    assert not limiter.try_acquire()
    clock.seconds = 90
    assert limiter.try_acquire()


def test_wait_doubles_up_to_fifteen_minutes_then_resets() -> None:
    """Repeated failures wait longer, and a success starts over."""
    clock = Clock()
    limiter = RequestLimiter(clock)

    for wait in (60, 120, 240, 480, 900, 900):
        limiter.back_off()
        clock.seconds += wait - 1
        assert not limiter.try_acquire()
        clock.seconds += 1
        assert limiter.try_acquire()

    limiter.reset()
    limiter.back_off()
    clock.seconds += 60
    assert limiter.try_acquire()
