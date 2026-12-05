"""Notify entity "Send": notify.send_message puts the text into the circle's queue."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity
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
    async_add_entities([SendNotify(entry.runtime_data, "send")])


class SendNotify(CircleCastEntity, NotifyEntity):
    """Same rules as a pager: daily limit, one waiting message, must fit on the display."""

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        try:
            await self.coordinator.async_send(message)
        except CircleCastError as err:
            # The server's text, e.g. "Du hast heute schon 3 Nachrichten gesendet."
            raise HomeAssistantError(str(err)) from err
