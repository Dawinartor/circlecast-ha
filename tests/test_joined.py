"""'Im Circle seit' (server from Patch 80): attributes joined_at and listening."""

from .conftest import MESSAGE, SERVER, STATUS

SENSOR = "sensor.circlecast_innerer_kreis_last_message"
DEVICE = {
    "deviceId": "ha-abc123",
    "type": "ha",
    "circle": "Innerer Kreis",
    "joinedAt": "2026-12-05T09:00:00.000Z",
    "listens": [
        {"id": "c-ooc", "name": "Only One Coffee", "tag": "OOC", "color": "#1D9E75", "since": "2026-12-06T11:00:00.000Z"},
        {"id": "*", "name": "Alle Circles", "tag": "", "color": "", "since": None},
    ],
}


def _serve(aioclient_mock, status):
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{SERVER}/api/device/latest", json={"message": MESSAGE, "announce": None}, headers={"ETag": '"a|-"'})
    aioclient_mock.post(f"{SERVER}/api/status", json=status)
    aioclient_mock.post(f"{SERVER}/api/device/iot", status=404, json={"error": "Not found"})


async def _setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_joined_and_listening(hass, entry, aioclient_mock):
    _serve(aioclient_mock, STATUS | {"device": DEVICE})
    await _setup(hass, entry)
    attrs = hass.states.get(SENSOR).attributes
    assert attrs["joined_at"] == "2026-12-05T09:00:00.000Z"
    assert attrs["listening"] == [
        {"name": "Only One Coffee", "since": "2026-12-06T11:00:00.000Z"},
        {"name": "Alle Circles", "since": None},
    ]


async def test_older_server_without_the_fields(hass, entry, aioclient_mock):
    _serve(aioclient_mock, STATUS)   # device without joinedAt / listens
    await _setup(hass, entry)
    attrs = hass.states.get(SENSOR).attributes
    assert attrs["joined_at"] is None
    assert attrs["listening"] == []


async def test_sending_keeps_the_details(hass, entry, aioclient_mock):
    _serve(aioclient_mock, STATUS | {"device": DEVICE})
    await _setup(hass, entry)
    # /api/send answers with a status without details (short device, no channels)
    aioclient_mock.post(f"{SERVER}/api/send", json={"status": {"sentToday": 2, "remainingToday": 1, "device": {"deviceId": "ha-abc123"}}})
    await hass.services.async_call("notify", "send_message", {"entity_id": "notify.circlecast_innerer_kreis_send", "message": "Hi"}, blocking=True)
    await hass.async_block_till_done()
    attrs = hass.states.get(SENSOR).attributes
    assert attrs["joined_at"] == "2026-12-05T09:00:00.000Z"
    assert attrs["channels_subscribed"] == ["Hinweise"]
    assert attrs["quiet_from"] == 22
    assert hass.states.get("sensor.circlecast_innerer_kreis_sent_today").state == "2"


async def test_countdown_attributes(hass, entry, aioclient_mock):
    _serve(aioclient_mock, STATUS | {"countdown": {"label": "Silvester", "date": "2026-12-31", "days": 10}})
    await _setup(hass, entry)
    attrs = hass.states.get(SENSOR).attributes
    assert attrs["countdown_label"] == "Silvester" and attrs["countdown_date"] == "2026-12-31"


async def test_no_countdown(hass, entry, aioclient_mock):
    _serve(aioclient_mock, STATUS)
    await _setup(hass, entry)
    attrs = hass.states.get(SENSOR).attributes
    assert attrs["countdown_label"] is None and attrs["countdown_date"] is None
