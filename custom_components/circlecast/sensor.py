"""Sensors: newest message of the circle and how many messages were sent today."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CircleCastConfigEntry
from .entity import CircleCastEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: CircleCastConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([LastMessageSensor(coordinator, "last_message"), SentTodaySensor(coordinator, "sent_today")])


class LastMessageSensor(CircleCastEntity, SensorEntity):
    """State = text of the newest message (what the pagers show). The dashboard card reads it."""

    _unrecorded_attributes = frozenset({
        "announcement", "announcement_until", "quiet_from", "quiet_until", "channels_subscribed", "live", "joined_at", "listening", "countdown_label", "countdown_date",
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
        device = (data.status or {}).get("device") or {}
        return {
            "message_id": message.get("id"),
            "own": bool(message.get("own")),       # sent by this Home Assistant
            "sent_at": message.get("at"),
            # Message of a circle this device reads along in (empty for the own circle)
            "circle_name": (message.get("circle") or {}).get("name"),
            "circle_tag": (message.get("circle") or {}).get("tag"),
            "circle_color": (message.get("circle") or {}).get("color"),
            # Where it comes from: "member", "guest" or "channel" (server from Patch 76)
            "source": message.get("source"),
            "channel_name": (message.get("channel") or {}).get("name"),
            "channel_tag": (message.get("channel") or {}).get("tag"),
            "channel_color": (message.get("channel") or {}).get("color"),
            # Names of the channels this device subscribed to (server from Patch 78, "Configure")
            "channels_subscribed": [c.get("name") for c in (data.status or {}).get("channels") or [] if isinstance(c, dict) and c.get("subscribed")],
            "announcement": announce.get("text"),  # running announcement (shown for 3 minutes)
            "announcement_until": announce.get("until"),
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


class SentTodaySensor(CircleCastEntity, SensorEntity):
    """Messages this Home Assistant sent today (same daily limit as a pager)."""

    @property
    def native_value(self) -> int | None:
        return (self.coordinator.data.status or {}).get("sentToday")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        status = self.coordinator.data.status or {}
        waiting = status.get("waiting") or {}
        return {
            "max_per_day": (status.get("rules") or {}).get("maxPerDay"),
            "remaining_today": status.get("remainingToday"),
            "waiting": bool(waiting),
            "waiting_position": waiting.get("position"),
            "queue_length": status.get("queueLength"),
        }
