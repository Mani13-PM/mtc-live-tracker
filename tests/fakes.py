"""Made-up Reclaim replies and a fake web session."""

import asyncio
import json
from datetime import datetime
from typing import Any, Self

from aiohttp import ClientConnectionError

from custom_components.mtc_live_tracker.reclaim import INDIA, Stop

NOW = datetime(2026, 12, 31, 6, 47, 30, tzinfo=INDIA)
ADYAR = ("Adyar B.T.", 13.0067, 80.2530)
GUINDY = ("Guindy", 13.0092, 80.2110)
PERIYAR_NAGAR = ("Periyar Nagar B.T.", 13.1098, 80.2322)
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
    stop_ids: tuple[str, ...] = BROADWAY.stop_ids,
) -> dict[str, Any]:
    """Return a departures reply."""
    return {
        "stop": {"stop_ids": stop_ids},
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
        "plate": "TN00XX0001",
    }
    return {"buses": [bus | changes]}


def fleet_reply(buses: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the whole-fleet feed, given buses as the other reply lists them."""
    return {
        "entity": [
            {
                "vehicle": {
                    "vehicle": {
                        "id": bus["bus"],
                        "wheelchairAccessible": "WHEELCHAIR_ACCESSIBLE"
                        if bus.get("low_floor")
                        else "WHEELCHAIR_INACCESSIBLE",
                        "licensePlate": bus["plate"],
                    },
                    "position": {"latitude": bus["lat"], "longitude": bus["lon"]},
                    "timestamp": str(int(NOW.timestamp()) - bus["fix_age_s"]),
                    "trip": {"tripId": bus["trip_id"]},
                }
            }
            for bus in buses
        ]
    }


def route_list_reply(
    routes: dict[str, list[tuple[str, float, float]]],
    numbers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Return the route list: every journey calls at Broadway, then these stops."""
    broadway = (BROADWAY.name, BROADWAY.latitude, BROADWAY.longitude)
    return {
        journey: {
            "sn": (numbers or {}).get(journey, "42"),
            "d": [{"s": [[str(place), *place] for place in (broadway, *later)]}],
        }
        for journey, later in routes.items()
    }


class FakeReclaim(FakeSession):
    """Answers each kind of request, and can fail on demand."""

    def __init__(self) -> None:
        """Start healthy, with no buses."""
        super().__init__()
        self.stops: dict[str, Any] = {"places": []}
        self.searches: dict[str, dict[str, Any]] = {}
        self.stops_nearby: list[dict[str, Any]] = []
        self.departures = departures_reply([])
        self.fleet = [
            bus for n in range(10) for bus in position_reply(f"T000{n}")["buses"]
        ]
        self.feed_ok = True
        self.feed_updated_at = NOW
        self.failing: set[str] = set()
        self.nearby: list[dict[str, Any]] = []
        self.routes: dict[str, list[tuple[str, float, float]]] = {}
        self.numbers: dict[str, str] = {}

    def get(self, url: str, **options: Any) -> FakeResponse:
        """Return the reply for this address."""
        self.requests.append((url, options))
        page = url.rsplit("/", 1)[1]
        if page in self.failing:
            raise ClientConnectionError
        if page == "stops":
            if "lat" in options["params"]:
                return FakeResponse({"stops": self.stops_nearby})
            name = options["params"].get("q")
            return FakeResponse(self.searches.get(name, self.stops))
        if page == "departures":
            return FakeResponse(self.departures)
        if page == "buses":
            return FakeResponse({"buses": self.nearby})
        if page == "vehicle_positions.json":
            return FakeResponse(fleet_reply(self.fleet))
        if page == "route_stops.json":
            return FakeResponse(route_list_reply(self.routes, self.numbers))
        return FakeResponse(
            {
                "ok": self.feed_ok,
                "input_time": self.feed_updated_at.timestamp(),
            }
        )
