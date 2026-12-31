"""Tests that Home Assistant accepts the integration."""

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from custom_components import mtc_live_tracker


async def test_home_assistant_loads_integration(hass: HomeAssistant) -> None:
    """Home Assistant finds the integration and imports this code."""
    integration = await async_get_integration(hass, "mtc_live_tracker")

    assert integration.name == "Chennai MTC Live Tracker"
    assert await integration.async_get_component() is mtc_live_tracker
