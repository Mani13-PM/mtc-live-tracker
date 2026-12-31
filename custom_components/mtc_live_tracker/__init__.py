"""Chennai MTC Live Tracker integration for Home Assistant."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import (
    MtcConfigEntry,
    MtcCoordinator,
    async_get_finder,
    get_client,
)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.DEVICE_TRACKER, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: MtcConfigEntry) -> bool:
    """Set up one stop."""
    coordinator = MtcCoordinator(
        hass, entry, get_client(hass), await async_get_finder(hass)
    )
    # Set up even during an outage, so that "Live data" can report it.
    await coordinator.async_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MtcConfigEntry) -> bool:
    """Remove one stop's entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
