"""Made-up Reclaim replies and a fake web session."""

import asyncio
from datetime import datetime
from typing import Any, Self

from custom_components.mtc_live_tracker.reclaim import INDIA, Stop

NOW = datetime(2026, 12, 31, 6, 47, 30, tzinfo=INDIA)
BROADWAY = Stop(
    name="Broadway", stop_ids=("SM3", "S00426"), latitude=13.08792, longitude=80.28382
)


def live_bus(**changes: Any) -> dict[str, Any]:
    """Return one live bus as Reclaim sends it."""
    return {
        "at": "06:55",
        "route": "42",
        "towards": "Periyar Nagar B.T.",
        "stop_id": "SM3",
        "delay_min": 2,
        "bus": "T0001",
        "plate": "TN00XX0001",
        "in_min": 8,
        **changes,
    }


def departures_reply(
    buses: list[dict[str, Any]],
    departures: list[dict[str, Any]] | None = None,
    routes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a departures reply."""
    return {
        "live": {"buses": buses},
        "timetable": {"departures": departures or [], "routes": routes or []},
    }


class FakeResponse:
    """A reply from the fake session."""

    def __init__(
        self, body: Any = None, status: int = 200, retry_after: str | None = None
    ) -> None:
        """Hold what the client will read."""
        self.body = body
        self.status = status
        self.headers = {"Retry-After": retry_after} if retry_after else {}

    async def __aenter__(self) -> Self:
        """Open the reply."""
        await asyncio.sleep(0)
        return self

    async def __aexit__(self, *_: object) -> None:
        """Close the reply."""

    async def json(self) -> Any:
        """Return the body, or fail like invalid JSON does."""
        if isinstance(self.body, ValueError):
            raise self.body
        return self.body


class FakeSession:
    """Returns queued replies and records each request."""

    def __init__(self, *replies: FakeResponse | Exception) -> None:
        """Queue the replies."""
        self.replies = list(replies)
        self.requests: list[tuple[str, dict[str, Any]]] = []

    def get(self, url: str, **options: Any) -> FakeResponse:
        """Return the next reply."""
        self.requests.append((url, options))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
