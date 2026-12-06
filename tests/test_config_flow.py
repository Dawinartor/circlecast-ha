"""Joining with the PIN, joining again, changing the address."""

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.circlecast.const import CONF_DEVICE_ID, CONF_SERVER, CONF_TOKEN, DOMAIN

from .conftest import SERVER, STATUS


async def _start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def test_join(hass, aioclient_mock):
    aioclient_mock.post(f"{SERVER}/api/claim", json={"deviceId": "ha-abc123", "token": "tok", "circle": {"name": "Innerer Kreis"}})
    aioclient_mock.get(f"{SERVER}/api/device/latest", json={"message": None, "announce": None})
    aioclient_mock.post(f"{SERVER}/api/status", json=STATUS)
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SERVER: SERVER + "/", "pin": "482 913"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Innerer Kreis"
    assert result["data"][CONF_SERVER] == SERVER
    assert result["data"][CONF_DEVICE_ID] == "ha-abc123"
    claim = aioclient_mock.mock_calls[0]
    assert claim[2] == {"pin": "482913", "type": "ha"}
    await hass.async_block_till_done()


async def test_pin_format(hass):
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SERVER: SERVER, "pin": "123"})
    assert result["errors"] == {"pin": "pin_format"}


async def test_errors(hass, aioclient_mock):
    cases = [
        (403, {"error": "PIN ungültig oder abgelaufen."}, "invalid_pin"),
        (403, {"error": "In diesem Circle sind App und Home Assistant nicht freigeschaltet."}, "apps_not_allowed"),
        (429, {"error": "Zu viele Versuche."}, "too_many_attempts"),
        (500, None, "unknown"),
    ]
    for status, body, key in cases:
        aioclient_mock.clear_requests()
        aioclient_mock.post(f"{SERVER}/api/claim", status=status, json=body)
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SERVER: SERVER, "pin": "482913"})
        assert result["errors"] == {"base": key}, (status, result["errors"])


async def test_cannot_connect(hass, aioclient_mock):
    aioclient_mock.post(f"{SERVER}/api/claim", exc=TimeoutError())
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SERVER: SERVER, "pin": "482913"})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_reauth(hass, entry, server):
    entry.add_to_hass(hass)
    server.post(f"{SERVER}/api/claim", json={"deviceId": "ha-new999", "token": "tok2", "circle": {"name": "Innerer Kreis"}})
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"pin": "111222"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.data[CONF_DEVICE_ID] == "ha-new999" and entry.data[CONF_TOKEN] == "tok2"
    assert entry.unique_id == "ha-new999"
    await hass.async_block_till_done()


async def test_reconfigure(hass, entry, aioclient_mock):
    entry.add_to_hass(hass)
    new = "https://circlecast.example"
    aioclient_mock.post(f"{new}/api/status", json=STATUS)
    aioclient_mock.get(f"{new}/api/device/latest", json={"message": None, "announce": None})
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SERVER: "circlecast.example"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_SERVER] == new
    await hass.async_block_till_done()


async def test_reconfigure_not_in_circle(hass, entry, aioclient_mock):
    entry.add_to_hass(hass)
    aioclient_mock.post("https://other.example/api/status", status=401, json={"error": "Dieses Gerät ist nicht mehr im Circle."})
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SERVER: "https://other.example"})
    assert result["errors"] == {"base": "not_in_circle"}


async def test_options_priority(hass, entry, server):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    server.post(f"{SERVER}/api/settings", json={"ok": True, "priority": "channel"})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"priority": "channel"})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options == {"priority": "channel"}
    call = [c for c in server.mock_calls if "/api/settings" in str(c[1])][-1]
    assert call[2] == {"priority": "channel"}


async def test_options_priority_removed(hass, entry, server):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    server.post(f"{SERVER}/api/settings", status=401, json={"error": "Dieses Gerät ist nicht mehr im Circle."})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"priority": "circle"})
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "not_in_circle"}
