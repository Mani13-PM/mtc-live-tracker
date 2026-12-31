"""Tests for working out where buses end."""

from typing import Any, cast

from custom_components.mtc_live_tracker.destinations import DestinationFinder
from custom_components.mtc_live_tracker.reclaim import (
    ReclaimClient,
    ReclaimError,
    TripEnd,
)

GUINDY = TripEnd(stop_id="S2", name="Guindy")
SAVED = {
    "timetable": "v1",
    "ends": {"100-O-UP": {"stop_id": "S2", "name": "Guindy"}},
}


class FakeClient:
    """Gives fixed answers and counts the questions."""

    def __init__(self) -> None:
        """Both sources agree that journey 100-O-UP ends at Guindy."""
        self.seen = {"100-O-UP": "S2"}
        self.ends = {"S2": GUINDY}
        self.questions = 0
        self.failing = False

    async def last_stops(self) -> dict[str, str]:
        """Return the live feed's answer."""
        self.questions += 1
        if self.failing:
            raise ReclaimError
        return self.seen

    async def route_ends(self, route: str) -> dict[str, TripEnd]:
        """Return the route's answer."""
        self.questions += 1
        return self.ends


def make_finder(
    client: FakeClient, saved: dict[str, Any] | None = None
) -> tuple[DestinationFinder, list[dict[str, Any]]]:
    """Return a finder and the list of what it saves."""
    saves: list[dict[str, Any]] = []
    finder = DestinationFinder(cast(ReclaimClient, client), saved, saves.append)
    return finder, saves


async def test_learns_a_journey_once() -> None:
    """Every later trip on the same journey is answered from memory."""
    client = FakeClient()
    finder, saves = make_finder(client)

    assert await finder.find("100-O-UP-1", "119", "v1") == GUINDY
    asked = client.questions
    assert await finder.find("100-O-UP-2", "119", "v1") == GUINDY

    assert client.questions == asked
    assert saves == [SAVED]


async def test_remembers_after_a_restart() -> None:
    """Saved journeys need no new requests."""
    client = FakeClient()
    finder, _ = make_finder(client, SAVED)

    assert await finder.find("100-O-UP-1", "119", "v1") == GUINDY
    assert client.questions == 0


async def test_a_new_timetable_starts_over() -> None:
    """A journey can end somewhere else in the next timetable."""
    client = FakeClient()
    client.seen = {}
    finder, _ = make_finder(client, SAVED)

    assert await finder.find("100-O-UP-1", "119", "v2") is None


async def test_unknown_when_the_sources_disagree() -> None:
    """A last stop that the route does not end at is not trusted."""
    client = FakeClient()
    client.seen = {"100-O-UP": "S9"}
    finder, saves = make_finder(client)

    assert await finder.find("100-O-UP-1", "119", "v1") is None
    assert saves == []


async def test_unknown_without_a_timetabled_trip() -> None:
    """Extra trips and buses without a trip are not guessed."""
    client = FakeClient()
    finder, _ = make_finder(client)

    assert await finder.find(None, "119", "v1") is None
    assert await finder.find("new-M1-T0001-20261231", "119", "v1") is None
    assert client.questions == 0


async def test_unknown_while_reclaim_fails_then_learned() -> None:
    """A failed request is tried again later."""
    client = FakeClient()
    client.failing = True
    finder, _ = make_finder(client)
    assert await finder.find("100-O-UP-1", "119", "v1") is None

    client.failing = False
    assert await finder.find("100-O-UP-1", "119", "v1") == GUINDY
