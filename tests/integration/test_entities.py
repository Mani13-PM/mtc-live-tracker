"""Tests for the entities of one stop."""

from datetime import datetime, timedelta
from urllib.parse import unquote

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, State
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.mtc_live_tracker.limiter import MAX_REQUESTS
from custom_components.mtc_live_tracker.reclaim import INDIA
from tests.fakes import (
    ADYAR,
    BROADWAY,
    GUINDY,
    PERIYAR_NAGAR,
    FakeReclaim,
    departures_reply,
    live_bus,
    position_reply,
)

ETAS = [f"sensor.broadway_next_bus_{slot}_eta" for slot in (1, 2, 3)]
LOCATIONS = [f"device_tracker.broadway_next_bus_{slot}_location" for slot in (1, 2, 3)]
LIVE_DATA = "binary_sensor.broadway_live_data"


def state(hass: HomeAssistant, entity_id: str) -> State:
    """Return the state of an entity that must exist."""
    found = hass.states.get(entity_id)
    assert found is not None
    return found


def states(hass: HomeAssistant, entity_ids: list[str]) -> list[str]:
    """Return the states of several entities."""
    return [state(hass, entity_id).state for entity_id in entity_ids]


async def set_up(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Start the integration for one stop."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def refresh(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, times: int = 1
) -> None:
    """Move past the next refreshes."""
    for _ in range(times):
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_shows_live_buses_and_leaves_spare_slots_unknown(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """Two buses fill two slots, with the details of each."""
    reclaim.departures = departures_reply(
        [live_bus(), live_bus(bus="T0002", route="17D", in_min=15)]
    )
    reclaim.routes = {"100": [PERIYAR_NAGAR]}

    await set_up(hass, entry)

    assert states(hass, ETAS) == ["8", "15", "unknown"]
    assert states(hass, LOCATIONS) == ["not_home", "not_home", "unknown"]
    assert state(hass, LIVE_DATA).state == "on"
    eta = state(hass, ETAS[0]).attributes
    assert eta["friendly_name"] == "Broadway Next bus 1 ETA"
    assert eta["unit_of_measurement"] == "min"
    assert eta["attribution"] == "Live bus data: MTC, via reclaim.city"
    assert {
        key: eta[key]
        for key in (
            "route",
            "destination",
            "fleet_number",
            "plate",
            "trip_id",
            "stop_id",
            "predicted_time",
            "delay_minutes",
            "gps_age_minutes",
            "stale",
            "bus_type",
            "estimated_speed_kmh",
        )
    } == {
        "route": "42",
        "destination": "Periyar Nagar B.T.",
        "fleet_number": "T0001",
        "plate": "TN00XX0001",
        "trip_id": "100-O-UP-1",
        "stop_id": "SM3",
        "predicted_time": datetime(2026, 12, 31, 6, 55, tzinfo=INDIA),
        "delay_minutes": 2,
        "gps_age_minutes": 2,
        "stale": False,
        "bus_type": "Ordinary",
        "estimated_speed_kmh": None,
    }


async def test_leaves_out_buses_that_end_at_the_stop(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
) -> None:
    """Nobody can board a bus that finishes here, even if Reclaim lists it."""
    reclaim.departures = departures_reply(
        [live_bus(bus="ENDS"), live_bus(bus="GOES", in_min=9), live_bus(bus="EXTRA")]
    )
    reclaim.nearby = [
        *position_reply("ENDS", trip_id="200-O-DOWN-1")["buses"],
        *position_reply("GOES", trip_id="100-O-UP-1")["buses"],
        *position_reply("EXTRA", trip_id="new-M1-EXTRA-20261231")["buses"],
    ]
    reclaim.routes = {
        "200": [("Broadway", BROADWAY.latitude, BROADWAY.longitude)],
        "100": [PERIYAR_NAGAR],
        "M1": [GUINDY],
    }

    await set_up(hass, entry)

    shown = [state(hass, name).attributes for name in ETAS]
    assert [item.get("fleet_number") for item in shown] == ["EXTRA", "GOES", None]
    assert [item.get("destination") for item in shown] == [
        "Guindy",
        "Periyar Nagar B.T.",
        None,
    ]


async def test_destinations_survive_a_missing_route_list(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Without the list buses still show, and an older list stays in use."""
    reclaim.departures = departures_reply([live_bus()])
    reclaim.routes = {"100": [PERIYAR_NAGAR]}
    reclaim.failing = {"route_stops.json"}
    await set_up(hass, entry)
    assert state(hass, ETAS[0]).state == "8"
    assert state(hass, ETAS[0]).attributes["destination"] is None

    reclaim.failing = set()
    await refresh(hass, freezer)
    assert state(hass, ETAS[0]).attributes["destination"] == "Periyar Nagar B.T."

    reclaim.requests.clear()
    reclaim.failing = {"route_stops.json"}
    freezer.tick(timedelta(hours=1))
    reclaim.feed_updated_at += timedelta(hours=1)
    reclaim.departures = departures_reply([live_bus(at="07:55")])
    await refresh(hass, freezer)
    assert any(url.endswith("route_stops.json") for url, _ in reclaim.requests)
    assert state(hass, ETAS[0]).attributes["destination"] == "Periyar Nagar B.T."


async def test_shows_only_the_chosen_destinations(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """A bus that goes further counts, and so does one with an unknown route."""
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "destinations": ["Guindy"]}
    )
    reclaim.departures = departures_reply(
        [live_bus(bus=bus) for bus in ("OTHER", "UNKNOWN", "PASSES", "ENDS")]
    )
    reclaim.routes = {"100": [PERIYAR_NAGAR], "200": [GUINDY, ADYAR], "300": [GUINDY]}
    reclaim.nearby = position_reply("OTHER", trip_id="100-O-UP-1")["buses"]
    reclaim.fleet = [
        *position_reply("PASSES", trip_id="200-O-UP-1")["buses"],
        *position_reply("ENDS", trip_id="300-O-UP-1")["buses"],
    ]

    await set_up(hass, entry)

    shown = [state(hass, name).attributes for name in ETAS]
    assert [bus["fleet_number"] for bus in shown] == ["UNKNOWN", "PASSES", "ENDS"]
    assert [bus["destination"] for bus in shown] == [None, "Adyar B.T.", "Guindy"]


@pytest.mark.parametrize("failing", [set(), {"buses", "vehicle_positions.json"}])
async def test_a_filter_at_a_busy_stop_stays_within_the_request_limit(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    failing: set[str],
) -> None:
    """Looking through 80 buses takes no more requests than looking at three."""
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "destinations": ["Guindy"]}
    )
    fleet = [f"B{n}" for n in range(80)]
    reclaim.departures = departures_reply([live_bus(bus=bus) for bus in fleet])
    reclaim.routes = {"100": [PERIYAR_NAGAR]}
    reclaim.fleet = [position_reply(bus)["buses"][0] for bus in fleet]
    await set_up(hass, entry)
    assert states(hass, ETAS) == ["unknown"] * 3
    reclaim.requests.clear()

    reclaim.failing = failing
    reclaim.feed_updated_at += timedelta(minutes=10)
    await refresh(hass, freezer, times=10)

    assert len(reclaim.requests) <= 40
    # Buses already known to go elsewhere stay hidden while positions fail.
    assert states(hass, ETAS) == ["unknown"] * 3


async def test_location_can_be_shown_on_a_map(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """A location has coordinates and says when it is stale."""
    reclaim.departures = departures_reply([live_bus()])
    reclaim.fleet = position_reply("T0001", fix_age_s=660)["buses"]

    await set_up(hass, entry)

    location = state(hass, LOCATIONS[0]).attributes
    assert (location["latitude"], location["longitude"]) == (13.1, 80.2)
    assert location["route"] == "42"
    assert location["fleet_number"] == "T0001"
    assert location["gps_age_minutes"] == 11
    assert location["stale"] is True
    kind, _, picture = location["entity_picture"].partition(",")
    assert kind == "data:image/svg+xml"
    assert ">42</text>" in unquote(picture)
    assert not set(picture) & set(" \"'()<>")


async def test_shows_the_type_and_speed_of_a_bus(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The marker has the type's colour, and two reports give a speed."""
    reclaim.departures = departures_reply([live_bus(service="Deluxe")])
    reclaim.nearby = position_reply("T0001", fix_age_s=0)["buses"]
    await set_up(hass, entry)

    freezer.tick(timedelta(minutes=2))
    reclaim.nearby = position_reply("T0001", fix_age_s=0, lat=13.106)["buses"]
    await refresh(hass, freezer)

    location = state(hass, LOCATIONS[0]).attributes
    assert location["bus_type"] == "Deluxe"
    assert location["estimated_speed_kmh"] == 13
    assert state(hass, ETAS[0]).attributes["estimated_speed_kmh"] == 13
    assert 'fill="#e8772e"' in unquote(location["entity_picture"])


async def test_buses_move_up_without_adding_entities(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """When a bus leaves, the next one takes its slot."""
    reclaim.departures = departures_reply(
        [live_bus(in_min=0), live_bus(bus="T0002", in_min=9)]
    )
    await set_up(hass, entry)
    entities_before = hass.states.async_entity_ids()

    reclaim.departures = departures_reply(
        [live_bus(bus=f"T000{n}", in_min=n * 4) for n in range(2, 7)]
    )
    await refresh(hass, freezer)

    assert states(hass, ETAS) == ["8", "12", "16"]
    assert state(hass, LOCATIONS[0]).attributes["fleet_number"] == "T0002"
    assert hass.states.async_entity_ids() == entities_before


@pytest.mark.parametrize("page", ["departures", "status.json"])
async def test_reports_when_reclaim_is_unreachable_and_recovers(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    page: str,
) -> None:
    """Live data turns off instead of unavailable, so automations can react."""
    reclaim.departures = departures_reply([live_bus()])
    await set_up(hass, entry)

    reclaim.failing = {page}
    await refresh(hass, freezer, times=2)
    assert state(hass, LIVE_DATA).state == "off"
    assert states(hass, ETAS + LOCATIONS) == ["unavailable"] * 6

    reclaim.failing = set()
    await refresh(hass, freezer)
    assert state(hass, LIVE_DATA).state == "on"
    assert states(hass, ETAS) == ["8", "unknown", "unknown"]


@pytest.mark.parametrize("fault", ["reported", "frozen"])
async def test_a_faulty_or_frozen_feed_counts_as_down(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry, fault: str
) -> None:
    """Reclaim can answer while the MTC feed behind it is down."""
    reclaim.departures = departures_reply([live_bus()])
    if fault == "reported":
        reclaim.feed_ok = False
    else:
        reclaim.feed_updated_at -= timedelta(minutes=6)

    await set_up(hass, entry)

    assert state(hass, LIVE_DATA).state == "off"
    assert states(hass, ETAS + LOCATIONS) == ["unavailable"] * 6


async def test_starting_during_an_outage_still_reports_it(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Restarting Home Assistant while Reclaim is down recovers by itself."""
    reclaim.failing = {"departures", "status.json"}
    await set_up(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert state(hass, LIVE_DATA).state == "off"

    reclaim.failing = set()
    await refresh(hass, freezer)

    assert state(hass, LIVE_DATA).state == "on"


async def test_missing_position_keeps_the_last_one(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A failed position request does not hide the ETA or the last position."""
    reclaim.departures = departures_reply([live_bus()])
    await set_up(hass, entry)

    reclaim.failing = {"buses", "vehicle_positions.json"}
    await refresh(hass, freezer, times=3)

    assert state(hass, ETAS[0]).state == "8"
    location = state(hass, LOCATIONS[0]).attributes
    assert location["latitude"] == 13.1
    assert location["gps_age_minutes"] == 5


async def test_waiting_for_the_request_cap_is_not_an_outage(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The last data stays on show until requests are allowed again."""
    reclaim.departures = departures_reply([live_bus()])
    await set_up(hass, entry)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("custom_components.mtc_live_tracker.limiter.MAX_REQUESTS", 0)
        await refresh(hass, freezer)

    assert state(hass, LIVE_DATA).state == "on"
    assert state(hass, ETAS[0]).state == "8"


async def test_one_stop_sends_about_two_requests_a_minute(
    hass: HomeAssistant,
    reclaim: FakeReclaim,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Positions and feed health are asked for less often than departures."""
    fleet = [f"T000{n}" for n in range(5)]
    reclaim.departures = departures_reply([live_bus(bus=bus) for bus in fleet])
    reclaim.nearby = [position_reply(bus)["buses"][0] for bus in fleet]
    await set_up(hass, entry)
    reclaim.requests.clear()

    await refresh(hass, freezer, times=10)

    assert len(reclaim.requests) <= 22
    assert MAX_REQUESTS == 30


async def test_stop_can_be_unloaded(
    hass: HomeAssistant, reclaim: FakeReclaim, entry: MockConfigEntry
) -> None:
    """Removing a stop makes its entities unavailable."""
    await set_up(hass, entry)

    assert await hass.config_entries.async_unload(entry.entry_id)

    assert entry.state is ConfigEntryState.NOT_LOADED
    assert states(hass, [*ETAS, *LOCATIONS, LIVE_DATA]) == ["unavailable"] * 7
