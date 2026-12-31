"""What one stop's entities show, worked out from Reclaim's answers.

This module does not depend on Home Assistant.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from .reclaim import BusPosition, FeedStatus, LiveBus, RouteStop

STALE_AFTER = timedelta(minutes=10)
FEED_DOWN_AFTER = timedelta(minutes=5)


@dataclass(frozen=True, slots=True, kw_only=True)
class NextBus:
    """A bus in one of the numbered slots.

    The position and the end of the trip can be unknown.
    """

    bus: LiveBus
    position: BusPosition | None
    end: RouteStop | None

    def gps_age(self, now: datetime) -> timedelta | None:
        """Return how old the position is."""
        if self.position is None:
            return None
        return max(now - self.position.fixed_at, timedelta())

    def is_stale(self, now: datetime) -> bool | None:
        """Return whether the position is too old to trust."""
        age = self.gps_age(now)
        return None if age is None else age > STALE_AFTER


@dataclass(frozen=True, slots=True, kw_only=True)
class Board:
    """The latest data for one stop."""

    next_buses: tuple[NextBus, ...]
    feed: FeedStatus

    def is_live(self, now: datetime) -> bool:
        """Return whether the MTC feed is healthy and current."""
        return self.feed.ok and now - self.feed.updated_at <= FEED_DOWN_AFTER
