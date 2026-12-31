"""Checks that Reclaim's replies still have the format the client reads."""

from aiohttp import ClientSession

from custom_components.mtc_live_tracker.reclaim import ReclaimClient


async def test_reclaim_format() -> None:
    """Every kind of request the client makes can still be read."""
    async with ClientSession() as session:
        client = ReclaimClient(session)
        await client.feed_status()
        velachery = (await client.search_stops("Velachery"))[0]
        assert {"SM8651", "S00073", "S03147"} <= set(velachery.stop_ids)

        departures = await client.departures(velachery)
        assert departures.scheduled
        assert departures.live
        assert await client.bus_position(departures.live[0].fleet_number)
