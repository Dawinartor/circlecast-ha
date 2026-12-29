"""Image entity "Picture": the picture while the newest message is one (server from Patch 93).

The dashboard card draws it on the round display, automations can use it (image.snapshot,
entity_picture). Fetched when somebody looks at it and only kept in memory, until another
message is the newest: like on the pagers, nothing of it is stored."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import CircleCastError
from .coordinator import CircleCastConfigEntry, CircleCastCoordinator
from .entity import CircleCastEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: CircleCastConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([PictureImage(hass, entry.runtime_data, "picture")])


class PictureImage(CircleCastEntity, ImageEntity):
    """State = when the picture was sent; unknown while the newest message is no picture."""

    _attr_content_type = "image/jpeg"   # always 240 x 240, checked by the server

    def __init__(self, hass: HomeAssistant, coordinator: CircleCastCoordinator, key: str) -> None:
        CircleCastEntity.__init__(self, coordinator, key)
        ImageEntity.__init__(self, hass)
        self._ref: str | None = None
        self._bytes: bytes | None = None
        self._lock = asyncio.Lock()   # several dashboards at once: one download
        self._take()

    def _take(self) -> None:
        message = self.coordinator.data.message or {}
        ref = message.get("image")
        if ref == self._ref:
            return
        self._ref = ref
        self._bytes = None
        self._attr_image_last_updated = (dt_util.parse_datetime(message.get("at") or "") or dt_util.utcnow()) if ref else None

    @callback
    def _handle_coordinator_update(self) -> None:
        self._take()
        super()._handle_coordinator_update()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        # The card compares it with the sensor's, so it never draws the picture of another message
        return {"message_id": (self.coordinator.data.message or {}).get("id") if self._ref else None}

    async def async_image(self) -> bytes | None:
        async with self._lock:
            ref = self._ref
            if ref is None or self._bytes is not None:
                return self._bytes
            try:
                data = await self.coordinator.api.image(ref)
            except CircleCastError as err:
                _LOGGER.debug("Picture %s not loaded: %s", ref, err)
                return None
            if ref == self._ref:   # else another message came meanwhile
                self._bytes = data
            return data
