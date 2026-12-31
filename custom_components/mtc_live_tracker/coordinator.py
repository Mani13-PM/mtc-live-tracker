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
    Stop,
    TripEnd,
    journey_of,
)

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
        self._known: Mapping[str, BusPosition] = {}
        self._trip_ends: Mapping[str, TripEnd] = {}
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
            self._trip_ends = await self._client.trip_ends()
        positions = await _or_empty(self._client.positions_near(self._stop))
        has_fleet = False
        looked_up: dict[str, BusPosition] = {}
        found: list[NextBus] = []
        for bus in live:
            number = bus.fleet_number
            if number not in positions and not has_fleet:
                fleet = await _or_empty(self._client.fleet_positions())
                positions = {**fleet, **positions}
                has_fleet = True
            position = positions.get(number) or self._known.get(number)
            if position:
                looked_up[number] = position
            end = self._trip_end(position)
            if end and not self._is_wanted(end):
                continue
            found.append(NextBus(bus=bus, position=position, end=end))
            if len(found) == SLOTS:
                break
        self._known = looked_up
        return tuple(found)

    def _trip_end(self, position: BusPosition | None) -> TripEnd | None:
        """Return where a bus ends its trip, if its trip is known."""
        if position is None or position.trip_id is None:
            return None
        return self._trip_ends.get(journey_of(position.trip_id))

    def _is_wanted(self, end: TripEnd) -> bool:
        """Leave out buses that finish here or go somewhere the user did not choose."""
        if self._stop.is_end_of(end):
            return False
        return not self._destinations or end.name in self._destinations


async def _or_empty(
    request: Awaitable[Mapping[str, BusPosition]],
) -> Mapping[str, BusPosition]:
    """Return positions, or none if Reclaim fails, so that ETAs still show."""
    try:
        return await request
    except ReclaimError:
        return {}
