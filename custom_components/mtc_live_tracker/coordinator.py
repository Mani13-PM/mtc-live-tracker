"""Refreshes one stop's data for its entities."""

import logging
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
from .const import CONF_ROUTES, CONF_STOP_IDS, DOMAIN, SLOTS
from .reclaim import (
    BusPosition,
    ReclaimClient,
    ReclaimError,
    RequestDeferredError,
    Stop,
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
        self, hass: HomeAssistant, entry: MtcConfigEntry, client: ReclaimClient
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
            next_buses=tuple(
                [
                    NextBus(bus=bus, position=await self._position(bus.fleet_number))
                    for bus in departures.live[:SLOTS]
                ]
            ),
            feed=feed,
        )

    async def _position(self, fleet_number: str) -> BusPosition | None:
        """Return a bus's position, or its last known one if Reclaim fails."""
        try:
            return await self._client.bus_position(fleet_number)
        except ReclaimError:
            known = self.data.next_buses if self.data else ()
            return next(
                (
                    item.position
                    for item in known
                    if item.bus.fleet_number == fleet_number
                ),
                None,
            )
