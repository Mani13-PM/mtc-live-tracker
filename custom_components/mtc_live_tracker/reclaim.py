"""Client for Reclaim's public transit API.

This module does not depend on Home Assistant.
"""

import asyncio
import json
import math
from collections.abc import Callable, Collection, Mapping
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, Protocol

from aiohttp import ClientError, ClientResponse, ClientSession, ClientTimeout

from .const import USER_AGENT
from .limiter import RequestLimiter

API_URL = "https://api.reclaim.city/transit/v1"
MAPS_URL = "https://maps.reclaim.city/mapsv2"
INDIA = timezone(timedelta(hours=5, minutes=30))
TIMEOUT = ClientTimeout(total=15)
SHARED_FOR = timedelta(minutes=2)
ROUTES_SHARED_FOR = timedelta(hours=1)
NEARBY_METRES = 5000
# Different stops can share a name, but the bays of one stop are closer than this.
SAME_STOP_METRES = 300
METRES_PER_DEGREE = 111_320
TIMETABLE_MINUTES = 180
MAX_RESULTS = 100
# About 100 metres, so that Reclaim does not learn exactly where someone is.
SHARED_DECIMALS = 3


class ReclaimError(Exception):
    """Reclaim could not give a usable answer."""


class RequestDeferredError(ReclaimError):
    """The request must wait its turn, to stay inside Reclaim's limits."""


class UnknownPlaceError(ReclaimError):
    """Reclaim knows no such stop."""


class Place(Protocol):
    """Anything with a position."""

    @property
    def latitude(self) -> float: ...  # noqa: D102

    @property
    def longitude(self) -> float: ...  # noqa: D102


def metres_between(start: Place, end: Place) -> float:
    """Return the straight distance, which is accurate enough within a city."""
    north = end.latitude - start.latitude
    east = (end.longitude - start.longitude) * math.cos(math.radians(start.latitude))
    return math.hypot(north, east) * METRES_PER_DEGREE


@dataclass(frozen=True, slots=True, kw_only=True)
class Stop:
    """A named stop, which can have several stop IDs."""

    name: str
    stop_ids: tuple[str, ...]
    latitude: float
    longitude: float

    def is_near(self, place: RouteStop) -> bool:
        """Return whether a place is close enough to be part of this stop."""
        return metres_between(self, place) <= SAME_STOP_METRES

    def includes(self, place: RouteStop) -> bool:
        """Return whether a stop on a route is this one.

        Different stops can share a name, so the place has to match too.
        """
        return place.name == self.name and self.is_near(place)

    def later_stops(self, route: Route) -> Route:
        """Return the stops a bus reaches after this one, if it calls here."""
        calls = [n for n, place in enumerate(route) if self.includes(place)]
        # Reclaim's search shortens a few names, so those stops match by place alone.
        calls = calls or [n for n, place in enumerate(route) if self.is_near(place)]
        return route[calls[0] + 1 :] if calls else ()


@dataclass(frozen=True, slots=True, kw_only=True)
class RouteStop:
    """One stop on a route."""

    name: str
    latitude: float
    longitude: float


