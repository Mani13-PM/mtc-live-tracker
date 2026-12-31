"""Tests for the Reclaim client, using made-up buses."""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from aiohttp import ClientConnectionError, ClientSession

from custom_components.mtc_live_tracker.const import USER_AGENT, VERSION
from custom_components.mtc_live_tracker.limiter import MAX_REQUESTS
from custom_components.mtc_live_tracker.reclaim import (
    INDIA,
    ReclaimClient,
    ReclaimError,
    RequestDeferredError,
    RouteStop,
    journey_of,
)
from tests.fakes import (
    ADYAR,
    BROADWAY,
    GUINDY,
    NOW,
    PERIYAR_NAGAR,
    FakeResponse,
    FakeSession,
    departures_reply,
    fleet_reply,
    live_bus,
    position_reply,
    route_list_reply,
)


def make_client(session: FakeSession, now: datetime = NOW) -> ReclaimClient:
    """Return a client that uses the fake session and a fixed time."""
    return ReclaimClient(cast(ClientSession, session), now=lambda: now)


async def test_search_keeps_stop_ids_together_and_skips_landmarks() -> None:
    """One place carries all its stop IDs; places without any are left out."""
    place = {"name": "Broadway", "lat": 13.08792, "lon": 80.28382}
    session = FakeSession(
        FakeResponse(
            {
                "places": [
                    {**place, "stop_ids": ["SM3", "S00426"]},
                    {**place, "name": "Broadway Bus Terminus", "stop_ids": []},
                ]
            }
        )
    )

    assert await make_client(session).search_stops("Broadway") == [BROADWAY]


async def test_departures_reads_a_live_bus() -> None:
    """Every field of a live bus is read."""
    session = FakeSession(FakeResponse(departures_reply([live_bus()])))

    (bus,) = (await make_client(session).departures(BROADWAY)).live

    assert bus.fleet_number == "T0001"
    assert bus.plate == "TN00XX0001"
    assert bus.route == "42"
    assert bus.stop_id == "SM3"
    assert bus.arrives_at == datetime(2026, 12, 31, 6, 55, tzinfo=INDIA)
    assert bus.minutes == 8
    assert bus.delay_minutes == 2


async def test_departures_orders_buses_and_drops_departed_and_other_stops() -> None:
    """Only buses still coming to the chosen stop IDs are kept, soonest first."""
    session = FakeSession(
        FakeResponse(
            departures_reply(
                [
                    live_bus(bus="LATER", in_min=20),
                    live_bus(bus="LEFT", in_min=-1),
                    live_bus(bus="ELSEWHERE", stop_id="S99999"),
                    live_bus(bus="SOON", in_min=0, stop_id="S00426"),
                ]
            )
        )
    )

    live = (await make_client(session).departures(BROADWAY)).live

    assert [bus.fleet_number for bus in live] == ["SOON", "LATER"]


async def test_departures_keeps_only_the_chosen_routes() -> None:
    """Routes match exactly, in both live and scheduled departures."""
    rows = [
        {"at": "07:00", "first": "07:00", "route": route, "towards": "Somewhere"}
        for route in ("51", "51A", "3")
    ]
    reply = departures_reply(
        [live_bus(bus=row["route"], route=row["route"]) for row in rows], rows, rows
    )
    session = FakeSession(FakeResponse(reply), FakeResponse(reply))
    client = make_client(session)

    one = await client.departures(BROADWAY, ["51"])
    two = await client.departures(BROADWAY, ["3", "51"])

    assert [bus.route for bus in one.live] == ["51"]
    assert [item.route for item in one.scheduled] == ["51"]
    assert {bus.route for bus in two.live} == {"3", "51"}
    # Reclaim can filter by one route, which helps at the busiest stops.
    assert session.requests[0][1]["params"]["route"] == "51"
    assert "route" not in session.requests[1][1]["params"]


async def test_departures_accepts_a_bus_without_plate_or_delay() -> None:
    """Reclaim leaves out what it does not know."""
    bus = live_bus()
    del bus["plate"], bus["delay_min"]
    session = FakeSession(FakeResponse(departures_reply([bus])))

    (parsed,) = (await make_client(session).departures(BROADWAY)).live

    assert parsed.plate is None
    assert parsed.delay_minutes is None


async def test_departures_when_another_stop_is_closer() -> None:
    """Stop IDs that the reply does not cover are asked for one by one."""
    session = FakeSession(
        FakeResponse(departures_reply([live_bus(stop_id="X1")], stop_ids=("X1",))),
        FakeResponse(departures_reply([live_bus(bus="T2", in_min=9)])),
        FakeResponse(departures_reply([live_bus(stop_id="S00426", bus="T3")])),
    )

    departures = await make_client(session).departures(BROADWAY)

    assert [bus.fleet_number for bus in departures.live] == ["T3", "T2"]
    asked = [options["params"]["stop"] for _, options in session.requests]
    assert asked == ["13.08792,80.28382", "SM3", "S00426"]


