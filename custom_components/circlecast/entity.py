"""Base of all CircleCast entities: one Home Assistant device per circle."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DEVICE_ID, DOMAIN
from .coordinator import CircleCastCoordinator


class CircleCastEntity(CoordinatorEntity[CircleCastCoordinator]):
    """Entity of the device "CircleCast <circle>"."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CircleCastCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        # entry_id, not the device ID: after joining again (new device ID) the entities stay the same
        self._attr_unique_id = f"{entry.entry_id}-{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"CircleCast {entry.title}",
            manufacturer="CircleCast",
            model="Home Assistant im Circle",
            serial_number=entry.data[CONF_DEVICE_ID],
        )
