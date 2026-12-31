"""Tests for the ready-made dashboard card."""

import re
from datetime import timedelta
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from homeassistant.util import yaml as yaml_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.mtc_live_tracker.bus_type import BusType
from custom_components.mtc_live_tracker.device_tracker import UNKNOWN_TYPE_COLOUR
from tests.fakes import (
    PERIYAR_NAGAR,
    FakeReclaim,
    departures_reply,
    live_bus,
    position_reply,
)

CARD = Path("dashboards/next_buses.yaml").read_text(encoding="utf-8")


async def show_card(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """Return the text of the card for one stop."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return card_text(hass)


def card_text(hass: HomeAssistant) -> str:
    """Return the text of the card as it is now."""
    config = yaml_util.parse_yaml(CARD)
    assert isinstance(config, dict)
    text = Template(config["cards"][1]["content"], hass).async_render()
    assert isinstance(text, str)
    return text


async def test_lists_each_bus_with_its_type_and_speed(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The card finds the stop by itself."""
    reclaim.departures = departures_reply(
        [
            live_bus(service="Deluxe"),
            live_bus(bus="LOST", route="17D", in_min=15, plate=None),
        ]
    )
    reclaim.nearby = position_reply("T0001", fix_age_s=0, trip_id="100-O-UP-1")["buses"]
    reclaim.routes = {"100": [PERIYAR_NAGAR]}
    await show_card(hass, entry)

    freezer.tick(timedelta(minutes=3))
    reclaim.nearby = position_reply(
        "T0001", fix_age_s=0, trip_id="100-O-UP-1", lat=13.106
    )["buses"]
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    speed = hass.states.get("sensor.broadway_next_bus_1_eta")
    assert speed is not None
    kmh = speed.attributes["estimated_speed_kmh"]
    assert kmh > 0
    assert card_text(hass).partition("\n\n---\n\n")[0] == (
        "**Broadway**\n\n"
        '<font color="#e8772e">⬤</font> **42** to Periyar Nagar B.T.: **8 min**\n'
        f"Deluxe, estimated speed {kmh} km/h\n"
        "Number plate TN00XX0001\n\n"
        '<font color="#0b57a4">⬤</font> **17D**: **15 min**\n'
        "Type not known, estimated speed not known yet"
    )


async def test_says_when_there_are_no_buses(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """An empty stop is not a blank card."""
    reclaim.departures = departures_reply([])

    assert "No live buses to show." in await show_card(hass, entry)


async def test_legend_matches_the_badges(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """The card has its own list of colours, which must not drift."""
    legend = (await show_card(hass, entry)).partition("---")[2]

    found = re.findall(r'color="(.*?)">⬤</font>&nbsp;(.*?)&emsp;', legend)
    assert {name.replace("&nbsp;", " "): colour for colour, name in found} == {
        kind.label: kind.colour for kind in BusType
    } | {"Type not known": UNKNOWN_TYPE_COLOUR}