async def test_departures_without_a_removed_stop_id() -> None:
    """A stop ID that MTC removed does not hide the buses at the others."""
    session = FakeSession(
        FakeResponse(departures_reply([live_bus()], stop_ids=("SM3",))),
        FakeResponse({"error": "no Chennai MTC stop"}, status=400),
    )

    departures = await make_client(session).departures(BROADWAY)

    assert len(departures.live) == 1


async def test_timetable_includes_routes_missing_from_the_shortened_list() -> None:
    """A route's first departure is used when the list was cut before it."""
    session = FakeSession(
        FakeResponse(
            departures_reply(
                [],
                departures=[
                    {"at": "06:46", "route": "7H", "towards": "J.J. Nagar"},
                    {"at": "06:47", "route": "17D", "towards": "K.K. Nagar"},
                ],
                routes=[
                    {"first": "06:46", "route": "7H", "towards": "J.J. Nagar"},
                    {"first": "06:47", "route": "17D", "towards": "K.K. Nagar"},
                    {"first": "07:18", "route": "42", "towards": "Periyar Nagar"},
                ],
            )
        )
    )

    scheduled = (await make_client(session).departures(BROADWAY)).scheduled

    assert [(item.route, item.departs_at.strftime("%H:%M")) for item in scheduled] == [
        ("17D", "06:47"),
        ("42", "07:18"),
    ]


@pytest.mark.parametrize(
    ("now", "clock", "expected"),
    [
        (
            datetime(2026, 12, 31, 23, 50, tzinfo=INDIA),
            "00:10",
            datetime(2027, 1, 1, 0, 10, tzinfo=INDIA),
        ),
        (
            datetime(2026, 12, 31, 23, 50, tzinfo=INDIA),
            "24:10",
            datetime(2027, 1, 1, 0, 10, tzinfo=INDIA),
        ),
        (
            datetime(2027, 1, 1, 0, 5, tzinfo=INDIA),
            "23:58",
            datetime(2026, 12, 31, 23, 58, tzinfo=INDIA),
        ),
        (
            datetime(2026, 12, 31, 18, 25, tzinfo=UTC),
            "00:10",
            datetime(2027, 1, 1, 0, 10, tzinfo=INDIA),
        ),
    ],
)
async def test_clock_times_near_midnight_get_the_right_day(
    now: datetime, clock: str, expected: datetime
) -> None:
    """Clock times carry no date, so the nearest day is used."""
    session = FakeSession(FakeResponse(departures_reply([live_bus(at=clock)])))

    (bus,) = (await make_client(session, now).departures(BROADWAY)).live

    assert bus.arrives_at == expected


async def test_fleet_positions() -> None:
    """The whole-fleet feed gives the same details as the nearby one."""
    buses = position_reply("T0001", low_floor=True)["buses"]
    client = make_client(
        FakeSession(FakeResponse({"buses": buses}), FakeResponse(fleet_reply(buses)))
    )

    nearby = await client.positions_near(BROADWAY)

    assert await client.fleet_positions() == nearby
    assert nearby["T0001"].fixed_at == NOW - timedelta(seconds=90)


async def test_buses_off_duty_have_no_trip() -> None:
    """Some buses in the fleet feed are not on a trip."""
    reply = fleet_reply(position_reply("T0001")["buses"])
    del reply["entity"][0]["vehicle"]["trip"]
    client = make_client(FakeSession(FakeResponse(reply)))

    assert (await client.fleet_positions())["T0001"].trip_id is None


async def test_positions_near_a_stop() -> None:
    """One request gives the position of every bus around."""
    buses = [
        *position_reply("T0001")["buses"],
        *position_reply("T0002", trip_id="7-O-UP-2")["buses"],
    ]
    client = make_client(FakeSession(FakeResponse({"buses": buses})))

    positions = await client.positions_near(BROADWAY)

    assert set(positions) == {"T0001", "T0002"}
    assert positions["T0002"].trip_id == "7-O-UP-2"


async def test_route_list_is_asked_for_once_an_hour() -> None:
    """Routes and destinations for every stop come from one request."""
    session = FakeSession(FakeResponse(route_list_reply({"100": [GUINDY]})))
    client = make_client(session)

    route = (await client.routes())["100"]

    assert route[-1] == RouteStop(name="Guindy", latitude=13.0092, longitude=80.2110)
    assert await client.destinations_from(BROADWAY) == ["Guindy"]
    assert len(session.requests) == 1


@pytest.mark.parametrize(
    ("trip_id", "journey"),
    [("505-O-DOWN-157741", "505"), ("new-M37157-L1001-20261231", "M37157")],
)
def test_journey_of_a_trip(trip_id: str, journey: str) -> None:
    """Timetabled and extra buses both name their journey."""
    assert journey_of(trip_id) == journey


