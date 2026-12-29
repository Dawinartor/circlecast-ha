"""Pictures (server from Patch 93) and secret messages (server from Patch 133)."""

from datetime import timedelta

import pytest

from homeassistant.components.image import async_get_image
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.circlecast.const import LINKED_INTERVAL, SECRET_INTERVAL

from .conftest import MESSAGE, SERVER, STATUS

SENSOR = "sensor.circlecast_innerer_kreis_last_message"
EVENT = "event.circlecast_innerer_kreis_message"
IMAGE = "image.circlecast_innerer_kreis_picture"
REF = "c-abc123.1764900060000-abcdef"
PICTURE = {"id": "1764900060000-abcdef", "text": "Bild", "image": REF, "own": False, "at": "2026-12-05T13:01:00Z", "source": "member"}
SECRET = {"id": "1764900120000-abcdef", "text": "XK7RQ 4ZTW", "own": False, "at": "2026-12-05T13:02:00Z", "source": "member",
          "vault": {"state": "open", "seats": "0:EF9F27:0,4:00B6E7:1,8:FF699C:2"}}


async def _setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _serve(hass, server, message, items=None):
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": message, "announce": None, "items": items or []},
               headers={"ETag": f'"{message["id"]}{message.get("vault")}"'})
    server.post(f"{SERVER}/api/status", json=STATUS)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()


def _events(hass):
    events = []

    @callback
    def _collect(e):
        if e.data["entity_id"] == EVENT:
            events.append(e.data["new_state"].attributes)

    hass.bus.async_listen("state_changed", _collect)
    return events


async def test_picture(hass, entry, server):
    await _setup(hass, entry)
    assert hass.states.get(IMAGE).state == "unknown"
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, IMAGE)
    events = _events(hass)
    await _serve(hass, server, PICTURE, [PICTURE])
    st = hass.states.get(SENSOR)
    assert st.state == "Bild" and st.attributes["kind"] == "image"
    assert [(e["event_type"], e["kind"]) for e in events] == [("message", "image")]
    picture = hass.states.get(IMAGE)
    assert picture.state == "2026-12-05T13:01:00+00:00"
    assert picture.attributes["message_id"] == PICTURE["id"]

    server.get(f"{SERVER}/api/device/image?id={REF}", content=b"jpeg")
    image = await async_get_image(hass, IMAGE)
    assert (image.content, image.content_type) == (b"jpeg", "image/jpeg")
    await async_get_image(hass, IMAGE)
    calls = [c for c in server.mock_calls if "/api/device/image" in str(c[1])]
    assert len(calls) == 1, "fetched once"
    assert calls[0][3]["Authorization"] == "Bearer ha-abc123:tok"

    # Not kept once another message is the newest
    await _serve(hass, server, MESSAGE | {"id": "1764900180000-abcdef", "at": "2026-12-05T13:03:00Z"})
    assert hass.states.get(IMAGE).state == "unknown"
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, IMAGE)


async def test_picture_not_loaded_is_tried_again(hass, entry, server):
    await _setup(hass, entry)
    await _serve(hass, server, PICTURE)
    server.get(f"{SERVER}/api/device/image?id={REF}", status=404)
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, IMAGE)
    server.clear_requests()
    server.get(f"{SERVER}/api/device/image?id={REF}", content=b"jpeg")
    assert (await async_get_image(hass, IMAGE)).content == b"jpeg"


@pytest.mark.parametrize(("state", "event", "text"), [("cracked", "secret_solved", "Pizza um 8"), ("lost", "secret_lost", "XK7RQ 4Z T")])
async def test_secret(hass, entry, server, state, event, text):
    await _setup(hass, entry)
    events = _events(hass)
    # In "items" a secret message has its label and no cables
    await _serve(hass, server, SECRET, [SECRET | {"text": "Geheime Nachricht", "vault": None}])
    attrs = hass.states.get(SENSOR).attributes
    assert hass.states.get(SENSOR).state == "XK7RQ 4ZTW"
    assert attrs["kind"] == "secret" and attrs["secret_state"] == "open"
    assert (attrs["secret_right"], attrs["secret_total"]) == (1, 3)
    assert attrs["secret_cables"] == SECRET["vault"]["seats"]
    assert [(e["event_type"], e["text"], e["kind"]) for e in events] == [("message", "Geheime Nachricht", "secret")]

    # A cable more: no event
    await _serve(hass, server, SECRET | {"vault": {"state": "open", "seats": "0:EF9F27:1,4:00B6E7:1,8:FF699C:2"}})
    assert hass.states.get(SENSOR).attributes["secret_right"] == 2 and len(events) == 1

    over = SECRET | {"text": text, "vault": {"state": state, "seats": "0:EF9F27:1,4:00B6E7:1,8:FF699C:2"}}
    await _serve(hass, server, over)
    assert [(e["event_type"], e["text"]) for e in events[1:]] == [(event, text)]
    await _serve(hass, server, over | {"at": "2026-12-05T13:02:01Z"})
    assert len(events) == 2, "only once"


async def test_secret_over_at_start_up_is_not_new(hass, entry, server):
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": SECRET | {"vault": {"state": "cracked", "seats": "0:EF9F27:1"}}, "announce": None})
    server.post(f"{SERVER}/api/status", json=STATUS)
    server.post(f"{SERVER}/api/device/iot", status=404)
    events = _events(hass)
    await _setup(hass, entry)
    assert [e for e in events if e.get("event_type")] == []


async def test_asks_more_often_while_a_secret_is_open(hass, entry, server):
    await _setup(hass, entry)
    coordinator = entry.runtime_data
    coordinator._set_interval(True)
    assert coordinator.update_interval == LINKED_INTERVAL
    coordinator.data.message = SECRET
    coordinator._set_interval(True)
    assert coordinator.update_interval == SECRET_INTERVAL


async def test_announcement_of_another_circle_on_the_sensor(hass, entry, server):
    await _setup(hass, entry)
    server.clear_requests()
    server.get(f"{SERVER}/api/device/latest", json={"message": MESSAGE, "announce": {
        "id": "a1", "text": "Achtung", "until": "2099-01-01T00:00:00Z", "circle": {"name": "Only One Coffee", "tag": "OOC", "color": "#1D9E75"}}})
    server.post(f"{SERVER}/api/status", json=STATUS)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()
    attrs = hass.states.get(SENSOR).attributes
    assert attrs["announcement_circle_tag"] == "OOC" and attrs["announcement_circle_color"] == "#1D9E75"
