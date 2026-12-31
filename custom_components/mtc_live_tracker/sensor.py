"""Arrival time sensors for the next buses at a stop."""

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN, SLOTS
from .coordinator import MtcConfigEntry, MtcCoordinator
from .reclaim import LiveBus


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MtcConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a fixed number of sensors, however many buses there are."""
    async_add_entities(
        NextBusSensor(entry.runtime_data, slot) for slot in range(1, SLOTS + 1)
    )


class NextBusSensor(CoordinatorEntity[MtcCoordinator], SensorEntity):
    """Minutes until the first, second or third live bus arrives."""

    _attr_attribution = ATTRIBUTION
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_translation_key = "next_bus_eta"

    def __init__(self, coordinator: MtcCoordinator, slot: int) -> None:
        """Create the sensor for one slot."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._slot = slot
        self._attr_translation_placeholders = {"slot": str(slot)}
        self._attr_unique_id = f"{entry.entry_id}_next_bus_{slot}_eta"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _bus(self) -> LiveBus | None:
        """Return the bus in this slot, if there is one."""
        live = self.coordinator.data.live
        return live[self._slot - 1] if len(live) >= self._slot else None

    @property
    def native_value(self) -> int | None:
        """Return the minutes until the bus arrives."""
        return self._bus.minutes if self._bus else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the details of the bus."""
        if (bus := self._bus) is None:
            return None
        return {
            "route": bus.route,
            "destination": bus.destination,
            "fleet_number": bus.fleet_number,
            "plate": bus.plate,
            "stop_id": bus.stop_id,
            "predicted_time": bus.arrives_at,
            "delay_minutes": bus.delay_minutes,
        }
