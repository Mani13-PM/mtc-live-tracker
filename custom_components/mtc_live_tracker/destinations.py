"""Works out where each bus really ends its trip.

Reclaim's departures name one destination per route, whichever way the bus is going.
The first part of a trip ID always means the same journey, so its last stop has to be
learned only once. It is accepted when two of Reclaim's sources agree: the live feed,
which lists the stops ahead of each bus, and the route's own list of ends.

This module does not depend on Home Assistant.
"""

from collections.abc import Callable, Mapping
from typing import Any

from .reclaim import ReclaimClient, ReclaimError, TripEnd, journey_of


class DestinationFinder:
    """Remembers the last stop of every journey it has confirmed."""

    def __init__(
        self,
        client: ReclaimClient,
        saved: Mapping[str, Any] | None,
        save: Callable[[dict[str, Any]], None],
    ) -> None:
        """Start with what was learned before."""
        self._client = client
        self._save = save
        self._timetable: str | None = saved["timetable"] if saved else None
        self._confirmed = (
            {journey: TripEnd(**end) for journey, end in saved["ends"].items()}
            if saved
            else {}
        )
        self._seen: dict[str, str] = {}

    async def find(
        self, trip_id: str | None, route: str, timetable: str
    ) -> TripEnd | None:
        """Return where a trip ends, or None while that is not certain."""
        if timetable != self._timetable:
            self._timetable = timetable
            self._confirmed.clear()
            self._seen.clear()
        if trip_id is None or (journey := journey_of(trip_id)) is None:
            return None
        if journey not in self._confirmed:
            try:
                end = await self._confirm(journey, route)
            except ReclaimError:
                return None
            if end is None:
                return None
            self._confirmed[journey] = end
            self._save(self._as_saved())
        return self._confirmed[journey]

    async def _confirm(self, journey: str, route: str) -> TripEnd | None:
        """Return the journey's last stop if both sources agree on it."""
        if journey not in self._seen:
            self._seen.update(await self._client.last_stops())
        stop_id = self._seen.get(journey)
        if stop_id is None:
            return None
        return (await self._client.route_ends(route)).get(stop_id)

    def _as_saved(self) -> dict[str, Any]:
        """Return everything worth keeping after a restart."""
        return {
            "timetable": self._timetable,
            "ends": {
                journey: {"stop_id": end.stop_id, "name": end.name}
                for journey, end in self._confirmed.items()
            },
        }
