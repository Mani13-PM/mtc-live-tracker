"""Client for Reclaim's public transit API.

This module does not depend on Home Assistant.
"""

import asyncio
import json
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from aiohttp import ClientError, ClientResponse, ClientSession, ClientTimeout

from .const import USER_AGENT
from .limiter import RequestLimiter

API_URL = "https://api.reclaim.city/transit/v1"
FEED_URL = "https://maps.reclaim.city/mapsv2/rt"
INDIA = timezone(timedelta(hours=5, minutes=30))
TIMEOUT = ClientTimeout(total=15)
SHARED_FOR = timedelta(minutes=2)
LAST_STOPS_SHARED_FOR = timedelta(minutes=30)
ROUTES_SHARED_FOR = timedelta(days=1)
NEARBY_METRES = 5000
# The live feed lists at most 25 stops ahead, so a list near that may be cut short.
COMPLETE_BELOW = 23
TIMETABLE_MINUTES = 180
MAX_RESULTS = 100


class ReclaimError(Exception):
    """Reclaim could not give a usable answer."""


class RequestDeferredError(ReclaimError):
    """The request must wait its turn, to stay inside Reclaim's limits."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Stop:
    """A named stop, which can have several stop IDs."""

    name: str
    stop_ids: tuple[str, ...]
    latitude: float
    longitude: float

    def is_end_of(self, end: TripEnd) -> bool:
        """Return whether a trip finishes at this stop."""
        return end.stop_id in self.stop_ids or end.name == self.name


@dataclass(frozen=True, slots=True, kw_only=True)
class TripEnd:
    """The last stop of a trip."""

    stop_id: str
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LiveBus:
    """A real bus predicted to reach a stop.

    Reclaim's destination is left out, because it ignores the bus's direction.
    """

    fleet_number: str
    plate: str | None
    route: str
    stop_id: str
    arrives_at: datetime
    minutes: int
    delay_minutes: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduledDeparture:
    """A departure from the timetable, not a live prediction."""

    route: str
    destination: str
    departs_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Departures:
    """Live and scheduled departures from a stop, each soonest first."""

    live: tuple[LiveBus, ...]
    scheduled: tuple[ScheduledDeparture, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class BusPosition:
    """The last GPS position of a bus."""

    fleet_number: str
    latitude: float
    longitude: float
    fixed_at: datetime
    trip_id: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class FeedStatus:
    """The health of the MTC live feed."""

    ok: bool
    updated_at: datetime
    timetable: str


class ReclaimClient:
    """Reads MTC data, sharing answers and one request limit between stops."""

    def __init__(
        self,
        session: ClientSession,
        *,
        limiter: RequestLimiter | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Create one client per installation."""
        self._session = session
        self._limiter = limiter or RequestLimiter()
        self._now = now
        self._lock = asyncio.Lock()
        self._shared: dict[str, tuple[datetime, Any]] = {}

    async def search_stops(self, name: str) -> list[Stop]:
        """Find stops by name, best match first."""
        data = await self._get(f"{API_URL}/stops", {"system": "mtc", "q": name})
        return _parse(_stops, data)

    async def departures(self, stop: Stop, routes: Collection[str] = ()) -> Departures:
        """Return a stop's live and scheduled departures, on some routes or on all."""
        params = {
            "system": "mtc",
            "stop": f"{stop.latitude},{stop.longitude}",
            "window_min": str(TIMETABLE_MINUTES),
            "limit": str(MAX_RESULTS),
        }
        if len(routes) == 1:
            # The busiest stops have more buses than Reclaim lists in one reply.
            params["route"] = next(iter(routes))
        data = await self._get(f"{API_URL}/departures", params)
        return _parse(lambda reply: _departures(reply, stop, routes, self._now()), data)

    async def positions_near(self, stop: Stop) -> Mapping[str, BusPosition]:
        """Return the positions of the 100 buses closest to a stop."""
        return await self._get_shared(
            f"{API_URL}/buses",
            {
                "system": "mtc",
                "lat": str(stop.latitude),
                "lon": str(stop.longitude),
                "radius_m": str(NEARBY_METRES),
                "limit": str(MAX_RESULTS),
            },
            lambda reply: _positions(reply, self._now()),
        )

    async def bus_position(self, fleet_number: str) -> BusPosition | None:
        """Return where a bus is, or None if Reclaim does not list it."""
        positions = await self._get_shared(
            f"{API_URL}/buses",
            {"system": "mtc", "bus": fleet_number},
            lambda reply: _positions(reply, self._now()),
        )
        return positions.get(fleet_number)

    async def feed_status(self) -> FeedStatus:
        """Return the health of the MTC live feed."""
        return await self._get_shared(f"{FEED_URL}/status.json", {}, _feed_status)

    async def last_stops(self) -> Mapping[str, str]:
        """Return the last stop ID of each journey running now, where it is known."""
        return await self._get_shared(
            f"{FEED_URL}/trip_updates.json", {}, _last_stops, LAST_STOPS_SHARED_FOR
        )

    async def route_ends(self, route: str) -> Mapping[str, TripEnd]:
        """Return the stops where trips on a route end, by stop ID."""
        return await self._get_shared(
            f"{API_URL}/route",
            {"system": "mtc", "route": route, "limit_stops": "200"},
            _route_ends,
            ROUTES_SHARED_FOR,
        )

    async def _get_shared[T](
        self,
        url: str,
        params: Mapping[str, str],
        parser: Callable[[Mapping[str, Any]], T],
        keep: timedelta = SHARED_FOR,
    ) -> T:
        """Return an answer that all stops share until it is too old."""
        key = f"{url} {sorted(params.items())}"
        async with self._lock:
            now = self._now()
            self._shared = {
                saved: entry for saved, entry in self._shared.items() if now < entry[0]
            }
            if key not in self._shared:
                answer = _parse(parser, await self._get(url, params))
                self._shared[key] = (now + keep, answer)
            shared: T = self._shared[key][1]
            return shared

    async def _get(self, url: str, params: Mapping[str, str]) -> Mapping[str, Any]:
        """Send one request if the limiter allows it."""
        if self._limiter.is_backing_off:
            raise ReclaimError("Waiting after an earlier error")
        if not self._limiter.try_acquire():
            raise RequestDeferredError("Too many requests this minute")
        try:
            async with self._session.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT,
            ) as response:
                if response.status == 429 or response.status >= 500:
                    self._limiter.back_off(_retry_after(response))
                if response.status != 200:
                    raise ReclaimError(f"Reclaim returned HTTP {response.status}")
                # The live feed is several megabytes, so read it outside the event loop.
                data = await asyncio.to_thread(json.loads, await response.read())
        except (ClientError, TimeoutError, ValueError) as err:
            raise ReclaimError("Cannot reach Reclaim") from err
        self._limiter.reset()
        if not isinstance(data, dict):
            raise ReclaimError("Reclaim sent an unexpected reply")
        return data


