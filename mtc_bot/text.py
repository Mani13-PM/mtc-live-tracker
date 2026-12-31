"""Writes the bot's messages, as Telegram's HTML."""

from datetime import datetime
from html import escape

from custom_components.mtc_live_tracker.board import Board, NextBus
from custom_components.mtc_live_tracker.const import ATTRIBUTION
from custom_components.mtc_live_tracker.reclaim import INDIA, Stop

HELP = (
    "See the next live MTC buses at your stop in Chennai.\n\n"
    "Send /stop and the name of a stop, such as:\n/stop Velachery\n\n"
    "This bot is unofficial. It is not affiliated with MTC or Reclaim."
)
NO_NAME = "Which stop? Send its name too, such as:\n/stop Velachery"
NO_MATCH = "No MTC stop matches that name. Try another spelling."
CHOOSE = "Which stop do you mean?"
EXPIRED = "That button is too old. Please send /stop and the name again."
BUSY = "Too many people are asking right now. Please try again in a minute."
FAILED = "Could not get live bus data. Please try again in a few minutes."


def board_text(stop: Stop, board: Board, now: datetime) -> str:
    """Return the next buses at a stop."""
    name = f"<b>{escape(stop.name)}</b>"
    if not board.is_live(now):
        return f"{name}\n\nLive MTC bus data is down right now. Please try again later."
    buses = [_bus_text(item, now) for item in board.next_buses]
    footer = (
        f"Updated at {now.astimezone(INDIA):%H:%M}. "
        f"Times and speeds are estimates.\n{ATTRIBUTION}"
    )
    return "\n\n".join([name, *(buses or ["No live buses to show."]), footer])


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
