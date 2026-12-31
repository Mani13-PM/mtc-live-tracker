"""Whether live MTC data is available."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MtcConfigEntry, MtcCoordinator
from .entity import MtcEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MtcConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the live data sensor."""
    async_add_entities([LiveDataSensor(entry.runtime_data)])


class LiveDataSensor(MtcEntity, BinarySensorEntity):
    """On when the MTC feed is healthy and current.

    It stays available during an outage, so that automations can react to "off".
    """

    _attr_translation_key = "live_data"

    def __init__(self, coordinator: MtcCoordinator) -> None:
        """Create the sensor."""
        super().__init__(coordinator, "live_data")

    @property
    def available(self) -> bool:
        """Return True, because "off" already says that data is missing."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether live data can be trusted now."""
        return self.coordinator.live_board is not None
