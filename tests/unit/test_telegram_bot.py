"""Tests for the Telegram bot, using a made-up Telegram."""

import json
import logging
import sys
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Any, cast

import pytest
from aiohttp import ClientSession
from telegram import Update
from telegram.ext import Application
from telegram.request import BaseRequest, RequestData

from custom_components.mtc_live_tracker.limiter import RequestLimiter
from custom_components.mtc_live_tracker.reclaim import ReclaimClient
from mtc_bot import text
from mtc_bot.__main__ import HideToken
from mtc_bot.bot import BusBot
from tests.fakes import (
    ADYAR,
    BROADWAY,
    GUINDY,
    NOW,
    PERIYAR_NAGAR,
    FakeReclaim,
    departures_reply,
    live_bus,
    position_reply,
)

CHAT = {"id": 5, "type": "private"}
USER = {"id": 5, "is_bot": False, "first_name": "Rider"}
BOT = {"id": 1, "is_bot": True, "first_name": "Bus", "username": "bus_bot"}
MESSAGE = {"message_id": 1, "date": 0, "chat": CHAT}


def place(
    name: str,
    *stop_ids: str,
    lat: float = BROADWAY.latitude,
    lon: float = BROADWAY.longitude,
) -> dict[str, Any]:
    """Return a stop as Reclaim's search sends it."""
    return {
        "name": name,
        "lat": lat,
        "lon": lon,
        "stop_ids": list(stop_ids),
    }


class FakeTelegram(BaseRequest):
    """Accepts every message, and records what the bot sends."""

    def __init__(self) -> None:
        """Start with nothing sent."""
        self.sent: list[dict[str, Any]] = []
        self.refusal: str | None = None

    @property
    def read_timeout(self) -> float:
        """Return a value that Telegram's library requires."""
        return 1

    async def initialize(self) -> None:
        """Have nothing to open."""

    async def shutdown(self) -> None:
        """Have nothing to close."""

    async def do_request(
        self,
        url: str,
        method: str,
        request_data: RequestData | None = None,
        *_: object,
        **__: object,
    ) -> tuple[int, bytes]:
        """Answer one request."""
        page = url.rsplit("/", 1)[1]
        if page == "getMe":
            return 200, json.dumps({"ok": True, "result": BOT}).encode()
        if page == "answerCallbackQuery":
            return 200, b'{"ok": true, "result": true}'
        if self.refusal:
            reply = {"ok": False, "error_code": 400, "description": self.refusal}
            return 400, json.dumps(reply).encode()
        assert request_data is not None
        self.sent.append({"page": page, **request_data.parameters})
        return 200, json.dumps({"ok": True, "result": MESSAGE}).encode()


class Rider:
    """Someone who uses the bot."""

    def __init__(self) -> None:
        """Connect the bot to a made-up Telegram and Reclaim."""
        self.telegram = FakeTelegram()
        self.reclaim = FakeReclaim()
        self.reclaim.stops = {"places": [place("Broadway", "SM3", "S00426")]}
        self.reclaim.routes = {"100": [PERIYAR_NAGAR]}
        self.now = NOW
        self.limiter = RequestLimiter()
        self.app = (
            Application.builder()
            .token("1:made-up")
            .request(self.telegram)
            .get_updates_request(FakeTelegram())
            .build()
        )
        session = cast(ClientSession, self.reclaim)
        client = ReclaimClient(session, limiter=self.limiter, now=self.time)
        BusBot(client, now=self.time).add_to(self.app)

    def time(self) -> datetime:
        """Return the time that the bot sees."""
        return self.now

    async def send(self, words: str) -> dict[str, Any]:
        """Send a command and return the reply."""
        length = len(words.split()[0])
        command = {"type": "bot_command", "offset": 0, "length": length}
        return await self.update(
            message={**MESSAGE, "from": USER, "text": words, "entities": [command]}
        )

    async def share(self, lat: float, lon: float) -> dict[str, Any]:
        """Share a location and return the reply."""
        place = {"latitude": lat, "longitude": lon}
        return await self.update(message={**MESSAGE, "from": USER, "location": place})

    async def press(self, data: str) -> dict[str, Any]:
        """Press a button and return the changed message."""
        return await self.update(
            callback_query={
                "id": "1",
                "from": USER,
                "chat_instance": "1",
                "message": MESSAGE,
                "data": data,
            }
        )

    async def update(self, **content: Any) -> dict[str, Any]:
        """Give the bot something from Telegram and return its last message."""
        await self.app.process_update(
            Update.de_json({"update_id": 1, **content}, self.app.bot)
        )
        return self.telegram.sent[-1] if self.telegram.sent else {}

    def requests(self, page: str) -> int:
        """Count the requests to one of Reclaim's pages."""
        return sum(url.endswith(f"/{page}") for url, _ in self.reclaim.requests)


