"""Tests for the setup screens."""

import pytest
from aiohttp import ClientConnectionError
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.mtc_live_tracker.const import DOMAIN
from tests.fakes import FakeResponse, FakeSession, departures_reply

SEARCH_REPLY = {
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


async def test_adds_the_chosen_stop_with_all_its_ids(
    hass: HomeAssistant, session: FakeSession
) -> None:
    """Choosing Broadway covers both of its stop IDs and no other stop."""
    session.replies = [FakeResponse(SEARCH_REPLY), FakeResponse(departures_reply([]))]

    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    choices = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"name": "Broadway"}
    )
    assert choices["step_id"] == "stop"
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"stop": "1"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Broadway"
    assert result["data"] == {
        "name": "Broadway",
        "stop_ids": ["SM3", "S00426"],
        "latitude": 13.08792,
        "longitude": 80.28382,
    }


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (FakeResponse({"places": []}), "no_stops"),
        (ClientConnectionError(), "cannot_connect"),
    ],
)
async def test_user_can_search_again_after_a_problem(
    hass: HomeAssistant,
    session: FakeSession,
    reply: FakeResponse | Exception,
    error: str,
) -> None:
    """A failed search explains why and keeps the form open."""
    session.replies = [reply, FakeResponse(SEARCH_REPLY)]
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    failed = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"name": "Brodway"}
    )
    assert failed["errors"] == {"base": error}

    choices = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"name": "Broadway"}
    )
    assert choices["step_id"] == "stop"


async def test_same_stop_cannot_be_added_twice(
    hass: HomeAssistant, session: FakeSession, entry: MockConfigEntry
) -> None:
    """A stop that is already set up is refused."""
    session.replies = [FakeResponse(SEARCH_REPLY)]
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    await hass.config_entries.flow.async_configure(
        form["flow_id"], {"name": "Broadway"}
    )

    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"stop": "1"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
