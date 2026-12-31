"""Locations of the next buses at a stop."""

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
    def latitude(self) -> float | None:
        """Return the latitude of the bus."""
        return self._position.latitude if self._position else None

    @property
    def longitude(self) -> float | None:
        """Return the longitude of the bus."""
        return self._position.longitude if self._position else None
