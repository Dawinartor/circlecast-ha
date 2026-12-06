"""Event "Message" for automations: fires on a new message or announcement of the circle
(and of the circles this device reads along in, with circle_name / circle_tag / circle_color)."""

from __future__ import annotations

from collections import deque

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


def circle_fields(item: dict) -> dict:
    """circle_name/_tag/_color of a message from another circle (or of its channel), None for the
    own circle; source ("member", "guest", "channel"; None from servers before Patch 76) and
    channel_name/_tag for channel messages."""
    circle = item.get("circle") or {}
    channel = item.get("channel") or {}
    return {
        "circle_name": circle.get("name"), "circle_tag": circle.get("tag"), "circle_color": circle.get("color"),
        "source": item.get("source"), "channel_name": channel.get("name"), "channel_tag": channel.get("tag"),
    }


class MessageEvent(CircleCastEntity, EventEntity):
    """event_type "message" ({text, own, message_id, circle_*, source, channel_*}) or "announcement" ({text, until, circle_*})."""

    _attr_event_types = [EVENT_MESSAGE, EVENT_ANNOUNCEMENT]

    def __init__(self, coordinator: CircleCastCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        # What was there at start-up is not new: no event for it (also not after a restart)
        data = coordinator.data
        self._seen: deque[str] = deque(maxlen=50)   # message IDs already fired (or there at start-up)
        if (data.message or {}).get("id"):
            self._seen.append(data.message["id"])
        self._announce_id = (data.announce or {}).get("id")

    @callback
    def _handle_coordinator_update(self) -> None:
        data = self.coordinator.data
        announce = data.announce or {}
        # One event per message sent since the last poll (items), oldest first; the newest message
        # covers servers without items and anything items missed
        for item in [*(data.items or []), data.message or {}]:
            if not item.get("id") or item["id"] in self._seen:
                continue
            self._seen.append(item["id"])
            self._trigger_event(EVENT_MESSAGE, {
                "text": item.get("text"), "own": bool(item.get("own")), "message_id": item["id"], **circle_fields(item),
            })
            self.async_write_ha_state()   # one state per event, so automations see each
        if announce.get("id") and announce["id"] != self._announce_id:
            self._announce_id = announce["id"]
            self._trigger_event(EVENT_ANNOUNCEMENT, {"text": announce.get("text"), "until": announce.get("until"), **circle_fields(announce)})
            self.async_write_ha_state()
