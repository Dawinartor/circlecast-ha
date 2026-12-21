"""Text entity "Send message": Enter sends, the field is empty again afterwards."""

import pytest

from homeassistant.exceptions import HomeAssistantError

from .conftest import SERVER, STATUS

TEXT = "text.circlecast_innerer_kreis_send_message"
TODAY = "sensor.circlecast_innerer_kreis_sent_today"


async def _setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _type(hass, value):
    await hass.services.async_call("text", "set_value", {"entity_id": TEXT, "value": value}, blocking=True)
    await hass.async_block_till_done()


async def test_enter_sends_and_empties(hass, entry, server):
    await _setup(hass, entry)
    assert hass.states.get(TEXT).state == ""
    server.post(f"{SERVER}/api/send", json={"ok": True, "status": STATUS | {"sentToday": 2}}, status=202)
    await _type(hass, "  Hallo vom Sofa ☕  ")
    send = [c for c in server.mock_calls if str(c[1]).endswith("/api/send")]
    assert len(send) == 1 and send[0][2] == {"text": "Hallo vom Sofa ☕"}
    assert hass.states.get(TEXT).state == ""
    assert hass.states.get(TODAY).state == "2"


async def test_empty_sends_nothing(hass, entry, server):
    await _setup(hass, entry)
    await _type(hass, "   ")
    assert not any(str(c[1]).endswith("/api/send") for c in server.mock_calls)


async def test_refused_shows_the_server_text_and_empties(hass, entry, server):
    await _setup(hass, entry)
    server.post(f"{SERVER}/api/send", status=429, json={"error": "Du hast heute schon 3 Nachrichten gesendet."})
    with pytest.raises(HomeAssistantError, match="heute schon 3"):
        await _type(hass, "Noch eine")
    assert hass.states.get(TEXT).state == ""
