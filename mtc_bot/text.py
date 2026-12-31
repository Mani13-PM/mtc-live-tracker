"""Writes the bot's messages, as Telegram's HTML."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import datetime
from html import escape

from custom_components.mtc_live_tracker.board import STALE_AFTER, Board, NextBus
from custom_components.mtc_live_tracker.const import ATTRIBUTION
from custom_components.mtc_live_tracker.finder import RouteBus
from custom_components.mtc_live_tracker.reclaim import (
    INDIA,
    Place,
    Stop,
    metres_between,
)
from custom_components.mtc_live_tracker.speed import SpeedEstimator

DIRECTIONS_SHOWN = 8
BUSES_EACH_WAY = 5

HELP = (
    "See the next live MTC buses at your stop in Chennai.\n\n"
    "All buses at a stop:\n/stop Velachery\n\n"
    "Only buses from where you get on to where you are going:\n"
    "/go Adyar B.T. to Velachery\n\n"
    "The same, from the stops around you:\n/go Velachery\n\n"
    "Where the buses on a route are:\n/bus 91R\n\n"
    "Stops and buses around you:\n/nearby\n\n"
    "This bot is unofficial. It is not affiliated with MTC or Reclaim."
)
NO_NAME = "Which stop? Send its name too, such as:\n/stop Velachery"
NO_TRIP = (
    "Send the stop where you get on, then where you are going, such as:\n"
    "/go Adyar B.T. to Velachery\n\n"
    "Or send only where you are going, and share your location:\n"
    "/go Velachery"
)
SEND_BOTH_STOPS = (
    "Locations are private, so in a group please send both stops, such as:\n"
    "/go Adyar B.T. to Velachery"
)
SHARE = (
    "Press the button below to share where you are.\n\n"
    "I don't save your location. To find stops, I send Reclaim only your "
    "position to the nearest 100 metres or so."
)
SHARE_PRIVATELY = "Locations are private, so please send me /nearby in a direct chat."
NO_STOPS_NEAR = "I found no MTC stops within walking distance of you."
NO_ROUTE = "Which route? Send its number too, such as:\n/bus 91R"
NO_MATCH = "No MTC stop matches that name. Try another spelling."
CHOOSE = "Which stop do you mean?"
CHOOSE_TRIP = "Which trip do you mean? If yours is missing, use a longer name."
NO_DIRECT_BUS = (
    "I know of no MTC bus that goes there without a change. "
    "Try another stop nearby, or /stop to see every bus."
)
NO_DIRECT_BUS_NEAR = (
    "I know of no MTC bus that goes there without a change from the stops "
    "around you. Send /nearby to see what does leave from here."
)
EXPIRED = "That button is too old. Please send the command again."
BUSY = "Too many people are asking right now. Please try again in a minute."
FAILED = "Could not get live bus data. Please try again in a few minutes."


DOWN = "Live MTC bus data is down right now. Please try again later."


def board_text(
    stop: Stop, board: Board, now: datetime, destination: Stop | None = None
) -> str:
    """Return the next buses at a stop, which may be only those to a place."""
    name = f"<b>{escape(stop.name)}</b>"
    if destination:
        name += f" to <b>{escape(destination.name)}</b>"
    if not board.is_live(now):
        return f"{name}\n\n{DOWN}"
    buses = [_bus_text(item, now) for item in board.next_buses]
    if destination:
        buses = [
            text if item.end else f"{text}\nIts route is not known, so check first."
            for text, item in zip(buses, board.next_buses, strict=True)
        ]
    nothing = f"No live buses {'going there' if destination else 'to show'}."
    return "\n\n".join([name, *(buses or [nothing]), _footer(now)])


def unknown_route_text(number: str, others: Collection[str]) -> str:
    """Return the closest route numbers, if there are any."""
    reply = f"MTC has no route {escape(number)} that I know of."
    if others:
        reply += f" Do you mean {', '.join(map(escape, others))}?"
    return reply


def route_text(
    number: str, buses: Sequence[RouteBus], speeds: SpeedEstimator, now: datetime
) -> str:
    """Return where the buses on a route are, for each place they go to."""
    directions = defaultdict(list)
    for bus in buses:
        if now - bus.position.fixed_at <= STALE_AFTER:
            directions[bus.end.name].append(bus)
    parts = [f"<b>Route {escape(number)}</b>"]
    busiest = sorted(directions.items(), key=lambda item: -len(item[1]))
    for end, going in busiest[:DIRECTIONS_SHOWN]:
        lines = [f"To <b>{escape(end)}</b>"]
        lines += [_position_text(bus, speeds, now) for bus in going[:BUSES_EACH_WAY]]
        if (more := len(going) - BUSES_EACH_WAY) > 0:
            lines.append(f"and {more} more further back")
        parts.append("\n".join(lines))
    if not directions:
        parts.append("No live buses right now.")
    return "\n\n".join([*parts, _footer(now)])


def nearby_text(place: Place, buses: Sequence[RouteBus], now: datetime) -> str:
    """Return the buses around a place, to go above buttons for its stops."""
    lines = [
        f"• <b>{escape(bus.number)}</b> to {escape(bus.end.name)}, "
        + ", ".join(
            filter(
                None,
                [
                    f"{distance_text(place, bus.position)} away",
                    _age_text(bus, now),
                    escape(bus.position.plate or ""),
                ],
            )
        )
        for bus in buses
    ]
    return "\n\n".join(
        [
            "<b>Buses around you</b>",
            "\n".join(lines) or "No live buses close to you.",
            "Press a stop below to see its next buses.",
            _footer(now),
        ]
    )


def distance_text(start: Place, end: Place) -> str:
    """Return a distance, rounded because GPS is not exact."""
    return f"{round(metres_between(start, end), -1):.0f} m"


def _age_text(bus: RouteBus, now: datetime) -> str:
    """Return how old a position is."""
    seconds = (now - bus.position.fixed_at).total_seconds()
    return f"{max(round(seconds / 60), 0)} min ago"


def _position_text(bus: RouteBus, speeds: SpeedEstimator, now: datetime) -> str:
    """Return one line about where a bus is."""
    position = bus.position
    speed = speeds.speed_of(position.fleet_number)
    details = [
        f"Near {escape(bus.near.name)}",
        _age_text(bus, now),
        None if speed is None else f"estimated speed {speed} km/h",
        escape(position.plate) if position.plate else None,
    ]
    return "• " + ", ".join(filter(None, details))


def _footer(now: datetime) -> str:
    """Return the lines under every answer with live data."""
    return (
        f"Updated at {now.astimezone(INDIA):%H:%M}. "
        f"Times and speeds are estimates.\n{ATTRIBUTION}"
    )


def _bus_text(item: NextBus, now: datetime) -> str:
    """Return the lines about one bus, without what is not known."""
    bus = item.bus
    end = f" to {escape(item.end.name)}" if item.end else ""
    due = f"{bus.minutes} min" if bus.minutes else "due now"
    stale = item.is_stale(now)
    details = [item.bus_type.label] if item.bus_type else []
    if item.speed_kmh is not None and not stale:
        details.append(f"estimated speed {item.speed_kmh} km/h")
    lines = [f"<b>{escape(bus.route)}</b>{end}: <b>{due}</b>", ", ".join(details)]
    if bus.plate:
        lines.append(f"Number plate {escape(bus.plate)}")
    if stale:
        lines.append("Its GPS position is over 10 minutes old.")
    return "\n".join(filter(None, lines))
