"""Arrival time sensors for the next buses at a stop."""

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SLOTS
from .coordinator import MtcConfigEntry, MtcCoordinator
from .entity import NextBusEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MtcConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a fixed number of sensors, however many buses there are."""
    async_add_entities(
        NextBusSensor(entry.runtime_data, slot) for slot in range(1, SLOTS + 1)
    )


class NextBusSensor(NextBusEntity, SensorEntity):
    """Minutes until a bus arrives."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator: MtcCoordinator, slot: int) -> None:
        """Create the sensor for one slot."""
        super().__init__(coordinator, slot, "eta")

    @property
    def native_value(self) -> int | None:
        """Return the minutes until the bus arrives."""
        return self.next_bus.bus.minutes if self.next_bus else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Add the details of the prediction."""
        attributes = super().extra_state_attributes
        if attributes is None or (item := self.next_bus) is None:
            return None
        return attributes | {
            "destination": item.end.name if item.end else None,
            "plate": item.bus.plate,
            "trip_id": item.position.trip_id if item.position else None,
            "stop_id": item.bus.stop_id,
            "predicted_time": item.bus.arrives_at,
            "delay_minutes": item.bus.delay_minutes,
        }
