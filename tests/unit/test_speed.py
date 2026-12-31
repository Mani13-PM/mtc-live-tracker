"""Tests for estimating speed from GPS reports."""

from datetime import timedelta

import pytest

from custom_components.mtc_live_tracker.reclaim import BusPosition
from custom_components.mtc_live_tracker.speed import SpeedEstimator
from tests.fakes import NOW

KM_NORTH = 1000 / 111_320


def report(seconds: int, km: float) -> dict[str, BusPosition]:
    """Return a report from a bus this far up a road."""
    return {
        "T0001": BusPosition(
            fleet_number="T0001",
            latitude=13 + km * KM_NORTH,
            longitude=80.2,
            fixed_at=NOW + timedelta(seconds=seconds),
            trip_id=None,
            low_floor=False,
        )
    }


@pytest.mark.parametrize(
    ("seconds", "km", "speed"),
    [
        (180, 1, 20),
        (180, 0, 0),
        (360, 1, None),  # Too long ago to say how fast it is going now.
        (60, 5, None),  # A GPS jump, not a bus at 300 km/h.
    ],
)
def test_speed_between_two_reports(seconds: int, km: float, speed: int | None) -> None:
    """Only two recent and believable reports give a speed."""
    speeds = SpeedEstimator()
    speeds.update(report(0, 0))
    assert speeds.speed_of("T0001") is None

    speeds.update(report(seconds, km))

    assert speeds.speed_of("T0001") == speed


def test_the_same_report_again_keeps_the_speed() -> None:
    """Reclaim's lists can differ by a few seconds, which is not a stop."""
    speeds = SpeedEstimator()
    speeds.update(report(0, 0))
    speeds.update(report(180, 1))

    speeds.update(report(185, 1))

    assert speeds.speed_of("T0001") == 20


def test_buses_that_stop_reporting_are_forgotten() -> None:
    """Memory does not grow with every bus that ever passed."""
    speeds = SpeedEstimator()
    speeds.update(report(0, 0))
    speeds.update(report(180, 1))

    speeds.update({"T0002": report(2000, 0)["T0001"]})

    assert speeds.speed_of("T0001") is None
