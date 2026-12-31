"""Tests for setting up the integration."""

from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from custom_components import mtc_live_tracker
from custom_components.mtc_live_tracker.coordinator import get_client
from tests.fakes import FakeReclaim


async def test_home_assistant_loads_integration(hass: HomeAssistant) -> None:
    """Home Assistant finds this code and can import it."""
    integration = await async_get_integration(hass, "mtc_live_tracker")
    await integration.async_get_component()

    assert integration.name == "Chennai MTC Live Tracker"
    assert integration.file_path == Path(mtc_live_tracker.__file__).parent


async def test_all_stops_share_one_client(
    hass: HomeAssistant, reclaim: FakeReclaim
) -> None:
    """One client means one request limit for the whole installation."""
    assert get_client(hass) is get_client(hass)
