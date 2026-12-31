"""Refreshes one stop's data for its entities."""

import logging
from collections.abc import Awaitable, Mapping
from contextlib import suppress
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.singleton import singleton
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .board import Board, NextBus
from .const import CONF_DESTINATIONS, CONF_ROUTES, CONF_STOP_IDS, DOMAIN, SLOTS
from .reclaim import (
    BusPosition,
    LiveBus,
    ReclaimClient,
    ReclaimError,
    RequestDeferredError,
    Route,
    Stop,
    journey_of,
)
from .speed import SpeedEstimator

_LOGGER = logging.getLogger(__name__)

type MtcConfigEntry = ConfigEntry[MtcCoordinator]


@singleton(f"{DOMAIN}_client")
@callback
def get_client(hass: HomeAssistant) -> ReclaimClient:
    """Return the client that all stops share, so they share its request limit."""
    return ReclaimClient(async_get_clientsession(hass))


class MtcCoordinator(DataUpdateCoordinator[Board | None]):
    """Keeps the data of one stop up to date."""

    config_entry: MtcConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: MtcConfigEntry,
        client: ReclaimClient,
    ) -> None:
        """Read the stop and its settings from its config entry."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(seconds=entry.options[CONF_SCAN_INTERVAL]),
        )
        self._client = client
        self._destinations = tuple(entry.options.get(CONF_DESTINATIONS, ()))
        self._speeds = SpeedEstimator()
        self._known: Mapping[str, BusPosition] = {}
        self._route_list: Mapping[str, Route] = {}
        self._stop = Stop(
            name=entry.data[CONF_NAME],
            stop_ids=tuple(entry.options[CONF_STOP_IDS]),
            latitude=entry.data[CONF_LATITUDE],
            longitude=entry.data[CONF_LONGITUDE],
        )
        self._routes = tuple(entry.options[CONF_ROUTES])

    @property
    def live_board(self) -> Board | None:
        """Return the latest data, or None while live data is down."""
        if (
            self.last_update_success
            and self.data
            and self.data.is_live(dt_util.utcnow())
        ):
            return self.data
        return None

    async def _async_update_data(self) -> Board | None:
        """Ask Reclaim for the next buses and where they are."""
        try:
            feed = await self._client.feed_status()
            departures = await self._client.departures(self._stop, self._routes)
        except RequestDeferredError:
            return self.data
        except ReclaimError as err:
            raise UpdateFailed(str(err)) from err
        return Board(
            next_buses=await self._next_buses(departures.live),
            feed=feed,
        )

    async def _next_buses(self, live: tuple[LiveBus, ...]) -> tuple[NextBus, ...]:
        """Fill the slots with the buses the user can take."""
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
            if len(found) == SLOTS:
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