@pytest.mark.parametrize(
    ("name", "degrees_north", "same"),
    [
        ("Broadway", 0.002, True),  # Another bay, about 220 m away.
        ("Broadway", 0.004, False),  # Another stop with the same name.
        ("Broadway Theatre", 0.0, False),
    ],
)
def test_same_stop_needs_the_same_name_and_place(
    name: str, degrees_north: float, same: bool
) -> None:
    """Different stops in Chennai can share a name."""
    place = RouteStop(
        name=name,
        latitude=BROADWAY.latitude + degrees_north,
        longitude=BROADWAY.longitude,
    )
    assert BROADWAY.includes(place) is same


async def test_destinations_are_the_stops_after_this_one() -> None:
    """Stops before this one, or on routes that do not call here, are left out."""
    reply = route_list_reply(
        {"1": [GUINDY, ADYAR], "2": [ADYAR], "3": [PERIYAR_NAGAR], "4": []}
    )
    calls = reply["2"]["d"][0]["s"]
    calls.insert(0, ["v", "Velachery", 12.9761, 80.2212])
    reply["3"]["d"][0]["s"][0] = ["b", "Broadway", 13.2, 80.3]
    client = make_client(FakeSession(FakeResponse(reply)))

    assert await client.destinations_from(BROADWAY) == ["Adyar B.T.", "Guindy"]


async def test_destinations_match_by_place_if_the_name_is_shortened() -> None:
    """Reclaim's search and route list name a few stops differently."""
    client = make_client(FakeSession(FakeResponse(route_list_reply({"1": [GUINDY]}))))
    shortened = replace(BROADWAY, name="Broad")

    assert await client.destinations_from(shortened) == ["Guindy"]


async def test_feed_status() -> None:
    """The feed's health and last update are read."""
    client = make_client(
        FakeSession(FakeResponse({"ok": False, "input_time": 1798679839}))
    )

    status = await client.feed_status()

    assert not status.ok
    assert status.updated_at == datetime.fromtimestamp(1798679839, UTC)


async def test_stops_share_answers_for_two_minutes() -> None:
    """Simultaneous and repeated questions send one request."""
    now = NOW
    session = FakeSession(FakeResponse({"buses": []}), FakeResponse({"buses": []}))
    client = ReclaimClient(cast(ClientSession, session), now=lambda: now)

    await asyncio.gather(
        client.positions_near(BROADWAY), client.positions_near(BROADWAY)
    )
    now += timedelta(seconds=119)
    await client.positions_near(BROADWAY)
    assert len(session.requests) == 1

    now += timedelta(seconds=1)
    await client.positions_near(BROADWAY)
    assert len(session.requests) == 2


@pytest.mark.parametrize(
    "reply",
    [
        ClientConnectionError(),
        TimeoutError(),
        FakeResponse(b"not JSON"),
        FakeResponse(["not", "an", "object"]),
        FakeResponse({"unexpected": True}),
        FakeResponse({"error": "bad stop"}, status=400),
    ],
)
async def test_failures_become_reclaim_errors(reply: FakeResponse | Exception) -> None:
    """Callers have one kind of error to handle."""
    with pytest.raises(ReclaimError):
        await make_client(FakeSession(reply)).departures(BROADWAY)


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_backs_off_after_a_limit_or_server_error(status: int) -> None:
    """The next request is not sent while waiting."""
    session = FakeSession(FakeResponse(status=status, retry_after="30"))
    client = make_client(session)

    with pytest.raises(ReclaimError):
        await client.departures(BROADWAY)
    with pytest.raises(ReclaimError) as waiting:
        await client.departures(BROADWAY)

    assert len(session.requests) == 1
    assert not isinstance(waiting.value, RequestDeferredError)


async def test_requests_over_the_cap_are_deferred() -> None:
    """Request 31 in a minute is not sent, and is not treated as an outage."""
    replies = [FakeResponse(departures_reply([])) for _ in range(MAX_REQUESTS)]
    session = FakeSession(*replies)
    client = make_client(session)

    for _ in range(MAX_REQUESTS):
        await client.departures(BROADWAY)
    with pytest.raises(RequestDeferredError):
        await client.departures(BROADWAY)

    assert len(session.requests) == MAX_REQUESTS


async def test_requests_name_the_project() -> None:
    """Reclaim can tell who is calling."""
    session = FakeSession(FakeResponse(departures_reply([])))
    await make_client(session).departures(BROADWAY)

    assert session.requests[0][1]["headers"] == {"User-Agent": USER_AGENT}


def test_version_matches_the_manifest() -> None:
    """The version sent to Reclaim is the released one."""
    manifest = Path("custom_components/mtc_live_tracker/manifest.json")
    assert json.loads(manifest.read_text(encoding="utf-8"))["version"] == VERSION
