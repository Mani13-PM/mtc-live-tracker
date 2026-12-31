"""Tests for the setup and settings screens."""

from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.mtc_live_tracker.const import DOMAIN
from tests.fakes import (
    ADYAR,
    GUINDY,
    PERIYAR_NAGAR,
    FakeReclaim,
    departures_reply,
    live_bus,
)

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
DATA = {
    "name": "Broadway",
    "all_stop_ids": ["SM3", "S00426"],
    "latitude": 13.08792,
    "longitude": 80.28382,
}


async def start(hass: HomeAssistant) -> str:
    """Open the setup screen and return its ID."""
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return form["flow_id"]


async def submit(hass: HomeAssistant, flow_id: str, **answers: Any) -> ConfigFlowResult:
    """Fill in the current screen."""
    result = await hass.config_entries.flow.async_configure(flow_id, answers)
    await hass.async_block_till_done()
    return result


async def choose_broadway(hass: HomeAssistant, flow_id: str) -> ConfigFlowResult:
    """Go through the screens up to the settings."""
    await submit(hass, flow_id, name="Broadway")
    return await submit(hass, flow_id, stop="1")


async def test_adds_the_chosen_stop_with_all_its_ids(
    hass: HomeAssistant, reclaim: FakeReclaim
) -> None:
    """Choosing Broadway covers both of its stop IDs and no other stop."""
    reclaim.stops = FOUND
    flow_id = await start(hass)

    settings = await choose_broadway(hass, flow_id)
    assert settings["step_id"] == "settings"
    result = await submit(hass, flow_id, scan_interval=60)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Broadway"
    assert result["data"] == DATA
    assert result["options"] == {
        "routes": [],
        "destinations": [],
        "stop_ids": ["SM3", "S00426"],
        "scan_interval": 60,
    }


async def test_settings_are_saved_and_applied(
    hass: HomeAssistant, reclaim: FakeReclaim
) -> None:
    """Only the chosen route and stop ID are shown."""
    reclaim.stops = FOUND
    reclaim.departures = departures_reply(
        [
            live_bus(bus="T0001", route="17D", in_min=1),
            live_bus(bus="T0002", stop_id="S00426", in_min=2),
            live_bus(bus="T0003", in_min=3),
        ]
    )
    flow_id = await start(hass)
    await choose_broadway(hass, flow_id)

    result = await submit(
        hass, flow_id, routes=[" 42 "], stop_ids=["SM3"], scan_interval=30
    )

    assert result["title"] == "Broadway 42"
    assert result["options"] == {
        "routes": ["42"],
        "destinations": [],
        "stop_ids": ["SM3"],
        "scan_interval": 30,
    }
    first = hass.states.get("sensor.broadway_42_next_bus_1_eta")
    second = hass.states.get("sensor.broadway_42_next_bus_2_eta")
    assert first is not None
    assert first.attributes["fleet_number"] == "T0003"
    assert second is not None
    assert second.state == "unknown"


async def test_destination_is_chosen_from_a_list(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """One stop can be added once for each direction of a commute."""
    reclaim.stops = FOUND
    reclaim.routes = {"1": [GUINDY, ADYAR], "2": [PERIYAR_NAGAR]}
    flow_id = await start(hass)
    settings = await choose_broadway(hass, flow_id)
    assert settings["data_schema"] is not None
    field = settings["data_schema"].schema["destinations"]
    assert field.config["options"] == [
        "Adyar B.T.",
        "Guindy",
        "Periyar Nagar B.T.",
    ]

    result = await submit(hass, flow_id, destinations=["Guindy"], scan_interval=60)

    assert result["title"] == "Broadway to Guindy"
    assert result["options"]["destinations"] == ["Guindy"]


async def test_chosen_destination_survives_a_missing_route_list(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """Changing another setting does not lose the destination."""
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "destinations": ["Guindy"]}
    )
    reclaim.failing = {"route_stops.json"}
    await hass.config_entries.async_setup(entry.entry_id)
    form = await hass.config_entries.options.async_init(entry.entry_id)

    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"destinations": ["Guindy"], "scan_interval": 90}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["destinations"] == ["Guindy"]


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


async def test_settings_work_without_route_suggestions(
    hass: HomeAssistant, reclaim: FakeReclaim
) -> None:
    """If the routes cannot be read, the user can still type one."""
    reclaim.stops = FOUND
    reclaim.failing = {"departures"}
    flow_id = await start(hass)
    await choose_broadway(hass, flow_id)

    result = await submit(hass, flow_id, routes=["21g"], scan_interval=60)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["routes"] == ["21G"]


async def test_same_stop_can_be_added_again_only_with_other_routes(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """One stop can serve two commutes, but not the same one twice."""
    reclaim.stops = FOUND
    flow_id = await start(hass)
    await choose_broadway(hass, flow_id)
    result = await submit(hass, flow_id, scan_interval=120)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"

    flow_id = await start(hass)
    await choose_broadway(hass, flow_id)
    result = await submit(hass, flow_id, routes=["42"], scan_interval=60)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_settings_can_be_changed_later(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """New settings apply at once, without a restart."""
    reclaim.departures = departures_reply(
        [live_bus(bus="T0001", route="17D"), live_bus(bus="T0002", in_min=20)]
    )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    form = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"routes": ["42"], "stop_ids": ["SM3"], "scan_interval": 90}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        "routes": ["42"],
        "destinations": [],
        "stop_ids": ["SM3"],
        "scan_interval": 90,
    }
    first = hass.states.get("sensor.broadway_next_bus_1_eta")
    assert first is not None
    assert first.attributes["fleet_number"] == "T0002"


@pytest.mark.parametrize(
    ("name", "new_name"),
    [("Broadway to Guindy", "Broadway"), ("My way home", "My way home")],
)
async def test_name_follows_the_settings_unless_the_user_chose_it(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    name: str,
    new_name: str,
) -> None:
    """A stop must not say "to Guindy" once it shows every bus."""
    hass.config_entries.async_update_entry(
        entry, title=name, options={**entry.options, "destinations": ["Guindy"]}
    )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    form = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        form["flow_id"], {"scan_interval": 60}
    )
    await hass.async_block_till_done()

    assert entry.title == new_name
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.name == new_name


async def test_stop_can_be_replaced_and_keeps_its_entities(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """Moving house does not break automations."""
    reclaim.stops = FOUND
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entities_before = hass.states.async_entity_ids()

    form = await entry.start_reconfigure_flow(hass)
    await submit(hass, form["flow_id"], name="Broadway")
    await submit(hass, form["flow_id"], stop="0")
    result = await submit(hass, form["flow_id"], scan_interval=60)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.title == "Broadway Theatre"
    assert entry.options["stop_ids"] == ["SM0975ab27"]
    assert hass.states.async_entity_ids() == entities_before
