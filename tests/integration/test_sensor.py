"""Tests for the next bus sensors."""

from datetime import datetime, timedelta

from aiohttp import ClientConnectionError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.mtc_live_tracker.reclaim import INDIA
from tests.fakes import FakeResponse, FakeSession, departures_reply, live_bus

SENSORS = [f"sensor.broadway_next_bus_{slot}_eta" for slot in (1, 2, 3)]


def states(hass: HomeAssistant) -> list[str]:
    """Return the three sensor states."""
    return [state.state for name in SENSORS if (state := hass.states.get(name))]


async def set_up(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Start the integration for one stop."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def refresh(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Move past the next refresh."""
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_shows_live_buses_and_leaves_spare_slots_unknown(
    hass: HomeAssistant, session: FakeSession, entry: MockConfigEntry
) -> None:
    """Two buses fill two slots, with the details of each."""
    buses = [live_bus(), live_bus(bus="T0002", route="17D", in_min=15)]
    session.replies = [FakeResponse(departures_reply(buses))]

    await set_up(hass, entry)

    assert states(hass) == ["8", "15", "unknown"]
    first = hass.states.get(SENSORS[0])
    assert first is not None
    assert first.attributes["friendly_name"] == "Broadway Next bus 1 ETA"
    assert first.attributes["unit_of_measurement"] == "min"
    assert first.attributes["attribution"] == "Live bus data: MTC, via reclaim.city"
    assert first.attributes["route"] == "42"
    assert first.attributes["destination"] == "Periyar Nagar B.T."
    assert first.attributes["fleet_number"] == "T0001"
    assert first.attributes["plate"] == "TN00XX0001"
    assert first.attributes["stop_id"] == "SM3"
    assert first.attributes["delay_minutes"] == 2
    assert first.attributes["predicted_time"] == datetime(
        2026, 12, 31, 6, 55, tzinfo=INDIA
    )


async def test_buses_move_up_without_adding_entities(
    hass: HomeAssistant,
    session: FakeSession,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """When a bus leaves, the next one takes its slot."""
    session.replies = [
        FakeResponse(
            departures_reply([live_bus(in_min=0), live_bus(bus="T0002", in_min=9)])
        ),
        FakeResponse(
            departures_reply(
                [live_bus(bus=f"T000{n}", in_min=n * 4) for n in range(2, 7)]
            )
        ),
    ]
    await set_up(hass, entry)
    entities_before = hass.states.async_entity_ids()

    await refresh(hass, freezer)

    assert states(hass) == ["8", "12", "16"]
    assert hass.states.async_entity_ids() == entities_before


async def test_outage_recovers_without_a_restart(
    hass: HomeAssistant,
    session: FakeSession,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Sensors are unavailable while Reclaim is, then come back."""
    good = FakeResponse(departures_reply([live_bus()]))
    session.replies = [good, ClientConnectionError(), good]
    await set_up(hass, entry)

    await refresh(hass, freezer)
    assert states(hass) == ["unavailable"] * 3

    await refresh(hass, freezer)
    assert states(hass) == ["8", "unknown", "unknown"]


async def test_setup_is_retried_when_reclaim_is_down(
    hass: HomeAssistant, session: FakeSession, entry: MockConfigEntry
) -> None:
    """Home Assistant tries again later by itself."""
    session.replies = [ClientConnectionError()]

    await set_up(hass, entry)

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_stop_can_be_unloaded(
    hass: HomeAssistant, session: FakeSession, entry: MockConfigEntry
) -> None:
    """Removing a stop makes its sensors unavailable."""
    session.replies = [FakeResponse(departures_reply([live_bus()]))]
    await set_up(hass, entry)

    assert await hass.config_entries.async_unload(entry.entry_id)

    assert entry.state is ConfigEntryState.NOT_LOADED
    assert states(hass) == ["unavailable"] * 3