@pytest.fixture
async def rider() -> AsyncIterator[Rider]:
    """Return a rider whose bot is running."""
    rider = Rider()
    async with rider.app:
        yield rider


def buttons(reply: dict[str, Any]) -> list[tuple[str, str]]:
    """Return the label and data of each button."""
    return [
        (button["text"], button["callback_data"])
        for row in reply["reply_markup"]["inline_keyboard"]
        for button in row
    ]


async def test_shows_the_next_buses(rider: Rider) -> None:
    """A single match is shown at once, with what is known about each bus."""
    rider.reclaim.departures = departures_reply(
        [
            live_bus(service="Deluxe", in_min=0),
            live_bus(bus="LOST", route="17D", plate=None, in_min=15),
        ]
    )

    reply = await rider.send("/stop broadway")

    assert reply["parse_mode"] == "HTML"
    assert reply["text"] == (
        "<b>Broadway</b>\n\n"
        "<b>42</b> to Periyar Nagar B.T.: <b>due now</b>\n"
        "Deluxe\n"
        "Number plate TN00XX0001\n\n"
        "<b>17D</b>: <b>15 min</b>\n\n"
        "Updated at 06:47. Times and speeds are estimates.\n"
        "Live bus data: MTC, via reclaim.city"
    )
    assert buttons(reply) == [("Refresh", "SM3")]


async def test_refresh_adds_the_estimated_speed(rider: Rider) -> None:
    """The second GPS report gives a speed, and the message is changed in place."""
    rider.reclaim.departures = departures_reply([live_bus()])
    rider.reclaim.nearby = position_reply("T0001", fix_age_s=0)["buses"]
    await rider.send("/stop Broadway")

    rider.now += timedelta(minutes=3)
    rider.reclaim.feed_updated_at = rider.now
    rider.reclaim.nearby = position_reply("T0001", fix_age_s=0, lat=13.109)["buses"]
    reply = await rider.press("SM3")

    assert reply["page"] == "editMessageText"
    assert "Ordinary, estimated speed 20 km/h" in reply["text"]


async def test_asks_which_stop_when_several_match(rider: Rider) -> None:
    """Stops with the same name also show their stop IDs."""
    rider.reclaim.stops = {
        "places": [place("Adyar", "A1"), place("Adyar", "A2"), place("Adyar Gate", "G")]
    }

    choice = await rider.send("/stop adyar")

    assert choice["text"] == text.CHOOSE
    assert buttons(choice) == [
        ("Adyar (A1)", "A1"),
        ("Adyar (A2)", "A2"),
        ("Adyar Gate", "G"),
    ]
    assert "<b>Adyar Gate</b>" in (await rider.press("G"))["text"]


def to_guindy(rider: Rider) -> None:
    """Send one bus to Guindy and another to Periyar Nagar."""
    name, lat, lon = GUINDY
    rider.reclaim.searches = {
        "Guindy": {
            "places": [
                place(name, "G1", lat=lat, lon=lon),
                place("Guindy B.T.", "G2", lat=lat + 0.01, lon=lon),
            ]
        }
    }
    rider.reclaim.routes = {"100": [PERIYAR_NAGAR], "200": [GUINDY, ADYAR]}
    rider.reclaim.departures = departures_reply(
        [live_bus(), live_bus(bus="T0002", route="5C"), live_bus(bus="LOST", route="7")]
    )
    rider.reclaim.nearby = [
        *position_reply("T0001", trip_id="100-O-UP-1")["buses"],
        *position_reply("T0002", trip_id="200-O-UP-1")["buses"],
    ]


async def test_go_shows_only_buses_that_go_there(rider: Rider) -> None:
    """A bus that goes further still counts, and an unknown one says so."""
    to_guindy(rider)

    reply = await rider.send("/go Broadway TO Guindy")

    heading, first, second, _ = reply["text"].split("\n\n")
    assert heading == "<b>Broadway</b> to <b>Guindy</b>"
    assert first.startswith("<b>5C</b> to Adyar B.T.")
    assert second.startswith("<b>7</b>: ")
    assert second.endswith("Its route is not known, so check first.")
    assert buttons(reply) == [("Refresh", "SM3>G1")]
    assert (await rider.press("SM3>G1"))["text"] == reply["text"]
    # The same stop without a destination still shows every bus.
    assert "Periyar Nagar" in (await rider.send("/stop Broadway"))["text"]


