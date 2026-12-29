"""Sensor: newest message of the circle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import kind_of
from .coordinator import CircleCastConfigEntry
from .entity import CircleCastEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: CircleCastConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([LastMessageSensor(entry.runtime_data, "last_message")])


class LastMessageSensor(CircleCastEntity, SensorEntity):
    """State = text of the newest message as the pagers show it: "Bild" for a picture (image.py has it),
    and of a secret message only what may be read right now, the rest is noise. The card reads it."""

    _unrecorded_attributes = frozenset({
        "announcement", "announcement_until", "announcement_circle_tag", "announcement_circle_color", "secret_cables", "quiet_from", "quiet_until", "channels_subscribed", "live", "joined_at", "listening", "countdown_label", "countdown_date",
    })

    @property
    def native_value(self) -> str | None:
        message = self.coordinator.data.message
        return message["text"][:255] if message else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        message = data.message or {}
        announce = data.announce or {}
        settings = (data.status or {}).get("settings") or {}
        vault = message.get("vault") or {}
        # "<place>:<colour>:<0 open, 1 right, 2 burnt>" per cable
        cables = [c.split(":")[-1] for c in str(vault.get("seats") or "").split(",") if c]
        device = (data.status or {}).get("device") or {}
        return {
            "message_id": message.get("id"),
            "kind": kind_of(message) if message else None,   # "text", "image" or "secret"
            "sent_at": message.get("at"),
            # Message of a circle this device reads along in (empty for the own circle)
            "circle_name": (message.get("circle") or {}).get("name"),
            "circle_tag": (message.get("circle") or {}).get("tag"),
            "circle_color": (message.get("circle") or {}).get("color"),
            # Secret message (server from Patch 133): "open", "cracked" or "lost", how many cables are
            # in the right socket, and all of them for the card
            "secret_state": vault.get("state"),
            "secret_right": cables.count("1") if vault else None,
            "secret_total": len(cables) if vault else None,
            "secret_cables": vault.get("seats"),
            # Where it comes from: "member", "guest" or "channel" (server from Patch 76)
            "source": message.get("source"),
            "channel_name": (message.get("channel") or {}).get("name"),
            "channel_tag": (message.get("channel") or {}).get("tag"),
            "channel_color": (message.get("channel") or {}).get("color"),
            # Names of the channels this device subscribed to (server from Patch 78, "Configure")
            "channels_subscribed": [c.get("name") for c in (data.status or {}).get("channels") or [] if isinstance(c, dict) and c.get("subscribed")],
            "announcement": announce.get("text"),  # running announcement (shown for 3 minutes)
            "announcement_until": announce.get("until"),
            # The announcement of another circle this device reads along in
            "announcement_circle_tag": (announce.get("circle") or {}).get("tag"),
            "announcement_circle_color": (announce.get("circle") or {}).get("color"),
            "quiet_from": settings.get("quietFrom"),
            "quiet_until": settings.get("quietUntil"),
            # Connected to CircleCast's IoT Hub: new messages come at once (else asked every minute)
            "live": self.coordinator.live,
            # "Im Circle seit" (server from Patch 80; older servers: empty): since when this device is
            # in its circle, and the circles it reads along in, each with its date
            "joined_at": device.get("joinedAt"),
            # The circle's countdown while it runs (set by the moderator), for the card's standby
            "countdown_label": ((data.status or {}).get("countdown") or {}).get("label"),
            "countdown_date": ((data.status or {}).get("countdown") or {}).get("date"),
            "listening": [
                {"name": c.get("name"), "since": c.get("since")}
                for c in device.get("listens") or [] if isinstance(c, dict)
            ],
        }
