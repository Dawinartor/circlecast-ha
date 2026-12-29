"""CircleCast: Home Assistant as a device in a CircleCast circle.

Joins with the same 6-digit PIN as a pager (type "ha"), shows the newest message (text, picture or
secret message), fires an event for automations and brings its own dashboard card. It only
receives: from 0.6.0 on nothing can be sent from Home Assistant.
From 0.5.0 it hears new messages at once over IoT Hub (iothub.py) instead of asking every minute.
"""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .api import CircleCastApi, CircleCastError
from .const import CARD_FILE, CONF_DEVICE_ID, CONF_SERVER, CONF_TOKEN, DOMAIN, REMOVED_ENTITIES, STATIC_URL
from .coordinator import CircleCastConfigEntry, CircleCastCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.EVENT, Platform.IMAGE, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serves the dashboard card once, for all entries."""
    if hass.http is not None:
        integration = await async_get_integration(hass, DOMAIN)
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), cache_headers=False)]
        )
        # ?v=: the browser loads the new card after an update of the integration
        add_extra_js_url(hass, f"{STATIC_URL}/{CARD_FILE}?v={integration.version}")
    return True


def _api(hass: HomeAssistant, entry: CircleCastConfigEntry) -> CircleCastApi:
    return CircleCastApi(
        async_get_clientsession(hass), entry.data[CONF_SERVER], entry.data[CONF_DEVICE_ID], entry.data[CONF_TOKEN]
    )


@callback
def _remove_old_entities(hass: HomeAssistant, entry: CircleCastConfigEntry) -> None:
    """Sending is gone (0.6.0): its entities would stay behind as "no longer provided"."""
    registry = er.async_get(hass)
    for domain, key in REMOVED_ENTITIES:
        if entity_id := registry.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}-{key}"):
            registry.async_remove(entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: CircleCastConfigEntry) -> bool:
    """Starts listening for one circle (IoT Hub, else polling)."""
    coordinator = CircleCastCoordinator(hass, entry, _api(hass, entry))
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _remove_old_entities(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(coordinator.async_stop_link)
    await coordinator.async_start_link()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CircleCastConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: CircleCastConfigEntry) -> None:
    """Deleting the integration also leaves the circle, so it disappears from the admin page."""
    try:
        await _api(hass, entry).leave()
    except CircleCastError as err:
        _LOGGER.info("Could not leave the circle (already removed?): %s", err)