async def test_go_can_start_from_where_the_user_is(rider: Rider) -> None:
    """Without a first stop, the bot asks for a location and uses it once."""
    to_guindy(rider)
    here = {"id": "SM3", "name": "Broadway", "lat": 13.0879, "lon": 80.2838}
    rider.reclaim.stops_nearby = [here]

    for words in ("/go Guindy", "/go to Guindy"):
        asked = await rider.send(words)
        assert asked["text"] == text.SHARE
        assert asked["reply_markup"]["keyboard"][0][0]["request_location"]
        reply = await rider.share(13.0879, 80.2838)
        assert reply["text"].startswith("<b>Broadway</b> to <b>Guindy</b>\n\n<b>5C</b>")

    assert "Buses around you" in (await rider.share(13.0879, 80.2838))["text"]


async def test_go_from_here_offers_the_closest_stops_first(rider: Rider) -> None:
    """Several stops nearby can have a bus that goes there."""
    to_guindy(rider)
    far = {"id": "P1", "name": "Periyar Nagar B.T.", "lat": 13.0929, "lon": 80.2838}
    here = {"id": "SM3", "name": "Broadway", "lat": 13.0879, "lon": 80.2838}
    rider.reclaim.stops_nearby = [far, here]
    rider.reclaim.routes = {"1": [("Periyar Nagar B.T.", 13.0929, 80.2838), GUINDY]}

    await rider.send("/go Guindy")
    choice = await rider.share(13.0879, 80.2838)

    assert choice["text"] == text.CHOOSE_TRIP
    assert buttons(choice) == [
        ("Broadway (0 m) to Guindy", "SM3>G1"),
        ("Periyar Nagar B.T. (560 m) to Guindy", "P1>G1"),
    ]


async def test_go_from_here_explains_problems(rider: Rider) -> None:
    """Each dead end gives a message, and an old request is forgotten."""
    to_guindy(rider)
    await rider.send("/go Guindy")
    assert (await rider.share(12.97, 77.59))["text"] == text.NO_STOPS_NEAR

    here = {"id": "A1", "name": "Adyar B.T.", "lat": ADYAR[1], "lon": ADYAR[2]}
    rider.reclaim.stops_nearby = [here]
    await rider.send("/go Guindy")
    assert (await rider.share(13.0, 80.2))["text"] == text.NO_DIRECT_BUS_NEAR

    await rider.send("/go Guindy")
    await rider.send("/nearby")
    assert "Buses around you" in (await rider.share(13.0, 80.2))["text"]

    await rider.send("/go Guindy")
    rider.now += timedelta(minutes=11)
    assert (await rider.share(13.0, 80.2))["text"] == text.DOWN

    await rider.send("/go Guindy")
    rider.reclaim.failing = {"stops"}
    assert (await rider.share(13.0, 80.2))["text"] == text.FAILED
    assert (await rider.send("/go Guindy"))["text"] == text.FAILED


async def test_go_offers_only_trips_that_exist(rider: Rider) -> None:
    """Of all pairs of matching stops, only those with a direct bus are shown."""
    to_guindy(rider)
    name, lat, lon = GUINDY
    rider.reclaim.searches["guin"] = {
        "places": [
            place(name, "G1", lat=lat, lon=lon),
            place("Adyar Depot", "A1", lat=ADYAR[1], lon=ADYAR[2]),
            place("Guindy B.T.", "G2", lat=lat + 0.01, lon=lon),
        ]
    }

    choice = await rider.send("/go Broadway to guin")

    assert choice["text"] == text.CHOOSE_TRIP
    assert buttons(choice) == [
        ("Broadway to Guindy", "SM3>G1"),
        ("Broadway to Adyar Depot", "SM3>A1"),
    ]
    assert (await rider.send("/go Guindy to Broadway"))["text"] == text.NO_DIRECT_BUS

    rider.now += timedelta(hours=2)
    rider.reclaim.routes = {"100": [PERIYAR_NAGAR]}
    assert (await rider.press("SM3>G1"))["text"] == text.NO_DIRECT_BUS


