"""Answers the bot's commands and buttons."""

import logging
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ChatType, ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from custom_components.mtc_live_tracker.board import STALE_AFTER, Board
from custom_components.mtc_live_tracker.finder import (
    BusFinder,
    buses_near,
    buses_on_route,
)
from custom_components.mtc_live_tracker.reclaim import (
    Place,
    ReclaimClient,
    ReclaimError,
    RequestDeferredError,
    Stop,
    Trip,
)
from custom_components.mtc_live_tracker.speed import SpeedEstimator

from . import text

_LOGGER = logging.getLogger(__name__)

type App = Application[Any, Any, Any, Any, Any, Any]

BUSES_SHOWN = 5
CHOICES_SHOWN = 10
NEARBY_SHOWN = 5
GOING_TO = "going_to"
# After this, a shared location no longer belongs to an earlier /go.
WAIT_FOR_LOCATION = timedelta(minutes=10)
NEARBY_METRES = 1000
ROUTE_BUTTON = "bus:"
# People at the same stop share an answer, which saves requests to Reclaim.
BOARD_SHARED_FOR = timedelta(seconds=30)


class BusBot:
    """Shows the next buses at any stop."""

    def __init__(
        self,
        client: ReclaimClient,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Create one bot, whose users share the client's request limit."""
        self._client = client
        self._now = now
        self._speeds = SpeedEstimator()
        self._boards: dict[tuple[Stop, frozenset[str]], tuple[datetime, Board]] = {}
        # Buttons carry only stop IDs, because Telegram limits their size.
        self._stops: dict[str, Stop] = {}

    def add_to(self, app: App) -> None:
        """Connect the commands and buttons."""
        app.add_handler(CommandHandler(["start", "help"], self.help))
        app.add_handler(CommandHandler("stop", self.stop))
        app.add_handler(CommandHandler("go", self.go))
        app.add_handler(CommandHandler("bus", self.bus))
        app.add_handler(CommandHandler("nearby", self.nearby))
        app.add_handler(
            MessageHandler(filters.LOCATION & filters.ChatType.PRIVATE, self.location)
        )
        app.add_handler(CallbackQueryHandler(self.press))

    async def help(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        """Explain the bot."""
        if message := update.effective_message:
            await message.reply_text(text.HELP)

    async def stop(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show the buses at a stop, or ask which one if several match."""
        if (message := update.effective_message) is None:
            return
        name = " ".join(context.args or ())
        if not name:
            await message.reply_text(text.NO_NAME)
            return
        try:
            stops = await self._search(name)
        except ReclaimError as err:
            await message.reply_text(_problem(err))
            return
        if not stops:
            await message.reply_text(text.NO_MATCH)
        elif len(stops) == 1:
            reply, buttons = await self._show(stops[0])
            await message.reply_text(
                reply, parse_mode=ParseMode.HTML, reply_markup=buttons
            )
        else:
            await message.reply_text(text.CHOOSE, reply_markup=_choices(stops))

    async def go(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show the buses from one stop, or from where the user is, to another."""
        if (message := update.effective_message) is None:
            return
        words = re.sub(r"^to\s+", "", " ".join(context.args or ()), flags=re.IGNORECASE)
        names = re.split(r"\s+to\s+", words, flags=re.IGNORECASE)
        if not words or len(names) > 2:
            await message.reply_text(text.NO_TRIP)
            return
        if len(names) == 1:
            await self._go_from_here(message, names[0], context)
            return
        try:
            origins, destinations = [await self._search(name) for name in names]
            trips = await self._client.direct_trips(
                _exact(origins, names[0]), _exact(destinations, names[1])
            ) or await self._client.direct_trips(origins, destinations)
        except ReclaimError as err:
            await message.reply_text(_problem(err))
            return
        if not origins or not destinations:
            await message.reply_text(text.NO_MATCH)
        elif not trips:
            await message.reply_text(text.NO_DIRECT_BUS)
        else:
            await self._reply_with_trips(message, trips)

    async def _go_from_here(
        self, message: Message, name: str, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Ask where the user is, and remember where they are going."""
        if message.chat.type != ChatType.PRIVATE:
            await message.reply_text(text.SEND_BOTH_STOPS)
            return
        try:
            destinations = await self._search(name)
        except ReclaimError as err:
            await message.reply_text(_problem(err))
            return
        if not destinations:
            await message.reply_text(text.NO_MATCH)
            return
        if context.chat_data is not None:
            until = self._now() + WAIT_FOR_LOCATION
            context.chat_data[GOING_TO] = (until, name, destinations)
        await _ask_location(message)

    async def _show_trips_from(
        self, message: Message, place: Place, name: str, destinations: list[Stop]
    ) -> None:
        """Show the buses from the stops around a place."""
        try:
            origins = self._remember(await self._client.stops_near(place))
            trips = await self._client.direct_trips(
                origins, _exact(destinations, name)
            ) or await self._client.direct_trips(origins, destinations)
        except ReclaimError as err:
            await message.reply_text(_problem(err))
            return
        if not origins:
            await message.reply_text(text.NO_STOPS_NEAR)
        elif not trips:
            await message.reply_text(text.NO_DIRECT_BUS_NEAR)
        else:
            await self._reply_with_trips(message, trips, place)

    async def _reply_with_trips(
        self, message: Message, trips: list[Trip], place: Place | None = None
    ) -> None:
        """Show the buses for a trip, or ask which one if there are several."""
        if len(trips) == 1:
            reply, buttons = await self._show(trips[0].origin, trips[0].destination)
            await message.reply_text(
                reply, parse_mode=ParseMode.HTML, reply_markup=buttons
            )
        else:
            await message.reply_text(
                text.CHOOSE_TRIP,
                reply_markup=_trip_choices(trips[:CHOICES_SHOWN], place),
            )

    async def bus(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show where the buses on a route are."""
        if (message := update.effective_message) is None:
            return
        if number := "".join(context.args or ()).upper():
            reply, buttons = await self._show_route(number)
            await message.reply_text(
                reply, parse_mode=ParseMode.HTML, reply_markup=buttons
            )
        else:
            await message.reply_text(text.NO_ROUTE)

    async def nearby(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Ask where the user is. Telegram allows this only in a direct chat."""
        if (message := update.effective_message) is None:
            return
        if message.chat.type != ChatType.PRIVATE:
            await message.reply_text(text.SHARE_PRIVATELY)
            return
        if context.chat_data is not None:
            context.chat_data.pop(GOING_TO, None)
        await _ask_location(message)

    async def location(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        """Answer the /go or /nearby that asked for a location."""
        message = update.message
        if message is None or (place := message.location) is None:
            return
        trip = (context.chat_data or {}).pop(GOING_TO, None)
        if trip and self._now() < trip[0]:
            await self._show_trips_from(message, place, *trip[1:])
        else:
            await self._show_nearby(message, place)

    async def _show_nearby(self, message: Message, place: Place) -> None:
        """Show the stops and buses around a place."""
        now = self._now()
        try:
            stops = self._remember(await self._client.stops_near(place))
            if not stops:
                await message.reply_text(text.NO_STOPS_NEAR)
                return
            feed = await self._client.feed_status()
            routes = await self._client.route_list()
            fleet = await self._client.fleet_positions()
        except ReclaimError as err:
            await message.reply_text(_problem(err))
            return
        self._speeds.update(fleet)
        if Board(next_buses=(), feed=feed).is_live(now):
            buses = [
                bus
                for bus in buses_near(place, NEARBY_METRES, routes, fleet)
                if now - bus.position.fixed_at <= STALE_AFTER
            ]
            reply = text.nearby_text(place, buses[:NEARBY_SHOWN], now)
        else:
            reply = text.DOWN
        choices = [
            [
                InlineKeyboardButton(
                    f"{stop.name}, {text.distance_text(place, stop)}",
                    callback_data=_data(stop),
                )
            ]
            for stop in stops[:NEARBY_SHOWN]
        ]
        await message.reply_text(
            reply,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(choices),
        )

    async def _search(self, name: str) -> list[Stop]:
        """Find stops by name."""
        return self._remember(await self._client.search_stops(name))

    def _remember(self, stops: list[Stop]) -> list[Stop]:
        """Keep stops that buttons will refer to."""
        for stop in stops:
            known = self._stops.get(stop.stop_ids[0])
            # A search by place can find fewer of a stop's IDs than one by name.
            if known is None or len(known.stop_ids) < len(stop.stop_ids):
                self._stops[stop.stop_ids[0]] = stop
        return stops

    async def press(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        """Show what a button is for, in place of the message it was under."""
        if (query := update.callback_query) is None:
            return
        await query.answer()
        data = query.data or ""
        stops = [self._stops.get(part) for part in data.split(">")]
        known = [stop for stop in stops if stop]
        if data.startswith(ROUTE_BUTTON):
            reply, buttons = await self._show_route(data.removeprefix(ROUTE_BUTTON))
        elif len(known) == len(stops):
            reply, buttons = await self._show(*known)
        else:
            await query.edit_message_text(text.EXPIRED)
            return
        try:
            await query.edit_message_text(
                reply, parse_mode=ParseMode.HTML, reply_markup=buttons
            )
        except BadRequest as err:
            # Telegram refuses an edit that changes nothing.
            if "not modified" not in err.message:
                raise

    async def _show(
        self, stop: Stop, destination: Stop | None = None
    ) -> tuple[str, InlineKeyboardMarkup]:
        """Return the message about a stop or trip, with a button to refresh it."""
        try:
            names: frozenset[str] = frozenset()
            if destination:
                trips = await self._client.direct_trips([stop], [destination])
                names = frozenset().union(*(trip.destination_names for trip in trips))
            if destination and not names:
                reply = text.NO_DIRECT_BUS
            else:
                board = await self._board(stop, names)
                reply = text.board_text(stop, board, self._now(), destination)
        except ReclaimError as err:
            reply = _problem(err)
        return reply, _refresh(_data(stop, destination))

    async def _show_route(self, number: str) -> tuple[str, InlineKeyboardMarkup | None]:
        """Return the message about a route, with a button to refresh it."""
        now = self._now()
        try:
            routes = await self._client.route_list()
            numbers = set(routes.numbers.values())
            if number not in numbers:
                similar = sorted(
                    (other for other in numbers if number in other),
                    key=lambda other: (other.find(number), len(other), other),
                )
                return text.unknown_route_text(number, similar[:CHOICES_SHOWN]), None
            feed = await self._client.feed_status()
            fleet = await self._client.fleet_positions()
        except ReclaimError as err:
            return _problem(err), _refresh(ROUTE_BUTTON + number)
        self._speeds.update(fleet)
        if Board(next_buses=(), feed=feed).is_live(now):
            buses = buses_on_route(number, routes, fleet)
            reply = text.route_text(number, buses, self._speeds, now)
        else:
            reply = text.DOWN
        return reply, _refresh(ROUTE_BUTTON + number)

    async def _board(self, stop: Stop, destinations: frozenset[str]) -> Board:
        """Return the next buses, from a recent answer if there is one."""
        now = self._now()
        self._boards = {
            saved: entry for saved, entry in self._boards.items() if now < entry[0]
        }
        key = (stop, destinations)
        if key in self._boards:
            return self._boards[key][1]
        feed = await self._client.feed_status()
        departures = await self._client.departures(stop)
        finder = BusFinder(
            self._client,
            stop,
            speeds=self._speeds,
            limit=BUSES_SHOWN,
            destinations=destinations,
        )
        board = Board(next_buses=await finder.find(departures.live), feed=feed)
        self._boards[key] = (now + BOARD_SHARED_FOR, board)
        return board


def _choices(stops: list[Stop]) -> InlineKeyboardMarkup:
    """Return a button for each stop, with stop IDs where names are the same."""
    names = Counter(stop.name for stop in stops)
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    stop.name
                    if names[stop.name] == 1
                    else f"{stop.name} ({', '.join(stop.stop_ids)})",
                    callback_data=stop.stop_ids[0],
                )
            ]
            for stop in stops
        ]
    )


async def _ask_location(message: Message) -> None:
    """Show a button that shares the user's location."""
    button = KeyboardButton("Share my location", request_location=True)
    await message.reply_text(
        text.SHARE,
        reply_markup=ReplyKeyboardMarkup(
            [[button]], resize_keyboard=True, one_time_keyboard=True
        ),
    )


def _trip_choices(trips: list[Trip], place: Place | None) -> InlineKeyboardMarkup:
    """Return a button for each trip, with how far away it starts if known."""

    def origin(stop: Stop) -> str:
        away = f" ({text.distance_text(place, stop)})" if place else ""
        return stop.name + away

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"{origin(trip.origin)} to {trip.destination.name}",
                    callback_data=_data(trip.origin, trip.destination),
                )
            ]
            for trip in trips
        ]
    )


def _refresh(data: str) -> InlineKeyboardMarkup:
    """Return a button that shows the same thing again."""
    return InlineKeyboardMarkup([[InlineKeyboardButton("Refresh", callback_data=data)]])


def _data(stop: Stop, destination: Stop | None = None) -> str:
    """Return what a button carries, to find its stops again."""
    return ">".join(place.stop_ids[0] for place in (stop, destination) if place)


def _exact(stops: list[Stop], name: str) -> list[Stop]:
    """Return the stops with exactly this name, or all of them if there are none."""
    return [stop for stop in stops if stop.name.casefold() == name.casefold()] or stops


def _problem(err: ReclaimError) -> str:
    """Explain why there is no answer, with the details in the log."""
    _LOGGER.warning("%s: %r", err, err.__cause__)
    return text.BUSY if isinstance(err, RequestDeferredError) else text.FAILED
