"""Locations of the next buses at a stop."""

from html import escape
from urllib.parse import quote

from homeassistant.components.device_tracker import TrackerEntity  # type: ignore[attr-defined]
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SLOTS
from .coordinator import MtcConfigEntry, MtcCoordinator
from .entity import NextBusEntity
from .reclaim import BusPosition


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MtcConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a fixed number of trackers, however many buses there are."""
    async_add_entities(
        NextBusTracker(entry.runtime_data, slot) for slot in range(1, SLOTS + 1)
    )


class NextBusTracker(NextBusEntity, TrackerEntity):
    """The last GPS position of a bus."""

    def __init__(self, coordinator: MtcCoordinator, slot: int) -> None:
        """Create the tracker for one slot."""
        super().__init__(coordinator, slot, "location")

    @property
    def _position(self) -> BusPosition | None:
        """Return the position of the bus in this slot."""
        return self.next_bus.position if self.next_bus else None

    @property
    def entity_picture(self) -> str | None:
        """Return the route, because maps otherwise show the stop's initials."""
        return _route_badge(self.next_bus.bus.route) if self.next_bus else None

    @property
    def latitude(self) -> float | None:
        """Return the latitude of the bus."""
        return self._position.latitude if self._position else None

    @property
    def longitude(self) -> float | None:
        """Return the longitude of the bus."""
        return self._position.longitude if self._position else None


def _route_badge(route: str) -> str:
    """Return a picture of a route number that fits a round map marker."""
    size = min(44, 140 // max(len(route), 1))
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<rect width="100" height="100" fill="#0b57a4"/>'
        '<text x="50" y="50" dy=".35em" text-anchor="middle" fill="#fff" '
        f'font-family="sans-serif" font-weight="bold" font-size="{size}">'
        f"{escape(route)}</text></svg>"
    )
    # Maps put this in CSS without quotes, so nothing may be left unescaped.
    return f"data:image/svg+xml,{quote(svg, safe='')}"
