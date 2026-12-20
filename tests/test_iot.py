"""IoT Hub connection (integration 0.5.0, server from Patch 80): nudge instead of asking every minute."""

import base64
from datetime import timedelta
import hashlib
import hmac
from unittest.mock import patch
from urllib.parse import parse_qs, quote, unquote

import pytest

from homeassistant.core import callback
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.circlecast.const import (
    CONF_CIRCLE_NAME, CONF_DEVICE_ID, CONF_IOT_DEVICE, CONF_IOT_HOST, CONF_IOT_KEY, CONF_SERVER, CONF_TOKEN, DOMAIN,
    LINKED_INTERVAL, UPDATE_INTERVAL,
)
from custom_components.circlecast.iothub import nudge_of, sas_token

from .conftest import SERVER, STATUS

SENSOR = "sensor.circlecast_innerer_kreis_last_message"
EVENT = "event.circlecast_innerer_kreis_message"
KEY = base64.b64encode(b"0123456789abcdef0123456789abcdef").decode()
IOT = {"host": "hub.example.azure-devices.net", "deviceId": "ha-abc123", "key": KEY}


class FakeLink:
    """Stands in for IoTHubLink: records how it was made, the test calls its callbacks."""

    made: list["FakeLink"] = []

    def __init__(self, hass, host, device_id, key, on_nudge, on_connected, on_refused):
        self.host, self.device_id, self.key = host, device_id, key
        self.on_nudge, self.on_connected, self.on_refused = on_nudge, on_connected, on_refused
        self.started = self.stopped = False
        self.connected = False
        FakeLink.made.append(self)

    async def async_start(self):
        self.started = True

    async def async_stop(self):
        self.stopped = True


@pytest.fixture(autouse=True)
def fake_link():
    FakeLink.made = []
    with patch("custom_components.circlecast.coordinator.IoTHubLink", FakeLink):
        yield


@pytest.fixture
def linked(server):
    """A server from Patch 80: hands out the IoT Hub identity."""
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": None, "announce": None}, headers={"ETag": '"-|-"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    server.post(f"{SERVER}/api/device/iot", json=IOT)
    return server


async def _setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


def _calls(server, path):
    return [c for c in server.mock_calls if str(c[1]).endswith(path)]


async def test_links_up_and_keeps_the_identity(hass, entry, linked):
    coordinator = await _setup(hass, entry)
    [link] = FakeLink.made
    assert (link.host, link.device_id, link.key, link.started) == (IOT["host"], "ha-abc123", KEY, True)
    assert entry.data[CONF_IOT_KEY] == KEY and entry.data[CONF_IOT_DEVICE] == "ha-abc123"
    assert coordinator.update_interval == UPDATE_INTERVAL, "asks every minute until connected"
    assert hass.states.get(SENSOR).attributes["live"] is False

    link.connected = True
    link.on_connected(True)
    await hass.async_block_till_done()
    assert coordinator.update_interval == LINKED_INTERVAL
    assert hass.states.get(SENSOR).attributes["live"] is True

    link.connected = False
    link.on_connected(False)
    await hass.async_block_till_done()
    assert coordinator.update_interval == UPDATE_INTERVAL

    # Reloading uses the stored identity, no new call
    linked.clear_requests()
    linked.get(f"{SERVER}/api/device/latest", json={"message": None, "announce": None})
    linked.post(f"{SERVER}/api/status", json=STATUS)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert link.stopped
    assert not _calls(linked, "/api/device/iot")
    assert FakeLink.made[-1].key == KEY and FakeLink.made[-1].started


async def test_nudge_fetches_at_once_and_fires(hass, entry, linked):
    await _setup(hass, entry)
    [link] = FakeLink.made
    new = {"id": "1764900060000-def", "text": "Neu", "own": False, "at": "2026-12-05T13:01:00Z"}
    linked.clear_requests()
    linked.get(f"{SERVER}/api/device/latest", json={"message": new, "announce": None, "items": [new]}, headers={"ETag": '"b|-"'})
    linked.post(f"{SERVER}/api/status", json=STATUS)
    events = []

    @callback
    def _collect(e):
        if e.data["entity_id"] == EVENT:
            events.append(e.data["new_state"])

    hass.bus.async_listen("state_changed", _collect)
    link.on_nudge()
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR).state == "Neu"
    assert [s.attributes["text"] for s in events] == ["Neu"]


async def test_new_device_id_gets_a_new_identity(hass, linked):
    # Joined again (new device ID): the old identity is not used
    entry = MockConfigEntry(domain=DOMAIN, title="Innerer Kreis", unique_id="ha-new999", data={
        CONF_SERVER: SERVER, CONF_DEVICE_ID: "ha-new999", CONF_TOKEN: "tok", CONF_CIRCLE_NAME: "Innerer Kreis",
        CONF_IOT_HOST: IOT["host"], CONF_IOT_DEVICE: "ha-abc123", CONF_IOT_KEY: "old",
    })
    linked.clear_requests()
    linked.get(f"{SERVER}/api/device/latest", json={"message": None, "announce": None})
    linked.post(f"{SERVER}/api/status", json=STATUS)
    linked.post(f"{SERVER}/api/device/iot", json=IOT | {"deviceId": "ha-new999"})
    await _setup(hass, entry)
    assert len(_calls(linked, "/api/device/iot")) == 1
    assert FakeLink.made[0].device_id == "ha-new999" and entry.data[CONF_IOT_DEVICE] == "ha-new999"


async def test_old_server_keeps_polling(hass, entry, server):
    coordinator = await _setup(hass, entry)
    assert FakeLink.made == []
    assert coordinator.update_interval == UPDATE_INTERVAL
    assert hass.states.get(SENSOR).attributes["live"] is False


async def test_refused_drops_the_key_and_removed_starts_reauth(hass, entry, linked):
    await _setup(hass, entry)
    [link] = FakeLink.made
    linked.clear_requests()
    linked.get(f"{SERVER}/api/device/latest", status=401, json={"error": "Dieses Gerät ist nicht mehr im Circle."})
    link.on_refused()
    await hass.async_block_till_done()
    assert link.stopped
    assert CONF_IOT_KEY not in entry.data
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


# ---------- iothub.py ----------

def test_sas_token():
    token = sas_token("hub.example.azure-devices.net", "ha-abc123", KEY, now=1_000_000, ttl=3600)
    assert token.startswith("SharedAccessSignature sr=")
    fields = parse_qs(token.removeprefix("SharedAccessSignature "))
    assert unquote(fields["sr"][0]) == "hub.example.azure-devices.net/devices/ha-abc123"
    assert fields["se"] == ["1003600"]
    # Signed: the URL-encoded resource, a line break, the expiry (IoT Hub's SAS format)
    resource = quote("hub.example.azure-devices.net/devices/ha-abc123", safe="")
    expected = base64.b64encode(hmac.new(base64.b64decode(KEY), f"{resource}\n1003600".encode(), hashlib.sha256).digest()).decode()
    assert fields["sig"] == [expected]


def test_nudge_of():
    topic = "$iothub/twin/PATCH/properties/desired/?$version=7"
    assert nudge_of(topic, b'{"nudge": "1765-abc", "$version": 7}') == "1765-abc"
    assert nudge_of(topic, b'{"retentionDays": 14, "$version": 8}') is None
    assert nudge_of(topic, b"kaputt") is None
    assert nudge_of("$iothub/methods/POST/unpair/?$rid=1", b'{"nudge": "x"}') is None
