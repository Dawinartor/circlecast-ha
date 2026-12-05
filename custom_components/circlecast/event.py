"""Event "Message" for automations: fires on a new message or announcement of the circle."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import EVENT_ANNOUNCEMENT, EVENT_MESSAGE
from .coordinator import CircleCastConfigEntry, CircleCastCoordinator
from .entity import CircleCastEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: CircleCastConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([MessageEvent(entry.runtime_data, "message")])


class MessageEvent(CircleCastEntity, EventEntity):
    """event_type "message" ({text, own, message_id}) or "announcement" ({text, until})."""

    _attr_event_types = [EVENT_MESSAGE, EVENT_ANNOUNCEMENT]

    def __init__(self, coordinator: CircleCastCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        # What was there at start-up is not new: no event for it (also not after a restart)
        data = coordinator.data
        self._message_id = (data.message or {}).get("id")
        self._announce_id = (data.announce or {}).get("id")

    @callback
    def _handle_coordinator_update(self) -> None:
        data = self.coordinator.data
        message, announce = data.message or {}, data.announce or {}
        if message.get("id") and message["id"] != self._message_id:
            self._message_id = message["id"]
            self._trigger_event(
                EVENT_MESSAGE, {"text": message.get("text"), "own": bool(message.get("own")), "message_id": message["id"]}
            )
            self.async_write_ha_state()   # one state per event, so automations see both
        if announce.get("id") and announce["id"] != self._announce_id:
            self._announce_id = announce["id"]
            self._trigger_event(EVENT_ANNOUNCEMENT, {"text": announce.get("text"), "until": announce.get("until")})
            self.async_write_ha_state()
