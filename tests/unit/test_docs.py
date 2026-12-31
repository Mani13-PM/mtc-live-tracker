"""Checks that the guides match each other and the bot."""

import re
from pathlib import Path

import pytest

from mtc_bot import text

GUIDES = [
    Path("README.md"),
    Path("CONTRIBUTING.md"),
    Path("mtc_bot/README.md"),
    *Path("docs").glob("*.md"),
]
OUR_IMAGES = "https://raw.githubusercontent.com/Mani13-PM/mtc-live-tracker/main/"


def anchors(guide: Path) -> set[str]:
    """Return the links GitHub makes for the headings of a guide."""
    content = re.sub(r"```.*?```", "", guide.read_text(encoding="utf-8"), flags=re.S)
    headings = re.findall(r"^#+ (.+)$", content, re.M)
    return {re.sub(r"[^\w -]", "", h).lower().replace(" ", "-") for h in headings}


@pytest.mark.parametrize("guide", GUIDES, ids=str)
def test_links_lead_somewhere(guide: Path) -> None:
    """Every link and picture from this project exists, and so does its heading."""
    content = guide.read_text(encoding="utf-8")
    links = re.findall(r'\]\(([^)\s]+)\)|src="([^"]+)"', content)
    for link in (markdown or html for markdown, html in links):
        if link.startswith(OUR_IMAGES):
            assert Path(link.removeprefix(OUR_IMAGES)).is_file(), link
        elif "://" not in link:
            path, _, heading = link.partition("#")
            target = guide.parent / path if path else guide
            assert target.exists(), link
            assert not heading or heading in anchors(target), link


def test_bot_guide_shows_every_example_in_help() -> None:
    """The examples that /help gives are the ones the guide explains."""
    guide = Path("docs/telegram-bot.md").read_text(encoding="utf-8")
    examples = re.findall(r"^/.+$", text.HELP, re.M)
    assert len(examples) == 5
    for example in examples:
        assert f"## `{example}`\n" in guide
