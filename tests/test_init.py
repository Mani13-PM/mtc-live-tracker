"""Tests that Home Assistant accepts the integration."""

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration


async def test_home_assistant_loads_integration(hass: HomeAssistant) -> None:
    """Home Assistant finds the integration and can import it."""
    integration = await async_get_integration(hass, "mtc_live_tracker")
    await integration.async_get_component()

    assert integration.name == "Chennai MTC Live Tracker"
    assert not integration.is_built_in
