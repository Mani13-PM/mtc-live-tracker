"""Tests for the rules about old data."""

from datetime import timedelta

import pytest

from custom_components.mtc_live_tracker.board import Board, NextBus
from custom_components.mtc_live_tracker.reclaim import BusPosition, FeedStatus, LiveBus
from tests.fakes import NOW

BUS = LiveBus(
    fleet_number="T0001",
    plate=None,
    route="42",
    stop_id="SM3",
    arrives_at=NOW + timedelta(minutes=8),
    minutes=8,
    delay_minutes=None,
)


@pytest.mark.parametrize(
    ("seconds", "stale"), [(0, False), (600, False), (601, True), (-5, False)]
)
def test_position_is_stale_after_ten_minutes(seconds: int, stale: bool) -> None:
    """Exactly ten minutes is still fine."""
    position = BusPosition(
        fleet_number="T0001",
        latitude=13.1,
        longitude=80.2,
        fixed_at=NOW - timedelta(seconds=seconds),
        trip_id=None,
    )
    item = NextBus(bus=BUS, position=position, end=None)

    assert item.is_stale(NOW) is stale
    assert item.gps_age(NOW) == timedelta(seconds=max(seconds, 0))


def test_bus_without_a_position_has_no_age() -> None:
    """An unknown position is neither fresh nor stale."""
    item = NextBus(bus=BUS, position=None, end=None)

    assert item.gps_age(NOW) is None
    assert item.is_stale(NOW) is None


@pytest.mark.parametrize(
    ("ok", "seconds", "live"),
    [(True, 0, True), (True, 300, True), (True, 301, False), (False, 0, False)],
)
def test_feed_is_live_only_when_healthy_and_current(
    ok: bool, seconds: int, live: bool
) -> None:
    """A fault or a feed older than five minutes means no live data."""
    feed = FeedStatus(
        ok=ok, updated_at=NOW - timedelta(seconds=seconds), timetable="v1"
    )

    assert Board(next_buses=(), feed=feed).is_live(NOW) is live
