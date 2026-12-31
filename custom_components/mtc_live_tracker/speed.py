"""Estimates how fast buses are going, as MTC does not send their speed.

This module does not depend on Home Assistant.
"""

import math
from collections.abc import Mapping
from datetime import timedelta

from .reclaim import METRES_PER_DEGREE, BusPosition

# Two of Reclaim's lists can give the same report times a few seconds apart.
SAME_REPORT_WITHIN = timedelta(seconds=30)
TOO_FAR_APART = timedelta(minutes=5)
FORGET_AFTER = timedelta(minutes=15)
IMPOSSIBLE_KMH = 110


class SpeedEstimator:
    """Works out each bus's average speed between its last two GPS reports."""

    def __init__(self) -> None:
        """Start without any reports."""
        self._last: dict[str, BusPosition] = {}
        self._speeds: dict[str, int | None] = {}

    def update(self, positions: Mapping[str, BusPosition]) -> None:
        """Take in the newest positions."""
        for number, position in positions.items():
            last = self._last.get(number)
            if last and position.fixed_at - last.fixed_at < SAME_REPORT_WITHIN:
                continue
            self._speeds[number] = _speed(last, position) if last else None
            self._last[number] = position
        if self._last:
            newest = max(position.fixed_at for position in self._last.values())
            for number, position in list(self._last.items()):
                if newest - position.fixed_at > FORGET_AFTER:
                    del self._last[number], self._speeds[number]

    def speed_of(self, fleet_number: str) -> int | None:
        """Return a bus's speed in km/h, or None until it can be estimated."""
        return self._speeds.get(fleet_number)


def _speed(start: BusPosition, end: BusPosition) -> int | None:
    """Return the average speed between two reports, if it is believable."""
    time = end.fixed_at - start.fixed_at
    if time > TOO_FAR_APART:
        return None
    north = end.latitude - start.latitude
    east = (end.longitude - start.longitude) * math.cos(math.radians(end.latitude))
    metres = math.hypot(north, east) * METRES_PER_DEGREE
    kmh = round(metres / time.total_seconds() * 3.6)
    return kmh if kmh <= IMPOSSIBLE_KMH else None
