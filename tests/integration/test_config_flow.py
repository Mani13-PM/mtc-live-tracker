"""Tests for the setup screens."""

from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.mtc_live_tracker.const import DOMAIN
from tests.fakes import FakeReclaim

FOUND = {
    "places": [
        {
            "name": "Broadway Theatre",
            "lat": 13.09995,
            "lon": 80.28678,
            "stop_ids": ["SM0975ab27"],
        },
        {
            "name": "Broadway",
            "lat": 13.08792,
            "lon": 80.28382,
            "stop_ids": ["SM3", "S00426"],
        },
    ]
}


async def start(hass: HomeAssistant) -> str:
    """Open the setup screen and return its ID."""
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return form["flow_id"]


async def submit(hass: HomeAssistant, flow_id: str, **answers: str) -> ConfigFlowResult:
    """Fill in the current screen."""
    result = await hass.config_entries.flow.async_configure(flow_id, answers)
    await hass.async_block_till_done()
    return result


async def test_adds_the_chosen_stop_with_all_its_ids(
    hass: HomeAssistant, reclaim: FakeReclaim
) -> None:
    """Choosing Broadway covers both of its stop IDs and no other stop."""
    reclaim.stops = FOUND
    flow_id = await start(hass)

    choices = await submit(hass, flow_id, name="Broadway")
    assert choices["step_id"] == "stop"
    result = await submit(hass, flow_id, stop="1")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Broadway"
    assert result["data"] == {
        "name": "Broadway",
        "stop_ids": ["SM3", "S00426"],
        "latitude": 13.08792,
        "longitude": 80.28382,
    }


async def test_user_can_search_again_after_a_problem(
    hass: HomeAssistant, reclaim: FakeReclaim
) -> None:
    """Each failed search explains why and keeps the form open."""
    flow_id = await start(hass)

    result = await submit(hass, flow_id, name="Brodway")
    assert result["errors"] == {"base": "no_stops"}

    reclaim.failing = {"stops"}
    result = await submit(hass, flow_id, name="Broadway")
    assert result["errors"] == {"base": "cannot_connect"}

    reclaim.failing = set()
    reclaim.stops = FOUND
    result = await submit(hass, flow_id, name="Broadway")
    assert result["step_id"] == "stop"


async def test_same_stop_cannot_be_added_twice(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """A stop that is already set up is refused."""
    reclaim.stops = FOUND
    flow_id = await start(hass)
    await submit(hass, flow_id, name="Broadway")

    result = await submit(hass, flow_id, stop="1")

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
