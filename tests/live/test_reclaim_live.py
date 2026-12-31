"""Checks that Reclaim's replies still have the format the client reads."""

from aiohttp import ClientSession

from custom_components.mtc_live_tracker.reclaim import ReclaimClient, journey_of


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
        fleet = await client.fleet_positions()
        assert any(bus.fleet_number in fleet for bus in departures.live)

        nearby = await client.positions_near(velachery)
        trips = [bus.trip_id for bus in nearby.values() if bus.trip_id]
        routes = await client.routes()
        assert "Saidapet" in await client.destinations_from(velachery)
        known = sum(journey_of(trip) in routes for trip in trips)
        assert trips
        assert known >= 0.9 * len(trips)
