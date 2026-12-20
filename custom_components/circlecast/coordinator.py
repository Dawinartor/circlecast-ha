"""Talks to the CircleCast server.

From integration 0.5.0 (server from Patch 80) Home Assistant has its own IoT Hub identity and
listens for a nudge in its device twin (iothub.py): each new message or announcement is fetched
right when it comes, and otherwise it only asks every 30 minutes. Without that connection (older
server, or while it is down) it asks every minute as before. Status every 10 minutes either way
at most, and after sending.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CircleCastApi, CircleCastAuthError, CircleCastConnectionError, CircleCastError
from .const import (
    CONF_DEVICE_ID, CONF_IOT_DEVICE, CONF_IOT_HOST, CONF_IOT_KEY, DOMAIN, LINKED_INTERVAL, STATUS_INTERVAL, UPDATE_INTERVAL,
)
from .iothub import IoTHubLink

# After the server refused or failed to give the IoT Hub identity: try again this much later
LINK_RETRY = timedelta(minutes=10)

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
        self.link: IoTHubLink | None = None
        self._link_tried_at = None   # last failed attempt to link up (None: none yet)
        self._link_unsupported = False   # the server has no IoT Hub identity for Home Assistant (before Patch 80)

    @property
    def live(self) -> bool:
        """Connected to IoT Hub: new messages come at once."""
        return bool(self.link and self.link.connected)

    # ---------- IoT Hub ----------

    async def async_start_link(self) -> None:
        """Connects to IoT Hub with the stored identity, or asks the server for one first.
        Never raises: without it Home Assistant keeps asking every minute."""
        if self.link is not None or self._link_unsupported:
            return
        entry = self.config_entry
        data = entry.data
        if data.get(CONF_IOT_DEVICE) != data[CONF_DEVICE_ID] or not data.get(CONF_IOT_KEY):
            try:
                iot = await self.api.iot()
            except CircleCastAuthError:
                return   # the next update starts the sign-in again
            except CircleCastConnectionError as err:
                _LOGGER.debug("No IoT Hub identity yet: %s", err)
                self._link_tried_at = dt_util.utcnow()
                return
            except CircleCastError as err:
                if err.status in (400, 404):
                    _LOGGER.info("CircleCast server without push for Home Assistant, asking every minute")
                    self._link_unsupported = True
                else:
                    self._link_tried_at = dt_util.utcnow()
                    _LOGGER.warning("No IoT Hub identity: %s", err)
                return
            self.hass.config_entries.async_update_entry(entry, data={
                **data, CONF_IOT_HOST: iot["host"], CONF_IOT_DEVICE: iot["deviceId"], CONF_IOT_KEY: iot["key"],
            })
            data = entry.data
        self._link_tried_at = None
        self.link = IoTHubLink(
            self.hass, data[CONF_IOT_HOST], data[CONF_IOT_DEVICE], data[CONF_IOT_KEY],
            on_nudge=self._handle_nudge, on_connected=self._handle_connected, on_refused=self._handle_refused,
        )
        await self.link.async_start()

    async def async_stop_link(self) -> None:
        link, self.link = self.link, None
        if link is not None:
            await link.async_stop()

    @callback
    def _handle_nudge(self) -> None:
        self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _handle_connected(self, connected: bool) -> None:
        # Connected: catch up once and then only every 30 minutes; lost: every minute again
        self.update_interval = LINKED_INTERVAL if connected else UPDATE_INTERVAL
        self.hass.async_create_task(self.async_request_refresh())
        self.async_update_listeners()   # the sensor shows "live"

    @callback
    def _handle_refused(self) -> None:
        """IoT Hub refused the identity: get it again from the server (it creates a lost one
        again); if the device was removed, that answers 401 and the sign-in starts."""
        self.hass.async_create_task(self._relink())

    async def _relink(self) -> None:
        await self.async_stop_link()
        entry = self.config_entry
        self.hass.config_entries.async_update_entry(entry, data={k: v for k, v in entry.data.items() if k != CONF_IOT_KEY})
        self.update_interval = UPDATE_INTERVAL
        self._link_tried_at = dt_util.utcnow()   # linking again in 10 minutes at the earliest
        await self.async_request_refresh()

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
        # Not linked yet (server was down, or the identity was refused): try again now and then
        if self.link is None and not first and not self._link_unsupported and (
            self._link_tried_at is not None and now - self._link_tried_at >= LINK_RETRY
        ):
            self.hass.async_create_task(self.async_start_link())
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
            before = data.status or {}
            # The answer of /api/send has no details (quiet hours, channels, "Im Circle seit"):
            # keep them from the last status, else the attributes are empty until the next one
            self.async_set_updated_data(CircleCastData(message=data.message, announce=data.announce, items=[], status=before | status | {
                "settings": before.get("settings"),
                "device": (before.get("device") or {}) | (status.get("device") or {}),
            }))
