"""Runs the bot until it is stopped."""

import logging
import os
import sys

from aiohttp import ClientSession
from telegram import BotCommand, Update
from telegram.error import InvalidToken
from telegram.ext import Application

from custom_components.mtc_live_tracker.reclaim import ReclaimClient

from .bot import App, BusBot

TOKEN = "TELEGRAM_BOT_TOKEN"
SESSION = "session"


class HideToken(logging.Formatter):
    """Keeps the token out of the log, so that people can share it."""

    def __init__(self, token: str) -> None:
        """Remember what to hide."""
        super().__init__(logging.BASIC_FORMAT)
        self._token = token

    def format(self, record: logging.LogRecord) -> str:
        """Return the line, with any traceback, without the token."""
        return super().format(record).replace(self._token, "[token]")


async def start_up(app: App) -> None:
    """Connect to Reclaim, and tell Telegram which commands to suggest."""
    app.bot_data[SESSION] = ClientSession()
    BusBot(ReclaimClient(app.bot_data[SESSION])).add_to(app)
    await app.bot.set_my_commands(
        [
            BotCommand("stop", "Next buses at a stop"),
            BotCommand("go", "Next buses from one stop to another"),
            BotCommand("bus", "Where the buses on a route are"),
            BotCommand("nearby", "Stops and buses around you"),
            BotCommand("help", "How to use this bot"),
        ]
    )


async def shut_down(app: App) -> None:
    """Close the connection to Reclaim."""
    if session := app.bot_data.get(SESSION):
        await session.close()


def main() -> None:
    """Read the token and answer messages."""
    if not (token := os.environ.get(TOKEN)):
        sys.exit(f"Set {TOKEN} to the token that @BotFather gave you.")
    log = logging.StreamHandler()
    log.setFormatter(HideToken(token))
    logging.basicConfig(level=logging.INFO, handlers=[log])
    # It would add a line every few seconds.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = (
        Application.builder()
        .token(token)
        .concurrent_updates(True)
        .post_init(start_up)
        .post_shutdown(shut_down)
        .build()
    )
    try:
        app.run_polling(
            allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY],
            drop_pending_updates=True,
        )
    except InvalidToken:
        sys.exit(f"Telegram does not accept this {TOKEN}.")


if __name__ == "__main__":
    main()
