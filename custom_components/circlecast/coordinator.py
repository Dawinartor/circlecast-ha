"""Polls the CircleCast server: newest message every minute, status every 10 minutes."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CircleCastApi, CircleCastAuthError, CircleCastError
from .const import DOMAIN, STATUS_INTERVAL, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type CircleCastConfigEntry = ConfigEntry[CircleCastCoordinator]


@dataclass
class CircleCastData:
    """What the server said last."""

    message: dict[str, Any] | None = None    # {id, text, own, at, circle?}
    announce: dict[str, Any] | None = None   # {id, text, until, circle?} while it runs
    status: dict[str, Any] = field(default_factory=dict)
    # Messages sent since the previous poll, oldest first (one event each); None: old server
    items: list[dict[str, Any]] | None = field(default_factory=list)


class CircleCastCoordinator(DataUpdateCoordinator[CircleCastData]):
    """One coordinator per config entry (= one Home Assistant device in one circle)."""

    config_entry: CircleCastConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CircleCastConfigEntry, api: CircleCastApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.api = api
        self._status_at = None
        self._last_at: str | None = None   # "at" of the newest message seen (kept in memory only)

    async def _async_update_data(self) -> CircleCastData:
        first = self.data is None
        data = self.data or CircleCastData()
        try:
            # The first call only notes where we are: no events for what was there before
            latest = await self.api.latest(after=None if first else self._last_at)
            if latest is None:
                data = CircleCastData(message=data.message, announce=data.announce, status=data.status, items=[])
            else:
                data = CircleCastData(
                    message=latest.message, announce=latest.announce, status=data.status,
                    items=[] if first else latest.items,
                )
                seen = [m.get("at") for m in [latest.message, *(latest.items or [])] if m and m.get("at")]
                if seen:
                    self._last_at = max(seen)
            now = dt_util.utcnow()
            if latest is not None or self._status_at is None or now - self._status_at >= STATUS_INTERVAL:
                data.status = await self.api.status()
                self._status_at = now
        except CircleCastAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CircleCastError as err:
            raise UpdateFailed(str(err)) from err
        return data

    async def async_send(self, text: str) -> None:
        """Sends a message and updates "sent today" right away."""
        try:
            status = await self.api.send(text)
        except CircleCastAuthError:
            self.config_entry.async_start_reauth(self.hass)
            raise
        if status:
            data = self.data or CircleCastData()
            self.async_set_updated_data(CircleCastData(message=data.message, announce=data.announce, items=[], status=status | {
                # the answer of /api/send has no quiet hours, keep them
                "settings": (data.status or {}).get("settings"),
            }))
