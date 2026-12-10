"""Reading along in other circles (server Patch 72b): circle attributes, one event per missed message."""

from datetime import timedelta

from homeassistant.core import callback
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import MESSAGE, SERVER, STATUS

SENSOR = "sensor.circlecast_innerer_kreis_last_message"
EVENT = "event.circlecast_innerer_kreis_message"
OOC = {"id": "c-ooc", "name": "Only One Coffee", "tag": "OOC", "color": "#1D9E75"}


async def _setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _tick(hass):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()


def _events(hass):
    events = []

    @callback
    def _collect(e):
        if e.data["entity_id"] == EVENT and e.data["new_state"].attributes.get("event_type"):
            events.append(e.data["new_state"].attributes)

    hass.bus.async_listen("state_changed", _collect)
    return events


def _latest_calls(server):
    return [c for c in server.mock_calls if "/api/device/latest" in str(c[1])]


async def test_start_without_after_and_without_events(hass, entry, server):
    events = _events(hass)
    await _setup(hass, entry)
    assert "after" not in str(_latest_calls(server)[0][1])
    assert events == []
    st = hass.states.get(SENSOR)
    assert st.attributes["circle_tag"] is None and st.attributes["circle_name"] is None


async def test_two_missed_messages_two_events_in_order(hass, entry, server):
    await _setup(hass, entry)
    first = {"id": "1764900060000-b", "text": "Erste", "own": False, "at": "2026-12-05T13:01:00Z"}
    second = {"id": "1764900120000-c", "text": "Zweite aus OOC", "own": False, "at": "2026-12-05T13:02:00Z", "circle": OOC}
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": second, "announce": None, "items": [first, second]}, headers={"ETag": '"c|-"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    events = _events(hass)
    await _tick(hass)
    # asked for everything after the message seen at start-up
    assert f"after={MESSAGE['at']}" in str(_latest_calls(server)[0][1])
    assert [e["text"] for e in events] == ["Erste", "Zweite aus OOC"]
    assert events[0]["circle_tag"] is None
    assert events[1]["circle_tag"] == "OOC" and events[1]["circle_color"] == "#1D9E75" and events[1]["circle_name"] == "Only One Coffee"
    st = hass.states.get(SENSOR)
    assert st.state == "Zweite aus OOC" and st.attributes["circle_tag"] == "OOC"

    # next poll asks after the newest one; nothing fires twice
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": second, "announce": None, "items": []}, headers={"ETag": '"c|-"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    await _tick(hass)
    assert "after=2026-12-05T13:02:00Z" in str(_latest_calls(server)[0][1])
    assert len(events) == 2


async def test_old_server_without_items(hass, entry, server):
    await _setup(hass, entry)
    newest = {"id": "1764900120000-c", "text": "Nur die neueste", "own": False, "at": "2026-12-05T13:02:00Z"}
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": newest, "announce": None}, headers={"ETag": '"c|-"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    events = _events(hass)
    await _tick(hass)
    assert [e["text"] for e in events] == ["Nur die neueste"]


async def test_announcement_of_another_circle(hass, entry, server):
    await _setup(hass, entry)
    announce = {"id": "a1", "text": "Achtung OOC", "until": "2099-01-01T00:00:00Z", "circle": OOC}
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": MESSAGE, "announce": announce, "items": []}, headers={"ETag": '"a|a1"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    events = _events(hass)
    await _tick(hass)
    assert len(events) == 1
    assert events[0]["event_type"] == "announcement" and events[0]["circle_tag"] == "OOC"


# ---------- Channels (server Patch 76) ----------

HINWEISE = {"id": "ch-abc123", "name": "Hinweise", "tag": "INFO", "color": "#10AEFF"}


async def test_channel_message_attributes_and_event(hass, entry, server):
    await _setup(hass, entry)
    msg = {"id": "1764900180000-d", "text": "Stromausfall", "own": False, "at": "2026-12-05T13:03:00Z",
           "source": "channel", "circle": HINWEISE, "channel": HINWEISE}
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": msg, "announce": None, "items": [msg]}, headers={"ETag": '"d|-"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    events = _events(hass)
    await _tick(hass)
    st = hass.states.get(SENSOR)
    assert st.attributes["source"] == "channel"
    assert st.attributes["channel_name"] == "Hinweise"
    assert st.attributes["channel_tag"] == "INFO"
    assert st.attributes["channels_subscribed"] == ["Hinweise"]
    assert st.attributes["circle_tag"] == "INFO", "the card draws the channel's tag like another circle's"
    assert len(events) == 1
    assert events[0]["source"] == "channel" and events[0]["channel_name"] == "Hinweise"


async def test_old_server_without_source(hass, entry, server):
    await _setup(hass, entry)
    st = hass.states.get(SENSOR)
    assert st.attributes["source"] is None and st.attributes["channel_name"] is None