def journey_of(trip_id: str) -> str | None:
    """Return the part of a trip ID that names the journey, without the departure.

    Trips that are not in the timetable have no lasting journey.
    """
    return None if trip_id.startswith("new-") else trip_id.rpartition("-")[0] or None


def _parse[T](parser: Callable[[Mapping[str, Any]], T], data: Mapping[str, Any]) -> T:
    """Run a parser, reporting a changed format as a ReclaimError."""
    try:
        return parser(data)
    except (AttributeError, KeyError, TypeError, ValueError) as err:
        raise ReclaimError("Reclaim sent an unexpected reply") from err


def _stops(data: Mapping[str, Any]) -> list[Stop]:
    return [
        Stop(
            name=place["name"],
            stop_ids=tuple(place["stop_ids"]),
            latitude=place["lat"],
            longitude=place["lon"],
        )
        for place in data["places"]
        if place["stop_ids"]
    ]


def _departures(
    data: Mapping[str, Any], stop: Stop, routes: Collection[str], now: datetime
) -> Departures:
    def wanted(route: str) -> bool:
        return not routes or route.upper() in routes

    live = [
        LiveBus(
            fleet_number=bus["bus"],
            plate=bus.get("plate"),
            route=bus["route"],
            stop_id=bus["stop_id"],
            arrives_at=_nearest(bus["at"], now),
            minutes=bus["in_min"],
            delay_minutes=bus.get("delay_min"),
        )
        for bus in data["live"]["buses"]
        if bus["stop_id"] in stop.stop_ids
        and bus["in_min"] >= 0
        and wanted(bus["route"])
    ]
    timetable = data["timetable"]
    # The departure list is cut short at busy stops, but every route has its first.
    times = [(row, row["at"]) for row in timetable["departures"]]
    times += [(row, row["first"]) for row in timetable["routes"]]
    scheduled = {
        ScheduledDeparture(
            route=row["route"],
            destination=row["towards"],
            departs_at=_nearest(clock, now),
        )
        for row, clock in times
        if wanted(row["route"])
    }
    this_minute = now.replace(second=0, microsecond=0)
    return Departures(
        live=tuple(sorted(live, key=lambda bus: bus.minutes)),
        scheduled=tuple(
            sorted(
                (item for item in scheduled if item.departs_at >= this_minute),
                key=lambda item: (item.departs_at, item.route, item.destination),
            )
        ),
    )


def _positions(data: Mapping[str, Any], now: datetime) -> dict[str, BusPosition]:
    return {
        bus["bus"]: BusPosition(
            fleet_number=bus["bus"],
            latitude=bus["lat"],
            longitude=bus["lon"],
            fixed_at=now - timedelta(seconds=bus["fix_age_s"]),
            trip_id=bus.get("trip_id"),
        )
        for bus in data["buses"]
    }


def _last_stops(data: Mapping[str, Any]) -> dict[str, str]:
    ends = {}
    for entity in data["entity"]:
        trip = entity["tripUpdate"]
        stops = trip.get("stopTimeUpdate", [])
        journey = journey_of(trip["trip"]["tripId"])
        if journey and 0 < len(stops) < COMPLETE_BELOW:
            ends[journey] = stops[-1]["stopId"]
    return ends


def _route_ends(data: Mapping[str, Any]) -> dict[str, TripEnd]:
    lasts = [direction["stops"][-1] for direction in data["directions"]]
    return {
        stop["id"]: TripEnd(stop_id=stop["id"], name=stop["name"]) for stop in lasts
    }


def _feed_status(data: Mapping[str, Any]) -> FeedStatus:
    return FeedStatus(
        ok=data["ok"],
        updated_at=datetime.fromtimestamp(data["input_time"], UTC),
        timetable=data["static_feed_version"],
    )


def _nearest(clock: str, now: datetime) -> datetime:
    """Turn an Indian clock time such as "06:48" into the moment nearest to now."""
    hour, minute = map(int, clock.split(":"))
    local = now.astimezone(INDIA)
    moment = local.replace(hour=hour % 24, minute=minute, second=0, microsecond=0)
    if moment - local > timedelta(hours=12):
        return moment - timedelta(days=1)
    if local - moment > timedelta(hours=12):
        return moment + timedelta(days=1)
    return moment


def _retry_after(response: ClientResponse) -> int | None:
    """Return the seconds Reclaim asks us to wait, if it says."""
    value = response.headers.get("Retry-After", "")
    return int(value) if value.isdecimal() else None