type Route = tuple[RouteStop, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RouteList:
    """The stops and the route number of every journey."""

    stops: Mapping[str, Route]
    numbers: Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Trip:
    """Two stops that a bus joins without a change."""

    origin: Stop
    destination: Stop
    # The route list can have several names for one stop.
    destination_names: frozenset[str]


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
    service: str = ""
    electric: bool = False
    ac: bool = False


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
    low_floor: bool
    plate: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class FeedStatus:
    """The health of the MTC live feed."""

    ok: bool
    updated_at: datetime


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

    async def stops_near(self, place: Place) -> list[Stop]:
        """Find the stops within walking distance, the closest first."""
        data = await self._get(
            f"{API_URL}/stops",
            {
                "system": "mtc",
                "lat": str(round(place.latitude, SHARED_DECIMALS)),
                "lon": str(round(place.longitude, SHARED_DECIMALS)),
            },
        )
        stops = _parse(_stops_near, data)
        return sorted(stops, key=lambda stop: metres_between(place, stop))

    async def departures(self, stop: Stop, routes: Collection[str] = ()) -> Departures:
        """Return a stop's live and scheduled departures, on some routes or on all."""
        params = {
            "system": "mtc",
            "window_min": str(TIMETABLE_MINUTES),
            "limit": str(MAX_RESULTS),
        }
        if len(routes) == 1:
            # The busiest stops have more buses than Reclaim lists in one reply.
            params["route"] = next(iter(routes))

        async def ask(place: str) -> Mapping[str, Any]:
            return await self._get(f"{API_URL}/departures", {**params, "stop": place})

        # One request by place covers all stop IDs, unless another stop is closer.
        replies = [await ask(f"{stop.latitude},{stop.longitude}")]
        covered = _parse(lambda reply: set(reply["stop"]["stop_ids"]), replies[0])
        for stop_id in stop.stop_ids:
            if stop_id not in covered:
                with suppress(UnknownPlaceError):
                    replies.append(await ask(stop_id))
        found = [
            _parse(lambda reply: _departures(reply, stop, routes, self._now()), data)
            for data in replies
        ]
        return Departures(
            live=tuple(
                sorted((b for d in found for b in d.live), key=lambda b: b.minutes)
            ),
            scheduled=tuple(
                sorted(
                    {item for d in found for item in d.scheduled},
                    key=lambda item: (item.departs_at, item.route, item.destination),
                )
            ),
        )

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

    async def fleet_positions(self) -> Mapping[str, BusPosition]:
        """Return the position of every bus, for those not near the stop."""
        return await self._get_shared(
            f"{MAPS_URL}/rt/vehicle_positions.json", {}, _fleet_positions
        )

    async def feed_status(self) -> FeedStatus:
        """Return the health of the MTC live feed."""
        return await self._get_shared(f"{MAPS_URL}/rt/status.json", {}, _feed_status)

    async def routes(self) -> Mapping[str, Route]:
        """Return the stops of every journey, in order."""
        return (await self.route_list()).stops

    async def route_list(self) -> RouteList:
        """Return every journey that MTC runs."""
        return await self._get_shared(
            f"{MAPS_URL}/data/route_stops.json", {}, _route_list, ROUTES_SHARED_FOR
        )

    async def destinations_from(self, stop: Stop) -> list[str]:
        """Return the names of the stops that buses from a stop go on to."""
        return await asyncio.to_thread(_destinations, await self.routes(), stop)

    async def direct_trips(
        self, origins: Collection[Stop], destinations: Collection[Stop]
    ) -> list[Trip]:
        """Return the pairs of these stops that a bus joins without a change."""
        return await asyncio.to_thread(
            _direct_trips, await self.routes(), origins, destinations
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
                data = await self._get(url, params)
                # The largest answers take a while, so keep them off the event loop.
                answer = await asyncio.to_thread(_parse, parser, data)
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
                if response.status == 400:
                    raise UnknownPlaceError("Reclaim does not know this place")
                if response.status != 200:
                    raise ReclaimError(f"Reclaim returned HTTP {response.status}")
                # The route list is large, so read it outside the event loop.
                data = await asyncio.to_thread(json.loads, await response.read())
        except (ClientError, TimeoutError, ValueError) as err:
            raise ReclaimError("Cannot reach Reclaim") from err
        self._limiter.reset()
        if not isinstance(data, dict):
            raise ReclaimError("Reclaim sent an unexpected reply")
        return data


def journey_of(trip_id: str) -> str:
    """Return the part of a trip ID that names the journey in the route list.

    Extra buses, which are not in the timetable, have "new-" before it.
    """
    return trip_id.removeprefix("new-").partition("-")[0]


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


def _stops_near(data: Mapping[str, Any]) -> list[Stop]:
    # This reply lists each side of the road separately, so join them.
    stops: list[Stop] = []
    for row in data["stops"]:
        found = Stop(
            name=row["name"],
            stop_ids=(row["id"],),
            latitude=row["lat"],
            longitude=row["lon"],
        )
        for index, stop in enumerate(stops):
            if stop.name == found.name and metres_between(stop, found) <= (
                SAME_STOP_METRES
            ):
                stops[index] = replace(stop, stop_ids=stop.stop_ids + found.stop_ids)
                break
        else:
            stops.append(found)
    return stops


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
            service=bus.get("service", ""),
            electric=bus.get("electric", False),
            ac=bus.get("ac", False),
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
        live=tuple(live),
        scheduled=tuple(item for item in scheduled if item.departs_at >= this_minute),
    )


def _positions(data: Mapping[str, Any], now: datetime) -> dict[str, BusPosition]:
    return {
        bus["bus"]: BusPosition(
            fleet_number=bus["bus"],
            latitude=bus["lat"],
            longitude=bus["lon"],
            fixed_at=now - timedelta(seconds=bus["fix_age_s"]),
            trip_id=bus.get("trip_id"),
            low_floor=bus.get("low_floor", False),
            plate=bus.get("plate"),
        )
        for bus in data["buses"]
    }


def _fleet_positions(data: Mapping[str, Any]) -> dict[str, BusPosition]:
    buses = [entity["vehicle"] for entity in data["entity"]]
    return {
        bus["vehicle"]["id"]: BusPosition(
            fleet_number=bus["vehicle"]["id"],
            latitude=bus["position"]["latitude"],
            longitude=bus["position"]["longitude"],
            fixed_at=datetime.fromtimestamp(int(bus["timestamp"]), UTC),
            trip_id=bus.get("trip", {}).get("tripId"),
            low_floor=bus["vehicle"].get("wheelchairAccessible")
            == "WHEELCHAIR_ACCESSIBLE",
            plate=bus["vehicle"].get("licensePlate"),
        )
        for bus in buses
    }


def _route_list(data: Mapping[str, Any]) -> RouteList:
    # The same stops appear on many routes, so keep one copy of each.
    places: dict[str, RouteStop] = {}
    for route in data.values():
        for stop_id, name, latitude, longitude in route["d"][0]["s"]:
            places.setdefault(
                stop_id, RouteStop(name=name, latitude=latitude, longitude=longitude)
            )
    return RouteList(
        stops={
            journey: tuple(places[stop[0]] for stop in route["d"][0]["s"])
            for journey, route in data.items()
        },
        numbers={journey: route["sn"] for journey, route in data.items()},
    )


def _destinations(routes: Mapping[str, Route], stop: Stop) -> list[str]:
    return sorted({place.name for place in _places_after(routes, stop)} - {stop.name})


def _direct_trips(
    routes: Mapping[str, Route],
    origins: Collection[Stop],
    destinations: Collection[Stop],
) -> list[Trip]:
    trips = []
    for origin in origins:
        places = _places_after(routes, origin)
        for destination in destinations:
            names = {place.name for place in places if destination.includes(place)}
            names = names or {p.name for p in places if destination.is_near(p)}
            if names and destination.name != origin.name:
                trips.append(
                    Trip(
                        origin=origin,
                        destination=destination,
                        destination_names=frozenset(names),
                    )
                )
    return trips


def _places_after(routes: Mapping[str, Route], stop: Stop) -> set[RouteStop]:
    """Return everywhere that buses go on to from a stop."""
    calling = [route for route in routes.values() if any(map(stop.includes, route))]
    return {
        place
        for route in calling or routes.values()
        for place in stop.later_stops(route)
    }


def _feed_status(data: Mapping[str, Any]) -> FeedStatus:
    return FeedStatus(
        ok=data["ok"],
        updated_at=datetime.fromtimestamp(data["input_time"], UTC),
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