async def test_bus_shows_where_a_route_is(rider: Rider) -> None:
    """Buses are grouped by where they go, and silent ones are left out."""
    rider.reclaim.routes = {"100": [GUINDY, PERIYAR_NAGAR], "200": [ADYAR]}
    rider.reclaim.fleet = [
        *position_reply("T0001", lat=13.0092, lon=80.2110)["buses"],
        *position_reply("T0002", trip_id="new-200-1", lat=13.08, lon=80.28)["buses"],
        *position_reply("T0003", trip_id="200-1", fix_age_s=700)["buses"],
        *position_reply("T0004", trip_id="999-1")["buses"],
    ]

    reply = await rider.send("/bus 42")

    assert reply["text"] == (
        "<b>Route 42</b>\n\n"
        "To <b>Periyar Nagar B.T.</b>\n"
        "• Near Guindy, 2 min ago, TN00XX0001\n\n"
        "To <b>Adyar B.T.</b>\n"
        "• Near Broadway, 2 min ago, TN00XX0001\n\n"
        "Updated at 06:47. Times and speeds are estimates.\n"
        "Live bus data: MTC, via reclaim.city"
    )
    assert buttons(reply) == [("Refresh", "bus:42")]

    rider.now += timedelta(minutes=3)
    rider.reclaim.feed_updated_at = rider.now
    assert "Updated at 06:50" in (await rider.press("bus:42"))["text"]


async def test_bus_counts_those_it_leaves_out(rider: Rider) -> None:
    """A busy route still fits in one message."""
    rider.reclaim.fleet = [
        bus for n in range(7) for bus in position_reply(f"T{n}")["buses"]
    ]

    lines = (await rider.send("/bus 42"))["text"].splitlines()

    assert len([line for line in lines if line.startswith("•")]) == 5
    assert "and 2 more further back" in lines


async def test_bus_explains_problems(rider: Rider) -> None:
    """A wrong number suggests the closest ones, and an outage says so."""
    rider.reclaim.routes = {"1": [], "2": [], "3": [], "4": []}
    rider.reclaim.numbers = {"1": "105", "2": "51CT", "3": "5C"}
    assert "Do you mean 5C, 51CT, 105?" in (await rider.send("/bus 5"))["text"]
    assert (await rider.send("/bus <x"))["text"].endswith("&lt;X that I know of.")
    rider.reclaim.fleet = []
    assert "No live buses right now." in (await rider.send("/bus 42"))["text"]
    rider.now += timedelta(minutes=6)
    assert (await rider.press("bus:42"))["text"] == text.DOWN
    rider.now += timedelta(minutes=3)
    rider.reclaim.failing = {"vehicle_positions.json"}
    assert (await rider.press("bus:42"))["text"] == text.FAILED


async def test_nearby_shows_stops_and_buses(rider: Rider) -> None:
    """Both sides of the road are one stop, and Reclaim gets a rounded place."""
    asked = await rider.send("/nearby")
    assert asked["text"] == text.SHARE
    assert asked["reply_markup"]["keyboard"][0][0]["request_location"]

    side = {"name": "Broadway", "lat": 13.0879, "lon": 80.2838}
    rider.reclaim.stops_nearby = [
        {**side, "id": "FAR", "name": "Mannady", "lat": 13.0929},
        {**side, "id": "SM3"},
        {**side, "id": "S00426", "lat": 13.0881},
    ]
    rider.reclaim.fleet = [
        *position_reply("T0001", lat=13.0915, lon=80.2838)["buses"],
        *position_reply("T0002", lat=13.0880, lon=80.2838, plate=None)["buses"],
        *position_reply("OLD", lat=13.0880, lon=80.2838, fix_age_s=700)["buses"],
        *position_reply("AWAY", lat=13.1, lon=80.2)["buses"],
    ]
    rider.reclaim.routes = {"100": [PERIYAR_NAGAR]}
    rider.reclaim.departures = departures_reply([live_bus(stop_id="S00426")])

    reply = await rider.share(13.08786, 80.28382)

    assert reply["text"].split("\n\n")[1] == (
        "• <b>42</b> to Periyar Nagar B.T., 20 m away, 2 min ago\n"
        "• <b>42</b> to Periyar Nagar B.T., 410 m away, 2 min ago, TN00XX0001"
    )
    assert buttons(reply) == [("Broadway, 0 m", "SM3"), ("Mannady, 560 m", "FAR")]
    sent = rider.reclaim.requests[0][1]["params"]
    assert (sent["lat"], sent["lon"]) == ("13.088", "80.284")
    assert "<b>8 min</b>" in (await rider.press("SM3"))["text"]


async def test_nearby_does_not_narrow_a_stop(rider: Rider) -> None:
    """Refresh still covers both sides of the road after a search nearby."""
    rider.reclaim.departures = departures_reply([live_bus(stop_id="S00426")])
    await rider.send("/stop Broadway")
    stop = {"id": "SM3", "name": "Broadway", "lat": 13.0879, "lon": 80.2838}
    rider.reclaim.stops_nearby = [stop]
    await rider.share(13.0879, 80.2838)
    rider.now += timedelta(minutes=1)

    assert "<b>42</b>" in (await rider.press("SM3"))["text"]


