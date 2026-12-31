"""Made-up Reclaim replies and a fake web session."""

import asyncio
import json
from datetime import datetime
from typing import Any, Self

from aiohttp import ClientConnectionError

from custom_components.mtc_live_tracker.reclaim import INDIA, Stop

NOW = datetime(2026, 12, 31, 6, 47, 30, tzinfo=INDIA)
BROADWAY = Stop(
    name="Broadway", stop_ids=("SM3", "S00426"), latitude=13.08792, longitude=80.28382
)


def live_bus(**changes: Any) -> dict[str, Any]:
    """Return one live bus as Reclaim sends it."""
    return {
        "at": "06:55",
        "route": "42",
        "towards": "Periyar Nagar B.T.",
        "stop_id": "SM3",
        "delay_min": 2,
        "bus": "T0001",
        "plate": "TN00XX0001",
        "in_min": 8,
        **changes,
    }


def departures_reply(
    buses: list[dict[str, Any]],
    departures: list[dict[str, Any]] | None = None,
    routes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a departures reply."""
    return {
        "live": {"buses": buses},
        "timetable": {"departures": departures or [], "routes": routes or []},
    }


class FakeResponse:
    """A reply from the fake session."""

    def __init__(
        self, body: Any = None, status: int = 200, retry_after: str | None = None
    ) -> None:
        """Hold what the client will read."""
        self.body = body
        self.status = status
        self.headers = {"Retry-After": retry_after} if retry_after else {}

    async def __aenter__(self) -> Self:
        """Open the reply."""
        await asyncio.sleep(0)
        return self

    async def __aexit__(self, *_: object) -> None:
        """Close the reply."""

    async def read(self) -> bytes:
        """Return the body as it is sent."""
        if isinstance(self.body, bytes):
            return self.body
        return json.dumps(self.body).encode()


class FakeSession:
    """Returns queued replies and records each request."""

    def __init__(self, *replies: FakeResponse | Exception) -> None:
        """Queue the replies."""
        self.replies = list(replies)
        self.requests: list[tuple[str, dict[str, Any]]] = []

    def get(self, url: str, **options: Any) -> FakeResponse:
        """Return the next reply."""
        self.requests.append((url, options))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def position_reply(fleet_number: str, **changes: Any) -> dict[str, Any]:
    """Return the position of one bus as Reclaim sends it."""
    bus = {
        "bus": fleet_number,
        "lat": 13.1,
        "lon": 80.2,
        "fix_age_s": 90,
        "trip_id": "100-O-UP-1",
    }
    return {"buses": [bus | changes]}


def trip_updates_reply(trips: dict[str, list[str]]) -> dict[str, Any]:
    """Return the live feed, given the stops ahead on each trip."""
    return {
        "entity": [
            {
                "tripUpdate": {
                    "trip": {"tripId": trip_id},
                    "stopTimeUpdate": [{"stopId": stop_id} for stop_id in stop_ids],
                }
            }
            for trip_id, stop_ids in trips.items()
        ]
    }


def route_reply(ends: list[tuple[str, str]]) -> dict[str, Any]:
    """Return a route, given the stop ID and name of the end of each direction."""
    return {
        "directions": [
            {"stops": [{"id": "FIRST", "name": "First"}, {"id": stop_id, "name": name}]}
            for stop_id, name in ends
        ]
    }


class FakeReclaim(FakeSession):
    """Answers each kind of request, and can fail on demand."""

    def __init__(self) -> None:
        """Start healthy, with no buses."""
        super().__init__()
        self.stops: dict[str, Any] = {"places": []}
        self.departures = departures_reply([])
        self.positions: dict[str, dict[str, Any]] = {}
        self.feed_ok = True
        self.feed_updated_at = NOW
        self.failing: set[str] = set()
        self.nearby: list[dict[str, Any]] = []
        self.last_stops: dict[str, list[str]] = {}
        self.route_ends: dict[str, list[tuple[str, str]]] = {}
        self.timetable = "2026-12-27"

    def get(self, url: str, **options: Any) -> FakeResponse:
        """Return the reply for this address."""
        self.requests.append((url, options))
        page = url.rsplit("/", 1)[1]
        if page in self.failing:
            raise ClientConnectionError
        if page == "stops":
            return FakeResponse(self.stops)
        if page == "departures":
            return FakeResponse(self.departures)
        if page == "buses":
            if "lat" in options["params"]:
                return FakeResponse({"buses": self.nearby})
            fleet_number = options["params"]["bus"]
            return FakeResponse(
                self.positions.get(fleet_number, position_reply(fleet_number))
            )
        if page == "trip_updates.json":
            return FakeResponse(trip_updates_reply(self.last_stops))
        if page == "route":
            ends = self.route_ends.get(options["params"]["route"], [])
            return FakeResponse(route_reply(ends))
        return FakeResponse(
            {
                "ok": self.feed_ok,
                "input_time": self.feed_updated_at.timestamp(),
                "static_feed_version": self.timetable,
            }
        )
