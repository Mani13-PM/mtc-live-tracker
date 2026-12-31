"""Checks that what the guide tells users to copy really works."""

import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import unquote

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from tests.fakes import FakeReclaim, departures_reply, live_bus

GUIDE = Path("README.md").read_text(encoding="utf-8")


async def test_example_automations(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A late bus and an outage each send the message in the guide."""
    examples = re.findall(r"```yaml\n(.*?)```", GUIDE, re.DOTALL)
    config = [
        yaml_util.parse_yaml(e.replace("velachery", "broadway")) for e in examples
    ]
    assert await async_setup_component(hass, "persistent_notification", {})
    assert await async_setup_component(hass, "automation", {"automation": config})
    calls = async_capture_events(hass, "call_service")
    reclaim.departures = departures_reply([live_bus(delay_min=2)])
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert calls == []

    reclaim.departures = departures_reply([live_bus(delay_min=11)])
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    reclaim.failing = {"departures"}
    for _ in range(7):
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    assert [call.data["service_data"]["message"] for call in calls] == [
        "Bus 42 is running late.",
        "Live MTC bus data is down. Arrival times are not shown.",
    ]


def test_alert_button_points_to_the_alert() -> None:
    """The import button opens a file that exists here."""
    links = re.findall(r"blueprint_url=([^)]+)\)", GUIDE)
    (path,) = [unquote(link).partition("/blob/main/")[2] for link in links]
    assert Path(path).is_file()