async def test_nearby_explains_problems(rider: Rider) -> None:
    """Being far away, or an outage, gives a message."""
    assert (await rider.share(12.97, 77.59))["text"] == text.NO_STOPS_NEAR
    stop = {"id": "SM3", "name": "Broadway", "lat": 13.0879, "lon": 80.2838}
    rider.reclaim.stops_nearby = [stop]
    rider.reclaim.fleet = []
    reply = await rider.share(13.0879, 80.2838)
    assert "No live buses close to you." in reply["text"]
    rider.now += timedelta(minutes=6)
    assert (await rider.share(13.0879, 80.2838))["text"] == text.DOWN
    rider.reclaim.failing = {"stops"}
    assert (await rider.share(13.0879, 80.2838))["text"] == text.FAILED


async def test_nearby_is_only_for_direct_chats(rider: Rider) -> None:
    """Nobody has to show a group where they are."""
    group = {"id": -7, "type": "group", "title": "Riders"}
    command = {"type": "bot_command", "offset": 0, "length": 7}
    message = {**MESSAGE, "chat": group, "from": USER}

    reply = await rider.update(
        message={**message, "text": "/nearby", "entities": [command]}
    )
    assert reply["text"] == text.SHARE_PRIVATELY
    await rider.update(message={**message, "location": {"latitude": 1, "longitude": 1}})
    assert len(rider.telegram.sent) == 1
    command["length"] = 3
    reply = await rider.update(
        message={**message, "text": "/go Guindy", "entities": [command]}
    )
    assert reply["text"] == text.SEND_BOTH_STOPS


async def test_people_at_one_stop_share_an_answer(rider: Rider) -> None:
    """A busy stop does not use up the request limit."""
    await rider.send("/stop Broadway")
    await rider.send("/stop Broadway")
    assert rider.requests("departures") == 1

    rider.now += timedelta(seconds=31)
    await rider.press("SM3")
    assert rider.requests("departures") == 2


@pytest.mark.parametrize(
    ("words", "answer"),
    [
        ("/start", text.HELP),
        ("/help", text.HELP),
        ("/stop", text.NO_NAME),
        ("/stop Brodway", text.NO_MATCH),
        ("/go", text.NO_TRIP),
        ("/go Brodway", text.NO_MATCH),
        ("/bus", text.NO_ROUTE),
        ("/go Brodway to Guindy", text.NO_MATCH),
    ],
)
async def test_explains_what_to_do(rider: Rider, words: str, answer: str) -> None:
    """Every command gets a reply, even a mistaken one."""
    rider.reclaim.stops = {"places": []}

    assert (await rider.send(words))["text"] == answer


async def test_explains_problems(rider: Rider) -> None:
    """Failures give a message instead of silence."""
    assert "No live buses to show." in (await rider.send("/stop Broadway"))["text"]
    assert (await rider.press("OLD"))["text"] == text.EXPIRED

    rider.now += timedelta(minutes=6)
    assert "data is down" in (await rider.press("SM3"))["text"]

    rider.now += timedelta(minutes=1)
    rider.reclaim.failing = {"departures", "stops"}
    assert (await rider.press("SM3"))["text"] == text.FAILED
    assert (await rider.send("/stop Broadway"))["text"] == text.FAILED

    while rider.limiter.try_acquire():
        pass
    assert (await rider.send("/stop Broadway"))["text"] == text.BUSY


async def test_pressing_refresh_twice_is_harmless(
    rider: Rider, caplog: pytest.LogCaptureFixture
) -> None:
    """Telegram refuses to change a message to the same text."""
    await rider.send("/stop Broadway")
    rider.telegram.refusal = "Message is not modified: same content"

    await rider.press("SM3")

    assert "Exception" not in caplog.text
    rider.telegram.refusal = "Chat not found"
    await rider.press("SM3")
    assert "Chat not found" in caplog.text


def test_the_log_never_shows_the_token() -> None:
    """Telegram's library puts the token in its messages and errors."""
    try:
        raise ValueError("1:secret was rejected")
    except ValueError:
        error = sys.exc_info()
    record = logging.LogRecord(
        "telegram", logging.ERROR, "", 0, "GET /bot%s/getMe", ("1:secret",), error
    )

    line = HideToken("1:secret").format(record)

    assert "secret" not in line
    assert "GET /bot[token]/getMe" in line
    assert "ValueError: [token] was rejected" in line
