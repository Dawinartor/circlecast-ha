"""Joining a circle with the 6-digit PIN from the moderator page ("Gerät hinzufügen").

- user:        server address + PIN -> POST /api/claim type "ha"
- reauth:      the device was removed from the circle -> join again with a new PIN
- reconfigure: change the server address (e.g. own domain later), token stays
- options:     the circle's channels this device subscribes to and which are important (POST /api/settings)
"""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import SelectOptionDict, SelectSelector, SelectSelectorConfig, SelectSelectorMode

from .api import CircleCastApi, CircleCastConnectionError, CircleCastError, normalize_server
from .const import (
    CONF_CIRCLE_NAME, CONF_DEVICE_ID, CONF_IMPORTANT, CONF_PIN, CONF_SERVER, CONF_SUBSCRIBED, CONF_TOKEN, DEFAULT_SERVER, DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


def _error_key(err: CircleCastError) -> str:
    """Maps the server's answer to a text in strings.json."""
    if isinstance(err, CircleCastConnectionError):
        return "cannot_connect"
    if err.status == 403 and "freigeschaltet" in str(err):
        return "apps_not_allowed"
    if err.status == 403 and "voll" in str(err):
        return "circle_full"   # 12 devices (Patch 126); the PIN still works once there is room
    if err.status == 400 and "PIN" in str(err):
        return "wrong_pin_kind"   # for joining with a device that is in a circle (Patch 115), or an operator pager
    if err.status == 403:
        return "invalid_pin"
    if err.status == 429:
        return "too_many_attempts"
    return "unknown"


class CircleCastConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow of CircleCast."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CircleCastOptionsFlow()

    async def _claim(self, server: str, pin: str) -> tuple[dict[str, Any] | None, dict[str, str], dict[str, str]]:
        """Redeems the PIN; returns (answer, errors, placeholders)."""
        pin = re.sub(r"\D", "", pin)
        if len(pin) != 6:
            return None, {CONF_PIN: "pin_format"}, {}
        api = CircleCastApi(async_get_clientsession(self.hass), server)
        try:
            return await api.claim(pin), {}, {}
        except CircleCastError as err:
            _LOGGER.debug("Claim failed: %s", err)
            return None, {"base": _error_key(err)}, {"error": str(err)}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"error": ""}
        if user_input is not None:
            server = normalize_server(user_input[CONF_SERVER])
            claimed, errors, extra = await self._claim(server, user_input[CONF_PIN])
            placeholders.update(extra)
            if claimed:
                await self.async_set_unique_id(claimed["deviceId"])
                self._abort_if_unique_id_configured()
                circle = (claimed.get("circle") or {}).get("name") or "CircleCast"
                return self.async_create_entry(
                    title=circle,
                    data={
                        CONF_SERVER: server,
                        CONF_DEVICE_ID: claimed["deviceId"],
                        CONF_TOKEN: claimed["token"],
                        CONF_CIRCLE_NAME: circle,
                    },
                )
        schema = vol.Schema(
            {
                vol.Required(CONF_SERVER, default=(user_input or {}).get(CONF_SERVER, DEFAULT_SERVER)): str,
                vol.Required(CONF_PIN): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors, description_placeholders=placeholders)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Removed from the circle: join again with a new PIN (new device ID)."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"error": "", "circle": entry.title}
        if user_input is not None:
            claimed, errors, extra = await self._claim(entry.data[CONF_SERVER], user_input[CONF_PIN])
            placeholders.update(extra)
            if claimed:
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=claimed["deviceId"],
                    data_updates={CONF_DEVICE_ID: claimed["deviceId"], CONF_TOKEN: claimed["token"]},
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PIN): str}),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """New server address; checks it with the existing token."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"error": ""}
        if user_input is not None:
            server = normalize_server(user_input[CONF_SERVER])
            api = CircleCastApi(
                async_get_clientsession(self.hass), server, entry.data[CONF_DEVICE_ID], entry.data[CONF_TOKEN]
            )
            try:
                await api.status()
            except CircleCastError as err:
                errors["base"] = "not_in_circle" if err.status == 401 else _error_key(err)
                placeholders["error"] = str(err)
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_SERVER: server})
        schema = vol.Schema({vol.Required(CONF_SERVER, default=entry.data[CONF_SERVER]): str})
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors, description_placeholders=placeholders
        )


class CircleCastOptionsFlow(OptionsFlow):
    """The channels the moderator turned on for the circle (server from Patch 78): which of them
    this device gets, and which are important (they count like circle messages for the "last
    message", the others give way). Saved on the server for this device, not in the options."""

    def __init__(self) -> None:
        self._channels: list[dict[str, Any]] = []

    def _api(self) -> CircleCastApi:
        entry = self.config_entry
        return CircleCastApi(async_get_clientsession(self.hass), entry.data[CONF_SERVER], entry.data[CONF_DEVICE_ID], entry.data[CONF_TOKEN])

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {"error": ""}
        if user_input is None:
            try:
                status = await self._api().status()
            except CircleCastError as err:
                return self.async_abort(reason="not_in_circle" if err.status == 401 else "cannot_connect")
            except CircleCastConnectionError:
                return self.async_abort(reason="cannot_connect")
            self._channels = [c for c in status.get("channels") or [] if isinstance(c, dict) and c.get("id")]
            if not self._channels:
                return self.async_abort(reason="no_channels")
            subscribed = [c["id"] for c in self._channels if c.get("subscribed")]
            important = [c["id"] for c in self._channels if c.get("important")]
        else:
            subscribed = list(user_input.get(CONF_SUBSCRIBED) or [])
            important = [i for i in user_input.get(CONF_IMPORTANT) or [] if i in subscribed]
            choice = {c["id"]: {"subscribed": c["id"] in subscribed, "important": c["id"] in important} for c in self._channels}
            try:
                await self._api().settings(choice)
            except CircleCastError as err:
                errors["base"] = "not_in_circle" if err.status == 401 else _error_key(err)
                placeholders["error"] = str(err)
            except CircleCastConnectionError:
                errors["base"] = "cannot_connect"
            else:
                # Nothing kept in the options (also drops the "priority" of 0.3.0); reload for the new "last message"
                return self.async_create_entry(data={})
        options = [SelectOptionDict(value=c["id"], label=_channel_label(c)) for c in self._channels]
        selector = SelectSelector(SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST))
        schema = vol.Schema(
            {
                vol.Optional(CONF_SUBSCRIBED, default=subscribed): selector,
                vol.Optional(CONF_IMPORTANT, default=important): selector,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors, description_placeholders=placeholders)


def _channel_label(channel: dict[str, Any]) -> str:
    """"INFO · Hinweise (Feed)": tag, name and whether it is a feed or text"""
    kind = "Feed" if channel.get("type") == "rss" else "Text"
    tag = channel.get("tag") or ""
    return f"{tag} · {channel.get('name', '')} ({kind})" if tag else f"{channel.get('name', '')} ({kind})"
