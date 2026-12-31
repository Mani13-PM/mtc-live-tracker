"""Tests for the ready-made "bus is close" alert."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components import automation
from homeassistant.components.blueprint import models
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util import yaml as yaml_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.mtc_live_tracker.board import Board, NextBus
from custom_components.mtc_live_tracker.reclaim import FeedStatus, LiveBus, RouteStop
from tests.fakes import GUINDY, FakeReclaim

FILE = Path("blueprints/automation/mtc_live_tracker/bus_is_close.yaml")
ALERT = {"event": "alert", "event_data": {"message": "{{ message }}"}}


@pytest.fixture(autouse=True)
async def _stop_watching(hass: HomeAssistant) -> AsyncIterator[None]:
    """Turn the alert off after each test."""
    yield
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )


async def add_alert(
    hass: HomeAssistant, entry: MockConfigEntry, **inputs: Any
) -> list[str]:
    """Add a stop and an alert for it, and return the messages it will send."""
    await hass.config.async_set_time_zone("Asia/Kolkata")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.update_interval = None  # Tests set the buses themselves.
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    blueprint = models.Blueprint(
        yaml_util.load_yaml_dict(str(FILE)),
        expected_domain="automation",
        path=FILE.name,
        schema=automation.config.AUTOMATION_BLUEPRINT_SCHEMA,
    )
    chosen = {"stop": device.id, "alert": [ALERT], **inputs}
    config = {"use_blueprint": {"path": FILE.name, "input": chosen}}
    with patch.object(
        models.DomainBlueprints, "_load_blueprint", return_value=blueprint
    ):
        assert await async_setup_component(hass, "automation", {"automation": config})
    await hass.async_block_till_done()
    assert hass.states.async_entity_ids("automation")
    messages: list[str] = []
    hass.bus.async_listen("alert", lambda event: messages.append(event.data["message"]))
    return messages


def show(entry: MockConfigEntry, plate: str | None = None, **buses: int) -> None:
    """Set which buses the stop shows, and how many minutes away they are."""
    now = dt_util.utcnow()
    guindy = RouteStop(name=GUINDY[0], latitude=GUINDY[1], longitude=GUINDY[2])
    entry.runtime_data.async_set_updated_data(
        Board(
            next_buses=tuple(
                NextBus(
                    bus=LiveBus(
                        fleet_number=bus,
                        plate=plate,
                        route="42",
                        stop_id="SM3",
                        arrives_at=now + timedelta(minutes=minutes),
                        minutes=minutes,
                        delay_minutes=None,
                    ),
                    position=None,
                    end=guindy,
                )
                for bus, minutes in buses.items()
            ),
            feed=FeedStatus(ok=True, updated_at=now + timedelta(hours=1)),
        )
    )


async def wait(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: int = 2
) -> None:
    """Let time pass. The alert keeps watch, so waiting for it to end would hang."""
    for _ in range(minutes * 6):
        freezer.tick(timedelta(seconds=10))
        async_fire_time_changed(hass)
        for _ in range(50):
            await asyncio.sleep(0)


async def test_alerts_once_for_each_bus(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A bus close behind another gets its own alert, and none is repeated."""
    messages = await add_alert(hass, entry)
    show(entry, T0001=12, T0002=14)
    await wait(hass, freezer)
    assert messages == []

    show(entry, T0001=9, T0002=11)
    await wait(hass, freezer)
    assert messages == ["Broadway: bus 42 to Guindy in about 9 min."]

    show(entry, T0001=1, T0002=8)
    await wait(hass, freezer)
    show(entry, T0002=7)
    await wait(hass, freezer)
    assert messages[1:] == ["Broadway: bus 42 to Guindy in about 8 min."]


async def test_a_prediction_that_drops_out_is_not_announced_again(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The bus is remembered for a while, but its next trip counts as new."""
    messages = await add_alert(hass, entry)
    show(entry, T0001=9)
    await wait(hass, freezer)
    show(entry)
    await wait(hass, freezer, minutes=5)
    show(entry, T0001=6)
    await wait(hass, freezer)
    assert len(messages) == 1

    show(entry)
    await wait(hass, freezer, minutes=33)
    show(entry, T0001=9)
    await wait(hass, freezer)
    assert len(messages) == 2


@pytest.mark.parametrize(
    ("inputs", "alerts"),
    [
        ({"from_time": "06:50:00", "to_time": "09:00:00"}, 1),
        ({"from_time": "17:00:00", "to_time": "19:00:00"}, 0),
        ({"days": ["fri"]}, 0),
        ({"minutes": 8}, 0),
    ],
)
async def test_keeps_to_the_chosen_times_and_distance(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    inputs: dict[str, Any],
    alerts: int,
) -> None:
    """It is Thursday, 06:47. A bus already close is announced when "From" comes."""
    messages = await add_alert(hass, entry, **inputs)
    show(entry, T0001=9)
    await wait(hass, freezer, minutes=2)
    assert messages == []

    await wait(hass, freezer, minutes=2)

    assert len(messages) == alerts


async def test_a_broken_action_does_not_repeat_the_others_constantly(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Home Assistant stops at a broken action, so the alert starts again later."""
    broken = {"action": "notify.missing_phone"}
    messages = await add_alert(hass, entry, alert=[ALERT, broken])
    show(entry, T0001=0)

    await wait(hass, freezer, minutes=4)

    assert messages == ["Broadway: bus 42 to Guindy is due now."]
    await wait(hass, freezer, minutes=2)
    assert len(messages) == 2


async def test_shows_a_notification_by_default(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The alert works before the user has set up a phone."""
    assert await async_setup_component(hass, "persistent_notification", {})
    calls = async_capture_events(hass, "call_service")
    alert = yaml_util.load_yaml_dict(str(FILE))["blueprint"]["input"]["alert"]
    await add_alert(hass, entry, alert=alert["default"])
    show(entry, plate="TN00XX0001", T0001=9)

    await wait(hass, freezer)

    (call,) = [c for c in calls if c.data["domain"] == "persistent_notification"]
    assert call.data["service_data"] == {
        "title": "Your bus is close",
        "message": "Broadway: bus 42 to Guindy in about 9 min. "
        "Number plate TN00XX0001.",
    }
