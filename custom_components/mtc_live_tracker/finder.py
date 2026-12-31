"""Finds the next buses at a stop, and where they are.

This module does not depend on Home Assistant.
"""

from collections.abc import Awaitable, Collection, Mapping
from contextlib import suppress

from .board import NextBus
from .reclaim import (
    BusPosition,
    LiveBus,
    ReclaimClient,
    ReclaimError,
    Route,
    Stop,
    journey_of,
)
from .speed import SpeedEstimator


class BusFinder:
    """Picks the buses to show for one stop, and remembers where they were."""

    def __init__(
        self,
        client: ReclaimClient,
        stop: Stop,
        *,
        speeds: SpeedEstimator,
        limit: int,
        destinations: Collection[str] = (),
    ) -> None:
        """Leave the destinations empty to show buses to anywhere."""
        self._client = client
        self._stop = stop
        self._speeds = speeds
        self._limit = limit
        self._destinations = destinations
        self._known: Mapping[str, BusPosition] = {}
        self._route_list: Mapping[str, Route] = {}

    async def find(self, live: tuple[LiveBus, ...]) -> tuple[NextBus, ...]:
        """Return the first of these buses that the user can take."""
        # If this fails, the last route list is still good.
        with suppress(ReclaimError):
            self._route_list = await self._client.routes()
        positions = await _or_empty(self._client.positions_near(self._stop))
        self._speeds.update(positions)
        has_fleet = False
        looked_up: dict[str, BusPosition] = {}
        found: list[NextBus] = []
        for bus in live:
            number = bus.fleet_number
            if number not in positions and not has_fleet:
                fleet = await _or_empty(self._client.fleet_positions())
                self._speeds.update(fleet)
                positions = {**fleet, **positions}
                has_fleet = True
            position = positions.get(number) or self._known.get(number)
            if position:
                looked_up[number] = position
            route = self._route(position)
            if not self._is_wanted(route):
                continue
            end = route[-1] if route else None
            found.append(
                NextBus(
                    bus=bus,
                    position=position,
                    end=end,
                    speed_kmh=self._speeds.speed_of(number),
                )
            )
            if len(found) == self._limit:
                break
        self._known = looked_up
        return tuple(found)

    def _route(self, position: BusPosition | None) -> Route:
        """Return the stops of a bus's trip, or none if its trip is not known."""
        if position is None or position.trip_id is None:
            return ()
        return self._route_list.get(journey_of(position.trip_id), ())

    def _is_wanted(self, route: Route) -> bool:
        """Leave out buses that finish here or do not go where the user wants."""
        if route and self._stop.includes(route[-1]):
            return False
        later = self._stop.later_stops(route)
        if not self._destinations or not later:
            return True
        return any(place.name in self._destinations for place in later)


async def _or_empty(
    request: Awaitable[Mapping[str, BusPosition]],
) -> Mapping[str, BusPosition]:
    """Return positions, or none if Reclaim fails, so that ETAs still show."""
    try:
        return await request
    except ReclaimError:
        return {}
