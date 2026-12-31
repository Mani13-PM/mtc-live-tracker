"""Tests that Home Assistant accepts the integration."""

from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from custom_components import mtc_live_tracker


async def test_home_assistant_loads_integration(hass: HomeAssistant) -> None:
    """Home Assistant finds this code and can import it."""
    integration = await async_get_integration(hass, "mtc_live_tracker")
    await integration.async_get_component()

    assert integration.name == "Chennai MTC Live Tracker"
    assert integration.file_path == Path(mtc_live_tracker.__file__).parent
