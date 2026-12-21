"""Text entity "Send message": a text field on the device page and in any dashboard.
Typing a message and pressing Enter puts it into the circle's queue, like notify.send_message.
The field is empty again afterwards: it is an input, not the last sent message."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import CircleCastError
from .coordinator import CircleCastConfigEntry
from .entity import CircleCastEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: CircleCastConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SendText(entry.runtime_data, "send_text")])


class SendText(CircleCastEntity, TextEntity):
    """Same rules as a pager: daily limit, one waiting message, must fit on the display.
    The length is checked by the server (it counts emojis like the display does), so the
    field only stops at Home Assistant's own limit."""

    _attr_icon = "mdi:message-text-outline"
    _attr_mode = TextMode.TEXT
    _attr_native_min = 0
    _attr_native_max = 255
    _attr_native_value = ""

    async def async_set_value(self, value: str) -> None:
        text = value.strip()
        if not text:
            return
        try:
            await self.coordinator.async_send(text)
        except CircleCastError as err:
            # The server's text, e.g. "Du hast heute schon 3 Nachrichten gesendet."
            raise HomeAssistantError(str(err)) from err
        finally:
            # Empty again, whether it was sent or refused
            self._attr_native_value = ""
            self.async_write_ha_state()
