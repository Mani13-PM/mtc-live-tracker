"""Refreshes one stop's departures for its entities."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.singleton import singleton
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_STOP_IDS, DOMAIN, REFRESH_INTERVAL
from .reclaim import Departures, ReclaimClient, ReclaimError, Stop

_LOGGER = logging.getLogger(__name__)

type MtcConfigEntry = ConfigEntry[MtcCoordinator]


@singleton(f"{DOMAIN}_client")
@callback
def get_client(hass: HomeAssistant) -> ReclaimClient:
    """Return the client that all stops share, so they share its request limit."""
    return ReclaimClient(async_get_clientsession(hass))


class MtcCoordinator(DataUpdateCoordinator[Departures]):
    """Keeps the departures of one stop up to date."""

    config_entry: MtcConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: MtcConfigEntry, client: ReclaimClient
    ) -> None:
        """Read the stop from its config entry."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=REFRESH_INTERVAL,
        )
        self._client = client
        self._stop = Stop(
            name=entry.data[CONF_NAME],
            stop_ids=tuple(entry.data[CONF_STOP_IDS]),
            latitude=entry.data[CONF_LATITUDE],
            longitude=entry.data[CONF_LONGITUDE],
        )

    async def _async_update_data(self) -> Departures:
        """Ask Reclaim for the latest departures."""
        try:
            return await self._client.departures(self._stop)
        except ReclaimError as err:
            raise UpdateFailed(str(err)) from err
