"""MQTT connection to CircleCast's IoT Hub (server from Patch 80, integration 0.5.0).

Home Assistant has its own IoT Hub identity (POST /api/device/iot) and keeps one MQTT connection
over WebSockets (port 443, passes most firewalls). It only listens to its device twin: when the
desired property "nudge" changes, a message or announcement is waiting, and the coordinator
fetches it right away (GET /api/device/latest). Nothing else goes over this connection; sending
still uses the HTTP API. A nudge costs IoT Hub one message, asking every minute cost 1,440
function calls a day.

paho runs its own thread; everything it reports is handed to Home Assistant's event loop.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
import hashlib
import hmac
import json
import logging
import time
from urllib.parse import quote

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from homeassistant.core import HomeAssistant
from homeassistant.util.ssl import get_default_context

_LOGGER = logging.getLogger(__name__)

API_VERSION = "2021-04-12"
DESIRED_PATCH = "$iothub/twin/PATCH/properties/desired/"
TOKEN_SECONDS = 24 * 60 * 60   # IoT Hub drops the connection when the token expires; a new one is made then
KEEPALIVE = 240                # seconds; IoT Hub allows up to 1,177
# CONNACK codes of a refused sign-in (MQTT 3.1.1): bad user name or password, not authorized
AUTH_FAILED = {4, 5}


def sas_token(host: str, device_id: str, key: str, now: float | None = None, ttl: int = TOKEN_SECONDS) -> str:
    """Shared access signature for the device, as IoT Hub expects it in the MQTT password."""
    resource = quote(f"{host}/devices/{device_id}", safe="")
    expiry = int((now if now is not None else time.time()) + ttl)
    signed = hmac.new(base64.b64decode(key), f"{resource}\n{expiry}".encode(), hashlib.sha256).digest()
    signature = quote(base64.b64encode(signed).decode(), safe="")
    return f"SharedAccessSignature sr={resource}&sig={signature}&se={expiry}"


def nudge_of(topic: str, payload: bytes) -> str | None:
    """The new nudge value of a twin patch, or None (another property or not a twin patch)."""
    if not topic.startswith(DESIRED_PATCH):
        return None
    try:
        patch = json.loads(payload or b"{}")
    except ValueError:
        return None
    value = patch.get("nudge") if isinstance(patch, dict) else None
    return value if isinstance(value, str) and value else None


class IoTHubLink:
    """One MQTT connection of one Home Assistant device.

    on_nudge():          something new is waiting
    on_connected(bool):  connected or not (polling takes over while not)
    on_refused():        IoT Hub refused the sign-in (identity gone, e.g. removed from the circle)
    """

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        device_id: str,
        key: str,
        on_nudge: Callable[[], None],
        on_connected: Callable[[bool], None],
        on_refused: Callable[[], None],
    ) -> None:
        self._hass = hass
        self._host = host
        self._device_id = device_id
        self._key = key
        self._on_nudge = on_nudge
        self._on_connected = on_connected
        self._on_refused = on_refused
        self._client: mqtt.Client | None = None
        self.connected = False

    def _call(self, fn: Callable, *args) -> None:
        self._hass.loop.call_soon_threadsafe(fn, *args)

    def _set_password(self) -> None:
        assert self._client is not None
        self._client.username_pw_set(
            f"{self._host}/{self._device_id}/?api-version={API_VERSION}",
            sas_token(self._host, self._device_id, self._key),
        )

    async def async_start(self) -> None:
        context = get_default_context()
        await self._hass.async_add_executor_job(self._start, context)

    def _start(self, context) -> None:
        client = mqtt.Client(
            CallbackAPIVersion.VERSION2,
            client_id=self._device_id,
            protocol=mqtt.MQTTv311,
            transport="websockets",
        )
        client.ws_set_options(path="/$iothub/websocket")
        client.tls_set_context(context)
        client.reconnect_delay_set(min_delay=2, max_delay=300)
        client.on_connect = self._handle_connect
        client.on_disconnect = self._handle_disconnect
        client.on_message = self._handle_message
        self._client = client
        self._set_password()
        client.connect_async(self._host, 443, keepalive=KEEPALIVE)
        client.loop_start()

    async def async_stop(self) -> None:
        if self._client is not None:
            await self._hass.async_add_executor_job(self._stop)

    def _stop(self) -> None:
        client, self._client = self._client, None
        if client is None:
            return
        client.disconnect()
        client.loop_stop()

    # ---------- paho thread ----------

    def _handle_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            _LOGGER.debug("IoT Hub refused %s: %s", self._device_id, reason_code)
            if reason_code.value in AUTH_FAILED or reason_code.value in (134, 135):
                self._call(self._on_refused)
            return
        client.subscribe(DESIRED_PATCH + "#", qos=0)
        self.connected = True
        self._call(self._on_connected, True)

    def _handle_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        # The next reconnect (paho does it by itself) signs in with a fresh token
        if self._client is not None:
            self._set_password()
        if self.connected:
            self.connected = False
            self._call(self._on_connected, False)

    def _handle_message(self, client, userdata, message) -> None:
        if nudge_of(message.topic, message.payload):
            self._call(self._on_nudge)
