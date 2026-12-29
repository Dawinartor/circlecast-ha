"""Entities, events, removal from the circle, leaving."""

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.circlecast.const import DOMAIN

from .conftest import MESSAGE, SERVER, STATUS

SENSOR = "sensor.circlecast_innerer_kreis_last_message"
EVENT = "event.circlecast_innerer_kreis_message"


async def _setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _tick(hass):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()


async def test_entities(hass, entry, server):
    await _setup(hass, entry)
    st = hass.states.get(SENSOR)
    assert st.state == "Hallo Circle"
    assert st.attributes["message_id"] == MESSAGE["id"]
    assert st.attributes["quiet_from"] == 22 and st.attributes["kind"] == "text"
    # what was there at start-up does not fire
    assert hass.states.get(EVENT).state == "unknown"
    # the card is served and loaded with the version (cache busting after updates)
    js_url = hass.data["circlecast_test_js_url"]
    assert js_url.called
    assert js_url.call_args[0][1] == "/circlecast_static/circlecast-card.js?v=0.6.0"
    # the token goes in the header
    assert server.mock_calls[0][3]["Authorization"] == "Bearer ha-abc123:tok"


async def test_etag_and_event(hass, entry, server):
    await _setup(hass, entry)
    status_calls = sum(1 for c in server.mock_calls if str(c[1]).endswith("/api/status"))

    # Unchanged: 304, If-None-Match sent, no new status call
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", status=304)
    server.post(f"{SERVER}/api/status", json=STATUS)
    await _tick(hass)
    assert server.mock_calls[0][3]["If-None-Match"] == '"a|-"'
    assert not any(str(c[1]).endswith("/api/status") for c in server.mock_calls)
    assert status_calls == 1

    # New message and an announcement: two events, the sensor follows
    new = {"id": "1764900060000-def", "text": "Neu", "own": True, "at": "2026-12-05T13:01:00Z"}
    announce = {"id": "a1", "text": "Pizza!", "until": "2099-01-01T00:00:00Z"}
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": new, "announce": announce}, headers={"ETag": '"b|a1"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    events = []

    @callback
    def _collect(e):
        if e.data["entity_id"] == EVENT:
            events.append(e.data["new_state"])

    hass.bus.async_listen("state_changed", _collect)
    await _tick(hass)
    assert hass.states.get(SENSOR).state == "Neu"
    assert hass.states.get(SENSOR).attributes["announcement"] == "Pizza!"
    types = [s.attributes["event_type"] for s in events]
    assert types == ["message", "announcement"]
    assert events[0].attributes["text"] == "Neu" and events[0].attributes["kind"] == "text"
    assert hass.states.get(EVENT).attributes["event_type"] == "announcement"


async def test_only_receives(hass, entry, server):
    """No entity can send, and what older versions left in the registry is gone."""
    registry = er.async_get(hass)
    entry.add_to_hass(hass)
    for domain, key in (("notify", "send"), ("text", "send_text"), ("sensor", "sent_today")):
        registry.async_get_or_create(domain, DOMAIN, f"{entry.entry_id}-{key}", config_entry=entry)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    left = {e.entity_id.split(".")[0] for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert left == {"sensor", "event", "image"}
    assert not hasattr(entry.runtime_data.api, "send")


async def test_removed_starts_reauth(hass, entry, server):
    await _setup(hass, entry)
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", status=401, json={"error": "Dieses Gerät ist nicht mehr im Circle."})
    await _tick(hass)
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_setup_removed(hass, entry, aioclient_mock):
    aioclient_mock.get(f"{SERVER}/api/device/latest", status=401, json={"error": "x"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_remove_leaves(hass, entry, server):
    await _setup(hass, entry)
    server.post(f"{SERVER}/api/device/leave", json={"ok": True})
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert any(str(c[1]).endswith("/api/device/leave") for c in server.mock_calls)
