"""Shared parts of all entities."""

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .board import NextBus
from .const import ATTRIBUTION, DOMAIN
from .coordinator import MtcCoordinator


class MtcEntity(CoordinatorEntity[MtcCoordinator]):
    """An entity that belongs to one stop."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: MtcCoordinator, key: str) -> None:
        """Attach the entity to its stop."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        """Group the entities of one stop."""
        entry = self.coordinator.config_entry
        return DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )


class NextBusEntity(MtcEntity):
    """An entity about the first, second or third live bus."""

    def __init__(self, coordinator: MtcCoordinator, slot: int, kind: str) -> None:
        """Attach the entity to one slot."""
        super().__init__(coordinator, f"next_bus_{slot}_{kind}")
        self._attr_translation_key = f"next_bus_{kind}"
        self._attr_translation_placeholders = {"slot": str(slot)}
        self._slot = slot

    @property
    def available(self) -> bool:
        """Return whether live data can be trusted now."""
        return self.coordinator.live_board is not None

    @property
    def next_bus(self) -> NextBus | None:
        """Return the bus in this slot, if there is one."""
        board = self.coordinator.live_board
        if board is None or len(board.next_buses) < self._slot:
            return None
        return board.next_buses[self._slot - 1]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return which bus this is and how old its position is."""
        if (item := self.next_bus) is None:
            return None
        now = dt_util.utcnow()
        age = item.gps_age(now)
        stale = item.is_stale(now)
        return {
            "route": item.bus.route,
            "bus_type": item.bus_type.label if item.bus_type else None,
            "fleet_number": item.bus.fleet_number,
            "estimated_speed_kmh": None if stale else item.speed_kmh,
            "gps_age_minutes": None if age is None else round(age.total_seconds() / 60),
            "stale": stale,
        }
