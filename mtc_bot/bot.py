"""Answers the bot's commands and buttons."""

import logging
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from custom_components.mtc_live_tracker.board import Board
from custom_components.mtc_live_tracker.finder import BusFinder
from custom_components.mtc_live_tracker.reclaim import (
    ReclaimClient,
    ReclaimError,
    RequestDeferredError,
    Stop,
)
from custom_components.mtc_live_tracker.speed import SpeedEstimator

from . import text

_LOGGER = logging.getLogger(__name__)

type App = Application[Any, Any, Any, Any, Any, Any]

BUSES_SHOWN = 5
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
        self._boards: dict[Stop, tuple[datetime, Board]] = {}
        # Buttons carry only a stop ID, because Telegram limits their size.
        self._stops: dict[str, Stop] = {}

    def add_to(self, app: App) -> None:
        """Connect the commands and buttons."""
        app.add_handler(CommandHandler(["start", "help"], self.help))
        app.add_handler(CommandHandler("stop", self.stop))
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
            stops = await self._client.search_stops(name)
        except ReclaimError as err:
            await message.reply_text(_problem(err))
            return
        self._stops |= {stop.stop_ids[0]: stop for stop in stops}
        if not stops:
            await message.reply_text(text.NO_MATCH)
        elif len(stops) == 1:
            reply, buttons = await self._show(stops[0])
            await message.reply_text(
                reply, parse_mode=ParseMode.HTML, reply_markup=buttons
            )
        else:
            await message.reply_text(text.CHOOSE, reply_markup=_choices(stops))

    async def press(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        """Show the stop on a button, in place of the message it was under."""
        if (query := update.callback_query) is None:
            return
        await query.answer()
        if (stop := self._stops.get(query.data or "")) is None:
            await query.edit_message_text(text.EXPIRED)
            return
        reply, buttons = await self._show(stop)
        try:
            await query.edit_message_text(
                reply, parse_mode=ParseMode.HTML, reply_markup=buttons
            )
        except BadRequest as err:
            # Telegram refuses an edit that changes nothing.
            if "not modified" not in err.message:
                raise

    async def _show(self, stop: Stop) -> tuple[str, InlineKeyboardMarkup]:
        """Return the message about a stop, with a button to refresh it."""
        try:
            reply = text.board_text(stop, await self._board(stop), self._now())
        except ReclaimError as err:
            reply = _problem(err)
        refresh = InlineKeyboardButton("Refresh", callback_data=stop.stop_ids[0])
        return reply, InlineKeyboardMarkup([[refresh]])

    async def _board(self, stop: Stop) -> Board:
        """Return the next buses, from a recent answer if there is one."""
        now = self._now()
        self._boards = {
            saved: entry for saved, entry in self._boards.items() if now < entry[0]
        }
        if stop in self._boards:
            return self._boards[stop][1]
        feed = await self._client.feed_status()
        departures = await self._client.departures(stop)
        finder = BusFinder(self._client, stop, speeds=self._speeds, limit=BUSES_SHOWN)
        board = Board(next_buses=await finder.find(departures.live), feed=feed)
        self._boards[stop] = (now + BOARD_SHARED_FOR, board)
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


def _problem(err: ReclaimError) -> str:
    """Explain why there is no answer, with the details in the log."""
    _LOGGER.warning("%s: %r", err, err.__cause__)
    return text.BUSY if isinstance(err, RequestDeferredError) else text.FAILED
