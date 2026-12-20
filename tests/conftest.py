"""Fixtures: custom integrations on, a fake CircleCast server (aioclient_mock)."""

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.circlecast.const import CONF_CIRCLE_NAME, CONF_DEVICE_ID, CONF_SERVER, CONF_TOKEN, DOMAIN
from pytest_homeassistant_custom_component.common import MockConfigEntry

SERVER = "https://cc.example"
MESSAGE = {"id": "1764900000000-abc", "text": "Hallo Circle", "own": False, "at": "2026-12-05T13:00:00Z"}
STATUS = {
    "rules": {"maxLength": 50, "maxPerDay": 3, "maxWaiting": 1},
    "sentToday": 1,
    "remainingToday": 2,
    "waiting": None,
    "waitingCount": 0,
    "queueLength": 0,
    "device": {"deviceId": "ha-abc123"},
    "settings": {"quietFrom": 22, "quietUntil": 7},
    # Patch 78: the channels the moderator turned on, with this device's choice
    "channels": [
        {"id": "ch-aaaaaa", "name": "Hinweise", "tag": "INFO", "color": "#10AEFF", "type": "manual", "subscribed": True, "important": False},
        {"id": "ch-bbbbbb", "name": "Tagesschau", "tag": "TS", "color": "", "type": "rss", "subscribed": False, "important": False},
    ],
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(hass, enable_custom_integrations):
    # The test environment has no built frontend; the card itself is tested in the browser
    hass.config.components.add("frontend")
    with patch("custom_components.circlecast.add_extra_js_url") as js_url:
        if hass.http is not None:
            hass.http.async_register_static_paths = AsyncMock()
        hass.data["circlecast_test_js_url"] = js_url
        yield


@pytest.fixture
def entry():
    return MockConfigEntry(
        domain=DOMAIN,
        title="Innerer Kreis",
        unique_id="ha-abc123",
        data={CONF_SERVER: SERVER, CONF_DEVICE_ID: "ha-abc123", CONF_TOKEN: "tok", CONF_CIRCLE_NAME: "Innerer Kreis"},
    )


@pytest.fixture
def server(aioclient_mock):
    """Default answers; tests override single routes with aioclient_mock.clear_requests()."""
    aioclient_mock.get(f"{SERVER}/api/device/latest", json={"message": MESSAGE, "announce": None}, headers={"ETag": '"a|-"'})
    aioclient_mock.post(f"{SERVER}/api/status", json=STATUS)
    # Server before Patch 80: no IoT Hub identity, Home Assistant asks every minute
    aioclient_mock.post(f"{SERVER}/api/device/iot", status=404, json={"error": "Not found"})
    return aioclient_mock
